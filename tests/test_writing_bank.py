"""Writing test bank: model, admin API (/admin/writing) and student API (/api/writing/tests)."""
import copy
import io
import json
from pathlib import Path

import pytest

from tests.test_results import app, student  # noqa: F401  (shared fixtures)

SCRAPED = Path('scripts/jumpinto_scraper/output/scraped_writing')


def _login(client, user_id):
    with client.session_transaction() as sess:
        sess['_user_id'] = str(user_id)


@pytest.fixture
def admin(app):  # noqa: F811
    from models import db
    from models.user import User
    with app.app_context():
        user = User(full_name='Test Admin', email='admin@example.test', role=User.ROLE_SUPER_ADMIN)
        user.set_password('not-a-real-password')
        db.session.add(user)
        db.session.commit()
        return user.id


def _payload(book=21, test=1, published=True):
    """The upload payload upload_tests.py builds from a scraped file."""
    d = json.loads((SCRAPED / f'cambridge-ielts-{book}-academic-writing-test-{test}.json').read_text(encoding='utf-8'))
    tasks = copy.deepcopy(d['tasks'])
    for t in tasks:
        if t['image_url']:
            t['image_url'] = '/static/images/writing/' + t['image_url'].split('/')[-1]
    return {'title': d['title'], 'slug': d['slug'], 'category': d['track'], 'source_book': d['series'],
            'book': d['book'], 'test_number': d['test_number'], 'test_json': {'tasks': tasks},
            'is_published': published}


def test_scraped_files_match_the_model_shape():
    files = sorted(SCRAPED.glob('*.json'))
    assert len(files) == 24  # Cambridge 16-21, tests 1-4
    for f in files:
        d = json.loads(f.read_text(encoding='utf-8'))
        assert [t['task'] for t in d['tasks']] == [1, 2]
        assert all('sample' not in t for t in d['tasks'])  # Jumpinto's model answer is never kept
        assert d['tasks'][0]['image_url'].startswith('LOCAL:') and d['tasks'][1]['image_url'] is None


def test_admin_api_needs_super_admin(app, student):  # noqa: F811
    client = app.test_client()
    assert client.post('/admin/writing/save', json=_payload()).status_code in (302, 401)
    _login(client, student)
    assert client.post('/admin/writing/save', json=_payload()).status_code == 403
    assert client.get('/admin/writing/').status_code == 403


def test_admin_create_update_publish_delete(app, admin):  # noqa: F811
    client = app.test_client()
    _login(client, admin)

    resp = client.post('/admin/writing/save', json=_payload(published=False))
    assert resp.status_code == 201
    test_id = resp.get_json()['test_id']
    assert client.post('/admin/writing/save', json=_payload()).status_code == 409  # same slug

    bad = _payload(test=2)
    bad['test_json']['tasks'] = bad['test_json']['tasks'][:1]
    assert client.post('/admin/writing/save', json=bad).status_code == 400
    bad = _payload(test=2)
    bad['test_json']['tasks'][1]['prompt'] = ['  ']
    assert client.post('/admin/writing/save', json=bad).status_code == 400

    # unpublished: not visible to students
    assert app.test_client().get('/api/writing/tests').get_json()['tests'] == []
    assert app.test_client().get('/api/writing/tests/cambridge-ielts-21-academic-writing-test-1').status_code == 404

    assert client.post(f'/admin/writing/{test_id}/publish').get_json()['is_published'] is True
    resp = client.put(f'/admin/writing/{test_id}', json={'title': 'Renamed', 'is_published': True})
    assert resp.get_json()['success']
    listed = client.get('/admin/writing/').get_json()['tests']
    assert [(t['slug'], t['title'], t['is_published']) for t in listed] == \
        [('cambridge-ielts-21-academic-writing-test-1', 'Renamed', True)]

    assert client.delete(f'/admin/writing/{test_id}').get_json()['success']
    assert client.get('/admin/writing/').get_json()['tests'] == []


def test_student_api_lists_published_tests_for_guests(app, admin):  # noqa: F811
    client = app.test_client()
    _login(client, admin)
    for book, test in ((20, 1), (21, 2), (21, 1)):
        assert client.post('/admin/writing/save', json=_payload(book, test)).status_code == 201
    client.post('/admin/writing/save', json={**_payload(19, 1), 'is_published': False})

    guest = app.test_client()
    data = guest.get('/api/writing/tests').get_json()
    assert [t['slug'].replace('cambridge-ielts-', '') for t in data['tests']] == [
        '21-academic-writing-test-1', '21-academic-writing-test-2', '20-academic-writing-test-1']
    first = data['tests'][0]
    assert first['task1']['chart_type'] == 'line_graph' and first['task2']['essay_type'] == 'opinion'
    assert guest.get('/api/writing/tests?category=general').get_json()['tests'] == []

    test = guest.get('/api/writing/tests/cambridge-ielts-21-academic-writing-test-1').get_json()['test']
    t1, t2 = test['data']['tasks']
    assert t1['image_url'] == '/static/images/writing/a21t1w1.jpg' and t1['min_words'] == 150
    assert t2['prompt'][-1] == 'To what extent do you agree or disagree with this statement?'


def test_upload_image(app, admin, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app, 'static_folder', str(tmp_path))
    client = app.test_client()
    _login(client, admin)
    resp = client.post('/admin/writing/upload-image', data={'image': (io.BytesIO(b'\xff\xd8 fake'), 'a21t1w1.jpg')},
                       content_type='multipart/form-data')
    assert resp.get_json() == {'success': True, 'url': '/static/images/writing/a21t1w1.jpg'}
    assert (tmp_path / 'images' / 'writing' / 'a21t1w1.jpg').exists()
    resp = client.post('/admin/writing/upload-image', data={'image': (io.BytesIO(b'x'), 'notes.txt')},
                       content_type='multipart/form-data')
    assert resp.status_code == 400


def test_bank_task_pages(app, admin):  # noqa: F811
    """/test/writing/<slug>/task<n>: the fixed question and chart, open to guests."""
    client = app.test_client()
    _login(client, admin)
    pub = _payload(21, 1)
    hidden = _payload(21, 2, published=False)
    for p in (pub, hidden):
        assert client.post('/admin/writing/save', json=p).status_code == 201

    guest = app.test_client()
    slug = pub['slug']
    t1, t2 = pub['test_json']['tasks']

    page = guest.get(f'/test/writing/{slug}/task1')
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'Cambridge 21 · Academic Test 1' in html
    assert t1['prompt'][0] in html
    assert f'src="{t1["image_url"]}"' in html
    assert 'id="wtQuestion"' not in html and 'id="wtDrop"' not in html  # nothing to paste or upload
    assert f'href="/test/writing/{slug}/task2"' in html
    assert f'"key": "{slug}:task1"' in html  # its own draft key

    html = guest.get(f'/test/writing/{slug}/task2').get_data(as_text=True)
    assert t2['prompt'][0] in html and 'wtBankChart' not in html
    assert '#academic-hub' in html

    assert guest.get(f'/test/writing/{slug}/task3').status_code == 404
    assert guest.get(f'/test/writing/{hidden["slug"]}/task1').status_code == 404  # unpublished
    assert guest.get('/test/writing/no-such-test/task1').status_code == 404
    # The paste-your-own pages still work
    assert guest.get('/test/writing/task1/academic').status_code == 200
    assert 'id="wtQuestion"' in guest.get('/test/writing/task2').get_data(as_text=True)
