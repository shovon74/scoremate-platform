/**
 * ScoreMate Listening test — listening_test.js
 * Page: /test/listening/<slug> (templates/tests/listening.html on test_shell.html).
 *
 * The frame (tabs, navigator, Review marks, divider, Exit, dialogs, drafts)
 * is window.TestShell (static/js/test_shell.js). The audio is one LTAudio
 * (static/js/listening_audio.js). This file adds:
 *   - the start screen: Practice or Mock (the click also lets Mock audio play)
 *   - the left pane: "PART N", the audio player and, in Practice, the Audioscript
 *   - the right pane: question groups, drawn with the same markup and classes
 *     as the Reading test, so both tests look the same
 *   - submit, the score dialog and the review (marked transcript + answers)
 *
 * Practice: free audio controls, move between parts, Audioscript; a 30-minute
 *   timer that runs into overtime and never submits by itself.
 * Mock (computer-delivered IELTS rules): each part's recording plays once with
 *   no pause or seek and moves on to the next part when it ends; students may
 *   go back and change answers, but audio never replays. After the last part:
 *   2 minutes to check, then the answers are submitted. A page reload restarts
 *   the current part (answers kept) and is counted in restart_count.
 * Drafts: "sm-test:listening:<slug>:<mode>". Exit keeps a Practice draft and
 *   discards a Mock one (after confirming).
 * Choose TWO: the letters are stored as one array under the first number
 *   (answers["21"] = ["B", "D"]) and scored per letter on the server.
 */
