# ScoreMate — LLM Context File

> **Last updated: 2026-12-26**
> This file is the authoritative high-level summary for any LLM/agent working on this project.
> For full architectural details, schemas, and gotchas → read `GEMINI.md`.
>
> **SEO and production:** the public pages are built for search engines (real
> paths, one address per page, a title, description and canonical URL on every
> page). Keep it that way, and before any production deployment go through the
> "Production deployment checklist (SEO)" below and remind the user of it.

---

## 1. Project Overview

**ScoreMate** is a web-based IELTS preparation platform. Students practice all four IELTS skills:

| Module | Status | AI-powered? |
|--------|--------|-------------|
| Writing Task 1 (Report / Letter) | ✅ Complete | Yes — Gemini 2.5 Flash |
| Writing Task 2 (Essay) | ✅ Complete | Yes — Gemini 2.5 Flash |
| Speaking (Parts 1, 2, 3) | ✅ Complete | Yes — Gemini 2.5 Flash |
| Reading (Academic & General) | ✅ Complete | No — rule-based scoring |
| Listening (Academic & General) | ✅ Complete | No — rule-based scoring |
| Band Score Calculators | ✅ Complete | No |

---

## 2. Technology Stack

| Layer | Choice |
|-------|--------|
| Backend | Python 3.9 / Flask |
| Database | SQLite via Flask-SQLAlchemy |
| Auth | Flask-Login |
| AI | Google Gemini 2.5 Flash (`google-genai`) |
| Frontend | Vanilla HTML5 / CSS3 / JS ES6+ — **no framework, no bundler** |
| Icons | Admin and sidebar: Tabler Icons (`ti ti-*` via CDN). Student pages: inline SVG (`skill_icon` in `templates/partials/icons.html`) |
| Deploy | `Procfile` + `requirements.txt` (Heroku-compatible) |

---

## 3. Development Setup

```bash
# Clone and set up
cd ScoreMate
pip install -r requirements.txt

# Create .env file:
GEMINI_API_KEY=your_key_here
FLASK_DEBUG=1

# Run server
python app.py
# → http://localhost:5000

# Note: macOS AirPlay uses port 5000; if conflict:
# flask run --port=5001
```

### Key Admin Credentials (local dev)
- Superadmin: `test_admin@example.com` / `password123`
- Superadmin: `nits.bubun.cs@gmail.com` (main developer account)
- Superadmin: `admin_t@t.com`

To promote any user to admin:
```bash
python scripts/manage_roles.py
```

### Database
`scoremate.db` is **gitignored** — auto-created on first run. On a new machine the DB starts empty.
Use the upload scripts to re-populate with test content (see Section 6 below).

---

## 4. Project Structure

```
ScoreMate/
├── app.py                          # Flask app factory: create_app()
├── config.py                       # API keys, DB path, secret key
├── .env                            # GEMINI_API_KEY, FLASK_DEBUG (gitignored)
├── scoremate.db                    # SQLite DB — gitignored, auto-created
│
├── blueprints/
│   ├── admin/admin.py              # /admin/ — user management
│   ├── auth/auth.py                # /auth/login, /auth/register
│   ├── writing/task1.py            # /api/writing/task1/check
│   ├── writing/task2.py            # /api/writing/task2/check
│   ├── writing/writing_api.py      # /api/writing/tests (bank list)
│   ├── writing/writing_admin.py    # /admin/writing/* — CRUD + chart image upload
│   ├── speaking/speaking.py        # /api/speaking/evaluate|generate|tests
│   ├── speaking/speaking_admin.py  # /admin/speaking/* — CRUD
│   ├── reading/
│   │   ├── reading_admin.py        # /admin/reading/* — CRUD + image upload
│   │   └── reading_api.py          # /api/reading/* — student-facing endpoints
│   └── listening/
│       ├── listening_admin.py      # /admin/listening/* — CRUD + audio/image upload
│       └── listening_api.py        # /api/listening/* — student-facing endpoints
│
├── models/
│   ├── __init__.py                 # db = SQLAlchemy()
│   ├── user.py                     # User, EvaluationResult models
│   ├── reading.py                  # ReadingTest, ReadingAttempt models
│   ├── listening.py                # ListeningTest, ListeningAttempt models
│   ├── writing.py                  # WritingTest
│   └── speaking.py                 # SpeakingTest
│
├── services/
│   └── gemini_service.py           # Singleton GeminiService
│
├── utils/
│   ├── decorators.py               # @role_required decorator
│   ├── question_types.py, providers.py   # the lists used for filters
│   └── test_meta.py                # provider/book/test_number/question_types on every test save
│
├── static/css/                     # One CSS file per feature area
├── static/js/                      # home.js, test_lists.js, calculators.js, generators.js (public pages), test_shell.js + per-skill test scripts, builders
├── templates/                      # base.html + pages/ (public pages), test_shell.html, tests/<skill>.html, admin/, auth/
│
├── scripts/
│   ├── manage_roles.py             # CLI role promotion
│   ├── upload_tests.py             # Uploads built tests (reading, listening, writing, speaking) → local ScoreMate admin API
│   ├── audit_test_data.py          # Checks built tests and the DB for import errors
│   ├── engnovate_scraper/          # Cambridge IELTS scraper (from engnovate.com)
│   │   ├── 0_list_tests.py
│   │   ├── 1_scrape.py             # Playwright-based (headless=False, Cloudflare bypass)
│   │   ├── dom_map.py
│   │   └── output/
│   │       ├── scraped/            # Per-test JSON files (committed to repo)
│   │       └── upload_log.json
│   └── jumpinto_scraper/           # Alternative scraper (from jumpinto.com)
│       ├── 0_recon.py
│       ├── 1_explore_api.py
│       ├── 2_capture_answers.py
│       ├── 3_scrape.py
│       ├── 4_build_tests.py        # Obsolete, do not run (wrong answer keys)
│       ├── 5_scrape_listening.py, 6_fetch_audio.py   # Listening tests and audio
│       ├── 7_scrape_writing.py     # Writing bank (Task 1 + Task 2, chart images)
│       ├── 8_scrape_speaking.py    # Speaking bank (Parts 1-3, text only)
│       ├── probe_submit.py
│       └── output/
│           ├── api_responses/      # Captured API JSON + screenshots per part (committed)
│           └── scraped/            # Final test JSONs (also copied to engnovate_scraper/output/scraped/)
│
├── GEMINI.md                       # Full agent onboarding guide — READ THIS
└── LLM_CONTEXT.md                  # This file — high-level summary
```

