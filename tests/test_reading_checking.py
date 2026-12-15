"""Reading answer checking: variants with "|", normalising, Choose TWO letters."""
import pytest

from blueprints.reading.reading_api import _check_answer


@pytest.mark.parametrize('user, correct', [
    ('colour', 'color | colour'),
    ('Color', 'color | colour'),
    ('labor', 'labour | labor'),
    ('1000 kg', '1,000 kg | 1000 kg'),
    ('the harbour', 'harbour | harbor | the harbour | the harbor'),
    ('  Caves. ', 'caves'),
    ('TRUE', 'TRUE'),
    ('not given', 'NOT GIVEN'),
    ('station', '(the) station'),
])
def test_text_answer_accepted(user, correct):
    assert _check_answer('note_completion', user, correct, None)


@pytest.mark.parametrize('user, correct', [
    ('color | colour', 'colour'),
    ('', 'caves'),
    (None, 'caves'),
    ('cave', 'caves'),
    ('FALSE', 'NOT GIVEN'),
])
def test_text_answer_rejected(user, correct):
    assert not _check_answer('note_completion', user, correct, None)


def test_acceptable_answers_list_still_counts():
    assert _check_answer('short_answer', 'gut', 'intestines', ['gut'])


@pytest.mark.parametrize('user, ok', [('B', True), ('d', True), ('A', False), ('', False)])
def test_choose_two_letter_in_set(user, ok):
    assert _check_answer('mcq_choose_2', user, 'B / D', None) is ok
