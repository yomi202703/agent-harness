"""Cell-comment extraction tests (xlsx_comments.py).

Fixtures are built in memory (openpyxl plus a little OOXML injection), so the
comment parser is guarded by synthetic data only. Covers: legacy comments, threaded comments with person
resolution + thread order, and threaded-wins-over-legacy dedup.
"""
import zipfile
from pathlib import Path

import openpyxl
from openpyxl.comments import Comment

import xlsx_comments as C

_TC = "http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomment"


def _legacy_wb(path: Path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "確認"
    ws["A1"] = "契約者名"
    ws["B2"] = 1000000
    ws["A1"].comment = Comment("ヘッダー行", "作成者")
    ws["B2"].comment = Comment("この金額は要確認です", "レビュー担当")
    wb.save(path)


def _inject_threaded(base: Path, out: Path):
    """Add a 2-post thread on B2 + a persons part, shadowing B2's legacy comment."""
    threaded = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<ThreadedComments xmlns="{_TC}">'
        f'<threadedComment ref="B2" dT="2026-07-06T00:00:00" personId="{{P1}}" id="{{100}}">'
        f'<text>この金額は要確認です</text></threadedComment>'
        f'<threadedComment ref="B2" dT="2026-07-06T01:00:00" personId="{{P2}}" id="{{101}}" parentId="{{100}}">'
        f'<text>確認しました</text></threadedComment>'
        f'</ThreadedComments>'
    )
    persons = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<personList xmlns="{_TC}">'
        f'<person displayName="田中花子" id="{{P1}}"/>'
        f'<person displayName="佐藤次郎" id="{{P2}}"/>'
        f'</personList>'
    )
    rels_name = "xl/worksheets/_rels/sheet1.xml.rels"
    with zipfile.ZipFile(base) as zin:
        rels = zin.read(rels_name).decode()
        new_rel = ('<Relationship Id="rIdTC1" '
                   'Type="http://schemas.microsoft.com/office/2017/10/relationships/threadedComment" '
                   'Target="../threadedComments/threadedComment1.xml"/>')
        rels = rels.replace("</Relationships>", new_rel + "</Relationships>")
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == rels_name:
                    continue
                zout.writestr(item, zin.read(item.filename))
            zout.writestr(rels_name, rels)
            zout.writestr("xl/threadedComments/threadedComment1.xml", threaded)
            zout.writestr("xl/persons/person.xml", persons)


def test_legacy_comments(tmp_path):
    p = tmp_path / "legacy.xlsx"
    _legacy_wb(p)
    got = C.extract(p)
    assert got == {"確認": {
        (1, 1): ["作成者: ヘッダー行"],
        (2, 2): ["レビュー担当: この金額は要確認です"],
    }}


def test_threaded_wins_and_thread_order(tmp_path):
    base = tmp_path / "base.xlsx"
    _legacy_wb(base)
    thr = tmp_path / "threaded.xlsx"
    _inject_threaded(base, thr)
    got = C.extract(thr)["確認"]
    # A1 stays legacy-only; B2's legacy shadow is dropped in favor of the thread,
    # authors resolve via persons, and the thread keeps document (root→reply) order.
    assert got[(1, 1)] == ["作成者: ヘッダー行"]
    assert got[(2, 2)] == ["田中花子: この金額は要確認です", "佐藤次郎: 確認しました"]


def test_no_comments_is_empty(tmp_path):
    p = tmp_path / "plain.xlsx"
    wb = openpyxl.Workbook()
    wb.active["A1"] = "x"
    wb.save(p)
    assert C.extract(p) == {}
