/* ═══════════════════════════════════════════════════════════
   test_shell.js — shared behaviour for the full-screen test pages
   (templates/test_shell.html, TEST_SHELL.md).

   const shell = TestShell.create({
     skill: 'reading', id: slug,          // draft key "sm-test:<skill>:<id>[:<mode>]"
     mode: null,                          // optional, part of the draft key
     parts: [{ key, label, questions }],  // tabs and navigator
     timer: { limit, warn: 300, atZero: 'submit' | 'overtime' | 'stop', onZero },
     collect: () => ({ ... }),            // the page's own draft fields
     onPart: key => { ... },              // draw that part's left and right panes
     onSubmit: () => { ... },             // primary button
     exit: { title, body, leave, stay },  // Exit confirmation text
   });
   shell.draft             saved draft (page fields) or null; read before start()
   shell.start()           restores shell state, shows the first part, starts the timer
   shell.setAnswered(n, b) navigator state for question n
   shell.save() / shell.saveSoon() / shell.clearDraft()
   shell.dialog({ title, body, actions: [{ label, value, kind }], dismissible })
   shell.confirmSubmit({ noun, note })  answered / unanswered / marked summary → true | false
   shell.showResults(map)  review mode: navigator shows right and wrong answers

   Inputs in the right pane name their question with data-qnum="N" (or
   data-qnums="N,M" for one control that answers several questions).
   Drafts live in this browser only and expire after 7 days.
   ═══════════════════════════════════════════════════════════ */
