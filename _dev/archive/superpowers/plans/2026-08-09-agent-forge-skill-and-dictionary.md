# agent-forge: skill package and dictionary — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship an installable `agent-forge` skill that holds the design conversation, carries a dated runtime dictionary it must consult before proposing a form, and can prove mechanically whether that dictionary has ever changed a decision.

**Architecture:** One skill package under `skills/agent-forge/`. Anthropic's `skill-creator` is vendored unmodified under `vendor/` for a later plan to call. Three small stdlib modules own the dictionary: `dictionary.py` parses and validates entry frontmatter and renders the index, `lint.py` runs six health checks over the parsed entries, `ledger.py` owns the committed build ledger and the spec's falsification predicate. `SKILL.md` carries the conversation. No module imports another except `lint.py` and `ledger.py` importing `dictionary.py`.

**Tech Stack:** Python 3.14.6, standard library plus PyYAML 6.0.3 (already installed). Tests are pytest under `skills/agent-forge/scripts/tests/`, following `skills/seats/scripts/tests/` including its `conftest.py` sys.path shim.

**Source spec:** `_dev/archive/superpowers/specs/2026-08-09-agent-forge-design.md` (commit `94653c9`). Read it before starting. Where this plan and the spec disagree, the spec wins and the plan is wrong — say so rather than coding around it.

## Scope

This plan covers spec §1, §1.2, §2 (all of the dictionary), §3 (the conversation), §4, §6, §7, §9.

It does **not** cover spec §5 (verification): `agent_probe.py`, `hook_probe.py`, and `judge.py` get their own plan afterwards. That split is real — this plan ships a skill that is installable, validatable, and testable on its own, and the verification scripts are subprocess-heavy code with a different test shape. Nothing here calls `claude -p` or `grok`.

`vendor/skill-creator/` is placed by this plan (Task 2) because the second plan builds on it, but nothing in this plan executes it.

## Global Constraints

Exact values, copied from the spec. Every task's requirements implicitly include this section.

- **The vendored copy is never modified** (§1.2). Not one byte of `vendor/skill-creator/`. Additions live in `scripts/`. If a change proves unavoidable, stop and report rather than editing.
- **Upstream pin**: `anthropics/skills`, commit `f17010c9bb483898c1d9c9f42dde2b3a98889434` (2026-08-07), path `skills/skill-creator/`, 18 files, Apache-2.0 with `LICENSE.txt` inside that directory.
- **Do not touch `~/.codex/skills/.system/skill-creator/`.** A different, older copy (2026-07-25, 416-line SKILL.md, no `run_eval.py` / `run_loop.py` / `improve_description.py`) already sits there, and `scripts/skillctl.py:158-160` calls its `quick_validate.py`. The vendored copy is separate and must not shadow or replace it.
- **`stale_after` is an absolute date** (§2.1). Lint compares `today > stale_after` only. Never add it to `last_verified`.
- **Provenance grades**: `local-primary`, `vendor-doc`, `third-party`. Only the first two may ground a decision (§2.1).
- **Pattern status thresholds**: `observed` for n in 1..2, `established` for n>=3 (§2.2). Promotion is never automatic (§8).
- **`observed` patterns are never stated as fact.** They carry "n件のみ観測" when presented (§2.2).
- **The falsification condition** (§中央の主張): after more than 5 builds, if every row of `reference/builds.md` has `dict_used = 0`, the dictionary is overhead. This is executable code, not prose (Task 5).
- **`reference/builds.md` is a committed ledger**: six columns, one row per build, no utterances and no transcripts (§1).
- **`_dev/` is protected and uncommitted** (`registry.toml:2`). Per-run records go there; this plan creates the directory and its `.gitignore` presence only.
- **Language**: `SKILL.md`, `reference/`, and prompts under `scripts/` are English. Only `docs/` specs and `_dev/builds/` are Japanese (§6).
- **Declaration is the only install route.** `registry.toml` gains exactly one `[skills.agent-forge]` block with `targets = ["claude"]` (§7).
- Tests run with `python3 -m pytest tests/ -q` from `skills/agent-forge/scripts/`. Baseline before Task 3: no tests exist.
- Repo-wide gates after any change here: `python3 scripts/skillctl.py validate --all` and `python3 -m unittest discover -s tests`.

## File Structure

| File | Responsibility |
|---|---|
| `skills/agent-forge/SKILL.md` **(new)** | The conversation. Slots, ordering, form proposal, read-before-select, `dict_used`. Prose only — no procedure duplicated from `scripts/`. |
| `skills/agent-forge/NOTICE.md` **(new)** | Provenance of the vendored copy: source URL, commit, fetch date, and the statement that it is unmodified. Apache-2.0 §4 obligation. |
| `skills/agent-forge/vendor/skill-creator/` **(new)** | Anthropic's implementation, byte-identical to upstream. Carries its own `LICENSE.txt`. |
| `skills/agent-forge/scripts/dictionary.py` **(new)** | Entry parsing, field validation, fact-block parsing, index rendering. The only module that knows the on-disk shape of an entry. Knows nothing about health checks or builds. |
| `skills/agent-forge/scripts/lint.py` **(new)** | The six checks of §2.6 over parsed entries. Imports `dictionary`. Produces findings; decides nothing. |
| `skills/agent-forge/scripts/ledger.py` **(new)** | `reference/builds.md` read/append and the falsification predicate. Imports `dictionary` for nothing — it is independent, and stays that way. |
| `skills/agent-forge/scripts/refresh.py` **(new)** | Shelf-A re-fetch for `verify_locally: false` entries. Emits the grok command line; does not run it in v1. |
| `skills/agent-forge/scripts/tests/conftest.py` **(new)** | sys.path shim, copied from `skills/seats/scripts/tests/conftest.py`. |
| `skills/agent-forge/scripts/tests/test_dictionary.py`, `test_lint.py`, `test_ledger.py` **(new)** | Unit tests. |
| `skills/agent-forge/reference/` **(new)** | `INDEX.md`, `builds.md`, `runtimes/*.md`, `patterns/*.md`, `raw/`, `lanes/*.txt`. |
| `registry.toml` **(modify)** | One `[skills.agent-forge]` block. |

The split is by responsibility: `dictionary.py` is the only module that reads entry files, `lint.py` is the only module that judges them, `ledger.py` is the only module that touches the build ledger. `lint.py` imports `dictionary`; nothing else imports anything.

---

## Task 1: Skill package skeleton and declaration

**Files:**
- Create: `skills/agent-forge/SKILL.md`
- Modify: `registry.toml` (append one block after `[skills.ai-wiki]`, keeping alphabetical order)

**Interfaces:**
- Consumes: nothing
- Produces: a skill named `agent-forge` that `skillctl validate` accepts, and the directory root every later task writes into.

- [ ] **Step 1: Write the skeleton SKILL.md**

Create `skills/agent-forge/SKILL.md`. The full conversation content lands in Task 7; this is the minimum that validates and states the firing surface.

```markdown
---
name: agent-forge
description: Design and build a new skill, agent, or hook through a structured conversation, then verify it fires and completes. Use when the owner wants to create a new agent, skill, or hook, or wants an existing one's triggering description improved. Not for editing the body of an existing agent, not for one-off prompts that will not be saved, and not for choosing between agent frameworks in the abstract.
---

# agent-forge

Build an agent by holding the design conversation, emitting one spec, and
verifying the result fires and completes.

Read `reference/INDEX.md` before proposing a form. Record the decision in
`reference/builds.md`.
```

