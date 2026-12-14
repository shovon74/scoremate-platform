/* ═══════════════════════════════════════════════════════════
   listening_renderer.js
   IELTS Listening Test — Student Player
   Steps 3.4 – 3.8 of Phase 3
   ═══════════════════════════════════════════════════════════ */

/* ── State ───────────────────────────────────────────────── */
const LT = {
  test:           null,   // full test object from API
  slug:           null,
  activePart:     1,      // 1-4
  answers:        {},     // { "1": "Kings", "11": ["B","C"] }
  startTime:      null,
  timerInterval:  null,
  timeLimit:      30,     // minutes
  submitted:      false,
  _results:       null,   // per-question results after submit
  _transcripts:   null,   // {"1": "Part 1 transcript text", ...}

  // ── Modes (listening v2) ──
  mode:           null,   // 'practice' | 'mock'; null on the start screen
  audio:          null,   // LTAudio instance
  section:        0,      // Mock: index into parts of the section now playing
  phase:          null,   // Mock: 'section' | 'review' | 'submitting'
  restartCount:   0,      // Mock: sections restarted because the page was reloaded
  sectionStartedAt: 0,    // Mock: wall-clock ms when the current section's audio began
  reviewEndsAt:   0,      // Mock: wall-clock ms when the 2-minute review ends
  transcriptOpen: false,  // Practice: audioscript panel expanded
  _multiOwner:    {},     // Choose-N: { 22: {key: 21, idx: 1}, 21: {key: 21, idx: 0} }
  _template:      null,   // pristine #listeningTestSection HTML (review mode replaces it)
};

const LT_REVIEW_SECONDS = 120;   // Mock: review time after the last section
const LT_STALL_GRACE    = 20;    // Mock: seconds past a section's length before forcing it to end

/* ── Helpers ─────────────────────────────────────────────── */
function _esc(str) {
  const d = document.createElement('div');
  d.textContent = str;
  return d.innerHTML;
}

