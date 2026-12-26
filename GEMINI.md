# ScoreMate — Agent Onboarding Guide

> **READ THIS FIRST.** This file contains everything a new agent needs to understand the codebase, make changes consistently, and avoid breaking existing work. Read the full file before touching any code.

---

## What This Project Is

**ScoreMate** — a web-based IELTS preparation platform. Students practice Writing (Task 1 + Task 2), Speaking, Reading, and Listening. AI (Google Gemini 2.5 Flash) evaluates writing and speaking. Reading and Listening each use a custom quiz engine with a dedicated admin builder and student renderer.

---

## Technology Stack

| Layer | Choice |
|-------|--------|
| Backend | Python / Flask |
| Database | SQLite via Flask-SQLAlchemy |
| Auth | Flask-Login |
| AI | Google Gemini 2.5 Flash (`google-genai`) |
| Frontend | Vanilla HTML5 / CSS3 / JS ES6+ — **no framework, no bundler** |
| Styling | Custom CSS custom properties, light/dark mode |
| Icons | Admin pages and sidebar: Tabler Icons (`ti ti-*` via CDN). Student pages: inline SVG (`skill_icon` in `templates/partials/icons.html`) |
| Deploy | `Procfile` + `requirements.txt` (Heroku-compatible) |

---

## Project Structure

```
ScoreMate/
├── app.py                          # Flask app factory: create_app()
├── config.py                       # API keys, DB path, secret key
├── .env                            # GEMINI_API_KEY, FLASK_DEBUG (gitignored)
├── scoremate.db                    # SQLite DB (auto-created on first run)
│
├── blueprints/
│   ├── admin/admin.py              # /admin/ — user management
│   ├── auth/auth.py                # /auth/login, /auth/register
│   ├── writing/task1.py            # /api/writing/task1/check
│   ├── writing/task2.py            # /api/writing/task2/check
│   ├── writing/writing_api.py      # /api/writing/tests — Writing bank list for students (with their latest bands)
│   ├── writing/writing_admin.py    # /admin/writing/* — CRUD + chart image upload
│   ├── speaking/speaking.py        # /api/speaking/evaluate|generate|tests
│   ├── speaking/speaking_admin.py  # /admin/speaking/* — CRUD for the Speaking bank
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
│   ├── writing.py                  # WritingTest (Task 1 + Task 2 of one Cambridge test)
│   └── speaking.py                 # SpeakingTest (Parts 1, 2 and 3 of one Cambridge test)
│
├── services/
│   └── gemini_service.py           # Singleton GeminiService — all Gemini API calls
│
├── utils/
│   ├── decorators.py               # @role_required decorator
│   ├── question_types.py           # The one list of question types (filter keys, names, stored-key map)
│   ├── providers.py                # The one list of providers (book series): Cambridge IELTS
│   ├── test_meta.py                # Fills provider, book, test_number, question_types on every test save
│   └── db_migrate.py               # Adds missing columns at startup
│
├── static/
│   ├── css/
│   │   ├── theme.css               # Brand tokens and shared components (sm-*), .is-<skill> colours
│   │   ├── style.css               # Older global styles still used by the public pages
│   │   ├── landing.css, tests.css, calculator.css, tools.css  # Home page, test lists, band calculator, tools hub
│   │   ├── test_shell.css          # Full-screen test pages (all four skills)
│   │   ├── auth.css                # Login / register pages
│   │   ├── dashboard.css           # Student dashboard
│   │   ├── admin.css               # Admin panel base styles
│   │   ├── navbar.css              # Top navbar styles
│   │   ├── sidebar.css             # Unified sidebar styles (admin + student)
│   │   ├── reading_builder.css     # Admin reading quiz builder UI
│   │   └── listening_builder.css   # Admin listening quiz builder UI
│   ├── js/
│   │   ├── home.js                 # Home page and navbar: saved Academic/General track (window.smTrack)
│   │   ├── test_lists.js           # Reading, Listening and Writing test lists: status, drafts, Resume
│   │   ├── calculators.js          # Band score calculator page
│   │   ├── generators.js           # Essay, report and letter generator pages
│   │   ├── test_shell.js           # window.TestShell: frame, timer, drafts, dialogs
│   │   ├── reading_renderer.js     # Reading test page
│   │   ├── listening_audio.js, listening_test.js  # Listening test page (Practice and Mock)
│   │   ├── writing.js, writing_test.js            # Writing test pages (feedback card + page)
│   │   ├── speaking_test.js        # Speaking test pages
│   │   ├── reading_builder.js      # Admin reading quiz builder — all state + UI logic
│   │   └── listening_builder.js    # Admin listening quiz builder — all state + UI logic
│   ├── audio/
│   │   └── listening_uploads/      # Part audio files from admin upload
│   └── images/
│       ├── reading_uploads/        # Question images from reading admin upload
│       └── listening/              # Diagram images for map_labelling questions
│
├── templates/
│   ├── base.html                   # Public page frame: SEO head (title, description, canonical, Open Graph), navbar
│   ├── pages/                      # landing, reading, listening, writing, speaking, tools, band_calculator, essay_generator, task1_generator
│   ├── sitemap.xml                 # Template of /sitemap.xml
│   ├── test_shell.html             # Base template for every full-screen test page
│   ├── tests/                      # reading.html, listening.html, writing.html, speaking.html
│   ├── partials/icons.html         # skill_icon() inline SVG icons
│   ├── partials/test_list.html     # Server-rendered test list (book groups, <a> cards)
│   ├── dashboard.html              # Student dashboard (writing/reading/listening history)
│   ├── navbar.html                 # Top navigation bar (shared partial)
│   ├── sidebar.html                # Unified sidebar nav (admin + student, shared partial)
│   ├── auth/login.html
│   ├── auth/register.html
│   ├── admin/
│   │   ├── users.html              # User management table
│   │   ├── reading_tests.html      # Reading test list with publish toggle
│   │   ├── reading_builder.html    # 3-tab reading quiz builder wizard
│   │   ├── listening_tests.html    # Listening test list with publish toggle
│   │   └── listening_builder.html  # Listening quiz builder wizard
│   └── errors/403.html
│
├── scripts/
│   ├── manage_roles.py             # CLI: promote users to admin/superadmin
│   ├── upload_tests.py             # Uploads built tests (reading, listening, writing, speaking) to the admin API
│   ├── audit_test_data.py          # Checks built tests and the DB for import errors (all four banks)
│   └── engnovate_scraper/          # Automated Reading test ingestion pipeline
│       ├── 0_list_tests.py         # Discovers test URLs → output/test_list.json
│       ├── 1_scrape.py             # Playwright scraper → output/scraped/<slug>.json
│       ├── dom_map.py              # DOM parsing helpers used by 1_scrape.py
│       ├── test_submit.py          # Validation / testing helper
│       └── output/
│           ├── test_list.json      # 28 Cambridge IELTS 14-20 Academic test URLs
│           ├── scraped/            # Per-test JSON files after scraping
│           ├── images/             # Downloaded passage/question images
│           ├── upload_log.json     # Record of which tests were uploaded successfully
│           └── user_rules.json     # Remembered instruction→type mapping rules
│
├── CLAUDE.md                       # Claude Code auto-loads this
├── GEMINI.md                       # This file — for Gemini/Antigravity agents
└── LLM_CONTEXT.md                  # High-level project summary for LLMs
```

