"""Reading raw score to band: standard tables, and agreement with the calculator."""
import re
from pathlib import Path

import pytest

from blueprints.reading.reading_api import raw_to_band

MAIN_JS = Path(__file__).resolve().parent.parent / 'static' / 'js' / 'calculators.js'


@pytest.mark.parametrize('raw, band', [
    (0, 0.0), (4, 2.5), (5, 3.0), (10, 4.0), (15, 5.0), (19, 5.5), (22, 5.5),
    (23, 6.0), (26, 6.0), (27, 6.5), (29, 6.5), (30, 7.0), (32, 7.0),
    (33, 7.5), (35, 8.0), (37, 8.5), (39, 9.0), (40, 9.0),
])
def test_academic(raw, band):
    assert raw_to_band(raw, 'academic') == band


@pytest.mark.parametrize('raw, band', [
    (0, 0.0), (8, 2.5), (9, 3.0), (15, 4.0), (23, 5.0), (27, 5.5), (30, 6.0),
    (32, 6.5), (34, 7.0), (36, 7.5), (37, 8.0), (39, 8.5), (40, 9.0),
])
def test_general_training(raw, band):
    assert raw_to_band(raw, 'general') == band


def test_missing_category_uses_academic():
    assert raw_to_band(29, None) == raw_to_band(29, 'academic') == 6.5


def _js_table(js, branch):
    """Read the `if (raw >= N) return B;` rows of one mapRawToBand branch."""
    start = js.index(branch)
    body = js[start:js.index('return 2.5;', start)]
    return [(int(n), float(b)) for n, b in re.findall(r'raw >= (\d+)\) return (\d+(?:\.\d+)?)', body)]


@pytest.mark.parametrize('category, branch', [
    ('academic', "module === 'reading' && type === 'academic'"),
    ('general', "module === 'reading' && type === 'general'"),
])
def test_calculator_agrees_with_test_scoring(category, branch):
    rows = _js_table(MAIN_JS.read_text(encoding='utf-8'), branch)
    assert rows, 'calculator table not found in calculators.js'
    for raw in range(0, 41):
        js_band = 0.0 if raw <= 0 else next((b for n, b in rows if raw >= n), 2.5)
        assert raw_to_band(raw, category) == js_band, raw