function _fmt(seconds) {
  const m = Math.floor(Math.abs(seconds) / 60);
  const s = Math.abs(seconds) % 60;
  const sign = seconds < 0 ? '-' : '';
  return `${sign}${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function _qRangeForPart(partNum) {
  const part = (LT.test?.data?.parts || []).find(p => p.part_number === partNum);
  if (!part) return '';
  const nums = [];
  for (const g of (part.question_groups || [])) {
    for (const q of (g.questions || [])) nums.push(q.number);
  }
  if (!nums.length) return '';
  nums.sort((a, b) => a - b);
  return `Q${nums[0]}–${nums[nums.length - 1]}`;
}

/* Question numbers a question object covers: [21, 22] for Choose TWO, else [n]. */
function _qNumbers(q) {
  return Array.isArray(q.numbers) && q.numbers.length ? q.numbers.map(Number) : [Number(q.number)];
}

function _allQuestionNumbers() {
  const nums = [];
  for (const part of (LT.test?.data?.parts || [])) {
    for (const g of (part.question_groups || [])) {
      for (const q of (g.questions || [])) nums.push(..._qNumbers(q));
    }
  }
  return nums.sort((a, b) => a - b);
}

/* Map every number of a Choose-N question to the answer key it is stored under. */
function _buildMultiOwner() {
  LT._multiOwner = {};
  for (const part of (LT.test?.data?.parts || [])) {
    for (const g of (part.question_groups || [])) {
      for (const q of (g.questions || [])) {
        const nums = _qNumbers(q);
        if (nums.length > 1) nums.forEach((n, idx) => { LT._multiOwner[n] = { key: Number(q.number), idx }; });
      }
    }
  }
}

/* A Choose-TWO bubble i counts as answered once at least i+1 letters are picked. */
function _isAnswered(n) {
  const owner = LT._multiOwner[n];
  if (owner) {
    const picked = LT.answers[owner.key];
    return Array.isArray(picked) && picked.length > owner.idx;
  }
  const ans = LT.answers[n];
  return Array.isArray(ans) ? ans.length > 0 : !!ans;
}

function _partIndexOf(partNum) {
  return (LT.test?.data?.parts || []).findIndex(p => p.part_number === partNum);
}

/* ═══════════════════════════════════════════════════════════
   STEP 3.4 — Boot: fetch test from API
   ═══════════════════════════════════════════════════════════ */
window.initListeningTest = async function (slug) {
  const section = document.getElementById('listeningTestSection');
  if (!section) return;

  // Review mode replaces the section's HTML; always start from the original.
  if (LT._template === null) LT._template = section.innerHTML;
  else window._cleanupListeningTest();   // stops a previous test's audio and timers

  // Show section (spinner)
  section.className = 'lt-active lt-start';
  document.getElementById('lt-questions-panel').innerHTML =
    '<div style="padding:48px;text-align:center;color:var(--text-muted)">Loading test…</div>';

  LT.slug      = slug;
  LT.answers   = {};
  LT.submitted = false;
  LT.activePart = 1;
  LT.mode      = null;
  LT.phase     = null;

  try {
    const res  = await fetch(`/api/listening/tests/${slug}`);
    const data = await res.json();
    if (!data.success) throw new Error(data.error || 'Not found');

    LT.test      = data.test;
    LT.timeLimit = data.test.time_limit || 30;
    _buildMultiOwner();

    document.getElementById('lt-test-title').textContent = LT.test.title;
    _renderStartScreen();

  } catch (err) {
    document.getElementById('lt-questions-panel').innerHTML =
      `<div style="padding:48px;text-align:center;color:#dc2626">Failed to load test: ${_esc(err.message)}</div>`;
  }
};

/* ═══════════════════════════════════════════════════════════
   v2 — Start screen: choose Practice or Mock (or resume a draft)
   ═══════════════════════════════════════════════════════════ */
function _renderStartScreen() {
  const panel = document.getElementById('lt-questions-panel');
  if (!panel) return;
  const parts = LT.test?.data?.parts || [];
  const practiceDraft = window.LTSession.load(LT.slug, 'practice');
  const mockDraft     = window.LTSession.load(LT.slug, 'mock');
  const countAnswered = d => Object.values(d.answers || {})
    .filter(a => Array.isArray(a) ? a.length : !!a).length;

  const mockResumeNote = d => {
    if (d.phase === 'review') return 'Your 2-minute review restarts from the beginning.';
    const p = parts[d.section || 0];
    return `Part ${p ? p.part_number : (d.section || 0) + 1} restarts from the beginning.`;
  };

  const card = (mode, title, lines, draft, note) => `
    <div class="lt-mode-card" data-mode="${mode}">
      <h3>${title}</h3>
      <ul>${lines.map(l => `<li>${l}</li>`).join('')}</ul>
      ${draft ? `
        <p class="lt-mode-resume">Saved progress: ${countAnswered(draft)} answered. ${note ? _esc(note) : ''}</p>
        <div class="lt-mode-actions">
          <button class="lt-mode-btn primary" data-action="resume">Continue</button>
          <button class="lt-mode-btn" data-action="new">Start over</button>
        </div>` : `
        <div class="lt-mode-actions">
          <button class="lt-mode-btn primary" data-action="new">Start ${mode === 'mock' ? 'Mock Test' : 'Practice'}</button>
        </div>`}
    </div>`;

  panel.innerHTML = `
    <div class="lt-start-wrap">
      <h2 class="lt-start-title">${_esc(LT.test.title)}</h2>
      <p class="lt-start-sub">${parts.length} parts · ${_allQuestionNumbers().length} questions · choose how you want to take this test</p>
      <div class="lt-mode-grid">
        ${card('practice', 'Practice', [
          'Play, pause, rewind or skip 10 seconds, and change the speed',
          'Move freely between parts',
          LT.test.has_transcript ? 'Audioscript available while you listen' : 'No audioscript for this test',
          `${LT.timeLimit}-minute timer that keeps counting into overtime`,
        ], practiceDraft, '')}
        ${card('mock', 'Mock Test (exam conditions)', [
          'Each part’s recording plays once, with no pause or rewind',
          'Moves to the next part automatically when the recording ends',
          'You can go back and change answers, but audio never replays',
          `${LT_REVIEW_SECONDS / 60} minutes to check your answers, then it submits itself`,
        ], mockDraft, mockDraft ? mockResumeNote(mockDraft) : '')}
      </div>
      <p class="lt-start-foot">Answers are saved in this browser as you go. Use headphones for the best experience.</p>
    </div>`;

  panel.querySelectorAll('.lt-mode-card').forEach(cardEl => {
    cardEl.querySelectorAll('.lt-mode-btn').forEach(btn => {
      btn.addEventListener('click', () => _startMode(cardEl.dataset.mode, btn.dataset.action === 'resume'));
    });
  });
}

function _startMode(mode, resume) {
  const section = document.getElementById('listeningTestSection');
  const draft = resume ? window.LTSession.load(LT.slug, mode) : null;
  if (!resume) window.LTSession.clear(LT.slug, mode);

  LT.mode       = mode;
  LT.answers    = (draft && draft.answers) || {};
  LT.startTime  = (draft && draft.startedAt) || Date.now();
  LT.restartCount = 0;
  LT.transcriptOpen = false;
  section.classList.remove('lt-start');
  section.classList.add(`lt-mode-${mode}`);

  _initAudio();
  _renderPartTabs();
  _renderPalette();

  if (mode === 'practice') {
    const parts = LT.test?.data?.parts || [];
    const saved = draft && parts.find(p => p.part_number === draft.activePart);
    _ltSwitchPart(saved ? saved.part_number : (parts[0]?.part_number || 1));
    _startPracticeTimer();
    _saveDraft();
  } else {
    window.addEventListener('beforeunload', _ltBeforeUnload);
    if (draft) {
      LT.restartCount = (draft.restartCount || 0) + 1;   // a reload restarted this section
      if (draft.phase === 'review') _startMockReview();
      else _startMockSection(draft.section || 0);
    } else {
      _startMockSection(0);
    }
    _startMockTimer();
  }
}

function _saveDraft() {
  if (!LT.mode || LT.submitted || !LT.slug) return;
  window.LTSession.save(LT.slug, LT.mode, {
    answers:      LT.answers,
    startedAt:    LT.startTime,
    activePart:   LT.activePart,
    section:      LT.section,
    phase:        LT.phase === 'submitting' ? 'review' : LT.phase,
    restartCount: LT.restartCount,
  });
}

function _ltBeforeUnload(e) {
  if (LT.mode === 'mock' && !LT.submitted) {
    e.preventDefault();
    e.returnValue = '';
    return '';
  }
}

/* ── Audio controller wiring (both modes) ───────────────── */
function _initAudio() {
  if (LT.audio) LT.audio.destroy();
  LT.audio = new window.LTAudio();
  LT.audio.on('time', t => {
    if (LT.mode === 'practice') { _updatePracticeAudioUi(); _highlightSegment(t); }
    else _updateMockProgress();
  });
  LT.audio.on('meta', () => { if (LT.mode === 'practice') _updatePracticeAudioUi(); else _updateMockProgress(); });
  LT.audio.on('state', () => { if (LT.mode === 'practice') _updatePracticeAudioUi(); });
  LT.audio.on('ended', () => { if (LT.mode === 'mock' && LT.phase === 'section') _nextMockSection(); });
  LT.audio.on('error', () => {
    const msg = document.getElementById('lt-audio-msg');
    if (msg) msg.textContent = LT.mode === 'mock'
      ? 'Audio could not be loaded. The timer keeps running for this part.'
      : 'Audio could not be loaded for this part.';
  });
}

/* ═══════════════════════════════════════════════════════════
   v2 — Practice mode
   ═══════════════════════════════════════════════════════════ */
function _startPracticeTimer() {
  const el    = document.getElementById('lt-timer');
  const label = document.querySelector('.lt-timer-label');
  if (LT.timerInterval) clearInterval(LT.timerInterval);
  const tick = () => {
    if (LT.submitted) { clearInterval(LT.timerInterval); return; }
    const remaining = LT.timeLimit * 60 - Math.floor((Date.now() - LT.startTime) / 1000);
    if (el) {
      el.textContent = _fmt(remaining);          // goes negative: overtime, no auto-submit
      el.classList.toggle('warning', remaining < 120);
    }
    if (label) label.textContent = remaining < 0 ? 'Overtime' : 'Time Remaining';
  };
  tick();
  LT.timerInterval = setInterval(tick, 1000);
}

function _practiceAudioBar(part) {
  const bar = document.createElement('div');
  bar.className = 'lt-audio-bar lt-player';
  bar.innerHTML = `
    <button class="lt-ap-btn lt-ap-play" id="lt-ap-play" title="Play / pause">▶</button>
    <button class="lt-ap-btn" data-skip="-10" title="Back 10 seconds">−10s</button>
    <button class="lt-ap-btn" data-skip="10" title="Forward 10 seconds">+10s</button>
    <span class="lt-ap-time" id="lt-ap-time">0:00 / 0:00</span>
    <input type="range" class="lt-ap-seek" id="lt-ap-seek" min="0" max="1000" value="0" aria-label="Seek">
    <select class="lt-ap-speed" id="lt-ap-speed" aria-label="Playback speed">
      ${[0.75, 1, 1.25, 1.5].map(r => `<option value="${r}" ${r === 1 ? 'selected' : ''}>${r}x</option>`).join('')}
    </select>
    <input type="range" class="lt-ap-volume" id="lt-ap-volume" min="0" max="1" step="0.05" value="${LT.audio.el.volume}" aria-label="Volume">
    <span class="lt-audio-msg" id="lt-audio-msg">${part.audio_url ? '' : 'No audio uploaded for this part.'}</span>`;

  bar.querySelector('#lt-ap-play').addEventListener('click', () => LT.audio.toggle());
  bar.querySelectorAll('[data-skip]').forEach(b =>
    b.addEventListener('click', () => LT.audio.skip(Number(b.dataset.skip))));
  const seek = bar.querySelector('#lt-ap-seek');
  seek.addEventListener('input', () => {
    seek.dataset.dragging = '1';
    const d = LT.audio.duration;
    const t = document.getElementById('lt-ap-time');
    if (t && d) t.textContent = `${_fmtClock(seek.value / 1000 * d)} / ${_fmtClock(d)}`;
  });
  seek.addEventListener('change', () => {
    delete seek.dataset.dragging;
    LT.audio.seek(seek.value / 1000 * LT.audio.duration);
  });
  const speed = bar.querySelector('#lt-ap-speed');
  speed.value = String(LT.audio.el.playbackRate);
  speed.addEventListener('change', () => LT.audio.setRate(Number(speed.value)));
  bar.querySelector('#lt-ap-volume').addEventListener('input', e => LT.audio.setVolume(Number(e.target.value)));
  return bar;
}

function _practiceTranscriptPanel(part) {
  const segs = (LT.test.has_transcript && part.transcript_segments) || [];
  if (!segs.length) return null;
  const ts = document.createElement('div');
  ts.className = 'lt-ts-panel' + (LT.transcriptOpen ? ' open' : '');
  ts.id = 'lt-ts-panel';
  let lastSpeaker = null;
  ts.innerHTML = segs.map((s, i) => {
    const speaker = s.speaker && s.speaker !== lastSpeaker
      ? `${i ? '</p>' : ''}<p class="lt-ts-turn"><strong>${_esc(s.speaker)}:</strong> ` : (i ? '' : '<p class="lt-ts-turn">');
    lastSpeaker = s.speaker || lastSpeaker;
    return `${speaker}<span class="lt-ts-seg" data-i="${i}" data-start="${Number(s.start) || 0}">${_esc(s.text)}</span> `;
  }).join('') + '</p>';
  ts.addEventListener('click', e => {
    const seg = e.target.closest('.lt-ts-seg');
    if (!seg) return;
    LT.audio.seek(Number(seg.dataset.start));
    LT.audio.play();
  });

  const section = document.createElement('section');
  section.className = 'lt-ts-section';
  const head = document.createElement('button');
  head.type = 'button';
  head.className = 'lt-ts-head';
  head.setAttribute('aria-expanded', String(LT.transcriptOpen));
  head.innerHTML = '<span>Audioscript</span><span class="lt-ts-chevron" aria-hidden="true">⌃</span>';
  head.addEventListener('click', () => {
    LT.transcriptOpen = !LT.transcriptOpen;
    ts.classList.toggle('open', LT.transcriptOpen);
    head.setAttribute('aria-expanded', String(LT.transcriptOpen));
    _highlightSegment(LT.audio.currentTime, true);
  });
  section.appendChild(head);
  section.appendChild(ts);
  return section;
}

function _fmtClock(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
}

function _updatePracticeAudioUi() {
  const play = document.getElementById('lt-ap-play');
  if (play) play.textContent = LT.audio.paused ? '▶' : '❚❚';
  const d = LT.audio.duration, t = LT.audio.currentTime;
  const time = document.getElementById('lt-ap-time');
  const seek = document.getElementById('lt-ap-seek');
  if (seek && seek.dataset.dragging) return;
  if (time) time.textContent = `${_fmtClock(t)} / ${_fmtClock(d)}`;
  if (seek && d) seek.value = String(Math.round(t / d * 1000));
}

let _ltActiveSeg = -1;
function _highlightSegment(t, force) {
  const ts = document.getElementById('lt-ts-panel');
  if (!ts) return;
  const part = (LT.test?.data?.parts || []).find(p => p.part_number === LT.activePart);
  const segs = part?.transcript_segments || [];
  let idx = -1;
  for (let i = 0; i < segs.length; i++) {
    if (Number(segs[i].start) <= t) idx = i; else break;
  }
  if (idx === _ltActiveSeg && !force) return;
  ts.querySelectorAll('.lt-ts-seg.active').forEach(el => el.classList.remove('active'));
  _ltActiveSeg = idx;
  const el = idx >= 0 ? ts.querySelector(`.lt-ts-seg[data-i="${idx}"]`) : null;
  if (!el) return;
  el.classList.add('active');
  if (LT.transcriptOpen) {
    const box = ts.closest('.lt-left') || ts;
    const r = el.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (r.top < b.top || r.bottom > b.bottom - 40) {
      box.scrollTop += r.top - b.top - box.clientHeight / 3;
    }
  }
}

/* ═══════════════════════════════════════════════════════════
   v2 — Mock mode (computer-delivered IELTS rules)
   ═══════════════════════════════════════════════════════════ */
function _startMockSection(i) {
  const parts = LT.test?.data?.parts || [];
  if (i >= parts.length) { _startMockReview(); return; }
  const part = parts[i];
  LT.phase   = 'section';
  LT.section = i;
  _ltSwitchPart(part.part_number);
  LT.audio.lock(true);
  LT.audio.load(part.audio_url, part.audio_duration);
  LT.sectionStartedAt = Date.now();
  LT.audio.play().then(ok => {
    if (!ok && !LT.audio.failed && LT.phase === 'section') _showMockPlayPrompt();
  });
  _saveDraft();
  _updateMockBar();
}

/* Browsers may block playback without a recent click; offer one. */
function _showMockPlayPrompt() {
  const msg = document.getElementById('lt-audio-msg');
  if (!msg) return;
  msg.innerHTML = '<button class="lt-ap-btn lt-ap-play">▶ Start audio</button>';
  msg.querySelector('button').addEventListener('click', () => {
    LT.sectionStartedAt = Date.now();
    LT.audio.play().then(ok => { if (ok) msg.textContent = ''; });
  });
}

function _nextMockSection() {
  if (LT.phase !== 'section') return;
  const parts = LT.test?.data?.parts || [];
  if (LT.section + 1 < parts.length) _startMockSection(LT.section + 1);
  else _startMockReview();
}

function _startMockReview() {
  LT.phase = 'review';
  LT.audio.lock(false);
  LT.audio.pause();
  LT.reviewEndsAt = Date.now() + LT_REVIEW_SECONDS * 1000;
  _saveDraft();
  _updateMockBar();
}

function _mockSectionRemaining() {
  const d = LT.audio.duration;
  if (!d) return null;
  if (LT.audio.failed) return d - (Date.now() - LT.sectionStartedAt) / 1000;
  return d - LT.audio.currentTime;
}

function _startMockTimer() {
  const el    = document.getElementById('lt-timer');
  const label = document.querySelector('.lt-timer-label');
  const parts = LT.test?.data?.parts || [];
  if (LT.timerInterval) clearInterval(LT.timerInterval);
  const tick = () => {
    if (LT.submitted) { clearInterval(LT.timerInterval); return; }
    if (LT.phase === 'section') {
      const remaining = _mockSectionRemaining();
      const elapsed = (Date.now() - LT.sectionStartedAt) / 1000;
      if (el) {
        el.textContent = remaining === null ? '--:--' : _fmt(Math.max(0, Math.ceil(remaining)));
        el.classList.remove('warning');
      }
      if (label) label.textContent = `Part ${parts[LT.section]?.part_number ?? LT.section + 1} of ${parts.length}`;
      const d = LT.audio.duration;
      // Fallbacks when the 'ended' event cannot come: audio failed, or playback stalled.
      if ((LT.audio.failed && (!d || remaining <= 0)) || (d && elapsed > d + LT_STALL_GRACE)) {
        _nextMockSection();
      }
    } else if (LT.phase === 'review') {
      const remaining = Math.ceil((LT.reviewEndsAt - Date.now()) / 1000);
      if (el) {
        el.textContent = _fmt(Math.max(0, remaining));
        el.classList.toggle('warning', remaining <= 30);
      }
      if (label) label.textContent = 'Review time';
      if (remaining <= 0) {
        LT.phase = 'submitting';
        _doSubmit();
      }
    }
  };
  tick();
  LT.timerInterval = setInterval(tick, 500);
}

function _mockAudioBar(part) {
  const bar = document.createElement('div');
  bar.className = 'lt-audio-bar lt-mock-bar';
  bar.innerHTML = `
    <span class="lt-part-label">Part ${part.part_number}</span>
    <span class="lt-ap-time" id="lt-mock-time">0:00 / 0:00</span>
    <div class="lt-mock-track" role="progressbar" aria-label="Recording progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0">
      <div class="lt-mock-fill" id="lt-mock-fill"></div>
    </div>
    <label class="lt-mock-volume">🔊 <input type="range" id="lt-ap-volume" min="0" max="1" step="0.05" value="${LT.audio.el.volume}" aria-label="Volume"></label>
    <span class="lt-mock-status" id="lt-mock-status"></span>
    <span class="lt-audio-msg" id="lt-audio-msg"></span>`;
  bar.querySelector('#lt-ap-volume').addEventListener('input', e => LT.audio.setVolume(Number(e.target.value)));
  return bar;
}

// Read-only progress of the recording now playing (no seek, no pause).
function _updateMockProgress() {
  const time = document.getElementById('lt-mock-time');
  const fill = document.getElementById('lt-mock-fill');
  if (!time || !fill) return;
  const done = LT.phase === 'review' || LT.phase === 'submitting';
  const d = LT.audio?.duration || 0;
  const t = done ? d : (LT.audio?.currentTime || 0);
  const pct = d ? Math.min(100, t / d * 100) : 0;
  time.textContent = `${_fmtClock(t)} / ${_fmtClock(d)}`;
  fill.style.width = pct + '%';
  fill.parentElement.setAttribute('aria-valuenow', String(Math.round(pct)));
}

function _updateMockBar() {
  const status = document.getElementById('lt-mock-status');
  if (!status) return;
  const parts = LT.test?.data?.parts || [];
  const playing = parts[LT.section];
  if (LT.phase === 'review' || LT.phase === 'submitting') {
    status.textContent = 'All recordings have finished. Check your answers.';
  } else if (playing && playing.part_number !== LT.activePart) {
    status.textContent = `Now playing: Part ${playing.part_number}. You are viewing Part ${LT.activePart}.`;
  } else {
    status.textContent = '';
  }
  _updateMockProgress();
  const msg = document.getElementById('lt-audio-msg');
  if (msg && LT.audio.failed && LT.phase === 'section') {
    msg.textContent = 'Audio could not be loaded. The timer keeps running for this part.';
  }
}

/* ═══════════════════════════════════════════════════════════
   STEP 3.5 — Part tabs + Audio player
   ═══════════════════════════════════════════════════════════ */
function _renderPartTabs() {
  const bar = document.getElementById('lt-part-bar');
  if (!bar) return;
  bar.innerHTML = '';
  const parts = LT.test?.data?.parts || [];
  parts.forEach(part => {
    const btn = document.createElement('button');
    btn.className   = 'lt-part-tab' + (part.part_number === LT.activePart ? ' active' : '');
    btn.dataset.part = part.part_number;
    const range     = _qRangeForPart(part.part_number);
    btn.innerHTML   = `Part ${part.part_number}<span class="lt-q-range">${range ? '(' + range + ')' : ''}</span>`;
    btn.addEventListener('click', () => _ltSwitchPart(part.part_number));
    bar.appendChild(btn);
  });
}

function _ltSwitchPart(partNum) {
  // Practice: each part has its own recording; switching parts loads it (paused).
  if (LT.mode === 'practice' && LT.audio && (partNum !== LT.activePart || !LT.audio.el.getAttribute('src'))) {
    const part = (LT.test?.data?.parts || []).find(p => p.part_number === partNum);
    LT.audio.load(part?.audio_url, part?.audio_duration);
    _ltActiveSeg = -1;
  }
  LT.activePart = partNum;
  if (LT.mode === 'practice') _saveDraft();
  // Update tab active state
  document.querySelectorAll('.lt-part-tab').forEach(t => {
    t.classList.toggle('active', Number(t.dataset.part) === partNum);
  });
  _renderActivePart();
  // Scroll to top of questions panel
  const panel = document.getElementById('lt-questions-panel');
  if (panel) panel.scrollTop = 0;
}

function _renderActivePart() {
  const panel = document.getElementById('lt-questions-panel');
  if (!panel) return;
  panel.innerHTML = '';

  const parts = LT.test?.data?.parts || [];
  const part  = parts.find(p => p.part_number === LT.activePart);
  if (!part) {
    panel.innerHTML = '<div style="padding:32px;color:var(--text-muted)">No questions for this part yet.</div>';
    return;
  }

  // ── Audio bar (one shared LTAudio; the bar only draws controls) ──
  let target = panel;
  panel.classList.toggle('lt-split', LT.mode !== 'mock');
  if (LT.mode === 'mock') {
    panel.appendChild(_mockAudioBar(part));
    _updateMockBar();
  } else {
    // Practice: player + audioscript on the left, questions on the right.
    const left = document.createElement('div');
    left.className = 'lt-left';
    const h = document.createElement('h2');
    h.className = 'lt-left-title';
    h.textContent = `PART ${part.part_number}`;
    left.appendChild(h);
    left.appendChild(_practiceAudioBar(part));
    const ts = _practiceTranscriptPanel(part);
    if (ts) left.appendChild(ts);
    target = document.createElement('div');
    target.className = 'lt-right';
    panel.appendChild(left);
    panel.appendChild(target);
    _updatePracticeAudioUi();
    _highlightSegment(LT.audio.currentTime, true);
  }

  // ── Question groups ───────────────────────────────────────
  for (const group of (part.question_groups || [])) {
    const groupEl = _renderGroup(group);
    if (groupEl) target.appendChild(groupEl);
  }
}

/* ═══════════════════════════════════════════════════════════
   STEP 3.6 — Render all question types
   ═══════════════════════════════════════════════════════════ */
function _renderGroup(group) {
  const wrap = document.createElement('div');
  wrap.className = 'lt-group';
  wrap.dataset.groupId = group.group_id;

  // Instructions
  if (group.instructions) {
    const instr    = document.createElement('p');
    instr.className = 'lt-group-instructions';
    instr.textContent = group.instructions;
    wrap.appendChild(instr);
  }

  // Constraint tag
  if (group.constraint) {
    const ct    = document.createElement('span');
    ct.className = 'lt-group-constraint';
    ct.textContent = group.constraint;
    wrap.appendChild(ct);
  }

  // Route to type renderer
  const completionTypes = ['form_completion', 'note_completion', 'sentence_completion'];
  if (completionTypes.includes(group.type)) {
    wrap.appendChild(_renderCompletion(group));
  } else if (group.type === 'mcq_multiple') {
    wrap.appendChild(_renderMcqMultiple(group));
  } else if (group.type === 'mcq_single') {
    wrap.appendChild(_renderMcqSingle(group));
  } else if (group.type === 'map_labelling') {
    wrap.appendChild(_renderMapLabelling(group));
  } else if (group.type === 'matching_information') {
    wrap.appendChild(_renderMatchingInfo(group));
  } else if (group.type === 'drag_drop_matching') {
    wrap.appendChild(_renderDragDropMatching(group));
  } else {
    // Fallback: show questions as text inputs
    wrap.appendChild(_renderFallbackTextInputs(group));
  }

  return wrap;
}

/* ── Completion types (form / note / sentence) ─────────── */
function _renderCompletion(group) {
  const frag = document.createDocumentFragment();

  if (group.context_html) {
    const ctx = document.createElement('div');
    ctx.className = 'lt-context';

    // Replace [[N]] markers with labeled input fields
    let html = group.context_html;
    html = html.replace(/\[\[(\d+)\]\]/g, (_, n) => {
      return `<span class="lt-blank">
        <span class="lt-blank-num">${n}</span>
        <input class="lt-text-input" data-q="${n}"
               placeholder="Q${n}"
               autocomplete="off"
               value="${_esc(String(LT.answers[n] || ''))}">
      </span>`;
    });
    ctx.innerHTML = html;

    // Attach change listeners
    ctx.querySelectorAll('.lt-text-input[data-q]').forEach(inp => {
      inp.addEventListener('input', () => {
        const qNum = inp.dataset.q;
        LT.answers[qNum] = inp.value.trim();
        inp.classList.toggle('answered', !!inp.value.trim());
        _updatePaletteBubble(qNum);
        _updateProgress();
      });
      // Mark pre-filled (edit session)
      if (inp.value) inp.classList.add('answered');
    });

    frag.appendChild(ctx);
  } else {
    // No context_html — fall back to plain text inputs per question
    frag.appendChild(_renderFallbackTextInputs(group));
  }

  return frag;
}

/* ── MCQ Multiple (Choose TWO/THREE) ───────────────────── */
function _renderMcqMultiple(group) {
  const frag = document.createDocumentFragment();

  for (const q of (group.questions || [])) {
    const qWrap = document.createElement('div');
    qWrap.style.marginBottom = '20px';

    // Question stem row
    const nums = _qNumbers(q);
    qWrap.dataset.qs = nums.join(' ');   // lets the palette scroll to 21 or 22

    const stemRow = document.createElement('div');
    stemRow.className = 'lt-q-row lt-q-row-inline';
    stemRow.innerHTML = `<span class="lt-q-num lt-q-num-inline">${nums.length > 1 ? `${nums[0]}-${nums[nums.length - 1]}` : q.number}</span>`
      + `<span class="lt-q-stem">${_esc(q.text || '')}</span>`;
    qWrap.appendChild(stemRow);

    // Limit notice
    const limit = group.limit || (nums.length > 1 ? nums.length : 2);
    const notice = document.createElement('div');
    notice.className = 'lt-mcq-limit';
    notice.textContent = `Choose ${limit} letter${limit > 1 ? 's' : ''}`;
    qWrap.appendChild(notice);

    // Options
    const optList = document.createElement('div');
    optList.className = 'lt-mcq-options';

    (q.options || []).forEach(opt => {
      const label = document.createElement('label');
      label.className = 'lt-mcq-option';
      if (LT.submitted) {
        label.style.pointerEvents = 'none';
      }

      const currentAnswers = Array.isArray(LT.answers[q.number])
        ? LT.answers[q.number]
        : [];
      const checked = currentAnswers.includes(opt.letter);

      label.innerHTML = `
        <input type="checkbox" value="${_esc(opt.letter)}" ${checked ? 'checked' : ''} ${LT.submitted ? 'disabled' : ''}>
        <span class="lt-opt-letter">${_esc(opt.letter)}</span>
        <span class="lt-opt-text">${_esc(opt.text)}</span>`;

      if (checked) label.classList.add('selected');

      if (!LT.submitted) {
        const cb = label.querySelector('input');
        cb.addEventListener('change', () => {
          // Collect all checked in this question group
          const allCbs = optList.querySelectorAll('input[type="checkbox"]');
          const selected = Array.from(allCbs).filter(c => c.checked).map(c => c.value);

          // Enforce limit
          if (selected.length > limit) {
            cb.checked = false;
            return;
          }

          LT.answers[q.number] = selected;
          optList.querySelectorAll('.lt-mcq-option').forEach(l => {
            l.classList.toggle('selected', l.querySelector('input').checked);
          });
          _updatePaletteBubble(q.number);
          _updateProgress();
        });
      }

      optList.appendChild(label);
    });

    qWrap.appendChild(optList);
    if (nums.length > 1) _applyChooseNReview(nums, stemRow, qWrap, optList);
    else {
      _applyReviewDecoration(q.number, stemRow, qWrap);
      _markReviewOptions(optList, LT._resultsMap?.[q.number]?.correct_answer, LT.answers[q.number]);
    }
    frag.appendChild(qWrap);
  }

  return frag;
}

/* Letters from "B", ["B","D"], "B, D" or "B|D" (upper case, no blanks). */
function _reviewLetters(v) {
  const list = Array.isArray(v) ? v : String(v ?? '').split(/[,|\/\s]+/);
  return list.map(x => String(x ?? '').trim().toUpperCase()).filter(Boolean);
}

/* Review: correct options green; options the student picked wrongly red. */
function _markReviewOptions(optList, correct, picked) {
  if (!LT.submitted || !LT._resultsMap || !optList) return;
  const ok = _reviewLetters(correct), mine = _reviewLetters(picked);
  optList.querySelectorAll('.lt-mcq-option').forEach(label => {
    const letter = String(label.querySelector('input')?.value || '').toUpperCase();
    label.classList.toggle('lt-opt-correct', ok.includes(letter));
    label.classList.toggle('lt-opt-wrong', mine.includes(letter) && !ok.includes(letter));
  });
}

/* Review for Choose TWO/THREE: one mark per question number (scored per letter). */
function _applyChooseNReview(nums, stemRow, qWrap, optList) {
  if (!LT.submitted || !LT._resultsMap) return;
  const rows = nums.map(n => LT._resultsMap[n]).filter(Boolean);
  if (!rows.length) return;

  // Every number in the range scrolls to this card.
  qWrap.id = `lt-review-card-${nums[0]}`;
  nums.slice(1).forEach(n => {
    const anchor = document.createElement('span');
    anchor.id = `lt-review-card-${n}`;
    qWrap.prepend(anchor);
  });

  const numEl = stemRow.querySelector('.lt-q-num');
  const allRight = rows.every(r => r.is_correct);
  const allWrong = rows.every(r => !r.is_correct);
  if (numEl) numEl.classList.add(allRight ? 'correct' : allWrong ? 'wrong' : 'partial');

  const correctLetters = rows.map(r => r.correct_answer).filter(Boolean);
  const marks = document.createElement('div');
  marks.className = 'lt-choose-review';
  marks.innerHTML = rows.map(r =>
    `<span class="lt-choose-mark ${r.is_correct ? 'correct' : 'wrong'}">${r.number} ${r.is_correct ? '✓' : '✕'}</span>`
  ).join('') + `<span class="lt-review-correct-inline">Answer: <em>${_esc(correctLetters.join(', '))}</em></span>`;
  stemRow.after(marks);

  _markReviewOptions(optList, correctLetters, LT.answers[nums[0]]);
}

/* ── MCQ Single (Choose ONE) ────────────────────────────── */
function _renderMcqSingle(group) {
  const frag = document.createDocumentFragment();

  for (const q of (group.questions || [])) {
    const qWrap = document.createElement('div');
    qWrap.style.marginBottom = '20px';

    const stemRow = document.createElement('div');
    stemRow.className = 'lt-q-row lt-q-row-inline';
    stemRow.innerHTML = `<span class="lt-q-num lt-q-num-inline">${q.number}</span>`
      + `<span class="lt-q-stem">${_esc(q.text || '')}</span>`;
    qWrap.appendChild(stemRow);

    const optList = document.createElement('div');
    optList.className = 'lt-mcq-options';
    const groupName = `mcq_single_${q.number}`;

    (q.options || []).forEach(opt => {
      const label = document.createElement('label');
      label.className = 'lt-mcq-option';
      if (LT.submitted) {
        label.style.pointerEvents = 'none';
      }

      const current = LT.answers[q.number] || '';
      const checked  = current === opt.letter;
      label.innerHTML = `
        <input type="radio" name="${groupName}" value="${_esc(opt.letter)}" ${checked ? 'checked' : ''} ${LT.submitted ? 'disabled' : ''}>
        <span class="lt-opt-letter">${_esc(opt.letter)}</span>
        <span class="lt-opt-text">${_esc(opt.text)}</span>`;

      if (checked) label.classList.add('selected');

      if (!LT.submitted) {
        const rb = label.querySelector('input');
        rb.addEventListener('change', () => {
          LT.answers[q.number] = rb.value;
          optList.querySelectorAll('.lt-mcq-option').forEach(l => {
            l.classList.toggle('selected', l.querySelector('input').checked);
          });
          _updatePaletteBubble(q.number);
          _updateProgress();
        });
      }

      optList.appendChild(label);
    });

    qWrap.appendChild(optList);
    _applyReviewDecoration(q.number, stemRow, qWrap);
    _markReviewOptions(optList, LT._resultsMap?.[q.number]?.correct_answer, LT.answers[q.number]);
    frag.appendChild(qWrap);
  }

  return frag;
}

/* ── Map Labelling ──────────────────────────────────────── */
function _renderMapLabelling(group) {
  const wrap = document.createElement('div');
  wrap.className = 'lt-map-wrap';

  // Map image
  if (group.image_url) {
    const img = document.createElement('img');
    img.src       = group.image_url;
    img.className = 'lt-map-img';
    img.alt       = 'Map / Plan';
    wrap.appendChild(img);
  }

  const selects = document.createElement('div');
  selects.className = 'lt-map-selects';

  for (const q of (group.questions || [])) {
    const qWrap = document.createElement('div');
    qWrap.style.marginBottom = '12px';
    qWrap.style.width = '100%';

    const row = document.createElement('div');
    row.className = 'lt-map-row';

    const numEl = document.createElement('div');
    numEl.className = 'lt-q-num';
    numEl.textContent = q.number;
    row.appendChild(numEl);

    const stem = document.createElement('span');
    stem.className = 'lt-q-stem';
    stem.textContent = q.text || '';
    row.appendChild(stem);

    const sel = document.createElement('select');
    sel.className = 'lt-map-select';
    sel.dataset.q  = q.number;
    if (LT.submitted) sel.disabled = true;

    const placeholder = document.createElement('option');
    placeholder.value = '';
    placeholder.textContent = String(q.number);
    sel.appendChild(placeholder);

    // Letters A–I
    const letters = ['A','B','C','D','E','F','G','H','I'];
    letters.forEach(l => {
      const opt  = document.createElement('option');
      opt.value  = l;
      opt.textContent = l;
      if (String(LT.answers[q.number] || '') === l) opt.selected = true;
      sel.appendChild(opt);
    });

    if (!LT.submitted) {
      sel.addEventListener('change', () => {
        LT.answers[q.number] = sel.value;
        _updatePaletteBubble(q.number);
        _updateProgress();
      });
    }

    row.appendChild(sel);
    qWrap.appendChild(row);

    _applyReviewDecoration(q.number, row, qWrap);
    selects.appendChild(qWrap);
  }

  wrap.appendChild(selects);
  return wrap;
}

/* ── Matching Information ───────────────────────────────── */
function _renderMatchingInfo(group) {
  const wrap = document.createElement('div');
  wrap.className = 'lt-mi-rows';

  // Show option pool legend
  if ((group.option_pool || []).length) {
    const legend = document.createElement('div');
    legend.style.cssText = 'font-size:.8rem;color:var(--text-muted);margin-bottom:10px;line-height:1.7';
    legend.innerHTML = (group.option_pool || [])
      .map(o => `<strong>${_esc(o.letter)}</strong>${o.text ? ' — ' + _esc(o.text) : ''}`)
      .join(' &nbsp;|&nbsp; ');
    wrap.appendChild(legend);
  }

  for (const q of (group.questions || [])) {
    const qWrap = document.createElement('div');
    qWrap.style.marginBottom = '12px';
    qWrap.style.width = '100%';

    const row = document.createElement('div');
    row.className = 'lt-mi-row';

    const numEl = document.createElement('div');
    numEl.className = 'lt-q-num';
    numEl.textContent = q.number;
    row.appendChild(numEl);

    const sel = document.createElement('select');
    sel.className = 'lt-mi-select';
    sel.dataset.q = q.number;
    if (LT.submitted) sel.disabled = true;

    const ph = document.createElement('option');
    ph.value = ''; ph.textContent = String(q.number);
    sel.appendChild(ph);

    (group.option_pool || []).forEach(o => {
      const opt = document.createElement('option');
      opt.value = o.letter;
      opt.textContent = o.text ? `${o.letter} — ${o.text}` : o.letter;
      if (String(LT.answers[q.number] || '') === o.letter) opt.selected = true;
      sel.appendChild(opt);
    });

    if (!LT.submitted) {
      sel.addEventListener('change', () => {
        LT.answers[q.number] = sel.value;
        _updatePaletteBubble(q.number);
        _updateProgress();
      });
    }

    row.appendChild(sel);

    const stem = document.createElement('span');
    stem.className = 'lt-mi-stem';
    stem.textContent = q.text || '';
    row.appendChild(stem);

    qWrap.appendChild(row);

    _applyReviewDecoration(q.number, row, qWrap);
    wrap.appendChild(qWrap);
  }

  return wrap;
}

/* ── Drag & Drop Matching ───────────────────────────────── */
function _renderDragDropMatching(group) {
  const pool     = group.option_pool || [];
  const qs       = (group.questions || []).slice().sort((a, b) => a.number - b.number);
  const allowReuse = group.allow_reuse || false;

  // Outer 2-col grid wrapper
  const wrap = document.createElement('div');
  wrap.className = 'lt-ddm-wrap';

  /* ── LEFT: drop zones ─────────────────────────────────── */
  const leftCol = document.createElement('div');
  leftCol.className = 'lt-ddm-left';

  qs.forEach(q => {
    const qWrap = document.createElement('div');
    qWrap.style.marginBottom = '14px';
    qWrap.style.width = '100%';

    const row = document.createElement('div');
    row.className = 'lt-ddm-row';
    if (LT.submitted) {
      row.classList.add('lt-review-mode');
    }

    // Bullet + label
    const label = document.createElement('div');
    label.className = 'lt-ddm-label';
    label.textContent = `• ${q.text || ''}`;
    row.appendChild(label);

    // Number badge
    const num = document.createElement('div');
    num.className = 'lt-q-num';
    num.textContent = q.number;
    row.appendChild(num);

    // Drop zone
    const zone = document.createElement('div');
    zone.className  = 'lt-drop-zone';
    zone.dataset.q  = q.number;

    const existingLetter = String(LT.answers[q.number] || '');
    if (existingLetter) {
      const poolItem = pool.find(o => o.letter === existingLetter);
      let text = poolItem ? `${poolItem.letter}. ${poolItem.text}` : existingLetter;
      
      const r = (LT.submitted && LT._resultsMap) ? LT._resultsMap[q.number] : null;
      if (r) {
        text = (r.is_correct ? '✓ ' : '✕ ') + text;
      }
      zone.textContent = text;
      zone.classList.add('filled');
      if (r) {
        zone.classList.add(r.is_correct ? 'correct' : 'wrong');
      }
    } else {
      zone.textContent = 'Drop answer here';
    }

    if (!LT.submitted) {
      // dragover
      zone.addEventListener('dragover', e => {
        e.preventDefault();
        zone.classList.add('drag-over');
      });
      zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));

      // drop
      zone.addEventListener('drop', e => {
        e.preventDefault();
        zone.classList.remove('drag-over');
        const letter = e.dataTransfer.getData('text/plain');
        if (!letter) return;

        const poolItem = pool.find(o => o.letter === letter);
        if (!poolItem) return;

        // If zone already filled, return old letter to the pool first
        const oldLetter = String(LT.answers[q.number] || '');
        if (oldLetter && !allowReuse) {
          const oldEl = wrap.querySelector(`.lt-drag-option[data-letter="${oldLetter}"]`);
          if (oldEl) oldEl.classList.remove('used');
        }

        zone.textContent = `${poolItem.letter}. ${poolItem.text}`;
        zone.classList.add('filled');
        LT.answers[q.number] = letter;
        _updatePaletteBubble(q.number);
        _updateProgress();

        // Grey out used option
        if (!allowReuse) {
          const optEl = wrap.querySelector(`.lt-drag-option[data-letter="${letter}"]`);
          if (optEl) optEl.classList.add('used');
        }
      });

      // Click to clear a filled zone
      zone.addEventListener('click', () => {
        const letter = String(LT.answers[q.number] || '');
        if (!letter) return;

        // Return letter to pool
        if (!allowReuse) {
          const optEl = wrap.querySelector(`.lt-drag-option[data-letter="${letter}"]`);
          if (optEl) optEl.classList.remove('used');
        }

        zone.textContent = 'Drop answer here';
        zone.classList.remove('filled');
        LT.answers[q.number] = '';
        _updatePaletteBubble(q.number);
        _updateProgress();
      });
    } else {
      zone.style.cursor = 'default';
      zone.style.pointerEvents = 'none';
    }

    row.appendChild(zone);
    qWrap.appendChild(row);

    _applyReviewDecoration(q.number, row, qWrap);
    leftCol.appendChild(qWrap);
  });

  wrap.appendChild(leftCol);

  /* ── RIGHT: option pool ───────────────────────────────── */
  const rightCol = document.createElement('div');
  rightCol.className = 'lt-ddm-right';

  const hint = document.createElement('div');
  hint.className   = 'lt-ddm-right-hint';
  hint.textContent = 'Drag and drop an option to fill in each blank.';
  rightCol.appendChild(hint);

  // Compute which letters are already used (for pre-fill)
  const usedLetters = new Set(
    qs.map(q => String(LT.answers[q.number] || '')).filter(Boolean)
  );

  pool.forEach(o => {
    const optEl = document.createElement('div');
    optEl.className      = 'lt-drag-option';
    optEl.draggable      = true;
    optEl.dataset.letter = o.letter;

    const letterSpan = document.createElement('span');
    letterSpan.className   = 'lt-drag-option-letter';
    letterSpan.textContent = `${o.letter}.`;

    const textSpan = document.createElement('span');
    textSpan.textContent = o.text;

    optEl.appendChild(letterSpan);
    optEl.appendChild(textSpan);

    if (!allowReuse && usedLetters.has(o.letter)) {
      optEl.classList.add('used');
    }

    optEl.addEventListener('dragstart', e => {
      if (optEl.classList.contains('used')) {
        e.preventDefault();
        return;
      }
      e.dataTransfer.setData('text/plain', o.letter);
      optEl.classList.add('dragging');
    });
    optEl.addEventListener('dragend', () => optEl.classList.remove('dragging'));

    rightCol.appendChild(optEl);
  });

  wrap.appendChild(rightCol);
  return wrap;
}

/* ── Fallback: plain text inputs (for unknown types) ──── */
function _renderFallbackTextInputs(group) {
  const frag = document.createDocumentFragment();

  for (const q of (group.questions || [])) {
    const qWrap = document.createElement('div');
    qWrap.style.marginBottom = '12px';
    qWrap.style.width = '100%';

    const row = document.createElement('div');
    row.className = 'lt-q-row';

    const numEl = document.createElement('div');
    numEl.className = 'lt-q-num';
    numEl.textContent = q.number;
    row.appendChild(numEl);

    if (q.text) {
      const stem = document.createElement('span');
      stem.className = 'lt-q-stem';
      stem.textContent = q.text;
      row.appendChild(stem);
    }

    const inp = document.createElement('input');
    inp.type        = 'text';
    inp.className   = 'lt-text-input';
    inp.dataset.q   = q.number;
    inp.placeholder = `Answer ${q.number}`;
    inp.value       = String(LT.answers[q.number] || '');
    inp.autocomplete = 'off';
    if (inp.value) inp.classList.add('answered');
    if (LT.submitted) inp.disabled = true;

    if (!LT.submitted) {
      inp.addEventListener('input', () => {
        LT.answers[q.number] = inp.value.trim();
        inp.classList.toggle('answered', !!inp.value.trim());
        _updatePaletteBubble(q.number);
        _updateProgress();
      });
    }

    row.appendChild(inp);
    qWrap.appendChild(row);

    _applyReviewDecoration(q.number, row, qWrap);
    frag.appendChild(qWrap);
  }

  return frag;
}

/* ═══════════════════════════════════════════════════════════
   STEP 3.7 — Answer Palette + Navigation
   ═══════════════════════════════════════════════════════════ */
function _renderPalette() {
  const palette = document.getElementById('lt-palette');
  if (!palette) return;
  palette.innerHTML = '';

  const nums = _allQuestionNumbers();
  nums.forEach(n => {
    const bub = document.createElement('div');
    bub.className   = 'lt-bubble';
    bub.id          = `lt-bub-${n}`;
    bub.textContent = n;

    if (_isAnswered(n)) bub.classList.add('answered');

    bub.addEventListener('click', () => _scrollToQuestion(n));
    palette.appendChild(bub);
  });

  _updateProgress();
}

/* Called after every answer change: refresh bubbles, progress and the saved draft. */
function _updatePaletteBubble(qNum) {
  const n = Number(qNum);
  // A Choose-N answer is stored under its first number but fills several bubbles.
  const nums = Object.keys(LT._multiOwner)
    .filter(k => LT._multiOwner[k].key === n).map(Number);
  (nums.length ? nums : [n]).forEach(num => {
    const bub = document.getElementById(`lt-bub-${num}`);
    if (bub) bub.classList.toggle('answered', _isAnswered(num));
  });
  _updateProgress();
  _saveDraft();
}

function _updateProgress() {
  const all      = _allQuestionNumbers();
  const total    = all.length;
  const answered = all.filter(_isAnswered).length;

  const bar   = document.getElementById('lt-progress-bar');
  const label = document.getElementById('lt-progress-label');
  const pct   = total > 0 ? Math.round((answered / total) * 100) : 0;

  if (bar)   bar.style.width = `${pct}%`;
  if (label) label.textContent = `${answered} / ${total} answered`;
}

function _scrollToQuestion(qNum) {
  // Switch to the part containing this question first
  const parts = (LT.test?.data?.parts || []);
  for (const part of parts) {
    for (const group of (part.question_groups || [])) {
      const found = (group.questions || []).some(q => _qNumbers(q).includes(Number(qNum)));
      if (found && part.part_number !== LT.activePart) {
        _ltSwitchPart(part.part_number);
        // Wait for render, then scroll
        setTimeout(() => _doScrollToQuestion(qNum), 80);
        return;
      }
    }
  }
  _doScrollToQuestion(qNum);
}

function _doScrollToQuestion(qNum) {
  // Scroll the input into view
  const inp = document.querySelector(`#lt-questions-panel [data-q="${qNum}"]`)
           || document.querySelector(`#lt-questions-panel [data-qs~="${qNum}"]`)
           || document.querySelector(`#lt-questions-panel input[name="mcq_single_${qNum}"]`);
  if (inp) {
    inp.scrollIntoView({ behavior: 'smooth', block: 'center' });
    inp.focus();
  }
}

