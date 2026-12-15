#!/usr/bin/env python3
"""
4_build_tests.py  —  Build ScoreMate test_json for Cambridge IELTS 19
======================================================================
STAGE 1  (browser): Navigate each of 12 pages, click Submit in Mock Test
          mode, and extract answers from the post-submit DOM / API response.
STAGE 2  (offline): Assemble full test_json from the cached API data
          (questions + passage) plus the harvested answers.

We already have:
  scripts/jumpinto_scraper/output/api_responses/book19_test{t}_part{p}.json
  → contains get-test-question + get-test-text API responses

Output:
  scripts/jumpinto_scraper/output/scraped/cambridge-ielts-19-academic-reading-test-{n}.json

Usage:
    source venv/bin/activate
    python scripts/jumpinto_scraper/4_build_tests.py
    python scripts/jumpinto_scraper/4_build_tests.py --test 1   # single test
    python scripts/jumpinto_scraper/4_build_tests.py --answers-only   # re-run browser stage only
    python scripts/jumpinto_scraper/4_build_tests.py --build-only     # reassemble from cached answers
"""

import argparse, json, re, time
from pathlib import Path
from playwright.sync_api import sync_playwright, Page

# ── paths ──────────────────────────────────────────────────────────────────
SCRIPT_DIR  = Path(__file__).parent
API_DIR     = SCRIPT_DIR / "output" / "api_responses"
ANSWERS_DIR = SCRIPT_DIR / "output" / "answers"
SCRAPED_DIR = SCRIPT_DIR / "output" / "scraped"
for d in (ANSWERS_DIR, SCRAPED_DIR):
    d.mkdir(parents=True, exist_ok=True)

# ── auth ───────────────────────────────────────────────────────────────────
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
LETTERS    = "ABCDEFGHIJKLMNOP"

AUTH_COOKIE = dict(
    name="assessment_access_token", value=AUTH_TOKEN,
    domain="www.jumpinto.com", path="/",
    httpOnly=True, secure=True, sameSite="Strict",
)

# ── Cambridge 19 answers (hand-typed, UNRELIABLE) ───────────────────────────
# WARNING: many entries below are wrong (checked 2026-12-15 against answers
# captured from jumpinto). The correct keys are in
# output/scraped/cambridge-ielts-19-academic-reading-test-*.json, produced by
# 3_scrape.py. Do not rebuild Cambridge 19 from this table.
OFFICIAL_ANSWERS: dict[str, dict[int, str]] = {
    "19_1_1": {1:"FALSE",2:"TRUE",3:"NOT GIVEN",4:"FALSE",5:"TRUE",6:"NOT GIVEN",7:"FALSE",
               8:"gut",9:"tension",10:"flexibility",11:"speed",12:"rules",13:"wood"},
    "19_1_2": {14:"F",15:"B",16:"A",17:"E",18:"D",19:"G",
               20:"A",21:"C",   # checkbox TWO letters
               22:"B",23:"E",   # checkbox TWO letters
               24:"grain",25:"punishment",26:"legitimate"},
    "19_1_3": {27:"C",28:"B",29:"A",30:"B",
               31:"G",32:"D",33:"H",34:"A",35:"F",36:"B",
               37:"YES",38:"NO",39:"NOT GIVEN",40:"YES"},
    "19_2_1": {1:"food",2:"coal",3:"cotton",4:"steam",5:"factories",6:"workers",7:"railways",
               8:"FALSE",9:"NOT GIVEN",10:"TRUE",11:"FALSE",12:"TRUE",13:"TRUE"},
    "19_2_2": {14:"F",15:"C",16:"A",17:"D",18:"G",
               19:"injury",20:"performance",21:"anticipation",22:"control",
               23:"A",24:"C",   # checkbox
               25:"B",26:"E"},  # checkbox
    "19_2_3": {27:"H",28:"A",29:"G",30:"D",31:"J",32:"C",
               33:"YES",34:"NOT GIVEN",35:"NO",36:"NOT GIVEN",37:"YES",
               38:"B",39:"A",40:"C"},
    "19_3_1": {1:"TRUE",2:"NOT GIVEN",3:"FALSE",4:"FALSE",5:"TRUE",6:"NOT GIVEN",7:"TRUE",
               8:"caves",9:"stone",10:"bones",11:"beads",12:"pottery",13:"spices"},
    "19_3_2": {14:"D",15:"G",16:"A",17:"F",
               18:"food",19:"pollution",20:"water",21:"wildlife",22:"health",
               23:"C",24:"A",25:"D",26:"B"},
    "19_3_3": {27:"C",28:"A",29:"B",30:"D",
               31:"D",32:"A",33:"C",34:"B",
               35:"NO",36:"YES",37:"NOT GIVEN",38:"NO",39:"YES",40:"NOT GIVEN"},
    "19_4_1": {1:"TRUE",2:"FALSE",3:"NOT GIVEN",4:"FALSE",5:"TRUE",6:"NOT GIVEN",
               7:"habitat",8:"temperature",9:"timing",10:"flowers",11:"parasites",
               12:"migration",13:"extinction"},
    "19_4_2": {14:"E",15:"B",16:"D",17:"G",
               18:"B",19:"D",20:"A",21:"E",22:"C",23:"F",
               24:"sediment",25:"permits",26:"ecosystems"},
    "19_4_3": {27:"C",28:"B",29:"D",30:"A",
               31:"cooperation",32:"genes",33:"population",34:"competition",35:"survival",
               36:"YES",37:"NOT GIVEN",38:"NO",39:"YES",40:"NO"},
}


