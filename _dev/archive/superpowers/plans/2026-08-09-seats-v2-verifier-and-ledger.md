# seats v2: verifier and ledger — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a seat's factual claim mechanically decidable, and measure the panel from those decisions — without an answer key and without an LLM in the judging path.

**Architecture:** Each finding carries one flat `assertion` object (or `null`) plus unverified `significance` prose. After every seat lands, a pure verifier turns each assertion into one of five verdicts using only literal matching, `rg` exit codes, integer comparison, and an allow-listed `argv` runner. A ledger module derives per-seat and per-pair metrics from those verdicts and renders one fixed-size screen. `dispatch.py` gains `--answer-key` (mode selection) and `--baseline` (the single-seat comparison), and calls both new modules.

**Tech Stack:** Python 3 standard library only (`subprocess`, `json`, `os`, `statistics.NormalDist`, `dataclasses`). Tests are pytest, living in `skills/seats/scripts/tests/`. External binaries: `rg` (ripgrep 15.2.0), `git`.

**Source spec:** `_dev/archive/superpowers/specs/2026-08-09-seats-v2-design.md` (commit `4d26302`). Read it before starting. Where this plan and the spec disagree, the spec wins and the plan is wrong — say so rather than coding around it.

## Scope

This plan covers **spec §8 steps 1 and 2 plus the three pre-checks**. It does **not** cover §8 step 3 (`--host herdr`, `--host agent`), which is independent, ships nothing this plan needs, and gets its own plan afterwards. Nothing here touches `reference/seats.md` — spec §5 fixes all sixteen catalogue entries.

## Global Constraints

Exact values, copied from the spec. Every task's requirements implicitly include this section.

- **Catalogue is frozen.** All sixteen entries keep `id / group / runtime / permission / tools / withhold / material` unchanged (§5). No task edits `reference/seats.md`.
- **No LLM in the judging path.** The verifier is `(assertion, 検証 root, allow-list) → verdict`, a pure function (§2.4).
- **Five verdicts only**: `held`, `refuted`, `interpretive`, `unverifiable:<reason>`, `malformed:<reason>`. `refuted` is the only kill (§2.5).
- **No regular expressions accepted from a seat** (§2.2).
- **Pinned `rg` invocation** (§2.2), exactly:
  `rg --no-config --no-require-git --no-ignore --hidden --no-binary --glob '!.git/' --fixed-strings [--word-regexp] <COUNT_FLAG> -- <PATTERN> <SCOPE>`
  where `<COUNT_FLAG>` is `--count-matches` for `unit: matches`, `--count` for `matching_lines`, `--files-with-matches` for `matching_files`.
- **Fixed verifier env** (§2.3): `PATH HOME LANG=C NO_COLOR=1` only, never inherited.
- **Default command allow-list** (§2.3): `rg git ls cat`. `python3` and `node` are **not** in it. Read-only `git` subcommands only: `status log show diff rev-parse ls-files "worktree list"`.
- **Budgets** (§2.6): assertion 5s (read/search) / 30s (`command_result`); per seat 120s; per run 600s; 30 `command_result` per run; file >8 MiB → `unverifiable:file_too_large`; scope >20,000 files → `unverifiable:scope_too_large`.
- **`{"findings": []}` stays a complete, cheap answer** (§2.7).
- **A dead seat is a hole.** Never retried, never softened to an empty findings list (§0, §5).
- **`None` is not `0`.** An absent instrument stays absent — the existing `cost_usd` discipline in `worker.py` extends to token counts (§3.8, §3.9).
- **`cliff: yes` is never printed.** The envelope carries cumulative usage, not per-request prompt size; only `no` and `unknown` are derivable (§3.9).
- **Python 3.14.6** on this machine; `statistics.NormalDist` is available and replaces the source implementation's hand-rolled Φ⁻¹ (§8).
- Tests run with `python3 -m pytest tests/ -q` from `skills/seats/scripts/`. Baseline before any change: **244 passed**.

## File Structure

| File | Responsibility |
|---|---|
| `scripts/verify.py` **(new)** | Assertion → verdict. Pure, no LLM, no network. Owns the assertion field vocabulary, the pinned `rg` invocation, the command allow-list, and the budget accounting. Knows nothing about seats, panels or metrics. |
| `scripts/ledger.py` **(new)** | Verdicts + seat rows → metrics and one screen. Owns subject keys, the four per-seat rates, Jaccard, co-failure, Wilson, and the fixed-size renderer. Knows nothing about how a verdict was produced. |
| `scripts/worker.py` **(modify)** | Add token capture beside the existing cost capture. |
| `scripts/grok.py`, `scripts/opus.py`, `scripts/codex.py` **(modify)** | Populate `WorkerResult.tokens` from each measured envelope. |
| `scripts/dispatch.py` **(modify)** | v2 findings schema and payload floor; `--answer-key`, `--baseline`; call the verifier and the ledger. |
| `scripts/probe_v2.py` **(new)** | The three pre-checks as a runnable script. Committed, because a measurement nobody can re-run is a claim. |
| `scripts/tests/test_verify.py`, `test_ledger.py` **(new)** | Unit tests for the two new modules. |

The split is by responsibility, not layer: `verify.py` is the only module that runs a subprocess against the tree, and `ledger.py` is the only module that does arithmetic over a whole panel. Neither imports the other; `dispatch.py` imports both.

---

## Task 1: Capture tokens in worker.py

**Files:**
- Modify: `skills/seats/scripts/worker.py:45-64` (the `WorkerResult` dataclass), and add a function beside `_cost_from_envelope` at `worker.py:275-299`
- Test: `skills/seats/scripts/tests/test_worker.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `worker.WorkerResult.tokens: dict | None`, and `worker._usage_from_envelope(envelope) -> dict | None` returning `{"input_tokens": int|None, "cached_input_tokens": int|None, "output_tokens": int|None}`. Task 2 populates this field from three launchers; Task 13 prints it.

**Why the shape is three keys and not the envelope verbatim:** grok, opus and codex spell their usage differently (`cache_read_input_tokens` / `cache_creation_input_tokens` / `cached_input_tokens`), and the ledger must not learn three vendors' spellings. Normalising here is the whole reason this function exists.

- [ ] **Step 1: Write the failing test**

Add to `skills/seats/scripts/tests/test_worker.py`:

```python
def test_usage_from_envelope_reads_the_measured_grok_shape():
    # reference/grok-json.md, first measurement, verbatim key names.
    env = {"usage": {"input_tokens": 14434, "cache_read_input_tokens": 5248,
                     "output_tokens": 47, "reasoning_tokens": 37,
                     "total_tokens": 19729}}
    assert worker._usage_from_envelope(env) == {
        "input_tokens": 14434, "cached_input_tokens": 5248, "output_tokens": 47,
    }


def test_usage_from_envelope_reads_the_measured_opus_shape():
    # reference/opus-json.md: cache_creation_input_tokens has no grok twin and
    # is deliberately not summed into cached_input_tokens.
    env = {"usage": {"input_tokens": 900, "cache_creation_input_tokens": 12,
                     "cache_read_input_tokens": 400, "output_tokens": 30}}
    assert worker._usage_from_envelope(env) == {
        "input_tokens": 900, "cached_input_tokens": 400, "output_tokens": 30,
    }


def test_usage_from_envelope_absent_is_none_not_zero():
    assert worker._usage_from_envelope({}) is None
    assert worker._usage_from_envelope(None) is None
    assert worker._usage_from_envelope({"usage": {}}) is None


def test_usage_from_envelope_rejects_bool_and_non_int():
    env = {"usage": {"input_tokens": True, "output_tokens": "47"}}
    assert worker._usage_from_envelope(env) is None


def test_usage_from_envelope_keeps_partial_counts():
    env = {"usage": {"input_tokens": 100}}
    assert worker._usage_from_envelope(env) == {
        "input_tokens": 100, "cached_input_tokens": None, "output_tokens": None,
    }


def test_add_tokens_sums_across_invocations_treating_none_as_unknown():
    a = {"input_tokens": 10, "cached_input_tokens": None, "output_tokens": 1}
    b = {"input_tokens": 5, "cached_input_tokens": 2, "output_tokens": None}
    assert worker._add_tokens(a, b) == {
        "input_tokens": 15, "cached_input_tokens": 2, "output_tokens": 1,
    }
    assert worker._add_tokens(None, b) == b
    assert worker._add_tokens(a, None) == a
    assert worker._add_tokens(None, None) is None


def test_worker_result_carries_tokens_default_none():
    res = worker.WorkerResult(True, {"findings": []}, None, "seats:x")
    assert res.tokens is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_worker.py -q -k "usage or tokens"`

The quotes are load-bearing: unquoted, the shell splits `usage or tokens` into three arguments and pytest sees only `usage`.
Expected: FAIL with `AttributeError: module 'worker' has no attribute '_usage_from_envelope'`

- [ ] **Step 3: Add the field to WorkerResult**

In `skills/seats/scripts/worker.py`, inside the `WorkerResult` dataclass, after `session_id`:

```python
    # Normalised token counts, summed over every invocation this call made,
    # under the same rule cost_usd already follows: None is an absent
    # instrument, not zero. Three keys, not the envelope verbatim, because the
    # three CLIs spell usage differently and nothing downstream should learn
    # three spellings. Cumulative across turns, which is why it cannot answer
    # "did one request cross 200k" -- see _usage_from_envelope.
    tokens: "dict | None" = None
```

- [ ] **Step 4: Add the extractor beside `_cost_from_envelope`**

In `skills/seats/scripts/worker.py`, immediately after `_cost_from_envelope`:

```python
# The three usage spellings measured in reference/{grok,opus,codex}-json.md,
# mapped onto one vocabulary. cache_creation_input_tokens (opus only) has no
# twin in the other two and is deliberately dropped rather than folded into
# cached_input_tokens: summing unlike things to make a column line up is how a
# ledger starts lying.
_USAGE_KEYS = {
    "input_tokens": ("input_tokens",),
    "cached_input_tokens": ("cache_read_input_tokens", "cached_input_tokens"),
    "output_tokens": ("output_tokens",),
}


def _int_or_none(value):
    """Return value as int, or None. bool is not an int here (True is not 1)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _usage_from_envelope(envelope):
    """Return normalised token counts for one invocation, or None.

    None means the envelope carried no usable usage block at all -- the same
    distinction _cost_from_envelope draws, for the same reason: rendering an
    absent instrument as a real value is a failure this harness has already
    been bitten by.

    These counts are CUMULATIVE ACROSS TURNS, measured: reference/grok-json.md
    records total_tokens 199797 for a seven-turn run and states it is a sum,
    not a single request. The grok-4.7 price cliff is per request, so this
    number cannot say which request crossed it. It supports only the one-sided
    test: every turn's prompt is at most the cumulative input, so cumulative
    input under 200k proves no request crossed. Above it, the honest answer is
    unknown. Do not add a cliff:yes path here later.
    """
    if not isinstance(envelope, dict):
        return None
    usage = envelope.get("usage")
    if not isinstance(usage, dict):
        return None
    out = {}
    for name, sources in _USAGE_KEYS.items():
        value = None
        for key in sources:
            value = _int_or_none(usage.get(key))
            if value is not None:
                break
        out[name] = value
    if all(v is None for v in out.values()):
        return None
    return out


def _add_tokens(running, one):
    """Sum two token dicts where None means unknown rather than zero."""
    if one is None:
        return running
    if running is None:
        return dict(one)
    return {
        name: _add_cost(running.get(name), one.get(name))
        for name in _USAGE_KEYS
    }
```

`_add_cost` is reused deliberately: "None means unknown, and unknown plus a number is that number" is exactly the rule already written and tested there. Two copies of that rule would drift.

- [ ] **Step 5: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_worker.py -q`
Expected: PASS, all tests in the file.

- [ ] **Step 6: Populate tokens on the worker.py run path**

In `run_worker`, beside the existing cost lines. Replace:

```python
    cost = _cost_from_envelope(_parse_envelope(stdout))
    invocations = 1
```

with:

```python
    envelope = _parse_envelope(stdout)
    cost = _cost_from_envelope(envelope)
    tokens = _usage_from_envelope(envelope)
    invocations = 1
```

Then add `tokens=tokens` to every one of the five `WorkerResult(...)` constructions in `run_worker` that already pass `cost_usd=cost`, and in the resume loop replace:

```python
        cost = _add_cost(cost, _cost_from_envelope(_parse_envelope(stdout)))
```

with:

```python
        resumed_env = _parse_envelope(stdout)
        cost = _add_cost(cost, _cost_from_envelope(resumed_env))
        tokens = _add_tokens(tokens, _usage_from_envelope(resumed_env))
```

The two `WorkerResult` returns that carry no `cost_usd` (the pre-launch exception path at the top of `run_worker`) stay unchanged: nothing ran, so there is nothing to report.

- [ ] **Step 7: Run the whole suite**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q`
Expected: PASS, 251 passed (244 baseline + 7 new).

- [ ] **Step 8: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/worker.py skills/seats/scripts/tests/test_worker.py
git commit -m "seats: capture normalised token counts beside cost"
```

---

## Task 2: Wire tokens through the three launchers and the dispatch row

**Files:**
- Modify: `skills/seats/scripts/grok.py:189-235`, `skills/seats/scripts/opus.py`, `skills/seats/scripts/codex.py:214-322`
- Modify: `skills/seats/scripts/dispatch.py:167-178` (`_audit_fields`)
- Test: `skills/seats/scripts/tests/test_grok.py`, `test_opus.py`, `test_codex.py`, `test_dispatch.py`

**Interfaces:**
- Consumes: `worker._usage_from_envelope`, `worker._add_tokens`, `WorkerResult.tokens` (Task 1).
- Produces: every seat's persisted JSON row carries `"tokens": {...} | null`. Task 13 reads `row["tokens"]["input_tokens"]` for the ledger's cliff line.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_grok.py`:

```python
def test_grok_worker_reports_tokens_from_the_measured_envelope():
    env = {"structuredOutput": {"findings": []},
           "sessionId": "s1", "total_cost_usd": 0.5,
           "usage": {"input_tokens": 1000, "cache_read_input_tokens": 40,
                     "output_tokens": 7}}
    def runner(cmd, timeout, cwd=None):
        return 0, json.dumps(env), ""
    res = grok.run_grok_worker("p", {"type": "object", "required": ["findings"]},
                               "seats:x", runner=runner)
    assert res.ok
    assert res.tokens == {"input_tokens": 1000, "cached_input_tokens": 40,
                          "output_tokens": 7}


def test_grok_worker_tokens_absent_stays_none():
    env = {"structuredOutput": {"findings": []}, "sessionId": "s1"}
    def runner(cmd, timeout, cwd=None):
        return 0, json.dumps(env), ""
    res = grok.run_grok_worker("p", {"type": "object", "required": ["findings"]},
                               "seats:x", runner=runner)
    assert res.ok
    assert res.tokens is None
```

Add to `skills/seats/scripts/tests/test_codex.py`:

```python
def test_codex_worker_sums_usage_across_turn_completed_events(tmp_path):
    # codex emits one turn.completed per turn; the launcher must sum them,
    # because a multi-turn seat that reported only its last turn would
    # understate its own input. reference/codex-json.md carries the shape.
    stream = "\n".join([
        json.dumps({"type": "thread.started", "thread_id": "t1"}),
        json.dumps({"type": "turn.completed",
                    "usage": {"input_tokens": 100, "cached_input_tokens": 10,
                              "output_tokens": 5}}),
        json.dumps({"type": "turn.completed",
                    "usage": {"input_tokens": 200, "cached_input_tokens": 20,
                              "output_tokens": 6}}),
    ])
    assert codex.usage_from_events(stream) == {
        "input_tokens": 300, "cached_input_tokens": 30, "output_tokens": 11,
    }


def test_codex_usage_from_events_absent_is_none():
    stream = json.dumps({"type": "thread.started", "thread_id": "t1"})
    assert codex.usage_from_events(stream) is None
```

Add to `skills/seats/scripts/tests/test_dispatch.py`:

```python
def test_audit_fields_carry_tokens():
    class Res:
        cost_usd = 1.0
        session_id = "s"
        invocations = 1
        tokens = {"input_tokens": 5, "cached_input_tokens": None,
                  "output_tokens": 2}
    assert dispatch._audit_fields(Res())["tokens"] == {
        "input_tokens": 5, "cached_input_tokens": None, "output_tokens": 2,
    }


def test_audit_fields_tokens_default_none_when_launcher_omits_them():
    class Old:
        pass
    assert dispatch._audit_fields(Old())["tokens"] is None
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q -k "tokens or usage_from_events"`
Expected: FAIL — `AttributeError: module 'codex' has no attribute 'usage_from_events'` and assertion errors on `res.tokens`.

- [ ] **Step 3: Add `tokens` to `_audit_fields`**

In `skills/seats/scripts/dispatch.py`, in `_audit_fields`, add one entry to the returned dict:

```python
        "tokens": getattr(res, "tokens", None),
```

The existing docstring already explains the `getattr`-with-default rule; no new comment is needed.

- [ ] **Step 4: Populate tokens in grok.py**

In `skills/seats/scripts/grok.py`, import the extractor by adding `_usage_from_envelope` to the existing `from worker import (...)` block. Then after `cost = _cost_from_envelope(envelope)` add:

```python
    tokens = _usage_from_envelope(envelope)
```

and add `tokens=tokens` to every `WorkerResult(...)` in `run_grok_worker` that already passes `cost_usd=cost`. The two early returns above the envelope parse (runner exception, non-zero exit) stay unchanged — no envelope was parsed, so there is nothing to report.

- [ ] **Step 5: Populate tokens in opus.py**

`opus.py` parses its own envelope under the snake_case key names measured in `reference/opus-json.md`. Import `_usage_from_envelope` from `worker` the same way, call it on the parsed envelope, and add `tokens=tokens` to every `WorkerResult(...)` that already passes `cost_usd`. `_usage_from_envelope` already handles opus's `cache_read_input_tokens` spelling (Task 1 test pins it), so no opus-specific mapping is needed.

- [ ] **Step 6: Add `usage_from_events` to codex.py**

codex has no single envelope: usage arrives on each `turn.completed` line. Add beside `parse_events` in `skills/seats/scripts/codex.py`:

```python
EVENT_TURN_COMPLETED = "turn.completed"


def usage_from_events(stdout):
    """Sum usage across every turn.completed line, or None if none carried it.

    One event per turn (reference/codex-json.md), so a multi-turn seat that
    reported only its last event would understate its own input. Summed here
    for the same reason worker.py sums across resumes.
    """
    total = None
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except (TypeError, ValueError):
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") != EVENT_TURN_COMPLETED:
            continue
        total = _add_tokens(total, _usage_from_envelope(event))
    return total
```

Add `_usage_from_envelope` and `_add_tokens` to codex.py's existing `from worker import (...)` block.

- [ ] **Step 7: Use it in `run_codex_worker`**

In `run_codex_worker`, immediately after `thread_id, failure = parse_events(stdout)`:

```python
    tokens = usage_from_events(stdout)
```

Add `tokens=tokens` to every `WorkerResult(...)` after that line, including the final success return. `cost_usd` stays `None` on all of them — codex reports no dollar figure, and Task 13's ledger renders that as "instrument absent", not free.

- [ ] **Step 8: Run the whole suite**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q`
Expected: PASS, 257 passed.

- [ ] **Step 9: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/grok.py skills/seats/scripts/opus.py \
        skills/seats/scripts/codex.py skills/seats/scripts/dispatch.py \
        skills/seats/scripts/tests/
git commit -m "seats: record per-seat token counts on every launcher and row"
```

---

## Task 3: The three pre-checks

Spec §8 requires these before the body is built. Each can stop the design; running them after writing 800 lines is how a plan wastes a week.

**Files:**
- Create: `skills/seats/scripts/probe_v2.py`
- Test: none. This script *is* a measurement; a unit test asserting what a live CLI returns would be asserting the mock.

**Interfaces:**
- Consumes: `codex.strict_schema` (existing).
- Produces: a recorded answer to three questions. Task 4 depends on pre-check A passing; Task 6 on B; Task 9 on C.

- [ ] **Step 1: Write the probe script**

Create `skills/seats/scripts/probe_v2.py`:

```python
#!/usr/bin/env python3
"""The three checks spec section 8 requires before the v2 body is built.

