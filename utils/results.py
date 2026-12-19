"""
Saving Writing and Speaking band scores to EvaluationResult.

The evaluate endpoints work for guests too, so a result is saved only for a
signed-in user. A failed save is logged and rolled back; it never changes
the API response the student sees.

A Writing task or a Speaking part from the bank also saves the test's slug
(writing_test_slug, speaking_test_slug), so the dashboard and the test list can
show which test it was.
"""
import logging
import math
import re

from flask_login import current_user

from models import db
from models.user import EvaluationResult

log = logging.getLogger(__name__)

WRITING_MODULES = {'task1_academic', 'task1_general', 'task2'}
SPEAKING_MODULES = {'speaking_part1', 'speaking_part2', 'speaking_part3'}

# The writing prompts ask Gemini for "**Overall Band Score: X.X**".
# Allow for small format drift: missing bold, "Band: 6", "band score - 6.5".
_OVERALL_RE = re.compile(
    r'overall\s+band(?:\s+score)?\s*\**\s*[:\-–]?\s*\**\s*(\d(?:\.\d+)?)',
    re.IGNORECASE,
)


def valid_band(value):
    """Return value as a band from 0 to 9 in half steps, or None.

    Values between half bands are rounded the IELTS way: x.25 and x.75
    round up (6.25 -> 6.5, 6.75 -> 7.0).
    """
    try:
        band = float(value)
    except (TypeError, ValueError):
        return None
    if band != band or not 0 <= band <= 9:  # NaN or out of range
        return None
    return math.floor(band * 2 + 0.5) / 2


def parse_overall_band(feedback):
    """Pull the overall band out of writing feedback text, or None."""
    if not isinstance(feedback, str):
        return None
    match = _OVERALL_RE.search(feedback)
    return valid_band(match.group(1)) if match else None


def writing_test_slug(value):
    """The slug of a published Writing bank test, or None for anything else."""
    from models.writing import WritingTest
    if not isinstance(value, str) or not value.strip():
        return None
    test = WritingTest.query.filter_by(slug=value.strip(), is_published=True).first()
    return test.slug if test else None


def speaking_test_slug(value):
    """The slug of a published Speaking bank test, or None for anything else."""
    from models.speaking import SpeakingTest
    if not isinstance(value, str) or not value.strip():
        return None
    test = SpeakingTest.query.filter_by(slug=value.strip(), is_published=True).first()
    return test.slug if test else None


def record_result(module, band, test_slug=None):
    """Save one band for the signed-in user. Returns True when saved."""
    if module not in WRITING_MODULES | SPEAKING_MODULES:
        return False
    band = valid_band(band)
    if band is None or not current_user.is_authenticated:
        return False
    try:
        db.session.add(EvaluationResult(
            user_id=current_user.id, module=module, band_score=band,
            test_slug=test_slug,
        ))
        db.session.commit()
        return True
    except Exception:
        db.session.rollback()
        log.exception('Could not save %s result', module)
        return False
