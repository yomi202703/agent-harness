"""Deterministic golden regression for the secondary converter xlsx_to_html.py.

The converter is deterministic, so a fingerprint per sheet guards its output:
faithfulness (must be 100%), rowspan/colspan count, <tr> count, and a short
sha256 of the HTML. The goldens were carried over from the untracked
_dev/tests/test_html_regression/*.yml on 2026-10-05; the two private-corpus
sheets were dropped because their workbooks are not synthetic.

On an intentional converter change, replace the GOLDEN entry the failing
assertion prints and say so in the commit.
"""
import hashlib
import re

import openpyxl
import pytest

import xlsx_to_html as X

# Sheets above this cell budget route to the SQLite path, so the HTML golden
# covers HTML-path sheets only. Mirrors X.HUGE_CELL_BUDGET's role.
HTML_PATH_CELL_BUDGET = 20_000

GOLDEN = {
    "db_small": {"orders": {"faithful": "105/105", "spans": 0, "tr": 21, "sha256_16": "d50295ce721c8865"}},
    "db_large": {"log": {"faithful": "5010/5010", "spans": 0, "tr": 501, "sha256_16": "4db3b71b1c252477"}},
    "structured_small": {"チェックシート": {"faithful": "90/90", "spans": 4, "tr": 30,
                                       "sha256_16": "06d3f08d12e77d20"}},
    "structured_large": {"大規模ルール": {"faithful": "613/613", "spans": 8, "tr": 203,
                                      "sha256_16": "abec88e20a3ff13f"}},
    "multi_sheet": {
        "basic_info": {"faithful": "33/33", "spans": 0, "tr": 11, "sha256_16": "079dae0cf9a593a1"},
        "master_table": {"faithful": "6003/6003", "spans": 0, "tr": 2001, "sha256_16": "bc6e800f3f580aec"},
        "rules_sheet": {"faithful": "41/41", "spans": 2, "tr": 20, "sha256_16": "0e29e2e0bd0f2d81"},
    },
    "huge": {"big_data": {"skipped": "huge: SQLite path"}},
}


def fingerprint(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    out = {}
    for sn in wb.sheetnames:
        ws = wb[sn]
        if ws.max_row * ws.max_column > HTML_PATH_CELL_BUDGET:
            out[sn] = {"skipped": "huge: SQLite path"}
            continue
        anno = X._drawing_annotations(path, sn)
        html = X.sheet_to_html(ws, anno)
        present, total, _ = X.verify_faithful(ws, html)
        out[sn] = {
            "faithful": f"{present}/{total}",
            "spans": len(re.findall(r"(?:rowspan|colspan)=", html)),
            "tr": html.count("<tr>"),
            "sha256_16": hashlib.sha256(html.encode("utf-8")).hexdigest()[:16],
        }
    wb.close()
    return out


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_html_faithful_and_deterministic(corpus, name):
    fp = fingerprint(corpus[name])
    for sn, d in fp.items():
        if "faithful" in d:
            present, total = d["faithful"].split("/")
            assert present == total, f"{name}/{sn}: not 100% faithful ({d['faithful']})"
    assert fp == GOLDEN[name], f"{name}: converter output drifted; new fingerprint {fp!r}"


def test_the_budget_matches_the_converters_own():
    assert X.HUGE_CELL_BUDGET == HTML_PATH_CELL_BUDGET