(function () {
    'use strict';

    const DRAFT_VERSION = 1;
    const DRAFT_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
    const SPLIT_MIN = 30, SPLIT_MAX = 70;

    /* ── Drafts (localStorage) ─────────────────────────────── */
    const Drafts = {
        key(skill, id, mode) {
            return `sm-test:${skill}:${id}` + (mode ? `:${mode}` : '');
        },
        load(key) {
            try {
                const raw = localStorage.getItem(key);
                if (!raw) return null;
                const d = JSON.parse(raw);
                if (!d || d.v !== DRAFT_VERSION || Date.now() - (d.savedAt || 0) > DRAFT_MAX_AGE_MS) {
                    localStorage.removeItem(key);
                    return null;
                }
                return d;
            } catch (e) {
                return null;
            }
        },
        save(key, data) {
            try {
                localStorage.setItem(key, JSON.stringify({ ...data, v: DRAFT_VERSION, savedAt: Date.now() }));
                return true;
            } catch (e) {
                console.warn('Could not save the draft:', e);
                return false;
            }
        },
        clear(key) {
            try { localStorage.removeItem(key); } catch (e) { /* private mode */ }
        },
        // Drop expired drafts and keys left by the old pages: the old
        // Listening player ("sm-listening:<slug>:<mode>") and the old
        // theme switch ("theme"). Runs once per page load.
        sweep() {
            try {
                const keys = [];
                for (let i = 0; i < localStorage.length; i++) keys.push(localStorage.key(i));
                keys.forEach(k => {
                    if (k === 'theme' || k.startsWith('sm-listening:')) localStorage.removeItem(k);
                    else if (k.startsWith('sm-test:')) this.load(k); // load() removes an expired draft
                });
            } catch (e) { /* private mode */ }
        },
    };
    Drafts.sweep();

    const $ = id => document.getElementById(id);

    function esc(v) {
        return String(v == null ? '' : v)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    /** 42:18, 05:00, -01:12 */
    function formatClock(sec) {
        const neg = sec < 0;
        const s = Math.abs(Math.trunc(sec));
        const mm = String(Math.floor(s / 60)).padStart(2, '0');
        const ss = String(s % 60).padStart(2, '0');
        return `${neg ? '-' : ''}${mm}:${ss}`;
    }

    /* ── Shell ─────────────────────────────────────────────── */
    class Shell {
        constructor(opts) {
            this.opts = opts;
            this.root = $('testShell');
            this.exitUrl = this.root ? this.root.dataset.exitUrl : '/';
            this.parts = opts.parts || [];
            this.order = this.parts.flatMap(p => p.questions);
            this.partOf = {};
            this.parts.forEach(p => p.questions.forEach(n => { this.partOf[n] = p.key; }));

            this.answered = new Set();
            this.marked = new Set();
            this.results = null;      // review mode: { n: { is_correct } }
            this.current = null;
            this.part = this.parts.length ? this.parts[0].key : null;
            this.finished = false;    // submitted: no more saving or exit prompt

            this.draftKey = Drafts.key(opts.skill, opts.id, opts.mode);
            const saved = Drafts.load(this.draftKey);
            this._savedShell = saved ? saved._shell || {} : null;
            this.draft = saved;

            this.timer = { limit: 0, elapsedBefore: 0, startedAt: 0, running: false, zeroFired: false, id: 0 };
            this._saveTimer = 0;
        }

        /* Start-up ------------------------------------------------ */
        start() {
            const s = this._savedShell;
            if (s) {
                (s.marked || []).forEach(n => this.marked.add(n));
                if (this.partOf[s.current] != null) this.current = s.current;
                if (this.parts.some(p => String(p.key) === String(s.part))) this.part = s.part;
            }
            this._wireTabs();
            this._wireNavigator();
            this._wireDivider();
            this._wireExit();
            this._wirePrimary();
            this._wireCurrentTracking();
            this._wireLifecycle();

            this.showPart(this.part, { focus: false });
            if (this.opts.timer) this.startTimer(this.opts.timer, s ? s.elapsed || 0 : 0);
        }

        /* Parts and tabs ------------------------------------------ */
        _wireTabs() {
            const tabs = $('tsTabs');
            if (!tabs) return;
            tabs.addEventListener('click', e => {
                const btn = e.target.closest('[data-part]');
                if (btn) this.showPart(btn.dataset.part);
            });
            tabs.addEventListener('keydown', e => {
                if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
                const btns = [...tabs.querySelectorAll('[data-part]')];
                const i = btns.indexOf(document.activeElement);
                if (i < 0) return;
                const next = btns[(i + (e.key === 'ArrowRight' ? 1 : btns.length - 1)) % btns.length];
                next.focus();
                this.showPart(next.dataset.part);
            });
        }

        partByKey(key) {
            return this.parts.find(p => String(p.key) === String(key));
        }

        showPart(key, { focus = false, question = null } = {}) {
            const part = this.partByKey(key) || this.parts[0];
            if (!part) return;
            const changed = String(part.key) !== String(this._shownPart);
            this.part = part.key;
            this._shownPart = part.key;

            document.querySelectorAll('#tsTabs [data-part]').forEach(btn => {
                const on = String(btn.dataset.part) === String(part.key);
                btn.setAttribute('aria-selected', on ? 'true' : 'false');
                btn.tabIndex = on ? 0 : -1;
            });

            if (changed && this.opts.onPart) this.opts.onPart(part.key);

            if (question == null && (this.current == null || this.partOf[this.current] !== part.key)) {
                question = part.questions[0];
            }
            if (question != null) this.setCurrent(question);
            if (changed) {
                $('tsLeft') && $('tsLeft').scrollTo(0, 0);
                $('tsRight') && $('tsRight').scrollTo(0, 0);
            }
            if (question != null && focus) this.focusQuestion(question);
            this.renderNav();
            this.saveSoon();
        }

        /* Questions ----------------------------------------------- */
        setAnswered(n, on) {
            n = Number(n);
            if (on) this.answered.add(n); else this.answered.delete(n);
            this.renderNav();
        }

        setCurrent(n) {
            n = Number(n);
            if (this.partOf[n] == null || this.current === n) return;
            this.current = n;
            const review = $('tsReview');
            if (review) review.checked = this.marked.has(n);
            this.renderNav();
        }

        goTo(n) {
            n = Number(n);
            const key = this.partOf[n];
            if (key == null) return;
            if (String(key) !== String(this.part)) this.showPart(key, { question: n, focus: true });
            else { this.setCurrent(n); this.focusQuestion(n); }
        }

        focusQuestion(n) {
            if (this.opts.focusQuestion && this.opts.focusQuestion(n) !== false) return;
            const right = $('tsRight');
            if (!right) return;
            const input = right.querySelector(`[data-qnum="${n}"]:checked`)
                || right.querySelector(`[data-qnum="${n}"]`)
                || [...right.querySelectorAll('[data-qnums]')].find(el =>
                    el.dataset.qnums.split(',').map(Number).includes(n));
            const box = document.getElementById(`q-${n}`) || input;
            if (box) box.scrollIntoView({ behavior: 'smooth', block: 'center' });
            if (input && typeof input.focus === 'function') input.focus({ preventScroll: true });
        }

        _wireCurrentTracking() {
            const right = $('tsRight');
            if (!right) return;
            const pick = target => {
                const el = target.closest && target.closest('[data-qnum],[data-qnums]');
                if (!el) return;
                const n = el.dataset.qnum || el.dataset.qnums.split(',')[0];
                this.setCurrent(n);
            };
            right.addEventListener('focusin', e => pick(e.target));
            right.addEventListener('click', e => pick(e.target));
        }

        /* Navigator ----------------------------------------------- */
        _wireNavigator() {
            const nav = $('tsNav');
            if (nav) {
                nav.addEventListener('click', e => {
                    const q = e.target.closest('[data-q]');
                    if (q) return this.goTo(q.dataset.q);
                    const p = e.target.closest('[data-part]');
                    if (p) this.showPart(p.dataset.part, { focus: true });
                });
            }
            const review = $('tsReview');
            if (review) {
                review.addEventListener('change', () => {
                    if (this.current == null) return;
                    if (review.checked) this.marked.add(this.current); else this.marked.delete(this.current);
                    this.renderNav();
                    this.saveSoon();
                });
            }
            const step = dir => {
                if (!this.order.length) return;
                const i = this.order.indexOf(this.current);
                const next = this.order[Math.min(this.order.length - 1, Math.max(0, (i < 0 ? 0 : i + dir)))];
                this.goTo(next);
            };
            $('tsPrev') && $('tsPrev').addEventListener('click', () => step(-1));
            $('tsNext') && $('tsNext').addEventListener('click', () => step(1));
        }

        renderNav() {
            const nav = $('tsNav');
            if (!nav) return;
            const part = this.partByKey(this.part);
            if (!part) { nav.innerHTML = ''; return; }

            const btn = n => {
                const cls = ['ts-q'];
                const label = [`Question ${n}`];
                if (this.results) {
                    const r = this.results[n];
                    const ok = r && r.is_correct;
                    cls.push(ok ? 'is-correct' : 'is-wrong');
                    label.push(ok ? 'correct' : 'incorrect');
                } else {
                    if (this.answered.has(n)) { cls.push('is-answered'); label.push('answered'); }
                    if (this.marked.has(n)) { cls.push('is-marked'); label.push('marked for review'); }
                }
                if (n === this.current) { cls.push('is-current'); label.push('current'); }
                return `<button type="button" class="${cls.join(' ')}" data-q="${n}"
                    aria-label="${esc(label.join(', '))}"${n === this.current ? ' aria-current="true"' : ''}>${n}</button>`;
            };

            const others = this.parts.filter(p => p !== part).map(p => {
                const done = this.results
                    ? p.questions.filter(n => this.results[n] && this.results[n].is_correct).length
                    : p.questions.filter(n => this.answered.has(n)).length;
                const what = this.results ? 'correct' : 'answered';
                return `<button type="button" class="ts-nav__part" data-part="${esc(p.key)}"
                    aria-label="${esc(p.label)}: ${done} of ${p.questions.length} ${what}">${esc(p.label)} · ${done}/${p.questions.length}</button>`;
            }).join('');

            nav.innerHTML = `<span class="ts-nav__label">${esc(part.label)}</span>
                <span class="ts-nav__qs">${part.questions.map(btn).join('')}</span>${others}`;
        }

        counts() {
            const total = this.order.length;
            const answered = this.order.filter(n => this.answered.has(n)).length;
            return {
                total,
                answered,
                unanswered: this.order.filter(n => !this.answered.has(n)),
                marked: this.order.filter(n => this.marked.has(n)),
            };
        }

        /* Timer --------------------------------------------------- */
        startTimer(cfg, elapsedBefore) {
            this.timer.limit = cfg.limit;
            this.timer.warn = cfg.warn == null ? 300 : cfg.warn;
            this.timer.atZero = cfg.atZero || 'submit';
            this.timer.onZero = cfg.onZero;
            this.timer.elapsedBefore = elapsedBefore || 0;
            this.timer.startedAt = Date.now();
            this.timer.running = true;
            clearInterval(this.timer.id);
            this.timer.id = setInterval(() => this._tick(), 1000);
            this._tick();
        }

        elapsed() {
            const t = this.timer;
            return Math.floor(t.elapsedBefore + (t.running ? (Date.now() - t.startedAt) / 1000 : 0));
        }

        stopTimer() {
            if (!this.timer.running) return;
            this.timer.elapsedBefore = this.elapsed();
            this.timer.running = false;
            clearInterval(this.timer.id);
        }

        _tick() {
            const t = this.timer;
            let remaining = t.limit - this.elapsed();
            if (remaining <= 0 && t.atZero !== 'overtime') remaining = 0;
            const el = $('tsTimer');
            const box = $('tsTimerBox');
            if (el) el.textContent = formatClock(remaining);
            if (box) {
                box.classList.toggle('is-low', remaining <= t.warn);
                box.classList.toggle('is-over', remaining < 0);
            }
            if (this.elapsed() % 10 === 0) this.save();
            if (remaining <= 0 && !t.zeroFired && t.atZero !== 'overtime') {
                t.zeroFired = true;
                this.stopTimer();
                if (box) box.setAttribute('aria-live', 'assertive');
                if (typeof t.onZero === 'function') t.onZero();
            }
        }

        /* Drafts -------------------------------------------------- */
        save() {
            if (this.finished || !this.opts.collect) return;
            const ok = Drafts.save(this.draftKey, {
                ...this.opts.collect(),
                _shell: {
                    elapsed: this.elapsed(),
                    marked: [...this.marked],
                    current: this.current,
                    part: this.part,
                },
            });
            if (ok && this.opts.onSaved) this.opts.onSaved();
        }

        saveSoon() {
            clearTimeout(this._saveTimer);
            this._saveTimer = setTimeout(() => this.save(), 400);
        }

        clearDraft() {
            clearTimeout(this._saveTimer);
            Drafts.clear(this.draftKey);
        }

        finish() {
            this.finished = true;
            this.stopTimer();
            this.clearDraft();
        }

        _wireLifecycle() {
            // Save when the tab is hidden or closed, so a reload or a closed tab can resume.
            window.addEventListener('pagehide', () => this.save());
            document.addEventListener('visibilitychange', () => {
                if (document.visibilityState === 'hidden') this.save();
                else if (this.timer.running) this._tick();
            });
        }

        /* Primary and Exit ---------------------------------------- */
        _wirePrimary() {
            const btn = $('tsPrimary');
            if (btn && this.opts.onSubmit) btn.addEventListener('click', () => this.opts.onSubmit());
        }

        _wireExit() {
            const btn = $('tsExit');
            if (!btn) return;
            btn.addEventListener('click', async () => {
                if (this.finished) return this.leave();
                const ex = this.opts.exit || {};
                const go = await this.dialog({
                    title: ex.title || 'Leave the test?',
                    body: ex.body || '<p>Your answers are saved on this device. You can resume from the test list.</p>',
                    actions: [
                        { label: ex.stay || 'Keep working', value: '', kind: 'outline' },
                        { label: ex.leave || 'Leave test', value: 'leave', kind: 'primary' },
                    ],
                });
                if (go !== 'leave') return;
                if (ex.onLeave) ex.onLeave(); else this.save();
                this.leave();
            });
        }

        leave() {
            this.finished = true; // a pagehide save must not bring the draft back
            window.location.href = this.exitUrl;
        }

        /* Dialog -------------------------------------------------- */
        dialog({ title, body, actions, dismissible = true }) {
            const dlg = $('tsDialog');
            if (!dlg) return Promise.resolve(null);
            if (this._dialogDone) this._dialogDone(null); // replace an open dialog

            $('tsDialogTitle').textContent = title || '';
            $('tsDialogBody').innerHTML = body || '';
            $('tsDialogActions').innerHTML = (actions || [{ label: 'OK', value: 'ok', kind: 'primary' }])
                .map(a => `<button class="ts-btn ts-btn--${a.kind || 'outline'}" value="${esc(a.value)}">${esc(a.label)}</button>`)
                .join('');

            return new Promise(resolve => {
                const finish = value => {
                    // Remove the listeners first, so closing here cannot end a newer dialog
                    dlg.removeEventListener('close', onClose);
                    dlg.removeEventListener('cancel', onCancel);
                    this._dialogDone = null;
                    if (dlg.open) dlg.close();
                    resolve(value);
                };
                // Closing a replaced dialog fires its 'close' event later, while
                // this one is already open: ignore that one.
                const onClose = () => { if (!dlg.open) finish(dlg.returnValue || null); };
                const onCancel = e => { if (!dismissible) e.preventDefault(); else dlg.returnValue = ''; };
                dlg.addEventListener('close', onClose);
                dlg.addEventListener('cancel', onCancel);
                this._dialogDone = finish;
                dlg.returnValue = '';
                dlg.showModal();
                const primary = dlg.querySelector('.ts-btn--primary');
                if (primary) primary.focus();
            });
        }

        closeDialog() {
            if (this._dialogDone) this._dialogDone(null);
        }

        async confirmSubmit({ noun = 'test', note = '' } = {}) {
            const c = this.counts();
            const list = (label, nums) => nums.length
                ? `<p class="ts-summary__list"><span>${label}:</span> ${nums.join(', ')}</p>` : '';
            const body = `
                <ul class="ts-summary">
                    <li><b>${c.answered}</b><span>answered</span></li>
                    <li><b>${c.unanswered.length}</b><span>unanswered</span></li>
                    <li class="is-marked"><b>${c.marked.length}</b><span>marked for review</span></li>
                </ul>
                ${list('Unanswered', c.unanswered)}
                ${list('Marked for review', c.marked)}
                <p>You can't change your answers after you submit.</p>
                ${note ? `<p>${esc(note)}</p>` : ''}`;
            const v = await this.dialog({
                title: `Submit your ${noun}?`,
                body,
                actions: [
                    { label: 'Keep working', value: '', kind: 'outline' },
                    { label: `Submit ${noun}`, value: 'submit', kind: 'primary' },
                ],
            });
            return v === 'submit';
        }

        /* Review mode --------------------------------------------- */
        showResults(map, { onPart, focusQuestion } = {}) {
            this.results = map || {};
            this.finished = true;
            this.stopTimer();
            if (onPart) this.opts.onPart = onPart;
            this.opts.focusQuestion = focusQuestion || null;
            this.root.classList.add('is-reviewing');
            this._shownPart = null;
            this.showPart(this.parts[0] ? this.parts[0].key : null);
        }

        /* Divider ------------------------------------------------- */
        _wireDivider() {
            const main = $('tsMain'), grip = $('tsDividerGrip');
            if (!main || !grip) return;
            const key = `sm-ts-split:${this.opts.skill}`;
            const set = pct => {
                pct = Math.min(SPLIT_MAX, Math.max(SPLIT_MIN, pct));
                main.style.setProperty('--ts-split', pct + '%');
                grip.setAttribute('aria-valuenow', String(Math.round(pct)));
                return pct;
            };
            let current = 50;
            try {
                const saved = parseFloat(localStorage.getItem(key));
                if (!isNaN(saved)) current = saved;
            } catch (e) { /* ignore */ }
            current = set(current);
            const remember = () => { try { localStorage.setItem(key, String(Math.round(current))); } catch (e) { /* ignore */ } };

            grip.addEventListener('pointerdown', e => {
                e.preventDefault();
                grip.setPointerCapture(e.pointerId);
                main.classList.add('is-resizing');
                const rect = main.getBoundingClientRect();
                const move = ev => { current = set(((ev.clientX - rect.left) / rect.width) * 100); };
                const up = () => {
                    grip.removeEventListener('pointermove', move);
                    grip.removeEventListener('pointerup', up);
                    grip.removeEventListener('pointercancel', up);
                    main.classList.remove('is-resizing');
                    remember();
                };
                grip.addEventListener('pointermove', move);
                grip.addEventListener('pointerup', up);
                grip.addEventListener('pointercancel', up);
            });
            grip.addEventListener('keydown', e => {
                const steps = { ArrowLeft: -5, ArrowRight: 5, Home: -100, End: 100 };
                if (!(e.key in steps)) return;
                e.preventDefault();
                current = set(current + steps[e.key]);
                remember();
            });
        }
    }

    /* ── Highlighter: select passage text to highlight it; click to remove ──
       Ranges are stored as text offsets inside the container, so they survive
       a re-render of the same passage.                                     */
    class Highlighter {
        constructor(container, { get, set }) {
            this.container = container;
            this.get = get;   // () => [{ s, e }]
            this.set = set;   // (ranges) => void
            container.addEventListener('mouseup', () => this._fromSelection());
            container.addEventListener('keyup', e => { if (e.shiftKey) this._fromSelection(); });
            container.addEventListener('click', e => {
                const mark = e.target.closest('mark.ts-hl');
                if (this.disabled || !mark || !window.getSelection().isCollapsed) return;
                this._remove(mark);
            });
        }

        _offset(node, offset) {
            const r = document.createRange();
            r.setStart(this.container, 0);
            r.setEnd(node, offset);
            return r.toString().length;
        }

        _fromSelection() {
            if (this.disabled) return;
            const sel = window.getSelection();
            if (!sel || sel.isCollapsed || !sel.rangeCount) return;
            const range = sel.getRangeAt(0);
            if (!this.container.contains(range.startContainer) || !this.container.contains(range.endContainer)) return;
            const s = this._offset(range.startContainer, range.startOffset);
            const e = this._offset(range.endContainer, range.endOffset);
            if (e - s < 1 || !range.toString().trim()) return;
            sel.removeAllRanges();
            this.set(merge([...this.get(), { s, e }]));
            this.apply();
        }

        _remove(mark) {
            const at = this._offset(mark.firstChild || mark, 0);
            this.set(this.get().filter(r => !(at >= r.s && at < r.e)));
            this.apply();
        }

        clear() {
            this.container.querySelectorAll('mark.ts-hl').forEach(m => {
                m.replaceWith(...m.childNodes);
            });
            this.container.normalize();
        }

        apply() {
            this.clear();
            const ranges = this.get();
            if (!ranges.length) return;
            const walker = document.createTreeWalker(this.container, NodeFilter.SHOW_TEXT);
            const nodes = [];
            let pos = 0;
            while (walker.nextNode()) {
                const node = walker.currentNode;
                nodes.push({ node, start: pos, end: pos + node.nodeValue.length });
                pos += node.nodeValue.length;
            }
            nodes.forEach(({ node, start, end }) => {
                // Wrap from the end of the node backwards so earlier offsets stay valid
                const hits = ranges
                    .filter(r => r.s < end && r.e > start)
                    .map(r => [Math.max(r.s, start) - start, Math.min(r.e, end) - start])
                    .sort((a, b) => b[0] - a[0]);
                hits.forEach(([a, b]) => {
                    if (!node.nodeValue.slice(a, b).trim()) return;
                    const tail = node.splitText(a);
                    tail.splitText(b - a);
                    const mark = document.createElement('mark');
                    mark.className = 'ts-hl';
                    mark.title = 'Click to remove the highlight';
                    tail.replaceWith(mark);
                    mark.appendChild(tail);
                });
            });
        }
    }

    function merge(ranges) {
        const sorted = ranges.slice().sort((a, b) => a.s - b.s);
        const out = [];
        sorted.forEach(r => {
            const last = out[out.length - 1];
            if (last && r.s <= last.e) last.e = Math.max(last.e, r.e);
            else out.push({ s: r.s, e: r.e });
        });
        return out;
    }

    /* ── API calls ─────────────────────────────────────────────
       callApi(fetch(...)) gives the JSON of a successful reply. Anything
       else throws an Error whose message is safe to show the student:
       the server's plain "error" text (utils/api_errors.py), with
       err.ref set to its reference, or a fixed message when the network
       or the reply fails. Raw errors are never shown. */
    const NETWORK_ERROR = 'We could not reach ScoreMate. Check your internet connection and try again.';
    const SERVER_ERROR = 'Something went wrong on our side. Please try again.';

    async function callApi(request) {
        let res;
        try {
            res = await request;
        } catch (e) {
            throw new Error(NETWORK_ERROR);
        }
        let data = null;
        try {
            data = await res.json();
        } catch (e) { /* not JSON, e.g. a proxy error page */ }
        if (data && data.success) return data;
        const err = new Error((data && data.error) || SERVER_ERROR);
        err.ref = (data && data.ref) || '';
        throw err;
    }

    // The error dialog's text: the message, what is kept, and the reference
    function errorHtml(err, kept) {
        return `<p>${esc(err.message || SERVER_ERROR)}</p><p>${esc(kept)}</p>`
            + (err.ref ? `<p class="ts-dialog__ref">Reference: ${esc(err.ref)}</p>` : '');
    }

    window.TestShell = {
        create: opts => new Shell(opts),
        Drafts,
        Highlighter,
        formatClock,
        esc,
        callApi,
        errorHtml,
    };
})();
