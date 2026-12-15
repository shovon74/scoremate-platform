/**
 * ScoreMate Reading test — reading_renderer.js
 * Page: /test/reading/<slug> (templates/tests/reading.html on test_shell.html).
 *
 * This file draws the passage and every question type, keeps the answers,
 * submits them for scoring and shows the review. The frame around it
 * (tabs, timer, navigator, Review marks, divider, Exit, dialogs, drafts)
 * is window.TestShell (static/js/test_shell.js).
 *
 * Timer: 60 minutes, quiet amber at 5 minutes, auto-submit at 0.
 * Drafts: answers, highlights, Skim mode and the shell state are saved in
 * this browser ("sm-test:reading:<slug>") so the test can be resumed.
 */

/* ────────────────────────────────────────────────────────────
   Module State
──────────────────────────────────────────────────────────── */
const ReadingTest = {
  testData: null,     // { title, slug, category, total_questions, time_limit, data }
  parts: [],          // [{ key, label, questions }] from the page
  currentPart: 0,     // 0-indexed part
  timeLimitSecs: 60 * 60,
  answers: {},        // { q_number: user_answer }
  highlights: {},     // { part_number: [{ s, e }] } text offsets in the passage
  skim: false,
  shell: null,
  highlighter: null,
  // Review-mode state
  submitted: false,
  _results: null,     // array from submit API
  _resultsMap: null,  // { q_number: result_object }
  _band: null,
};

/* ────────────────────────────────────────────────────────────
   Boot
──────────────────────────────────────────────────────────── */
function _bootReadingTest() {
  const dataEl = document.getElementById('readingTestData');
  if (!dataEl || !window.TestShell) return;

  const test = JSON.parse(dataEl.textContent);
  ReadingTest.testData = test;
  ReadingTest.parts = JSON.parse(document.getElementById('readingParts').textContent);
  ReadingTest.timeLimitSecs = (test.time_limit || 60) * 60;

  const shell = window.TestShell.create({
    skill: 'reading',
    id: test.slug,
    parts: ReadingTest.parts,
    timer: { limit: ReadingTest.timeLimitSecs, warn: 300, atZero: 'submit', onZero: _handleTimeUp },
    collect: () => ({
      answers: ReadingTest.answers,
      highlights: ReadingTest.highlights,
      skim: ReadingTest.skim,
    }),
    onPart: key => _switchPart(_partIndex(key)),
    onSubmit: () => submitReadingTest(),
    exit: {
      title: 'Leave the test?',
      body: '<p>Your answers are saved on this device. You can resume this test from the Reading tests list.</p>',
    },
  });
  ReadingTest.shell = shell;

  // Resume a saved draft
  const draft = shell.draft;
  if (draft) {
    ReadingTest.answers = draft.answers || {};
    ReadingTest.highlights = draft.highlights || {};
    ReadingTest.skim = !!draft.skim;
  }
  Object.entries(ReadingTest.answers).forEach(([n, v]) => shell.setAnswered(n, _hasValue(v)));

  // Highlighting in the passage
  const passageEl = document.getElementById('readingPassagePanel');
  ReadingTest.highlighter = new window.TestShell.Highlighter(passageEl, {
    get: () => ReadingTest.highlights[_currentPartNumber()] || [],
    set: ranges => {
      ReadingTest.highlights[_currentPartNumber()] = ranges;
      shell.saveSoon();
    },
  });

  // Skim mode: dims the questions so the passage can be read first
  const skim = document.getElementById('skimmingToggle');
  if (skim) {
    skim.checked = ReadingTest.skim;
    _applySkim();
    skim.addEventListener('change', () => {
      ReadingTest.skim = skim.checked;
      _applySkim();
      shell.saveSoon();
    });
  }

  shell.start();
}

function _applySkim() {
  const root = document.getElementById('testShell');
  if (root) root.dataset.skimming = ReadingTest.skim ? 'true' : 'false';
}

function _partIndex(key) {
  const parts = ReadingTest.testData?.data?.parts || [];
  const i = parts.findIndex(p => String(p.part_number) === String(key));
  return i < 0 ? 0 : i;
}

function _currentPartNumber() {
  const part = (ReadingTest.testData?.data?.parts || [])[ReadingTest.currentPart];
  return part ? part.part_number : ReadingTest.currentPart + 1;
}

function _hasValue(v) {
  return Array.isArray(v) ? v.length > 0 : String(v ?? '').trim() !== '';
}

/* ────────────────────────────────────────────────────────────
   Part switching (called by the shell's tabs and navigator)
──────────────────────────────────────────────────────────── */
function _switchPart(partIndex) {
  ReadingTest.currentPart = partIndex;
  const parts = ReadingTest.testData?.data?.parts || [];
  const part = parts[partIndex];
  if (!part) return;

  _renderPassage(part.passage, part);
  _renderQuestionGroups(part.question_groups || [], part.part_number);
  _restoreAnswers();
  if (ReadingTest.highlighter) ReadingTest.highlighter.apply();
}

/** Put saved answers back into the freshly drawn inputs of this part. */
function _restoreAnswers() {
  const panel = document.getElementById('readingQuestionPanel');
  if (!panel) return;
  const a = ReadingTest.answers;

  panel.querySelectorAll('input[type="radio"][data-qnum]').forEach(el => {
    el.checked = String(a[el.dataset.qnum] ?? '') === el.value;
  });
  panel.querySelectorAll('select[data-qnum], input[type="text"][data-qnum]').forEach(el => {
    const v = a[el.dataset.qnum];
    if (v != null && v !== '') el.value = v;
    el.classList.toggle('is-filled', _hasValue(v));
  });

  // Choose TWO / THREE: one set of checkboxes answers several questions
  const groups = {};
  panel.querySelectorAll('input[type="checkbox"][data-qnums]').forEach(el => {
    (groups[el.dataset.groupid] = groups[el.dataset.groupid] || []).push(el);
  });
  Object.values(groups).forEach(boxes => {
    const nums = boxes[0].dataset.qnums.split(',').map(n => n.trim());
    const picked = new Set(nums.map(n => a[n]).filter(Boolean));
    boxes.forEach(cb => { cb.checked = picked.has(cb.value); });
    if (picked.size) window._onCheckboxChange(boxes[0]);
  });
}

/* ────────────────────────────────────────────────────────────
   Passage Renderer
──────────────────────────────────────────────────────────── */
function _stripPassageMarkup(text) {
  return String(text || '').replace(/\{\{(.*?)\}\}\[\[(\d+)\]\]/gs, '$1');
}

/**
 * Passage layout (T-Reading.dc.html):
 *   "PASSAGE N", "You should spend about 20 minutes on …", centred title,
 *   subtitle, lettered paragraphs (section.label) with the letter in the margin, glossary.
 */