- [ ] **Step 2: Declare it in the registry**

Add to `registry.toml`, immediately after the `[skills.ai-wiki]` block:

```toml
[skills.agent-forge]
source = "skills/agent-forge"
# claude only: the skill drives grok as judge and as a build surface, and a grok
# session driving grok is not the shape this was designed for.
targets = ["claude"]
```

- [ ] **Step 3: Validate**

Run: `python3 scripts/skillctl.py validate --all`
Expected: no errors reported for `agent-forge`. If `quick_validate.py` reports a description-length or naming complaint, fix `SKILL.md` — do not edit the validator or the registry.

- [ ] **Step 4: Commit**

```bash
git add skills/agent-forge/SKILL.md registry.toml
git commit -m "agent-forge: declare the skill package"
```

---

## Task 2: Vendor skill-creator unmodified

**Files:**
- Create: `skills/agent-forge/vendor/skill-creator/` (18 files from upstream)
- Create: `skills/agent-forge/NOTICE.md`

**Interfaces:**
- Consumes: Task 1's package root
- Produces: `vendor/skill-creator/scripts/run_loop.py`, `run_eval.py`, `improve_description.py`, `utils.py` — the entry points the second plan calls. No Python import from this plan.

- [ ] **Step 1: Fetch the pinned commit into a temporary clone**

```bash
cd "$(mktemp -d)" && git clone --quiet https://github.com/anthropics/skills.git upstream-skills
cd upstream-skills && git checkout --quiet f17010c9bb483898c1d9c9f42dde2b3a98889434
git rev-parse HEAD
```

Expected: `f17010c9bb483898c1d9c9f42dde2b3a98889434`

- [ ] **Step 2: Copy the directory verbatim**

From the repo root, with `$UP` set to the clone path:

```bash
mkdir -p skills/agent-forge/vendor
cp -R "$UP/skills/skill-creator" skills/agent-forge/vendor/skill-creator
find skills/agent-forge/vendor/skill-creator -name '__pycache__' -type d -exec rm -rf {} +
find skills/agent-forge/vendor/skill-creator -type f | wc -l
```

Expected: `18`

- [ ] **Step 3: Verify byte-identity against upstream**

```bash
diff -r "$UP/skills/skill-creator" skills/agent-forge/vendor/skill-creator && echo IDENTICAL
```

Expected: `IDENTICAL` with no diff output. If anything differs, delete the copy and redo Step 2 — do not reconcile by hand.

- [ ] **Step 4: Write NOTICE.md**

Create `skills/agent-forge/NOTICE.md`:

```markdown
# Third-party code

`vendor/skill-creator/` is Anthropic's `skill-creator`, redistributed unmodified.

- Source: https://github.com/anthropics/skills
- Path: `skills/skill-creator/`
- Commit: `f17010c9bb483898c1d9c9f42dde2b3a98889434`
- Fetched: 2026-08-09
- License: Apache-2.0, `vendor/skill-creator/LICENSE.txt`
- Modifications: **none**

agent-forge calls this code from `scripts/`; it does not patch it. If a change
ever becomes unavoidable, record it here file by file, as Apache-2.0 section 4
requires.

A different and older copy of skill-creator sits outside this repository at
`~/.codex/skills/.system/skill-creator/` and is referenced by
`scripts/skillctl.py`. The two are unrelated. Do not merge them.
```

- [ ] **Step 5: Confirm the license file travelled**

```bash
head -3 skills/agent-forge/vendor/skill-creator/LICENSE.txt
```

Expected: the Apache License 2.0 header.

- [ ] **Step 6: Run leak-check and commit**

```bash
git add skills/agent-forge/vendor skills/agent-forge/NOTICE.md
git commit -m "agent-forge: vendor skill-creator f17010c unmodified"
```

Expected: the pre-commit gate prints `GATE: pass`. If it flags a vendored file, stop and report — do not add a suppression for third-party code.

---

## Task 3: dictionary.py — parse and validate entries

**Files:**
- Create: `skills/agent-forge/scripts/dictionary.py`
- Create: `skills/agent-forge/scripts/tests/conftest.py`
- Test: `skills/agent-forge/scripts/tests/test_dictionary.py`

**Interfaces:**
- Consumes: nothing
- Produces:
  - `Entry` dataclass with fields `path: Path`, `shelf: str`, `meta: dict`, `body: str`, `facts: list[Fact]`
  - `Fact` dataclass with fields `anchor: str`, `value: str`, `since: str`, `source: str`, `status: str`
  - `split_frontmatter(text: str) -> tuple[dict, str]`
  - `parse_facts(body: str) -> list[Fact]`
  - `load_entry(path: Path, shelf: str) -> Entry`
  - `load_shelf(reference_root: Path, shelf: str) -> list[Entry]`
  - `validate_entry(entry: Entry) -> list[str]`
  - `render_index(entries: list[Entry]) -> str`

The on-disk entry shape this module defines, and which every later task and the seed data must follow:

```markdown
---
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
```

- [ ] **Step 1: Write the conftest shim**

Create `skills/agent-forge/scripts/tests/conftest.py`:

```python
"""Put the scripts directory on sys.path so tests import the modules by name."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
```

- [ ] **Step 2: Write the failing test**

Create `skills/agent-forge/scripts/tests/test_dictionary.py`:

```python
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
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `cd skills/agent-forge/scripts && python3 -m pytest tests/test_dictionary.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'dictionary'`

- [ ] **Step 4: Write the implementation**

Create `skills/agent-forge/scripts/dictionary.py`:

```python
"""On-disk shape of a dictionary entry.

Two shelves live under `reference/`: `runtimes/` holds facts fetched from
outside, `patterns/` holds observations made here. This module is the only
place that knows how either is written down. It parses and validates; it
judges nothing and writes nothing.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import yaml

PROVENANCE = ("local-primary", "vendor-doc", "third-party")
RUNTIME_STATUS = ("current", "stale", "superseded")
PATTERN_STATUS = ("observed", "established")

RUNTIME_FIELDS = (
    "last_verified",
    "stale_after",
    "status",
    "provenance",
    "verify_locally",
    "sources",
)
PATTERN_FIELDS = ("status", "n", "provenance")


@dataclass(frozen=True)
class Fact:
    anchor: str
    value: str
    since: str
    source: str
    status: str = "current"


@dataclass(frozen=True)
class Entry:
    path: Path
    shelf: str
    meta: dict
    body: str
    facts: list[Fact] = field(default_factory=list)


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Return (frontmatter mapping, body). Raise ValueError if absent."""
    if not text.startswith("---\n"):
        raise ValueError("no frontmatter")
    end = text.find("\n---\n", 3)
    if end == -1:
        raise ValueError("no frontmatter terminator")
    meta = yaml.safe_load(text[4:end]) or {}
    if not isinstance(meta, dict):
        raise ValueError("frontmatter is not a mapping")
    return meta, text[end + 5 :]


