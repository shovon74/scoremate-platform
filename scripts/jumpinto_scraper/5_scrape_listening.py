"""
5_scrape_listening.py — Jumpinto Cambridge IELTS listening scraper
==================================================================
Two steps, both per test:

  capture  (browser)  For each of the 4 parts, open the listening page and save the
                      get-test-question and get-test-text API responses plus the part
                      audio's duration. Then open the test's score page and save the
                      listening answer key (get-my-answer-result-by-test-id).
                      Nothing is submitted, so no answers are recorded on the account.
  build    (offline)  Turn the saved raw files into a ScoreMate listening test_json in
                      output/scraped_listening/<slug>.json.

Jumpinto type → ScoreMate listening type:
  input-table              → form_completion (HTML table in context_html)
  input-form               → form_completion (label/value rows as a two-column table)
  input-note               → note_completion
  input-flowchart          → note_completion (flow-chart HTML in context_html)
  input-summary            → note_completion
  input-sentence           → sentence_completion
  input-answer             → short_answer (plain text inputs)
  option-abc               → mcq_single
  checkbox                 → mcq_multiple with numbers [start..end], one mark per letter
  select-given-list        → matching_information
  select-ending-given-list → matching_information
  select-given-diagram     → map_labelling (map/plan image, one A–I dropdown per item)
  select-flowchart-given-list → matching_information (flow-chart steps matched to a list)
  anything else            → build stops with an error; add a mapping first.

Answer locations come from Jumpinto's own audioscript markers (question_ids on the
sentence that contains the answer). They become {{span}}[[N]] markup in the part's
transcript. Jumpinto's own "explain" text is not copied.

Audio is NOT downloaded here: run 6_fetch_audio.py (audio is gitignored).

Usage (from the repo root):
    export JUMPINTO_TOKEN=...            # assessment_access_token cookie value
    python scripts/jumpinto_scraper/5_scrape_listening.py --book 21 --test 1
    python scripts/jumpinto_scraper/5_scrape_listening.py --book 21          # tests 1-4
    python scripts/jumpinto_scraper/5_scrape_listening.py --book 21 --offline  # rebuild only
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
OUT_DIR = HERE / "output" / "scraped_listening"
BASE_URL = "https://www.jumpinto.com"
AUDIO_CDN = "https://oss.jumpinto.com"
AUDIO_URL_PREFIX = "/static/audio/listening_uploads"
PARTS = [1, 2, 3, 4]

# Reuse the reading scraper's Jumpinto block parser (3_scrape.py is not importable by name).
_spec = importlib.util.spec_from_file_location("ji_reading_scrape", HERE / "3_scrape.py")
ji = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ji)

KNOWN_RAW_TYPES = {
    "input-table", "input-form", "input-note", "input-flowchart", "input-summary", "input-sentence",
    "input-answer", "option-abc", "checkbox", "select-given-list", "select-ending-given-list",
    "select-given-diagram", "select-flowchart-given-list",
}

# reading-parser group type → listening group type
TYPE_MAP = {
    "table_completion":          "form_completion",
    "note_completion":           "note_completion",
    "flow_chart_completion":     "note_completion",
    "summary_completion":        "note_completion",
    "sentence_completion":       "sentence_completion",
    "short_answer":              "short_answer",
    "mcq_single":                "mcq_single",
    "matching_features":         "matching_information",
    "matching_sentence_endings": "matching_information",
}

DEFAULT_INSTRUCTIONS = {
    "input-table":     "Complete the table below.",
    "input-note":      "Complete the notes below.",
    "input-flowchart": "Complete the flow-chart below.",
    "input-summary":   "Complete the summary below.",
    "input-sentence":  "Complete the sentences below.",
    "input-answer":    "Answer the questions below.",
}

NUM_WORDS = {2: "TWO", 3: "THREE", 4: "FOUR"}


def raw_path(book, test, name):
    return RAW_DIR / f"book{book}_test{test}_listening_{name}.json"


def slug_for(book, test):
    return f"cambridge-ielts-{book}-academic-listening-test-{test}"


# ══════════════════════════════════════════════════════════════════════════
#  Capture (browser)
# ══════════════════════════════════════════════════════════════════════════

def _wait_for(page, store, keys, timeout_s=30):
    deadline = time.time() + timeout_s
    while time.time() < deadline and not all(k in store for k in keys):
        page.wait_for_timeout(300)
    return all(k in store for k in keys)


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
        marker = f"series_id={book}&test_id={test}&test_part=listening&task_part={part}"
        got = {}

        def on_resp(resp, got=got, marker=marker):
            url = resp.url
            if "jumpinto.com/api" not in url or marker not in url or resp.status >= 400:
                return
            for key, endpoint in (("question", "get-test-question"), ("text", "get-test-text")):
                if endpoint in url and key not in got:
                    try:
                        got[key] = resp.json()
                    except Exception:
                        pass

        page.on("response", on_resp)
        _goto(page, f"{BASE_URL}/ielts/practice/academic/{book}/{test}/listening/{part}")
        ok = _wait_for(page, got, ("question", "text"))
        page.remove_listener("response", on_resp)
        if not ok:
            raise RuntimeError(f"book {book} test {test} part {part}: API responses not captured ({sorted(got)})")

        # Part audio duration from the page's own <audio> element
        audio_name = Path(got["text"]["data"]["test_text"]["audio_src"]).name
        duration = None
        for _ in range(40):
            duration = page.evaluate(
                """name => { const a = [...document.querySelectorAll('audio')]
                     .find(e => (e.currentSrc || e.src).endsWith(name));
                   return a && isFinite(a.duration) ? a.duration : null; }""", audio_name)
            if duration:
                break
            page.wait_for_timeout(250)
        got["text"]["_audio_duration"] = duration

        raw_path(book, test, f"part{part}_question").write_text(
            json.dumps(got["question"], indent=1, ensure_ascii=False), encoding="utf-8")
        raw_path(book, test, f"part{part}_text").write_text(
            json.dumps(got["text"], indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"  ✓ part {part}: {len(got['question']['data']['test_question'])} blocks, audio {duration}s")

    # Answer key (served on the score page; no submission needed)
    got = {}
    marker = f"series_id={book}&test_id={test}"

    def on_key(resp):
        if "get-my-answer-result-by-test-id" in resp.url and marker in resp.url and "key" not in got:
            try:
                got["key"] = resp.json()
            except Exception:
                pass

    page.on("response", on_key)
    _goto(page, f"{BASE_URL}/ielts/practice/academic/{book}/{test}/score")
    ok = _wait_for(page, got, ("key",))
    page.remove_listener("response", on_key)
    if not ok:
        raise RuntimeError(f"book {book} test {test}: answer key not captured")
    listening_key = [{"question_id": r["question_id"], "correct_answer": r["correct_answer"]}
                     for r in got["key"]["data"].get("listening", [])]
    raw_path(book, test, "answers").write_text(
        json.dumps(listening_key, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"  ✓ answer key: {len(listening_key)} answers")


def run_capture(book, tests):
    token = os.environ.get("JUMPINTO_TOKEN")
    if not token:
        sys.exit("JUMPINTO_TOKEN is not set (the assessment_access_token cookie value).")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False,
                                    args=["--disable-blink-features=AutomationControlled"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_cookies([{**ji.AUTH_COOKIE, "value": token}])
        page = ctx.new_page()
        _goto(page, f"{BASE_URL}/ielts/practice/home")
        for test in tests:
            print(f"\n→ capture book {book} test {test}")
            capture_test(page, book, test)
        browser.close()


# ══════════════════════════════════════════════════════════════════════════
#  Build (offline)
# ══════════════════════════════════════════════════════════════════════════

def _html_to_text(html):
    text = re.sub(r"</p>\s*<p>", "\n", html or "")
    return re.sub(r"<[^>]+>", "", text).strip()


def _split_variants(answer):
    """'10 | ten' -> ('10', ['ten'])"""
    parts = [a.strip() for a in str(answer or "").split("|") if a.strip()]
    return (parts[0], parts[1:]) if parts else ("", [])


def convert_block(block, answers, counter):
    """One Jumpinto question block → one ScoreMate listening group."""
    raw_type = block.get("type")
    q_start, q_end = int(block["start"]), int(block["end"])

    if raw_type == "select-given-diagram":
        return convert_map(block, answers, counter)
    if raw_type == "input-form":
        return convert_form(block, answers, counter)
    if raw_type == "select-flowchart-given-list":
        return convert_flowchart_list(block, answers, counter)

    g = ji.build_question_group(block, answers, counter)

    if raw_type == "checkbox":
        numbers = [q["number"] for q in g["questions"]]
        first = g["questions"][0]
        letters = sorted({answers.get(n, "").strip().upper() for n in numbers} - {""})
        limit = len(numbers)
        opts = first.get("options") or []
        last_letter = opts[-1]["letter"] if opts else "E"
        g["type"] = "mcq_multiple"
        g["limit"] = limit
        g["instructions"] = f"Choose {NUM_WORDS.get(limit, limit)} letters, A–{last_letter}."
        g["questions"] = [{
            "number": numbers[0], "numbers": numbers, "text": first.get("text", ""),
            "answer": letters, "options": opts, "image_url": None, "explanation": "",
        }]
        return g

    if g["type"] not in TYPE_MAP:
        raise SystemExit(f"Q{q_start}-{q_end}: no listening mapping for parsed type '{g['type']}' (raw '{raw_type}')")
    if g["type"] == "summary_completion" and g.get("option_pool"):
        raise SystemExit(f"Q{q_start}-{q_end}: summary with a word bank has no listening renderer yet")
    g["type"] = TYPE_MAP[g["type"]]

    if raw_type in ("select-given-list", "select-ending-given-list"):
        intro = _html_to_text(g.get("instructions"))
        pool = g.get("option_pool") or []
        rng = f"{pool[0]['letter']}–{pool[-1]['letter']}" if pool else ""
        title = g.pop("option_pool_label", "")
        lines = [intro] if intro else []
        if title:
            lines.append(title)
        lines.append(f"Choose the correct letter, {rng}, next to Questions {q_start}–{q_end}.")
        g["instructions"] = "\n".join(lines)
    elif raw_type == "option-abc":
        n_opts = max((len(q.get("options") or []) for q in g["questions"]), default=3)
        letters = [ji.LETTER_MAP[i] for i in range(n_opts)]
        g["instructions"] = f"Choose the correct letter, {', '.join(letters[:-1])} or {letters[-1]}."
    else:
        g["instructions"] = DEFAULT_INSTRUCTIONS.get(raw_type, "")
    if g.get("constraint"):
        g["constraint"] = f"Write {g['constraint']} for each answer."

    for q in g["questions"]:
        q["answer"], q["acceptable_answers"] = _split_variants(q.get("answer"))
    return g


def convert_form(block, answers, counter):
    """Form completion: rows of [label, value] where value may be a list of lines."""
    q_start, q_end = int(block["start"]), int(block["end"])
    body, desc = block.get("body") or {}, block.get("desc") or {}
    counter[0] += 1
    replacer = ji._input_replacer(q_start)
    html = []
    title = (body.get("title") or "").strip()
    if title:
        html.append(f"<h4>{title}</h4>")
    html.append('<table class="completion-table form-table">')
    for row in body.get("items") or []:
        cells = row if isinstance(row, list) else [row]
        label = re.sub(r"\s+", " ", ji._cell_html(cells[0], replacer)).strip()
        values = []
        for c in cells[1:]:
            lines = c if isinstance(c, list) else [c]
            values.extend(re.sub(r"\s+", " ", ji._cell_html(l, replacer)).strip() for l in lines)
        html.append(f"<tr><th>{label}</th><td>{'<br>'.join(values)}</td></tr>")
    html.append("</table>")
    n_blanks = len(re.findall(r"\[\[\d+\]\]", "".join(html)))
    if n_blanks != q_end - q_start + 1:
        raise SystemExit(f"Q{q_start}-{q_end}: form has {n_blanks} blanks")
    constraint = desc.get("constraint", "")
    return {
        "group_id": f"g{counter[0]}", "type": "form_completion",
        "question_range": f"{q_start}-{q_end}", "instructions": "Complete the form below.",
        "constraint": f"Write {constraint} for each answer." if constraint else "",
        "context_html": "\n".join(html), "option_pool": [], "allow_reuse": False,
        "questions": [dict(zip(("number", "answer", "acceptable_answers"),
                               (n, *_split_variants(answers.get(n, "")))),
                           text="", options=None, image_url=None, explanation="")
                      for n in range(q_start, q_end + 1)],
    }


def convert_map(block, answers, counter):
    """Map/plan labelling: image + items like 'Baths <input>', each answered with a letter."""
    q_start, q_end = int(block["start"]), int(block["end"])
    body, desc = block.get("body") or {}, block.get("desc") or {}
    counter[0] += 1
    rng = desc.get("optionRange") or ["A", "I"]
    img = (body.get("img") or "").strip()
    local = ji._download_image(img) if img else None
    if img and not local:
        raise SystemExit(f"Q{q_start}-{q_end}: map image {img} could not be downloaded")
    intro = _html_to_text(ji._desc_intro_html(desc, q_start, q_end)) or "Label the map below."
    lines = [intro]
    if (body.get("headline") or "").strip():
        lines.append(body["headline"].strip())
    lines.append(f"Choose the correct letter, {rng[0]}–{rng[1]}, next to Questions {q_start}–{q_end}.")
    questions = []
    for i, item in enumerate(body.get("items") or []):
        n = q_start + i
        text = item if isinstance(item, str) else ji._collect_raw_text(item)
        questions.append({
            "number": n, "text": ji._strip_trailing_input(text.replace("<input>", "").strip()),
            "answer": answers.get(n, "").strip().upper(), "acceptable_answers": [],
            "options": None, "image_url": None, "explanation": "",
        })
    if len(questions) != q_end - q_start + 1:
        raise SystemExit(f"Q{q_start}-{q_end}: map has {len(questions)} items")
    return {
        "group_id": f"g{counter[0]}", "type": "map_labelling",
        "question_range": f"{q_start}-{q_end}", "instructions": "\n".join(lines),
        "constraint": "", "context_html": "", "option_pool": [], "allow_reuse": False,
        "option_range": rng, "image_url": f"LOCAL:{local.as_posix()}" if local else None,
        "questions": questions,
    }


def convert_flowchart_list(block, answers, counter):
    """Flow-chart whose blanks are filled from a lettered list: steps become matching items."""
    q_start, q_end = int(block["start"]), int(block["end"])
    body, desc = block.get("body") or {}, block.get("desc") or {}
    counter[0] += 1
    first = (desc.get("optionRange") or ["A"])[0]
    pool = [{"letter": chr(ord(first) + j),
             "text": t.strip() if isinstance(t, str) else ji._collect_raw_text(t)}
            for j, t in enumerate(body.get("list") or [])]
    steps = [t if isinstance(t, str) else ji._collect_raw_text(t) for t in body.get("items") or []]
    steps = [t for t in steps if "<input>" in t]
    if len(steps) != q_end - q_start + 1:
        raise SystemExit(f"Q{q_start}-{q_end}: flow-chart has {len(steps)} blanks")
    lines = [_html_to_text(ji._desc_intro_html(desc, q_start, q_end)) or "Complete the flow-chart below."]
    if (body.get("title") or "").strip():
        lines.append(body["title"].strip())
    lines.append(f"Choose the correct letter, {pool[0]['letter']}–{pool[-1]['letter']}, "
                 f"next to Questions {q_start}–{q_end}.")
    return {
        "group_id": f"g{counter[0]}", "type": "matching_information",
        "question_range": f"{q_start}-{q_end}", "instructions": "\n".join(lines),
        "constraint": "", "context_html": "", "option_pool": pool, "allow_reuse": False,
        "questions": [{
            "number": q_start + i, "text": ji._strip_trailing_input(t.replace("<input>", "").strip()),
            "answer": answers.get(q_start + i, "").strip().upper(), "acceptable_answers": [],
            "options": None, "image_url": None, "explanation": "",
        } for i, t in enumerate(steps)],
    }


# Answer locations set by hand where the automatic search marks the wrong line
# (the audio words differ from the answer, and Jumpinto tags a later line):
# (book, test, question) -> the words to mark; the nearest line holding them is used.
LOCATION_OVERRIDES = {
    (18, 1, 2): "24th of April",   # tag is on the reply "Isn't it the 25th ..."
    (20, 4, 1): "Kings Hotel",     # tag is on the distractor "It's actually on George Street."
    (21, 4, 10): "cinema",         # tag is on the reply, three lines later
}


def _find_variant(text, variants):
    for v in variants:
        if not v:
            continue
        pattern = r"(?<!\w)" + r"\s+".join(re.escape(w) for w in v.split()) + r"(?!\w)"
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.start(), m.end()
    return None


def build_transcript(text_data, groups, overrides=None):
    """
    Returns (segments, transcript_with_markup, locations {N: span}).
    Each question N is located in a sentence Jumpinto tagged with N: the exact
    answer words when they appear there, otherwise the whole sentence.
    """
    tt = text_data["data"]["test_text"]
    raw_segs = tt.get("audioscript") or []
    segments, refs = [], {}
    for i, s in enumerate(raw_segs):
        seg = {"speaker": s.get("speaker", ""), "text": s.get("text", "").strip(),
               "start": s.get("start_time"), "end": s.get("end_time")}
        if s.get("question_ids"):
            seg["q_refs"] = [int(n) for n in s["question_ids"]]
            for n in seg["q_refs"]:
                refs.setdefault(n, []).append(i)
        segments.append(seg)

    marks = {}       # segment index -> [(start, end, N)]
    locations = {}
    for g in groups:
        for q in g["questions"]:
            numbers = q.get("numbers") or [q["number"]]
            variants = [] if g["type"] in ("mcq_single", "mcq_multiple", "matching_information", "map_labelling") \
                else [q.get("answer", "")] + list(q.get("acceptable_answers") or [])
            for pos, n in enumerate(numbers):
                idxs = refs.get(n)
                if not idxs:
                    continue
                chosen, span = None, None
                if overrides and n in overrides:
                    near = sorted(range(len(segments)), key=lambda j: min(abs(j - i) for i in idxs))
                    for j in near:
                        hit = _find_variant(segments[j]["text"], [overrides[n]])
                        if hit:
                            chosen, span = j, hit
                            break
                    if chosen is None:
                        raise SystemExit(f"Q{n}: location override {overrides[n]!r} not in the audioscript")
                for i in ([] if chosen is not None else idxs):
                    hit = _find_variant(segments[i]["text"], variants)
                    if hit:
                        chosen, span = i, hit
                        break
                if chosen is None and variants:
                    # Jumpinto often tags the reply ("No, there's always plenty available.")
                    # rather than the line that says the answer ("Is there parking?"):
                    # look up to 2 lines before and 1 after a tagged line, nearest first.
                    for off in (-1, 1, -2):
                        for i in idxs:
                            j = i + off
                            if 0 <= j < len(segments):
                                hit = _find_variant(segments[j]["text"], variants)
                                if hit:
                                    chosen, span = j, hit
                                    break
                        if chosen is not None:
                            break
                if chosen is None:
                    chosen = idxs[min(pos, len(idxs) - 1)] if len(numbers) > 1 else idxs[-1]
                    span = (0, len(segments[chosen]["text"]))
                locations[n] = segments[chosen]["text"][span[0]:span[1]]
                existing = marks.setdefault(chosen, [])
                if all(span[1] <= a or span[0] >= b for a, b, _ in existing):
                    existing.append((span[0], span[1], n))

    lines, cur_speaker, cur = [], None, []
    for i, seg in enumerate(segments):
        text = seg["text"]
        for a, b, n in sorted(marks.get(i, []), reverse=True):
            text = f"{text[:a]}{{{{{text[a:b]}}}}}[[{n}]]{text[b:]}"
        if seg["speaker"] != cur_speaker and cur:
            lines.append(f"{cur_speaker}: {' '.join(cur)}" if cur_speaker else " ".join(cur))
            cur = []
        cur_speaker = seg["speaker"]
        cur.append(text)
    if cur:
        lines.append(f"{cur_speaker}: {' '.join(cur)}" if cur_speaker else " ".join(cur))
    title = (tt.get("title") or "").strip()
    transcript = "\n\n".join(([title] if title else []) + lines)
    return segments, transcript, locations


def build_test(book, test):
    slug = slug_for(book, test)
    key = json.loads(raw_path(book, test, "answers").read_text(encoding="utf-8"))
    answers = {int(r["question_id"]): (r.get("correct_answer") or "").strip() for r in key}

    parts, counter, numbers_seen = [], [0], []
    for part in PARTS:
        q_body = json.loads(raw_path(book, test, f"part{part}_question").read_text(encoding="utf-8"))
        t_body = json.loads(raw_path(book, test, f"part{part}_text").read_text(encoding="utf-8"))
        blocks = q_body["data"]["test_question"]
        unknown = {b.get("type") for b in blocks} - KNOWN_RAW_TYPES
        if unknown:
            raise SystemExit(f"{slug} part {part}: unmapped Jumpinto types {sorted(unknown)}")

        groups = [convert_block(b, answers, counter) for b in blocks]
        overrides = {n: w for (b, t, n), w in LOCATION_OVERRIDES.items() if (b, t) == (int(book), test)}
        segments, transcript, locations = build_transcript(t_body, groups, overrides)
        for g in groups:
            for q in g["questions"]:
                nums = q.get("numbers") or [q["number"]]
                numbers_seen.extend(nums)
                if nums[0] in locations:
                    q["answer_location"] = locations[nums[0]]

        tt = t_body["data"]["test_text"]
        src = tt.get("audio_src") or ""
        parts.append({
            "part_number":         part,
            "audio_url":           f"{AUDIO_URL_PREFIX}/{slug}-part-{part}.mp3",
            "source_audio_url":    src if src.startswith("http") else AUDIO_CDN + src,
            "audio_duration":      t_body.get("_audio_duration"),
            "transcript":          transcript,
            "transcript_segments": segments,
            "question_groups":     groups,
        })
        print(f"  part {part}: {len(groups)} groups, {len(locations)} answer locations")

    expected = list(range(1, 41))
    if sorted(numbers_seen) != expected:
        raise SystemExit(f"{slug}: question numbers are not exactly 1-40: {sorted(numbers_seen)}")
    missing = [n for n in expected if not answers.get(n)]
    if missing:
        raise SystemExit(f"{slug}: answer key missing for {missing}")

    test_data = {
        "title":           f"Cambridge IELTS {book} Listening Test {test}",
        "slug":            slug,
        "category":        "academic",
        "source_book":     f"Cambridge IELTS {book}",
        "provider":        "cambridge",   # utils/providers.py
        "book":            int(book),
        "test_number":     int(test),
        "total_questions": 40,
        "time_limit":      30,
        "has_transcript":  True,
        "parts":           parts,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{slug}.json"
    out.write_text(json.dumps(test_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  → {out.relative_to(HERE.parent.parent)}")
    return test_data


def main():
    ap = argparse.ArgumentParser(description="Scrape Jumpinto Cambridge IELTS listening tests")
    ap.add_argument("--book", required=True, help="Cambridge book number, e.g. 21")
    ap.add_argument("--test", type=int, choices=[1, 2, 3, 4], help="Only this test")
    ap.add_argument("--offline", action="store_true", help="Rebuild from saved raw files only")
    args = ap.parse_args()
    tests = [args.test] if args.test else [1, 2, 3, 4]

    if not args.offline:
        run_capture(args.book, tests)
    failed = []
    for test in tests:
        print(f"\n→ build book {args.book} test {test}")
        try:
            build_test(args.book, test)
        except (SystemExit, FileNotFoundError) as e:
            print(f"  ✗ {e}")
            failed.append(test)
    if failed:
        sys.exit(f"\nbuild failed for book {args.book} tests {failed}")


if __name__ == "__main__":
    main()
