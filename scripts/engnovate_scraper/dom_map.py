"""
dom_map.py — Engnovate DOM Structure Mapper (corrected)
=======================================================
Each question GROUP inside a part section is a set of 3 siblings:
  1. <h2 class="ielts-reading-question-section-heading"> Questions N-M </h2>
  2. <div class="ielts-reading-question-section-content"> (instructions) </div>
  3. <div class="ielts-reading-questions"> (actual question items) </div>

For completion types, question inputs may live INSIDE the content div.
For TFNG/matching/MCQ, question items live in the 3rd sibling div.
"""
import re

with open('scripts/engnovate_scraper/output/test_submit_dom.html', encoding='utf-8') as f:
    html = f.read()

# ── Helpers ───────────────────────────────────────────────────────────────

def strip_tags(s):
    return re.sub(r'<[^>]+>', ' ', s).strip()

def find_balanced_div(src, start):
    """Return (start_of_content, end_pos) for a <div> starting at `start`."""
    depth = 0
    i = start
    while i < len(src):
        if src[i:i+5] in ('<div ', '<div>'):
            depth += 1
        elif src[i:i+6] == '</div>':
            depth -= 1
            if depth == 0:
                return i + 6
        i += 1
    return len(src)

# ── Find part sections ─────────────────────────────────────────────────────
part_pat = re.compile(
    r'<div\s+id="(ielts-reading-question-section-(\d+))"\s+[^>]*data-part-number="(\d+)"'
)
parts_found = [(m.start(), m.group(1), m.group(3)) for m in part_pat.finditer(html)]
print(f"Found {len(parts_found)} part sections\n")

