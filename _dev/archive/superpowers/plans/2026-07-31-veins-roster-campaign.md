# veins Roster Campaign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a deterministic campaign runner that drains the veins candidate/hold inventory, injects multi-source net-new channels, expands via hop-1 related re-sample until yield is dry (or safety caps), and stops at roster/rejected with a Japanese REPORT — no human gates, no wiki ingest.

**Architecture:** Pure orchestration library + CLI on top of existing `db.py` / `fetch_transcripts.py` / `audition.py` / `veins.py` / `search.py`. Sonnet audition workers stay out-of-process (verdict JSON files only); the runner is the single writer for `audition.py apply`. Campaign state lives under `~/.claude/veins-lib/campaign/<run_id>/` (runtime, not committed).

**Tech Stack:** Python 3 stdlib + existing veins scripts, SQLite `veins.db`, sonnet agents for transcript judgment (same rubric as production).

**Design spec:** `skills/veins/_dev/plan/roster-campaign.md`

## Global Constraints

- Popularity never enters judge inputs (no subscribers/views/rank).
- Logged-out forage; no owner watch history.
- Judgment = full transcript + `_dev/audition-rubric.md` (domain + mechanism).
- `--max-hop 1` only; never hop 2.
- Reject permanence unchanged; no rubric change mid-campaign.
- No report / deep / consolidate / curation invocation.
- Canonical ledger is `~/.claude/veins-lib/veins.db` only (no parallel accept/reject JSON as source of truth).
- x-pulse pulse `state.json` is never written; x-pulse roster is read-only.
- Campaign artifacts under `~/.claude/veins-lib/campaign/` are not committed.
- Apply is single-writer per wave; workers write verdict files only.
- Model-facing code/comments/tests: English. Owner-facing REPORT.md: Japanese.

---

## File map

| Path | Role |
|------|------|
| `skills/veins/campaign_lib.py` | Pure helpers: constants, paths, snapshot, yield/dry, merge verdicts, wave stats schema |
| `skills/veins/campaign_roster.py` | CLI: `init`, `phase1-prep`, `apply-wave`, `inject`, `expand`, `run` (loop), `report` |
| `skills/veins/resolve_xpulse_yt.py` | S3: map x-pulse handles → YouTube channel candidates (enumerate only) |
| `skills/veins/_dev/tests/test_campaign_lib.py` | Unit tests for pure logic |
| `skills/veins/_dev/tests/test_resolve_xpulse_yt.py` | Unit tests for resolve parsing/dedupe (no network) |
| `skills/veins/_dev/campaign-audition-prompt.md` | Fixed worker prompt template for sonnet batches |
| `skills/veins/SKILL.md` | Short pointer: roster campaign is separate from normal processing loop |
| `skills/veins/_dev/plan/roster-campaign.md` | Already approved design (link only; do not rewrite) |

Do not modify `audition.py` reject guard, popularity isolation, or hop default unless a task explicitly says so (none should).

---

### Task 1: campaign_lib — constants, paths, dry yield, snapshot

**Files:**
- Create: `skills/veins/campaign_lib.py`
- Create: `skills/veins/_dev/tests/test_campaign_lib.py`

**Interfaces:**
- Produces:
  - `DEFAULTS: dict` with keys `DRY_WAVES`, `YIELD_TAU`, `ENQUEUE_EPS`, `MAX_WAVES`, `MAX_AUDITIONS_P2`, `MAX_ROSTER`, `BATCH_SIZE`, `REPEAT_RESAMPLE`, `SEARCH_WINDOW`, `CONCEPT_LIMIT`
  - `campaign_root(run_id: str) -> str` → `~/.claude/veins-lib/campaign/<run_id>`
  - `wave_dir(run_id: str, wave: int) -> str`
  - `is_wave_dry(stats: dict, constants: dict) -> bool`
  - `is_dry_stop(recent_dry_flags: list[bool], constants: dict) -> bool`
  - `safety_stop(state: dict, constants: dict) -> str | None`  # reason or None
  - `snapshot_status_ids(conn) -> dict[str, list[str]]`
  - `roster_regression(start_roster: set[str], conn) -> list[str]`  # ids now rejected that were roster
  - `merge_verdict_files(paths: list[str]) -> list[dict]`
  - `chunked(items: list, size: int) -> list[list]`

