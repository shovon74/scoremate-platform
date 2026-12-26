"""
8_scrape_speaking.py — Jumpinto Cambridge IELTS speaking scraper
================================================================
Two steps, both per test:

  capture  (browser)  For Part 1, 2 and 3, open the speaking page and save the
                      get-test-text API response to output/raw_api/. The examiner audio
                      links (Jumpinto's computer-generated voice) are dropped before
                      saving: only the question text is kept. Nothing is recorded or
                      submitted.
  build    (offline)  Turn the saved raw files into output/scraped_speaking/<slug>.json.

get-test-text (test_part=speaking) gives, per part, a list of topics:
  Part 1  one topic: title ("Hairstyles") and its questions
  Part 2  the cue card as three topics: the "Describe ..." line (no items), "You should
          say:" with the bullet points, and the closing "and explain ..." line (no items)
  Part 3  two topics (for example "Tourist attractions") with their questions

Speaking is the same for Academic and General Training, so a test has no track.
There is no model answer in this response: the scores and feedback Jumpinto shows
come from separate calls that need a recording, and are never fetched.

Answer times (seconds) are Jumpinto's own advice for each part: it tells the student to
stop at "stop", so ScoreMate uses that as the recording limit. Part 2 has one minute to
prepare.

Usage (from the repo root):
    python scripts/jumpinto_scraper/8_scrape_speaking.py --book 21             # tests 1-4
    python scripts/jumpinto_scraper/8_scrape_speaking.py --book 21 --test 1
    python scripts/jumpinto_scraper/8_scrape_speaking.py --book 21 --offline   # rebuild only
JUMPINTO_TOKEN (the assessment_access_token cookie value) overrides the token in 3_scrape.py.
"""

import argparse
import importlib.util
import json
import os
import re
import time
from pathlib import Path

HERE = Path(__file__).parent
RAW_DIR = HERE / "output" / "raw_api"
OUT_DIR = HERE / "output" / "scraped_speaking"
BASE_URL = "https://www.jumpinto.com"
PARTS = [1, 2, 3]

# Jumpinto's time advice per answer (get-my-pending-question → time_advice), in seconds.
#   encourage: "keep going" nudge, aim: a good answer length, stop: the page stops recording
PART_RULES = {
    1: {"encourage": 15, "aim": 30, "stop": 45, "prep": 0},
    2: {"encourage": 60, "aim": 120, "stop": 135, "prep": 60},
    3: {"encourage": 30, "aim": 60, "stop": 90, "prep": 0},
}

# Reuse the reading scraper's auth cookie (3_scrape.py is not importable by name).
_spec = importlib.util.spec_from_file_location("ji_reading_scrape", HERE / "3_scrape.py")
ji = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ji)


def raw_path(book, test, part):
    return RAW_DIR / f"book{book}_test{test}_speaking_part{part}.json"


def slug_for(book, test):
    return f"cambridge-ielts-{book}-speaking-test-{test}"


# ══════════════════════════════════════════════════════════════════════════
#  Capture (browser)
# ══════════════════════════════════════════════════════════════════════════

def _goto(page, url, attempts=3):
    """page.goto with retries: Jumpinto pages sometimes stall past the timeout."""
    for i in range(1, attempts + 1):
        try:
            return page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            if i == attempts:
                raise
            print(f"    retry {i}/{attempts - 1} after: {str(e).splitlines()[0]}")
            page.wait_for_timeout(3000 * i)


def capture_test(page, book, test):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for part in PARTS:
        marker = f"series_id={book}&test_id={test}&test_part=speaking"
        got = {}

        def on_resp(resp, got=got, marker=marker):
            if "get-test-text" in resp.url and marker in resp.url and resp.status < 400 and "text" not in got:
                try:
                    got["text"] = resp.json()
                except Exception:
                    pass

        page.on("response", on_resp)
        _goto(page, f"{BASE_URL}/ielts/practice/academic/{book}/{test}/speaking/{part}")
        deadline = time.time() + 30
        while time.time() < deadline and "text" not in got:
            page.wait_for_timeout(300)
        page.remove_listener("response", on_resp)
        if "text" not in got:
            raise RuntimeError(f"book {book} test {test} part {part}: get-test-text not captured")

        text = got["text"]["data"]["test_text"]
        for topic in text.get("topics") or []:
            topic.pop("audio_urls", None)  # Jumpinto's examiner voice: never kept
        raw_path(book, test, part).write_text(json.dumps(got["text"], indent=1, ensure_ascii=False), encoding="utf-8")
        n = sum(len(t.get("items") or []) for t in text.get("topics") or [])
        print(f"  ✓ part {part}: {len(text.get('topics') or [])} topics, {n} items")


