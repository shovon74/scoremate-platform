/**
 * ScoreMate Speaking test — speaking_test.js
 * Page: /test/speaking/part<1|2|3> (templates/tests/speaking.html on
 * test_shell.html).
 *
 * One part per page. The student types the question or cue card, records
 * the answer and asks for a band score.
 *   - Recording: the browser's speech recognition writes a live transcript
 *     and, on the same microphone, MediaRecorder records the audio. Stop and
 *     record again to add to both (one recorder, paused and resumed);
 *     "Start again" clears them. An audio file can be uploaded instead (own
 *     question mode). Both the audio and the transcript are sent to the AI,
 *     which scores pronunciation from the audio. The audio is kept in memory
 *     only: never saved on this device and never stored by ScoreMate. With no
 *     audio recording the answer is scored from the transcript; with no live
 *     transcript, from the audio.
 *   - Timer: the top-bar clock counts down the recording time for the part
 *     (1:00, 2:00 or 1:30) and runs only while recording. At 0:00 recording
 *     stops, the answer locks and "Time's up" offers the band score; nothing
 *     is scored automatically.
 *   - Draft: question, transcript and time used are saved in this browser
 *     ("sm-test:speaking:part<n>"). The audio is not saved.
 *   - Result, in the same frame: left = question and transcript with the
 *     repeated words marked; right = band, the four criteria, tips, repeated
 *     words and a polished answer to listen to.
 * Scoring uses the existing API: /api/speaking/evaluate (JSON, or FormData
 * with the audio file).
 *
 * Bank tests (/test/speaking/<slug>/part<n>, conf.bank is set): the questions
 * are fixed and come with the page.
 *   - One answer per question: record, then "Next question". The timer is the
 *     part's stop time per answer (45 s, 2 min 15 s, 1 min 30 s).
 *   - "Listen to the question" reads it aloud with the browser's voice; it also
 *     reads each next question.
 *   - Part 2 starts with a preparation countdown (skippable).
 *   - The part is scored once, from all its answers: the topic is the
 *     questions, the transcript is each answer under its question.
 *   - Draft: answers, which question the student is on and the time used on
 *     each ("sm-test:speaking:<slug>:part<n>").
 */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const esc = v => window.TestShell.esc(v);
  const clock = sec => `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
  const words = text => {
    const t = String(text || '').trim();
    return t ? t.split(/\s+/).length : 0;
  };

  const SP = {
    conf: null,         // from #speakingPart
    shell: null,
    text: '',           // final transcript
    interim: '',        // words still being recognised
    recording: false,
    timeUp: false,
    scoring: false,
    result: null,
    audio: null,        // uploaded File
    bank: null,         // bank test: {slug, questions, cue_card, prep, part_urls}
    answers: [],        // bank test: [{text, elapsed, timeUp}] per question
    index: 0,           // bank test: the question being answered
    prepping: false,    // Part 2 preparation countdown running
    prepId: 0,
    stream: null,       // the microphone, while an answer is being recorded
    rec: null,          // MediaRecorder of the current answer (paused between recordings)
    chunks: [],         // its audio so far
    clips: [],          // finished recordings, one Blob per question (own question: [0])
    audioFailed: false, // the browser refused or cannot record audio: score from the transcript
    recognition: null,
    clockId: 0,
  };

  /* ── Bank tests ───────────────────────────────────────── */
  // What the examiner says for question i (Part 2: the whole cue card)
  function questionText(i) {
    const card = SP.bank.cue_card;
    if (!card) return SP.bank.questions[i].text;
    return [card.intro, 'You should say:', ...card.points, card.closing].filter(Boolean).join('. ');
  }

  // The questions as the "topic" the part is scored against
  function topicText() {
    const card = SP.bank.cue_card;
    if (card) return [card.intro, 'You should say:', ...card.points.map(p => `- ${p}`), card.closing].filter(Boolean).join('\n');
    const lines = [];
    let topic = null;
    SP.bank.questions.forEach((q, i) => {
      if (q.topic !== topic) { topic = q.topic; if (topic) lines.push(`Topic: ${topic}`); }
      lines.push(`${i + 1}. ${q.text}`);
    });
    return lines.join('\n');
  }

  // Each answer under its question; a missing answer says so
  function transcriptText() {
    // Spoken but not transcribed (a browser with no live transcription): the audio is the answer
    const spoken = i => SP.clips[i] || (i === SP.index && SP.rec);
    if (SP.bank.cue_card) return SP.answers[0].text.trim() || (spoken(0) ? '(no transcript: the answer is in the recording)' : '');
    return SP.bank.questions.map((q, i) =>
      `Question ${i + 1}: ${q.text}\nAnswer: ${SP.answers[i].text.trim()
        || (spoken(i) ? '(no transcript: the answer is in the recording)' : '(no answer)')}`).join('\n\n');
  }

  function commitCurrent() {
    if (!SP.bank) return;
    SP.answers[SP.index] = { text: SP.text, elapsed: Math.min(SP.shell.elapsed(), SP.conf.limit), timeUp: SP.timeUp };
  }

  function snapshotAnswers() {
    commitCurrent();
    return SP.answers.map(a => ({ ...a }));
  }

  function showQuestion() {
    const n = SP.bank.questions.length;
    if (n > 1 && $('spQLabel')) $('spQLabel').textContent = `Question ${SP.index + 1} of ${n}`;
    document.querySelectorAll('.sp-qs__item').forEach(li => {
      const i = Number(li.dataset.q);
      li.classList.toggle('is-current', i === SP.index);
      li.classList.toggle('is-done', i !== SP.index && words(SP.answers[i] && SP.answers[i].text) > 0);
      if (i === SP.index && li.scrollIntoView) li.scrollIntoView({ block: 'nearest' });
    });
    $('spNextQ').hidden = n < 2 || SP.index >= n - 1;
  }

  function speakQuestion(i) {
    if (window.speechSynthesis && SP.bank) speak('male', questionText(i === undefined ? SP.index : i));
  }

  async function nextQuestion() {
    if (!SP.bank || SP.result || SP.index >= SP.bank.questions.length - 1) return;
    stopRecording();
    const clip = await finishAudio(); // this answer's audio is complete
    if (clip) SP.clips[SP.index] = clip;
    hidePlayback();
    commitCurrent();
    const i = SP.index + 1;
    const a = SP.answers[i];
    SP.index = i;
    SP.text = a.text;
    SP.interim = '';
    SP.timeUp = a.timeUp;
    const shell = SP.shell;
    shell.timer.elapsedBefore = a.elapsed;
    shell.timer.zeroFired = false;
    $('testShell').classList.toggle('is-timeup', SP.timeUp);
    $('tsTimerBox').classList.remove('is-low', 'is-over');
    $('tsTimer').textContent = window.TestShell.formatClock(SP.timeUp ? 0 : SP.conf.limit - a.elapsed);
    $('spTimerLabel').textContent = SP.timeUp ? 'time’s up' : (a.elapsed ? '' : 'starts when you record');
    renderTranscript();
    updateClock();
    updateControls();
    showQuestion();
    shell.save();
    speakQuestion(); // the click is the gesture the browser needs to play it
  }

  // Part 2: one minute to prepare before the answer
  function startPrep() {
    let left = SP.bank.prep;
    SP.prepping = true;
    const paint = () => { $('spPrepClock').textContent = window.TestShell.formatClock(left); };
    paint();
    $('spPrep').hidden = false;
    SP.prepId = setInterval(() => { left -= 1; paint(); if (left <= 0) endPrep(); }, 1000);
    updateControls();
  }

  function endPrep() {
    clearInterval(SP.prepId);
    SP.prepping = false;
    if ($('spPrep')) $('spPrep').hidden = true;
    updateControls();
  }

  // The result page: every question with its answer, repeated words marked
  function showBankAnswers(rep, used) {
    const total = SP.answers.reduce((n, a) => n + words(a.text), 0);
    const answered = SP.answers.filter(a => words(a.text)).length;
    const meta = [`${answered} of ${SP.answers.length} answered`, total ? `${total} words` : '',
      used ? `${clock(Math.min(used, SP.conf.limit))} on the last answer` : '',
      SP.clips.some(Boolean) ? 'recordings scored' : ''].filter(Boolean).join(' · ');
    const card = SP.bank.cue_card;
    const items = SP.bank.questions.map((q, i) => {
      const text = SP.answers[i].text.trim();
      const question = card
        ? `<b>${esc(card.intro)}</b><br>You should say:<br>${card.points.map(p => `• ${esc(p)}`).join('<br>')}${card.closing ? `<br>${esc(card.closing)}` : ''}`
        : esc(q.text);
      return `<div class="wt-field">
          <span class="wt-label">${card ? 'Cue card' : `Question ${i + 1}`}</span>
          <div class="wt-question-text">${question}</div>
          ${text ? `<div class="wt-answer-text sp-answer-text">${markedTranscript(text, rep)}</div>`
                 : '<p class="wt-issues__none">No answer.</p>'}
          ${SP.clips[i] ? `<audio class="sp-answer-audio" controls preload="metadata" src="${blobUrl(SP.clips[i])}" aria-label="Your recording"></audio>` : ''}
        </div>`;
    }).join('');
    $('spPrompt').innerHTML = `
      <header class="passage-head">
        <h2 class="passage-label">Speaking Part ${SP.conf.part} · ${esc(SP.conf.name)}</h2>
        <p class="passage-meta">${esc(meta)}${rep.length ? ' · repeated words marked' : ''}</p>
      </header>
      ${items}`;
  }

  /* ── Boot ─────────────────────────────────────────────── */
  function boot() {
    const el = $('speakingPart');
    if (!el || !window.TestShell) return;
    SP.conf = JSON.parse(el.textContent);
    SP.bank = SP.conf.bank || null;
    if (SP.bank) SP.answers = SP.bank.questions.map(() => ({ text: '', elapsed: 0, timeUp: false }));

    const shell = window.TestShell.create({
      skill: 'speaking',
      id: SP.bank ? `${SP.bank.slug}:part${SP.conf.part}` : `part${SP.conf.part}`,
      parts: [],
      timer: null, // runs only while recording
      collect: () => (SP.bank
        ? { answers: snapshotAnswers(), index: SP.index, total: SP.bank.questions.length }
        : { topic: $('spTopic').value, transcript: SP.text, timeUp: SP.timeUp }),
      onSubmit: () => askScore(),
      onSaved: () => { $('spSaved').textContent = 'Draft saved'; },
      exit: {
        title: 'Leave this part?',
        body: SP.bank
          ? '<p>Your answers are saved on this device. The recording itself is not kept.</p>'
          : '<p>Your question and transcript are saved on this device. The recording itself is not kept.</p>',
        onLeave: () => { stopRecording(); SP.shell.save(); },
      },
    });
    SP.shell = shell;

    const d = shell.draft;
    if (d && SP.bank) {
      (d.answers || []).slice(0, SP.answers.length).forEach((a, i) => {
        SP.answers[i] = { text: String((a && a.text) || ''), elapsed: Number(a && a.elapsed) || 0, timeUp: !!(a && a.timeUp) };
      });
      SP.index = Math.max(0, Math.min(Number(d.index) || 0, SP.answers.length - 1));
      const a = SP.answers[SP.index];
      SP.text = a.text;
      SP.timeUp = a.timeUp;
    } else if (d) {
      $('spTopic').value = d.topic || '';
      SP.text = d.transcript || '';
      SP.timeUp = !!d.timeUp;
    }
    shell.start();
    shell.timer.limit = SP.conf.limit;
    shell.timer.elapsedBefore = SP.bank ? SP.answers[SP.index].elapsed
      : (d && d._shell && d._shell.elapsed) || 0;
    if (d) $('spSaved').textContent = 'Draft restored';

    setupRecognition();
    renderTranscript();
    updateClock();
    if (SP.bank) {
      showQuestion();
      // Part 2: preparation time, unless the student has already started to answer
      if (SP.bank.prep && !SP.text && !SP.timeUp && !shell.timer.elapsedBefore) startPrep();
      else if ($('spPrep')) $('spPrep').hidden = true;
    }
    if (SP.timeUp) lockForTimeUp(false);
    else if (shell.timer.elapsedBefore) {
      $('spTimerLabel').textContent = '';
      const left = SP.conf.limit - shell.timer.elapsedBefore;
      $('tsTimer').textContent = window.TestShell.formatClock(left);
      $('tsTimerBox').classList.toggle('is-low', left <= SP.conf.warn);
    }
    updateControls();
    partStatus();

    $('spMic').addEventListener('click', () => (SP.recording ? stopRecording() : startRecording()));
    $('spRestart').addEventListener('click', startAgain);
    if (SP.bank) {
      $('spNextQ').addEventListener('click', nextQuestion);
      document.querySelectorAll('.sp-listen').forEach(b => {
        if (!window.speechSynthesis) b.hidden = true;
        else b.addEventListener('click', () => speakQuestion(b.dataset.listen === undefined ? undefined : Number(b.dataset.listen)));
      });
      if ($('spPrepSkip')) $('spPrepSkip').addEventListener('click', endPrep);
    } else {
      $('spTopic').addEventListener('input', () => shell.saveSoon());
      $('spAudio').addEventListener('change', () => { if ($('spAudio').files[0]) setAudio($('spAudio').files[0]); });
      $('spRemoveFile').addEventListener('click', () => setAudio(null));
    }
    if (audioSupported()) $('spPrivacy').hidden = false;
    window.addEventListener('pagehide', discardAudio);
    window.addEventListener('beforeunload', e => {
      if (SP.scoring) { e.preventDefault(); e.returnValue = ''; return ''; }
    });
  }

  /* ── Audio recording ──────────────────────────────────── */
  // The same microphone as the live transcript. One MediaRecorder per answer,
  // paused when the student stops and resumed when they carry on, so the
  // answer is one valid file. It stays in memory: it is never saved on this
  // device and never stored by ScoreMate, only sent when the answer is scored.
  const audioSupported = () => !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  const canRecord = () => !!SP.recognition || (audioSupported() && !SP.audioFailed);
  const extOf = blob => (/ogg/.test(blob.type) ? 'ogg' : /mp4/.test(blob.type) ? 'm4a' : 'webm');

  async function startAudio() {
    if (!audioSupported() || SP.audioFailed) return;
    try {
      if (SP.rec && SP.rec.state === 'paused') { SP.rec.resume(); return; }
      if (SP.rec) return;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!SP.recording || SP.rec) { stream.getTracks().forEach(t => t.stop()); return; } // stopped while the browser asked
      SP.stream = stream;
      SP.chunks = [];
      const rec = new MediaRecorder(stream);
      rec.ondataavailable = e => {
        if (e.data && e.data.size) SP.chunks.push(e.data);
        if (SP.flush) { const f = SP.flush; SP.flush = null; f(); }
      };
      rec.start(1000);
      SP.rec = rec;
    } catch (e) {
      // Refused or no microphone: carry on with the transcript alone
      SP.audioFailed = true;
      releaseAudio();
      if (!SP.recognition) {
        stopRecording();
        SP.shell.dialog({
          title: 'Allow the microphone',
          body: '<p>Your browser blocked the microphone. Allow it for this site (the icon next to the address bar), then press the microphone again.</p>',
        });
        SP.audioFailed = false;
      }
    }
  }

  function pauseAudio() {
    if (SP.rec && SP.rec.state === 'recording') { try { SP.rec.pause(); } catch (e) { /* already stopped */ } }
  }

  function releaseAudio() {
    if (SP.stream) SP.stream.getTracks().forEach(t => t.stop());
    SP.stream = null;
  }

  // Ends this answer's recording and gives the Blob (null if nothing was recorded)
  function finishAudio() {
    const rec = SP.rec;
    if (!rec) { releaseAudio(); return Promise.resolve(null); }
    SP.rec = null;
    return new Promise(resolve => {
      const done = () => {
        const blob = SP.chunks.length ? new Blob(SP.chunks, { type: rec.mimeType || 'audio/webm' }) : null;
        SP.chunks = [];
        releaseAudio();
        resolve(blob);
      };
      if (rec.state === 'inactive') { done(); return; }
      rec.onstop = done;
      try { rec.stop(); } catch (e) { done(); }
    });
  }

  // The student's own recording, played on this device only (a local blob URL)
  const blobUrl = blob => URL.createObjectURL(blob);

  function hidePlayback() {
    const a = $('spPlayback');
    if (!a) return;
    a.pause();
    if (a.src) URL.revokeObjectURL(a.src);
    a.removeAttribute('src');
    a.load();
    $('spPlaybackBox').hidden = true;
  }

  // After the student stops: what has been recorded for this answer so far
  async function showPlayback() {
    if (!$('spPlayback') || SP.result) return;
    let blob = SP.clips[SP.index] || null;
    const rec = SP.rec;
    if (rec && rec.state !== 'inactive') {
      await new Promise(resolve => {
        SP.flush = resolve;
        try { rec.requestData(); } catch (e) { resolve(); }
        setTimeout(resolve, 600);
      });
      SP.flush = null;
      if (SP.chunks.length) blob = new Blob(SP.chunks, { type: rec.mimeType || 'audio/webm' });
    }
    if (SP.recording || SP.result || !blob) return; // started again meanwhile
    hidePlayback();
    $('spPlayback').src = blobUrl(blob);
    $('spPlaybackBox').hidden = false;
  }

  function discardAudio() {
    const rec = SP.rec;
    SP.rec = null;
    SP.chunks = [];
    if (rec && rec.state !== 'inactive') { rec.ondataavailable = null; rec.onstop = null; try { rec.stop(); } catch (e) { /* done */ } }
    releaseAudio();
  }

  /* ── Speech recognition ───────────────────────────────── */
  function setupRecognition() {
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) {
      // No live transcript: the recording alone is scored, if the browser can record
      $('spNoSupport').textContent = audioSupported()
        ? 'Live transcription does not work in this browser, so you will not see your words here. Your voice is still recorded and scored. For a transcript, use Chrome or Edge.'
        : $('spNoSupport').textContent;
      $('spNoSupport').hidden = false;
      return;
    }
    const rec = new Rec();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = 'en-GB';
    rec.onresult = event => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const piece = event.results[i][0].transcript;
        if (event.results[i].isFinal) SP.text = joinText(SP.text, piece);
        else interim += piece;
      }
      SP.interim = interim.trim();
      renderTranscript();
      SP.shell.saveSoon();
    };
    rec.onerror = event => {
      if (event.error === 'no-speech' || event.error === 'aborted') return;
      stopRecording();
      const blocked = event.error === 'not-allowed' || event.error === 'service-not-allowed';
      SP.shell.dialog({
        title: blocked ? 'Allow the microphone' : 'Recording stopped',
        body: blocked
          ? '<p>Your browser blocked the microphone. Allow it for this site (the icon next to the address bar), then press the microphone again.</p>'
          : `<p>Speech recognition stopped (${esc(event.error)}). Press the microphone to carry on${SP.bank ? '' : ', or upload an audio file'}.</p>`,
      });
    };
    // Chrome ends a session after a pause; carry on while the student is recording
    rec.onend = () => {
      if (SP.interim) { SP.text = joinText(SP.text, SP.interim); SP.interim = ''; renderTranscript(); }
      if (SP.recording) {
        try { rec.start(); } catch (e) { stopRecording(); }
      }
    };
    SP.recognition = rec;
  }

  function joinText(a, b) {
    b = String(b || '').trim();
    if (!b) return a;
    return a ? `${a.trimEnd()} ${b}` : b;
  }

  /* ── Recording ────────────────────────────────────────── */
  function startRecording() {
    if (SP.recording || SP.timeUp || SP.result || !canRecord() || SP.prepping) return;
    if (SP.audio) setAudio(null);
    hidePlayback();
    SP.recording = true;
    if (SP.recognition) { try { SP.recognition.start(); } catch (e) { /* already started */ } }
    startAudio();
    $('spTimerLabel').textContent = '';
    const shell = SP.shell;
    shell.timer.zeroFired = false;
    shell.startTimer(timerConfig(), shell.timer.elapsedBefore);
    SP.clockId = setInterval(updateClock, 250);
    updateClock();
    updateControls();
  }

  function stopRecording() {
    if (!SP.recording) return;
    SP.recording = false;
    if (SP.recognition) { try { SP.recognition.stop(); } catch (e) { /* not started */ } }
    pauseAudio();
    SP.shell.stopTimer();
    clearInterval(SP.clockId);
    updateClock();
    updateControls();
    SP.shell.save();
    showPlayback();
  }

  function timerConfig() {
    return { limit: SP.conf.limit, warn: SP.conf.warn, atZero: 'stop', onZero: () => { stopRecording(); lockForTimeUp(true); } };
  }

  async function startAgain() {
    if (SP.result) return;
    if (SP.text || SP.timeUp) {
      const v = await SP.shell.dialog({
        title: 'Start again?',
        body: SP.bank
          ? '<p>Your transcript for this question is cleared and the recording time starts again.</p>'
          : '<p>Your transcript is cleared and the recording time starts again. Your question stays.</p>',
        actions: [
          { label: 'Keep it', value: '', kind: 'outline' },
          { label: 'Start again', value: 'yes', kind: 'primary' },
        ],
      });
      if (v !== 'yes') return;
    }
    stopRecording();
    discardAudio();
    SP.flush = null;
    hidePlayback();
    SP.clips[SP.index] = null;
    SP.text = '';
    SP.interim = '';
    SP.timeUp = false;
    const shell = SP.shell;
    shell.timer.elapsedBefore = 0;
    shell.timer.zeroFired = false;
    $('testShell').classList.remove('is-timeup');
    const box = $('tsTimerBox');
    box.classList.remove('is-low', 'is-over');
    $('tsTimer').textContent = window.TestShell.formatClock(SP.conf.limit);
    $('spTimerLabel').textContent = 'starts when you record';
    renderTranscript();
    updateClock();
    updateControls();
    shell.save();
  }

  async function lockForTimeUp(announce) {
    SP.timeUp = true;
    $('testShell').classList.add('is-timeup');
    $('tsTimer').textContent = window.TestShell.formatClock(0);
    $('spTimerLabel').textContent = 'time’s up';
    SP.shell.timer.elapsedBefore = Math.max(SP.shell.timer.elapsedBefore, SP.conf.limit);
    updateClock();
    updateControls();
    SP.shell.save();
    if (!announce) return;
    const n = words(SP.text);
    const more = SP.bank && SP.index < SP.bank.questions.length - 1; // another question follows
    const v = await SP.shell.dialog({
      title: 'Time’s up',
      body: `<p>You have used the ${clock(SP.conf.limit)} for this ${SP.bank ? 'answer' : 'part'}. Recording has stopped`
        + (n ? ` with <b>${n}</b> ${n === 1 ? 'word' : 'words'} in your transcript` : '') + '.</p>'
        + (more ? '<p>Go to the next question, or press “Start again” to record this answer again.</p>'
          : '<p>Get your band score now, or press “Start again” to record a new answer.</p>'),
      actions: [
        { label: 'Not now', value: '', kind: 'outline' },
        more ? { label: 'Next question', value: 'next', kind: 'primary' }
          : { label: 'Get my band score', value: 'score', kind: 'primary' },
      ],
    });
    if (v === 'score') askScore();
    if (v === 'next') nextQuestion();
  }

  /* ── Audio upload ─────────────────────────────────────── */
  function setAudio(file) {
    $('spAudio').value = '';
    if (file && !(file.type.startsWith('audio/') || /\.(mp3|m4a|wav|ogg|webm|aac|flac)$/i.test(file.name))) {
      SP.shell.dialog({ title: 'That file is not audio', body: '<p>Upload an MP3, M4A, WAV, OGG or WebM recording.</p>' });
      return;
    }
    if (file && file.size > 20 * 1024 * 1024) {
      SP.shell.dialog({ title: 'That file is too large', body: '<p>Upload a recording of 20 MB or less.</p>' });
      return;
    }
    if (file) { stopRecording(); discardAudio(); SP.clips[0] = null; }
    SP.audio = file;
    $('spFile').hidden = !file;
    $('spFileName').textContent = file ? file.name : '';
    updateControls();
  }

  /* ── Display ──────────────────────────────────────────── */
  function renderTranscript() {
    const box = $('spTranscript');
    if (!SP.text && !SP.interim) {
      box.innerHTML = '<span class="sp-transcript__empty">Press the microphone and answer out loud. Your words appear here as you speak.</span>';
      return;
    }
    box.innerHTML = esc(SP.text) + (SP.interim ? ` <span class="sp-transcript__interim">${esc(SP.interim)}</span>` : '');
    box.scrollTop = box.scrollHeight;
  }

  function updateClock() {
    const used = Math.min(SP.shell.elapsed(), SP.conf.limit);
    $('spClock').textContent = clock(used);
  }

  function updateControls() {
    const root = $('testShell');
    root.classList.toggle('is-recording', SP.recording);
    const mic = $('spMic');
    mic.disabled = SP.timeUp || !canRecord() || !!SP.result || SP.prepping;
    mic.setAttribute('aria-label', SP.recording ? 'Stop recording' : 'Start recording');
    $('spRestart').disabled = SP.recording || !!SP.result || !(SP.text || SP.timeUp || SP.shell.elapsed());
    const next = $('spNextQ');
    if (next) next.disabled = SP.recording || !!SP.result || !(SP.text || SP.timeUp || SP.shell.elapsed());
    let status = 'Ready to record';
    if (SP.prepping) status = 'Preparing · plan what you will say';
    else if (SP.recording) status = 'Recording';
    else if (SP.timeUp) status = 'Time’s up · answer locked';
    else if (SP.audio) status = 'Audio file ready';
    else if (SP.text || SP.shell.elapsed()) status = 'Paused · press the microphone to carry on';
    $('spStatus').textContent = status;
  }

  // A scored part is remembered on this device for the bottom bar
  const DONE_KEY = n => `sm-test-done:speaking:${SP.bank ? SP.bank.slug + ':' : ''}part${n}`;
  const WEEK = 7 * 24 * 60 * 60 * 1000;
  function loadDone(n) {
    try {
      const d = JSON.parse(localStorage.getItem(DONE_KEY(n)) || 'null');
      return d && Date.now() - (d.at || 0) < WEEK ? d : null;
    } catch (e) { return null; }
  }
  function saveDone(n, band) {
    try { localStorage.setItem(DONE_KEY(n), JSON.stringify({ band, at: Date.now() })); } catch (e) { /* private mode */ }
  }

  // Bottom bar: where each part stands (other parts from their saved drafts
  // and scores)
  function partStatus(scored) {
    document.querySelectorAll('#spParts .sp-parts__item').forEach(li => {
      const n = Number(li.dataset.part);
      const state = li.querySelector('.sp-parts__state');
      li.classList.remove('is-draft', 'is-done');
      if (n === SP.conf.part) {
        const band = scored && num(SP.result.overall_band);
        state.textContent = scored ? (band != null ? `band ${band.toFixed(1)}` : 'scored') : 'now';
        if (scored) li.classList.add('is-done');
        return;
      }
      const d = window.TestShell.Drafts.load(window.TestShell.Drafts.key('speaking', SP.bank ? `${SP.bank.slug}:part${n}` : `part${n}`));
      const has = d && (SP.bank ? (d.answers || []).some(a => words(a && a.text)) : String(d.transcript || '').trim());
      const done = loadDone(n);
      if (has && !(done && done.at > d.savedAt)) {
        state.textContent = 'draft saved';
        li.classList.add('is-draft');
      } else if (done) {
        state.textContent = done.band != null ? `band ${Number(done.band).toFixed(1)}` : 'scored';
        li.classList.add('is-done');
      } else state.textContent = 'not started';
    });
  }

  /* ── Scoring ──────────────────────────────────────────── */
  async function askScore() {
    if (SP.scoring || SP.result) return;
    stopRecording();
    const shell = SP.shell;
    if (SP.bank) {
      commitCurrent();
      return askScoreBank();
    }
    const topic = $('spTopic').value.trim();
    const transcript = SP.text.trim();

    if (!topic) {
      await shell.dialog({ title: `Add the ${SP.conf.topic_label.toLowerCase()} first`, body: '<p>Type it into the box on the left, so your answer can be scored against it.</p>' });
      $('spTopic').focus();
      return;
    }
    if (!transcript && !SP.audio && !SP.rec && !SP.clips[0]) {
      await shell.dialog({ title: 'Record your answer first', body: '<p>Press the microphone and answer out loud, or upload an audio file.</p>' });
      return;
    }
    const short = !SP.audio && shell.elapsed() < SP.conf.aim_min
      ? `<p>You spoke for <b>${clock(shell.elapsed())}</b>. A Part ${SP.conf.part} answer is usually longer, and a short answer loses marks.</p>` : '';
    const v = await shell.dialog({
      title: 'Get your band score?',
      body: short + '<p>Your answer is scored on the four IELTS criteria. You can’t add to it after this.</p>',
      actions: [
        { label: 'Keep going', value: '', kind: 'outline' },
        { label: 'Get my band score', value: 'score', kind: 'primary' },
      ],
    });
    if (v === 'score') score(topic, transcript);
  }

  // Bank test: all answers of the part are scored together
  async function askScoreBank() {
    const shell = SP.shell;
    // An answer is anything said: words in the transcript, or a recording
    const empty = SP.answers.map((a, i) => (words(a.text) || SP.clips[i] || (i === SP.index && SP.rec) ? 0 : i + 1)).filter(Boolean);
    if (empty.length === SP.answers.length) {
      await shell.dialog({ title: 'Record your answer first', body: '<p>Press the microphone and answer out loud.</p>' });
      return;
    }
    const missing = empty.length
      ? `<p>You have not answered ${empty.length === 1 ? 'question' : 'questions'} <b>${empty.join(', ')}</b>. ${empty.length === 1 ? 'It is' : 'They are'} scored as no answer.</p>` : '';
    const v = await shell.dialog({
      title: 'Get your band score?',
      body: missing + '<p>Your answers are scored together on the four IELTS criteria. You can’t add to them after this.</p>',
      actions: [
        { label: 'Keep going', value: '', kind: 'outline' },
        { label: 'Get my band score', value: 'score', kind: 'primary' },
      ],
    });
    if (v === 'score') score(topicText(), transcriptText());
  }

  // What the AI gets for a bank part: [{label, blob}] when every answered question has a recording
  function bankClips() {
    const clips = [];
    for (let i = 0; i < SP.answers.length; i++) {
      const spoke = words(SP.answers[i].text) || SP.clips[i];
      if (!spoke) continue;
      if (!SP.clips[i]) return []; // one answer has no audio (page reloaded, recorder refused): transcript only
      clips.push({ label: SP.bank.cue_card ? 'the Part 2 cue card answer' : `Question ${i + 1}: ${SP.bank.questions[i].text}`, blob: SP.clips[i] });
    }
    return clips;
  }

  async function score(topic, transcript) {
    const shell = SP.shell;
    SP.scoring = true;
    shell.save();
    const primary = $('tsPrimary');
    if (primary) { primary.disabled = true; primary.textContent = 'Scoring…'; }
    shell.dialog({
      title: 'Scoring your answer…',
      body: '<div class="wt-scoring"><span class="wt-spinner" aria-hidden="true"></span><p>This usually takes 20 to 40 seconds. Please keep this page open.</p></div>',
      actions: [],
      dismissible: false,
    });

    try {
      const part = SP.conf.part;
      const test_slug = SP.bank ? SP.bank.slug : undefined; // a bank part is saved against its test
      const last = await finishAudio(); // the answer being given when "Get my band score" was pressed
      if (last) SP.clips[SP.index] = last;
      // The audio to send: an uploaded file, else the recordings (all of them, or none)
      const clips = SP.audio ? [{ label: '', blob: SP.audio }]
        : SP.bank ? bankClips()
        : (SP.clips[0] ? [{ label: '', blob: SP.clips[0] }] : []);
      const bytes = clips.reduce((n, c) => n + c.blob.size, 0);
      let request;
      if (clips.length && bytes <= 25 * 1024 * 1024) {
        const form = new FormData();
        form.append('part', part);
        form.append('topic', topic);
        form.append('transcript', transcript);
        if (test_slug) form.append('test_slug', test_slug);
        if (SP.bank) form.append('audio_labels', JSON.stringify(clips.map(c => c.label)));
        clips.forEach((c, i) => form.append('audio_file', c.blob, SP.audio ? SP.audio.name : `answer-${i + 1}.${extOf(c.blob)}`));
        request = fetch('/api/speaking/evaluate', { method: 'POST', body: form });
      } else {
        request = fetch('/api/speaking/evaluate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ part, topic, transcript, test_slug }),
        });
      }
      const data = await window.TestShell.callApi(request); // throws a message safe to show
      if (!data.evaluation) throw new Error('Something went wrong on our side. Please try again.');
      SP.scoring = false;
      shell.closeDialog();
      const used = shell.elapsed();
      shell.finish(); // the draft is no longer needed
      showResult(topic, transcript, data.evaluation, used);
    } catch (err) {
      SP.scoring = false;
      if (primary) { primary.disabled = false; primary.textContent = 'Get my band score'; }
      const again = await shell.dialog({
        title: 'Your answer was not scored',
        body: window.TestShell.errorHtml(err, SP.bank ? 'Your answers are still saved on this device.'
          : 'Your question and transcript are still saved on this device.'),
        actions: [
          { label: 'Close', value: '', kind: 'outline' },
          { label: 'Try again', value: 'retry', kind: 'primary' },
        ],
      });
      if (again === 'retry') score(topic, transcript);
    }
  }

  /* ── Result ───────────────────────────────────────────── */
  const num = v => (Number.isFinite(Number(v)) ? Number(v) : null);
  const band1 = v => (num(v) == null ? '–' : num(v).toFixed(1));

  // The transcript, escaped, with each repeated word or phrase marked
  function markedTranscript(text, repeated) {
    let html = esc(text);
    const phrases = [...new Set(repeated.map(w => esc(String(w || '').trim())).filter(Boolean))]
      .sort((a, b) => b.length - a.length)
      .map(p => {
        const body = p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        return (/^\w/.test(p) ? '\\b' : '') + body + (/\w$/.test(p) ? '\\b' : '');
      });
    if (phrases.length) {
      html = html.replace(new RegExp(phrases.join('|'), 'gi'), m => `<mark class="sp-rep">${m}</mark>`);
    }
    return html;
  }

  const BULB = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2Z"/></svg>';
  const PLAY = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>';

  function feedbackHtml(e) {
    const crits = [
      ['Fluency and coherence', e.fluency_score, e.fluency_feedback],
      ['Lexical resource', e.lexical_score, e.lexical_feedback],
      ['Grammatical range and accuracy', e.grammar_score, e.grammar_feedback],
      ['Pronunciation', e.pronunciation_score, e.pronunciation_feedback],
    ].map(([name, b, text]) => `
      <div class="wr-crit">
        <div class="wr-crit__row"><span>${name}</span><span>${band1(b)}</span></div>
        <div class="sm-progress"><div class="sm-progress__fill" style="width:${Math.max(0, Math.min(100, (num(b) || 0) / 9 * 100)).toFixed(0)}%"></div></div>
        ${text ? `<p class="wr-crit__text">${esc(text)}</p>` : ''}
      </div>`).join('');
    const tips = Array.isArray(e.main_tips) ? e.main_tips.filter(Boolean) : [];
    const tipHtml = tips.length
      ? `<div class="wr-tip">${BULB}<span><b>What to work on first:</b> ${tips.map(esc).join(' ')}</span></div>` : '';
    return `<div class="wr-result">
        <div class="wr-result__top">
          <div class="wr-ring"><span class="sm-num">${band1(e.overall_band)}</span><small>overall</small></div>
          <div><h2 class="sm-h3">Your band score</h2><span class="sm-meta">Speaking Part ${SP.conf.part} · scored on 4 criteria</span></div>
        </div>
        <div class="wr-crits">${crits}</div>
        ${tipHtml}
      </div>`;
  }

  function extrasHtml(e) {
    const rep = Array.isArray(e.repetitive_words) ? e.repetitive_words.filter(Boolean) : [];
    const repHtml = rep.length
      ? `<ul class="sp-chips">${rep.map(w => `<li class="sp-chip">${esc(w)}</li>`).join('')}</ul>`
      : '<p class="wt-issues__none">No words were repeated more than needed.</p>';
    const polished = String(e.polished_transcript || '').trim();
    const voice = 'speechSynthesis' in window;
    return `
      <section class="wt-issues">
        <h3 class="wt-issues__title">Words you repeat${rep.length ? ` <span class="wt-issues__count">${rep.length}</span>` : ''}</h3>
        ${repHtml}
      </section>
      ${polished ? `<section class="wt-issues">
        <div class="sp-polished__head">
          <h3 class="wt-issues__title">Polished answer</h3>
          ${voice ? `<span class="sp-polished__voices">
            <button type="button" class="ts-btn sp-voice" data-voice="female">${PLAY}Female voice</button>
            <button type="button" class="ts-btn sp-voice" data-voice="male">${PLAY}Male voice</button>
          </span>` : ''}
        </div>
        <p class="sp-polished" id="spPolished">${esc(polished)}</p>
      </section>` : ''}`;
  }

  function speak(gender, text) {
    text = text || ($('spPolished') ? $('spPolished').textContent : '');
    if (!text || !window.speechSynthesis) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices().filter(v => /^en/i.test(v.lang));
    const pick = gender === 'male'
      ? voices.find(v => /male|david|daniel|george|ryan/i.test(v.name) && !/female/i.test(v.name))
      : voices.find(v => /female|zira|hazel|susan|libby|sonia/i.test(v.name));
    if (pick || voices[0]) u.voice = pick || voices[0];
    u.rate = 0.95;
    window.speechSynthesis.speak(u);
  }

  function showResult(topic, transcript, e, used) {
    SP.result = e;
    const shell = SP.shell;
    const root = $('testShell');
    root.classList.remove('is-timeup', 'is-recording');
    root.classList.add('is-result');

    const timer = $('tsTimerBox');
    if (timer) {
      timer.classList.remove('is-low', 'is-over');
      timer.classList.add('is-band');
      timer.innerHTML = num(e.overall_band) != null ? `Band <b>${band1(e.overall_band)}</b>` : 'Scored';
    }
    const primary = $('tsPrimary');
    if (primary) {
      const fresh = primary.cloneNode(false); // drops the score handler
      fresh.disabled = false;
      fresh.textContent = 'Back to tests';
      fresh.addEventListener('click', () => shell.leave());
      primary.replaceWith(fresh);
    }

    // Left: the question and the answer as it was scored
    const rep = Array.isArray(e.repetitive_words) ? e.repetitive_words : [];
    if (SP.bank) {
      showBankAnswers(rep, used);
    } else {
    const meta = [transcript ? `${words(transcript)} words` : '', used ? `${clock(Math.min(used, SP.conf.limit))} recorded` : '',
      SP.audio ? `audio file: ${SP.audio.name}` : (SP.clips[0] ? 'recording scored' : '')].filter(Boolean).join(' · ');
    const answer = transcript
      ? `<div class="wt-answer-text sp-answer-text">${markedTranscript(transcript, rep)}</div>`
      : '<p class="wt-issues__none">Your audio file was scored. No live transcript was made in the browser.</p>';
    $('spPrompt').innerHTML = `
      <header class="passage-head">
        <h2 class="passage-label">Speaking Part ${SP.conf.part} · ${esc(SP.conf.name)}</h2>
        <p class="passage-meta">${esc(meta)}</p>
      </header>
      <div class="wt-field">
        <span class="wt-label">${esc(SP.conf.topic_label)}</span>
        <div class="wt-question-text">${esc(topic)}</div>
      </div>
      <div class="wt-field">
        <span class="wt-label">Your answer${transcript && rep.length ? ' · repeated words marked' : ''}</span>
        ${answer}
        ${(SP.audio || SP.clips[0]) ? `<audio class="sp-answer-audio" controls preload="metadata" src="${blobUrl(SP.audio || SP.clips[0])}" aria-label="Your recording"></audio>` : ''}
      </div>`;
    }

    // Right: band, criteria and tips, then repeated words and the polished answer
    $('spRecorder').innerHTML = `<div class="wt-feedback">${feedbackHtml(e)}</div>${extrasHtml(e)}`;
    $('spRecorder').addEventListener('click', ev => {
      const btn = ev.target.closest('.sp-voice');
      if (btn) speak(btn.dataset.voice);
    });
    $('tsRight').scrollTo(0, 0);
    $('tsLeft').scrollTo(0, 0);
    saveDone(SP.conf.part, num(e.overall_band));
    partStatus(true);

    // Bottom: Try again keeps the question, with a fresh recording
    const next = $('spNext');
    if (next) next.remove();
    $('spSaved').outerHTML = `<span class="wt-result-actions">
        <button type="button" class="ts-btn" id="spTryAgain">Try again</button>
        <button type="button" class="ts-btn ts-btn--primary" id="spBack">Back to tests</button>
      </span>`;
    $('spBack').addEventListener('click', () => shell.leave());
    $('spTryAgain').addEventListener('click', () => {
      // A bank part starts fresh; your own question stays
      if (!SP.bank) window.TestShell.Drafts.save(shell.draftKey, { topic, transcript: '', timeUp: false, _shell: { elapsed: 0 } });
      window.location.reload();
    });
  }

  boot();
})();
