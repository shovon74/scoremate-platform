"""
audit_test_data.py — check every Reading and Listening test in a ScoreMate SQLite DB
for the import errors found in December 2026, and every Writing test (the built JSON
files in scripts/jumpinto_scraper/output/scraped_writing/, plus the writing_test table
once it exists):

  - question numbers not exactly 1-40, empty answers
  - a fill-in question with no answer box ([[N]] marker) in its notes/table
  - leftover <input>, raw {'items': ...} text, empty bullets, duplicate or stray markers
  - choice answers that are not one of the options / list letters
  - fill-in answers that do not appear in the passage (Reading) or transcript
    (Listening); for Listening also a {{...}}[[N]] transcript marker that does not
    contain the answer

"not found" lines can be fine when the answer is a spoken form ("the 6th" -> "6 April").

Writing checks: slug, book and test number agree; exactly Task 1 and Task 2 with the
right minutes and word minimum; prompt lines present, with no HTML or leftover model
answer; spacing typos and a capitalised word straight after a lowercase one (a likely
missing full stop: "check" lines, which can be fine for names); Task 1 has the standard
"Summarise ..." line and a chart image that exists, opens and is named a<book>t<test>w1;
known chart and essay types; Task 2 asks something; no prompt used by two tests.

Speaking checks (the built files in scripts/jumpinto_scraper/output/scraped_speaking/, plus
the speaking_test table once it exists): slug, book and test number agree; exactly Part 1, 2
and 3 with the expected answer times (stop 45 / 135 / 90 s, 1 minute to prepare Part 2); Part 1
and Part 3 topics hold questions that end with "?"; Part 2 has a "Describe ..." intro, points
and an "and explain ..." closing; no HTML, spacing typos or audio links; known fields only
(no model answer); no cue card or topic used by two tests.

Metadata checks (META, the built files of all four modules and the DB tables): every stored
question type is in utils/question_types.py; every test has a provider listed in
utils/providers.py (in a built file it must also match the book name; in the DB an admin may
have chosen another), and a book and test number that match its slug;
Reading and Listening files have a category (Writing: track); in the DB, the filter columns
are filled in and match the test (they are refreshed at app startup).

Usage (repo root):  python scripts/audit_test_data.py [path/to/scoremate.db]
"""
import sqlite3, json, re, sys, collections
from pathlib import Path
sys.path.insert(0, '.')
from blueprints.listening.scoring import normalize, answer_variants
from utils.question_types import CHART_TYPES as _CHARTS, LETTER_TYPES as _LETTERS, STORED, question_types, unknown_types
from utils.providers import PROVIDERS, book_and_test, provider_for
db = sqlite3.connect(sys.argv[1] if len(sys.argv) > 1 else 'scoremate.db')
FILL = {'note_completion','summary_completion','sentence_completion','table_completion','flow_chart_completion',
        'short_answer','diagram_labeling','form_completion'}
problems = collections.defaultdict(list)

def letters_of(lst): return [str(o.get('letter','')).strip() for o in (lst or []) if isinstance(o, dict)]

def strip_tags(h): return re.sub(r'<[^>]+>', ' ', h or '')

# Listening answers checked by hand: the audio says it another way, and the marker is right.
# (slug, question) -> the marked words. Anything else that differs is still reported.
CHECKED_MARKS = {
    ('cambridge-ielts-18-academic-listening-test-1', 2): '24th of April',
    ('cambridge-ielts-18-academic-listening-test-4', 9): 'One fifteen.',
    ('cambridge-ielts-19-academic-listening-test-4', 1): "It's K A E D E N, in case you ever need to write it.",
    ('cambridge-ielts-21-academic-listening-test-2', 6): "uh, Yes, it's on the 6th.",
}

