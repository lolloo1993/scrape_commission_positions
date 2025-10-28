# EU CBAM Feedback Portal Web Scraper

A robust Python web scraper for extracting public feedback submissions from the European Union's Carbon Border Adjustment Mechanism (CBAM) consultation portal.

## Overview

This scraper automatically collects all publicly available feedback submissions, including:
- Feedback text and metadata
- Submission details (organization, date, etc.)
- Attached PDF documents
- Complete pagination handling

## Features

- **Headless Browser Support**: Uses Playwright for JavaScript-rendered content
- **Robust Error Handling**: Automatic retries with exponential backoff
- **Progress Tracking**: Real-time progress updates and checkpoint system
- **Resume Capability**: Resume interrupted scraping sessions
- **Rate Limiting**: Respectful delays between requests (1.5-3 seconds)
- **Comprehensive Logging**: Detailed logs for both successful operations and errors
- **Multiple Output Formats**: CSV and JSON export
- **PDF Downloads**: Automatic downloading and organization of PDF attachments
- **Flexible Configuration**: Command-line arguments for customization

## Requirements

- Python 3.8 or higher
- Internet connection
- Sufficient disk space for PDFs

## Installation

1. Clone or download this repository

2. Install Python dependencies:
```bash
pip install -r requirements.txt
```

3. Install Playwright browsers:
```bash
playwright install chromium
```

## Usage

### Basic Usage

Run the scraper to collect all feedback:
```bash
python scraper.py
```

### Testing Mode

Scrape only the first 2 pages (for testing):
```bash
python scraper.py --max-pages 2
```

### Resume from Specific Page

Start scraping from page 5:
```bash
python scraper.py --start-page 5
```

### Debug Mode (Visible Browser)

Run with visible browser window for debugging:
```bash
python scraper.py --no-headless --max-pages 1
```

### Command-Line Arguments

| Argument | Description | Default |
|----------|-------------|---------|
| `--start-page N` | Start from page N | 1 |
| `--max-pages N` | Scrape only N pages | All pages |
| `--no-headless` | Show browser window | Hidden |

## Output

### File Structure

After running, the following files and directories are created:

```
output/
├── feedback_data.csv          # All data in CSV format
├── feedback_data.json         # All data in JSON format
├── scraping_log.txt          # Detailed execution log
├── scraping_errors.log       # Error log
├── summary_report.txt        # Final statistics
├── pdfs/                     # Downloaded PDF files
│   ├── F33070489_feedback.pdf
│   └── ...
└── checkpoints/              # Resume points
    └── checkpoint.json
```

### Data Format

#### CSV/JSON Fields

| Field | Description |
|-------|-------------|
| `feedback_id` | Unique ID (e.g., F33070489) |
| `url` | Individual feedback page URL |
| `title` | Feedback title/subject |
| `organization` | Submitting organization/individual |
| `submission_date` | Date of submission |
| `feedback_text` | Full feedback content |
| `has_pdf` | Boolean indicating PDF attachment |
| `pdf_filename` | Name(s) of downloaded PDF(s) |
| `scraped_at` | Timestamp of data extraction |

#### Example JSON Entry

```json
{
  "feedback_id": "F33070489",
  "url": "https://ec.europa.eu/info/law/better-regulation/...",
  "title": "Comments on CBAM Methodology",
  "organization": "European Steel Association",
  "submission_date": "2024-01-15",
  "feedback_text": "Full feedback text here...",
  "has_pdf": true,
  "pdf_filename": "F33070489_feedback.pdf",
  "scraped_at": "2025-10-28T12:34:56"
}
```

## Features in Detail

### Checkpoint and Resume

The scraper automatically saves checkpoints every few items. If interrupted:

1. Restart with the same command
2. You'll be prompted to resume from the checkpoint
3. Already-scraped data will be preserved

### Error Handling

- **Network errors**: Automatic retry up to 3 times with exponential backoff
- **Missing elements**: Graceful handling with warnings
- **Timeouts**: Configurable timeouts with fallback
- **Individual failures**: Continue scraping even if some items fail

All errors are logged to `output/scraping_errors.log`

### Rate Limiting

The scraper includes built-in delays:
- Random delay between 1.5-3 seconds between requests
- Additional delays after retries
- Configurable timeouts for page loads

This ensures respectful scraping that doesn't overload the server.

### Progress Tracking

During execution, you'll see real-time updates:
```
Processing page 3
Processing 1/25: F33070489
Successfully processed F33070489
...
```

## Configuration

### Adjusting Delays

Edit the configuration section in `scraper.py`:

