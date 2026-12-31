"""
2_scrape_writing.py — Engnovate Cambridge IELTS General Training writing scraper
===============================================================================
Jumpinto has no General Training Writing, so the General bank comes from Engnovate.
Engnovate has Cambridge 16-20, tests 1-4 (no Cambridge 21 yet).

Two steps, both per test:

  capture  (browser)  Open the test page and save the prompt lines of Task 1 and
                      Task 2 to output/raw_writing/<slug>.json. Only the text of
                      .ielts-writing-question <p> elements is read. Engnovate's sample
                      answers (.ielts-writing-samples) are never read or kept.
                      Nothing is submitted.
  build    (offline)  Turn the saved raw files into
                      scripts/jumpinto_scraper/output/scraped_writing/<slug>.json,
                      the folder the Writing uploader and the audit read.

The standard exam lines ("You should spend about 20 minutes ...", "Write at least
150 words.") are dropped: the ScoreMate page adds them from the task number.

Usage (from the repo root):
    python scripts/engnovate_scraper/2_scrape_writing.py --book 20             # tests 1-4
    python scripts/engnovate_scraper/2_scrape_writing.py --book 20 --test 1
    python scripts/engnovate_scraper/2_scrape_writing.py --book 20 --offline   # rebuild only
"""

import argparse
import importlib.util
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
RAW_DIR = HERE / "output" / "raw_writing"
OUT_DIR = HERE.parent / "jumpinto_scraper" / "output" / "scraped_writing"
BASE_URL = "https://engnovate.com/ielts-writing-tests"
BOOKS = range(16, 21)
TASK_RULES = {1: {"minutes": 20, "min_words": 150}, 2: {"minutes": 40, "min_words": 250}}

# Reuse the Academic writing scraper's essay classifier.
_spec = importlib.util.spec_from_file_location("ji_writing_scrape", HERE.parent / "jumpinto_scraper" / "7_scrape_writing.py")
jw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(jw)


def page_url(book, test):
    return f"{BASE_URL}/cambridge-ielts-{book}-general-training-writing-test-{test}/"


def slug_for(book, test):
    return f"cambridge-ielts-{book}-general-writing-test-{test}"


def raw_path(book, test):
    return RAW_DIR / f"{slug_for(book, test)}.json"


# ══════════════════════════════════════════════════════════════════════════
#  Capture (browser)
# ══════════════════════════════════════════════════════════════════════════

# Prompt lines per task, in page order; anything inside the sample answers is skipped.
# Cambridge 19-20 pages give the bullet points as "• ..." paragraphs, 16-18 as <li>.
READ_PROMPTS = """() => [...document.querySelectorAll('.ielts-writing-question-section')].map(s =>
    [...s.querySelectorAll('.ielts-writing-question p, .ielts-writing-question li')]
        .filter(e => !e.closest('.ielts-writing-samples, .ielts-writing-samples-wrapper'))
        .filter(e => !(e.tagName === 'P' && e.closest('li')))
        .map(e => (e.tagName === 'LI' ? '• ' : '') + e.innerText))"""