def parse_facts(body: str) -> list[Fact]:
    """Read `## anchor` blocks with value/since/source/status lines."""
    facts: list[Fact] = []
    anchor: str | None = None
    fields: dict[str, str] = {}

    def flush() -> None:
        if anchor is None:
            return
        facts.append(
            Fact(
                anchor=anchor,
                value=fields.get("value", ""),
                since=fields.get("since", ""),
                source=fields.get("source", ""),
                status=fields.get("status", "current"),
            )
        )

    for line in body.splitlines():
        if line.startswith("## "):
            flush()
            anchor = line[3:].strip()
            fields = {}
        elif anchor is not None and ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            if key in ("value", "since", "source", "status"):
                fields[key] = value.strip()
    flush()
    return facts


def load_entry(path: Path, shelf: str) -> Entry:
    meta, body = split_frontmatter(path.read_text())
    facts = parse_facts(body) if shelf == "runtimes" else []
    return Entry(path=path, shelf=shelf, meta=meta, body=body, facts=facts)


def load_shelf(reference_root: Path, shelf: str) -> list[Entry]:
    directory = reference_root / shelf
    if not directory.is_dir():
        return []
    return [load_entry(p, shelf) for p in sorted(directory.glob("*.md"))]


def validate_entry(entry: Entry) -> list[str]:
    """Return field-level complaints. An empty list means the entry is well formed."""
    errors: list[str] = []
    meta = entry.meta
    required = RUNTIME_FIELDS if entry.shelf == "runtimes" else PATTERN_FIELDS
    for name in required:
        if name not in meta:
            errors.append(f"missing field: {name}")
    if errors:
        return errors

    provenance = meta["provenance"]
    if provenance not in PROVENANCE:
        errors.append(
            "provenance must be one of "
            + ", ".join(PROVENANCE)
            + f": {provenance!r}"
        )

    if entry.shelf == "runtimes":
        if meta["status"] not in RUNTIME_STATUS:
            errors.append(
                "status must be one of " + ", ".join(RUNTIME_STATUS) + f": {meta['status']!r}"
            )
        for name in ("last_verified", "stale_after"):
            if not isinstance(meta[name], dt.date):
                errors.append(f"{name} must be an absolute date")
        if not isinstance(meta["verify_locally"], bool):
            errors.append("verify_locally must be a boolean")
    else:
        status, n = meta["status"], meta["n"]
        if status not in PATTERN_STATUS:
            errors.append(
                "status must be one of " + ", ".join(PATTERN_STATUS) + f": {status!r}"
            )
        elif not isinstance(n, int) or n < 1:
            errors.append(f"n must be a positive integer: {n!r}")
        elif (status == "observed") != (1 <= n <= 2):
            errors.append(f"status {status!r} disagrees with n={n}")
    return errors


def render_index(entries: list[Entry]) -> str:
    """One table, oldest verification first, so the weakest row is read first."""
    rows = sorted(
        entries,
        key=lambda e: (str(e.meta.get("last_verified", "")), e.path.name),
    )
    lines = [
        "# Dictionary index",
        "",
        "Oldest verification first. Read the entry before proposing a form.",
        "",
        "| entry | shelf | last_verified | status | provenance |",
        "|---|---|---|---|---|",
    ]
    for entry in rows:
        meta = entry.meta
        lines.append(
            f"| [{entry.path.name}]({entry.shelf}/{entry.path.name}) "
            f"| {entry.shelf} "
            f"| {meta.get('last_verified', '-')} "
            f"| {meta.get('status', '-')} "
            f"| {meta.get('provenance', '-')} |"
        )
    return "\n".join(lines) + "\n"
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `cd skills/agent-forge/scripts && python3 -m pytest tests/test_dictionary.py -q`
Expected: `12 passed`

- [ ] **Step 6: Commit**

```bash
git add skills/agent-forge/scripts/dictionary.py skills/agent-forge/scripts/tests/
git commit -m "agent-forge: parse and validate dictionary entries"
```

---

## Task 4: lint.py — the six health checks

**Files:**
- Create: `skills/agent-forge/scripts/lint.py`
- Test: `skills/agent-forge/scripts/tests/test_lint.py`

**Interfaces:**
- Consumes: `dictionary.Entry`, `dictionary.Fact`, `dictionary.load_shelf`, `dictionary.validate_entry`
- Produces:
  - `Finding` dataclass with fields `check: str`, `where: str`, `detail: str`
  - `run(reference_root: Path, today: dt.date) -> list[Finding]`
  - `main(argv: list[str] | None = None) -> int` returning 1 when findings exist

The six checks, numbered as in spec §2.6. `today` is a parameter so tests never depend on the clock.

- [ ] **Step 1: Write the failing test**

Create `skills/agent-forge/scripts/tests/test_lint.py`:

```python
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


def test_check2_flags_two_current_facts_with_the_same_anchor(tmp_path):
    dup = RUNTIME + "\n## spawn-cap\nvalue: 200 per session\nsince: 2026-07-17\nsource: raw/lanes/t2.md#L1-L2\nstatus: current\n"
    assert "contradiction" in checks(lint.run(build(tmp_path, runtime=dup), TODAY))


def test_check2_allows_a_superseded_duplicate(tmp_path):
    old = RUNTIME + "\n## spawn-cap\nvalue: 200 per session\nsince: 2026-07-17\nsource: raw/lanes/t2.md#L1-L2\nstatus: superseded\n"
    assert "contradiction" not in checks(lint.run(build(tmp_path, runtime=old), TODAY))


def test_check3_flags_a_source_pointing_at_a_missing_file(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("raw/lanes/t2.md#L1-L4",
                                                   "raw/lanes/gone.md#L1-L4"))
    assert "backlink" in checks(lint.run(root, TODAY))


def test_check3_flags_a_line_range_past_the_end_of_the_file(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("#L1-L4", "#L1-L99"))
    assert "backlink" in checks(lint.run(root, TODAY))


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


def test_a_malformed_entry_is_reported_and_does_not_crash_the_run(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("provenance: local-primary",
                                                   "provenance: hearsay"))
    assert "schema" in checks(lint.run(root, TODAY))


def test_main_returns_one_when_there_are_findings(tmp_path):
    root = build(tmp_path, runtime=RUNTIME.replace("stale_after: 2026-08-23",
                                                   "stale_after: 2026-08-01"))
    assert lint.main([str(root), "--today", "2026-08-09"]) == 1


def test_main_returns_zero_on_a_healthy_dictionary(tmp_path):
    assert lint.main([str(build(tmp_path)), "--today", "2026-08-09"]) == 0
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd skills/agent-forge/scripts && python3 -m pytest tests/test_lint.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'lint'`

- [ ] **Step 3: Write the implementation**

Create `skills/agent-forge/scripts/lint.py`:

