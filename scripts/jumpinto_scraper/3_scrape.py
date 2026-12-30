"""
3_scrape.py — Jumpinto Cambridge IELTS Reading scraper (Academic and General Training)
=====================================================================================
Academic tests have 3 parts. General Training tests (--track general-training) have
5, sometimes 6 (Sections 1 and 2 hold two short texts each); the part count is read
from Jumpinto's API before the capture. For each reading page:
  1. Navigate to the page (Mock Test mode is default)
  2. Intercept get-test-question and get-test-text API calls (questions + passage)
  3. Click Mock Test → paper plane → Submit → capture POST answer response
  4. Extract correct answers from the post-submit DOM / API response
  5. Assemble ScoreMate test_json and write to output/scraped/

Question type mapping:
  option-true-false    → tfng
  option-yes-no        → ynng
  option-abc           → mcq_single
  checkbox             → mcq_single  (multi-select, captured as two separate answers)
  input-note           → note_completion
  input-sentence       → sentence_completion
  input-summary        → summary_completion
  select-section       → matching_information
  select-given-list    → matching_information
  select-summary-given-list → summary_completion

Usage:
    cd /Users/shib.bose/Desktop/ScoreMate
    source venv/bin/activate
    python scripts/jumpinto_scraper/3_scrape.py
    python scripts/jumpinto_scraper/3_scrape.py --test 1   # single test
    python scripts/jumpinto_scraper/3_scrape.py --book 21 --track general-training --test 1

General Training output: slug cambridge-ielts-<book>-general-reading-test-<n>, category
"general" (ScoreMate's name for the track); raw captures book<B>_gt_test<T>_part<P>.json.
"""

import json
import re
import time
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright, Page

# ── Config ─────────────────────────────────────────────────────────────────
AUTH_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJpc3MiOiJodHRwczovL3d3dy5qdW1waW50by5jb20iLCJzdWIiOiI5T2Jxc2JhSUZaSHQyNjA4"
    "MjFCRCIsImlhdCI6MTc4ODgxMzYwOCwiZXhwIjoxODIwMzQ5NjA4LCJqdGkiOiI4NDY0M2ViOS03"
    "ZGMzLTRjODgtYjAzMC0xODFiMjQ4YmNjZWIifQ.7DD76i1S8vwkOpcZS8dxeHYqZ2v0NAugxR8EM3WWph4"
)
BASE_URL   = "https://www.jumpinto.com"
BOOK       = "19"
TESTS      = [1, 2, 3, 4]
PARTS      = [1, 2, 3]                 # Academic; General Training reads its count from the API
TRACK      = "academic"                # Jumpinto's series_type: "academic" | "general-training"
MAX_PARTS  = 8                         # General Training: parts probed when counting

SCRAPED_DIR = Path(__file__).parent / "output" / "scraped"
RAW_DIR     = Path(__file__).parent / "output" / "raw_api"
SCRAPED_DIR.mkdir(parents=True, exist_ok=True)
RAW_DIR.mkdir(parents=True, exist_ok=True)
# Repo-relative so LOCAL: refs resolve when upload_tests.py runs from the repo root
IMG_DIR_REL = Path("scripts/jumpinto_scraper/output/images")
IMG_DIR     = Path(__file__).parent / "output" / "images"


def _download_image(img_name: str):
    """Fetch a jumpinto exam image (e.g. a16t4r1.jpg) once; return repo-relative path."""
    import urllib.request
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    dest = IMG_DIR / img_name
    if not dest.exists():
        # a16t4r1.jpg lives under image/a16/; a General Training image ("g16...") under image/g16/
        book = re.match(r"([ag])(\d+)", img_name)
        folder = f"{book.group(1)}{book.group(2)}" if book else f"a{BOOK}"
        url = f"{BASE_URL}/resource/exam/ielts/image/{folder}/{img_name}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0",
            "Cookie": f"assessment_access_token={AUTH_TOKEN}",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                dest.write_bytes(r.read())
            print(f"    📷  Downloaded {img_name}")
        except Exception as e:
            print(f"    ⚠️  Image download failed {url}: {e}")
            return None
    return IMG_DIR_REL / img_name

AUTH_COOKIE = {
    "name": "assessment_access_token", "value": AUTH_TOKEN,
    "domain": "www.jumpinto.com", "path": "/",
    "httpOnly": True, "secure": True, "sameSite": "Strict",
}

# ── Passage text extraction ─────────────────────────────────────────────────

def _paragraph_text(par: dict) -> str:
    """Join a paragraph's sentence fragments (jumpinto splits sentences at evidence spans)."""
    fragments = []
    for grp in par.get("items", []):
        if not isinstance(grp, dict):
            continue
        for sent in grp.get("items", []):
            if not isinstance(sent, dict):
                continue
            t = sent.get("sentence_raw") or _collect_raw_text(sent)
            if t and t.strip():
                fragments.append(t.strip())
    text = re.sub(r"\s{2,}", " ", " ".join(fragments))
    return re.sub(r"\s+([,.;:!?])", r"\1", text).strip()


def extract_passage_text(text_data: dict) -> dict:
    """
    Parse get-test-text response →
      {"title", "subtitle", "sections": [{"label", "heading", "paragraphs"}], "glossary", "footer"}
    section.title in the source is the paragraph letter (A, B, …) for lettered passages.
    """
    test_text = text_data.get("data", {}).get("test_text", {})
    article   = test_text.get("article", {})
    title     = article.get("title", test_text.get("title", ""))
    sections_raw = article.get("sections", [])

    sections = []
    for sec_obj in sections_raw:
        label = (sec_obj.get("title") or "").strip()
        heading = ""
        paragraphs = []
        for item in sec_obj.get("items", []):
            itype = item.get("type", "") or ""
            if itype.startswith("heading") or itype in ("h2", "h3"):
                heading = _collect_raw_text(item).strip()
                continue
            text = _paragraph_text(item)
            if text:
                paragraphs.append(text)
        if paragraphs:
            sections.append({"label": label, "heading": heading, "paragraphs": paragraphs})

    if not sections:
        # Fallback: just grab all sentence_raw strings recursively
        all_sentences = []
        _collect_sentences(article, all_sentences)
        if all_sentences:
            sections = [{"label": "", "heading": "", "paragraphs": all_sentences}]

    def _lines(key):
        return [s.strip() for s in article.get(key, []) if isinstance(s, str) and s.strip()]

    return {
        "title": title,
        "subtitle": " ".join(_lines("subtitles")),
        "sections": sections,
        "glossary": _lines("glossary"),
        "footer": _lines("footer"),
    }