- [ ] **Step 1: Write failing tests**

```python
# skills/veins/_dev/tests/test_campaign_lib.py
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from campaign_lib import (
    DEFAULTS,
    chunked,
    is_dry_stop,
    is_wave_dry,
    merge_verdict_files,
    safety_stop,
)


def test_defaults_match_spec():
    assert DEFAULTS["DRY_WAVES"] == 3
    assert DEFAULTS["YIELD_TAU"] == 0.05
    assert DEFAULTS["ENQUEUE_EPS"] == 10
    assert DEFAULTS["MAX_WAVES"] == 12
    assert DEFAULTS["MAX_AUDITIONS_P2"] == 800
    assert DEFAULTS["MAX_ROSTER"] == 400
    assert DEFAULTS["BATCH_SIZE"] == 12
    assert DEFAULTS["REPEAT_RESAMPLE"] == 4


def test_is_wave_dry_both_conditions():
    c = DEFAULTS
    dry = {
        "new_roster_count": 0,
        "judged_count": 100,
        "net_new_enqueued": 5,
    }
    assert is_wave_dry(dry, c) is True
    wet = {
        "new_roster_count": 10,
        "judged_count": 100,
        "net_new_enqueued": 50,
    }
    assert is_wave_dry(wet, c) is False


def test_is_wave_dry_zero_judged_is_dry():
    assert is_wave_dry(
        {"new_roster_count": 0, "judged_count": 0, "net_new_enqueued": 0},
        DEFAULTS,
    )


def test_is_dry_stop_needs_consecutive_waves():
    assert is_dry_stop([True, True, True], DEFAULTS) is True
    assert is_dry_stop([True, True, False], DEFAULTS) is False
    assert is_dry_stop([True, True], DEFAULTS) is False


def test_safety_stop_reasons():
    c = DEFAULTS
    assert safety_stop({"waves": 12, "auditions_p2": 0, "roster_count": 0}, c) == "max_waves"
    assert safety_stop({"waves": 1, "auditions_p2": 800, "roster_count": 0}, c) == "max_auditions_p2"
    assert safety_stop({"waves": 1, "auditions_p2": 0, "roster_count": 400}, c) == "max_roster"
    assert safety_stop({"waves": 1, "auditions_p2": 0, "roster_count": 100}, c) is None


def test_chunked_and_merge(tmp_path):
    assert chunked([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
    p1 = tmp_path / "a.json"
    p2 = tmp_path / "b.json"
    p1.write_text('[{"channel_id":"UCa","verdict":"pass","why":"x"}]', encoding="utf-8")
    p2.write_text('[{"channel_id":"UCb","verdict":"reject","why":"y"}]', encoding="utf-8")
    merged = merge_verdict_files([str(p1), str(p2)])
    assert len(merged) == 2
    assert {m["channel_id"] for m in merged} == {"UCa", "UCb"}
```

- [ ] **Step 2: Run tests — expect fail**

```bash
cd ~/harness/agent-harness/skills/veins
python3 -m pytest _dev/tests/test_campaign_lib.py -v
```

Expected: FAIL (import / not found)

- [ ] **Step 3: Implement `campaign_lib.py`**

