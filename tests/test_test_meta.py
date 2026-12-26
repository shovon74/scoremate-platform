"""The question-type and provider lists used for filters (utils/question_types.py, utils/providers.py)."""
import json
from pathlib import Path

import pytest

from utils.providers import PROVIDERS, book_and_test, provider_for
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