function _renderPassage(passage, part) {
  if (!passage) { _setPassage(''); return; }
  const n = part?.part_number || '';
  const range = _partRange(part).replace('-', '–');

  let html = '<header class="passage-head">';
  if (n) html += `<h2 class="passage-label">Passage ${_esc(n)}</h2>`;
  html += `<p class="passage-meta">You should spend about 20 minutes on ` +
    (range ? `Questions ${_esc(range)}` : 'the questions') +
    (n ? `, which are based on Reading Passage ${_esc(n)}.` : '.') + `</p></header>`;
  if (passage.title) {
    html += `<h1 class="passage-title">${_esc(_stripPassageMarkup(passage.title))}</h1>`;
  }
  if (passage.subtitle) {
    html += `<p class="passage-subtitle">${_esc(_stripPassageMarkup(passage.subtitle))}</p>`;
  }

  (passage.sections || []).forEach(section => {
    if (section.heading) {
      html += `<div class="passage-section-label">${_esc(_stripPassageMarkup(section.heading))}</div>`;
    }
    const paras = (section.paragraphs || []).map(p => `<p>${_stripPassageMarkup(p)}</p>`).join('');
    if (section.label) {
      html += `<div class="passage-text passage-lettered">
        <span class="passage-para-letter">${_esc(section.label)}</span>
        <div class="passage-lettered-body">${paras}</div>
      </div>`;
    } else {
      html += `<div class="passage-text">${paras}</div>`;
    }
  });

  if ((passage.glossary || []).length) {
    html += `<div class="passage-glossary">${passage.glossary.map(g => `<p>${_esc(g)}</p>`).join('')}</div>`;
  }
  if ((passage.footer || []).length) {
    html += `<div class="passage-footer">${passage.footer.map(f => `<p>${_esc(f)}</p>`).join('')}</div>`;
  }

  _setPassage(html);
}

/** "1-13" for the whole part, from its question numbers. */
function _partRange(part) {
  const nums = _getAllQuestionNumbers(part?.question_groups || []);
  if (!nums.length) return '';
  const lo = Math.min(...nums), hi = Math.max(...nums);
  return lo === hi ? String(lo) : `${lo}-${hi}`;
}

/* ────────────────────────────────────────────────────────────
   Instructions — Cambridge wording, generated per question type.
   group.instructions (trusted HTML, or legacy plain text) replaces the
   intro lines; the standard answer lines are still appended unless
   group.instructions_custom is true (then it is shown verbatim).
──────────────────────────────────────────────────────────── */
const _NUM_WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven',
  'eight', 'nine', 'ten', 'eleven', 'twelve'];

const _DEF_TABLES = {
  tfng: [
    ['TRUE', 'if the statement agrees with the information'],
    ['FALSE', 'if the statement contradicts the information'],
    ['NOT GIVEN', 'if there is no information on this'],
  ],
  ynng: [
    ['YES', 'if the statement agrees with the claims of the writer'],
    ['NO', 'if the statement contradicts the claims of the writer'],
    ['NOT GIVEN', 'if it is impossible to say what the writer thinks about this'],
  ],
};

const _COMPLETION_NOUN = {
  note_completion: 'notes',
  summary_completion: 'summary',
  sentence_completion: 'sentences',
  table_completion: 'table',
  flow_chart_completion: 'flow-chart',
  diagram_labeling: 'diagram',
};

function _groupRange(group) {
  if (group.question_range) return String(group.question_range).replace('–', '-');
  const nums = (group.questions || []).map(q => q.number).filter(Number.isFinite);
  if (!nums.length) return '';
  const lo = Math.min(...nums), hi = Math.max(...nums);
  return lo === hi ? String(lo) : `${lo}-${hi}`;
}

/** "Questions 1–4" or "Question 6" for a group heading. */
function _groupTitle(group) {
  const range = _groupRange(group);
  return range.includes('-') ? `Questions ${_esc(range.replace('-', '–'))}` : `Question ${_esc(range)}`;
}

function _letterSpan(letters) {
  if (!letters.length) return '';
  return letters.length === 1 ? letters[0] : `${letters[0]}-${letters[letters.length - 1]}`;
}

function _instructionsToHtml(text) {
  const s = String(text || '').trim();
  if (!s) return '';
  if (/<[a-z][\s\S]*>/i.test(s)) return s;
  return s.split(/\n+/).map(line => `<p>${_esc(_decodeHtml(line))}</p>`).join('');
}

window.buildInstructionsHtml = function (group, partNumber) {
  const given = _instructionsToHtml(group.instructions);
  if (group.instructions_custom) return given;

  const range = _groupRange(group);
  const boxes = range.includes('-') ? `boxes ${range}` : `box ${range}`;
  const passage = `Reading Passage${partNumber ? ' ' + partNumber : ''}`;
  const pool = group.option_pool || [];
  const poolSpan = _letterSpan(pool.map(o => o.letter).filter(Boolean));
  const constraint = String(group.constraint || '').trim();
  const firstOpts = ((group.questions || [])[0]?.options || []).map(o => o.letter);
  const p = s => `<p>${s}</p>`;
  const chooseLine = constraint
    ? p(`Choose <strong>${_esc(constraint)}</strong> from the passage for each answer.`) : '';

  let intro = '';
  let tail = '';
  switch (group.type) {
    case 'tfng':
    case 'ynng': {
      intro = group.type === 'tfng'
        ? p(`Do the following statements agree with the information given in ${passage}?`)
        : p(`Do the following statements agree with the claims of the writer in ${passage}?`);
      const rows = _DEF_TABLES[group.type]
        .map(([k, v]) => `<tr><td class="instr-def-key">${k}</td><td class="instr-def-val">${v}</td></tr>`)
        .join('');
      tail = p(`In ${boxes} on your answer sheet, choose`) + `<table class="instr-defs">${rows}</table>`;
      break;
    }
    case 'mcq_single': {
      const list = firstOpts.length > 1
        ? `${firstOpts.slice(0, -1).join(', ')} or ${firstOpts[firstOpts.length - 1]}`
        : 'A, B, C or D';
      intro = p(`Choose the correct letter, <strong>${list}</strong>.`);
      tail = p(`Write the correct letter in ${boxes} on your answer sheet.`);
      break;
    }
    case 'mcq_choose_2':
    case 'mcq_choose_3': {
      const word = group.type === 'mcq_choose_2' ? 'TWO' : 'THREE';
      const nums = (group.questions || []).map(q => q.number);
      const boxList = nums.length > 1
        ? `${nums.slice(0, -1).join(', ')} and ${nums[nums.length - 1]}` : range;
      intro = p(`Choose <strong>${word}</strong> letters, <strong>${_letterSpan(firstOpts) || 'A-E'}</strong>.`);
      tail = p(`Write the correct letters in boxes ${boxList} on your answer sheet.`);
      break;
    }
    case 'matching_information': {
      const st = group.section_type || 'paragraph';
      const count = _NUM_WORDS[pool.length] || pool.length;
      intro = p(`${passage} has ${count} ${st}s, <strong>${poolSpan}</strong>.`)
        + p(`Which ${st} contains the following information?`);
      tail = p(`Choose the correct letter, <strong>${poolSpan}</strong>, in ${boxes} on your answer sheet.`);
      break;
    }
    case 'matching_features':
      intro = p(`Match each statement with the correct option, <strong>${poolSpan}</strong>.`);
      tail = p(`Choose the correct letter, <strong>${poolSpan}</strong>, in ${boxes} on your answer sheet.`);
      break;
    case 'matching_sentence_endings':
      intro = p(`Complete each sentence with the correct ending, <strong>${poolSpan}</strong>, below.`);
      tail = p(`Choose the correct letter, <strong>${poolSpan}</strong>, in ${boxes} on your answer sheet.`);
      break;
    case 'matching_headings':
      intro = p('Choose the correct heading for each paragraph from the list of headings below.');
      tail = p(`Choose the correct number, <strong>i-${_toRoman(pool.length)}</strong>, in ${boxes} on your answer sheet.`);
      break;
    case 'short_answer':
      intro = p('Answer the questions below.');
      tail = chooseLine + p(`Write your answers in ${boxes} on your answer sheet.`);
      break;
    default: {
      const noun = _COMPLETION_NOUN[group.type];
      if (!noun) return given;
      if (pool.length) {
        // jumpinto's generated wording (its API stores no per-book text for word-list types)
        intro = p(`Complete the ${noun} using the list of words or phrases below.`);
        tail = p(`Choose the correct letter, <strong>${poolSpan}</strong>, in ${boxes} on your answer sheet.`);
      } else {
        intro = p(group.type === 'diagram_labeling' ? 'Label the diagram below.' : `Complete the ${noun} below.`);
        tail = chooseLine + p(`Write your answers in ${boxes} on your answer sheet.`);
      }
    }
  }

  const nb = group.allow_reuse && /^matching_/.test(group.type) && group.type !== 'matching_headings'
    ? p('<strong>NB</strong> You may use any letter more than once.') : '';
  return (given || intro) + tail + nb;
};