```python
#!/usr/bin/env python3
"""Pure helpers for the veins roster campaign (no network, no LLM)."""
from __future__ import annotations

import json
import os
from typing import Any

import db

DEFAULTS: dict[str, Any] = {
    "DRY_WAVES": 3,
    "YIELD_TAU": 0.05,
    "ENQUEUE_EPS": 10,
    "MAX_WAVES": 12,
    "MAX_AUDITIONS_P2": 800,
    "MAX_ROSTER": 400,
    "BATCH_SIZE": 12,
    "REPEAT_RESAMPLE": 4,
    "SEARCH_WINDOW": "month",
    "CONCEPT_LIMIT": 40,
}

VEINS_LIB = os.path.expanduser("~/.claude/veins-lib")
CAMPAIGN_BASE = os.path.join(VEINS_LIB, "campaign")


def campaign_root(run_id: str) -> str:
    return os.path.join(CAMPAIGN_BASE, run_id)


def wave_dir(run_id: str, wave: int) -> str:
    return os.path.join(campaign_root(run_id), f"wave-{wave:03d}")


def chunked(items: list, size: int) -> list[list]:
    if size < 1:
        raise ValueError("size must be >= 1")
    return [items[i : i + size] for i in range(0, len(items), size)]


def is_wave_dry(stats: dict, constants: dict | None = None) -> bool:
    c = constants or DEFAULTS
    judged = int(stats.get("judged_count") or 0)
    new_r = int(stats.get("new_roster_count") or 0)
    enq = int(stats.get("net_new_enqueued") or 0)
    if judged == 0:
        yield_low = True
    else:
        yield_low = (new_r / judged) < float(c["YIELD_TAU"])
    enq_low = enq < int(c["ENQUEUE_EPS"])
    return yield_low and enq_low


def is_dry_stop(recent_dry_flags: list[bool], constants: dict | None = None) -> bool:
    c = constants or DEFAULTS
    n = int(c["DRY_WAVES"])
    if len(recent_dry_flags) < n:
        return False
    return all(recent_dry_flags[-n:])


def safety_stop(state: dict, constants: dict | None = None) -> str | None:
    c = constants or DEFAULTS
    if int(state.get("waves") or 0) >= int(c["MAX_WAVES"]):
        return "max_waves"
    if int(state.get("auditions_p2") or 0) >= int(c["MAX_AUDITIONS_P2"]):
        return "max_auditions_p2"
    if int(state.get("roster_count") or 0) >= int(c["MAX_ROSTER"]):
        return "max_roster"
    return None


def snapshot_status_ids(conn) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for st in db.VALID_STATUSES:
        ids = sorted(db.channel_ids_with_status(conn, st))
        out[st] = ids
    return out


def roster_regression(start_roster: set[str], conn) -> list[str]:
    now_rejected = db.channel_ids_with_status(conn, "rejected")
    return sorted(start_roster & now_rejected)


def merge_verdict_files(paths: list[str]) -> list[dict]:
    merged: list[dict] = []
    seen: set[str] = set()
    for path in paths:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError(f"{path}: expected list of verdicts")
        for entry in data:
            if not isinstance(entry, dict):
                continue
            cid = entry.get("channel_id")
            if not cid or cid in seen:
                continue
            seen.add(cid)
            merged.append(entry)
    return merged
```

- [ ] **Step 4: Run tests — expect pass**

```bash
cd ~/harness/agent-harness/skills/veins
python3 -m pytest _dev/tests/test_campaign_lib.py -v
```

Expected: PASS

- [ ] **Step 5: Commit** (only if owner asked to commit; otherwise leave working tree)

```bash
git add skills/veins/campaign_lib.py skills/veins/_dev/tests/test_campaign_lib.py
git commit -m "feat(veins): campaign_lib for roster exhaustive bootstrap"
```

---

### Task 2: campaign_lib — wave stats writer + load/save constants

**Files:**
- Modify: `skills/veins/campaign_lib.py`
- Modify: `skills/veins/_dev/tests/test_campaign_lib.py`

**Interfaces:**
- Produces:
  - `write_json(path: str, obj: Any) -> None` (atomic: temp + replace)
  - `read_json(path: str) -> Any`
  - `init_run_dir(run_id: str, constants: dict | None = None) -> str` creates dirs, writes `constants.json`
  - `load_constants(run_id: str) -> dict`
  - `write_wave_stats(run_id: str, wave: int, stats: dict) -> str`
  - `append_run_event(run_id: str, event: dict) -> None` append-only JSONL `events.jsonl`

