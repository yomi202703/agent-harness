"""Tests for the plan parser. No herdr, no model call, no network."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import phases  # noqa: E402

# The labels grill-plan's templates use today. The plan body stays in whatever
# language the planner wrote it in: only the block names are fixed.
GOOD = """\
# 例題 実装計画

**Goal**: 何かを一つ作る。
**Approach**: 手で書いて機械で確かめる。
**Input frame**: outcome / constraint / out_of_scope / done_criteria をここに写す。

## Global Constraints

- python3 だけを使う。

## Rejected alternatives

- 手で確かめる案。再現しないので捨てた。

### Phase 1: 土台

**Targets**: create: a.py / test: tests/test_a.py
**Interfaces**:
  - Consumes: なし
  - Produces: a.run() -> int
**Acceptance**: a.py が置かれ、テストが通る。
**Validation**:

```bash
python3 -m pytest tests/test_a.py -q
```

**Escalation**: git で戻せない操作のときだけ。
**When it does not work**: pytest が無ければ unittest に落とす。

### Phase 2: 仕上げ

**Targets**: modify: a.py
**Interfaces**:
  - Consumes: a.run() -> int
  - Produces: a.main() -> None
**Acceptance**: main が動く。
**Validation**: `python3 -c "import a; a.main()"`
**Escalation**: plan に穴が開いたときだけ。
**When it does not work**: import が壊れたら PYTHONPATH を足す。
"""

MISSING_BLOCK = """\
# 例題 実装計画

**Goal**: 何か。
**Approach**: 何か。
**Input frame**: 何か。

## Global Constraints

- なし。

### Phase 1: 穴あき

**Targets**: create: b.py
**Acceptance**: 置かれる。
**Validation**:

```bash
true
```
"""

NO_COMMAND = """\
# 例題 実装計画

**Goal**: 何か。
**Approach**: 何か。
**Input frame**: 何か。

## Global Constraints

- なし。

### Phase 1: 命令なし

**Targets**: create: c.py
**Interfaces**:
  - Consumes: なし
  - Produces: なし
**Acceptance**: 置かれる。
**Validation**: 目で見て確かめる。
**Escalation**: なし。
**When it does not work**: なし。
"""



# grill-plan carried Japanese block labels until 2026-09-20 and the accepted
# plans in _dev/plan still do, so the parser must keep reading them.
LEGACY_JA = """\
# 例題 実装計画

**目的**: 何かを一つ作る。
**方式**: 手で書いて機械で確かめる。
**入力 frame**: outcome / constraint / out_of_scope / done_criteria をここに写す。

## Global Constraints

- python3 だけを使う。

## 採らなかった案

- 手で確かめる案。再現しないので捨てた。

### Phase 1: 土台

**対象**: create: a.py / test: tests/test_a.py
**Interfaces**:
  - Consumes: なし
  - Produces: a.run() -> int
**Acceptance**: a.py が置かれ、テストが通る。
**Validation**:

```bash
python3 -m pytest tests/test_a.py -q
```

**Escalation**: git で戻せない操作のときだけ。
**うまくいかない時**: pytest が無ければ unittest に落とす。

### Phase 2: 仕上げ

**対象**: modify: a.py
**Interfaces**:
  - Consumes: a.run() -> int
  - Produces: a.main() -> None