/* ═══════════════════════════════════════════════════════════
   STEP 3.8 — Submit + Score Popup
   ═══════════════════════════════════════════════════════════ */
window.submitListeningTest = async function () {
  if (LT.submitted) return;

  if (!LT.mode) return;   // still on the start screen

  const all        = _allQuestionNumbers();
  const unanswered = all.length - all.filter(_isAnswered).length;
  const audioNote  = LT.mode === 'mock' && LT.phase === 'section'
    ? ' The recording will stop and cannot be replayed.' : '';
  if (!window.confirm((unanswered > 0
    ? `You have ${unanswered} unanswered question${unanswered > 1 ? 's' : ''}. Submit anyway?`
    : 'Submit your answers? This cannot be undone.') + audioNote)) return;

  _doSubmit();
};

async function _doSubmit() {
  if (LT.submitted) return;
  LT.submitted = true;
  clearInterval(LT.timerInterval);
  if (LT.audio) { LT.audio.lock(false); LT.audio.pause(); }

  const timeTaken = Math.floor((Date.now() - LT.startTime) / 1000);

  try {
    const res  = await fetch(`/api/listening/tests/${LT.slug}/submit`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({
        answers:       LT.answers,
        time_taken:    timeTaken,
        mode:          LT.mode,
        restart_count: LT.restartCount,
      }),
    });
    const data = await res.json();
    if (!data.success) throw new Error(data.error || 'Submit failed');

    window.LTSession.clear(LT.slug, LT.mode);
    window.removeEventListener('beforeunload', _ltBeforeUnload);
    LT.phase = null;

    // Store transcripts for review
    LT._transcripts = data.transcripts || {};

    _showScoreModal(data);
  } catch (err) {
    console.error('Listening submission failed:', err.message);
    LT.submitted = false;
    const msg = document.getElementById('lt-audio-msg');
    if (msg) msg.textContent = 'Could not submit your answers. Check your connection; trying again shortly.';
    // Keep the clock running; Mock retries automatically after 30 seconds.
    if (LT.mode === 'mock') {
      LT.phase = 'review';
      LT.reviewEndsAt = Date.now() + 30000;
      _startMockTimer();
    } else {
      _startPracticeTimer();
    }
  }
}