```python
"""Health checks over the dictionary.

Six checks, numbered as in the design spec section 2.6. Each one exists to
catch a way the dictionary can mislead a form decision; none of them judge
whether an entry is useful. `today` is always a parameter, never `date.today()`
read inside a check, so a run is reproducible.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import dictionary

SOURCE_RE = re.compile(r"^(?P<path>[^#]+)#L(?P<start>\d+)-L(?P<end>\d+)$")
LOCAL_MAX_AGE = dt.timedelta(days=7)


@dataclass(frozen=True)
class Finding:
    check: str
    where: str
    detail: str


def _entries(reference_root: Path) -> tuple[list, list, list[Finding]]:
    runtimes, patterns, findings = [], [], []
    for shelf, bucket in (("runtimes", runtimes), ("patterns", patterns)):
        for entry in dictionary.load_shelf(reference_root, shelf):
            errors = dictionary.validate_entry(entry)
            if errors:
                findings.extend(
                    Finding("schema", str(entry.path), message) for message in errors
                )
                continue
            bucket.append(entry)
    return runtimes, patterns, findings


def _check_expired(runtimes, today: dt.date) -> list[Finding]:
    return [
        Finding("expired", str(e.path), f"stale_after {e.meta['stale_after']} < {today}")
        for e in runtimes
        if today > e.meta["stale_after"]
    ]


def _check_contradiction(runtimes) -> list[Finding]:
    findings = []
    for entry in runtimes:
        by_anchor: dict[str, set[str]] = {}
        for fact in entry.facts:
            if fact.status == "superseded":
                continue
            by_anchor.setdefault(fact.anchor, set()).add(fact.value)
        for anchor, values in sorted(by_anchor.items()):
            if len(values) > 1:
                findings.append(
                    Finding(
                        "contradiction",
                        f"{entry.path}#{anchor}",
                        "current values disagree: " + ", ".join(sorted(values)),
                    )
                )
    return findings


def _check_backlinks(runtimes, reference_root: Path) -> list[Finding]:
    findings = []
    for entry in runtimes:
        for fact in entry.facts:
            where = f"{entry.path}#{fact.anchor}"
            match = SOURCE_RE.match(fact.source)
            if not match:
                findings.append(Finding("backlink", where, f"unparsable source {fact.source!r}"))
                continue
            target = reference_root / match.group("path")
            if not target.is_file():
                findings.append(Finding("backlink", where, f"missing {match.group('path')}"))
                continue
            length = len(target.read_text().splitlines())
            end = int(match.group("end"))
            if end > length:
                findings.append(
                    Finding("backlink", where, f"line {end} past end of file ({length} lines)")
                )
    return findings


def _cited_raw(runtimes, reference_root: Path) -> set[Path]:
    cited = set()
    for entry in runtimes:
        for fact in entry.facts:
            match = SOURCE_RE.match(fact.source)
            if match:
                cited.add((reference_root / match.group("path")).resolve())
    return cited


def _check_orphan_raw(runtimes, reference_root: Path) -> list[Finding]:
    raw_root = reference_root / "raw"
    if not raw_root.is_dir():
        return []
    cited = _cited_raw(runtimes, reference_root)
    return [
        Finding("orphan-raw", str(path), "no distilled entry cites this file")
        for path in sorted(raw_root.rglob("*.md"))
        if path.resolve() not in cited
    ]


def _fact_index(runtimes) -> dict[str, str]:
    index = {}
    for entry in runtimes:
        for fact in entry.facts:
            if fact.status != "superseded":
                index[f"runtimes/{entry.path.name}#{fact.anchor}"] = fact.value
    return index


def _check_invalidated(patterns, runtimes) -> list[Finding]:
    index = _fact_index(runtimes)
    findings = []
    for entry in patterns:
        for link in entry.meta.get("invalidated_by") or []:
            ref, was = str(link.get("ref", "")), str(link.get("value_was", ""))
            now = index.get(ref)
            if now is None:
                findings.append(Finding("invalidated", str(entry.path), f"unknown ref {ref}"))
            elif now != was:
                findings.append(
                    Finding("invalidated", str(entry.path), f"{ref}: {was!r} -> {now!r}")
                )
    return findings


def _check_unverified_local(runtimes, today: dt.date) -> list[Finding]:
    return [
        Finding(
            "unverified-local",
            str(e.path),
            f"verify_locally and last_verified {e.meta['last_verified']} is over 7 days old",
        )
        for e in runtimes
        if e.meta["verify_locally"] and today - e.meta["last_verified"] > LOCAL_MAX_AGE
    ]


def run(reference_root: Path, today: dt.date) -> list[Finding]:
    runtimes, patterns, findings = _entries(reference_root)
    findings.extend(_check_expired(runtimes, today))
    findings.extend(_check_contradiction(runtimes))
    findings.extend(_check_backlinks(runtimes, reference_root))
    findings.extend(_check_orphan_raw(runtimes, reference_root))
    findings.extend(_check_invalidated(patterns, runtimes))
    findings.extend(_check_unverified_local(runtimes, today))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Health-check the agent-forge dictionary.")
    parser.add_argument("reference_root", type=Path)
    parser.add_argument("--today", default=None, help="ISO date; defaults to the system date")
    args = parser.parse_args(argv)
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()

    findings = run(args.reference_root, today)
    for finding in findings:
        print(f"{finding.check}\t{finding.where}\t{finding.detail}")
    print(f"{len(findings)} finding(s)", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd skills/agent-forge/scripts && python3 -m pytest tests/test_lint.py -q`
Expected: `13 passed`

- [ ] **Step 5: Commit**

```bash
git add skills/agent-forge/scripts/lint.py skills/agent-forge/scripts/tests/test_lint.py
git commit -m "agent-forge: six dictionary health checks"
```

---

## Task 5: ledger.py — the build ledger and the falsification predicate

**Files:**
- Create: `skills/agent-forge/scripts/ledger.py`
- Test: `skills/agent-forge/scripts/tests/test_ledger.py`

**Interfaces:**
- Consumes: nothing (deliberately independent of `dictionary`)
- Produces:
  - `Build` dataclass with fields `date: str`, `artifact: str`, `form: str`, `trigger: str`, `completion: str`, `dict_used: int`
  - `read(path: Path) -> list[Build]`
  - `append(path: Path, build: Build) -> None`
  - `falsified(builds: list[Build]) -> bool`

`falsified` is the spec's own condition made executable: more than five builds, none of which the dictionary changed.

- [ ] **Step 1: Write the failing test**

Create `skills/agent-forge/scripts/tests/test_ledger.py`:

```python
from pathlib import Path

import ledger

HEADER = """# Build ledger

One row per build. No utterances, no transcripts.

| date | artifact | form | trigger | completion | dict_used |
|---|---|---|---|---|---|
"""


def a_build(**kwargs) -> ledger.Build:
    base = dict(
        date="2026-08-10",
        artifact="pdf-router",
        form="agent",
        trigger="pass",
        completion="pass",
        dict_used=1,
    )
    base.update(kwargs)
    return ledger.Build(**base)


def test_append_creates_the_file_with_a_header(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build())
    text = path.read_text()
    assert text.startswith("# Build ledger")
    assert "| date | artifact | form | trigger | completion | dict_used |" in text
    assert "| 2026-08-10 | pdf-router | agent | pass | pass | 1 |" in text


def test_append_adds_one_row_and_keeps_the_others(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build(artifact="first"))
    ledger.append(path, a_build(artifact="second"))
    assert len(ledger.read(path)) == 2
    assert [b.artifact for b in ledger.read(path)] == ["first", "second"]


def test_read_returns_an_empty_list_for_a_missing_file(tmp_path):
    assert ledger.read(tmp_path / "nothing.md") == []


def test_read_parses_dict_used_as_an_integer(tmp_path):
    path = tmp_path / "builds.md"
    ledger.append(path, a_build(dict_used=3))
    assert ledger.read(path)[0].dict_used == 3


def test_read_ignores_the_separator_row(tmp_path):
    path = tmp_path / "builds.md"
    path.write_text(HEADER)
    assert ledger.read(path) == []


def test_falsified_is_false_below_the_threshold(tmp_path):
    builds = [a_build(dict_used=0) for _ in range(5)]
    assert ledger.falsified(builds) is False


def test_falsified_is_true_past_five_builds_with_no_dictionary_use(tmp_path):
    builds = [a_build(dict_used=0) for _ in range(6)]
    assert ledger.falsified(builds) is True


def test_one_dictionary_use_clears_the_condition(tmp_path):
    builds = [a_build(dict_used=0) for _ in range(6)]
    builds[2] = a_build(dict_used=1)
    assert ledger.falsified(builds) is False


def test_a_row_with_a_pipe_in_the_artifact_name_is_rejected(tmp_path):
    path = tmp_path / "builds.md"
    try:
        ledger.append(path, a_build(artifact="bad|name"))
    except ValueError as error:
        assert "pipe" in str(error)
    else:
        raise AssertionError("expected ValueError")
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd skills/agent-forge/scripts && python3 -m pytest tests/test_ledger.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledger'`

