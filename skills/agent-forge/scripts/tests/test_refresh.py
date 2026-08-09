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
