"""Recalculate saved Reading bands with the corrected tables.

Before December 2026 the Reading test used a band table that gave bands up
to a full band too high (29/40 gave 7.5 instead of 6.5), and ignored the
General Training table. This recomputes band_score from each attempt's
saved raw score and its test's category.

Dry run by default: prints what would change and writes nothing.

    python scripts/recalc_reading_bands.py            # show changes
    python scripts/recalc_reading_bands.py --apply    # save them

Uses DATABASE_URL like the app. Back up the database before --apply.
"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from blueprints.reading.reading_api import raw_to_band  # noqa: E402
from models import db  # noqa: E402
from models.reading import ReadingAttempt  # noqa: E402


def main(apply):
    app = create_app()
    with app.app_context():
        attempts = ReadingAttempt.query.all()
        changes = Counter()
        changed = 0
        for a in attempts:
            if a.score is None:
                continue
            category = a.test.category if a.test else 'academic'
            new = raw_to_band(a.score, category)
            if a.band_score != new:
                changes[(a.score, category, a.band_score, new)] += 1
                changed += 1
                if apply:
                    a.band_score = new

        print(f'{len(attempts)} Reading attempts, {changed} with a different band.')
        for (score, category, old, new), n in sorted(changes.items()):
            print(f'  {score:>2}/40 {category:<8} {old} -> {new}   ({n} attempt{"s" if n != 1 else ""})')

        if apply and changed:
            db.session.commit()
            print('Saved.')
        elif changed:
            print('Dry run: nothing saved. Run with --apply to save.')


if __name__ == '__main__':
    main('--apply' in sys.argv[1:])
