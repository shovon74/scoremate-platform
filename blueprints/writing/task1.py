from flask import Blueprint, request, jsonify
from services.gemini_service import gemini_service
from utils.results import parse_overall_band, record_result, writing_test_slug

writing_task1_bp = Blueprint('writing_task1', __name__)

@writing_task1_bp.route('/check', methods=['POST'])
@writing_task1_bp.route('/check/<task_type>', methods=['POST'])
def check_writing(task_type='academic'):
    try:
        # Handle both JSON and FormData
        if request.is_json:
            data = request.get_json()
            question = data.get('question', '').strip()
            answer = data.get('answer', '').strip()
            task_type = data.get('task_type', task_type)
            test_slug = data.get('test_slug')
            image_file = None
        else:
            # FormData
            question = request.form.get('question', '').strip()
            answer = request.form.get('answer', '').strip()
            task_type = request.form.get('task_type', task_type)
            test_slug = request.form.get('test_slug')
            image_file = request.files.get('chart_image')

        if not question or not answer:
            return jsonify({
                'success': False,
                'error': 'Both question and answer are required'
            })
        
        # Check minimum word count
        word_count = len(answer.split())
        
        # Get feedback from Gemini
        if task_type == 'general':
            feedback = gemini_service.check_ielts_writing_task1_general(question, answer)
        else:
            # Academic (Multimodal)
            feedback = gemini_service.check_ielts_writing_task1(question, answer, task_type, image_file)

        
        # Get spelling and grammar errors
        spelling_errors = gemini_service.check_spelling_grammar(answer)

        module = 'task1_general' if task_type == 'general' else 'task1_academic'
        # test_slug: a test from the Writing bank (/test/writing/<slug>/task1)
        record_result(module, parse_overall_band(feedback), writing_test_slug(test_slug))
        
        return jsonify({
            'success': True,
            'feedback': feedback,
            'word_count': word_count,
            'spelling_errors': spelling_errors,
            'task_type': task_type
        })
        
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        return jsonify({
            'success': False,
            'error': str(e)
        })



@writing_task1_bp.route('/generate/academic', methods=['POST'])
def generate_report():
    try:
        # Academic Task 1 (Report)
        topic = request.form.get('topic', '').strip()
        image_file = request.files.get('chart_image')
        
        if not topic:
            return jsonify({
                'success': False,
                'error': 'Topic is required'
            })
            
        report = gemini_service.generate_ielts_writing_task1_academic(topic, image_file)
        
        return jsonify({
            'success': True,
            'report': report
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })

@writing_task1_bp.route('/generate/general', methods=['POST'])
def generate_letter():
    try:
        # General Task 1 (Letter)
        data = request.get_json()
        topic = data.get('topic', '').strip()
        
        if not topic:
            return jsonify({
                'success': False,
                'error': 'Topic is required'
            })
            
        letter = gemini_service.generate_ielts_writing_task1_general(topic)
        
        return jsonify({
            'success': True,
            'letter': letter
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })
