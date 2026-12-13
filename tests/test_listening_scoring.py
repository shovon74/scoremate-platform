from blueprints.listening.scoring import (
    answer_variants, check_text, normalize, score_choose_n, score_test,
)


def test_normalize_ignores_case_space_punctuation_accents():
    assert normalize('  Café.  ') == 'cafe'
    assert normalize('The   Old\tStation') == 'the old station'
    assert normalize('1,000') == '1000'
    assert normalize('‘dog’s’') == "dog's"


def test_pipe_variants():
    assert check_text('ten', '10 | ten')
    assert check_text('10', '10 | ten')
    assert not check_text('eleven', '10 | ten')


def test_optional_words():
    assert check_text('station', '(the) station')
    assert check_text('the station', '(the) station')
    assert not check_text('the', '(the) station')


def test_acceptable_answers_and_blank():
    assert check_text('colour', 'color', ['colour'])
    assert not check_text('', 'color')
    assert not check_text(None, 'color')
    assert answer_variants('a | b', ['c']) == {'a', 'b', 'c'}


def test_choose_two_any_order():
    rows = score_choose_n(['D', 'B'], ['B', 'D'], [21, 22])
    assert [r['is_correct'] for r in rows] == [True, True]


def test_choose_two_one_right():
    rows = score_choose_n(['B', 'E'], 'B/D', [21, 22])
    assert [r['is_correct'] for r in rows] == [True, False]
    assert rows[1]['user_answer'] == 'E' and rows[1]['correct_answer'] == 'D'


def test_choose_two_over_selection_only_first_two_count():
    rows = score_choose_n(['A', 'C', 'B', 'D'], ['B', 'D'], [21, 22])
    assert sum(r['is_correct'] for r in rows) == 0
    rows = score_choose_n(['B', 'A', 'D'], ['B', 'D'], [21, 22])
    assert sum(r['is_correct'] for r in rows) == 1


def test_choose_two_unanswered():
    rows = score_choose_n(None, ['B', 'D'], [21, 22])
    assert [r['user_answer'] for r in rows] == ['', '']
    assert not any(r['is_correct'] for r in rows)


def _test(groups):
    return {'parts': [{'part_number': 1, 'question_groups': groups}]}


def test_score_test_totals_and_choose_two_marks():
    t = _test([
        {'type': 'note_completion', 'questions': [
            {'number': 1, 'answer': '10 | ten'},
            {'number': 2, 'answer': 'weather'},
        ]},
        {'type': 'mcq_multiple', 'questions': [
            {'number': 21, 'numbers': [21, 22], 'answer': ['B', 'D']},
        ]},
    ])
    score, total, results = score_test(t, {'1': 'Ten', '2': 'rain', '21': ['D', 'B']})
    assert (score, total) == (3, 4)
    assert [r['number'] for r in results] == [1, 2, 21, 22]


def test_score_test_choose_two_answers_keyed_per_number():
    t = _test([{'type': 'mcq_multiple', 'questions': [
        {'number': 21, 'numbers': [21, 22], 'answer': 'B / D'}]}])
    score, total, _ = score_test(t, {'21': 'B', '22': 'D'})
    assert (score, total) == (2, 2)


def test_score_test_legacy_mcq_multiple_is_one_mark():
    t = _test([{'type': 'mcq_multiple', 'questions': [
        {'number': 21, 'answer': ['B', 'D']}]}])
    assert score_test(t, {'21': ['D', 'B']})[:2] == (1, 1)
    assert score_test(t, {'21': ['B']})[:2] == (0, 1)


def test_score_test_answer_location_from_map():
    t = _test([{'type': 'note_completion', 'questions': [{'number': 1, 'answer': 'x'}]}])
    _, _, results = score_test(t, {}, {1: 'span'})
    assert results[0]['answer_location'] == 'span'