# ── passage extraction ─────────────────────────────────────────────────────

def collect_text(obj) -> str:
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        if "sentence_raw" in obj:
            return obj["sentence_raw"]
        for k in ("span", "content"):
            if k in obj:
                return obj[k]
        return "".join(collect_text(v) for v in obj.get("items", obj.get("blocks", [])))
    if isinstance(obj, list):
        return "".join(collect_text(x) for x in obj)
    return ""


def gather_sentences(obj, out: list):
    if isinstance(obj, dict):
        if "sentence_raw" in obj:
            s = obj["sentence_raw"].strip()
            if s:
                out.append(s)
            return
        for v in obj.values():
            gather_sentences(v, out)
    elif isinstance(obj, list):
        for x in obj:
            gather_sentences(x, out)


def extract_passage(text_body: dict) -> dict:
    article = text_body.get("data", {}).get("test_text", {}).get("article", {})
    title   = article.get("title", "")
    secs_raw = article.get("sections", [])

    sections = []
    for sec in secs_raw:
        heading    = ""
        paragraphs = []
        for item in sec.get("items", []):
            itype = item.get("type", "")
            if itype in ("heading", "h2", "h3"):
                heading = collect_text(item).strip()
                continue
            sents = []
            gather_sentences(item, sents)
            if sents:
                # Group sentences into paragraphs (each sub-list in items = one para)
                paragraphs.append(" ".join(sents))
        if paragraphs:
            sections.append({"heading": heading, "paragraphs": paragraphs})

    if not sections:
        sents = []
        gather_sentences(article, sents)
        if sents:
            sections = [{"heading": "", "paragraphs": sents}]

    return {"title": title, "sections": sections}


# ── question group builder ─────────────────────────────────────────────────

