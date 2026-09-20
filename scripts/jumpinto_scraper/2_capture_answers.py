"""
2_capture_answers.py — Capture Answers via Mock Test Submit Flow
================================================================
For each reading part of Cambridge IELTS 19:
  1. Navigate to the page (Mock Test mode is default)
  2. Auto-fill all answer fields with a dummy value
  3. Click the Submit/Paper-plane button
  4. Capture the POST response which includes correct answers
  5. Save the full answer data

URL: /ielts/practice/academic/19/{test}/reading/{part}

Usage:
    cd /Users/shib.bose/Desktop/ScoreMate
    source venv/bin/activate
    python scripts/jumpinto_scraper/2_capture_answers.py
"""

import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

AUTH_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJpc3MiOiJodHRwczovL3d3dy5qdW1waW50by5jb20iLCJzdWIiOiI5T2Jxc2JhSUZaSHQyNjA4"
    "MjFCRCIsImlhdCI6MTc4ODgxMzYwOCwiZXhwIjoxODIwMzQ5NjA4LCJqdGkiOiI4NDY0M2ViOS03"
    "ZGMzLTRjODgtYjAzMC0xODFiMjQ4YmNjZWIifQ.7DD76i1S8vwkOpcZS8dxeHYqZ2v0NAugxR8EM3WWph4"
)
BASE_URL   = "https://www.jumpinto.com"
OUTPUT_DIR = Path(__file__).parent / "output" / "answers"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

AUTH_COOKIE = {
    "name": "assessment_access_token", "value": AUTH_TOKEN,
    "domain": "www.jumpinto.com", "path": "/",
    "httpOnly": True, "secure": True, "sameSite": "Strict",
}

BOOK  = "19"
TESTS = [1, 2, 3, 4]
PARTS = [1, 2, 3]