**Acceptance**: main が動く。
**Validation**: `python3 -c "import a; a.main()"`
**Escalation**: plan に穴が開いたときだけ。
**うまくいかない時**: import が壊れたら PYTHONPATH を足す。
"""

def write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "plan.md"
    p.write_text(text, encoding="utf-8")
    return p


def test_good_plan_parses_two_executable_phases(tmp_path: Path) -> None:
    doc = phases.load(write(tmp_path, GOOD))
    assert [p["n"] for p in doc["phases"]] == [1, 2]
    assert all(p["executable"] for p in doc["phases"])
    assert doc["phases"][0]["name"] == "土台"


def test_header_fields_and_sections_are_read(tmp_path: Path) -> None:
    doc = phases.load(write(tmp_path, GOOD))
    assert doc["header"]["missing_fields"] == []
    assert doc["header"]["fields"]["Goal"] == "何かを一つ作る。"
    assert "python3 だけを使う。" in doc["header"]["sections"]["Global Constraints"]
    assert "Rejected alternatives" in doc["header"]["sections"]


def test_fenced_command_is_extracted(tmp_path: Path) -> None:
    doc = phases.load(write(tmp_path, GOOD))
    assert doc["phases"][0]["commands"] == ["python3 -m pytest tests/test_a.py -q"]


def test_inline_backticked_command_is_extracted(tmp_path: Path) -> None:
    doc = phases.load(write(tmp_path, GOOD))
    assert doc["phases"][1]["commands"] == ['python3 -c "import a; a.main()"']


def test_section_after_phases_does_not_become_a_phase_block(tmp_path: Path) -> None:
    text = GOOD + "\n## 付録\n\n読み物。\n"
    doc = phases.load(write(tmp_path, text))
    assert len(doc["phases"]) == 2
    assert "付録" not in doc["phases"][1]["blocks"]


def test_missing_block_is_named_and_not_executable(tmp_path: Path) -> None:
    doc = phases.load(write(tmp_path, MISSING_BLOCK))
    phase = doc["phases"][0]
    assert phase["executable"] is False
    assert "Interfaces" in phase["missing"]
    assert "Escalation" in phase["missing"]
    assert "When it does not work" in phase["missing"]


def test_validation_without_a_command_is_not_executable(tmp_path: Path) -> None:
    doc = phases.load(write(tmp_path, NO_COMMAND))
    phase = doc["phases"][0]
    assert phase["missing"] == []
    assert phase["commands"] == []
    assert phase["executable"] is False


def test_check_exit_codes(tmp_path: Path) -> None:
    assert phases.main(["check", str(write(tmp_path, GOOD))]) == 0
    assert phases.main(["check", str(write(tmp_path, NO_COMMAND))]) == 1


def test_unreadable_plan_is_two_not_one(tmp_path: Path) -> None:
    assert phases.main(["check", str(tmp_path / "nope.md")]) == 2
    empty = tmp_path / "empty.md"
    empty.write_text("", encoding="utf-8")
    assert phases.main(["check", str(empty)]) == 2


def test_plan_with_no_phase_heading_is_two(tmp_path: Path) -> None:
    p = tmp_path / "headeronly.md"
    p.write_text("# x\n\n**Goal**: y\n", encoding="utf-8")
    assert phases.main(["list", str(p)]) == 2


def test_duplicate_phase_number_is_refused(tmp_path: Path) -> None:
    text = GOOD.replace("### Phase 2: 仕上げ", "### Phase 1: 仕上げ")
    with pytest.raises(phases.PlanError):
        phases.load(write(tmp_path, text))


def test_unclosed_fence_is_a_plan_error(tmp_path: Path) -> None:
    text = GOOD.replace("python3 -m pytest tests/test_a.py -q\n```", "python3 -m pytest tests/test_a.py -q")
    with pytest.raises(phases.PlanError):
        phases.load(write(tmp_path, text))


def test_show_returns_one_for_a_missing_phase_number(tmp_path: Path) -> None:
    assert phases.main(["show", str(write(tmp_path, GOOD)), "9"]) == 2


PARENTHESISED_HEADER = GOOD.replace(
    "**Input frame**: outcome",
    "**Input frame**(grill slot table ~/state.json, verbatim): outcome",
)


def test_header_field_with_a_parenthetical_before_the_colon(tmp_path: Path) -> None:
    doc = phases.load(write(tmp_path, PARENTHESISED_HEADER))
    assert doc["header"]["missing_fields"] == []
    assert doc["header"]["fields"]["Input frame"].startswith("outcome")


def test_japanese_labels_from_the_older_template_still_parse(tmp_path: Path) -> None:
    doc = phases.load(write(tmp_path, LEGACY_JA))
    assert [p["n"] for p in doc["phases"]] == [1, 2]
    assert all(p["executable"] for p in doc["phases"])
    assert doc["header"]["missing_fields"] == []
    # Read under the old label, reported under the canonical one.
    assert doc["header"]["fields"]["Goal"] == "何かを一つ作る。"
    assert doc["phases"][0]["blocks"]["Targets"].startswith("create: a.py")
    assert doc["phases"][0]["blocks"]["When it does not work"].startswith("pytest")
    assert phases.main(["check", str(write(tmp_path, LEGACY_JA))]) == 0


# A plan whose phase shows the Markdown file it must produce. The fenced
# example carries `##` and `###` headings, which are content and must not split
# the phase. Measured against `_dev/archive/plan/doc-ops-skill.md` on 2026-09-25: its
# Phase 5 fences four `## observation N:` headings, and a fence-blind reader
# ends the phase at the first one and calls the four blocks after it missing.
FENCED_HEADINGS = GOOD.replace(
    "**Acceptance**: main が動く。",
    """観測 file はこの形で書く:

```markdown
## observation 1: it ran
- marker: /tmp/x.ran

### Phase 9: not a phase
```

**Acceptance**: main が動く。""",
)


def test_headings_inside_a_fence_do_not_end_a_phase(tmp_path: Path) -> None:
    loaded = phases.load(write(tmp_path, FENCED_HEADINGS))
    assert [p["n"] for p in loaded["phases"]] == [1, 2]
    phase2 = loaded["phases"][1]
    assert phase2["missing"] == []
    assert phase2["executable"] is True
    assert "## observation 1: it ran" in phase2["blocks"]["Interfaces"]


def test_a_fenced_phase_heading_is_not_a_phase(tmp_path: Path) -> None:
    loaded = phases.load(write(tmp_path, FENCED_HEADINGS))
    assert 9 not in [p["n"] for p in loaded["phases"]]
    assert "not a phase" not in loaded["phases"][1]["name"]
