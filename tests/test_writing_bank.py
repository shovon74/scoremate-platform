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
    academic = [f for f in files if '-academic-' in f.name]
    assert len(academic) == 24  # Jumpinto, Cambridge 16-21, tests 1-4
    assert len(files) - len(academic) <= 20  # General from Engnovate, Cambridge 16-20, tests 1-4
    for f in files:
        d = json.loads(f.read_text(encoding='utf-8'))
        assert [t['task'] for t in d['tasks']] == [1, 2]
        assert all('sample' not in t for t in d['tasks'])  # a site's model answer is never kept
        if d['track'] == 'academic':
            assert d['tasks'][0]['image_url'].startswith('LOCAL:')
        else:  # a letter: no chart
            assert d['tasks'][0]['image_url'] is None and d['tasks'][0]['letter_type']
        assert d['tasks'][1]['image_url'] is None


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
    assert 'data-exit-url="/writing"' in html

    assert guest.get(f'/test/writing/{slug}/task3').status_code == 404
    assert guest.get(f'/test/writing/{hidden["slug"]}/task1').status_code == 404  # unpublished
    assert guest.get('/test/writing/no-such-test/task1').status_code == 404
    # The paste-your-own pages still work
    assert guest.get('/test/writing/task1/academic').status_code == 200
    assert 'id="wtQuestion"' in guest.get('/test/writing/task2').get_data(as_text=True)


def test_bank_results_name_the_test(app, admin, student, monkeypatch):  # noqa: F811
    """A scored bank task saves its test slug; the list and the dashboard show it."""
    from models import db
    from models.user import EvaluationResult
    from services.gemini_service import gemini_service
    monkeypatch.setattr(gemini_service, 'check_ielts_writing_task1', lambda q, a, t, img: '**Overall Band Score: 6.5**')
    monkeypatch.setattr(gemini_service, 'check_ielts_writing_task2', lambda q, a: '**Overall Band Score: 7**')
    monkeypatch.setattr(gemini_service, 'check_spelling_grammar', lambda a: [])

    client = app.test_client()
    _login(client, admin)
    pub, hidden = _payload(21, 1), _payload(21, 2, published=False)
    for p in (pub, hidden):
        assert client.post('/admin/writing/save', json=p).status_code == 201
    slug = pub['slug']

    _login(client, student)
    essay = 'word ' * 120
    r = client.post('/api/writing/task1/check', data={'question': 'q', 'answer': essay, 'task_type': 'academic',
                                                      'test_slug': slug})
    assert r.get_json()['success']
    # Before Task 2: one task scored
    mine = next(t for t in client.get('/api/writing/tests').get_json()['tests'] if t['slug'] == slug)['mine']
    assert mine['task1']['band_score'] == 6.5 and 'task2' not in mine

    client.post('/api/writing/task2/check', json={'question': 'q', 'answer': essay, 'test_slug': slug})
    client.post('/api/writing/task2/check', json={'question': 'q', 'answer': essay})  # your own question
    client.post('/api/writing/task2/check', json={'question': 'q', 'answer': essay, 'test_slug': hidden['slug']})
    client.post('/api/writing/task2/check', json={'question': 'q', 'answer': essay, 'test_slug': 'made-up'})
    with app.app_context():
        rows = [(r.module, r.band_score, r.test_slug) for r in EvaluationResult.query.order_by(EvaluationResult.id)]
    assert rows == [('task1_academic', 6.5, slug), ('task2', 7.0, slug),
                    ('task2', 7.0, None), ('task2', 7.0, None), ('task2', 7.0, None)]

    tests = client.get('/api/writing/tests').get_json()['tests']
    mine = next(t for t in tests if t['slug'] == slug)['mine']
    assert mine['task1']['band_score'] == 6.5 and mine['task2']['band_score'] == 7.0
    assert all(t['mine'] is None for t in tests if t['slug'] != slug)
    assert all(t['mine'] is None for t in app.test_client().get('/api/writing/tests').get_json()['tests'])  # guest

    html = client.get('/dashboard').get_data(as_text=True)
    assert 'Cambridge 21 \\u00b7 Academic Test 1 \\u00b7 Task 1' in html  # STATS, written by tojson
    assert f'/test/writing/{slug}/task2' in html

    # The old column is added to an existing table on startup
    with app.app_context():
        from utils.db_migrate import ensure_columns
        db.session.execute(db.text('ALTER TABLE evaluation_results DROP COLUMN test_slug'))
        db.session.commit()
        assert ensure_columns(db) == ['evaluation_results.test_slug']