def run_capture(book, tests):
    cookie = dict(ji.AUTH_COOKIE)
    if os.environ.get("JUMPINTO_TOKEN"):
        cookie["value"] = os.environ["JUMPINTO_TOKEN"]
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        # headless=False: Cloudflare blocks headless browsers
        browser = p.chromium.launch(headless=False,
                                    args=["--disable-blink-features=AutomationControlled"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_cookies([cookie])
        page = ctx.new_page()
        _goto(page, f"{BASE_URL}/ielts/practice/home")
        for test in tests:
            print(f"\n→ capture book {book} test {test}")
            capture_test(page, book, test)
        browser.close()


# ══════════════════════════════════════════════════════════════════════════
#  Build (offline)
# ══════════════════════════════════════════════════════════════════════════

def _clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _topics(text, book, test, part):
    """[{"title": "Hairstyles", "questions": [...]}] for Part 1 and Part 3."""
    out = []
    for t in text.get("topics") or []:
        # Jumpinto adds a coaching hint in brackets ("[Why?]", "[Why/Why not?]"); it is not part of the question
        questions = [_clean(re.sub(r"\s*\[[^\]]*\]\s*$", "", q or "")) for q in (t.get("items") or [])]
        questions = [q for q in questions if q]
        if questions:
            out.append({"title": _clean(t.get("title")), "questions": questions})
    if not out:
        raise ValueError(f"book {book} test {test} part {part}: no questions")
    return out


def _cue_card(text, book, test):
    """Part 2: {"intro": "Describe ...", "points": [...], "closing": "and explain ..."}."""
    intro, points, closing = "", [], ""
    for t in text.get("topics") or []:
        items = [_clean(i) for i in (t.get("items") or []) if _clean(i)]
        title = _clean(t.get("title"))
        if items:
            points = items
        elif not intro:
            intro = title
        else:
            closing = title
    if not intro or not points:
        raise ValueError(f"book {book} test {test} part 2: cue card incomplete (intro {bool(intro)}, points {len(points)})")
    return {"intro": intro, "points": points, "closing": closing}


def build_part(book, test, part):
    path = raw_path(book, test, part)
    if not path.exists():
        raise FileNotFoundError(f"{path.name} missing: run the capture first")
    text = json.loads(path.read_text(encoding="utf-8"))["data"]["test_text"]
    out = {"part": part, "title": _clean(text.get("title")), **PART_RULES[part]}
    if part == 2:
        out["cue_card"] = _cue_card(text, book, test)
    else:
        out["topics"] = _topics(text, book, test, part)
    out["source_url"] = f"{BASE_URL}/ielts/practice/academic/{book}/{test}/speaking/{part}"
    return out


def build_test(book, test):
    parts = [build_part(book, test, part) for part in PARTS]
    slug = slug_for(book, test)
    data = {
        "title": f"Cambridge IELTS {book} Speaking Test {test}",
        "slug": slug,
        "source": "jumpinto",
        "series": f"Cambridge IELTS {book}",
        "provider": "cambridge",   # utils/providers.py
        "book": int(book),
        "test_number": test,
        "parts": parts,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{slug}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    p1, p2, p3 = parts
    print(f"  ✓ {slug}: Part 1 “{p1['title']}” ({sum(len(t['questions']) for t in p1['topics'])} q) · "
          f"Part 2 “{p2['title']}” · Part 3 ({sum(len(t['questions']) for t in p3['topics'])} q)")
    return data


def main():
    ap = argparse.ArgumentParser(description="Scrape Jumpinto Cambridge IELTS speaking tests")
    ap.add_argument("--book", required=True, type=int, help="Cambridge book number, e.g. 21")
    ap.add_argument("--test", type=int, choices=[1, 2, 3, 4], help="Only this test")
    ap.add_argument("--offline", action="store_true", help="Rebuild from saved raw files only")
    args = ap.parse_args()
    tests = [args.test] if args.test else [1, 2, 3, 4]
    if not args.offline:
        run_capture(args.book, tests)
    print(f"\n→ build book {args.book}")
    for test in tests:
        build_test(args.book, test)


if __name__ == "__main__":
    main()
