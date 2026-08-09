import datetime as dt
import inspect
import os
import re
import subprocess
import sys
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
    (root / "runtimes" / "claude-code.md").write_text(runtime, encoding="utf-8")
    (root / "patterns" / "p.md").write_text(pattern, encoding="utf-8")
    (root / "raw" / "lanes" / "t2.md").write_text(raw, encoding="utf-8")
    return root


def checks(findings):
    return sorted({f.check for f in findings})


def test_a_healthy_dictionary_reports_nothing(tmp_path):
    assert lint.run(build(tmp_path), TODAY) == []


def test_lint_docstring_lists_every_check():
    """Derived from the source, so a twelfth check cannot leave the header stale.

    A hardcoded list would pass forever no matter what `run()` grew, which is
    the exact drift that let the header claim six checks against eleven names.
    """
    emitted = set(re.findall(r'Finding\(\s*"([a-z-]+)"', inspect.getsource(lint)))
    assert emitted, "no Finding literals found -- this test is not reading the source"
    undocumented = sorted(c for c in emitted if f"`{c}`" not in lint.__doc__)
    assert undocumented == [], f"checks missing from the module docstring: {undocumented}"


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
    (root / "raw" / "lanes" / "orphan.md").write_text("nobody cites me\n", encoding="utf-8")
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


# --- check 4: the exemption the register declares -------------------------

JAPANESE = "会議録"  # raw research is not ASCII, and neither is this


def _register(root: Path, body: str) -> None:
    (root / "raw" / SOURCES_REGISTER_NAME).write_text(body, encoding="utf-8")


SOURCES_REGISTER_NAME = "sources.md"

EXEMPTING = """# Raw sources

## Read, nothing distilled

| file | why no entry |
|---|---|
| `lanes/orphan.md` | read while shaping the design; no runtime fact came out |
"""


def _with_an_orphan(tmp_path: Path) -> Path:
    root = build(tmp_path)
    (root / "raw" / "lanes" / "orphan.md").write_text("nobody cites me\n", encoding="utf-8")
    return root


def test_the_register_is_never_an_orphan_against_itself(tmp_path):
    """`sources.md` is the record of raw, not something distilled from."""
    root = build(tmp_path)
    _register(root, "# Raw sources\n\nNothing declared.\n")
    assert "orphan-raw" not in checks(lint.run(root, TODAY))


def test_a_declared_raw_file_is_not_an_orphan(tmp_path):
    root = _with_an_orphan(tmp_path)
    _register(root, EXEMPTING)
    assert lint.run(root, TODAY) == []


def test_an_undeclared_raw_file_is_still_an_orphan(tmp_path):
    root = _with_an_orphan(tmp_path)
    _register(root, "# Raw sources\n\n## Read, nothing distilled\n\n| file | why |\n|---|---|\n")
    assert "orphan-raw" in checks(lint.run(root, TODAY))


def test_a_mention_outside_the_exemption_section_does_not_exempt(tmp_path):
    """The register names every lane it checked in, in its own inventory table.

    A rule that exempted any file the register mentions would exempt the whole
    shelf, and this check would report nothing while still looking like it ran.
    """
    root = _with_an_orphan(tmp_path)
    _register(
        root,
        "# Raw sources\n\n## Research lanes\n\n| file | lines |\n|---|---|\n"
        "| `lanes/orphan.md` | 1 |\n",
    )
    assert "orphan-raw" in checks(lint.run(root, TODAY))


def test_the_column_row_is_not_read_as_a_declaration(tmp_path):
    """Only rows below the separator are data, so `file` is never a filename."""
    root = _with_an_orphan(tmp_path)
    _register(root, "# Raw sources\n\n## Read, nothing distilled\n\n| file | why |\n|---|---|\n")
    assert "stale-exemption" not in checks(lint.run(root, TODAY))


def test_a_declaration_naming_a_file_that_is_not_there_is_a_finding(tmp_path):
    """An exemption list that may rot in silence is the hole it closed."""
    root = build(tmp_path)
    _register(root, EXEMPTING)
    assert "stale-exemption" in checks(lint.run(root, TODAY))


