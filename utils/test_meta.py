"""
Filter metadata on every test row: provider, book, test_number, question_types.

They are worked out from the row itself each time it is saved (SQLAlchemy
events), so they never drift from the test:
  - provider        kept when it is one of utils/providers.py (an admin chose it);
                    otherwise from source_book ("Cambridge IELTS 21" -> "cambridge")
  - book, test_number  kept when given, otherwise read from the slug
  - question_types  from test_json, see utils/question_types.py

refresh_all() fills in rows saved before these columns existed, and rows whose
types changed because the lists changed. It runs at startup.
"""
from sqlalchemy import event

from utils.providers import PROVIDERS, book_and_test, provider_for
from utils.question_types import question_types

_MODELS = {}  # module -> model class


def fill_meta(test, module):
    """Set the metadata fields on a test row. Returns True if anything changed."""
    want = {'question_types': question_types(module, test.test_json)}
    if test.provider not in PROVIDERS:
        want['provider'] = provider_for(test.source_book)
    book, number = book_and_test(test.slug)
    if test.book is None and book is not None:
        want['book'] = book
    if test.test_number is None and number is not None:
        want['test_number'] = number
    changed = False
    for field, value in want.items():
        if getattr(test, field) != value:
            setattr(test, field, value)
            changed = True
    return changed


def attach(model, module):
    """Keep a test model's metadata up to date on every insert and update."""
    _MODELS[module] = model

    def _fill(mapper, connection, target):
        fill_meta(target, module)

    event.listen(model, 'before_insert', _fill)
    event.listen(model, 'before_update', _fill)


def refresh_all(db):
    """Fill in or correct the metadata of every saved test. Returns the number of rows changed."""
    changed = 0
    for module, model in _MODELS.items():
        for test in model.query.all():
            if fill_meta(test, module):
                changed += 1
    if changed:
        db.session.commit()
    return changed
