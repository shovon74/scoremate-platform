import pytest
from flask_login import login_user

from utils.results import parse_overall_band, record_result, valid_band


@pytest.mark.parametrize('text, band', [
    ('**Overall Band Score: 6.5**\n\n**Task Response (6/9):** ok', 6.5),
    ('Overall Band Score: 7', 7.0),
    ('**Overall Band Score:** 5.5', 5.5),
    ('overall band - 8.0', 8.0),
    ('Overall Band Score: 6.25', 6.5),
    ('Task Response (6/9) only, no overall line', None),
    ('Error: quota exceeded', None),
    (None, None),
])
def test_parse_overall_band(text, band):
    assert parse_overall_band(text) == band


@pytest.mark.parametrize('value, band', [
    (6.5, 6.5), ('7', 7.0), (6.25, 6.5), (6.74, 6.5), (6.75, 7.0),
    (0, 0.0), (9, 9.0), (9.5, None), (-1, None), ('x', None), (None, None),
    (float('nan'), None),
])
def test_valid_band(value, band):
    assert valid_band(value) == band


@pytest.fixture
def app(tmp_path, monkeypatch):
    # config.py reads DATABASE_URL once at import, and importing app.py
    # builds an app at module level: set both so no test touches the real DB.
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv('DATABASE_URL', url)
    from config import Config
    monkeypatch.setattr(Config, 'SQLALCHEMY_DATABASE_URI', url)
    from app import create_app
    app = create_app()
    app.config['TESTING'] = True
    return app


@pytest.fixture
def student(app):
    from models import db
    from models.user import User
    with app.app_context():
        user = User(full_name='Test Student', email='student@example.test')
        user.set_password('not-a-real-password')
        db.session.add(user)
        db.session.commit()
        return user.id


def _results(app):
    from models.user import EvaluationResult
    with app.app_context():
        return [(r.module, r.band_score) for r in EvaluationResult.query.all()]


def test_guest_result_is_not_saved(app):
    with app.test_request_context():
        assert record_result('task2', 6.5) is False
    assert _results(app) == []


def test_signed_in_result_is_saved(app, student):
    from models.user import User
    with app.test_request_context():
        login_user(User.query.get(student))
        assert record_result('task2', 6.5) is True
        assert record_result('speaking_part2', 7.25) is True
    assert sorted(_results(app)) == [('speaking_part2', 7.5), ('task2', 6.5)]


def test_unknown_module_or_missing_band_is_not_saved(app, student):
    from models.user import User
    with app.test_request_context():
        login_user(User.query.get(student))
        assert record_result('speaking_part9', 6.5) is False
        assert record_result('task2', None) is False
    assert _results(app) == []


def _sign_in(client, user_id):
    with client.session_transaction() as sess:
        sess['_user_id'] = str(user_id)
        sess['_fresh'] = True


def test_evaluate_endpoints_save_bands(app, student, monkeypatch):
    from services.gemini_service import gemini_service
    monkeypatch.setattr(gemini_service, 'check_ielts_writing_task2',
                        lambda q, a: '**Overall Band Score: 6.5**\n\n**Task Response (6/9):** ok')
    monkeypatch.setattr(gemini_service, 'check_ielts_writing_task1_general',
                        lambda q, a: '**Overall Band Score: 5.5**')
    monkeypatch.setattr(gemini_service, 'check_spelling_grammar', lambda a: [])
    monkeypatch.setattr(gemini_service, 'evaluate_ielts_speaking',
                        lambda part, topic, transcript, audio=None: {'overall_band': 7.0})

    client = app.test_client()
    essay = ' '.join(['word'] * 120)

    # Guest: the API still answers, nothing is saved
    r = client.post('/api/writing/task2/check', json={'question': 'Q', 'answer': essay})
    assert r.get_json()['success'] is True
    assert _results(app) == []

    _sign_in(client, student)
    assert client.post('/api/writing/task2/check',
                       json={'question': 'Q', 'answer': essay}).get_json()['success']
    assert client.post('/api/writing/task1/check/general',
                       json={'question': 'Q', 'answer': essay, 'task_type': 'general'}).get_json()['success']
    assert client.post('/api/speaking/evaluate',
                       json={'part': 2, 'topic': 'T', 'transcript': 'hello'}).get_json()['success']

    assert sorted(_results(app)) == [
        ('speaking_part2', 7.0), ('task1_general', 5.5), ('task2', 6.5),
    ]


def test_dashboard_route_passes_history(app, student):
    from models import db
    from models.user import EvaluationResult
    with app.app_context():
        db.session.add(EvaluationResult(user_id=student, module='task2', band_score=6.0))
        db.session.commit()
    client = app.test_client()
    _sign_in(client, student)
    page = client.get('/dashboard').get_data(as_text=True)
    assert '"history": [{"band_score": 6.0' in page
    assert 'const COUNTS = {"listening": 0, "reading": 0}' in page
    assert 'dash-sidebar' not in page