/* ────────────────────────────────────────────────────────────
   Question Group Shell Renderer  (patterns wired in Step 5+)
──────────────────────────────────────────────────────────── */
function _renderQuestionGroups(groups, partNumber) {
  if (!groups.length) {
    _setQuestions('<p class="questions-loading">No questions for this part.</p>');
    return;
  }

  let html = '';
  groups.forEach(group => {
    const instructions = buildInstructionsHtml(group, partNumber);

    html += `
      <div class="question-section" data-group-type="${_esc(group.type || '')}">
        <div class="question-section-header">
          <h2 class="question-section-title">${_groupTitle(group)}</h2>
        </div>
        ${instructions ? `<div class="question-section-instruction">${instructions}</div>` : ''}
        <div class="question-group-body" data-group-id="${_esc(group.group_id || '')}">
          ${renderQuestionGroup(group)}
        </div>
      </div>`;
  });

  _setQuestions(html);
  _attachAnswerListeners();
}

/**
 * Dispatcher — routes to the correct renderer based on group.type.
 * Pattern renderers (radio, checkbox, dropdown, text, image) are implemented
 * in Step 5+. This step returns a placeholder per group.
 */
window.renderQuestionGroup = function (group) {
  // TODO: replace these stubs with full renderers in Step 5+
  switch (group.type) {
    case 'tfng':
    case 'ynng':
    case 'mcq_single':
      return _renderRadio(group);
    case 'mcq_choose_2':
    case 'mcq_choose_3':
      return _renderCheckbox(group);
    case 'matching_information':
    case 'matching_features':
    case 'matching_headings':
    case 'matching_sentence_endings':
      return _renderDropdown(group);
    case 'summary_completion': return _renderSummaryCompletion(group);
    case 'note_completion': return _renderNoteCompletion(group);
    case 'sentence_completion': return _renderSentenceCompletion(group);
    case 'table_completion': return _renderTableCompletion(group);
    case 'flow_chart_completion': return _renderFlowChartCompletion(group);
    case 'short_answer': return _renderShortAnswer(group);
    case 'diagram_labeling':
      return _renderDiagram(group);
    default:
      return `<p style="color:var(--ts-muted);font-style:italic">Renderer for type "${_esc(group.type)}" coming soon.</p>`;
  }
};

/* ────────────────────────────────────────────────────────────
   Pattern 1: Radio Button (TFNG / YNNG / MCQ Single)
──────────────────────────────────────────────────────────── */

/**
 * Fixed option sets for TFNG and YNNG.
 * MCQ Single builds its options from q.options[].
 */
const _RADIO_FIXED_OPTS = {
  tfng: [
    { letter: 'A', text: 'TRUE', value: 'TRUE' },
    { letter: 'B', text: 'FALSE', value: 'FALSE' },
    { letter: 'C', text: 'NOT GIVEN', value: 'NOT GIVEN' },
  ],
  ynng: [
    { letter: 'A', text: 'YES', value: 'YES' },
    { letter: 'B', text: 'NO', value: 'NO' },
    { letter: 'C', text: 'NOT GIVEN', value: 'NOT GIVEN' },
  ],
};

function _renderRadio(group) {
  const fixedOpts = _RADIO_FIXED_OPTS[group.type] || null;

  let html = '';
  (group.questions || []).forEach(q => {
    const opts = fixedOpts
      ? fixedOpts
      : (q.options || []).map(o => ({
        letter: o.letter,
        text: o.text,
        subtext: o.subtext || '',
        value: o.letter,
      }));

    const optionsHtml = opts.map(o => {
      const inputId = `q_${q.number}_${o.letter.toLowerCase()}`;
      const textGroup = o.subtext
        ? `<div class="option-text-group">
             <span class="option-text">${_esc(o.text)}</span>
             <span class="option-subtext">${_esc(o.subtext)}</span>
           </div>`
        : `<span class="option-text">${_esc(o.text)}</span>`;
      return `
        <div class="radio-option">
          <input type="radio" id="${inputId}" name="q_${q.number}" value="${_esc(o.value)}"
                 data-qnum="${q.number}" onchange="ReadingAnswers.set(${q.number}, this.value)">
          <label for="${inputId}" class="option-label">
            <span class="option-letter">${_esc(o.letter)}</span>
            ${textGroup}
          </label>
        </div>`;
    }).join('');

    html += `
      <div class="question-item${fixedOpts ? ' is-fixed-choice' : ''}" id="q-${q.number}">
        <div class="question-text-inline">
          <span class="question-number">${q.number}</span>
          <span class="question-stem">${_esc(q.text || '')}</span>
        </div>
        ${q.image_url ? `<img src="${_esc(q.image_url)}" class="rq-question-image" alt="">` : ''}
        <div class="radio-group" role="radiogroup" aria-label="Question ${q.number}">${optionsHtml}</div>
      </div>`;
  });
  return html;
}

/* ────────────────────────────────────────────────────────────
   Pattern 2: Checkbox / Multi-Select
   Handles: mcq_choose_2, mcq_choose_3
──────────────────────────────────────────────────────────── */

