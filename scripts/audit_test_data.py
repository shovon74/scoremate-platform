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

Usage (repo root):  python scripts/audit_test_data.py [path/to/scoremate.db]
"""
import sqlite3, json, re, sys, collections
from pathlib import Path
sys.path.insert(0, '.')
from blueprints.listening.scoring import normalize, answer_variants
db = sqlite3.connect(sys.argv[1] if len(sys.argv) > 1 else 'scoremate.db')
FILL = {'note_completion','summary_completion','sentence_completion','table_completion','flow_chart_completion',
        'short_answer','diagram_labeling','form_completion'}
problems = collections.defaultdict(list)

def letters_of(lst): return [str(o.get('letter','')).strip() for o in (lst or []) if isinstance(o, dict)]

def strip_tags(h): return re.sub(r'<[^>]+>', ' ', h or '')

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
W_KEYS = {'task', 'minutes', 'min_words', 'title', 'prompt', 'image_url', 'source_url', 'chart_type', 'essay_type'}
CHART_TYPES = {'line_graph', 'bar_chart', 'pie_chart', 'table', 'map', 'process', 'chart', 'mixed'}
ESSAY_TYPES = {'opinion', 'discussion', 'advantages_disadvantages', 'positive_negative', 'problem_solution', 'two_part'}
SENTENCE_STARTS = r'Others|Some|Many|However|In|It|This|These|They|Therefore|Nowadays|Do|Discuss|What|Why|How|To'


def audit_writing(slug, d, P, where):
    m = re.fullmatch(r'cambridge-ielts-(\d+)-academic-writing-test-(\d)', slug)
    if not m: P.append(f'slug {slug!r} not in the expected form')
    elif (int(m.group(1)), int(m.group(2))) != (d.get('book'), d.get('test_number')):
        P.append(f"book/test {d.get('book')}/{d.get('test_number')} do not match the slug")
    if d.get('slug', slug) != slug: P.append(f"slug field {d.get('slug')!r} differs from {where}")
    if d.get('track') != 'academic': P.append(f"track {d.get('track')!r}")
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
        if not re.fullmatch(rf"https://www\.jumpinto\.com/ielts/practice/academic/{d.get('book')}/{d.get('test_number')}/writing/{n}", t.get('source_url') or ''):
            P.append(f"{T}: source_url {t.get('source_url')!r}")
        if n == 1:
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

bad = {k: v for k, v in problems.items() if v}
for skill in ('reading', 'listening', 'writing', 'writing-db'):
    ks = [k for k in problems if k[0] == skill]
    if skill == 'writing-db' and not ks: continue
    print(f'\n===== {skill.upper()}: {len(ks)} tests, {sum(1 for k in ks if problems[k])} with problems')
    for k in ks:
        for line in problems[k]: print(f'  {k[1].replace("cambridge-ielts-","c")}: {line}')
