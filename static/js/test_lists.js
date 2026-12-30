/* ═══════════════════════════════════════════════════════════
   test_lists.js — Reading, Listening, Writing and Speaking practice test lists

   One renderer for all four lists:
   - Academic / General Training: from the page's data-track when the URL
     names the track (/reading, /reading/general), else the toggle shared
     through window.smTrack (home.js). Listening has no track: both
     tracks take the same test, so it lists every test. Speaking is the same.
   - The server renders each list first (utils/test_lists.py,
     templates/partials/test_list.html): every test as an <a href> card,
     "Not started". This script then fetches /api/<skill>/tests and redraws
     the cards, with the same markup, in the student's real state.
   - Tests grouped by book, newest book first.
   - Each card shows the student's real state:
       done        latest band and score from /api/<skill>/tests ("mine")
       in progress drafts saved in this browser by the test shell:
                   "sm-test:reading:<slug>", "sm-test:listening:<slug>:<mode>",
                   "sm-test:writing:<slug>:task<n>", "sm-test:speaking:<slug>:part<n>"
       not started neither of the above
   - Book and status filters, and a "Continue where you left off" banner
     for the newest draft.
   - Writing (the bank on the Academic Writing hub) is scored per task:
     "mine" holds the latest band of Task 1 and Task 2. Both scored is
     done; one scored is in progress, and the card opens the other task.
   - Speaking is scored per part: "mine" holds the latest band of Parts 1, 2
     and 3. All three scored is done; the card opens the next part.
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
            href: slug => `/test/reading/${encodeURIComponent(slug)}`,
        },
        listening: {
            section: 'listeningSection',
            api: '/api/listening/tests?per_page=100',
            ids: { loading: 'lh-loading', empty: 'lh-empty', grid: 'lh-grid', tabs: null,
                   book: 'lhBook', status: 'lhStatus', cont: 'lhContinue' },
            noun: 'listening',
            allTracks: true, // one test for both tracks: no toggle, no filter
            minutes: 30,
            draftKey: slug => `sm-test:listening:${slug}`, // plus ":practice" / ":mock"
            draftModes: ['practice', 'mock'],
            href: slug => `/test/listening/${encodeURIComponent(slug)}`,
        },
        writing: {
            section: 'writingBank', // its data-track names the track (/writing, /writing/general)
            api: '/api/writing/tests',
            ids: { loading: 'whLoading', empty: 'whEmpty', grid: 'whGrid', tabs: null,
                   book: 'whBook', status: 'whStatus', cont: 'whContinue' },
            noun: 'writing',
            draftKey: slug => `sm-test:writing:${slug}`, // plus ":task1" / ":task2"
            draftModes: ['task1', 'task2'],
            hasWork: d => words(d.answer) > 0, // opening a task alone is not progress
            modeLabel: d => (d.mode === 'task2' ? 'Task 2' : 'Task 1'),
            progress: d => {
                const n = words(d.answer), min = d.mode === 'task2' ? 250 : 150;
                return { pct: Math.min(100, Math.round(100 * n / min)), text: `${n} of ${min} words` };
            },
            // One task scored and no draft: still in progress
            status: t => (t.draft ? 'progress' : !t.mine ? 'todo'
                : (t.mine.task1 && t.mine.task2) ? 'done' : 'progress'),
            card: t => {
                if (!t.mine || t.draft) return null; // the usual card
                const band = k => (t.mine[k] ? Number(t.mine[k].band_score).toFixed(1) : null);
                const parts = [1, 2].map(n => `Task ${n} ${band(`task${n}`) ? 'band ' + band(`task${n}`) : 'not scored'}`);
                const both = t.mine.task1 && t.mine.task2;
                return {
                    badge: both ? '<span class="sm-badge sm-badge--band">Completed</span>'
                                : '<span class="sm-badge sm-badge--skill">1 of 2 tasks</span>',
                    meta: parts.join(' · '),
                    cta: both ? 'Retake →' : 'Continue →',
                };
            },
            meta: t => [t.task1 && (CHART_NAMES[t.task1.chart_type] || LETTER_NAMES[t.task1.letter_type]),
                        ESSAY_NAMES[t.task2 && t.task2.essay_type]]
                .filter(Boolean).join(' · ') || '2 tasks · 60 min',
            href: (slug, draft, test) => {
                const mine = (test && test.mine) || {};
                // The task with a draft, else the task not scored yet, else Task 1
                const task = (draft && draft.mode) || (mine.task1 && !mine.task2 ? 'task2' : 'task1');
                return `/test/writing/${encodeURIComponent(slug)}/${task}`;
            },
        },
    };

    CONF.speaking = {
        section: 'speakingHubSection',
        api: '/api/speaking/tests',
        ids: { loading: 'shLoading', empty: 'shEmpty', grid: 'shGrid', tabs: null,
               book: 'shBook', status: 'shStatus', cont: 'shContinue' },
        noun: 'speaking',
        allTracks: true, // the same test for both tracks
        draftKey: slug => `sm-test:speaking:${slug}`, // plus ":part1" / ":part2" / ":part3"
        draftModes: ['part1', 'part2', 'part3'],
        hasWork: d => (d.answers || []).some(a => words(a && a.text) > 0), // opening a part alone is not progress
        modeLabel: d => `Part ${String(d.mode).slice(4)}`,
        progress: d => {
            const done = (d.answers || []).filter(a => words(a && a.text) > 0).length;
            const total = d.total || (d.answers || []).length || 1;
            return { pct: Math.min(100, Math.round(100 * done / total)), text: `${done} of ${total} answered` };
        },
        // One part scored and no draft: still in progress
        status: t => (t.draft ? 'progress' : !t.mine ? 'todo'
            : (t.mine.part1 && t.mine.part2 && t.mine.part3) ? 'done' : 'progress'),
        card: t => {
            if (!t.mine || t.draft) return null; // the usual card
            const n = [1, 2, 3].filter(i => t.mine[`part${i}`]).length;
            const parts = [1, 2, 3].map(i => {
                const p = t.mine[`part${i}`];
                return `Part ${i} ${p ? 'band ' + Number(p.band_score).toFixed(1) : 'not scored'}`;
            });
            return {
                badge: n === 3 ? '<span class="sm-badge sm-badge--band">Completed</span>'
                               : `<span class="sm-badge sm-badge--skill">${n} of 3 parts</span>`,
                meta: parts.join(' · '),
                cta: n === 3 ? 'Retake →' : 'Continue →',
            };
        },
        meta: t => `3 parts · ${t.part1 || 'Speaking'}`,
        href: (slug, draft, test) => {
            const mine = (test && test.mine) || {};
            // The part with a draft, else the first part not scored yet, else Part 1
            const part = (draft && draft.mode) || [1, 2, 3].map(i => `part${i}`).find(k => !mine[k]) || 'part1';
            return `/test/speaking/${encodeURIComponent(slug)}/${part}`;
        },
    };

    // Writing tags (scripts/jumpinto_scraper/7_scrape_writing.py) as card text
    const CHART_NAMES = {
        line_graph: 'Line graph', bar_chart: 'Bar chart', pie_chart: 'Pie chart', table: 'Table',
        map: 'Map', process: 'Process', mixed: 'Mixed charts', other: 'Chart',
    };
    const LETTER_NAMES = { formal: 'Formal letter', semi_formal: 'Semi-formal letter', informal: 'Informal letter' };
    const ESSAY_NAMES = {
        opinion: 'Opinion essay', discussion: 'Discussion essay',
        advantages_disadvantages: 'Advantages and disadvantages', positive_negative: 'Positive or negative',
        problem_solution: 'Problem and solution', two_part: 'Two-part question', other: 'Essay',
    };

    function words(text) {
        const t = String(text || '').trim();
        return t ? t.split(/\s+/).length : 0;
    }

    const state = {
        reading:   { tests: null, loadId: 0, showAll: false },
        listening: { tests: null, loadId: 0, showAll: false },
        writing:   { tests: null, loadId: 0, showAll: false },
        speaking:  { tests: null, loadId: 0, showAll: false },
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

    // Newest unexpired draft for a test (Listening: either mode)
    function draftFor(conf, test) {
        const base = conf.draftKey(test.slug);
        let best = null;
        (conf.draftModes || [null]).forEach(mode => {
            const d = shellDraft(mode ? `${base}:${mode}` : base);
            if (d && conf.hasWork && !conf.hasWork(d)) return;
            if (d && (!best || (d.savedAt || 0) > (best.savedAt || 0))) best = { ...d, mode };
        });
        if (!best) return null;
        // Choose TWO answers are one array: each letter is one answer
        best.answered = Object.values(best.answers || {}).reduce((n, v) =>
            n + (Array.isArray(v) ? v.length : (String(v == null ? '' : v).trim() !== '' ? 1 : 0)), 0);
        return best;
    }

    function decorate(conf, t) {
        const draft = draftFor(conf, t);
        const total = t.total_questions || 40;
        const d = {
            ...t,
            book: t.source_book || 'Other tests',
            bookNo: num(t.source_book, /(\d+)/),
            testNo: num(t.title, /test\s*(\d+)/i),
            total,
            draft,
            status: draft ? 'progress' : (t.mine ? 'done' : 'todo'),
        };
        if (conf.status) d.status = conf.status(d);
        return d;
    }

    // Listening drafts have a mode; Reading drafts do not. Writing: the task.
    function _modeLabel(conf, draft) {
        if (conf.modeLabel) return conf.modeLabel(draft);
        if (!draft.mode) return '';
        return draft.mode === 'mock' ? 'Mock test' : 'Practice';
    }

    function cardHtml(conf, t) {
        const name = t.testNo != null ? `Test ${t.testNo}` : t.title;
        let badge, meta, cta, extra = '';
        const custom = conf.card && conf.card(t);

        if (custom) {
            ({ badge, meta, cta } = custom);
        } else if (t.status === 'progress') {
            const p = progressOf(conf, t);
            const mode = _modeLabel(conf, t.draft);
            badge = '<span class="sm-badge sm-badge--skill">In progress</span>';
            extra = `<span class="sm-progress sm-progress--thin" aria-hidden="true"><span class="sm-progress__fill" style="width:${p.pct}%"></span></span>`;
            meta = `${mode ? mode + ' · ' : ''}${p.text}`;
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
            meta = conf.meta ? conf.meta(t) : `${t.total} questions · ${t.time_limit || conf.minutes} min`;
            cta = 'Start test →';
        }

        return `<a class="tl-card is-${t.status}" href="${esc(conf.href(t.slug, t.draft, t))}" data-slug="${esc(t.slug)}"
                    aria-label="${esc(t.title)}: ${esc(cta.replace(' →', ''))}">
            <span class="tl-card__head"><span class="tl-card__name">${esc(name)}</span>${badge}</span>
            ${extra}
            <span class="tl-card__meta">${esc(meta)}</span>
            <span class="tl-card__cta">${esc(cta)}</span>
        </a>`;
    }

    // Progress bar and text of an in-progress test
    function progressOf(conf, t) {
        if (conf.progress) return conf.progress(t.draft);
        return { pct: Math.min(100, Math.round(100 * t.draft.answered / t.total)),
                 text: `${t.draft.answered} of ${t.total} answered` };
    }

    function continueHtml(conf, t) {
        const name = t.testNo != null ? `${t.book} · Test ${t.testNo}` : t.title;
        const mode = _modeLabel(conf, t.draft);
        return `<div class="tl-continue__text">
                <span class="tl-continue__label">Continue where you left off</span>
                <span class="tl-continue__title">${esc(name)}</span>
                <span class="tl-continue__meta">${mode ? esc(mode) + ' · ' : ''}${esc(progressOf(conf, t).text)}</span>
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

        const page = $(conf.section);
        const tr = conf.track || (page && page.dataset.track) || track();
        if (ids.tabs) {
            document.querySelectorAll(`#${ids.tabs} [data-track]`).forEach(btn => {
                btn.setAttribute('aria-pressed', btn.dataset.track === tr ? 'true' : 'false');
            });
        }

        const tests = st.tests
            .filter(t => conf.allTracks || (t.category || 'academic') === tr)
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
            cont.innerHTML = drafts.length ? continueHtml(conf, drafts[0]) : '';
        }

        const trackName = tr === 'general' ? 'General Training' : 'Academic';
        if (!tests.length) {
            grid.style.display = 'none';
            empty.textContent = conf.allTracks ? `No ${conf.noun} tests yet.`
                                               : `No ${trackName} ${conf.noun} tests yet.`;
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
            const count = `${done} of ${g.all.length} completed`;
            return `<section class="tl-book">
                <div class="tl-book__head">
                    <h2 class="tl-book__title">${esc(g.book)}</h2>
                    <span class="tl-book__count">${count}</span>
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
        // Keep the cards on screen (the server's, or the last ones) while refreshing;
        // show "Loading" only when there are none
        if (!st.tests && !grid.children.length) {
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
            if (st.tests || grid.children.length) return; // keep what is already shown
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

            // A page whose URL names the track: its toggle is two links
            const tr = !conf.track && !conf.allTracks && !page.dataset.track && e.target.closest('[data-track]');
            if (tr) {
                if (window.smTrack) window.smTrack.set(tr.dataset.track);
                render(skill);
                return;
            }
            const more = e.target.closest('[data-show-all]');
            if (more) {
                state[skill].showAll = true;
                if (state[skill].tests) {
                    render(skill);
                } else { // still the server's list: show its hidden books
                    page.querySelectorAll('.tl-book[hidden]').forEach(b => { b.hidden = false; });
                    more.remove();
                }
                return;
            }
            // Cards are links; only the "Resume test" button needs a hand
            const btn = e.target.closest('button[data-slug]');
            if (!btn) return;
            const test = (state[skill].tests || []).find(t => t.slug === btn.dataset.slug);
            window.location.href = conf.href(btn.dataset.slug, test ? draftFor(conf, test) : null, test);
        });
    });

    document.addEventListener('change', e => {
        Object.keys(CONF).forEach(skill => {
            const ids = CONF[skill].ids;
            if (e.target.id === ids.book || e.target.id === ids.status) render(skill);
        });
    });

    // A list loads as soon as its page opens
    document.addEventListener('DOMContentLoaded', () => {
        Object.keys(CONF).forEach(skill => {
            if ($(CONF[skill].section)) load(skill);
        });
    });

    window.smTestLists = { load, render };
})();
