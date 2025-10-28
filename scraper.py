#!/usr/bin/env python3
"""
EU CBAM Feedback Portal Web Scraper
Extracts public feedback submissions from EU's Carbon Border Adjustment Mechanism consultation page.
"""

import os
import sys
import time
import json
import logging
import argparse
import random
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin

import pandas as pd
from playwright.sync_api import sync_playwright, Page, Browser, TimeoutError as PlaywrightTimeout
from bs4 import BeautifulSoup
from fake_useragent import UserAgent

# ============================================================================
# CONFIGURATION
# ============================================================================

BASE_URL = "https://ec.europa.eu/info/law/better-regulation/have-your-say/initiatives/14828-Carbon-border-adjustment-mechanism-CBAM-methodology-for-the-definitive-period-starting-on-1-January-2026"
FEEDBACK_LIST_URL = f"{BASE_URL}/feedback_en?p_id=20295"
DETAIL_URL_TEMPLATE = f"{BASE_URL}/F{{feedback_id}}_en"

# Delays and timeouts (in seconds)
MIN_DELAY = 1.5
MAX_DELAY = 3.0
PAGE_LOAD_TIMEOUT = 30000  # milliseconds
NAVIGATION_TIMEOUT = 30000  # milliseconds

# Retry configuration
MAX_RETRIES = 3
RETRY_DELAY = 2  # seconds

# Output directories
OUTPUT_DIR = Path("output")
PDF_DIR = OUTPUT_DIR / "pdfs"
CHECKPOINT_DIR = OUTPUT_DIR / "checkpoints"

# Output files
CSV_FILE = OUTPUT_DIR / "feedback_data.csv"
JSON_FILE = OUTPUT_DIR / "feedback_data.json"
LOG_FILE = OUTPUT_DIR / "scraping_log.txt"
ERROR_LOG_FILE = OUTPUT_DIR / "scraping_errors.log"
SUMMARY_FILE = OUTPUT_DIR / "summary_report.txt"
CHECKPOINT_FILE = CHECKPOINT_DIR / "checkpoint.json"

# ============================================================================
# LOGGING SETUP
# ============================================================================

