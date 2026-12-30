"""Admin API for the Speaking test bank (/admin/speaking/*), same shape as the
Writing admin API so scripts/upload_tests.py --module speaking can create,
update and publish tests. Speaking tests have no images."""
from flask import Blueprint, request, jsonify, render_template
from flask_login import login_required
from models import db
from models.user import User
from models.speaking import SpeakingTest
from utils.decorators import role_required
from utils.providers import meta_error

speaking_admin_bp = Blueprint('speaking_admin', __name__)


def _questions_error(part, p):
    topics = p.get('topics')
    if not isinstance(topics, list) or not topics:
        return f'Part {part}: topics are required'
    for t in topics:
        qs = t.get('questions') if isinstance(t, dict) else None
        if not isinstance(qs, list) or not qs or not all(str(q).strip() for q in qs):
            return f'Part {part}: every topic needs questions'
    return None


def _validate(data, partial=False):
    """Return an error message, or None. partial=True for updates (fields optional)."""
    if not partial or 'title' in data:
        if not str(data.get('title') or '').strip():
            return 'title is required'
    if not partial and not str(data.get('slug') or '').strip():
        return 'slug is required'
    if not partial or 'test_json' in data:
        tj = data.get('test_json')
        parts = tj.get('parts') if isinstance(tj, dict) else None
        if not isinstance(parts, list) or sorted(p.get('part') for p in parts if isinstance(p, dict)) != [1, 2, 3]:
            return 'test_json.parts must hold Part 1, Part 2 and Part 3'
        for p in parts:
            n = p['part']
            stop = p.get('stop')
            if not isinstance(stop, int) or isinstance(stop, bool) or stop <= 0:
                return f'Part {n}: stop (seconds) must be a positive number'
            if n == 2:
                card = p.get('cue_card')
                if not isinstance(card, dict) or not str(card.get('intro') or '').strip() \
                        or not isinstance(card.get('points'), list) or not card['points']:
                    return 'Part 2: the cue card needs an intro and points'
            else:
                error = _questions_error(n, p)
                if error:
                    return error
    return meta_error(data)


def _int_or_none(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


@speaking_admin_bp.route('/')
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def list_tests():
    """GET /admin/speaking/ — JSON list of all speaking tests."""
    tests = SpeakingTest.query.order_by(SpeakingTest.book.desc(), SpeakingTest.test_number).all()
    return jsonify({'success': True, 'tests': [t.summary() for t in tests]})


@speaking_admin_bp.route('/list')
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def list_tests_page():
    """GET /admin/speaking/list — placeholder until the Speaking admin pages are built (TODO.md)."""
    return render_template('admin/coming_soon.html', heading='Speaking Tests', module='speaking',
                           icon='ti-microphone', active_page='speaking_tests')


@speaking_admin_bp.route('/save', methods=['POST'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def save_test():
    """POST /admin/speaking/save — create a speaking test."""
    data = request.get_json(silent=True) or {}
    error = _validate(data)
    if error:
        return jsonify({'success': False, 'error': error}), 400
    slug = data['slug'].strip()
    if SpeakingTest.query.filter_by(slug=slug).first():
        return jsonify({'success': False, 'error': f'Slug "{slug}" already exists'}), 409
    test = SpeakingTest(
        title        = data['title'].strip(),
        slug         = slug,
        source_book  = data.get('source_book', ''),
        provider     = data.get('provider') or None,   # else from source_book
        book         = _int_or_none(data.get('book')),
        test_number  = _int_or_none(data.get('test_number')),
        test_json    = data['test_json'],
        is_published = bool(data.get('is_published', False)),
    )
    db.session.add(test)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Test saved', 'test_id': test.id, 'slug': test.slug}), 201


@speaking_admin_bp.route('/<test_id>', methods=['PUT'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def update_test(test_id):
    """PUT /admin/speaking/<id> — update a speaking test (fields sent are replaced)."""
    test = db.session.get(SpeakingTest, test_id)
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404
    data = request.get_json(silent=True) or {}
    error = _validate(data, partial=True)
    if error:
        return jsonify({'success': False, 'error': error}), 400
    if 'slug' in data and data['slug'].strip() != test.slug:
        if SpeakingTest.query.filter_by(slug=data['slug'].strip()).first():
            return jsonify({'success': False, 'error': f'Slug "{data["slug"]}" already exists'}), 409
        test.slug = data['slug'].strip()
    for field in ('title', 'source_book'):
        if field in data:
            setattr(test, field, str(data[field]).strip())
    if data.get('provider'):
        test.provider = data['provider']
    for field in ('book', 'test_number'):
        if field in data:
            setattr(test, field, _int_or_none(data[field]))
    if 'test_json' in data:
        test.test_json = data['test_json']
    if 'is_published' in data:
        test.is_published = bool(data['is_published'])
    db.session.commit()
    return jsonify({'success': True, 'message': 'Test updated', 'test_id': test.id})


@speaking_admin_bp.route('/<test_id>/publish', methods=['POST'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def toggle_publish(test_id):
    """POST /admin/speaking/<id>/publish — toggle is_published."""
    test = db.session.get(SpeakingTest, test_id)
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404
    test.is_published = not test.is_published
    db.session.commit()
    return jsonify({'success': True, 'is_published': test.is_published})


@speaking_admin_bp.route('/<test_id>', methods=['DELETE'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def delete_test(test_id):
    """DELETE /admin/speaking/<id>."""
    test = db.session.get(SpeakingTest, test_id)
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404
    db.session.delete(test)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Test deleted'})
