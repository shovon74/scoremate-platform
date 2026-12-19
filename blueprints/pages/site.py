"""Public pages on real, search-friendly paths (templates/base.html).

    /                              Home page (route in app.py: endpoint "index")
    /reading, /reading/general     Reading practice tests
    /listening                     Listening practice tests
    /writing, /writing/general     Writing hub: tasks, model answers, test bank
    /speaking                      Speaking hub
    /tools                         Tools hub
    /tools/band-score-calculator
    /tools/writing-task-2-essay-generator
    /tools/writing-task-1-report-generator
    /tools/writing-task-1-letter-generator

Each page has one address: /reading/academic and /writing/academic redirect
(301) to /reading and /writing, and a trailing slash is dropped (app.py,
_drop_trailing_slash). /reading and /writing always show Academic; the home
page and navbar links follow the student's saved choice (static/js/home.js).
Each page's <title> and meta description live in PAGES below.
"""
from flask import Blueprint, Response, abort, current_app, redirect, render_template, request, url_for

from utils.test_lists import listening_list, reading_list, speaking_list, writing_list

site_pages_bp = Blueprint('site_pages', __name__)

TRACKS = ('academic', 'general')

# endpoint key -> (title, meta description)
PAGES = {
    'home': (
        'ScoreMate: Free IELTS Practice Tests and AI Band Scores',
        'Practise IELTS Reading, Listening, Writing and Speaking. Full Cambridge tests, '
        'examiner-style AI feedback on your writing and speaking, and a dashboard that tracks your band.'),
    'reading-academic': (
        'Free IELTS Academic Reading Practice Tests · ScoreMate',
        'Full IELTS Academic Reading tests from the Cambridge IELTS books. Timed like the exam, '
        'marked instantly, with answer review and a band score.'),
    'reading-general': (
        'Free IELTS General Training Reading Practice Tests · ScoreMate',
        'Full IELTS General Training Reading tests, timed like the exam and marked instantly '
        'with answer review and a band score.'),
    'listening': (
        'Free IELTS Listening Practice Tests with Audio · ScoreMate',
        'Full IELTS Listening tests from the Cambridge IELTS books with real recordings, '
        '40 questions and a band score. The same test for Academic and General Training.'),
    'writing-academic': (
        'IELTS Academic Writing Practice with AI Band Scores · ScoreMate',
        'Practise IELTS Academic Writing Task 1 reports and Task 2 essays, with Cambridge test '
        'questions and a band score on all four criteria.'),
    'writing-general': (
        'IELTS General Training Writing Practice: Letters and Essays · ScoreMate',
        'Practise IELTS General Training Writing Task 1 letters and Task 2 essays and get a band '
        'score on all four criteria.'),
    'speaking': (
        'IELTS Speaking Practice: Parts 1, 2 and 3 with AI Band Scores · ScoreMate',
        'Record your answers to IELTS Speaking Parts 1, 2 and 3 and get scores for fluency, '
        'vocabulary, grammar and pronunciation.'),
    'tools': (
        'Free IELTS Tools: Band Score Calculator and Model Answers · ScoreMate',
        'Free IELTS tools: a band score calculator, band 9 model essays, reports and letters, '
        'and AI checkers for your writing and speaking.'),
    'band-score-calculator': (
        'IELTS Band Score Calculator: Overall, Reading and Listening · ScoreMate',
        'Work out your overall IELTS band, or turn correct Reading and Listening answers into a '
        'band score for Academic and General Training.'),
    'essay-generator': (
        'IELTS Writing Task 2 Essay Generator: Band 9 Model Essays · ScoreMate',
        'Get a band 9 model essay for any IELTS Writing Task 2 question, with the number of body '
        'paragraphs you choose.'),
    'report-generator': (
        'IELTS Academic Writing Task 1 Report Generator · ScoreMate',
        'Get a band 9 model report for any IELTS Academic Writing Task 1 chart, graph, table, map '
        'or process. Upload the chart for a report on its data.'),
    'letter-generator': (
        'IELTS General Training Writing Task 1 Letter Generator · ScoreMate',
        'Get a band 9 model letter for any IELTS General Training Writing Task 1 situation, in '
        'the right tone.'),
}