def setup_logging():
    """Configure logging to file and console."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Create formatters
    file_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_formatter = logging.Formatter('%(levelname)s - %(message)s')

    # Main logger
    logger = logging.getLogger('scraper')
    logger.setLevel(logging.INFO)

    # File handler for main log
    file_handler = logging.FileHandler(LOG_FILE)
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(file_formatter)

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(console_formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    # Error logger
    error_logger = logging.getLogger('scraper.errors')
    error_logger.setLevel(logging.ERROR)

    error_handler = logging.FileHandler(ERROR_LOG_FILE)
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_formatter)
    error_logger.addHandler(error_handler)

    return logger, error_logger

logger, error_logger = setup_logging()

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def random_delay():
    """Add a random delay between requests to be respectful to the server."""
    delay = random.uniform(MIN_DELAY, MAX_DELAY)
    time.sleep(delay)

def safe_filename(text: str) -> str:
    """Convert text to a safe filename."""
    # Remove or replace invalid characters
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        text = text.replace(char, '_')
    return text[:200]  # Limit length

def save_checkpoint(data: Dict):
    """Save checkpoint data to resume scraping if interrupted."""
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    with open(CHECKPOINT_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    logger.info(f"Checkpoint saved: {data}")

def load_checkpoint() -> Optional[Dict]:
    """Load checkpoint data if exists."""
    if CHECKPOINT_FILE.exists():
        with open(CHECKPOINT_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None

def clear_checkpoint():
    """Remove checkpoint file after successful completion."""
    if CHECKPOINT_FILE.exists():
        CHECKPOINT_FILE.unlink()
        logger.info("Checkpoint cleared")

# ============================================================================
# BROWSER AND PAGE MANAGEMENT
# ============================================================================

class BrowserManager:
    """Manages browser instance and page navigation."""

    def __init__(self, headless: bool = True):
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.page = None
        self.ua = UserAgent()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def start(self):
        """Start the browser."""
        logger.info("Starting browser...")
        self.playwright = sync_playwright().start()

        self.browser = self.playwright.chromium.launch(
            headless=self.headless,
            args=['--disable-blink-features=AutomationControlled']
        )

        # Create context with random user agent
        context = self.browser.new_context(
            user_agent=self.ua.random,
            viewport={'width': 1920, 'height': 1080}
        )

        self.page = context.new_page()
        self.page.set_default_timeout(PAGE_LOAD_TIMEOUT)
        self.page.set_default_navigation_timeout(NAVIGATION_TIMEOUT)

        logger.info("Browser started successfully")

    def close(self):
        """Close the browser."""
        if self.page:
            self.page.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
        logger.info("Browser closed")

    def navigate_to(self, url: str, retries: int = MAX_RETRIES) -> bool:
        """Navigate to URL with retry logic."""
        for attempt in range(retries):
            try:
                logger.info(f"Navigating to: {url}")
                self.page.goto(url, wait_until='networkidle', timeout=NAVIGATION_TIMEOUT)
                random_delay()
                return True
            except PlaywrightTimeout:
                logger.warning(f"Timeout on attempt {attempt + 1}/{retries}")
                if attempt < retries - 1:
                    time.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    error_logger.error(f"Failed to navigate to {url} after {retries} attempts")
                    return False
            except Exception as e:
                error_logger.error(f"Navigation error: {str(e)}")
                if attempt < retries - 1:
                    time.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    return False
        return False

# ============================================================================
# FEEDBACK EXTRACTION
# ============================================================================

class FeedbackExtractor:
    """Extracts feedback data from pages."""

    def __init__(self, browser_manager: BrowserManager):
        self.browser = browser_manager
        self.page = browser_manager.page

    def get_total_pages(self) -> int:
        """Determine the total number of pages."""
        try:
            # Look for pagination elements
            pagination = self.page.query_selector('.pagination, .pager, [class*="pagination"]')
            if pagination:
                # Try to find the last page number
                page_links = self.page.query_selector_all('a[href*="page="], .page-link, [class*="page"]')
                page_numbers = []
                for link in page_links:
                    text = link.inner_text().strip()
                    if text.isdigit():
                        page_numbers.append(int(text))
                if page_numbers:
                    return max(page_numbers)

            # If no pagination found, assume single page
            return 1
        except Exception as e:
            logger.warning(f"Could not determine total pages: {e}")
            return 1

    def get_feedback_items_on_page(self) -> List[Dict[str, str]]:
        """Extract feedback items from current page."""
        feedback_items = []

        try:
            # Wait for content to load
            time.sleep(2)

            # Get page content
            content = self.page.content()
            soup = BeautifulSoup(content, 'lxml')

            # Try multiple selectors to find feedback items
            # This will need to be adjusted based on actual page structure
            selectors = [
                'div[class*="feedback"]',
                'div[class*="contribution"]',
                'article',
                'div[class*="item"]',
                'li[class*="feedback"]',
                'tr[class*="feedback"]'
            ]

            items = []
            for selector in selectors:
                items = soup.select(selector)
                if items:
                    logger.info(f"Found {len(items)} items using selector: {selector}")
                    break

            if not items:
                logger.warning("No feedback items found with standard selectors, trying alternative approach")
                # Try to find items by looking for feedback IDs in the page
                import re
                feedback_id_pattern = r'F\d{8,}'
                matches = re.findall(feedback_id_pattern, content)
                if matches:
                    logger.info(f"Found {len(set(matches))} feedback IDs in page")
                    for feedback_id in set(matches):
                        feedback_items.append({
                            'feedback_id': feedback_id,
                            'url': DETAIL_URL_TEMPLATE.format(feedback_id=feedback_id),
                            'title': '',
                            'preview_text': ''
                        })
                return feedback_items

            # Extract information from items
            for item in items:
                try:
                    # Try to find feedback ID
                    feedback_id = None

                    # Look in links
                    links = item.find_all('a', href=True)
                    for link in links:
                        href = link['href']
                        import re
                        match = re.search(r'F(\d{8,})', href)
                        if match:
                            feedback_id = 'F' + match.group(1)
                            break

                    # Look in text
                    if not feedback_id:
                        text = item.get_text()
                        import re
                        match = re.search(r'F\d{8,}', text)
                        if match:
                            feedback_id = match.group(0)

                    if feedback_id:
                        # Extract title
                        title = ''
                        title_elem = item.find(['h2', 'h3', 'h4', 'strong', 'b'])
                        if title_elem:
                            title = title_elem.get_text(strip=True)

                        # Extract preview text
                        preview_text = item.get_text(strip=True)[:200]

                        feedback_items.append({
                            'feedback_id': feedback_id,
                            'url': DETAIL_URL_TEMPLATE.format(feedback_id=feedback_id),
                            'title': title,
                            'preview_text': preview_text
                        })

                except Exception as e:
                    logger.warning(f"Error extracting item: {e}")
                    continue

            logger.info(f"Extracted {len(feedback_items)} feedback items from page")

        except Exception as e:
            error_logger.error(f"Error getting feedback items: {str(e)}")

        return feedback_items

    def extract_feedback_details(self, feedback_id: str, url: str) -> Optional[Dict]:
        """Extract detailed information from individual feedback page."""
        logger.info(f"Extracting details for {feedback_id}")

        for attempt in range(MAX_RETRIES):
            try:
                # Navigate to feedback detail page
                if not self.browser.navigate_to(url):
                    raise Exception("Failed to navigate to detail page")

                # Wait for content to load
                time.sleep(2)

                # Get page content
                content = self.page.content()
                soup = BeautifulSoup(content, 'lxml')

                # Extract details
                details = {
                    'feedback_id': feedback_id,
                    'url': url,
                    'title': '',
                    'organization': '',
                    'submission_date': '',
                    'feedback_text': '',
                    'has_pdf': False,
                    'pdf_filename': '',
                    'scraped_at': datetime.now().isoformat()
                }

                # Extract title
                title_selectors = ['h1', 'h2.title', 'div.page-header h1', '[class*="title"]']
                for selector in title_selectors:
                    title_elem = soup.select_one(selector)
                    if title_elem:
                        details['title'] = title_elem.get_text(strip=True)
                        break

                # Extract organization/author
                org_selectors = [
                    '[class*="organization"]',
                    '[class*="author"]',
                    '[class*="submitter"]',
                    'div:contains("Organisation")',
                    'dt:contains("Organisation") + dd',
                    'strong:contains("Organisation") + span'
                ]
                for selector in org_selectors:
                    try:
                        org_elem = soup.select_one(selector)
                        if org_elem:
                            details['organization'] = org_elem.get_text(strip=True)
                            break
                    except:
                        continue

                # Extract submission date
                date_selectors = [
                    '[class*="date"]',
                    'time',
                    '[datetime]',
                    'dt:contains("Date") + dd',
                    'strong:contains("Date") + span'
                ]
                for selector in date_selectors:
                    try:
                        date_elem = soup.select_one(selector)
                        if date_elem:
                            details['submission_date'] = date_elem.get_text(strip=True)
                            break
                    except:
                        continue

                # Extract feedback text
                text_selectors = [
                    '[class*="feedback"]',
                    '[class*="contribution"]',
                    '[class*="content"]',
                    'div.main-content',
                    'article',
                    'div[class*="text"]'
                ]

                feedback_text_parts = []
                for selector in text_selectors:
                    try:
                        text_elem = soup.select_one(selector)
                        if text_elem:
                            # Get all paragraphs within the element
                            paragraphs = text_elem.find_all(['p', 'div'], recursive=True)
                            for p in paragraphs:
                                text = p.get_text(strip=True)
                                if len(text) > 50:  # Only include substantial text
                                    feedback_text_parts.append(text)

                            if feedback_text_parts:
                                break
                    except:
                        continue

                # If no paragraphs found, get all text from main content area
                if not feedback_text_parts:
                    main_content = soup.select_one('main, #content, .main-content, article')
                    if main_content:
                        feedback_text_parts.append(main_content.get_text(strip=True))

                details['feedback_text'] = '\n\n'.join(feedback_text_parts)

                # Check for PDF attachments
                pdf_links = soup.find_all('a', href=lambda x: x and '.pdf' in x.lower())
                if pdf_links:
                    details['has_pdf'] = True
                    # Store all PDF links
                    details['pdf_links'] = []
                    for link in pdf_links:
                        pdf_url = link.get('href')
                        if not pdf_url.startswith('http'):
                            pdf_url = urljoin(url, pdf_url)
                        details['pdf_links'].append(pdf_url)

                logger.info(f"Successfully extracted details for {feedback_id}")
                return details

            except Exception as e:
                logger.warning(f"Attempt {attempt + 1}/{MAX_RETRIES} failed for {feedback_id}: {str(e)}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY * (attempt + 1))
                else:
                    error_logger.error(f"Failed to extract details for {feedback_id}: {str(e)}")
                    return None

        return None

# ============================================================================
# PDF DOWNLOAD
# ============================================================================

class PDFDownloader:
    """Handles PDF downloads."""

    def __init__(self):
        PDF_DIR.mkdir(parents=True, exist_ok=True)

    def download_pdf(self, url: str, feedback_id: str, index: int = 0) -> Optional[str]:
        """Download a PDF file."""
        try:
            import requests

            # Generate filename
            if index == 0:
                filename = f"{feedback_id}_feedback.pdf"
            else:
                filename = f"{feedback_id}_feedback_{index}.pdf"

            filepath = PDF_DIR / filename

            # Skip if already exists
            if filepath.exists():
                logger.info(f"PDF already exists: {filename}")
                return filename

            logger.info(f"Downloading PDF: {url}")

            # Download with retries
            for attempt in range(MAX_RETRIES):
                try:
                    headers = {
                        'User-Agent': UserAgent().random
                    }
                    response = requests.get(url, headers=headers, timeout=30)
                    response.raise_for_status()

                    # Save PDF
                    with open(filepath, 'wb') as f:
                        f.write(response.content)

                    logger.info(f"Successfully downloaded: {filename}")
                    return filename

                except requests.RequestException as e:
                    if attempt < MAX_RETRIES - 1:
                        logger.warning(f"Download attempt {attempt + 1} failed, retrying...")
                        time.sleep(RETRY_DELAY * (attempt + 1))
                    else:
                        raise

        except Exception as e:
            error_logger.error(f"Failed to download PDF from {url}: {str(e)}")
            return None

    def download_pdfs_for_feedback(self, feedback_data: Dict) -> List[str]:
        """Download all PDFs for a feedback item."""
        downloaded_files = []

        if not feedback_data.get('has_pdf'):
            return downloaded_files

        pdf_links = feedback_data.get('pdf_links', [])
        for i, pdf_url in enumerate(pdf_links):
            filename = self.download_pdf(pdf_url, feedback_data['feedback_id'], i)
            if filename:
                downloaded_files.append(filename)
            random_delay()

        return downloaded_files

# ============================================================================
# MAIN SCRAPER
# ============================================================================

class CBamFeedbackScraper:
    """Main scraper class."""

    def __init__(self, start_page: int = 1, max_pages: Optional[int] = None, headless: bool = True):
        self.start_page = start_page
        self.max_pages = max_pages
        self.headless = headless
        self.all_feedback = []
        self.stats = {
            'total_feedback': 0,
            'total_pdfs': 0,
            'errors': 0,
            'start_time': datetime.now(),
            'end_time': None
        }

    def run(self):
        """Run the scraper."""
        logger.info("=" * 70)
        logger.info("Starting EU CBAM Feedback Scraper")
        logger.info("=" * 70)
        logger.info(f"Start page: {self.start_page}")
        logger.info(f"Max pages: {self.max_pages or 'All'}")
        logger.info(f"Headless mode: {self.headless}")

        # Load checkpoint if exists
        checkpoint = load_checkpoint()
        if checkpoint and self.start_page == 1:
            logger.info(f"Found checkpoint: {checkpoint}")
            response = input("Resume from checkpoint? (y/n): ")
            if response.lower() == 'y':
                self.start_page = checkpoint.get('last_page', 1) + 1
                # Load existing data
                if CSV_FILE.exists():
                    df = pd.read_csv(CSV_FILE)
                    self.all_feedback = df.to_dict('records')
                    logger.info(f"Loaded {len(self.all_feedback)} existing feedback items")

        try:
            with BrowserManager(headless=self.headless) as browser:
                # Navigate to main feedback page
                if not browser.navigate_to(FEEDBACK_LIST_URL):
                    logger.error("Failed to load main feedback page")
                    return

                # Initialize extractors
                extractor = FeedbackExtractor(browser)
                pdf_downloader = PDFDownloader()

                # Scrape feedback list pages
                current_page = self.start_page
                total_pages = self.max_pages or 100  # Will be updated

                while True:
                    # Check if we've reached max pages
                    if self.max_pages and current_page > self.start_page + self.max_pages - 1:
                        logger.info(f"Reached max pages limit ({self.max_pages})")
                        break

                    logger.info("=" * 70)
                    logger.info(f"Processing page {current_page}")
                    logger.info("=" * 70)

                    # Get feedback items on current page
                    feedback_items = extractor.get_feedback_items_on_page()

                    if not feedback_items:
                        logger.warning(f"No feedback items found on page {current_page}")
                        # Try to check if there's a next page
                        try:
                            next_button = browser.page.query_selector('a:has-text("Next"), a[class*="next"], button:has-text("Next")')
                            if not next_button or next_button.is_disabled():
                                logger.info("No more pages available")
                                break
                        except:
                            logger.info("Could not find next page, assuming end")
                            break

                    # Process each feedback item
                    for idx, item in enumerate(feedback_items, 1):
                        feedback_id = item['feedback_id']

                        # Check if already processed
                        if any(f['feedback_id'] == feedback_id for f in self.all_feedback):
                            logger.info(f"Skipping already processed: {feedback_id}")
                            continue

                        logger.info(f"Processing {idx}/{len(feedback_items)}: {feedback_id}")

                        try:
                            # Extract detailed information
                            details = extractor.extract_feedback_details(
                                feedback_id,
                                item['url']
                            )

                            if details:
                                # Download PDFs
                                pdf_filenames = pdf_downloader.download_pdfs_for_feedback(details)
                                details['pdf_filename'] = ', '.join(pdf_filenames) if pdf_filenames else ''

                                self.all_feedback.append(details)
                                self.stats['total_feedback'] += 1
                                self.stats['total_pdfs'] += len(pdf_filenames)

                                logger.info(f"Successfully processed {feedback_id}")
                            else:
                                self.stats['errors'] += 1
                                error_logger.error(f"Failed to extract details for {feedback_id}")

                        except Exception as e:
                            self.stats['errors'] += 1
                            error_logger.error(f"Error processing {feedback_id}: {str(e)}")

                        # Save progress periodically
                        if len(self.all_feedback) % 5 == 0:
                            self.save_data()

                    # Save checkpoint
                    save_checkpoint({
                        'last_page': current_page,
                        'total_feedback': len(self.all_feedback),
                        'timestamp': datetime.now().isoformat()
                    })

                    # Try to navigate to next page
                    try:
                        next_button = browser.page.query_selector('a:has-text("Next"), a[class*="next"], button:has-text("Next")')
                        if next_button and not next_button.is_disabled():
                            logger.info("Navigating to next page...")
                            next_button.click()
                            time.sleep(3)  # Wait for page load
                            current_page += 1
                        else:
                            logger.info("No more pages available")
                            break
                    except Exception as e:
                        logger.info(f"Could not navigate to next page: {e}")
                        break

            # Final save
            self.save_data()
            clear_checkpoint()

            # Generate summary
            self.stats['end_time'] = datetime.now()
            self.generate_summary()

            logger.info("=" * 70)
            logger.info("Scraping completed successfully!")
            logger.info("=" * 70)

        except KeyboardInterrupt:
            logger.info("\nScraping interrupted by user")
            self.save_data()
            logger.info("Progress saved. You can resume later.")

        except Exception as e:
            error_logger.error(f"Fatal error: {str(e)}")
            self.save_data()
            raise

    def save_data(self):
        """Save collected data to CSV and JSON."""
        if not self.all_feedback:
            logger.info("No data to save")
            return

        try:
            # Save to CSV
            df = pd.DataFrame(self.all_feedback)
            df.to_csv(CSV_FILE, index=False)
            logger.info(f"Saved {len(self.all_feedback)} items to {CSV_FILE}")

            # Save to JSON
            with open(JSON_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.all_feedback, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved to {JSON_FILE}")

        except Exception as e:
            error_logger.error(f"Error saving data: {str(e)}")

    def generate_summary(self):
        """Generate a summary report."""
        duration = self.stats['end_time'] - self.stats['start_time']

        summary = f"""
{'=' * 70}
EU CBAM FEEDBACK SCRAPER - SUMMARY REPORT
{'=' * 70}