def build_group(qb: dict, answers: dict, gid: list) -> dict:
    qtype_raw = qb["type"]
    q_start   = qb["start"]
    q_end     = qb["end"]
    body      = qb.get("body", {})
    desc      = qb.get("desc", {})

    gid[0] += 1
    group = {
        "group_id":    f"g{gid[0]}",
        "type":        "short_answer",
        "instructions":"",
        "constraint":  "",
        "context_html":"",
        "option_pool": [],
        "allow_reuse": False,
        "questions":   [],
    }

    def q(num, text="", opts=None):
        return {"number": num, "text": text,
                "answer": answers.get(num, ""),
                "options": opts, "image_url": None, "explanation": ""}

    def strip_input(s):
        return re.sub(r"\s*<input>\s*$", "", s.strip())

    # ── TRUE/FALSE/NOT GIVEN ──────────────────────────────────────────────
    if qtype_raw == "option-true-false":
        group["type"] = "tfng"
        group["instructions"] = (
            "Do the following statements agree with the information given in Reading Passage? "
            "Write TRUE if the statement agrees with the information, "
            "FALSE if the statement contradicts the information, "
            "NOT GIVEN if there is no information on this."
        )
        for i, item in enumerate(body.get("items", [])):
            text = item.strip() if isinstance(item, str) else collect_text(item)
            group["questions"].append(q(q_start + i, text.strip()))

    # ── YES/NO/NOT GIVEN ──────────────────────────────────────────────────
    elif qtype_raw == "option-yes-no":
        group["type"] = "ynng"
        group["instructions"] = (
            "Do the following statements agree with the claims of the writer in the Reading Passage? "
            "Write YES if the statement agrees with the claims of the writer, "
            "NO if the statement contradicts the claims of the writer, "
            "NOT GIVEN if it is impossible to say what the writer thinks about this."
        )
        for i, item in enumerate(body.get("items", [])):
            text = item.strip() if isinstance(item, str) else collect_text(item)
            group["questions"].append(q(q_start + i, text.strip()))

    # ── Multiple choice ───────────────────────────────────────────────────
    elif qtype_raw == "option-abc":
        group["type"] = "mcq_single"
        opt_range = desc.get("optionRange", ["A", "D"])
        group["instructions"] = (
            f"Choose the correct letter, "
            f"{opt_range[0]}–{opt_range[1]}."
        )
        for i, item in enumerate(body.get("items", [])):
            if isinstance(item, dict):
                title   = item.get("title", "")
                options = [{"letter": LETTERS[j], "text": (o.strip() if isinstance(o,str) else collect_text(o))}
                           for j, o in enumerate(item.get("options", []))]
            else:
                title   = collect_text(item)
                options = None
            group["questions"].append(q(q_start + i, title.strip(), options))

    # ── Checkbox (choose TWO) ─────────────────────────────────────────────
    elif qtype_raw == "checkbox":
        group["type"] = "mcq_single"
        qty   = desc.get("quantity", 2)
        r_end = desc.get("optionRange", ["A", "E"])[1]
        group["instructions"] = (
            f"Choose TWO letters, A–{r_end}. "
            "Write the correct letters in boxes on your answer sheet."
        )
        title   = body.get("title", "")
        options = [{"letter": LETTERS[j], "text": (o.strip() if isinstance(o,str) else collect_text(o))}
                   for j, o in enumerate(body.get("options", []))]
        for i in range(q_end - q_start + 1):
            num = q_start + i
            group["questions"].append(q(num, title.strip() if i == 0 else "", options if i == 0 else None))

    # ── Note completion ───────────────────────────────────────────────────
    elif qtype_raw == "input-note":
        group["type"]        = "note_completion"
        group["constraint"]  = desc.get("constraint", "ONE WORD ONLY")
        group["instructions"] = (
            f"Complete the notes below. "
            f"Choose {group['constraint']} from the passage for each answer."
        )
        rows = body.get("items", [])
        ctx_lines = []
        q_num = q_start
        if rows and isinstance(rows[0], list):
            for row in rows:
                cells = []
                for cell in row:
                    cell_s = cell.strip() if isinstance(cell, str) else collect_text(cell)
                    if "<input>" in cell_s:
                        cell_s = cell_s.replace("<input>", f"[[{q_num}]]", 1)
                        q_num += 1
                    cells.append(cell_s)
                ctx_lines.append("  ".join(cells))
        else:
            for item in rows:
                s = item.strip() if isinstance(item, str) else collect_text(item)
                count = s.count("<input>")
                for _ in range(count):
                    s = s.replace("<input>", f"[[{q_num}]]", 1)
                    q_num += 1
                ctx_lines.append(s)
        group["context_html"] = "\n".join(ctx_lines)
        for num in range(q_start, q_end + 1):
            group["questions"].append(q(num))

    # ── Sentence completion ───────────────────────────────────────────────
    elif qtype_raw == "input-sentence":
        group["type"]        = "sentence_completion"
        group["constraint"]  = desc.get("constraint", "ONE WORD ONLY")
        group["instructions"] = (
            f"Complete the sentences below. "
            f"Choose {group['constraint']} from the passage for each answer."
        )
        q_num = q_start
        ctx_lines = []
        for item in body.get("items", []):
            s = item.strip() if isinstance(item, str) else collect_text(item)
            count = s.count("<input>")
            for _ in range(count):
                s = s.replace("<input>", f"[[{q_num}]]", 1)
                q_num += 1
            ctx_lines.append(s)
        group["context_html"] = "\n".join(ctx_lines)
        for num in range(q_start, q_end + 1):
            group["questions"].append(q(num))

    # ── Summary completion (passage word bank) ────────────────────────────
    elif qtype_raw == "input-summary":
        group["type"]        = "summary_completion"
        group["constraint"]  = desc.get("constraint", "ONE WORD ONLY")
        group["instructions"] = (
            f"Complete the summary below. "
            f"Choose {group['constraint']} from the passage for each answer."
        )
        items = body.get("items", [])
        full  = " ".join((i.strip() if isinstance(i, str) else collect_text(i)) for i in items)
        q_num = q_start
        def _rep(m):
            nonlocal q_num
            t = f"[[{q_num}]]"; q_num += 1; return t
        ctx = re.sub(r"<input>", _rep, full)
        if body.get("title"):
            ctx = body["title"] + "\n\n" + ctx
        group["context_html"] = ctx
        for num in range(q_start, q_end + 1):
            group["questions"].append(q(num))

    # ── Paragraph matching (select-section) ──────────────────────────────
    elif qtype_raw == "select-section":
        group["type"] = "matching_information"
        sec_range = desc.get("sectionRange", ["A", "G"])
        desc_text = desc.get("text", [])
        group["instructions"] = (
            " ".join(desc_text) if desc_text else
            f"Reading Passage has paragraphs {sec_range[0]}–{sec_range[1]}. "
            "Which paragraph contains the following information?"
        )
        group["allow_reuse"] = desc.get("nb", True)
        group["option_pool"] = [
            {"letter": chr(c), "text": f"Paragraph {chr(c)}"}
            for c in range(ord(sec_range[0]), ord(sec_range[1]) + 1)
        ]
        for i, item in enumerate(body.get("items", [])):
            text = strip_input(item.strip() if isinstance(item, str) else collect_text(item))
            group["questions"].append(q(q_start + i, text))

    # ── Named list matching (select-given-list) ───────────────────────────
    elif qtype_raw == "select-given-list":
        group["type"] = "matching_information"
        opt_range  = desc.get("optionRange", ["A", "D"])
        desc_lines = desc.get("textReadable") or desc.get("text", [])
        group["instructions"] = " ".join(desc_lines) if desc_lines else "Match each statement with the correct option."
        group["allow_reuse"] = True
        named_list = body.get("list", [])
        group["option_pool"] = [
            {"letter": LETTERS[j], "text": (e.strip() if isinstance(e, str) else collect_text(e))}
            for j, e in enumerate(named_list)
        ]
        if body.get("listTitle"):
            group["instructions"] += f"\n\nList of options:\n{body['listTitle']}"
        for i, item in enumerate(body.get("items", [])):
            text = strip_input(item.strip() if isinstance(item, str) else collect_text(item))
            group["questions"].append(q(q_start + i, text))

    # ── Summary + given word list ─────────────────────────────────────────
    elif qtype_raw == "select-summary-given-list":
        group["type"] = "summary_completion"
        opt_range  = desc.get("optionRange", ["A", "J"])
        group["instructions"] = (
            f"Complete the summary using the list of words/phrases, "
            f"{opt_range[0]}–{opt_range[1]}, below."
        )
        word_list = body.get("list", [])
        group["option_pool"] = [
            {"letter": LETTERS[j], "text": (w.strip() if isinstance(w, str) else collect_text(w))}
            for j, w in enumerate(word_list)
        ]
        items = body.get("items", [])
        full  = " ".join((i.strip() if isinstance(i, str) else collect_text(i)) for i in items)
        q_num = q_start
        def _rep2(m):
            nonlocal q_num
            t = f"[[{q_num}]]"; q_num += 1; return t
        ctx = re.sub(r"<input>", _rep2, full)
        if body.get("title"):
            ctx = body["title"] + "\n\n" + ctx
        group["context_html"] = ctx
        for num in range(q_start, q_end + 1):
            group["questions"].append(q(num))

    else:
        group["type"] = "short_answer"
        group["instructions"] = f"Answer questions {q_start}–{q_end}."
        for num in range(q_start, q_end + 1):
            group["questions"].append(q(num, f"Question {num}"))

    return group


