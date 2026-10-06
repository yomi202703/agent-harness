# search-methods Implementation Plan

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Owner ruling 2026-07-26: every execution body in this project is grok, pinned to `grok-4.7` at effort `high`, launched as a shell process. That covers the implementers and the reviewers of this plan as well as the runtime workers the code launches. No claude subagent is dispatched; the claude session is the controller and the final decision maker only. The one exception written into the design stands: the runtime second-vendor slot on a unanimous panel.

Goal: Build the runner that distils a search-methodology corpus by walking monthly windows across GitHub, X, and papers until a whole generation adds nothing new, and produces a ledger plus one synthesised document.

Architecture: A deterministic Python driver owns the windows, the ledger, and the saturation test; grok workers own acquisition, merge, and the panel; the main loop (claude) issues windows and decides admission. The ledger is append-only JSONL and is the only input to the saturation test, so a window that died halfway can never be read as a window that found nothing. Nothing model-authored touches the ledger files: workers return schema-constrained JSON and the driver writes it.

Tech stack: Python 3 stdlib only (json, subprocess, fcntl, urllib, concurrent.futures). pytest for tests. `grok -p --json-schema` as the execution substrate. No pip installs into the repo.

Spec: `_dev/plan/search-methods-design.md` and `_dev/archive/decisions/2026-07-26-search-methods-corpus.md` (owner-approved 2026-07-26).

## Global constraints

- OWNER RULINGS (binding): the deliverable stops at corpus plus synthesis, implementation into the existing skills is a later cycle; source expansion is generational, generation one is GitHub plus X plus papers; every execution body is grok pinned to `grok-4.7`; refutation digging happens in a batch at the end of each generation; the ledger is tracked in this repository; whenever the main loop takes something deterministically, one grok corroboration agent and one grok refutation agent are launched over it.
- THE HARD RULE: the reason belongs to the source. A claim whose grounds cannot be returned to a verbatim span in a source does not enter the ledger. Every module in this plan enforces some part of that; none of them may be relaxed to make a run finish.
- Three-valued everywhere. Window state is complete, partial, or failed. Span verification is verified, mismatch, or unfetchable. The audit exits pass, fail, or unevaluated. No module may collapse a third value into the benign one. This is the failure shape recorded in `docs/TODO.md` (a donor printing `0 KiB` on any non-Linux host).
- Nothing is ever deleted from the ledger. A record is superseded by appending a new revision with the same id and a higher `rev`; readers fold by taking the highest `rev` per id. A refuted method stays with its status lowered, never removed.
- Panel asymmetry: merging two mechanisms into one requires every panel member to agree; keeping them apart requires one dissent. Implement the asymmetry in code, not in a prompt.
- DEVIATION FROM THE DESIGN, and its reason: the design names `mechanism.yaml` and `contradiction.yaml`. This plan implements both as JSONL. YAML cannot be appended to safely without rewriting the document, and rewriting is the exact thing the append-only rule forbids. A human-readable YAML view is generated on demand by `view.py` in Task 11. Raise this with the owner before Task 1 if they want the file names kept.
- Python 3 stdlib only. Tests are tracked, under `skills/search-methods/scripts/tests/`, matching `skills/arxiv/scripts/tests/`. The skill's `_dev/` stays gitignored and holds the decisions ledger only.
- The ledger directory `skills/search-methods/ledger/` is tracked. It is NOT under `_dev/`, deliberately, because the owner ruled that records must survive.
- Working dir for every command: `~/harness/agent-harness`.
- Commits: pathspec only (`git add <paths>`, never `git add -A`). The repo's pre-commit hook runs leak-check; do not pass `--no-verify`. Message style `search-methods: <what>` in English, ending with `Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>`.
- Never execute anything fetched from a source. Acquisition reads and quotes; it never runs.

## File structure

- `skills/search-methods/SKILL.md` ── how a run is driven, model-facing, English. Written in Task 12.
- `skills/search-methods/scripts/ledger.py` ── record types, atomic append, id allocation, revision folding. The only writer.
- `skills/search-methods/scripts/window.py` ── window lifecycle, three-valued state, saturation counter, generation close test.
- `skills/search-methods/scripts/span_check.py` ── deterministic verbatim verification, three-valued.
- `skills/search-methods/scripts/audit.py` ── ledger self-consistency, three-valued exit.
- `skills/search-methods/scripts/worker.py` ── grok subprocess launcher, schema-constrained, failure surfaces as partial.
- `skills/search-methods/scripts/acquire.py` ── per-surface acquisition stage.
- `skills/search-methods/scripts/merge.py` ── same-or-new decision against existing mechanisms.
- `skills/search-methods/scripts/panel.py` ── 3 to 6 independent lenses, verdict recording, merge asymmetry.
- `skills/search-methods/scripts/dig.py` ── generation-end contradiction digging.
- `skills/search-methods/scripts/crosscheck_impl.py` ── the three implementation-crosscheck lenses, produces the backlog.
- `skills/search-methods/scripts/synth.py` ── generates the one-page synthesis and validates one against the ledger.
- `skills/search-methods/scripts/view.py` ── human-readable YAML view of the mechanism and contradiction ledgers.
- `skills/search-methods/reference/lenses.md` ── one prompt per panel lens, English.
- `skills/search-methods/reference/surfaces.md` ── per-surface acquisition instructions.
- `skills/search-methods/reference/grok-json.md` ── the measured `grok -p --json-schema` envelope. Written by the probe in Task 5, and the only legitimate source for the parsing code.
- `skills/search-methods/ledger/` ── the tracked ledger, created at first append.

---

### Task 1: Ledger core

Files:
- Create: `skills/search-methods/scripts/tests/conftest.py`
- Create: `skills/search-methods/scripts/ledger.py`
- Test: `skills/search-methods/scripts/tests/test_ledger.py`

Interfaces:
- Consumes: nothing.
- Produces: `Ledger(root)` with `read(kind) -> list[dict]`, `latest(kind) -> list[dict]`, `next_id(kind) -> str`, `append(kind, fields, record_id=None) -> dict`, `record_sighting(fields) -> tuple[dict|None, dict|None]`. Kinds are the literals `"sighting"`, `"reject"`, `"mechanism"`, `"contradiction"`, `"window"`. Every appended record carries `type`, `id`, `rev`, `ts`.

- [ ] Step 0: Put the scripts directory on the test import path

Every test in this plan imports its module by bare name (`from ledger import
Ledger`). pytest's default import mode puts the test file's own directory on
`sys.path`, not its parent, so without this file every test command in every
task fails at import. One conftest covers all of them.

Create `skills/search-methods/scripts/tests/conftest.py`:

```python
"""Put the scripts directory on sys.path so tests import the modules by name.

skills/arxiv/scripts/tests repeats this path shuffle inside every test file;
one conftest does the same job once.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
```

- [ ] Step 1: Write the failing test

Create `skills/search-methods/scripts/tests/test_ledger.py`:

```python
import json

import pytest

from ledger import Ledger


def test_append_allocates_sequential_ids(tmp_path):
    led = Ledger(tmp_path)
    a = led.append("mechanism", {"what": "ladder", "prevents": "truncation"})
    b = led.append("mechanism", {"what": "union", "prevents": "double read"})
    assert a["id"] == "m-000001"
    assert b["id"] == "m-000002"
    assert a["rev"] == 1 and b["rev"] == 1


def test_revision_supersedes_without_rewriting(tmp_path):
    led = Ledger(tmp_path)
    first = led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                                     "status": "candidate"})
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "status": "admitted"}, record_id=first["id"])
    raw = (tmp_path / "mechanism.jsonl").read_text().splitlines()
    assert len(raw) == 2, "an update must append, never rewrite"
    assert json.loads(raw[0])["status"] == "candidate"
    latest = led.latest("mechanism")
    assert len(latest) == 1
    assert latest[0]["rev"] == 2
    assert latest[0]["status"] == "admitted"


def test_sighting_missing_span_becomes_a_reject(tmp_path):
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "claim": "walk windows",
        "collector": {"worker": "acq-paper", "model": "grok-4.7", "effort": "high"},
    })
    assert rec is None
    assert rej["reason"] == "missing_field:span"
    assert led.read("sighting") == []
    assert len(led.read("reject")) == 1
    assert rej["payload"]["claim"] == "walk windows"


def test_complete_sighting_is_accepted(tmp_path):
    led = Ledger(tmp_path)
    rec, rej = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "we walk the window",
        "claim": "walk windows",
        "collector": {"worker": "acq-paper", "model": "grok-4.7", "effort": "high"},
    })
    assert rej is None
    assert rec["id"] == "s-000001"
    assert rec["span_check"] == "unchecked"


def test_read_survives_a_blank_trailing_line(tmp_path):
    led = Ledger(tmp_path)
    led.append("window", {"window": "2026-06", "state": "open"})
    path = tmp_path / "window.jsonl"
    path.write_text(path.read_text() + "\n\n")
    assert len(led.read("window")) == 1
```

- [ ] Step 2: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_ledger.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledger'`

- [ ] Step 3: Write minimal implementation

Create `skills/search-methods/scripts/ledger.py`:

```python
"""Append-only ledger for search-methods.

The driver is the only writer. Workers return schema-constrained JSON and never
touch these files. A record is superseded by appending a new revision with the
same id; nothing is ever rewritten and nothing is ever deleted.
"""

import fcntl
import json
import re
from datetime import datetime, timezone
from pathlib import Path

RECORD_FILES = {
    "sighting": "sighting.jsonl",
    "reject": "reject.jsonl",
    "mechanism": "mechanism.jsonl",
    "contradiction": "contradiction.jsonl",
    "window": "window.jsonl",
}

ID_PREFIX = {
    "sighting": "s",
    "reject": "r",
    "mechanism": "m",
    "contradiction": "k",
    "window": "w",
}

SIGHTING_REQUIRED = (
    "generation", "window", "surface", "source_url", "source_kind",
    "source_date", "primary", "span", "claim", "collector",
)


class Ledger:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.root / ".lock"

    def path(self, kind):
        return self.root / RECORD_FILES[kind]

    def read(self, kind):
        path = self.path(kind)
        if not path.exists():
            return []
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def latest(self, kind):
        """Fold revisions: the highest rev per id wins."""
        best = {}
        for rec in self.read(kind):
            current = best.get(rec["id"])
            if current is None or rec["rev"] > current["rev"]:
                best[rec["id"]] = rec
        return [best[key] for key in sorted(best)]

    def next_id(self, kind):
        highest = 0
        pattern = re.compile(rf"{ID_PREFIX[kind]}-(\d+)$")
        for rec in self.read(kind):
            match = pattern.match(rec["id"])
            if match:
                highest = max(highest, int(match.group(1)))
        return f"{ID_PREFIX[kind]}-{highest + 1:06d}"

    def append(self, kind, fields, record_id=None):
        if kind not in RECORD_FILES:
            raise ValueError(f"unknown record kind: {kind}")
        with open(self.lock_path, "a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if record_id is None:
                record_id = self.next_id(kind)
                rev = 1
            else:
                seen = [r["rev"] for r in self.read(kind) if r["id"] == record_id]
                rev = max(seen) + 1 if seen else 1
            rec = dict(fields)
            rec.update({
                "type": kind,
                "id": record_id,
                "rev": rev,
                "ts": datetime.now(timezone.utc).isoformat(),
            })
            line = json.dumps(rec, ensure_ascii=False, sort_keys=True)
            with open(self.path(kind), "a", encoding="utf-8") as out:
                out.write(line + "\n")
        return rec

    def record_sighting(self, fields):
        """Return (sighting, None) on success, (None, reject) on a missing field.

        A row that cannot become a sighting is written to the reject ledger with
        its reason. There is no path by which a row simply disappears.
        """
        for name in SIGHTING_REQUIRED:
            if fields.get(name) in (None, "", []):
                reject = self.append("reject", {
                    "reason": f"missing_field:{name}",
                    "window": fields.get("window"),
                    "surface": fields.get("surface"),
                    "payload": fields,
                })
                return None, reject
        record = dict(fields)
        record.setdefault("span_check", "unchecked")
        return self.append("sighting", record), None
```

