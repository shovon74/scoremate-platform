/* ═══════════════════════════════════════════════════════════
   home.js — landing page and skill hub behaviour

   - Academic / General Training choice, kept in localStorage
     "sm-track" so every skill page can start on the same one.
     Read it elsewhere with window.smTrack.get().
   - [data-scroll-to="<id>"] buttons scroll to a landing block,
     returning to the landing first if another section is open.
   ═══════════════════════════════════════════════════════════ */
(function () {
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

        // Task 2 is shared by both tracks: its breadcrumb and Task 1 tab follow the track
        document.querySelectorAll('[data-track-hub]').forEach(a => { a.href = hubHash; });
        document.querySelectorAll('[data-track-name]').forEach(el => {
            el.textContent = track === 'general' ? 'General Training' : 'Academic';
        });
        document.querySelectorAll('[data-track-task1]').forEach(a => {
            a.href = track === 'general' ? '#task1_general' : '#task1_academic';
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
