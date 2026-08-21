"""
0_list_tests.py — Engnovate Cambridge Reading Test URL Crawler (requests-based)
==============================================================================
Crawls the Engnovate reading test index and finds all
Cambridge IELTS 14-20 Academic Reading test URLs.

Output: scripts/engnovate_scraper/output/test_list.json

Usage:
    cd /Users/shib.bose/Desktop/ScoreMate
    source venv/bin/activate
    python scripts/engnovate_scraper/0_list_tests.py
"""
import json
import re
import requests
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / "output"
LISTING_BASE_URL = "https://engnovate.com/ielts-reading-tests/"

# Pattern to match: /cambridge-ielts-14-academic-reading-test-1/ (no trailing questions)
SLUG_PATTERN = re.compile(
    r'/cambridge-ielts-(1[4-9]|20)-academic-reading-test-(\d+)/?$',
    re.IGNORECASE
)

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

def run():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    found = {}

    page_num = 1
    session = requests.Session()
    session.headers.update({"User-Agent": UA})

    while True:
        # Use the specific category filter to isolate Cambridge Academic tests
        current_url = f"{LISTING_BASE_URL}?category_type=cambridge-academic&paged_full={page_num}"
        print(f"📄  Page {page_num}: {current_url}")
        
        try:
            response = session.get(current_url, timeout=15)
            if response.status_code != 200:
                print(f"⚠️  Stopped: Page {page_num} returned status {response.status_code}")
                break
        except Exception as e:
            print(f"❌  Error fetching page {page_num}: {e}")
            break

        html = response.text
        
        # Find all hrefs on the page
        hrefs = re.findall(r'href=["\']([^"\']+)["\']', html)
        
        page_matches = 0
        for href in hrefs:
            # Clean URL: strip query params and trailing slash for matching
            clean_url = href.split("?")[0].rstrip("/")
            m = SLUG_PATTERN.search(clean_url)
            if not m:
                continue
                
            book_num = int(m.group(1))
            test_num = int(m.group(2))
            
            # Reconstruct clean test slug
            slug = f"cambridge-ielts-{book_num}-academic-reading-test-{test_num}"
            full_url = clean_url + "/"

            if slug not in found:
                title = f"Cambridge IELTS {book_num} Academic Reading Test {test_num}"
                found[slug] = {
                    "url"      : full_url,
                    "slug"     : slug,
                    "title"    : title,
                    "book_num" : book_num,
                    "test_num" : test_num,
                }
                page_matches += 1

        print(f"  Found {page_matches} new Cambridge 14-20 Academic Reading tests on this page.")
        
        # If we didn't find any matches on this page, we've gone past the range (e.g. Cambridge 13 and below)
        if page_matches == 0:
            print("  No new matching tests found on this page. Stopping crawl.")
            break
            
        page_num += 1
        if page_num > 20:   # safety limit
            break

    # Sort: descending book number, ascending test number
    tests = sorted(
        found.values(),
        key=lambda x: (-x["book_num"], x["test_num"])
    )

    out_path = OUTPUT_DIR / "test_list.json"
    out_path.write_text(json.dumps(tests, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n{'='*60}")
    print(f"✅  Found {len(tests)} Cambridge 14-20 Academic Reading tests")
    print(f"{'='*60}")
    for t in tests:
        print(f"  Book {t['book_num']} Test {t['test_num']:>2}: {t['url']}")
    print(f"\n💾  Saved → {out_path}")

if __name__ == "__main__":
    run()
