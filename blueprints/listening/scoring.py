"""
Listening answer checking and scoring. Pure functions (no Flask, no DB) so the
rules can be unit-tested directly.

Rules:
- Text answers are normalised before comparing: case, accents, curly quotes,
  whitespace, thousands separators and leading/trailing punctuation are ignored.
- A correct answer may list variants separated by "|" ("10 | ten"), and words in
  parentheses are optional ("(the) station" accepts "the station" and "station").
  acceptable_answers adds more variants.
- mcq_multiple with a "numbers" list (e.g. [21, 22]) is official IELTS
  "Choose TWO": one mark per correct letter, in any order. Only the first
  len(numbers) letters submitted count, so selecting every option gains nothing.
- mcq_multiple without "numbers" is the legacy format: one mark, exact set match.
"""
import itertools
import re
import unicodedata

_PUNCT_EDGES = ' .,;:!?"\''
_MAX_OPTIONAL_GROUPS = 4


def normalize(value):
    """Canonical form of a typed answer for comparison."""
    s = unicodedata.normalize('NFKD', str(value))
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = (s.replace('‘', "'").replace('’', "'")
          .replace('“', '"').replace('”', '"')
          .replace('–', '-').replace('—', '-'))
    s = s.lower().strip()
    s = re.sub(r'(?<=\d),(?=\d{3}\b)', '', s)   # 1,000 -> 1000
    s = re.sub(r'\s+', ' ', s)
    return s.strip(_PUNCT_EDGES)


def _expand_optional(text):
    """'(the) old station' -> ['the old station', 'old station']."""
    pieces = re.split(r'(\([^()]*\))', text)
    optional_idx = [i for i, p in enumerate(pieces) if p.startswith('(') and p.endswith(')')]
    if not optional_idx or len(optional_idx) > _MAX_OPTIONAL_GROUPS:
        return [text]
    out = []
    for keep in itertools.product((True, False), repeat=len(optional_idx)):
        chosen = list(pieces)
        for flag, i in zip(keep, optional_idx):
            chosen[i] = pieces[i][1:-1] if flag else ''
        out.append(''.join(chosen))
    return out


def answer_variants(correct, acceptable=None):
    """All normalised strings that count as correct."""
    raw = []
    for source in [correct] + list(acceptable or []):
        if source is None or isinstance(source, (list, dict)):
            continue
        raw.extend(str(source).split('|'))
    variants = set()
    for r in raw:
        for v in _expand_optional(r.strip()):
            n = normalize(v)
            if n:
                variants.add(n)
    return variants


def check_text(user_answer, correct, acceptable=None):
    if user_answer is None or isinstance(user_answer, (list, dict)):
        return False
    user = normalize(user_answer)
    return bool(user) and user in answer_variants(correct, acceptable)


def _letters(value):
    """'B/D', 'B, D', ['b','D'] -> ['B','D'] (order kept, duplicates dropped)."""
    if value is None:
        return []
    items = value if isinstance(value, list) else re.split(r'[,/|\s]+', str(value))
    out = []
    for item in items:
        letter = str(item).strip().upper()
        if letter and letter not in out:
            out.append(letter)
    return out


def score_choose_n(user_answer, correct, numbers):
    """
    One result row per question number. Correct picks are listed first, so
    row i is correct when the student got at least i+1 letters right.
    """
    correct_letters = _letters(correct)
    picked = _letters(user_answer)[:len(numbers)]
    hits    = [l for l in picked if l in correct_letters]
    wrong   = [l for l in picked if l not in correct_letters]
    missing = [l for l in correct_letters if l not in hits]
    shown_user    = hits + wrong
    shown_correct = hits + missing
    rows = []
    for i, n in enumerate(numbers):
        rows.append({
            'number':         int(n),
            'user_answer':    shown_user[i] if i < len(shown_user) else '',
            'correct_answer': shown_correct[i] if i < len(shown_correct) else '',
            'is_correct':     i < len(hits),
        })
    return rows


def _legacy_multi_correct(user_answer, correct):
    user = set(_letters(user_answer))
    return bool(user) and user == set(_letters(correct))


def score_test(test_json, user_answers, answer_locations=None):
    """
    Score a submission.
    user_answers: {"1": "kings", "21": ["B","D"], ...} (keys are question numbers)
    answer_locations: {question_number: "transcript span"} for review
    Returns (score, total, results) with results sorted by question number.
    """
    answer_locations = answer_locations or {}
    user_answers = user_answers or {}
    results = []

    for part in test_json.get('parts', []):
        for group in part.get('question_groups', []):
            q_type = group.get('type')
            for q in group.get('questions', []):
                numbers = q.get('numbers') if q_type == 'mcq_multiple' else None
                correct     = q.get('answer', '')
                acceptable  = q.get('acceptable_answers', []) or []
                explanation = q.get('explanation', '')

                if numbers:
                    first = q.get('number', numbers[0])
                    user = user_answers.get(str(first))
                    if not isinstance(user, list):   # also accept one letter per number
                        user = [user_answers.get(str(n)) for n in numbers if user_answers.get(str(n))]
                    for row in score_choose_n(user, correct, numbers):
                        row['explanation'] = explanation
                        row['answer_location'] = answer_locations.get(row['number'], q.get('answer_location', ''))
                        results.append(row)
                    continue

                number = int(q['number'])
                user = user_answers.get(str(number), '')
                if q_type == 'mcq_multiple':
                    is_correct = _legacy_multi_correct(user, correct)
                else:
                    is_correct = check_text(user, correct, acceptable)
                results.append({
                    'number':          number,
                    'user_answer':     user,
                    'correct_answer':  correct,
                    'is_correct':      is_correct,
                    'explanation':     explanation,
                    'answer_location': answer_locations.get(number, q.get('answer_location', '')),
                })

    results.sort(key=lambda r: r['number'])
    score = sum(1 for r in results if r['is_correct'])
    return score, len(results), results
