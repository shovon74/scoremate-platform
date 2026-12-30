"""Admin API for the Writing test bank (/admin/writing/*), same shape as the
Listening admin API so scripts/upload_tests.py --module writing
can create, update and publish tests and upload their chart images."""
import os
from flask import Blueprint, request, jsonify, render_template, current_app
from flask_login import login_required
from werkzeug.utils import secure_filename
from models import db
from models.user import User
from models.writing import WritingTest
from utils.decorators import role_required
from utils.providers import meta_error

writing_admin_bp = Blueprint('writing_admin', __name__)

ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
IMAGE_DIR = ('images', 'writing')  # under static/; gitignored, each machine uploads its own


def _validate(data, partial=False):
    """Return an error message, or None. partial=True for updates (fields optional)."""
    if not partial or 'title' in data:
        if not str(data.get('title') or '').strip():
            return 'title is required'
    if not partial and not str(data.get('slug') or '').strip():
        return 'slug is required'
    if not partial or 'test_json' in data:
        tj = data.get('test_json')
        tasks = tj.get('tasks') if isinstance(tj, dict) else None
        if not isinstance(tasks, list) or sorted(t.get('task') for t in tasks if isinstance(t, dict)) != [1, 2]:
            return 'test_json.tasks must hold Task 1 and Task 2'
        for t in tasks:
            prompt = t.get('prompt')
            if not isinstance(prompt, list) or not any(str(x).strip() for x in prompt):
                return f"Task {t.get('task')}: prompt lines are required"
    if data.get('category', 'academic') not in ('academic', 'general'):
        return 'category must be academic or general'
    return meta_error(data)


def _int_or_none(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


@writing_admin_bp.route('/')
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def list_tests():
    """GET /admin/writing/ — JSON list of all writing tests."""
    tests = WritingTest.query.order_by(WritingTest.book.desc(), WritingTest.test_number).all()
    return jsonify({'success': True, 'tests': [t.summary() for t in tests]})


@writing_admin_bp.route('/list')
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def list_tests_page():
    """GET /admin/writing/list — placeholder until the Writing admin pages are built (TODO.md)."""
    return render_template('admin/coming_soon.html', heading='Writing Tests', module='writing',
                           icon='ti-pencil', active_page='writing_tests')


@writing_admin_bp.route('/save', methods=['POST'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def save_test():
    """POST /admin/writing/save — create a writing test."""
    data = request.get_json(silent=True) or {}
    error = _validate(data)
    if error:
        return jsonify({'success': False, 'error': error}), 400
    slug = data['slug'].strip()
    if WritingTest.query.filter_by(slug=slug).first():
        return jsonify({'success': False, 'error': f'Slug "{slug}" already exists'}), 409
    test = WritingTest(
        title        = data['title'].strip(),
        slug         = slug,
        category     = data.get('category', 'academic'),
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


@writing_admin_bp.route('/<test_id>', methods=['PUT'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def update_test(test_id):
    """PUT /admin/writing/<id> — update a writing test (fields sent are replaced)."""
    test = db.session.get(WritingTest, test_id)
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404
    data = request.get_json(silent=True) or {}
    error = _validate(data, partial=True)
    if error:
        return jsonify({'success': False, 'error': error}), 400
    if 'slug' in data and data['slug'].strip() != test.slug:
        if WritingTest.query.filter_by(slug=data['slug'].strip()).first():
            return jsonify({'success': False, 'error': f'Slug "{data["slug"]}" already exists'}), 409
        test.slug = data['slug'].strip()
    for field in ('title', 'category', 'source_book'):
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


@writing_admin_bp.route('/<test_id>/publish', methods=['POST'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def toggle_publish(test_id):
    """POST /admin/writing/<id>/publish — toggle is_published."""
    test = db.session.get(WritingTest, test_id)
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404
    test.is_published = not test.is_published
    db.session.commit()
    return jsonify({'success': True, 'is_published': test.is_published})


@writing_admin_bp.route('/<test_id>', methods=['DELETE'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def delete_test(test_id):
    """DELETE /admin/writing/<id>."""
    test = db.session.get(WritingTest, test_id)
    if not test:
        return jsonify({'success': False, 'error': 'Test not found'}), 404
    db.session.delete(test)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Test deleted'})


@writing_admin_bp.route('/upload-image', methods=['POST'])
@login_required
@role_required(User.ROLE_SUPER_ADMIN)
def upload_image():
    """POST /admin/writing/upload-image — a Task 1 chart image.
    Returns {"success": true, "url": "/static/images/writing/<filename>"}."""
    file = request.files.get('image')
    if not file or not file.filename:
        return jsonify({'success': False, 'error': 'No image file provided'}), 400
    ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return jsonify({'success': False, 'error': f'Invalid file type. Allowed: {", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))}'}), 400
    filename = secure_filename(file.filename)
    upload_dir = os.path.join(current_app.static_folder, *IMAGE_DIR)
    os.makedirs(upload_dir, exist_ok=True)
    file.save(os.path.join(upload_dir, filename))
    return jsonify({'success': True, 'url': f'/static/{"/".join(IMAGE_DIR)}/{filename}'})