def _collect_raw_text(obj) -> str:
    """Recursively collect text content from a nested token structure."""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        if "sentence_raw" in obj:
            return obj["sentence_raw"]
        if "span" in obj:
            return obj["span"]
        if "content" in obj:
            return obj["content"]
        parts = []
        for k in ("items", "blocks"):
            for child in obj.get(k, []):
                parts.append(_collect_raw_text(child))
        return "".join(parts)
    if isinstance(obj, list):
        return "".join(_collect_raw_text(x) for x in obj)
    return ""


def _collect_sentences(obj, out: list):
    """Collect all sentence_raw values recursively."""
    if isinstance(obj, dict):
        if "sentence_raw" in obj:
            s = obj["sentence_raw"].strip()
            if s:
                out.append(s)
        for v in obj.values():
            _collect_sentences(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_sentences(item, out)


# ── Answer extraction from DOM ──────────────────────────────────────────────

def extract_dom_answers(page: Page, q_start: int, q_end: int) -> dict:
    """
    After submitting, extract correct answers from the DOM.
    Returns {question_number: answer_string}
    """
    answers = {}
    try:
        raw = page.evaluate("""
        () => {
            const result = {};

            // Strategy 1: data-question-number or data-q attributes with answer content
            document.querySelectorAll('[data-question-number], [data-q]').forEach(el => {
                const num = el.getAttribute('data-question-number') || el.getAttribute('data-q');
                // Look for a sibling or child that has the correct answer
                const ansEl = el.querySelector('[class*="correct"], [class*="answer"], [class*="Answer"]');
                if (ansEl) {
                    result['q_' + num] = ansEl.innerText?.trim();
                }
            });

            // Strategy 2: Look for answer reveal elements after submit
            // The site typically shows correct answer in a styled element with blur/reveal
            document.querySelectorAll('[class*="answer-key"], [class*="answerKey"], [class*="correct-answer"]').forEach((el, i) => {
                result['ak_' + i] = el.innerText?.trim();
            });

            // Strategy 3: Find all elements that look like answer badges
            document.querySelectorAll('[class*="badge"], [class*="chip"], [class*="tag"]').forEach((el, i) => {
                const text = el.innerText?.trim();
                if (text && text.length < 50) {
                    result['badge_' + i] = {text, cls: el.className?.slice(0,100)};
                }
            });

            // Strategy 4: Get full body text for manual parsing
            result['_body_text'] = document.body.innerText;

            return result;
        }
        """)
        answers = raw
    except Exception as e:
        print(f"     ⚠️  DOM extraction error: {e}")
    return answers


def parse_answers_from_body_text(body_text: str, q_start: int, q_end: int,
                                  q_type: str) -> dict:
    """
    Parse correct answers from the full body text after submit.
    Looks for patterns like:  "1  FALSE", "Q1: NOT GIVEN", etc.
    Returns {question_number: answer}
    """
    answers = {}
    lines = body_text.split("\n")

    # Build a lookup of answer patterns for each question number
    for q_num in range(q_start, q_end + 1):
        # Try to find the answer near the question number
        for i, line in enumerate(lines):
            line = line.strip()
            # Look for lines starting with the question number
            if re.match(rf"^{q_num}\b", line) or f"Q{q_num}" in line:
                # Check this line and the next few for the answer
                for candidate in lines[i:i+5]:
                    candidate = candidate.strip()
                    # TF/NG answers
                    if q_type in ("tfng", "option-true-false"):
                        m = re.search(r"\b(TRUE|FALSE|NOT GIVEN)\b", candidate, re.IGNORECASE)
                        if m:
                            answers[q_num] = m.group(1).upper()
                            break
                    elif q_type in ("ynng", "option-yes-no"):
                        m = re.search(r"\b(YES|NO|NOT GIVEN)\b", candidate, re.IGNORECASE)
                        if m:
                            answers[q_num] = m.group(1).upper()
                            break
                    # MCQ: single letter A-H
                    elif q_type in ("option-abc", "mcq_single"):
                        m = re.search(r"\b([A-H])\b", candidate)
                        if m:
                            answers[q_num] = m.group(1).upper()
                            break
                    # Input: word or phrase
                    elif "input" in q_type:
                        if len(candidate) > 0 and len(candidate) < 60:
                            answers[q_num] = candidate
                            break

    return answers


# ── Question group assembly ─────────────────────────────────────────────────

LETTER_MAP = "ABCDEFGHIJ"


def _desc_intro_html(desc: dict, q_start: int, q_end: int) -> str:
    """
    jumpinto's own intro lines for a block (desc.text) as <p> HTML, placeholders filled.
    Standard answer lines ("Choose the correct letter… in boxes…") are added by the
    ScoreMate renderer, so only the source-specific lines are stored.
    """
    lines = desc.get("textReadable") or desc.get("text") or []
    if isinstance(lines, str):
        lines = [lines]
    opt = desc.get("optionRange") or desc.get("sectionRange") or []
    opt_range = f"{opt[0]}-{opt[1]}" if len(opt) == 2 else ""
    out = []
    for line in lines:
        line = line.replace("<question-range>", f"{q_start}-{q_end}")
        line = line.replace("<option-range>", opt_range)
        if line.strip():
            out.append(f"<p>{line.strip()}</p>")
    return "".join(out)


def _input_replacer(q_start: int):
    """re.sub callback turning each successive <input> into [[N]] starting at q_start."""
    counter = [q_start]

    def _r(_m):
        tag = f"[[{counter[0]}]]"
        counter[0] += 1
        return tag
    return _r


def _strip_trailing_input(text: str) -> str:
    return re.sub(r"\s*<input>\s*$", "", text).strip()


def _summary_html(body: dict, q_start: int) -> str:
    """Summary items are consecutive sentences of one paragraph, under an optional title."""
    text = " ".join(
        (i.strip() if isinstance(i, str) else _collect_raw_text(i))
        for i in body.get("items", [])
    )
    text = re.sub(r"<input>", _input_replacer(q_start), text)
    title = (body.get("title") or "").strip()
    return (f"<h4>{title}</h4>" if title else "") + f"<p>{text}</p>"


def _li_html(item, replacer) -> str:
    """One bullet. A {"prefix": ..., "items": [...]} entry becomes a bullet holding
    its prefix and a nested list, e.g. "the bats" followed by three sub-bullets."""
    if isinstance(item, dict) and "prefix" in item and not isinstance(item.get("items"), list):
        # A prefix on its own: "Definition: an animal or plant that ..."
        return f"<li>{re.sub(r'<input>', replacer, (item.get('prefix') or '').strip())}</li>"
    if isinstance(item, dict) and isinstance(item.get("items"), list):
        prefix = re.sub(r"<input>", replacer, (item.get("prefix") or "").strip())
        inner = "".join(_li_html(i, replacer) for i in item["items"])
        # No prefix: the items are plain sibling bullets
        return f"<li>{prefix}<ul>{inner}</ul></li>" if prefix else inner
    text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
    return f"<li>{re.sub(r'<input>', replacer, text)}</li>"


def _cell_html(cell, replacer) -> str:
    """Table cell: a string, a {"title": ...} row label, or a list rendered as bullets."""
    if isinstance(cell, list):
        return "<ul>" + "".join(_li_html(c, replacer) for c in cell) + "</ul>"
    if isinstance(cell, dict) and "title" in cell:
        cell = cell["title"]
    text = cell if isinstance(cell, str) else _collect_raw_text(cell)
    return re.sub(r"<input>", replacer, text.strip())


def _table_row_html(row, r_idx: int, replacer) -> str:
    """A row is a list of cells, or {"type": "td", "items": [cells]}. A row that starts
    with a {"title": ...} label gets that label as a row header; otherwise the first
    row is the column header row."""
    if isinstance(row, dict):
        row = row.get("items", [])
    has_label = any(isinstance(c, dict) and "title" in c for c in row)
    cells = []
    for c in row:
        if has_label:
            tag = "th" if isinstance(c, dict) and "title" in c else "td"
        else:
            tag = "th" if r_idx == 0 else "td"
        cells.append(f"<{tag}>{_cell_html(c, replacer)}</{tag}>")
    return f"<tr>{''.join(cells)}</tr>"


def build_question_group(q_block: dict, answers_by_number: dict,
                          group_counter: list) -> dict:
    """
    Convert a jumpinto question block to a ScoreMate question group.
    answers_by_number: {q_number: answer_string}
    """
    q_type_raw = q_block.get("type", "unknown")
    q_start    = q_block.get("start", 1)
    q_end      = q_block.get("end", q_start)
    body       = q_block.get("body", {})
    desc       = q_block.get("desc", {})

    group_counter[0] += 1
    group_id = f"g{group_counter[0]}"

    # Build base group
    group = {
        "group_id": group_id,
        "type": "short_answer",  # default
        "question_range": f"{q_start}-{q_end}",
        "instructions": "",
        "constraint": "",
        "context_html": "",
        "option_pool": [],
        "allow_reuse": False,
        "questions": [],
    }

    questions = []

    # ── option-true-false → tfng ──────────────────────────────────────────
    if q_type_raw == "option-true-false":
        group["type"] = "tfng"
        items = body.get("items", [])
        for i, item_text in enumerate(items):
            num = q_start + i
            questions.append({
                "number": num,
                "text": item_text.strip() if isinstance(item_text, str) else _collect_raw_text(item_text),
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── option-yes-no → ynng ──────────────────────────────────────────────
    elif q_type_raw == "option-yes-no":
        group["type"] = "ynng"
        items = body.get("items", [])
        for i, item_text in enumerate(items):
            num = q_start + i
            questions.append({
                "number": num,
                "text": item_text.strip() if isinstance(item_text, str) else _collect_raw_text(item_text),
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── option-abc → mcq_single ───────────────────────────────────────────
    elif q_type_raw == "option-abc":
        group["type"] = "mcq_single"
        items = body.get("items", [])
        for i, item in enumerate(items):
            num = q_start + i
            if isinstance(item, dict):
                q_text  = item.get("title", "")
                options_raw = item.get("options", [])
            else:
                q_text  = _collect_raw_text(item)
                options_raw = []

            options = []
            for j, opt in enumerate(options_raw):
                opt_text = opt.strip() if isinstance(opt, str) else _collect_raw_text(opt)
                options.append({"letter": LETTER_MAP[j], "text": opt_text})

            questions.append({
                "number": num,
                "text": q_text.strip(),
                "answer": answers_by_number.get(num, ""),
                "options": options if options else None,
                "image_url": None,
                "explanation": "",
            })

    # ── checkbox → mcq_choose_2 / mcq_choose_3 ────────────────────────────
    elif q_type_raw == "checkbox":
        quantity = q_end - q_start + 1
        group["type"] = "mcq_choose_3" if quantity == 3 else "mcq_choose_2"
        q_title = (body.get("title", "") or "").strip()
        options = []
        for j, opt in enumerate(body.get("options", [])):
            opt_text = opt.strip() if isinstance(opt, str) else _collect_raw_text(opt)
            options.append({"letter": LETTER_MAP[j], "text": opt_text})

        # Each question stores the full correct set (scoring accepts any letter in it)
        letters = []
        for num in range(q_start, q_end + 1):
            for part in re.split(r"[,/\s]+", str(answers_by_number.get(num, ""))):
                if part and part.upper() not in letters:
                    letters.append(part.upper())
        full_set = " / ".join(sorted(letters))

        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": q_title,
                "answer": full_set,
                "options": options,
                "image_url": None,
                "explanation": "",
            })

    # ── input-note → note_completion ──────────────────────────────────────
    elif q_type_raw == "input-note":
        group["type"] = "note_completion"
        group["constraint"] = desc.get("constraint", "")
        replacer = _input_replacer(q_start)

        def _replace_inputs(text: str) -> str:
            return re.sub(r"<input>", replacer, text)

        rows = body.get("items", [])
        html_parts = []
        top_title = body.get("title", "")
        if top_title:
            html_parts.append(f"<h4>{top_title}</h4>")

        if isinstance(rows, list) and any(isinstance(r, dict) and "title" in r for r in rows):
            # Headings and titled sub-sections, mixed with bullet lists — e.g.:
            # [{"title": "Construction"},                       heading only
            #  {"title": "Stage 1:", "items": ["...<input>..."]}, titled bullets
            #  ["...<input>..."]]                                 bare bullets
            # A section may also carry a "prefix" that leads its bullets.
            # A title can hold a blank too ("Excavations of rock shelters inside <input> ...").
            open_ul = False
            for row in rows:
                is_titled = isinstance(row, dict) and "title" in row
                if is_titled:
                    if open_ul:
                        html_parts.append("</ul>"); open_ul = False
                    sec_title = (row.get("title") or "").strip()
                    if sec_title:
                        html_parts.append(f"<p><strong>{_replace_inputs(sec_title)}</strong></p>")
                    items = row.get("items")
                    if items is None:
                        continue
                    if (row.get("prefix") or "").strip():
                        # "Discovery" + prefix "Qumran, 1946/7": the prefix leads the bullets
                        items = [{"prefix": row["prefix"], "items": items}]
                else:
                    items = row if isinstance(row, list) else [row]
                if not open_ul:
                    html_parts.append("<ul>"); open_ul = True
                for raw_item in items:
                    html_parts.append(_li_html(raw_item, replacer))
                if is_titled:
                    html_parts.append("</ul>"); open_ul = False
            if open_ul:
                html_parts.append("</ul>")
        elif isinstance(rows, list) and rows and isinstance(rows[0], list):
            # items is a list of rows, each row a list of strings (table-like notes)
            for row in rows:
                row_parts = []
                for cell in row:
                    cell_text = cell.strip() if isinstance(cell, str) else _collect_raw_text(cell)
                    row_parts.append(_replace_inputs(cell_text))
                html_parts.append("<p>" + "  ".join(row_parts) + "</p>")
        else:
            # Flat list of bullet strings
            html_parts.append("<ul>")
            for item in rows:
                html_parts.append(_li_html(item, replacer))
            html_parts.append("</ul>")

        group["context_html"] = "\n".join(html_parts)

        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": "",
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── input-sentence → sentence_completion ──────────────────────────────
    elif q_type_raw == "input-sentence":
        group["type"] = "sentence_completion"
        group["constraint"] = desc.get("constraint", "")
        replacer = _input_replacer(q_start)
        lines = []
        for item in body.get("items", []):
            item_text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
            lines.append(f"<p>{re.sub(r'<input>', replacer, item_text)}</p>")
        group["context_html"] = "\n".join(lines)

        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": "",
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── input-summary → summary_completion ────────────────────────────────
    elif q_type_raw == "input-summary":
        group["type"] = "summary_completion"
        group["constraint"] = desc.get("constraint", "")
        group["context_html"] = _summary_html(body, q_start)

        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": "",
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── select-section → matching_information (paragraph matching) ─────────
    elif q_type_raw == "select-section":
        group["type"] = "matching_information"
        sec_range = desc.get("sectionRange", ["A", "G"])
        group["section_type"] = desc.get("sectionType", "paragraph")
        group["instructions"] = _desc_intro_html(desc, q_start, q_end)
        group["option_pool"] = [
            {"letter": chr(c), "text": f"{group['section_type'].title()} {chr(c)}"}
            for c in range(ord(sec_range[0]), ord(sec_range[1]) + 1)
        ]
        group["allow_reuse"] = bool(desc.get("nb", False))
        for i, item in enumerate(body.get("items", [])):
            num = q_start + i
            item_text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
            questions.append({
                "number": num,
                "text": _strip_trailing_input(item_text),
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── select-section-given-list → matching_headings (roman-numeral list) ──
    elif q_type_raw == "select-section-given-list":
        group["type"] = "matching_headings"
        group["section_type"] = desc.get("sectionType", "paragraph")
        group["instructions"] = _desc_intro_html(desc, q_start, q_end)
        group["allow_reuse"] = bool(desc.get("nb", False))
        group["option_pool_label"] = (body.get("listTitle") or "List of Headings").strip()
        romans = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
                  "xi", "xii", "xiii", "xiv", "xv"]
        group["option_pool"] = [
            {"letter": romans[j] if j < len(romans) else str(j + 1),
             "text": entry.strip() if isinstance(entry, str) else _collect_raw_text(entry)}
            for j, entry in enumerate(body.get("list", []))
        ]
        for i, item in enumerate(body.get("items", [])):
            num = q_start + i
            item_text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
            questions.append({
                "number": num,
                "text": _strip_trailing_input(item_text),
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── select-given-list / select-ending-given-list → named-list matching ──
    elif q_type_raw in ("select-given-list", "select-ending-given-list"):
        is_endings = q_type_raw == "select-ending-given-list"
        group["type"] = "matching_sentence_endings" if is_endings else "matching_features"
        opt_range = desc.get("optionRange", ["A", "D"])
        group["instructions"] = _desc_intro_html(desc, q_start, q_end)
        group["allow_reuse"] = bool(desc.get("nb", False))
        group["option_pool_label"] = (body.get("listTitle") or "").strip()
        group["option_pool"] = [
            {"letter": chr(ord(opt_range[0]) + j),
             "text": entry.strip() if isinstance(entry, str) else _collect_raw_text(entry)}
            for j, entry in enumerate(body.get("list", []))
        ]
        for i, item in enumerate(body.get("items", [])):
            num = q_start + i
            item_text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
            questions.append({
                "number": num,
                "text": _strip_trailing_input(item_text),
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── select-summary-given-list → summary_completion with word bank ──────
    elif q_type_raw == "select-summary-given-list":
        group["type"] = "summary_completion"
        opt_range = desc.get("optionRange", ["A", "J"])
        group["option_pool"] = [
            {"letter": chr(ord(opt_range[0]) + j),
             "text": word.strip() if isinstance(word, str) else _collect_raw_text(word)}
            for j, word in enumerate(body.get("list", []))
        ]
        group["context_html"] = _summary_html(body, q_start)
        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": "",
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── input-table → table_completion ─────────────────────────────────────
    elif q_type_raw == "input-table":
        group["type"] = "table_completion"
        group["constraint"] = desc.get("constraint", "")
        replacer = _input_replacer(q_start)
        rows = body.get("items", [])
        html = []
        title = (body.get("title") or "").strip()
        if title:
            html.append(f"<h4>{title}</h4>")
        html.append('<table class="completion-table">')
        for r_idx, row in enumerate(rows):
            html.append(_table_row_html(row, r_idx, replacer))
        html.append("</table>")
        group["context_html"] = "\n".join(html)
        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": "",
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── input-flowchart → flow_chart_completion ────────────────────────────
    elif q_type_raw == "input-flowchart":
        group["type"] = "flow_chart_completion"
        group["constraint"] = desc.get("constraint", "")
        replacer = _input_replacer(q_start)
        html = []
        title = (body.get("title") or "").strip()
        if title:
            html.append(f"<h4>{title}</h4>")
        steps = body.get("items", [])
        for s_idx, step in enumerate(steps):
            text = step if isinstance(step, str) else _collect_raw_text(step)
            html.append(f'<div class="flowchart-box">{re.sub(r"<input>", replacer, text)}</div>')
            if s_idx < len(steps) - 1:
                html.append('<div class="flowchart-arrow">&#8595;</div>')
        group["context_html"] = "\n".join(html)
        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": "",
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── input-diagram → diagram_labeling (image + labelled inputs) ─────────
    elif q_type_raw == "input-diagram":
        group["type"] = "diagram_labeling"
        group["constraint"] = desc.get("constraint", "")
        group["instructions"] = _desc_intro_html(desc, q_start, q_end)  # "Label the diagrams below."
        img_name = (body.get("img") or "").strip()
        local = _download_image(img_name) if img_name else None
        group["image_url"] = f"LOCAL:{local.as_posix()}" if local else None
        # body.items is either flat label strings or [{title, items}] sub-diagrams.
        # jumpinto shows the image, then a bordered note box: <h4>title</h4> + bullets
        # with the numbered blank in place, so build context_html the same way.
        labels = []
        sections = []
        for entry in body.get("items", []):
            if isinstance(entry, dict):
                sections.append(((entry.get("title") or "").strip(), entry.get("items", [])))
                labels.extend(entry.get("items", []))
            else:
                if not sections or sections[-1][0]:
                    sections.append(("", []))
                sections[-1][1].append(entry)
                labels.append(entry)
        replacer = _input_replacer(q_start)
        html = []
        for title, items in sections:
            if title:
                html.append(f"<h4>{title}</h4>")
            lis = "".join(
                "<li>" + re.sub(r"<input>", replacer,
                                re.sub(r"\s+", " ", it if isinstance(it, str) else _collect_raw_text(it)).strip())
                + "</li>"
                for it in items
            )
            html.append(f"<ul>{lis}</ul>")
        group["context_html"] = "\n".join(html)
        num = q_start
        for lab in labels:
            text = lab if isinstance(lab, str) else _collect_raw_text(lab)
            text = re.sub(r"\s+", " ", text).strip()
            for _ in range(text.count("<input>")):
                questions.append({
                    "number": num,
                    "text": text.replace("<input>", "__________", 1).replace("<input>", "…"),
                    "answer": answers_by_number.get(num, ""),
                    "options": None,
                    "image_url": None,
                    "explanation": "",
                })
                num += 1

    # ── input-answer → short_answer (question + text box) ──────────────────
    elif q_type_raw == "input-answer":
        group["type"] = "short_answer"
        group["constraint"] = desc.get("constraint", "")
        for i, item in enumerate(body.get("items", [])):
            num = q_start + i
            title = item.get("title", "") if isinstance(item, dict) else str(item)
            questions.append({
                "number": num,
                "text": _strip_trailing_input(re.sub(r"\s+", " ", title).strip()),
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    else:
        print(f"    ⚠️  Unmapped jumpinto type '{q_type_raw}' (Q{q_start}-{q_end}) — stored as short_answer")
        group["type"] = "short_answer"
        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": "",
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    group["questions"] = questions
    return group


def _word_for_num(n: int) -> str:
    return {1: "ONE", 2: "TWO", 3: "THREE", 4: "FOUR"}.get(n, str(n))


# ── Submit flow & answer capture ────────────────────────────────────────────

def submit_and_get_answers(page: Page, q_start: int, q_end: int,
                            question_blocks: list) -> dict:
    """
    Click Mock Test → paper plane → confirm submit → extract answers from DOM.
    Returns {question_number: answer_string}
    """
    captured_submit_response = {}

    def on_post_response(response):
        url = response.url
        if "jumpinto.com/api" in url and response.status < 400:
            try:
                ct = response.headers.get("content-type", "")
                if "json" in ct and any(k in url for k in ["submit", "answer", "result", "check", "correct"]):
                    body = response.json()
                    captured_submit_response[url] = body
                    print(f"     📡 Submit response: {url.split('?')[0].split('/')[-1]}")
            except Exception:
                pass

    page.on("response", on_post_response)

    try:
        # Step 1: Click "Mock Test" span/dropdown
        mock_test_clicked = False
        for sel in ['span:text("Mock Test")', 'button:has-text("Mock Test")',
                    '[class*="mock"]', 'text=Mock Test']:
            try:
                el = page.locator(sel).first
                if el.count() > 0:
                    el.click()
                    mock_test_clicked = True
                    print("     ✓  Clicked 'Mock Test'")
                    time.sleep(0.8)
                    break
            except Exception:
                pass

        # Step 2: Click paper plane icon
        # The paper plane SVG path contains '3.714 3.048'
        paper_plane_clicked = False

        # Try via SVG path content
        try:
            paper = page.locator('path[d*="3.714"]').first
            if paper.count() > 0:
                paper.click(force=True)
                paper_plane_clicked = True
                print("     ✓  Clicked paper plane (via SVG path)")
                time.sleep(1)
        except Exception:
            pass

        # Try parent button of paper plane
        if not paper_plane_clicked:
            for sel in [
                'button:has(path[d*="3.714"])',
                '[role="button"]:has(path[d*="3.714"])',
                'button[title*="Submit" i]',
                'button[aria-label*="Submit" i]',
            ]:
                try:
                    el = page.locator(sel).first
                    if el.count() > 0:
                        el.click()
                        paper_plane_clicked = True
                        print(f"     ✓  Clicked paper plane ({sel})")
                        time.sleep(1)
                        break
                except Exception:
                    pass

        if not paper_plane_clicked:
            print("     ⚠️  Could not find paper plane button — trying keyboard shortcut")

        # Step 3: Handle confirmation popup. Block on the actual
        # submit-answer-by-task network response instead of guessing a sleep —
        # it's the authoritative answer-key source and arrives on its own
        # schedule, independent of the UI confirmation click.
        time.sleep(1)
        confirm_clicked = False
        submit_response_body = None
        try:
            with page.expect_response(
                lambda r: "submit-answer-by-task" in r.url, timeout=15000
            ) as resp_info:
                for sel in [
                    'button:has-text("Submit")',
                    'button:has-text("Confirm")',
                    'button:has-text("Yes")',
                    '[class*="confirm"] button',
                    '[class*="modal"] button:last-child',
                    'dialog button',
                ]:
                    try:
                        el = page.locator(sel).last
                        if el.count() > 0:
                            el.click()
                            confirm_clicked = True
                            print(f"     ✓  Clicked confirm ({sel})")
                            break
                    except Exception:
                        pass
            submit_response_body = resp_info.value.json()
        except Exception as e:
            print(f"     ⚠️  Did not observe submit-answer-by-task response: {e}")

        if not confirm_clicked:
            print("     ⚠️  No confirmation dialog found — may have submitted directly")

        # Step 4: Extract answers — prefer the captured submit-answer-by-task
        # response (clean question_id -> correct_answer pairs) over DOM scraping
        answers = {}
        if submit_response_body is not None:
            for row in (submit_response_body or {}).get("data") or []:
                if not isinstance(row, dict):
                    continue
                qid, ans = row.get("question_id"), row.get("correct_answer")
                if qid is None or ans is None:
                    continue
                try:
                    answers[int(qid)] = ans
                except (TypeError, ValueError):
                    pass
        if not answers:
            answers = _extract_answers_from_submit_response(captured_submit_response)
        if len(answers) < (q_end - q_start + 1):
            dom_answers = _extract_answers_post_submit(page, q_start, q_end, question_blocks)
            for q_num, ans in dom_answers.items():
                answers.setdefault(q_num, ans)
        return answers

    except Exception as e:
        print(f"     ❌  Submit flow error: {e}")
        return {}
    finally:
        page.remove_listener("response", on_post_response)


def _extract_answers_from_submit_response(captured_submit_response: dict) -> dict:
    """
    Pull {question_number: correct_answer} straight out of the
    submit-answer-by-task JSON response, e.g.:
      {"data": [{"question_id": "14", "correct_answer": "C", ...}, ...]}
    This is the authoritative source — far more reliable than DOM scraping.
    """
    answers = {}
    for url, body in captured_submit_response.items():
        if "submit-answer-by-task" not in url:
            continue
        rows = (body or {}).get("data")
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            qid = row.get("question_id")
            ans = row.get("correct_answer")
            if qid is None or ans is None:
                continue
            try:
                answers[int(qid)] = ans
            except (TypeError, ValueError):
                pass
    return answers


def _extract_answers_post_submit(page: Page, q_start: int, q_end: int,
                                  question_blocks: list) -> dict:
    """
    Extract answers from the page DOM after submission.
    The answers are in the DOM (blurred visually but readable via JS).
    """
    answers = {}

    try:
        raw = page.evaluate(f"""
        () => {{
            const answers = {{}};
            const start = {q_start};
            const end = {q_end};

            // Find all question containers — look for numbered question divs
            // Common pattern: element with number label + answer element nearby
            const bodyText = document.body.innerText;
            answers['_body_text'] = bodyText;

            // Try to find answer-reveal elements
            // After submit, jumpinto shows answers next to questions
            const allEls = document.querySelectorAll('*');
            const answerEls = [];

            for (const el of allEls) {{
                const cls = (typeof el.className === 'string')
                    ? el.className
                    : (el.className && el.className.baseVal) || '';
                const text = el.innerText?.trim() || '';
                if ((cls.includes('answer') || cls.includes('Answer') ||
                     cls.includes('correct') || cls.includes('Correct') ||
                     cls.includes('result') || cls.includes('Result')) &&
                    text.length > 0 && text.length < 100 &&
                    el.children.length === 0) {{
                    answerEls.push({{cls, text}});
                }}
            }}
            answers['_answer_els'] = answerEls.slice(0, 100);

            return answers;
        }}
        """)

        body_text = raw.get("_body_text", "")
        answer_els = raw.get("_answer_els", [])

        print(f"     🔍 Found {len(answer_els)} answer-like elements")

        # Parse body text for answers
        # After submit, the page typically shows:
        #   "1  FALSE  Your answer: NOT GIVEN" or similar
        for q_num in range(q_start, q_end + 1):
            for block in question_blocks:
                if block.get("start") <= q_num <= block.get("end"):
                    qtype = block.get("type", "")
                    ans = _parse_answer_from_text(body_text, q_num, qtype)
                    if ans:
                        answers[q_num] = ans
                    break

        # Also try answer elements
        if not answers:
            for el in answer_els:
                text = el.get("text", "")
                cls  = el.get("cls", "")
                for pattern, qtype in [
                    (r"\b(TRUE|FALSE|NOT GIVEN)\b", "tfng"),
                    (r"\b(YES|NO|NOT GIVEN)\b", "ynng"),
                    (r"^([A-H])$", "mcq"),
                ]:
                    m = re.search(pattern, text, re.IGNORECASE)
                    if m:
                        # Can't tell question number from text alone here
                        pass

    except Exception as e:
        print(f"     ⚠️  Answer extraction error: {e}")

    return answers


def _parse_answer_from_text(body_text: str, q_num: int, q_type_raw: str) -> str:
    """Parse a single answer from the full body text."""
    # After submit, jumpinto shows the answer near the question number
    # Common patterns:
    #   "7  NOT GIVEN"
    #   "Correct answer: FALSE"
    #   "7\nFALSE"
    patterns_by_type = {
        "option-true-false": r"\b(TRUE|FALSE|NOT GIVEN)\b",
        "option-yes-no":     r"\b(YES|NO|NOT GIVEN)\b",
        "option-abc":        r"^([A-H])$",
        "checkbox":          r"^([A-H])$",
        "input-note":        r"^([A-Za-z][A-Za-z\s\-']{0,40})$",
        "input-sentence":    r"^([A-Za-z][A-Za-z\s\-']{0,40})$",
        "input-summary":     r"^([A-Za-z][A-Za-z\s\-']{0,40})$",
        "select-section":    r"^([A-G])$",
        "select-given-list": r"^([A-J])$",
        "select-summary-given-list": r"^([A-J])$",
    }
    pattern = patterns_by_type.get(q_type_raw, r"(.+)")

    # Look for the answer near the question number in body text
    lines = body_text.split("\n")
    for i, line in enumerate(lines):
        line_stripped = line.strip()
        # Match lines that start with or contain just the question number
        if re.match(rf"^{q_num}\b|^\s*{q_num}\s*$", line_stripped):
            # Search in the next 10 lines for the answer
            window = "\n".join(lines[i:min(i+10, len(lines))])
            # Special case: "Correct answer: X"
            m = re.search(r"(?:Correct answer|Answer|ANSWER)[\s:]+(.+)", window, re.IGNORECASE)
            if m:
                return m.group(1).strip()
            # Try pattern match in window
            for candidate_line in lines[i:min(i+8, len(lines))]:
                m = re.search(pattern, candidate_line.strip(), re.IGNORECASE)
                if m:
                    return m.group(1).strip()
    return ""


# ── Main scraper ────────────────────────────────────────────────────────────

def assemble_part(part_num: int, question_body: dict, text_body: dict, answers: dict) -> dict:
    """Build one ScoreMate part from jumpinto question/text API bodies + answer map."""
    question_blocks = question_body.get("data", {}).get("test_question", [])
    group_counter = [0]
    return {
        "part_number": part_num,
        "passage": extract_passage_text(text_body),
        "question_groups": [build_question_group(qb, answers, group_counter) for qb in question_blocks],
    }


def _general() -> bool:
    return TRACK == "general-training"


def _raw_key(test_num, part_num) -> str:
    """Raw capture name; General Training gets "_gt" so it never overwrites an Academic capture."""
    return f"book{BOOK}{'_gt' if _general() else ''}_test{test_num}_part{part_num}"


def _slug(test_num) -> str:
    return f"cambridge-ielts-{BOOK}-{'general' if _general() else 'academic'}-reading-test-{test_num}"


def _track_name() -> str:
    return "General Training" if _general() else "Academic"


def count_parts(page: Page, test_num: int) -> list[int]:
    """The part numbers of a test: Academic always 1-3; General Training asks Jumpinto's
    get-test-text API (read-only) which parts exist, as 1..N with no gaps."""
    if not _general():
        return PARTS
    found = page.evaluate("""async ([track, book, test, maxParts]) => {
        const out = [];
        for (let p = 1; p <= maxParts; p++) {
            const r = await fetch(`/api/v1/assessment/ielts/practice/text/get-test-text?series_type=${track}`
                + `&series_id=${book}&test_id=${test}&test_part=reading&task_part=${p}`, {credentials: 'include'});
            const j = await r.json().catch(() => ({}));
            if (j.code !== 2000) break;
            out.push(p);
        }
        return out;
    }""", [TRACK, BOOK, test_num, MAX_PARTS])
    return found


def scrape_part(page: Page, test_num: int, part_num: int) -> dict | None:
    """
    Scrape one reading part. Returns partial part data:
    {"part_number": N, "passage": {...}, "question_groups": [...]}
    """
    key = _raw_key(test_num, part_num)
    url = f"{BASE_URL}/ielts/practice/{TRACK}/{BOOK}/{test_num}/reading/{part_num}"
    print(f"\n  → [{key}]")

    question_data = {}
    text_data     = {}

    # Only accept responses for THIS part, first one wins: after submit the site
    # auto-loads the next part, which previously overwrote the passage.
    part_marker = f"series_type={TRACK}&series_id={BOOK}&test_id={test_num}&test_part=reading&task_part={part_num}"

    def on_resp(response):
        r_url = response.url
        if "jumpinto.com/api" in r_url and part_marker in r_url and response.status < 400:
            try:
                ct = response.headers.get("content-type", "")
                if "json" in ct:
                    if "get-test-question" in r_url and "body" not in question_data:
                        question_data["body"] = response.json()
                    elif "get-test-text" in r_url and "body" not in text_data:
                        text_data["body"] = response.json()
            except Exception:
                pass

    page.on("response", on_resp)
    try:
        page.goto(url, wait_until="networkidle", timeout=20000)
        time.sleep(3)

        if "login" in page.url or "challenge" in page.url:
            print(f"    ⚠️  Redirected — skipping")
            return None

        print(f"    ✓  Loaded: {page.url}")
        print(f"    ✓  APIs: questions={'yes' if question_data else 'no'}, text={'yes' if text_data else 'no'}")

        # Save raw data
        raw = {"url": page.url, "questions": question_data.get("body", {}), "text": text_data.get("body", {})}
        (RAW_DIR / f"{key}.json").write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")

        if not question_data or not text_data:
            print("    ⚠️  Missing question or text data — skipping")
            return None

        text_body = text_data["body"]  # snapshot before submit
        question_blocks = question_data["body"].get("data", {}).get("test_question", [])
        q_start = question_blocks[0]["start"] if question_blocks else 1
        q_end   = question_blocks[-1]["end"]   if question_blocks else 13

        # Submit and get answers
        print(f"    → Submitting (Q{q_start}–{q_end}) …")
        answers = submit_and_get_answers(page, q_start, q_end, question_blocks)
        print(f"    ✓  Answers extracted: {len(answers)} / {q_end - q_start + 1}")

        return assemble_part(part_num, question_data["body"], text_body, answers)

    except Exception as e:
        print(f"    ❌  Error: {e}")
        import traceback; traceback.print_exc()
        return None
    finally:
        page.remove_listener("response", on_resp)


def scrape_test(page: Page, test_num: int) -> dict | None:
    """Scrape every part of a test and return the assembled test JSON."""
    print(f"\n{'='*60}")
    print(f"Cambridge IELTS {BOOK} {_track_name()} — Test {test_num}")
    print(f"{'='*60}")

    part_nums = count_parts(page, test_num)
    print(f"  Parts: {part_nums}")
    if not part_nums:
        print(f"  ❌  Jumpinto has no {_track_name()} reading for book {BOOK} test {test_num}")
        return None

    parts = []
    for part_num in part_nums:
        part = scrape_part(page, test_num, part_num)
        if part:
            parts.append(part)
        time.sleep(1)

    if not parts:
        print(f"  ❌  No parts scraped for test {test_num}")
        return None
    if len(parts) != len(part_nums):
        print(f"  ❌  Only {len(parts)} of {len(part_nums)} parts scraped for test {test_num}: not saved")
        return None

    return write_test(test_num, parts)


def write_test(test_num: int, parts: list) -> dict:
    title = f"Cambridge IELTS {BOOK} {_track_name()} Reading Test {test_num}"
    slug  = _slug(test_num)

    test_json = {
        "title":           title,
        "slug":            slug,
        "category":        "general" if _general() else "academic",
        "source_book":     f"Cambridge IELTS {BOOK}",
        "provider":        "cambridge",   # utils/providers.py
        "book":            int(BOOK),
        "test_number":     int(test_num),
        "total_questions": 40,
        "time_limit":      60,
        "parts":           parts,
    }

    out_path = SCRAPED_DIR / f"{slug}.json"
    out_path.write_text(json.dumps(test_json, indent=2, ensure_ascii=False), encoding="utf-8")
    q_count = sum(
        len(grp["questions"])
        for part in parts
        for grp in part["question_groups"]
    )
    print(f"\n  ✓  Saved → {out_path.name}  ({len(parts)} parts, {q_count} questions)")
    return test_json


def _load_raw(path: Path) -> dict:
    raw = path.read_bytes()
    try:
        return json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError:
        return json.loads(raw.decode("cp1252"))  # older captures were written in the OS codepage


def rebuild_offline(test_num: int) -> dict | None:
    """
    Re-assemble a test from saved pre-submit raw captures (output/raw_api) and the answers
    already stored in its scraped JSON. No browser, no new mock submissions.
    """
    slug = _slug(test_num)
    existing_path = SCRAPED_DIR / f"{slug}.json"
    if not existing_path.exists():
        print(f"  ❌  {existing_path.name} missing — needs a live scrape first")
        return None
    existing = json.loads(existing_path.read_text(encoding="utf-8"))
    answers = {
        q["number"]: q.get("answer", "")
        for part in existing.get("parts", [])
        for grp in part.get("question_groups", [])
        for q in grp.get("questions", [])
    }
    if _general():
        # Every saved part of the test, in order (5 or 6)
        found = sorted(int(m.group(1)) for f in RAW_DIR.glob(f"{_raw_key(test_num, '*')}.json")
                       if (m := re.search(r"_part(\d+)\.json$", f.name)))
        part_nums = found if found == list(range(1, len(found) + 1)) else []
        if not part_nums:
            print(f"  ❌  no complete raw capture for {slug} — needs a live scrape first")
            return None
    else:
        part_nums = PARTS
    parts = []
    for part_num in part_nums:
        key = _raw_key(test_num, part_num)
        raw_path = RAW_DIR / f"{key}.json"
        explore_path = Path(__file__).parent / "output" / "api_responses" / f"{key}.json"
        if raw_path.exists():
            raw = _load_raw(raw_path)
            q_body, t_body = raw["questions"], raw["text"]
        elif explore_path.exists():
            # 1_explore_api.py capture: {"api_calls": {url: body}}
            calls = _load_raw(explore_path).get("api_calls", {})
            q_body = next((b for u, b in calls.items() if "get-test-question" in u), None)
            t_body = next((b for u, b in calls.items() if "get-test-text" in u), None)
            if not q_body or not t_body:
                print(f"  ❌  {explore_path.name} lacks question/text bodies")
                return None
        else:
            print(f"  ❌  no raw capture for {key} — needs a live scrape first")
            return None
        parts.append(assemble_part(part_num, q_body, t_body, answers))
    print(f"Cambridge IELTS {BOOK} {_track_name()} — Test {test_num} (offline rebuild)")
    return write_test(test_num, parts)


def main():
    global BOOK, TRACK
    parser = argparse.ArgumentParser(description="Scrape Jumpinto Cambridge IELTS reading tests")
    parser.add_argument("--book", default=BOOK, help="Cambridge book number, e.g. 21")
    parser.add_argument("--track", default="academic", choices=["academic", "general-training"],
                        help="Jumpinto series: academic (3 parts) or general-training (5-6 parts)")
    parser.add_argument("--test", type=int, choices=[1,2,3,4], help="Scrape only this test number")
    parser.add_argument("--offline", action="store_true",
                        help="Rebuild from saved raw captures + existing answers (no browser)")
    args = parser.parse_args()

    BOOK = str(args.book)
    TRACK = args.track
    tests_to_scrape = [args.test] if args.test else TESTS

    if args.offline:
        for t in tests_to_scrape:
            rebuild_offline(t)
        return

    print("=" * 60)
    print(f"Jumpinto Scraper — Cambridge IELTS {BOOK} {_track_name()} Reading")
    print(f"Tests: {tests_to_scrape}")
    print("=" * 60)
    print("⚠️  Browser window will open. Keep it visible.")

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

        # Warm up
        print("\n→ Warming up session …")
        page.goto(f"{BASE_URL}/ielts/practice/home", wait_until="networkidle", timeout=30000)
        time.sleep(2)
        if "login" in page.url or "challenge" in page.url:
            print("   Waiting up to 45s for manual login/Cloudflare …")
            try:
                page.wait_for_url("**/ielts/practice/**", timeout=45000)
            except Exception:
                pass
        print(f"   Session at: {page.url}")

        results = []
        for test_num in tests_to_scrape:
            result = scrape_test(page, test_num)
            results.append({"test": test_num, "ok": result is not None})
            time.sleep(2)

        browser.close()

    print("\n" + "=" * 60)
    print("SCRAPING COMPLETE")
    ok   = sum(1 for r in results if r["ok"])
    fail = len(results) - ok
    print(f"  ✓ {ok}  ✗ {fail}")
    print(f"  Output: {SCRAPED_DIR}")
    print("=" * 60)
    print(f"\nNext step: run upload_tests.py (the shared uploader)")
    print(f"  python scripts/upload_tests.py")
    print(f"  (it reads from scripts/engnovate_scraper/output/scraped/ — copy files there)")


if __name__ == "__main__":
    main()
