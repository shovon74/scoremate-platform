from flask import Blueprint, request, jsonify
from flask_login import current_user
from services.gemini_service import gemini_service
from utils.api_errors import bad_request, server_error
from models.speaking import SpeakingTest
from models.user import EvaluationResult
from utils.results import record_result, speaking_test_slug

speaking_bp = Blueprint('speaking', __name__)

@speaking_bp.route('/generate', methods=['POST'])
def generate_sample():
    try:
        data = request.get_json()
        part = data.get('part', 1)
        topic = data.get('topic', '').strip()
        ideas = data.get('ideas', '').strip()
        
        if not topic:
            return bad_request('Topic is required')

        sample = gemini_service.generate_ielts_speaking_sample(part, topic, ideas)
        
        return jsonify({
            'success': True,
            'sample': sample
        })
    except Exception as e:
        return server_error('generate', e)

@speaking_bp.route('/evaluate', methods=['POST'])
def evaluate_speaking():
    try:
        # Handle both JSON and FormData
        if request.is_json:
            data = request.get_json()
            part = data.get('part', 1)
            topic = data.get('topic', '').strip()
            transcript = data.get('transcript', '').strip()
            test_slug = data.get('test_slug')
            audio_file = None
        else:
            # FormData (for audio uploads)
            part = request.form.get('part', 1)
            topic = request.form.get('topic', '').strip()
            transcript = request.form.get('transcript', '').strip()
            test_slug = request.form.get('test_slug')
            audio_file = request.files.get('audio_file')
        
        if not topic:
            return bad_request('Topic is required')

        if not transcript and not audio_file:
            return bad_request('Either a transcript or an audio file is required')
            
        evaluation = gemini_service.evaluate_ielts_speaking(part, topic, transcript, audio_file)

        if isinstance(evaluation, dict):
            # test_slug: set when the part is from a bank test (None for anything else)
            record_result(f'speaking_part{part}', evaluation.get('overall_band'),
                          test_slug=speaking_test_slug(test_slug))
        
        return jsonify({
            'success': True,
            'evaluation': evaluation
        })
            
    except Exception as e:  # logged with a reference; the student sees a plain message
        return server_error('score', e)


@speaking_bp.route('/tests', methods=['GET'])
def list_tests():
    """GET /api/speaking/tests — published bank tests, newest book first.

    A signed-in student also gets "mine": their latest band for each part of
    the test (EvaluationResult.test_slug). Guests may use the bank, like the
    Speaking pages themselves."""
    tests = (SpeakingTest.query.filter_by(is_published=True)
             .order_by(SpeakingTest.book.desc(), SpeakingTest.test_number).all())
    mine = _mine([t.slug for t in tests])
    return jsonify({'success': True, 'total': len(tests),
                    'tests': [{**t.summary(), 'mine': mine.get(t.slug)} for t in tests]})


def _mine(slugs):
    """{slug: {"part1": {band_score, completed_iso}, ..., "completed_iso"}} for the
    signed-in student: the latest band of each part they have scored."""
    if not slugs or not current_user.is_authenticated:
        return {}
    rows = (EvaluationResult.query
            .filter(EvaluationResult.user_id == current_user.id,
                    EvaluationResult.test_slug.in_(slugs),
                    EvaluationResult.module.in_(('speaking_part1', 'speaking_part2', 'speaking_part3')))
            .order_by(EvaluationResult.created_at, EvaluationResult.id).all())
    out = {}
    for r in rows:  # oldest first, so the latest band wins
        iso = r.created_at.isoformat() + 'Z' if r.created_at else None
        entry = out.setdefault(r.test_slug, {})
        entry[r.module.replace('speaking_', '')] = {'band_score': r.band_score, 'completed_iso': iso}
        entry['completed_iso'] = iso
    return out