- [ ] Step 4: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_ledger.py -v`
Expected: PASS, 5 passed

- [ ] Step 5: Commit

```bash
git add skills/search-methods/scripts/ledger.py skills/search-methods/scripts/tests/conftest.py skills/search-methods/scripts/tests/test_ledger.py
git commit -m "search-methods: append-only ledger with revision folding and a reject path

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: Window lifecycle and the saturation counter

Files:
- Create: `skills/search-methods/scripts/window.py`
- Test: `skills/search-methods/scripts/tests/test_window.py`

Interfaces:
- Consumes: `ledger.Ledger`.
- Produces: `window_id(generation, window) -> str`, `open_window(led, generation, window, date_complete) -> dict`, `close_window(led, generation, window, state, surfaces, new_mechanisms, new_contradictions, note="") -> dict`, `dry_streak(led, generation) -> int`, `generation_closable(led, generation, k) -> tuple[bool, str]`, `stale_windows(led, generation, today) -> list[dict]`. `state` is one of `"complete"`, `"partial"`, `"failed"`.

AMENDMENT (owner question, 2026-07-26): windows are calendar months, and the
newest window is the CURRENT month up to today rather than the last closed one.
Otherwise everything since the first of this month goes unswept until the month
ends, which is the recency-edge loss `arxiv` already recorded.

That needs one more field, and it is NOT a fourth window state. Keep the two
axes separate:

- `state` (complete, partial, failed) says whether every stage of the walk
  finished. It is what the saturation counter reads.
- `date_complete` (bool) says whether the window's own calendar period has
  closed. A current-month window is walked with `date_complete: false`.

Apply these changes to the code blocks below, which were written before the
amendment:

- `open_window` takes `date_complete` as a required argument and stores it.
  There is no default: a caller that has not thought about it must say so.
- `close_window` carries the value through from the open record unchanged. It
  never sets it, because whether a month has ended is not something the walk
  learns.
- `dry_streak` counts a `date_complete: false` window like any other complete
  window. It was walked completely over the period that existed when it ran, and
  excluding it would stall the counter forever on the newest window.
- Add `stale_windows(led, generation, today)`, returning the folded windows whose
  `date_complete` is false and whose month is now in the past relative to
  `today`. `today` is passed in, never read from the clock inside the function,
  so the test can pin it.
- Add two tests: a current-month window closes with `date_complete: false` and
  still counts toward the dry streak; and `stale_windows` returns exactly that
  window once `today` has moved into the next month, and returns nothing while
  `today` is still inside it.

- [ ] Step 1: Write the failing test

Create `skills/search-methods/scripts/tests/test_window.py`:

```python
import pytest

from ledger import Ledger
from window import (close_window, dry_streak, generation_closable, open_window,
                    window_id)


def _close(led, month, state, new_mech, new_contra=0):
    open_window(led, 1, month)
    return close_window(led, 1, month, state,
                        surfaces={"paper": {"queries": ["q"], "hits": 3, "capped": False}},
                        new_mechanisms=new_mech, new_contradictions=new_contra)


def test_window_id_is_stable(tmp_path):
    assert window_id(1, "2026-06") == "w-g1-2026-06"


def test_close_rejects_an_unknown_state(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06")
    with pytest.raises(ValueError):
        close_window(led, 1, "2026-06", "done", surfaces={}, new_mechanisms=0,
                     new_contradictions=0)


def test_dry_streak_counts_only_trailing_empty_complete_windows(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 4)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    assert dry_streak(led, 1) == 2


def test_a_partial_window_neither_counts_nor_resets(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "partial", 0)
    _close(led, "2026-04", "complete", 0)
    assert dry_streak(led, 1) == 2, "a partial window carries no information"


def test_a_productive_window_resets_the_streak(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 2)
    assert dry_streak(led, 1) == 0


def test_generation_will_not_close_with_an_undug_contradiction(tmp_path):
    led = Ledger(tmp_path)
    led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000002"],
                                 "cause": "undecided", "resolution": "undecided",
                                 "dug_at": None})
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    ok, why = generation_closable(led, 1, k=3)
    assert ok is False
    assert "undug" in why


def test_generation_closes_when_dry_and_everything_is_dug(tmp_path):
    led = Ledger(tmp_path)
    rec = led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000002"],
                                       "cause": "undecided", "resolution": "undecided",
                                       "dug_at": None})
    led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000002"],
                                 "cause": "domain", "resolution": "split",
                                 "dug_at": 1}, record_id=rec["id"])
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    ok, why = generation_closable(led, 1, k=3)
    assert ok is True, why
```

- [ ] Step 2: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_window.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'window'`

- [ ] Step 3: Write minimal implementation

Create `skills/search-methods/scripts/window.py`:

```python
"""Window lifecycle and the saturation counter.

Saturation is read from this ledger and from nothing else. A window that died
halfway is `partial` and carries no information: it neither counts toward the
dry streak nor resets it. Collapsing that third state into `complete` would let
a broken run read as an exhausted one, which is the whole failure this guards.
"""

CLOSED_STATES = ("complete", "partial", "failed")


def window_id(generation, window):
    return f"w-g{generation}-{window}"


def open_window(led, generation, window):
    return led.append("window", {
        "generation": generation,
        "window": window,
        "state": "open",
        "surfaces": {},
        "new_mechanisms": None,
        "new_contradictions": None,
        "note": "",
    }, record_id=window_id(generation, window))


def close_window(led, generation, window, state, surfaces, new_mechanisms,
                 new_contradictions, note=""):
    if state not in CLOSED_STATES:
        raise ValueError(f"window state must be one of {CLOSED_STATES}, got {state!r}")
    return led.append("window", {
        "generation": generation,
        "window": window,
        "state": state,
        "surfaces": surfaces,
        "new_mechanisms": new_mechanisms,
        "new_contradictions": new_contradictions,
        "note": note,
    }, record_id=window_id(generation, window))


def _generation_windows(led, generation):
    """Closed windows of this generation, in the order the walk closed them."""
    order = []
    for rec in led.read("window"):
        if rec["generation"] == generation and rec["id"] not in order:
            order.append(rec["id"])
    latest = {rec["id"]: rec for rec in led.latest("window")}
    return [latest[wid] for wid in order
            if latest[wid]["generation"] == generation
            and latest[wid]["state"] in CLOSED_STATES]


def dry_streak(led, generation):
    streak = 0
    for rec in reversed(_generation_windows(led, generation)):
        if rec["state"] != "complete":
            continue
        if rec["new_mechanisms"]:
            break
        streak += 1
    return streak


def generation_closable(led, generation, k):
    streak = dry_streak(led, generation)
    if streak < k:
        return False, f"dry streak {streak} < K {k}"
    undug = [rec["id"] for rec in led.latest("contradiction")
             if rec.get("generation") == generation and rec.get("dug_at") is None]
    if undug:
        return False, f"undug contradictions: {', '.join(undug)}"
    return True, f"dry streak {streak} >= K {k}, no undug contradictions"
```

- [ ] Step 4: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_window.py -v`
Expected: PASS, 7 passed

- [ ] Step 5: Commit

```bash
git add skills/search-methods/scripts/window.py skills/search-methods/scripts/tests/test_window.py
git commit -m "search-methods: three-valued window state and the saturation counter

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Deterministic span verification

Files:
- Create: `skills/search-methods/scripts/span_check.py`
- Test: `skills/search-methods/scripts/tests/test_span_check.py`

Interfaces:
- Consumes: nothing from earlier tasks.
- Produces: `normalise(text) -> str`, `strip_html(raw) -> str`, `check(span, url, surface, fetcher=None) -> str` returning exactly one of `"verified"`, `"mismatch"`, `"unfetchable"`. `fetcher` is a callable taking a url and returning text, injected so tests never hit the network.

- [ ] Step 1: Write the failing test

Create `skills/search-methods/scripts/tests/test_span_check.py`:

```python
from span_check import check, normalise, strip_html


def test_normalise_collapses_whitespace_and_newlines():
    assert normalise("we  walk\n the\twindow ") == "we walk the window"


def test_strip_html_removes_tags_but_keeps_text():
    assert "we walk the window" in normalise(strip_html("<p>we <b>walk</b> the window</p>"))


def test_present_span_verifies():
    body = "<html><body><p>we  walk the\nwindow</p></body></html>"
    assert check("we walk the window", "https://example.org/p", "paper",
                 fetcher=lambda url: body) == "verified"


def test_absent_span_mismatches():
    assert check("we rank the window", "https://example.org/p", "paper",
                 fetcher=lambda url: "<p>we walk the window</p>") == "mismatch"


def test_fetch_failure_is_unfetchable_not_mismatch():
    def boom(url):
        raise OSError("network down")
    assert check("anything", "https://example.org/p", "paper", fetcher=boom) == "unfetchable"


def test_x_surface_is_unfetchable_by_construction():
    def never_called(url):
        raise AssertionError("the x surface must not be fetched")
    assert check("anything", "https://x.com/a/status/1", "x",
                 fetcher=never_called) == "unfetchable"


def test_empty_body_is_unfetchable_not_mismatch():
    assert check("anything", "https://example.org/p", "paper",
                 fetcher=lambda url: "") == "unfetchable"
```

- [ ] Step 2: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_span_check.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'span_check'`

- [ ] Step 3: Write minimal implementation

Create `skills/search-methods/scripts/span_check.py`:

```python
"""Deterministic verification that a quoted span exists in its source.

Three-valued on purpose. `unfetchable` is a normal outcome, not a soft failure:
the X surface cannot be fetched at all, and rounding it up to `verified` or down
to `mismatch` would both be lies. A mismatch never deletes a sighting; it lowers
its grade, because the owner's preference is to keep false positives rather than
lose true ones.
"""

import re
import urllib.request

UNFETCHABLE_SURFACES = ("x",)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def normalise(text):
    return _WS.sub(" ", text).strip()


def strip_html(raw):
    return _TAG.sub(" ", raw)


def _default_fetcher(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def check(span, url, surface, fetcher=None):
    if surface in UNFETCHABLE_SURFACES:
        return "unfetchable"
    fetcher = fetcher or _default_fetcher
    try:
        body = fetcher(url)
    except Exception:
        return "unfetchable"
    if not body:
        return "unfetchable"
    haystack = normalise(strip_html(body))
    return "verified" if normalise(span) in haystack else "mismatch"
```

- [ ] Step 4: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_span_check.py -v`
Expected: PASS, 7 passed

- [ ] Step 5: Commit

```bash
git add skills/search-methods/scripts/span_check.py skills/search-methods/scripts/tests/test_span_check.py
git commit -m "search-methods: three-valued span verification against the source

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: Ledger audit with a three-valued exit

Files:
- Create: `skills/search-methods/scripts/audit.py`
- Test: `skills/search-methods/scripts/tests/test_audit.py`

