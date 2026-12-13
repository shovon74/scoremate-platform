/* ═══════════════════════════════════════════════════════════
   listening_session.js — localStorage drafts for the listening player

   One draft per test and mode, key "sm-listening:<slug>:<mode>":
     { v, answers, section, phase, restartCount, startedAt, savedAt }
   - Written on every answer change and every Mock section change.
   - Removed on submit and on Exit.
   - Ignored when older than 24 hours or written by another format version.
   Drafts live in this browser only; they do not follow the student to
   another device.
   ═══════════════════════════════════════════════════════════ */
(function () {
  const VERSION = 1;
  const MAX_AGE_MS = 24 * 60 * 60 * 1000;
  const key = (slug, mode) => `sm-listening:${slug}:${mode}`;

  const LTSession = {
    load(slug, mode) {
      try {
        const raw = localStorage.getItem(key(slug, mode));
        if (!raw) return null;
        const d = JSON.parse(raw);
        if (!d || d.v !== VERSION || Date.now() - (d.savedAt || 0) > MAX_AGE_MS) {
          localStorage.removeItem(key(slug, mode));
          return null;
        }
        return d;
      } catch (e) {
        return null;
      }
    },

    save(slug, mode, state) {
      try {
        localStorage.setItem(key(slug, mode), JSON.stringify({ ...state, v: VERSION, savedAt: Date.now() }));
      } catch (e) {
        console.warn('Could not save listening draft:', e);
      }
    },

    clear(slug, mode) {
      try { localStorage.removeItem(key(slug, mode)); } catch (e) { /* ignore */ }
    },
  };

  window.LTSession = LTSession;
})();
