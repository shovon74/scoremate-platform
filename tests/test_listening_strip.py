from blueprints.listening.listening_api import strip_answers


def test_strip_answers_removes_answer_revealing_fields():
    test_json = {'parts': [{
        'audio_url': '/static/a.mp3',
        'source_audio_url': 'https://example.test/a.mp3',
        'transcript': 'it costs {{ten}}[[1]] pounds',
        'transcript_segments': [{'text': 'it costs ten pounds', 'start': 1.0, 'end': 2.0, 'q_refs': [1]}],
        'question_groups': [{'questions': [{
            'number': 1, 'answer': 'ten', 'acceptable_answers': ['10'],
            'explanation': 'x', 'answer_location': 'ten'}]}],
    }]}
    part = strip_answers(test_json)['parts'][0]
    assert set(part) == {'audio_url', 'transcript_segments', 'question_groups'}
    assert part['transcript_segments'] == [{'text': 'it costs ten pounds', 'start': 1.0, 'end': 2.0}]
    assert part['question_groups'][0]['questions'][0] == {'number': 1}
    # the stored test is not modified
    assert test_json['parts'][0]['transcript_segments'][0]['q_refs'] == [1]
