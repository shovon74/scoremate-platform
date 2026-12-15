"""
audit_test_data.py — check every Reading and Listening test in a ScoreMate SQLite DB
for the import errors found in December 2026:

  - question numbers not exactly 1-40, empty answers
  - a fill-in question with no answer box ([[N]] marker) in its notes/table
  - leftover <input>, raw {'items': ...} text, empty bullets, duplicate or stray markers
  - choice answers that are not one of the options / list letters
  - fill-in answers that do not appear in the passage (Reading) or transcript
    (Listening); for Listening also a {{...}}[[N]] transcript marker that does not
    contain the answer

"not found" lines can be fine when the answer is a spoken form ("the 6th" -> "6 April").

Usage (repo root):  python scripts/audit_test_data.py [path/to/scoremate.db]
"""
import sqlite3, json, re, sys, collections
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

bad = {k: v for k, v in problems.items() if v}
for skill in ('reading', 'listening'):
    ks = [k for k in problems if k[0] == skill]
    print(f'\n===== {skill.upper()}: {len(ks)} tests, {sum(1 for k in ks if problems[k])} with problems')
    for k in ks:
        for line in problems[k]: print(f'  {k[1].replace("cambridge-ielts-","c")}: {line}')
