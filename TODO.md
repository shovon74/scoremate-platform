# TODO

- [ ] Rotate/revoke leaked JWT in `LLM_CONTEXT.md` (section 7) — live jumpinto.com `assessment_access_token`, expires 2027-07-28, committed in plaintext in this public repo.
- [ ] Set a real `GEMINI_API_KEY` in `.env` — currently a placeholder, writing/speaking eval endpoints will fail.
- [ ] Redesign the whole Speaking module (decided 2026-12-15). Known problems to solve:
  - Mic recordings send only the browser's speech-to-text transcript, never the audio, so the AI cannot hear pronunciation; the browser also "corrects" mispronounced words. Record real audio (MediaRecorder) and send it.
  - The prompt (`services/gemini_service.py`, `evaluate_ielts_speaking`) gives no band descriptors, and its example JSON contains sample scores (7.0/7.5/8.0) that can bias results toward 7.
  - `overall_band` is the AI's own number, not derived from the four criteria scores.
  - No exam flow: no question sets, no Part 2 one-minute preparation timer, no multi-question Part 1/Part 3 sessions.
  - The fake "Accuracy" gauge and random per-word confidence scores were removed in the Clean Blue redesign (step 5); any replacement must use real measurements.