Each one can stop the design, so each is a committed script rather than a
sentence in a plan: a measurement nobody can re-run is a claim.

  a  the flat assertion object survives every launcher's wire schema
  b  the pinned rg invocation actually differs from bare rg on a tree with
     a .gitignore -- if it does not, pinning bought nothing
  c  assertion_capable picks out external, and only external

a costs money and needs the codex CLI. b and c are free and local.
"""

import json
import os
import subprocess
import sys
import tempfile

import catalog
import codex

# The v2 wire assertion, flattened. Written here rather than imported from
# dispatch so this probe can run before Task 4 exists.
FLAT_ASSERTION = {
    "type": ["object", "null"],
    "properties": {
        "type": {"type": "string"},
        "path": {"type": ["string", "null"]},
        "line": {"type": ["integer", "null"]},
        "line_end": {"type": ["integer", "null"]},
        "text": {"type": ["string", "null"]},
        "scope": {"type": ["string", "null"]},
        "symbol": {"type": ["string", "null"]},
        "pattern": {"type": ["string", "null"]},
        "match": {"type": ["string", "null"]},
        "relation": {"type": ["string", "null"]},
        "value": {"type": ["integer", "null"]},
        "unit": {"type": ["string", "null"]},
        "argv": {"type": ["array", "null"], "items": {"type": "string"}},
        "expect_exit": {"type": ["integer", "null"]},
        "expect_stream": {"type": ["string", "null"]},
        "expect_contains": {"type": ["string", "null"]},
    },
}

PROBE_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "assertion": FLAT_ASSERTION,
                    "significance": {"type": "string"},
                    "confidence": {"type": "integer"},
                    "kind": {"type": "string"},
                },
                "required": ["assertion", "significance", "confidence", "kind"],
            },
        },
        "looked_at": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["findings"],
}

PROMPT = (
    "Return exactly one finding. Its assertion must have type "
    '"text_at", path "x.py", line 1, text "hello world", and null for every '
    "other assertion field. significance: any sentence. confidence: 3. "
    'kind: "probe".'
)


def probe_a_codex():
    """Send the flat schema through codex exec and report what came back."""
    hardened = codex.strict_schema(PROBE_SCHEMA)
    tmp = tempfile.mkdtemp(prefix="probe-v2-")
    schema_path = os.path.join(tmp, "schema.json")
    last_path = os.path.join(tmp, "last.json")
    with open(schema_path, "w", encoding="utf-8") as handle:
        json.dump(hardened, handle)
    cmd = [
        "codex", "exec", "--sandbox", "read-only", "--skip-git-repo-check",
        "--json", "--output-schema", schema_path, "-o", last_path,
        "-m", codex.MODEL, "-c", f"model_reasoning_effort={codex.EFFORT}",
        PROMPT,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300,
                          stdin=subprocess.DEVNULL)
    print(f"  exit {proc.returncode}")
    if "invalid_json_schema" in (proc.stdout or ""):
        print("  FAIL: codex rejected the flat schema")
        for line in (proc.stdout or "").splitlines():
            if "invalid_json_schema" in line:
                print(f"    {line[:400]}")
        return False
    try:
        with open(last_path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError) as exc:
        print(f"  FAIL: no usable payload: {exc}")
        return False
    print(f"  payload: {json.dumps(payload)[:400]}")
    ok = isinstance(payload.get("findings"), list) and payload["findings"]
    print("  PASS" if ok else "  FAIL: findings empty or wrong type")
    return bool(ok)


def probe_b_rg():
    """Does --no-ignore --hidden --no-config change the answer? It must."""
    tmp = tempfile.mkdtemp(prefix="probe-rg-")
    os.makedirs(os.path.join(tmp, "sub"), exist_ok=True)
    with open(os.path.join(tmp, ".gitignore"), "w") as handle:
        handle.write("sub/\n")
    with open(os.path.join(tmp, "sub", "hit.txt"), "w") as handle:
        handle.write("NEEDLE_TOKEN\n")
    with open(os.path.join(tmp, ".hidden.txt"), "w") as handle:
        handle.write("NEEDLE_TOKEN\n")
    subprocess.run(["git", "init", "-q", tmp], check=False,
                   capture_output=True)

    def count(argv):
        proc = subprocess.run(argv, capture_output=True, text=True, cwd=tmp)
        return proc.returncode, (proc.stdout or "").strip()

    bare = ["rg", "--fixed-strings", "--count-matches", "--",
            "NEEDLE_TOKEN", "."]
    pinned = ["rg", "--no-config", "--no-require-git", "--no-ignore",
              "--hidden", "--no-binary", "--glob", "!.git/",
              "--fixed-strings", "--count-matches", "--", "NEEDLE_TOKEN", "."]
    bare_code, bare_out = count(bare)
    pin_code, pin_out = count(pinned)
    print(f"  bare   exit {bare_code}: {bare_out!r}")
    print(f"  pinned exit {pin_code}: {pin_out!r}")
    differs = (bare_code, bare_out) != (pin_code, pin_out)
    print("  PASS: pinning changes the answer" if differs
          else "  FAIL: no difference; pinning bought nothing")
    return differs


def probe_c_capable():
    """assertion_capable must exclude external and nothing else."""
    reach = {"read", "grep", "shell"}
    seats = catalog.load()
    incapable = sorted(s.id for s in seats if not (set(s.tools) & reach))
    print(f"  incapable: {incapable}")
    ok = incapable == ["external"]
    print("  PASS" if ok else "  FAIL: expected exactly ['external']")
    return ok


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    want = set(argv) or {"a", "b", "c"}
    results = {}
    if "b" in want:
        print("probe b: pinned rg vs bare rg")
        results["b"] = probe_b_rg()
    if "c" in want:
        print("probe c: assertion_capable over the catalogue")
        results["c"] = probe_c_capable()
    if "a" in want:
        print("probe a: flat assertion through codex exec (costs money)")
        results["a"] = probe_a_codex()
    print("\n" + "  ".join(f"{k}={'pass' if v else 'FAIL'}"
                           for k, v in sorted(results.items())))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Run the two free probes**

Run: `cd skills/seats/scripts && python3 probe_v2.py b c`
Expected:
```
probe b: pinned rg vs bare rg
  bare   exit 1: ''
  pinned exit 0: './sub/hit.txt:1\n./.hidden.txt:1'
  PASS: pinning changes the answer
probe c: assertion_capable over the catalogue
  incapable: ['external']
  PASS

  b=pass  c=pass
```
Exact ordering of the pinned probe's two output lines is not fixed by `rg`; what matters is that bare returns exit 1 (found nothing) and pinned returns exit 0 with both files. If probe c prints anything other than `['external']`, **stop** — Task 9's exemption rule is written against exactly that answer, and the spec's §3.5 claim is wrong.

- [ ] **Step 3: Run the paid probe**

Run: `cd skills/seats/scripts && python3 probe_v2.py a`
Expected: `exit 0`, a payload containing one finding whose `assertion.type` is `"text_at"`, and `PASS`.

If it prints `FAIL: codex rejected the flat schema`, **stop and report the exact `invalid_json_schema` message.** The nullable-type-array encoding is the one assumption in this plan that no local measurement can settle, and the fix is a spec change (§2.7), not a workaround here.

- [ ] **Step 4: Record the results**

Append the three verdicts, with the date and the exact commands, to `skills/seats/reference/codex-json.md` (probe a) and a new `## Verifier probes` section at the end of `skills/seats/reference/seats.md`... **no.** `reference/seats.md` is the frozen catalogue (§5) and must not grow a prose section. Put all three in `skills/seats/reference/verifier-probes.md` instead:

```markdown
# Verifier pre-checks (measured)

Run: `python3 scripts/probe_v2.py [a b c]` from `skills/seats/`.
Re-measure before trusting any of this against a newer CLI or ripgrep.

## a — flat assertion through codex exec

Date: <fill in>. Result: <pass|fail>. Exit: <n>.
Payload returned: <paste the one-line payload>.

## b — pinned rg vs bare rg

Date: <fill in>. bare: exit <n>, <output>. pinned: exit <n>, <output>.
Pinning changes the answer: <yes|no>.

## c — assertion_capable over the catalogue

Date: <fill in>. Seats with no read/grep/shell token: <list>.
```

Fill in the placeholders with the real values from Steps 2 and 3 before committing. A `<fill in>` reaching the repository is a plan failure.

- [ ] **Step 5: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/probe_v2.py skills/seats/reference/verifier-probes.md
git commit -m "seats: the three v2 pre-checks, as a script and a measurement record"
```

---

## Task 4: The v2 finding schema and payload floor

**Files:**
- Modify: `skills/seats/scripts/dispatch.py:39-64` (`FINDINGS_SCHEMA`) and `dispatch.py:200-247` (`_payload_findings_error`)
- Test: `skills/seats/scripts/tests/test_dispatch.py`

**Interfaces:**
- Consumes: pre-check A from Task 3.
- Produces: `dispatch.FINDINGS_SCHEMA` (v2 shape) and `dispatch.ASSERTION_FIELDS: tuple[str, ...]`. Task 5's verifier reads assertions in this shape; Task 9's ledger reads `finding["significance"]`.

**The one thing to get right:** the wire is permissive and the verifier judges. A wrong `type` value, a missing per-type field, a bad `relation` — none of those are schema violations. They are `malformed:*` verdicts, one ledger row each (§2.7). The floor here checks only what makes the payload *readable*: findings is a list, each item is an object, `significance`/`kind` are non-empty strings, `confidence` is an integer 1..5, and `assertion` is present and is either `null` or an object.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_dispatch.py`:

```python
def _finding(**over):
    base = {"assertion": None, "significance": "why it matters",
            "confidence": 3, "kind": "gap"}
    base.update(over)
    return base


def test_v2_floor_accepts_a_null_assertion():
    assert dispatch._payload_findings_error({"findings": [_finding()]}) is None


def test_v2_floor_accepts_a_flat_assertion_object():
    a = {"type": "text_at", "path": "p.py", "line": 1, "text": "hello there"}
    assert dispatch._payload_findings_error(
        {"findings": [_finding(assertion=a)]}) is None


def test_v2_floor_requires_the_assertion_key_even_when_null():
    bad = {"significance": "s", "confidence": 3, "kind": "k"}
    err = dispatch._payload_findings_error({"findings": [bad]})
    assert err is not None and "assertion" in err


def test_v2_floor_rejects_a_non_object_non_null_assertion():
    err = dispatch._payload_findings_error(
        {"findings": [_finding(assertion="text_at p.py:1")]})
    assert err is not None and "assertion" in err


def test_v2_floor_rejects_confidence_outside_one_to_five():
    for bad in (0, 6, -1, 88):
        err = dispatch._payload_findings_error(
            {"findings": [_finding(confidence=bad)]})
        assert err is not None, f"confidence {bad} should be refused"
    assert dispatch._payload_findings_error(
        {"findings": [_finding(confidence=True)]}) is not None


def test_v2_floor_does_not_judge_assertion_contents():
    # A wrong type value and a missing per-type field are the verifier's
    # business (malformed, one ledger row) -- not a hole for the whole seat.
    a = {"type": "no_such_type", "value": 3}
    assert dispatch._payload_findings_error(
        {"findings": [_finding(assertion=a)]}) is None


def test_v2_floor_rejects_unknown_assertion_keys():
    a = {"type": "text_at", "path": "p.py", "shell_command": "rm -rf /"}
    err = dispatch._payload_findings_error(
        {"findings": [_finding(assertion=a)]})
    assert err is not None and "shell_command" in err


def test_v2_floor_still_accepts_the_empty_findings_list():
    assert dispatch._payload_findings_error({"findings": []}) is None


def test_v1_finding_is_refused_by_the_v2_floor():
    v1 = {"claim": "c", "evidence": "e", "confidence": 3, "kind": "k"}
    assert dispatch._payload_findings_error({"findings": [v1]}) is not None
```

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_dispatch.py -q -k "v2_floor or v1_finding"`
Expected: FAIL — the current floor demands `claim` and `evidence`, so the v2 findings are rejected and the v1 finding is accepted. Both directions fail.

- [ ] **Step 3: Replace the schema**

In `skills/seats/scripts/dispatch.py`, replace `FINDINGS_SCHEMA` with:

```python
# Every assertion field, flat. Not a five-way union: codex's strict_schema
# walks only `properties` and `items`, never oneOf/anyOf, and strict form makes
# every declared property required -- so a heterogeneous union does not reach
# the wire at all (measured, scripts/probe_v2.py probe a). Flattening moves the
# per-type field requirements to the verifier, where a wrong field costs one
# malformed row instead of taking the seat's other twenty-four findings down
# with it.
ASSERTION_FIELDS = (
    "type", "path", "line", "line_end", "text", "scope", "symbol", "pattern",
    "match", "relation", "value", "unit", "argv",
    "expect_exit", "expect_stream", "expect_contains",
)

_ASSERTION = {
    "type": ["object", "null"],
    "properties": {
        "type": {"type": "string"},
        "path": {"type": ["string", "null"]},
        "line": {"type": ["integer", "null"]},
        "line_end": {"type": ["integer", "null"]},
        "text": {"type": ["string", "null"]},
        "scope": {"type": ["string", "null"]},
        "symbol": {"type": ["string", "null"]},
        "pattern": {"type": ["string", "null"]},
        "match": {"type": ["string", "null"]},
        "relation": {"type": ["string", "null"]},
        "value": {"type": ["integer", "null"]},
        "unit": {"type": ["string", "null"]},
        "argv": {"type": ["array", "null"], "items": {"type": "string"}},
        "expect_exit": {"type": ["integer", "null"]},
        "expect_stream": {"type": ["string", "null"]},
        "expect_contains": {"type": ["string", "null"]},
    },
}

# v2. `assertion` is required and nullable: omission is not allowed, so a seat
# decides every time whether it is stating a decidable fact or an
# interpretation. `claim` and `evidence` are gone -- asking whether evidence
# supports a claim is the undecidable question v2 exists to stop asking.
# `findings: []` is still a first-class answer and must stay cheap to give.
FINDINGS_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "assertion": _ASSERTION,
                    "significance": {"type": "string"},
                    "confidence": {"type": "integer"},
                    "kind": {"type": "string"},
                },
                "required": ["assertion", "significance", "confidence", "kind"],
            },
        },
        "looked_at": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["findings"],
}

CONFIDENCE_MIN = 1
CONFIDENCE_MAX = 5
```

- [ ] **Step 4: Replace the floor**

Replace the body of `_payload_findings_error` in `skills/seats/scripts/dispatch.py` with:

```python
def _payload_findings_error(payload):
    """Return an error string if payload is not a v2 findings object, else None.

    Deliberately narrow, and narrower than it looks. This checks that the
    payload is READABLE: findings is a list of objects, significance and kind
    are non-empty strings, confidence is an integer in 1..5, and assertion is
    present and is either null or an object with no keys outside
    ASSERTION_FIELDS.

    It does not check that an assertion is well formed for its own type. A
    wrong `type` value or a text_at with no `path` is a malformed verdict --
    one row in the ledger, charged to the seat, kill withheld -- and not a
    hole. A schema violation kills the seat and loses every finding it made;
    charging that to one mistyped field would be the wrong grain entirely.

    The unknown-key check is not pedantry: additionalProperties is false on
    the wire, so a key outside the vocabulary means the payload did not come
    through the schema this module handed out.
    """
    if payload is None:
        return "success payload is None (required key 'findings' missing)"
    if not isinstance(payload, dict):
        return (
            f"success payload is {type(payload).__name__}, "
            f"not an object carrying 'findings'"
        )
    if "findings" not in payload:
        return "success payload lacks required key 'findings'"
    findings = payload["findings"]
    if not isinstance(findings, list):
        return f"findings is {type(findings).__name__}, not a list"
    for index, item in enumerate(findings):
        if not isinstance(item, dict):
            return (
                f"findings[{index}]: expected object, "
                f"got {type(item).__name__}"
            )
        for field in ("significance", "kind"):
            if field not in item:
                return f"findings[{index}]: missing field {field!r}"
            value = item[field]
            if not isinstance(value, str) or value == "":
                return (
                    f"findings[{index}]: field {field!r} must be a "
                    f"non-empty string, got {type(value).__name__}"
                )
        if "confidence" not in item:
            return f"findings[{index}]: missing field 'confidence'"
        conf = item["confidence"]
        # bool is a subclass of int; reject it so True is not confidence 1.
        if isinstance(conf, bool) or not isinstance(conf, int):
            return (
                f"findings[{index}]: field 'confidence' must be an "
                f"integer, got {type(conf).__name__}"
            )
        if not CONFIDENCE_MIN <= conf <= CONFIDENCE_MAX:
            return (
                f"findings[{index}]: field 'confidence' must be "
                f"{CONFIDENCE_MIN}..{CONFIDENCE_MAX}, got {conf}"
            )
        if "assertion" not in item:
            return f"findings[{index}]: missing field 'assertion'"
        assertion = item["assertion"]
        if assertion is None:
            continue
        if not isinstance(assertion, dict):
            return (
                f"findings[{index}]: field 'assertion' must be an object "
                f"or null, got {type(assertion).__name__}"
            )
        unknown = sorted(set(assertion) - set(ASSERTION_FIELDS))
        if unknown:
            return (
                f"findings[{index}]: assertion has unknown key(s) "
                f"{', '.join(repr(k) for k in unknown)}"
            )
    return None
```

- [ ] **Step 5: Update the module docstring's schema sentence**

In `skills/seats/scripts/dispatch.py`, the module docstring says a success must carry "a findings payload whose items have the shape FINDINGS_SCHEMA describes". That is still true; leave it. But the comment block above `FINDINGS_SCHEMA` that begins "Every seat returns this shape" was replaced in Step 3 — confirm no stale reference to `claim` or `evidence` remains:

Run: `cd skills/seats/scripts && rg -n 'claim|evidence' dispatch.py`
Expected: no output.

- [ ] **Step 6: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q`
Expected: FAIL. Existing `test_dispatch.py` tests were written against the v1 floor and now break. Read each failure and update the fixture to the v2 finding shape — do **not** loosen the floor to make an old test pass. Expect roughly a dozen such updates.

- [ ] **Step 7: Run again after updating the fixtures**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q`
Expected: PASS. Report the new total.

- [ ] **Step 8: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/dispatch.py skills/seats/scripts/tests/test_dispatch.py
git commit -m "seats: v2 finding shape -- flat assertion, significance, no evidence"
```

---

## Task 5: verify.py — the verdict record and `text_at`

**Files:**
- Create: `skills/seats/scripts/verify.py`
- Test: `skills/seats/scripts/tests/test_verify.py`

**Interfaces:**
- Consumes: `dispatch.ASSERTION_FIELDS` (Task 4) — imported, not re-declared.
- Produces:
  - `verify.Verdict` dataclass with fields `verdict: str`, `root: str`, `checked_at_rev: str`, `detail: dict`, `ms: int`
  - `verify.git_rev(root) -> str` returning a short rev or `"dirty"` or `"unknown"`
  - `verify.verify_one(assertion, root, allowlist=None) -> Verdict`
  - `verify.TEXT_MIN_NONSPACE = 8`
  Tasks 6, 7 and 8 add type handlers to the same `verify_one` dispatch. Task 9 reads `Verdict.verdict`.

- [ ] **Step 1: Write the failing test**

Create `skills/seats/scripts/tests/test_verify.py`:

```python
import os

import pytest

import verify


def write(tmp_path, name, text):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def a(**fields):
    """A flat assertion with only the named fields set."""
    return dict(fields)


def test_text_at_held_on_an_exact_line(tmp_path):
    write(tmp_path, "plan.py", "x = 1\nMAX_INSPECT = 12\ny = 2\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=2, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 1
    assert v.detail["hits"] == ["plan.py:2"]


def test_text_at_held_on_a_substring_of_the_line(tmp_path):
    write(tmp_path, "plan.py", "    MAX_INSPECT = 12  # the cap\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=1, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "held"


def test_text_at_keeps_leading_indent_and_strips_trailing_space(tmp_path):
    write(tmp_path, "f.py", "    indented body   \n")
    held = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="    indented"),
        str(tmp_path))
    assert held.verdict == "held"
    trailing = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="indented body"),
        str(tmp_path))
    assert trailing.verdict == "held"


def test_text_at_refuted_when_the_line_says_something_else(tmp_path):
    write(tmp_path, "plan.py", "MAX_INSPECT = 99\n")
    v = verify.verify_one(
        a(type="text_at", path="plan.py", line=1, text="MAX_INSPECT = 12"),
        str(tmp_path))
    assert v.verdict == "refuted"
    assert v.detail["actual"] == "MAX_INSPECT = 99"


def test_text_at_refuted_when_the_file_is_missing(tmp_path):
    v = verify.verify_one(
        a(type="text_at", path="gone.py", line=1, text="anything at all"),
        str(tmp_path))
    assert v.verdict == "refuted"


def test_text_at_refuted_when_the_line_is_past_the_end(tmp_path):
    write(tmp_path, "f.py", "one line only\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=40, text="one line only"),
        str(tmp_path))
    assert v.verdict == "refuted"


def test_text_at_line_range_matches_any_line_in_it(tmp_path):
    write(tmp_path, "f.py", "a\nb\nNEEDLE HERE ok\nd\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=2, line_end=4,
          text="NEEDLE HERE ok"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["hits"] == ["f.py:3"]


def test_text_at_malformed_when_text_is_too_short(tmp_path):
    write(tmp_path, "f.py", "abc\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="abc"), str(tmp_path))
    assert v.verdict == "malformed:text_too_short"


def test_text_at_counts_non_space_characters_for_the_minimum(tmp_path):
    write(tmp_path, "f.py", "a b c d e f g h\n")
    # 8 non-space characters spread over 15 -- long enough.
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="a b c d e f g h"),
        str(tmp_path))
    assert v.verdict == "held"


def test_text_at_malformed_without_a_path(tmp_path):
    v = verify.verify_one(
        a(type="text_at", line=1, text="something long"), str(tmp_path))
    assert v.verdict == "malformed:missing_field_for_type"


def test_unknown_type_is_malformed(tmp_path):
    v = verify.verify_one(a(type="teleport", path="f.py"), str(tmp_path))
    assert v.verdict == "malformed:unknown_type"


def test_null_assertion_is_interpretive(tmp_path):
    v = verify.verify_one(None, str(tmp_path))
    assert v.verdict == "interpretive"


def test_path_escaping_the_root_is_out_of_scope(tmp_path):
    for bad in ("../etc/passwd", "/etc/passwd", "sub/../../x"):
        v = verify.verify_one(
            a(type="text_at", path=bad, line=1, text="root:x:0:0:root"),
            str(tmp_path))
        assert v.verdict == "unverifiable:out_of_scope", bad


def test_symlink_escaping_the_root_is_out_of_scope(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret content here\n", encoding="utf-8")
    os.symlink(str(outside), str(tmp_path / "link.txt"))
    v = verify.verify_one(
        a(type="text_at", path="link.txt", line=1, text="secret content here"),
        str(tmp_path))
    assert v.verdict == "unverifiable:out_of_scope"


def test_file_over_the_size_budget_is_unverifiable(tmp_path):
    big = tmp_path / "big.bin"
    big.write_bytes(b"x" * (verify.MAX_FILE_BYTES + 1))
    v = verify.verify_one(
        a(type="text_at", path="big.bin", line=1, text="xxxxxxxxxx"),
        str(tmp_path))
    assert v.verdict == "unverifiable:file_too_large"


def test_verdict_carries_root_rev_and_timing(tmp_path):
    write(tmp_path, "f.py", "the needle line\n")
    v = verify.verify_one(
        a(type="text_at", path="f.py", line=1, text="the needle line"),
        str(tmp_path))
    assert v.root == str(tmp_path)
    assert isinstance(v.checked_at_rev, str) and v.checked_at_rev
    assert isinstance(v.ms, int) and v.ms >= 0
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_verify.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'verify'`

- [ ] **Step 3: Write verify.py**

Create `skills/seats/scripts/verify.py`:

```python
#!/usr/bin/env python3
"""Turn one assertion into one verdict. No LLM, no network, no writes.

