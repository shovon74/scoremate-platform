"""
7_scrape_writing.py — Jumpinto Cambridge IELTS writing scraper (Academic)
=========================================================================
Two steps, both per test:

  capture  (browser)  For Task 1 and Task 2, open the writing page and save the
                      get-test-text API response to output/raw_api/. Jumpinto's own
                      model answer ("sample") is dropped before saving: it is
                      Jumpinto's content and is never copied. Nothing is submitted.
                      The Task 1 chart image is downloaded to output/images/
                      (untracked; every machine fetches its own).
  build    (offline)  Turn the saved raw files into output/scraped_writing/<slug>.json.

get-test-text (test_part=writing) gives, per task:
  requirement  list of prompt lines, e.g. ["The graph below gives ...", "Summarise ..."]
  image        "/resource/exam/ielts/image/a21/a21t1w1.jpg" for Task 1, null for Task 2
  title        a short topic title
  sample       Jumpinto's model answer (dropped)

The standard exam instructions ("You should spend about 20 minutes ...") are not in
the API; the ScoreMate page adds them from the task number.

Usage (from the repo root):
    python scripts/jumpinto_scraper/7_scrape_writing.py --book 21             # tests 1-4
    python scripts/jumpinto_scraper/7_scrape_writing.py --book 21 --test 1
    python scripts/jumpinto_scraper/7_scrape_writing.py --book 21 --offline   # rebuild only
JUMPINTO_TOKEN (the assessment_access_token cookie value) overrides the token in 3_scrape.py.
"""

import argparse
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
RAW_DIR = HERE / "output" / "raw_api"
OUT_DIR = HERE / "output" / "scraped_writing"
BASE_URL = "https://www.jumpinto.com"
TASKS = [1, 2]
TASK_RULES = {1: {"minutes": 20, "min_words": 150}, 2: {"minutes": 40, "min_words": 250}}

# Reuse the reading scraper's auth cookie and image download (3_scrape.py is not importable by name).
_spec = importlib.util.spec_from_file_location("ji_reading_scrape", HERE / "3_scrape.py")
ji = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ji)


def raw_path(book, test, task):
    return RAW_DIR / f"book{book}_test{test}_writing_task{task}.json"


def slug_for(book, test):
    return f"cambridge-ielts-{book}-academic-writing-test-{test}"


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
    for task in TASKS:
        marker = f"series_id={book}&test_id={test}&test_part=writing&task_part={task}"
        got = {}

        def on_resp(resp, got=got, marker=marker):
            if "get-test-text" in resp.url and marker in resp.url and resp.status < 400 and "text" not in got:
                try:
                    got["text"] = resp.json()
                except Exception:
                    pass

        page.on("response", on_resp)
        _goto(page, f"{BASE_URL}/ielts/practice/academic/{book}/{test}/writing/{task}")
        deadline = time.time() + 30
        while time.time() < deadline and "text" not in got:
            page.wait_for_timeout(300)
        page.remove_listener("response", on_resp)
        if "text" not in got:
            raise RuntimeError(f"book {book} test {test} task {task}: get-test-text not captured")

        text = got["text"]["data"]["test_text"]
        text.pop("sample", None)  # Jumpinto's model answer: never kept
        raw_path(book, test, task).write_text(json.dumps(got["text"], indent=1, ensure_ascii=False), encoding="utf-8")

        image = text.get("image")
        if image and not ji._download_image(Path(image).name):
            raise RuntimeError(f"book {book} test {test} task {task}: image download failed ({image})")
        print(f"  ✓ task {task}: {len(text.get('requirement') or [])} prompt lines"
              + (f", image {Path(image).name}" if image else ""))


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


# Task 1 visual type from the prompt wording; several kinds → "mixed"
CHART_WORDS = [
    ("map", r"\bmaps?\b|\bplans?\b"),
    ("process", r"\bprocess\b|\bstages?\b|\bdiagrams?\b"),
    ("table", r"\btables?\b"),
    ("pie_chart", r"\bpie charts?\b"),
    ("bar_chart", r"\bbar (?:chart|graph)s?\b"),
    ("line_graph", r"\bline graphs?\b|\bgraphs?\b"),
    ("chart", r"\bcharts?\b"),  # a chart of unnamed kind, e.g. "The chart and table below"
]


# Prompts that only say "chart(s)" name no kind: set from a look at the image.
CHART_OVERRIDES = {
    "a16t1w1.jpg": "line_graph",  # two line graphs
    "a17t3w1.jpg": "bar_chart",
    "a18t2w1.jpg": "bar_chart",
    "a19t4w1.jpg": "mixed",       # pie chart + bar chart
    "a20t3w1.jpg": "mixed",       # pie chart, table, bar chart
}

