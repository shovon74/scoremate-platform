"""
Minimal additive schema migration for SQLite.

db.create_all() creates missing tables but never adds columns to existing ones.
ensure_columns() adds any column listed in REQUIRED_COLUMNS that an existing
table lacks. It only ever adds columns, so it is safe to run on every startup.
"""
from sqlalchemy import inspect, text

# table -> [(column name, SQL type + default)]
REQUIRED_COLUMNS = {
    'listening_attempt': [
        ('mode',          "VARCHAR(10) DEFAULT 'practice'"),
        ('restart_count', 'INTEGER DEFAULT 0'),
        ('results_json',  'JSON'),
    ],
    'evaluation_results': [
        ('test_slug',     'VARCHAR(200)'),
    ],
    # Filter metadata (utils/test_meta.py), filled in by refresh_all() at startup
    'reading_test': [
        ('provider',       'VARCHAR(40)'),
        ('book',           'INTEGER'),
        ('test_number',    'INTEGER'),
        ('question_types', 'JSON'),
    ],
    'listening_test': [
        ('provider',       'VARCHAR(40)'),
        ('book',           'INTEGER'),
        ('test_number',    'INTEGER'),
        ('question_types', 'JSON'),
    ],
    'writing_test': [
        ('provider',       'VARCHAR(40)'),
        ('question_types', 'JSON'),
    ],
    'speaking_test': [
        ('provider',       'VARCHAR(40)'),
        ('question_types', 'JSON'),
    ],
}


def ensure_columns(db):
    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    added = []
    for table, columns in REQUIRED_COLUMNS.items():
        if table not in existing_tables:
            continue  # create_all() builds it with every column
        have = {c['name'] for c in inspector.get_columns(table)}
        for name, ddl in columns:
            if name not in have:
                db.session.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {ddl}'))
                added.append(f'{table}.{name}')
    if added:
        db.session.commit()
    return added


def fix_listening_titles(db):
    """Drop the track word from Listening titles.

    Both tracks take the same Listening test, so "Cambridge IELTS 21 Academic
    Listening Test 1" becomes "Cambridge IELTS 21 Listening Test 1". Slugs stay
    as they are, so links and saved drafts keep working. Safe on every startup.
    """
    inspector = inspect(db.engine)
    if 'listening_test' not in inspector.get_table_names():
        return 0
    result = db.session.execute(text(
        "UPDATE listening_test SET title = REPLACE(title, ' Academic Listening ', ' Listening ') "
        "WHERE title LIKE '% Academic Listening %'"))
    db.session.commit()
    return result.rowcount
