"""Full-screen test pages, all built on templates/test_shell.html.

    /test/reading/<slug>     Reading test (login required)
    /test/listening/<slug>   Listening test, Practice or Mock (login required)
    /test/writing/task1/<track>  Writing Task 1, academic report or general letter
    /test/writing/task2          Writing Task 2 essay (both tracks)
    /test/writing/<slug>/task<n> Writing test from the bank, Task 1 or Task 2

Writing is open to guests, as before: the student pastes their own
question, or takes a test from the bank (models/writing.py), and a band is
saved to the dashboard only when signed in.
Exit goes back to the page the test is listed on (blueprints/pages/site.py).
The old "/#reading-test/<slug>" and "/#listening-test/<slug>" links are sent
here by the home page (templates/pages/landing.html).
"""
import re

from flask import Blueprint, abort, redirect, render_template, url_for
from flask_login import login_required

from blueprints.listening.listening_api import strip_answers as strip_listening_answers
from blueprints.reading.reading_api import strip_answers
from models.listening import ListeningTest
from models.reading import ReadingTest
from models.speaking import SpeakingTest
from models.writing import WritingTest

test_pages_bp = Blueprint('test_pages', __name__)


def short_test_name(title, source_book, category):
    """"Cambridge 18 · Academic Test 2" from the stored title and book.

    category None (Listening, one test for both tracks): "Cambridge 21 · Test 1".
    Falls back to the full title when the book or test number is missing.
    """
    book = re.search(r'(\d+)', source_book or '')
    number = re.search(r'test\s*(\d+)', title or '', re.I)
    if not (book and number):
        return title
    if category is None:
        return f'Cambridge {book.group(1)} · Test {number.group(1)}'
    track = 'General Training' if category == 'general' else 'Academic'
    return f'Cambridge {book.group(1)} · {track} Test {number.group(1)}'


def _question_numbers(q):
    """[21, 22] for a Listening Choose-TWO question, else [n]."""
    numbers = q.get('numbers')
    if isinstance(numbers, list) and numbers:
        return [n for n in numbers if isinstance(n, int)]
    return [q['number']] if isinstance(q.get('number'), int) else []


def _parts_outline(test_json, noun):
    """[{key, label, questions}] for the tabs and the question navigator."""
    parts = []
    for i, part in enumerate(test_json.get('parts', [])):
        numbers = [n
                   for group in part.get('question_groups', [])
                   for q in group.get('questions', [])
                   for n in _question_numbers(q)]
        key = part.get('part_number') or i + 1
        parts.append({'key': key, 'label': f'{noun} {key}', 'questions': numbers})
    return parts


@test_pages_bp.route('/test/reading/<slug>')
@login_required
def reading(slug):
    test = ReadingTest.query.filter_by(slug=slug, is_published=True).first()
    if not test:
        abort(404)

    data = strip_answers(test.test_json)  # answers never reach the page
    return render_template(
        'tests/reading.html',
        skill='reading',
        skill_label='Reading',
        test_name=short_test_name(test.title, test.source_book, test.category),
        parts=_parts_outline(data, 'Passage'),
        time_limit=(test.time_limit or 60) * 60,
        exit_url=url_for('site_pages.reading', track='general') if test.category == 'general'
        else url_for('site_pages.reading'),
        test={
            'title': test.title,
            'slug': test.slug,
            'category': test.category,
            'total_questions': test.total_questions,
            'time_limit': test.time_limit,
            'data': data,
        },
    )


@test_pages_bp.route('/test/listening/<slug>')
@login_required
def listening(slug):
    test = ListeningTest.query.filter_by(slug=slug, is_published=True).first()
    if not test:
        abort(404)

    data = strip_listening_answers(test.test_json)  # no answers or marked transcript
    return render_template(
        'tests/listening.html',
        skill='listening',
        skill_label='Listening',
        test_name=short_test_name(test.title, test.source_book, None),
        parts=_parts_outline(data, 'Part'),
        time_limit=(test.time_limit or 30) * 60,
        exit_url=url_for('site_pages.listening'),
        test={
            'title': test.title,
            'slug': test.slug,
            'category': test.category,
            'total_questions': test.total_questions,
            'time_limit': test.time_limit,
            'has_transcript': bool(test.has_transcript),
            'data': data,
        },
    )


