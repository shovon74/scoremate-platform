"""Speaking test bank: scraped files, model and admin API (/admin/speaking)."""
import copy
import json
import re
from pathlib import Path

import pytest

from tests.test_results import app, student  # noqa: F401  (shared fixtures)

SCRAPED = Path('scripts/jumpinto_scraper/output/scraped_speaking')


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
    d = json.loads((SCRAPED / f'cambridge-ielts-{book}-speaking-test-{test}.json').read_text(encoding='utf-8'))
    return {'title': d['title'], 'slug': d['slug'], 'source_book': d['series'],
            'book': d['book'], 'test_number': d['test_number'],
            'test_json': {'parts': copy.deepcopy(d['parts'])}, 'is_published': published}


def test_scraped_files_match_the_model_shape():
    files = sorted(SCRAPED.glob('*.json'))
    assert len(files) >= 4  # Cambridge 21, tests 1-4 (more as books are captured)
    for f in files:
        d = json.loads(f.read_text(encoding='utf-8'))
        assert re.fullmatch(r'cambridge-ielts-\d+-speaking-test-\d', d['slug']) and d['slug'] == f.stem
        assert [p['part'] for p in d['parts']] == [1, 2, 3]
        assert [p['stop'] for p in d['parts']] == [45, 135, 90]
        assert [p['prep'] for p in d['parts']] == [0, 60, 0]
        assert d['parts'][1]['cue_card']['points'] and 'topics' not in d['parts'][1]
        assert all(t['questions'] for p in (d['parts'][0], d['parts'][2]) for t in p['topics'])
        # Jumpinto's examiner audio and model answers are never kept
        assert not re.search(r'audio|mp3|sample|https?://(?!www\.jumpinto\.com/ielts/practice)', f.read_text(encoding='utf-8'))


def test_admin_api_needs_super_admin(app, student):  # noqa: F811
    client = app.test_client()
    assert client.post('/admin/speaking/save', json=_payload()).status_code in (302, 401)
    _login(client, student)
    assert client.post('/admin/speaking/save', json=_payload()).status_code == 403
    assert client.get('/admin/speaking/').status_code == 403


def test_admin_create_update_publish_delete(app, admin):  # noqa: F811
    client = app.test_client()
    _login(client, admin)

    resp = client.post('/admin/speaking/save', json=_payload(published=False))
    assert resp.status_code == 201
    test_id = resp.get_json()['test_id']
    assert client.post('/admin/speaking/save', json=_payload()).status_code == 409  # same slug

    bad = _payload(test=2)
    bad['test_json']['parts'] = bad['test_json']['parts'][:2]
    assert client.post('/admin/speaking/save', json=bad).status_code == 400
    bad = _payload(test=2)
    bad['test_json']['parts'][0]['topics'][0]['questions'] = []
    assert client.post('/admin/speaking/save', json=bad).status_code == 400
    bad = _payload(test=2)
    bad['test_json']['parts'][1]['cue_card']['points'] = []
    assert client.post('/admin/speaking/save', json=bad).status_code == 400
    bad = _payload(test=2)
    bad['test_json']['parts'][2]['stop'] = 0
    assert client.post('/admin/speaking/save', json=bad).status_code == 400

    assert client.post(f'/admin/speaking/{test_id}/publish').get_json()['is_published'] is True
    resp = client.put(f'/admin/speaking/{test_id}', json={'title': 'Renamed', 'is_published': True})
    assert resp.get_json()['success']
    listed = client.get('/admin/speaking/').get_json()['tests']
    assert [(t['slug'], t['title'], t['is_published'], t['part1']) for t in listed] == \
        [('cambridge-ielts-21-speaking-test-1', 'Renamed', True, 'Hairstyles')]

    assert client.delete(f'/admin/speaking/{test_id}').get_json()['success']
    assert client.get('/admin/speaking/').get_json()['tests'] == []


def test_model_part_and_summary(app, admin):  # noqa: F811
    from models import db
    from models.speaking import SpeakingTest
    p = _payload()
    with app.app_context():
        db.session.add(SpeakingTest(**p))
        db.session.commit()
        t = SpeakingTest.query.one()
        assert t.part(2)['cue_card']['intro'].startswith('Describe')
        assert t.part(4) is None
        s = t.summary()
        assert (s['book'], s['test_number'], s['part1']) == (21, 1, 'Hairstyles')
        assert s['part2'] == 'A time when you used information for tourists'