/**
 * Called on every checkbox change for mcq_choose_2 / mcq_choose_3.
 *
 * Reads data-qnums (comma-separated list of all question numbers in the group,
 * e.g. "23,24") and data-max (maximum selections allowed).
 *
 * Behaviour:
 *  - Enforces max-selection limit: disables uncheckable boxes once limit hit.
 *  - Saves answers individually per question number:
 *      Sort selected letters alphabetically → first → Q[0], second → Q[1], …
 *      Unselected slots get an empty string (unanswered).
 *  - Also updates the answered-pill state for each question number.
 */
window._onCheckboxChange = function (el) {
  const groupId = el.dataset.groupid;
  const qnums   = el.dataset.qnums.split(',').map(n => parseInt(n.trim(), 10));
  const max     = parseInt(el.dataset.max, 10);

  // All checkboxes belonging to this visual group
  const allBoxes = Array.from(
    document.querySelectorAll(`input[type="checkbox"][data-groupid="${groupId}"]`)
  );
  const checked = allBoxes.filter(cb => cb.checked);
  const count   = checked.length;

  // Enforce max: disable unchecked boxes when limit is reached
  allBoxes.forEach(cb => {
    if (!cb.checked) {
      cb.disabled = count >= max;
      const row = cb.closest('.checkbox-option');
      if (row) row.classList.toggle('checkbox-disabled', count >= max);
    } else {
      cb.disabled = false;
      const row = cb.closest('.checkbox-option');
      if (row) row.classList.remove('checkbox-disabled');
    }
  });

  // Sort selected letters and assign one letter per question number.
  // Unselected slots get '' (empty = unanswered for that Q number).
  const selected = checked.map(cb => cb.value).sort();
  qnums.forEach((qnum, idx) => {
    ReadingAnswers.set(qnum, selected[idx] || '');
  });
};

/**
 * Render mcq_choose_2 / mcq_choose_3.
 *
 * All questions in the group are displayed as ONE visual block:
 *   [23][24]  Which TWO...?  (number badges side-by-side then stem)
 *   [A] □  option text
 *   [B] □  option text
 *   ...
 *
 * A red warning banner is shown instead if the question count does not match
 * the expected number (mcq_choose_2 → 2, mcq_choose_3 → 3). This flags
 * scraping errors without crashing the page.
 */
function _renderCheckbox(group) {
  const questions = group.questions || [];
  const max       = group.type === 'mcq_choose_2' ? 2 : 3;
  const groupId   = group.group_id || `grp_${Math.random().toString(36).slice(2)}`;

  // ── Scraping error guard ─────────────────────────────────────
  if (questions.length !== max) {
    const nums = questions.map(q => q.number).join(', ');
    return `
      <div class="mcq-choose-error">
        ⚠️ Scraping error: expected ${max} questions for ${group.type}
        but got ${questions.length}${nums ? ` (Q${nums})` : ''}.
        Please re-scrape this test.
      </div>`;
  }

  // All question numbers in this group (e.g. [23, 24])
  const allNums   = questions.map(q => q.number);
  const qnumsAttr = allNums.join(',');

  // Use options and stem from the first question (all questions share identical options)
  const opts = questions[0].options || [];
  const stem = (questions.find(q => q.text && q.text.trim()) || {}).text || '';

  // Number badges — one per question number
  const numBadges = allNums.map(n =>
    `<span class="question-number" id="q-${n}">${n}</span>`
  ).join('');

  // Option rows — one shared list, letter circle THEN checkbox THEN text
  const optionsHtml = opts.map(o => {
    const inputId = `q_${allNums[0]}_${_esc(o.letter).toLowerCase()}`;
    return `
      <div class="checkbox-option" id="cb-row-${inputId}">
        <label for="${inputId}" class="option-label">
          <span class="option-letter">${_esc(o.letter)}</span>
          <input type="checkbox"
                 id="${inputId}"
                 name="q_group_${_esc(groupId)}"
                 value="${_esc(o.letter)}"
                 data-qnums="${_esc(qnumsAttr)}"
                 data-max="${max}"
                 data-groupid="${_esc(groupId)}"
                 onchange="_onCheckboxChange(this)">
          <span class="option-text">${_esc(o.text || '')}</span>
        </label>
      </div>`;
  }).join('');

  return `
    <div class="question-item mcq-choose-group">
      <div class="question-text-inline">
        ${numBadges}
        <span class="question-stem">${_esc(stem)}</span>
      </div>
      <div class="checkbox-group">${optionsHtml}</div>
    </div>`;
}


/* ────────────────────────────────────────────────────────────
   Pattern 3: Dropdown / Matching
   Handles: matching_information, matching_features,
            matching_headings, matching_sentence_endings
──────────────────────────────────────────────────────────── */

/** Roman numeral conversion (1-20) */
const _ROMAN = ['', 'i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x',
  'xi', 'xii', 'xiii', 'xiv', 'xv', 'xvi', 'xvii', 'xviii', 'xix', 'xx'];
function _toRoman(n) { return _ROMAN[n] || String(n); }

/**
 * Build the option pool HTML chip-list.
 * For matching_headings, pool items show Roman numerals.
 * For others, pool items show the letter + period + text chip.
 */
/** Pool is just the passage's own letters ("Paragraph A", "Section B") — no list box needed. */
function _isLetterOnlyPool(pool) {
  return pool.length > 0 && pool.every(o => /^(paragraph|section)\s+[A-Z]$/i.test(String(o.text || '').trim()));
}

function _buildPoolHtml(group) {
  const pool = group.option_pool || [];
  if (!pool.length || _isLetterOnlyPool(pool)) return '';
  const isHeadings = group.type === 'matching_headings';
  const label = group.option_pool_label || (isHeadings ? 'List of Headings' : '');

  const rows = pool.map((o, idx) => {
    const key = isHeadings ? _toRoman(idx + 1) : _esc(o.letter);
    return `<div class="named-list-row"><span class="named-list-key">${key}</span><span class="named-list-text">${_esc(o.text)}</span></div>`;
  }).join('');

  return `
    <div class="named-list-box">
      ${label ? `<div class="named-list-title">${_esc(label)}</div>` : ''}
      ${rows}
    </div>`;
}

/**
 * Build the <select> dropdown for one question.
 * For matching_headings, options are Roman numerals.
 * For all others, options are the pool letters (A, B, C…).
 */
function _buildDropdownHtml(group, qNum) {
  const pool = group.option_pool || [];
  const isHeadings = group.type === 'matching_headings';

  const options = pool.map((o, idx) => {
    const val = isHeadings ? _toRoman(idx + 1) : _esc(o.letter);
    return `<option value="${val}" title="${_esc(o.text)}">${val}</option>`;
  }).join('');

  return `
    <select class="select-answer select-inline" data-qnum="${qNum}" aria-label="Question ${qNum}"
            onchange="ReadingAnswers.set(${qNum}, this.value)">
      <option value=""></option>
      ${options}
    </select>`;
}

/**
 * Main dispatcher for all 4 matching/dropdown types.
 *
 * matching_information    — "Which paragraph mentions X?" → dropdown of A-G
 * matching_features       — "Match feature to person/place" → named pool
 * matching_headings       — Choose Roman numeral heading for each section
 * matching_sentence_endings — Sentence beginnings matched to endings in pool
 */