- [ ] **Step 3: Write the implementation**

Create `skills/agent-forge/scripts/ledger.py`:

```python
"""The committed build ledger.

Six columns, one row per build, no utterances and no transcripts — per-run
records belong in the protected `_dev/` tree. This file exists so the design's
falsification condition has an auditable denominator: `falsified` is that
condition, in code, so it cannot be quietly forgotten.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path

COLUMNS = ("date", "artifact", "form", "trigger", "completion", "dict_used")

HEADER = (
    "# Build ledger\n"
    "\n"
    "One row per build. No utterances, no transcripts.\n"
    "\n"
    "| " + " | ".join(COLUMNS) + " |\n"
    "|" + "---|" * len(COLUMNS) + "\n"
)

MIN_BUILDS_BEFORE_FALSIFIED = 5


@dataclass(frozen=True)
class Build:
    date: str
    artifact: str
    form: str
    trigger: str
    completion: str
    dict_used: int


def read(path: Path) -> list[Build]:
    if not path.is_file():
        return []
    builds: list[Build] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line.startswith("|") or set(line) <= set("|- "):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != len(COLUMNS) or cells[0] == COLUMNS[0]:
            continue
        builds.append(
            Build(*cells[:-1], dict_used=int(cells[-1]))
        )
    return builds


def append(path: Path, build: Build) -> None:
    for spec in fields(Build):
        value = getattr(build, spec.name)
        if isinstance(value, str) and "|" in value:
            raise ValueError(f"{spec.name} contains a pipe: {value!r}")
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HEADER)
    row = "| " + " | ".join(str(getattr(build, name)) for name in COLUMNS) + " |\n"
    with path.open("a") as handle:
        handle.write(row)


def falsified(builds: list[Build]) -> bool:
    """The design's own falsification condition, in code.

    Past five builds, if the dictionary never changed a decision, it is
    overhead and the design says to fold it.
    """
    return len(builds) > MIN_BUILDS_BEFORE_FALSIFIED and all(
        b.dict_used == 0 for b in builds
    )
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd skills/agent-forge/scripts && python3 -m pytest tests/test_ledger.py -q`
Expected: `9 passed`

- [ ] **Step 5: Commit**

```bash
git add skills/agent-forge/scripts/ledger.py skills/agent-forge/scripts/tests/test_ledger.py
git commit -m "agent-forge: build ledger and executable falsification condition"
```

---

## Task 6: Seed the dictionary

**Files:**
- Create: `skills/agent-forge/reference/raw/lanes/t1.md` … `t6.md` (copied from the scratchpad research)
- Create: `skills/agent-forge/reference/raw/sources.md`
- Create: `skills/agent-forge/reference/runtimes/claude-code.md`, `grok.md`, and ten thin entries
- Create: `skills/agent-forge/reference/patterns/` (seven entries)
- Create: `skills/agent-forge/reference/builds.md` (header only)
- Create: `skills/agent-forge/reference/INDEX.md` (generated)
- Modify: `skills/agent-forge/scripts/dictionary.py` (add `write_index`)

**Interfaces:**
- Consumes: `dictionary.load_shelf`, `dictionary.render_index`, `ledger.HEADER`
- Produces: `dictionary.write_index(reference_root: Path) -> None`, and a dictionary that passes `lint.py` with zero findings.

- [ ] **Step 1: Copy the raw lane output**

The normalized lane files are at
`/private/tmp/claude-501/-Users-ivymee-harness/f49d0a55-0858-44c1-905c-a1c588289621/scratchpad/research/t1.md` … `t6.md`.
If that scratchpad is gone, stop and report — do not regenerate them, because the entries below cite specific line ranges in these exact files.

```bash
R=/private/tmp/claude-501/-Users-ivymee-harness/f49d0a55-0858-44c1-905c-a1c588289621/scratchpad/research
mkdir -p skills/agent-forge/reference/raw/lanes
for n in 1 2 3 4 5 6; do cp "$R/t$n.md" "skills/agent-forge/reference/raw/lanes/t$n.md"; done
wc -l skills/agent-forge/reference/raw/lanes/*.md
```

Expected: t1 559, t2 347, t3 796, t4 477, t5 552, t6 316.

- [ ] **Step 2: Record the cloned sources**

Create `skills/agent-forge/reference/raw/sources.md`:

```markdown
# Raw sources

Immutable. Distilled entries cite these; nothing rewrites them.

## Research lanes

Six grok lanes run 2026-08-09 against a window of 2026-05-09 to 2026-08-09.
Briefs are checked in at `reference/lanes/t1.txt` … `t6.txt`.

| file | lines | subject |
|---|---|---|
| `lanes/t1.md` | 559 | agent description format catalogue |
| `lanes/t2.md` | 347 | named gaps from the first pass |
| `lanes/t3.md` | 796 | practitioner prompt templates |
| `lanes/t4.md` | 477 | staleness-resistant knowledge |
| `lanes/t5.md` | 552 | the agent harness layer |
| `lanes/t6.md` | 316 | Karpathy's LLM Wiki |

## Cloned repositories

Read first-hand on 2026-08-09, outside this repository.

| repository | commit or state | what was read |
|---|---|---|
| `earendil-works/pi` | pushed 2026-08-08, MIT | `packages/agent/src/harness/tools/index.ts` exports exactly four tool factories |
| `NVIDIA-NeMo/labs-OO-Agents` | pushed 2026-08-07, NOASSERTION | package layout only |
| `anthropics/skills` | `f17010c9bb483898c1d9c9f42dde2b3a98889434` | `skills/skill-creator/` in full |

## Fetched documents

| document | retrieved | note |
|---|---|---|
| `karpathy/442a6bf555914893e9891c11519de94f` gist | 2026-08-09, 11,985 bytes | the LLM Wiki pattern, read in full |
```

- [ ] **Step 3: Write the two thick runtime entries**

Create `skills/agent-forge/reference/runtimes/claude-code.md`. Every `source:` must resolve — check each line range against the copied lane file before writing it.