# Writing: one task per page. The Task 1 / Task 2 tabs link the two pages.
WRITING_TASKS = {
    'task1-academic': {
        'task': 1, 'track': 'academic', 'minutes': 20, 'min_words': 150,
        'test_name': 'Academic practice', 'question_label': 'Question',
        'question_placeholder': 'Paste the Task 1 question here…',
        'answer_label': 'Your report', 'answer_placeholder': 'Write your report here…',
        'noun': 'report', 'chart': True, 'model_endpoint': 'site_pages.report_generator',
        'checklist': ['An overview of the main trends', 'Key figures picked out and compared',
                      'No personal opinion'],
    },
    'task1-general': {
        'task': 1, 'track': 'general', 'minutes': 20, 'min_words': 150,
        'test_name': 'General Training practice', 'question_label': 'Situation',
        'question_placeholder': 'Paste the Task 1 situation and bullet points here…',
        'answer_label': 'Your letter', 'answer_placeholder': 'Write your letter here…',
        'noun': 'letter', 'chart': False, 'model_endpoint': 'site_pages.letter_generator',
        'no_addresses': True,  # the exam says so on every letter task
        'checklist': ['Purpose clear in the first lines', 'Every bullet point covered',
                      'Tone fits the reader'],
    },
    'task2': {
        'task': 2, 'track': None, 'minutes': 40, 'min_words': 250,
        'test_name': 'Practice', 'question_label': 'Question',
        'question_placeholder': 'Paste the Task 2 question here…',
        'answer_label': 'Your essay', 'answer_placeholder': 'Write your essay here…',
        'noun': 'essay', 'chart': False, 'model_endpoint': 'site_pages.essay_generator',
        'checklist': ['Clear position in the introduction', 'One main idea per body paragraph',
                      'Conclusion restates your view'],
    },
}


def _writing_page(key, conf=None, bank=None):
    conf = conf or WRITING_TASKS[key]
    track = conf['track'] or 'academic'  # Task 2: the page script follows the saved track
    return render_template(
        'tests/writing.html',
        skill='writing',
        skill_label='Writing',
        test_name=conf['test_name'],
        parts=[],
        time_limit=conf['minutes'] * 60,
        exit_url=url_for('site_pages.writing', track='general') if track == 'general'
        else url_for('site_pages.writing'),
        key=key,
        conf=conf,
        bank=bank,
    )


@test_pages_bp.route('/test/writing/task1/<track>')
def writing_task1(track):
    if track not in ('academic', 'general'):
        abort(404)
    return _writing_page(f'task1-{track}')


@test_pages_bp.route('/test/writing/task1')
def writing_task1_default():
    return redirect(url_for('test_pages.writing_task1', track='academic'))


@test_pages_bp.route('/test/writing/task2')
def writing_task2():
    return _writing_page('task2')


# Speaking: one part per page. The student types the question (or cue
# card), records the answer and asks for a band score. limit = the longest
# recording for one answer; aim_min = below this the answer is called short.
SPEAKING_PARTS = {
    1: {
        'name': 'Interview', 'limit': 60, 'warn': 15, 'aim_min': 15,
        'aim': 'Aim for 20–30 seconds',
        'meta': 'Short answers about familiar topics. Recording stops at 1 minute.',
        'topic_label': 'Question', 'topic_placeholder': 'Type the Part 1 question you are answering…',
        'checklist': ['Answer the question directly', 'Add a reason or an example',
                      'Keep it to two or three sentences'],
    },
    2: {
        'name': 'Long turn', 'limit': 120, 'warn': 30, 'aim_min': 60,
        'aim': 'Aim for 1 to 2 minutes',
        'meta': 'Talk about the cue card for 1 to 2 minutes. Recording stops at 2 minutes.',
        'topic_label': 'Cue card', 'topic_placeholder': 'Type the cue card topic and its bullet points…',
        'checklist': ['Cover every point on the cue card', 'Keep talking for the full two minutes',
                      'Tell it in a clear order'],
    },
    3: {
        'name': 'Discussion', 'limit': 90, 'warn': 20, 'aim_min': 20,
        'aim': 'Aim for 30–60 seconds',
        'meta': 'Longer answers about wider issues. Recording stops at 1 minute 30 seconds.',
        'topic_label': 'Question', 'topic_placeholder': 'Type the Part 3 question you are answering…',
        'checklist': ['Give your opinion clearly', 'Explain why, with an example',
                      'Consider another point of view'],
    },
}