function _showScoreModal(result) {
  const overlay = document.getElementById('lt-score-overlay');
  if (!overlay) return;

  const total = result.total || 40;
  const score = result.score || 0;
  const band  = result.band_score || 0;
  const pct   = Math.round((score / total) * 100);

  // Score ring progress
  const ring = overlay.querySelector('.lt-score-ring');
  if (ring) ring.style.setProperty('--pct', `${pct}%`);

  const numEl = overlay.querySelector('.lt-score-num');
  if (numEl) numEl.textContent = score;

  const denomEl = overlay.querySelector('.lt-score-denom');
  if (denomEl) denomEl.textContent = `/ ${total}`;

  const bandEl = overlay.querySelector('.lt-band-val');
  if (bandEl) bandEl.textContent = band.toFixed(1);

  const pctEl = overlay.querySelector('.lt-pct-val');
  if (pctEl) pctEl.textContent = `${pct}%`;

  const timeEl = overlay.querySelector('.lt-time-val');
  if (timeEl) {
    const t = result.time_taken || 0;
    timeEl.textContent = `${Math.floor(t/60)}m ${t%60}s`;
  }

  overlay.classList.add('open');

  // Store results for review
  LT._results = result.results || [];
  LT._band    = result.band_score || 0;
}

window.exitListeningTest = function () {
  // Leaving an unfinished test discards its saved answers (after confirming).
  if (LT.mode && !LT.submitted && LT.slug) {
    if (!window.confirm('Exit the test? Your answers will be discarded.')) return;
    window.LTSession.clear(LT.slug, LT.mode);
  }
  _cleanupListeningTest();
  // Close score modal if open
  const overlay = document.getElementById('lt-score-overlay');
  if (overlay) overlay.classList.remove('open');
  // Go back to listening hub
  const section = document.getElementById('listeningTestSection');
  if (section) section.classList.remove('lt-active');
  if (window.showSection) window.showSection('listening');
};