---

## 5. Current Feature Status (as of 2026-09-20)

| Feature | Status | Notes |
|---------|--------|-------|
| Writing Task 1 + Task 2 (Gemini eval) | ✅ Complete | |
| Speaking eval + sample generation | ✅ Complete | Scores from the transcript and the recorded audio |
| Writing test bank (Jumpinto, Cambridge 16–21 Academic) | ✅ Complete | 24 tests; Task 1 and 2 on separate pages; results saved per test |
| Writing test bank (Engnovate, Cambridge 16–20 General Training) | ✅ Complete | 20 tests; Task 1 is a letter or an email |
| Speaking test bank (Jumpinto) | ✅ Complete | Cambridge 16–21 captured (24 tests); upload with `upload_tests.py --module speaking` |
| Auth (login/register/roles) | ✅ Complete | |
| Unified sidebar + navbar | ✅ Complete | Shared partial; `active_page` var controls highlight |
| Student + Admin dashboards | ✅ Complete | Last 10 reading + listening attempts shown |
| Reading module — 9 question types | ✅ Complete | |
| Reading — Answer Review mode | ✅ Complete | Mirrors listening review mode 1:1 |
| Listening module — 8 question types | ✅ Complete | |
| Listening — Transcript / Locate Answer | ✅ Complete | `has_transcript` flag + `{{answer}}[[N]]` markup |
| Reading builder (admin 3-tab wizard) | ✅ Complete | |
| Listening builder (admin 3-tab wizard) | ✅ Complete | |
| Band score calculators | ✅ Complete | |

---

## 6. Test Content — What's Available & How to Restore

> ⚠️ `scoremate.db` is gitignored. All scraped test JSONs ARE in the repo. Re-upload on new machine.

### All scraped JSONs in repo (ready to upload)
Path: `scripts/engnovate_scraper/output/scraped/`

```
cambridge-ielts-19-academic-reading-test-1.json   ← official Cambridge 19 answer keys
cambridge-ielts-19-academic-reading-test-2.json
cambridge-ielts-19-academic-reading-test-3.json
cambridge-ielts-19-academic-reading-test-4.json
cambridge-ielts-20-academic-reading-test-1.json   ← scraped from engnovate.com
cambridge-ielts-20-academic-reading-test-2.json
cambridge-ielts-20-academic-reading-test-3.json
```

### To re-populate DB on a new machine
```bash
# 1. Start the server
python app.py

# 2. Upload everything in one command
python scripts/upload_tests.py

# The uploader:
# - Reads all JSONs from output/scraped/
# - Logs in as test_admin@example.com / password123
# - POSTs to http://127.0.0.1:5000/admin/reading/save
# - Publishes each test automatically
# - Logs results to output/upload_log.json
```

---

## 7. Scraper Pipelines

### Pipeline A — Engnovate Scraper (`scripts/engnovate_scraper/`)

Scrapes Cambridge IELTS reading tests from `engnovate.com`.

```bash
# Step 1: build test URL list (already done — output/test_list.json exists)
python scripts/engnovate_scraper/0_list_tests.py

# Step 2: scrape a test (Playwright — requires visible Chrome, headless=False)
python scripts/engnovate_scraper/1_scrape.py --slug cambridge-ielts-20-academic-reading-test-4

# Step 3: upload to ScoreMate (server must be running)
python scripts/upload_tests.py --slug cambridge-ielts-20-academic-reading-test-4
```

**Gotchas:**
- Requires `headless=False` — Cloudflare blocks headless browsers
- Admin credentials hardcoded in `scripts/upload_tests.py`: `test_admin@example.com` / `password123`
- Server URL hardcoded: `http://127.0.0.1:5000`

### Pipeline B — Jumpinto Scraper (`scripts/jumpinto_scraper/`)