(function () {
  'use strict';

  const REVIEW_SECONDS = 120; // Mock: time to check answers after the last part
  const STALL_GRACE = 20;     // Mock: seconds past a part's length before moving on anyway

  const $ = id => document.getElementById(id);
  const esc = v => window.TestShell.esc(v);
  const clock = s => window.TestShell.formatClock(s);

  const LT = {
    test: null,          // { title, slug, has_transcript, time_limit, data: { parts } }
    outline: [],         // [{ key, label, questions }]
    mode: null,          // 'practice' | 'mock'
    shell: null,
    audio: null,
    audioPart: null,     // part key whose recording is loaded
    audioStarted: false, // Mock: the current part's recording has begun
    answers: {},         // { "1": "towel", "21": ["B", "D"] }
    multiOwner: {},      // Choose TWO: { 22: { key: 21, idx: 1 } }
    startedAt: 0,        // Mock: wall-clock start, for time_taken
    phase: null,         // Mock: 'section' | 'review' | 'submitting'
    section: 0,          // Mock: index of the part now playing
    sectionStartedAt: 0,
    reviewEndsAt: 0,
    restartCount: 0,
    viewPart: null,      // part shown in the panes
    scriptOpen: false,   // Practice: Audioscript expanded
    activeSeg: -1,
    tickId: 0,
    submitted: false,
    reviewing: false,
    results: null,
    resultMap: null,
    transcripts: {},
    band: 0,
  };

  /* ── Data helpers ─────────────────────────────────────── */
  const parts = () => (LT.test && LT.test.data && LT.test.data.parts) || [];
  const partByKey = key => parts().find(p => String(p.part_number) === String(key));
  const groupsOf = part => (part && part.question_groups) || [];

  function qNumbers(q) {
    return Array.isArray(q.numbers) && q.numbers.length ? q.numbers.map(Number) : [Number(q.number)];
  }

  function buildMultiOwner() {
    LT.multiOwner = {};
    parts().forEach(p => groupsOf(p).forEach(g => (g.questions || []).forEach(q => {
      const nums = qNumbers(q);
      if (nums.length > 1) nums.forEach((n, idx) => { LT.multiOwner[n] = { key: Number(q.number), idx }; });
    })));
  }

  function hasValue(v) {
    return Array.isArray(v) ? v.length > 0 : String(v == null ? '' : v).trim() !== '';
  }

  function isAnswered(n) {
    const owner = LT.multiOwner[n];
    if (owner) {
      const picked = LT.answers[owner.key];
      return Array.isArray(picked) && picked.length > owner.idx;
    }
    return hasValue(LT.answers[n]);
  }

  function partRange(part) {
    const nums = groupsOf(part).flatMap(g => (g.questions || []).flatMap(qNumbers));
    if (!nums.length) return '';
    const lo = Math.min(...nums), hi = Math.max(...nums);
    return lo === hi ? `Question ${lo}` : `Questions ${lo}–${hi}`;
  }

  function draftKey(mode) {
    return window.TestShell.Drafts.key('listening', LT.test.slug, mode);
  }

  function answeredCount(answers) {
    return Object.values(answers || {}).reduce((n, v) =>
      n + (Array.isArray(v) ? v.length : (hasValue(v) ? 1 : 0)), 0);
  }

  /* ── Boot: start screen ───────────────────────────────── */
  function boot() {
    const dataEl = $('listeningTestData');
    if (!dataEl || !window.TestShell || !window.LTAudio) return;
    LT.test = JSON.parse(dataEl.textContent);
    LT.outline = JSON.parse($('listeningParts').textContent);
    buildMultiOwner();

    // Before a mode is chosen there is no shell: Exit just leaves.
    const exit = $('tsExit');
    if (exit) exit.addEventListener('click', () => {
      if (!LT.shell) window.location.href = $('testShell').dataset.exitUrl;
    });

    renderStart();
  }

  function renderStart() {
    const box = $('ltStart');
    const total = LT.outline.reduce((n, p) => n + p.questions.length, 0);
    const minutes = LT.test.time_limit || 30;
    const drafts = {
      practice: window.TestShell.Drafts.load(draftKey('practice')),
      mock: window.TestShell.Drafts.load(draftKey('mock')),
    };

    const card = (mode, title, lines) => {
      const d = drafts[mode];
      let note = '';
      if (d) {
        note = `Saved progress: ${answeredCount(d.answers)} of ${total} answered.`;
        if (mode === 'mock') {
          const p = parts()[d.section || 0];
          note += d.phase === 'review'
            ? ' Your 2-minute check restarts.'
            : ` Part ${p ? p.part_number : 1} restarts from the beginning.`;
        }
      }
      const buttons = d
        ? `<button type="button" class="ts-btn ts-btn--primary" data-mode="${mode}" data-resume="1">Continue</button>
           <button type="button" class="ts-btn" data-mode="${mode}">Start over</button>`
        : `<button type="button" class="ts-btn ts-btn--primary" data-mode="${mode}">Start ${mode === 'mock' ? 'mock test' : 'practice'}</button>`;
      return `
        <article class="lt-mode">
          <h2 class="lt-mode__title">${title}</h2>
          <ul class="lt-mode__list">${lines.map(l => `<li>${l}</li>`).join('')}</ul>
          ${note ? `<p class="lt-mode__saved">${esc(note)}</p>` : ''}
          <div class="lt-mode__actions">${buttons}</div>
        </article>`;
    };

    box.innerHTML = `
      <div class="lt-start__inner">
        <h1 class="lt-start__title" id="ltStartTitle">How do you want to take this test?</h1>
        <p class="lt-start__meta">${parts().length} parts · ${total} questions · about ${minutes} minutes</p>
        <div class="lt-start__modes">
          ${card('practice', 'Practice', [
            'Play, pause, rewind or skip 10 seconds, and change the speed',
            'Move freely between parts',
            LT.test.has_transcript ? 'Audioscript while you listen' : 'No audioscript for this test',
            `${minutes}-minute timer that keeps counting into overtime`,
          ])}
          ${card('mock', 'Mock test', [
            'Each part’s recording plays once, with no pause or rewind',
            'Moves to the next part when the recording ends',
            'You can go back and change answers, but audio never replays',
            `${REVIEW_SECONDS / 60} minutes to check your answers, then it submits itself`,
          ])}
        </div>
        <p class="lt-start__foot">Your answers are saved on this device as you go. Use headphones if you can.</p>
      </div>`;

    box.addEventListener('click', e => {
      const btn = e.target.closest('button[data-mode]');
      if (btn) startMode(btn.dataset.mode, btn.dataset.resume === '1');
    });
  }

  /* ── Start a mode ─────────────────────────────────────── */
  function startMode(mode, resume) {
    if (LT.shell) return;
    if (!resume) window.TestShell.Drafts.clear(draftKey(mode));
    LT.mode = mode;

    const practice = mode === 'practice';
    const shell = window.TestShell.create({
      skill: 'listening',
      id: LT.test.slug,
      mode,
      parts: LT.outline,
      timer: practice ? { limit: (LT.test.time_limit || 30) * 60, warn: 300, atZero: 'overtime' } : null,
      collect: () => ({
        answers: LT.answers,
        startedAt: LT.startedAt,
        section: LT.section,
        phase: LT.phase === 'submitting' ? 'review' : LT.phase,
        restartCount: LT.restartCount,
      }),
      onPart: key => showPart(key),
      onSubmit: () => askSubmit(),
      exit: practice ? {
        title: 'Leave the test?',
        body: '<p>Your answers are saved on this device. You can resume this test from the Listening tests list.</p>',
      } : {
        title: 'Leave the mock test?',
        body: '<p>This ends your mock test and discards your answers. The recordings can’t be replayed, so you can’t come back to it.</p>',
        leave: 'Discard and leave',
        stay: 'Stay in the test',
        onLeave: () => {
          window.removeEventListener('beforeunload', guardUnload);
          LT.shell.clearDraft();
        },
      },
    });
    LT.shell = shell;

    const d = shell.draft || {};
    LT.answers = d.answers || {};
    LT.startedAt = d.startedAt || Date.now();
    LT.restartCount = d.restartCount || 0;
    LT.outline.forEach(p => p.questions.forEach(n => shell.setAnswered(n, isAnswered(n))));

    const root = $('testShell');
    root.classList.add(`is-${mode}`);
    $('ltStart').hidden = true;

    const timerBox = $('tsTimerBox');
    if (timerBox && !$('ltTimerLabel')) {
      timerBox.insertAdjacentHTML('afterbegin', '<span class="ts-timer__label" id="ltTimerLabel"></span>');
    }

    initAudio();
    wireQuestions();
    wireLeft();

    if (practice) {
      shell.start();
      LT.tickId = setInterval(practiceTick, 1000);
      practiceTick();
    } else {
      window.addEventListener('beforeunload', guardUnload);
      if (shell.draft) LT.restartCount += 1; // the reload restarted this part
      shell.start();
      if (d.phase === 'review') startMockReview();
      else startMockSection(d.section || 0);
      LT.tickId = setInterval(mockTick, 500);
      mockTick();
    }
  }

  function guardUnload(e) {
    if (LT.mode === 'mock' && !LT.submitted) {
      e.preventDefault();
      e.returnValue = '';
      return '';
    }
  }

  /* ── Audio ────────────────────────────────────────────── */
  function initAudio() {
    LT.audio = new window.LTAudio();
    LT.audio.on('time', t => { updatePlayer(); highlightSegment(t); });
    LT.audio.on('meta', () => updatePlayer());
    LT.audio.on('state', s => {
      if (s === 'playing') LT.audioStarted = true;
      updatePlayer();
    });
    LT.audio.on('ended', () => {
      if (LT.mode === 'mock' && LT.phase === 'section' && !LT.reviewing) nextMockSection();
    });
    LT.audio.on('error', () => setAudioMessage(LT.mode === 'mock' && !LT.reviewing
      ? 'The recording could not be loaded. The timer keeps running for this part.'
      : 'The recording could not be loaded for this part.'));
  }

  function loadPartAudio(key) {
    const part = partByKey(key);
    LT.audioPart = key;
    LT.activeSeg = -1;
    LT.audioStarted = false;
    LT.audio.load(part && part.audio_url, part && part.audio_duration);
  }

  /* ── Practice ─────────────────────────────────────────── */
  function practiceTick() {
    if (LT.submitted) return;
    const over = LT.shell.elapsed() > (LT.test.time_limit || 30) * 60;
    setTimerLabel(over ? 'Overtime' : '');
  }

  /* ── Mock ─────────────────────────────────────────────── */
  function startMockSection(i) {
    const list = parts();
    if (i >= list.length) { startMockReview(); return; }
    const part = list[i];
    LT.phase = 'section';
    LT.section = i;
    LT.audio.lock(true);
    loadPartAudio(part.part_number);
    LT.sectionStartedAt = Date.now();
    LT.shell.showPart(part.part_number, { focus: false });
    if (String(LT.viewPart) === String(part.part_number)) renderLeft(part); // already shown: refresh the player
    LT.audio.play().then(ok => {
      if (!ok && !LT.audio.failed && LT.phase === 'section') showPlayPrompt();
    });
    LT.shell.save();
  }

  // Browsers may block playback without a recent click: offer one.
  function showPlayPrompt() {
    const msg = $('ltAudioMsg');
    if (!msg) return;
    msg.innerHTML = '<button type="button" class="ts-btn ts-btn--primary lt-play-prompt">Start the recording</button>';
    msg.querySelector('button').addEventListener('click', () => {
      LT.sectionStartedAt = Date.now();
      LT.audio.play().then(ok => { if (ok) msg.textContent = ''; });
    });
  }

  function nextMockSection() {
    if (LT.phase !== 'section') return;
    if (LT.section + 1 < parts().length) startMockSection(LT.section + 1);
    else startMockReview();
  }

  function startMockReview() {
    LT.phase = 'review';
    LT.section = parts().length - 1;
    LT.audio.lock(false);
    LT.audio.pause();
    LT.reviewEndsAt = Date.now() + REVIEW_SECONDS * 1000;
    LT.shell.save();
    const part = partByKey(LT.viewPart);
    if (part) renderLeft(part);
  }

  function sectionRemaining() {
    const d = LT.audio.duration;
    if (!d) return null;
    if (LT.audio.failed) return d - (Date.now() - LT.sectionStartedAt) / 1000;
    return d - LT.audio.currentTime;
  }

  function mockTick() {
    if (LT.submitted) return;
    const box = $('tsTimerBox');
    if (LT.phase === 'section') {
      const remaining = sectionRemaining();
      const part = parts()[LT.section];
      setTimer(remaining == null ? '--:--' : clock(Math.max(0, Math.ceil(remaining))), `Part ${part ? part.part_number : LT.section + 1}`);
      if (box) box.classList.remove('is-low');
      const d = LT.audio.duration;
      const elapsed = (Date.now() - LT.sectionStartedAt) / 1000;
      // When "ended" cannot come: the audio failed, or playback stalled.
      if ((LT.audio.failed && (!d || remaining <= 0)) || (LT.audioStarted && d && elapsed > d + STALL_GRACE)) {
        nextMockSection();
      }
    } else if (LT.phase === 'review') {
      const remaining = Math.ceil((LT.reviewEndsAt - Date.now()) / 1000);
      setTimer(clock(Math.max(0, remaining)), 'Check answers');
      if (box) box.classList.toggle('is-low', remaining <= 30);
      if (remaining <= 0) {
        LT.phase = 'submitting';
        LT.shell.closeDialog();
        submit({ timeUp: true });
      }
    }
  }

  function setTimer(text, label) {
    const t = $('tsTimer');
    if (t) t.textContent = text;
    setTimerLabel(label);
  }

  function setTimerLabel(label) {
    const l = $('ltTimerLabel');
    if (l && l.textContent !== label) l.textContent = label || '';
  }

  /* ── Parts ────────────────────────────────────────────── */
  function showPart(key) {
    const part = partByKey(key);
    if (!part) return;
    LT.viewPart = part.part_number;
    if (LT.reviewing) {
      if (String(LT.audioPart) !== String(key)) loadPartAudio(key);
      renderLeft(part);
      renderReviewQuestions(part);
      return;
    }
    if (LT.mode === 'practice' && String(LT.audioPart) !== String(key)) loadPartAudio(key);
    renderLeft(part);
    renderQuestions(part);
  }

  /* ── Left pane: part heading, player, Audioscript ─────── */
  function renderLeft(part) {
    const left = $('ltLeft');
    if (!left) return;
    const free = LT.mode === 'practice' || LT.reviewing;
    let html = `
      <header class="passage-head">
        <h2 class="passage-label">Part ${esc(part.part_number)}</h2>
        <p class="passage-meta">${esc(partRange(part))}</p>
      </header>`;

    if (free) {
      html += playerHtml(part);
    } else {
      html += mockPlayerHtml(part);
    }

    if (LT.reviewing) {
      html += reviewScriptHtml(part);
    } else if (LT.mode === 'practice') {
      html += practiceScriptHtml(part);
    }
    left.innerHTML = html;
    updatePlayer();
    highlightSegment(LT.audio.currentTime, true);
  }

  const ICON_PLAY = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>';
  const ICON_PAUSE = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>';
  const ICON_VOLUME = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/></svg>';

  function playerHtml(part) {
    const rate = LT.audio.el.playbackRate;
    return `
      <div class="lt-player" id="ltPlayer">
        <div class="lt-player__bar">
          <button type="button" class="lt-player__play" id="ltPlay" aria-label="Play">${ICON_PLAY}</button>
          <span class="lt-player__time" id="ltTime">0:00 / 0:00</span>
          <input type="range" class="lt-player__seek" id="ltSeek" min="0" max="1000" value="0" aria-label="Position in the recording">
          <span class="lt-player__vol">${ICON_VOLUME}
            <input type="range" id="ltVolume" min="0" max="1" step="0.05" value="${LT.audio.el.volume}" aria-label="Volume">
          </span>
        </div>
        <div class="lt-player__tools">
          <button type="button" class="lt-chip" data-skip="-10" aria-label="Back 10 seconds">−10s</button>
          <button type="button" class="lt-chip" data-skip="10" aria-label="Forward 10 seconds">+10s</button>
          <select class="lt-chip" id="ltRate" aria-label="Playback speed">
            ${[0.75, 1, 1.25, 1.5].map(r => `<option value="${r}"${r === rate ? ' selected' : ''}>${r}x</option>`).join('')}
          </select>
        </div>
        <p class="lt-player__msg" id="ltAudioMsg" role="status">${part.audio_url ? '' : 'No recording for this part.'}</p>
      </div>`;
  }

  function mockPlayerHtml(part) {
    const playing = parts()[LT.section];
    const isPlaying = LT.phase === 'section' && playing && String(playing.part_number) === String(part.part_number);
    let status;
    if (LT.phase === 'review' || LT.phase === 'submitting') {
      status = 'All recordings have finished. Check your answers.';
    } else if (isPlaying) {
      status = 'The recording plays once, as in the real test. Answer while you listen.';
    } else {
      status = `Now playing: Part ${esc(playing ? playing.part_number : '')}. You can answer here and go back when you are ready.`;
    }
    const label = LT.phase === 'section' ? `Playing · Part ${esc(playing ? playing.part_number : '')}` : 'Finished';
    return `
      <div class="lt-player is-mock" id="ltPlayer">
        <div class="lt-player__bar">
          <span class="lt-player__live${LT.phase === 'section' ? ' is-on' : ''}" aria-hidden="true"></span>
          <span class="lt-player__state">${label}</span>
          <span class="lt-player__time" id="ltTime">0:00 / 0:00</span>
          <span class="lt-player__track" role="progressbar" aria-label="Recording progress"
                aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span class="lt-player__fill" id="ltFill"></span></span>
          <span class="lt-player__vol">${ICON_VOLUME}
            <input type="range" id="ltVolume" min="0" max="1" step="0.05" value="${LT.audio.el.volume}" aria-label="Volume">
          </span>
        </div>
        <p class="lt-player__note">${status}</p>
        <p class="lt-player__msg" id="ltAudioMsg" role="status"></p>
      </div>`;
  }

  function setAudioMessage(text) {
    const msg = $('ltAudioMsg');
    if (msg) msg.textContent = text;
  }

  function updatePlayer() {
    if (!LT.audio) return;
    const d = LT.audio.duration;
    const mockDone = LT.mode === 'mock' && !LT.reviewing && LT.phase !== 'section';
    const t = mockDone ? d : LT.audio.currentTime;
    const time = $('ltTime');
    const seek = $('ltSeek');
    const play = $('ltPlay');
    if (play) {
      const paused = LT.audio.paused;
      play.innerHTML = paused ? ICON_PLAY : ICON_PAUSE;
      play.setAttribute('aria-label', paused ? 'Play' : 'Pause');
    }
    if (seek && seek.dataset.dragging) return;
    if (time) time.textContent = `${short(t)} / ${short(d)}`;
    if (seek && d) seek.value = String(Math.round(t / d * 1000));
    const fill = $('ltFill');
    if (fill) {
      // Mock: a part other than the one playing shows no progress
      const playing = parts()[LT.section];
      const here = playing && String(playing.part_number) === String(LT.viewPart);
      const pct = mockDone ? 100 : (here && d ? Math.min(100, t / d * 100) : 0);
      fill.style.width = pct + '%';
      fill.parentElement.setAttribute('aria-valuenow', String(Math.round(pct)));
      if (time && !here && !mockDone) time.textContent = '';
    }
  }

  function short(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
  }

  function wireLeft() {
    const left = $('ltLeft');
    left.addEventListener('click', e => {
      if (e.target.closest('#ltPlay')) { LT.audio.toggle(); return; }
      const skip = e.target.closest('[data-skip]');
      if (skip) { LT.audio.skip(Number(skip.dataset.skip)); return; }
      const head = e.target.closest('#ltScriptHead');
      if (head) {
        LT.scriptOpen = !LT.scriptOpen;
        head.setAttribute('aria-expanded', String(LT.scriptOpen));
        $('ltScript').hidden = !LT.scriptOpen;
        highlightSegment(LT.audio.currentTime, true);
        return;
      }
      const seg = e.target.closest('.lt-seg');
      if (seg) { LT.audio.seek(Number(seg.dataset.start)); LT.audio.play(); return; }
      const mark = e.target.closest('mark[data-q]');
      if (mark) LT.shell.goTo(Number(mark.dataset.q));
    });
    left.addEventListener('input', e => {
      if (e.target.id === 'ltVolume') LT.audio.setVolume(Number(e.target.value));
      if (e.target.id === 'ltSeek') {
        e.target.dataset.dragging = '1';
        const d = LT.audio.duration;
        const time = $('ltTime');
        if (time && d) time.textContent = `${short(e.target.value / 1000 * d)} / ${short(d)}`;
      }
    });
    left.addEventListener('change', e => {
      if (e.target.id === 'ltSeek') {
        delete e.target.dataset.dragging;
        LT.audio.seek(e.target.value / 1000 * LT.audio.duration);
      }
      if (e.target.id === 'ltRate') LT.audio.setRate(Number(e.target.value));
    });
  }

  /* Practice Audioscript: sentences grouped by speaker; click one to play from there. */
  function practiceScriptHtml(part) {
    const segs = (LT.test.has_transcript && part.transcript_segments) || [];
    if (!segs.length) return '';
    let html = '';
    let speaker = null;
    segs.forEach((s, i) => {
      if (i === 0 || (s.speaker && s.speaker !== speaker)) {
        if (i) html += '</p>';
        html += '<p>' + (s.speaker ? `<strong>${esc(s.speaker)}:</strong> ` : '');
        speaker = s.speaker || speaker;
      }
      html += `<span class="lt-seg" data-i="${i}" data-start="${Number(s.start) || 0}">${esc(s.text)}</span> `;
    });
    html += '</p>';
    return `
      <section class="lt-script">
        <button type="button" class="lt-script__head" id="ltScriptHead" aria-expanded="${LT.scriptOpen}" aria-controls="ltScript">
          <span>Audioscript</span>
          <svg class="lt-script__chev" aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m6 9 6 6 6-6"/></svg>
        </button>
        <div class="lt-script__body" id="ltScript"${LT.scriptOpen ? '' : ' hidden'}>${html}</div>
      </section>`;
  }

  function highlightSegment(t, force) {
    const box = $('ltScript');
    if (!box || LT.reviewing) return;
    const part = partByKey(LT.viewPart);
    const segs = (part && part.transcript_segments) || [];
    let idx = -1;
    for (let i = 0; i < segs.length; i++) {
      if (Number(segs[i].start) <= t) idx = i; else break;
    }
    if (idx === LT.activeSeg && !force) return;
    box.querySelectorAll('.lt-seg.is-active').forEach(el => el.classList.remove('is-active'));
    LT.activeSeg = idx;
    const el = idx >= 0 ? box.querySelector(`.lt-seg[data-i="${idx}"]`) : null;
    if (!el) return;
    el.classList.add('is-active');
    if (LT.scriptOpen && !LT.audio.paused) {
      const pane = $('tsLeft');
      const r = el.getBoundingClientRect(), b = pane.getBoundingClientRect();
      if (r.top < b.top || r.bottom > b.bottom - 40) pane.scrollTop += r.top - b.top - pane.clientHeight / 3;
    }
  }

  /* ── Right pane: question groups (Reading markup) ─────── */
  function groupTitle(group) {
    const nums = (group.questions || []).flatMap(qNumbers);
    if (!nums.length) return '';
    const lo = Math.min(...nums), hi = Math.max(...nums);
    if (lo === hi) return `Question ${lo}`;
    if (group.type === 'mcq_multiple' && hi - lo === 1) return `Questions ${lo} and ${hi}`;
    return `Questions ${lo}–${hi}`;
  }

  // Bold the exam's key words: "ONE WORD AND/OR A NUMBER", "TWO", "A–E", "A, B or C".
  function emphasise(text) {
    return esc(text)
      .replace(/\b[A-Z]{2,}(?:\/[A-Z]{2,})*(?:\s+(?:[A-Z]{2,}(?:\/[A-Z]{2,})*|A(?=\s+[A-Z]{2,})))*\b/g, '<strong>$&</strong>')
      .replace(/\b[A-Z]\s*[–-]\s*[A-Z]\b/g, '<strong>$&</strong>')
      .replace(/\b[A-Z](?:,\s*[A-Z])*,?\s+or\s+[A-Z]\b/g, '<strong>$&</strong>');
  }

  function instructionsHtml(group) {
    const lines = String(group.instructions || '').split(/\n+/).map(s => s.trim()).filter(Boolean);
    if (group.constraint) lines.push(String(group.constraint).trim());
    return lines.map(l => `<p>${emphasise(l)}</p>`).join('');
  }

  function renderQuestions(part) {
    const box = $('ltQuestions');
    const groups = groupsOf(part);
    if (!groups.length) {
      box.innerHTML = '<p class="ts-loading">No questions for this part.</p>';
      return;
    }
    box.innerHTML = groups.map(g => `
      <div class="question-section" data-group-type="${esc(g.type || '')}">
        <h2 class="question-section-title">${groupTitle(g)}</h2>
        <div class="question-section-instruction">${instructionsHtml(g)}</div>
        <div class="question-group-body">${groupBody(g)}</div>
      </div>`).join('');
    restoreAnswers(box);
  }

  function groupBody(group) {
    switch (group.type) {
      case 'mcq_single': return radioHtml(group);
      case 'mcq_multiple': return checkboxHtml(group);
      case 'matching_information': return matchingHtml(group);
      case 'map_labelling': return mapHtml(group);
      default: return completionHtml(group);
    }
  }

  function blank(n) {
    return `<span class="blank-wrap" id="q-${n}"><span class="blank-num">${n}</span>`
      + `<input type="text" class="completion-input" data-qnum="${n}" autocomplete="off" spellcheck="false" `
      + `placeholder="${n}" aria-label="Question ${n}"></span>`;
  }

  // form, note and sentence completion: [[N]] in the context becomes a box
  function completionHtml(group) {
    const ctx = String(group.context_html || '');
    if (ctx.trim()) {
      const html = ctx.replace(/\[\[(\d+)\]\]/g, (_, n) => blank(n));
      return /<table/i.test(ctx)
        ? `<div class="table-completion-wrapper">${html}</div>`
        : `<div class="completion-context-box">${html}</div>`;
    }
    return (group.questions || []).map(q => `
      <div class="question-item" id="q-${q.number}">
        <div class="question-text-inline">
          <span class="question-number">${q.number}</span>
          <span class="question-stem">${esc(q.text || '')}</span>
        </div>
        <div class="short-answer-input-row">
          <input type="text" class="completion-input" data-qnum="${q.number}" autocomplete="off"
                 spellcheck="false" placeholder="${q.number}" aria-label="Question ${q.number}">
        </div>
      </div>`).join('');
  }

  function radioHtml(group) {
    return (group.questions || []).map(q => {
      const opts = (q.options || []).map(o => {
        const id = `q_${q.number}_${String(o.letter).toLowerCase()}`;
        return `
          <div class="radio-option">
            <input type="radio" id="${id}" name="q_${q.number}" value="${esc(o.letter)}" data-qnum="${q.number}">
            <label for="${id}" class="option-label">
              <span class="option-letter">${esc(o.letter)}</span>
              <span class="option-text">${esc(o.text)}</span>
            </label>
          </div>`;
      }).join('');
      return `
        <div class="question-item" id="q-${q.number}">
          <div class="question-text-inline">
            <span class="question-number">${q.number}</span>
            <span class="question-stem">${esc(q.text || '')}</span>
          </div>
          <div class="radio-group" role="radiogroup" aria-label="Question ${q.number}">${opts}</div>
        </div>`;
    }).join('');
  }

  // Choose TWO: one list of checkboxes answers two numbers
  function checkboxHtml(group) {
    return (group.questions || []).map(q => {
      const nums = qNumbers(q);
      const max = Number(group.limit) || nums.length || 2;
      const gid = `g${nums[0]}`;
      const badges = nums.map(n => `<span class="question-number" id="q-${n}">${n}</span>`).join('');
      const opts = (q.options || []).map(o => {
        const id = `q_${nums[0]}_${String(o.letter).toLowerCase()}`;
        return `
          <div class="checkbox-option">
            <label for="${id}" class="option-label">
              <span class="option-letter">${esc(o.letter)}</span>
              <input type="checkbox" id="${id}" value="${esc(o.letter)}" data-qnums="${nums.join(',')}"
                     data-max="${max}" data-groupid="${gid}">
              <span class="option-text">${esc(o.text)}</span>
            </label>
          </div>`;
      }).join('');
      return `
        <div class="question-item mcq-choose-group">
          <div class="question-text-inline">${badges}<span class="question-stem">${esc(q.text || '')}</span></div>
          <div class="checkbox-group">${opts}</div>
        </div>`;
    }).join('');
  }

  function letterSelect(n, letters) {
    return `<select class="select-answer select-inline" data-qnum="${n}" aria-label="Question ${n}">
        <option value=""></option>${letters.map(l => `<option value="${esc(l)}">${esc(l)}</option>`).join('')}
      </select>`;
  }

  function inlineRows(group, letters) {
    return (group.questions || []).map(q => `
      <div class="question-item" id="q-${q.number}">
        <div class="question-text-inline matching-inline-row">
          <span class="question-number">${q.number}</span>
          <span class="question-stem">${esc(q.text || '')} ${letterSelect(q.number, letters)}</span>
        </div>
      </div>`).join('');
  }

  function matchingHtml(group) {
    const pool = group.option_pool || [];
    const rows = pool.map(o => `<div class="named-list-row"><span class="named-list-key">${esc(o.letter)}</span>`
      + `<span class="named-list-text">${esc(o.text)}</span></div>`).join('');
    const box = pool.some(o => o.text) ? `<div class="named-list-box">${rows}</div>` : '';
    return box + inlineRows(group, pool.map(o => o.letter));
  }

  function letterRange(range) {
    const [a, b] = (range || ['A', 'I']).map(s => String(s).toUpperCase().charCodeAt(0));
    const out = [];
    for (let c = a; c <= b; c++) out.push(String.fromCharCode(c));
    return out;
  }

  function mapHtml(group) {
    const img = group.image_url
      ? `<div class="diagram-image-wrapper"><img src="${esc(group.image_url)}" alt="Map" class="diagram-image"></div>`
      : '';
    return img + inlineRows(group, letterRange(group.option_range));
  }

  /* ── Answers ──────────────────────────────────────────── */
  function setAnswer(n, value) {
    if (LT.submitted) return;
    LT.answers[String(n)] = value;
    LT.shell.setAnswered(n, isAnswered(Number(n)));
    LT.shell.saveSoon();
  }

  function wireQuestions() {
    const box = $('ltQuestions');
    const onEdit = e => {
      const el = e.target;
      if (el.matches('input[type="text"][data-qnum], select[data-qnum]')) {
        const v = el.value.trim();
        el.classList.toggle('is-filled', v !== '');
        setAnswer(el.dataset.qnum, v);
      } else if (el.matches('input[type="radio"][data-qnum]') && e.type === 'change') {
        setAnswer(el.dataset.qnum, el.value);
      } else if (el.matches('input[type="checkbox"][data-qnums]') && e.type === 'change') {
        onChoose(el);
      }
    };
    box.addEventListener('input', onEdit);
    box.addEventListener('change', onEdit);
  }

  function chooseBoxes(el) {
    return [...$('ltQuestions').querySelectorAll(`input[type="checkbox"][data-groupid="${el.dataset.groupid}"]`)];
  }

  function applyChooseLimit(boxes) {
    const max = Number(boxes[0].dataset.max) || 2;
    const count = boxes.filter(b => b.checked).length;
    boxes.forEach(b => {
      const off = !b.checked && count >= max;
      b.disabled = off || LT.submitted;
      const row = b.closest('.checkbox-option');
      if (row) row.classList.toggle('checkbox-disabled', off);
    });
  }

  function onChoose(el) {
    const boxes = chooseBoxes(el);
    const max = Number(el.dataset.max) || 2;
    if (boxes.filter(b => b.checked).length > max) el.checked = false;
    applyChooseLimit(boxes);
    const nums = el.dataset.qnums.split(',').map(Number);
    LT.answers[String(nums[0])] = boxes.filter(b => b.checked).map(b => b.value).sort();
    nums.forEach(n => LT.shell.setAnswered(n, isAnswered(n)));
    LT.shell.saveSoon();
  }

  function restoreAnswers(box) {
    const a = LT.answers;
    box.querySelectorAll('input[type="text"][data-qnum], select[data-qnum]').forEach(el => {
      const v = a[el.dataset.qnum];
      if (hasValue(v)) el.value = v;
      el.classList.toggle('is-filled', hasValue(v));
    });
    box.querySelectorAll('input[type="radio"][data-qnum]').forEach(el => {
      el.checked = String(a[el.dataset.qnum] == null ? '' : a[el.dataset.qnum]) === el.value;
    });
    const seen = new Set();
    box.querySelectorAll('input[type="checkbox"][data-qnums]').forEach(el => {
      if (seen.has(el.dataset.groupid)) return;
      seen.add(el.dataset.groupid);
      const first = el.dataset.qnums.split(',')[0];
      const picked = new Set(Array.isArray(a[first]) ? a[first] : []);
      const boxes = chooseBoxes(el);
      boxes.forEach(b => { b.checked = picked.has(b.value); });
      applyChooseLimit(boxes);
    });
  }

  /* ── Submit ───────────────────────────────────────────── */
  async function askSubmit() {
    if (LT.submitted || LT.reviewing) return;
    const note = LT.mode === 'mock' && LT.phase === 'section'
      ? 'The recording will stop, and it can’t be played again.' : '';
    if (await LT.shell.confirmSubmit({ noun: 'test', note })) submit();
  }

  function timeTaken() {
    return LT.mode === 'practice'
      ? LT.shell.elapsed()
      : Math.max(0, Math.floor((Date.now() - LT.startedAt) / 1000));
  }

  async function submit({ timeUp = false } = {}) {
    if (LT.submitted) return;
    LT.submitted = true;
    const shell = LT.shell;
    shell.save(); // keep the latest answers if the request fails
    LT.audio.lock(false);
    LT.audio.pause();
    const primary = $('tsPrimary');
    if (primary) { primary.disabled = true; primary.textContent = 'Submitting…'; }

    try {
      const res = await fetch(`/api/listening/tests/${encodeURIComponent(LT.test.slug)}/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          answers: LT.answers,
          time_taken: timeTaken(),
          mode: LT.mode,
          restart_count: LT.mode === 'mock' ? LT.restartCount : 0,
        }),
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.error || 'Unknown error');

      clearInterval(LT.tickId);
      window.removeEventListener('beforeunload', guardUnload);
      shell.finish(); // the draft is no longer needed
      LT.phase = null;
      LT.results = data.results || [];
      LT.resultMap = {};
      LT.results.forEach(r => { LT.resultMap[r.number] = r; });
      LT.transcripts = data.transcripts || {};
      LT.band = data.band_score || 0;
      showScore(data, timeUp);
    } catch (err) {
      LT.submitted = false;
      if (primary) { primary.disabled = false; primary.textContent = 'Submit test'; }
      if (LT.mode === 'mock' && LT.phase !== 'section') {
        // Try again by itself in 30 seconds
        LT.phase = 'review';
        LT.reviewEndsAt = Date.now() + 30000;
      }
      const again = await shell.dialog({
        title: 'Your answers were not submitted',
        body: `<p>${esc(err.message || 'Network error')}. Your answers are still saved on this device.</p>`
          + (LT.mode === 'mock' && LT.phase === 'review' ? '<p>We will try again in 30 seconds.</p>' : ''),
        actions: [{ label: 'Try again', value: 'retry', kind: 'primary' }],
      });
      if (again === 'retry') submit({ timeUp });
    }
  }

  async function showScore(result, timeUp) {
    const { score, total } = result;
    const t = result.time_taken || 0;
    const pct = Math.round((score / (total || 1)) * 100);
    const v = await LT.shell.dialog({
      title: timeUp ? 'Time’s up: your test is submitted' : 'Test submitted',
      body: `
        <div class="ts-score">
          <span class="ts-score__band">${(LT.band || 0).toFixed(1)}</span>
          <span class="ts-score__label">Listening band${LT.mode === 'mock' ? ' · mock test' : ''}</span>
        </div>
        <ul class="ts-summary">
          <li><b>${score}/${total}</b><span>correct</span></li>
          <li><b>${pct}%</b><span>score</span></li>
          <li><b>${Math.floor(t / 60)}m ${t % 60}s</b><span>time taken</span></li>
        </ul>`,
      actions: [
        { label: 'Back to tests', value: 'exit', kind: 'outline' },
        { label: 'Review answers', value: 'review', kind: 'primary' },
      ],
    });
    if (v === 'exit') LT.shell.leave();
    else enterReview();
  }

  /* ── Review ───────────────────────────────────────────── */
  function enterReview() {
    if (!LT.results) return;
    const shell = LT.shell;
    LT.reviewing = true;
    LT.mode === 'mock' && $('testShell').classList.remove('is-mock');
    LT.audio.lock(false);
    LT.audioPart = null; // reload the shown part's recording, paused

    const correct = LT.results.filter(r => r.is_correct).length;
    const timer = $('tsTimerBox');
    if (timer) {
      timer.classList.remove('is-low', 'is-over');
      timer.classList.add('is-band');
      timer.innerHTML = `Band <b>${(LT.band || 0).toFixed(1)}</b>`;
    }
    const primary = $('tsPrimary');
    if (primary) {
      const fresh = primary.cloneNode(false); // drops the Submit handler
      fresh.disabled = false;
      fresh.textContent = 'Back to tests';
      fresh.addEventListener('click', () => shell.leave());
      primary.replaceWith(fresh);
    }
    const end = document.querySelector('.ts-bottom__end');
    if (end) end.innerHTML = `<span class="ts-review-stats"><b>${correct}</b> of ${LT.results.length} correct</span>`;

    shell.showResults(LT.resultMap, {
      onPart: key => showPart(key),
      focusQuestion: n => {
        const card = document.getElementById(`rs-review-card-${n}`);
        if (card) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
        const mark = $('ltLeft').querySelector(`mark[data-q="${n}"]`);
        if (mark) mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
      },
    });
  }

  // Marked transcript: {{words}}[[N]] shows where answer N is heard.
  function reviewScriptHtml(part) {
    const raw = LT.transcripts[String(part.part_number)];
    if (!raw) return '<p class="lt-script__none">There is no audioscript for this part.</p>';
    const map = LT.resultMap || {};
    let html = '';
    let last = 0;
    const re = /\{\{([\s\S]*?)\}\}\[\[(\d+)\]\]/g;
    let m;
    while ((m = re.exec(raw)) !== null) {
      html += esc(raw.slice(last, m.index));
      const n = Number(m[2]);
      const ok = map[n] && map[n].is_correct;
      html += `<mark class="rs-loc-highlight ${ok ? 'correct' : 'wrong'}" data-q="${n}" title="Question ${n}">`
        + `${esc(m[1])} <span class="rs-loc-badge">${n}</span></mark>`;
      last = re.lastIndex;
    }
    html += esc(raw.slice(last));

    const paras = html.split(/\n\s*\n/).map(s => s.trim()).filter(Boolean);
    const body = paras.map((p, i) => {
      const sp = /^([A-Z][A-Z0-9 .’'&#;-]{0,40}):\s+/.exec(p);
      if (sp) return `<p><strong>${sp[1]}:</strong> ${p.slice(sp[0].length).replace(/\n/g, '<br>')}</p>`;
      if (i === 0 && p.length < 90 && !/[.?!]$/.test(p)) return `<h3 class="lt-script__title">${p}</h3>`;
      return `<p>${p.replace(/\n/g, '<br>')}</p>`;
    }).join('');
    return `
      <section class="lt-script is-review">
        <h3 class="lt-script__label">Audioscript</h3>
        <div class="lt-script__body">${body}</div>
      </section>`;
  }

  function letters(v) {
    const list = Array.isArray(v) ? v : String(v == null ? '' : v).split(/[,|/\s]+/);
    return list.map(x => String(x == null ? '' : x).trim().toUpperCase()).filter(Boolean);
  }

  function optionText(q, letter) {
    const o = (q.options || []).find(x => String(x.letter).toUpperCase() === String(letter).toUpperCase());
    return o ? `${o.letter}. ${o.text}` : String(letter || '');
  }

  function renderReviewQuestions(part) {
    const map = LT.resultMap || {};
    const box = $('ltQuestions');
    box.innerHTML = groupsOf(part).map(group => {
      const head = `<h2 class="question-section-title">${groupTitle(group)}</h2>
        <div class="rs-review-instructions question-section-instruction">${instructionsHtml(group)}</div>`;
      const ctx = String(group.context_html || '');
      if (['form_completion', 'note_completion', 'sentence_completion'].includes(group.type) && ctx.trim()) {
        const html = ctx.replace(/\[\[(\d+)\]\]/g, (_, n) => {
          const r = map[Number(n)];
          if (!r) return `<span class="rs-review-blank-empty">(${n})</span>`;
          const ok = r.is_correct;
          return `<span class="rs-review-blank ${ok ? 'correct' : 'wrong'}" id="rs-review-card-${n}">`
            + `<span class="rs-review-qbubble ${ok ? 'correct' : 'wrong'}">${n}</span>`
            + (ok ? '' : '<span class="rs-wrong-x" aria-label="incorrect">✕</span>')
            + `<span class="rs-review-blank-answer">${esc(r.user_answer || '—')}</span></span>`
            + (ok ? '' : `<span class="rs-review-correct-inline">Answer: <em>${esc(r.correct_answer || '')}</em></span>`);
        });
        const wrapped = /<table/i.test(ctx)
          ? `<div class="table-completion-wrapper">${html}</div>`
          : `<div class="rs-review-context completion-context-box">${html}</div>`;
        return `<div class="rs-review-group">${head}${wrapped}</div>`;
      }
      const cards = (group.questions || []).map(q => reviewCard(group, q, map)).join('');
      const img = group.type === 'map_labelling' && group.image_url
        ? `<div class="diagram-image-wrapper"><img src="${esc(group.image_url)}" alt="Map" class="diagram-image"></div>` : '';
      return `<div class="rs-review-group">${head}${img}${cards}</div>`;
    }).join('');
  }

  function reviewCard(group, q, map) {
    const nums = qNumbers(q);
    const rows = nums.map(n => map[n]).filter(Boolean);
    const choice = group.type === 'mcq_single' || group.type === 'mcq_multiple';
    const anchors = nums.slice(1).map(n => `<span id="rs-review-card-${n}"></span>`).join('');
    const bubbles = nums.map(n => {
      const ok = map[n] && map[n].is_correct;
      return `<span class="rs-review-q-num ${ok ? 'correct' : 'wrong'}">${n}</span>`;
    }).join(' ');
    const allOk = rows.length && rows.every(r => r.is_correct);
    const marker = `<span class="rs-review-marker ${allOk ? 'correct' : 'wrong'}">${allOk ? '✓' : '✕'}</span>`;

    let correct, mine;
    if (group.type === 'mcq_multiple') {
      correct = rows.map(r => r.correct_answer).filter(Boolean);
      mine = letters(LT.answers[String(nums[0])]);
    } else {
      const r = rows[0] || {};
      correct = letters(r.correct_answer).length && choice ? letters(r.correct_answer) : [r.correct_answer || ''];
      mine = r.user_answer ? [r.user_answer] : [];
    }
    const show = v => (choice ? optionText(q, v) : (group.option_pool || []).length
      ? optionText({ options: group.option_pool }, v) : String(v));
    const answerLine = `Answer: <em>${correct.map(v => esc(show(v))).join(' · ')}</em>`;
    const yours = !allOk ? ` <span class="rs-review-your-ans">(You: ${mine.length ? mine.map(v => esc(show(v))).join(' · ') : 'no answer'})</span>` : '';

    return `
      <div class="rs-review-q-card" id="rs-review-card-${nums[0]}">
        <span class="rs-review-q-nums">${anchors}${bubbles}</span>${marker}
        <span class="rs-review-q-stem">${esc(q.text || '')}</span>
        <span class="rs-review-correct-inline">${answerLine}${yours}</span>
      </div>`;
  }

  boot();
})();