def test_lint_reads_its_dictionary_where_the_locale_is_not_utf8(tmp_path):
    """The lanes are Japanese and box-drawing; the gate must survive reading them.

    `read_text` and `open` take the locale's preferred encoding unless told
    otherwise, and every file here is committed, so the machine that lints is
    rarely the machine that wrote them. Before the two reads were pinned this
    raised UnicodeDecodeError on the first entry, so the gate could not run at
    all where the locale is not UTF-8.
    """
    root = build(
        tmp_path,
        runtime=RUNTIME.replace("value: removed", f"value: {JAPANESE}"),
        pattern=PATTERN.replace("value_was: removed", f"value_was: {JAPANESE}"),
        raw=f"{JAPANESE}\nl2\nl3\nl4\n",
    )
    code = (
        "import sys; sys.path.insert(0, %s)\n"
        "import datetime, lint, pathlib\n"
        "print(len(lint.run(pathlib.Path(%s), datetime.date(2026, 8, 9))))\n"
        % (ascii(str(Path(lint.__file__).parent)), ascii(str(root)))
    )
    assert code.isascii(), code
    elsewhere = subprocess.run(
        [sys.executable, "-X", "utf8=0", "-c", code],
        capture_output=True,
        text=True,
        env={**os.environ, "LC_ALL": "C", "LANG": "C",
             "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"},
    )
    assert elsewhere.returncode == 0, elsewhere.stderr
    assert elsewhere.stdout.strip() == "0", elsewhere.stdout


WIDE_RAW = "".join(f"l{i}\n" for i in range(1, 61))


def _runtime(*facts: str, lines: str = "1-60") -> str:
    head = (
        "---\nlast_verified: 2026-08-09\nstale_after: 2026-08-23\nstatus: current\n"
        "provenance: local-primary\nverify_locally: true\nsources:\n"
        f"  - path: reference/raw/lanes/t2.md\n    lines: \"{lines}\"\n---\n\n"
    )
    return head + "\n".join(facts)


def _fact(anchor: str, value: str, source: str) -> str:
    return f"## {anchor}\nvalue: {value}\nsince: 2026-08-07\nsource: {source}\nstatus: current\n"


def test_wide_range_flags_a_range_too_wide_to_have_been_read(tmp_path):
    root = build(
        tmp_path,
        runtime=_runtime(_fact("spawn-cap", "removed", "raw/lanes/t2.md#L1-L21")),
        raw=WIDE_RAW,
    )
    findings = [f for f in lint.run(root, TODAY) if f.check == "wide-range"]
    assert len(findings) == 1
    assert "21 lines" in findings[0].detail


def test_wide_range_leaves_a_range_at_the_cap_alone(tmp_path):
    root = build(
        tmp_path,
        runtime=_runtime(_fact("spawn-cap", "removed", "raw/lanes/t2.md#L1-L20")),
        raw=WIDE_RAW,
    )
    assert [f for f in lint.run(root, TODAY) if f.check == "wide-range"] == []


def test_shared_range_flags_one_wide_range_standing_behind_differing_values(tmp_path):
    root = build(
        tmp_path,
        runtime=_runtime(
            _fact("spawn-cap", "removed", "raw/lanes/t2.md#L1-L20"),
            _fact("depth", "3", "raw/lanes/t2.md#L1-L20"),
        ),
        raw=WIDE_RAW,
    )
    findings = [f for f in lint.run(root, TODAY) if f.check == "shared-range"]
    assert len(findings) == 1
    assert "spawn-cap" in findings[0].detail and "depth" in findings[0].detail


def test_shared_range_allows_a_wide_range_shared_by_facts_that_agree(tmp_path):
    root = build(
        tmp_path,
        runtime=_runtime(
            _fact("spawn-cap", "not investigated", "raw/lanes/t2.md#L1-L20"),
            _fact("depth", "not investigated", "raw/lanes/t2.md#L1-L20"),
        ),
        raw=WIDE_RAW,
    )
    assert [f for f in lint.run(root, TODAY) if f.check == "shared-range"] == []


def test_shared_range_allows_a_narrow_range_carrying_two_different_facts(tmp_path):
    root = build(
        tmp_path,
        runtime=_runtime(
            _fact("subagents", "none", "raw/lanes/t2.md#L1-L5"),
            _fact("permissions", "no popups", "raw/lanes/t2.md#L1-L5"),
        ),
        raw=WIDE_RAW,
    )
    assert [f for f in lint.run(root, TODAY) if f.check == "shared-range"] == []


def test_shared_range_flags_overlapping_non_identical_wide_ranges_with_differing_values(
    tmp_path,
):
    first = "raw/lanes/t2.md#L1-L20"
    second = "raw/lanes/t2.md#L2-L21"
    root = build(
        tmp_path,
        runtime=_runtime(
            _fact("depth", "3", second),
            _fact("spawn-cap", "removed", first),
        ),
        raw=WIDE_RAW,
    )
    findings = [f for f in lint.run(root, TODAY) if f.check == "shared-range"]
    assert len(findings) == 1
    assert first in findings[0].detail and second in findings[0].detail
    assert findings[0].detail.index(first) < findings[0].detail.index(second)


def test_source_window_flags_a_fact_outside_its_declared_window(tmp_path):
    runtime = RUNTIME.replace('lines: "1-4"', 'lines: "2-4"')
    root = build(tmp_path, runtime=runtime)
    findings = [
        f for f in lint.run(root, TODAY)
        if f.check == "source-window"
    ]
    assert len(findings) == 1
    assert findings[0].where == f"{root / 'runtimes' / 'claude-code.md'}#spawn-cap"
    assert "1-4" in findings[0].detail and "2-4" in findings[0].detail