Used for Cambridge IELTS 16–21 Reading, Academic (3 parts) and General Training
(`--track general-training`, 5 parts, 6 for Cambridge 17 Test 1): 24 tests each, all live.
Site: `jumpinto.com`.

**Do not run `4_build_tests.py`.** Its hand-typed `OFFICIAL_ANSWERS` table is wrong and it overwrites the correct Cambridge 19 files (see "Failed Attempts and Lessons"). `3_scrape.py` captures the questions, passages and answer keys for all Reading books.

```bash
python scripts/jumpinto_scraper/3_scrape.py --book 21 --test 1    # capture one test (submits an attempt on the Jumpinto account)
python scripts/jumpinto_scraper/3_scrape.py --book 21 --offline   # rebuild from output/raw_api/ (untracked: only on the machine that captured it)
python scripts/jumpinto_scraper/3_scrape.py --book 21 --track general-training --test 1   # General Training: 5-6 parts, slug ...-general-reading-test-1

# Then copy and upload:
cp scripts/jumpinto_scraper/output/scraped/*.json scripts/engnovate_scraper/output/scraped/
python scripts/upload_tests.py
```

**Jumpinto auth token** (expires 2027-07-28):
```
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJodHRwczovL3d3dy5qdW1waW50by5jb20iLCJzdWIiOiI5T2Jxc2JhSUZaSHQyNjA4MjFCRCIsImlhdCI6MTc4ODgxMzYwOCwiZXhwIjoxODIwMzQ5NjA4LCJqdGkiOiI4NDY0M2ViOS03ZGMzLTRjODgtYjAzMC0xODFiMjQ4YmNjZWIifQ.7DD76i1S8vwkOpcZS8dxeHYqZ2v0NAugxR8EM3WWph4
```
Cookie name: `assessment_access_token`, domain: `www.jumpinto.com`

**Cloudflare bypass:** Raw HTTP requests (even with JWT) get 403. Must use Playwright `headless=False`.

### Pipeline C — Jumpinto listening (`scripts/jumpinto_scraper/5_scrape_listening.py`)

```bash
export JUMPINTO_TOKEN=...   # assessment_access_token cookie value; never commit it
python scripts/jumpinto_scraper/5_scrape_listening.py --book 21            # capture + build tests 1-4
python scripts/jumpinto_scraper/5_scrape_listening.py --book 21 --offline  # rebuild from raw files only
python scripts/jumpinto_scraper/6_fetch_audio.py                           # download audio (gitignored)
python scripts/upload_tests.py --module listening            # upload (server must be running)
```

- **Capture** saves raw API responses to `output/raw_api/book{B}_test{T}_listening_*.json`. It never submits answers. The answer key comes from `get-my-answer-result-by-test-id` on the test's score page.
- **Build** writes `output/scraped_listening/<slug>.json`. It reuses `build_question_group()` from `3_scrape.py` and remaps the types to listening types. An unknown Jumpinto type stops the build until a mapping is added.
- **Answer locations** come from Jumpinto's own audioscript tags (`question_ids` on the answer sentence) and become `{{span}}[[N]]` transcript markup. Jumpinto's `explain` text is Jumpinto's own content and is not copied.
- **Content built so far:** Cambridge 16–21 Academic, tests 1–4, 24 tests in total. Every answer key scores 40/40, and every transcript marks all 40 answer locations. Map images are saved to `output/images/`, which is untracked, like the reading images.
- **Audio** comes from `oss.jumpinto.com`, which needs no login. It is never committed. Every machine that serves listening tests runs `6_fetch_audio.py` once.

### Pipeline D — Jumpinto writing (`scripts/jumpinto_scraper/7_scrape_writing.py`)

```bash
export JUMPINTO_TOKEN=...   # never commit it
python scripts/jumpinto_scraper/7_scrape_writing.py --book 21            # capture + build tests 1-4
python scripts/jumpinto_scraper/7_scrape_writing.py --book 21 --offline  # rebuild from raw files only
python scripts/upload_tests.py --module writing   # upload (server must be running); chart images are fetched per machine
```

- Academic only, Cambridge 16–21 (24 tests). Task 1 and Task 2 per test, each with `prompt` lines; Task 1 also a chart image (`output/images/`, untracked). Jumpinto's model answer (`sample`) is dropped before saving.
- Output: `output/scraped_writing/<slug>.json` (tracked); raw responses in `output/raw_api/` (untracked).

### Pipeline E — Jumpinto speaking (`scripts/jumpinto_scraper/8_scrape_speaking.py`)

```bash
export JUMPINTO_TOKEN=...   # never commit it
python scripts/jumpinto_scraper/8_scrape_speaking.py --book 21            # capture + build tests 1-4
python scripts/jumpinto_scraper/8_scrape_speaking.py --book 21 --offline  # rebuild from raw files only
python scripts/upload_tests.py --module speaking   # upload (server must be running)
python scripts/audit_test_data.py                  # check the built files and the DB
```

