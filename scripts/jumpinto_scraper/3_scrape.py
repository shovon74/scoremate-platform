"""
3_scrape.py — Full Jumpinto Cambridge IELTS 19 Academic Reading Scraper
========================================================================
For each of the 4 tests × 3 parts = 12 reading pages:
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
PARTS      = [1, 2, 3]

SCRAPED_DIR = Path(__file__).parent / "output" / "scraped"
RAW_DIR     = Path(__file__).parent / "output" / "raw_api"
SCRAPED_DIR.mkdir(parents=True, exist_ok=True)
RAW_DIR.mkdir(parents=True, exist_ok=True)

AUTH_COOKIE = {
    "name": "assessment_access_token", "value": AUTH_TOKEN,
    "domain": "www.jumpinto.com", "path": "/",
    "httpOnly": True, "secure": True, "sameSite": "Strict",
}

# ── Passage text extraction ─────────────────────────────────────────────────

def extract_passage_text(text_data: dict) -> dict:
    """
    Parse get-test-text response → {"title": str, "sections": [{"heading": str, "paragraphs": [...]}]}
    """
    test_text = text_data.get("data", {}).get("test_text", {})
    article   = test_text.get("article", {})
    title     = article.get("title", test_text.get("title", ""))
    sections_raw = article.get("sections", [])

    sections = []
    for sec_obj in sections_raw:
        items = sec_obj.get("items", [])
        heading = ""
        paragraphs = []

        for item in items:
            itype  = item.get("type", "")
            sub_items = item.get("items", [])

            # heading item
            if itype in ("heading", "h2", "h3") or itype.startswith("heading"):
                # Pull raw text
                heading = _collect_raw_text(item)
                continue

            # paragraph / atom item (each sub_item is a sentence block)
            for sent_block in sub_items:
                sentence = sent_block.get("sentence_raw", "")
                if not sentence:
                    # Try reconstructing from word tokens
                    sentence = _collect_raw_text(sent_block)
                if sentence.strip():
                    paragraphs.append(sentence.strip())

        if paragraphs:
            sections.append({"heading": heading, "paragraphs": paragraphs})

    if not sections:
        # Fallback: just grab all sentence_raw strings recursively
        all_sentences = []
        _collect_sentences(article, all_sentences)
        if all_sentences:
            sections = [{"heading": "", "paragraphs": all_sentences}]

    return {"title": title, "sections": sections}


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
        group["instructions"] = (
            "Do the following statements agree with the information given in Reading Passage? "
            "In boxes on your answer sheet, write TRUE if the statement agrees with the "
            "information, FALSE if the statement contradicts the information, "
            "NOT GIVEN if there is no information on this."
        )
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
        group["instructions"] = (
            "Do the following statements agree with the claims of the writer in the Reading Passage? "
            "In boxes on your answer sheet, write YES if the statement agrees with the claims of the writer, "
            "NO if the statement contradicts the claims of the writer, "
            "NOT GIVEN if it is impossible to say what the writer thinks about this."
        )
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

    # ── checkbox → mcq_single (multi-select, store as e.g. "A, C") ────────
    elif q_type_raw == "checkbox":
        group["type"] = "mcq_single"
        quantity = desc.get("quantity", 2)
        group["instructions"] = (
            f"Choose {_word_for_num(quantity)} letters, A–{desc.get('optionRange', ['A','E'])[1]}. "
            "Write the correct letters in boxes on your answer sheet."
        )
        q_title   = body.get("title", "")
        options_raw = body.get("options", [])
        options = []
        for j, opt in enumerate(options_raw):
            opt_text = opt.strip() if isinstance(opt, str) else _collect_raw_text(opt)
            options.append({"letter": LETTER_MAP[j], "text": opt_text})

        # For multi-select: the answer might be stored as two entries
        for i in range(q_end - q_start + 1):
            num = q_start + i
            questions.append({
                "number": num,
                "text": q_title.strip() if i == 0 else f"(cont.) {q_title.strip()[:40]}",
                "answer": answers_by_number.get(num, ""),
                "options": options if i == 0 else None,
                "image_url": None,
                "explanation": "",
            })

    # ── input-note → note_completion ──────────────────────────────────────
    elif q_type_raw == "input-note":
        group["type"] = "note_completion"
        group["constraint"] = desc.get("constraint", "")
        group["instructions"] = (
            f"Complete the notes below. "
            f"Choose {'NO MORE THAN ' if 'WORD' in desc.get('constraint','') else ''}"
            f"{desc.get('constraint', 'ONE WORD')} from the passage for each answer."
        )
        rows = body.get("items", [])
        if isinstance(rows, list) and rows and isinstance(rows[0], list):
            # items is a list of rows, each row is a list of strings
            context_lines = []
            q_num = q_start
            for row in rows:
                row_parts = []
                for cell in row:
                    cell_text = cell.strip() if isinstance(cell, str) else _collect_raw_text(cell)
                    # Replace <input> placeholder
                    if "<input>" in cell_text or "input" in cell_text.lower():
                        cell_text = re.sub(r"<input>", f"[[{q_num}]]", cell_text, count=1)
                        q_num += 1
                    row_parts.append(cell_text)
                context_lines.append("  ".join(row_parts))
            group["context_html"] = "\n".join(context_lines)
        else:
            # Simple list of strings with <input>
            context_lines = []
            q_num = q_start
            for item in rows:
                item_text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
                item_text = re.sub(r"<input>", f"[[{q_num}]]", item_text, count=1)
                q_num += 1
                context_lines.append(item_text)
            group["context_html"] = "\n".join(context_lines)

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
        group["instructions"] = (
            f"Complete the sentences below. "
            f"Choose {desc.get('constraint', 'ONE WORD ONLY')} from the passage for each answer."
        )
        items = body.get("items", [])
        context_lines = []
        q_num = q_start
        for item in items:
            item_text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
            item_text = re.sub(r"<input>", f"[[{q_num}]]", item_text, count=1)
            q_num += 1
            context_lines.append(item_text)
        group["context_html"] = "\n".join(context_lines)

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
        group["instructions"] = (
            f"Complete the summary below. "
            f"Choose {desc.get('constraint', 'ONE WORD ONLY')} from the passage for each answer."
        )
        items = body.get("items", [])
        full_text = " ".join(
            (i.strip() if isinstance(i, str) else _collect_raw_text(i))
            for i in items
        )
        # Replace <input> tags sequentially with [[N]]
        q_num = q_start
        def replacer(m):
            nonlocal q_num
            tag = f"[[{q_num}]]"
            q_num += 1
            return tag
        context_html = re.sub(r"<input>", replacer, full_text)
        group["context_html"] = context_html
        title = body.get("title", "")
        if title:
            group["context_html"] = title + "\n\n" + group["context_html"]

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
        sec_range  = desc.get("sectionRange", ["A", "G"])
        sec_type   = desc.get("sectionType", "paragraph")
        desc_lines = desc.get("text", [])
        group["instructions"] = " ".join(desc_lines) if desc_lines else (
            f"Reading Passage has paragraphs {sec_range[0]}–{sec_range[1]}. "
            f"Which {sec_type} contains the following information?"
        )
        # Build option pool (A–G paragraphs)
        pool = []
        a_ord = ord(sec_range[0])
        z_ord = ord(sec_range[1])
        for c in range(a_ord, z_ord + 1):
            pool.append({"letter": chr(c), "text": f"Paragraph {chr(c)}"})
        group["option_pool"] = pool
        group["allow_reuse"] = desc.get("nb", True)

        items = body.get("items", [])
        for i, item in enumerate(items):
            num = q_start + i
            item_text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
            # Strip trailing <input> marker
            item_text = re.sub(r"\s*<input>\s*$", "", item_text).strip()
            questions.append({
                "number": num,
                "text": item_text,
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── select-given-list → matching_information (match to named list) ─────
    elif q_type_raw == "select-given-list":
        group["type"] = "matching_information"
        opt_range  = desc.get("optionRange", ["A", "D"])
        desc_lines = desc.get("textReadable") or desc.get("text", [])
        group["instructions"] = " ".join(desc_lines) if desc_lines else "Match each statement with the correct option."
        group["allow_reuse"] = desc.get("nb", True)

        named_list = body.get("list", [])
        pool = []
        a_ord = ord(opt_range[0])
        for j, entry in enumerate(named_list):
            entry_text = entry.strip() if isinstance(entry, str) else _collect_raw_text(entry)
            pool.append({"letter": chr(a_ord + j), "text": entry_text})
        group["option_pool"] = pool

        list_title = body.get("listTitle", "")
        if list_title:
            group["instructions"] += f"\n{list_title}"

        items = body.get("items", [])
        for i, item in enumerate(items):
            num = q_start + i
            item_text = item.strip() if isinstance(item, str) else _collect_raw_text(item)
            item_text = re.sub(r"\s*<input>\s*$", "", item_text).strip()
            questions.append({
                "number": num,
                "text": item_text,
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    # ── select-summary-given-list → summary_completion with word bank ──────
    elif q_type_raw == "select-summary-given-list":
        group["type"] = "summary_completion"
        opt_range  = desc.get("optionRange", ["A", "J"])
        group["instructions"] = (
            f"Complete the summary using the list of words/phrases, {opt_range[0]}–{opt_range[1]}, below."
        )
        word_list = body.get("list", [])
        pool = []
        a_ord = ord(opt_range[0])
        for j, word in enumerate(word_list):
            word_text = word.strip() if isinstance(word, str) else _collect_raw_text(word)
            pool.append({"letter": chr(a_ord + j), "text": word_text})
        group["option_pool"] = pool

        title = body.get("title", "")
        items = body.get("items", [])
        full_text = " ".join(
            (i.strip() if isinstance(i, str) else _collect_raw_text(i))
            for i in items
        )
        q_num = q_start
        def replacer2(m):
            nonlocal q_num
            tag = f"[[{q_num}]]"
            q_num += 1
            return tag
        context_html = re.sub(r"<input>", replacer2, full_text)
        if title:
            context_html = title + "\n\n" + context_html
        group["context_html"] = context_html

        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": "",
                "answer": answers_by_number.get(num, ""),
                "options": None,
                "image_url": None,
                "explanation": "",
            })

    else:
        # Fallback: short_answer
        group["type"] = "short_answer"
        group["instructions"] = f"Answer questions {q_start}–{q_end}."
        for num in range(q_start, q_end + 1):
            questions.append({
                "number": num,
                "text": f"Question {num}",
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

def scrape_part(page: Page, test_num: int, part_num: int) -> dict | None:
    """
    Scrape one reading part. Returns partial part data:
    {"part_number": N, "passage": {...}, "question_groups": [...]}
    """
    key = f"book{BOOK}_test{test_num}_part{part_num}"
    url = f"{BASE_URL}/ielts/practice/academic/{BOOK}/{test_num}/reading/{part_num}"
    print(f"\n  → [{key}]")

    question_data = {}
    text_data     = {}

    def on_resp(response):
        r_url = response.url
        if "jumpinto.com/api" in r_url and response.status < 400:
            try:
                ct = response.headers.get("content-type", "")
                if "json" in ct:
                    body = response.json()
                    if "get-test-question" in r_url:
                        question_data["body"] = body
                    elif "get-test-text" in r_url:
                        text_data["body"] = body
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
        (RAW_DIR / f"{key}.json").write_text(json.dumps(raw, indent=2, ensure_ascii=False))

        if not question_data or not text_data:
            print("    ⚠️  Missing question or text data — skipping")
            return None

        question_blocks = question_data["body"].get("data", {}).get("test_question", [])
        q_start = question_blocks[0]["start"] if question_blocks else 1
        q_end   = question_blocks[-1]["end"]   if question_blocks else 13

        # Submit and get answers
        print(f"    → Submitting (Q{q_start}–{q_end}) …")
        answers = submit_and_get_answers(page, q_start, q_end, question_blocks)
        print(f"    ✓  Answers extracted: {len(answers)} / {q_end - q_start + 1}")

        # Rebuild page state for next part (navigate away and back is not needed
        # since we process parts sequentially — but we DO need fresh API data for
        # the NEXT page, so we'll navigate to it fresh in the main loop)

        # Build passage
        passage = extract_passage_text(text_data["body"])

        # Build question groups
        group_counter = [0]
        question_groups = []
        for qb in question_blocks:
            grp = build_question_group(qb, answers, group_counter)
            question_groups.append(grp)

        return {
            "part_number": part_num,
            "passage": {
                "title": passage["title"],
                "sections": passage["sections"],
            },
            "question_groups": question_groups,
        }

    except Exception as e:
        print(f"    ❌  Error: {e}")
        import traceback; traceback.print_exc()
        return None
    finally:
        page.remove_listener("response", on_resp)


def scrape_test(page: Page, test_num: int) -> dict | None:
    """Scrape all 3 parts of a test and return the assembled test JSON."""
    print(f"\n{'='*60}")
    print(f"Cambridge IELTS {BOOK} Academic — Test {test_num}")
    print(f"{'='*60}")

    parts = []
    for part_num in PARTS:
        part = scrape_part(page, test_num, part_num)
        if part:
            parts.append(part)
        time.sleep(1)

    if not parts:
        print(f"  ❌  No parts scraped for test {test_num}")
        return None

    title = f"Cambridge IELTS {BOOK} Academic Reading Test {test_num}"
    slug  = f"cambridge-ielts-{BOOK}-academic-reading-test-{test_num}"

    test_json = {
        "title":           title,
        "slug":            slug,
        "category":        "academic",
        "source_book":     f"Cambridge IELTS {BOOK}",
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


def main():
    parser = argparse.ArgumentParser(description="Scrape Jumpinto Cambridge IELTS reading tests")
    parser.add_argument("--test", type=int, choices=[1,2,3,4], help="Scrape only this test number")
    args = parser.parse_args()

    tests_to_scrape = [args.test] if args.test else TESTS

    print("=" * 60)
    print(f"Jumpinto Scraper — Cambridge IELTS {BOOK} Academic Reading")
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
    print(f"\nNext step: run 2_upload.py (the existing engnovate uploader)")
    print(f"  python scripts/engnovate_scraper/2_upload.py")
    print(f"  (it reads from scripts/engnovate_scraper/output/scraped/ — copy files there)")


if __name__ == "__main__":
    main()
