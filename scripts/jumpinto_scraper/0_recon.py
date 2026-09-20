"""
0_recon.py — Jumpinto.com Reconnaissance Script
================================================
Opens a VISIBLE browser (headless=False) so Cloudflare clears the session.
Sets the auth cookie at the Playwright context level (properly handles httpOnly).
Navigates the practice home page, captures:
  - Available test list
  - Network API calls
  - DOM structure of a sample test page
Saves findings to output/recon.json and output/recon_dom.html

Usage:
    cd /Users/shib.bose/Desktop/ScoreMate
    source venv/bin/activate
    python scripts/jumpinto_scraper/0_recon.py
"""

import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, Page, Route, Request

# ── Config ────────────────────────────────────────────────────────────────
AUTH_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJpc3MiOiJodHRwczovL3d3dy5qdW1waW50by5jb20iLCJzdWIiOiI5T2Jxc2JhSUZaSHQyNjA4"
    "MjFCRCIsImlhdCI6MTc4ODgxMzYwOCwiZXhwIjoxODIwMzQ5NjA4LCJqdGkiOiI4NDY0M2ViOS03"
    "ZGMzLTRjODgtYjAzMC0xODFiMjQ4YmNjZWIifQ.7DD76i1S8vwkOpcZS8dxeHYqZ2v0NAugxR8EM3WWph4"
)
BASE_URL   = "https://www.jumpinto.com"
HOME_URL   = f"{BASE_URL}/ielts/practice/home"
OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Cookie definition ─────────────────────────────────────────────────────
AUTH_COOKIE = {
    "name":     "assessment_access_token",
    "value":    AUTH_TOKEN,
    "domain":   "www.jumpinto.com",
    "path":     "/",
    "httpOnly": True,
    "secure":   True,
    "sameSite": "Strict",
}

captured_requests = []

def capture_response(response):
    """Intercept JSON responses from jumpinto API calls."""
    url = response.url
    if "jumpinto.com" in url and response.status < 400:
        try:
            ct = response.headers.get("content-type", "")
            if "json" in ct:
                body = response.json()
                captured_requests.append({
                    "url":    url,
                    "status": response.status,
                    "body":   body,
                })
                print(f"  📡 API: {url}")
        except Exception:
            pass


def main():
    print("=" * 60)
    print("Jumpinto.com Reconnaissance")
    print("=" * 60)
    print("⚠️  A browser window will open — do NOT close it.")
    print("    If you see a Cloudflare challenge, tick the checkbox.")
    print("=" * 60)

    with sync_playwright() as p:
        # Launch visible browser (not headless) so Cloudflare doesn't block
        browser = p.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )

        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/127.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1440, "height": 900},
        )

        # ── Set auth cookie BEFORE navigation ─────────────────────────────
        ctx.add_cookies([AUTH_COOKIE])
        print("✓  Auth cookie injected")

        page = ctx.new_page()
        page.on("response", capture_response)

        # ── Navigate to the practice home ─────────────────────────────────
        print(f"\n→ Navigating to {HOME_URL}")
        page.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)

        # Check if we hit Cloudflare
        current_url = page.url
        if "login" in current_url or "challenge" in current_url:
            print(f"⚠️  Landed on: {current_url}")
            print("   Waiting up to 30s for Cloudflare / login resolution...")
            try:
                page.wait_for_url("**/ielts/practice/**", timeout=30000)
                print("✓  Cloudflare cleared!")
            except Exception:
                print("❌  Still not on practice page. Check browser window.")
                print("   Current URL:", page.url)
                time.sleep(5)

        print(f"   Current URL: {page.url}")

        # Wait for content to load
        time.sleep(3)

        # ── Capture home page DOM ─────────────────────────────────────────
        dom_html = page.content()
        (OUTPUT_DIR / "home_dom.html").write_text(dom_html, encoding="utf-8")
        print(f"✓  Home DOM saved ({len(dom_html):,} bytes)")

        # ── Screenshot ────────────────────────────────────────────────────
        page.screenshot(path=str(OUTPUT_DIR / "home_screenshot.png"), full_page=True)
        print("✓  Home screenshot saved")

        # ── Look for test links ───────────────────────────────────────────
        print("\n→ Looking for test links / list...")
        # Try to find links that look like individual reading tests
        links = page.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => ({href: e.href, text: e.innerText.trim()}))"
        )
        test_links = [
            l for l in links
            if "reading" in l["href"].lower() or "test" in l["href"].lower()
            or "ielts" in l["href"].lower()
        ]
        print(f"   Found {len(test_links)} test-like links:")
        for l in test_links[:20]:
            print(f"   • {l['text'][:60]!r}  →  {l['href']}")

        # ── Save all captured API calls ───────────────────────────────────
        recon = {
            "home_url":       page.url,
            "test_links":     test_links,
            "api_calls":      captured_requests,
        }
        (OUTPUT_DIR / "recon.json").write_text(
            json.dumps(recon, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"\n✓  Recon data saved → {OUTPUT_DIR}/recon.json")
        print(f"   API calls captured: {len(captured_requests)}")

        # ── If we found test links, open the first one ────────────────────
        if test_links:
            first = test_links[0]
            print(f"\n→ Opening first test: {first['href']}")
            captured_requests.clear()
            page.goto(first["href"], wait_until="domcontentloaded", timeout=20000)
            time.sleep(4)

            test_dom = page.content()
            (OUTPUT_DIR / "test1_dom.html").write_text(test_dom, encoding="utf-8")
            page.screenshot(path=str(OUTPUT_DIR / "test1_screenshot.png"), full_page=True)

            # Save API calls for the test page
            recon["test1_url"]       = page.url
            recon["test1_api_calls"] = list(captured_requests)
            (OUTPUT_DIR / "recon.json").write_text(
                json.dumps(recon, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(f"   Test page DOM saved ({len(test_dom):,} bytes)")
            print(f"   API calls on test page: {len(captured_requests)}")

        print("\n" + "=" * 60)
        print("Recon complete. Outputs in:", OUTPUT_DIR)
        print("=" * 60)
        print("Press Ctrl+C or close browser to exit.")

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass

        browser.close()


if __name__ == "__main__":
    main()