for table in ('reading_test', 'listening_test'):
    skill = table.split('_')[0]
    for slug, tj, pub in db.execute(f"select slug, test_json, is_published from {table} order by slug"):
        d = json.loads(tj); P = problems[(skill, slug)]
        nums = []
        for p in d['parts']:
            if skill == 'reading':
                src = ' '.join(' '.join(s.get('paragraphs', [])) + ' ' + (s.get('heading') or '') for s in p['passage'].get('sections', []))
                src += ' ' + (p['passage'].get('title') or '')
            else:
                raw = p.get('transcript') or ''
                src = re.sub(r'\{\{(.*?)\}\}\[\[\d+\]\]', r'\1', raw)
                marks = {int(n): a for a, n in re.findall(r'\{\{(.*?)\}\}\[\[(\d+)\]\]', raw)}
            nsrc = normalize(strip_tags(src)); nsrc_nospace = nsrc.replace('-', ' ')
            for g in p['question_groups']:
                t = g['type']; ctx = g.get('context_html') or ''; rng = g['question_range']
                pool = letters_of(g.get('option_pool'))
                for bad, why in (('<input>', 'unnumbered <input> in notes'), ("{'", 'raw dict text'), ('{"items"', 'raw dict text')):
                    if bad in ctx: P.append(f'{rng} {t}: {why}')
                if re.search(r'<li>\s*</li>', ctx): P.append(f'{rng} {t}: empty bullet')
                markers = [int(x) for x in re.findall(r'\[\[(\d+)\]\]', ctx)]
                dup = [n for n, c in collections.Counter(markers).items() if c > 1]
                if dup: P.append(f'{rng} {t}: duplicate blank markers {dup}')
                gq = [q['number'] for q in g['questions']]
                stray = [n for n in markers if n not in gq]
                if stray: P.append(f'{rng} {t}: blank markers for other questions {stray}')
                if t in FILL and ctx:
                    miss = [q['number'] for q in g['questions'] if q['number'] not in markers and not (q.get('text') or '').strip()]
                    if miss: P.append(f'{rng} {t}: no answer box for {miss}')
                for q in g['questions']:
                    n = q['number']; a = q.get('answer')
                    nums.extend(q.get('numbers') or [n]) if t == 'mcq_multiple' and q.get('numbers') else nums.append(n)
                    if a in (None, '', []): P.append(f'Q{n} {t}: empty answer'); continue
                    if t == 'tfng' and a not in ('TRUE','FALSE','NOT GIVEN'): P.append(f'Q{n} tfng: answer {a!r}')
                    elif t == 'ynng' and a not in ('YES','NO','NOT GIVEN'): P.append(f'Q{n} ynng: answer {a!r}')
                    elif t in ('mcq_single',):
                        if a not in letters_of(q.get('options')): P.append(f'Q{n} {t}: answer {a!r} not an option {letters_of(q.get("options"))}')
                    elif t in ('mcq_choose_2','mcq_choose_3','mcq_multiple'):
                        got = a if isinstance(a, list) else [x.strip() for x in re.split(r'[/,]', str(a)) if x.strip()]
                        opts = letters_of(q.get('options'))
                        if any(x not in opts for x in got): P.append(f'Q{n} {t}: answer {a!r} not in options {opts}')
                        want = len(q.get('numbers') or []) or (2 if t in ('mcq_choose_2',) else 3 if t == 'mcq_choose_3' else None)
                        if want and len(got) != want: P.append(f'Q{n} {t}: {len(got)} letters, expected {want}')
                    elif pool and t not in FILL - {'summary_completion'}:
                        if str(a).strip() not in pool: P.append(f'Q{n} {t}: answer {a!r} not in list {pool}')
                    elif t == 'map_labelling':
                        if not re.fullmatch(r'[A-Z]', str(a).strip()): P.append(f'Q{n} map: answer {a!r}')
                    elif t in FILL:
                        vs = answer_variants(a, q.get('acceptable_answers'))
                        if skill == 'listening' and marks.get(n) is not None and CHECKED_MARKS.get((slug, n)) == marks[n]:
                            continue
                        if not any(v in nsrc or v.replace('-', ' ') in nsrc_nospace for v in vs):
                            P.append(f'Q{n} {t}: answer {a!r} not found in {"passage" if skill=="reading" else "transcript"}')
                        if skill == 'listening':
                            if n not in marks: P.append(f'Q{n} {t}: no {{{{..}}}}[[{n}]] marker in transcript')
                            elif normalize(marks[n]) not in vs and not any(v in normalize(marks[n]) for v in vs):
                                P.append(f'Q{n} {t}: transcript marks {marks[n]!r}, answer {a!r}')
        c = collections.Counter(nums)
        missing = [n for n in range(1, 41) if c[n] == 0]; dupl = [n for n in c if c[n] > 1]; extra = [n for n in c if not 1 <= n <= 40]
        if missing: P.append(f'question numbers missing {missing}')
        if dupl: P.append(f'question numbers repeated {sorted(dupl)}')
        if extra: P.append(f'question numbers out of range {extra}')