def capture_part(page, test_num, part_num):
    key = f"book{BOOK}_test{test_num}_part{part_num}"
    url = f"{BASE_URL}/ielts/practice/academic/{BOOK}/{test_num}/reading/{part_num}"
    print(f"\n→ [{key}] {url}")

    post_responses = {}
    detail_responses = {}

    def on_response(response):
        r_url = response.url
        if "jumpinto.com/api" in r_url and response.status < 400:
            try:
                ct = response.headers.get("content-type", "")
                if "json" in ct:
                    body = response.json()
                    # Capture submit POST responses
                    if "submit" in r_url or "check" in r_url or "answer-detail" in r_url:
                        post_responses[r_url] = body
                        print(f"   🎯 POST/answer: {r_url.split('?')[0].split('/')[-1]}")
                    # Also capture ALL responses after submit for inspection
                    if "get-my-answer" in r_url:
                        detail_responses[r_url] = body
            except Exception:
                pass

    page.on("response", on_response)

    try:
        page.goto(url, wait_until="networkidle", timeout=20000)
        time.sleep(2)

        if "login" in page.url or "challenge" in page.url:
            print(f"   ⚠️  Redirected to {page.url} — skipping")
            page.remove_listener("response", on_response)
            return None

        print(f"   ✓  Loaded: {page.url}")

        # --- Fill in all input fields with dummy answers ---
        # Fill text inputs (for fill-in-the-blank questions)
        inputs = page.query_selector_all('input[type="text"], input:not([type])')
        for inp in inputs:
            try:
                inp.fill("test")
            except Exception:
                pass

        # Click radio buttons (TRUE/FALSE/NOT GIVEN, YES/NO/NOT GIVEN, MCQ)
        radios = page.query_selector_all('input[type="radio"]')
        # Group by name and click first of each group
        seen_names = set()
        for radio in radios:
            name = radio.get_attribute("name") or ""
            if name not in seen_names:
                try:
                    radio.click()
                    seen_names.add(name)
                except Exception:
                    pass

        # Click checkboxes (for multi-select questions, click first 2)
        checkboxes_by_group = {}
        checkboxes = page.query_selector_all('input[type="checkbox"]')
        for cb in checkboxes:
            name = cb.get_attribute("name") or cb.get_attribute("data-group") or "default"
            if name not in checkboxes_by_group:
                checkboxes_by_group[name] = []
            checkboxes_by_group[name].append(cb)
        for name, cbs in checkboxes_by_group.items():
            for cb in cbs[:2]:
                try:
                    cb.click()
                except Exception:
                    pass

        # Fill select dropdowns
        selects = page.query_selector_all('select')
        for sel in selects:
            try:
                options = sel.query_selector_all('option')
                if len(options) > 1:
                    options[1].evaluate("el => el.selected = true")
            except Exception:
                pass

        print(f"   ✓  Filled {len(inputs)} inputs, {len(seen_names)} radio groups, {len(checkboxes_by_group)} checkbox groups")

        # --- Find and click the Submit button ---
        # User says: hover on paper-plane icon → submit button appears
        # Try multiple selectors
        submit_clicked = False

        # Try: paper plane / submit icon button
        for sel in [
            'button[aria-label*="submit" i]',
            'button[title*="submit" i]',
            '[class*="submit"]',
            '[class*="paper"]',
            'button svg[class*="paper"]',
            '[data-testid*="submit"]',
        ]:
            try:
                btn = page.query_selector(sel)
                if btn:
                    btn.scroll_into_view_if_needed()
                    btn.click()
                    submit_clicked = True
                    print(f"   ✓  Clicked submit ({sel})")
                    break
            except Exception:
                pass

        if not submit_clicked:
            # Try to find by text
            for text in ["Submit", "submit", "Check", "Finish"]:
                try:
                    btn = page.get_by_text(text, exact=False).first
                    if btn:
                        btn.click()
                        submit_clicked = True
                        print(f"   ✓  Clicked submit by text '{text}'")
                        break
                except Exception:
                    pass

        if not submit_clicked:
            print("   ⚠️  Could not click submit — taking screenshot for manual inspection")
            page.screenshot(path=str(OUTPUT_DIR / f"{key}_prefill.png"))

        # Wait for answer reveal
        time.sleep(4)

        # --- Extract answers from DOM ---
        # Answers are in the DOM but "blurred" — they're still readable via JS
        dom_answers = page.evaluate("""
        () => {
            const answers = {};
            
            // Look for answer elements - common patterns
            const answerEls = document.querySelectorAll(
                '[class*="answer"], [class*="correct"], [data-answer], [class*="Answer"]'
            );
            answerEls.forEach((el, i) => {
                const text = el.innerText?.trim();
                const cls = el.className;
                if (text) answers[`dom_answer_${i}`] = {text, cls};
            });
            
            // Also get all text from blurred elements
            const blurred = document.querySelectorAll('[class*="blur"], [style*="blur"]');
            blurred.forEach((el, i) => {
                answers[`blurred_${i}`] = el.innerText?.trim();
            });
            
            return answers;
        }
        """)

        # Also get the full body text to find answers
        body_text = page.inner_text("body")

        # Screenshot after submit
        page.screenshot(path=str(OUTPUT_DIR / f"{key}_submitted.png"), full_page=True)

        # Save everything
        result = {
            "key": key,
            "url": page.url,
            "post_responses": post_responses,
            "detail_responses": detail_responses,
            "dom_answers": dom_answers,
            "body_text_after_submit": body_text[:5000],
        }
        out_path = OUTPUT_DIR / f"{key}.json"
        out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"   💾 Saved → {out_path.name}")
        print(f"   📡 POST responses: {len(post_responses)}")
        print(f"   📡 Answer-detail calls: {len(detail_responses)}")
        print(f"   🔍 DOM answer elements: {len(dom_answers)}")

        return result

    except Exception as e:
        print(f"   ❌  Error: {e}")
        return None
    finally:
        page.remove_listener("response", on_response)


def main():
    print("=" * 60)
    print(f"Jumpinto Answer Capture — Cambridge IELTS {BOOK} Academic")
    print("=" * 60)
    print("⚠️  Browser window will open.")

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

        # Warm up session
        print("\n→ Warming up session...")
        page.goto(f"{BASE_URL}/ielts/practice/home", wait_until="networkidle", timeout=30000)
        time.sleep(2)
        if "login" in page.url or "challenge" in page.url:
            print(f"⚠️  Waiting up to 45s for manual login/Cloudflare...")
            try:
                page.wait_for_url("**/ielts/practice/**", timeout=45000)
            except Exception:
                print("Still not on practice page — continuing anyway")
        print(f"   Session at: {page.url}")

        for test_num in TESTS:
            for part_num in PARTS:
                capture_part(page, test_num, part_num)
                time.sleep(1)

        print("\n" + "=" * 60)
        print(f"✓  Done! Output: {OUTPUT_DIR}")
        print("=" * 60)
        browser.close()


if __name__ == "__main__":
    main()