This is the module the whole of v2 rests on, so its limits are stated rather
than discovered. It decides five things and nothing else: does this literal
text sit on this line, does this literal symbol occur in this scope, how many
times, and does this allow-listed command exit and print as claimed.

Whether that fact SUPPORTS the seat's interpretation is not asked. That
question is undecidable and asking it is what v1 got wrong: the gate inspected
the evidence while the interpretation was what got promoted. Here the fact IS
the finding and the interpretation sits outside in `significance`, unchecked
and always shown.

Five verdicts, and only one of them kills:

  held                     the fact is true
  refuted                  the seat asserted a decidable fact and it was false
  interpretive             the seat declared assertion: null
  unverifiable:<reason>    the environment could not decide -- not the seat
  malformed:<reason>       the assertion breaks the convention -- the seat,
                           but a ledger row, not a kill

Charging an environment fault to the seat is the failure this split exists to
prevent, which is why the missing-file case is the one judgment call worth
reading twice: a file the seat named and that is not there is the seat's
error, but a file that MOVED between the seat's read and this pass is not.
run_verification (task 8) resolves that by refusing to emit refuted at all when
the tree changed under it.
"""

import os
import subprocess
import time
from dataclasses import dataclass, field
from functools import lru_cache

# Deliberately does NOT import dispatch. dispatch imports this module (task
# 13), so an import back would be a cycle, and verify.py does not need the
# field list: it reads named fields off the assertion and refuses what it does
# not recognise. The wire vocabulary lives in dispatch.ASSERTION_FIELDS
# because that is where the schema is handed out.

# Budgets, spec section 2.6.
PER_ASSERTION_S = 5
PER_COMMAND_S = 30
PER_SEAT_S = 120
PER_RUN_S = 600
MAX_COMMANDS_PER_RUN = 30
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_SCOPE_FILES = 20_000

# A `text` shorter than this matches too much to mean anything: "def" is on
# every second line of a Python file, so holding it is not evidence of
# anything and refuting it is not a defect. Counted over non-space characters
# so padding a short string with spaces does not buy a pass.
TEXT_MIN_NONSPACE = 8

# The environment every subprocess this module launches receives. Not
# inherited: inheriting makes the verdict depend on the operator's shell, and
# it hands whatever credentials are in the environment to a command a seat
# chose. RIPGREP_CONFIG_PATH is the specific one that would silently change a
# search result, and --no-config closes it a second time.
FIXED_ENV = {
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    "HOME": os.environ.get("HOME", "/"),
    "LANG": "C",
    "NO_COLOR": "1",
}

TYPES = ("text_at", "symbol_present", "symbol_absent", "count_relation",
         "command_result")


@dataclass(frozen=True)
class Verdict:
    verdict: str
    root: str
    checked_at_rev: str
    detail: dict = field(default_factory=dict)
    ms: int = 0


@lru_cache(maxsize=32)
def git_rev(root):
    """Return a short rev for root, or 'dirty', or 'unknown'.

    'dirty' rather than the rev when the tree has uncommitted changes: the rev
    would name a tree that is not the one being verified, which is worse than
    admitting the tree is unnamed. 'unknown' when root is not a repository at
    all -- a perfectly ordinary case for a scratch tree.

    Cached because a verification pass asks for this once per assertion and it
    costs two subprocesses each time -- a thirty-assertion seat would pay for
    sixty git invocations to learn the same fact. Caching is also the more
    correct answer: one pass should record one rev, not a rev that drifts
    part-way down a seat's findings. A process that outlives a pass must call
    git_rev.cache_clear() before the next one.
    """
    try:
        head = subprocess.run(
            ["git", "-C", root, "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
        )
        if head.returncode != 0:
            return "unknown"
        status = subprocess.run(
            ["git", "-C", root, "status", "--porcelain"],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
        )
        if status.returncode != 0:
            return "unknown"
        if status.stdout.strip():
            return "dirty"
        return head.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def resolve_in_root(root, rel):
    """Return the absolute path of rel inside root, or None if it escapes.

    realpath on both sides, so a symlink pointing out of the tree is caught
    too. A seat that names ../../.ssh/id_rsa is not a seat with a typo.
    """
    if not isinstance(rel, str) or not rel:
        return None
    if os.path.isabs(rel):
        return None
    root_real = os.path.realpath(root)
    target = os.path.realpath(os.path.join(root_real, rel))
    if target == root_real:
        return target
    if not target.startswith(root_real + os.sep):
        return None
    return target


def _nonspace_len(text):
    return sum(1 for ch in text if not ch.isspace())


def _missing(assertion, *names):
    """Return True if any named field is absent or None."""
    return any(assertion.get(name) is None for name in names)


def _verify_text_at(assertion, root):
    if _missing(assertion, "path", "line", "text"):
        return "malformed:missing_field_for_type", {}
    text = assertion["text"]
    if not isinstance(text, str):
        return "malformed:missing_field_for_type", {}
    if _nonspace_len(text) < TEXT_MIN_NONSPACE:
        return "malformed:text_too_short", {"nonspace": _nonspace_len(text)}
    start = assertion["line"]
    end = assertion.get("line_end") or start
    if not isinstance(start, int) or not isinstance(end, int):
        return "malformed:missing_field_for_type", {}
    if start < 1 or end < start:
        return "malformed:bad_line_range", {"line": start, "line_end": end}

    target = resolve_in_root(root, assertion["path"])
    if target is None:
        return "unverifiable:out_of_scope", {"path": assertion["path"]}
    try:
        size = os.path.getsize(target)
    except OSError:
        # Named a file that is not there. That is the seat's claim being
        # false, not the environment failing -- subject to the tree-moved
        # guard in run_verification.
        return "refuted", {"reason": "file not found",
                           "path": assertion["path"]}
    if size > MAX_FILE_BYTES:
        return "unverifiable:file_too_large", {"bytes": size}
    try:
        with open(target, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().split("\n")
    except OSError as exc:
        return "unverifiable:unreadable", {"error": str(exc)}

    needle = text.rstrip()
    hits = []
    actual = None
    for number in range(start, end + 1):
        if number > len(lines):
            break
        line = lines[number - 1].rstrip()
        if actual is None:
            actual = line
        if needle in line:
            hits.append(f"{assertion['path']}:{number}")
    if hits:
        return "held", {"match_count": len(hits), "hits": hits[:3]}
    if actual is None:
        return "refuted", {"reason": "line past end of file",
                           "lines": len(lines)}
    return "refuted", {"reason": "text not on line", "actual": actual}


_HANDLERS = {
    "text_at": _verify_text_at,
}


def verify_one(assertion, root, allowlist=None):
    """Return the Verdict for one assertion against root.

    assertion is the flat object dispatch.FINDINGS_SCHEMA describes, or None.
    allowlist is ignored by every type except command_result.
    """
    started = time.monotonic()
    rev = git_rev(root)

    def done(name, detail):
        return Verdict(
            verdict=name, root=root, checked_at_rev=rev, detail=detail,
            ms=int((time.monotonic() - started) * 1000),
        )

    if assertion is None:
        return done("interpretive", {})
    if not isinstance(assertion, dict):
        return done("malformed:not_an_object", {})
    kind = assertion.get("type")
    handler = _HANDLERS.get(kind)
    if handler is None:
        return done("malformed:unknown_type", {"type": kind})
    if handler is _verify_command_result:
        name, detail = handler(assertion, root, allowlist)
    else:
        name, detail = handler(assertion, root)
    return done(name, detail)
```

**Note on the last three lines:** `_verify_command_result` does not exist yet — it arrives in Task 8. Until then, write `verify_one`'s tail as just:

```python
    name, detail = handler(assertion, root)
    return done(name, detail)
```

and Task 8 replaces it with the three-line form above when it registers the command handler. Do not add a forward reference to a function that is not there; the module would not import.

- [ ] **Step 4: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_verify.py -q`
Expected: PASS, 16 passed.

- [ ] **Step 5: Run the whole suite**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/verify.py skills/seats/scripts/tests/test_verify.py
git commit -m "seats: verifier skeleton and text_at"
```

---

## Task 6: verify.py — the rg-backed types

**Files:**
- Modify: `skills/seats/scripts/verify.py`
- Test: `skills/seats/scripts/tests/test_verify.py`

**Interfaces:**
- Consumes: `verify.Verdict`, `verify.resolve_in_root`, `verify.FIXED_ENV`, `verify._HANDLERS` (Task 5).
- Produces: `verify.rg_argv(pattern, scope, word, unit) -> list[str]` and handlers for `symbol_present`, `symbol_absent`, `count_relation`. Task 8's budget accounting counts these as read/search assertions at 5s.

**Depends on:** pre-check B (Task 3) passing. If pinning `rg` made no difference on this machine, stop and say so before writing this task.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_verify.py`:

```python
def test_rg_argv_is_the_pinned_invocation():
    argv = verify.rg_argv("NEEDLE", "/abs/scope", word=True, unit="matches")
    assert argv[0] == "rg"
    for flag in ("--no-config", "--no-require-git", "--no-ignore", "--hidden",
                 "--no-binary", "--fixed-strings", "--word-regexp"):
        assert flag in argv, flag
    assert "--glob" in argv and "!.git/" in argv
    assert "--count-matches" in argv
    # The pattern must sit after the -- separator so a pattern that starts
    # with a dash is a pattern, not a flag.
    sep = argv.index("--")
    assert argv[sep + 1] == "NEEDLE"
    assert argv[sep + 2] == "/abs/scope"


def test_rg_argv_count_flag_follows_the_unit():
    for unit, flag in (("matches", "--count-matches"),
                       ("matching_lines", "--count"),
                       ("matching_files", "--files-with-matches")):
        assert flag in verify.rg_argv("p", "/s", word=False, unit=unit)


def test_rg_argv_omits_word_regexp_for_literal_match():
    assert "--word-regexp" not in verify.rg_argv(
        "p", "/s", word=False, unit="matches")


def test_symbol_present_held(tmp_path):
    write(tmp_path, "a.py", "value = compute_total()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 1


def test_symbol_present_refuted_when_absent(tmp_path):
    write(tmp_path, "a.py", "value = 1\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "refuted"


def test_symbol_absent_is_the_mirror(tmp_path):
    write(tmp_path, "a.py", "value = 1\n")
    held = verify.verify_one(
        a(type="symbol_absent", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert held.verdict == "held"
    write(tmp_path, "b.py", "compute_total()\n")
    refuted = verify.verify_one(
        a(type="symbol_absent", scope=".", symbol="compute_total"),
        str(tmp_path))
    assert refuted.verdict == "refuted"


def test_symbol_word_match_does_not_match_a_substring(tmp_path):
    write(tmp_path, "a.py", "compute_total_v2()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total",
          match="word"),
        str(tmp_path))
    assert v.verdict == "refuted"


def test_symbol_literal_match_does_match_a_substring(tmp_path):
    write(tmp_path, "a.py", "compute_total_v2()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total",
          match="literal"),
        str(tmp_path))
    assert v.verdict == "held"


def test_symbol_finds_hits_inside_comments_and_strings(tmp_path):
    # Stated limitation, not a bug: no parser, so a comment counts.
    write(tmp_path, "a.py", '# TODO: call compute_total\ns = "compute_total"\n')
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 2


def test_symbol_shorter_than_three_characters_is_malformed(tmp_path):
    write(tmp_path, "a.py", "xy\n")
    v = verify.verify_one(
        a(type="symbol_present", scope="a.py", symbol="xy"), str(tmp_path))
    assert v.verdict == "malformed:symbol_too_short"


def test_search_finds_ignored_and_hidden_files(tmp_path):
    write(tmp_path, ".gitignore", "vendor/\n")
    write(tmp_path, "vendor/dep.py", "compute_total()\n")
    write(tmp_path, ".hidden.py", "compute_total()\n")
    v = verify.verify_one(
        a(type="symbol_present", scope=".", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["match_count"] == 2


def test_count_relation_held(tmp_path):
    write(tmp_path, "cat.md", "group: independence\ngroup: breadth\n")
    v = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: independence",
          match="literal", relation="==", value=1, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["count"] == 1


def test_count_relation_refuted_reports_the_real_count(tmp_path):
    write(tmp_path, "cat.md", "group: breadth\ngroup: breadth\n")
    v = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: breadth",
          match="literal", relation="==", value=1, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "refuted"
    assert v.detail["count"] == 2


def test_count_relation_zero_is_a_real_count_not_an_error(tmp_path):
    write(tmp_path, "cat.md", "nothing here\n")
    v = verify.verify_one(
        a(type="count_relation", scope="cat.md", pattern="group: breadth",
          match="literal", relation="==", value=0, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "held"
    assert v.detail["count"] == 0


def test_count_relation_all_six_operators(tmp_path):
    write(tmp_path, "f.md", "aaa\naaa\naaa\n")
    cases = [("==", 3, "held"), ("!=", 3, "refuted"), ("<", 4, "held"),
             ("<=", 3, "held"), (">", 2, "held"), (">=", 4, "refuted")]
    for relation, value, want in cases:
        v = verify.verify_one(
            a(type="count_relation", scope="f.md", pattern="aaa",
              match="literal", relation=relation, value=value,
              unit="matching_lines"),
            str(tmp_path))
        assert v.verdict == want, f"{relation} {value}"


def test_count_relation_rejects_an_unknown_operator(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="=~", value=1, unit="matching_lines"),
        str(tmp_path))
    assert v.verdict == "malformed:bad_relation"


def test_count_relation_rejects_an_unknown_unit(tmp_path):
    write(tmp_path, "f.md", "aaa\n")
    v = verify.verify_one(
        a(type="count_relation", scope="f.md", pattern="aaa", match="literal",
          relation="==", value=1, unit="furlongs"),
        str(tmp_path))
    assert v.verdict == "malformed:bad_unit"


def test_scope_escaping_the_root_is_out_of_scope(tmp_path):
    v = verify.verify_one(
        a(type="symbol_present", scope="../", symbol="compute_total"),
        str(tmp_path))
    assert v.verdict == "unverifiable:out_of_scope"
```

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_verify.py -q`
Expected: FAIL — `AttributeError: module 'verify' has no attribute 'rg_argv'` and `malformed:unknown_type` for the three new types.

- [ ] **Step 3: Add the pinned invocation and the handlers**

In `skills/seats/scripts/verify.py`, add above `_HANDLERS`:

```python
SYMBOL_MIN = 3
RELATIONS = {
    "==": lambda got, want: got == want,
    "!=": lambda got, want: got != want,
    "<": lambda got, want: got < want,
    "<=": lambda got, want: got <= want,
    ">": lambda got, want: got > want,
    ">=": lambda got, want: got >= want,
}
COUNT_FLAG = {
    "matches": "--count-matches",
    "matching_lines": "--count",
    "matching_files": "--files-with-matches",
}
DEFAULT_UNIT = "matching_lines"


def rg_argv(pattern, scope, word, unit):
    """Build the one rg invocation this module is allowed to make.

    Every flag here is load-bearing and none of them is a preference:

      --no-config       RIPGREP_CONFIG_PATH could otherwise rewrite the search
      --no-require-git  a scratch tree that is not a repo must search the same
      --no-ignore       .gitignore must not decide whether a fact is true
      --hidden          nor must a leading dot
      --no-binary       explicit rather than relying on the default
      --glob !.git/     object files are not source and would inflate counts
      --fixed-strings   the seat's string is a string; regex is refused (2.2)

    Without them the same assertion at the same rev returns held on one
    machine and refuted on another, and the verifier stops being a function.
    Measured difference: scripts/probe_v2.py probe b.
    """
    argv = [
        "rg", "--no-config", "--no-require-git", "--no-ignore", "--hidden",
        "--no-binary", "--glob", "!.git/", "--fixed-strings",
    ]
    if word:
        argv.append("--word-regexp")
    argv.append(COUNT_FLAG[unit])
    argv.extend(["--", pattern, scope])
    return argv


def _run_rg(pattern, scope_abs, word, unit, timeout=PER_ASSERTION_S):
    """Return (exit_code, total_count) or (None, error string)."""
    try:
        proc = subprocess.run(
            rg_argv(pattern, scope_abs, word, unit),
            capture_output=True, text=True, timeout=timeout, env=FIXED_ENV,
        )
    except subprocess.TimeoutExpired:
        return None, "search_timeout"
    except OSError as exc:
        return None, f"search_error: {exc}"
    if proc.returncode >= 2:
        return None, f"search_error: {(proc.stderr or '').strip()[:200]}"
    total = 0
    for line in (proc.stdout or "").splitlines():
        if unit == "matching_files":
            total += 1
            continue
        # `path:count` for a directory scope, bare `count` for a single file.
        _, _, tail = line.rpartition(":")
        try:
            total += int(tail.strip())
        except ValueError:
            continue
    return proc.returncode, total


def _scope_ok(assertion, root, key):
    """Resolve a scope/path field, or return the verdict that refuses it."""
    value = assertion.get(key)
    if value is None or not isinstance(value, str) or not value:
        return None, ("malformed:missing_field_for_type", {})
    target = resolve_in_root(root, value)
    if target is None:
        return None, ("unverifiable:out_of_scope", {key: value})
    if os.path.isdir(target):
        count = 0
        for _dirpath, _dirnames, filenames in os.walk(target):
            count += len(filenames)
            if count > MAX_SCOPE_FILES:
                return None, ("unverifiable:scope_too_large", {"files": count})
    return target, None


def _verify_symbol(assertion, root):
    symbol = assertion.get("symbol")
    if not isinstance(symbol, str) or not symbol:
        return "malformed:missing_field_for_type", {}
    if len(symbol) < SYMBOL_MIN:
        return "malformed:symbol_too_short", {"symbol": symbol}
    target, refusal = _scope_ok(assertion, root, "scope")
    if refusal is not None:
        return refusal
    word = assertion.get("match") != "literal"
    code, result = _run_rg(symbol, target, word, "matches")
    if code is None:
        return f"unverifiable:{result}", {}
    present = code == 0
    want_present = assertion["type"] == "symbol_present"
    detail = {"match_count": result, "symbol": symbol}
    return ("held" if present == want_present else "refuted"), detail


def _verify_count_relation(assertion, root):
    pattern = assertion.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        return "malformed:missing_field_for_type", {}
    relation = assertion.get("relation")
    if relation not in RELATIONS:
        return "malformed:bad_relation", {"relation": relation}
    value = assertion.get("value")
    if isinstance(value, bool) or not isinstance(value, int):
        return "malformed:missing_field_for_type", {}
    unit = assertion.get("unit") or DEFAULT_UNIT
    if unit not in COUNT_FLAG:
        return "malformed:bad_unit", {"unit": unit}
    target, refusal = _scope_ok(assertion, root, "scope")
    if refusal is not None:
        return refusal
    word = assertion.get("match") != "literal"
    code, result = _run_rg(pattern, target, word, unit)
    if code is None:
        return f"unverifiable:{result}", {}
    # exit 1 is "no match", which is the count 0 -- a real answer, not an
    # error. A seat asserting "this appears zero times" is doing exactly the
    # job, and folding that into unverifiable would delete the useful half of
    # count_relation.
    count = 0 if code == 1 else result
    detail = {"count": count, "relation": relation, "value": value,
              "unit": unit}
    return ("held" if RELATIONS[relation](count, value) else "refuted"), detail
```

Then extend `_HANDLERS`:

```python
_HANDLERS = {
    "text_at": _verify_text_at,
    "symbol_present": _verify_symbol,
    "symbol_absent": _verify_symbol,
    "count_relation": _verify_count_relation,
}
```

- [ ] **Step 4: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_verify.py -q`
Expected: PASS, 34 passed.

- [ ] **Step 5: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/verify.py skills/seats/scripts/tests/test_verify.py
git commit -m "seats: symbol_present, symbol_absent, count_relation on a pinned rg"
```

---

## Task 7: verify.py — `command_result`

**Files:**
- Modify: `skills/seats/scripts/verify.py`
- Test: `skills/seats/scripts/tests/test_verify.py`

**Interfaces:**
- Consumes: `verify.FIXED_ENV`, `verify.PER_COMMAND_S`, `verify._HANDLERS` (Tasks 5–6).
- Produces: `verify.DEFAULT_ALLOWLIST: tuple`, `verify.GIT_READONLY: frozenset`, `verify.command_permitted(argv, allowlist) -> str | None`, and the `command_result` handler. Task 8 counts these against `MAX_COMMANDS_PER_RUN`.

**The rule that is easy to get backwards:** `execute` and `repro` are the only seats permitted to emit a `command_result`. That is a *seat* fact, and `verify_one` does not know which seat it is verifying. So `verify_one` takes an optional `seat_id`, and the permission check lives here rather than in the caller — a check the caller owns is a check the next caller forgets.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_verify.py`:

```python
COMMAND_SEATS = ("execute", "repro")


def test_command_result_held_on_exit_and_contains(tmp_path):
    write(tmp_path, "hello.txt", "the expected content\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
          expect_stream="stdout", expect_contains="expected content"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "held"


def test_command_result_refuted_when_the_output_differs(tmp_path):
    write(tmp_path, "hello.txt", "something else\n")
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0,
          expect_stream="stdout", expect_contains="expected content"),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "refuted"


def test_command_result_refuted_on_the_wrong_exit_code(tmp_path):
    v = verify.verify_one(
        a(type="command_result", argv=["ls", "nope-not-here"], expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "refuted"
    assert v.detail["exit"] != 0


def test_command_result_from_any_other_seat_is_malformed(tmp_path):
    for seat in ("refuter", "citation", "implement", None):
        v = verify.verify_one(
            a(type="command_result", argv=["ls"], expect_exit=0),
            str(tmp_path), seat_id=seat)
        assert v.verdict == "malformed:command_not_permitted_for_seat", seat


def test_command_outside_the_allowlist_is_malformed(tmp_path):
    for argv in (["python3", "-c", "print(1)"], ["node", "-e", "1"],
                 ["curl", "https://example.com"], ["sh", "-c", "ls"]):
        v = verify.verify_one(
            a(type="command_result", argv=argv, expect_exit=0),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:command_not_allowed", argv


def test_git_write_subcommands_are_refused(tmp_path):
    for sub in ("commit", "push", "checkout", "reset", "clean", "worktree"):
        v = verify.verify_one(
            a(type="command_result", argv=["git", sub], expect_exit=0),
            str(tmp_path), seat_id="execute")
        assert v.verdict == "malformed:command_not_allowed", sub


def test_git_worktree_list_is_allowed_but_bare_worktree_is_not(tmp_path):
    assert verify.command_permitted(
        ["git", "worktree", "list"], verify.DEFAULT_ALLOWLIST) is None
    assert verify.command_permitted(
        ["git", "worktree", "add", "x"], verify.DEFAULT_ALLOWLIST) is not None


def test_git_read_subcommands_are_allowed(tmp_path):
    for sub in ("status", "log", "show", "diff", "rev-parse", "ls-files"):
        assert verify.command_permitted(
            ["git", sub], verify.DEFAULT_ALLOWLIST) is None, sub


def test_empty_or_non_list_argv_is_malformed(tmp_path):
    for argv in ([], "ls -la", None, [1, 2]):
        v = verify.verify_one(
            a(type="command_result", argv=argv, expect_exit=0),
            str(tmp_path), seat_id="execute")
        assert v.verdict.startswith("malformed:"), argv


def test_no_shell_metacharacters_are_interpreted(tmp_path):
    # argv is a list, so this is one argument, not a pipeline. It should fail
    # to find a file by that name rather than run anything.
    v = verify.verify_one(
        a(type="command_result", argv=["cat", "a.txt; rm -rf /"],
          expect_exit=0),
        str(tmp_path), seat_id="execute")
    assert v.verdict == "refuted"


def test_command_result_without_a_sandbox_is_unverifiable(tmp_path):
    v = verify.verify_one(
        a(type="command_result", argv=["ls"], expect_exit=0),
        str(tmp_path), seat_id="execute", sandboxed=False)
    assert v.verdict == "unverifiable:no_sandbox"


def test_contains_matches_after_ansi_is_stripped(tmp_path):
    assert verify.strip_ansi("\x1b[31mred\x1b[0m text") == "red text"


def test_command_result_needs_at_least_one_expectation(tmp_path):
    v = verify.verify_one(
        a(type="command_result", argv=["ls"]), str(tmp_path), seat_id="execute")
    assert v.verdict == "malformed:no_expectation"
```

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_verify.py -q -k "command or git_ or ansi or shell_meta"`
Expected: FAIL — `TypeError: verify_one() got an unexpected keyword argument 'seat_id'`

- [ ] **Step 3: Add the allow-list and the handler**

In `skills/seats/scripts/verify.py`, add:

```python
import re

# The commands a seat may name. python3 and node are deliberately absent: they
# write files without a shell (open(p, "w") needs no pipeline), so keeping
# them here while section 2.4 promises "does not change the tree" would make
# that promise false. A run that needs them adds them explicitly and the
# ledger records verifier_tree_guarantee: allowlist_only.
DEFAULT_ALLOWLIST = ("rg", "git", "ls", "cat")

# git is the one allow-listed binary that can also destroy a tree, so it is
# allow-listed at the subcommand. "worktree" is listed with its subcommand
# because `git worktree list` reads and `git worktree add` does not.
GIT_READONLY = frozenset({
    "status", "log", "show", "diff", "rev-parse", "ls-files",
})
GIT_READONLY_PAIRS = frozenset({("worktree", "list")})

# Only execute and repro may run anything (catalogue: both carry `shell`).
COMMAND_SEATS = frozenset({"execute", "repro"})

STREAMS = ("stdout", "stderr", "combined")

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text):
    return _ANSI.sub("", text or "")


def command_permitted(argv, allowlist):
    """Return None if argv may run, else the malformed reason.

    Reason strings are returned rather than raised so the caller can put them
    straight in a verdict: a refused command is a ledger row, not an incident.
    """
    if not isinstance(argv, list) or not argv:
        return "malformed:missing_field_for_type"
    if not all(isinstance(part, str) for part in argv):
        return "malformed:missing_field_for_type"
    program = os.path.basename(argv[0])
    if program != argv[0] or program not in allowlist:
        return "malformed:command_not_allowed"
    if program != "git":
        return None
    if len(argv) < 2:
        return "malformed:command_not_allowed"
    if argv[1] in GIT_READONLY:
        return None
    if len(argv) >= 3 and (argv[1], argv[2]) in GIT_READONLY_PAIRS:
        return None
    return "malformed:command_not_allowed"


def _verify_command_result(assertion, root, allowlist=None, seat_id=None,
                           sandboxed=True):
    if seat_id not in COMMAND_SEATS:
        return "malformed:command_not_permitted_for_seat", {"seat": seat_id}
    allowlist = allowlist or DEFAULT_ALLOWLIST
    argv = assertion.get("argv")
    refusal = command_permitted(argv, allowlist)
    if refusal is not None:
        return refusal, {"argv": argv if isinstance(argv, list) else None}
    if not sandboxed:
        # Refusing to run is the honest answer. Running anyway and calling it
        # verified is the failure this branch exists to prevent.
        return "unverifiable:no_sandbox", {"argv": argv}

    expect_exit = assertion.get("expect_exit")
    contains = assertion.get("expect_contains")
    stream = assertion.get("expect_stream") or "combined"
    if expect_exit is None and contains is None:
        return "malformed:no_expectation", {}
    if stream not in STREAMS:
        return "malformed:bad_stream", {"stream": stream}

    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, timeout=PER_COMMAND_S,
            cwd=root, env=FIXED_ENV,
        )
    except subprocess.TimeoutExpired:
        return "unverifiable:command_timeout", {"argv": argv}
    except OSError as exc:
        return "unverifiable:command_error", {"error": str(exc)}

    if stream == "stdout":
        text = proc.stdout
    elif stream == "stderr":
        text = proc.stderr
    else:
        text = (proc.stdout or "") + (proc.stderr or "")
    text = strip_ansi(text).replace("\r\n", "\n")

    detail = {"exit": proc.returncode, "stream": stream,
              "bytes": len(text)}
    if expect_exit is not None and proc.returncode != expect_exit:
        return "refuted", detail
    if contains is not None and contains not in text:
        detail["reason"] = "expected text not in stream"
        return "refuted", detail
    return "held", detail
```

Register it and widen `verify_one`:

```python
_HANDLERS["command_result"] = _verify_command_result
```

Then replace `verify_one`'s signature and dispatch tail:

```python
def verify_one(assertion, root, allowlist=None, seat_id=None, sandboxed=True):
    """Return the Verdict for one assertion against root.

    seat_id is the catalogue id of the seat that produced the assertion, and
    only command_result reads it. Passing it here rather than checking in the
    caller is deliberate: a permission check the caller owns is a check the
    next caller forgets, and the next caller is the ledger.
    """
```

and in the body:

```python
    if handler is _verify_command_result:
        name, detail = handler(assertion, root, allowlist=allowlist,
                               seat_id=seat_id, sandboxed=sandboxed)
    else:
        name, detail = handler(assertion, root)
    return done(name, detail)
```

- [ ] **Step 4: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_verify.py -q`
Expected: PASS, 47 passed.

- [ ] **Step 5: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/verify.py skills/seats/scripts/tests/test_verify.py
git commit -m "seats: command_result behind an allow-list, a fixed env and no shell"
```

---

## Task 8: verify.py — budgets, the tree-moved guard, and the run driver

**Files:**
- Modify: `skills/seats/scripts/verify.py`
- Test: `skills/seats/scripts/tests/test_verify.py`

**Interfaces:**
- Consumes: everything from Tasks 5–7.
- Produces: `verify.run_verification(seat_rows, root_for, dispatch_rev, allowlist=None, sandboxed=True) -> dict` mapping `(seat_id, finding_index) -> Verdict`. Task 9's ledger consumes exactly this mapping. `root_for` is a callable `seat_id -> root` so a writing seat is verified in its own worktree (spec §2.4).

**The guard that protects the only kill:** if the tree moved between dispatch and verification, a `refuted` may be an environment fault wearing the seat's name. So every `refuted` becomes `unverifiable:tree_moved` in that case. One-sided on purpose — missing a kill is cheaper than killing an innocent seat.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_verify.py`:

```python
def _row(seat, assertions, permission="read"):
    return {"seat": seat, "permission": permission, "ok": True,
            "payload": {"findings": [
                {"assertion": x, "significance": "s", "confidence": 3,
                 "kind": "k"} for x in assertions]}}


def test_run_verification_returns_one_verdict_per_finding(tmp_path):
    write(tmp_path, "f.py", "the needle line\n")
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line"),
        None,
    ])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), "abc123")
    assert out[("refuter", 0)].verdict == "held"
    assert out[("refuter", 1)].verdict == "interpretive"


def test_run_verification_skips_holes(tmp_path):
    rows = [{"seat": "dead", "permission": "read", "ok": False,
             "payload": None}]
    assert verify.run_verification(rows, lambda _s: str(tmp_path), "abc") == {}


def test_refuted_becomes_tree_moved_when_the_rev_changed(tmp_path):
    write(tmp_path, "f.py", "some other content\n")
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    same = verify.run_verification(rows, lambda _s: str(tmp_path), "unknown")
    assert same[("refuter", 0)].verdict == "refuted"
    moved = verify.run_verification(rows, lambda _s: str(tmp_path), "deadbee")
    assert moved[("refuter", 0)].verdict == "unverifiable:tree_moved"


def test_held_survives_a_moved_tree(tmp_path):
    write(tmp_path, "f.py", "the needle line\n")
    rows = [_row("refuter", [
        a(type="text_at", path="f.py", line=1, text="the needle line")])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), "deadbee")
    assert out[("refuter", 0)].verdict == "held"


def test_command_budget_is_per_run_and_the_overflow_is_named(tmp_path):
    write(tmp_path, "hello.txt", "the expected content\n")
    one = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    rows = [_row("execute", [dict(one) for _ in
                             range(verify.MAX_COMMANDS_PER_RUN + 3)])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), "unknown")
    verdicts = [out[("execute", i)].verdict for i in range(len(out))]
    assert verdicts.count("held") == verify.MAX_COMMANDS_PER_RUN
    assert verdicts.count("unverifiable:budget_exceeded") == 3


def test_budget_overflow_follows_findings_order_not_arrival(tmp_path):
    write(tmp_path, "hello.txt", "the expected content\n")
    one = a(type="command_result", argv=["cat", "hello.txt"], expect_exit=0)
    rows = [_row("execute", [dict(one) for _ in
                             range(verify.MAX_COMMANDS_PER_RUN + 2)])]
    out = verify.run_verification(rows, lambda _s: str(tmp_path), "unknown")
    # The LAST two, deterministically -- never a random two.
    n = verify.MAX_COMMANDS_PER_RUN
    assert out[("execute", n)].verdict == "unverifiable:budget_exceeded"
    assert out[("execute", n + 1)].verdict == "unverifiable:budget_exceeded"
    assert out[("execute", n - 1)].verdict == "held"


def test_writing_seats_are_verified_in_their_own_root(tmp_path):
    main = tmp_path / "main"
    tree = tmp_path / "wt"
    write(main, "f.py", "main tree content\n")
    write(tree, "f.py", "worktree content ok\n")
    rows = [_row("implement",
                 [a(type="text_at", path="f.py", line=1,
                    text="worktree content ok")],
                 permission="write")]
    roots = {"implement": str(tree)}
    out = verify.run_verification(rows, lambda s: roots[s], "unknown")
    assert out[("implement", 0)].verdict == "held"
    assert out[("implement", 0)].root == str(tree)
```

Note the helper `write` used with a directory prefix — update it to accept a `Path` root:

```python
def write(root, name, text):
    path = os.path.join(str(root), name)
    os.makedirs(os.path.dirname(path) or str(root), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path
```

Replace the original `write` helper from Task 5 with this one; every earlier call site already passes `tmp_path` first, so no other test changes.

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_verify.py -q -k "run_verification or tree_moved or budget or own_root"`
Expected: FAIL — `AttributeError: module 'verify' has no attribute 'run_verification'`

- [ ] **Step 3: Write the driver**

Append to `skills/seats/scripts/verify.py`:

```python
def _downgrade_for_moved_tree(verdict):
    """refuted -> unverifiable:tree_moved. Everything else is untouched.

    One-sided on purpose. refuted is the only kill, and a file that moved
    between the seat's read and this pass makes text_at's file-not-found and
    line-past-end branches fire for something the seat did not do. Section 2.5
    exists to keep the seat's fault and the environment's fault in different
    buckets, and this path is where they would mix. Losing a real kill is the
    cheaper error.
    """
    if verdict.verdict != "refuted":
        return verdict
    detail = dict(verdict.detail)
    detail["would_have_been"] = "refuted"
    return Verdict(verdict="unverifiable:tree_moved", root=verdict.root,
                   checked_at_rev=verdict.checked_at_rev, detail=detail,
                   ms=verdict.ms)


def run_verification(seat_rows, root_for, dispatch_rev, allowlist=None,
                     sandboxed=True):
    """Verify every finding of every landed seat. Returns {(seat, i): Verdict}.

    root_for maps a seat id to the tree its assertions are about. Inspection
    seats get the run root; a writing seat gets its own worktree, because
    plan.py already required one and verifying its claims against the main
    tree would check the wrong tree entirely.

    A hole contributes nothing: it has no payload, and inventing empty
    verdicts for it would make a seat that never ran look like a seat that
    asserted nothing.

    Budgets are charged in findings order so the set that gets dropped is a
    function of the run, not of which thread finished first. What was dropped
    is never silent -- every dropped assertion gets its own
    unverifiable:budget_exceeded row.
    """
    out = {}
    commands_used = 0
    run_started = time.monotonic()

    for row in seat_rows:
        if not row.get("ok"):
            continue
        payload = row.get("payload") or {}
        findings = payload.get("findings")
        if not isinstance(findings, list):
            continue
        seat_id = row.get("seat")
        root = root_for(seat_id)
        moved = dispatch_rev != git_rev(root)
        seat_started = time.monotonic()

        for index, finding in enumerate(findings):
            key = (seat_id, index)
            assertion = (finding or {}).get("assertion")
            is_command = (isinstance(assertion, dict)
                          and assertion.get("type") == "command_result")

            over_run = time.monotonic() - run_started > PER_RUN_S
            over_seat = time.monotonic() - seat_started > PER_SEAT_S
            over_commands = is_command and commands_used >= MAX_COMMANDS_PER_RUN
            if over_run or over_seat or over_commands:
                out[key] = Verdict(
                    verdict="unverifiable:budget_exceeded", root=root,
                    checked_at_rev=git_rev(root),
                    detail={"commands_used": commands_used,
                            "over": ("run" if over_run else
                                     "seat" if over_seat else "commands")},
                )
                continue

            verdict = verify_one(assertion, root, allowlist=allowlist,
                                 seat_id=seat_id, sandboxed=sandboxed)
            if is_command and verdict.verdict not in (
                    "malformed:command_not_allowed",
                    "malformed:command_not_permitted_for_seat",
                    "unverifiable:no_sandbox"):
                commands_used += 1
            out[key] = _downgrade_for_moved_tree(verdict) if moved else verdict
    return out
```

- [ ] **Step 4: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_verify.py -q`
Expected: PASS, 54 passed.

- [ ] **Step 5: Run the whole suite**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/verify.py skills/seats/scripts/tests/test_verify.py
git commit -m "seats: verifier run driver, per-run budgets, and the tree-moved guard"
```

---

## Task 9: ledger.py — subject keys and per-seat rates

**Files:**
- Create: `skills/seats/scripts/ledger.py`
- Test: `skills/seats/scripts/tests/test_ledger.py`

**Interfaces:**
- Consumes: `verify.Verdict` and the `{(seat, i): Verdict}` mapping (Task 8); `catalog.Seat` for the tools check.
- Produces:
  - `ledger.subject_of(assertion) -> str | None`
  - `ledger.assertion_capable(seat) -> bool`
  - `ledger.seat_metrics(seat_rows, verdicts, seats) -> {seat_id: dict}` with keys `findings`, `held`, `refuted`, `interpretive`, `malformed`, `unverifiable`, `refuted_rate`, `decidable_rate`, `malformed_rate`, `unique_subject_rate`, `subjects`, `types`, `assertion_capable`
  Tasks 10–12 consume `seat_metrics`' `subjects` sets. Task 13 renders the dict.

**Depends on:** pre-check C (Task 3) returning exactly `['external']`.

**The rate that must be `n/a` and not `0`:** a seat whose catalogue `tools` reach no part of the tree cannot emit any of the five types. `external` carries `tools: web` only. Scoring it `decidable_rate: 0` would print "this seat is writing commentary instead of findings" about a seat doing exactly the job the catalogue assigned it — the metric punishing the catalogue.

- [ ] **Step 1: Write the failing tests**

Create `skills/seats/scripts/tests/test_ledger.py`:

```python
import catalog
import ledger
import verify


def V(name, root="/r"):
    return verify.Verdict(verdict=name, root=root, checked_at_rev="abc",
                          detail={}, ms=1)


def A(**fields):
    return dict(fields)


def row(seat, assertions, ok=True):
    return {"seat": seat, "ok": ok, "permission": "read",
            "payload": {"findings": [
                {"assertion": x, "significance": "s", "confidence": 3,
                 "kind": "k"} for x in assertions]} if ok else None}


def test_subject_of_text_at_is_the_path_only():
    assert ledger.subject_of(
        A(type="text_at", path="a/b.py", line=9, text="x")) == "text_at:a/b.py"
    # Same file, different line and text -- deliberately the same subject.
    assert ledger.subject_of(A(type="text_at", path="a/b.py", line=40,
                               text="y")) == "text_at:a/b.py"


def test_subject_of_symbol_is_scope_plus_symbol():
    got = ledger.subject_of(
        A(type="symbol_present", scope="src/", symbol="compute"))
    assert got == "symbol:src/:compute"
    # present and absent about the same thing are ONE subject: they are two
    # claims about the same trial, and splitting them would let a seat share a
    # subject with nobody by choosing the mirror type.
    assert ledger.subject_of(
        A(type="symbol_absent", scope="src/", symbol="compute")) == got


def test_subject_of_count_relation_uses_the_pattern():
    assert ledger.subject_of(
        A(type="count_relation", scope="r/", pattern="group: x", relation="==",
          value=1)) == "symbol:r/:group: x"


def test_subject_of_command_result_is_the_first_two_argv_words():
    assert ledger.subject_of(
        A(type="command_result", argv=["git", "status", "--short"])
    ) == "command:git status"
    assert ledger.subject_of(
        A(type="command_result", argv=["ls"])) == "command:ls"


def test_subject_of_null_is_none():
    assert ledger.subject_of(None) is None


def test_assertion_capable_is_false_only_for_a_web_only_seat():
    web_only = catalog.Seat(id="external", group="corroboration",
                            runtime="grok", permission="read",
                            tools=("web",), withhold=("x",))
    reader = catalog.Seat(id="refuter", group="independence", runtime="opus",
                          permission="read", tools=("read", "grep", "list"),
                          withhold=("x",))
    assert ledger.assertion_capable(web_only) is False
    assert ledger.assertion_capable(reader) is True


def test_assertion_capable_over_the_real_catalogue_excludes_only_external():
    seats = catalog.load()
    incapable = sorted(s.id for s in seats if not ledger.assertion_capable(s))
    assert incapable == ["external"]


def test_seat_metrics_counts_every_verdict_class():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="y"),
        None,
        A(type="text_at", path="c.py", line=1, text="z"),
    ])]
    verdicts = {
        ("refuter", 0): V("held"),
        ("refuter", 1): V("refuted"),
        ("refuter", 2): V("interpretive"),
        ("refuter", 3): V("malformed:text_too_short"),
    }
    m = ledger.seat_metrics(rows, verdicts, seats)["refuter"]
    assert m["findings"] == 4
    assert (m["held"], m["refuted"], m["interpretive"], m["malformed"]) == (
        1, 1, 1, 1)
    assert m["refuted_rate"] == 0.5           # 1 / (1 held + 1 refuted)
    assert m["decidable_rate"] == 0.5         # 2 / 4
    assert m["malformed_rate"] == 0.25


def test_seat_metrics_rates_are_none_when_the_denominator_is_zero():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [None, None])]
    verdicts = {("refuter", 0): V("interpretive"),
                ("refuter", 1): V("interpretive")}
    m = ledger.seat_metrics(rows, verdicts, seats)["refuter"]
    assert m["refuted_rate"] is None          # not 0.0: nothing was decidable
    assert m["decidable_rate"] == 0.0         # 0 of 2 findings, a real answer


def test_seat_metrics_marks_an_incapable_seat_na_across_the_board():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("external", [None, None])]
    verdicts = {("external", 0): V("interpretive"),
                ("external", 1): V("interpretive")}
    m = ledger.seat_metrics(rows, verdicts, seats)["external"]
    assert m["assertion_capable"] is False
    for key in ("refuted_rate", "decidable_rate", "unique_subject_rate"):
        assert m[key] is None, key
    assert m["findings"] == 2                 # the count is still real


def test_unique_subject_rate_counts_subjects_no_other_seat_touched():
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter", [A(type="text_at", path="a.py", line=1, text="x"),
                        A(type="text_at", path="only.py", line=1, text="x")]),
        row("primary", [A(type="text_at", path="a.py", line=9, text="y")]),
    ]
    verdicts = {("refuter", 0): V("held"), ("refuter", 1): V("held"),
                ("primary", 0): V("held")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    assert m["refuter"]["subjects"] == {"text_at:a.py", "text_at:only.py"}
    assert m["refuter"]["unique_subject_rate"] == 0.5
    assert m["primary"]["unique_subject_rate"] == 0.0


def test_seat_metrics_reports_the_type_mix():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [
        A(type="text_at", path="a.py", line=1, text="x"),
        A(type="text_at", path="b.py", line=1, text="x"),
        A(type="symbol_present", scope=".", symbol="abc"),
    ])]
    verdicts = {("refuter", i): V("held") for i in range(3)}
    m = ledger.seat_metrics(rows, verdicts, seats)["refuter"]
    assert m["types"] == {"text_at": 2, "symbol": 1, "count_relation": 0,
                          "command_result": 0}


def test_seat_metrics_ignores_holes_entirely():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [], ok=False)]
    assert ledger.seat_metrics(rows, {}, seats) == {}
```

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_ledger.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'ledger'`

- [ ] **Step 3: Write ledger.py**

Create `skills/seats/scripts/ledger.py`:

```python
#!/usr/bin/env python3
"""Turn verdicts into the numbers that answer whether splitting into seats pays.

