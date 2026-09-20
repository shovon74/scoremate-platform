"""
1_explore_api.py — Deep API Exploration for Cambridge IELTS 19 Reading
=======================================================================
Opens a VISIBLE browser (headless=False) to pass Cloudflare.
Navigates to each of the 3 parts of each of the 4 tests in book 19.
Captures all API calls and saves the raw JSON response bodies.

URL pattern: /ielts/practice/academic/19/{test_num}/reading/{part_num}

Usage:
    cd /Users/shib.bose/Desktop/ScoreMate
    source venv/bin/activate
    python scripts/jumpinto_scraper/1_explore_api.py
"""

import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

# ── Config ────────────────────────────────────────────────────────────────
AUTH_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJpc3MiOiJodHRwczovL3d3dy5qdW1waW50by5jb20iLCJzdWIiOiI5T2Jxc2JhSUZaSHQyNjA4"
    "MjFCRCIsImlhdCI6MTc4ODgxMzYwOCwiZXhwIjoxODIwMzQ5NjA4LCJqdGkiOiI4NDY0M2ViOS03"
    "ZGMzLTRjODgtYjAzMC0xODFiMjQ4YmNjZWIifQ.7DD76i1S8vwkOpcZS8dxeHYqZ2v0NAugxR8EM3WWph4"
)
BASE_URL   = "https://www.jumpinto.com"
OUTPUT_DIR = Path(__file__).parent / "output" / "api_responses"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

AUTH_COOKIE = {
    "name":     "assessment_access_token",
    "value":    AUTH_TOKEN,
    "domain":   "www.jumpinto.com",
    "path":     "/",
    "httpOnly": True,
    "secure":   True,
    "sameSite": "Strict",
}

# Cambridge IELTS 19 Academic: 4 tests × 3 parts = 12 pages
# (but we'll also do test 5-10 if book 19 has more)
BOOK = "19"
TESTS = [1, 2, 3, 4]  # Cambridge 19 has 4 tests
PARTS = [1, 2, 3]     # 3 passages per test


def main():
    print("=" * 60)
    print(f"Jumpinto API Explorer — Cambridge IELTS {BOOK} Academic")
    print("=" * 60)
    print("⚠️  Browser window will open. Do NOT close it.")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/127.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1440, "height": 900},
        )
        ctx.add_cookies([AUTH_COOKIE])
        page = ctx.new_page()

        # ── First: navigate to home to establish session/cookies ──────────
        print("\n→ Warming up session on home page...")
        captured = {}

        def on_response(response):
            url = response.url
            if "jumpinto.com/api" in url and response.status < 400:
                try:
                    ct = response.headers.get("content-type", "")
                    if "json" in ct:
                        body = response.json()
                        captured[url] = body
                        print(f"  📡 {url}")
                except Exception:
                    pass

        page.on("response", on_response)
        page.goto(f"{BASE_URL}/ielts/practice/home", wait_until="networkidle", timeout=30000)
        time.sleep(2)

        current = page.url
        if "login" in current or "challenge" in current:
            print(f"⚠️  Landed on: {current}")
            print("   Waiting up to 45s for manual login/Cloudflare pass...")
            try:
                page.wait_for_url("**/ielts/practice/**", timeout=45000)
            except Exception:
                print(f"   Still at: {page.url} — trying to continue anyway")

        print(f"   ✓  Session established at: {page.url}")

        # ── Now explore each test/part ────────────────────────────────────
        all_data = {}

        for test_num in TESTS:
            for part_num in PARTS:
                key = f"book{BOOK}_test{test_num}_part{part_num}"
                url = f"{BASE_URL}/ielts/practice/academic/{BOOK}/{test_num}/reading/{part_num}"
                print(f"\n→ [{key}] {url}")

                part_captured = {}

                def on_response_part(response, _pk=key, _pc=part_captured):
                    r_url = response.url
                    if "jumpinto.com/api" in r_url and response.status < 400:
                        try:
                            ct = response.headers.get("content-type", "")
                            if "json" in ct:
                                body = response.json()
                                _pc[r_url] = body
                                print(f"    📡 {r_url}")
                        except Exception:
                            pass

                page.on("response", on_response_part)

                try:
                    page.goto(url, wait_until="networkidle", timeout=20000)
                    time.sleep(3)
                    current_url = page.url
                    print(f"   URL after nav: {current_url}")

                    if "login" in current_url or "challenge" in current_url:
                        print(f"   ⚠️  Redirected — skipping this page")
                        page.remove_listener("response", on_response_part)
                        continue

                    # Also grab the DOM text
                    dom_text = page.inner_text("body")

                    # Save screenshot for visual inspection
                    ss_path = str(OUTPUT_DIR / f"{key}.png")
                    page.screenshot(path=ss_path)
                    print(f"   📸 Screenshot: {ss_path}")

                    all_data[key] = {
                        "url":      current_url,
                        "api_calls": part_captured,
                        "dom_text_sample": dom_text[:3000],
                    }

                    # Save raw API data
                    out_path = OUTPUT_DIR / f"{key}.json"
                    out_path.write_text(
                        json.dumps({"url": current_url, "api_calls": part_captured}, indent=2),
                        encoding="utf-8"
                    )
                    print(f"   💾 Saved → {out_path.name}  ({len(part_captured)} API calls)")

                except Exception as e:
                    print(f"   ❌  Error: {e}")

                page.remove_listener("response", on_response_part)

        # ── Summary ───────────────────────────────────────────────────────
        summary_path = OUTPUT_DIR / "summary.json"
        summary = {}
        for key, data in all_data.items():
            summary[key] = {
                "url": data["url"],
                "api_calls": list(data["api_calls"].keys()),
            }
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        print("\n" + "=" * 60)
        print(f"✓  Exploration complete. {len(all_data)} pages captured.")
        print(f"   Output: {OUTPUT_DIR}")
        print("=" * 60)

        browser.close()


if __name__ == "__main__":
    main()