# ── Writing ──────────────────────────────────────────────────────────────
W_RULES = {1: (20, 150), 2: (40, 250)}
W_KEYS = {'task', 'minutes', 'min_words', 'title', 'prompt', 'image_url', 'source_url', 'chart_type', 'letter_type', 'essay_type'}
CHART_TYPES = set(_CHARTS)                   # the one list: utils/question_types.py
LETTER_TYPES = set(_LETTERS)                 # General Training Task 1
ESSAY_TYPES = set(STORED['writing_task2'])
SENTENCE_STARTS = r'Others|Some|Many|However|In|It|This|These|They|Therefore|Nowadays|Do|Discuss|What|Why|How|To'


def audit_writing(slug, d, P, where):
    m = re.fullmatch(r'cambridge-ielts-(\d+)-(academic|general)-writing-test-(\d)', slug)
    track = m.group(2) if m else None
    if not m: P.append(f'slug {slug!r} not in the expected form')
    elif (int(m.group(1)), int(m.group(3))) != (d.get('book'), d.get('test_number')):
        P.append(f"book/test {d.get('book')}/{d.get('test_number')} do not match the slug")
    if d.get('slug', slug) != slug: P.append(f"slug field {d.get('slug')!r} differs from {where}")
    if d.get('track') not in ('academic', 'general') or (track and d.get('track') != track):
        P.append(f"track {d.get('track')!r} (slug says {track!r})")
    track = d.get('track')
    tasks = d.get('tasks') or []
    if [t.get('task') for t in tasks] != [1, 2]: P.append(f"tasks {[t.get('task') for t in tasks]}, expected [1, 2]"); return
    for t in tasks:
        n = t['task']; T = f'Task {n}'
        extra = set(t) - W_KEYS
        if extra: P.append(f'{T}: unexpected fields {sorted(extra)} (model answer?)')
        if (t.get('minutes'), t.get('min_words')) != W_RULES[n]: P.append(f"{T}: {t.get('minutes')} min / {t.get('min_words')} words, expected {W_RULES[n]}")
        prompt = t.get('prompt') or []
        if not prompt or any(not str(x).strip() for x in prompt): P.append(f'{T}: empty prompt line'); continue
        text = ' '.join(prompt)
        if re.search(r'<[a-z/][^>]*>|&[a-z]+;|&#\d+;', text): P.append(f'{T}: HTML in prompt')
        if re.search(r'[,;:](?=[A-Za-z])|\.(?=[A-Z][a-z])|  |\s[,.;:?]', text): P.append(f'{T}: spacing typo near {re.search(r"[,;:](?=[A-Za-z])|[.](?=[A-Z][a-z])|  |[ ][,.;:?]", text).group(0)!r}')
        for hit in re.finditer(rf'\b[a-z]+ (?:{SENTENCE_STARTS})\b', text):
            P.append(f'{T}: check {hit.group(0)!r}: missing full stop?')
        if not t.get('title'): P.append(f'{T}: no title')
        # Academic from Jumpinto; General Training from Engnovate (Jumpinto has none)
        want_url = (rf"https://engnovate\.com/ielts-writing-tests/cambridge-ielts-{d.get('book')}-general-training-writing-test-{d.get('test_number')}/"
                    if track == 'general' else
                    rf"https://www\.jumpinto\.com/ielts/practice/{track}/{d.get('book')}/{d.get('test_number')}/writing/{n}")
        if not re.fullmatch(want_url, t.get('source_url') or ''):
            P.append(f"{T}: source_url {t.get('source_url')!r}")
        if n == 1 and track == 'general':
            # A letter: no chart, a letter type, and the prompt asks for a letter
            if t.get('image_url'): P.append('Task 1: General Training letter has an image')
            if t.get('chart_type'): P.append('Task 1: General Training letter has a chart_type')
            if t.get('letter_type') not in LETTER_TYPES: P.append(f"Task 1: letter_type {t.get('letter_type')!r}")
            if not re.search(r'\b(?:letter|email)\b', text, re.I): P.append('Task 1: prompt does not ask for a letter or email')
        elif n == 1:
            if not re.search(r'^Summarise the information by selecting and reporting the main features', prompt[-1]):
                P.append('Task 1: no standard "Summarise ..." line')
            if t.get('chart_type') not in CHART_TYPES: P.append(f"Task 1: chart_type {t.get('chart_type')!r}")
            img = t.get('image_url') or ''
            if not img: P.append('Task 1: no image'); continue
            name = img.split('/')[-1]
            if name != f"a{d.get('book')}t{d.get('test_number')}w1.jpg": P.append(f'Task 1: image named {name!r}')
            if img.startswith(('LOCAL:', '/static/')):
                f = Path(img[6:]) if img.startswith('LOCAL:') else Path(img.lstrip('/'))
                if not f.exists(): P.append(f'Task 1: image file missing {f} (run 7_scrape_writing.py, then upload_tests.py --module writing)')
                else:
                    try:
                        from PIL import Image
                        with Image.open(f) as im:
                            if im.width < 400: P.append(f'Task 1: image only {im.width}px wide')
                    except ImportError: pass
                    except Exception as e: P.append(f'Task 1: image does not open ({e})')
        else:
            if t.get('image_url'): P.append('Task 2: has an image')
            if t.get('essay_type') not in ESSAY_TYPES: P.append(f"Task 2: essay_type {t.get('essay_type')!r}")
            if not re.search(r'\?|\b(?:Discuss|Give reasons|Explain)\b', text): P.append('Task 2: no question or instruction')