- [ ] **Step 1: Tests**

```python
def test_init_run_dir_and_constants(tmp_path, monkeypatch):
    import campaign_lib as cl
    monkeypatch.setattr(cl, "CAMPAIGN_BASE", str(tmp_path))
    root = cl.init_run_dir("run-test")
    assert (tmp_path / "run-test" / "constants.json").is_file()
    c = cl.load_constants("run-test")
    assert c["BATCH_SIZE"] == 12
    path = cl.write_wave_stats("run-test", 1, {"judged_count": 3, "new_roster_count": 1, "net_new_enqueued": 0})
    assert path.endswith("wave-001/stats.json")
    cl.append_run_event("run-test", {"type": "wave_done", "wave": 1})
    assert (tmp_path / "run-test" / "events.jsonl").read_text(encoding="utf-8").strip()
```

- [ ] **Step 2: Implement atomic JSON helpers + init_run_dir** in `campaign_lib.py` (use `tempfile` + `os.replace`).

- [ ] **Step 3: pytest pass**

- [ ] **Step 4: Commit if authorized**

---

### Task 3: campaign_roster.py — `init` (Phase 0 scaffold)

**Files:**
- Create: `skills/veins/campaign_roster.py`
- Modify: `skills/veins/_dev/tests/test_campaign_lib.py` or add `test_campaign_roster_init.py` using tmp db

**Interfaces:**
- CLI: `python3 campaign_roster.py init [--run-id ID]`
- Writes under campaign root:
  - `constants.json`
  - `snapshot.json` from live db (`snapshot_status_ids`)
  - `state.json` = `{"phase": "phase1", "wave": 0, "auditions_p2": 0, "stop_reason": null, "dry_flags": []}`

- [ ] **Step 1: Implement init**

```python
# campaign_roster.py sketch (full file grows across tasks)
def cmd_init(args):
    run_id = args.run_id or time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    root = campaign_lib.init_run_dir(run_id)
    conn = db.connect()
    db.init_db(conn)
    snap = campaign_lib.snapshot_status_ids(conn)
    conn.close()
    campaign_lib.write_json(os.path.join(root, "snapshot.json"), {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {k: len(v) for k, v in snap.items()},
        "ids": snap,
    })
    campaign_lib.write_json(os.path.join(root, "state.json"), {
        "run_id": run_id,
        "phase": "phase1",
        "wave": 0,
        "auditions_p2": 0,
        "stop_reason": None,
        "dry_flags": [],
        "phase1_done": False,
        "inject_done": False,
    })
    print(root)
    return 0
```

- [ ] **Step 2: Manual smoke (read-only on real db counts)**

```bash
cd ~/harness/agent-harness/skills/veins
python3 campaign_roster.py init --run-id smoke-init
python3 -c "import json;print(json.load(open('~/.claude/veins-lib/campaign/smoke-init/snapshot.json'))['counts'])"
```

Expected: counts match `python3 audition.py status` order of magnitude (candidate ~571, roster ~96, …). Init must not change status counts.

- [ ] **Step 3: Verify db unchanged**

```bash
python3 audition.py status
# same numbers before/after init
```

---

### Task 4: Phase 1 prep — requeue holds + list targets + fetch transcripts

**Files:**
- Modify: `skills/veins/campaign_roster.py`
- Reuse: `audition.py requeue`, `fetch_transcripts.py`

**Interfaces:**
- `cmd_phase1_prep(run_id)`:
  1. Load all `hold` channels that have `representative_video_id`.
  2. Call `audition.requeue(ids)` (or subprocess `python3 audition.py requeue ...` in chunks of 50).
  3. List all `candidate` with `representative_video_id` → write `wave-dir/targets.json`.
  4. Run fetch: `python3 fetch_transcripts.py --status candidate --out <wave>/transcripts`.
  5. Mark channels with empty/missing transcript files: write `wave-dir/nosub.json`; optionally `audition.park` those with reason `no_captions_campaign` (only if still candidate after fetch fails — park needs channel ids).
  6. Split remaining targets into batches of `BATCH_SIZE` → `wave-dir/batches/batch-NN.json` + render prompts from template.