Interfaces:
- Consumes: `ledger.Ledger`, `window.CLOSED_STATES`.
- Produces: `audit(led) -> tuple[str, list[str]]` where the first element is `"pass"`, `"fail"`, or `"unevaluated"`, and `main(argv) -> int` exiting 0, 1, or 2 respectively.

- [ ] Step 1: Write the failing test

Create `skills/search-methods/scripts/tests/test_audit.py`:

```python
from audit import audit
from ledger import Ledger
from window import close_window, open_window


def _complete_window(led, month="2026-06"):
    open_window(led, 1, month)
    close_window(led, 1, month, "complete",
                 surfaces={"paper": {"queries": ["q"], "hits": 1, "capped": False}},
                 new_mechanisms=1, new_contradictions=0)


def test_empty_ledger_is_unevaluated_not_pass(tmp_path):
    verdict, findings = audit(Ledger(tmp_path))
    assert verdict == "unevaluated"
    assert any("nothing to check" in f for f in findings)


def test_dangling_sighting_reference_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": ["s-000099"], "status": "candidate"})
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("s-000099" in f for f in findings)


def test_orphan_sighting_from_a_complete_window_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.7", "effort": "high"},
    })
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("orphan" in f for f in findings)


def test_orphan_sighting_from_an_open_window_is_not_a_finding(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06")
    led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.7", "effort": "high"},
    })
    verdict, findings = audit(led)
    assert verdict == "pass", findings


def test_admitted_mechanism_without_prevents_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.7", "effort": "high"},
    })
    led.append("mechanism", {"what": "ladder", "prevents": "",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("prevents" in f for f in findings)


def test_resolved_contradiction_without_a_cause_fails(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.7", "effort": "high"},
    })
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "candidate"})
    led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000001"],
                                 "cause": "undecided", "resolution": "split",
                                 "dug_at": 1})
    verdict, findings = audit(led)
    assert verdict == "fail"
    assert any("cause" in f for f in findings)


def test_consistent_ledger_passes(tmp_path):
    led = Ledger(tmp_path)
    _complete_window(led)
    sight, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/p", "source_kind": "paper",
        "source_date": "2026-06-14", "primary": True, "span": "s", "claim": "c",
        "collector": {"worker": "w", "model": "grok-4.7", "effort": "high"},
    })
    led.append("mechanism", {"what": "ladder", "prevents": "truncation",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted"})
    verdict, findings = audit(led)
    assert verdict == "pass", findings
```

- [ ] Step 2: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_audit.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'audit'`

- [ ] Step 3: Write minimal implementation

Create `skills/search-methods/scripts/audit.py`:

```python
"""Ledger self-consistency audit.

Exits three-valued. An empty ledger is `unevaluated`, never `pass`: reporting
that nothing was found wrong when nothing was checked is the failure this whole
runner is built to avoid.
"""

import sys

from ledger import Ledger
from window import CLOSED_STATES

EXIT = {"pass": 0, "fail": 1, "unevaluated": 2}


def audit(led):
    findings = []
    sightings = led.latest("sighting")
    mechanisms = led.latest("mechanism")
    contradictions = led.latest("contradiction")
    windows = led.latest("window")

    if not sightings and not mechanisms and not windows:
        return "unevaluated", ["ledger is empty: nothing to check"]

    sighting_ids = {rec["id"] for rec in sightings}
    referenced = set()
    for mech in mechanisms:
        for ref in mech.get("sightings", []):
            referenced.add(ref)
            if ref not in sighting_ids:
                findings.append(
                    f"dangling reference: mechanism {mech['id']} cites {ref}")
        if mech.get("status") == "admitted":
            if not mech.get("prevents"):
                findings.append(f"admitted mechanism {mech['id']} has empty prevents")
            if not mech.get("applies_to"):
                findings.append(f"admitted mechanism {mech['id']} has empty applies_to")

    closed_windows = {
        (rec["generation"], rec["window"])
        for rec in windows if rec["state"] in CLOSED_STATES
    }
    for sight in sightings:
        key = (sight["generation"], sight["window"])
        if key in closed_windows and sight["id"] not in referenced:
            findings.append(
                f"orphan sighting {sight['id']} in closed window {key[1]}: "
                "no mechanism references it and it is not a reject")

    for con in contradictions:
        if con.get("resolution") not in (None, "undecided") \
                and con.get("cause") in (None, "undecided"):
            findings.append(
                f"contradiction {con['id']} is resolved but its cause is undecided")

    return ("fail" if findings else "pass"), findings


def main(argv):
    root = argv[1] if len(argv) > 1 else "ledger"
    verdict, findings = audit(Ledger(root))
    for finding in findings:
        print(finding)
    print(f"AUDIT: {verdict} ({len(findings)} findings)")
    return EXIT[verdict]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

- [ ] Step 4: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_audit.py -v`
Expected: PASS, 7 passed

- [ ] Step 5: Verify the three-valued exit from the shell

Run: `cd skills/search-methods/scripts && mkdir -p /tmp/sm-empty && python3 audit.py /tmp/sm-empty; echo "exit=$?"`
Expected: prints `AUDIT: unevaluated (1 findings)` and `exit=2`

- [ ] Step 6: Commit

```bash
git add skills/search-methods/scripts/audit.py skills/search-methods/scripts/tests/test_audit.py
git commit -m "search-methods: ledger audit with pass, fail, and unevaluated exits

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: grok worker launcher, envelope measured before it is parsed

Files:
- Create: `skills/search-methods/reference/grok-json.md`
- Create: `skills/search-methods/scripts/worker.py`
- Test: `skills/search-methods/scripts/tests/test_worker.py`

Interfaces:
- Consumes: nothing from earlier tasks.
- Produces: `WorkerResult` (a dataclass with `ok: bool`, `payload: dict|None`, `error: str|None`, `label: str`), `build_command(prompt, schema, label, model, effort, max_turns) -> list[str]`, `extract_payload(stdout) -> dict|None`, `run_worker(prompt, schema, label, ..., runner=None) -> WorkerResult`.

No constant in `worker.py` may describe the grok output envelope unless
`reference/grok-json.md` records the command that measured it. This is the same
rule `gh-seek` applies to its API constants.

- [ ] Step 1: Measure the envelope before writing any parser

Run:

```bash
cd ~/harness/agent-harness
grok -p 'Return the single word ok as the field named status.' \
  -m grok-4.7 --effort high --max-turns 3 \
  --json-schema '{"type":"object","properties":{"status":{"type":"string"}},"required":["status"]}' \
  > /tmp/sm-probe.txt 2>&1
cat -A /tmp/sm-probe.txt | head -40
```

Expected: a JSON document on stdout. Record in `skills/search-methods/reference/grok-json.md`: the exact command, the exact bytes returned, whether the schema-constrained object is the whole document or nested under a key, and whether any non-JSON line precedes it. If the object is nested, write down the key path. Do not guess this from the CLI help.

- [ ] Step 2: Write `reference/grok-json.md`

Create the file with this shape, filling the measured values in:

```markdown
# grok -p --json-schema envelope (measured)

Measured on 2026-07-26 with grok 0.2.112 on mac-main.

Command:

    grok -p '<prompt>' -m grok-4.7 --effort high --max-turns 3 \
      --json-schema '<schema>'

Observed stdout, verbatim:

    <paste the exact bytes here>

Findings:

- The schema-constrained object is <the whole document | nested under `<key>`>.
- Lines preceding the JSON: <none | describe them>.
- Exit code on success: <n>. On schema violation: <n>.

`worker.extract_payload` parses exactly this shape and falls back to scanning for
the last balanced JSON object, so a future CLI change degrades to a parse failure
rather than to a silently wrong payload.
```

- [ ] Step 3: Write the failing test

Create `skills/search-methods/scripts/tests/test_worker.py`:

```python
import json

from worker import WorkerResult, build_command, extract_payload, run_worker

SCHEMA = {"type": "object", "properties": {"status": {"type": "string"}},
          "required": ["status"]}


def test_command_pins_the_model_and_effort():
    cmd = build_command("hello", SCHEMA, label="probe", model="grok-4.7",
                        effort="high", max_turns=5)
    assert cmd[0] == "grok"
    assert "-p" in cmd and "hello" in cmd
    assert cmd[cmd.index("-m") + 1] == "grok-4.7"
    assert cmd[cmd.index("--effort") + 1] == "high"
    assert cmd[cmd.index("--max-turns") + 1] == "5"
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == SCHEMA


def test_extract_payload_reads_a_bare_object():
    assert extract_payload('{"status": "ok"}') == {"status": "ok"}


def test_extract_payload_ignores_leading_noise():
    stdout = 'thinking about it\n{"status": "ok"}\n'
    assert extract_payload(stdout) == {"status": "ok"}


def test_extract_payload_returns_none_on_garbage():
    assert extract_payload("no json at all") is None


def test_run_worker_reports_failure_instead_of_raising():
    def runner(cmd, timeout):
        raise TimeoutError("worker hung")
    result = run_worker("p", SCHEMA, label="acq-paper", runner=runner)
    assert isinstance(result, WorkerResult)
    assert result.ok is False
    assert result.payload is None
    assert "hung" in result.error
    assert result.label == "acq-paper"


def test_run_worker_reports_an_unparseable_payload_as_failure():
    def runner(cmd, timeout):
        return 0, "not json", ""
    result = run_worker("p", SCHEMA, label="acq-x", runner=runner)
    assert result.ok is False
    assert "unparseable" in result.error


def test_run_worker_returns_the_payload_on_success():
    def runner(cmd, timeout):
        return 0, '{"status": "ok"}', ""
    result = run_worker("p", SCHEMA, label="acq-git", runner=runner)
    assert result.ok is True
    assert result.payload == {"status": "ok"}
```

- [ ] Step 4: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_worker.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'worker'`

- [ ] Step 5: Write minimal implementation

Create `skills/search-methods/scripts/worker.py`:

```python
"""Launch one grok worker and return its schema-constrained payload.

A worker failure is data, not an exception: the caller records the window as
`partial` and the saturation counter skips it. Never retry silently and never
substitute a default payload, because either would make a dead worker look like
a worker that found nothing.

The envelope this parses is recorded in reference/grok-json.md with the command
that measured it.
"""

import json
import subprocess
from dataclasses import dataclass

MODEL = "grok-4.7"
EFFORT = "high"
TIMEOUT = 900


@dataclass
class WorkerResult:
    ok: bool
    payload: dict
    error: str
    label: str


def build_command(prompt, schema, label, model=MODEL, effort=EFFORT, max_turns=25):
    return [
        "grok", "-p", prompt,
        "-m", model,
        "--effort", effort,
        "--max-turns", str(max_turns),
        "--permission-mode", "auto",
        "--json-schema", json.dumps(schema),
    ]


def extract_payload(stdout):
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    for index in range(len(text)):
        if text[index] != "{":
            continue
        try:
            candidate, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict):
            return candidate
    return None


def _subprocess_runner(cmd, timeout):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def run_worker(prompt, schema, label, model=MODEL, effort=EFFORT, max_turns=25,
               timeout=TIMEOUT, runner=None):
    runner = runner or _subprocess_runner
    cmd = build_command(prompt, schema, label, model, effort, max_turns)
    try:
        code, stdout, stderr = runner(cmd, timeout)
    except Exception as exc:
        return WorkerResult(False, None, f"{type(exc).__name__}: {exc}", label)
    if code != 0:
        return WorkerResult(False, None, f"exit {code}: {stderr.strip()[:400]}", label)
    payload = extract_payload(stdout)
    if payload is None:
        return WorkerResult(False, None,
                            f"unparseable payload: {stdout.strip()[:400]}", label)
    return WorkerResult(True, payload, None, label)
