import json

from flask import Blueprint, request, jsonify
from flask_login import current_user
from services.gemini_service import gemini_service
from utils.api_errors import bad_request, server_error
from models.speaking import SpeakingTest
from models.user import EvaluationResult
from utils.results import record_result, speaking_test_slug

speaking_bp = Blueprint('speaking', __name__)

# Recorded answers: one clip per question, a few seconds to two minutes each.
MAX_CLIPS = 8                       # the longest bank part has 6 questions
MAX_CLIP_BYTES = 20 * 1024 * 1024
MAX_REQUEST_BYTES = 30 * 1024 * 1024


def _read_clips():
    """The audio sent with an answer: None, one file, or [(label, file)] for several.

    Returns (clips, error): error is a plain message for the student, or None."""
    files = request.files.getlist('audio_file')
    if not files:
        return None, None
    if len(files) > MAX_CLIPS:
        return None, 'Too many recordings were sent. Please try again.'
    for f in files:
        kind = (f.content_type or '').split(';')[0].strip().lower()
        if kind and not (kind.startswith('audio/') or kind == 'video/webm'):
            return None, 'That file is not audio. Upload an MP3, M4A, WAV, OGG or WebM recording.'
        f.seek(0, 2)
        size = f.tell()
        f.seek(0)
        if size > MAX_CLIP_BYTES:
            return None, 'A recording is too large. Keep each answer under 20 MB.'
    labels = []
    try:
        labels = json.loads(request.form.get('audio_labels') or '[]')
    except ValueError:
        pass
    if len(files) == 1 and not labels:
        return files[0], None
    labels = [str(x)[:300] for x in labels] if isinstance(labels, list) else []
    return [(labels[i] if i < len(labels) else f'answer {i + 1}', f) for i, f in enumerate(files)], None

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
            if request.content_length and request.content_length > MAX_REQUEST_BYTES:
                return bad_request('The recordings are too large to send. Try a shorter answer.')
            audio_file, problem = _read_clips()
            if problem:
                return bad_request(problem)
        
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