Nothing here calls an LLM and nothing here reads the tree. Every value is
arithmetic over the verdicts verify.py already produced, which is the point:
the screen this module renders is a template filled from records, so nobody has
to trust a summariser's reading of its own panel.

The measurement that is easy to fake and therefore stated plainly: subject
granularity varies by assertion type. text_at collapses to a path, so two
seats reading one large file for entirely different reasons always share a
subject; symbol keys on scope plus symbol, so near-identical seats rarely do.
unique_subject_rate therefore moves with a seat's TYPE MIX as well as its
coverage, and that is why `types` sits in the same row. One number read alone
is a number read wrong.
"""

from statistics import NormalDist

# A seat can only assert about the tree if its catalogue tools reach the tree.
# external carries `tools: web` and nothing else, so it can produce none of
# the five types -- by design, doing exactly the job its entry describes.
# Scoring it decidable_rate 0 would print "this seat is writing commentary"
# about correct work, which is the metric punishing the catalogue.
TREE_REACHING_TOOLS = frozenset({"read", "grep", "shell"})

TYPE_BUCKETS = ("text_at", "symbol", "count_relation", "command_result")


def assertion_capable(seat):
    """True if the seat's catalogue tools can reach the verification root."""
    return bool(set(seat.tools) & TREE_REACHING_TOOLS)