function _renderDropdown(group) {
  const questions = group.questions || [];
  const listBox = _buildPoolHtml(group);

  // Statements/sentence beginnings with a compact select inline after the text
  const rows = questions.map(q => `
      <div class="question-item" id="q-${q.number}">
        <div class="question-text-inline matching-inline-row">
          <span class="question-number">${q.number}</span>
          <span class="question-stem">${_esc(q.text || '')} ${_buildDropdownHtml(group, q.number)}</span>
        </div>
      </div>`).join('');

  // jumpinto order: the option list box always sits above the questions
  return listBox + rows;
}

/* ────────────────────────────────────────────────────────────
   Pattern 5: Diagram / Image Labeling
──────────────────────────────────────────────────────────── */

/**
 * Render diagram_labeling group.
 *
 * JSON shape:
 *   group.image_url      — hosted image URL
 *   group.image_caption  — optional caption below image
 *   group.answer_type    — "text" (default) | "dropdown"
 *   group.option_pool    — [{letter, text}] required when answer_type="dropdown"
 *   group.questions      — [{number, text, answer}]
 *     q.text is the label shown beside the input, e.g. "Label 20" or a placement hint
 */
function _renderDiagram(group) {
  // Cambridge/jumpinto layout: image on top, then a bordered note box whose
  // labels carry the numbered blanks in place ([[N]] markers in context_html).
  if (group.context_html && group.context_html.trim()) {
    const img = group.image_url
      ? `<div class="diagram-image-wrapper"><img src="${_esc(group.image_url)}"
              alt="${_esc(group.image_caption || 'Diagram')}" class="diagram-image" loading="lazy"></div>`
      : '';
    return img + `<div class="completion-context-box">${_replaceBlankMarkers(group.context_html)}</div>`;
  }
  const questions = group.questions || [];
  const pool = group.option_pool || [];
  const answerType = group.answer_type || 'text';
  const imageUrl = group.image_url || '';
  const caption = group.image_caption || '';

  // ── Image block ──────────────────────────────────────────
  let html = '<div class="diagram-image-wrapper">';

  if (imageUrl) {
    html += `<img src="${_esc(imageUrl)}" alt="${_esc(caption || 'Diagram')}"
                  class="diagram-image" loading="lazy">`;
  } else {
    html += `
      <div class="diagram-placeholder">
        <svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5">
          <path stroke-linecap="round" stroke-linejoin="round"
                d="M2.25 15.75l5.159-5.159a2.25 2.25 0 013.182 0l5.159 5.159m-1.5-1.5l1.409-1.409a2.25 2.25 0 013.182 0l2.909 2.909M3 19.5h18M3.75 4.5h16.5A.75.75 0 0121 5.25v13.5a.75.75 0 01-.75.75H3.75a.75.75 0 01-.75-.75V5.25A.75.75 0 013.75 4.5z" />
        </svg>
        <span>Diagram image not available</span>
      </div>`;
  }

  if (caption) {
    html += `<p class="diagram-caption">${_esc(caption)}</p>`;
  }

  html += '</div>';  // end diagram-image-wrapper

  // ── Label inputs ──────────────────────────────────────────
  html += '<div class="diagram-labels">';

  questions.forEach(q => {
    let input;
    if (answerType === 'dropdown' && pool.length) {
      const opts = pool.map(o =>
        `<option value="${_esc(o.letter)}">${_esc(o.letter)}&nbsp;&nbsp;${_esc(o.text)}</option>`
      ).join('');
      input = `<select class="select-answer" data-qnum="${q.number}"
                       onchange="ReadingAnswers.set(${q.number}, this.value)">
                 <option value="">— choose —</option>
                 ${opts}
               </select>`;
    } else {
      input = `<input type="text" class="completion-input diagram-input"
                      data-qnum="${q.number}" autocomplete="off"
                      placeholder="${q.number}" aria-label="Question ${q.number}"
                      oninput="ReadingAnswers.set(${q.number}, this.value)">`;
    }

    html += `
      <div class="question-item diagram-label-row" id="q-${q.number}">
        <div class="question-text-inline">
          <span class="question-number">${q.number}</span>
          ${q.text ? `<span class="question-stem">${_esc(q.text)}</span>` : ''}
          ${input}
        </div>
      </div>`;
  });

  html += '</div>';  // end diagram-labels
  return html;
}

/* ────────────────────────────────────────────────────────────
   Pattern 4: Text Input / Completion Renderers
──────────────────────────────────────────────────────────── */

/**
 * Replace [[N]] markers with inline text <input> elements.
 * context_html is admin-authored — trusted, not user input.
 */
function _replaceBlankMarkers(html) {
  return html.replace(/\[\[(\d+)\]\]/g, (_, n) =>
    `<span class="blank-wrap" id="q-${n}"><span class="blank-num">${n}</span>` +
    `<input type="text" class="completion-input" data-qnum="${n}" autocomplete="off" ` +
    `spellcheck="false" placeholder="${n}" aria-label="Question ${n}" ` +
    `oninput="ReadingAnswers.set(${n}, this.value)"></span>`
  );
}

/**
 * Replace [[N]] markers with inline [number-badge][<select>] elements.
 * Used when the group has an option_pool (word/letter bank).
 * The select's option values are the pool letters (A, B, C…).
 */
function _replaceBlankMarkersWithSelect(html, pool) {
  const optionsHtml =
    `<option value="" disabled selected></option>` +
    pool.map(o => `<option value="${_esc(o.letter)}">${_esc(o.letter)}</option>`).join('');

  return html.replace(/\[\[(\d+)\]\]/g, (_, n) =>
    `<span class="pool-blank-wrap" id="q-${n}">` +
    `<span class="pool-blank-num">${n}</span>` +
    `<select class="pool-blank-select" data-qnum="${n}" aria-label="Question ${n}" ` +
    `onchange="ReadingAnswers.set(${n}, this.value)">${optionsHtml}</select>` +
    `</span>`
  );
}

/**
 * Build the bordered option-pool box shown above the passage.
 * Matches the SS layout: single bordered box, options listed as "A.  text".
 */
function _buildPoolBox(pool) {
  if (!pool || !pool.length) return '';
  const rows = pool.map(o =>
    `<div class="pool-box-row"><span class="pool-box-letter">${_esc(o.letter)}.</span><span class="pool-box-text">${_esc(o.text)}</span></div>`
  ).join('');
  return `<div class="pool-option-box">${rows}</div>`;
}

/**
 * summary_completion — two modes:
 *  Pool mode  (option_pool present): bordered pool box + passage with inline <select> dropdowns
 *  Text mode  (no pool):             passage with inline text <input> elements (existing behaviour)
 */
function _renderSummaryCompletion(group) {
  const pool = group.option_pool || [];
  if (pool.length > 0) {
    const poolBox = _buildPoolBox(pool);
    const ctx    = _replaceBlankMarkersWithSelect(group.context_html || '', pool);
    return poolBox + `<div class="completion-context-box pool-completion">${ctx}</div>`;
  }
  const ctx = _replaceBlankMarkers(group.context_html || '');
  return `<div class="completion-context-box">${ctx}</div>`;
}

