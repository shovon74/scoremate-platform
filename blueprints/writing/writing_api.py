"""Student API for the Writing test bank (/api/writing/tests).

Writing tests hold no answers, so the full test is returned. Guests may use it,
like the Writing pages themselves. A signed-in student also gets "mine": their
latest band for each task of the test (EvaluationResult.test_slug)."""
from flask import Blueprint, request, jsonify
from flask_login import current_user

from models.user import EvaluationResult
from models.writing import WritingTest

writing_api_bp = Blueprint('writing_api', __name__)


@writing_api_bp.route('/tests', methods=['GET'])
def list_tests():
    """GET /api/writing/tests?category=academic|general — published tests, newest book first."""
    query = WritingTest.query.filter_by(is_published=True)
    category = request.args.get('category')
    if category:
        query = query.filter_by(category=category)
    tests = query.order_by(WritingTest.book.desc(), WritingTest.test_number).all()
    mine = _mine([t.slug for t in tests])
    return jsonify({'success': True, 'total': len(tests),
                    'tests': [{**t.summary(), 'mine': mine.get(t.slug)} for t in tests]})


def _mine(slugs):
    """{slug: {"task1": {band_score, completed_iso}, "task2": {...}, "completed_iso"}}
    for the signed-in student: the latest band of each task they have scored."""
    if not slugs or not current_user.is_authenticated:
        return {}
    rows = (EvaluationResult.query
            .filter(EvaluationResult.user_id == current_user.id, EvaluationResult.test_slug.in_(slugs))
            .order_by(EvaluationResult.created_at, EvaluationResult.id).all())
    out = {}
    for r in rows:  # oldest first, so the latest band wins
        iso = r.created_at.isoformat() + 'Z' if r.created_at else None
        entry = out.setdefault(r.test_slug, {})
        entry['task2' if r.module == 'task2' else 'task1'] = {'band_score': r.band_score, 'completed_iso': iso}
        entry['completed_iso'] = iso
    return out


@writing_api_bp.route('/tests/<slug>', methods=['GET'])
def get_test(slug):
    """GET /api/writing/tests/<slug> — one published test with both tasks."""
    test = WritingTest.query.filter_by(slug=slug, is_published=True).first()
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404
    return jsonify({'success': True, 'test': {**test.summary(), 'data': test.test_json}})