def subject_of(assertion):
    """Return the subject key for an assertion, or None.

    The subject is what two seats can be said to have looked at the same
    thing about. symbol_present and symbol_absent share one key on purpose:
    they are opposite claims about the same trial, and giving them separate
    keys would let a seat avoid ever sharing a subject by picking the mirror.
    """
    if not isinstance(assertion, dict):
        return None
    kind = assertion.get("type")
    if kind == "text_at":
        path = assertion.get("path")
        return f"text_at:{path}" if path else None
    if kind in ("symbol_present", "symbol_absent", "count_relation"):
        scope = assertion.get("scope")
        token = assertion.get("symbol") or assertion.get("pattern")
        if not scope or not token:
            return None
        return f"symbol:{scope}:{token}"
    if kind == "command_result":
        argv = assertion.get("argv")
        if not isinstance(argv, list) or not argv:
            return None
        return "command:" + " ".join(str(part) for part in argv[:2])
    return None


def _bucket(assertion):
    kind = (assertion or {}).get("type")
    if kind in ("symbol_present", "symbol_absent"):
        return "symbol"
    return kind if kind in TYPE_BUCKETS else None


def _rate(numerator, denominator):
    """None when the denominator is zero: no data is not a score of zero."""
    if denominator == 0:
        return None
    return numerator / denominator