- [ ] **Step 1: Add audition prompt template**

Create `skills/veins/_dev/campaign-audition-prompt.md`:

```markdown
# veins campaign audition worker

You judge channels for the veins roster. Read `_dev/audition-rubric.md` (domain + mechanism).

## Rules
- Never use popularity, view counts, or subscriber counts.
- Never apply the ledger. Write verdicts only.
- Primary evidence = the transcript file for each channel.
- Output one JSON array file at OUTPUT_PATH.

## Batch
Read BATCH_JSON for the list of {channel_id, video_id, transcript_path, name, handle}.

For each item:
1. Read transcript_path. If missing/empty → verdict hold or skip with why noting no transcript (orchestrator may park).
2. Apply rubric. verdict in pass|reject|hold.
3. Include: channel_id, verdict, why, idea (one line if pass), observed_format, novelty_note, representative_video_id.

Write OUTPUT_PATH as a JSON array. No markdown wrapper.
```

- [ ] **Step 2: Implement `phase1-prep` and `write-batches`**

Batch JSON schema:

```json
{
  "batch_id": "B01",
  "items": [
    {
      "channel_id": "UC...",
      "name": "...",
      "handle": "/@...",
      "video_id": "...",
      "transcript_path": ".../tx-UC....txt"
    }
  ]
}
```

Note: `fetch_transcripts.py` names files `tx-{key}.txt` where key is channel_id when using `--status`.

- [ ] **Step 3: Smoke on 1–2 channels only** (do not full-drain yet)

Use a tiny manual batch to validate paths; full drain is Task 8 execution.

---

### Task 5: apply-wave — merge verdicts, single apply, stats, regression check

**Files:**
- Modify: `skills/veins/campaign_roster.py`
- Modify: `skills/veins/campaign_lib.py` if needed

**Interfaces:**
- CLI: `python3 campaign_roster.py apply-wave --run-id ID --wave N --phase phase1|phase2`
- Steps:
  1. Collect `wave-NNN/verdicts/*.json`
  2. `merge_verdict_files` → `wave-NNN/merged-verdicts.json`
  3. Snapshot roster ids before apply
  4. `audition.apply_verdicts(merged_path)` (import or subprocess)
  5. Compute stats:
     - `judged_count` = len(merged)
     - `new_roster_count` = channels that became roster this apply and were not in pre-apply roster
     - `reject_count`, `hold_count`
     - `net_new_enqueued` = 0 for pure audition waves (set by inject/expand commands)
  6. Write `stats.json`; update `state.json`
  7. `roster_regression` against `snapshot.json` start roster → if non-empty, write `REGRESSION.json` and exit non-zero

- [ ] **Step 1: Unit-test stats computation with fake before/after sets** in `campaign_lib`:

```python
def compute_apply_stats(pre_roster: set[str], post_roster: set[str], merged: list[dict]) -> dict:
    new_roster = post_roster - pre_roster
    judged = len(merged)
    return {
        "judged_count": judged,
        "new_roster_count": len(new_roster),
        "new_roster_ids": sorted(new_roster),
        "pass": sum(1 for m in merged if m.get("verdict") == "pass"),
        "reject": sum(1 for m in merged if m.get("verdict") == "reject"),
        "hold": sum(1 for m in merged if m.get("verdict") == "hold"),
    }
```

- [ ] **Step 2: Implement apply-wave**

- [ ] **Step 3: Fixture apply** on a tiny synthetic verdict against a **copy** of db if available; otherwise dry-run merge only in tests without touching live db.

**Live db safety:** Never run destructive tests against production `veins.db` without `--run-id` isolation. Prefer unit tests on pure functions; live apply only during real campaign execution.