- Capture opens a **visible** browser (Cloudflare blocks headless) and saves `get-test-text` for Part 1, 2 and 3 of each test. It never records or submits anything.
- Only question text is kept: Part 1 and 3 topics with questions, the Part 2 cue card, and Jumpinto's time advice (stop 45 / 135 / 90 s, 1 minute to prepare Part 2). The examiner audio links (Jumpinto's computer-generated voice) are dropped; there are no model answers in the response.
- Output: `output/scraped_speaking/<slug>.json` (tracked, slug `cambridge-ielts-<book>-speaking-test-<n>`, no "academic": both tracks take the same test); raw responses in `output/raw_api/` (untracked).
- Captured: Cambridge 16–21, tests 1–4 (24 tests). The builder drops Jumpinto's bracketed coaching hints ("[Why?]") from questions.

---

## 8. Critical Architecture Decisions (Do NOT change these)

1. **No JS framework** — raw ES6+ only. Never add React, Vue, jQuery, Alpine.js, etc.
2. **Icons: Tabler Icons only** — `<i class="ti ti-name">`. NOT Lucide, NOT Font Awesome
3. **Public pages + test pages** — every public page has a real path (`/`, `/reading`, `/reading/general`, `/listening`, `/writing`, `/writing/general`, `/speaking`, `/tools`, `/tools/...`) and extends `templates/base.html` (routes in `blueprints/pages/site.py`). No hash routing, no single-page app. Every test runs on its own full-screen page on `templates/test_shell.html` (`/test/reading/<slug>`, `/test/listening/<slug>`, `/test/writing/...`, `/test/speaking/part<n>`); see `GEMINI.md`, "Student pages"
4. **Answers always stripped** — both reading and listening APIs deep-copy + strip `answer`, `acceptable_answers`, `explanation`, `answer_location` before sending to students
5. **Band score** — both reading and listening use the same IELTS raw→band table (0–40 → 0–9). See `reading_api.py` and `listening_api.py`
   - Listening answer checking lives in `blueprints/listening/scoring.py` (pure functions; tests in `tests/test_listening_scoring.py`, run `python -m pytest tests` after `pip install -r requirements-dev.txt`). Rules: answers are normalised for case, accents, spacing and edge punctuation; `|` separates variants; `(words)` are optional; `mcq_multiple` with `numbers` gives one mark per correct letter, and only the first `len(numbers)` letters count.
6. **`test_json` is a SQLAlchemy JSON column** — Python dict in backend, JSON in frontend
7. **Sidebar active state** — pass `active_page='key'` from Flask route; `sidebar.html` checks it
8. **Student API response structure** — reading test JSON is nested: `response.test.data.parts[...]`
9. **`[[N]]` markers** — used in `context_html` for all `*_completion` types; N must match question `number` field exactly
10. **TFNG and YNNG share one builder modal** — radio button in `saveGroupConfig()` resolves which type to save

---

## 9. Reading Question Types (9 total)

| Type key | Description | Key fields |
|----------|-------------|------------|
| `tfng` | True / False / Not Given | `questions[].text` (statement) |
| `ynng` | Yes / No / Not Given | `questions[].text` (statement) |
| `mcq_single` | Single or double MCQ | `questions[].options: [{letter, text}]` |
| `matching_headings` | Match Roman numerals to headings | `option_pool: [{text}]`, `allow_reuse` |
| `matching_information` | Match statements to paragraphs | `option_pool: [{letter, text}]`, `allow_reuse` |
| `sentence_completion` | Complete sentences | `context_html` with `[[N]]`, `constraint` |
| `note_completion` | Fill notes/forms | `context_html` with `[[N]]`, `constraint` |
| `summary_completion` | Complete a summary (may have word bank) | `context_html` with `[[N]]`, optional `option_pool` |
| `table_completion` | Fill a table | `context_html` with `[[N]]`, `constraint` |
| `short_answer` | Free-text answer | `questions[].text` (question) |

---

## 10. Listening Question Types (8 total)

| Type key | Description | Key fields |
|----------|-------------|------------|
| `form_completion` | Fill-in-the-blank form or table | `context_html` with `[[N]]`, `constraint` |
| `note_completion` | Fill-in-the-blank notes | `context_html` with `[[N]]`, `constraint` |
| `sentence_completion` | Complete sentences | `context_html` with `[[N]]`, `constraint` |
| `mcq_single` | Choose ONE letter | `questions[].options: [{letter, text}]` |
| `mcq_multiple` | Choose TWO/THREE letters | `limit` on group; `options: [{letter, text}]`; answer is list `["B","C"]`; optional `numbers: [21,22]` (v2, one mark per correct letter) |
| `matching_information` | Match each item to a letter (dropdown) | `option_pool: [{letter, text}]` |
| `drag_drop_matching` | Drag options onto items | `option_pool: [{letter, text}]` |
| `map_labelling` | Label a map or plan | `image_url` on group; per-question `answer` is a letter A–I chosen from a dropdown |

Any other type falls back to plain text inputs.

**Transcript markup:** `{{answer text}}[[N]]` within the `transcript` string field on each part.
The student API strips `transcript` before the test is submitted, because the markup reveals answers.
The transcript is returned only by the submit endpoint.

### Listening player: Practice and Mock modes

The student chooses a mode on a start screen before the test begins.