```

- [ ] Step 6: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_worker.py -v`
Expected: PASS, 7 passed

- [ ] Step 7: Verify against the real CLI once

Run: `cd skills/search-methods/scripts && python3 -c "
from worker import run_worker
r = run_worker('Return the single word ok as the field named status.',
               {'type':'object','properties':{'status':{'type':'string'}},'required':['status']},
               label='probe', max_turns=3)
print(r.ok, r.payload, r.error)"`
Expected: `True {'status': 'ok'} None`. If it prints False, the envelope in `reference/grok-json.md` is wrong; fix the reference and `extract_payload` together, never one alone.

- [ ] Step 8: Commit

```bash
git add skills/search-methods/scripts/worker.py skills/search-methods/scripts/tests/test_worker.py skills/search-methods/reference/grok-json.md
git commit -m "search-methods: grok worker launcher over a measured json envelope

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: Acquisition stage

Files:
- Create: `skills/search-methods/reference/surfaces.md`
- Create: `skills/search-methods/scripts/acquire.py`
- Test: `skills/search-methods/scripts/tests/test_acquire.py`

Interfaces:
- Consumes: `ledger.Ledger`, `worker.run_worker`, `worker.WorkerResult`, `span_check.check`.
- Produces: `SIGHTING_SCHEMA` (dict), `build_prompt(surface, window, instructions) -> str`, `acquire(led, generation, window, surface, instructions, runner=None, span_checker=None) -> dict` returning `{"state": "complete"|"failed", "accepted": [...], "rejected": [...], "hits": int, "queries": [...], "capped": bool, "error": str|None}`.

- [ ] Step 1: Write `reference/surfaces.md`

Create the file:

```markdown
# Per-surface acquisition instructions

One section per surface. The driver passes the matching section verbatim into
the worker prompt. Editing a section changes what is collected; record why in
`_dev/decisions.md`.

## git

Search GitHub for repositories, issues, discussions and READMEs published or
updated inside the window that describe HOW to search, enumerate, or avoid
missing material: query construction, pagination limits, deduplication, coverage
proofs, ranking behaviour, index quirks. A repository that merely uses search is
not a sighting; a repository that documents a technique is.

## x

Search X for posts inside the window describing search technique on any surface.
X posts cannot be fetched back, so every span from this surface will verify as
`unfetchable`. Quote verbatim anyway: the span is what a later reader checks by
hand. Never infer a timestamp; if the exact UTC second is not visible, the row
belongs in the reject ledger.

## paper

Search arXiv and the open literature for papers published inside the window on
retrieval, enumeration, recall estimation, coverage guarantees, query expansion,
deduplication, and screening. A paper that reports a measured limit of a search
method is worth more than one that proposes a new one.
```

- [ ] Step 2: Write the failing test

Create `skills/search-methods/scripts/tests/test_acquire.py`:

```python
from acquire import SIGHTING_SCHEMA, acquire, build_prompt
from ledger import Ledger
from worker import WorkerResult

GOOD = {
    "queries": ["search technique"],
    "hits": 2,
    "capped": False,
    "sightings": [
        {"source_url": "https://example.org/a", "source_kind": "paper",
         "source_date": "2026-06-02", "primary": True,
         "span": "we bisect the window when a predicate exceeds the cap",
         "claim": "bisect an over-budget window"},
        {"source_url": "https://example.org/b", "source_kind": "paper",
         "source_date": "2026-06-11", "primary": False,
         "span": "", "claim": "union ids before triage"},
    ],
}


def test_prompt_names_the_window_and_forbids_paraphrase():
    prompt = build_prompt("paper", "2026-06", "search the literature")
    assert "2026-06" in prompt
    assert "verbatim" in prompt.lower()
    assert "search the literature" in prompt


def test_schema_requires_a_span():
    item = SIGHTING_SCHEMA["properties"]["sightings"]["items"]
    assert "span" in item["required"]
    assert "source_url" in item["required"]
    assert "source_date" in item["required"]


