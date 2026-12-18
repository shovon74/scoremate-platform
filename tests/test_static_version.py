"""Cache busting: url_for('static') adds ?v=<mtime>, so changed CSS and JS are fetched again."""
import os
import re

from tests.test_results import app  # noqa: F401  (shared fixture)


def test_static_urls_carry_the_file_version(app):  # noqa: F811
    from flask import url_for
    with app.test_request_context():
        mtime = int(os.stat(os.path.join(app.static_folder, 'js/test_lists.js')).st_mtime)
        assert url_for('static', filename='js/test_lists.js') == f'/static/js/test_lists.js?v={mtime}'
        assert url_for('static', filename='no/such/file.js') == '/static/no/such/file.js'

    html = app.test_client().get('/').get_data(as_text=True)
    assert re.search(r'/static/js/test_lists\.js\?v=\d+', html)
    assert app.test_client().get(f'/static/js/test_lists.js?v={mtime}').status_code == 200