```python
MIN_DELAY = 1.5      # Minimum delay (seconds)
MAX_DELAY = 3.0      # Maximum delay (seconds)
MAX_RETRIES = 3      # Retry attempts
```

### Timeout Settings

```python
PAGE_LOAD_TIMEOUT = 30000      # Page load (milliseconds)
NAVIGATION_TIMEOUT = 30000     # Navigation (milliseconds)
```

## Troubleshooting

### Browser Installation Issues

If Playwright browsers aren't installed:
```bash
playwright install chromium
```

### Missing Dependencies

Reinstall requirements:
```bash
pip install -r requirements.txt --force-reinstall
```

### Network Errors

The scraper includes retry logic, but if you experience persistent network issues:
1. Check your internet connection
2. Try increasing timeouts in the configuration
3. Use `--start-page` to resume from where it failed

### No Items Found

If the scraper reports no feedback items:
1. Run with `--no-headless` to see the browser
2. Check if the website structure has changed
3. Verify the URL is accessible
4. Check `scraping_errors.log` for details

### Permission Errors

Ensure you have write permissions in the current directory for creating the `output/` folder.

## Ethical Considerations

This scraper is designed for collecting **publicly available** data from a government consultation portal. Please ensure you:

- Use the data responsibly and in accordance with applicable laws
- Respect the server by not modifying delay settings to be more aggressive
- Comply with the EU website's terms of service
- Consider the privacy of individuals who submitted feedback

## Best Practices

1. **Test First**: Always run with `--max-pages 2` first to verify functionality
2. **Check Logs**: Review logs regularly during long scraping sessions
3. **Backup Data**: Copy the `output/` directory periodically for important scrapes
4. **Resume Capability**: Don't delete checkpoint files if you might need to resume
5. **Network Stability**: Run from a stable network connection for large scrapes

## Performance

- **Speed**: Approximately 2-4 seconds per feedback item (including delays)
- **Memory**: Minimal memory usage (< 200MB typical)
- **Disk Space**: Depends on number and size of PDFs

Estimated time for 100 feedback items: 5-10 minutes

## Logging

### Main Log (`scraping_log.txt`)
Contains all operations:
- Browser startup/shutdown
- Navigation events
- Extraction progress
- Save operations

### Error Log (`scraping_errors.log`)
Contains only errors:
- Failed extractions
- Network errors
- Parsing failures

### Summary Report (`summary_report.txt`)
Final statistics:
- Total items scraped
- PDFs downloaded
- Errors encountered
- Execution time

## Contributing

To modify or extend the scraper:

1. **Add new selectors**: Edit the `FeedbackExtractor` class
2. **Change output format**: Modify the `save_data()` method
3. **Add new fields**: Update the extraction logic in `extract_feedback_details()`

## License

This scraper is provided as-is for educational and research purposes.

## Support

For issues or questions:
1. Check the troubleshooting section
2. Review log files in `output/`
3. Run in non-headless mode for debugging

## Version History

- **1.0.0** - Initial release with all core features

## Technical Details

### Architecture

- **BrowserManager**: Handles Playwright browser lifecycle
- **FeedbackExtractor**: Extracts data from pages
- **PDFDownloader**: Manages PDF downloads
- **CBamFeedbackScraper**: Main orchestration class

### Dependencies

- `playwright`: Browser automation
- `beautifulsoup4`: HTML parsing
- `pandas`: Data manipulation
- `requests`: PDF downloads
- `fake-useragent`: User agent rotation

## Examples

### Example 1: Quick Test
```bash
# Scrape just 1 page to verify everything works
python scraper.py --max-pages 1 --no-headless
```

### Example 2: Production Run
```bash
# Full scrape with all defaults
python scraper.py
```

### Example 3: Resume After Interruption
```bash
# If interrupted, restart and choose 'y' when prompted
python scraper.py
```

### Example 4: Partial Scrape
```bash
# Scrape pages 10-20
python scraper.py --start-page 10 --max-pages 10
```

## FAQ

**Q: How long does a full scrape take?**
A: Depends on the number of feedback items. Estimate 3-5 seconds per item.

**Q: Can I run this on a schedule?**
A: Yes, but be mindful of server load. Consider running weekly or monthly.

**Q: What if the website structure changes?**
A: You may need to update the CSS selectors in the `FeedbackExtractor` class.

**Q: Is this legal?**
A: This collects publicly available data, but always review the website's terms of service.

**Q: Can I scrape other EU consultation pages?**
A: Yes, but you'll need to modify the URLs and possibly the selectors.

## Acknowledgments

Built for transparent access to public consultation data on EU climate policy.
