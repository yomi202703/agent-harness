import datetime
import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import due
from due import Item, UnparseableLine, select


OFFSETS = [3, 1, 0]

TASKS_DATED = """# Tasks

| Task | Bucket | Project | Area | Due | Start | Priority | Next step |
|------|--------|---------|------|-----|-------|----------|-----------|
| Send invoice to Acme | Upcoming | - | - | 2026-08-14 | - | normal | Prepare invoice and send to Acme |
"""

TASKS_UNDATED = """# Tasks

| Task | Bucket | Project | Area | Due | Start | Priority | Next step |
|------|--------|---------|------|-----|-------|----------|-----------|
| Read OpenClaw plugin docs | Anytime | - | - | - | - | normal | Open the plugin docs and read through |
"""

RECURRING = """| Task | Rule | Recreate from | Last done | Next show |
|------|------|---------------|-----------|-----------|
| Review cash runway | every Friday | completion | 2026-03-06 | 2026-03-13 |
"""

WAITING = """| Task | Chase on |
|------|----------|
| Confirm contract terms | 2026-08-14 |
"""


def test_item_at_an_offset_is_selected():
    items = select(
        {"tasks.md": TASKS_DATED},
        datetime.date(2026, 8, 11),
        OFFSETS,
    )

    assert items == [
        Item(
            title="Send invoice to Acme",
            due=datetime.date(2026, 8, 14),
            days_left=3,
            source="tasks.md#Due",
        )
    ]


def test_item_between_offsets_is_not_selected():
    assert (
        select(
            {"tasks.md": TASKS_DATED},
            datetime.date(2026, 8, 12),
            OFFSETS,
        )
        == []
    )


def test_item_far_beyond_largest_offset_is_not_selected():
    assert (
        select(
            {"tasks.md": TASKS_DATED},
            datetime.date(2026, 1, 1),
            OFFSETS,
        )
        == []
    )


def test_overdue_item_is_selected():
    items = select(
        {"tasks.md": TASKS_DATED},
        datetime.date(2026, 8, 15),
        OFFSETS,
    )

    assert len(items) == 1
    assert items[0].days_left == -1


def test_undated_item_is_never_selected():
    assert (
        select(
            {"tasks.md": TASKS_UNDATED},
            datetime.date(2026, 8, 14),
            OFFSETS,
        )
        == []
    )


def test_done_item_is_not_selected_when_its_date_matches():
    files = {"tasks.md": TASKS_DATED.replace("Upcoming", "Done")}

    assert select(files, datetime.date(2026, 8, 14), OFFSETS) == []


def test_invalid_date_format_raises_with_location_and_text():
    text = TASKS_DATED.replace("2026-08-14", "2026/08/14")

    with pytest.raises(UnparseableLine) as excinfo:
        select({"tasks.md": text}, datetime.date(2026, 8, 10), OFFSETS)

    error = excinfo.value
    assert error.filename == "tasks.md"
    assert error.line_number == 5
    assert "2026/08/14" in error.text
    assert "tasks.md:5" in str(error)


def test_impossible_date_raises_instead_of_being_dropped():
    text = TASKS_DATED.replace("2026-08-14", "2026-02-30")

    with pytest.raises(UnparseableLine):
        select({"tasks.md": text}, datetime.date(2026, 2, 27), OFFSETS)


def test_missing_due_header_raises_with_header_location():
    text = TASKS_DATED.replace("| Due |", "| Deadline |")

    with pytest.raises(UnparseableLine) as excinfo:
        select({"tasks.md": text}, datetime.date(2026, 8, 14), OFFSETS)

    error = excinfo.value
    assert error.filename == "tasks.md"
    assert error.line_number == 3
    assert error.text.startswith("| Task | Bucket")


def test_prose_and_headings_containing_dates_are_ignored():
    text = """# Tasks for 2026-08-10

_Empty — both captures on 2026-08-10 were clear enough to clarify immediately._

| Task | Bucket | Project | Area | Due | Start | Priority | Next step |
|------|--------|---------|------|-----|-------|----------|-----------|
"""

    assert select({"tasks.md": text}, datetime.date(2026, 8, 10), OFFSETS) == []