window.reviewListeningAnswers = function () {
  const overlay = document.getElementById('lt-score-overlay');
  if (overlay) overlay.classList.remove('open');
  _enterReviewMode();
};

/* ═══════════════════════════════════════════════════════════
   PHASE 4 — Post-Submit Split-Panel Review
   ═══════════════════════════════════════════════════════════ */

/**
 * Switch the player to review mode.
 *
 * Layout:
 *   ┌────────────────────────────────────────────────────────┐
 *   │  Header: Band Score | Answer stats | Exit              │
 *   ├──────────────────────┬─┬─────────────────────────────  │
 *   │  Transcript (left)   │▓│  Question review (right)      │
 *   │  (active part only)  │ │  (active part only)           │
 *   ├──────────────────────┴─┴─────────────────────────────  │
 *   │  Part 1 [bubbles] | Part 2 [bubbles] | Part 3 …       │  ← bottom nav
 *   └────────────────────────────────────────────────────────┘
 */
function _enterReviewMode() {
  if (!LT._results) return;

  const section = document.getElementById('listeningTestSection');
  if (!section) return;

  // Build result lookup: number → result object
  const resultMap = {};
  (LT._results || []).forEach(r => { resultMap[r.number] = r; });

  const parts = LT.test?.data?.parts || [];
  const totalCorrect = (LT._results || []).filter(r => r.is_correct).length;
  const totalWrong   = (LT._results || []).filter(r => !r.is_correct).length;

  // ── Build bottom nav HTML ──────────────────────────────────
  const partNavItems = parts.map(part => {
    // One bubble per question number (Choose TWO 21-22 gives 21 and 22).
    const qs = (part.question_groups || []).flatMap(g => g.questions || []).flatMap(_qNumbers);
    const bubbles = qs.map(n => {
      const r = resultMap[n];
      const cls = r ? (r.is_correct ? 'correct' : 'wrong') : 'pending';
      return `<span class="lt-rnav-bubble ${cls}">${n}</span>`;
    }).join('');
    return `<button class="lt-rnav-part-btn" data-part="${part.part_number}">
      <span class="lt-rnav-part-label">Part ${part.part_number}: ${qs.length} questions</span>
      <span class="lt-rnav-bubbles">${bubbles}</span>
    </button>`;
  }).join('');

  // ── Replace entire section content with review layout ──────
  section.innerHTML = `
    <div class="lt-review-wrap" id="lt-review-wrap">

      <!-- Top header -->
      <div class="lt-review-topbar" id="lt-review-topbar">
        <div class="lt-review-topbar-left">
          <span class="lt-review-band-chip">Band: <strong>${LT._band || 0}</strong></span>
          <span class="lt-stat-correct">✓ ${totalCorrect} correct</span>
          <span class="lt-stat-wrong">✗ ${totalWrong} wrong</span>
        </div>
        <button class="lt-exit-btn lt-exit-btn-top" onclick="exitListeningTest()">✕ Exit</button>
      </div>

      <!-- Split panel -->
      <div class="lt-review-layout" id="lt-review-layout">
        <!-- Left: transcript -->
        <div class="lt-review-left" id="lt-review-left">
          <div class="lt-review-left-header">
            <span>📄 Transcript</span>
          </div>
          <div class="lt-review-transcript-body" id="lt-review-transcript-body"></div>
        </div>

        <!-- Resize handle -->
        <div class="lt-review-divider" id="lt-review-divider"></div>

        <!-- Right: question review list -->
        <div class="lt-review-right" id="lt-review-right">
          <div class="lt-review-right-header">
            <span id="lt-review-part-label">Answer Review</span>
          </div>
          <div class="lt-review-right-body" id="lt-review-right-body"></div>
        </div>
      </div>

      <!-- Bottom part navigation -->
      <div class="lt-review-nav" id="lt-review-nav">
        ${partNavItems}
      </div>

    </div>`;

  // ── Pre-render all parts ─────────────────────────────────
  _renderAllPartsForReview(resultMap);

  // ── Activate first part ──────────────────────────────────
  if (parts.length > 0) _switchReviewPart(parts[0].part_number);

  // ── Part nav click handlers ──────────────────────────────
  document.querySelectorAll('.lt-rnav-part-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      _switchReviewPart(parseInt(btn.dataset.part, 10));
    });
  });

  // ── Resize handle ────────────────────────────────────────
  const layout   = document.getElementById('lt-review-layout');
  const divider  = document.getElementById('lt-review-divider');
  const leftPane = document.getElementById('lt-review-left');
  const rightPane= document.getElementById('lt-review-right');
  if (divider && layout && leftPane && rightPane) {
    _initReviewResize(divider, layout, leftPane, rightPane);
  }
}

