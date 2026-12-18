from flask import Blueprint, request, jsonify
from services.gemini_service import gemini_service
from utils.api_errors import bad_request, server_error
from utils.results import record_result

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
            audio_file = None
        else:
            # FormData (for audio uploads)
            part = request.form.get('part', 1)
            topic = request.form.get('topic', '').strip()
            transcript = request.form.get('transcript', '').strip()
            audio_file = request.files.get('audio_file')
        
        if not topic:
            return bad_request('Topic is required')

        if not transcript and not audio_file:
            return bad_request('Either a transcript or an audio file is required')
            
        evaluation = gemini_service.evaluate_ielts_speaking(part, topic, transcript, audio_file)

        if isinstance(evaluation, dict):
            record_result(f'speaking_part{part}', evaluation.get('overall_band'))
        
        return jsonify({
            'success': True,
            'evaluation': evaluation
        })
            
    except Exception as e:  # logged with a reference; the student sees a plain message
        return server_error('score', e)