w_seen = collections.defaultdict(list)
for f in sorted(Path('scripts/jumpinto_scraper/output/scraped_writing').glob('*.json')):
    d = json.loads(f.read_text(encoding='utf-8'))
    audit_writing(f.stem, d, problems[('writing', f.stem)], 'the file name')
    for t in d.get('tasks') or []:
        w_seen[normalize(' '.join(t.get('prompt') or []))].append(f'{f.stem} Task {t.get("task")}')
for where in w_seen.values():
    if len(where) > 1:
        for w in where: problems[('writing', w.split(' Task')[0])].append(f'prompt also used by {[x for x in where if x != w]}')
if db.execute("select 1 from sqlite_master where type='table' and name='writing_test'").fetchone():
    for slug, tj, cat, book, tno in db.execute(
            "select slug, test_json, category, book, test_number from writing_test order by slug"):
        row = {**json.loads(tj), 'slug': slug, 'track': cat, 'book': book, 'test_number': tno}
        audit_writing(slug, row, problems[('writing-db', slug)], 'the DB slug')


# ── Speaking ─────────────────────────────────────────────────────────────
S_RULES = {1: (45, 0), 2: (135, 60), 3: (90, 0)}   # part -> (stop, prep) seconds
S_KEYS = {'part', 'title', 'encourage', 'aim', 'stop', 'prep', 'topics', 'cue_card', 'source_url'}


def _text_problems(text, where, P):
    if not text or not str(text).strip(): P.append(f'{where}: empty text'); return
    if re.search(r'<[a-z/][^>]*>|&[a-z]+;|&#\d+;', text): P.append(f'{where}: HTML in text')
    if re.search(r'[,;:](?=[A-Za-z])|\.(?=[A-Z][a-z])|  |\s[,.;:?]|^\s|\s$', text): P.append(f'{where}: spacing typo in {text!r}')
    if re.search(r'mp3|https?://', text): P.append(f'{where}: link in text')


def audit_speaking(slug, d, P, where):
    m = re.fullmatch(r'cambridge-ielts-(\d+)-speaking-test-(\d)', slug)
    if not m: P.append(f'slug {slug!r} not in the expected form')
    elif (int(m.group(1)), int(m.group(2))) != (d.get('book'), d.get('test_number')):
        P.append(f"book/test {d.get('book')}/{d.get('test_number')} do not match the slug")
    if d.get('slug', slug) != slug: P.append(f"slug field {d.get('slug')!r} differs from {where}")
    parts = d.get('parts') or []
    if [x.get('part') for x in parts] != [1, 2, 3]: P.append(f"parts {[x.get('part') for x in parts]}, expected [1, 2, 3]"); return
    for x in parts:
        n = x['part']; T = f'Part {n}'
        extra = set(x) - S_KEYS
        if extra: P.append(f'{T}: unexpected fields {sorted(extra)} (model answer or audio?)')
        if (x.get('stop'), x.get('prep')) != S_RULES[n]: P.append(f"{T}: stop/prep {x.get('stop')}/{x.get('prep')}, expected {S_RULES[n]}")
        if not (isinstance(x.get('encourage'), int) and isinstance(x.get('aim'), int) and x['encourage'] < x['aim'] < (x.get('stop') or 0)):
            P.append(f"{T}: times encourage/aim/stop {x.get('encourage')}/{x.get('aim')}/{x.get('stop')} not in order")
        if not x.get('title'): P.append(f'{T}: no title')
        if not re.fullmatch(rf"https://www\.jumpinto\.com/ielts/practice/academic/{d.get('book')}/{d.get('test_number')}/speaking/{n}", x.get('source_url') or ''):
            P.append(f"{T}: source_url {x.get('source_url')!r}")
        if n == 2:
            c = x.get('cue_card') or {}
            if x.get('topics'): P.append('Part 2: has topics, expected a cue card')
            _text_problems(c.get('intro'), 'Part 2 intro', P)
            if not str(c.get('intro') or '').startswith('Describe'): P.append(f"Part 2: intro {c.get('intro')!r} does not start with Describe")
            if not 3 <= len(c.get('points') or []) <= 5: P.append(f"Part 2: {len(c.get('points') or [])} points, expected 3-5")
            for i, pt in enumerate(c.get('points') or []): _text_problems(pt, f'Part 2 point {i + 1}', P)
            _text_problems(c.get('closing'), 'Part 2 closing', P)
            if not str(c.get('closing') or '').startswith('and explain'): P.append(f"Part 2: closing {c.get('closing')!r} does not start with 'and explain'")
        else:
            if x.get('cue_card'): P.append(f'{T}: has a cue card')
            topics = x.get('topics') or []
            if not topics: P.append(f'{T}: no topics'); continue
            for t in topics:
                _text_problems(t.get('title'), f'{T} topic title', P)
                if not t.get('questions'): P.append(f"{T}: topic {t.get('title')!r} has no questions")
                for q in t.get('questions') or []:
                    _text_problems(q, f'{T} question', P)
                    if not str(q).endswith('?'): P.append(f'{T}: question without ?: {q!r}')


