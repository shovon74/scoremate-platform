"""
Patch script: Fix context_html for Q33-37 in Test 2 scraped JSON.

What it does:
  1. Strips the DnD draggable-card panel from the end of context_html
     (it was wrongly included in the body instead of the option_pool).
  2. Injects [[N]] markers at the correct blank positions in the passage text.
  3. Removes the "Write the correct letter, A-H..." line from context_html
     (it belongs in instructions, not the passage body).

Run: python3 scripts/engnovate_scraper/patch_q33_37.py
"""
import json, re, copy
from pathlib import Path

SCRAPED = Path("scripts/engnovate_scraper/output/scraped/cambridge-ielts-20-academic-reading-test-2.json")

with open(SCRAPED) as f:
    data = json.load(f)

patched = False
for part in data["parts"]:
    for g in part["question_groups"]:
        nums = [q["number"] for q in g.get("questions", [])]
        if 33 not in nums:
            continue

        ctx = g["context_html"]

        # ── Step 1: Strip the DnD panel (draggable cards) appended at end ──
        # Everything from the opening <div> before the dnd-panel-instruction is noise.
        passage_html, *_ = re.split(
            r"\n?<div>\s*\n\s*<p[^>]*class=\"dnd-panel-instruction\"", ctx
        )
        passage_html = passage_html.strip()

        # ── Step 2: Remove the "Write the correct letter..." instruction line ──
        # It's already in the group's `instructions` field; no need in context_html.
        passage_html = re.sub(
            r"<p>Write the correct letter.*?</p>\s*",
            "",
            passage_html,
            flags=re.I | re.S,
        )
        passage_html = passage_html.strip()

        # ── Step 3: Inject [[N]] markers at each blank gap in the passage text ──
        #
        # Blank 1 (Q33): after "had in their " — ends with " their . "
        #   Pattern: "in their " + gap + ". The umpire's"
        passage_html = re.sub(
            r"(had in their\s*)(\.\s*The umpire)",
            r"\1[[33]]\2",
            passage_html,
        )

        # Blank 2 (Q34): "required a " + gap + " about whether"
        passage_html = re.sub(
            r"(required a\s*)( about whether)",
            r"\1[[34]]\2",
            passage_html,
        )

        # Blank 3 (Q35): "through a " + gap + " extending approximately"
        passage_html = re.sub(
            r"(through a\s*)( extending approximately)",
            r"\1[[35]]\2",
            passage_html,
        )

        # Blank 4 (Q36): "In the past, &nbsp;" + gap + "over strike calls"
        # Scraped text: "In the past, &nbsp;over strike calls" (blank stripped, &nbsp; remains)
        passage_html = re.sub(
            r"(In the past,\s*(?:&nbsp;|\u00a0)\s*)(over strike calls)",
            r"\1[[36]] \2",
            passage_html,
        )

        # Blank 5 (Q37): "strike calls were met with " + gap (end of last <p>)
        passage_html = re.sub(
            r"(strike calls were met with\s*)(</p>)",
            r"\1[[37]]\2",
            passage_html,
        )

        # ── Verify all 5 markers were injected ──
        found = re.findall(r"\[\[(\d+)\]\]", passage_html)
        if sorted(found) != ["33", "34", "35", "36", "37"]:
            print(f"  ❌ Marker injection incomplete! Found: {found}")
            print("  Context:")
            print(passage_html)
        else:
            print(f"  ✅ All 5 markers injected: {found}")

        g["context_html"] = passage_html
        patched = True
        print("  Patched context_html:")
        print(passage_html[:600])

if patched:
    with open(SCRAPED, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("\n✅ Saved patched JSON to", SCRAPED)
else:
    print("❌ Group Q33-37 not found")
