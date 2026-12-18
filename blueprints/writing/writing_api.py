"""Student API for the Writing test bank (/api/writing/tests).

Writing tests hold no answers, so the full test is returned. Guests may use it,
like the Writing pages themselves."""
from flask import Blueprint, request, jsonify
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
    return jsonify({'success': True, 'tests': [t.summary() for t in tests], 'total': len(tests)})


@writing_api_bp.route('/tests/<slug>', methods=['GET'])
def get_test(slug):
    """GET /api/writing/tests/<slug> — one published test with both tasks."""
    test = WritingTest.query.filter_by(slug=slug, is_published=True).first()
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404
    return jsonify({'success': True, 'test': {**test.summary(), 'data': test.test_json}})
