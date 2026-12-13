/* ═══════════════════════════════════════════════════════════
   writing.js — results card for Writing Task 1 and Task 2

   The evaluate APIs return Gemini feedback as text in this shape:
     **Overall Band Score: 6.5**
     **Task Response (6/9):** feedback…
     **Coherence and Cohesion (6/9):** feedback…
     …
     **Main Tips:** tips…
   smWritingFeedbackHtml(text) turns it into an overall ring, one bar
   per criterion and a tips box. Every piece of model text is escaped.
   If the shape is not recognised, it falls back to the plain text.
   ═══════════════════════════════════════════════════════════ */
(function () {
    const esc = s => String(s ?? '').replace(/[&<>"']/g, c => (
        { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

    // Escape, then keep **bold** and line breaks
    const rich = s => esc(s.trim())
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n+/g, '<br>');

    const band1 = v => Number(v).toFixed(1);

    const BULB = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"/><path d="M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7V16h8v-1.3A7 7 0 0 0 12 2Z"/></svg>';

    function parse(text) {
        const overallMatch = text.match(/overall\s+band(?:\s+score)?\s*\**\s*[:\-–]?\s*\**\s*(\d(?:\.\d+)?)/i);

        // Split on bold headings at the start of a line: "**Name (6/9):**"
        // or "**Main Tips:**". Bold words inside a paragraph stay in the text.
        const sections = [];
        const headingRe = /(?:^|\n)[ \t]*\*\*[ \t]*([^*\n]+?)[ \t]*\*\*[ \t]*:?/g;
        let m, last = null;
        while ((m = headingRe.exec(text)) !== null) {
            if (last) last.body = text.slice(last.end, m.index);
            last = { heading: m[1].replace(/:\s*$/, ''), end: headingRe.lastIndex };
            sections.push(last);
        }
        if (last) last.body = text.slice(last.end);

        const criteria = [];
        let tips = null;
        sections.forEach(sec => {
            const crit = sec.heading.match(/^(.+?)\s*\(\s*(\d(?:\.\d)?)\s*\/\s*9\s*\)$/);
            if (crit) {
                criteria.push({ name: crit[1].trim(), band: Number(crit[2]), body: sec.body || '' });
            } else if (/tips?/i.test(sec.heading)) {
                tips = sec.body || '';
            }
        });

        return {
            overall: overallMatch ? Number(overallMatch[1]) : null,
            criteria,
            tips,
        };
    }

    window.smWritingFeedbackHtml = function (text) {
        if (typeof text !== 'string' || !text.trim()) return '';
        const r = parse(text);
        if (r.overall == null || !r.criteria.length) {
            return `<div class="wr-result">${rich(text)}</div>`;
        }

        const crits = r.criteria.map(c => `
            <div class="wr-crit">
                <div class="wr-crit__row"><span>${esc(c.name)}</span><span>${band1(c.band)}</span></div>
                <div class="sm-progress"><div class="sm-progress__fill" style="width:${Math.max(0, Math.min(100, c.band / 9 * 100)).toFixed(0)}%"></div></div>
                ${c.body.trim() ? `<p class="wr-crit__text">${rich(c.body)}</p>` : ''}
            </div>`).join('');

        const tips = r.tips && r.tips.trim()
            ? `<div class="wr-tip">${BULB}<span><b>What to fix first:</b> ${rich(r.tips)}</span></div>`
            : '';

        return `<div class="wr-result">
            <div class="wr-result__top">
                <div class="wr-ring"><span class="sm-num">${band1(r.overall)}</span><small>overall</small></div>
                <div>
                    <h2 class="sm-h3">Your band score</h2>
                    <span class="sm-meta">Scored on ${r.criteria.length} criteria · saved to your dashboard when you’re signed in</span>
                </div>
            </div>
            <div class="wr-crits">${crits}</div>
            ${tips}
        </div>`;
    };

    /* Spelling headers are role="button": open them with Enter or Space too */
    document.addEventListener('keydown', e => {
        const header = e.target.closest && e.target.closest('.wr-page .spelling-header');
        if (header && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault();
            header.click();
        }
    });
})();
