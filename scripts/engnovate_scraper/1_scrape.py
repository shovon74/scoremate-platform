"""
1_scrape.py — Engnovate → ScoreMate Test Scraper
=================================================
For each Cambridge IELTS 14-20 Academic Reading test:
  1. Navigate (Playwright, headless=False to avoid detection)
  2. Call AJAX to get 40 correct answers + explanations
  3. Parse passage (3 parts, lettered sections)
  4. Parse question groups (auto-detect type; interactive prompt for flagged types)
  5. Download any images found in passages or questions
  6. Build ScoreMate test_json and save to output/scraped/<slug>.json

Interactive rules (remembered across all tests):
  output/user_rules.json — maps instruction patterns → question types

Usage:
    cd /Users/shib.bose/Desktop/ScoreMate
    source venv/bin/activate
    python scripts/engnovate_scraper/1_scrape.py

    # or single test:
    python scripts/engnovate_scraper/1_scrape.py --url URL --slug SLUG

Dependencies: playwright (already installed)
"""
import asyncio
import html
import json
import re
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────
BASE_DIR    = Path(__file__).parent
OUTPUT_DIR  = BASE_DIR / "output"
SCRAPED_DIR = OUTPUT_DIR / "scraped"
IMAGES_DIR  = OUTPUT_DIR / "images"
RULES_FILE  = OUTPUT_DIR / "user_rules.json"
LIST_FILE   = OUTPUT_DIR / "test_list.json"

# ── Constants ─────────────────────────────────────────────────────────────
RATE_LIMIT_SEC = 3   # delay between tests

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

SCOREMATE_TYPES = [
    "sentence_completion",
    "note_completion",
    "summary_completion",
    "table_completion",
    "short_answer",
    "matching_headings",
    "matching_information",
    "matching_sentence_endings",
    "tfng",
    "ynng",
    "mcq_single",
    "mcq_choose_2",
    "mcq_choose_3",
]

COMPLETION_TYPES = {
    "sentence_completion", "note_completion",
    "summary_completion", "table_completion",
}


# ══════════════════════════════════════════════════════════════════════════
#  Rule management (interactive prompt memory)
# ══════════════════════════════════════════════════════════════════════════

def load_rules() -> list[dict]:
    if RULES_FILE.exists():
        try:
            return json.loads(RULES_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def save_rule(trigger: str, q_type: str) -> None:
    rules = load_rules()
    trigger_norm = trigger.strip().lower()
    # Avoid duplicates
    for r in rules:
        if r["trigger"] == trigger_norm:
            r["type"] = q_type
            RULES_FILE.write_text(json.dumps(rules, indent=2), encoding="utf-8")
            return
    rules.append({"trigger": trigger_norm, "type": q_type})
    RULES_FILE.write_text(json.dumps(rules, indent=2), encoding="utf-8")
    print(f"  💾  Rule saved: \"{trigger_norm}\" → {q_type}")


def check_rule(instructions: str) -> "Optional[str]":
    """Return stored type if any rule's trigger is a substring of instructions."""
    instr_lower = instructions.strip().lower()
    for rule in load_rules():
        if rule["trigger"] in instr_lower:
            return rule["type"]
    return None


# ══════════════════════════════════════════════════════════════════════════
#  Interactive prompt
# ══════════════════════════════════════════════════════════════════════════

def _input_sync(prompt: str) -> str:
    """Blocking input (safe to call from async via run_in_executor)."""
    return input(prompt)


async def async_input(prompt: str) -> str:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _input_sync, prompt)


async def interactive_prompt(
    slug: str,
    heading: str,
    instructions: str,
    q_stems: list[str],
    n_text: int,
    n_radio: int,
    option_pool: list[dict],
) -> str:
    """
    Ask the user to classify an unknown question group.
    Returns the chosen ScoreMate type string.
    """
    print("\n" + "━" * 64)
    print("❓  UNKNOWN GROUP — Manual Classification Required")
    print(f"   Test  : {slug}")
    print(f"   Group : {heading}")
    print(f"   Instr : {instructions[:120]}")
    print(f"   Inputs: text={n_text}  radio={n_radio}")
    if option_pool:
        pool_preview = [f"{o.get('letter','')}={o.get('text','')}" for o in option_pool[:5]]
        print(f"   Pool  : {pool_preview}")
    if q_stems:
        print("   Qs    :")
        for s in q_stems[:3]:
            print(f"           {s[:80]}")
    print("━" * 64)
    print("Pick ScoreMate type:")
    for i, t in enumerate(SCOREMATE_TYPES, 1):
        print(f"   {i:>2}) {t}")
    print(f"    0) SKIP this group")
    print()

    while True:
        raw = await async_input("   Choice [0-10]: ")
        raw = raw.strip()
        if raw == "0":
            return "SKIP"
        if raw.isdigit() and 1 <= int(raw) <= len(SCOREMATE_TYPES):
            chosen = SCOREMATE_TYPES[int(raw) - 1]
            break
        print("   ⚠️  Invalid — enter 0-10")

    # Ask to remember
    trigger_default = instructions[:60].strip().lower()
    remember = await async_input(
        f"\n   Remember this for groups containing \"{trigger_default}\"? [Y/n]: "
    )
    if remember.strip().lower() in ("", "y", "yes"):
        save_rule(trigger_default, chosen)

    print(f"   → Classified as: {chosen}\n")
    return chosen


# ══════════════════════════════════════════════════════════════════════════
#  Type detection
# ══════════════════════════════════════════════════════════════════════════