@test_pages_bp.route('/test/speaking/part<int:part>')
def speaking_part(part):
    conf = SPEAKING_PARTS.get(part)
    if not conf:
        abort(404)
    return render_template(
        'tests/speaking.html',
        skill='speaking',
        skill_label='Speaking',
        test_name='Practice',
        parts=[],
        time_limit=conf['limit'],
        exit_url=url_for('site_pages.speaking'),
        part=part,
        conf=conf,
        all_parts=SPEAKING_PARTS,
        bank=None,  # your own question: no fixed questions
    )


def _seconds_text(seconds):
    """90 -> "1½ minutes", 120 -> "2 minutes", 30 -> "30 seconds"."""
    if seconds % 60 == 0:
        return f'{seconds // 60} minute' + ('s' if seconds > 60 else '')
    if seconds > 60 and seconds % 30 == 0:
        return f'{seconds // 60}½ minutes'
    return f'{seconds} seconds'


@test_pages_bp.route('/test/speaking/<slug>/part<int:part>')
def speaking_bank(slug, part):
    """A Speaking test from the bank: the questions are fixed, one answer per question."""
    test = SpeakingTest.query.filter_by(slug=slug, is_published=True).first()
    base = SPEAKING_PARTS.get(part)
    item = test.part(part) if test else None
    if not (test and base and item):
        abort(404)

    if part == 2:
        card = item.get('cue_card') or {}
        questions = [{'text': card.get('intro', ''), 'topic': None}]
    else:
        card = None
        questions = [{'text': q, 'topic': t.get('title')}
                     for t in item.get('topics') or [] for q in t.get('questions') or []]
    stop = int(item.get('stop') or base['limit'])
    conf = {
        **base,
        'limit': stop,
        'warn': 15,
        'aim_min': int(item.get('encourage') or base['aim_min']),
        'aim': f"Aim for about {_seconds_text(int(item.get('aim') or stop))}",
        'meta': (f"{len(questions)} {'question' if len(questions) == 1 else 'questions'}, one answer each. "
                 f"Recording stops at {_seconds_text(stop)}."
                 if part != 2 else
                 f"Talk about the cue card. You have {_seconds_text(int(item.get('prep') or 0))} to prepare, "
                 f"and recording stops at {_seconds_text(stop)}."),
    }
    bank = {
        'slug': test.slug,
        'title': item.get('title') or '',
        'questions': questions,
        'cue_card': card,
        'prep': int(item.get('prep') or 0),
        'part_urls': {n: url_for('test_pages.speaking_bank', slug=test.slug, part=n) for n in SPEAKING_PARTS},
    }
    return render_template(
        'tests/speaking.html',
        skill='speaking',
        skill_label='Speaking',
        test_name=short_test_name(test.title, test.source_book, None),
        parts=[],
        time_limit=stop,
        exit_url=url_for('site_pages.speaking'),
        part=part,
        conf=conf,
        all_parts=SPEAKING_PARTS,
        bank=bank,
    )


@test_pages_bp.route('/test/writing/<slug>/task<int:task>')
def writing_bank(slug, task):
    """A Writing test from the bank: the question and the Task 1 chart are fixed."""
    test = WritingTest.query.filter_by(slug=slug, is_published=True).first()
    if not test or task not in (1, 2):
        abort(404)
    item = test.task(task)
    if not item or not item.get('prompt'):
        abort(404)

    track = test.category if test.category in ('academic', 'general') else 'academic'
    base = WRITING_TASKS[f'task1-{track}' if task == 1 else 'task2']
    conf = {
        **base,
        'track': track,  # Task 2 of a bank test keeps the test's track
        'minutes': item.get('minutes') or base['minutes'],
        'min_words': item.get('min_words') or base['min_words'],
        'test_name': short_test_name(test.title, test.source_book, test.category),
        'chart': False,  # the chart comes with the test: nothing to upload
    }
    if track == 'general' and task == 1 and re.search(r'\bWrite an email\b', ' '.join(item['prompt'])):
        # Some General Training tasks ask for an email, not a letter
        conf.update(noun='email', answer_label='Your email', answer_placeholder='Write your email here…',
                    no_addresses=False)
    bank = {
        'slug': test.slug,
        'prompt': [line for line in item['prompt'] if str(line).strip()],
        'image_url': item.get('image_url') if task == 1 else None,
        'task1_url': url_for('test_pages.writing_bank', slug=test.slug, task=1),
        'task2_url': url_for('test_pages.writing_bank', slug=test.slug, task=2),
    }
    return _writing_page(f'{test.slug}:task{task}', conf=conf, bank=bank)