/**
 * note_completion — same dual-mode as summary_completion.
 */
function _renderNoteCompletion(group) {
  const pool = group.option_pool || [];
  if (pool.length > 0) {
    const poolBox = _buildPoolBox(pool);
    const ctx    = _replaceBlankMarkersWithSelect(group.context_html || '', pool);
    return poolBox + `<div class="completion-context-box pool-completion">${ctx}</div>`;
  }
  const ctx = _replaceBlankMarkers(group.context_html || '');
  return `<div class="completion-context-box">${ctx}</div>`;
}

/** sentence_completion — two modes:
 *  1. context_html present  → render as a note/summary block (same as note_completion)
 *  2. context_html absent   → render each question as a standalone sentence with inline blank
 */
function _renderSentenceCompletion(group) {
  if (group.context_html && group.context_html.trim()) {
    // Shared-block mode: the note body contains all [[N]] markers
    const ctx = _replaceBlankMarkers(group.context_html);
    return `<div class="completion-context-box">${ctx}</div>`;
  }
  // Individual-sentence mode (Variant C — sentence stems + answer select)
  let html = '';
  (group.questions || []).forEach(q => {
    const sentence = _replaceBlankMarkers(q.text || '');
    html += `
      <div class="question-item" id="q-${q.number}">
        <div class="question-text-inline">
          <span class="question-number">${q.number}</span>
          <span class="question-stem">${sentence}</span>
        </div>
      </div>`;
  });
  return html;
}

/** table_completion — context_html is an HTML <table> with [[N]] blanks in cells */
function _renderTableCompletion(group) {
  const ctx = _replaceBlankMarkers(group.context_html || '');
  return `<div class="table-completion-wrapper">${ctx}</div>`;
}

/** flow_chart_completion — context_html contains .flowchart-box / .flowchart-arrow divs */
function _renderFlowChartCompletion(group) {
  const ctx = _replaceBlankMarkers(group.context_html || '');
  return `<div class="flowchart-container">${ctx}</div>`;
}

/** short_answer — question text shown, answer input rendered below */
function _renderShortAnswer(group) {
  let html = '';
  (group.questions || []).forEach(q => {
    html += `
      <div class="question-item" id="q-${q.number}">
        <div class="question-text-inline">
          <span class="question-number">${q.number}</span>
          <span class="question-stem">${_esc(q.text || '')}</span>
        </div>
        ${q.image_url ? `<img src="${_esc(q.image_url)}" class="rq-question-image" alt="">` : ''}
        <div class="short-answer-input-row">
          <input type="text" class="completion-input"
                 data-qnum="${q.number}" placeholder="${q.number}" autocomplete="off"
                 aria-label="Question ${q.number}"
                 oninput="ReadingAnswers.set(${q.number}, this.value)">
        </div>
      </div>`;
  });
  return html;
}

/* ────────────────────────────────────────────────────────────
   Answer Tracking
──────────────────────────────────────────────────────────── */
window.ReadingAnswers = {
  set(qNum, value) {
    if (ReadingTest.submitted) return;
    ReadingTest.answers[String(qNum)] = value;
    const filled = _hasValue(value);
    document.querySelectorAll(`#readingQuestionPanel [data-qnum="${qNum}"]`).forEach(el => {
      if (el.type !== 'radio') el.classList.toggle('is-filled', filled);
    });
    if (ReadingTest.shell) {
      ReadingTest.shell.setAnswered(qNum, filled);
      ReadingTest.shell.saveSoon();
    }
  }
};

function _attachAnswerListeners() {
  // Answers are saved by the inline handlers (ReadingAnswers.set, _onCheckboxChange).
}

function _getAllQuestionNumbers(groups) {
  const nums = [];
  groups.forEach(g => (g.questions || []).forEach(q => nums.push(q.number)));
  return nums;
}

/* ────────────────────────────────────────────────────────────
   Time up and Submit
──────────────────────────────────────────────────────────── */
function _handleTimeUp() {
  // Exam rule: at 0 the answers are submitted as they are.
  if (ReadingTest.shell) ReadingTest.shell.closeDialog();
  _submitTest({ timeUp: true });
}

window.submitReadingTest = async function () {
  if (!ReadingTest.testData || ReadingTest.submitted) return;
  if (await ReadingTest.shell.confirmSubmit({ noun: 'test' })) _submitTest();
};