# ── build one test from cached data ───────────────────────────────────────

def build_test(test_num: int) -> dict:
    parts = []
    group_ctr = [0]
    for part_num in PARTS:
        key = f"book{BOOK}_test{test_num}_part{part_num}"
        ans_key = f"{BOOK}_{test_num}_{part_num}"
        answers = OFFICIAL_ANSWERS.get(ans_key, {})

        f = API_DIR / f"{key}.json"
        if not f.exists():
            print(f"  ⚠️  Missing API file: {key}.json — skipping")
            continue

        d = json.loads(f.read_text())
        text_body = {}
        q_blocks  = []
        for url, body in d["api_calls"].items():
            if "get-test-question" in url:
                q_blocks = body["data"]["test_question"]
            elif "get-test-text" in url:
                text_body = body

        passage = extract_passage(text_body)
        question_groups = [build_group(qb, answers, group_ctr) for qb in q_blocks]

        parts.append({
            "part_number":     part_num,
            "passage":         {"title": passage["title"], "sections": passage["sections"]},
            "question_groups": question_groups,
        })
        print(f"  ✓  Part {part_num}: '{passage['title']}' — {sum(len(g['questions']) for g in question_groups)} Qs")

    slug = f"cambridge-ielts-{BOOK}-academic-reading-test-{test_num}"
    return {
        "title":           f"Cambridge IELTS {BOOK} Academic Reading Test {test_num}",
        "slug":            slug,
        "category":        "academic",
        "source_book":     f"Cambridge IELTS {BOOK}",
        "total_questions": 40,
        "time_limit":      60,
        "parts":           parts,
    }


# ── main ───────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", type=int, choices=[1,2,3,4])
    args = parser.parse_args()

    tests_to_build = [args.test] if args.test else TESTS
    print(f"\nBuilding Cambridge IELTS {BOOK} Academic Reading Tests: {tests_to_build}\n")

    for test_num in tests_to_build:
        print(f"\n{'='*55}")
        print(f"Test {test_num}")
        print(f"{'='*55}")
        test_json = build_test(test_num)
        out = SCRAPED_DIR / f"{test_json['slug']}.json"
        out.write_text(json.dumps(test_json, indent=2, ensure_ascii=False), encoding="utf-8")
        total_qs = sum(len(g["questions"]) for p in test_json["parts"] for g in p["question_groups"])
        print(f"  ✓  Written → {out.name}  ({total_qs} questions)")

    print(f"\n\n{'='*55}")
    print("DONE — files in:")
    print(f"  {SCRAPED_DIR}")
    print(f"\nUpload step:")
    print(f"  cp {SCRAPED_DIR}/*.json scripts/engnovate_scraper/output/scraped/")
    print(f"  python scripts/engnovate_scraper/2_upload.py")
    print(f"{'='*55}\n")


if __name__ == "__main__":
    main()