def test_source_window_allows_a_fact_inside_its_declared_window(tmp_path):
    assert [
        f for f in lint.run(build(tmp_path), TODAY)
        if f.check == "source-window"
    ] == []


def test_source_window_flags_a_fact_whose_path_is_not_declared(tmp_path):
    runtime = RUNTIME.replace(
        "source: raw/lanes/t2.md#L1-L4",
        "source: raw/lanes/other.md#L1-L4",
    )
    findings = [
        f for f in lint.run(build(tmp_path, runtime=runtime), TODAY)
        if f.check == "source-window"
    ]
    assert len(findings) == 1
    assert "raw/lanes/other.md" in findings[0].detail
    assert "not declared" in findings[0].detail


def test_source_window_allows_a_fact_inside_some_declared_window(tmp_path):
    """Two windows on one path, and the fact only has to fall inside one.

    Both are real ranges of the 4-line fixture. An earlier version of this test
    used "10-20" for the first window, which is past the end of the file and is
    itself a defect -- the check now says so, which is how the slip surfaced.
    """
    runtime = RUNTIME.replace(
        '    lines: "1-4"',
        '    lines: "3-4"\n'
        '  - path: reference/raw/lanes/t2.md\n'
        '    lines: "1-4"',
    )
    assert [
        f for f in lint.run(build(tmp_path, runtime=runtime), TODAY)
        if f.check == "source-window"
    ] == []


def test_source_window_ignores_an_unparsable_fact_source(tmp_path):
    runtime = RUNTIME.replace("raw/lanes/t2.md#L1-L4", "not-a-citation")
    findings = lint.run(build(tmp_path, runtime=runtime), TODAY)
    assert [f for f in findings if f.check == "source-window"] == []
    assert len([f for f in findings if f.check == "backlink"]) == 1


def test_source_window_flags_a_window_that_covers_a_whole_long_file(tmp_path):
    root = build(
        tmp_path,
        runtime=_runtime(_fact("spawn-cap", "none", "raw/lanes/t2.md#L1-L5"), lines="1-60"),
        raw=WIDE_RAW,
    )
    findings = [f for f in lint.run(root, TODAY) if f.check == "source-window"]
    assert len(findings) == 1
    assert "narrows nothing" in findings[0].detail



def test_source_window_flags_a_declared_window_past_the_end_of_the_file(tmp_path):
    """The rule that caught a fixture in this very file declaring 10-20 of 4 lines."""
    runtime = RUNTIME.replace('    lines: "1-4"', '    lines: "1-40"')
    findings = [
        f for f in lint.run(build(tmp_path, runtime=runtime), TODAY)
        if f.check == "source-window"
    ]
    assert len(findings) == 1
    assert "the file has 4 lines" in findings[0].detail


def _raw(n: int) -> str:
    return "".join(f"line {i}\n" for i in range(1, n + 1))


def test_source_window_leaves_a_whole_file_of_exactly_the_cap_alone(tmp_path):
    """The short-file exemption, pinned at MAX_RANGE_LINES rather than near it."""
    root = build(
        tmp_path,
        runtime=_runtime(_fact("spawn-cap", "none", "raw/lanes/t2.md#L1-L5"), lines="1-20"),
        raw=_raw(20),
    )
    assert [f for f in lint.run(root, TODAY) if f.check == "source-window"] == []


def test_source_window_flags_a_whole_file_one_line_over_the_cap(tmp_path):
    root = build(
        tmp_path,
        runtime=_runtime(_fact("spawn-cap", "none", "raw/lanes/t2.md#L1-L5"), lines="1-21"),
        raw=_raw(21),
    )
    findings = [f for f in lint.run(root, TODAY) if f.check == "source-window"]
    assert len(findings) == 1
    assert "narrows nothing" in findings[0].detail


def test_source_window_flags_a_window_that_shaves_a_line_off_each_end(tmp_path):
    """1-552 and 2-551 name the same thing; only testing the exact form invites the shave."""
    root = build(
        tmp_path,
        runtime=_runtime(_fact("spawn-cap", "none", "raw/lanes/t2.md#L5-L9"), lines="2-59"),
        raw=_raw(60),
    )
    findings = [f for f in lint.run(root, TODAY) if f.check == "source-window"]
    assert len(findings) == 1
    assert "narrows nothing" in findings[0].detail


def test_source_window_allows_a_window_that_leaves_out_more_than_a_screenful(tmp_path):
    root = build(
        tmp_path,
        runtime=_runtime(_fact("spawn-cap", "none", "raw/lanes/t2.md#L5-L9"), lines="2-38"),
        raw=_raw(60),
    )
    assert [f for f in lint.run(root, TODAY) if f.check == "source-window"] == []