The player runs on `/test/listening/<slug>` (`templates/tests/listening.html` on the test shell) and is split across two files:
- `listening_audio.js`: `LTAudio`, one detached `<audio>` element per test. Re-rendering the page never interrupts playback.
- `listening_test.js`: the start screen, the UI and the logic for both modes. Drafts are kept by `TestShell` in localStorage under `sm-test:listening:<slug>:<mode>` for 7 days.

**Layout**
- Practice: two panes. The left pane holds the part title, the audio player and the audioscript; the right pane holds the questions. Each pane scrolls on its own. Below 900px wide the panes stack.
- Mock: questions use the full width, under a read-only time bar.
- The bottom bar is one row: part tabs, the answer palette, and a Submit button on the right.
- MCQ stems show the question number in bold, inline with the text (e.g. `21-22 Which TWO …`).
- Empty answer dropdowns (map labelling, matching) show the question number as their placeholder.

**Practice**
- Per-part audio with play/pause, seek, −10s/+10s, speed and volume.
- Students move freely between parts.
- When `has_transcript` is on, a collapsible audioscript built from `transcript_segments` highlights the sentence being spoken; clicking a sentence seeks the audio to it.
- The timer counts down from `time_limit`, then runs into negative overtime. It never submits on its own.

**Mock** (computer-delivered IELTS)
- Each part's audio plays once. It cannot be paused, sought or replayed.
- A read-only time bar shows the elapsed and total time of the recording that is playing. Only volume can be changed.
- When the audio ends, the test moves to the next part. If the audio fails or stalls, the stored `audio_duration` (plus 20 s) ends the part instead.
- After Part 4 there is a 2-minute review, then the test submits itself.
- Students may go back to earlier parts and change answers.
- Reloading the page restarts the current part, or the review, and adds 1 to `restart_count` on the attempt.

**Drafts**
- Drafts are saved on every answer change.
- Submit clears the draft. So does Exit, after the student confirms.
- Leaving the test any other way keeps the draft.

**Choose TWO**
- The answer is stored under the first number as a list, e.g. `answers["21"] = ["B","D"]`.
- The palette shows a bubble for every number in `numbers`.

**Review (after submit)**
- The review uses the per-number `results` returned by submit.
- Choose TWO shows one mark per number (e.g. `21 ✓ 22 ✕`), the correct letters, and a bubble per number in the bottom bar.
- In every MCQ, correct options are green and wrong picks are red.

**Admin builder**
- The builder edits only some fields. Every other field on a part, group or question (`numbers`, `transcript_segments`, `audio_duration`, `option_range`, …) is kept as loaded and merged back on save.
- Replacing or removing a part's audio drops that part's `audio_duration` and `source_audio_url`.
- Editing the transcript text in the builder does not update `transcript_segments`; re-import the test to refresh them.

### Listening schema v2 (additive; v1 tests still load)

Part-level fields:

| Field | Purpose |
|-------|---------|
| `audio_url` | Per-part MP3 served from `/static/audio/listening_uploads/` (gitignored; fetched per machine) |
| `audio_duration` | Seconds; Mock-mode section timer fallback if audio metadata fails to load |
| `source_audio_url` | Origin URL used by the audio fetch script; stripped from the student API |
| `transcript_segments` | `[{speaker, text, start, end}]`, times in seconds relative to the part audio; used for Practice-mode follow-along and click-to-seek |

`ListeningAttempt` v2 columns: `mode` (`practice` or `mock`), `restart_count` (Mock section restarts caused by a page refresh), and `results_json` (per-question results).
Columns missing from an existing SQLite DB are added at startup by `utils/db_migrate.py`.

---

## Product Decisions (agreed with the project owner)

These are settled. Build within them and do not ask about them again. If a new
request conflicts with one, point out the conflict first.

### Working style
- Work in small steps, one commit per step. Check each step in the browser and
  show the owner before moving on. Ask before each push.
- When deployment, hosting or a domain comes up, remind the owner, unprompted,
  to set `SITE_URL` and go through the "Production deployment checklist (SEO)".

### Design ("Clean Blue")
- Mockups: `scoremate-design/`. The test shell spec is
  `scoremate-design/scoremate-clean-blue/scoremate-design/TEST_SHELL.md`.
- New CSS classes use the `sm-` prefix, to avoid clashing with older `.card` and
  `.btn` rules. Keep element IDs that scripts use.
- Test panes are flat and simple: no cards, no grey right pane, and Inter
  (sans-serif) for passages. This overrides the pills and cards in `TEST_SHELL.md`.
- T/F/NG and Y/N/NG are a vertical list of small radio circles with UPPERCASE
  labels. Other radio questions use the same plain list ("A. text").
- Use ScoreMate brand colours everywhere. Jumpinto is a reference for the layout
  only; do not copy its note mode or guided mode.

### Public pages
- `/reading` and `/writing` always open Academic. Only the home page and navbar
  links follow the saved track (localStorage `sm-track`).
- Listening and Speaking have no Academic/General split: both tracks take the
  same tests.
- `/tools` is a hub of grouped cards, with room for more tools.
- Test lists are rendered on the server with `<a>` cards; JS only adds status.
- Every new public page (a blog is planned) follows the SEO checklist below.

