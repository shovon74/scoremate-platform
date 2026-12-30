"""The Reading, Listening, Writing and Speaking practice test lists, built on the server.

The list pages (/reading, /listening, /writing, /speaking) render every published test
as an <a href> card, grouped by book, so search engines and readers without
JavaScript see every test. static/js/test_lists.js then fetches the same
tests from the API and redraws the cards with the student's own status
(completed, in progress), using the same markup and the same rules:

- book: source_book, newest book first; tests in number order inside a book
- name: "Test 2", or the full title when the title has no test number
- the first SHOWN_BOOKS books are shown, the rest wait behind "Show more"
"""
import re

from flask import url_for

from models.listening import ListeningTest
from models.reading import ReadingTest
from models.speaking import SpeakingTest
from models.writing import WritingTest

SHOWN_BOOKS = 3  # same as SHOWN_BOOKS in static/js/test_lists.js

# Writing tags (scripts/jumpinto_scraper/7_scrape_writing.py) as card text,
# same as CHART_NAMES / LETTER_NAMES / ESSAY_NAMES in static/js/test_lists.js
CHART_NAMES = {
    'line_graph': 'Line graph', 'bar_chart': 'Bar chart', 'pie_chart': 'Pie chart', 'table': 'Table',
    'map': 'Map', 'process': 'Process', 'mixed': 'Mixed charts', 'other': 'Chart',
}
LETTER_NAMES = {'formal': 'Formal letter', 'semi_formal': 'Semi-formal letter', 'informal': 'Informal letter'}
ESSAY_NAMES = {
    'opinion': 'Opinion essay', 'discussion': 'Discussion essay',
    'advantages_disadvantages': 'Advantages and disadvantages', 'positive_negative': 'Positive or negative',
    'problem_solution': 'Problem and solution', 'two_part': 'Two-part question', 'other': 'Essay',
}


def _num(text, pattern):
    m = re.search(pattern, text or '', re.I)
    return int(m.group(1)) if m else None


def _card(slug, title, source_book, href, meta):
    return {
        'slug': slug,
        'title': title,
        'href': href,
        'meta': meta,
        'book': source_book or 'Other tests',
        'book_no': _num(source_book, r'(\d+)'),
        'test_no': _num(title, r'test\s*(\d+)'),
    }


def _group(cards):
    """[{book, tests, hidden}], newest book first, as test_lists.js orders them."""
    books = {}
    for c in cards:
        c['name'] = f"Test {c['test_no']}" if c['test_no'] is not None else c['title']
        books.setdefault(c['book'], []).append(c)

    def book_key(name):
        n = books[name][0]['book_no']
        return (0, -n, '') if n is not None else (1, 0, name)

    groups = []
    for i, name in enumerate(sorted(books, key=book_key)):
        tests = sorted(books[name], key=lambda c: (c['test_no'] if c['test_no'] is not None else 99, c['title']))
        groups.append({'book': name, 'tests': tests, 'hidden': i >= SHOWN_BOOKS})
    return groups


def reading_list(track):
    tests = ReadingTest.query.filter_by(is_published=True).all()
    return _group([
        _card(t.slug, t.title, t.source_book, url_for('test_pages.reading', slug=t.slug),
              f'{t.total_questions or 40} questions · {t.time_limit or 60} min')
        for t in tests if (t.category or 'academic') == track
    ])


def listening_list():
    """Every test: both tracks take the same Listening test."""
    tests = ListeningTest.query.filter_by(is_published=True).all()
    return _group([
        _card(t.slug, t.title, t.source_book, url_for('test_pages.listening', slug=t.slug),
              f'{t.total_questions or 40} questions · {t.time_limit or 30} min')
        for t in tests
    ])


def writing_list(track):
    """The bank of one track: /writing lists Academic tests, /writing/general General Training."""
    tests = WritingTest.query.filter_by(is_published=True).all()
    cards = []
    for t in tests:
        if (t.category or 'academic') != track:
            continue
        s = t.summary()
        task1 = CHART_NAMES.get(s['task1'].get('chart_type')) or LETTER_NAMES.get(s['task1'].get('letter_type'))
        meta = ' · '.join(filter(None, [task1,
                                        ESSAY_NAMES.get(s['task2'].get('essay_type'))])) or '2 tasks · 60 min'
        cards.append(_card(t.slug, t.title, t.source_book,
                           url_for('test_pages.writing_bank', slug=t.slug, task=1), meta))
    return _group(cards)


def speaking_list():
    """Every test: Speaking is the same for both tracks. A card opens Part 1."""
    tests = SpeakingTest.query.filter_by(is_published=True).all()
    return _group([
        _card(t.slug, t.title, t.source_book,
              url_for('test_pages.speaking_bank', slug=t.slug, part=1),
              f"3 parts · {(t.part(1) or {}).get('title') or 'Speaking'}")
        for t in tests
    ])