def detect_type(
    instructions: str,
    n_text: int,
    n_radio: int,
    n_selects: int,
    n_hidden: int,
    option_pool: list[dict],
    per_q_option_count: list[int],
) -> tuple:
    """
    Returns (type_string, is_auto_detected).
    Returns (None, False) when a user prompt is needed.
    """
    pool_text = " ".join(o.get("text", "") for o in option_pool).lower()
    instr_l   = instructions.lower().replace("\u00a0", " ")

    # ── matching_sentence_endings — "Complete each sentence with the correct ending" ──
    # Must be checked BEFORE the text-input fallback to avoid misclassification.
    if re.search(r"complete each sentence with the correct ending", instr_l):
        return "matching_sentence_endings", True

    # ── TFNG / YNNG (check option pool text) ──────────────────────────────
    if "true" in pool_text and "false" in pool_text and "not given" in pool_text:
        return "tfng", True
    if "yes" in pool_text and "no" in pool_text and "not given" in pool_text:
        return "ynng", True

    # ── Fallback TFNG/YNNG from instruction text ───────────────────────────
    if "true" in instr_l and "false" in instr_l and "not given" in instr_l:
        return "tfng", True
    if "yes" in instr_l and "no" in instr_l and "not given" in instr_l:
        return "ynng", True

    # ── Select dropdowns → matching_headings ──────────────────────────────
    if n_selects > 0:
        return "matching_headings", True

    # ── Text inputs only → always FLAG (user confirmed) ───────────────────
    if n_text > 0 and n_radio == 0 and n_selects == 0:
        return None, False   # always prompt for completion subtype

    # ── Radio questions ────────────────────────────────────────────────────
    if n_radio > 0 and per_q_option_count:
        max_opts = max(per_q_option_count)
        # If all questions have SAME number of options AND options from pool
        # that is shared (letter pool) → matching_information
        if max_opts >= 2 and len(set(per_q_option_count)) == 1:
            # Shared pool (each Q has same options) → matching_information
            return "matching_information", True
        if max_opts >= 4:
            # Unique per-Q options → MCQ single
            return "mcq_single", True
        else:
            return "mcq_choose_2", True  # Prompt user anyway

    return None, False   # unknown — prompt user


# ══════════════════════════════════════════════════════════════════════════
#  Constraint extraction from instructions
# ══════════════════════════════════════════════════════════════════════════

CONSTRAINT_PATTERNS = [
    re.compile(r"(no more than (?:two|three|four|\d+) words?(?: and/or a number)?)", re.I),
    re.compile(r"(one word only)",   re.I),
    re.compile(r"(one word and/or a number)", re.I),
    re.compile(r"(one word|two words|three words)", re.I),
]

def extract_constraint(instructions: str) -> str:
    for pat in CONSTRAINT_PATTERNS:
        m = pat.search(instructions)
        if m:
            return m.group(1).upper()
    return ""


# ══════════════════════════════════════════════════════════════════════════
#  context_html extraction — split instructions from note/summary body
# ══════════════════════════════════════════════════════════════════════════

# Generic IELTS task instruction patterns — these NEVER appear in the note body.
_INSTRUCTION_RE = re.compile(
    r"^(complete the |complete each sentence|choose |write your answers)",
    re.I,
)


def _is_instruction_text(text: str) -> bool:
    """True if the text line is a generic IELTS task instruction."""
    normalised = text.strip().replace("\u00a0", " ").replace("&nbsp;", " ")
    # Collapse multiple spaces after entity replacement
    normalised = " ".join(normalised.split())
    return bool(_INSTRUCTION_RE.match(normalised))


# Regex to replace Engnovate input placeholders with [[N]] markers.
# Real structure: <strong id="ielts-reading-question-number-N">N</strong> <input aria-label="Question N" ...>
# We replace the strong+input pair together with [[N]].
_QNUM_PAIR_RE = re.compile(
    r'<strong[^>]*id="ielts-reading-question-number-(\d+)"[^>]*>\d+</strong>\s*<input[^>]*/?>',
    re.I | re.S,
)
# Fallback: input with aria-label="Question N"
_INPUT_ARIA_RE = re.compile(
    r'<input[^>]*aria-label="Question (\d+)"[^>]*/?>', 
    re.I | re.S,
)