### Test shell
- When the timer reaches zero: Reading and Listening Mock submit automatically.
  Listening Practice runs into overtime. Writing and Speaking lock the input and
  show "Time's up" with a "Get my band score" button; AI scoring never starts on
  its own.
- Exit keeps the draft and the test list shows "Resume". Listening Mock is the
  exception: it discards the draft after a clear confirmation.
- Writing and Speaking results stay inside the shell: prompt and answer on the
  left, band and feedback on the right, "Try again" and "Back to tests" below.
- Reading keeps a small "Skim mode" toggle in the bottom bar.

### Listening
- Two modes, Practice and Mock. Mock follows computer-delivered IELTS: audio
  plays once, no pause or seek, and a 2-minute review at the end.
- A refresh in Mock restarts the current part, keeps the answers and is counted
  in `restart_count`. Students may go back and change answers, but audio is
  never replayed.
- "Choose TWO" is worth 2 marks, scored per letter.
- Drafts are kept in localStorage only, with no server-side drafts.
- Left out of this version: note mode, highlights, vocabulary starring, guided
  mode, and opening a past attempt's review from the dashboard.
- Audio files are never committed.

### Writing
- One task per page: Task 1 is 20 minutes, Task 2 is 40 minutes. A combined
  60-minute test is a later idea (`TODO.md`).
- Bank: Academic from Jumpinto, Cambridge 16–21 (24 tests). General Training
  from Engnovate, Cambridge 16–20 (20 tests; Engnovate has no Cambridge 21),
  because Jumpinto has no General Training Writing (checked 2026-12-30).
  Scraper: `scripts/engnovate_scraper/2_scrape_writing.py`; raw prompt lines in
  `engnovate_scraper/output/raw_writing/`, built files in the same
  `scraped_writing/` folder as Academic. Chart images stay untracked.
- General Training Task 1 is a letter: no chart, and a `letter_type`
  (`formal`, `semi_formal`, `informal`), set by the scraper from the prompt.
  The greeting decides it: "Dear Sir or Madam" is formal, a named person is
  semi-formal; with "Dear …," or no greeting, the recipient decides (a friend
  is informal). Engnovate leaves the greeting out of Cambridge 16–18; the
  scraper adds it for 16–17 (`GREETINGS`); Cambridge 18 has none.
- Some General Task 1s ask for an email: the page then says "Your email". The
  page adds "You do NOT need to write any addresses." to letters, not emails.
  `/writing` lists Academic bank tests and `/writing/general` General ones.
- Never copy Jumpinto's model answers, examiner comments or `explain` text, or
  Engnovate's sample answers.
- Keep the "your own question" mode alongside the bank.

### Speaking
- Bank: Jumpinto question text only, Cambridge 16–21. No Jumpinto examiner audio;
  the browser reads questions aloud (`speechSynthesis`).
- One question at a time, one recording per question. Stop times per bank answer:
  Part 1 45 s, Part 2 135 s, Part 3 90 s. Part 2 has a skippable 1-minute
  preparation countdown.
- One band per part, scored from all its answers together. A test is done when
  all three parts are scored.
- The recording and the live transcript both go to the AI. If one is missing,
  score from the other.
- Recordings stay in memory and are never stored. Keep the privacy line near the
  mic, and have it say "AI", not a provider name.
- Keep the "your own question" mode, including its upload button.

### Filters by provider and question type (prepared, no filter UI yet)
- One list of question types: `utils/question_types.py`. Stored type keys are
  never renamed; `STORED` maps each module's key to one filter key (Reading
  `mcq_choose_2` and Listening `mcq_multiple` are both `mcq_multiple`). Writing
  uses its chart (Academic) or letter (General) and essay types; Speaking has none.
- One list of providers: `utils/providers.py`, a list in code: `cambridge` and
  `scoremate` (our own tests). New providers are added there, not from the admin
  panel. A provider is the book series (Cambridge IELTS), not the site a test was
  scraped from (Jumpinto, Engnovate).
- An admin making a test by hand must choose its provider (all four modules) and
  its track (`academic` / `general`, Reading and Writing only). The chosen
  provider wins; `source_book` fills it in only when it is empty or unknown, as
  for scraped tests. Scrapers set provider and track themselves. Writing and
  Speaking have no admin pages yet: their admin API accepts `provider`, and the
  builders are planned in `TODO.md`.
- Listening and Speaking need no track: the same tests serve both. The student
  track toggle only filters Reading and Writing, on the server.
- Admin test lists get filters as query parameters: provider, published/draft
  and book, plus track on Reading and Writing (Writing and Speaking once their
  list pages exist).
- General Training is done for Reading and Writing; there is no General
  Listening or Speaking. Done: the admin provider/track fields, General Writing
  letter support, General Training Reading (Cambridge 16–21, 24 tests, live)
  and General Training Writing (Engnovate, Cambridge 16–20, 20 tests, live).
  Still open: the Cambridge 18 greetings, and the admin list filters
  (`TODO.md`).
- Jumpinto General Training Reading: `/ielts/practice/general-training/...`,
  API `series_type=general-training`. A test has 5 parts (Cambridge 17 Test 1
  has 6), not 3. The Reading builder keeps every part a test has.
