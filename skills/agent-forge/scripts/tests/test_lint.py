import datetime as dt
from pathlib import Path

import lint

TODAY = dt.date(2026, 8, 9)

RUNTIME = """---
last_verified: 2026-08-09
stale_after: 2026-08-23
status: current
provenance: local-primary
verify_locally: true
sources:
  - path: reference/raw/lanes/t2.md
    lines: "1-4"
---

## spawn-cap
value: removed
since: 2026-08-07
source: raw/lanes/t2.md#L1-L4
status: current
"""

PATTERN = """---
status: observed
n: 1
provenance: local-primary
invalidated_by:
  - ref: runtimes/claude-code.md#spawn-cap
    value_was: removed
---

Body.
"""


def build(tmp_path: Path, runtime: str = RUNTIME, pattern: str = PATTERN,
          raw: str = "l1\nl2\nl3\nl4\n") -> Path:
    root = tmp_path / "reference"
    (root / "runtimes").mkdir(parents=True)
    (root / "patterns").mkdir(parents=True)
    (root / "raw" / "lanes").mkdir(parents=True)
    (root / "runtimes" / "claude-code.md").write_text(runtime)
    (root / "patterns" / "p.md").write_text(pattern)
    (root / "raw" / "lanes" / "t2.md").write_text(raw)
    return root


def checks(findings):
    return sorted({f.check for f in findings})


def test_a_healthy_dictionary_reports_nothing(tmp_path):
    assert lint.run(build(tmp_path), TODAY) == []


def test_check1_flags_an_expired_entry(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("stale_after: 2026-08-23",
                                                   "stale_after: 2026-08-01"))
    assert "expired" in checks(lint.run(root, TODAY))


def test_check1_leaves_an_entry_that_goes_stale_today_alone(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("stale_after: 2026-08-23",
                                                   "stale_after: 2026-08-09"))
    assert "expired" not in checks(lint.run(root, TODAY))


def test_check2_flags_two_current_facts_with_the_same_anchor(tmp_path):
    dup = RUNTIME + "\n## spawn-cap\nvalue: 200 per session\nsince: 2026-07-17\nsource: raw/lanes/t2.md#L1-L2\nstatus: current\n"
    assert "contradiction" in checks(lint.run(build(tmp_path, runtime=dup), TODAY))


def test_check2_allows_a_superseded_duplicate(tmp_path):
    old = RUNTIME + "\n## spawn-cap\nvalue: 200 per session\nsince: 2026-07-17\nsource: raw/lanes/t2.md#L1-L2\nstatus: superseded\n"
    assert "contradiction" not in checks(lint.run(build(tmp_path, runtime=old), TODAY))


def test_check2_allows_two_current_facts_that_agree(tmp_path):
    same = RUNTIME + "\n## spawn-cap\nvalue: removed\nsince: 2026-08-07\nsource: raw/lanes/t2.md#L1-L2\nstatus: current\n"
    assert "contradiction" not in checks(lint.run(build(tmp_path, runtime=same), TODAY))


def test_check3_flags_a_source_pointing_at_a_missing_file(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("raw/lanes/t2.md#L1-L4",
                                                   "raw/lanes/gone.md#L1-L4"))
    assert "backlink" in checks(lint.run(root, TODAY))


def test_check3_flags_a_line_range_past_the_end_of_the_file(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("#L1-L4", "#L1-L99"))
    assert "backlink" in checks(lint.run(root, TODAY))


def test_check3_flags_a_backwards_line_range(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("#L1-L4", "#L99-L4"))
    findings = lint.run(root, TODAY)
    assert "backlink" in checks(findings)
    assert any("runs backwards" in f.detail for f in findings)


def test_check3_flags_a_line_number_below_one(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("#L1-L4", "#L0-L4"))
    findings = lint.run(root, TODAY)
    assert "backlink" in checks(findings)
    assert any("before the file" in f.detail for f in findings)


def test_check4_flags_raw_nothing_cites(tmp_path):
    root = build(tmp_path)
    (root / "raw" / "lanes" / "orphan.md").write_text("nobody cites me\n")
    assert "orphan-raw" in checks(lint.run(root, TODAY))


def test_check5_flags_a_pattern_whose_named_fact_changed(tmp_path):
    root = build(tmp_path, pattern=PATTERN.replace("value_was: removed",
                                                   "value_was: 200 per session"))
    assert "invalidated" in checks(lint.run(root, TODAY))


def test_check6_flags_a_local_entry_verified_more_than_a_week_ago(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("last_verified: 2026-08-09",
                                                   "last_verified: 2026-07-30"))
    assert "unverified-local" in checks(lint.run(root, TODAY))


def test_check6_leaves_remote_entries_alone(tmp_path):
    stale_remote = RUNTIME.replace("last_verified: 2026-08-09", "last_verified: 2026-07-30")
    stale_remote = stale_remote.replace("verify_locally: true", "verify_locally: false")
    assert "unverified-local" not in checks(lint.run(build(tmp_path, runtime=stale_remote), TODAY))


def test_check6_leaves_a_local_entry_verified_exactly_a_week_ago_alone(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("last_verified: 2026-08-09",
                                                   "last_verified: 2026-08-02"))
    assert "unverified-local" not in checks(lint.run(root, TODAY))


def test_a_malformed_entry_is_reported_and_does_not_crash_the_run(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("provenance: local-primary",
                                                   "provenance: hearsay"))
    findings = lint.run(root, TODAY)
    assert checks(findings) == ["schema"]
    assert len(findings) == 1


def test_a_malformed_entry_is_kept_from_the_checks_that_cannot_read_it(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("stale_after: 2026-08-23\n", ""))
    findings = lint.run(root, TODAY)
    assert checks(findings) == ["schema"]
    assert len(findings) == 1


def test_main_returns_one_when_there_are_findings(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("stale_after: 2026-08-23",
                                                   "stale_after: 2026-08-01"))
    assert lint.main([str(root), "--today", "2026-08-09"]) == 1


def test_main_returns_zero_on_a_healthy_dictionary(tmp_path):
    assert lint.main([str(build(tmp_path)), "--today", "2026-08-09"]) == 0