---

### Task 6: S3 resolve_xpulse_yt

**Files:**
- Create: `skills/veins/resolve_xpulse_yt.py`
- Create: `skills/veins/_dev/tests/test_resolve_xpulse_yt.py`

**Interfaces:**
- `load_handles(path: str) -> list[str]` from `handles.txt` (skip blank/`#`)
- `parse_search_channels(raw_rows: list[dict]) -> list[dict]` normalize to `{channel_id, name, handle?, representative_video_id?, source_handle}`
- `enqueue_candidates(conn, rows: list[dict], source_tag: str) -> int` upsert status=candidate only if `get_status` is None; set `discovered_via_seed` to `xpulse:<handle>`
- CLI: `python3 resolve_xpulse_yt.py --handles ~/research/x-pulse/roster/handles.txt --out candidates.json [--apply]`

**Resolution strategy (enumerate only, no rank as quality):**

1. For each handle `H`, logged-out YouTube search query: `@H` then fallback `H AI agent` (second query only if first yields zero channel ids).
2. Collect **all** channel ids returned on the first result page (do not sort by popularity; keep page order as enumeration order only).
3. Prefer exact handle match when a result's canonical base URL equals `/@H` (case-insensitive).
4. If multiple channels and no exact handle match: take **all** as candidates (enumerate); do not pick "best".
5. Never invent channel ids. Unresolved handles go to `unresolved.json`.

Implementation note: reuse the same logged-out HTML parse patterns as `search.py` (`search_page` style) — extract channel browseIds from search results. Factor shared fetch/parse only if a 10-line import works; otherwise duplicate the minimal fetch in `resolve_xpulse_yt.py` to avoid risky refactors of search.py mid-campaign.

- [ ] **Step 1: Tests without network**

```python
def test_load_handles(tmp_path):
    p = tmp_path / "h.txt"
    p.write_text("# c\nfoo\n\nBar\n", encoding="utf-8")
    assert load_handles(str(p)) == ["foo", "Bar"]


def test_prefer_exact_handle():
    rows = [
        {"channel_id": "UCother", "name": "Other", "handle": "/@nope"},
        {"channel_id": "UCexact", "name": "Exact", "handle": "/@steipete"},
    ]
    picked = prefer_exact(rows, "steipete")
    assert [r["channel_id"] for r in picked] == ["UCexact"]
```

- [ ] **Step 2: Implement + network smoke for 3 handles** (e.g. `karpathy`, `steipete`, `nonexistent_xyz_12345`)

- [ ] **Step 3: `--apply` only upserts unknown ids**

---

### Task 7: inject command (S1 + S2 + S3)

**Files:**
- Modify: `skills/veins/campaign_roster.py`

**Interfaces:**
- CLI: `python3 campaign_roster.py inject --run-id ID`
- Runs once; sets `state.inject_done=true`.
- Before: record `candidate` count.
- S1: subprocess  
  `python3 veins.py --from-roster --repeat <REPEAT_RESAMPLE> --max-hop 1`  
  (uses default max-fetches; if too slow, pass a higher `--max-fetches` e.g. 80 — log the value in inject stats)
- S2: subprocess  
  `python3 search.py --from-concepts <CONCEPT_LIMIT> --window <SEARCH_WINDOW>`
- S3: subprocess  
  `python3 resolve_xpulse_yt.py --handles $HOME/research/x-pulse/roster/handles.txt --apply`
- After: compute `net_new_enqueued = new_candidate_count - before` (approx via status counts + enqueued ids list if scripts print them). Write `inject/stats.json` with per-source notes and unresolved S3 count.
- Does **not** audition.

- [ ] **Step 1: Implement inject orchestration**
- [ ] **Step 2: Dry path unit test with mocked subprocess** (optional but preferred)
- [ ] **Step 3: Document that inject is Phase 2 entry only after phase1_done**

---

### Task 8: expand command (new roster seeds, hop 1)

**Files:**
- Modify: `skills/veins/campaign_roster.py`

