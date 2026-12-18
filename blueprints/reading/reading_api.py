import copy
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from utils.attempts import latest_attempts_by_test
from blueprints.listening.scoring import check_text
from models.reading import ReadingTest, ReadingAttempt

reading_api_bp = Blueprint('reading_api', __name__)

# Raw score out of 40 -> IELTS band: (lowest raw score, band), highest first.
# Academic and General Training use different tables. These match the band
# score calculator (static/js/calculators.js, mapRawToBand), so a test result and
# the calculator always agree. Any raw score from 1 up to the lowest row
# is 2.5; a raw score of 0 is 0.
BAND_TABLES = {
    'academic': [
        (39, 9.0), (37, 8.5), (35, 8.0), (33, 7.5), (30, 7.0), (27, 6.5),
        (23, 6.0), (19, 5.5), (15, 5.0), (13, 4.5), (10, 4.0), (7, 3.5),
        (5, 3.0),
    ],
    'general': [
        (40, 9.0), (39, 8.5), (37, 8.0), (36, 7.5), (34, 7.0), (32, 6.5),
        (30, 6.0), (27, 5.5), (23, 5.0), (19, 4.5), (15, 4.0), (12, 3.5),
        (9, 3.0),
    ],
}


def raw_to_band(score, category='academic'):
    """Convert a raw Reading score (0-40) to a band for the test's category."""
    if not score or score <= 0:
        return 0.0
    table = BAND_TABLES.get(category or 'academic', BAND_TABLES['academic'])
    for threshold, band in table:
        if score >= threshold:
            return band
    return 2.5

def _check_answer(q_type, user_answer, correct_answer, acceptable_answers):
    """
    Type-aware answer checking — mirrors listening_api._check_answer().

    - mcq_choose_2 / mcq_choose_3:
        Each question in the pair stores the FULL correct set (e.g. 'A / C').
        The renderer assigns one letter per question number (sorted alphabetically).
        A question is correct if its assigned letter is IN the correct set.
        Scoring: 1 mark per question → student gets 1/2 for one correct letter,
        2/2 for both, 0/2 for none. This matches IELTS Choose TWO marking.

    - all others: same rules as Listening (blueprints/listening/scoring.py):
        case, accents, spacing and edge punctuation are ignored; the stored answer
        may list variants separated by "|" ("colour | color"); words in
        parentheses are optional; acceptable_answers adds more variants.
    """
    if q_type in ('mcq_choose_2', 'mcq_choose_3'):
        # Build the correct set from the stored answer (e.g. 'A / C' → {'A', 'C'})
        if isinstance(correct_answer, list):
            correct_set = set(a.strip().upper() for a in correct_answer)
        else:
            correct_set = set(
                a.strip().upper()
                for a in str(correct_answer).replace('/', ',').split(',')
                if a.strip()
            )
        # User answer is a single letter assigned by the renderer (or empty if unanswered)
        u = str(user_answer).strip().upper() if user_answer else ''
        return bool(u) and u in correct_set

    # All text / select / radio types
    acceptable = acceptable_answers if isinstance(acceptable_answers, list) else None
    return check_text(user_answer, correct_answer, acceptable)

def strip_answers(test_json):
    """
    Deep-copy the test JSON and remove all answer fields before sending to the student.
    CRITICAL: Answers must NEVER be sent to the frontend.
    """
    safe = copy.deepcopy(test_json)
    for part in safe.get('parts', []):
        for group in part.get('question_groups', []):
            for question in group.get('questions', []):
                question.pop('answer', None)
                question.pop('acceptable_answers', None)
                question.pop('explanation', None)
                question.pop('answer_location', None)
    return safe


