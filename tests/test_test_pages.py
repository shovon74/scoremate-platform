"""Full-screen test pages (templates/test_shell.html)."""
import json
import re

from tests.test_results import app, student  # noqa: F401  (shared fixtures)

from blueprints.pages.tests import short_test_name

TEST_JSON = {'parts': [
    {'part_number': 1, 'passage': {'title': 'Bikes', 'sections': [{'paragraphs': ['Text']}]},
     'question_groups': [{'type': 'tfng', 'questions': [
         {'number': 1, 'text': 'A', 'answer': 'TRUE', 'explanation': 'secret-1'},
         {'number': 2, 'text': 'B', 'answer': 'FALSE'}]}]},
    {'part_number': 2, 'passage': {'title': 'Trains', 'sections': [{'paragraphs': ['Text']}]},
     'question_groups': [{'type': 'short_answer', 'questions': [
         {'number': 3, 'text': 'C', 'answer': 'steam', 'acceptable_answers': ['steam engine']}]}]},
]}


def _seed(app, published=True):
    from models import db
    from models.reading import ReadingTest
    with app.app_context():
        db.session.add(ReadingTest(
            title='Cambridge IELTS 18 Academic Reading Test 2', slug='c18-t2',
            category='academic', source_book='Cambridge IELTS 18',
            test_json=TEST_JSON, is_published=published, time_limit=60))
        db.session.commit()


def _login(client, user_id):
    with client.session_transaction() as sess:
        sess['_user_id'] = str(user_id)


def test_short_test_name():
    assert short_test_name('Cambridge IELTS 18 Academic Reading Test 2', 'Cambridge IELTS 18', 'academic') \
        == 'Cambridge 18 · Academic Test 2'
    assert short_test_name('Cambridge IELTS 20 General Training Reading Test 1', 'Cambridge IELTS 20', 'general') \
        == 'Cambridge 20 · General Training Test 1'
    assert short_test_name('My own test', None, 'academic') == 'My own test'


def test_reading_page_needs_login(app, student):  # noqa: F811
    _seed(app)
    resp = app.test_client().get('/test/reading/c18-t2')
    assert resp.status_code == 302
    assert '/auth/login' in resp.headers['Location']


def test_reading_page_renders_shell_without_answers(app, student):  # noqa: F811
    _seed(app)
    client = app.test_client()
    _login(client, student)
    resp = client.get('/test/reading/c18-t2')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # Shell frame: no site header, tabs per passage, timer, primary button
    assert 'id="testShell"' in html and 'sm-header' not in html
    assert html.count('class="ts-tab"') == 2 and 'Passage 2' in html
    assert 'id="tsTimer">60:00<' in html
    assert 'Submit test' in html and 'Skim mode' in html
    assert 'Cambridge 18 · Academic Test 2' in html

    data = json.loads(re.search(r'id="readingTestData">(.*?)</script>', html, re.S).group(1))
    assert data['slug'] == 'c18-t2'
    blob = json.dumps(data)
    for secret in ('"answer"', 'acceptable_answers', 'explanation', 'secret-1', 'steam'):
        assert secret not in blob, secret

    parts = json.loads(re.search(r'id="readingParts">(.*?)</script>', html, re.S).group(1))
    assert parts == [{'key': 1, 'label': 'Passage 1', 'questions': [1, 2]},
                     {'key': 2, 'label': 'Passage 2', 'questions': [3]}]


def test_unknown_or_unpublished_test_is_404(app, student):  # noqa: F811
    _seed(app, published=False)
    client = app.test_client()
    _login(client, student)
    assert client.get('/test/reading/c18-t2').status_code == 404
    assert client.get('/test/reading/nope').status_code == 404