/* Switch both panels to show only the given part number */
function _switchReviewPart(partNum) {
  // Update part label
  const label = document.getElementById('lt-review-part-label');
  if (label) label.textContent = `Part ${partNum} — Answer Review`;

  // Toggle transcript blocks
  document.querySelectorAll('.lt-transcript-block').forEach(block => {
    block.style.display = parseInt(block.dataset.part, 10) === partNum ? '' : 'none';
  });

  // Toggle question part sections
  document.querySelectorAll('.lt-review-part-section').forEach(sec => {
    sec.style.display = parseInt(sec.dataset.part, 10) === partNum ? '' : 'none';
  });

  // Reset scrolls to top
  const transcriptBody = document.getElementById('lt-review-transcript-body');
  if (transcriptBody) transcriptBody.scrollTop = 0;
  const rightBody = document.getElementById('lt-review-right-body');
  if (rightBody) rightBody.scrollTop = 0;

  // Update active button
  document.querySelectorAll('.lt-rnav-part-btn').forEach(btn => {
    btn.classList.toggle('active', parseInt(btn.dataset.part, 10) === partNum);
  });
}

/* ── Pre-render all parts (transcript + questions) ─────── */
function _renderAllPartsForReview(resultMap) {
  const transcriptBody = document.getElementById('lt-review-transcript-body');
  const rightBody      = document.getElementById('lt-review-right-body');
  if (!transcriptBody || !rightBody) return;

  const parts = LT.test?.data?.parts || [];
  const hasTranscripts = LT._transcripts && Object.keys(LT._transcripts).length > 0;
  LT._resultsMap = resultMap;

  if (!hasTranscripts) {
    // Show 'no transcript' message in the transcript pane
    const msg = document.createElement('div');
    msg.className = 'lt-no-transcript';
    msg.innerHTML = `<svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/></svg>
      No transcript available for this test.<br><small>Ask your admin to enable transcripts to unlock this feature.</small>`;
    transcriptBody.appendChild(msg);
  }

  parts.forEach(part => {
    const partKey = String(part.part_number);

    // ── Transcript block for this part ──────────────────────
    const block = document.createElement('div');
    block.className    = 'lt-transcript-block';
    block.dataset.part = part.part_number;
    block.style.display = 'none'; // hidden until activated

    if (hasTranscripts) {
      const transcript = (LT._transcripts || {})[partKey];
      if (transcript) {
        const hdr = document.createElement('div');
        hdr.className   = 'lt-transcript-part-header';
        hdr.textContent = `Part ${part.part_number} — Transcript`;
        block.appendChild(hdr);

        const body = document.createElement('div');
        body.className = 'lt-transcript-body';
        body.id        = `lt-transcript-part-${partKey}`;
        body.innerHTML = _buildTranscriptHtml(transcript, resultMap);
        block.appendChild(body);
      } else {
        const noTrans = document.createElement('div');
        noTrans.className = 'lt-no-transcript';
        noTrans.textContent = `No transcript for Part ${part.part_number}.`;
        block.appendChild(noTrans);
      }
    }
    transcriptBody.appendChild(block);

    // ── Question section for this part ──────────────────────
    const partSection = document.createElement('div');
    partSection.className    = 'lt-review-part-section';
    partSection.dataset.part = part.part_number;
    partSection.style.display = 'none'; // hidden until activated

    (part.question_groups || []).forEach(group => {
      const completionTypes = ['form_completion', 'note_completion', 'sentence_completion'];
      if (completionTypes.includes(group.type) && group.context_html) {
        const ctx = document.createElement('div');
        ctx.className = 'lt-review-context';
        ctx.innerHTML = group.context_html.replace(/\[\[(\d+)\]\]/g, (_, n) => {
          const r = resultMap[parseInt(n)];
          if (!r) return `<span class="lt-review-blank-empty">[Q${n}]</span>`;
          const correct = r.is_correct;
          return `<span class="lt-review-blank ${correct ? 'correct' : 'wrong'}">`
               + `<span class="lt-review-qbubble ${correct ? 'correct' : 'wrong'}">${n}</span>`
               + (correct ? '' : '<span class="lt-wrong-x">✕</span>')
               + `<span class="lt-review-blank-answer">${_esc(String(r.user_answer || ''))}</span>`
               + `</span>`
               + `<span class="lt-review-correct-inline">Answer: <em>${_esc(String(r.correct_answer || ''))}</em></span>`;
        });
        partSection.appendChild(ctx);

        (group.questions || []).forEach(q => {
          const r = resultMap[q.number];
          if (r && r.explanation) {
            const explainWrap = document.createElement('div');
            explainWrap.className = 'lt-review-explain-row';
            explainWrap.innerHTML = `
              <span class="lt-review-qbubble ${r.is_correct ? 'correct' : 'wrong'}">${q.number}</span>
              <button class="lt-explain-btn" onclick="this.nextElementSibling.classList.toggle('open');this.textContent=this.nextElementSibling.classList.contains('open')?'Explain less ◂':'Explain more ▸'">Explain more ▸</button>
              <div class="lt-explain-body">${_esc(r.explanation)}</div>`;
            partSection.appendChild(explainWrap);
          }
        });
      } else {
        partSection.appendChild(_renderGroup(group));
      }
    });

    rightBody.appendChild(partSection);
  });
}