def _clean_body_html(html: str) -> str:
    """
    Remove Engnovate-specific wrapper elements and attributes from body HTML.
    Keeps semantic tags: <p>, <strong>, <em>, <ul>, <li>, <table>, <tr>, <td>, <br>.
    Replaces <strong id="ielts-reading-question-number-N"> + sibling <input> with [[N]].
    """
    # Step 0: Strip the DnD card panel if it leaked into the body HTML.
    # (Q33-37 pattern: draggable word bank inside section-content div)
    html = re.sub(
        r'<div[^>]*class="[^"]*options-dnd-panel[^"]*"[^>]*>.*?</div>',
        '', html, flags=re.I | re.S
    )
    html = re.sub(
        r'<div[^>]*>\s*\n?\s*<p[^>]*class="[^"]*dnd-panel-instruction[^"]*".*?</div>',
        '', html, flags=re.I | re.S
    )
    html = re.sub(
        r'<div[^>]*draggable="true"[^>]*data-value="[^"]*"[^>]*>.*?</div>',
        '', html, flags=re.I | re.S
    )

    # Step 1a: Replace <strong id="ielts-reading-question-number-N">N</strong> <input ...> → [[N]]
    html = _QNUM_PAIR_RE.sub(lambda m: f"[[{m.group(1)}]]", html)
    # Step 1b: Fallback — any remaining <input aria-label="Question N"> → [[N]]
    html = _INPUT_ARIA_RE.sub(lambda m: f"[[{m.group(1)}]]", html)
    # Step 1c: Remove leftover bare question-number strong badges
    html = re.sub(
        r'<strong[^>]*id="ielts-reading-question-number-\d+"[^>]*>\d+</strong>',
        '', html, flags=re.I
    )

    # Step 1d-v2: drop-zone span with data-question-number attribute.
    html = re.sub(
        r'<span\\b[^>]*\\bclass="[^"]*(?:options-drop-zone|dnd-zone)[^"]*"[^>]*'
        r'data-question-number="(\\d+)"[^>]*>.*?</span>',
        lambda m: f'[[{m.group(1)}]]', html, flags=re.I | re.S
    )
    html = re.sub(
        r'<span\\b[^>]*data-question-number="(\\d+)"[^>]*'
        r'\\bclass="[^"]*(?:options-drop-zone|dnd-zone)[^"]*"[^>]*>.*?</span>',
        lambda m: f'[[{m.group(1)}]]', html, flags=re.I | re.S
    )
    # Step 1d-v3: ielts-reading-question-item SPAN inline in passage (Q33-37 DnD blank).
    html = re.sub(
        r'<span[^>]*id="ielts-reading-question-item-(\\d+)"[^>]*>.*?</span>',
        lambda m: f'[[{m.group(1)}]]', html, flags=re.I | re.S
    )


    # Step 2: Remove hidden inputs (DnD plumbing — no content value)
    html = re.sub(r'<input[^>]*type=["\']hidden["\'][^>]*/?>',  '', html, flags=re.I)

    # Step 3: Remove dnd-drop-placeholder and dnd-drop-value spans (pure UI chrome)
    html = re.sub(
        r'<span[^>]*class="[^"]*(?:dnd-drop-placeholder|dnd-drop-value)[^"]*"[^>]*>.*?</span>',
        '', html, flags=re.I | re.S
    )

    # Step 4: Unwrap .ielts-reading-question-item spans or divs — keep inner content
    html = re.sub(
        r'<(?:div|span)[^>]*class="[^"]*ielts-reading-question-item[^"]*"[^>]*>(.*?)</(?:div|span)>',
        r'\1', html, flags=re.I | re.S
    )

    # Step 5: Unwrap options-drop-zone / dnd-zone spans — keep inner content
    html = re.sub(
        r'<span[^>]*class="[^"]*(?:options-drop-zone|dnd-zone)[^"]*"[^>]*>(.*?)</span>',
        r'\1', html, flags=re.I | re.S
    )

    # Step 6: Strip data-* / class / id / style attrs from remaining div/span wrappers
    html = re.sub(
        r'(<(?:div|span))((?:\s+(?:class|id|style|data-[\w-]+)="[^"]*")+)',
        r'\1', html, flags=re.I
    )

    # Step 7: Collapse excessive whitespace and blank lines
    html = re.sub(r'[ \t]+', ' ', html)
    html = re.sub(r'(\s*\n){3,}', '\n\n', html)
    return html.strip()



def split_section_content(raw_html: str) -> tuple[str, str]:
    """
    Split the raw innerHTML of an Engnovate section-content div into:
      (instructions_text, body_html)

    instructions_text — plain text of the generic task-prompt lines only
                        e.g. "Complete the notes below.\\nChoose ONE WORD ONLY..."
    body_html         — cleaned HTML of the note/summary body with <input> elements
                        replaced by [[N]] markers. Empty string for Variant C
                        (individual sentences — no shared context block).

    Handles two layouts:
    Layout A — Separate block elements:
        <p>Complete the notes below.</p>
        <p>Choose ONE WORD ONLY ...</p>
        <div class="ielts-reading-question-item">Note title <input id="...7"></div>
        ...

    Layout B — Single wrapper (flat/inline):
        <div>Complete the notes below. Choose ONE WORD ONLY ...<br>
          <div class="ielts-reading-question-item">Note title <input id="...7"></div>
          ...
        </div>
    """
    if not raw_html or not raw_html.strip():
        return "", ""

    # ── Strip the outer section-content wrapper div (if present) ─────────────
    # Engnovate wraps everything in <div class="ielts-reading-section-content-wrapper">
    # Unwrap it so the inner <p> tags become our top-level elements.
    wrapper_m = re.match(
        r'^\s*<div[^>]*class="[^"]*ielts-reading-section-content-wrapper[^"]*"[^>]*>(.*)</div>\s*$',
        raw_html, re.I | re.S
    )
    if wrapper_m:
        raw_html = wrapper_m.group(1).strip()

    # ── Layout A detection: are there multiple top-level block elements? ─────
    child_pattern = re.compile(
        r'<(p|div|ul|ol|h[1-6]|table|blockquote)(\s[^>]*)?>.*?</\1>',
        re.I | re.S
    )
    top_level_blocks = list(child_pattern.finditer(raw_html))

    # If we have multiple block-level children, use the block-split strategy
    if len(top_level_blocks) > 1:
        instruction_lines: list[str] = []
        body_parts: list[str] = []
        body_started = False

        # Check for bare text BEFORE the first block element (common in Engnovate
        # where instruction lines are inline text, not wrapped in <p> tags)
        first_block_start = top_level_blocks[0].start()
        if first_block_start > 0:
            pre_text = re.sub(r'<[^>]+>', ' ', raw_html[:first_block_start])
            pre_text = re.sub(r'\s+', ' ', pre_text).strip().replace('\u00a0', ' ')
            if pre_text:
                # Split into sentences, keep instruction lines
                sentences = [s.strip() for s in re.split(r'(?<=[.?!])\s+', pre_text) if s.strip()]
                instr_lines = [s for s in sentences if _is_instruction_text(s)]
                instruction_lines.extend(instr_lines if instr_lines else [pre_text])

        for m in top_level_blocks:
            tag_html = m.group(0)
            tag_text = re.sub(r'<[^>]+>', ' ', tag_html)
            tag_text = re.sub(r'\s+', ' ', tag_text).strip().replace('\u00a0', ' ')

            if not body_started:
                if _is_instruction_text(tag_text):
                    instruction_lines.append(tag_text)
                else:
                    body_started = True
                    body_parts.append(tag_html)
            else:
                body_parts.append(tag_html)

        instructions_text = "\n".join(instruction_lines)
        raw_body = "\n".join(body_parts)
        body_html = _clean_body_html(raw_body) if raw_body.strip() else ""
        return instructions_text, body_html

    # ── Layout B: single wrapper div or flat inline content ─────────────────
    # The instruction text sits at the top of the wrapper (before any
    # .ielts-reading-question-item divs).  Everything from the first
    # question-item div onward is the body.
    #
    # Strategy:
    # 1. Extract text that appears BEFORE the first question-item element.
    # 2. Use that as instructions.
    # 3. Everything from the first question-item onward is the body.

    # Find the first question item position (div, span, p, li all used by Engnovate)
    first_q_match = re.search(
        r'<(?:div|span|p|li)[^>]*class="[^"]*ielts-reading-question-item[^"]*"[^>]*>',
        raw_html, re.I
    )

    if first_q_match:
        # Text before first question item = instruction preamble
        pre_html = raw_html[:first_q_match.start()]
        body_raw = raw_html[first_q_match.start():]

        # Extract plain text of preamble (strip all tags, normalise whitespace)
        pre_text = re.sub(r'<[^>]+>', ' ', pre_html)
        pre_text = re.sub(r'\s+', ' ', pre_text).strip().replace('\u00a0', ' ')

        # Split preamble into sentences and keep only instruction-matching lines.
        # If the preamble contains ONLY instruction sentences (most common), use the
        # whole cleaned string.  If mixed (e.g. starts with a heading like "Kakapo
        # Profile" before the task prompt), keep only the instruction sentences.
        sentences = [s.strip() for s in re.split(r'(?<=[.?!])\s+', pre_text) if s.strip()]
        instr_sentences = [s for s in sentences if _is_instruction_text(s)]

        if instr_sentences:
            instructions_text = "\n".join(instr_sentences)
        else:
            # Preamble has no instruction lines — may be all heading text.
            # Treat the whole pre_text as instructions (safe fallback).
            instructions_text = pre_text

        body_html = _clean_body_html(body_raw) if body_raw.strip() else ""
        return instructions_text, body_html

    # ── Fallback: no question items found at all ─────────────────────────────
    # Treat entire content as instructions (e.g. Variant C — no shared body)
    plain = re.sub(r'<[^>]+>', ' ', raw_html)
    plain = re.sub(r'\s+', ' ', plain).strip()
    return plain, ""


