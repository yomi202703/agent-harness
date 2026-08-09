import datetime as dt

import pytest

import dictionary

RUNTIME_ENTRY = """---
last_verified: 2026-08-09
stale_after: 2026-08-23
status: current
provenance: local-primary
verify_locally: true
sources:
  - path: reference/raw/lanes/t2.md
    lines: "88-104"
---

## spawn-cap
value: removed
since: 2026-08-07
source: reference/raw/lanes/t2.md#L88-L104
status: current

## subagent-depth
value: 3
since: 2026-07-24
source: reference/raw/lanes/t2.md#L110-L118
status: current
"""

PATTERN_ENTRY = """---
status: observed
n: 2
provenance: local-primary
invalidated_by:
  - ref: runtimes/claude-code.md#spawn-cap
    value_was: "200 per session"
---

Frontmatter fields are dropped when an agent definition is translated to
another surface.
"""


def test_split_frontmatter_returns_mapping_and_body():
    meta, body = dictionary.split_frontmatter(RUNTIME_ENTRY)
    assert meta["provenance"] == "local-primary"
    assert meta["verify_locally"] is True
    assert body.lstrip().startswith("## spawn-cap")


def test_split_frontmatter_rejects_a_file_with_no_frontmatter():
    with pytest.raises(ValueError, match="no frontmatter"):
        dictionary.split_frontmatter("## spawn-cap\nvalue: removed\n")


def test_parse_facts_reads_every_block():
    _, body = dictionary.split_frontmatter(RUNTIME_ENTRY)
    facts = dictionary.parse_facts(body)
    assert [f.anchor for f in facts] == ["spawn-cap", "subagent-depth"]
    assert facts[0].value == "removed"
    assert facts[1].since == "2026-07-24"
    assert facts[0].status == "current"


def test_parse_facts_defaults_status_to_current():
    facts = dictionary.parse_facts("## a\nvalue: v\nsince: 2026-01-01\nsource: x#L1-L2\n")
    assert facts[0].status == "current"


def test_dates_parse_as_dates():
    meta, _ = dictionary.split_frontmatter(RUNTIME_ENTRY)
    assert meta["stale_after"] == dt.date(2026, 8, 23)


def test_validate_runtime_entry_accepts_a_good_one(tmp_path):
    path = tmp_path / "claude-code.md"
    path.write_text(RUNTIME_ENTRY)
    entry = dictionary.load_entry(path, "runtimes")
    assert dictionary.validate_entry(entry) == []


def test_validate_runtime_entry_names_a_missing_field(tmp_path):
    path = tmp_path / "claude-code.md"
    path.write_text(RUNTIME_ENTRY.replace("verify_locally: true\n", ""))
    entry = dictionary.load_entry(path, "runtimes")
    assert dictionary.validate_entry(entry) == ["missing field: verify_locally"]


def test_validate_runtime_entry_rejects_an_unknown_provenance(tmp_path):
    path = tmp_path / "claude-code.md"
    path.write_text(RUNTIME_ENTRY.replace("local-primary", "hearsay"))
    entry = dictionary.load_entry(path, "runtimes")
    assert dictionary.validate_entry(entry) == [
        "provenance must be one of local-primary, vendor-doc, third-party: 'hearsay'"
    ]


def test_validate_pattern_entry_accepts_a_good_one(tmp_path):
    path = tmp_path / "surface-translation.md"
    path.write_text(PATTERN_ENTRY)
    entry = dictionary.load_entry(path, "patterns")
    assert dictionary.validate_entry(entry) == []


def test_validate_pattern_entry_rejects_status_disagreeing_with_n(tmp_path):
    path = tmp_path / "surface-translation.md"
    path.write_text(PATTERN_ENTRY.replace("n: 2", "n: 5"))
    entry = dictionary.load_entry(path, "patterns")
    assert dictionary.validate_entry(entry) == ["status 'observed' disagrees with n=5"]


def test_validate_pattern_entry_rejects_established_below_three(tmp_path):
    path = tmp_path / "surface-translation.md"
    path.write_text(PATTERN_ENTRY.replace("status: observed", "status: established"))
    entry = dictionary.load_entry(path, "patterns")
    assert dictionary.validate_entry(entry) == ["status 'established' disagrees with n=2"]


def test_render_index_puts_the_oldest_verification_first(tmp_path):
    old = tmp_path / "old.md"
    old.write_text(RUNTIME_ENTRY.replace("last_verified: 2026-08-09", "last_verified: 2026-06-01"))
    new = tmp_path / "new.md"
    new.write_text(RUNTIME_ENTRY)
    entries = [dictionary.load_entry(new, "runtimes"), dictionary.load_entry(old, "runtimes")]
    index = dictionary.render_index(entries)
    assert index.index("old.md") < index.index("new.md")
    assert "2026-06-01" in index