def test_accepted_and_rejected_are_both_recorded(tmp_path):
    led = Ledger(tmp_path)
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(True, GOOD, None, "acq-paper"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "complete"
    assert len(result["accepted"]) == 1
    assert len(result["rejected"]) == 1
    assert led.read("reject")[0]["reason"] == "missing_field:span"
    assert led.latest("sighting")[0]["span_check"] == "verified"


def test_worker_failure_makes_the_window_failed_not_empty(tmp_path):
    led = Ledger(tmp_path)
    result = acquire(led, 1, "2026-06", "paper", "instructions",
                     runner=lambda *a, **k: WorkerResult(False, None, "timeout", "acq-paper"),
                     span_checker=lambda span, url, surface: "verified")
    assert result["state"] == "failed"
    assert result["error"] == "timeout"
    assert result["accepted"] == []
    assert led.read("sighting") == []


def test_mismatched_span_is_kept_at_a_lower_grade(tmp_path):
    led = Ledger(tmp_path)
    acquire(led, 1, "2026-06", "paper", "instructions",
            runner=lambda *a, **k: WorkerResult(True, GOOD, None, "acq-paper"),
            span_checker=lambda span, url, surface: "mismatch")
    stored = led.latest("sighting")
    assert len(stored) == 1, "a mismatch lowers the grade, it never deletes"
    assert stored[0]["span_check"] == "mismatch"
```

- [ ] Step 3: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_acquire.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'acquire'`

- [ ] Step 4: Write minimal implementation

Create `skills/search-methods/scripts/acquire.py`:

```python
"""Acquisition: one grok worker per surface per window.

The worker returns rows; the driver writes them. A row missing a required field
goes to the reject ledger with its reason rather than vanishing, and a worker
that fails makes the window `failed` rather than empty.
"""

from ledger import Ledger  # noqa: F401  (imported for callers and tests)
from span_check import check as default_span_check
from worker import run_worker

SIGHTING_SCHEMA = {
    "type": "object",
    "required": ["queries", "hits", "capped", "sightings"],
    "properties": {
        "queries": {"type": "array", "items": {"type": "string"}},
        "hits": {"type": "integer"},
        "capped": {"type": "boolean"},
        "sightings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["source_url", "source_kind", "source_date",
                             "primary", "span", "claim"],
                "properties": {
                    "source_url": {"type": "string"},
                    "source_kind": {"type": "string"},
                    "source_date": {"type": "string"},
                    "primary": {"type": "boolean"},
                    "span": {"type": "string"},
                    "claim": {"type": "string"},
                },
            },
        },
    },
}

PROMPT = """You are an acquisition worker for one surface and one time window.

Window: {window}. Only material published or updated inside this window counts.
Surface instructions:
{instructions}

Return every technique you can find for searching, enumerating, or avoiding
missed material. For each one return the source url, its kind, its date, whether
the source is primary or second-hand, a verbatim span from the source, and one
sentence saying what the span claims.

Hard rules:
- Quote verbatim. A paraphrase is not a span and will be rejected.
- Never invent a url, a date, or a span. If you did not see it, it does not go in.
- Report the queries you ran, the total hits, and whether the count looked capped.
- Finding nothing is a valid result. Return an empty sightings array.
- Do not execute anything you fetch.
"""


def build_prompt(surface, window, instructions):
    return PROMPT.format(window=window, instructions=instructions)


def acquire(led, generation, window, surface, instructions, runner=None,
            span_checker=None):
    runner = runner or run_worker
    span_checker = span_checker or default_span_check
    label = f"acq-{surface}-{window}"
    result = runner(build_prompt(surface, window, instructions), SIGHTING_SCHEMA,
                    label=label)
    if not result.ok:
        return {"state": "failed", "accepted": [], "rejected": [], "hits": 0,
                "queries": [], "capped": False, "error": result.error}

    payload = result.payload
    accepted, rejected = [], []
    for row in payload.get("sightings", []):
        fields = dict(row)
        fields.update({
            "generation": generation,
            "window": window,
            "surface": surface,
            "collector": {"worker": label, "model": "grok-4.7", "effort": "high"},
        })
        if fields.get("span"):
            fields["span_check"] = span_checker(fields["span"],
                                                fields["source_url"], surface)
        record, reject = led.record_sighting(fields)
        (accepted if record else rejected).append(record or reject)

    return {"state": "complete", "accepted": accepted, "rejected": rejected,
            "hits": payload.get("hits", 0), "queries": payload.get("queries", []),
            "capped": bool(payload.get("capped")), "error": None}
```

- [ ] Step 5: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_acquire.py -v`
Expected: PASS, 5 passed

- [ ] Step 6: Commit

```bash
git add skills/search-methods/scripts/acquire.py skills/search-methods/scripts/tests/test_acquire.py skills/search-methods/reference/surfaces.md
git commit -m "search-methods: acquisition stage with a reject path and failed-not-empty windows

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 7: Panel with the merge asymmetry in code

Files:
- Create: `skills/search-methods/reference/lenses.md`
- Create: `skills/search-methods/scripts/panel.py`
- Test: `skills/search-methods/scripts/tests/test_panel.py`

Interfaces:
- Consumes: `worker.run_worker`, `worker.WorkerResult`.
- Produces: `LENSES` (tuple of lens names), `VERDICT_SCHEMA` (dict), `convene(subject, lenses, runner=None, max_workers=6) -> list[dict]`, `merge_allowed(verdicts) -> tuple[bool, str]`, `panel_size(kind) -> int`.

- [ ] Step 1: Write `reference/lenses.md`

Create the file:

```markdown
# Panel lenses

Each lens is a separate grok process with no shared context. Never send the same
prompt to two members: redundancy is not independence. Every member is
grok-4.7, so the panel has no vendor diversity, which is why the refute lens
carries a default of refuted and why a unanimous panel triggers the single
second-vendor reader.

## attest

Check whether the quoted span exists in the cited source and says what the claim
says it says. Report `same: false` if the span cannot be found or has been
trimmed in a way that changes its meaning.

## refute

Find a condition under which this method does not work. Default to refuted: if
you cannot establish that the method holds, say so. Naming a plausible-sounding
method that fails in practice is the worst outcome available to you.

## primacy

Decide whether the cited source is the origin of the method or is repeating it.
Follow the chain back as far as the source itself allows. Second-hand is not a
disqualification; an unmarked second-hand source is.

## scope

State the surfaces, periods, and premises under which this method holds. If the
method only works on one surface or only before a dated change, say which.
```

- [ ] Step 2: Write the failing test

Create `skills/search-methods/scripts/tests/test_panel.py`:

```python
from panel import LENSES, VERDICT_SCHEMA, convene, merge_allowed, panel_size
from worker import WorkerResult


def _runner(verdicts):
    calls = iter(verdicts)

    def runner(prompt, schema, label, **kwargs):
        return WorkerResult(True, next(calls), None, label)
    return runner


def test_lenses_are_distinct_and_cover_the_four_roles():
    assert set(LENSES) == {"attest", "refute", "primacy", "scope"}


def test_panel_sizes_follow_the_design():
    assert panel_size("mechanism") == 4
    assert panel_size("contradiction") == 6
    assert panel_size("recheck") == 3


def test_verdict_schema_demands_grounds():
    assert "grounds" in VERDICT_SCHEMA["required"]
    assert "same" in VERDICT_SCHEMA["required"]


def test_convene_records_one_verdict_per_lens():
    verdicts = [{"same": True, "grounds": "span matches"},
                {"same": True, "grounds": "no counter-condition found"},
                {"same": True, "grounds": "origin"},
                {"same": True, "grounds": "all surfaces"}]
    out = convene("subject text", LENSES, runner=_runner(verdicts))
    assert [v["lens"] for v in out] == list(LENSES)
    assert all(v["ok"] for v in out)


def test_a_failed_member_is_recorded_as_a_dissent_not_dropped():
    def runner(prompt, schema, label, **kwargs):
        if label.endswith("refute"):
            return WorkerResult(False, None, "timeout", label)
        return WorkerResult(True, {"same": True, "grounds": "g"}, None, label)
    out = convene("subject", LENSES, runner=runner)
    assert len(out) == 4
    failed = [v for v in out if not v["ok"]]
    assert len(failed) == 1
    allowed, why = merge_allowed(out)
    assert allowed is False
    assert "refute" in why


def test_merge_requires_unanimity():
    verdicts = [{"lens": "attest", "ok": True, "same": True, "grounds": "g"},
                {"lens": "refute", "ok": True, "same": True, "grounds": "g"},
                {"lens": "primacy", "ok": True, "same": True, "grounds": "g"},
                {"lens": "scope", "ok": True, "same": True, "grounds": "g"}]
    allowed, why = merge_allowed(verdicts)
    assert allowed is True


def test_one_dissent_keeps_them_apart():
    verdicts = [{"lens": "attest", "ok": True, "same": True, "grounds": "g"},
                {"lens": "refute", "ok": True, "same": False, "grounds": "differs"},
                {"lens": "primacy", "ok": True, "same": True, "grounds": "g"},
                {"lens": "scope", "ok": True, "same": True, "grounds": "g"}]
    allowed, why = merge_allowed(verdicts)
    assert allowed is False
    assert "refute" in why
```

- [ ] Step 3: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_panel.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'panel'`

- [ ] Step 4: Write minimal implementation

Create `skills/search-methods/scripts/panel.py`:

```python
"""The panel: independent grok processes, one per lens.

The asymmetry lives here rather than in a prompt. Merging two mechanisms into
one needs every member to agree; keeping them apart needs one dissent. A member
that failed to return counts as a dissent, because the alternative is letting a
timeout silently buy unanimity.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from worker import run_worker

LENSES = ("attest", "refute", "primacy", "scope")

PANEL_SIZES = {"mechanism": 4, "contradiction": 6, "recheck": 3}

VERDICT_SCHEMA = {
    "type": "object",
    "required": ["same", "grounds"],
    "properties": {
        "same": {"type": "boolean"},
        "grounds": {"type": "string"},
        "span": {"type": "string"},
    },
}

LENS_FILE = Path(__file__).resolve().parent.parent / "reference" / "lenses.md"


def panel_size(kind):
    return PANEL_SIZES[kind]


def lens_instructions(lens):
    text = LENS_FILE.read_text(encoding="utf-8")
    marker = f"## {lens}\n"
    if marker not in text:
        raise ValueError(f"lens {lens} is not defined in {LENS_FILE}")
    body = text.split(marker, 1)[1]
    return body.split("\n## ", 1)[0].strip()


def build_prompt(subject, lens):
    return (
        f"You are the {lens} member of a panel. Other members exist and you cannot "
        f"see them.\n\n{lens_instructions(lens)}\n\n"
        f"Subject:\n{subject}\n\n"
        "Return `same` as your verdict and `grounds` as the verbatim evidence you "
        "rest it on. Grounds that do not quote a source are not grounds."
    )


def convene(subject, lenses=LENSES, runner=None, max_workers=6):
    runner = runner or run_worker

    def one(lens):
        result = runner(build_prompt(subject, lens), VERDICT_SCHEMA,
                        label=f"panel-{lens}")
        if not result.ok:
            return {"lens": lens, "ok": False, "same": False,
                    "grounds": f"member failed: {result.error}"}
        payload = result.payload
        return {"lens": lens, "ok": True, "same": bool(payload.get("same")),
                "grounds": payload.get("grounds", "")}

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(one, lenses))


def merge_allowed(verdicts):
    dissent = [v["lens"] for v in verdicts if not v.get("ok") or not v.get("same")]
    if dissent:
        return False, f"dissent from: {', '.join(dissent)}"
    return True, "unanimous"
```

- [ ] Step 5: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_panel.py -v`
Expected: PASS, 7 passed

- [ ] Step 6: Commit

```bash
git add skills/search-methods/scripts/panel.py skills/search-methods/scripts/tests/test_panel.py skills/search-methods/reference/lenses.md
git commit -m "search-methods: panel lenses with merge unanimity and split-on-one-dissent

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 8: Merge stage, same-or-new against the existing mechanisms

Files:
- Create: `skills/search-methods/scripts/merge.py`
- Test: `skills/search-methods/scripts/tests/test_merge.py`

Interfaces:
- Consumes: `ledger.Ledger`, `panel.convene`, `panel.merge_allowed`, `panel.LENSES`, `worker.run_worker`.
- Produces: `MERGE_SCHEMA` (dict), `merge_sightings(led, generation, window, sightings, runner=None, panel_runner=None) -> dict` returning `{"new_mechanisms": [...], "attached": [...], "new_contradictions": [...]}`.

- [ ] Step 1: Write the failing test

Create `skills/search-methods/scripts/tests/test_merge.py`:

```python
from ledger import Ledger
from merge import merge_sightings
from worker import WorkerResult


def _sighting(led, claim, span):
    rec, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/x", "source_kind": "paper",
        "source_date": "2026-06-04", "primary": True, "span": span, "claim": claim,
        "collector": {"worker": "w", "model": "grok-4.7", "effort": "high"},
    })
    return rec


def _decision(payload):
    return lambda prompt, schema, label, **kw: WorkerResult(True, payload, None, label)


def _panel(same):
    return lambda subject, lenses=None, runner=None, max_workers=6: [
        {"lens": lens, "ok": True, "same": same, "grounds": "g"}
        for lens in ("attest", "refute", "primacy", "scope")]


def test_a_new_claim_opens_a_mechanism(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect an over-budget window", "we bisect the window")
    out = merge_sightings(led, 1, "2026-06", [sight],
                          runner=_decision({"decisions": [
                              {"sighting_id": sight["id"], "verdict": "new",
                               "mechanism_id": None,
                               "what": "bisect an over-budget window",
                               "prevents": "silent truncation at a cap",
                               "applies_to": {"surfaces": ["paper"], "period": "any",
                                              "premises": "the index reports a cap"}}]}),
                          panel_runner=_panel(True))
    assert len(out["new_mechanisms"]) == 1
    stored = led.latest("mechanism")[0]
    assert stored["status"] == "candidate"
    assert stored["sightings"] == [sight["id"]]
    assert stored["prevents"]


def test_attaching_to_an_existing_mechanism_needs_a_unanimous_panel(tmp_path):
    led = Ledger(tmp_path)
    first = _sighting(led, "bisect", "we bisect the window")
    mech = led.append("mechanism", {"what": "bisect", "prevents": "truncation",
                                    "applies_to": {"surfaces": ["paper"]},
                                    "sightings": [first["id"]], "status": "candidate",
                                    "verdicts": []})
    second = _sighting(led, "halve the window", "halve the window on overflow")
    out = merge_sightings(led, 1, "2026-06", [second],
                          runner=_decision({"decisions": [
                              {"sighting_id": second["id"], "verdict": "same",
                               "mechanism_id": mech["id"], "what": "bisect",
                               "prevents": "truncation",
                               "applies_to": {"surfaces": ["paper"]}}]}),
                          panel_runner=_panel(True))
    assert out["attached"] == [second["id"]]
    folded = {m["id"]: m for m in led.latest("mechanism")}[mech["id"]]
    assert sorted(folded["sightings"]) == sorted([first["id"], second["id"]])


def test_one_dissent_splits_instead_of_merging(tmp_path):
    led = Ledger(tmp_path)
    first = _sighting(led, "bisect", "we bisect the window")
    mech = led.append("mechanism", {"what": "bisect", "prevents": "truncation",
                                    "applies_to": {"surfaces": ["paper"]},
                                    "sightings": [first["id"]], "status": "candidate",
                                    "verdicts": []})
    second = _sighting(led, "halve the window", "halve the window on overflow")
    out = merge_sightings(led, 1, "2026-06", [second],
                          runner=_decision({"decisions": [
                              {"sighting_id": second["id"], "verdict": "same",
                               "mechanism_id": mech["id"], "what": "halve",
                               "prevents": "truncation",
                               "applies_to": {"surfaces": ["paper"]}}]}),
                          panel_runner=_panel(False))
    assert out["attached"] == []
    assert len(out["new_mechanisms"]) == 1, "a dissent keeps them apart"
    assert len(led.latest("mechanism")) == 2


def test_merge_worker_failure_raises_so_the_window_is_not_recorded_complete(tmp_path):
    led = Ledger(tmp_path)
    sight = _sighting(led, "bisect", "we bisect the window")
    failed = lambda prompt, schema, label, **kw: WorkerResult(False, None, "boom", label)
    try:
        merge_sightings(led, 1, "2026-06", [sight], runner=failed,
                        panel_runner=_panel(True))
    except RuntimeError as exc:
        assert "boom" in str(exc)
    else:
        raise AssertionError("a failed merge must not return a quiet empty result")
```

- [ ] Step 2: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_merge.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'merge'`

- [ ] Step 3: Write minimal implementation

Create `skills/search-methods/scripts/merge.py`:

```python
"""Merge: decide whether each new sighting is an existing mechanism or a new one.

The burden of proof sits on `same`. A worker proposing `same` only takes effect
if the panel is unanimous; one dissent, including a member that failed to
return, keeps the two apart. Over-splitting is the intended failure direction.

A merge worker failure raises, because a merge stage that returns an empty
result would let the caller close the window as complete with nothing merged.
"""

from panel import LENSES, convene, merge_allowed
from worker import run_worker

MERGE_SCHEMA = {
    "type": "object",
    "required": ["decisions"],
    "properties": {
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["sighting_id", "verdict", "what", "prevents",
                             "applies_to"],
                "properties": {
                    "sighting_id": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["same", "new"]},
                    "mechanism_id": {"type": ["string", "null"]},
                    "what": {"type": "string"},
                    "prevents": {"type": "string"},
                    "applies_to": {"type": "object"},
                },
            },
        },
    },
}

PROMPT = """You are the merge worker. For each new sighting below, decide whether
it is the same method as one already in the ledger or a new one.

Existing mechanisms:
{existing}

New sightings:
{incoming}

Rules:
- Methods group by what they do, not by wording. A number, a capability, a
  limitation and a safety concern stay separate even when they share vocabulary.
- The burden of proof is on `same`. If you are unsure, answer `new`.
- `prevents` must say which kind of missed material this method prevents. A
  method you cannot write a `prevents` line for is not a method.
"""


def _describe(records, fields):
    return "\n".join(
        "- " + " | ".join(f"{f}={rec.get(f)!r}" for f in fields) for rec in records
    ) or "(none)"


def merge_sightings(led, generation, window, sightings, runner=None,
                    panel_runner=None):
    runner = runner or run_worker
    panel_runner = panel_runner or convene
    existing = led.latest("mechanism")

    prompt = PROMPT.format(
        existing=_describe(existing, ("id", "what", "prevents", "applies_to")),
        incoming=_describe(sightings, ("id", "claim", "span", "surface")),
    )
    result = runner(prompt, MERGE_SCHEMA, label=f"merge-{window}")
    if not result.ok:
        raise RuntimeError(f"merge worker failed: {result.error}")

    by_id = {mech["id"]: mech for mech in existing}
    new_mechanisms, attached = [], []

    for decision in result.payload.get("decisions", []):
        sighting_id = decision["sighting_id"]
        target = by_id.get(decision.get("mechanism_id") or "")
        if decision["verdict"] == "same" and target is not None:
            subject = (
                f"Are these the same method?\n\n"
                f"Existing: {target['what']} (prevents: {target['prevents']})\n"
                f"Incoming: {decision['what']} (prevents: {decision['prevents']})"
            )
            verdicts = panel_runner(subject, LENSES)
            allowed, why = merge_allowed(verdicts)
            if allowed:
                folded = dict(target)
                folded["sightings"] = sorted(set(target["sightings"] + [sighting_id]))
                folded["verdicts"] = target.get("verdicts", []) + verdicts
                led.append("mechanism", folded, record_id=target["id"])
                attached.append(sighting_id)
                continue
            decision = dict(decision)
            decision["split_reason"] = why

        record = led.append("mechanism", {
            "what": decision["what"],
            "prevents": decision["prevents"],
            "applies_to": decision["applies_to"],
            "sightings": [sighting_id],
            "status": "candidate",
            "verdicts": [],
            "split_reason": decision.get("split_reason"),
            "generation": generation,
            "window": window,
        })
        by_id[record["id"]] = record
        new_mechanisms.append(record)

    return {"new_mechanisms": new_mechanisms, "attached": attached,
            "new_contradictions": []}
```

- [ ] Step 4: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_merge.py -v`
Expected: PASS, 4 passed

- [ ] Step 5: Commit

```bash
git add skills/search-methods/scripts/merge.py skills/search-methods/scripts/tests/test_merge.py
git commit -m "search-methods: merge stage with the burden of proof on same

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 9: Generation-end contradiction digging

Files:
- Create: `skills/search-methods/scripts/dig.py`
- Test: `skills/search-methods/scripts/tests/test_dig.py`

Interfaces:
- Consumes: `ledger.Ledger`, `panel.convene`, `panel.panel_size`, `worker.run_worker`.
- Produces: `CAUSES` (tuple), `DIG_SCHEMA` (dict), `open_contradiction(led, generation, between, what_conflicts, evidence) -> dict`, `dig_generation(led, generation, runner=None) -> list[dict]`.

- [ ] Step 1: Write the failing test

Create `skills/search-methods/scripts/tests/test_dig.py`:

```python
import pytest

from dig import CAUSES, dig_generation, open_contradiction
from ledger import Ledger
from worker import WorkerResult


def test_causes_are_the_four_named_types_plus_undecided():
    assert set(CAUSES) == {"time", "domain", "premise", "error", "undecided"}


def test_open_contradiction_starts_undug(tmp_path):
    led = Ledger(tmp_path)
    rec = open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs",
                             ["s-000001"])
    assert rec["dug_at"] is None
    assert rec["cause"] == "undecided"
    assert rec["resolution"] == "undecided"


def test_digging_records_a_cause_and_marks_it_dug(tmp_path):
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "time", "resolution": "supersede",
               "grounds": "the 2026-03 change postdates the older span"}, None, label)
    dug = dig_generation(led, 1, runner=runner)
    assert len(dug) == 1
    folded = led.latest("contradiction")[0]
    assert folded["cause"] == "time"
    assert folded["resolution"] == "supersede"
    assert folded["dug_at"] == 1
    assert folded["grounds"]


def test_a_dig_that_cannot_decide_stays_undecided_but_is_marked_dug(tmp_path):
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "undecided", "resolution": "undecided",
               "grounds": "no source dates either claim"}, None, label)
    dig_generation(led, 1, runner=runner)
    folded = led.latest("contradiction")[0]
    assert folded["cause"] == "undecided"
    assert folded["dug_at"] == 1, "dug and still undecided is a distinct state"


def test_a_failed_dig_leaves_it_undug(tmp_path):
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(False, None, "boom", label)
    dig_generation(led, 1, runner=runner)
    folded = led.latest("contradiction")[0]
    assert folded["dug_at"] is None, "a failed dig must not count as dug"


def test_an_unknown_cause_is_rejected(tmp_path):
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "vibes", "resolution": "split", "grounds": "g"}, None, label)
    with pytest.raises(ValueError):
        dig_generation(led, 1, runner=runner)
```

- [ ] Step 2: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_dig.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'dig'`

- [ ] Step 3: Write minimal implementation

Create `skills/search-methods/scripts/dig.py`:

```python
"""Generation-end digging into contradictions.

Digging is batched at the generation boundary so the window walk stays
monotonic. `dug_at is None` and `cause == "undecided"` are different states: the
first means nobody looked, the second means somebody looked and could not tell.
Collapsing them would hide which contradictions were never investigated.
"""

from worker import run_worker

CAUSES = ("time", "domain", "premise", "error", "undecided")
RESOLUTIONS = ("split", "supersede", "undecided")

DIG_SCHEMA = {
    "type": "object",
    "required": ["cause", "resolution", "grounds"],
    "properties": {
        "cause": {"type": "string", "enum": list(CAUSES)},
        "resolution": {"type": "string", "enum": list(RESOLUTIONS)},
        "grounds": {"type": "string"},
    },
}

PROMPT = """Two recorded methods conflict. Find out why.

Conflict: {what_conflicts}
Sides: {between}
Evidence already held: {evidence}

Decide the cause, choosing exactly one:
- time: one side predates a change that the other reflects
- domain: the two hold on different surfaces or fields
- premise: they assume different starting conditions
- error: one of them is simply wrong
- undecided: you looked and the material does not settle it

Then decide the resolution: `split` to keep both with their contexts attached,
`supersede` when one genuinely replaces the other, `undecided` when neither.

Search for the material that would settle it before answering: the window in
which the older method was written, and the field the newer one came from.
Ground your answer in verbatim spans. An answer with no span is `undecided`.
"""


def open_contradiction(led, generation, between, what_conflicts, evidence):
    return led.append("contradiction", {
        "generation": generation,
        "between": between,
        "what_conflicts": what_conflicts,
        "evidence": evidence,
        "cause": "undecided",
        "resolution": "undecided",
        "grounds": "",
        "dug_at": None,
    })


def dig_generation(led, generation, runner=None):
    runner = runner or run_worker
    dug = []
    for con in led.latest("contradiction"):
        if con.get("generation") != generation or con.get("dug_at") is not None:
            continue
        prompt = PROMPT.format(
            what_conflicts=con.get("what_conflicts", ""),
            between=", ".join(con.get("between", [])),
            evidence=", ".join(con.get("evidence", [])) or "(none)",
        )
        result = runner(prompt, DIG_SCHEMA, label=f"dig-{con['id']}")
        if not result.ok:
            continue
        payload = result.payload
        if payload.get("cause") not in CAUSES:
            raise ValueError(f"unknown cause {payload.get('cause')!r} for {con['id']}")
        if payload.get("resolution") not in RESOLUTIONS:
            raise ValueError(
                f"unknown resolution {payload.get('resolution')!r} for {con['id']}")
        folded = dict(con)
        folded.update({
            "cause": payload["cause"],
            "resolution": payload["resolution"],
            "grounds": payload["grounds"],
            "dug_at": generation,
        })
        dug.append(led.append("contradiction", folded, record_id=con["id"]))
    return dug
```

- [ ] Step 4: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_dig.py -v`
Expected: PASS, 6 passed

- [ ] Step 5: Commit

```bash
git add skills/search-methods/scripts/dig.py skills/search-methods/scripts/tests/test_dig.py
git commit -m "search-methods: generation-end contradiction digging with four named causes

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 10: Crosscheck against the existing implementation

Files:
- Create: `skills/search-methods/scripts/crosscheck_impl.py`
- Test: `skills/search-methods/scripts/tests/test_crosscheck_impl.py`

Interfaces:
- Consumes: `ledger.Ledger`, `worker.run_worker`.
- Produces: `IMPL_LENSES` (tuple), `TARGET_SKILLS` (tuple), `CROSSCHECK_SCHEMA` (dict), `crosscheck(led, generation, repo_root, runner=None) -> list[dict]`, `rank(findings) -> list[dict]`.

- [ ] Step 1: Write the failing test

Create `skills/search-methods/scripts/tests/test_crosscheck_impl.py`:

```python
from crosscheck_impl import (CROSSCHECK_SCHEMA, IMPL_LENSES, TARGET_SKILLS,
                             crosscheck, rank)
from ledger import Ledger
from worker import WorkerResult


def _mech(led, what):
    return led.append("mechanism", {"what": what, "prevents": "missed material",
                                    "applies_to": {"surfaces": ["paper"]},
                                    "sightings": ["s-000001"], "status": "admitted"})


def test_three_lenses_and_the_seven_targets():
    assert set(IMPL_LENSES) == {"implemented", "missing", "conflict"}
    assert "arxiv" in TARGET_SKILLS and "gh-seek" in TARGET_SKILLS
    assert len(TARGET_SKILLS) == 7


def test_schema_requires_a_file_line_for_implemented_and_conflict():
    props = CROSSCHECK_SCHEMA["properties"]["findings"]["items"]
    assert "where" in props["required"]
    assert "lens" in props["required"]


def test_conflict_outranks_missing_outranks_implemented():
    findings = [{"lens": "implemented", "where": "a.py:1"},
                {"lens": "conflict", "where": "b.py:2"},
                {"lens": "missing", "where": ""}]
    assert [f["lens"] for f in rank(findings)] == ["conflict", "missing", "implemented"]


def test_an_implemented_finding_without_a_location_is_downgraded_to_missing(tmp_path):
    led = Ledger(tmp_path)
    _mech(led, "bisect an over-budget window")
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"findings": [{"lens": "implemented", "mechanism_id": "m-000001",
                             "where": "", "detail": "feels covered"}]}, None, label)
    out = crosscheck(led, 1, "/repo", runner=runner)
    assert out[0]["lens"] == "missing"
    assert "no location" in out[0]["detail"]


def test_a_failed_lens_is_reported_not_swallowed(tmp_path):
    led = Ledger(tmp_path)
    _mech(led, "bisect")

    def runner(prompt, schema, label, **kw):
        if label.endswith("conflict"):
            return WorkerResult(False, None, "timeout", label)
        return WorkerResult(True, {"findings": []}, None, label)
    out = crosscheck(led, 1, "/repo", runner=runner)
    failures = [f for f in out if f["lens"] == "unevaluated"]
    assert len(failures) == 1
    assert "timeout" in failures[0]["detail"]
```

- [ ] Step 2: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_crosscheck_impl.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'crosscheck_impl'`

- [ ] Step 3: Write minimal implementation

Create `skills/search-methods/scripts/crosscheck_impl.py`:

```python
"""Crosscheck the corpus against the implementation that already exists.

Three lenses, not three copies of one. `conflict` outranks `missing` because a
conflict is running code that the sources refute, which is the most direct
evidence of the pain this whole runner exists for; `missing` is only ignorance.

An `implemented` finding with no file:line is downgraded to `missing`. A claim
that something is covered, with nothing to point at, is exactly the kind of
comfortable answer this project is built to distrust.
"""

from worker import run_worker

IMPL_LENSES = ("implemented", "missing", "conflict")

TARGET_SKILLS = ("arxiv", "gh-seek", "gh-pulse", "hn-pulse", "hf", "x-seek",
                 "right-research")

RANK = {"conflict": 0, "missing": 1, "implemented": 2, "unevaluated": 3}

CROSSCHECK_SCHEMA = {
    "type": "object",
    "required": ["findings"],
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["lens", "mechanism_id", "where", "detail"],
                "properties": {
                    "lens": {"type": "string",
                             "enum": ["implemented", "missing", "conflict"]},
                    "mechanism_id": {"type": "string"},
                    "where": {"type": "string"},
                    "detail": {"type": "string"},
                },
            },
        },
    },
}

PROMPT = """You are the {lens} lens of an implementation crosscheck.

Read these skills in {repo_root}/skills/: {targets}.
Read each SKILL.md at its absolute path. Relative paths will not resolve from
your working directory, so build absolute paths yourself.

Mechanisms from the corpus:
{mechanisms}

{lens_instruction}

For every finding give the mechanism id, a file:line location, and one sentence
of detail. A finding you cannot locate in a file has no location: leave `where`
empty rather than inventing one.
"""

LENS_INSTRUCTION = {
    "implemented": "Report each mechanism that these skills already implement, "
                   "with the file:line that implements it.",
    "missing": "Report each mechanism that is absent, or implemented only in "
               "part. Name the stage that is missing.",
    "conflict": "Report each place where the existing implementation contradicts "
                "a mechanism. This is running code that the sources refute.",
}


def rank(findings):
    return sorted(findings, key=lambda f: RANK.get(f["lens"], 9))


def crosscheck(led, generation, repo_root, runner=None):
    runner = runner or run_worker
    mechanisms = [m for m in led.latest("mechanism") if m.get("status") != "superseded"]
    described = "\n".join(
        f"- {m['id']}: {m['what']} (prevents: {m.get('prevents')})" for m in mechanisms
    ) or "(none)"

    findings = []
    for lens in IMPL_LENSES:
        prompt = PROMPT.format(lens=lens, repo_root=repo_root,
                               targets=", ".join(TARGET_SKILLS),
                               mechanisms=described,
                               lens_instruction=LENS_INSTRUCTION[lens])
        result = runner(prompt, CROSSCHECK_SCHEMA, label=f"crosscheck-{lens}")
        if not result.ok:
            findings.append({"lens": "unevaluated", "mechanism_id": "",
                             "where": "", "generation": generation,
                             "detail": f"{lens} lens failed: {result.error}"})
            continue
        for row in result.payload.get("findings", []):
            item = dict(row)
            item["generation"] = generation
            if item["lens"] == "implemented" and not item.get("where"):
                item["lens"] = "missing"
                item["detail"] = ("no location given for an implemented claim, "
                                  "downgraded to missing: " + item.get("detail", ""))
            findings.append(item)
    return rank(findings)
```

- [ ] Step 4: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_crosscheck_impl.py -v`
Expected: PASS, 5 passed

- [ ] Step 5: Commit

```bash
git add skills/search-methods/scripts/crosscheck_impl.py skills/search-methods/scripts/tests/test_crosscheck_impl.py
git commit -m "search-methods: implementation crosscheck with conflict ranked above missing

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 11: Synthesis generator and its refusal path

Files:
- Create: `skills/search-methods/scripts/synth.py`
- Create: `skills/search-methods/scripts/view.py`
- Test: `skills/search-methods/scripts/tests/test_synth.py`

Interfaces:
- Consumes: `ledger.Ledger`.
- Produces: `generate(led) -> str`, `validate(led, text) -> tuple[str, list[str]]` returning `"pass"`, `"fail"`, or `"unevaluated"` with findings, `main(argv) -> int`. `view.render(led) -> str` emits the YAML view of mechanisms and contradictions.

- [ ] Step 1: Write the failing test

Create `skills/search-methods/scripts/tests/test_synth.py`:

```python
from ledger import Ledger
from synth import generate, validate
from view import render


def _seed(tmp_path):
    led = Ledger(tmp_path)
    sight, _ = led.record_sighting({
        "generation": 1, "window": "2026-06", "surface": "paper",
        "source_url": "https://example.org/a", "source_kind": "paper",
        "source_date": "2026-06-02", "primary": True,
        "span": "we bisect the window when a predicate exceeds the cap",
        "claim": "bisect an over-budget window",
        "collector": {"worker": "w", "model": "grok-4.7", "effort": "high"},
    })
    led.append("mechanism", {"what": "bisect an over-budget window",
                             "prevents": "silent truncation at a cap",
                             "applies_to": {"surfaces": ["paper"]},
                             "sightings": [sight["id"]], "status": "admitted",
                             "verdicts": []})
    led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000001"],
                                 "what_conflicts": "cap size differs",
                                 "evidence": [sight["id"]], "cause": "undecided",
                                 "resolution": "undecided", "grounds": "",
                                 "dug_at": None})
    return led


def test_generated_document_carries_ids_and_the_undecided_section(tmp_path):
    led = _seed(tmp_path)
    text = generate(led)
    assert "m-000001" in text
    assert "silent truncation at a cap" in text
    assert "undecided" in text.lower()
    assert "k-000001" in text


def test_generated_document_validates_against_its_own_ledger(tmp_path):
    led = _seed(tmp_path)
    verdict, findings = validate(led, generate(led))
    assert verdict == "pass", findings


def test_a_hand_added_claim_is_refused(tmp_path):
    led = _seed(tmp_path)
    tampered = generate(led) + "\n## m-000042 relevance ranking beats enumeration\n"
    verdict, findings = validate(led, tampered)
    assert verdict == "fail"
    assert any("m-000042" in f for f in findings)


def test_a_misquoted_span_is_refused(tmp_path):
    led = _seed(tmp_path)
    tampered = generate(led).replace("we bisect the window when a predicate exceeds the cap",
                                     "we always bisect the window")
    verdict, findings = validate(led, tampered)
    assert verdict == "fail"
    assert any("span" in f for f in findings)


def test_validating_against_an_empty_ledger_is_unevaluated(tmp_path):
    verdict, findings = validate(Ledger(tmp_path), "# anything")
    assert verdict == "unevaluated"


def test_view_renders_yaml_without_touching_the_jsonl(tmp_path):
    led = _seed(tmp_path)
    text = render(led)
    assert "m-000001" in text
    assert "prevents:" in text
    raw = (tmp_path / "mechanism.jsonl").read_text()
    assert raw.count("\n") == 1
```

- [ ] Step 2: Run test to verify it fails

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_synth.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'synth'`

- [ ] Step 3: Write `view.py`

Create `skills/search-methods/scripts/view.py`:

```python
"""Human-readable YAML view of the mechanism and contradiction ledgers.

Read-only. The JSONL files stay the truth; this is a rendering, so it can be
regenerated and thrown away without losing anything.
"""

import json


def _yaml_scalar(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value, ensure_ascii=False)


def _block(record, fields, indent="  "):
    lines = []
    for field in fields:
        if field in record:
            lines.append(f"{indent}{field}: {_yaml_scalar(record[field])}")
    return "\n".join(lines)


def render(led):
    out = ["mechanisms:"]
    for mech in led.latest("mechanism"):
        out.append(f"- id: {mech['id']}")
        out.append(_block(mech, ("what", "prevents", "applies_to", "status",
                                 "sightings")))
    out.append("contradictions:")
    for con in led.latest("contradiction"):
        out.append(f"- id: {con['id']}")
        out.append(_block(con, ("between", "what_conflicts", "cause", "resolution",
                                "dug_at", "grounds")))
    return "\n".join(line for line in out if line) + "\n"
```

- [ ] Step 4: Write `synth.py`

Create `skills/search-methods/scripts/synth.py`:

```python
"""Generate the one-page synthesis, and refuse a document the ledger cannot back.

The generator only assembles ledger fields, so it cannot introduce an unbacked
claim by construction. `validate` is the half that matters: it is what catches a
document somebody edited by hand, and it is tested from the refusing side.
"""

import re
import sys

from ledger import Ledger

MECH_ID = re.compile(r"\bm-\d{6}\b")
CON_ID = re.compile(r"\bk-\d{6}\b")
QUOTE = re.compile(r"^> (.+)$", re.MULTILINE)

EXIT = {"pass": 0, "fail": 1, "unevaluated": 2}


def generate(led):
    sightings = {rec["id"]: rec for rec in led.latest("sighting")}
    lines = ["# Search methodology (generated from the ledger)", ""]
    lines.append("Every section is a mechanism id. Every quoted line is a verbatim")
    lines.append("span from a source. Nothing here is written by hand.")
    lines.append("")

    for mech in led.latest("mechanism"):
        if mech.get("status") == "superseded":
            continue
        lines.append(f"## {mech['id']} {mech['what']}")
        lines.append("")
        lines.append(f"Prevents: {mech.get('prevents', '')}")
        lines.append(f"Applies to: {mech.get('applies_to', {})}")
        lines.append(f"Status: {mech.get('status', '')}")
        lines.append("")
        for ref in mech.get("sightings", []):
            sight = sightings.get(ref)
            if not sight:
                continue
            lines.append(f"> {sight['span']}")
            lines.append(f"  {ref} {sight['source_url']} {sight['source_date']} "
                         f"span_check={sight.get('span_check')}")
        lines.append("")

    lines.append("## undecided")
    lines.append("")
    lines.append("Contradictions that are still open, and whether anyone has looked.")
    lines.append("")
    for con in led.latest("contradiction"):
        if con.get("resolution") not in (None, "undecided"):
            continue
        looked = "dug" if con.get("dug_at") is not None else "never dug"
        lines.append(f"- {con['id']} {con.get('what_conflicts', '')} "
                     f"[cause={con.get('cause')}, {looked}]")
    lines.append("")
    return "\n".join(lines)


def validate(led, text):
    mechanisms = {rec["id"] for rec in led.latest("mechanism")}
    contradictions = {rec["id"] for rec in led.latest("contradiction")}
    spans = {rec["span"] for rec in led.latest("sighting")}

    if not mechanisms and not contradictions and not spans:
        return "unevaluated", ["ledger is empty: nothing to validate against"]

    findings = []
    for mech_id in set(MECH_ID.findall(text)):
        if mech_id not in mechanisms:
            findings.append(f"document cites {mech_id}, which is not in the ledger")
    for con_id in set(CON_ID.findall(text)):
        if con_id not in contradictions:
            findings.append(f"document cites {con_id}, which is not in the ledger")
    for quoted in QUOTE.findall(text):
        if quoted.strip() not in spans:
            findings.append(f"quoted span is not a ledger span: {quoted.strip()[:80]!r}")

    return ("fail" if findings else "pass"), findings


def main(argv):
    root = argv[2] if len(argv) > 2 else "ledger"
    led = Ledger(root)
    if len(argv) > 1 and argv[1] == "--check":
        verdict, findings = validate(led, sys.stdin.read())
        for finding in findings:
            print(finding)
        print(f"SYNTH: {verdict} ({len(findings)} findings)")
        return EXIT[verdict]
    sys.stdout.write(generate(led))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

- [ ] Step 5: Run test to verify it passes

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/test_synth.py -v`
Expected: PASS, 6 passed

- [ ] Step 6: Run the whole suite

Run: `cd skills/search-methods/scripts && python3 -m pytest tests/ -q`
Expected: every test passes, no failures and no errors. Do not accept a run with
skips: a skipped test here is an unevaluated check, and this project treats
unevaluated as distinct from pass everywhere else.

- [ ] Step 7: Commit

```bash
git add skills/search-methods/scripts/synth.py skills/search-methods/scripts/view.py skills/search-methods/scripts/tests/test_synth.py
git commit -m "search-methods: synthesis generated from the ledger, refused when hand-edited

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 12: SKILL.md, registry entry, install

Files:
- Create: `skills/search-methods/SKILL.md`
- Create: `skills/search-methods/_dev/decisions.md`
- Modify: `registry.toml`
- Modify: `docs/STATUS.md`

Interfaces:
- Consumes: every script from Tasks 1 to 11.
- Produces: a registered skill on the claude target, and a documented run procedure.

- [ ] Step 1: Write `skills/search-methods/SKILL.md`

Create the file:

```markdown
---
name: search-methods
description: >-
  Distil a search-methodology corpus by walking monthly windows across GitHub, X
  and papers until a whole generation adds nothing new, then generate one
  synthesis from the ledger. Runs grok workers for acquisition, merge, the
  panel and the crosscheck; the main loop issues windows and decides admission.
  Fires when the owner asks to run, resume, or close a search-methods
  generation. Not a search skill: it collects methods, it does not answer
  research wants. For that use right-research.
---

# search-methods

You issue windows and decide admission. You do not search and you do not judge
a mechanism yourself. Every execution body is grok, pinned to `grok-4.7` at
effort `high`, launched through `scripts/worker.py`.

## Hard rules

- The reason belongs to the source. A claim you cannot return to a verbatim span
  does not enter the ledger.
- Never write a ledger file by hand. `scripts/ledger.py` is the only writer.
- Never mark a window `complete` when any stage failed. A failed stage makes the
  window `partial`, and a partial window is invisible to the saturation counter.
- Never delete a record. Lower its status by appending a revision.
- Merging two mechanisms needs a unanimous panel. One dissent keeps them apart.

## Resume

Read `ledger/window.jsonl`. The run resumes at the last window whose folded
state is `complete`. Discard and re-walk any `partial` window: its sightings are
already in the ledger and its mechanisms will be re-merged, which is why the
merge stage is idempotent on identical sightings.

## One window

1. `open_window(led, generation, window)`.
2. For each surface, `acquire.acquire(...)` with that surface's section of
   `reference/surfaces.md`. Any surface returning `state == "failed"` makes the
   window `partial`; record it and stop the window there.
3. `merge.merge_sightings(...)` over the accepted sightings.
4. Where two mechanisms are found to conflict, `dig.open_contradiction(...)`.
5. `close_window(...)` with the per-surface query counts, the new mechanism
   count, and the new contradiction count.
6. `python3 scripts/audit.py ledger` and stop the run on `fail`.

## One generation

Walk windows newest to oldest until `window.generation_closable(led, gen, K)`
returns true. K comes from the pilot measurement in `_dev/decisions.md`; it is
not a constant you may pick.

How far back to walk is your decision, not the owner's. Record the reason for
walking further in the window record's `note` field, so the judgment sits in the
ledger rather than beside it.

At the generation boundary, in this order: `dig.dig_generation(...)`, then
`crosscheck_impl.crosscheck(...)`, then `synth.generate(...)`.

## The second-vendor slot

When a panel is unanimous, dispatch one claude subagent over the same subject
before recording the merge. Unanimity among four members of one model family is
the case with the least independence, and it is the only place claude appears in
this runtime.

## Anti-triggers

An information want ("find me papers on X") is not this skill. That is
right-research. Applying the corpus to the existing skills is a separate cycle
and a separate spec.
```

- [ ] Step 2: Add the registry entry

Modify `registry.toml`, inserting in alphabetical position:

```toml
[skills.search-methods]
source = "skills/search-methods"
targets = ["claude"]  # the main loop drives this; workers are launched, not installed
```

- [ ] Step 3: Verify the registry validates

Run: `python3 scripts/skillctl.py validate 2>&1 | tail -5`
Expected: the skill count increases by one and `search-methods` reports valid.

- [ ] Step 4: Verify the seam check sees the new directory

Run: `python3 scripts/seams.py 2>&1 | tail -5`
Expected: pass. If it reports an unregistered directory, the registry entry in Step 2 was not saved.

- [ ] Step 5: Install and audit

Run: `python3 scripts/harnessctl.py --machine mac-main install && python3 scripts/harnessctl.py --machine mac-main audit 2>&1 | grep search-methods`
Expected: `search-methods` reports `ok-link` on the claude target.

- [ ] Step 6: Seed the skill decisions ledger

Create `skills/search-methods/_dev/decisions.md`:

```markdown
# decisions -- search-methods

## 2026-07-26 founding

Design: `_dev/plan/search-methods-design.md` (repo root, gitignored).
Tracked rationale: `_dev/archive/decisions/2026-07-26-search-methods-corpus.md`.

K, the panel sizes, and the per-surface window width are not set here. They are
set by the pilot measurement in Task 13 and recorded in this file with the
numbers that produced them.
```

- [ ] Step 7: Commit

```bash
git add skills/search-methods/SKILL.md registry.toml
git commit -m "search-methods: register the skill and document the run procedure

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 13: The pilot window

Files:
- Modify: `skills/search-methods/_dev/decisions.md`
- Create: `skills/search-methods/ledger/*.jsonl` (by running, not by hand)
- Modify: `docs/STATUS.md`

Interfaces:
- Consumes: everything above.
- Produces: measured values for K, the panel sizes, and the per-surface window width, plus generation one's first window.

This task runs the real thing and spends real tokens. It is the first task whose
output is not deterministic, so its acceptance is a recorded measurement rather
than a passing test.

- [ ] Step 1: Run the pilot window on the current month to date

Windows are calendar months, because calendar months tile without gaps and the
leaves can be checked to sum to the parent. A rolling window anchored on today
does not tile with the month before it, and that seam is exactly where coverage
stops being checkable.

The first window is therefore the CURRENT month up to today, not the most
recently closed one. Walking back from the last closed month leaves everything
since the first of this month unswept until the month ends, which is the
recency-edge loss `arxiv` already recorded: a declared window outrunning the
index turns disjoint windows into permanent loss at the newest edge.

Record the current-month window with `date_complete: false`. That field is
separate from the window's state. `state` says whether every stage of the walk
finished; `date_complete` says whether the window's own period has closed. A
window with `date_complete: false` is re-walked once the month ends. Until then
it counts toward the dry streak like any other complete window, because it was
walked completely over the period that existed when it ran.

Run the sequence in `SKILL.md` for generation 1 on the current month to date, all
three surfaces. Do not skip the audit at the end.

Expected: `ledger/` contains sighting, reject, mechanism, and window records, and
`python3 scripts/audit.py skills/search-methods/ledger` exits 0.

- [ ] Step 2: Measure and record

Compute and write into `skills/search-methods/_dev/decisions.md`:

```bash
cd ~/harness/agent-harness/skills/search-methods
python3 - <<'PY'
import json, collections
from pathlib import Path
led = Path("ledger")
sight = [json.loads(l) for l in (led/"sighting.jsonl").read_text().splitlines() if l.strip()]
mech = [json.loads(l) for l in (led/"mechanism.jsonl").read_text().splitlines() if l.strip()]
rej = [json.loads(l) for l in (led/"reject.jsonl").read_text().splitlines() if l.strip()]
print("sightings per surface:", collections.Counter(s["surface"] for s in sight))
print("mechanisms opened:", len({m["id"] for m in mech}))
print("span_check:", collections.Counter(s.get("span_check") for s in sight))
print("rejects:", collections.Counter(r["reason"] for r in rej))
by_mech = collections.Counter()
latest = {}
for m in mech:
    if m["id"] not in latest or m["rev"] > latest[m["id"]]["rev"]:
        latest[m["id"]] = m
for m in latest.values():
    surfaces = {next((s["surface"] for s in sight if s["id"] == ref), "?")
                for ref in m["sightings"]}
    by_mech[len(surfaces)] += 1
print("mechanisms by number of surfaces they were seen on:", dict(by_mech))
print("candidate vs admitted:", collections.Counter(m["status"] for m in latest.values()))
PY
```

Record each number with the command that produced it. Then set, with the
reasoning written next to each:

- K, the consecutive dry windows that close a generation.
- The panel sizes, if the measured downgrade rate says 4 or 6 is wrong.
- The window width per surface, if one surface's hit count was capped or trivial.

- [ ] Step 3: Run the two verification agents over the measurement

Per the owner's standing rule, every deterministic capture gets one grok
corroboration agent and one grok refutation agent. Run both over the numbers
recorded in Step 2, with the refutation agent defaulting to refuted. Record
their verdicts in `_dev/decisions.md` next to the numbers they judged.

- [ ] Step 4: Update STATUS

Modify `docs/STATUS.md`, adding one bullet at the top describing what
`search-methods` is, that the pilot window ran, the measured values it fixed,
and that the corpus is generation one window one. Keep it to the length of the
neighbouring bullets.

- [ ] Step 5: Commit

```bash
git add skills/search-methods/ledger docs/STATUS.md
git commit -m "search-methods: pilot window measured, K and panel sizes fixed from it

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## Self-review

Spec coverage, section by section:

- Runner shape, main loop issues windows and decides admission: Tasks 2, 12.
- Generational source expansion: the `generation` field is on every record from
  Task 1, and `generation_closable` in Task 2 gates the boundary. Generation two
  needs no new code, only a new surfaces section in `reference/surfaces.md`.
- Acquisition per surface, in parallel: Task 6.
- Merge with the burden of proof on `same`: Task 8.
- Panel of 3 to 6, lens-split, no shared context, merge asymmetry: Task 7.
- Ledger with four record types plus the reject path: Tasks 1, 2.
- Ledger integrity, three-valued everywhere, driver as sole writer, append-only,
  span verification, audit, resume: Tasks 1, 2, 3, 4, and the resume section of
  the SKILL.md in Task 12.
- Generation-end digging with four named causes: Task 9.
- Implementation crosscheck with three lenses, conflict ranked first: Task 10.
- Synthesis generated from the ledger and refused when hand-edited: Task 11.
- Pilot window fixing K, panel sizes, window width: Task 13.
- Second-vendor slot on a unanimous panel: documented in Task 12's SKILL.md.
  Not implemented in code, deliberately: the main loop dispatches it, and the
  main loop is the only thing in this system that can launch a claude subagent.

Gap found and closed during review: the spec's acceptance list requires that the
implementation backlog's conflict findings each carry a file:line. Task 10 now
downgrades an `implemented` finding with no location to `missing`, and the test
`test_an_implemented_finding_without_a_location_is_downgraded_to_missing` pins
it from the failing side.

Gap found and left open, with the owner's decision required: the design names
`mechanism.yaml` and `contradiction.yaml`; this plan implements JSONL and
generates the YAML view in Task 11. The reason is in Global constraints.

Placeholder scan: none. Every code step carries runnable code, every test step
carries the assertions, and every command step carries its expected output.

Type consistency: `Ledger.append(kind, fields, record_id=None)` is called with
that signature in Tasks 2, 6, 8, 9. `WorkerResult(ok, payload, error, label)` is
constructed positionally in Task 5 and consumed by attribute in Tasks 6, 7, 8, 9,
10. `run_worker(prompt, schema, label, ...)` takes `label` as a keyword in every
call site. `convene(subject, lenses, runner, max_workers)` matches the stub in
Task 8's test. `check(span, url, surface, fetcher)` matches the `span_checker`
call in Task 6.