**Interfaces:**
- CLI: `python3 campaign_roster.py expand --run-id ID --wave N --new-roster-ids-file path`
- Reads new roster channel ids from last apply stats (`new_roster_ids`).
- For each id, resolve a seed video: prefer `latest_video_id` from db, else `representative_video_id`.
- Subprocess:  
  `python3 veins.py --seed VID1 --seed VID2 ... --max-hop 1 --repeat <REPEAT_RESAMPLE>`  
  Chunk seeds if argv too long (e.g. 20 seeds per invocation).
- Write `wave-NNN/enqueued.json` and set `net_new_enqueued` on a side stats fragment for the next apply-wave to merge.

If `new_roster_ids` is empty: expand is a no-op with `net_new_enqueued=0`.

---

### Task 9: `run` loop (unmanned Phase 1 → Phase 2 → stop)

**Files:**
- Modify: `skills/veins/campaign_roster.py`

**Interfaces:**
- CLI: `python3 campaign_roster.py run --run-id ID [--max-phase1-waves 50]`
- **Important:** This loop automates deterministic steps. Audition workers are **not** sonnet-inside-Python. Contract:

```
For each audition wave:
  1. phase1-prep or phase2-prep (fetch + write batches + write worker prompts)
  2. STOP with exit code 2 and print:
     "AUDITION_NEEDED run_id=... wave=... batches=N path=..."
  3. External orchestrator (the agent session) launches sonnet workers per batch,
     each writing wave-NNN/verdicts/batch-XX.json
  4. re-invoke: campaign_roster.py apply-wave ...
  5. re-invoke: campaign_roster.py run --run-id ID   # resumes from state.json
```

Resume rules from `state.json`:
- `phase1_done` false → continue phase1 until candidate count with transcripts is 0 (remaining only nosub/parked)
- then `inject` once
- then phase2 loop:
  - while not dry_stop and not safety_stop:
    - expand (if wave>0) or skip expand on wave 0 post-inject (candidates already filled)
    - prep batches → AUDITION_NEEDED
    - after apply-wave: update dry_flags, auditions_p2, waves
  - set stop_reason
- then `report`

Phase 1 completion definition:
- No channel with `status=candidate` that has a non-empty transcript file for its representative video **and** has not been judged this campaign. Simpler operational rule: after prep, if `batches` is empty and nosub were parked, set `phase1_done=true`.

- [ ] **Step 1: Implement state machine carefully with `state.json` after every step**
- [ ] **Step 2: Resume smoke** — init → run → AUDITION_NEEDED → (skip real sonnet: write fake verdicts for 1 batch on a throwaway db if possible) → apply-wave → run continues

**Live execution note for the agent running e2e:** Prefer grok/sonnet workers per owner model policy; pin models explicitly; never Fable. Batch size 12. Single apply per wave.

---

### Task 10: report (Phase 3)

**Files:**
- Modify: `skills/veins/campaign_roster.py` (`cmd_report`)

**Interfaces:**
- Writes `~/.claude/veins-lib/campaign/<run_id>/REPORT.md` in Japanese.
- Sections:
  - 目的と停止理由 (`stop_reason`: dry / max_waves / max_auditions_p2 / max_roster)
  - 開始時 vs 終了時 status counts
  - roster 純増
  - Phase1: waves, judged, pass/reject/hold
  - Phase2: yield 表（wave, judged, new_roster, net_new_enqueued, dry?)
  - 退行: start roster ∩ now rejected
  - S3 unresolved count
  - 明示: report/deep/curation は未実行

- [ ] **Step 1: Implement from state + wave stats + snapshot**
- [ ] **Step 2: Generate sample REPORT from synthetic stats in tmp_path test**

---

### Task 11: SKILL.md pointer + decisions stub note

**Files:**
- Modify: `skills/veins/SKILL.md` (short section under Scheduling or new "Roster campaign")
- Modify: `skills/veins/_dev/TODO.md` — add Active item pointing at this plan until campaign completes
- Do **not** append decisions until a real campaign run finishes (then one decisions entry per completion)

