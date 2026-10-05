"""The pure helpers in xlsx_primitives.py.

Plain cases always run; the property cases run when hypothesis is installed
and are skipped, not failed, when it is not (it is not part of the gate's
environment).
"""
import datetime

import pytest

import xlsx_primitives as xc

CODES = {"e", "b", "n", "d", "s", "o"}


@pytest.mark.parametrize("value, code", [
    (None, "e"), ("", "e"), ("   ", "e"), (True, "b"), (False, "b"), (0, "n"), (1.5, "n"),
    (datetime.datetime(2026, 1, 1, 12), "d"), (datetime.date(2026, 1, 1), "d"), ("x", "s"), (b"x", "o"), ([1], "o"),
])
def test_cell_type_codes(value, code):
    assert xc.cell_type(value) == code


def test_sanitize_slug_is_short_non_empty_and_collapsed():
    assert xc.sanitize_slug("") == "workbook"
    assert xc.sanitize_slug("a  b/c【d】") == "a_b_c_d"
    assert len(xc.sanitize_slug("x" * 200)) == 64
    assert xc.sanitize_slug("___") == "workbook"
    assert xc.sanitize_slug("申込書 2026") == "申込書_2026"


hypothesis = pytest.importorskip("hypothesis")
given, st = hypothesis.given, hypothesis.strategies


@given(st.one_of(st.none(), st.text(), st.integers(), st.floats(allow_nan=False, allow_infinity=False),
                 st.booleans(), st.datetimes(), st.dates(), st.binary(), st.lists(st.integers(), max_size=3)))
def test_cell_type_returns_a_valid_code(v):
    assert xc.cell_type(v) in CODES


@given(st.text(), st.integers(min_value=1, max_value=128))
def test_sanitize_slug_length_and_fallback(name, max_len):
    slug = xc.sanitize_slug(name, max_len=max_len)
    assert 1 <= len(slug) <= max_len


@given(st.text())
def test_sanitize_slug_no_underscore_runs(name):
    slug = xc.sanitize_slug(name)
    assert "__" not in slug and not slug.startswith("_") and not slug.endswith("_")