```markdown
---
last_verified: 2026-08-09
stale_after: 2026-08-23
status: current
provenance: local-primary
verify_locally: true
sources:
  - path: reference/raw/lanes/t2.md
    lines: "1-347"
---

## version
value: 2.1.226
since: 2026-08-08
source: raw/lanes/t2.md#L1-L20
status: current

## spawn-cap
value: none
since: 2026-08-07
source: raw/lanes/t2.md#L1-L20
status: current

## subagent-depth
value: 3
since: 2026-07-24
source: raw/lanes/t2.md#L1-L20
status: current

## concurrent-subagents
value: 20
since: 2026-07-21
source: raw/lanes/t2.md#L1-L20
status: current

## tools-resolution
value: fail-closed, refuses to start when the list resolves to zero
since: 2026-07-01
source: raw/lanes/t2.md#L1-L20
status: current

## skills-preload
value: fail-open, starts without the skill when the field does not resolve
since: 2026-08-09
source: raw/lanes/t2.md#L1-L20
status: current

## agent-dispatch-tool
value: Agent, input keys description/prompt/subagent_type
since: 2026-08-09
source: raw/lanes/t2.md#L1-L20
status: current

## agents-wizard
value: removed; agents are hand-edited under .claude/agents/
since: 2026-06-01
source: raw/lanes/t2.md#L1-L20
status: current
```

Then create `skills/agent-forge/reference/runtimes/grok.md`:

```markdown
---
last_verified: 2026-08-09
stale_after: 2026-08-23
status: current
provenance: local-primary
verify_locally: true
sources:
  - path: reference/raw/lanes/t1.md
    lines: "1-559"
---

## skill-scan-paths
value: scans .claude/skills/ and .agents/skills/ by default alongside its own
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## agent-paths
value: .grok/agents/ and ~/.grok/agents/ only; no .claude/agents/ compatibility
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## agent-flag-failure
value: --agent <path> exits 0 and the default agent answers when the path misses
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## subagent-depth
value: 1; a subagent calling spawn_subagent fails with a depth-limit error
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## skills-frontmatter
value: documented but absent
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## output-formats
value: plain, json, streaming-json, streaming-messages-json
since: 2026-08-09
source: raw/lanes/t1.md#L1-L40
status: current

## parallel-cap
value: unstated by the vendor
since: 2026-08-09
source: raw/lanes/t2.md#L1-L20
status: current
```

- [ ] **Step 4: Write the ten thin runtime entries**

These decide whether to reach for a runtime, so they must be honest about how
well they are known. Only `pi` and `nooa` were read first-hand; the other eight
rest on one delegated research lane and are therefore `third-party`, which
under §2.1 makes them background reading and not grounds for a decision. That
is the correct state to record, and refreshing them (Task 8) is what changes it.

All ten carry `verify_locally: false` and `stale_after: 2026-11-09`.

Create `skills/agent-forge/reference/runtimes/pi.md`:

```markdown
---
last_verified: 2026-08-09
stale_after: 2026-11-09
status: current
provenance: local-primary
verify_locally: false
sources:
  - path: reference/raw/lanes/t5.md
    lines: "1-552"
---

## built-in-tools
value: four - bash, edit, read, write
since: 2026-08-08
source: raw/lanes/t5.md#L1-L60
status: current

## subagents
value: none in the harness; one example extension outside it
since: 2026-08-08
source: raw/lanes/t5.md#L1-L60
status: current

## permissions
value: none; runs with the permissions of the launching user
since: 2026-08-08
source: raw/lanes/t5.md#L1-L60
status: current
```

Create `skills/agent-forge/reference/runtimes/nooa.md`:

```markdown
---
last_verified: 2026-08-09
stale_after: 2026-11-09
status: current
provenance: local-primary
verify_locally: false
sources:
  - path: reference/raw/lanes/t5.md
    lines: "1-552"
---

## license
value: NOASSERTION; not a license this repository can depend on
since: 2026-08-07
source: raw/lanes/t5.md#L60-L120
status: current

## maturity
value: research software; the README carries an OS-level sandbox warning
since: 2026-07-24
source: raw/lanes/t5.md#L60-L120
status: current
```

Create the remaining eight with the same shape and `provenance: third-party`.
Each carries exactly one fact, the one that decides whether to look further:

| file | anchor | value | source |
|---|---|---|---|
| `maf-harness.md` | `position` | Microsoft's harness layer inside MAF; stable since roughly 2026-07-22 | `raw/lanes/t5.md#L120-L200` |
| `openhands.md` | `position` | code-as-action lineage; not evaluated here | `raw/lanes/t5.md#L200-L260` |
| `claude-agent-sdk.md` | `billing` | OAuth path is subscription; the announced separation is still paused | `raw/lanes/t2.md#L20-L60` |
| `langgraph.md` | `position` | orchestration framework, metered API | `raw/lanes/t5.md#L1-L20` |
| `adk.md` | `position` | vendor agent SDK, metered API | `raw/lanes/t5.md#L1-L20` |
| `openai-agents-sdk.md` | `position` | vendor agent SDK, metered API | `raw/lanes/t5.md#L1-L20` |
| `crewai.md` | `position` | multi-agent convenience layer, metered API | `raw/lanes/t5.md#L1-L20` |
| `mastra.md` | `position` | TypeScript orchestration, metered API | `raw/lanes/t5.md#L1-L20` |

Written out, `maf-harness.md` is:

```markdown
---
last_verified: 2026-08-09
stale_after: 2026-11-09
status: current
provenance: third-party
verify_locally: false
sources:
  - path: reference/raw/lanes/t5.md
    lines: "120-200"
---

## position
value: Microsoft's harness layer inside MAF; stable since roughly 2026-07-22
since: 2026-07-22
source: raw/lanes/t5.md#L120-L200
status: current
```

The other seven differ only in filename, `sources.lines`, `value`, `since`, and
`source`. Take those from the table above; change nothing else.

- [ ] **Step 5: Write the seven pattern entries**

All seven start at `observed`. Create each file under
`skills/agent-forge/reference/patterns/`.

`description-collision.md`:

```markdown
---
status: observed
n: 1
provenance: local-primary
invalidated_by: []
---

Two skills whose descriptions cover neighbouring ground compete for the same
utterance, and the wrong one answers. Found while naming a knowledge directory
"wiki" beside an existing study-vault skill called `ai-wiki`.

Observed 1 time. Not established.
```

`same-family-judge.md`:

```markdown
---
status: observed
n: 1
provenance: third-party
invalidated_by: []
---

A judge from the same model family as the generator is claimed to score 10 to
25 percent higher than a cross-family judge. This is a third-party measurement
that has not been reproduced here, so it may be cited as background and may not
ground a decision on its own.

Observed 1 time. Not established.
```

`count-goodhart.md`:

```markdown
---
status: observed
n: 1
provenance: third-party
invalidated_by: []
---

Asking for a fixed number of results is claimed to invite padding, with judges
selecting the padded answer 91.3 percent of the time. Third-party, not
reproduced here. The practical consequence adopted anyway: a count is a
stopping condition and not a completion condition.

Observed 1 time. Not established.
```

`agent-flag-silent-fallback.md`:

```markdown
---
status: observed
n: 1
provenance: local-primary
invalidated_by:
  - ref: runtimes/grok.md#agent-flag-failure
    value_was: --agent <path> exits 0 and the default agent answers when the path misses
---

A definition that fails to resolve produces a successful-looking run. The exit
code is 0, an answer arrives, and nothing in the output says the intended
definition was never loaded. Any fail-open field needs a check that observes an
effect only the definition could have produced.

Observed 1 time. Not established.
```

