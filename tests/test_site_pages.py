"""Public pages on real paths (blueprints/pages/site.py): routes, one address per page, SEO head."""
import re

import pytest

from tests.test_results import app  # noqa: F401  (shared fixture)

PAGES = {
    '/reading': 'IELTS Academic Reading',
    '/reading/general': 'IELTS General Training Reading',
    '/listening': 'IELTS Listening',
    '/writing': 'IELTS Academic Writing',
    '/writing/general': 'IELTS General Training Writing',
    '/speaking': 'IELTS Speaking',
    '/tools': 'IELTS Tools',
    '/tools/band-score-calculator': 'Band Score Calculator',
    '/tools/writing-task-2-essay-generator': 'Task 2 Essay Generator',
    '/tools/writing-task-1-report-generator': 'Task 1 Report Generator',
    '/tools/writing-task-1-letter-generator': 'Task 1 Letter Generator',
}


@pytest.mark.parametrize('path, words', PAGES.items())
def test_page_has_its_own_seo_head(app, path, words):  # noqa: F811
    r = app.test_client().get(path)
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    title = re.search(r'<title>(.*?)</title>', html).group(1)
    assert words in title and title.endswith('· ScoreMate')
    assert re.search(r'<meta name="description" content="[^"]{60,}">', html)
    assert f'<link rel="canonical" href="http://localhost{path}">' in html
    assert f'<meta property="og:url" content="http://localhost{path}">' in html
    assert len(re.findall(r'<h1\b', html)) == 1


def test_titles_are_unique(app):  # noqa: F811
    client = app.test_client()
    titles = [re.search(r'<title>(.*?)</title>', client.get(p).get_data(as_text=True)).group(1) for p in PAGES]
    assert len(set(titles)) == len(titles)


@pytest.mark.parametrize('path, target', [
    ('/reading/academic', '/reading'), ('/writing/academic', '/writing'),
    ('/reading/', '/reading'), ('/tools/', '/tools'), ('/writing/general/', '/writing/general'),
    ('/tools/band-score-calculator/?x=1', '/tools/band-score-calculator?x=1'),
])
def test_one_address_per_page(app, path, target):  # noqa: F811
    r = app.test_client().get(path)
    assert r.status_code == 301 and r.headers['Location'] == target


def test_unknown_track_and_slash_routes(app):  # noqa: F811
    client = app.test_client()
    assert client.get('/reading/foo').status_code == 404
    assert client.get('/writing/foo').status_code == 404
    # Routes that end in a slash are left alone (no redirect loop)
    assert client.get('/admin/listening/').status_code in (302, 401)
    assert client.get('/admin/listening').status_code == 308


def test_site_url_sets_canonical(app):  # noqa: F811
    app.config['SITE_URL'] = 'https://scoremate.example'
    html = app.test_client().get('/listening').get_data(as_text=True)
    assert '<link rel="canonical" href="https://scoremate.example/listening">' in html


def test_reading_page_names_its_track(app):  # noqa: F811
    client = app.test_client()
    html = client.get('/reading/general').get_data(as_text=True)
    assert 'data-track="general">' in html
    assert re.search(r'href="/reading/general" class="sm-segmented__btn is-active" data-track="general" aria-current="page"', html)
    assert 'id="generalHubSection"' not in client.get('/writing').get_data(as_text=True)
    assert 'id="generalHubSection"' in client.get('/writing/general').get_data(as_text=True)


def test_tools_pages_light_the_tools_link(app):  # noqa: F811
    client = app.test_client()
    assert 'data-active-page="tools"' in client.get('/tools/writing-task-1-letter-generator').get_data(as_text=True)
    html = client.get('/tools/writing-task-1-letter-generator').get_data(as_text=True)
    assert 'value="general"' in html and 'General Task 1 Generator' in html
    assert 'data-active-page="practice"' in client.get('/reading').get_data(as_text=True)


OLD_HASHES = ('reading_hub', 'listening', 'academic-hub', 'general-hub', 'speaking-hub', 'calculators',
              'task2_generator', 'task1_academic_generator', 'task1_general_generator', 'landing')


def test_no_page_links_to_an_old_hash_address(app):  # noqa: F811
    """Every link is a real path; old "/#..." addresses are only handled by the home page script."""
    from models import db
    from models.user import User
    with app.app_context():
        user = User(full_name='Link Check', email='links@example.test')
        user.set_password('not-a-real-password')
        db.session.add(user)
        db.session.commit()
        uid = user.id
    client = app.test_client()
    with client.session_transaction() as sess:
        sess['_user_id'] = str(uid)
    for path in ['/', *PAGES, '/dashboard', '/test/writing/task2', '/test/writing/task1/academic',
                 '/test/speaking/part1']:
        html = client.get(path).get_data(as_text=True)
        for name in OLD_HASHES:
            assert f'href="/#{name}"' not in html and f"'#{name}'" not in html, (path, name)


def test_home_page_links(app):  # noqa: F811
    html = app.test_client().get('/').get_data(as_text=True)
    assert '<title>ScoreMate: Free IELTS Practice Tests and AI Band Scores</title>' in html
    assert 'href="/writing" data-href-general="/writing/general" id="lpWritingCard"' in html
    assert 'href="/reading" data-href-general="/reading/general"' in html
    for path in ['/speaking', '/listening', '/tools/band-score-calculator', '/test/writing/task2']:
        assert f'href="{path}"' in html
    # Navbar
    assert 'href="/tools" class="sm-nav__link" data-nav="tools"' in html
    assert 'href="/tools/writing-task-2-essay-generator"' in html
    # Old "/#..." links are sent to their pages by the script
    assert '"academic-hub": "/writing"' in html and '"calculators": "/tools/band-score-calculator"' in html


def test_listening_page_has_no_track_toggle(app):
    """Both tracks take the same Listening test: no Academic / General toggle."""
    html = app.test_client().get('/listening').get_data(as_text=True)
    assert 'lhFilterTabs' not in html
    assert 'data-track=' not in html
    assert 'aria-label="Test type"' not in html


def test_listening_titles_lose_the_track_word(app):
    from models import db
    from models.listening import ListeningTest
    from utils.db_migrate import fix_listening_titles
    with app.app_context():
        db.session.add_all([
            ListeningTest(title='Cambridge IELTS 21 Academic Listening Test 1', slug='a',
                          category='academic', test_json={}),
            ListeningTest(title='My Academic words quiz', slug='b', category='academic', test_json={}),
        ])
        db.session.commit()
        assert fix_listening_titles(db) == 1
        assert fix_listening_titles(db) == 0  # safe to repeat
        titles = {t.slug: t.title for t in ListeningTest.query.all()}
    assert titles == {'a': 'Cambridge IELTS 21 Listening Test 1', 'b': 'My Academic words quiz'}