@reading_api_bp.route('/tests', methods=['GET'])
def list_tests():
    """
    GET /api/reading/tests
    List published tests (paginated). Filter: ?category=academic&type=tfng
    Returns: title, slug, category, question_count. NO test content.
    Auth: Optional
    """
    category = request.args.get('category')
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)

    query = ReadingTest.query.filter_by(is_published=True)

    if category:
        query = query.filter_by(category=category)

    query = query.order_by(ReadingTest.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    # The signed-in student's own latest result per test (empty for guests)
    mine = latest_attempts_by_test(ReadingAttempt, [t.id for t in pagination.items])

    tests = [{
        'title': t.title,
        'slug': t.slug,
        'category': t.category,
        'source_book': t.source_book,
        'total_questions': t.total_questions,
        'time_limit': t.time_limit,
        'mine': mine.get(t.id),
    } for t in pagination.items]

    return jsonify({
        'success': True,
        'tests': tests,
        'total': pagination.total,
        'page': pagination.page,
        'pages': pagination.pages,
    })


@reading_api_bp.route('/tests/<slug>', methods=['GET'])
@login_required
def get_test(slug):
    """
    GET /api/reading/tests/<slug>
    Full test data for rendering: passages + questions. NEVER includes answers.
    Auth: Required
    """
    test = ReadingTest.query.filter_by(slug=slug, is_published=True).first()

    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404

    safe_json = strip_answers(test.test_json)

    return jsonify({
        'success': True,
        'test': {
            'id': test.id,
            'title': test.title,
            'slug': test.slug,
            'category': test.category,
            'source_book': test.source_book,
            'total_questions': test.total_questions,
            'time_limit': test.time_limit,
            'data': safe_json,
        }
    })


@reading_api_bp.route('/tests/<slug>/submit', methods=['POST'])
@login_required
def submit_test(slug):
    """
    POST /api/reading/tests/<slug>/submit
    Submit answers {q_number: answer}. Returns: score, band_score, results, time_taken.
    Auth: Required
    """
    test = ReadingTest.query.filter_by(slug=slug, is_published=True).first()

    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404

    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': 'Request body required'}), 400

    answers = data.get('answers', {})
    time_taken = data.get('time_taken', 0)

    score = 0
    results = []

    for part in test.test_json.get('parts', []):
        for group in part.get('question_groups', []):
            q_type = group.get('type', '')
            for question in group.get('questions', []):
                q_num       = str(question['number'])
                correct     = question.get('answer', '')
                acceptable  = question.get('acceptable_answers', [])
                explanation = question.get('explanation', '')
                answer_loc  = question.get('answer_location', '')

                user_val   = answers.get(q_num, '')
                if isinstance(user_val, str):
                    user_val = user_val.strip()

                is_correct = _check_answer(q_type, user_val, correct, acceptable)
                if is_correct:
                    score += 1

                results.append({
                    'number':          int(q_num),
                    'user_answer':     user_val,
                    'correct_answer':  correct,
                    'is_correct':      is_correct,
                    'explanation':     explanation,
                    'answer_location': answer_loc,
                })

    band_score = raw_to_band(score, test.category)

    from models import db
    attempt = ReadingAttempt(
        user_id=current_user.id,
        test_id=test.id,
        answers_json=answers,
        score=score,
        band_score=band_score,
        time_taken=time_taken,
    )
    db.session.add(attempt)
    db.session.commit()

    return jsonify({
        'success': True,
        'score': score,
        'total': test.total_questions,
        'band_score': band_score,
        'time_taken': time_taken,
        'results': results,
    })


@reading_api_bp.route('/attempts', methods=['GET'])
@login_required
def list_attempts():
    """
    GET /api/reading/attempts
    User's attempt history. Returns: test title, score, band, date.
    Auth: Required
    """
    attempts = ReadingAttempt.query.filter_by(
        user_id=current_user.id
    ).order_by(ReadingAttempt.completed_at.desc()).all()

    results = []
    for a in attempts:
        test = ReadingTest.query.get(a.test_id)
        results.append({
            'id': a.id,
            'test_title': test.title if test else 'Deleted Test',
            'test_slug': test.slug if test else None,
            'score': a.score,
            'total': test.total_questions if test else None,
            'band_score': a.band_score,
            'time_taken': a.time_taken,
            'completed_at': a.completed_at.isoformat() if a.completed_at else None,
        })

    return jsonify({
        'success': True,
        'attempts': results,
    })