---

## Development Setup

```bash
pip install -r requirements.txt

# Create .env:
GEMINI_API_KEY=your_key_here
FLASK_DEBUG=1

python app.py   # starts on http://localhost:5001
```

On first run, SQLite tables are auto-created. Admin users need to be promoted via:
```bash
python scripts/manage_roles.py
```

---

## User Roles

| Role | Access |
|------|--------|
| `student` | `/dashboard`, all `/api/*` endpoints |
| `admin` | `/admin/*` including reading builder |
| `superadmin` | Everything + role management |

---

## All API Routes

### Auth (`/auth/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET/POST | `/auth/login` | Login |
| GET/POST | `/auth/register` | Register |
| GET | `/auth/logout` | Logout |

### Student Pages
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/` | Home page |
| GET | `/reading`, `/reading/general` | Reading test list, Academic (default) and General Training |
| GET | `/listening` | Listening test list (one list for both tracks) |
| GET | `/writing`, `/writing/general` | Writing hub: Academic (test bank + checkers) and General Training |
| GET | `/speaking` | Speaking hub |
| GET | `/tools` | Tools hub |
| GET | `/tools/band-score-calculator`, `/tools/writing-task-2-essay-generator`, `/tools/writing-task-1-report-generator`, `/tools/writing-task-1-letter-generator` | Tools |
| GET | `/sitemap.xml`, `/robots.txt` | For search engines |
| GET | `/dashboard` | Student dashboard (login required) |
| GET | `/test/reading/<slug>` | Reading test page (login required) |
| GET | `/test/listening/<slug>` | Listening test page (login required) |
| GET | `/test/writing/task1/<academic\|general>`, `/test/writing/task2` | Writing test pages (your own question) |
| GET | `/test/writing/<slug>/task<1\|2>` | A Writing bank test: fixed question, Task 1 chart included |
| GET | `/test/speaking/part<1\|2\|3>` | Speaking test pages (your own question) |
| GET | `/test/speaking/<slug>/part<1\|2\|3>` | A Speaking bank test: fixed questions, one answer each |

### Writing + Speaking APIs
| Method | Route | Description |
|--------|-------|-------------|
| POST | `/api/writing/task1/check` | Evaluate Writing Task 1 |
| POST | `/api/writing/task2/check` | Evaluate Writing Task 2 |
| POST | `/api/speaking/evaluate` | Evaluate speaking. JSON, or multipart with the recorded `audio_file`(s), `audio_labels` (JSON list, one label per clip) and `test_slug` (a bank test). Audio only, max 8 clips, 20 MB each, 30 MB a request |
| POST | `/api/speaking/generate` | Generate sample answer |
| GET | `/api/writing/tests` | Published Writing bank tests (`?category=academic`), with the student's latest band per task (`mine`) |
| GET | `/api/speaking/tests` | Published Speaking bank tests, with the student's latest band per part (`mine`) |

Admin (super admin): `/admin/writing/*` and `/admin/speaking/*` — list, `save`, `PUT /<id>`, `/<id>/publish`, `DELETE /<id>`; Writing also `upload-image`. Used by `scripts/upload_tests.py`.

### Reading APIs (`/api/reading/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/api/reading/tests` | List published tests (query: `?category=academic\|general`) |
| GET | `/api/reading/tests/<slug>` | Get test JSON (answers stripped for students) |
| POST | `/api/reading/tests/<slug>/submit` | Submit answers → score, band, per-Q results |
| GET | `/api/reading/attempts` | Current user's attempt history |

### Admin Reading (`/admin/reading/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/admin/reading/` | Reading test list (JSON) |
| GET | `/admin/reading/list` | Reading test list (HTML page) |
| GET | `/admin/reading/create` | New test builder UI |
| POST | `/admin/reading/save` | Create test (JSON body) |
| GET | `/admin/reading/<test_id>/edit` | Edit test builder UI |
| PUT | `/admin/reading/<test_id>` | Update test |
| POST | `/admin/reading/<test_id>/publish` | Toggle publish status |
| DELETE | `/admin/reading/<test_id>` | Delete test |
| POST | `/admin/reading/upload-image` | Upload question image → returns `{"url": "..."}` |

### Listening APIs (`/api/listening/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/api/listening/tests` | List published tests (query: `?category=academic\|general`, `?page`, `?per_page`) |
| GET | `/api/listening/tests/<slug>` | Get test JSON — answers/explanations stripped |
| POST | `/api/listening/tests/<slug>/submit` | Submit answers → score, band, results, optional transcripts |
| GET | `/api/listening/attempts` | Current user's attempt history |

### Admin Listening (`/admin/listening/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/admin/listening/` | Listening test list (JSON) |
| GET | `/admin/listening/list` | Listening test list (HTML page) |
| GET | `/admin/listening/create` | New test builder UI |
| POST | `/admin/listening/save` | Create test (JSON body) |
| GET | `/admin/listening/<test_id>/edit` | Edit test builder UI |
| PUT | `/admin/listening/<test_id>` | Update test |
| POST | `/admin/listening/<test_id>/publish` | Toggle publish status |
| DELETE | `/admin/listening/<test_id>` | Delete test |
| POST | `/admin/listening/upload-audio` | Upload part audio file (.mp3/.wav/.ogg/.m4a) |
| POST | `/admin/listening/upload-image` | Upload diagram image for map_labelling questions |

---

## Database Models

### `models/user.py`
- **`User`**: `id`, `email`, `username`, `password_hash`, `role` (student/admin/superadmin), `created_at`
- **`EvaluationResult`**: stores writing/speaking eval results per user: `module` (`task1_academic`, `task1_general`, `task2`, `speaking_part1`–`3`), `band_score`, and `test_slug` (set when the result is a task or part of a bank test, else null). Written by `utils/results.py` (`record_result`); only a published bank test's slug is kept

### `models/writing.py`
- **`WritingTest`**: `id` (UUID), `title`, `slug` (unique), `category` (academic|general), `source_book`, `book`, `test_number`, `test_json` (`{"tasks": [Task 1, Task 2]}`: `prompt` lines, `minutes`, `min_words`, `image_url` for Task 1, `chart_type` / `essay_type`), `is_published`

### `models/speaking.py`
- **`SpeakingTest`**: `id` (UUID), `title`, `slug` (unique), `source_book`, `book`, `test_number`, `test_json` (`{"parts": [...]}`: Part 1 and 3 hold `topics` with `questions`, Part 2 holds a `cue_card` with `intro`, `points`, `closing`; each part has `stop` (recording limit, seconds), `prep`, `encourage`, `aim`), `is_published`. No category: the same test serves Academic and General Training

### Filter columns (all four test models)
Every test row has `provider` (key from `utils/providers.py`, worked out from `source_book`), `book`, `test_number` (kept when the upload gives them, otherwise read from the slug) and `question_types` (sorted filter keys from `utils/question_types.py`, worked out from `test_json`; Speaking: `[]`). `utils/test_meta.py` sets them in SQLAlchemy `before_insert` / `before_update` events, so every save path (admin API, builders, uploads) keeps them right, and `refresh_all()` at startup fills in older rows and applies changes to the lists. Stored type keys are never renamed: the lists map them (Reading `mcq_choose_2` and Listening `mcq_multiple` both filter as `mcq_multiple`; Listening `matching_information` is `matching`). Every built test file carries `provider`, `book` and `test_number` too, and `scripts/audit_test_data.py` (META) checks files and DB. No filter UI yet.

### `models/reading.py`
- **`ReadingTest`**: `id` (UUID), `title`, `slug` (unique), `category` (academic|general), `source_book`, `total_questions` (default 40), `time_limit` (minutes, default 60), `test_json` (JSON), `is_published` (bool), plus the filter columns above
- **`ReadingAttempt`**: `id` (UUID), `user_id` (FK→users), `test_id` (FK→reading_test), `answers_json` ({q_number: answer}), `score` (int), `band_score` (float), `time_taken` (seconds), `completed_at`

### `models/listening.py`
- **`ListeningTest`**: `id` (UUID), `title`, `slug` (unique), `category` (academic|general), `source_book`, `total_questions` (default 40), `time_limit` (minutes, default 30), `has_transcript` (bool — enables "Locate Answer" feature), `test_json` (JSON), `is_published` (bool), `created_at`, plus the filter columns above
- **`ListeningAttempt`**: `id` (UUID), `user_id` (FK→users), `test_id` (FK→listening_test), `answers_json` ({q_number: answer}), `score` (int), `band_score` (float), `time_taken` (seconds), `completed_at`

---

## Frontend Architecture

### Student pages: the index page and the test pages

**Public pages have real paths** (`blueprints/pages/site.py`, blueprint `site_pages`), each a template in `templates/pages/` that extends `templates/base.html`. `base.html` writes the SEO head from `meta` (title and description come from the `PAGES` dict in `site.py`) plus the canonical URL and Open Graph tags. There is no single-page app and no hash routing. The home page `/` is `pages/landing.html`.

- **Track:** `/reading` and `/writing` always open Academic; `/reading/general` and `/writing/general` open General Training. `/reading/academic` and `/writing/academic` redirect (301) to the bare path; any other track is 404. Listening has no track: both tracks take the same test.
- **Saved track:** `sm-track` in localStorage (`window.smTrack`, `home.js`). Only the home page and the navbar links that carry `data-href-general` follow it (`window.smApplyTrackLinks`, navbar script).
- **Old links:** `/#reading_hub`, `/#academic-hub`, `/#reading-test/<slug>` and the other old hash links are redirected to the new paths by an inline script in `pages/landing.html`.
- **Trailing slashes:** `/reading/` redirects (301) to `/reading` (`_drop_trailing_slash` in `app.py`).
- **Test lists** (`/reading`, `/listening`, `/writing`): the server renders every published test as an `<a href>` card grouped by book (`utils/test_lists.py`, `templates/partials/test_list.html`), so search engines and no-JavaScript browsers see them. `test_lists.js` then fetches `/api/<skill>/tests` and redraws the same markup with the student's status (Completed, In progress, Resume). Keep the two renderers in step.
- **Static files** get `?v=<file mtime>` from a `url_defaults` hook in `app.py`, so a changed file is never served stale.

### Search engines

- `/sitemap.xml` lists the public pages (`SITEMAP_ENDPOINTS` in `site.py`); `/robots.txt` blocks `/admin` and `/api/`.
- `X-Robots-Tag: noindex` is sent for `/test/*`, `/dashboard`, `/auth/`, `/admin` and `/api/` (`_noindex` in `app.py`). `/dashboard` and `/auth` are not blocked in robots.txt: a search engine only sees noindex on a page it may fetch.
- **Adding a public page** (a blog, say): extend `base.html`, add its title and description to `PAGES`, and add it to `SITEMAP_ENDPOINTS` (a page with many URLs, like blog posts, gets a function that builds its URLs from the database, published items only). A page that holds private, per-user or paid content does NOT go in the sitemap and gets noindex (add its prefix to `NOINDEX_PREFIXES` in `app.py`); a private area is also blocked in `robots.txt`, but robots.txt is public, so it lists no secret path and is never the only protection: private pages need login. Test it in `tests/test_site_pages.py`.
- `SITE_URL` in `.env` sets the public address used by canonical links, the sitemap and robots.txt.
- The Tools hub (`/tools`) is a page of grouped cards: a new tool is a new `/tools/<name>` page plus a card.

### Writing and Speaking test banks

Both banks are scraped from Jumpinto (text only), uploaded with `scripts/upload_tests.py --module writing|speaking`, and listed on `/writing` (Academic) and `/speaking` with the same server-rendered, `<a>`-card lists as Reading and Listening (`utils/test_lists.py`, `test_lists.js`). The "your own question" pages stay alongside them. Jumpinto's own model answers, examiner comments and examiner audio are never copied. A scored task or part is saved with the test's slug, so the list shows status per test and the dashboard links back (`app.py`, `_bank_entry`).

- **Writing bank** (`WritingTest`): Cambridge 16–21 Academic, tests 1–4. Task 1 and Task 2 are separate pages (`/test/writing/<slug>/task<n>`); the Task 1 chart image is fetched by each machine (untracked). A test is done when both tasks are scored.
- **Speaking bank** (`SpeakingTest`): one page per part (`/test/speaking/<slug>/part<n>`), one answer per question with "Next question". The recording limit is the part's own stop time (45 s, 2 min 15 s, 1 min 30 s). Part 2 shows the cue card and a skippable 1-minute preparation countdown. Each question is read aloud with the browser's voice (no Jumpinto audio). A part is scored once from all its answers (topic = the questions, transcript = each answer under its question). A test is done when all three parts are scored. Captured: Cambridge 16–21, tests 1–4 (24 tests); built files in `output/scraped_speaking/`, upload with `--module speaking`.
- **Audio** (bank and your own question): the mic button records audio (`MediaRecorder`, one recorder per answer, paused and resumed) on the same microphone as the live transcript. Both go to the AI, which judges pronunciation and fluency from the voice. Audio is kept in browser memory only (never in the draft, never stored by ScoreMate); the page says so. No audio recording: scored from the transcript. No live transcription (Firefox, Safari): scored from the audio. Server limits and labelling: `blueprints/speaking/speaking.py` (`_read_clips`) and `GeminiService.evaluate_ielts_speaking`.
- **Tests:** `tests/test_writing_bank.py`, `tests/test_speaking_bank.py`, `tests/test_site_pages.py` (lists as links). `scripts/audit_test_data.py` checks the built files and the DB for all banks.

**Every test runs on its own full-screen page** built on `templates/test_shell.html` (no site navbar):

| Route | Template | Script | Login |
|-------|----------|--------|-------|
| `/test/reading/<slug>` | `tests/reading.html` | `reading_renderer.js` | required |
| `/test/listening/<slug>` | `tests/listening.html` | `listening_audio.js`, `listening_test.js` | required |
| `/test/writing/task1/<academic\|general>`, `/test/writing/task2`, `/test/writing/<slug>/task<1\|2>` | `tests/writing.html` | `writing.js`, `writing_test.js` | guests allowed |
| `/test/speaking/part<1\|2\|3>`, `/test/speaking/<slug>/part<1\|2\|3>` | `tests/speaking.html` | `speaking_test.js` | guests allowed |

Routes live in `blueprints/pages/tests.py` (`WRITING_TASKS`, `SPEAKING_PARTS` hold the per-task settings).

- **Shell** (`static/js/test_shell.js`, `window.TestShell`): top bar (Exit, skill and test name, part tabs, timer, primary button), two resizable panes, bottom bar, dialogs, timer and drafts. Drafts live in localStorage as `sm-test:<skill>:<id>[:<mode>]`, expire after 7 days and are swept on page load.
- **Timer at 0:00**: Reading submits itself. Listening Mock submits itself; Practice runs into overtime. Writing and Speaking lock the answer and offer "Get my band score": AI scoring never starts on its own.
- **Results** stay in the same frame: the timer box shows the band, and the primary button becomes "Back to tests".
- **Styles**: `theme.css` (brand tokens; `.is-<skill>` sets the skill colour) and `test_shell.css` (shell, question components, then per-skill blocks: `lt-*` Listening, `wt-*` Writing, `sp-*` Speaking). The look is flat panes, Inter for passage text, and True/False/Not Given as an uppercase radio list. Use the brand colours only.

### CSS Variable System & Brand Colors

The website uses a unified and consistent brand color palette across the landing page and the student dashboard. These variables are declared under `:root` in the stylesheets:

**Primary Accent & Buttons**:
*   `--primary: #2563eb` (Primary Brand Blue)
*   `--primary-hover: #1d4ed8` (Brand Blue Hover State)
*   `--secondary: #7c3aed` (Accent Purple)

**Backgrounds & Fills**:
*   `--bg-card: #ffffff` (Card & Dropdown Backgrounds)
*   `--bg-card-rgb: 255, 255, 255` (RGB version for alpha values)
*   `--bg-main: #f8fafc` (Landing Page Body Background)
*   `#f5f6fb` (Student Dashboard Body Background - warmer blue-gray tint)
*   `--surface: #f1f5f9` (Light gray fills for section containers/panels)

**Borders**:
*   `--border: #e2e8f0` (Standard container and divider borders)

**Typography**:
*   `--text-primary: #1e293b` (Primary body text / headings)
*   `--text-secondary: #64748b` (Secondary / sub-text)
*   `--text-muted: #94a3b8` (Muted captions or placeholders)

**Admin Layout Colors (`admin.css`)**:
*   `--admin-sidebar-bg`, `--admin-header-bg`
*   `--admin-accent: #6366f1`

**Test pages**: `theme.css` tokens plus `test_shell.css` (see "Student pages" above).

### Modal Pattern
All modals: `.modal-overlay` (fixed full-screen backdrop) + `.modal-content` child.
Open = remove `.hidden` class. Close = add `.hidden` class.

### Dropdown Pattern (builder type-picker)
```html
<div class="dropdown-wrapper">   <!-- position:relative -->
  <button id="addGroupBtn">+ Add Question Group ▾</button>
  <div id="addGroupMenu" class="dropdown-menu hidden"> <!-- absolute, z-index:200 -->
    <button onclick="openGroupModal('type')">Type Name</button>
  </div>
</div>
```
Outside-click closes dropdown via `document.addEventListener('click', ...)` in `bindEvents()`.

---

## Reading Module (Core Feature — Most Complex)

### How It Works End-to-End

```
Admin creates test in builder
  → builder.js assembles test_json
  → POST /admin/reading/save → stored in ReadingTest.test_json

Student opens reading hub
  → GET /api/reading/tests → list of published tests
  → click test → /test/reading/<slug> (answers stripped server-side)
  → reading_renderer.js renders passage + questions in the test shell

Student submits answers
  → POST /api/reading/tests/<slug>/submit → {score, band_score, results}
  → ReadingAttempt saved to DB

Student dashboard
  → app.py dashboard route queries ReadingAttempt for current user
  → passes reading_data to dashboard.html
```

### `test_json` Schema (Full)

```json
{
  "parts": [
    {
      "part_number": 1,
      "passage": {
        "title": "Passage Title",
        "sections": [
          {
            "heading": "Optional section heading (letter A, B, C…)",
            "paragraphs": ["Para text...", "Para text..."]
          }
        ]
      },
      "question_groups": [
        {
          "group_id": "g1",
          "type": "matching_headings",
          "instructions": "Choose the correct heading for paragraphs i–v",
          "option_pool": [{"text": "Heading text"}],
          "allow_reuse": false,
          "constraint": "",
          "context_html": "",
          "questions": [
            {
              "number": 1,
              "text": "i",
              "answer": "C",
              "options": null,
              "image_url": null,
              "explanation": "optional"
            }
          ]
        }
      ]
    }
  ]
}
```

### All Supported Question Types

| Type | Group-level fields | Per-question fields |
|------|--------------------|---------------------|
| `matching_headings` | `option_pool: [{text}]`, `allow_reuse` | `number`, `text` (Roman numeral), `answer` (pool index A/B/C…) |
| `matching_information` | `option_pool: [{letter, text}]`, `allow_reuse` | `number`, `text` (question stem), `answer` (letter) |
| `tfng` | `instructions` | `number`, `text` (statement), `answer` (TRUE/FALSE/NOT GIVEN) |
| `ynng` | `instructions` | `number`, `text` (statement), `answer` (YES/NO/NOT GIVEN) |
| `mcq_single` | `instructions` | `number`, `text`, `options: [{letter, text}]` (A–H, dynamic), `answer` (letter) |
| `sentence_completion` | `instructions`, `constraint`, `context_html` (HTML with `[[N]]` blanks) | `number`, `answer` |
| `note_completion` | same as sentence_completion | same |
| `summary_completion` | same as sentence_completion | same |
| `table_completion` | same as sentence_completion | same |
| `short_answer` | `instructions`, `constraint` | `number`, `text` (question), `answer` |

All question types may additionally have: `image_url` (string URL) and `explanation` (string).

### `[[N]]` Blank Marker System (Completion Types)
- Admin pastes HTML into `context_html` field with `[[1]]`, `[[2]]` markers
- Renderer replaces `[[N]]` with `<input data-q="N" class="text-answer">` inline
- N values must match the `number` field of the corresponding questions in the group
- Sequential integers starting from whatever the first question number is

---

## Admin Quiz Builder

**File**: `templates/admin/reading_builder.html` + `static/js/reading_builder.js`

### 3-Tab Wizard
1. **Basic** — title, slug, category (academic/general), source book, total questions, time limit
2. **Passages** — add/edit passage parts with sections and paragraphs
3. **Questions** — add question groups and questions

### Builder State Object `B`

```javascript
const B = {
  testId: null,            // null = create mode, string UUID = edit mode
  mode: 'create',          // 'create' | 'edit'
  basicData: {},           // {title, slug, category, source_book, total_questions, time_limit}
  passages: [],            // [{id, part_number, title, sections:[{id,heading,paragraphs:[]}]}]
  groups: [],              // see group shape below
  _openingMHType: null,    // stash: 'matching_headings' | 'matching_information'
}

// Group shape:
{
  id: 'g1',                // string, auto-assigned
  type: 'matching_headings' | 'matching_information' | 'tfng' | 'ynng' |
        'mcq_single' | 'sentence_completion' | 'note_completion' |
        'summary_completion' | 'table_completion' | 'short_answer',
  instructions: '',
  constraint: '',          // used by: sentence_completion, note_completion,
                           //           summary_completion, table_completion, short_answer
  context_html: '',        // used by: *_completion types (contains [[N]] markers)
  option_pool: [],         // MH: [{text}]  MI: [{letter, text}]
  allow_reuse: false,
  questions: []            // [{id, number, text, answer, options, image_url, explanation}]
}
```

### Key Builder Functions

| Function | What it does |
|----------|-------------|
| `toggleAddGroupMenu(event)` | Shows/hides the type-picker dropdown |
| `openGroupModal(type, groupId)` | Opens group config modal; routes MH/MI to `_openMHModal`; shows variant radio for tfng/ynng |
| `saveGroupConfig()` | Saves non-MH/MI groups; resolves tfng/ynng from radio button selection |
| `saveMHGroup()` | Saves matching_headings / matching_information groups with option pool |
| `openEditGroupModal(groupId)` | Routes back to correct modal: MH/MI → `_openMHModal`, others → `openGroupModal` |
| `_configureQuestionModal(group, q)` | Sets up question modal fields based on group type; pre-fills for edit |
| `saveQuestion()` | Type-aware save; mcq_single reads dynamic option rows |
| `buildTestJson()` | Assembles final `test_json` blob from all state |
| `loadFromTestData(test)` | Populates state from existing test for edit mode |
| `uploadQuestionImage(file)` | POSTs to `/admin/reading/upload-image`, updates hidden URL field |
| `_appendMcqOptionRow(value)` | Adds a dynamic MCQ option row (A→H, max 8) |
| `_reindexMcqOptions()` | Re-labels letter column after row removal |
| `_syncMcqAnswerDropdown()` | Keeps answer dropdown in sync with dynamic option list |
| `_appendHeadingRow(value, idx, letterMode)` | MH = Roman numerals; MI = letters (A, B, C…) |
| `_reindexHeadingRows()` | Re-labels rows after removal using `data-letterMode` attribute |
| `renderGroupCard(group)` | Type-aware card with badge, pool chips, constraint tag, context preview |

### TFNG / YNNG Unified Modal
- Builder shows a single "True/False / Yes/No + Not Given" option in type picker
- `groupConfigModal` has a variant radio selector: `tfng` or `ynng`
- `saveGroupConfig()` reads the selected radio to set the actual group type
- Edit mode: `openEditGroupModal` routes `ynng` groups through `openGroupModal('ynng', groupId)` which pre-selects the radio

### Dynamic MCQ Options
- Default: 4 rows (A–D). Min 2, max 8 (A–H)
- Each row: letter label + text input + remove button
- `_syncMcqAnswerDropdown()` rebuilds answer `<select>` after every add/remove
- Edit mode: pre-fills from `q.options` array

---

## Student Reading Renderer

**File**: `static/js/reading_renderer.js` (loaded by `templates/tests/reading.html`)

- Handles all supported question types (no changes needed when adding new types IF schema matches)
- Top-level function: `renderQuestionGroup(group, partIdx, groupIdx)`
- Completion types: scans `context_html` and replaces `[[N]]` with `<input data-q="N">`
- Images: renders `<img class="rq-question-image">` after question text when `q.image_url` exists

---

## Test Page Design

The four test pages share one look, set in `static/css/test_shell.css`:
- Flat panes: passage or prompt on the left, answers on the right; no cards or pills around questions.
- Passage text in Inter. True/False/Not Given and Yes/No/Not Given are an uppercase radio list.
- Brand colours from `theme.css`; each skill's colour comes from `.is-<skill>` on the shell root.
- Add new test UI as a per-skill block in `test_shell.css` and reuse the existing question classes.

---

## Student Dashboard — Reading & Listening History

`app.py` dashboard route queries last 10 attempts for each module and passes both to the template:

```python
reading_data = [{
    'test_title': ..., 'test_slug': ..., 'score': ...,
    'total': ..., 'band_score': ..., 'time_taken': ..., 'completed_at': ...,
}]

listening_data = [{
    'test_title': ..., 'test_slug': ..., 'score': ...,
    'total': ..., 'band_score': ..., 'time_str': 'M:SS',  # pre-formatted
    'completed_at': ...,
}]
```

`templates/dashboard.html` renders both as tables: test name | score chip | band chip | date | Retake link.
- Reading retake: `/test/reading/<slug>`
- Listening retake: `/test/listening/<slug>`

---

## Current Feature Status (as of 2026-08-13)

| Feature | Status |
|---------|--------|
| Writing Task 1 + Task 2 (Gemini eval) | ✅ Complete |
| Speaking eval + sample generation | ✅ Complete |
| Auth (login/register/roles) | ✅ Complete |
| Unified sidebar + navbar components | ✅ Complete |
| Student + Admin dashboards | ✅ Complete |
| Reading test player (all 9 types) | ✅ Complete |
| Reading hub (browse + filter) | ✅ Complete |
| Admin reading builder — all question types | ✅ Complete |
| Admin reading builder — Image upload per question | ✅ Complete |
| Reading — Answer Review mode | ✅ Complete |
| Student dashboard reading history | ✅ Complete |
| **Listening module — full stack** | ✅ Complete |
| Listening test player (all 5 question types) | ✅ Complete |
| Listening hub (browse + filter) | ✅ Complete |
| Admin listening builder — all question types | ✅ Complete |
| Admin listening builder — Audio upload per part | ✅ Complete |
| Admin listening builder — Diagram image upload (map_labelling) | ✅ Complete |
| Listening transcript / "Locate Answer" feature | ✅ Complete |
| Student dashboard listening history | ✅ Complete |
| **Engnovate scraper pipeline** | ✅ Active |
| Scraper — test list discovery (28 tests Cambridge 14–20) | ✅ Complete |
| Scraper — Cambridge IELTS 20 Academic (Tests 1,2,3) | ✅ Scraped & uploaded |
| **Jumpinto scraper pipeline** | ✅ Complete |
| Scraper — Cambridge IELTS 19 Academic (Tests 1,2,3,4) | ✅ Built & uploaded (official answer keys) |
| Total reading tests in DB | 7 tests (IELTS 19 × 4 + IELTS 20 × 3) |

---

## Known Gotchas — Read Before Making Changes

1. **`scoremate.db` not in git** — run `python app.py` once before any features work (tables auto-created). On a new machine re-populate with `python scripts/upload_tests.py` — all 7 scraped test JSONs are in `scripts/engnovate_scraper/output/scraped/` in the repo.
2. **Reading image uploads** → `static/images/reading_uploads/` | **Listening diagram uploads** → `static/images/listening/` | **Audio uploads** → `static/audio/listening_uploads/` — all created automatically on first upload
3. **`test_json` is a JSON column** in SQLite — Flask-SQLAlchemy handles serialization; treat it as a Python dict in backend code
4. **Band score mapping** lives in both `reading_api.py` and `listening_api.py` — same IELTS raw→band table (0–40 → 0–9)
5. **`allow_reuse` on matching groups** — when `false`, renderer greys out already-selected options in the pool
6. **TFNG vs YNNG** — stored as separate types in DB; share one builder modal entry; `saveGroupConfig()` resolves via radio
7. **MCQ `options` array always per-question** (not group level) — each question has its own `[{letter, text}]` list
8. **`[[N]]` markers** in `context_html` must be sequential integers matching the question `number` fields in that group
9. **`B._openingMHType` stash** — used to track whether the MH/MI modal was opened for headings (Roman numerals) or information (letters); checked by `addHeadingRowBtn` click handler
10. **`completionTypes` array** (`['sentence_completion','note_completion','summary_completion','table_completion']`) is used as a single source of truth in 3 places in `reading_builder.js` — if adding new completion types, update all 3
11. **Admin blueprint prefix** — reading admin at `/admin/reading/*`, listening admin at `/admin/listening/*`
12. **No framework** — all DOM manipulation is raw JS (`document.getElementById`, `createElement`, etc.). Do not introduce React, Vue, jQuery, or any dependency
13. **Icons** — admin pages and the sidebar use Tabler Icons (`<i class="ti ti-icon-name"></i>`). Student pages use the inline SVG `skill_icon()` macro from `templates/partials/icons.html`.
14. **Sidebar is a shared partial** — `templates/sidebar.html` is `{% include %}`-ed into both admin and student pages. Active state is driven by `active_page` template variable passed from the route.
15. **Listening `has_transcript`** — when `True`, the submit API returns `transcripts: {part_number: "text with {{answer}}[[N]] markup"}`. The `{{...}}[[N]]` syntax highlights answer locations: text between `{{` and `}}` is the highlighted span, `[[N]]` is the question number.
16. **Engnovate scraper** (`scripts/engnovate_scraper/`) uses Playwright (headless=False) to avoid bot detection. Remembered question-type mappings are stored in `output/user_rules.json` across sessions.
17. **Jumpinto scraper** (`scripts/jumpinto_scraper/`) — jumpinto.com ALSO requires headless=False (Cloudflare). All API responses for Cambridge IELTS 19 are pre-captured in `output/api_responses/`. Run `4_build_tests.py` to rebuild JSONs; official answer keys are hardcoded in `OFFICIAL_ANSWERS` dict.
18. **Student reading API response** is nested: `response.test.data.parts[...]` — the parts array is under `test.data`, NOT directly under `test`.
19. **`upload_tests.py` credentials** — hardcoded `http://127.0.0.1:5000` and `test_admin@example.com` / `password123`. Edit the constants at the top of the file if needed.
20. **macOS port conflict** — AirPlay Receiver uses port 5000 by default. If Flask fails to start: System Settings → General → AirDrop & Handoff → disable AirPlay Receiver, OR run `flask run --port=5001`.

---

## How to Run a Sanity Check

```bash
# Boot check
python -c "from app import create_app; create_app(); print('OK')"

# Full server
python app.py
# → http://localhost:5001
# → /admin/reading/create      — reading builder
# → /admin/reading/list        — reading test list
# → /admin/listening/create    — listening builder
# → /admin/listening/list      — listening test list
# → /api/reading/tests         — reading API
# → /api/listening/tests       — listening API
```

## Listening Module

### How It Works End-to-End

```
Admin creates listening test in builder
  → listening_builder.js assembles test_json (4 fixed parts)
  → POST /admin/listening/save → stored in ListeningTest.test_json

Student opens listening hub
  → GET /api/listening/tests → list of published tests
  → click test → /test/listening/<slug> (answers stripped server-side)
  → listening_test.js renders the start screen, audio player and questions

Student submits answers
  → POST /api/listening/tests/<slug>/submit → {score, band_score, results, transcripts}
  → ListeningAttempt saved to DB

Student dashboard
  → app.py dashboard route queries ListeningAttempt for current user
  → passes listening_data to dashboard.html
```

### Listening `test_json` Schema

```json
{
  "parts": [
    {
      "part_number": 1,
      "audio_url": "/static/audio/listening_uploads/part1.mp3",
      "transcript": "Full transcript text with {{answer text}}[[1]] markup...",
      "question_groups": [
        {
          "group_id": "g1",
          "type": "form_completion",
          "instructions": "Complete the form below.",
          "constraint": "ONE WORD AND/OR A NUMBER",
          "context_html": "Name: [[1]] Age: [[2]]",
          "questions": [
            { "number": 1, "answer": "Smith", "acceptable_answers": [], "explanation": "", "answer_location": "" }
          ]
        }
      ]
    }
  ]
}
```

### Listening Question Types

| Type | Description | Key fields |
|------|-------------|------------|
| `form_completion` | Fill-in-the-blank form | `context_html` with `[[N]]` markers |
| `note_completion` | Fill-in-the-blank notes | `context_html` with `[[N]]` markers |
| `sentence_completion` | Complete sentences | `context_html` with `[[N]]` markers |
| `mcq_multiple` | Multiple-choice, multi-select | `options: [{letter, text}]`; `answer` is a list e.g. `["B","C"]` |
| `map_labelling` | Label a diagram/map | `diagram_url` (image); per-question `answer` is the label text |

All question types may have: `acceptable_answers` (list of alternate correct strings), `explanation` (string), `answer_location` (string — fallback if no transcript markup).

### Transcript `{{...}}[[N]]` Markup
- Admin wraps the answer span in `{{` `}}` and appends `[[N]]` with the question number
- Example: `"The name is {{Smith}}[[1]] and she is {{25}}[[2]] years old."`
- `listening_api.py` parses this at submit time to extract `answer_location` text per question
- The test page strips markup for display; highlights span after submission if `has_transcript=True`

### Answer Checking Logic (`listening_api.py`)
- `mcq_multiple`: compares sorted sets of uppercase letter selections
- All other types: case-insensitive string comparison; also checks `acceptable_answers` list