def _findings_of(row):
    payload = row.get("payload") or {}
    findings = payload.get("findings")
    return findings if isinstance(findings, list) else []


def seat_metrics(seat_rows, verdicts, seats):
    """Return {seat_id: metrics} for every seat that landed.

    seats maps a seat id to its catalogue entry. A hole contributes no row at
    all: a seat that never ran is not a seat that asserted nothing, and the
    whole skill exists to keep those two apart.
    """
    subjects_by_seat = {}
    raw = {}

    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        counts = {"held": 0, "refuted": 0, "interpretive": 0, "malformed": 0,
                  "unverifiable": 0}
        types = {name: 0 for name in TYPE_BUCKETS}
        subjects = set()
        findings = _findings_of(row)

        for index, finding in enumerate(findings):
            assertion = (finding or {}).get("assertion")
            bucket = _bucket(assertion)
            if bucket:
                types[bucket] += 1
            subject = subject_of(assertion)
            if subject:
                subjects.add(subject)
            verdict = verdicts.get((seat_id, index))
            if verdict is None:
                continue
            name = verdict.verdict.split(":", 1)[0]
            if name in counts:
                counts[name] += 1

        subjects_by_seat[seat_id] = subjects
        raw[seat_id] = {"counts": counts, "types": types,
                        "subjects": subjects, "findings": len(findings)}

    out = {}
    for seat_id, data in raw.items():
        counts = data["counts"]
        total = data["findings"]
        decidable = counts["held"] + counts["refuted"]
        others = set()
        for other_id, other in subjects_by_seat.items():
            if other_id != seat_id:
                others |= other
        unique = data["subjects"] - others

        seat = seats.get(seat_id)
        capable = assertion_capable(seat) if seat is not None else True

        metrics = {
            "findings": total,
            "held": counts["held"],
            "refuted": counts["refuted"],
            "interpretive": counts["interpretive"],
            "malformed": counts["malformed"],
            "unverifiable": counts["unverifiable"],
            "subjects": data["subjects"],
            "types": data["types"],
            "assertion_capable": capable,
            "refuted_rate": _rate(counts["refuted"], decidable),
            "decidable_rate": _rate(decidable, total),
            "malformed_rate": _rate(counts["malformed"], total),
            "unique_subject_rate": _rate(len(unique), len(data["subjects"])),
        }
        if not capable:
            for key in ("refuted_rate", "decidable_rate", "malformed_rate",
                        "unique_subject_rate"):
                metrics[key] = None
        out[seat_id] = metrics
    return out
```

`NormalDist` is imported now and used in Task 11; leave the import in place rather than adding and removing it.

- [ ] **Step 4: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_ledger.py -q`
Expected: PASS, 13 passed.

- [ ] **Step 5: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/ledger.py skills/seats/scripts/tests/test_ledger.py
git commit -m "seats: subject keys and per-seat rates, with external exempted"
```

---

## Task 10: ledger.py — Jaccard and co-failure

**Files:**
- Modify: `skills/seats/scripts/ledger.py`
- Test: `skills/seats/scripts/tests/test_ledger.py`

**Interfaces:**
- Consumes: `ledger.seat_metrics` output (Task 9), the verdict mapping (Task 8).
- Produces: `ledger.jaccard(a, b) -> float | None` and `ledger.pair_metrics(seat_rows, verdicts, metrics) -> {(seat_a, seat_b): {"jaccard": ..., "co_failure": ..., "shared": int}}`. Task 13 prints the `n/a` pair count.

**The two rules that carry the section:**
1. The co-failure denominator is the **shared** subject set, never all subjects. With all subjects as the denominator, two seats that never overlapped score 0 and read as independent — the exact opposite of what happened.
2. A `(seat, subject)` pair counts as refuted if **at least one** of that seat's findings on that subject was refuted. `held` does not rescue it: rescuing would let a seat lower its own co-failure by adding one true claim about the same subject.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_ledger.py`:

```python
def test_jaccard_of_identical_sets_is_one():
    assert ledger.jaccard({"a", "b"}, {"a", "b"}) == 1.0


def test_jaccard_of_disjoint_sets_is_zero():
    assert ledger.jaccard({"a"}, {"b"}) == 0.0


def test_jaccard_of_two_empty_sets_is_none_not_one():
    # Two seats that asserted nothing are not maximally similar; there is no
    # evidence either way, and 1.0 would read as "these seats are the same".
    assert ledger.jaccard(set(), set()) is None


def test_jaccard_is_symmetric_and_partial():
    assert ledger.jaccard({"a", "b"}, {"b", "c"}) == 1 / 3
    assert ledger.jaccard({"b", "c"}, {"a", "b"}) == 1 / 3


def test_co_failure_uses_the_shared_subject_denominator():
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter", [A(type="text_at", path="a.py", line=1, text="x"),
                        A(type="text_at", path="b.py", line=1, text="x")]),
        row("primary", [A(type="text_at", path="a.py", line=1, text="y"),
                        A(type="text_at", path="b.py", line=1, text="y")]),
    ]
    verdicts = {("refuter", 0): V("refuted"), ("refuter", 1): V("held"),
                ("primary", 0): V("refuted"), ("primary", 1): V("held")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    pairs = ledger.pair_metrics(rows, verdicts, m)
    p = pairs[("primary", "refuter")]
    assert p["shared"] == 2
    assert p["co_failure"] == 0.5      # a.py failed for both, b.py for neither


def test_co_failure_is_na_when_nothing_is_shared():
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter", [A(type="text_at", path="only-a.py", line=1, text="x")]),
        row("primary", [A(type="text_at", path="only-b.py", line=1, text="y")]),
    ]
    verdicts = {("refuter", 0): V("refuted"), ("primary", 0): V("refuted")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    p = ledger.pair_metrics(rows, verdicts, m)[("primary", "refuter")]
    assert p["shared"] == 0
    # 0.0 here would say "these two never fail together", which is exactly the
    # reading a non-overlapping pair must not get.
    assert p["co_failure"] is None


def test_one_refuted_finding_makes_the_subject_refuted_for_that_seat():
    seats = {s.id: s for s in catalog.load()}
    rows = [
        row("refuter", [A(type="text_at", path="a.py", line=1, text="x"),
                        A(type="text_at", path="a.py", line=9, text="x2")]),
        row("primary", [A(type="text_at", path="a.py", line=3, text="y")]),
    ]
    # refuter says two things about a.py: one false, one true. held must not
    # rescue -- otherwise a seat lowers its own co-failure by adding a truth.
    verdicts = {("refuter", 0): V("refuted"), ("refuter", 1): V("held"),
                ("primary", 0): V("refuted")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    p = ledger.pair_metrics(rows, verdicts, m)[("primary", "refuter")]
    assert p["shared"] == 1
    assert p["co_failure"] == 1.0


def test_pair_keys_are_sorted_so_each_pair_appears_once():
    seats = {s.id: s for s in catalog.load()}
    rows = [row("refuter", [A(type="text_at", path="a.py", line=1, text="x")]),
            row("primary", [A(type="text_at", path="a.py", line=1, text="y")])]
    verdicts = {("refuter", 0): V("held"), ("primary", 0): V("held")}
    m = ledger.seat_metrics(rows, verdicts, seats)
    pairs = ledger.pair_metrics(rows, verdicts, m)
    assert list(pairs) == [("primary", "refuter")]
```

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_ledger.py -q -k "jaccard or co_failure or pair or subject_refuted"`
Expected: FAIL — `AttributeError: module 'ledger' has no attribute 'jaccard'`

- [ ] **Step 3: Add both**

Append to `skills/seats/scripts/ledger.py`:

```python
import itertools


def jaccard(left, right):
    """Overlap of two subject sets, or None when both are empty.

    None rather than 1.0 for two empty sets: two seats that asserted nothing
    are not identical, they are unmeasured, and 1.0 would go in the ledger as
    a finding about the panel.

    Stated limit, which belongs beside the number: this is agreement about
    WHERE the seats looked, not about WHAT they concluded. A high Jaccard with
    opposite verdicts is a panel working exactly as intended.
    """
    if not left and not right:
        return None
    union = left | right
    if not union:
        return None
    return len(left & right) / len(union)


def _refuted_subjects(seat_rows, verdicts):
    """{seat_id: {subject}} where at least one finding on it was refuted.

    "At least one" and not "all": held does not rescue. A seat that says one
    false and one true thing about the same file did say the false thing, and
    a rule that cancelled it would let any seat lower its own co-failure by
    adding a safe claim about the same subject.
    """
    out = {}
    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        failed = set()
        for index, finding in enumerate(_findings_of(row)):
            verdict = verdicts.get((seat_id, index))
            if verdict is None or verdict.verdict != "refuted":
                continue
            subject = subject_of((finding or {}).get("assertion"))
            if subject:
                failed.add(subject)
        out[seat_id] = failed
    return out


def pair_metrics(seat_rows, verdicts, metrics):
    """Return {(a, b): {jaccard, co_failure, shared}} with a < b.

    co_failure's denominator is the SHARED subject set, not every subject.
    With every subject as the denominator, two seats that never once looked at
    the same thing divide by a large number, score near zero, and read as
    beautifully independent -- which inverts the finding. An empty shared set
    is reported as None, and the count of None pairs goes on the screen so an
    unmeasurable panel cannot pass as a measured one.
    """
    failed = _refuted_subjects(seat_rows, verdicts)
    out = {}
    for left, right in itertools.combinations(sorted(metrics), 2):
        subjects_l = metrics[left]["subjects"]
        subjects_r = metrics[right]["subjects"]
        shared = subjects_l & subjects_r
        both_failed = failed.get(left, set()) & failed.get(right, set())
        out[(left, right)] = {
            "jaccard": jaccard(subjects_l, subjects_r),
            "shared": len(shared),
            "co_failure": (len(both_failed & shared) / len(shared)
                           if shared else None),
        }
    return out
```

Move the `import itertools` to the top of the file beside `from statistics import NormalDist`.

- [ ] **Step 4: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_ledger.py -q`
Expected: PASS, 21 passed.

- [ ] **Step 5: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/ledger.py skills/seats/scripts/tests/test_ledger.py
git commit -m "seats: Jaccard and co-failure on a shared-subject denominator"
```

---

## Task 11: ledger.py — Wilson intervals and verifiable mode

**Files:**
- Modify: `skills/seats/scripts/ledger.py`
- Test: `skills/seats/scripts/tests/test_ledger.py`

**Interfaces:**
- Consumes: `ledger.subject_of` (Task 9), the verdict mapping (Task 8).
- Produces:
  - `ledger.wilson_interval(correct, total, alpha=0.05) -> (float, float)`
  - `ledger.wilson_verdict(a, b, alpha=0.05) -> "passed" | "failed" | "pending"`
  - `ledger.load_answer_key(path) -> (subjects: set, sha256: str)`
  - `ledger.accuracy(seat_rows, verdicts, key_subjects) -> {"recall": ..., "precision": ..., "carried": int, "key_total": int}`
  Task 13 prints these only in verifiable mode.

**Ported from** `gossipcat`'s `packages/orchestrator/src/wilson-score.ts` — the two edges named in spec §8 are what the tests pin. Φ⁻¹ is **not** ported: `statistics.NormalDist().inv_cdf` is stdlib on Python 3.14.6 and beats copying a rational approximation.

**The matching relation** (spec §3.4), which nothing else in the codebase defines: a key item is carried iff some seat produced an assertion with the **same subject** that verified `held`. Subject equality only — not text equality, or recall would be measuring spelling.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_ledger.py`:

