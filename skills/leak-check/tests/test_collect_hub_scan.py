"""f-ah-20261005-015947: the hub log `collect.py` writes passes the hub's own scanner.

Every line `collect.py` appends to `docs/failures/collected.jsonl` has passed
`leak_scan.sh` first, the review and reject events included, so the
committed log never ends `GATE: fail` under the scanner that guards the hub.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

FAILURE = "f-ah-20261005-015947"
SKILL = Path(__file__).resolve().parents[1]
COLLECT = SKILL / "scripts" / "collect.py"
SCANNER = SKILL / "leak_scan.sh"
RECORD_ID = "f-ah-20261004-000001"
RECORD = f"""# {RECORD_ID}

- id: {RECORD_ID}
- premise: the resume keeps its cwd
- source: UNKNOWN
- broke: remeasure wrote elsewhere
- decision: UNKNOWN
- provenance: date=2026-10-05; actor=t; model=t; observed=2026-10-04; git=abc1234
"""


def git(root: Path, *args: str) -> None:
    subprocess.run(("git", "-C", str(root), *args), capture_output=True, text=True, check=True)


def make_repo(root: Path) -> Path:
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "t")
    (root / "README.md").write_text("fixture\n")
    return root


def run(hub: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(COLLECT), "--hub", str(hub), *args],
                          capture_output=True, text=True, check=False)


def scan(path: Path, cwd: Path) -> subprocess.CompletedProcess:
    listing = path.parent / "scan.list"
    listing.write_text(str(path) + "\n")
    return subprocess.run(["sh", str(SCANNER), "--files-from", str(listing)],
                          cwd=cwd, capture_output=True, text=True, check=False)


def home_path_answer() -> str:
    """A reject reason holding an absolute home path, built at runtime so this
    file carries no home path itself."""
    return "the same failure as the record kept in /Users/" + "fixtureowner" + "/Projects/other"


def test_review_and_reject_events_pass_the_hubs_own_scanner(tmp_path):
    origin = make_repo(tmp_path / "origin")
    failures = origin / "docs" / "failures"
    failures.mkdir(parents=True)
    (failures / f"{RECORD_ID}.md").write_text(RECORD)
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "records")
    hub = make_repo(tmp_path / "hub")
    (hub / "docs" / "failures").mkdir(parents=True)
    log = hub / "docs" / "failures" / "collected.jsonl"

    assert run(hub, "collect", "--repos", str(origin), "--scanner", str(SCANNER)).returncode == 0
    assert run(hub, "digest").returncode == 0
    before = log.read_text()
    # Asserted on plain values, so a red run prints no home path.
    refused = run(hub, "reject", RECORD_ID, "--reason", home_path_answer()).returncode
    assert refused != 0, "reject appended an event whose reason carries a home path"
    assert log.read_text() == before

    ok = run(hub, "reject", RECORD_ID, "--reason", "the same failure as the record kept in the other repository")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert json.loads(log.read_text().splitlines()[-1])["state"] == "rejected"
    verdict = scan(log, cwd=hub)
    assert verdict.returncode == 0, verdict.stdout + verdict.stderr
    print(f"protected {FAILURE}: read docs/failures/failures.jsonl id {FAILURE} for the reason")
