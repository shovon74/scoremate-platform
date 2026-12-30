"""Provider and track chosen in the Reading and Listening builders (admin save routes)."""
from tests.test_results import app  # noqa: F401  (shared fixture)
from tests.test_speaking_bank import _login, admin  # noqa: F401

JSON = {'parts': [{'question_groups': [{'type': 'tfng'}]}]}


def _client(app, admin):  # noqa: F811
    client = app.test_client()
    _login(client, admin)
    return client


def test_reading_saves_the_chosen_provider_and_track(app, admin):  # noqa: F811
    from models.reading import ReadingTest
    client = _client(app, admin)
    r = client.post('/admin/reading/save', json={
        'title': 'Own test', 'slug': 'own-reading', 'provider': 'scoremate', 'category': 'general',
        'test_json': JSON})
    assert r.status_code == 201, r.get_json()
    test_id = r.get_json()['test_id']
    r = client.put(f'/admin/reading/{test_id}', json={'title': 'Own test 2', 'test_json': JSON})
    assert r.status_code == 200, r.get_json()
    with app.app_context():
        t = ReadingTest.query.filter_by(slug='own-reading').one()
        assert (t.provider, t.category) == ('scoremate', 'general')


def test_reading_rejects_an_unknown_provider_or_track(app, admin):  # noqa: F811
    client = _client(app, admin)
    r = client.post('/admin/reading/save', json={
        'title': 'T', 'slug': 'bad-provider', 'provider': 'nobody', 'category': 'academic', 'test_json': JSON})
    assert r.status_code == 400
    r = client.post('/admin/reading/save', json={
        'title': 'T', 'slug': 'bad-track', 'provider': 'cambridge', 'category': 'both', 'test_json': JSON})
    assert r.status_code == 400


def test_an_upload_without_provider_still_gets_it_from_the_book(app, admin):  # noqa: F811
    from models.reading import ReadingTest
    client = _client(app, admin)
    r = client.post('/admin/reading/save', json={
        'title': 'T', 'slug': 'cambridge-ielts-20-academic-reading-test-1', 'source_book': 'Cambridge IELTS 20',
        'category': 'academic', 'test_json': JSON})
    assert r.status_code == 201, r.get_json()
    with app.app_context():
        assert ReadingTest.query.filter_by(slug='cambridge-ielts-20-academic-reading-test-1').one().provider == 'cambridge'


def test_listening_saves_the_chosen_provider(app, admin):  # noqa: F811
    from models.listening import ListeningTest
    client = _client(app, admin)
    r = client.post('/admin/listening/save', json={
        'title': 'Own test', 'slug': 'own-listening', 'source_book': 'Cambridge IELTS 20',
        'provider': 'scoremate', 'test_json': JSON})
    assert r.status_code == 201, r.get_json()
    test_id = r.get_json()['test_id']
    assert client.put(f'/admin/listening/{test_id}', json={'provider': 'nobody'}).status_code == 400
    with app.app_context():
        assert ListeningTest.query.filter_by(slug='own-listening').one().provider == 'scoremate'


def test_builders_offer_the_provider_list(app, admin):  # noqa: F811
    client = _client(app, admin)
    for page in ('/admin/reading/create', '/admin/listening/create'):
        html = client.get(page).get_data(as_text=True)
        assert 'id="testProvider"' in html and 'value="scoremate"' in html, page
    assert 'Choose a track' in client.get('/admin/reading/create').get_data(as_text=True)
    assert 'id="testCategory"' not in client.get('/admin/listening/create').get_data(as_text=True)


def test_writing_and_speaking_api_take_a_provider(app, admin):  # noqa: F811
    import json
    from pathlib import Path
    from models.speaking import SpeakingTest
    from models.writing import WritingTest
    root = Path(__file__).resolve().parent.parent / 'scripts/jumpinto_scraper/output'
    client = _client(app, admin)
    for module, Model, folder, key in (('writing', WritingTest, 'scraped_writing', 'tasks'),
                                       ('speaking', SpeakingTest, 'scraped_speaking', 'parts')):
        d = json.loads(sorted((root / folder).glob('*.json'))[0].read_text(encoding='utf-8'))
        body = {'title': 'Own test', 'slug': f'own-{module}', 'source_book': 'Cambridge IELTS 21',
                'test_json': {key: d[key]}}
        assert client.post(f'/admin/{module}/save', json={**body, 'provider': 'nobody'}).status_code == 400
        r = client.post(f'/admin/{module}/save', json={**body, 'provider': 'scoremate'})
        assert r.status_code == 201, r.get_json()
        test_id = r.get_json()['test_id']
        assert client.put(f'/admin/{module}/{test_id}', json={'provider': 'nobody'}).status_code == 400
        assert client.put(f'/admin/{module}/{test_id}', json={'title': 'Edited'}).status_code == 200
        with app.app_context():
            assert Model.query.filter_by(slug=f'own-{module}').one().provider == 'scoremate'


def test_sidebar_links_writing_and_speaking_to_a_still_being_built_page(app, admin):  # noqa: F811
    client = _client(app, admin)
    for module in ('writing', 'speaking'):
        r = client.get(f'/admin/{module}/list')
        assert r.status_code == 200
        html = r.get_data(as_text=True)
        assert 'Still being built' in html
        assert f'href="/admin/{module}/list"' in html  # the sidebar link