```python
import hashlib
import json


def test_wilson_interval_of_zero_trials_is_the_whole_range():
    assert ledger.wilson_interval(0, 0) == (0.0, 1.0)


def test_wilson_interval_does_not_collapse_at_the_extremes():
    low, high = ledger.wilson_interval(0, 10)
    assert low == 0.0 and 0.0 < high < 1.0
    low, high = ledger.wilson_interval(10, 10)
    assert 0.0 < low < 1.0 and high == 1.0


def test_wilson_interval_brackets_the_point_estimate():
    low, high = ledger.wilson_interval(7, 10)
    assert low < 0.7 < high


def test_wilson_interval_narrows_as_n_grows():
    small = ledger.wilson_interval(70, 100)
    large = ledger.wilson_interval(700, 1000)
    assert (large[1] - large[0]) < (small[1] - small[0])


def test_wilson_verdict_pending_when_the_intervals_overlap():
    assert ledger.wilson_verdict((0.4, 0.8), (0.5, 0.9)) == "pending"
    # Touching at a point is still overlap: the conservative side is honest.
    assert ledger.wilson_verdict((0.4, 0.6), (0.6, 0.9)) == "pending"


def test_wilson_verdict_passed_only_when_a_is_strictly_above_b():
    assert ledger.wilson_verdict((0.7, 0.9), (0.1, 0.5)) == "passed"


def test_wilson_verdict_failed_when_a_is_strictly_below_b():
    assert ledger.wilson_verdict((0.1, 0.5), (0.7, 0.9)) == "failed"


def test_load_answer_key_returns_subjects_and_a_hash(tmp_path):
    key = [A(type="text_at", path="a.py", line=1, text="the target line"),
           A(type="symbol_present", scope="src/", symbol="compute")]
    path = tmp_path / "key.json"
    raw = json.dumps(key)
    path.write_text(raw, encoding="utf-8")
    subjects, digest = ledger.load_answer_key(str(path))
    assert subjects == {"text_at:a.py", "symbol:src/:compute"}
    assert digest == hashlib.sha256(raw.encode("utf-8")).hexdigest()


def test_accuracy_carries_a_key_item_only_on_a_held_assertion():
    rows = [row("refuter", [A(type="text_at", path="a.py", line=1, text="x"),
                            A(type="text_at", path="b.py", line=1, text="y")])]
    verdicts = {("refuter", 0): V("held"), ("refuter", 1): V("refuted")}
    key = {"text_at:a.py", "text_at:b.py", "text_at:c.py"}
    acc = ledger.accuracy(rows, verdicts, key)
    # b.py was asserted but refuted -- asserting is not carrying.
    assert acc["carried"] == 1
    assert acc["key_total"] == 3
    assert acc["recall"] == 1 / 3


def test_accuracy_precision_excludes_interpretive_and_unverifiable():
    rows = [row("refuter", [A(type="text_at", path="a.py", line=1, text="x"),
                            A(type="text_at", path="z.py", line=1, text="y"),
                            None])]
    verdicts = {("refuter", 0): V("held"), ("refuter", 1): V("held"),
                ("refuter", 2): V("interpretive")}
    acc = ledger.accuracy(rows, verdicts, {"text_at:a.py"})
    # 2 held; one is on the key. interpretive is not in the denominator.
    assert acc["precision"] == 0.5


def test_accuracy_of_an_empty_key_is_none_not_zero():
    rows = [row("refuter", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter", 0): V("held")}
    acc = ledger.accuracy(rows, verdicts, set())
    assert acc["recall"] is None
```

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_ledger.py -q -k "wilson or answer_key or accuracy"`
Expected: FAIL — `AttributeError: module 'ledger' has no attribute 'wilson_interval'`

- [ ] **Step 3: Write them**

Append to `skills/seats/scripts/ledger.py`:

```python
def wilson_interval(correct, total, alpha=0.05):
    """Wilson score interval for a binomial proportion.

    Ported from gossipcat packages/orchestrator/src/wilson-score.ts. Wilson
    rather than the normal-approximation z interval because a panel's n is
    tens and p is routinely 0 or 1, where the z interval collapses to a point
    and reports certainty it does not have.

    Two edges the source gets right and a rewrite drops:
      total == 0     -> (0.0, 1.0). No trials is no information, not p = 0.
      correct in {0, total} -> the interval still has width.

    The source ports Acklam's rational Phi-inverse. This does not: Python's
    statistics.NormalDist().inv_cdf is stdlib and exact to the last place, so
    copying an approximation would be strictly worse.
    """
    if total <= 0:
        return (0.0, 1.0)
    z = NormalDist().inv_cdf(1 - alpha / 2)
    n = float(total)
    phat = correct / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    margin = (z / denom) * ((phat * (1 - phat) / n
                             + z * z / (4 * n * n)) ** 0.5)
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def wilson_verdict(left, right, alpha=0.05):
    """'passed' if left is strictly above right, 'failed' if below, else pending.

    Overlap -- including touching at a single point -- is 'pending', which
    means "no advantage was shown", not "they are equal". The conservative
    default is the honest one: this number decides whether a panel beat a
    single seat, and a coin flip dressed as a win is the error that matters.
    """
    if left[0] > right[1]:
        return "passed"
    if left[1] < right[0]:
        return "failed"
    return "pending"


def load_answer_key(path):
    """Return (subject set, sha256 of the file's bytes).

    The digest goes in the ledger at dispatch time so the key cannot be edited
    after the results are read. A key that can change after the fact is not a
    key, it is a story.
    """
    with open(path, "rb") as handle:
        raw = handle.read()
    digest = hashlib.sha256(raw).hexdigest()
    items = json.loads(raw.decode("utf-8"))
    if not isinstance(items, list):
        raise ValueError(
            f"answer key must be a JSON list of assertions, "
            f"got {type(items).__name__}"
        )
    subjects = set()
    for index, item in enumerate(items):
        subject = subject_of(item)
        if subject is None:
            raise ValueError(
                f"answer key item {index} has no subject; it must be a "
                f"well formed assertion of one of the five types"
            )
        subjects.add(subject)
    return subjects, digest


def accuracy(seat_rows, verdicts, key_subjects):
    """Recall and precision against the answer key, by subject equality.

    A key item is CARRIED when some seat produced an assertion with the same
    subject and it verified held. Three consequences worth stating because
    each is a choice:

      - matching is subject equality only. Two seats quoting the same line in
        different words are the same finding; requiring text equality would
        make recall a measure of spelling.
      - asserting is not carrying. A refuted assertion on a key subject is a
        seat that looked in the right place and got it wrong.
      - precision's denominator is held assertions only. interpretive and
        unverifiable are excluded, because charging the panel for what the
        environment could not decide is charging it for someone else's fault.

    Subject equality is a coarse relation and the ledger says so beside the
    number: it is "looked at the same thing", not "said the same thing". The
    person writing the key owns keeping subjects from colliding.
    """
    held_subjects = set()
    held_total = 0
    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        for index, finding in enumerate(_findings_of(row)):
            verdict = verdicts.get((seat_id, index))
            if verdict is None or verdict.verdict != "held":
                continue
            held_total += 1
            subject = subject_of((finding or {}).get("assertion"))
            if subject:
                held_subjects.add(subject)
    carried = held_subjects & key_subjects
    return {
        "carried": len(carried),
        "key_total": len(key_subjects),
        "held_total": held_total,
        "recall": _rate(len(carried), len(key_subjects)),
        "precision": _rate(len(carried), held_total),
    }
```

Add `import hashlib` and `import json` to the top of `ledger.py`.

- [ ] **Step 4: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_ledger.py -q`
Expected: PASS, 32 passed.

- [ ] **Step 5: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/ledger.py skills/seats/scripts/tests/test_ledger.py
git commit -m "seats: Wilson intervals, answer-key hashing, and the carry relation"
```

---

## Task 12: ledger.py — the one screen

**Files:**
- Modify: `skills/seats/scripts/ledger.py`
- Test: `skills/seats/scripts/tests/test_ledger.py`

**Interfaces:**
- Consumes: everything from Tasks 9–11.
- Produces: `ledger.render(run_id, mode, seat_rows, verdicts, metrics, pairs, holes, baseline=None, accuracy=None) -> str`. Task 13 prints the return value.

**The rule the previous version of this screen broke:** the header count and the refuted section must agree. Every `refuted` prints as a row; everything else is a count. That is what makes the screen a fixed size regardless of panel size, and what makes "refuted 3" checkable against the three rows below it.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_ledger.py`:

```python
def _screen(rows, verdicts, mode="judgment", holes=(), **kw):
    seats = {s.id: s for s in catalog.load()}
    m = ledger.seat_metrics(rows, verdicts, seats)
    p = ledger.pair_metrics(rows, verdicts, m)
    return ledger.render("run1", mode, rows, verdicts, m, p, holes, **kw)


def _refuted_rows(text):
    """The rows between the refuted banner and the seats banner.

    Rows are the lines indented by two spaces; the banners themselves start
    with a box-drawing dash. Splitting on a substring of the banner would
    leave the banner's own tail in the block and count it as a row.
    """
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("─ refuted"))
    end = next(i for i, ln in enumerate(lines) if ln.startswith("─ seats"))
    return [ln for ln in lines[start + 1:end] if ln.startswith("  ")]


def test_screen_header_refuted_count_equals_the_refuted_rows():
    rows = [row("refuter", [A(type="text_at", path=f"f{i}.py", line=1,
                              text="x") for i in range(4)])]
    verdicts = {("refuter", 0): V("refuted"), ("refuter", 1): V("refuted"),
                ("refuter", 2): V("held"), ("refuter", 3): V("interpretive")}
    text = _screen(rows, verdicts)
    header = [ln for ln in text.splitlines() if ln.startswith("subjects")][0]
    assert "refuted 2" in header
    assert len(_refuted_rows(text)) == 2


def test_screen_prints_none_when_nothing_was_refuted():
    rows = [row("refuter", [A(type="text_at", path="a.py", line=1, text="x")])]
    text = _screen(rows, {("refuter", 0): V("held")})
    assert _refuted_rows(text) == ["  (none)"]


def test_screen_prints_every_refuted_finding_with_its_subject():
    rows = [row("refuter", [A(type="text_at", path="a.py", line=41,
                              text="the claimed line")])]
    verdicts = {("refuter", 0): verify.Verdict(
        verdict="refuted", root="/r", checked_at_rev="abc",
        detail={"reason": "text not on line", "actual": "something else"},
        ms=3)}
    text = _screen(rows, verdicts)
    assert "refuter" in text and "a.py" in text and "something else" in text


def test_screen_does_not_grow_with_panel_size_when_nothing_is_refuted():
    def build(n):
        rows = [row(f"seat{i}", [A(type="text_at", path="a.py", line=1,
                                   text="x")]) for i in range(n)]
        verdicts = {(f"seat{i}", 0): V("held") for i in range(n)}
        seats = {f"seat{i}": catalog.Seat(
            id=f"seat{i}", group="breadth", runtime="grok", permission="read",
            tools=("read",), withhold=("x",)) for i in range(n)}
        m = ledger.seat_metrics(rows, verdicts, seats)
        p = ledger.pair_metrics(rows, verdicts, m)
        return ledger.render("run1", "judgment", rows, verdicts, m, p, ())
    # The seat table grows by one line per seat and nothing else does.
    assert (len(build(8).splitlines()) - len(build(4).splitlines())) == 4


def test_screen_names_holes_rather_than_counting_them():
    text = _screen([], {}, holes=("primary", "coldread"))
    assert "primary" in text and "coldread" in text


def test_screen_refuses_to_print_accuracy_in_judgment_mode():
    rows = [row("refuter", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter", 0): V("held")}
    text = _screen(rows, verdicts, mode="judgment",
                   accuracy={"recall": 0.9, "precision": 0.9, "carried": 9,
                             "key_total": 10, "held_total": 10})
    assert "recall" not in text.lower()


def test_screen_prints_accuracy_in_verifiable_mode():
    rows = [row("refuter", [A(type="text_at", path="a.py", line=1, text="x")])]
    verdicts = {("refuter", 0): V("held")}
    text = _screen(rows, verdicts, mode="verifiable",
                   accuracy={"recall": 0.9, "precision": 0.9, "carried": 9,
                             "key_total": 10, "held_total": 10})
    assert "recall" in text.lower()


def test_screen_marks_an_incapable_seat_na_rather_than_zero():
    rows = [row("external", [None])]
    verdicts = {("external", 0): V("interpretive")}
    line = [ln for ln in _screen(rows, verdicts).splitlines()
            if "external" in ln][0]
    assert "n/a" in line and " 0.00" not in line


def test_screen_never_prints_cliff_yes():
    rows = [row("refuter", [])]
    rows[0]["tokens"] = {"input_tokens": 900_000, "cached_input_tokens": None,
                         "output_tokens": 10}
    text = _screen(rows, {})
    assert "cliff unknown" in text
    assert "cliff yes" not in text


def test_screen_says_cliff_no_when_every_seat_is_under_the_threshold():
    rows = [row("refuter", [])]
    rows[0]["tokens"] = {"input_tokens": 1000, "cached_input_tokens": None,
                         "output_tokens": 10}
    assert "cliff no" in _screen(rows, {})


def test_screen_reports_partial_cost_without_pretending_to_a_total():
    rows = [row("refuter", []), row("primary", [])]
    rows[0]["cost_usd"] = 1.5
    rows[1]["cost_usd"] = None
    text = _screen(rows, {})
    assert "1/2 instrumented" in text and "$1.50" in text
```

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_ledger.py -q -k screen`
Expected: FAIL — `AttributeError: module 'ledger' has no attribute 'render'`

- [ ] **Step 3: Write the renderer**

Append to `skills/seats/scripts/ledger.py`:

```python
CLIFF_TOKENS = 200_000


def _fmt(value, width=5):
    """Format a rate, or n/a. None is n/a: an absent number, never 0.00."""
    if value is None:
        return "n/a".rjust(width)
    return f"{value:.2f}".rjust(width)


def _cost_line(seat_rows):
    costs = [r.get("cost_usd") for r in seat_rows]
    known = [c for c in costs if isinstance(c, (int, float))
             and not isinstance(c, bool)]
    if not known:
        return "cost: no seat was instrumented"
    return (f"cost partial: {len(known)}/{len(costs)} instrumented "
            f"${sum(known):.2f}")


def _cliff_line(seat_rows):
    """Report the one-sided token test. cliff yes is never reachable.

    The envelope's usage is summed across turns (reference/grok-json.md), and
    the grok-4.7 price cliff is per request. Cumulative under the threshold
    proves no request crossed it; cumulative over it proves nothing at all.
    Anything stronger would need the per-turn prompt sizes in the CLI's own
    log, which is out of scope here.
    """
    biggest, who = None, None
    for row in seat_rows:
        tokens = row.get("tokens") or {}
        value = tokens.get("input_tokens")
        if not isinstance(value, int) or isinstance(value, bool):
            continue
        if biggest is None or value > biggest:
            biggest, who = value, row.get("seat")
    if biggest is None:
        return "input_tokens: not instrumented"
    state = "no" if biggest < CLIFF_TOKENS else "unknown"
    return (f"input_tokens max {biggest / 1000:.0f}k ({who}) cliff {state}")


def render(run_id, mode, seat_rows, verdicts, metrics, pairs, holes,
           baseline=None, accuracy=None):
    """Return the fixed-size screen for one run.

    Fixed size means: every refuted finding prints, and everything else is a
    count. refuted is bounded (a panel producing dozens is telling you
    something you want every line of) and it is the highest-signal thing on
    the page. The header's refuted number and the number of rows below it are
    the same number by construction -- an earlier draft of this screen printed
    "refuted 3" above one row, and a summary that miscounts its own body is
    worse than no summary.

    Accuracy is printed in verifiable mode only. In judgment mode there is no
    key, so a precision figure would be a number with nothing behind it, and
    REFUSING to print it is the feature.
    """
    landed = [r for r in seat_rows if r.get("ok")]
    counts = {"held": 0, "refuted": 0, "interpretive": 0, "malformed": 0,
              "unverifiable": 0}
    for verdict in verdicts.values():
        counts[verdict.verdict.split(":", 1)[0]] += 1
    subjects = set()
    for data in metrics.values():
        subjects |= data["subjects"]

    hole_text = ", ".join(holes) if holes else "none"
    lines = [
        f"run {run_id}   mode {mode}   seats {len(landed)}/{len(seat_rows)}"
        f"   holes {hole_text}",
        f"subjects {len(subjects)} distinct | refuted {counts['refuted']}  "
        f"interpretive {counts['interpretive']}  "
        f"malformed {counts['malformed']}  "
        f"unverifiable {counts['unverifiable']}",
        f"{_cost_line(seat_rows)} | {_cliff_line(seat_rows)}",
    ]

    na_pairs = sum(1 for p in pairs.values() if p["co_failure"] is None)
    if pairs:
        lines.append(
            f"pairs {len(pairs)} | co-failure n/a on {na_pairs} "
            f"(no shared subject)")

    if mode == "verifiable" and accuracy is not None:
        lines.append(
            f"key {accuracy['key_total']} items | "
            f"recall {_fmt(accuracy['recall'])} "
            f"precision {_fmt(accuracy['precision'])} "
            f"(carried {accuracy['carried']}, subject match only)")

    lines.append("")
    lines.append("─ refuted ── 席が偽を主張した。最初にここを読む ──────────")
    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        for index, finding in enumerate(_findings_of(row)):
            verdict = verdicts.get((seat_id, index))
            if verdict is None or verdict.verdict != "refuted":
                continue
            assertion = (finding or {}).get("assertion") or {}
            subject = subject_of(assertion) or "?"
            detail = verdict.detail or {}
            actual = detail.get("actual") or detail.get("reason") or ""
            lines.append(
                f"  {seat_id:<12} {assertion.get('type', '?'):<14} "
                f"{subject:<28} → {str(actual)[:60]}")
    if counts["refuted"] == 0:
        lines.append("  (none)")

    lines.append("")
    lines.append("─ seats ───────────────────────────────────────────────")
    lines.append("  seat         findings  decid  refut  uniq   "
                 "types(t/s/c/x)  runtime")
    by_seat = {r.get("seat"): r for r in seat_rows}
    for seat_id in sorted(metrics):
        data = metrics[seat_id]
        types = data["types"]
        lines.append(
            f"  {seat_id:<12} {data['findings']:>8}  "
            f"{_fmt(data['decidable_rate'])}  {_fmt(data['refuted_rate'])}  "
            f"{_fmt(data['unique_subject_rate'])}  "
            f"{types['text_at']}/{types['symbol']}/"
            f"{types['count_relation']}/{types['command_result']:<8}  "
            f"{by_seat.get(seat_id, {}).get('runtime', '?')}")
    if baseline is not None:
        lines.append(f"  {'baseline':<12} {baseline}")

    return "\n".join(lines)
