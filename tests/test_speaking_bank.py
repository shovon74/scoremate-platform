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
