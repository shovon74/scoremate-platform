# TODO

- [ ] Rotate/revoke leaked JWT in `LLM_CONTEXT.md` (section 7) — live jumpinto.com `assessment_access_token`, expires 2027-07-28, committed in plaintext in this public repo.
- [ ] Set a real `GEMINI_API_KEY` in `.env` — currently a placeholder, writing/speaking eval endpoints will fail.
- [ ] Full 60-min Writing test: Task 1 and Task 2 in one session with one 60-minute timer, as in the real exam (T-Writing mockup: Task 1 / Task 2 tabs, "Task 1 done · N words" status). For now each task is its own page (20 and 40 min).
- [ ] Redesign the whole Speaking module (decided 2026-12-15). Known problems to solve:
  - Mic recordings send only the browser's speech-to-text transcript, never the audio, so the AI cannot hear pronunciation; the browser also "corrects" mispronounced words. Record real audio (MediaRecorder) and send it.
  - The prompt (`services/gemini_service.py`, `evaluate_ielts_speaking`) gives no band descriptors, and its example JSON contains sample scores (7.0/7.5/8.0) that can bias results toward 7.
  - `overall_band` is the AI's own number, not derived from the four criteria scores.
  - No exam flow: no question sets, no Part 2 one-minute preparation timer, no multi-question Part 1/Part 3 sessions.
  - Test shell (T-Speaking mockup): add the Prepare → Speak → Feedback steps in the bottom bar. Until then the bottom bar shows part status only.
  - The fake "Accuracy" gauge and random per-word confidence scores were removed in the Clean Blue redesign (step 5); any replacement must use real measurements.
- [ ] Inline essay annotation in Writing results: highlight sentences of the submitted text with colour-coded notes (red grammar, amber word choice, green strong phrases), so feedback is actionable.
- [ ] Personalised study plan from the target band captured at signup (e.g. "targeting 7.0: a 6-week plan, Week 1 Writing Task 2 x 3, Speaking Part 1 x 2").
- [ ] Check the "Tips" nav link: build the Tips page or hide the link until it exists.
- [ ] Check that the Writing and Speaking results show the four criterion scores, 2-3 improvement suggestions and a comparison with the target band (from the old Notion ToDo, P2). Add what is missing.

- [ ] Fix 3 Listening answer marks (Locate Answer / audioscript highlight after submit; scoring is not affected),
  found by `scripts/audit_test_data.py` on 2026-12-30:
  - Cambridge 20 Test 4 Q1: marks "It's actually on George Street." (a distractor); the answer is in the line
    before, "stay at the Kings Hotel".
  - Cambridge 18 Test 1 Q2: marks the reply "Isn't it the 25th ..."; the answer is in "It's the 24th of April".
  - Cambridge 21 Test 4 Q10: marks the reply; "cinema" is in the line before.

  Fix with an override table in `5_scrape_listening.py` (a JSON edit alone is undone by `--offline`), rebuild
  those tests with `--offline` and upload them again. Also let the audit accept 3 checked false alarms
  (C21 T2 Q6 "the 6th", C18 T4 Q9 "One fifteen", C19 T4 Q1 "K A E D E N") so new problems stand out.

## Admin: provider and track (Part A, agreed 2026-12-28)

Comes before scraping the General Training Reading and Writing tests. One commit per step.

- [x] Step 1: add `scoremate` to `utils/providers.py`; a provider in that list is kept on save
  (an admin chose it), and `source_book` fills it in only when it is empty or unknown (`utils/test_meta.py`).
- [x] Step 2: Reading and Listening builders: a required Provider dropdown (from `utils/providers.py`).
  Reading also gets a required Track (`academic` / `general`); the current category field becomes it.
- [x] Step 3: Writing and Speaking admin API (`/admin/writing/*`, `/admin/speaking/*`) accepts `provider` and
  refuses an unknown one; Writing already checks the track. There are no Writing or Speaking admin pages yet,
  so there is no dropdown (see the builders below).
- [ ] Step 4 (deferred 2026-12-30, do later): filters on the Reading and Listening admin test lists, as query parameters
  (`/admin/reading?status=draft&provider=cambridge&book=21`): provider, published/draft and book; track on Reading.
- [ ] Writing and Speaking admin pages (separate work, several steps): a list page with the same filters (Writing
  also by track), sidebar links, and a builder for manual tests with a required Provider dropdown (Writing also a
  required Track). Writing: title, Task 1 prompt and chart image, Task 2 prompt and essay type. Speaking: Part 1
  and Part 3 topics with questions, Part 2 cue card. Today these tests can only be uploaded through the API.
- [x] General Writing Task 1 as a letter (2026-12-30): `letter_type` (`formal`, `semi_formal`, `informal`) in
  `utils/question_types.py`; `/writing/general` lists the General bank; the audit accepts General files
  (no image, a letter type, the prompt asks for a letter). Scoring a bank letter is not tested in a browser yet
  (needs a real `GEMINI_API_KEY`).
- [x] General Training Reading from Jumpinto (done 2026-12-31): books 16–21, tests 1–4, 5 parts each,
  6 for Cambridge 17 Test 1; capture submits one attempt per part on the Jumpinto account).
  - [x] The Reading builder keeps every part (it used to drop Parts 4+ on save).
  - [x] `3_scrape.py --track general-training`, any number of parts (counted from Jumpinto's API). Academic
    `--offline` rebuilds of books 16-21 are byte-identical to before.
  - [x] Captured all 24 (116 + 5 attempts on the Jumpinto account), audited, uploaded and published.
  - [x] The uploader's folder (`engnovate_scraper/output/scraped/`) had 10 stale Academic files; synced with
    the live versions from `jumpinto_scraper/output/scraped/`. Upload a single test with `--slug`.
- [ ] General Writing from Engnovate (Jumpinto has none): `scripts/engnovate_scraper/2_scrape_writing.py`.
  - [x] Scraper (prompt text only, never Engnovate's sample answers), `letter_type` rules plus
    `LETTER_OVERRIDES`, audit and uploader accept General letters.
  - [x] Captured Cambridge 16-20, tests 1-4 (20 tests; Engnovate has no Cambridge 21). Audited, and
    rehearsed the upload on a scratch server.
  - [ ] Upload to the real database: `upload_tests.py --module writing --slug <slug>` per General test.
  - [x] The page shows "You do NOT need to write any addresses." on letters, and "Your email" on email tasks.
  - [x] Greetings for Cambridge 16-17, which Engnovate leaves out, added in `GREETINGS`.
  - [ ] Cambridge 18: the greeting line ("Begin your letter as follows: Dear ...") is still missing; add it to
    `GREETINGS` once the book's wording is known.

## Ideas (not planned)

- [ ] Writing improvement suggestions.
- [ ] Weakness tracking across attempts.
- [ ] Saved mistakes list.
- [ ] Prompt-based re-evaluation of a writing answer.
- [ ] Speaking tutor (reference: ieltsnext.com).