def extract_option_pool_from_dnd_cards(raw_html: str) -> list[dict]:
    """
    Parse Engnovate DnD card elements into a ScoreMate option pool.
    Looks for: <div class="dnd-card" data-value="A" ...>
                 <span class="dnd-label">A.</span>
                 <span class="dnd-text">made them feel optimistic.</span>
               </div>
    Returns: [{letter: "A", text: "made them feel optimistic."}, ...]
    """
    pool: list[dict] = []
    seen: set[str] = set()

    for card_m in re.finditer(
        r'<div[^>]*class="[^"]*dnd-card[^"]*"[^>]*data-value="([^"]+)"[^>]*>.*?</div>',
        raw_html, re.I | re.S
    ):
        card_html = card_m.group(0)
        letter = card_m.group(1).strip()
        if letter in seen:
            continue
        # Extract text from dnd-text span
        text_m = re.search(
            r'<span[^>]*class="[^"]*dnd-text[^"]*"[^>]*>(.*?)</span>',
            card_html, re.I | re.S
        )
        text = ""
        if text_m:
            text = re.sub(r'<[^>]+>', '', text_m.group(1)).strip()
        if letter and text:
            pool.append({"letter": letter, "text": text})
            seen.add(letter)

    # Fallback: data-text attribute on the card element
    if not pool:
        for m in re.finditer(r'data-value="([^"]+)"[^>]*data-text="([^"]+)"', raw_html, re.I):
            letter = m.group(1).strip()
            # data-text is usually "A. text..." — strip the leading "A. " prefix
            text = re.sub(r'^[A-Z]\.\s*', '', m.group(2).strip())
            if letter not in seen:
                pool.append({"letter": letter, "text": text})
                seen.add(letter)

    return pool


# ══════════════════════════════════════════════════════════════════════════
#  Image downloading
# ══════════════════════════════════════════════════════════════════════════

async def download_image(page, img_url: str, slug: str) -> "Optional[str]":
    """
    Download an image using Playwright (respects session cookies).
    Returns local relative path like 'output/images/<slug>/filename.ext'
    or None on failure.
    """
    slug_dir = IMAGES_DIR / slug
    slug_dir.mkdir(parents=True, exist_ok=True)

    # Derive filename from URL
    fname = re.sub(r'[^a-zA-Z0-9._-]', '_', img_url.split("/")[-1].split("?")[0])
    if not fname or fname == "_":
        fname = "image.jpg"
    local_path = slug_dir / fname

    if local_path.exists():
        return str(local_path)

    try:
        # Use Playwright to fetch (has session cookies for protected images)
        response = await page.evaluate(f"""
            async () => {{
                const r = await fetch({json.dumps(img_url)}, {{credentials: 'include'}});
                if (!r.ok) return null;
                const buf = await r.arrayBuffer();
                return Array.from(new Uint8Array(buf));
            }}
        """)
        if response:
            local_path.write_bytes(bytes(response))
            print(f"    📷  Downloaded image → {local_path.name}")
            return str(local_path)
    except Exception as e:
        print(f"    ⚠️  Image download failed ({img_url}): {e}")
    return None


# ══════════════════════════════════════════════════════════════════════════
#  AJAX: get answers + explanations
# ══════════════════════════════════════════════════════════════════════════

