import datetime as dt
from pathlib import Path

import refresh

REMOTE = """---
last_verified: 2026-05-01
stale_after: 2026-08-01
status: current
provenance: local-primary
verify_locally: false
sources:
  - path: reference/raw/lanes/t5.md
    lines: "1-40"
---

## built-in-tools
value: four
since: 2026-08-08
source: raw/lanes/t5.md#L1-L40
status: current
"""


def build(tmp_path: Path, text: str) -> Path:
    root = tmp_path / "reference"
    (root / "runtimes").mkdir(parents=True)
    (root / "runtimes" / "pi.md").write_text(text)
    return root


def test_an_expired_remote_entry_is_listed(tmp_path):
    root = build(tmp_path, REMOTE)
    assert refresh.stale_entries(root, dt.date(2026, 8, 9)) == ["pi.md"]


def test_a_fresh_remote_entry_is_not_listed(tmp_path):
    root = build(tmp_path, REMOTE.replace("stale_after: 2026-08-01", "stale_after: 2026-12-01"))
    assert refresh.stale_entries(root, dt.date(2026, 8, 9)) == []


def test_a_local_entry_is_never_listed(tmp_path):
    root = build(tmp_path, REMOTE.replace("verify_locally: false", "verify_locally: true"))
    assert refresh.stale_entries(root, dt.date(2026, 8, 9)) == []


def test_command_for_uses_prompt_file_and_plain_output(tmp_path):
    cmd = refresh.command_for(Path("reference/lanes/t5.txt"), Path("out/t5.md"))
    assert cmd[0] == "grok"
    assert "--prompt-file" in cmd
    assert cmd[cmd.index("--prompt-file") + 1] == "reference/lanes/t5.txt"
    assert "--output-format" in cmd
    assert cmd[cmd.index("--output-format") + 1] == "plain"
    assert "-p" not in cmd


def test_command_for_never_passes_permission_mode(tmp_path):
    """d-ah-20260731-015: the flag silently cancels work and still exits 0."""
    assert "--permission-mode" not in refresh.command_for(Path("a.txt"), Path("b.md"))


def test_command_for_redirects_rather_than_using_a_flag_grok_lacks(tmp_path):
    """`--out` is in no row of grok's headless flag table; it writes to stdout."""
    cmd = refresh.command_for(Path("reference/lanes/t5.txt"), Path("out/t5.md"))
    assert "--out" not in cmd
    assert cmd[-2:] == [">", "out/t5.md"]


def _with_lanes(tmp_path: Path, text: str = REMOTE, stems=("t2", "t5")) -> Path:
    root = build(tmp_path, text)
    (root / "lanes").mkdir()
    (root / "raw" / "lanes").mkdir(parents=True)
    for stem in stems:
        (root / "lanes" / f"{stem}.txt").write_text("brief\n")
    return root


def test_an_entry_going_stale_today_is_not_yet_listed(tmp_path):
    """`today > stale_after`, matching lint's own boundary; `>=` would re-fetch a day early."""
    root = build(tmp_path, REMOTE.replace("stale_after: 2026-08-01", "stale_after: 2026-08-09"))
    assert refresh.stale_entries(root, dt.date(2026, 8, 9)) == []


def test_lanes_for_returns_only_the_lanes_the_named_entries_rest_on(tmp_path):
    root = _with_lanes(tmp_path)
    stems, unmapped = refresh.lanes_for(root, ["pi.md"])
    assert stems == ["t5"]
    assert unmapped == []


def test_lanes_for_reports_an_entry_with_no_lane_rather_than_dropping_it(tmp_path):
    local_only = REMOTE.replace("reference/raw/lanes/t5.md", "reference/raw/local/x.md")
    local_only = local_only.replace("raw/lanes/t5.md#L1-L40", "raw/local/x.md#L1-L40")
    root = _with_lanes(tmp_path, local_only)
    stems, unmapped = refresh.lanes_for(root, ["pi.md"])
    assert stems == []
    assert unmapped == ["pi.md"]


def test_main_prints_commands_on_stdout_and_everything_else_on_stderr(tmp_path, capsys):
    """A `refresh.py ... | sh` run must never be fed prose."""
    root = _with_lanes(tmp_path)
    assert refresh.main([str(root), "--today", "2026-08-09"]) == 0
    out, err = capsys.readouterr()
    lines = [line for line in out.splitlines() if line.strip()]
    assert lines and all(line.startswith("grok ") for line in lines)
    assert "expired remote entries" in err


def test_main_emits_one_command_per_needed_lane_not_per_brief_on_disk(tmp_path, capsys):
    root = _with_lanes(tmp_path)
    refresh.main([str(root), "--today", "2026-08-09"])
    out, _ = capsys.readouterr()
    lines = [line for line in out.splitlines() if line.strip()]
    assert len(lines) == 1
    assert "t5.txt" in lines[0] and "t2.txt" not in lines[0]
    assert "t5-2026-08-09.md" in lines[0]


def test_main_says_nothing_to_refresh_and_prints_no_commands(tmp_path, capsys):
    root = _with_lanes(tmp_path, REMOTE.replace("stale_after: 2026-08-01", "stale_after: 2026-12-01"))
    assert refresh.main([str(root), "--today", "2026-08-09"]) == 0
    out, err = capsys.readouterr()
    assert out.strip() == ""
    assert "nothing to refresh" in err


def test_command_for_quotes_paths_that_contain_spaces(tmp_path):
    cmd = refresh.command_for(Path("/My Docs/t5.txt"), Path("/My Docs/t5.md"))
    line = " ".join(cmd)
    assert "'/My Docs/t5.txt'" in line
    assert line.endswith("> '/My Docs/t5.md'")