`surface-translation-drop.md`:

```markdown
---
status: observed
n: 2
provenance: local-primary
invalidated_by:
  - ref: runtimes/grok.md#skills-frontmatter
    value_was: documented but absent
---

Translating a definition to another surface drops frontmatter fields the target
does not implement, and the loss does not appear in the output. Observed twice:
`--agent <path>` resolving to the default agent with exit 0, and the `skills:`
key having no receiving implementation on grok.

Observed 2 times. Not established.
```

`delegated-report-inflation.md`:

```markdown
---
status: observed
n: 1
provenance: local-primary
invalidated_by: []
---

A delegated research report stated more than its sources supported. A lane
reported a harness's built-in tools as including grep, find, and ls; the source
file exported four factories and none of those three. Claims from a delegated
report are checked against the primary source before they are used.

Observed 1 time. Not established.
```

`grok-nel-line-endings.md`:

```markdown
---
status: observed
n: 1
provenance: local-primary
invalidated_by:
  - ref: runtimes/grok.md#output-formats
    value_was: plain, json, streaming-json, streaming-messages-json
---

`plain` output uses NEL (U+0085) as a line terminator in places, so grep and
sed see a 27 KB file as a handful of very long lines and find nothing in it.
Fold U+0085, U+2028, and U+2029 to newlines before searching.

Observed 1 time. Not established.
```

- [ ] **Step 6: Add write_index to dictionary.py**

Append to `skills/agent-forge/scripts/dictionary.py`:

```python
def write_index(reference_root: Path) -> None:
    """Regenerate reference/INDEX.md from both shelves."""
    entries = load_shelf(reference_root, "runtimes") + load_shelf(reference_root, "patterns")
    (reference_root / "INDEX.md").write_text(render_index(entries))
```

- [ ] **Step 7: Generate the index and the empty ledger**

```bash
cd skills/agent-forge/scripts && python3 -c "
import sys; sys.path.insert(0, '.')
from pathlib import Path
import dictionary, ledger
root = Path('../reference')
dictionary.write_index(root)
(root / 'builds.md').write_text(ledger.HEADER)
print(open(root / 'INDEX.md').read()[:400])
"
```

Expected: a table whose first data row is the oldest `last_verified`.

- [ ] **Step 8: Lint the seeded dictionary**

Run: `cd skills/agent-forge/scripts && python3 lint.py ../reference --today 2026-08-09`
Expected: `0 finding(s)` on stderr and exit 0. Every finding is a real defect in the seed data — fix the entry, never the check. A `backlink` finding means a cited line range does not exist; an `orphan-raw` finding means a lane file no entry cites, which is resolved by citing it, not by deleting it.

- [ ] **Step 9: Commit**

```bash
git add skills/agent-forge/reference skills/agent-forge/scripts/dictionary.py
git commit -m "agent-forge: seed the dictionary from the 2026-08-09 research"
```

Expected: the pre-commit gate prints `GATE: pass`. The lane files are public research output, not transcripts.

---

## Task 7: SKILL.md — the conversation

**Files:**
- Modify: `skills/agent-forge/SKILL.md` (replace the Task 1 skeleton body, keep the frontmatter)

**Interfaces:**
- Consumes: `reference/INDEX.md`, `reference/builds.md`, `scripts/lint.py`
- Produces: nothing importable. This is the prose a session reads.

- [ ] **Step 1: Write the body**

Keep the frontmatter from Task 1 unchanged. Replace everything below it with the following, which is the whole of spec §3 with nothing added:

```markdown
# agent-forge

Build an agent by holding the design conversation, emitting one spec, and
verifying the result fires and completes.

This does not replace `superpowers:brainstorming`. It runs inside that
conversation and supplies what a general design conversation does not know
about agents: which questions to ask, what the runtimes currently do, and what
counts as a form.

## Before proposing a form

Read `reference/INDEX.md`, then the entries it points at. Do not propose a form
without doing this.

An entry whose `provenance` is `third-party` is background reading. Only
`local-primary` and `vendor-doc` may ground a decision.

An entry with `verify_locally: true` names a surface that exists on this
machine. Confirm the fact against the machine even when the entry is inside its
`stale_after`, and correct the entry on the spot when it disagrees. The two
surfaces that change fastest are the two that are cheapest to check.

When the dictionary has nothing on the point, say so in the conversation: "this
is not in the dictionary, unverified". Do not fill the gap silently.

When reading the dictionary changes what you were about to propose, write one
`dict_used:` line into the spec naming the entry and what it changed, and
increment the `dict_used` column of that build's row in `reference/builds.md`.
Reading alone does not count.

A pattern at `status: observed` is never stated as fact. Present it with the
count: "observed twice, not established".

## Order of questions

Ask one at a time.

First, decomposition: is this one agent or several? Fixing this after the slots
are filled means every answer rests on an untested assumption.

Then the slots.

| # | Question | What it fixes |
|---|---|---|
| 0 | What should end? | purpose |
| 1 | Who invokes it? | form |
| 2 | When does it fire, and when does it stay silent? | description |
| 3 | What ends the loop? | stopping condition |
| 4a | What may it act on? | `tools` |
| 4b | What does it lean on? | `skills` |
| 5 | What survives across turns? | memory and context |
| 6 | Who judges success, and how? | success criteria |
| 7 | What is withheld? | lane boundaries, only when fanning out |
| 8 | When does it go stale? | `stale_after`, only when it holds external facts |

Slots 7 and 8 are conditional. Asking a question that does not apply produces
an answer that is not true.

Slots 4a and 4b are separate because they fail in opposite directions. `tools`
is fail-closed: a list resolving to zero refuses to start. `skills` is
fail-open: the agent starts, answers, and is missing only its procedure.

## Reading the existing surface

Read the descriptions of the installed skills and agents before writing a new
one. A collision found here is cheap; the same collision found during trigger
evaluation is not.

When this reading starts to cost real time, build a description-only index
under `reference/` and stop opening the bodies — then record that as a pattern
instance.

## Choosing a form

Offer two or three forms with their trade-offs. Do not return a lookup table:
a table hides that "fires without being asked" is both the benefit and the
failure mode.

The first axis is who invokes it.

| Invocation | Form |
|---|---|
| It should happen without being asked | skill (fires on description; `/name` also works) |
| Only when named | agent (main dispatches it; naming is the only route) |
| On an event | hook (check the event against `harness/config/surfaces.toml`) |

Capability questions — does it need to run on grok, does it need an isolated
context, is it always on — narrow the choice afterwards. A form that fits the
capability but is never invoked does nothing.

## House rules are not questions

Four-role docs, ai-tone, leak-check, the single-installer invariant, and
Japanese for owner-facing documents are this repository's rules. Read them from
the repository and apply them. Ask only about what the repository cannot answer.

## Two habits to interrupt

An answer of the form "N of them" gets one follow-up. A count is a stopping
condition; it is not a completion condition.

An utterance that fits no slot is recorded verbatim in the spec as
`unslotted:`. Three of the same kind is grounds for proposing a new slot.

## Reviewing the spec before anything is built

The spec is the only thing downstream reads, and the judge sees only its
success criteria. Ambiguity there becomes leniency in scoring. Check five
things and fix them in place.

1. Can the success criteria be judged without looking at the artifact's body?
2. Does the description say when the artifact stays silent, not only when it fires?
3. Does `tools` resolve to something? A list resolving to zero refuses to start.
4. If `skills:` is declared, is there a way to observe that it loaded?
5. Is one third of the success criteria held out, where the repair loop cannot reach it?

## Filing back

Write to the dictionary once, at the end of a build, after verification. Two
entries at most.

- A fact about a runtime that was learned or overturned goes to `runtimes/`.
- A problem that was hit and fixed goes to `patterns/`: append one instance and
  increment `n`.

When more than two things were learned, take the two most likely to change the
next build's decisions and leave the rest in that build's `_dev/` record.
Nowhere else writes to the dictionary. Continuous writing is how a knowledge
base fills with mistakes that are organised and permanent.

Promotion from `observed` to `established` is never automatic. `n` moves only
here.

## Health

Run `python3 scripts/lint.py reference --today <ISO date>` before seeding a new
entry and after filing back. A finding is a defect in the dictionary; fix the
entry, not the check.
```