def _general_payload():
    """A General Training test: Task 1 is a letter (no chart, a letter type)."""
    p = _payload(21, 3)
    p.update(title='Cambridge IELTS 21 General Writing Test 3', slug='cambridge-ielts-21-general-writing-test-3',
             category='general')
    t1 = p['test_json']['tasks'][0]
    t1.update(image_url=None, chart_type=None, letter_type='formal',
              prompt=['You recently stayed at a hotel and left a bag there.',
                      'Write a letter to the hotel manager. In your letter, describe the bag.',
                      'Begin your letter as follows: Dear Sir or Madam,'])
    return p


def test_general_bank_lists_letters_on_its_own_page(app, admin):  # noqa: F811
    from utils.question_types import question_types
    client = app.test_client()
    _login(client, admin)
    gen, acad = _general_payload(), _payload(21, 1)
    for p in (gen, acad):
        assert client.post('/admin/writing/save', json=p).status_code == 201

    guest = app.test_client()
    general = guest.get('/writing/general').get_data(as_text=True)
    academic = guest.get('/writing').get_data(as_text=True)
    assert f'/test/writing/{gen["slug"]}/task1' in general and f'/test/writing/{acad["slug"]}/task1' not in general
    assert f'/test/writing/{acad["slug"]}/task1' in academic and f'/test/writing/{gen["slug"]}/task1' not in academic
    assert 'Formal letter' in general
    assert 'id="writingBank" data-track="general"' in general

    # The letter page: no chart, the General Training name, Exit back to /writing/general
    html = guest.get(f'/test/writing/{gen["slug"]}/task1').get_data(as_text=True)
    assert 'Begin your letter as follows' in html and 'wtBankChart' not in html
    assert 'General Training Test 3' in html
    assert 'data-exit-url="/writing/general"' in html

    t = question_types('writing', gen['test_json'])
    assert 'formal' in t


def test_general_letter_and_email_wording(app, admin):  # noqa: F811
    client = app.test_client()
    _login(client, admin)
    letter = _general_payload()
    email = _general_payload()
    email.update(slug='cambridge-ielts-21-general-writing-test-4', title='Cambridge IELTS 21 General Writing Test 4')
    email['test_json']['tasks'][0].update(
        letter_type='informal',
        prompt=['Your friend wants advice about a new sport.', 'Write an email to your friend. In your email:',
                '• suggest a sport', 'Begin your email as follows:', 'Dear …,'])
    for p in (letter, email):
        assert client.post('/admin/writing/save', json=p).status_code == 201

    guest = app.test_client()
    html = guest.get(f'/test/writing/{letter["slug"]}/task1').get_data(as_text=True)
    assert 'You do NOT need to write any addresses.' in html and 'Your letter' in html
    html = guest.get(f'/test/writing/{email["slug"]}/task1').get_data(as_text=True)
    assert 'Your email' in html and 'Write your email here' in html and 'Your letter' not in html
    assert 'You do NOT need to write any addresses.' not in html
    # Academic Task 1 and Task 2 pages never show the addresses line
    assert 'any addresses' not in guest.get(f'/test/writing/{letter["slug"]}/task2').get_data(as_text=True)
    assert 'any addresses' not in guest.get('/test/writing/task1/academic').get_data(as_text=True)
    assert 'any addresses' in guest.get('/test/writing/task1/general').get_data(as_text=True)