async def ajax_get_results(page) -> "Optional[list]":
    """
    Call Engnovate's AJAX endpoint directly (bypasses confirm() dialog).
    Returns list of {correct_answer, explanation} in Q order (index 0 = Q1).
    """
    response = await page.evaluate("""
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

    if not isinstance(response, dict):
        print(f"    ❌  Unexpected AJAX response type: {type(response)}")
        return None

    if "error" in response:
        print(f"    ❌  AJAX fetch error: {response['error']}")
        return None

    if not response.get("success"):
        print(f"    ❌  AJAX returned failure: {response}")
        return None

    results = response.get("data", {}).get("results", [])
    print(f"    ✓  AJAX: {len(results)} results received")
    return results


# ══════════════════════════════════════════════════════════════════════════
#  Passage parsing
# ══════════════════════════════════════════════════════════════════════════

async def parse_passages(page, slug: str) -> dict[int, dict]:
    """
    Parse passage text from div[id^="ielts-reading-transcript-"].
    Returns {part_num: {title, sections: [{heading, paragraphs}]}}.
    Handles lettered sections (A. text...) and intro paragraphs.
    Downloads any <img> found in passage paragraphs.
    """
    transcript_data = await page.evaluate("""
        () => {
            const results = {};
            document.querySelectorAll('[id^="ielts-reading-transcript-"]').forEach(div => {
                const partNum = parseInt(div.dataset.partNumber || div.id.replace('ielts-reading-transcript-', ''));
                const paragraphs = [];
                div.querySelectorAll('p').forEach(p => {
                    paragraphs.push({
                        html: p.innerHTML.trim(),
                        text: p.innerText.trim()
                    });
                });
                // Get passage title from subhead or first p
                const subheadEl = div.querySelector('.ielts-reading-passage-subhead');
                const title = subheadEl ? subheadEl.innerText.trim() : (paragraphs[0]?.text || '');
                results[partNum] = { title, paragraphs };
            });
            return results;
        }
    """)

    passages = {}
    SECTION_PAT = re.compile(r'^([A-H])[.)]\s+(.+)', re.DOTALL)

    for part_num_str, data in transcript_data.items():
        part_num = int(part_num_str)
        title    = data["title"]
        raw_paras = data["paragraphs"]

        sections: list[dict] = []
        current_section: dict = {"heading": "", "paragraphs": []}

        for para in raw_paras:
            text = para["text"].strip()
            html = para["html"].strip()

            # Skip empty or title-duplicate
            if not text or text == title:
                continue

            # Download any images in this paragraph
            img_tags = re.findall(r'<img[^>]+src="([^"]+)"', html)
            for img_url in img_tags:
                local_path = await download_image(page, img_url, slug)
                if local_path:
                    # Replace img src with local path marker (resolved in upload)
                    html = html.replace(img_url, f"LOCAL:{local_path}")

            # Detect lettered section: "A.  text" or "A)  text"
            m = SECTION_PAT.match(text)
            if m:
                # Save previous section
                if current_section["paragraphs"]:
                    sections.append(current_section)
                letter = m.group(1)
                body   = m.group(2).strip()
                # Use HTML version but with the letter prefix stripped
                body_html = re.sub(r'^[A-H][.)]\s*', '', html, count=1)
                current_section = {"heading": letter, "paragraphs": [body_html]}
            else:
                current_section["paragraphs"].append(html)

        if current_section["paragraphs"]:
            sections.append(current_section)

        passages[part_num] = {"title": title, "sections": sections}
        print(f"    Part {part_num}: '{title}' — {len(sections)} sections, "
              f"{sum(len(s['paragraphs']) for s in sections)} paragraphs")

    return passages


# ══════════════════════════════════════════════════════════════════════════
#  Question group parsing (JS-heavy extraction)
# ══════════════════════════════════════════════════════════════════════════

async def parse_question_groups_for_part(page, part_el, part_num: int) -> list[dict]:
    """
    For one part section element, extract all question groups.
    Each group is a set of H2+content+questions siblings.
    Returns raw group dicts (type detection happens in caller).

    Key additions over the original:
    - raw_section_html: innerHTML of section-content div (for context_html extraction)
    - n_hidden: count of hidden inputs (DnD zones for matching_sentence_endings)
    - dnd_pool_html: innerHTML of .options-dnd-panel for option pool extraction
    - Question items with no radio/text/select (sentence-ending stems) are now collected
    """
    raw_groups = await page.evaluate("""
        (partEl) => {
            const groups = [];

            // Find all H2 headings that are direct or near-direct children
            const h2Els = partEl.querySelectorAll('h2.ielts-reading-question-section-heading');

            h2Els.forEach(h2 => {
                const heading = h2.innerText.trim();
                const groupData = {
                    heading: heading,
                    instructions: '',
                    raw_section_html: '',   // NEW: full innerHTML of section-content
                    dnd_pool_html: '',      // NEW: innerHTML of .options-dnd-panel if present
                    questions: [],
                    option_pool: [],
                    n_text: 0,
                    n_radio: 0,
                    n_selects: 0,
                    n_hidden: 0,            // NEW: hidden inputs (DnD zones)
                };

                // Walk siblings after H2 until next H2
                let el = h2.nextElementSibling;
                while (el && el.tagName !== 'H2') {
                    const cls = el.className || '';

                    // ── Instructions / section-content div ───────────────
                    if (cls.includes('section-content')) {
                        groupData.instructions    = el.innerText.trim();
                        groupData.raw_section_html = el.innerHTML;  // NEW

                        // Completion types: Q items may be INSIDE this div
                        el.querySelectorAll('.ielts-reading-question-item').forEach(qItem => {
                            const numEl = qItem.querySelector('[id^="ielts-reading-question-number-"]');
                            if (!numEl) return;
                            const qNum = parseInt(numEl.id.replace('ielts-reading-question-number-', ''));
                            const textInputs = qItem.querySelectorAll('input[type="text"]');
                            const selects    = qItem.querySelectorAll('select');

                            // Get question text (span without input child, or label)
                            let qText = '';
                            qItem.querySelectorAll('span').forEach(s => {
                                if (s.querySelector('input') === null && !s.id && s.innerText.trim()) {
                                    qText = s.innerText.trim();
                                }
                            });
                            if (!qText) {
                                const labels = qItem.querySelectorAll('label');
                                if (labels.length) {
                                    qText = Array.from(labels).map(l => l.innerText.trim()).join(' ');
                                }
                            }

                            const imgs    = qItem.querySelectorAll('img');
                            const imgUrls = Array.from(imgs).map(i => i.src).filter(Boolean);

                            if (textInputs.length > 0) {
                                groupData.n_text += textInputs.length;
                                groupData.questions.push({
                                    number: qNum, text: qText, options: [],
                                    has_text: true, has_select: selects.length > 0,
                                    img_urls: imgUrls
                                });
                            } else if (selects.length > 0) {
                                groupData.n_selects += selects.length;
                                const opts = [];
                                selects[0].querySelectorAll('option').forEach(opt => {
                                    if (opt.value) opts.push({letter: opt.value, text: opt.innerText.trim()});
                                });
                                groupData.questions.push({
                                    number: qNum, text: qText, options: opts,
                                    has_text: false, has_select: true,
                                    img_urls: imgUrls
                                });
                            }
                        });
                    }

                    // ── Main questions div (radio / DnD / non-completion) ─
                    if (cls.includes('ielts-reading-questions') && !cls.includes('section')) {

                        // ── DnD option panel (matching_sentence_endings) ──
                        const dndPanel = el.querySelector('.options-dnd-panel');
                        if (dndPanel) {
                            groupData.dnd_pool_html = dndPanel.outerHTML;  // NEW
                        }

                        el.querySelectorAll('.ielts-reading-question-item').forEach(qItem => {
                            const numEl = qItem.querySelector('[id^="ielts-reading-question-number-"]');
                            if (!numEl) return;
                            const qNum = parseInt(numEl.id.replace('ielts-reading-question-number-', ''));

                            // ── Question text extraction ──────────────────
                            // Strategy 1: first <span> child that is NOT a drop-zone / number
                            let qText = '';
                            const directSpans = Array.from(qItem.children).filter(
                                s => s.tagName === 'SPAN' &&
                                     !s.classList.contains('options-drop-zone') &&
                                     !s.classList.contains('dnd-zone') &&
                                     !s.id
                            );
                            if (directSpans.length > 0) {
                                qText = directSpans[0].innerText.trim();
                            }

                            // Strategy 2: nested span > span (older markup)
                            if (!qText) {
                                const nestedSpans = qItem.querySelectorAll('span > span');
                                if (nestedSpans.length) qText = nestedSpans[0].innerText.trim();
                            }

                            // Strategy 3: clone, remove number, take first line
                            if (!qText) {
                                const clone = qItem.cloneNode(true);
                                const numStrong = clone.querySelector('[id^="ielts-reading-question-number-"]');
                                if (numStrong) numStrong.remove();
                                const dndZone = clone.querySelector('.options-drop-zone, .dnd-zone');
                                if (dndZone) dndZone.remove();
                                qText = clone.innerText.trim().split('\\n')[0].trim();
                            }

                            // ── Input counts ─────────────────────────────
                            const radios  = qItem.querySelectorAll('input[type="radio"], input[type="checkbox"]');
                            const hiddens = qItem.querySelectorAll('input[type="hidden"]');  // DnD

                            if (radios.length  > 0) groupData.n_radio  += radios.length;
                            if (hiddens.length > 0) groupData.n_hidden += hiddens.length;

                            // ── Radio options (MCQ / matching_information) ─
                            const options = [];
                            qItem.querySelectorAll('.ielts-reading-option').forEach(opt => {
                                const letterEl = opt.querySelector('.ielts-reading-option-letter');
                                const letter   = letterEl ? letterEl.innerText.trim() : '';
                                let optText = '';
                                opt.querySelectorAll('span').forEach(s => {
                                    if (!s.classList.contains('ielts-reading-option-letter') && s.innerText.trim()) {
                                        optText = s.innerText.trim();
                                    }
                                });
                                if (letter) options.push({letter, text: optText});
                            });

                            const imgs    = qItem.querySelectorAll('img');
                            const imgUrls = Array.from(imgs).map(i => i.src).filter(Boolean);

                            // ── Always push — handles DnD (hidden) and plain text stems ─
                            groupData.questions.push({
                                number: qNum,
                                text: qText,
                                options: options,
                                has_text: false,
                                has_select: false,
                                img_urls: imgUrls
                            });
                        });

                        // Option pool from first question options (for matching types)
                        if (groupData.questions.length > 0 && groupData.option_pool.length === 0) {
                            groupData.option_pool = groupData.questions[0].options;
                        }
                    }

                    el = el.nextElementSibling;
                }

                if (groupData.questions.length > 0) {
                    groups.push(groupData);
                }
            });

            return groups;
        }
    """, part_el)

    return raw_groups


# ══════════════════════════════════════════════════════════════════════════
#  Build ScoreMate group dict from raw group + type + results
# ══════════════════════════════════════════════════════════════════════════

async def build_group(
    page,
    slug: str,
    raw: dict,
    q_type: str,
    results_by_qnum: dict,
    group_idx: int,
) -> "Optional[dict]":
    """
    Convert a raw parsed group + detected type into a ScoreMate group dict.
    Downloads question images. Returns None if group should be skipped.

    Changes vs original:
    - Completion types: extracts context_html from raw_section_html via split_section_content()
    - matching_sentence_endings: extracts option pool from dnd_pool_html
    - q.text is only cleared when a context_html block exists (Variant A/B)
    - instructions is cleaned to only the task prompt (not the note body)
    """
    if q_type == "SKIP":
        return None

    q_items     = raw["questions"]
    option_pool = raw["option_pool"]
    group_id    = f"g{group_idx}"

    # ── For completion types: extract context_html and clean instructions ──
    context_html = ""
    if q_type in COMPLETION_TYPES:
        raw_section_html = raw.get("raw_section_html", "")
        instructions_text, body_html = split_section_content(raw_section_html)
        # Use parsed instructions if available; fall back to raw innerText
        # html.unescape converts &nbsp; &amp; etc. to plain text characters
        raw_instr = instructions_text if instructions_text.strip() else raw["instructions"]
        instructions = html.unescape(raw_instr).replace('\u00a0', ' ').strip()
        # Normalise runs of spaces that may result from entity decoding
        instructions = re.sub(r'  +', ' ', instructions)
        context_html = body_html  # empty for Variant C (individual sentences)
        if body_html:
            print(f"    📋  context_html extracted ({len(body_html)} chars)")
        else:
            print(f"    ℹ️   No context body found — individual sentence type")

    else:
        instructions = raw["instructions"]

    # Extract constraint from cleaned instructions
    constraint = extract_constraint(instructions) if q_type in COMPLETION_TYPES else ""

    # ── Build questions ────────────────────────────────────────────────────
    questions = []
    for qi in q_items:
        q_num   = qi["number"]
        result  = results_by_qnum.get(q_num, {})
        correct = str(result.get("correct_answer", "")).strip()
        expl    = str(result.get("explanation", "")).strip()

        # Download question images
        q_img_url = None
        for img_url in qi.get("img_urls", []):
            if img_url and img_url.startswith("http"):
                local = await download_image(page, img_url, slug)
                if local:
                    q_img_url = f"LOCAL:{local}"
                    break

        q_dict: dict = {
            "number"         : q_num,
            "text"           : qi["text"],
            "answer"         : correct,
            "answer_location": expl,
            "explanation"    : expl,
            "image_url"      : q_img_url,
        }

        # MCQ: add options per question
        if q_type.startswith("mcq_"):
            q_dict["options"] = qi.get("options", [])

        # Completion types:
        #   Variant A/B (context_html exists): text lives in context_html, clear q.text
        #   Variant C (no context_html): text is the sentence stem, keep it
        if q_type in COMPLETION_TYPES and context_html:
            q_dict["text"] = ""

        questions.append(q_dict)

    if not questions:
        print(f"    ⚠️  Group {group_id} has no questions — skipping")
        return None

    # ── Build option pool ─────────────────────────────────────────────────
    built_pool: list[dict] = []

    if q_type in ("matching_information", "matching_headings"):
        # Shared option pool from the questions div
        if option_pool:
            seen_letters: set[str] = set()
            for opt in option_pool:
                letter = opt.get("letter", "")
                text   = opt.get("text", "").strip()
                if letter and letter not in seen_letters:
                    if text == letter or not text:
                        text = f"Paragraph {letter}"
                    built_pool.append({"letter": letter, "text": text})
                    seen_letters.add(letter)

    elif q_type == "matching_sentence_endings":
        # Option pool is in the .options-dnd-panel sibling inside ielts-reading-questions
        dnd_pool_html = raw.get("dnd_pool_html", "")
        if dnd_pool_html:
            built_pool = extract_option_pool_from_dnd_cards(dnd_pool_html)
            print(f"    🃏  DnD option pool extracted: {len(built_pool)} options")
        if not built_pool:
            print(f"    ⚠️  No DnD pool found for matching_sentence_endings group {group_id}")

    # ── Assemble group ─────────────────────────────────────────────────────
    group: dict = {
        "group_id"    : group_id,
        "type"        : q_type,
        "instructions": instructions,
        "constraint"  : constraint,
        "context_html": context_html,
        "option_pool" : built_pool,
        "allow_reuse" : True,
        "questions"   : questions,
    }

    return group


# ══════════════════════════════════════════════════════════════════════════
#  Main per-test scrape function
# ══════════════════════════════════════════════════════════════════════════

async def scrape_test(page, test_info: dict) -> "Optional[dict]":
    url  = test_info["url"]
    slug = test_info["slug"]
    book = test_info["book_num"]
    tnum = test_info["test_num"]

    print(f"\n{'='*64}")
    print(f"📖  Scraping: {slug}")
    print(f"    URL: {url}")
    print(f"{'='*64}")

    # ── Navigate ──────────────────────────────────────────────────────────
    await page.goto(url, wait_until="networkidle", timeout=30_000)
    try:
        await page.wait_for_selector("#ielts-reading-test-form", state="attached", timeout=15_000)
        await page.wait_for_selector("#ielts_reading_test_nonce", state="attached", timeout=5_000)
    except Exception:
        current_url = page.url
        page_title  = await page.title()
        has_login   = await page.query_selector("input[name='log'], #loginform, form.login")
        print(f"    ❌  Test form not found — skipping this test")
        print(f"    🔍  current URL : {current_url}")
        print(f"    🔍  page title  : {page_title}")
        print(f"    🔍  login form? : {has_login is not None}")
        return None
    await asyncio.sleep(1.5)  # let JS settle
    print("    ✓  Page ready")

    # ── AJAX: get answers + explanations ──────────────────────────────────
    results = await ajax_get_results(page)
    if not results:
        print("    ❌  AJAX failed — skipping")
        return None

    # Build lookup by question number (1-indexed)
    results_by_qnum: dict[int, dict] = {i + 1: r for i, r in enumerate(results)}

    # ── Parse passages ────────────────────────────────────────────────────
    print("📄  Parsing passages …")
    passages = await parse_passages(page, slug)
    if not passages:
        print("    ❌  No passages found — skipping")
        return None

    # ── Parse question groups ─────────────────────────────────────────────
    print("❓  Parsing question groups …")
    part_els = await page.query_selector_all('[id^="ielts-reading-question-section-"]')

    all_groups_by_part: dict[int, list[dict]] = {}
    group_counter = 1

    for part_el in part_els:
        part_num = int(await part_el.get_attribute("data-part-number") or "0")
        raw_groups = await parse_question_groups_for_part(page, part_el, part_num)

        built_groups: list[dict] = []

        for raw in raw_groups:
            heading      = raw["heading"]
            instructions = raw["instructions"]
            n_text       = raw["n_text"]
            n_radio      = raw["n_radio"]
            n_selects    = raw["n_selects"]
            n_hidden     = raw.get("n_hidden", 0)
            option_pool  = raw["option_pool"]
            q_items      = raw["questions"]

            # Per-question radio option counts (for MCQ vs matching detection)
            per_q_counts = [len(q["options"]) for q in q_items if q["options"]]

            print(f"\n  Part {part_num} [{heading}]  "
                  f"Qs={len(q_items)}  text={n_text}  radio={n_radio}  sel={n_selects}  hidden={n_hidden}")

            # ── Type detection ─────────────────────────────────────────────
            q_type, is_auto = detect_type(
                instructions, n_text, n_radio, n_selects, n_hidden,
                option_pool, per_q_counts
            )

            if q_type is None:
                # Check remembered rules first
                rule_type = check_rule(instructions)
                if rule_type:
                    q_type  = rule_type
                    is_auto = True
                    print(f"    🔁  Rule auto-applied: {q_type}")

            if q_type is None:
                # Interactive prompt
                stems = [q["text"] for q in q_items if q.get("text")]
                q_type = await interactive_prompt(
                    slug, heading, instructions,
                    stems, n_text, n_radio, option_pool
                )

            if q_type == "SKIP":
                print(f"    ⏭️  Skipped")
                continue

            print(f"    → Type: {q_type}  {'(auto)' if is_auto else '(manual)'}")

            # ── Build ScoreMate group ──────────────────────────────────────
            built = await build_group(
                page, slug, raw, q_type,
                results_by_qnum, group_counter
            )
            if built:
                built_groups.append(built)
                group_counter += 1

        if built_groups:
            all_groups_by_part[part_num] = built_groups

    # ── Assemble test_json ────────────────────────────────────────────────
    parts = []
    for part_num in sorted(all_groups_by_part.keys()):
        passage = passages.get(part_num, {"title": f"Part {part_num}", "sections": []})
        parts.append({
            "part_number"     : part_num,
            "passage"         : passage,
            "question_groups" : all_groups_by_part[part_num],
        })

    test_json = {
        "title"           : test_info.get("title", f"Cambridge IELTS {book} Academic Reading Test {tnum}"),
        "slug"            : slug,
        "category"        : "academic",
        "source_book"     : f"Cambridge IELTS {book}",
        "provider"        : "cambridge",   # utils/providers.py
        "book"            : int(book),
        "test_number"     : int(tnum),
        "total_questions" : 40,
        "time_limit"      : 60,
        "parts"           : parts,
    }

    # ── Save ──────────────────────────────────────────────────────────────
    SCRAPED_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SCRAPED_DIR / f"{slug}.json"
    out_path.write_text(json.dumps(test_json, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  ✅  Saved → {out_path}")
    return test_json


# ══════════════════════════════════════════════════════════════════════════
#  Entry point
# ══════════════════════════════════════════════════════════════════════════

async def main():
    import argparse
    parser = argparse.ArgumentParser(description="Engnovate reading test scraper")
    parser.add_argument("--url",  help="Scrape a single test URL")
    parser.add_argument("--slug", help="Slug for the single test")
    args = parser.parse_args()

    # Build test list
    if args.url and args.slug:
        m = re.search(r'cambridge-ielts-(\d+)-academic-reading-test-(\d+)', args.slug)
        tests = [{
            "url"      : args.url,
            "slug"     : args.slug,
            "title"    : f"Cambridge IELTS {m.group(1) if m else '?'} Academic Reading Test {m.group(2) if m else '?'}",
            "book_num" : int(m.group(1)) if m else 0,
            "test_num" : int(m.group(2)) if m else 0,
        }]
    elif LIST_FILE.exists():
        tests = json.loads(LIST_FILE.read_text(encoding="utf-8"))
        print(f"📋  Loaded {len(tests)} tests from {LIST_FILE}")
    else:
        print(f"❌  No test list found at {LIST_FILE}.")
        print("    Run 0_list_tests.py first, or use --url + --slug")
        sys.exit(1)

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("❌  playwright not installed.")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SCRAPED_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        page    = await browser.new_page(user_agent=UA)

        # ── Login gate ────────────────────────────────────────────────────
        # Browser opens fresh with no session. Navigate to login page and
        # wait for the user to log in manually before scraping begins.
        print("\n🔐  Opening Engnovate login page …")
        print("    Please log in to your Engnovate account in the browser window.")
        print("    The scraper will AUTOMATICALLY continue once login is complete.\n")
        await page.goto("https://engnovate.com/login/", wait_until="domcontentloaded", timeout=30_000)

        # Wait until URL leaves /login/ — this fires AFTER the redirect completes,
        # meaning the session cookie is already set by the server.
        await page.wait_for_url(
            lambda url: "/login" not in url,
            timeout=300_000  # 5-minute window to log in
        )
        # Let the post-login page fully settle (JS, cookies)
        await page.wait_for_load_state("networkidle", timeout=15_000)
        await asyncio.sleep(2)
        print("    ✅  Logged in — starting scrape …\n")

        ok_count   = 0
        skip_count = 0

        target_slug = None
        if len(sys.argv) == 3 and sys.argv[1] == "--slug":
            target_slug = sys.argv[2]
            tests = [t for t in tests if t["slug"] == target_slug]
            if not tests:
                print(f"❌  Test slug '{target_slug}' not found in test_list.json")
                return

        for i, test_info in enumerate(tests):
            slug = test_info["slug"]
            out_path = SCRAPED_DIR / f"{slug}.json"

            # Skip already-scraped (resume-friendly)
            if out_path.exists():
                print(f"⏭️  Already scraped: {slug}")
                continue

            result = await scrape_test(page, test_info)
            if result:
                ok_count += 1
            else:
                skip_count += 1

            # Rate limit between tests
            if i < len(tests) - 1:
                print(f"\n⏳  Waiting {RATE_LIMIT_SEC}s before next test …")
                await asyncio.sleep(RATE_LIMIT_SEC)

        await browser.close()

    print(f"\n{'='*64}")
    print(f"🏁  Done!  Scraped={ok_count}  Skipped/failed={skip_count}")
    print(f"    Output: {SCRAPED_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