Execution Time:
  Start: {self.stats['start_time'].strftime('%Y-%m-%d %H:%M:%S')}
  End: {self.stats['end_time'].strftime('%Y-%m-%d %H:%M:%S')}
  Duration: {duration}

Results:
  Total feedback items scraped: {self.stats['total_feedback']}
  Total PDFs downloaded: {self.stats['total_pdfs']}
  Errors encountered: {self.stats['errors']}

Output Files:
  CSV: {CSV_FILE}
  JSON: {JSON_FILE}
  PDFs: {PDF_DIR}/
  Log: {LOG_FILE}
  Error Log: {ERROR_LOG_FILE}

{'=' * 70}
"""

        # Print to console
        print(summary)

        # Save to file
        with open(SUMMARY_FILE, 'w') as f:
            f.write(summary)

        logger.info(f"Summary saved to {SUMMARY_FILE}")

# ============================================================================
# COMMAND LINE INTERFACE
# ============================================================================

def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='EU CBAM Feedback Portal Web Scraper',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Full scrape
  python scraper.py

  # Test mode (first 2 pages only)
  python scraper.py --max-pages 2

  # Resume from page 5
  python scraper.py --start-page 5

  # Run with visible browser (for debugging)
  python scraper.py --no-headless --max-pages 1
        """
    )

    parser.add_argument(
        '--start-page',
        type=int,
        default=1,
        help='Page number to start from (default: 1)'
    )

    parser.add_argument(
        '--max-pages',
        type=int,
        default=None,
        help='Maximum number of pages to scrape (default: all)'
    )

    parser.add_argument(
        '--no-headless',
        action='store_true',
        help='Run browser in visible mode (for debugging)'
    )

    args = parser.parse_args()

    # Run scraper
    scraper = CBamFeedbackScraper(
        start_page=args.start_page,
        max_pages=args.max_pages,
        headless=not args.no_headless
    )

    scraper.run()

if __name__ == '__main__':
    main()