def render_page(template, key, active_page='practice', **context):
    """A page on templates/base.html with its title and description from PAGES."""
    title, description = PAGES[key]
    return render_template(template, meta={'title': title, 'description': description},
                           active_page=active_page, **context)


def _track(track, endpoint):
    """The track of a /reading/<track> or /writing/<track> URL; Academic redirects to the bare URL."""
    if track not in TRACKS:
        abort(404)
    if track == 'academic':
        return redirect(url_for(endpoint), code=301)
    return None


@site_pages_bp.route('/reading')
@site_pages_bp.route('/reading/<track>')
def reading(track=None):
    if track and (resp := _track(track, 'site_pages.reading')):
        return resp
    track = track or 'academic'
    return render_page('pages/reading.html', f'reading-{track}', track=track, groups=reading_list(track))


@site_pages_bp.route('/listening')
def listening():
    return render_page('pages/listening.html', 'listening', groups=listening_list())


@site_pages_bp.route('/writing')
@site_pages_bp.route('/writing/<track>')
def writing(track=None):
    if track and (resp := _track(track, 'site_pages.writing')):
        return resp
    track = track or 'academic'
    return render_page('pages/writing.html', f'writing-{track}', track=track,
                       groups=writing_list() if track == 'academic' else [])


@site_pages_bp.route('/speaking')
def speaking():
    return render_page('pages/speaking.html', 'speaking', groups=speaking_list())


@site_pages_bp.route('/tools')
def tools():
    return render_page('pages/tools.html', 'tools', active_page='tools')


@site_pages_bp.route('/tools/band-score-calculator')
def band_score_calculator():
    return render_page('pages/band_calculator.html', 'band-score-calculator', active_page='tools')


@site_pages_bp.route('/tools/writing-task-2-essay-generator')
def essay_generator():
    return render_page('pages/essay_generator.html', 'essay-generator', active_page='tools')


@site_pages_bp.route('/tools/writing-task-1-report-generator')
def report_generator():
    return render_page('pages/task1_generator.html', 'report-generator', active_page='tools', kind='academic')


@site_pages_bp.route('/tools/writing-task-1-letter-generator')
def letter_generator():
    return render_page('pages/task1_generator.html', 'letter-generator', active_page='tools', kind='general')


# ── Search engines ────────────────────────────────────────────────────────────
# The public pages, for /sitemap.xml. Test pages (/test/*) stay out: they show
# Cambridge test content and carry noindex (app.py, _noindex).
SITEMAP_ENDPOINTS = [
    ('index', {}),
    ('site_pages.reading', {}), ('site_pages.reading', {'track': 'general'}),
    ('site_pages.listening', {}),
    ('site_pages.writing', {}), ('site_pages.writing', {'track': 'general'}),
    ('site_pages.speaking', {}),
    ('site_pages.tools', {}),
    ('site_pages.band_score_calculator', {}),
    ('site_pages.essay_generator', {}),
    ('site_pages.report_generator', {}),
    ('site_pages.letter_generator', {}),
]


def _site_root():
    """The public address (SITE_URL in .env), else the address this request came to."""
    return current_app.config.get('SITE_URL') or request.url_root.rstrip('/')


@site_pages_bp.route('/sitemap.xml')
def sitemap():
    root = _site_root()
    urls = [root + url_for(endpoint, **args) for endpoint, args in SITEMAP_ENDPOINTS]
    body = render_template('sitemap.xml', urls=urls)
    return Response(body, mimetype='application/xml')


@site_pages_bp.route('/robots.txt')
def robots():
    # /dashboard, /auth and /test/* are not blocked here: they send noindex instead,
    # which search engines can only see on a page they are allowed to fetch.
    lines = [
        'User-agent: *',
        'Disallow: /admin',
        'Disallow: /api/',
        '',
        f'Sitemap: {_site_root()}{url_for("site_pages.sitemap")}',
        '',
    ]
    return Response('\n'.join(lines), mimetype='text/plain')