for part_start, part_id, part_num in parts_found:
    part_end = find_balanced_div(html, part_start)
    part_html = html[part_start:part_end]

    print(f"\n{'='*64}")
    print(f"  PART {part_num}  |  {part_id}")
    print(f"{'='*64}")

    # ── Find all H2 headings inside this part (each starts a new group) ──
    h2_hits = list(re.finditer(
        r'<h2\s+class="ielts-reading-question-section-heading"\s*>(.*?)</h2>',
        part_html, re.DOTALL
    ))
    print(f"  Groups in this part: {len(h2_hits)}")

    for gi, h2m in enumerate(h2_hits):
        heading_raw = strip_tags(h2m.group(1)).strip()
        # Q range from heading e.g. "Questions 8-13"
        q_range = re.search(r'(\d+)[\-–](\d+)', heading_raw)
        q_first = int(q_range.group(1)) if q_range else None
        q_last  = int(q_range.group(2)) if q_range else None

        # Extent of this group: from after the H2 to the next H2 (or part end)
        group_start = h2m.end()
        group_end   = h2_hits[gi+1].start() if gi+1 < len(h2_hits) else len(part_html)
        group_html  = part_html[group_start:group_end]

        print(f"\n  ── Group {gi+1}: [{heading_raw}]  (Q{q_first}–Q{q_last}) ──")

        # ── Instructions from section-content div ─────────────────────────
        instr_divs = list(re.finditer(
            r'<div\s+class="ielts-reading-question-section-content"', group_html
        ))
        instructions_text = ''
        if instr_divs:
            id_start = instr_divs[0].start()
            id_end   = find_balanced_div(group_html, id_start)
            instr_html = group_html[id_start:id_end]
            instructions_text = ' '.join(strip_tags(instr_html).split())

        # ── Questions from ielts-reading-questions div ────────────────────
        q_divs = list(re.finditer(r'<div\s+class="ielts-reading-questions"', group_html))
        q_html = ''
        if q_divs:
            qd_start = q_divs[0].start()
            qd_end   = find_balanced_div(group_html, qd_start)
            q_html   = group_html[qd_start:qd_end]

        # ALSO check content div for text inputs (completion types store inputs there)
        all_group_html = group_html  # full group

        # ── Input analysis ────────────────────────────────────────────────
        text_inputs  = re.findall(r'<input[^>]+type="text"[^>]*>', all_group_html)
        radio_inputs = re.findall(r'<input[^>]+type="radio"[^>]*>', all_group_html)
        selects      = re.findall(r'<select[^>]*>', all_group_html)
        checkboxes   = re.findall(r'<input[^>]+type="checkbox"[^>]*>', all_group_html)

        # Radio option labels
        radio_label_els = re.findall(
            r'<label[^>]*class="ielts-reading-option-letter"[^>]*>(.*?)</label>',
            all_group_html, re.DOTALL
        )
        unique_radio_labels = sorted(set(strip_tags(l) for l in radio_label_els))

        # Question item divs
        q_items = re.findall(r'<div\s+class="ielts-reading-question-item"', all_group_html)

        # Question numbers
        q_nums = re.findall(r'id="ielts-reading-question-number-(\d+)"', all_group_html)

        # Per-question radio count (distinguishes MCQ from shared-pool matching)
        per_q_radios = {}
        if radio_inputs and q_nums:
            for i, qn in enumerate(q_nums):
                q_start_pos = all_group_html.find(f'id="ielts-reading-question-number-{qn}"')
                if q_start_pos < 0:
                    continue
                # Up to next question or end
                if i+1 < len(q_nums):
                    next_pos = all_group_html.find(f'id="ielts-reading-question-number-{q_nums[i+1]}"')
                else:
                    next_pos = len(all_group_html)
                block = all_group_html[q_start_pos:next_pos]
                per_q_radios[qn] = len(re.findall(r'<input[^>]+type="radio"[^>]*>', block))

        # Option pool (for matching types — look for lettered items in a list)
        option_pool = re.findall(
            r'<div\s+class="ielts-reading-option"[^>]*>(.*?)</div>',
            all_group_html, re.DOTALL
        )
        pool_texts = [strip_tags(o)[:80] for o in option_pool[:10]]

        # ── Print findings ────────────────────────────────────────────────
        print(f"     Q numbers   : {q_nums}")
        print(f"     Q items     : {len(q_items)}")
        print(f"     text inputs : {len(text_inputs)}")
        print(f"     radio inputs: {len(radio_inputs)}")
        print(f"     selects     : {len(selects)}")
        print(f"     checkboxes  : {len(checkboxes)}")
        if unique_radio_labels:
            print(f"     radio labels: {unique_radio_labels}")
        if per_q_radios:
            print(f"     per-Q radios: {per_q_radios}")
        if pool_texts:
            print(f"     option pool : {pool_texts[:3]}")
        if instructions_text:
            print(f"     instruction : {instructions_text[:120]}")

        # ── Type Detection ────────────────────────────────────────────────
        ul = set(unique_radio_labels)
        n_q = len(q_nums) or max(1, (q_last - q_first + 1)) if q_first and q_last else 1
        avg_radios = len(radio_inputs) / n_q if n_q else 0

        if len(text_inputs) > 0 and len(radio_inputs) == 0 and len(selects) == 0:
            detected = "FLAG:completion  (sentence/note/summary/table — manual choice needed)"
        elif len(text_inputs) > 0 and len(radio_inputs) == 0 and len(selects) == 0 and n_q == 1:
            detected = "FLAG:short_answer  (single text, manual choice)"
        elif 'TRUE' in ul and 'FALSE' in ul and 'NOT GIVEN' in ul:
            detected = "tfng  ✓ auto-detected"
        elif 'YES' in ul and 'NO' in ul and 'NOT GIVEN' in ul:
            detected = "ynng  ✓ auto-detected"
        elif len(selects) > 0:
            detected = "matching_headings  ✓ (select dropdowns)"
        elif len(radio_inputs) > 0 and per_q_radios:
            max_per_q = max(per_q_radios.values())
            if max_per_q >= 4:
                detected = "mcq_single  ✓ (each Q has >=4 own radio options)"
            elif max_per_q <= 2 and len(option_pool) > 0:
                detected = "FLAG:matching  (shared pool, manual: matching_headings or matching_information)"
            else:
                detected = f"FLAG:unknown  (avg={avg_radios:.1f} radios/Q, max/Q={max_per_q})"
        elif len(radio_inputs) > 0:
            detected = "FLAG:unknown  (radios but no per-Q count)"
        else:
            detected = "FLAG:unknown  (no inputs at all — may be drag-drop or JS-rendered)"

        print(f"     → TYPE      : {detected}")

print("\n\nDOM mapping complete.")