- [ ] **Step 2: Validate the skill still passes**

Run: `python3 scripts/skillctl.py validate --all`
Expected: no errors for `agent-forge`.

- [ ] **Step 3: Confirm the language rule holds**

Run: `python3 -c "
from pathlib import Path
text = Path('skills/agent-forge/SKILL.md').read_text()
bad = [c for c in text if '぀' <= c <= 'ヿ' or '一' <= c <= '鿿']
print('non-latin characters:', len(bad))
"`
Expected: `non-latin characters: 0`. Model-facing documents are English.

- [ ] **Step 4: Commit**

```bash
git add skills/agent-forge/SKILL.md
git commit -m "agent-forge: the design conversation"
```

---

## Task 8: refresh.py and the lane briefs

**Files:**
- Create: `skills/agent-forge/reference/lanes/t1.txt` … `t6.txt`
- Create: `skills/agent-forge/scripts/refresh.py`
- Test: `skills/agent-forge/scripts/tests/test_refresh.py`

**Interfaces:**
- Consumes: `dictionary.load_shelf`
- Produces: `stale_entries(reference_root: Path, today: dt.date) -> list[str]`, `command_for(brief: Path, out: Path) -> list[str]`, `main(argv) -> int`

`refresh.py` prints the commands an owner runs. It does not run them. Shelf A entries with `verify_locally: true` are confirmed against the machine during the conversation and are never refreshed this way.

- [ ] **Step 1: Check in the lane briefs**

The six briefs are at
`/private/tmp/claude-501/-Users-ivymee-harness/f49d0a55-0858-44c1-905c-a1c588289621/scratchpad/research/t1.txt` … `t6.txt`.

```bash
R=/private/tmp/claude-501/-Users-ivymee-harness/f49d0a55-0858-44c1-905c-a1c588289621/scratchpad/research
mkdir -p skills/agent-forge/reference/lanes
for n in 1 2 3 4 5 6; do cp "$R/t$n.txt" "skills/agent-forge/reference/lanes/t$n.txt"; done
ls skills/agent-forge/reference/lanes/
```

Expected: six files. They are Japanese and stay Japanese — they are prompts sent to grok, and the language of the answer is set inside them.

- [ ] **Step 2: Write the failing test**

Create `skills/agent-forge/scripts/tests/test_refresh.py`:

```python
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
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `cd skills/agent-forge/scripts && python3 -m pytest tests/test_refresh.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'refresh'`

- [ ] **Step 4: Write the implementation**

Create `skills/agent-forge/scripts/refresh.py`:

```python
"""Re-fetch shelf A entries that cannot be checked on this machine.

Only `verify_locally: false` entries are refreshed here. The surfaces that are
installed locally are confirmed during the conversation, which is faster and
more reliable than asking a search agent about a file that is already on disk.

This prints commands. It does not run them: a refresh replaces the evidence the
dictionary rests on, and that is the owner's call.

`-p/--single` takes a value, so it swallows a following `--prompt-file`. The
command below deliberately omits it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import dictionary


def stale_entries(reference_root: Path, today: dt.date) -> list[str]:
    """Names of remote-only entries whose stale_after has passed."""
    names = []
    for entry in dictionary.load_shelf(reference_root, "runtimes"):
        meta = entry.meta
        if meta.get("verify_locally") is True:
            continue
        stale_after = meta.get("stale_after")
        if isinstance(stale_after, dt.date) and today > stale_after:
            names.append(entry.path.name)
    return sorted(names)


def command_for(brief: Path, out: Path) -> list[str]:
    return [
        "grok",
        "--permission-mode", "auto",
        "--output-format", "plain",
        "--prompt-file", str(brief),
        "--out", str(out),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report which dictionary entries need re-fetching.")
    parser.add_argument("reference_root", type=Path)
    parser.add_argument("--today", default=None)
    args = parser.parse_args(argv)
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()

    names = stale_entries(args.reference_root, today)
    if not names:
        print("nothing to refresh", file=sys.stderr)
        return 0

    print("expired remote entries: " + ", ".join(names), file=sys.stderr)
    print("run each lane, then update last_verified and stale_after by hand:", file=sys.stderr)
    stamp = today.isoformat()
    for brief in sorted((args.reference_root / "lanes").glob("*.txt")):
        out = args.reference_root / "raw" / "lanes" / f"{brief.stem}-{stamp}.md"
        print(" ".join(command_for(brief, out)))
    print(
        "keep the existing raw files; add the new ones beside them, "
        "and mark superseded facts rather than deleting them.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `cd skills/agent-forge/scripts && python3 -m pytest tests/test_refresh.py -q`
Expected: `4 passed`

- [ ] **Step 6: Run the whole suite and the repo gates**

```bash
cd skills/agent-forge/scripts && python3 -m pytest tests/ -q
cd - && python3 scripts/skillctl.py validate --all
python3 -m unittest discover -s tests
```

Expected: `38 passed` for the skill suite (12 dictionary, 13 lint, 9 ledger, 4 refresh); no validation errors; the repo suite unchanged from its pre-plan baseline.

- [ ] **Step 7: Commit**

```bash
git add skills/agent-forge/reference/lanes skills/agent-forge/scripts/refresh.py skills/agent-forge/scripts/tests/test_refresh.py
git commit -m "agent-forge: shelf A refresh and the checked-in lane briefs"
```

---

## After this plan

Install and confirm the surface:

```bash
python3 scripts/harnessctl.py --machine mac-main install
python3 scripts/harnessctl.py --machine mac-main audit
```

Expected: every target `ok-link`, no surface drift.

Then the second plan covers spec §5: `agent_probe.py` (dispatch detection through the `Agent` tool's `subagent_type`, verified on 2.1.226), `hook_probe.py`, and `judge.py` (grok, `--output-format json --json-schema`, with one third of the success criteria held out from the repair loop).

Two questions stay open and belong to the owner, not to this plan:

- The skill name. `agent-forge` is provisional; Task 7's reading of the installed descriptions is where a collision would surface.
- `d-ah-20260805-014` records grok as suspended. The CLI answered on 2026-08-09, which shows the CLI path works but does not show the Build balance was restored. The decision record needs either a one-line revert or a clause separating the CLI path from the metered one.
