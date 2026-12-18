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
    assert short_test_name('Cambridge IELTS 21 Listening Test 3', 'Cambridge IELTS 21', None) \
        == 'Cambridge 21 · Test 3'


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


LISTENING_JSON = {'parts': [
    {'part_number': 1, 'audio_url': '/static/audio/p1.mp3', 'audio_duration': 300,
     'source_audio_url': 'https://example.test/source.mp3',
     'transcript': 'WOMAN: Bring a {{towel}}[[1]].',
     'transcript_segments': [{'speaker': 'WOMAN', 'text': 'Bring a towel.', 'start': 1.0,
                              'end': 2.0, 'q_refs': [1]}],
     'question_groups': [{'type': 'note_completion', 'context_html': '<p>Bring a [[1]]</p>',
                          'questions': [{'number': 1, 'answer': 'towel', 'answer_location': 'towel',
                                         'acceptable_answers': ['towels'], 'explanation': 'secret-2'}]}]},
    {'part_number': 2, 'audio_url': '/static/audio/p2.mp3', 'audio_duration': 300,
     'question_groups': [{'type': 'mcq_multiple', 'limit': 2, 'questions': [
         {'number': 2, 'numbers': [2, 3], 'text': 'Which TWO?', 'answer': ['B', 'D'],
          'options': [{'letter': x, 'text': x.lower()} for x in 'ABCDE']}]}]},
]}


def _seed_listening(app, published=True):
    from models import db
    from models.listening import ListeningTest
    with app.app_context():
        db.session.add(ListeningTest(
            title='Cambridge IELTS 21 Academic Listening Test 1', slug='c21-l1',
            category='academic', source_book='Cambridge IELTS 21',
            test_json=LISTENING_JSON, is_published=published, time_limit=30, has_transcript=True))
        db.session.commit()


def test_listening_page_needs_login(app, student):  # noqa: F811
    _seed_listening(app)
    resp = app.test_client().get('/test/listening/c21-l1')
    assert resp.status_code == 302
    assert '/auth/login' in resp.headers['Location']


def test_listening_page_renders_shell_without_answers(app, student):  # noqa: F811
    _seed_listening(app)
    client = app.test_client()
    _login(client, student)
    resp = client.get('/test/listening/c21-l1')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'id="testShell"' in html and 'is-listening' in html
    assert html.count('class="ts-tab"') == 2 and 'Part 2' in html
    assert 'id="tsTimer">30:00<' in html
    assert 'id="ltStart"' in html and 'listening_test.js' in html
    assert 'Cambridge 21 · Test 1' in html  # Listening: one test for both tracks
    assert 'Academic' not in re.search(r'<title>(.*?)</title>', html).group(1)

    data = json.loads(re.search(r'id="listeningTestData">(.*?)</script>', html, re.S).group(1))
    assert data['slug'] == 'c21-l1' and data['has_transcript'] is True
    blob = json.dumps(data)
    for secret in ('"answer"', 'acceptable_answers', 'explanation', 'secret-2', 'answer_location',
                   'q_refs', '{{towel}}', 'source_audio_url'):
        assert secret not in blob, secret
    # The Audioscript text and timing stay for Practice mode
    assert 'Bring a towel.' in blob

    # Choose TWO covers two navigator numbers
    parts = json.loads(re.search(r'id="listeningParts">(.*?)</script>', html, re.S).group(1))
    assert parts == [{'key': 1, 'label': 'Part 1', 'questions': [1]},
                     {'key': 2, 'label': 'Part 2', 'questions': [2, 3]}]


def test_unknown_or_unpublished_listening_test_is_404(app, student):  # noqa: F811
    _seed_listening(app, published=False)
    client = app.test_client()
    _login(client, student)
    assert client.get('/test/listening/c21-l1').status_code == 404
    assert client.get('/test/listening/nope').status_code == 404


def _writing_config(html):
    return json.loads(re.search(r'id="writingTask">(.*?)</script>', html, re.S).group(1))


def test_writing_task1_pages_render_for_guests(app):  # noqa: F811
    client = app.test_client()
    resp = client.get('/test/writing/task1/academic')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'id="testShell"' in html and 'is-writing' in html and 'sm-header' not in html
    assert 'id="tsTimer">20:00<' in html and 'Get my band score' in html
    assert 'id="wtDrop"' in html  # chart upload for the Academic report
    assert 'aria-current="page">Task 1' in html and '/test/writing/task2' in html
    conf = _writing_config(html)
    assert conf['key'] == 'task1-academic' and conf['min_words'] == 150 and conf['chart'] is True

    html = client.get('/test/writing/task1/general').get_data(as_text=True)
    assert 'id="wtDrop"' not in html and 'Your letter' in html and 'Situation' in html
    assert _writing_config(html)['track'] == 'general'
    assert 'data-exit-url="/writing/general"' in html

    assert client.get('/test/writing/task1/other').status_code == 404
    resp = client.get('/test/writing/task1')
    assert resp.status_code == 302 and resp.headers['Location'].endswith('/test/writing/task1/academic')


def test_writing_task2_page(app):  # noqa: F811
    html = app.test_client().get('/test/writing/task2').get_data(as_text=True)
    assert 'id="tsTimer">40:00<' in html and 'Your essay' in html and '250 words or more' in html
    assert 'aria-current="page">Task 2' in html
    conf = _writing_config(html)
    assert conf['task'] == 2 and conf['track'] is None and conf['min_words'] == 250


def _speaking_config(html):
    m = re.search(r'<script type="application/json" id="speakingPart">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


def test_speaking_part_pages_render_for_guests(app):  # noqa: F811
    client = app.test_client()
    for part, clock, label in ((1, '01:00', 'Question'), (2, '02:00', 'Cue card'), (3, '01:30', 'Question')):
        resp = client.get(f'/test/speaking/part{part}')
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'id="testShell"' in html and 'is-speaking' in html and 'sm-header' not in html
        assert f'id="tsTimer">{clock}<' in html and 'Get my band score' in html
        assert f'aria-current="page">Part {part}' in html
        assert 'id="spMic"' in html and 'id="spAudio"' in html and f'>{label}</label>' in html
        conf = _speaking_config(html)
        assert conf['part'] == part and conf['parts'] == [1, 2, 3]
        assert 'data-exit-url="/speaking"' in html
    assert client.get('/test/speaking/part4').status_code == 404


def test_index_links_to_speaking_pages(app):  # noqa: F811
    html = app.test_client().get('/').get_data(as_text=True)
    assert 'id="speakingSection"' not in html and 'speaking.css' not in html
    for part in (1, 2, 3):
        assert f'href="/test/speaking/part{part}"' in html
