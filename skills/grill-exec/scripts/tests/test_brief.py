"""Tests for the phase brief. No herdr, no model call, no network."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import brief  # noqa: E402
import phases  # noqa: E402
from test_phases import GOOD, write  # noqa: E402


def load(tmp_path: Path):
    return phases.load(write(tmp_path, GOOD))


def test_report_sentence_is_first_and_names_the_tmp_rename(tmp_path: Path) -> None:
    text = brief.render(load(tmp_path), 1, "/abs/report.md", "/abs/tree")
    first = text.splitlines()[0]
    assert first.startswith("Write your report to /abs/report.md")
    assert "/abs/report.md.tmp" in text
    assert "your only completion signal" in text


def test_brief_carries_the_frame_and_global_constraints(tmp_path: Path) -> None:
    text = brief.render(load(tmp_path), 1, "/abs/report.md", "/abs/tree")
    assert "何かを一つ作る。" in text
    assert "python3 だけを使う。" in text


def test_brief_carries_only_its_own_phase(tmp_path: Path) -> None:
    text = brief.render(load(tmp_path), 1, "/abs/report.md", "/abs/tree")
    assert "Phase 1: 土台" in text
    assert "Phase 2" not in text
    assert "a.main() -> None" not in text


def test_brief_never_carries_the_rejected_alternatives(tmp_path: Path) -> None:
    # A worker shown the corpses argues with the planner instead of running the
    # phase; grill-plan keeps that section for the human reader.
    text = brief.render(load(tmp_path), 1, "/abs/report.md", "/abs/tree")
    assert "Rejected alternatives" not in text
    assert "手で確かめる案" not in text


def test_brief_states_the_cwd_and_forbids_editing_the_plan(tmp_path: Path) -> None:
    text = brief.render(load(tmp_path), 2, "/abs/report.md", "/abs/tree")
    assert "/abs/tree" in text
    assert "読み取り専用" in text
    assert "commit はしないこと" in text


def test_relative_report_path_is_refused(tmp_path: Path) -> None:
    plan = write(tmp_path, GOOD)
    code = brief.main(
        ["render", "--plan", str(plan), "--phase", "1", "--report", "report.md", "--cwd", "/abs/tree"]
    )
    assert code == 2


def test_unknown_phase_is_two(tmp_path: Path) -> None:
    plan = write(tmp_path, GOOD)
    code = brief.main(
        ["render", "--plan", str(plan), "--phase", "9", "--report", "/abs/r.md", "--cwd", "/abs/tree"]
    )
    assert code == 2


def test_out_file_is_written(tmp_path: Path) -> None:
    plan = write(tmp_path, GOOD)
    out = tmp_path / "brief.txt"
    code = brief.main(
        [
            "render",
            "--plan", str(plan),
            "--phase", "1",
            "--report", "/abs/r.md",
            "--cwd", "/abs/tree",
            "--out", str(out),
        ]
    )
    assert code == 0
    assert out.read_text(encoding="utf-8").startswith("Write your report to /abs/r.md")
