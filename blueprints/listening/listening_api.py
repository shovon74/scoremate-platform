import copy
import re
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from utils.attempts import latest_attempts_by_test
from models import db
from models.listening import ListeningTest, ListeningAttempt
from blueprints.listening.scoring import score_test

_MARKUP_RE = re.compile(r'\{\{(.*?)\}\}\[\[(\d+)\]\]', re.DOTALL)

listening_api_bp = Blueprint('listening_api', __name__)

# ── Band score mapping (same as IELTS standard) ───────────────────────────────
# Raw score out of 40 → IELTS band
BAND_MAP = [
    (39, 9.0), (37, 8.5), (35, 8.0), (32, 7.5), (30, 7.0),
    (26, 6.5), (23, 6.0), (18, 5.5), (16, 5.0), (13, 4.5),
    (10, 4.0), ( 8, 3.5), ( 6, 3.0), ( 4, 2.5), ( 2, 2.0),
    ( 1, 1.0), ( 0, 0.0),
]


def raw_to_band(score):
    """Convert raw correct count (0–40) to IELTS band score."""
    for threshold, band in BAND_MAP:
        if score >= threshold:
            return band
    return 0.0


def strip_answers(test_json):
    """
    Deep-copy test JSON and remove answer/explanation/answer_location fields
    before sending to the student. CRITICAL: answers must NEVER reach the frontend
    before submission.
    """
    safe = copy.deepcopy(test_json)
    for part in safe.get('parts', []):
        # {{answer}}[[N]] markup in the transcript reveals answers; it is
        # returned by the submit endpoint instead.
        part.pop('transcript', None)
        part.pop('source_audio_url', None)
        # q_refs says which sentence answers which question; keep only the text and timing.
        for seg in part.get('transcript_segments') or []:
            seg.pop('q_refs', None)
        for group in part.get('question_groups', []):
            for q in group.get('questions', []):
                q.pop('answer', None)
                q.pop('acceptable_answers', None)
                q.pop('explanation', None)
                q.pop('answer_location', None)
    return safe


# ── List published tests ───────────────────────────────────────────────────────

