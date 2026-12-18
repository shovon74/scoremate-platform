/**
 * ScoreMate Writing test — writing_test.js
 * Pages: /test/writing/task1/<track>, /test/writing/task2 and
 * /test/writing/<slug>/task<n> (templates/tests/writing.html on test_shell.html).
 *
 * One task per page. The student pastes their own question (Academic
 * Task 1 can add the chart), writes the answer and asks for a band score.
 * A test from the bank ("bank" in #writingTask) has a fixed question and,
 * for Task 1, a fixed chart: the chart is sent with the answer for scoring.
 *   - Timer: 20 or 40 minutes. It starts with the first word of the answer.
 *     At 0:00 the answer locks and "Time's up" offers the band score; nothing
 *     is scored automatically.
 *   - Draft: question, answer and time used are saved in this browser
 *     ("sm-test:writing:<task>", or "sm-test:writing:<slug>:task<n>" for a
 *     bank test), so Exit or a reload can carry on. The chart
 *     image is not saved (too large for localStorage).
 *   - Result, in the same frame: left = prompt and the answer with spelling
 *     and grammar issues marked; right = band, criteria and tips
 *     (window.smWritingFeedbackHtml, static/js/writing.js) and the issue list.
 * Scoring uses the existing APIs: /api/writing/task1/check (FormData, with the
 * image) and /api/writing/task2/check (JSON). A bank test also sends its
 * test_slug, so the saved band names the test.
 */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const esc = v => window.TestShell.esc(v);

  const WT = {
    conf: null,     // from #writingTask
    track: 'academic',
    shell: null,
    started: false, // the timer has started
    timeUp: false,
    scoring: false,
    image: null,    // File for Academic Task 1
    bank: null,     // { slug, prompt: [lines], image_url } for a test from the bank
  };

  // The task question: fixed for a bank test, else what the student pasted
  const questionText = () => (WT.bank ? WT.bank.prompt.join('\n\n') : $('wtQuestion').value);

  const words = text => {
    const t = String(text || '').trim();
    return t ? t.split(/\s+/).length : 0;
  };

  /* ── Boot ─────────────────────────────────────────────── */
  function boot() {
    const el = $('writingTask');
    if (!el || !window.TestShell) return;
    WT.conf = JSON.parse(el.textContent);
    WT.bank = WT.conf.bank || null;
    applyTrack();

    const shell = window.TestShell.create({
      skill: 'writing',
      id: WT.conf.key,
      parts: [],
      timer: null, // started by the first word of the answer
      collect: () => ({
        question: WT.bank ? '' : $('wtQuestion').value,
        answer: $('wtAnswer').value,
        started: WT.started,
        timeUp: WT.timeUp,
      }),
      onSubmit: () => askScore(),
      onSaved: () => { $('wtSaved').textContent = 'Draft saved'; },
      exit: {
        title: 'Leave this task?',
        body: '<p>Your question and answer are saved on this device. Open this task again to carry on.</p>',
      },
    });
    WT.shell = shell;

    const d = shell.draft;
    if (d) {
      if (!WT.bank) $('wtQuestion').value = d.question || '';
      $('wtAnswer').value = d.answer || '';
      WT.timeUp = !!d.timeUp;
      WT.started = !!d.started;
      if (d.question && $('wtImageNote')) $('wtImageNote').hidden = false;
    }
    shell.start();
    updateWords();
    if (d) $('wtSaved').textContent = 'Draft restored';

    const elapsed = (d && d._shell && d._shell.elapsed) || 0;
    if (WT.timeUp) {
      shell.timer.elapsedBefore = Math.max(elapsed, WT.conf.minutes * 60); // the clock stays stopped
      lockForTimeUp(false);
    } else if (WT.started) startTimer(elapsed);

    $('wtAnswer').addEventListener('input', () => {
      if (!WT.started && !WT.timeUp && $('wtAnswer').value.trim()) startTimer(0);
      updateWords();
      shell.saveSoon();
    });
    if (!WT.bank) $('wtQuestion').addEventListener('input', () => shell.saveSoon());
    wireUpload();
    window.addEventListener('beforeunload', e => {
      if (WT.scoring) { e.preventDefault(); e.returnValue = ''; return ''; }
    });
  }

  // Task 2 is shared by both tracks: follow the saved Academic / General choice.
  function applyTrack() {
    let track = WT.conf.track;
    if (!track) {
      try { track = localStorage.getItem('sm-track'); } catch (e) { track = null; }
      if (track !== 'general') track = 'academic';
      const tab = $('wtTab1');
      if (tab) tab.href = WT.conf.task1_urls[track];
      const name = document.querySelector('.ts-title__name');
      if (name) name.textContent = track === 'general' ? 'General Training practice' : 'Academic practice';
      $('testShell').dataset.exitUrl = WT.conf.exit_urls[track];
    } else {
      try { localStorage.setItem('sm-track', track); } catch (e) { /* private mode */ }
    }
    WT.track = track;
  }

  /* ── Timer ────────────────────────────────────────────── */
  function timerConfig() {
    return { limit: WT.conf.minutes * 60, warn: 300, atZero: 'stop', onZero: () => lockForTimeUp(true) };
  }

  function startTimer(elapsed) {
    WT.started = true;
    const label = $('wtTimerLabel');
    if (label) label.textContent = '';
    WT.shell.startTimer(timerConfig(), elapsed);
  }

  async function lockForTimeUp(announce) {
    WT.timeUp = true;
    $('wtAnswer').readOnly = true;
    if (!WT.bank) $('wtQuestion').readOnly = true;
    $('testShell').classList.add('is-timeup');
    $('tsTimer').textContent = '00:00';
    const label = $('wtTimerLabel');
    if (label) label.textContent = 'time’s up';
    WT.shell.save();
    if (!announce) return;
    const n = words($('wtAnswer').value);
    const v = await WT.shell.dialog({
      title: 'Time’s up',
      body: `<p>Your ${WT.conf.minutes} minutes are over. You wrote <b>${n}</b> ${n === 1 ? 'word' : 'words'}, and your ${esc(WT.conf.noun)} is now locked.</p>`
        + '<p>Get your band score now, or come back to it later: your answer is saved on this device.</p>',
      actions: [
        { label: 'Not now', value: '', kind: 'outline' },
        { label: 'Get my band score', value: 'score', kind: 'primary' },
      ],
    });
    if (v === 'score') askScore();
  }

  /* ── Word count ───────────────────────────────────────── */
  function updateWords() {
    const n = words($('wtAnswer').value);
    const min = WT.conf.min_words;
    $('wtWords').textContent = n;
    $('wtWordFill').style.width = Math.min(100, n / min * 100) + '%';
    $('wtWordsLeft').textContent = n >= min ? 'Minimum reached' : `${min - n} to go`;
    $('wtWordBar').classList.toggle('is-done', n >= min);
    const check = $('wtWordCheck');
    if (check) check.checked = n >= min;
  }

  /* ── Chart upload (Academic Task 1) ───────────────────── */
  function wireUpload() {
    const drop = $('wtDrop');
    if (!drop) return;
    const input = $('wtImage');
    drop.addEventListener('click', e => {
      if (e.target.closest('#wtRemoveImg') || WT.timeUp) return;
      input.click();
    });
    drop.addEventListener('keydown', e => {
      if ((e.key === 'Enter' || e.key === ' ') && e.target === drop) { e.preventDefault(); input.click(); }
    });
    input.addEventListener('change', () => { if (input.files[0]) setImage(input.files[0]); });
    drop.addEventListener('dragover', e => { e.preventDefault(); drop.classList.add('is-over'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('is-over'));
    drop.addEventListener('drop', e => {
      e.preventDefault();
      drop.classList.remove('is-over');
      if (e.dataTransfer.files[0]) setImage(e.dataTransfer.files[0]);
    });
    $('wtRemoveImg').addEventListener('click', e => {
      e.stopPropagation();
      setImage(null);
    });
  }

  function setImage(file) {
    if (file && !file.type.startsWith('image/')) {
      WT.shell.dialog({ title: 'That file is not an image', body: '<p>Upload the chart as a JPG or PNG image.</p>' });
      return;
    }
    if (file && file.size > 5 * 1024 * 1024) {
      WT.shell.dialog({ title: 'That image is too large', body: '<p>Upload an image of 5 MB or less.</p>' });
      return;
    }
    WT.image = file;
    const preview = $('wtPreview');
    const img = preview.querySelector('img');
    if (img.src.startsWith('blob:')) URL.revokeObjectURL(img.src);
    img.src = file ? URL.createObjectURL(file) : '';
    preview.hidden = !file;
    $('wtUploadEmpty').hidden = !!file;
    $('wtImage').value = '';
    if ($('wtImageNote')) $('wtImageNote').hidden = true;
  }

  /* ── Scoring ──────────────────────────────────────────── */
  async function askScore() {
    if (WT.scoring || WT.result) return;
    const shell = WT.shell;
    const question = questionText().trim();
    const answer = $('wtAnswer').value.trim();
    const n = words(answer);
    const min = WT.conf.min_words;

    if (!question) {
      await shell.dialog({ title: 'Add the question first', body: '<p>Paste the task question into the box on the left, so your answer can be scored against it.</p>' });
      if (!WT.timeUp) $('wtQuestion').focus();
      return;
    }
    if (!answer) {
      await shell.dialog({ title: `Write your ${esc(WT.conf.noun)} first`, body: '<p>There is nothing to score yet.</p>' });
      return;
    }
    if (WT.conf.task === 2 && n < 100) {
      await shell.dialog({ title: 'Too short to score', body: `<p>You have written ${n} words. Write at least 100 words to get a band score (the task asks for ${min}).</p>` });
      return;
    }
    const under = n < min
      ? `<p>You have written <b>${n}</b> words. The task asks for at least ${min}, and a short answer loses marks.</p>` : '';
    const v = await shell.dialog({
      title: 'Get your band score?',
      body: under + `<p>Your ${esc(WT.conf.noun)} is scored on the four IELTS criteria. You can’t change it after this.</p>`,
      actions: [
        { label: 'Keep writing', value: '', kind: 'outline' },
        { label: 'Get my band score', value: 'score', kind: 'primary' },
      ],
    });
    if (v === 'score') score(question, answer);
  }

  async function score(question, answer) {
    const shell = WT.shell;
    WT.scoring = true;
    const wasRunning = shell.timer.running;
    shell.stopTimer();
    shell.save();
    const primary = $('tsPrimary');
    if (primary) { primary.disabled = true; primary.textContent = 'Scoring…'; }
    shell.dialog({
      title: `Scoring your ${WT.conf.noun}…`,
      body: '<div class="wt-scoring"><span class="wt-spinner" aria-hidden="true"></span><p>This usually takes 20 to 40 seconds. Please keep this page open.</p></div>',
      actions: [],
      dismissible: false,
    });

    try {
      let res;
      if (WT.conf.task === 1) {
        const form = new FormData();
        form.append('question', question);
        form.append('answer', answer);
        form.append('task_type', WT.track);
        const chart = WT.bank ? await bankChart() : WT.image;
        if (chart) form.append('chart_image', chart);
        if (WT.bank) form.append('test_slug', WT.bank.slug); // the dashboard names the test
        res = await fetch('/api/writing/task1/check', { method: 'POST', body: form });
      } else {
        res = await fetch('/api/writing/task2/check', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(WT.bank ? { question, answer, test_slug: WT.bank.slug } : { question, answer }),
        });
      }
      const data = await res.json();
      if (!data.success) throw new Error(data.error || 'Something went wrong');
      WT.scoring = false;
      shell.closeDialog();
      shell.finish(); // the draft is no longer needed
      showResult(question, answer, data);
    } catch (err) {
      WT.scoring = false;
      if (primary) { primary.disabled = false; primary.textContent = 'Get my band score'; }
      if (wasRunning && !WT.timeUp) shell.startTimer(timerConfig(), shell.elapsed());
      const again = await shell.dialog({
        title: 'Your answer was not scored',
        body: `<p>${esc(err.message || 'Network error')}. Your answer is still saved on this device.</p>`,
        actions: [
          { label: 'Close', value: '', kind: 'outline' },
          { label: 'Try again', value: 'retry', kind: 'primary' },
        ],
      });
      if (again === 'retry') score(question, answer);
    }
  }

  // A bank test's chart, as a file for /api/writing/task1/check
  async function bankChart() {
    if (!WT.bank.image_url) return null;
    const res = await fetch(WT.bank.image_url, { credentials: 'same-origin' });
    if (!res.ok) throw new Error('The chart for this task could not be loaded');
    const blob = await res.blob();
    const name = WT.bank.image_url.split('/').pop() || 'chart.jpg';
    return new File([blob], name, { type: blob.type || 'image/jpeg' });
  }

  /* ── Result ───────────────────────────────────────────── */
  function overallBand(text) {
    const m = String(text || '').match(/overall\s+band(?:\s+score)?\s*\**\s*[:\-–]?\s*\**\s*(\d(?:\.\d+)?)/i);
    return m ? Number(m[1]) : null;
  }

  function issueRegex(errors) {
    const phrases = [...new Set(errors.map(e => esc(String(e.error || '').trim())).filter(Boolean))]
      .sort((a, b) => b.length - a.length)
      .map(p => {
        const body = p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        return (/^\w/.test(p) ? '\\b' : '') + body + (/\w$/.test(p) ? '\\b' : '');
      });
    return phrases.length ? new RegExp(phrases.join('|'), 'g') : null;
  }

  // The answer, escaped, with each spelling or grammar issue marked
  function markedAnswer(answer, errors) {
    let html = esc(answer);
    const re = issueRegex(errors);
    if (re) {
      const byText = {};
      errors.forEach((e, i) => { byText[esc(String(e.error || '').trim())] = { e, i }; });
      html = html.replace(re, m => {
        const hit = byText[m];
        if (!hit) return m;
        return `<mark class="wt-issue" data-i="${hit.i}" title="${esc(hit.e.correction || '')}">${m}</mark>`;
      });
    }
    return html.split(/\n{2,}/).map(p => `<p>${p.replace(/\n/g, '<br>')}</p>`).join('');
  }

  function issuesHtml(errors) {
    if (!errors.length) {
      return '<section class="wt-issues"><h3 class="wt-issues__title">Spelling and grammar</h3>'
        + '<p class="wt-issues__none">No spelling or grammar issues were found.</p></section>';
    }
    const items = errors.map((e, i) => `
      <li class="wt-issue-row" data-i="${i}">
        <span class="wt-issue-row__err">${esc(e.error)}</span>
        <span class="wt-issue-row__arrow" aria-hidden="true">→</span>
        <span class="wt-issue-row__fix">${esc(e.correction)}</span>
        ${e.type ? `<span class="wt-issue-row__type">${esc(e.type)}</span>` : ''}
        ${e.example ? `<span class="wt-issue-row__eg">${esc(e.example)}</span>` : ''}
      </li>`).join('');
    return `<section class="wt-issues">
        <h3 class="wt-issues__title">Spelling and grammar <span class="wt-issues__count">${errors.length}</span></h3>
        <ul class="wt-issues__list">${items}</ul>
      </section>`;
  }

  function used(shell) {
    const t = Math.min(shell.elapsed(), WT.conf.minutes * 60);
    return t % 60 ? `${Math.floor(t / 60)} min ${t % 60} s` : `${t / 60} min`;
  }

  function showResult(question, answer, data) {
    WT.result = data;
    const shell = WT.shell;
    const errors = Array.isArray(data.spelling_errors) ? data.spelling_errors : [];
    const band = overallBand(data.feedback);
    const root = $('testShell');
    root.classList.remove('is-timeup');
    root.classList.add('is-result');

    const timer = $('tsTimerBox');
    if (timer) {
      timer.classList.remove('is-low', 'is-over');
      timer.classList.add('is-band');
      timer.innerHTML = band != null ? `Band <b>${band.toFixed(1)}</b>` : 'Scored';
    }
    const primary = $('tsPrimary');
    if (primary) {
      const fresh = primary.cloneNode(false); // drops the score handler
      fresh.disabled = false;
      fresh.textContent = 'Back to tests';
      fresh.addEventListener('click', () => shell.leave());
      primary.replaceWith(fresh);
    }

    // Left: the prompt and the answer as it was scored
    const chartSrc = WT.bank ? WT.bank.image_url : (WT.image ? $('wtPreview').querySelector('img').src : '');
    const img = chartSrc ? `<img class="wt-result__chart" src="${esc(chartSrc)}" alt="The chart for this task">` : '';
    $('wtPrompt').innerHTML = `
      <header class="passage-head">
        <h2 class="passage-label">Writing Task ${WT.conf.task}</h2>
        <p class="passage-meta">${words(answer)} words · ${used(shell)} used</p>
      </header>
      <div class="wt-field">
        <span class="wt-label">${esc($('wtQuestionField').querySelector('.wt-label').textContent)}</span>
        <div class="wt-question-text">${esc(question)}</div>
      </div>
      ${img}
      <div class="wt-field">
        <span class="wt-label">Your ${esc(WT.conf.noun)}${errors.length ? ' · issues marked' : ''}</span>
        <div class="wt-answer-text" id="wtAnswerText">${markedAnswer(answer, errors)}</div>
      </div>`;

    // Right: band, criteria, tips, then spelling and grammar
    const feedback = window.smWritingFeedbackHtml
      ? window.smWritingFeedbackHtml(data.feedback)
      : `<div class="wr-result">${esc(data.feedback)}</div>`;
    $('wtEditor').innerHTML = `<div class="wt-feedback">${feedback}</div>${issuesHtml(errors)}`;
    $('tsRight').scrollTo(0, 0);
    $('tsLeft').scrollTo(0, 0);

    // A listed issue shows where it is in the answer
    $('wtEditor').addEventListener('click', e => {
      const row = e.target.closest('.wt-issue-row');
      if (!row) return;
      const mark = document.querySelector(`#wtAnswerText mark[data-i="${row.dataset.i}"]`)
        || [...document.querySelectorAll('#wtAnswerText mark')].find(m =>
          m.textContent === row.querySelector('.wt-issue-row__err').textContent);
      document.querySelectorAll('#wtAnswerText mark.is-focus').forEach(m => m.classList.remove('is-focus'));
      if (mark) {
        mark.classList.add('is-focus');
        mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    });

    // Bottom: Try again keeps the question and the answer to improve it, with a fresh timer
    $('wtSaved').outerHTML = `<span class="wt-result-actions">
        <button type="button" class="ts-btn" id="wtTryAgain">Try again</button>
        <button type="button" class="ts-btn ts-btn--primary" id="wtBack">Back to tests</button>
      </span>`;
    $('wtBack').addEventListener('click', () => shell.leave());
    $('wtTryAgain').addEventListener('click', () => {
      window.TestShell.Drafts.save(shell.draftKey, { question, answer, started: false, timeUp: false, _shell: { elapsed: 0 } });
      window.location.reload();
    });
  }

  boot();
})();