/* ── Transcript HTML builder (unchanged) ─────────────────── */

/**
 * Parse {{highlighted text}}[[N]] markup into coloured spans.
 * Plain text is escaped. Lines become <br>.
 * The result bubble is green (correct) or red (wrong) based on resultMap.
 */
function _buildTranscriptHtml(rawText, resultMap) {
  let html = '';
  let lastIndex = 0;
  const re = /\{\{([\s\S]*?)\}\}\[\[(\d+)\]\]/g;
  let m;

  while ((m = re.exec(rawText)) !== null) {
    // Escaped plain text before this match
    if (m.index > lastIndex) {
      html += _escapeLines(rawText.slice(lastIndex, m.index));
    }

    const spanText = m[1];
    const qNum     = parseInt(m[2], 10);

    html += `<mark class="lt-loc-highlight" onclick="scrollToReviewCard(${qNum})" title="Q${qNum}">`
          + _esc(spanText)
          + ` <span class="lt-loc-badge">${qNum}</span>`
          + `</mark>`;

    lastIndex = re.lastIndex;
  }

  // Remaining plain text
  if (lastIndex < rawText.length) {
    html += _escapeLines(rawText.slice(lastIndex));
  }

  return html;
}

function _escapeLines(str) {
  return _esc(str).replace(/\n/g, '<br>');
}

