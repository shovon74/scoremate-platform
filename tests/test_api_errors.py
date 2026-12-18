"""Students never see raw errors: the AI provider's message or a Python exception.

utils/api_errors.py: plain message, error code, HTTP status and a log reference.
"""
import logging
from types import SimpleNamespace

import pytest

from tests.test_results import app  # noqa: F401  (shared fixture)

KEY_ERROR = "400 INVALID_ARGUMENT. {'error': {'message': 'API key not valid. Please pass a valid API key.'}}"
ESSAY = 'word ' * 120


class FakeAPIError(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


@pytest.fixture
def gemini(monkeypatch):
    """Make every Gemini call raise, or return, what the test sets."""
    from services.gemini_service import gemini_service
    state = {'raise': None, 'text': '**Overall Band Score: 6.5**'}

    def generate_content(model, contents):
        if state['raise']:
            raise state['raise']
        return SimpleNamespace(text=state['text'])

    monkeypatch.setattr(gemini_service, 'client',
                        SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    return state


CALLS = [
    ('post', '/api/writing/task2/check', {'json': {'question': 'q', 'answer': ESSAY}}, 'Scoring'),
    ('post', '/api/writing/task1/check', {'data': {'question': 'q', 'answer': ESSAY, 'task_type': 'academic'}}, 'Scoring'),
    ('post', '/api/writing/task1/check', {'data': {'question': 'q', 'answer': ESSAY, 'task_type': 'general'}}, 'Scoring'),
    ('post', '/api/speaking/evaluate', {'json': {'part': 1, 'topic': 't', 'transcript': 'hello'}}, 'Scoring'),
    ('post', '/api/writing/task2/generate', {'json': {'topic': 't'}}, 'model answer'),
    ('post', '/api/writing/task1/generate/academic', {'data': {'topic': 't'}}, 'model answer'),
    ('post', '/api/writing/task1/generate/general', {'json': {'topic': 't'}}, 'model answer'),
    ('post', '/api/speaking/generate', {'json': {'part': 1, 'topic': 't'}}, 'model answer'),
]


@pytest.mark.parametrize('method, url, kwargs, words', CALLS)
def test_invalid_key_shows_a_plain_message(app, gemini, caplog, method, url, kwargs, words):  # noqa: F811
    gemini['raise'] = RuntimeError(KEY_ERROR)
    with caplog.at_level(logging.ERROR, logger='utils.api_errors'):
        r = getattr(app.test_client(), method)(url, **kwargs)
    body = r.get_json()
    assert r.status_code == 503
    assert body['success'] is False and body['code'] == 'ai_unavailable'
    assert words in body['error'] and 'API key' not in r.get_data(as_text=True)
    assert len(body['ref']) == 6
    # The full error is in the log, under the same reference
    assert any(body['ref'] in rec.getMessage() and 'API key not valid' in rec.getMessage() for rec in caplog.records)


def test_quota_says_busy(app, gemini):  # noqa: F811
    gemini['raise'] = FakeAPIError('429 RESOURCE_EXHAUSTED. quota', 429)
    r = app.test_client().post('/api/writing/task2/check', json={'question': 'q', 'answer': ESSAY})
    assert r.status_code == 503 and r.get_json()['code'] == 'ai_busy'
    assert 'busy' in r.get_json()['error'] and 'quota' not in r.get_data(as_text=True)


def test_empty_or_unusable_replies(app, gemini):  # noqa: F811
    client = app.test_client()
    gemini['text'] = ''
    assert client.post('/api/writing/task2/check', json={'question': 'q', 'answer': ESSAY}).status_code == 503
    gemini['text'] = 'Sorry, I cannot help with that.'  # Speaking needs JSON
    r = client.post('/api/speaking/evaluate', json={'part': 1, 'topic': 't', 'transcript': 'hello'})
    assert r.status_code == 503 and r.get_json()['code'] == 'ai_unavailable'


def test_unexpected_error_is_a_plain_500(app, monkeypatch):  # noqa: F811
    from services.gemini_service import gemini_service
    def boom(*a):
        raise KeyError('secret_internal_detail')
    monkeypatch.setattr(gemini_service, 'check_ielts_writing_task2', boom)
    r = app.test_client().post('/api/writing/task2/check', json={'question': 'q', 'answer': ESSAY})
    assert r.status_code == 500 and r.get_json()['code'] == 'server_error'
    assert 'secret_internal_detail' not in r.get_data(as_text=True)


def test_student_mistakes_are_400_with_the_reason(app, gemini):  # noqa: F811
    client = app.test_client()
    r = client.post('/api/writing/task2/check', json={'question': 'q', 'answer': 'too short'})
    assert r.status_code == 400 and r.get_json()['code'] == 'bad_request' and 'too short' in r.get_json()['error']
    r = client.post('/api/writing/task1/check', data={'question': '', 'answer': 'x'})
    assert r.status_code == 400 and 'required' in r.get_json()['error']
    assert client.post('/api/speaking/evaluate', json={'part': 1, 'topic': 't'}).status_code == 400


def test_a_good_reply_still_scores(app, gemini):  # noqa: F811
    """The spelling check gets prose, not JSON: the band is still returned, with no issue list."""
    r = app.test_client().post('/api/writing/task2/check', json={'question': 'q', 'answer': ESSAY})
    assert r.status_code == 200
    assert r.get_json()['feedback'].startswith('**Overall Band Score: 6.5**')
    assert r.get_json()['spelling_errors'] == []
