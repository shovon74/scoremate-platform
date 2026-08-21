"""
test_submit.py — Engnovate Scraper: Submit Button Test
======================================================
Root cause discovered: the submit button triggers:
    $('#ielts-reading-test-form').submit()
    → confirm('Are you sure?')   ← Playwright auto-dismisses this → no AJAX!

Fix: call the AJAX endpoint directly via fetch() inside the page, using the
form's own nonce and data. The AJAX action is 'process_ielts_reading_test'.

Usage:
    cd /Users/shib.bose/Desktop/ScoreMate
    source venv/bin/activate
    python scripts/engnovate_scraper/test_submit.py

Output:
    scripts/engnovate_scraper/output/
        test_answers.json            — {1: "Teacher", 2: "Charcoal", ...}
        test_submit_screenshot.png   — page state after AJAX call
        test_submit_dom.html         — full DOM after AJAX
"""

import asyncio
import json
import sys
from pathlib import Path

TEST_URL   = "https://engnovate.com/ielts-reading-tests/cambridge-ielts-20-academic-reading-test-4/"
OUTPUT_DIR = Path(__file__).parent / "output"
HEADLESS   = False


async def run():
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("❌  playwright not installed. Run: pip install playwright && playwright install chromium")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as pw:
        print(f"🚀  Launching browser (headless={HEADLESS}) …")
        browser = await pw.chromium.launch(headless=HEADLESS)
        page = await browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        )

        # ── 1. Navigate ────────────────────────────────────────────────────────
        print(f"🌐  Navigating to:\n    {TEST_URL}")
        await page.goto(TEST_URL, wait_until="networkidle", timeout=30_000)
        print("    Page loaded ✓")

        # ── 2. Wait for the form to be ready (JS renders it after page load) ───
        print("🔍  Waiting for test form to be ready …")
        await page.wait_for_selector("#ielts-reading-test-form", state="attached", timeout=15_000)
        await page.wait_for_selector("#ielts_reading_test_nonce", state="attached", timeout=5_000)
        print("    Form ready ✓")
        await asyncio.sleep(1)  # let any remaining JS settle

        # ── 3. Call the AJAX directly via fetch() in page context ──────────────
        # WHY: The submit button calls confirm('Are you sure?') which Playwright
        # auto-dismisses (returns false), preventing the AJAX from firing.
        # Solution: call the AJAX directly, using the form's nonce + data.
        # AJAX action: 'process_ielts_reading_test' (from plugin JS line 26)
        print("🌐  Calling AJAX (process_ielts_reading_test) via fetch() …")
        ajax_response = await page.evaluate("""
            () => new Promise((resolve) => {
                const form = document.getElementById('ielts-reading-test-form');
                if (!form) { resolve({error: 'form not found'}); return; }

                const formData = new FormData(form);
                formData.append('action', 'process_ielts_reading_test');
                formData.append('time_taken_seconds', '10');

                fetch(single_ielts_reading_test_ajax.ajaxurl, {
                    method: 'POST',
                    body: formData,
                    credentials: 'include'
                })
                .then(r => r.json())
                .then(data => resolve(data))
                .catch(err => resolve({error: err.toString()}));
            })
        """)

        # ── 4. Parse the AJAX response ─────────────────────────────────────────
        print(f"\n{'='*60}")
        print("📋  AJAX RESPONSE")
        print('='*60)

        if not isinstance(ajax_response, dict):
            print(f"  ❌ Unexpected response type: {type(ajax_response)}")
            print(f"  Raw: {ajax_response}")
            await browser.close()
            sys.exit(1)

        if 'error' in ajax_response:
            print(f"  ❌ Fetch error: {ajax_response['error']}")
            await browser.close()
            sys.exit(1)

        success = ajax_response.get('success', False)
        print(f"  success: {success}")

        if not success:
            print(f"  ❌ AJAX returned failure.")
            print(f"  Full response (first 800 chars):\n  {json.dumps(ajax_response)[:800]}")
            await browser.close()
            sys.exit(1)

        data = ajax_response.get('data', {})
        results = data.get('results', [])
        correct_count = data.get('correct_answer_count', 0)
        print(f"  ✓ Success! correct_answer_count={correct_count}, results={len(results)}")

        # ── 5. Extract answers ─────────────────────────────────────────────────
        print(f"\n{'='*60}")
        print("✅  CORRECT ANSWERS")
        print('='*60)
        answers: dict[int, str] = {}

        for i, result in enumerate(results, 1):
            correct = str(result.get('correct_answer', '')).strip()
            your    = str(result.get('your_answer', '')).strip()
            is_ok   = result.get('is_correct', False)
            answers[i] = correct
            mark = "✓" if is_ok else "✗"
            print(f"  {mark} Q{i:>2}: correct='{correct}'  your='{your}'")

        # ── 6. Save answers JSON ───────────────────────────────────────────────
        ans_path = OUTPUT_DIR / "test_answers.json"
        ans_path.write_text(json.dumps(answers, indent=2), encoding="utf-8")
        print(f"\n💾  Saved {len(answers)} answers → {ans_path}")

        # ── 7. Also save full result data (with explanations) ─────────────────
        full_path = OUTPUT_DIR / "test_full_results.json"
        full_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"💾  Saved full results → {full_path}")

        # ── 8. Screenshot + DOM (for verification) ─────────────────────────────
        ss_path = OUTPUT_DIR / "test_submit_screenshot.png"
        await page.screenshot(path=str(ss_path), full_page=False)
        print(f"📸  Screenshot → {ss_path}")

        dom_path = OUTPUT_DIR / "test_submit_dom.html"
        dom_path.write_text(await page.content(), encoding="utf-8")
        print(f"💾  DOM → {dom_path}")

        # ── 9. Extract passage structure ───────────────────────────────────────
        print(f"\n{'='*60}")
        print("📖  PASSAGE STRUCTURE")
        print('='*60)
        transcripts = await page.query_selector_all("div[id^='ielts-reading-transcript-']")
        for t in transcripts:
            part_num = await t.get_attribute("data-part-number")
            subhead  = await t.query_selector("p.ielts-reading-passage-subhead")
            title    = (await subhead.inner_text()).strip() if subhead else "?"
            paras    = await t.query_selector_all("p")
            print(f"  Part {part_num}: '{title}' — {len(paras)} paragraphs")

        # ── 10. Extract question section structure ─────────────────────────────
        print(f"\n{'='*60}")
        print("❓  QUESTION SECTIONS")
        print('='*60)
        all_headings = await page.query_selector_all("h2.ielts-reading-question-section-heading")
        for h in all_headings:
            heading = (await h.inner_text()).strip()
            # get parent section to count inputs
            sec = await h.evaluate_handle("el => el.closest('[id^=\"ielts-reading-question-section-\"]') || el.parentElement")
            text_n  = await page.evaluate("el => el ? el.querySelectorAll('input[type=text]').length : 0", sec)
            radio_n = await page.evaluate("el => el ? el.querySelectorAll('input[type=radio]').length : 0", sec)
            sel_n   = await page.evaluate("el => el ? el.querySelectorAll('select').length : 0", sec)
            print(f"  [{heading}]  text={text_n}  radio={radio_n}  select={sel_n}")

        # ── Summary ────────────────────────────────────────────────────────────
        print(f"\n{'='*60}")
        print("🏁  SUMMARY")
        print('='*60)
        print(f"  Answers extracted : {len(answers)}")
        print(f"  Answers JSON      : {ans_path}")
        print(f"  Full results JSON : {full_path}")
        print(f"  Screenshot        : {ss_path}")

        await browser.close()
        print("\n  Done!")


if __name__ == "__main__":
    asyncio.run(run())
