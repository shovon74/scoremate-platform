/* ═══════════════════════════════════════════════════════════
   test_lists.js — Reading and Listening practice test lists

   One renderer for both lists:
   - Academic / General Training toggle, shared with every page
     through window.smTrack (home.js).
   - Tests grouped by book, newest book first.
   - Each card shows the student's real state:
       done        latest band and score from /api/<skill>/tests ("mine")
       in progress drafts saved in this browser: Reading by the test shell
                   ("sm-test:reading:<slug>"), Listening by LTSession
       not started neither of the above
   - Book and status filters, and a "Continue where you left off" banner
     for the newest draft.
   ═══════════════════════════════════════════════════════════ */
(function () {
    const SHOWN_BOOKS = 3; // books shown before "Show more books"

    const CONF = {
        reading: {
            section: 'readingHubSection',
            api: '/api/reading/tests?per_page=100',
            ids: { loading: 'rhLoading', empty: 'rhEmpty', grid: 'rhGrid', tabs: 'rhFilterTabs',
                   book: 'rhBook', status: 'rhStatus', cont: 'rhContinue' },
            noun: 'reading',
            minutes: 60,
            draftKey: slug => `sm-test:reading:${slug}`, // static/js/test_shell.js
            start: slug => { window.location.href = `/test/reading/${encodeURIComponent(slug)}`; },
        },
        listening: {
            section: 'listeningSection',
            api: '/api/listening/tests?per_page=100',
            ids: { loading: 'lh-loading', empty: 'lh-empty', grid: 'lh-grid', tabs: 'lhFilterTabs',
                   book: 'lhBook', status: 'lhStatus', cont: 'lhContinue' },
            noun: 'listening',
            minutes: 30,
            drafts: true,
            start: slug => window.startListeningTest(slug),
        },
    };

    const state = {
        reading:   { tests: null, loadId: 0, showAll: false },
        listening: { tests: null, loadId: 0, showAll: false },
    };

    const $ = id => document.getElementById(id);

    function esc(v) {
        return String(v == null ? '' : v)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    function track() {
        return window.smTrack ? window.smTrack.get() : 'academic';
    }

    function num(text, re) {
        const m = re.exec(text || '');
        return m ? parseInt(m[1], 10) : null;
    }

    function shortDate(iso) {
        if (!iso) return '';
        const d = new Date(iso);
        if (isNaN(d)) return '';
        const opts = { month: 'short', day: 'numeric' };
        if (d.getFullYear() !== new Date().getFullYear()) opts.year = 'numeric';
        return d.toLocaleDateString('en-US', opts);
    }

    // A Reading draft saved by the test shell (same format and 7-day expiry as TestShell.Drafts)
    function shellDraft(key) {
        try {
            const d = JSON.parse(localStorage.getItem(key) || 'null');
            if (!d || d.v !== 1 || Date.now() - (d.savedAt || 0) > 7 * 24 * 60 * 60 * 1000) return null;
            return d;
        } catch (e) {
            return null;
        }
    }

    // Newest unexpired draft for a test: Reading (test shell) or Listening (either mode)
    function draftFor(conf, test) {
        if (conf.draftKey) {
            const d = shellDraft(conf.draftKey(test.slug));
            if (!d) return null;
            d.answered = Object.values(d.answers || {}).filter(v =>
                Array.isArray(v) ? v.length : String(v == null ? '' : v).trim() !== '').length;
            return d;
        }
        if (!conf.drafts || !window.LTSession) return null;
        let best = null;
        ['practice', 'mock'].forEach(mode => {
            const d = window.LTSession.load(test.slug, mode);
            if (d && (!best || (d.savedAt || 0) > (best.savedAt || 0))) best = { ...d, mode };
        });
        if (!best) return null;
        const answers = best.answers || {};
        best.answered = Object.values(answers).filter(v =>
            Array.isArray(v) ? v.length : !!v).length; // same count as the player's resume screen
        return best;
    }

    function decorate(conf, t) {
        const draft = draftFor(conf, t);
        const total = t.total_questions || 40;
        return {
            ...t,
            book: t.source_book || 'Other tests',
            bookNo: num(t.source_book, /(\d+)/),
            testNo: num(t.title, /test\s*(\d+)/i),
            total,
            draft,
            status: draft ? 'progress' : (t.mine ? 'done' : 'todo'),
        };
    }

    // Listening drafts have a mode; Reading drafts do not
    function _modeLabel(draft) {
        if (!draft.mode) return '';
        return draft.mode === 'mock' ? 'Mock test' : 'Practice';
    }

    function cardHtml(conf, t) {
        const name = t.testNo != null ? `Test ${t.testNo}` : t.title;
        let badge, meta, cta, extra = '';

        if (t.status === 'progress') {
            const pct = Math.min(100, Math.round(100 * t.draft.answered / t.total));
            const mode = _modeLabel(t.draft);
            badge = '<span class="sm-badge sm-badge--skill">In progress</span>';
            extra = `<span class="sm-progress sm-progress--thin" aria-hidden="true"><span class="sm-progress__fill" style="width:${pct}%"></span></span>`;
            meta = `${mode ? mode + ' · ' : ''}${t.draft.answered} of ${t.total} answered`;
            cta = 'Resume →';
        } else if (t.status === 'done') {
            const m = t.mine;
            badge = m.band_score != null
                ? `<span class="sm-badge sm-badge--band">Band ${Number(m.band_score).toFixed(1)}</span>`
                : '<span class="sm-badge sm-badge--band">Completed</span>';
            const parts = [`Completed ${shortDate(m.completed_iso)}`.trim()];
            if (m.score != null) parts.push(`${m.score}/${t.total} correct`);
            if (m.attempts > 1) parts.push(`${m.attempts} attempts`);
            meta = parts.join(' · ');
            cta = 'Retake →';
        } else {
            badge = '<span class="sm-badge sm-badge--idle">Not started</span>';
            meta = `${t.total} questions · ${t.time_limit || conf.minutes} min`;
            cta = 'Start test →';
        }

        return `<button type="button" class="tl-card is-${t.status}" data-slug="${esc(t.slug)}"
                    aria-label="${esc(t.title)}: ${esc(cta.replace(' →', ''))}">
            <span class="tl-card__head"><span class="tl-card__name">${esc(name)}</span>${badge}</span>
            ${extra}
            <span class="tl-card__meta">${esc(meta)}</span>
            <span class="tl-card__cta">${esc(cta)}</span>
        </button>`;
    }

    function continueHtml(t) {
        const name = t.testNo != null ? `${t.book} · Test ${t.testNo}` : t.title;
        const mode = _modeLabel(t.draft);
        return `<div class="tl-continue__text">
                <span class="tl-continue__label">Continue where you left off</span>
                <span class="tl-continue__title">${esc(name)}</span>
                <span class="tl-continue__meta">${mode ? esc(mode) + ' · ' : ''}${t.draft.answered} of ${t.total} answered</span>
            </div>
            <button type="button" class="sm-btn sm-btn--white" data-slug="${esc(t.slug)}">Resume test</button>`;
    }

    function fillBookSelect(sel, books) {
        const keep = sel.value;
        sel.innerHTML = '<option value="">All books</option>' +
            books.map(b => `<option value="${esc(b)}">${esc(b)}</option>`).join('');
        sel.value = books.includes(keep) ? keep : '';
    }

    function render(skill) {
        const conf = CONF[skill];
        const st = state[skill];
        const ids = conf.ids;
        const grid = $(ids.grid), empty = $(ids.empty), cont = $(ids.cont);
        if (!grid || !st.tests) return;

        const tr = track();
        document.querySelectorAll(`#${ids.tabs} [data-track]`).forEach(btn => {
            btn.setAttribute('aria-pressed', btn.dataset.track === tr ? 'true' : 'false');
        });

        const tests = st.tests
            .filter(t => (t.category || 'academic') === tr)
            .map(t => decorate(conf, t));

        // Group by book: newest book first, tests in order inside each
        const byBook = new Map();
        tests.forEach(t => {
            if (!byBook.has(t.book)) byBook.set(t.book, []);
            byBook.get(t.book).push(t);
        });
        const books = [...byBook.keys()].sort((a, b) => {
            const na = byBook.get(a)[0].bookNo, nb = byBook.get(b)[0].bookNo;
            if (na != null && nb != null) return nb - na;
            if (na != null) return -1;
            if (nb != null) return 1;
            return a.localeCompare(b);
        });
        books.forEach(b => byBook.get(b).sort((x, y) =>
            (x.testNo ?? 99) - (y.testNo ?? 99) || x.title.localeCompare(y.title)));

        const bookSel = $(ids.book), statusSel = $(ids.status);
        fillBookSelect(bookSel, books);
        const wantBook = bookSel.value, wantStatus = statusSel.value;

        // Continue banner: the newest draft on this track
        if (cont) {
            const drafts = tests.filter(t => t.draft)
                .sort((a, b) => (b.draft.savedAt || 0) - (a.draft.savedAt || 0));
            cont.hidden = !drafts.length;
            cont.innerHTML = drafts.length ? continueHtml(drafts[0]) : '';
        }

        const trackName = tr === 'general' ? 'General Training' : 'Academic';
        if (!tests.length) {
            grid.style.display = 'none';
            empty.textContent = `No ${trackName} ${conf.noun} tests yet.`;
            empty.style.display = 'block';
            return;
        }

        const shown = books
            .filter(b => !wantBook || b === wantBook)
            .map(b => ({ book: b, all: byBook.get(b),
                         list: byBook.get(b).filter(t => !wantStatus || t.status === wantStatus) }))
            .filter(g => g.list.length);

        if (!shown.length) {
            grid.style.display = 'none';
            empty.textContent = 'No tests match these filters.';
            empty.style.display = 'block';
            return;
        }

        const limit = (st.showAll || wantBook || wantStatus) ? shown.length : SHOWN_BOOKS;
        const html = shown.slice(0, limit).map(g => {
            const done = g.all.filter(t => t.status === 'done').length;
            return `<section class="tl-book">
                <div class="tl-book__head">
                    <h2 class="tl-book__title">${esc(g.book)}</h2>
                    <span class="tl-book__count">${done} of ${g.all.length} completed</span>
                </div>
                <div class="tl-grid">${g.list.map(t => cardHtml(conf, t)).join('')}</div>
            </section>`;
        }).join('');

        const hidden = shown.length - limit;
        const more = hidden > 0
            ? `<button type="button" class="sm-link tl-more" data-show-all>Show ${hidden} more ${hidden === 1 ? 'book' : 'books'} →</button>`
            : '';

        empty.style.display = 'none';
        grid.innerHTML = html + more;
        grid.style.display = 'flex';
    }

    async function load(skill) {
        const conf = CONF[skill];
        const st = state[skill];
        const ids = conf.ids;
        const loadId = ++st.loadId; // a newer call makes this one's response stale
        const loading = $(ids.loading), empty = $(ids.empty), grid = $(ids.grid);
        if (!loading || !grid) return;

        st.showAll = false;
        // Keep the old cards on screen while refreshing; show "Loading" only the first time
        if (!st.tests) {
            loading.textContent = 'Loading tests…';
            loading.style.display = 'block';
            empty.style.display = 'none';
            grid.style.display = 'none';
        }

        try {
            const res = await fetch(conf.api, { credentials: 'same-origin' });
            const data = await res.json();
            if (loadId !== st.loadId) return;
            st.tests = (data && data.tests) || [];
            loading.style.display = 'none';
            render(skill);
        } catch (err) {
            if (loadId !== st.loadId) return;
            if (st.tests) return; // keep what is already shown
            loading.style.display = 'none';
            grid.style.display = 'none';
            empty.textContent = 'Could not load tests. Please refresh the page.';
            empty.style.display = 'block';
        }
    }

    document.addEventListener('click', e => {
        Object.keys(CONF).forEach(skill => {
            const conf = CONF[skill];
            const page = $(conf.section);
            if (!page || !page.contains(e.target)) return;

            const tr = e.target.closest('[data-track]');
            if (tr) {
                if (window.smTrack) window.smTrack.set(tr.dataset.track);
                render(skill);
                return;
            }
            if (e.target.closest('[data-show-all]')) {
                state[skill].showAll = true;
                render(skill);
                return;
            }
            const card = e.target.closest('[data-slug]');
            if (card) conf.start(card.dataset.slug);
        });
    });

    document.addEventListener('change', e => {
        Object.keys(CONF).forEach(skill => {
            const ids = CONF[skill].ids;
            if (e.target.id === ids.book || e.target.id === ids.status) render(skill);
        });
    });

    window.smTestLists = { load, render };
})();
