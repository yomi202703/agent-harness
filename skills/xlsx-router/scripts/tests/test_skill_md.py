"""xlsx-router is script-owned: xlsx_artifact.sh refuses and reports, the
manifest carries the verdict, docs/artifact.md holds the notation, and
SKILL.md keeps the caller's choices (sweep row of 2026-10-05).
"""
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
TEXT = (SKILL / "SKILL.md").read_text(encoding="utf-8")


def test_skill_md_is_small_and_names_the_entry_point_and_the_docs():
    assert len(TEXT.encode()) <= 3072
    assert "scripts/xlsx_artifact.sh" in TEXT
    for doc in ("docs/artifact.md", "docs/multi_sheet.md", "docs/p6_visual.md"):
        assert doc in TEXT, doc
        assert (SKILL / doc).is_file(), doc


def test_skill_md_restates_no_script_fact():
    assert re.search(r"[Ee]xit\s+\d|exit is non-zero", TEXT) is None, "exit codes belong to the header and NEXT"
    assert "NEXT:" not in TEXT.replace("`NEXT`", "")
    for fact in ("data-serial", "data-nfkc", "data-cf", "sha1", "20000", "20 000", "cellIs", "EMF", "rowspan"):
        assert fact not in TEXT, f"{fact}: notation belongs to docs/artifact.md"


def test_the_notation_doc_carries_what_left_skill_md():
    doc = (SKILL / "docs" / "artifact.md").read_text(encoding="utf-8")
    for fact in ("data-f", "data-nfkc", "data-serial", "data-cf", "〔図形:", "〔コメント:", "sidecar.json",
                 ".meta.json", "cellIs", "duplicateValues", "27-36", "EMF", "xlsx_to_html.py"):
        assert fact in doc, fact
