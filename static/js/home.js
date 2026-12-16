/* ═══════════════════════════════════════════════════════════
   home.js — landing page and skill hub behaviour

   - Academic / General Training choice, kept in localStorage
     "sm-track" so every skill page can start on the same one.
     Read it elsewhere with window.smTrack.get().
   - [data-scroll-to="<id>"] buttons scroll to a landing block,
     returning to the landing first if another section is open.
   ═══════════════════════════════════════════════════════════ */
(function () {
    // Remove keys left by the old pages: the old Listening player
    // ("sm-listening:<slug>:<mode>") and the old theme switch ("theme").
    // The test pages do the same (TestShell.Drafts.sweep).
    try {
        const old = [];
        for (let i = 0; i < localStorage.length; i++) {
            const k = localStorage.key(i);
            if (k === 'theme' || k.startsWith('sm-listening:')) old.push(k);
        }
        old.forEach(k => localStorage.removeItem(k));
    } catch (e) { /* private mode */ }

    const KEY = 'sm-track';
    const TRACKS = ['academic', 'general'];

    const smTrack = {
        get() {
            try {
                const v = localStorage.getItem(KEY);
                return TRACKS.includes(v) ? v : 'academic';
            } catch (e) {
                return 'academic';
            }
        },
        set(v) {
            if (!TRACKS.includes(v)) return;
            try { localStorage.setItem(KEY, v); } catch (e) { /* private mode */ }
            applyTrack();
        },
    };
    window.smTrack = smTrack;

    function applyTrack() {
        const track = smTrack.get();

        document.querySelectorAll('#lpTrack [data-track]').forEach(btn => {
            btn.setAttribute('aria-pressed', btn.dataset.track === track ? 'true' : 'false');
        });

        const hubHash = track === 'general' ? '#general-hub' : '#academic-hub';
        const writingCard = document.getElementById('lpWritingCard');
        if (writingCard) writingCard.href = hubHash;

        markDrafts();
    }

    // Writing and Speaking hub tiles: "Continue your draft" when a task or
    // part has a saved draft (saved by the test shell as
    // "sm-test:writing:<task>" or "sm-test:speaking:<part>", 7-day expiry)
    function markDrafts() {
        const kinds = [
            ['writingDraft', 'writing', 'answer'],
            ['speakingDraft', 'speaking', 'transcript'],
        ];
        kinds.forEach(([attr, skill, field]) => {
            document.querySelectorAll(`[data-${skill}-draft]`).forEach(tile => {
                const link = tile.querySelector('.sm-link');
                if (!link) return;
                if (!link.dataset.label) link.dataset.label = link.textContent;
                let draft = null;
                try {
                    draft = JSON.parse(localStorage.getItem(`sm-test:${skill}:${tile.dataset[attr]}`) || 'null');
                } catch (e) { /* private mode */ }
                const fresh = draft && draft.v === 1 && Date.now() - (draft.savedAt || 0) < 7 * 24 * 60 * 60 * 1000
                    && String(draft[field] || '').trim();
                link.textContent = fresh ? 'Continue your draft →' : link.dataset.label;
            });
        });
    }

    document.addEventListener('click', e => {
        const trackEl = e.target.closest('[data-track]');
        if (trackEl) smTrack.set(trackEl.dataset.track);

        const scrollEl = e.target.closest('[data-scroll-to]');
        if (scrollEl) {
            e.preventDefault();
            const target = document.getElementById(scrollEl.dataset.scrollTo);
            const landing = document.getElementById('landingSection');
            if (landing && landing.style.display === 'none' && window.showSection) {
                window.showSection('landing');
            }
            if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    });

    document.addEventListener('DOMContentLoaded', applyTrack);
})();