@listening_api_bp.route('/tests', methods=['GET'])
def list_tests():
    """
    GET /api/listening/tests
    List published tests. Filter: ?category=academic|general
    Returns metadata only — no test content.
    Auth: Optional
    """
    category = request.args.get('category')
    page     = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)

    query = ListeningTest.query.filter_by(is_published=True)
    if category:
        query = query.filter_by(category=category)

    query      = query.order_by(ListeningTest.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    # The signed-in student's own latest result per test (empty for guests)
    mine = latest_attempts_by_test(ListeningAttempt, [t.id for t in pagination.items])

    tests = [{
        'title':           t.title,
        'slug':            t.slug,
        'category':        t.category,
        'source_book':     t.source_book,
        'total_questions': t.total_questions,
        'time_limit':      t.time_limit,
        'has_transcript':  t.has_transcript,
        'mine':            mine.get(t.id),
    } for t in pagination.items]

    return jsonify({
        'success': True,
        'tests':   tests,
        'total':   pagination.total,
        'page':    pagination.page,
        'pages':   pagination.pages,
    })


# ── Get single test (student) ──────────────────────────────────────────────────

@listening_api_bp.route('/tests/<slug>', methods=['GET'])
@login_required
def get_test(slug):
    """
    GET /api/listening/tests/<slug>
    Full test JSON for rendering. Answers/explanations stripped.
    Auth: Required
    """
    test = ListeningTest.query.filter_by(slug=slug, is_published=True).first()
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404

    safe_json = strip_answers(test.test_json)

    return jsonify({
        'success': True,
        'test': {
            'id':              test.id,
            'title':           test.title,
            'slug':            test.slug,
            'category':        test.category,
            'source_book':     test.source_book,
            'total_questions': test.total_questions,
            'time_limit':      test.time_limit,
            'has_transcript':  test.has_transcript,
            'data':            safe_json,
        }
    })


# ── Submit answers ─────────────────────────────────────────────────────────────

@listening_api_bp.route('/tests/<slug>/submit', methods=['POST'])
@login_required
def submit_test(slug):
    """
    POST /api/listening/tests/<slug>/submit

    Body: { "answers": {"1": "kings", "21": ["B","D"]}, "time_taken": 1234,
            "mode": "practice"|"mock", "restart_count": 0 }

    Returns:
      score, total, band_score, time_taken,
      results: [{number, user_answer, correct_answer, is_correct,
                 explanation, answer_location}],
      has_transcript, transcripts: {part_number: "full text"}
    """
    test = ListeningTest.query.filter_by(slug=slug, is_published=True).first()
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404

    body = request.get_json()
    if not body:
        return jsonify({'success': False, 'error': 'Request body required'}), 400

    user_answers = body.get('answers') or {}     # {str(q_number): answer}
    if not isinstance(user_answers, dict):
        return jsonify({'success': False, 'error': 'answers must be an object'}), 400
    try:
        time_taken = max(int(body.get('time_taken', 0)), 0)
    except (TypeError, ValueError):
        time_taken = 0
    mode = body.get('mode') if body.get('mode') in ('practice', 'mock') else 'practice'
    try:
        restart_count = max(int(body.get('restart_count', 0)), 0) if mode == 'mock' else 0
    except (TypeError, ValueError):
        restart_count = 0

    # ── Parse {{...}}[[N]] transcript markup → per-question answer location ──
    answer_location_map = {}   # int(q_num) -> "the text span"
    transcripts = {}           # {part_number: transcript with markup intact}
    for part in test.test_json.get('parts', []):
        transcript = part.get('transcript', '')
        if test.has_transcript:
            transcripts[str(part.get('part_number'))] = transcript
        for match in _MARKUP_RE.finditer(transcript or ''):
            # Keep first occurrence if a question is marked multiple times
            answer_location_map.setdefault(int(match.group(2)), match.group(1))

    score, total, results = score_test(test.test_json, user_answers, answer_location_map)
    band_score = raw_to_band(score)

    # ── Save attempt ───────────────────────────────────────────────────────
    attempt = ListeningAttempt(
        user_id       = current_user.id,
        test_id       = test.id,
        answers_json  = user_answers,
        score         = score,
        band_score    = band_score,
        time_taken    = time_taken,
        mode          = mode,
        restart_count = restart_count,
        results_json  = [{k: r[k] for k in ('number', 'user_answer', 'correct_answer', 'is_correct')}
                         for r in results],
    )
    db.session.add(attempt)
    db.session.commit()

    return jsonify({
        'success':        True,
        'score':          score,
        'total':          total,
        'band_score':     band_score,
        'time_taken':     time_taken,
        'mode':           mode,
        'restart_count':  restart_count,
        'results':        results,
        'has_transcript': test.has_transcript,
        'transcripts':    transcripts,
    })


# ── Attempt history ────────────────────────────────────────────────────────────

@listening_api_bp.route('/attempts', methods=['GET'])
@login_required
def list_attempts():
    """
    GET /api/listening/attempts
    Current user's listening attempt history.
    Auth: Required
    """
    attempts = ListeningAttempt.query.filter_by(
        user_id=current_user.id
    ).order_by(ListeningAttempt.completed_at.desc()).all()

    results = []
    for a in attempts:
        t = ListeningTest.query.get(a.test_id)
        results.append({
            'id':           a.id,
            'test_title':   t.title if t else 'Deleted Test',
            'test_slug':    t.slug  if t else None,
            'score':        a.score,
            'total':        t.total_questions if t else None,
            'band_score':   a.band_score,
            'time_taken':   a.time_taken,
            'completed_at': a.completed_at.isoformat() if a.completed_at else None,
        })

    return jsonify({'success': True, 'attempts': results})
