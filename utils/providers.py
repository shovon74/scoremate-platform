"""
The test providers (the book series a test comes from), for filters and checks.

A provider is the publisher's series, such as Cambridge IELTS, or ScoreMate
for tests we write ourselves. It is not the site a test was scraped from:
Jumpinto and Engnovate are sources, and both gave us Cambridge tests.

An admin picks the provider when making a test by hand; that choice is kept.
A test saved without one (the scrapers) gets it from `source_book`.

A small list in code is enough while only we add providers. Add an entry here
before importing tests from a new series; the audit reports tests whose
provider is not listed.
"""
import re

# key -> name, description, and the start of `source_book` ("Cambridge IELTS 21")
PROVIDERS = {
    'cambridge': {
        'name': 'Cambridge IELTS',
        'description': 'Past exam papers from the official Cambridge IELTS books, the closest '
                       'practice to the real test.',
        'series': 'Cambridge IELTS',
    },
    'scoremate': {
        'name': 'ScoreMate',
        'description': 'Practice tests written by the ScoreMate team.',
        'series': 'ScoreMate',
    },
}


def provider_for(source_book):
    """The provider key for a source book name ("Cambridge IELTS 21" -> "cambridge"), or None."""
    name = (source_book or '').strip().lower()
    for key, p in PROVIDERS.items():
        if name.startswith(p['series'].lower()):
            return key
    return None


TRACKS = ('academic', 'general')


def meta_error(data, track=False):
    """Check the provider (and, for Reading and Writing, the track) of an admin save request.

    Both are optional in the request, so the scrapers' uploads keep working: a missing provider
    is filled in from source_book on save. A value that is sent must be valid. Returns the error
    message, or None.
    """
    if data.get('provider') and data['provider'] not in PROVIDERS:
        return f"Unknown provider {data['provider']!r}"
    if track and 'category' in data and data['category'] not in TRACKS:
        return f"Track must be one of {', '.join(TRACKS)}"
    return None


_SLUG = re.compile(r'-(\d+)-(?:[a-z]+-)*test-(\d+)$')


def book_and_test(slug):
    """(book, test number) from a slug such as "cambridge-ielts-21-academic-reading-test-3", or (None, None)."""
    m = _SLUG.search(slug or '')
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)
