"""Full-screen test pages, all built on templates/test_shell.html.

    /test/reading/<slug>     Reading test (login required)
    /test/listening/<slug>   Listening test, Practice or Mock (login required)

Writing and Speaking move here in later phases. The old
"#reading-test/<slug>" and "#listening-test/<slug>" links on the main page
redirect to these URLs (static/js/main.js, handleHashRoute).
"""
import re

from flask import Blueprint, abort, render_template, url_for
from flask_login import login_required

from blueprints.listening.listening_api import strip_answers as strip_listening_answers
from blueprints.reading.reading_api import strip_answers
from models.listening import ListeningTest
from models.reading import ReadingTest

test_pages_bp = Blueprint('test_pages', __name__)


def short_test_name(title, source_book, category):
    """"Cambridge 18 · Academic Test 2" from the stored title and book.

    Falls back to the full title when the book or test number is missing.
    """
    book = re.search(r'(\d+)', source_book or '')
    number = re.search(r'test\s*(\d+)', title or '', re.I)
    if not (book and number):
        return title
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
        exit_url=url_for('index') + '#reading_hub',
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
        test_name=short_test_name(test.title, test.source_book, test.category),
        parts=_parts_outline(data, 'Part'),
        time_limit=(test.time_limit or 30) * 60,
        exit_url=url_for('index') + '#listening',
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
