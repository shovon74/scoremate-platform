"""The question-type and provider lists used for filters (utils/question_types.py, utils/providers.py)."""
import json
from pathlib import Path

import pytest

from utils.providers import PROVIDERS, book_and_test, provider_for
from tests.test_results import app  # noqa: F401  (shared fixture)
from tests.test_speaking_bank import _login, admin  # noqa: F401
from utils.question_types import QUESTION_TYPES, STORED, question_types, unknown_types

ROOT = Path(__file__).resolve().parent.parent
FILES = {
    'reading': ROOT / 'scripts/engnovate_scraper/output/scraped',
    'listening': ROOT / 'scripts/jumpinto_scraper/output/scraped_listening',
    'writing': ROOT / 'scripts/jumpinto_scraper/output/scraped_writing',
    'speaking': ROOT / 'scripts/jumpinto_scraper/output/scraped_speaking',
}


def test_every_stored_type_has_a_named_filter_key():
    for module, mapping in STORED.items():
        for stored, key in mapping.items():
            assert key in QUESTION_TYPES, f'{module} {stored} -> {key}'


@pytest.mark.parametrize('module', FILES)
def test_every_committed_test_uses_known_types(module):
    files = sorted(FILES[module].glob('*.json'))
    assert files
    for f in files:
        assert unknown_types(module, json.loads(f.read_text(encoding='utf-8'))) == [], f.name


def test_the_same_kind_of_question_gets_one_key_across_modules():
    reading = {'parts': [{'question_groups': [{'type': 'mcq_choose_2'}, {'type': 'diagram_labeling'}, {'type': 'tfng'}]}]}
    listening = {'parts': [{'question_groups': [{'type': 'mcq_multiple'}, {'type': 'matching_information'}]}]}
    assert question_types('reading', reading) == ['diagram_labelling', 'mcq_multiple', 'tfng']
    assert question_types('listening', listening) == ['matching', 'mcq_multiple']


def test_writing_types_come_from_chart_and_essay_type_and_speaking_has_none():
    writing = {'tasks': [{'task': 1, 'chart_type': 'line_graph'}, {'task': 2, 'essay_type': 'opinion'}]}
    assert question_types('writing', writing) == ['line_graph', 'opinion']
    assert question_types('speaking', {'parts': [{'part': 1, 'topics': []}]}) == []


def test_unknown_types_are_reported_not_filtered():
    data = {'parts': [{'question_groups': [{'type': 'tfng'}, {'type': 'new_thing'}]}]}
    assert unknown_types('reading', data) == ['new_thing']
    assert question_types('reading', data) == ['tfng']


def test_provider_and_book_from_the_names_we_store():
    assert provider_for('Cambridge IELTS 21') == 'cambridge'
    assert provider_for('cambridge ielts 16') == 'cambridge'
    assert provider_for("Barron's IELTS") is None
    assert provider_for(None) is None
    assert all({'name', 'description', 'series'} <= set(p) for p in PROVIDERS.values())
    assert book_and_test('cambridge-ielts-21-academic-reading-test-3') == (21, 3)
    assert book_and_test('cambridge-ielts-16-speaking-test-4') == (16, 4)
    assert book_and_test('my-own-test') == (None, None)


# ── The filter columns on saved tests (utils/test_meta.py) ──────────────────
READING = ROOT / 'scripts/engnovate_scraper/output/scraped/cambridge-ielts-21-academic-reading-test-1.json'


def test_a_saved_test_gets_its_filter_columns(app):  # noqa: F811
    from models import db
    from models.reading import ReadingTest
    d = json.loads(READING.read_text(encoding='utf-8'))
    with app.app_context():
        t = ReadingTest(title=d['title'], slug=d['slug'], source_book=d['source_book'], test_json={'parts': d['parts']})
        db.session.add(t)
        db.session.commit()
        assert (t.provider, t.book, t.test_number) == ('cambridge', 21, 1)
        assert t.question_types == question_types('reading', {'parts': d['parts']})

        # Editing the questions updates the types; a listed provider and a given book number are kept
        t.test_json = {'parts': [{'question_groups': [{'type': 'ynng'}]}]}
        t.source_book = 'Some Other Series 3'
        t.book = 99
        db.session.commit()
        assert t.question_types == ['ynng']
        assert t.provider == 'cambridge'
        assert t.book == 99

        # A provider that is not in the list is replaced by the one the book name gives
        t.provider = 'nobody'
        db.session.commit()
        assert t.provider is None


def test_startup_refresh_fills_in_old_rows(app):  # noqa: F811
    from sqlalchemy import text
    from models import db
    from models.speaking import SpeakingTest
    from utils.test_meta import refresh_all
    with app.app_context():
        db.session.add(SpeakingTest(title='T', slug='cambridge-ielts-18-speaking-test-2',
                                    source_book='Cambridge IELTS 18', test_json={'parts': []}))
        db.session.commit()
        # A row saved before the columns existed
        db.session.execute(text('UPDATE speaking_test SET provider = NULL, question_types = NULL'))
        db.session.commit()
        db.session.expire_all()
        assert refresh_all(db) == 1
        t = SpeakingTest.query.one()
        assert (t.provider, t.book, t.test_number, t.question_types) == ('cambridge', 18, 2, [])
        assert refresh_all(db) == 0


def test_a_chosen_provider_wins_over_the_book_name(app):  # noqa: F811
    from models import db
    from models.writing import WritingTest
    with app.app_context():
        t = WritingTest(title='Own test', slug='my-own-writing', source_book='Cambridge IELTS 21',
                        provider='scoremate', test_json={'tasks': []})
        db.session.add(t)
        db.session.commit()
        assert t.provider == 'scoremate'
        # It survives later edits and the startup refresh
        from utils.test_meta import refresh_all
        t.title = 'Own test, edited'
        db.session.commit()
        assert refresh_all(db) == 0
        assert t.provider == 'scoremate'


def test_admin_upload_keeps_book_and_test_number(app, admin):  # noqa: F811
    from models.listening import ListeningTest
    client = app.test_client()
    _login(client, admin)
    r = client.post('/admin/listening/save', json={
        'title': 'My test', 'slug': 'my-own-listening', 'source_book': 'Cambridge IELTS 20',
        'book': 20, 'test_number': 4, 'test_json': {'parts': [{'question_groups': [{'type': 'mcq_multiple'}]}]}})
    assert r.status_code == 201, r.get_json()
    with app.app_context():
        t = ListeningTest.query.filter_by(slug='my-own-listening').one()
        assert (t.provider, t.book, t.test_number, t.question_types) == ('cambridge', 20, 4, ['mcq_multiple'])


def test_built_files_carry_provider_book_and_test_number():
    for module, folder in FILES.items():
        for f in sorted(folder.glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            assert d.get('provider') == provider_for(d.get('source_book') or d.get('series')) == 'cambridge', f.name
            assert (d.get('book'), d.get('test_number')) == book_and_test(d['slug']), f.name