# ── Student side: list, test page, scoring ────────────────────────────────

def _seed(app, published=True, tests=(1,)):
    from models import db
    from models.speaking import SpeakingTest
    with app.app_context():
        for t in tests:
            db.session.add(SpeakingTest(**_payload(test=t, published=published)))
        db.session.commit()


def test_student_api_lists_published_tests_for_guests(app):  # noqa: F811
    _seed(app, published=False)
    assert app.test_client().get('/api/speaking/tests').get_json()['tests'] == []
    _seed(app, tests=(2, 3))  # test 1 is saved but unpublished
    tests = app.test_client().get('/api/speaking/tests').get_json()['tests']
    assert [(t['test_number'], t['mine'], t['part1']) for t in tests] == [(2, None, 'Cities'), (3, None, 'Spending and saving money')]
    assert 'test_json' not in tests[0]  # a list holds no questions


def test_speaking_page_lists_tests_as_links(app):  # noqa: F811
    _seed(app, tests=(1, 2))
    html = app.test_client().get('/speaking').get_data(as_text=True)
    assert re.findall(r'<a class="tl-card is-todo" href="([^"]+)"', html) == [
        '/test/speaking/cambridge-ielts-21-speaking-test-1/part1',
        '/test/speaking/cambridge-ielts-21-speaking-test-2/part1']
    assert '3 parts · Hairstyles' in html and 'Cambridge IELTS 21' in html
    assert 'js/test_lists.js' in html and 'No speaking tests yet.' in html  # the empty message is there, hidden
    assert 'id="shEmpty" class="tl-state sm-card sm-card--dashed" style="display:none"' in html