SKILL.md addition (English, model-facing):

```markdown
## Roster campaign (exhaustive channel bootstrap)

Separate from the normal processing pyramid. Design: `_dev/plan/roster-campaign.md`.
Runner: `campaign_roster.py` + `campaign_lib.py`. Ends at roster/rejected only
(no report/deep/curation). Human gates are not part of the loop; resume via
`state.json` after external sonnet verdict batches. Do not conflate with daily
`/veins` processing.
```

- [ ] **Step 1: Edit SKILL.md**
- [ ] **Step 2: TODO.md one-liner Active P1**

---

### Task 12: End-to-end campaign execution (agent session, not a code commit)

This task is **operations** after Tasks 1–11 land.

- [ ] **Step 1:** `python3 campaign_roster.py init`
- [ ] **Step 2:** Loop `run` → spawn sonnet audition workers for each batch (prompt template + transcript paths) → `apply-wave` → `run` until exit 0
- [ ] **Step 3:** Confirm Phase1 inventory drained
- [ ] **Step 4:** Confirm inject + Phase2 until dry/cap
- [ ] **Step 5:** Read REPORT.md; verify no wiki writes (`find` wiki mtime or git status on vault if tracked — vault is gitignored; check log.md mtime instead)
- [ ] **Step 6:** Append `_dev/decisions.md` with run_id, final counts, stop_reason, constants used
- [ ] **Step 7:** Update `_dev/STATUS.md` snapshot counts

**Worker dispatch default:** grok-4.7 or sonnet per owner "delegation default: grok" for CLI workers; for Claude Code Agent tool sonnet is correct for wide audition. Pin model explicitly. `max-turns` high enough for 12 transcripts.

---

## Spec coverage checklist (self-review)

| Spec requirement | Task |
|------------------|------|
| Phase 0 scaffold + constants + snapshot | 1–3 |
| Phase 1 drain candidate+hold, full rubric | 4–5, 9, 12 |
| Serial then Phase 2 | 9 |
| No human gate; resume e2e | 9 |
| Endpoint roster only | 9–10, SKILL |
| S1/S2/S3 inject | 6–7 |
| Expand until dry + safety caps | 1, 8–9 |
| Single-writer apply | 5 |
| hop 1 only | 7–8 |
| No popularity in judge | prompt template Task 4 |
| x-pulse read-only | 6 |
| REPORT Japanese | 10 |
| Regression on start roster | 5, 10 |

## Placeholder scan

No TBD/TODO left in tasks. Live sonnet cost is operational Task 12, not an open design hole.

## Type consistency

- `run_id: str`, wave numbers int 1-based on disk (`wave-001`), `state.wave` tracks last completed apply wave.
- Stats keys: `judged_count`, `new_roster_count`, `net_new_enqueued`, `new_roster_ids` used by dry logic and expand.

---

## Execution handoff

Plan complete and saved to:

- `agent-harness/_dev/archive/superpowers/plans/2026-07-31-veins-roster-campaign.md`
- Design: `agent-harness/skills/veins/_dev/plan/roster-campaign.md`

Two execution options:

1. **Subagent-Driven (recommended)** — fresh subagent per task, review between tasks  
2. **Inline Execution** — this session runs tasks with checkpoints  

Which approach?

---

## Closeout (2026-08-01)

e2e run `roster-20260731T101949Z` finished.

- stop_reason: `max_auditions_p2` (auditions_p2=2499, roster=953)
- dry_flags: [false, false]
- roster 96 → 953 (+857); rejected 215 → 4483; parked 14 → 689
- wave-3 apply: judged 562, pass 213, reject 343, hold 6
- REPORT: `~/.claude/veins-lib/campaign/roster-20260731T101949Z/REPORT.md`
- decisions: veins `_dev/decisions.md` entry 2026-08-01
- deliberately unrun: report / deep / curation
