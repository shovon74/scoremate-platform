"""The signed-in student's own results, for the Reading and Listening test lists."""
from flask_login import current_user


def _iso(dt):
    return dt.isoformat() + 'Z' if dt else None


def latest_attempts_by_test(attempt_model, test_ids):
    """Return {test_id: {...}} with the student's latest attempt on each test.

    Guests and an empty list give {}. Each value holds the latest band, raw
    score and date, plus the number of attempts on that test.
    """
    if not test_ids or not current_user.is_authenticated:
        return {}

    attempts = (attempt_model.query
                .filter(attempt_model.user_id == current_user.id,
                        attempt_model.test_id.in_(test_ids))
                .order_by(attempt_model.completed_at.desc())
                .all())

    mine = {}
    for a in attempts:
        entry = mine.get(a.test_id)
        if entry is None:
            mine[a.test_id] = {
                'attempts':      1,
                'band_score':    a.band_score,
                'score':         a.score,
                'completed_iso': _iso(a.completed_at),
            }
        else:
            entry['attempts'] += 1
    return mine