def test_recurring_and_waiting_sources_select_their_named_date_columns():
    assert select(
        {"waiting.md": WAITING}, datetime.date(2026, 8, 11), OFFSETS
    ) == [
        Item(
            title="Confirm contract terms",
            due=datetime.date(2026, 8, 14),
            days_left=3,
            source="waiting.md#Chase on",
        )
    ]
    assert select(
        {"recurring.md": RECURRING}, datetime.date(2026, 3, 10), OFFSETS
    ) == [
        Item(
            title="Review cash runway",
            due=datetime.date(2026, 3, 13),
            days_left=3,
            source="recurring.md#Next show",
        )
    ]


def test_log_content_is_never_read():
    files = {
        "log.md": (
            '- 2026-08-10: Captured "Send invoice to Acme" into Upcoming, '
            "due 2026-08-14\n"
        )
    }

    assert select(files, datetime.date(2026, 8, 14), OFFSETS) == []


def test_columns_are_indexed_by_header_name():
    text = """| Due | Next step | Bucket | Task |
|-----|-----------|--------|------|
| 2026-08-14 | Prepare invoice and send to Acme | Upcoming | Send invoice to Acme |
"""

    items = select({"tasks.md": text}, datetime.date(2026, 8, 14), OFFSETS)

    assert [item.title for item in items] == ["Send invoice to Acme"]


def test_items_are_returned_most_urgent_first():
    text = """| Task | Bucket | Due |
|------|--------|-----|
| Due later | Upcoming | 2026-08-13 |
| Overdue | Upcoming | 2026-08-01 |
| Due today | Upcoming | 2026-08-10 |
"""

    items = select({"tasks.md": text}, datetime.date(2026, 8, 10), OFFSETS)

    assert [item.title for item in items] == ["Overdue", "Due today", "Due later"]


def test_absent_source_files_are_allowed():
    assert select({}, datetime.date(2026, 8, 10), OFFSETS) == []


def test_a_missing_source_file_fails_rather_than_reporting_nothing_due(tmp_path):
    """The silent-miss path at the CLI boundary.

    A wrong --root, a renamed store and a deleted file must not look like a
    morning with nothing due. Exit 0 with no output is reserved for the one
    case that is genuinely quiet.
    """
    (tmp_path / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    assert due.main(["--root", str(tmp_path)]) == 2


def test_a_root_that_does_not_exist_fails(tmp_path):
    assert due.main(["--root", str(tmp_path / "nowhere")]) == 2


def test_a_complete_store_with_nothing_due_is_silent_and_succeeds(tmp_path):
    """The other side of the same coin: real silence must still be exit 0."""
    for name, header in (
        ("tasks.md", "| Task | Bucket | Project | Area | Due | Start | Priority | Next step |"),
        ("recurring.md", "| Task | Rule | Recreate from | Last done | Next show |"),
        ("waiting.md", "| Task | Waiting for | Since | Chase on | Next visible step |"),
    ):
        (tmp_path / name).write_text(
            f"# x\n\n{header}\n|---|\n", encoding="utf-8"
        )
    assert due.main(["--root", str(tmp_path)]) == 0


def test_the_module_imports_under_the_interpreter_cron_actually_uses():
    """The suite runs on whatever python3 the developer's shell finds; the
    cron job runs under `sh -lc`, which on macOS finds the bundled 3.9. The
    first scheduled run died there on a PEP 604 annotation while every test
    here passed. Guard the interpreter that matters, not the convenient one.
    """
    import shutil
    import subprocess

    system_python = "/usr/bin/python3"
    if not shutil.which(system_python):
        pytest.skip("no system python3 on this machine")
    proc = subprocess.run(
        [system_python, str(Path(__file__).parent.parent / "due.py"), "--help"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