# Typos in Jumpinto's copy of the prompt, fixed to the book's wording: (book, test, task) → [(old, new)]
TEXT_FIXES = {
    (16, 4, 2): [("cars,buses", "cars, buses")],
    (18, 2, 2): [("main subjects Others", "main subjects. Others")],
}


def chart_type(prompt):
    first = prompt[0].lower() if prompt else ""
    found = [name for name, pat in CHART_WORDS if re.search(pat, first)]
    if "map" in found and "process" in found and not re.search(r"\bprocess\b|\bstages?\b", first):
        found.remove("process")     # "The diagram below shows the floor plan …" is a plan
    if "bar_chart" in found and "line_graph" in found and not re.search(r"\bline graph", first):
        found.remove("line_graph")  # "bar graph" also matched the plain "graph" pattern
    if "chart" in found and ({"pie_chart", "bar_chart"} & set(found)):
        found.remove("chart")       # "pie chart" also matched the plain "chart" pattern
    if not found:
        return "other"
    return found[0] if len(found) == 1 else "mixed"


# Task 2 essay type from the question wording
ESSAY_PATTERNS = [
    ("discussion", r"discuss both (?:these )?views"),
    ("advantages_disadvantages", r"advantages?.*disadvantages?|outweigh"),
    ("positive_negative", r"positive or (?:a )?negative"),
    ("problem_solution", r"\bproblems?\b.*\b(?:solutions?|solve|measures?)\b|\bcauses?\b.*\b(?:solutions?|effects?|measures?)\b"),
    ("opinion", r"to what extent do you agree|do you agree or disagree"),
]


def essay_type(prompt):
    text = " ".join(prompt).lower()
    for name, pat in ESSAY_PATTERNS:
        if re.search(pat, text):
            return name
    questions = [q for q in re.split(r"(?<=\?)\s*", " ".join(prompt[1:])) if q.strip().endswith("?")]
    return "two_part" if len(questions) >= 2 else "other"


def build_task(book, test, task):
    path = raw_path(book, test, task)
    if not path.exists():
        raise FileNotFoundError(f"{path.name} missing: run the capture first")
    text = json.loads(path.read_text(encoding="utf-8"))["data"]["test_text"]
    prompt = [_clean(line) for line in (text.get("requirement") or []) if _clean(line)]
    for bad, good in TEXT_FIXES.get((int(book), test, task), []):
        hit = [i for i, line in enumerate(prompt) if bad in line]
        if not hit:
            raise ValueError(f"book {book} test {test} task {task}: text fix no longer matches: {bad!r}")
        prompt[hit[0]] = prompt[hit[0]].replace(bad, good)
    if not prompt:
        raise ValueError(f"book {book} test {test} task {task}: empty prompt")
    image = text.get("image")
    out = {
        "task": task,
        **TASK_RULES[task],
        "title": _clean(text.get("title")),
        "prompt": prompt,
        "image_url": None,
    }
    if task == 1:
        if not image:
            raise ValueError(f"book {book} test {test}: Academic Task 1 has no image")
        local = ji.IMG_DIR_REL / Path(image).name
        if not (ji.IMG_DIR / Path(image).name).exists():
            raise FileNotFoundError(f"{local} missing: run the capture first")
        out["image_url"] = f"LOCAL:{local.as_posix()}"
        out["chart_type"] = CHART_OVERRIDES.get(Path(image).name) or chart_type(prompt)
    else:
        out["essay_type"] = essay_type(prompt)
    out["source_url"] = f"{BASE_URL}/ielts/practice/academic/{book}/{test}/writing/{task}"
    return out


def build_test(book, test):
    tasks = [build_task(book, test, task) for task in TASKS]
    slug = slug_for(book, test)
    data = {
        "title": f"Cambridge IELTS {book} Academic Writing Test {test}",
        "slug": slug,
        "source": "jumpinto",
        "series": f"Cambridge IELTS {book}",
        "provider": "cambridge",   # utils/providers.py
        "track": "academic",
        "book": int(book),
        "test_number": test,
        "tasks": tasks,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{slug}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    t1, t2 = tasks
    print(f"  ✓ {slug}: Task 1 {t1['chart_type']} · Task 2 {t2['essay_type']}")
    return data


def main():
    ap = argparse.ArgumentParser(description="Scrape Jumpinto Cambridge IELTS Academic writing tests")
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