def _bank_config(html):
    m = re.search(r'<script type="application/json" id="speakingPart">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


def test_bank_part_pages(app):  # noqa: F811
    _seed(app)
    client = app.test_client()  # guests may practise, like the other Speaking pages
    base = '/test/speaking/cambridge-ielts-21-speaking-test-1'

    html = client.get(f'{base}/part1').get_data(as_text=True)
    cfg = _bank_config(html)
    assert (cfg['part'], cfg['limit'], cfg['aim_min']) == (1, 45, 15)
    assert [q['text'] for q in cfg['bank']['questions']][0] == 'Where do you go to get a haircut?'
    assert len(cfg['bank']['questions']) == 4 and cfg['bank']['prep'] == 0 and cfg['bank']['cue_card'] is None
    assert 'Cambridge 21 · Test 1' in html and 'id="spNextQ"' in html
    assert 'id="spTopic"' not in html and 'id="spAudio"' not in html  # fixed questions, no upload
    assert 'data-exit-url="/speaking"' in html
    assert f'href="{base}/part2"' in html  # the part tabs stay inside this test

    html = client.get(f'{base}/part2').get_data(as_text=True)
    cfg = _bank_config(html)
    assert (cfg['limit'], cfg['bank']['prep']) == (135, 60)
    assert cfg['bank']['cue_card']['intro'].startswith('Describe a time') and len(cfg['bank']['questions']) == 1
    assert 'id="spPrep"' in html and 'You should say:' in html
    assert re.search(r'id="spNextQ" disabled\s+hidden>', html)  # one answer: no "Next question"

    cfg = _bank_config(client.get(f'{base}/part3').get_data(as_text=True))
    assert (cfg['limit'], len(cfg['bank']['questions'])) == (90, 6)
    assert [q['topic'] for q in cfg['bank']['questions']][::3] == ['Different types of holidays', 'Tourist attractions']

    assert client.get(f'{base}/part4').status_code == 404
    assert client.get('/test/speaking/cambridge-ielts-21-speaking-test-9/part1').status_code == 404


def test_unpublished_bank_test_is_not_served(app):  # noqa: F811
    _seed(app, published=False)
    assert app.test_client().get('/test/speaking/cambridge-ielts-21-speaking-test-1/part1').status_code == 404


def test_own_question_page_is_unchanged(app):  # noqa: F811
    html = app.test_client().get('/test/speaking/part1').get_data(as_text=True)
    assert _bank_config(html)['bank'] is None
    assert 'id="spTopic"' in html and 'id="spAudio"' in html and 'id="spNextQ"' not in html


def test_scores_are_saved_against_their_bank_test(app, student, monkeypatch):  # noqa: F811
    from models.user import EvaluationResult
    from services.gemini_service import gemini_service
    monkeypatch.setattr(gemini_service, 'evaluate_ielts_speaking',
                        lambda part, topic, transcript, audio=None: {'overall_band': 6.5 if part == 1 else 7.0})
    _seed(app)
    client = app.test_client()
    _login(client, student)
    slug = 'cambridge-ielts-21-speaking-test-1'
    post = lambda part, **extra: client.post('/api/speaking/evaluate', json={'part': part, 'topic': 'T', 'transcript': 'hello', **extra})
    assert post(1, test_slug=slug).get_json()['success']
    assert post(2, test_slug=slug).get_json()['success']
    assert post(2, test_slug='no-such-test').get_json()['success']   # unknown slug: saved, but not against a test
    assert post(3).get_json()['success']                             # your own question: no test
    with app.app_context():
        rows = [(r.module, r.band_score, r.test_slug) for r in EvaluationResult.query.order_by(EvaluationResult.id)]
    assert rows == [('speaking_part1', 6.5, slug), ('speaking_part2', 7.0, slug),
                    ('speaking_part2', 7.0, None), ('speaking_part3', 7.0, None)]

    # "mine" on the list: the latest band of each part scored for this test
    mine = client.get('/api/speaking/tests').get_json()['tests'][0]['mine']
    assert (mine['part1']['band_score'], mine['part2']['band_score'], 'part3' in mine) == (6.5, 7.0, False)
    assert app.test_client().get('/api/speaking/tests').get_json()['tests'][0]['mine'] is None  # guests: none


def test_speaking_page_without_tests_shows_the_empty_message(app):  # noqa: F811
    html = app.test_client().get('/speaking').get_data(as_text=True)
    assert 'No speaking tests yet.' in html
    assert 'id="shEmpty" class="tl-state sm-card sm-card--dashed">' in html  # visible, no cards
    assert 'tl-card' not in html.split('id="shGrid"')[1].split('</section>')[0]


# ── Recorded answers: audio sent with the transcript ──────────────────────

def _clip(name='answer-1.webm', kind='audio/webm', size=64):
    import io
    return (io.BytesIO(b'x' * size), name, kind)


@pytest.fixture
def captured(monkeypatch):
    """Replaces the AI call and records the audio it was given."""
    from services.gemini_service import gemini_service
    seen = {}

    def fake(part, topic, transcript, audio=None):
        seen['audio'] = audio
        return {'overall_band': 6.5}
    monkeypatch.setattr(gemini_service, 'evaluate_ielts_speaking', fake)
    return seen


def test_one_recording_is_passed_on_as_a_file(app, captured):  # noqa: F811
    r = app.test_client().post('/api/speaking/evaluate', data={
        'part': '1', 'topic': 'T', 'transcript': 'hello', 'audio_file': _clip()},
        content_type='multipart/form-data')
    assert r.get_json()['success'] is True
    assert captured['audio'].filename == 'answer-1.webm' and captured['audio'].content_type == 'audio/webm'


def test_several_recordings_are_passed_on_with_their_questions(app, captured):  # noqa: F811
    labels = ['Question 1: Where do you live?', 'Question 2: Do you like it?']
    r = app.test_client().post('/api/speaking/evaluate', data={
        'part': '1', 'topic': 'T', 'transcript': 'hello', 'audio_labels': json.dumps(labels),
        'audio_file': [_clip('answer-1.webm'), _clip('answer-2.webm')]},
        content_type='multipart/form-data')
    assert r.get_json()['success'] is True
    assert [(label, f.filename) for label, f in captured['audio']] == [
        (labels[0], 'answer-1.webm'), (labels[1], 'answer-2.webm')]


def test_audio_alone_is_enough(app, captured):  # noqa: F811
    r = app.test_client().post('/api/speaking/evaluate', data={
        'part': '2', 'topic': 'T', 'transcript': '', 'audio_file': _clip()}, content_type='multipart/form-data')
    assert r.get_json()['success'] is True
    assert app.test_client().post('/api/speaking/evaluate', json={'part': 2, 'topic': 'T'}).status_code == 400


def test_bad_recordings_are_refused_in_plain_words(app, captured):  # noqa: F811
    client = app.test_client()
    post = lambda files: client.post('/api/speaking/evaluate', data={
        'part': '1', 'topic': 'T', 'transcript': 'hello', 'audio_file': files}, content_type='multipart/form-data')
    r = post([_clip('notes.pdf', 'application/pdf')])
    assert r.status_code == 400 and 'not audio' in r.get_json()['error']
    r = post([_clip(f'a{i}.webm') for i in range(9)])
    assert r.status_code == 400 and 'Too many' in r.get_json()['error']
    r = post([_clip(size=21 * 1024 * 1024)])
    assert r.status_code == 400 and 'too large' in r.get_json()['error']
    assert 'audio' not in captured  # the AI was never called


def test_service_labels_each_clip_and_cleans_the_mime_type(monkeypatch):
    import io
    from werkzeug.datastructures import FileStorage
    from services.gemini_service import gemini_service
    sent = {}
    monkeypatch.setattr(gemini_service, '_generate',
                        lambda content: sent.setdefault('parts', content.parts) and '{"overall_band": 6.5}')
    clips = [('Question 1: Q1', FileStorage(io.BytesIO(b'aaa'), 'a.webm', content_type='audio/webm;codecs=opus')),
             ('Question 2: Q2', FileStorage(io.BytesIO(b'bbb'), 'b.webm', content_type='audio/webm;codecs=opus'))]
    gemini_service.evaluate_ielts_speaking(1, 'T', 'transcript', clips)
    parts = sent['parts']
    assert [p.text for p in parts if p.text][1:] == ['Audio clip, Question 1: Q1', 'Audio clip, Question 2: Q2']
    assert [p.inline_data.mime_type for p in parts if p.inline_data] == ['audio/webm', 'audio/webm']
    assert [p.inline_data.data for p in parts if p.inline_data] == [b'aaa', b'bbb']


def test_bank_page_says_where_the_recording_goes(app):  # noqa: F811
    _seed(app)
    for url in ('/test/speaking/cambridge-ielts-21-speaking-test-1/part1', '/test/speaking/part1'):
        html = app.test_client().get(url).get_data(as_text=True)
        assert 'Your recording is sent to AI to score your pronunciation. ScoreMate doesn’t keep it.' in html
        assert 'id="spPlayback"' in html  # the student can play their own answer back, here on this device


def test_dashboard_names_bank_parts_and_links_back(app, student):  # noqa: F811
    from models import db
    from models.speaking import SpeakingTest
    from models.user import EvaluationResult
    _seed(app, tests=(1,))
    hidden = _payload(test=2, published=False)
    with app.app_context():
        db.session.add(SpeakingTest(**hidden))
        db.session.add_all([
            EvaluationResult(user_id=student, module='speaking_part2', band_score=7.0, test_slug='cambridge-ielts-21-speaking-test-1'),
            EvaluationResult(user_id=student, module='speaking_part3', band_score=6.0, test_slug=hidden['slug']),
            EvaluationResult(user_id=student, module='speaking_part1', band_score=6.5, test_slug=None),  # your own question
            EvaluationResult(user_id=student, module='speaking_part1', band_score=5.5, test_slug='deleted-test'),
        ])
        db.session.commit()
    client = app.test_client()
    _login(client, student)
    html = client.get('/dashboard').get_data(as_text=True)
    stats = json.loads(re.search(r'const STATS = (\[.*?\]);\s*\n', html, re.S).group(1))
    history = {s['id']: s['history'] for s in stats}
    part2, part3 = history['speaking_part2'][0], history['speaking_part3'][0]
    assert part2['test_title'] == 'Cambridge 21 · Test 1 · Part 2'
    assert part2['test_url'] == '/test/speaking/cambridge-ielts-21-speaking-test-1/part2'
    assert part3['test_title'] == 'Cambridge 21 · Test 2 · Part 3' and part3['test_url'] is None  # no longer published
    own, gone = sorted(history['speaking_part1'], key=lambda h: h['band_score'])[::-1]
    assert 'test_title' not in own and 'test_title' not in gone  # no name, no link