- Add a new type or provider to these lists before importing a test that uses
  it; `scripts/audit_test_data.py` (META) reports anything unknown.
- Every test row has `provider`, `book`, `test_number` and `question_types`,
  set on every save by `utils/test_meta.py` and refreshed at startup (a provider
  already in the list is kept). Every
  scraper writes `provider`, `book` and `test_number` into its built files
  (plus `category`, or `track` for Writing); the audit rejects files without
  them.
- Slugs and URLs stay as they are. Filters will be query parameters on the
  existing list pages (`/reading?provider=cambridge&type=tfng`); filtered
  pages get a canonical link to the unfiltered page and stay out of the sitemap.

### Dashboard
- Task 1, Task 2 and Speaking evaluations are saved as `EvaluationResult` rows,
  so the dashboard shows real data.

---

## Failed Attempts and Lessons (do not repeat)

Collected from earlier work sessions. Each entry says what went wrong, why, and
what works instead.

### Scraping Jumpinto
- **Hand-typed answer key (Cambridge 19 Reading).** The `OFFICIAL_ANSWERS` table
  in `4_build_tests.py` is wrong for most questions. **Do not run that script:**
  it overwrites the correct Cambridge 19 files. The current keys were captured
  with `3_scrape.py`. Quick check for any key: every fill-in answer must appear
  in its passage or transcript.
- **Reading answers from the page text.** Regex on the page after submit found
  only 20 of 40 answers. Longer sleeps and extra listeners did not help, because
  the response arrived after the wait ended. What works: wrap the confirm click
  in `page.expect_response()` and read `correct_answer` from the
  `submit-answer-by-task` response.
- **Building the passage after submit.** Jumpinto preloads the next part, so
  passages were rotated or repeated between parts. Take the passage before
  submit and accept only responses whose `task_part` matches.
- **`el.className.includes()` on every element** crashes on SVG icons, where
  `className` is not a string.
- **Flattening notes and tables.** Nested sections lost headings and whole answer
  boxes, and one table showed raw `{'items': ...}` text. Number every `<input>`
  in order, keep the section structure, and run `scripts/audit_test_data.py`
  after every import.
- **Trusting Jumpinto's answer-location tags.** They often mark the reply, not the
  line with the answer. The listening build also checks 1–2 lines around the tag.
- **Headless browsers and plain HTTP requests** are blocked by Cloudflare. Use a
  visible browser. Pages sometimes load without data, so retry the part.
- **Side effect:** reading capture submits a real attempt on the Jumpinto account
  for each part. Listening, Writing and Speaking capture submit nothing. Use
  `--offline` to rebuild from saved responses.

### Uploading tests
- **Calling `/publish` after an upload** unpublished tests that were already live,
  because it is a toggle. Send `is_published: true` in the save request.
- **Fixing the JSON file only** changes nothing for students. The site reads the
  database, so upload the test again. Every other database needs it too.
- **Two copies of the Reading files.** `upload_tests.py` reads
  `engnovate_scraper/output/scraped/`, but fixes were made in
  `jumpinto_scraper/output/scraped/`, so 10 Academic copies went stale. A full
  upload would have overwritten good live tests (found in a rehearsal on a
  scratch server, 2026-12-31). Copy fixed files across, rehearse with
  `--url <scratch server>`, and upload single tests with `--slug`.
- **Diagram images were dropped without an error** because the uploader read the
  wrong field of the upload reply. Check that the image loads after an upload.

### Scoring
- **Separate Reading and Listening answer checks.** Reading compared whole strings,
  so answers stored as "colour | color" could never be right. Both now use the
  Listening checker.
- **A Reading band table typed separately** gave bands up to one too high (29/40
  gave 7.5 instead of 6.5). A test now compares it with the calculator's tables.
  Fixing a table does not fix saved bands: run `scripts/recalc_reading_bands.py`.
- **Invented measurements.** The old Speaking "Accuracy" gauge and per-word
  percentages were random numbers. Never show a figure that nothing measured.
- **Scoring pronunciation from a transcript** was a guess: the AI never heard the
  student. Send the recording as well.
- **Returning AI errors as text** showed raw API errors to students and even passed
  failures off as feedback. Log the real error with a reference id and show a
  plain message.

### Student pages
- **Hash routing** ran the router two or three times per click, so every Listening
  test appeared twice. Real paths replaced it. Do not bring it back.
- **Global element styles** (`header { margin-bottom; animation }`) leaked into the
  test header and left a gap. Scope styles to a class.
- **Sending `transcript` to the student page** revealed the answers, and so did
  answer tags left in the transcript segments. Strip both before submit.
- **A builder that saves only the fields it knows** deleted `numbers`,
  `transcript_segments` and `audio_duration`. Merge edits into the loaded data.
- **"The change does not show"** was a cached script. Static links now carry
  `?v=<mtime>`, so always use `url_for('static', ...)`.
- **Blocking `/dashboard` and `/auth` in `robots.txt`** was planned and dropped: a
  search engine must be able to fetch a page to see its `noindex`.

