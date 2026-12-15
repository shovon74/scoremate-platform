"""The Reading and Listening test lists carry the student's own latest result."""
from datetime import datetime, timedelta

import pytest

from tests.test_results import app, student  # noqa: F401  (shared fixtures)


def _seed(app, user_id):
    from models import db
    from models.listening import ListeningAttempt, ListeningTest
    from models.reading import ReadingAttempt, ReadingTest
    from models.user import User

    with app.app_context():
        other = User(full_name='Other Student', email='other@example.test')
        other.set_password('not-a-real-password')
        db.session.add(other)

        r1 = ReadingTest(title='Cambridge IELTS 20 Academic Reading Test 1', slug='r1',
                         category='academic', source_book='Cambridge IELTS 20',
                         test_json={}, is_published=True)
        r2 = ReadingTest(title='Cambridge IELTS 20 Academic Reading Test 2', slug='r2',
                         category='academic', source_book='Cambridge IELTS 20',
                         test_json={}, is_published=True)
        l1 = ListeningTest(title='Cambridge IELTS 21 Academic Listening Test 1', slug='l1',
                           category='academic', source_book='Cambridge IELTS 21',
                           test_json={}, is_published=True)
        db.session.add_all([r1, r2, l1])
        db.session.flush()

        now = datetime.utcnow()
        db.session.add_all([
            ReadingAttempt(user_id=user_id, test_id=r1.id, score=20, band_score=6.0,
                           completed_at=now - timedelta(days=3)),
            ReadingAttempt(user_id=user_id, test_id=r1.id, score=29, band_score=7.5,
                           completed_at=now - timedelta(days=1)),
            ReadingAttempt(user_id=other.id, test_id=r2.id, score=35, band_score=8.5),
            ListeningAttempt(user_id=user_id, test_id=l1.id, score=30, band_score=7.0),
        ])
        db.session.commit()


def _login(client, user_id):
    with client.session_transaction() as sess:
        sess['_user_id'] = str(user_id)


def _by_slug(resp):
    assert resp.status_code == 200
    return {t['slug']: t for t in resp.get_json()['tests']}


def test_guest_sees_no_results(app, student):  # noqa: F811
    _seed(app, student)
    tests = _by_slug(app.test_client().get('/api/reading/tests?per_page=100'))
    assert tests['r1']['mine'] is None
    assert tests['r2']['mine'] is None


def test_student_sees_own_latest_result(app, student):  # noqa: F811
    _seed(app, student)
    client = app.test_client()
    _login(client, student)

    reading = _by_slug(client.get('/api/reading/tests?per_page=100'))
    mine = reading['r1']['mine']
    assert mine['band_score'] == 7.5           # latest, not best or first
    assert mine['score'] == 29
    assert mine['attempts'] == 2
    assert mine['completed_iso'].endswith('Z')
    assert reading['r2']['mine'] is None       # another student's attempt is not shown

    listening = _by_slug(client.get('/api/listening/tests?per_page=100'))
    assert listening['l1']['mine']['band_score'] == 7.0