async function _submitTest({ timeUp = false } = {}) {
  if (ReadingTest.submitted) return;
  const shell = ReadingTest.shell;
  ReadingTest.submitted = true;
  shell.stopTimer();
  shell.save(); // keep the latest answers if the request fails
  const timeTaken = Math.min(shell.elapsed(), ReadingTest.timeLimitSecs);
  const primary = document.getElementById('tsPrimary');
  if (primary) { primary.disabled = true; primary.textContent = 'Submitting…'; }

  try {
    const res = await fetch(`/api/reading/tests/${ReadingTest.testData.slug}/submit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers: ReadingTest.answers, time_taken: timeTaken })
    });
    const data = await res.json();
    if (!data.success) throw new Error(data.error || 'Unknown error');

    // Store results for review mode
    ReadingTest._results = data.results || [];
    ReadingTest._band = data.band_score;
    const rMap = {};
    (data.results || []).forEach(r => { rMap[r.number] = r; });
    ReadingTest._resultsMap = rMap;

    shell.finish(); // the draft is no longer needed
    _showScore(data, timeUp);
  } catch (err) {
    ReadingTest.submitted = false;
    if (primary) { primary.disabled = false; primary.textContent = 'Submit test'; }
    const again = await shell.dialog({
      title: 'Your answers were not submitted',
      body: `<p>${_esc(err.message || 'Network error')}. Your answers are still saved on this device.</p>`,
      actions: [{ label: 'Try again', value: 'retry', kind: 'primary' }],
      dismissible: !timeUp,
    });
    if (again === 'retry') _submitTest({ timeUp });
  }
}

async function _showScore(result, timeUp) {
  const { score, total, band_score, time_taken } = result;
  const t = time_taken || 0;
  const pct = Math.round((score / (total || 1)) * 100);
  const v = await ReadingTest.shell.dialog({
    title: timeUp ? 'Time’s up: your test is submitted' : 'Test submitted',
    body: `
      <div class="ts-score">
        <span class="ts-score__band">${(band_score || 0).toFixed(1)}</span>
        <span class="ts-score__label">Reading band</span>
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
  if (v === 'exit') ReadingTest.shell.leave();
  else _enterReadingReviewMode();
}

/* ────────────────────────────────────────────────────────────
   Helpers
──────────────────────────────────────────────────────────── */
function _setPassage(html) {
  const el = document.getElementById('readingPassagePanel');
  if (el) el.innerHTML = html;
}

function _setQuestions(html) {
  const el = document.getElementById('readingQuestionPanel');
  if (el) el.innerHTML = html;
}

function _esc(str) {
  const d = document.createElement('div');
  d.textContent = String(str ?? '');
  return d.innerHTML;
}

/** Decode HTML entities in a string (e.g. &amp;nbsp; → space, &amp;amp; → &amp;) */
function _decodeHtml(str) {
  const d = document.createElement('div');
  d.innerHTML = String(str ?? '');
  return d.textContent;
}

/* ═══════════════════════════════════════════════════════════
   Review mode — inside the shell after submitting.
   Left = passage with answer locations, right = decorated questions,
   navigator = right / wrong per question, tabs switch passages.
   ═══════════════════════════════════════════════════════════ */

function _enterReadingReviewMode() {
  if (!ReadingTest._results) return;
  const shell = ReadingTest.shell;
  const resultMap = ReadingTest._resultsMap || {};
  if (ReadingTest.highlighter) ReadingTest.highlighter.disabled = true;
  const totalCorrect = ReadingTest._results.filter(r => r.is_correct).length;
  const total = ReadingTest._results.length;

  // Top bar: band in place of the timer, "Back to tests" in place of Submit
  const timer = document.getElementById('tsTimerBox');
  if (timer) {
    timer.classList.remove('is-low');
    timer.classList.add('is-band');
    timer.innerHTML = `Band <b>${(ReadingTest._band || 0).toFixed(1)}</b>`;
  }
  const primary = document.getElementById('tsPrimary');
  if (primary) {
    const fresh = primary.cloneNode(false); // drops the Submit handler
    fresh.disabled = false;
    fresh.textContent = 'Back to tests';
    fresh.addEventListener('click', () => shell.leave());
    primary.replaceWith(fresh);
  }
  const end = document.querySelector('.ts-bottom__end');
  if (end) end.innerHTML = `<span class="ts-review-stats"><b>${totalCorrect}</b> of ${total} correct</span>`;

  document.getElementById('readingPassagePanel').innerHTML =
    '<div id="rs-review-passage-body" class="rs-review-passage-body"></div>';
  document.getElementById('readingQuestionPanel').innerHTML =
    '<div id="rs-review-right-body" class="rs-review-right-body"></div>';
  _renderAllPartsForReadingReview(resultMap);

  shell.showResults(resultMap, {
    onPart: key => _switchReadingReviewPart(Number(key)),
    focusQuestion: n => {
      const card = document.getElementById(`rs-review-card-${n}`);
      if (card) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
    },
  });
}

/* Switch both panels to show only the given part number */
function _switchReadingReviewPart(partNum) {
  document.querySelectorAll('.rs-passage-block').forEach(b => {
    b.style.display = parseInt(b.dataset.part, 10) === partNum ? '' : 'none';
  });
  document.querySelectorAll('.rs-review-part-section').forEach(s => {
    s.style.display = parseInt(s.dataset.part, 10) === partNum ? '' : 'none';
  });
}

/* Pre-render all parts (passage + questions) into the review DOM */
function _renderAllPartsForReadingReview(resultMap) {
  const passageBody = document.getElementById('rs-review-passage-body');
  const rightBody = document.getElementById('rs-review-right-body');
  if (!passageBody || !rightBody) return;

  const parts = ReadingTest.testData?.data?.parts || [];

  parts.forEach(part => {
    // ── Passage block ──────────────────────────────────────
    const passageBlock = document.createElement('div');
    passageBlock.className = 'rs-passage-block';
    passageBlock.dataset.part = part.part_number;
    passageBlock.style.display = 'none';

    if (part.passage) {
      const hdr = document.createElement('div');
      hdr.className = 'rs-passage-part-header';
      hdr.textContent = part.passage.title ? _stripPassageMarkup(part.passage.title) : `Passage ${part.part_number}`;
      passageBlock.appendChild(hdr);

      // Build passage HTML, then highlight answer locations
      const tmpDiv = document.createElement('div');
      tmpDiv.className = 'rs-passage-content';
      (part.passage.sections || []).forEach(sec => {
        if (sec.heading) {
          const hEl = document.createElement('h3');
          hEl.className = 'rs-passage-section-heading';
          hEl.innerHTML = _parsePassageMarkup(sec.heading, resultMap);
          tmpDiv.appendChild(hEl);
        }
        (sec.paragraphs || []).forEach(p => {
          const pEl = document.createElement('p');
          pEl.className = 'rs-passage-paragraph';
          pEl.innerHTML = _parsePassageMarkup(p, resultMap);
          tmpDiv.appendChild(pEl);
        });
      });

      // Apply answer-location highlights (text-search based) recursively on the DOM
      _highlightAnswerLocations(tmpDiv, resultMap, part);
      passageBlock.appendChild(tmpDiv);
    }
    passageBody.appendChild(passageBlock);

    // ── Question review section for this part ──────────────
    const partSection = document.createElement('div');
    partSection.className = 'rs-review-part-section';
    partSection.dataset.part = part.part_number;
    partSection.style.display = 'none';

    (part.question_groups || []).forEach(group => {
      const completionTypes = ['sentence_completion', 'note_completion', 'summary_completion', 'table_completion', 'flow_chart_completion', 'diagram_labeling'];
      const groupWrap = document.createElement('div');
      groupWrap.className = 'rs-review-group';
      const groupTitle = document.createElement('h2');
      groupTitle.className = 'question-section-title';
      groupTitle.innerHTML = _groupTitle(group);
      groupWrap.appendChild(groupTitle);

      if (completionTypes.includes(group.type) && group.context_html) {
        // Render context with inline answer markers
        const ctxDiv = document.createElement('div');
        ctxDiv.className = 'rs-review-context';

        const instrHtml = buildInstructionsHtml(group, part.part_number);
        if (instrHtml) {
          const instrEl = document.createElement('div');
          instrEl.className = 'rs-review-instructions question-section-instruction';
          instrEl.innerHTML = instrHtml;
          groupWrap.appendChild(instrEl);
        }

        if (group.type === 'diagram_labeling' && group.image_url) {
          const imgWrap = document.createElement('div');
          imgWrap.className = 'diagram-image-wrapper';
          imgWrap.innerHTML = `<img src="${_esc(group.image_url)}" alt="Diagram" class="diagram-image" loading="lazy">`;
          groupWrap.appendChild(imgWrap);
        }

        ctxDiv.innerHTML = group.context_html.replace(/\[\[(\d+)\]\]/g, (_, n) => {
          const r = resultMap[parseInt(n)];
          if (!r) return `<span class="rs-review-blank-empty">[Q${n}]</span>`;
          const ok = r.is_correct;
          return `<span class="rs-review-blank ${ok ? 'correct' : 'wrong'}" id="rs-review-card-${n}">`
            + `<span class="rs-review-qbubble ${ok ? 'correct' : 'wrong'}">${n}</span>`
            + (ok ? '' : '<span class="rs-wrong-x">✕</span>')
            + `<span class="rs-review-blank-answer">${_esc(String(r.user_answer || ''))}</span>`
            + `</span>`
            + `<span class="rs-review-correct-inline">Answer: <em>${_esc(String(r.correct_answer || ''))}</em></span>`;
        });
        groupWrap.appendChild(ctxDiv);

        // Explanation rows
        (group.questions || []).forEach(q => {
          const r = resultMap[q.number];
          if (r && r.explanation) {
            const explainWrap = document.createElement('div');
            explainWrap.className = 'rs-review-explain-row';
            explainWrap.innerHTML = `
              <span class="rs-review-qbubble ${r.is_correct ? 'correct' : 'wrong'}">${q.number}</span>
              <button class="rs-explain-btn" onclick="this.nextElementSibling.classList.toggle('open');this.textContent=this.nextElementSibling.classList.contains('open')?'Explain less ◂':'Explain more ▸'">Explain more ▸</button>
              <div class="rs-explain-body">${_esc(r.explanation)}</div>`;
            groupWrap.appendChild(explainWrap);
          }
        });

      } else {
        // Non-completion types: render each question as a review card
        const instrHtml = buildInstructionsHtml(group, part.part_number);
        if (instrHtml) {
          const instrEl = document.createElement('div');
          instrEl.className = 'rs-review-instructions question-section-instruction';
          instrEl.innerHTML = instrHtml;
          groupWrap.appendChild(instrEl);
        }

        (group.questions || []).forEach(q => {
          const r = resultMap[q.number];
          const cardDiv = document.createElement('div');
          cardDiv.className = 'rs-review-q-card';
          cardDiv.id = `rs-review-card-${q.number}`;

          const isCorrect = r ? r.is_correct : false;

          // Number bubble
          const numBubble = document.createElement('span');
          numBubble.className = `rs-review-q-num ${isCorrect ? 'correct' : 'wrong'}`;
          numBubble.textContent = q.number;

          // Marker ✓ / ✕
          const marker = document.createElement('span');
          marker.className = `rs-review-marker ${isCorrect ? 'correct' : 'wrong'}`;
          marker.textContent = isCorrect ? '✓' : '✕';

          // Question stem
          const stemSpan = document.createElement('span');
          stemSpan.className = 'rs-review-q-stem';
          stemSpan.textContent = q.text || '';

          // Correct answer label
          const cAns = r ? (Array.isArray(r.correct_answer) ? r.correct_answer.join('/') : String(r.correct_answer || '')) : '';
          const userAns = r ? String(r.user_answer || '') : '';
          const ansLabel = document.createElement('span');
          ansLabel.className = 'rs-review-correct-inline';
          ansLabel.innerHTML = `Answer: <em>${_esc(cAns)}</em>`;
          if (userAns && !isCorrect) {
            ansLabel.innerHTML += ` <span class="rs-review-your-ans">(You: ${_esc(userAns)})</span>`;
          }

          cardDiv.appendChild(numBubble);
          cardDiv.appendChild(marker);
          cardDiv.appendChild(stemSpan);
          cardDiv.appendChild(ansLabel);

          // Explanation
          if (r && r.explanation) {
            const btn = document.createElement('button');
            btn.className = 'rs-explain-btn';
            btn.textContent = 'Explain more ▸';
            btn.addEventListener('click', () => {
              const body = cardDiv.querySelector('.rs-explain-body');
              if (body) {
                body.classList.toggle('open');
                btn.textContent = body.classList.contains('open') ? 'Explain less ◂' : 'Explain more ▸';
              }
            });
            const body = document.createElement('div');
            body.className = 'rs-explain-body';
            body.textContent = r.explanation;
            cardDiv.appendChild(btn);
            cardDiv.appendChild(body);
          }

          groupWrap.appendChild(cardDiv);
        });
      }

      partSection.appendChild(groupWrap);
    });

    rightBody.appendChild(partSection);
  });
}

function _parsePassageMarkup(text, resultMap) {
  return String(text || '').replace(/\{\{(.*?)\}\}\[\[(\d+)\]\]/gs, (match, phrase, qNum) => {
    const qn = parseInt(qNum, 10);
    const r = resultMap[qn];
    const cls = r?.is_correct ? 'correct' : 'wrong';
    return `<mark class="rs-loc-highlight ${cls}" onclick="scrollToReadingReviewCard(${qn})" title="Q${qn}">`
      + _esc(phrase)
      + ` <span class="rs-loc-badge">${qn}</span></mark>`;
  });
}

function _highlightDOMTextNode(node, phrase, qNum, isCorrect) {
  if (node.nodeType === Node.TEXT_NODE) {
    const text = node.nodeValue;
    const index = text.toLowerCase().indexOf(phrase.toLowerCase());
    if (index !== -1) {
      const parent = node.parentNode;
      if (parent && parent.tagName === 'MARK' && parent.classList.contains('rs-loc-highlight')) {
        return;
      }

      const before = text.substring(0, index);
      const matchText = text.substring(index, index + phrase.length);
      const after = text.substring(index + phrase.length);

      const beforeNode = document.createTextNode(before);
      const afterNode = document.createTextNode(after);

      const mark = document.createElement('mark');
      mark.className = `rs-loc-highlight ${isCorrect ? 'correct' : 'wrong'}`;
      mark.setAttribute('onclick', `scrollToReadingReviewCard(${qNum})`);
      mark.setAttribute('title', `Q${qNum}`);
      mark.textContent = matchText;

      const badge = document.createElement('span');
      badge.className = 'rs-loc-badge';
      badge.textContent = qNum;
      mark.appendChild(badge);

      parent.insertBefore(beforeNode, node);
      parent.insertBefore(mark, node);
      parent.insertBefore(afterNode, node);
      parent.removeChild(node);

      _highlightDOMTextNode(afterNode, phrase, qNum, isCorrect);
    }
  } else if (node.nodeType === Node.ELEMENT_NODE) {
    if (node.tagName === 'MARK' && node.classList.contains('rs-loc-highlight')) {
      return;
    }
    const children = Array.from(node.childNodes);
    for (const child of children) {
      _highlightDOMTextNode(child, phrase, qNum, isCorrect);
    }
  }
}

/**
 * Highlight answer_location phrases inside passage DOM container element recursively.
 */
function _highlightAnswerLocations(containerElement, resultMap, part) {
  const highlights = [];
  (part.question_groups || []).forEach(group => {
    (group.questions || []).forEach(q => {
      const r = resultMap[q.number];
      const loc = (r && r.answer_location) ? r.answer_location.trim() : '';
      if (loc) highlights.push({ phrase: loc, qNum: q.number, isCorrect: r.is_correct });
    });
  });

  // Longest phrase first to avoid nested replacements
  highlights.sort((a, b) => b.phrase.length - a.phrase.length);

  highlights.forEach(({ phrase, qNum, isCorrect }) => {
    _highlightDOMTextNode(containerElement, phrase, qNum, isCorrect);
  });
}

/** Called from passage highlight onclick */
window.scrollToReadingReviewCard = function (qNum) {
  const card = document.getElementById(`rs-review-card-${qNum}`);
  if (card) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
};

_bootReadingTest();