### Local setup (Windows)
- **Python 3.14:** installing the requirements failed, with no prebuilt
  `pydantic_core` or `jiter` packages at the time. Python 3.11 works.
- **Scripts that print ✓ or emoji** crash in a cp1252 console. Set
  `PYTHONIOENCODING=utf-8`.
- **Fixed ports for test servers** are sometimes blocked by Windows. Let the system
  pick a free port.
- The app runs on port **5000** and sign-up is at **`/auth/signup`**. Older notes
  that say 5001 or `/auth/register` are wrong.
- **A new database has no admin.** Sign up as the uploader's test account and
  promote it with `scripts/manage_roles.py` before uploading.
- **Test on a copy of `scoremate.db`** with a scratch server, not on the real one.

### Known and not fixed
- Cambridge 19 Listening Test 4, Q3–4: two form rows are joined
  ("numberto collect").
- The Speaking prompt has no band descriptors and its example scores (7.0–8.0) may
  pull results toward 7. See `TODO.md`.
- Never tested: a full 30-minute Listening Mock in real time, and the fallback for
  stalled audio in a browser.

---

## Production deployment checklist (SEO)

Any agent helping with a production deployment must remind the user of these items.

1. **Set `SITE_URL` in the production `.env`** to the public address, with no
   trailing slash, e.g. `SITE_URL=https://yourdomain`. Canonical links and
   Open Graph URLs (`templates/base.html`) use it. Without it they use the
   address of each request, which can be an internal host or `http://` behind
   a proxy, and search engines may index the wrong address.
2. Keep one address per page: the public pages live on real paths
   (`blueprints/pages/site.py`); `/reading/academic`, `/writing/academic` and
   trailing slashes redirect (301) to the canonical URL (`app.py`).
3. New public pages extend `templates/base.html` and get their own title and
   meta description in `PAGES` (`blueprints/pages/site.py`). Titles are unique
   (tested in `tests/test_site_pages.py`).
4. **Every new public page goes in `/sitemap.xml`** (`SITEMAP_ENDPOINTS` in
   `site.py`), e.g. a blog: its index page, plus its published posts built from
   the database. Never list drafts, `/test/*`, `/dashboard`, `/auth`, `/admin`
   or `/api`.
5. **Security with `robots.txt` and the sitemap:** `robots.txt` is public, so it
   must not name secret paths, and it protects nothing: private pages need login
   and, if search engines should not list them, `noindex` (`NOINDEX_PREFIXES` in
   `app.py`). Do not block a page in `robots.txt` if it relies on `noindex`: the
   engine must be able to fetch it to see the header. Blog or user-submitted
   content must be escaped, with no raw HTML from users.
6. Check after deploying: `/sitemap.xml` and `/robots.txt` show the public
   address (not localhost), and every sitemap URL answers 200.

---

## 11. GitHub Repository

**Repo:** `https://github.com/shovon74/scoremate-platform`
**Branch:** `main`

### Full new machine setup
```bash
git clone https://github.com/shovon74/scoremate-platform.git scoremate-platform
cd scoremate-platform

# Python env
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Playwright (for scrapers)
pip install playwright
playwright install chromium

# Create .env
cat > .env << EOF
GEMINI_API_KEY=your_gemini_key_here
FLASK_DEBUG=1
EOF

# Start server
python app.py

# Re-populate DB with all 7 reading tests
python scripts/upload_tests.py

# Promote yourself to superadmin (first register via /auth/register, then run this)
python scripts/manage_roles.py
```

---

## 12. Recent Commits & What Changed

### 2026-12-15 to 2026-12-17 — Clean Blue test shell (phases 1–5)
- Every test moved to its own full-screen page on `templates/test_shell.html` + `static/js/test_shell.js`: Reading, Listening (Practice and Mock), Writing (one task per page), Speaking (one part per page).
- Old index sections, `reading.css`, `listening.css`, `speaking.css`, `writing.css`, `listening_renderer.js` and `listening_session.js` removed; unused CSS pruned.
- The pre-redesign Reading specs (`ScoreMate_CSS_Design_Guide.md`, `ScoreMate_Question_Types_Visual_Reference.html`, `ScoreMate_Reading_Module_Dev_Spec.pdf`) were deleted; they are in git history (commit `496ee39`).

### 2026-09-20 (latest push — commit ae40e29)
- **New**: `scripts/jumpinto_scraper/` — full pipeline for jumpinto.com scraping
- **New**: Cambridge IELTS 19 Academic tests 1–4 (160 questions, official answer keys)
- **New**: Cambridge IELTS 20 Academic test 3
- **Updated**: `reading.css` — major CSS overhaul
- **Updated**: `reading_renderer.js` — refactored rendering
- **Updated**: `reading_api.py` — minor fix
- **Updated**: engnovate_scraper `1_scrape.py`, `upload_log.json`

### 2026-08-14 (commit 07176b2)
- Refactored reading builder UI
- Reading renderer DOM highlighting improvements
- Scraper tools updated

### Earlier commits
- Full listening module (builder + renderer + API)
- Reading module (builder + renderer + API + 9 question types)
- Answer review mode for reading (mirrors listening)
- Unified sidebar + navbar components
