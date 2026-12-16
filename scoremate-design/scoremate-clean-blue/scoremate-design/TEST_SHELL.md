# ScoreMate test shell spec (Clean Blue)

One shared full-screen exam frame for Reading, Listening, Writing and Speaking.
Mockups: T-Reading, T-Listening, T-Writing, T-Speaking (.dc.html, design references only;
ignore <x-dc>, <helmet>, support.js and the script block, copy markup and inline styles).

## Layout (identical on every test)

```
┌ Top bar (68px) ───────────────────────────────────────────────┐
│ Exit │ [skill icon] SKILL / test name │ Part tabs │ Timer  [Primary] │
├ Left pane ───────────────┬ Right pane (bg #F8FAFC) ────────────┤
│ What you read or hear    │ Where you answer (white cards)      │
│ (serif text)             │                                     │
├ Bottom bar (≈64px) ──────┴─────────────────────────────────────┤
│ Progress for this skill                     │ Skill controls   │
└───────────────────────────────────────────────────────────────┘
```

- Full screen: no site header or nav while a test is running. Exit asks to confirm.
- Root: 100vh, flex column. Left and right panes scroll independently.
- Draggable divider between panes (min 30% / max 70%), stack vertically under 900px.

## What each skill puts in the slots

| Slot | Reading | Listening | Writing | Speaking |
|---|---|---|---|---|
| Skill colour / tint | #1D4ED8 / #DBEAFE | #0F766E / #CCFBF1 | #B45309 / #FEF3C7 | #6D28D9 / #EDE9FE |
| Tabs | Passage 1–3 | Part 1–4 | Task 1–2 | Part 1–3 |
| Primary button | Submit test | Submit test | Get my band score | Get my band score |
| Left pane | Passage | Audio player + notes box | Task prompt (+ chart for Task 1) | Question / cue card + prep notes |
| Right pane | Question groups | Question groups | Essay editor | Recorder |
| Bottom left | Question navigator (current part's numbers, other parts as "Part 2 · 0/13") | same | Word count bar | Prepare → Speak → Feedback steps |
| Bottom right | Review checkbox, Prev, Next | same | Other task status, "Draft saved" | Part status |

## Design tokens

- Fonts: Inter (UI), Space Grotesk (timer and numbers), Source Serif 4 (passages, prompts, essays, notes).
- Ink #0F172A, muted #475569 / #64748B, borders #E5E7EB, primary #2563EB.
- Radius: 10px buttons, 14px cards. Touch targets at least 44px.

## Question components (Reading and Listening)

- Group header: "Questions 1–4" (18px, 600) and one muted instruction line, key words in bold.
- Gap fill: inline text input 150×40, question number as placeholder.
  States: empty (#CBD5E1 border), current (2px #2563EB), answered (#93C5FD border, #EFF6FF fill).
- True / False / Not given, Yes / No / Not given: three radio buttons styled as pills.
- Multiple choice: full-width rows with a radio, letter and text.

## Navigator states

| State | Style |
|---|---|
| Not answered | white, #E5E7EB border |
| Answered | #DBEAFE fill, #1E40AF text |
| Current | 2px #2563EB border |
| Marked for review | #FFFBEB fill, #FCD34D border, #92400E text |

"Review" is a checkbox for the current question, as in the real computer-based IELTS.
Before submitting, show a summary: answered, unanswered and marked-for-review counts.

## Behaviour to keep

- Answers, notes, highlights and essay text autosave (localStorage or the existing API).
- Timer counts down; at 5 minutes left show a quiet amber state, at 0 auto-submit.
- Listening audio plays once (no seek bar dragging) in exam mode.
- Reading: select passage text to highlight (#FEF08A); click a highlight to remove it.
