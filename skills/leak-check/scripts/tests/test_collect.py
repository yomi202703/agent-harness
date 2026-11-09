"""The scratch-fleet validation of the failures design, phase 2.

Two origin repositories, one holding a record with a planted address. One run
ends with one collected and one withheld event and leaves both origins
untouched; a second run appends nothing; a changed denylist plus --rescan
appends a new verdict per record and nothing without --rescan. Then the review
events and the digest.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
COLLECT = HERE.parent / "collect.py"
SCANNER = HERE.parents[1] / "leak_scan.sh"

RECORD = """# {id}

- id: {id}
- premise: {premise}
- source: UNKNOWN
- broke: {broke}
- decision: UNKNOWN
- provenance: date=2026-10-05; actor=t; model=t; observed=2026-10-04; git=abc1234
"""


def git(root: Path, *args: str) -> str:
    return subprocess.run(("git", "-C", str(root), *args), capture_output=True, text=True, check=True).stdout


def make_repo(root: Path, records: dict[str, tuple[str, str]]) -> Path:
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "t")
    (root / "README.md").write_text("fixture\n")
    (root / ".gitignore").write_text(".leak-denylist\n")
    failures = root / "docs" / "failures"
    failures.mkdir(parents=True)
    for record_id, (premise, broke) in records.items():
        (failures / f"{record_id}.md").write_text(RECORD.format(id=record_id, premise=premise, broke=broke))
    git(root, "add", "-A")
    # The owner's global pre-commit hook is this skill's scanner; the planted
    # address is the point of the fixture, so the fixture commits around it.
    git(root, "commit", "-q", "--no-verify", "-m", "records")
    return root


@pytest.fixture
def fleet(tmp_path):
    clean = make_repo(tmp_path / "clean", {
        "f-ah-20261004-000001": ("the resume keeps its cwd", "remeasure wrote elsewhere"),
    })
    leaky = make_repo(tmp_path / "leaky", {
        # leak-ok: a synthetic address is the fixture's whole point; the scan
        # under test must withhold it, and this file's own scan must not.
        "f-ah-20261004-000002": ("the mailer retries", "jane.doe@gmail.com got the message twice"),  # leak-ok synthetic
        "f-ah-20261004-000003": ("the queue is ordered", "two rows swapped"),
    })
    hub = tmp_path / "hub"
    (hub / "docs" / "failures").mkdir(parents=True)
    return clean, leaky, hub


def run(hub: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(COLLECT), "--hub", str(hub), *args],
        capture_output=True, text=True, check=False, env=env)


def scan_file(path: Path, cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    """The scanner over one file by explicit list, as collect.py itself runs it."""
    listing = path.parent / "scan.list"
    listing.write_text(str(path) + "\n")
    return subprocess.run(["sh", str(SCANNER), "--files-from", str(listing)],
                          cwd=cwd, capture_output=True, text=True, check=False)


def events(hub: Path) -> list[dict]:
    log = hub / "docs" / "failures" / "collected.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines() if line.strip()]


def collect(hub, *repos, extra=()):
    return run(hub, "collect", "--repos", ",".join(str(r) for r in repos), "--scanner", str(SCANNER), *extra)


def test_first_run_collects_withholds_and_leaves_origins_untouched(fleet):
    clean, leaky, hub = fleet
    done = collect(hub, clean, leaky)
    assert done.returncode == 1, done.stdout + done.stderr
    got = events(hub)
    states = sorted((e["id"], e["state"]) for e in got)
    assert states == [
        ("f-ah-20261004-000001", "collected"),
        ("f-ah-20261004-000002", "withheld"),
        ("f-ah-20261004-000003", "collected"),
    ]
    withheld = next(e for e in got if e["state"] == "withheld")
    assert "fields" not in withheld
    assert "jane.doe" not in json.dumps(withheld)
    assert any("EMAIL" in line for line in withheld["fingerprint"])
    collected = next(e for e in got if e["id"] == "f-ah-20261004-000001")
    assert collected["fields"]["premise"] == "the resume keeps its cwd"
    assert collected["repo"] == str(clean.resolve())
    assert all(e["scanner"] and e["denylist"] and e["sha256"] for e in got)
    assert git(clean, "status", "--porcelain") == ""
    assert git(leaky, "status", "--porcelain") == ""
    assert "NEXT:" in done.stdout
    assert "withheld: f-ah-20261004-000002" in done.stdout
    assert "unknown source or decision" in done.stdout


def test_second_run_appends_nothing(fleet):
    clean, leaky, hub = fleet
    collect(hub, clean, leaky)
    before = events(hub)
    done = collect(hub, clean, leaky)
    assert events(hub) == before
    assert "unchanged 2" in done.stdout


def test_rescan_reruns_only_under_a_changed_policy(fleet):
    clean, leaky, hub = fleet
    collect(hub, clean, leaky)
    before = events(hub)
    # Same policy: --rescan has nothing to redo.
    collect(hub, clean, leaky, extra=("--rescan",))
    assert events(hub) == before
    # A repository denylist changes leaky's policy identity and only leaky's.
    (leaky / ".leak-denylist").write_text("fixtureword\n")
    collect(hub, clean, leaky)
    assert events(hub) == before, "without --rescan an old verdict stands"
    done = collect(hub, clean, leaky, extra=("--rescan",))
    after = events(hub)
    new = after[len(before):]
    assert sorted(e["id"] for e in new) == ["f-ah-20261004-000002", "f-ah-20261004-000003"]
    assert {e["denylist"] for e in new} != {e["denylist"] for e in before if e["repo"] == str(leaky.resolve())}
    assert git(leaky, "status", "--porcelain") == ""  # the denylist is ignored there
    assert done.returncode == 1


def test_uncommitted_records_are_not_collected(fleet):
    clean, _, hub = fleet
    (clean / "docs" / "failures" / "f-ah-20261004-000009.md").write_text(
        RECORD.format(id="f-ah-20261004-000009", premise="p", broke="b"))
    collect(hub, clean)
    assert [e["id"] for e in events(hub)] == ["f-ah-20261004-000001"]


def test_review_reject_and_digest(fleet):
    clean, leaky, hub = fleet
    collect(hub, clean, leaky)
    bad = run(hub, "review", "f-ah-20261004-000001", "--became", "lesson: be careful")
    assert bad.returncode == 1 and "became" in bad.stderr
    missing = run(hub, "review", "f-ah-20261004-000002", "--became", "open")
    assert missing.returncode == 1 and "no collected event" in missing.stderr
    assert run(hub, "digest").returncode == 0
    ok = run(hub, "review", "f-ah-20261004-000001", "--became", "check=scripts/check_x.py")
    assert ok.returncode == 0, ok.stderr
    short = run(hub, "reject", "f-ah-20261004-000003", "--reason", "nope")
    assert short.returncode == 1
    rejected = run(hub, "reject", "f-ah-20261004-000003", "--reason", "a fix written in epistemic language")
    assert rejected.returncode == 0
    tail = events(hub)[-2:]
    assert [e["state"] for e in tail] == ["reviewed", "rejected"]
    assert tail[0]["became"] == "check=scripts/check_x.py"
    digest = run(hub, "digest")
    assert digest.returncode == 0
    assert "collected 2, answered 2, pending 0, open 0" in digest.stdout
    assert "- check: 1" in digest.stdout and "- rejected: 1" in digest.stdout
    # The hub's log validates under the form checker.
    checker = HERE.parents[3] / "scripts" / "check_failure_records.py"
    done = subprocess.run([sys.executable, str(checker), "--dir", str(hub / "docs" / "failures"), "--no-staged-only"],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_the_appended_line_passes_the_hubs_own_scanner(fleet, tmp_path):
    """f-ah-20261005-015947: the first real hub log failed leak_scan.sh on every
    line because the `repo` key carried the absolute home path and only the
    fields had been scanned. The log is named by the scanner's own rule
    (home folded to `~`), and the scanner reads the whole line."""
    clean, leaky, hub = fleet
    import os
    home_env = dict(os.environ, HOME=str(tmp_path))  # the fleet now lives under $HOME
    done = collect(hub, clean, leaky)
    assert done.returncode == 1
    log = hub / "docs" / "failures" / "collected.jsonl"
    assert all(e["repo"].startswith(str(tmp_path)) for e in events(hub))
    verdict = scan_file(log, cwd=clean)
    assert verdict.returncode == 0, verdict.stdout + verdict.stderr
    # Under a home that holds the fleet, the repo key is written relative to it.
    hub2 = tmp_path / "hub2"
    (hub2 / "docs" / "failures").mkdir(parents=True)
    done = run(hub2, "collect", "--repos", f"{clean},{leaky}", "--scanner", str(SCANNER), env=home_env)
    assert done.returncode == 1, done.stdout + done.stderr
    assert {e["repo"] for e in events(hub2)} == {"~/clean", "~/leaky"}
    assert "~/clean: collected 1" in done.stdout
    # The historical case stays red: the same line with an unfolded home path.
    # The name is built at runtime so this file carries no home path itself.
    historical = log.read_text().replace(str(clean.resolve()), "/Users/" + "fixtureowner" + "/clean")
    (hub2 / "historical.jsonl").write_text(historical)
    assert scan_file(hub2 / "historical.jsonl", cwd=clean).returncode == 1
    # Review events inherit the folded name, and --repo accepts the path form.
    assert run(hub2, "digest", env=home_env).returncode == 0
    ok = run(hub2, "review", "f-ah-20261004-000001", "--became", "open", "--repo", str(clean), env=home_env)
    assert ok.returncode == 0, ok.stderr
    assert events(hub2)[-1]["repo"] == "~/clean"
    assert scan_file(hub2 / "docs" / "failures" / "collected.jsonl", cwd=clean, env=home_env).returncode == 0


def test_review_and_reject_events_pass_the_hubs_own_scanner(fleet):
    """f-ah-20261005-015947: a review or reject answer's own text reaches the
    hub log too, so the line passes the hub's scanner before it is appended.
    Asserted on plain values, so a red run prints no home path."""
    clean, _, hub = fleet
    log = hub / "docs" / "failures" / "collected.jsonl"
    assert collect(hub, clean).returncode == 0
    assert run(hub, "digest").returncode == 0
    before = log.read_text()
    # Built at runtime so this file carries no home path itself.
    leaky_reason = "the same failure as the record kept in /Users/" + "fixtureowner" + "/Projects/other"
    refused = run(hub, "reject", "f-ah-20261004-000001", "--reason", leaky_reason).returncode
    assert refused != 0, "reject appended an event whose reason carries a home path"
    assert log.read_text() == before
    ok = run(hub, "reject", "f-ah-20261004-000001", "--reason", "the same failure as the record kept elsewhere")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert events(hub)[-1]["state"] == "rejected"
    assert scan_file(log, cwd=clean).returncode == 0
    print("protected f-ah-20261005-015947: read docs/failures/failures.jsonl id f-ah-20261005-015947 for the reason")


def test_gate_counts_committed_records_across_repositories(fleet):
    clean, leaky, hub = fleet
    repos = f"{clean},{leaky}"
    short = run(hub, "gate", "--repos", repos)
    assert short.returncode == 1 and "records 3 (gate 10), repositories 2 (gate 3)" in short.stdout
    met = run(hub, "gate", "--repos", repos, "--min-records", "3", "--min-repos", "2")
    assert met.returncode == 0 and "FAILURES-GATE-OK" in met.stdout