s_seen = collections.defaultdict(list)
for f in sorted(Path('scripts/jumpinto_scraper/output/scraped_speaking').glob('*.json')):
    d = json.loads(f.read_text(encoding='utf-8'))
    audit_speaking(f.stem, d, problems[('speaking', f.stem)], 'the file name')
    for x in d.get('parts') or []:
        if x.get('part') == 2: s_seen[normalize((x.get('cue_card') or {}).get('intro') or '')].append(f'{f.stem} Part 2')
        else:
            for t in x.get('topics') or []: s_seen[normalize(t.get('title') or '')].append(f'{f.stem} Part {x.get("part")}')
for where in s_seen.values():
    if len(where) > 1:
        for w in where: problems[('speaking', w.split(' Part')[0])].append(f'topic also used by {[x for x in where if x != w]}')
if db.execute("select 1 from sqlite_master where type='table' and name='speaking_test'").fetchone():
    for slug, tj, book, tno in db.execute("select slug, test_json, book, test_number from speaking_test order by slug"):
        audit_speaking(slug, {**json.loads(tj), 'slug': slug, 'book': book, 'test_number': tno}, problems[('speaking-db', slug)], 'the DB slug')

# ── Metadata: question types known to utils/question_types.py ─────────────
META_FILES = {
    'reading': 'scripts/engnovate_scraper/output/scraped',
    'listening': 'scripts/jumpinto_scraper/output/scraped_listening',
    'writing': 'scripts/jumpinto_scraper/output/scraped_writing',
    'speaking': 'scripts/jumpinto_scraper/output/scraped_speaking',
}


def audit_meta(module, slug, d, P, row=None):
    # d: a built file, or the DB's test_json (both keep parts/tasks at the top level)
    unknown = unknown_types(module, d)
    if unknown: P.append(f'question types not in utils/question_types.py: {unknown}')
    meta = row if row is not None else d
    book_name = meta.get('source_book') or meta.get('series')
    provider = meta.get('provider')
    if provider not in PROVIDERS: P.append(f'provider {provider!r} not in utils/providers.py')
    elif row is None and provider != provider_for(book_name): P.append(f'provider {provider!r} does not match {book_name!r}')
    if (meta.get('book'), meta.get('test_number')) != book_and_test(slug):
        P.append(f'book {meta.get("book")!r} / test {meta.get("test_number")!r} do not match the slug')
    if row is None and module in ('reading', 'listening') and meta.get('category') not in ('academic', 'general'):
        P.append(f'category {meta.get("category")!r}')
    if row is None and module == 'writing' and meta.get('track') not in ('academic', 'general'):
        P.append(f'track {meta.get("track")!r}')
    if row is not None:
        stored = json.loads(row['question_types']) if row.get('question_types') else None
        if stored != question_types(module, d):
            P.append(f'question_types {stored!r} out of date: restart the app to refresh them')


for module, folder in META_FILES.items():
    for f in sorted(Path(folder).glob('*.json')):
        audit_meta(module, f.stem, json.loads(f.read_text(encoding='utf-8')), problems[('meta', f'{module} file {f.stem}')])
db.row_factory = sqlite3.Row
for module in META_FILES:
    table = f'{module}_test'
    if not db.execute(f"select 1 from sqlite_master where type='table' and name='{table}'").fetchone():
        continue
    if 'question_types' not in {c[1] for c in db.execute(f'pragma table_info({table})')}:
        problems[('meta', f'{module} db')].append('no filter columns yet: start the app once to add them')
        continue
    for r in db.execute(f'select * from {table} order by slug'):
        row = dict(r)
        audit_meta(module, row['slug'], json.loads(row['test_json']), problems[('meta', f'{module} db {row["slug"]}')], row)

bad = {k: v for k, v in problems.items() if v}
for skill in ('reading', 'listening', 'writing', 'writing-db', 'speaking', 'speaking-db', 'meta'):
    ks = [k for k in problems if k[0] == skill]
    if skill in ('writing-db', 'speaking-db') and not ks: continue
    print(f'\n===== {skill.upper()}: {len(ks)} tests, {sum(1 for k in ks if problems[k])} with problems')
    for k in ks:
        for line in problems[k]: print(f'  {k[1].replace("cambridge-ielts-","c")}: {line}')