def capture_test(page, book, test):
    url = page_url(book, test)
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector(".ielts-writing-question p", timeout=30000)
    tasks = page.evaluate(READ_PROMPTS)
    if len(tasks) != 2 or not all(tasks):
        raise RuntimeError(f"book {book} test {test}: expected 2 tasks with text, got {[len(t) for t in tasks]}")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    raw = {"source_url": url, "tasks": tasks}
    raw_path(book, test).write_text(json.dumps(raw, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"  ✓ test {test}: Task 1 {len(tasks[0])} lines, Task 2 {len(tasks[1])} lines")


def run_capture(book, tests):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        # headless=False: Cloudflare blocks headless browsers
        browser = p.chromium.launch(headless=False,
                                    args=["--disable-blink-features=AutomationControlled"])
        page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        for test in tests:
            print(f"\n→ capture book {book} test {test}")
            capture_test(page, book, test)
            page.wait_for_timeout(2000)
        browser.close()


# ══════════════════════════════════════════════════════════════════════════
#  Build (offline)
# ══════════════════════════════════════════════════════════════════════════

# Standard exam lines the ScoreMate page already shows
DROP_LINES = [
    r"You should spend about \d+ minutes on this task\.?",
    r"Write at least \d+ words\.?",
    r"Write about the following topic:?",
    r"You do NOT need to write any addresses\.?",
]

# Engnovate's Cambridge 16-17 pages leave out the greeting the book gives: (book, test) → greeting.
# Cambridge 18 pages leave it out too, and are left without one.
GREETINGS = {
    (16, 1): "Dear Mrs Barrett,",
    (16, 2): "Dear Sir or Madam,",
    (16, 3): "Dear Sir or Madam,",
    (16, 4): "Dear …,",
    (17, 1): "Dear …,",
    (17, 2): "Dear Mr and Mrs Collins,",
    (17, 3): "Dear Sir or Madam,",
    (17, 4): "Dear Sir or Madam,",
}

# Set by hand when the rules below get the letter type wrong: (book, test) → type
LETTER_OVERRIDES = {}

# Typos in Engnovate's copy of the prompt, fixed to the book's wording: (book, test, task) → [(old, new)]
TEXT_FIXES = {}


def _clean(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = re.sub(r"^[•●▪·\-–]\s*", "• ", s)                 # one bullet style
    s = re.sub(r"Dear [.…_\s]{3,},?$", "Dear …,", s)         # "Dear .....," "Dear ____ ," as one ellipsis
    return s


def prompt_lines(lines):
    out = [_clean(x) for x in lines]
    return [x for x in out if x and not any(re.fullmatch(p, x, re.I) for p in DROP_LINES)]


def recipient(prompt):
    m = re.search(r"Write an? (letter|email) to ([^.]+)\.", " ".join(prompt))
    return (m.group(1), m.group(2).strip()) if m else ("", "")


def letter_type(book, test, prompt):
    """From the greeting when the prompt gives one, else from the recipient."""
    if (book, test) in LETTER_OVERRIDES:
        return LETTER_OVERRIDES[(book, test)]
    greeting = next((x for x in prompt if x.startswith("Dear ")), "")
    if re.search(r"Dear Sir (?:or|/) ?Madam", greeting, re.I):
        return "formal"
    if greeting and greeting != "Dear …,":
        return "semi_formal"   # a named person: "Dear Mrs Barrett,"
    # "Dear …," or no greeting: the writer knows the reader; the recipient decides
    to = recipient(prompt)[1]
    if re.search(r"\b(?:friends?|friend's|cousin|penfriend|pen-friend)\b", to, re.I):
        return "informal"
    if re.search(r"\b(?:editor|company|administrator|council|manager of)\b", to, re.I):
        return "formal"    # someone the writer does not know
    return "semi_formal"


def essay_type(prompt):
    kind = jw.essay_type(prompt)
    text = " ".join(prompt)
    if kind not in ("other", "two_part"):
        return kind
    if re.search(r"discuss both (?:these )?(?:attitudes|opinions)", text, re.I):
        return "discussion"
    if re.search(r"good thing or a bad thing", text, re.I):
        return "positive_negative"
    if kind == "other" and re.search(r"what(?:'s| is) your opinion|what do you think", text, re.I):
        return "opinion"
    return kind


def _title(text, limit=120):
    text = text.rstrip(".")
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def build_task(book, test, task, lines, url):
    prompt = prompt_lines(lines)
    for bad, good in TEXT_FIXES.get((book, test, task), []):
        hit = [i for i, line in enumerate(prompt) if bad in line]
        if not hit:
            raise ValueError(f"book {book} test {test} task {task}: text fix no longer matches: {bad!r}")
        prompt[hit[0]] = prompt[hit[0]].replace(bad, good)
    if not prompt:
        raise ValueError(f"book {book} test {test} task {task}: empty prompt")
    out = {"task": task, **TASK_RULES[task], "title": "", "prompt": prompt, "image_url": None}
    if task == 1 and (book, test) in GREETINGS:
        if any(x.startswith("Dear ") for x in prompt):
            raise ValueError(f"book {book} test {test}: the page now has a greeting; remove it from GREETINGS")
        kind = recipient(prompt)[0] or "letter"
        prompt += [f"Begin your {kind} as follows:", GREETINGS[(book, test)]]
    if task == 1:
        kind, to = recipient(prompt)
        if not to:
            raise ValueError(f"book {book} test {test}: Task 1 has no 'Write a letter/an email to ...' line")
        out["title"] = f"{kind.capitalize()} to {to}"
        out["letter_type"] = letter_type(book, test, prompt)
    else:
        first = re.split(r"(?<=[.?!])\s", prompt[0])[0]
        out["title"] = _title(first)
        out["essay_type"] = essay_type(prompt)
    out["source_url"] = url
    return out


def build_test(book, test):
    path = raw_path(book, test)
    if not path.exists():
        raise FileNotFoundError(f"{path.name} missing: run the capture first")
    raw = json.loads(path.read_text(encoding="utf-8"))
    tasks = [build_task(book, test, n, lines, raw["source_url"]) for n, lines in enumerate(raw["tasks"], 1)]
    slug = slug_for(book, test)
    data = {
        "title": f"Cambridge IELTS {book} General Training Writing Test {test}",
        "slug": slug,
        "source": "engnovate",
        "series": f"Cambridge IELTS {book}",
        "provider": "cambridge",   # utils/providers.py
        "track": "general",
        "book": int(book),
        "test_number": test,
        "tasks": tasks,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{slug}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    t1, t2 = tasks
    print(f"  ✓ {slug}: Task 1 {t1['letter_type']} ({t1['title']}) · Task 2 {t2['essay_type']}")
    return data


def main():
    ap = argparse.ArgumentParser(description="Scrape Engnovate Cambridge IELTS General Training writing tests")
    ap.add_argument("--book", required=True, type=int, choices=list(BOOKS), help="Cambridge book number, 16-20")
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