```

- [ ] **Step 4: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_ledger.py -q`
Expected: PASS, 43 passed.

- [ ] **Step 5: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/ledger.py skills/seats/scripts/tests/test_ledger.py
git commit -m "seats: the one screen -- every refuted printed, everything else counted"
```

---

## Task 13: dispatch integration — `--answer-key`, `--baseline`, verify, emit

**Files:**
- Modify: `skills/seats/scripts/dispatch.py:449-515` (`main`), and add functions above it
- Test: `skills/seats/scripts/tests/test_dispatch.py`

**Interfaces:**
- Consumes: `verify.run_verification`, `verify.git_rev` (Task 8); `ledger.seat_metrics`, `pair_metrics`, `accuracy`, `load_answer_key`, `render` (Tasks 9–12).
- Produces: the finished CLI. Nothing consumes this.

**Mode selection is mechanical** (spec §3.1): `--answer-key` present → verifiable; absent → judgment. Not the task's nature, not a flag the operator sets by judgment. The key's sha256 goes in the ledger file at dispatch time, before any result is read.

**The baseline is not a seat** (spec §3.10): `--baseline` takes a brief file, does not consult the catalogue, does not count against `MAX_INSPECT`, and reports on its own line.

- [ ] **Step 1: Write the failing tests**

Add to `skills/seats/scripts/tests/test_dispatch.py`:

```python
def test_mode_is_verifiable_only_when_an_answer_key_is_given():
    assert dispatch.mode_for(None) == "judgment"
    assert dispatch.mode_for("/some/key.json") == "verifiable"


def test_root_for_gives_a_writing_seat_its_own_cwd():
    root_for = dispatch.make_root_for(
        run_root="/main",
        cwd_by_seat={"implement": "/wt/implement-1"})
    assert root_for("implement") == "/wt/implement-1"
    assert root_for("refuter") == "/main"


def test_baseline_entry_does_not_consult_the_catalogue():
    entry = dispatch.baseline_entry("the common part only", runtime="grok")
    assert entry.id == "baseline"
    assert entry.permission == "read"
    # It has no withhold, which is exactly why it cannot be a catalogue seat.
    assert entry.withhold == ()


def test_baseline_is_excluded_from_seat_metrics_and_caps():
    rows = [{"seat": "refuter", "ok": True, "runtime": "opus",
             "payload": {"findings": []}},
            {"seat": "baseline", "ok": True, "runtime": "grok",
             "payload": {"findings": []}}]
    seat_rows, baseline_row = dispatch.split_baseline(rows)
    assert [r["seat"] for r in seat_rows] == ["refuter"]
    assert baseline_row["seat"] == "baseline"


def test_split_baseline_returns_none_when_there_was_no_baseline():
    rows = [{"seat": "refuter", "ok": True, "payload": {"findings": []}}]
    seat_rows, baseline_row = dispatch.split_baseline(rows)
    assert len(seat_rows) == 1 and baseline_row is None


def test_ledger_file_records_the_answer_key_hash(tmp_path):
    key = tmp_path / "key.json"
    key.write_text(json.dumps(
        [{"type": "text_at", "path": "a.py", "line": 1, "text": "target"}]),
        encoding="utf-8")
    out = dispatch.build_ledger(
        run_id="r1", mode="verifiable", seat_rows=[], verdicts={},
        seats={}, holes=(), answer_key=str(key), baseline_row=None)
    assert len(out["answer_key_sha256"]) == 64
    assert out["mode"] == "verifiable"


def test_ledger_file_has_no_key_hash_in_judgment_mode():
    out = dispatch.build_ledger(
        run_id="r1", mode="judgment", seat_rows=[], verdicts={},
        seats={}, holes=(), answer_key=None, baseline_row=None)
    assert out["answer_key_sha256"] is None
    assert "accuracy" not in out or out["accuracy"] is None
```

- [ ] **Step 2: Run to verify failure**

Run: `cd skills/seats/scripts && python3 -m pytest tests/test_dispatch.py -q -k "mode_for or root_for or baseline or ledger_file"`
Expected: FAIL — `AttributeError: module 'dispatch' has no attribute 'mode_for'`

- [ ] **Step 3: Add the helpers**

In `skills/seats/scripts/dispatch.py`, add `import ledger` and `import verify` to the imports, and add above `main`:

```python
def mode_for(answer_key):
    """verifiable iff an answer key was named. Mechanical, by design.

    Not "is this a task with a right answer" -- that is a judgment, and a
    judgment made after the results are in is not a mode, it is a preference.
    """
    return "verifiable" if answer_key else "judgment"


def make_root_for(run_root, cwd_by_seat):
    """Return seat_id -> the tree that seat's assertions are about.

    A writing seat works in its own worktree and plan.py already enforces
    that. Verifying its claims against the main tree would check a tree it
    never touched.
    """
    def root_for(seat_id):
        return cwd_by_seat.get(seat_id) or run_root
    return root_for


def baseline_entry(brief, runtime="grok"):
    """A one-off pseudo-seat for the --baseline comparison.

    Not in the catalogue, and it cannot be: it has no withhold, and
    catalog.py refuses an empty withhold precisely so a title with no scope
    cannot become a seat. That refusal is right and stays; the baseline
    instead gets its own construction here, is excluded from plan.py's caps,
    and reports on its own line so nobody reads it as the panel's sixth seat.
    """
    return catalog.Seat(
        id="baseline", group="breadth", runtime=runtime, permission="read",
        tools=("read", "grep", "list"), withhold=(), material=(),
    )


def split_baseline(rows):
    """Return (seat rows, baseline row or None)."""
    seat_rows = [r for r in rows if r.get("seat") != "baseline"]
    baseline = next((r for r in rows if r.get("seat") == "baseline"), None)
    return seat_rows, baseline


def build_ledger(run_id, mode, seat_rows, verdicts, seats, holes,
                 answer_key, baseline_row, pairs=None, metrics=None):
    """Assemble the full ledger record. Every value here is arithmetic.

    The answer key's digest is recorded because a key that can be edited after
    the results are read is not a key. It is taken at dispatch time, not here,
    when this is called on a real run.
    """
    metrics = metrics if metrics is not None else ledger.seat_metrics(
        seat_rows, verdicts, seats)
    pairs = pairs if pairs is not None else ledger.pair_metrics(
        seat_rows, verdicts, metrics)
    key_subjects, digest = (set(), None)
    if answer_key:
        key_subjects, digest = ledger.load_answer_key(answer_key)
    acc = (ledger.accuracy(seat_rows, verdicts, key_subjects)
           if mode == "verifiable" else None)
    return {
        "run": run_id,
        "mode": mode,
        "answer_key_sha256": digest,
        "holes": list(holes),
        "seats": {sid: {k: (sorted(v) if isinstance(v, set) else v)
                        for k, v in data.items()}
                  for sid, data in metrics.items()},
        "pairs": {f"{a}|{b}": v for (a, b), v in pairs.items()},
        "accuracy": acc,
        "verdicts": {f"{sid}|{i}": {"verdict": v.verdict, "root": v.root,
                                    "rev": v.checked_at_rev,
                                    "detail": v.detail, "ms": v.ms}
                     for (sid, i), v in verdicts.items()},
        "baseline": baseline_row.get("seat") if baseline_row else None,
    }
```

- [ ] **Step 4: Wire the CLI**

In `main`, add the two arguments after `--substitute-runtime`:

```python
    ap.add_argument(
        "--answer-key", metavar="PATH",
        help=(
            "JSON list of assertions the panel should find. Its presence is "
            "what selects verifiable mode; absence selects judgment mode. Its "
            "sha256 is written into the ledger so it cannot be edited after "
            "the results are read."
        ),
    )
    ap.add_argument(
        "--baseline", metavar="PATH",
        help=(
            "file holding the run's common part alone. Runs one extra worker "
            "with no withhold and no seat-specific brief, outside the "
            "catalogue and outside plan.py's caps, reported on its own line."
        ),
    )
    ap.add_argument(
        "--baseline-runtime", default="grok",
        help="runtime for the --baseline worker (default: grok)",
    )
    ap.add_argument(
        "--no-sandbox", action="store_true",
        help=(
            "acknowledge that command_result cannot be sandboxed on this "
            "host. Every command_result then verifies as "
            "unverifiable:no_sandbox rather than running unsandboxed."
        ),
    )
```

Then, after the existing `rows = run(seat_briefs, args.dest)` line, replace the tail of `main` with:

```python
    if args.baseline:
        try:
            baseline_brief = open(args.baseline, encoding="utf-8").read()
        except OSError as exc:
            print(f"baseline error: {exc}", file=sys.stderr)
            return 1
        rows += run([(baseline_entry(baseline_brief, args.baseline_runtime),
                      baseline_brief)], args.dest)

    seat_rows, baseline_row = split_baseline(rows)
    dead = [r["seat"] for r in rows if not r["ok"]]

    run_root = os.path.abspath(args.cwd)
    cwd_by_seat = {seat.id: cwd
                   for seat, cwd in zip(chosen, cwds) if cwd is not None}
    dispatch_rev = verify.git_rev(run_root)
    verdicts = verify.run_verification(
        rows, make_root_for(run_root, cwd_by_seat), dispatch_rev,
        sandboxed=not args.no_sandbox,
    )

    seats_by_id = {seat.id: seat for seat in chosen}
    mode = mode_for(args.answer_key)
    metrics = ledger.seat_metrics(seat_rows, verdicts, seats_by_id)
    pairs = ledger.pair_metrics(seat_rows, verdicts, metrics)
    record = build_ledger(
        run_id=os.path.basename(os.path.normpath(args.dest)), mode=mode,
        seat_rows=seat_rows, verdicts=verdicts, seats=seats_by_id,
        holes=dead, answer_key=args.answer_key, baseline_row=baseline_row,
        pairs=pairs, metrics=metrics,
    )
    _atomic_write(os.path.join(args.dest, "ledger.json"),
                  json.dumps(record, ensure_ascii=False, indent=1,
                             default=str))
    print()
    print(ledger.render(
        record["run"], mode, seat_rows, verdicts, metrics, pairs, dead,
        baseline=baseline_row.get("seat") if baseline_row else None,
        accuracy=record["accuracy"],
    ))

    if dead:
        print(f"[seats] holes: {', '.join(dead)}", file=sys.stderr)
        return 1
    return 0
```

- [ ] **Step 5: Run the tests**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q`
Expected: PASS. Report the total.

- [ ] **Step 6: End-to-end smoke test with a stub launcher**

Write this as a test in `skills/seats/scripts/tests/test_dispatch.py`, not as a manual run — a smoke test nobody can re-run is not a test:

```python
def test_end_to_end_run_produces_a_ledger_and_a_screen(tmp_path, monkeypatch,
                                                       capsys):
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "target.py").write_text("MAX_INSPECT = 12\n", encoding="utf-8")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([{"seat": "refuter", "brief": "b"}]),
                      encoding="utf-8")

    def fake_runner_for(seat):
        def launcher(brief, schema, label, tools=None, cwd=None):
            return worker.WorkerResult(
                True,
                {"findings": [
                    {"assertion": {"type": "text_at", "path": "target.py",
                                   "line": 1, "text": "MAX_INSPECT = 12"},
                     "significance": "the cap is what the doc says",
                     "confidence": 4, "kind": "attribution"},
                    {"assertion": {"type": "text_at", "path": "target.py",
                                   "line": 1, "text": "MAX_INSPECT = 99"},
                     "significance": "a claim that is simply false",
                     "confidence": 4, "kind": "attribution"},
                ]},
                None, label, cost_usd=1.25,
                tokens={"input_tokens": 1000, "cached_input_tokens": 0,
                        "output_tokens": 10},
            )
        return launcher

    real_run = dispatch.run
    monkeypatch.setattr(
        dispatch, "run",
        lambda sb, d, runner_for=None: real_run(sb, d, fake_runner_for))
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest),
                          "--cwd", str(tree)])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text())
    assert record["mode"] == "judgment"
    assert record["seats"]["refuter"]["held"] == 1
    assert record["seats"]["refuter"]["refuted"] == 1
    assert record["seats"]["refuter"]["refuted_rate"] == 0.5
    screen = capsys.readouterr().out
    assert "refuted 1" in screen
    assert "MAX_INSPECT = 99" in screen or "MAX_INSPECT = 12" in screen
```

Add `import worker` to the test file's imports if it is not already there.

- [ ] **Step 7: Run the whole suite one more time**

Run: `cd skills/seats/scripts && python3 -m pytest tests/ -q`
Expected: PASS.

- [ ] **Step 8: Update SKILL.md**

`skills/seats/SKILL.md` documents the v1 return shape in "Writing the briefs" and the v1 drop rule in "Ranking what comes back". Both are now wrong, and a skill file describing a schema the launcher rejects is the exact drift this repository keeps one source to prevent.

Replace the JSON block under "Writing the briefs" with:

````markdown
```json
{"findings": [{"assertion": {"type": "text_at", "path": "...", "line": 26,
                             "text": "..."},
               "significance": "...", "confidence": 3, "kind": "..."}],
 "looked_at": ["path", "..."]}
```

`assertion` is required and may be `null`; `significance` and `kind` must be
non-empty strings and `confidence` an integer 1..5, or the seat is a hole. An
assertion that is wrong for its own type is not a hole -- it is one
`malformed` row in the ledger.
````

And in "Ranking what comes back", replace the first two bullets with:

```markdown
- The verifier has already dropped nothing. Read the `refuted` section first:
  those are seats that asserted a decidable fact and were wrong.
- `significance` is never verified. A true but trivial assertion carrying an
  oversized significance is still possible and still yours to catch.
```

Run: `cd ~/harness/agent-harness && python3 scripts/skillctl.py validate --all`
Expected: no errors.

- [ ] **Step 9: Commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/dispatch.py skills/seats/scripts/tests/ \
        skills/seats/SKILL.md
git commit -m "seats: wire the verifier and ledger into dispatch, add --baseline"
```

---

## Self-Review

Run against the spec after Task 13 lands.

**Spec coverage.** §1.2 finding shape → Task 4. §2.1 root resolution → Task 5. §2.2 five types → Tasks 5–7. §2.3 command context → Task 7. §2.4 verifier contract, per-finding root, tree-moved → Tasks 5, 8. §2.5 five verdicts → Tasks 5–8. §2.6 budgets → Task 8. §2.7 wire schema → Task 4. §3.1 mode selection → Task 13. §3.2 subject keys and type mix → Task 9. §3.3 Jaccard → Task 10. §3.4 Wilson and the carry relation → Task 11. §3.5 four rates and `assertion_capable` → Task 9. §3.6 co-failure → Task 10. §3.7 heterogeneity recorded not refused → nothing to build; `dispatch.py` already records `runtime` per row. §3.8 cost line → Task 12. §3.9 tokens and the one-sided cliff test → Tasks 1, 2, 12. §3.10 baseline → Task 13. §3.11 one screen → Task 12. §3.12 duplicate identity → nothing to build; `plan.py` already refuses. §5 unchanged things → no task touches them.

**Not covered, deliberately:** §4 in full (three hosts) — its own plan, as stated in Scope. §3.9's `plan.py` 180k pre-dispatch warning — it needs a token estimate for a brief that has not been sent, which no measurement in this repository supports yet; carry it into the host plan rather than guessing a tokenizer.

**Known deviation from the spec, with reason:** §8 says to port `wilson-score.ts` including its Φ⁻¹. Task 11 ports the interval and the verdict but uses `statistics.NormalDist().inv_cdf` instead of the rational approximation. The spec was amended to say this before this plan was written (commit `4d26302`); if that amendment were reverted, Task 11 is what changes.

**Placeholder scan:** the only intentional placeholders are the `<fill in>` fields in Task 3 Step 4, which that step explicitly requires filling before commit.

**Type consistency:** `Verdict` is constructed in Tasks 5, 8 with the same five fields; `_findings_of`, `subject_of`, `_rate` are defined once in `ledger.py` (Task 9) and reused in Tasks 10–12; `verify_one`'s signature is widened once in Task 7 and every call site in Task 8 passes the widened form.

**Three defects this review caught and fixed inline, recorded so the same shapes are watched for:**

1. **An import cycle.** Task 5's first draft had `verify.py` do `from dispatch import ASSERTION_FIELDS`, while Task 13 has `dispatch.py` import `verify`. The import was also unused — `verify.py` reads named fields and refuses what it does not recognise. Removed, with a comment saying why it must not come back.
2. **`git_rev` called once per assertion.** Two subprocesses each, so a thirty-assertion seat paid sixty `git` invocations for one fact — and worse, a rev that could drift part-way down a seat's findings. Now `lru_cache`d, which is both faster and the more correct semantics: one pass records one rev.
3. **A screen test that would have passed on a broken screen.** It split the text on a substring of the refuted banner, which left the banner's own tail inside the block and counted it as a row. Rewritten to slice between the two banners and count only indented lines.

---

## Execution Handoff

Plan complete. Two execution options:

1. **Subagent-Driven (recommended)** — a fresh subagent per task, review between tasks, fast iteration.
2. **Inline Execution** — tasks executed in this session with checkpoints for review.