/* ── Helper to decorate active question rendering for review mode ── */
function _applyReviewDecoration(qNum, parentRow, qWrap) {
  if (!LT.submitted || !LT._resultsMap) return;
  const r = LT._resultsMap[qNum];
  if (!r) return;

  // Set card ID for scrolling
  qWrap.id = `lt-review-card-${qNum}`;

  // Add correct/wrong class to all elements with class 'lt-q-num' inside parentRow
  parentRow.querySelectorAll('.lt-q-num').forEach(numEl => {
    numEl.classList.add(r.is_correct ? 'correct' : 'wrong');
    
    // Insert marker after numEl if not already present
    if (!numEl.nextElementSibling || !numEl.nextElementSibling.classList.contains('lt-review-marker')) {
      const marker = document.createElement('span');
      marker.className = `lt-review-marker ${r.is_correct ? 'correct' : 'wrong'}`;
      marker.innerHTML = r.is_correct ? '✓' : '✕';
      marker.style.cssText = `color:${r.is_correct ? '#16a34a' : '#dc2626'};font-weight:700;margin-left:6px;margin-right:2px;font-size:1.1rem;align-self:center;line-height:1;`;
      numEl.after(marker);
    }
  });

  // Find where to append correct answer text:
  const stem = parentRow.querySelector('.lt-q-stem, .lt-mi-stem');
  const target = stem || parentRow;
  
  const cAns = Array.isArray(r.correct_answer) ? r.correct_answer.join('/') : String(r.correct_answer || '');
  const reviewSpan = document.createElement('span');
  reviewSpan.className = 'lt-review-correct-inline';
  reviewSpan.style.cssText = 'font-size:0.8rem;color:#475569;margin-left:12px;font-weight:600;align-self:center;white-space:nowrap;display:inline-flex;align-items:center;gap:6px;';
  reviewSpan.innerHTML = `Answer: <em style="font-style:italic;color:#1e293b;font-weight:700;">${_esc(cAns)}</em>`;

  if (r.explanation) {
    const btn = document.createElement('button');
    btn.className = 'lt-explain-btn';
    btn.style.cssText = 'margin-left:10px;align-self:center;';
    btn.textContent = 'Explain more ▸';
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      const body = qWrap.querySelector('.lt-explain-body');
      if (body) {
        body.classList.toggle('open');
        btn.textContent = body.classList.contains('open') ? 'Explain less ◂' : 'Explain more ▸';
      }
    });
    reviewSpan.appendChild(btn);

    const body = document.createElement('div');
    body.className = 'lt-explain-body';
    body.style.width = '100%';
    body.textContent = r.explanation;
    qWrap.appendChild(body);
  }

  target.appendChild(reviewSpan);
}

/* _renderReviewQuestions is superseded by _renderAllPartsForReview */
/* kept as no-op for safety */
function _renderReviewQuestions(container, resultMap) {}

/* Called from transcript highlight onclick */
window.scrollToReviewCard = function (qNum) {
  const card = document.getElementById(`lt-review-card-${qNum}`);
  if (card) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
};

/* ── Resize handle between left/right review panes ────────── */
function _initReviewResize(divider, layout, leftPane, rightPane) {
  let startX, startLeftW;

  divider.addEventListener('mousedown', e => {
    startX     = e.clientX;
    startLeftW = leftPane.getBoundingClientRect().width;
    divider.classList.add('dragging');

    const onMove = ev => {
      const dx      = ev.clientX - startX;
      const totalW  = layout.getBoundingClientRect().width;
      const newLeft = Math.min(Math.max(startLeftW + dx, 220), totalW - 8 - 300);
      const newRight= totalW - 8 - newLeft;
      layout.style.gridTemplateColumns = `${newLeft}px 8px ${newRight}px`;
    };
    const onUp = () => {
      divider.classList.remove('dragging');
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    e.preventDefault();
  });
}


window._cleanupListeningTest = function _cleanupListeningTest() {
  // Navigating away keeps the saved draft; only Exit and Submit remove it.
  clearInterval(LT.timerInterval);
  if (LT.audio) { LT.audio.destroy(); LT.audio = null; }
  window.removeEventListener('beforeunload', _ltBeforeUnload);
  LT.test         = null;
  LT.slug         = null;
  LT.answers      = {};
  LT.submitted    = false;
  LT._results     = null;
  LT._resultsMap  = null;
  LT._transcripts = null;
  LT.activePart   = 1;
  LT.mode         = null;
  LT.phase        = null;
  LT._multiOwner  = {};

  // Review mode replaced the section's HTML: put the original player back.
  const section = document.getElementById('listeningTestSection');
  if (section && LT._template !== null) {
    const wasActive = section.classList.contains('lt-active');
    section.innerHTML = LT._template;
    section.className = wasActive ? 'lt-active' : '';
  }
}


/* ═══════════════════════════════════════════════════════════
   HUB — Load + render test listing
   ═══════════════════════════════════════════════════════════ */
let _lhLoadId = 0;

window.loadListeningTests = async function (category = 'all') {
  const loadId  = ++_lhLoadId; // a newer call makes this one's response stale
  const list    = document.getElementById('lh-grid');
  const loading = document.getElementById('lh-loading');
  const empty   = document.getElementById('lh-empty');
  if (!list) return;

  list.innerHTML   = '';
  list.style.display = 'none';
  if (loading) loading.style.display = 'block';
  if (empty)   empty.style.display   = 'none';

  try {
    // The API pages at 20 by default; ask for all published tests
    const url = category === 'all'
      ? '/api/listening/tests?per_page=100'
      : `/api/listening/tests?category=${category}&per_page=100`;
    const res  = await fetch(url);
    const data = await res.json();
    if (loadId !== _lhLoadId) return;

    if (loading) loading.style.display = 'none';

    if (!data.success || !data.tests.length) {
      if (empty) empty.style.display = 'block';
      return;
    }

    list.innerHTML = '';
    data.tests.forEach(t => {
      const card = document.createElement('div');
      card.className = 'lh-card';
      card.innerHTML = `
        <div>
          <span class="lh-card-badge">${_esc(t.category)}</span>
        </div>
        <h3 class="lh-card-title">${_esc(t.title)}</h3>
        <div class="lh-card-meta">
          <span>🎧 ${t.total_questions || 40} questions</span>
          <span>⏱ ${t.time_limit || 30} min</span>
          ${t.source_book ? `<span>📖 ${_esc(t.source_book)}</span>` : ''}
        </div>
        <button class="lh-card-action" onclick="startListeningTest('${_esc(t.slug)}')">
          ▶ Start Test
        </button>`;
      list.appendChild(card);
    });

    list.style.display = 'grid';
  } catch (err) {
    if (loadId !== _lhLoadId) return;
    if (loading) loading.style.display = 'none';
    if (empty) {
      empty.style.display  = 'block';
      empty.textContent    = 'Failed to load tests. Please refresh.';
    }
  }
};

window.startListeningTest = function (slug) {
  if (window.showSection) window.showSection('listening_test', true, slug);
};
