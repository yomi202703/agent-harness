# veins quality tier + daily pick Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Layer roster channels into `core` / `watch` / `noise` from one-transcript origin judgment, then emit ≤N (default 3) uningested videos per day so the owner knows what to watch without scanning 953 channels.

**Architecture:** Pure `quality_lib` for tier mapping and ranking; `channel_quality` table beside `channels` (status unchanged); batch LLM judges write JSON only; single-writer `quality_apply.py`; deterministic `daily_pick.py` writes `veins-lib/daily/`. Campaign transcripts reused when present. No popularity in judge inputs. No permanent reject from quality.

**Tech Stack:** Python 3 stdlib + existing `skills/veins/db.py`, pytest under `skills/veins/_dev/tests/`, optional external grok-4.7 for judge batches (same pattern as campaign audition).

**Spec:** `_dev/archive/superpowers/specs/2026-08-02-veins-quality-tier-daily-pick-design.md`

## Global Constraints

- Never pass `popularity_display` (or subscriber/view text) into quality judge prompts.
- Never change `channels.status` in quality apply (roster stays roster).
- Never auto-reject from origin=`curation` / `derivative`.
- `DAILY_N` default 3; overridable by CLI flag.
- Judge model pin for v1 batch runners: `grok-4.7` (same as campaign); tests do not call the network.
- Runtime under `~/.claude/veins-lib/` stays gitignored.
- Model-facing rubric English; owner-facing daily md Japanese.
- TDD: failing test before implementation in each code task.

## File map

| Path | Responsibility |
|------|----------------|
| `skills/veins/quality_lib.py` | Pure: tier map, eligible pool, rank, watermark I/O, md render |
| `skills/veins/db.py` | Schema `channel_quality` + upsert/read helpers |
| `skills/veins/quality_apply.py` | Single-writer apply from verdict JSON list |
| `skills/veins/quality_prep.py` | Build batch targets + resolve transcript paths (campaign cache first) |
| `skills/veins/_dev/quality-rubric.md` | Origin + density rubric for LLM judges |
| `skills/veins/daily_pick.py` | CLI: rank core → write daily json/md + watermark |
| `skills/veins/_dev/tests/test_quality_lib.py` | Pure function tests |
| `skills/veins/_dev/tests/test_quality_apply.py` | Apply + schema tests (temp db) |
| `skills/veins/_dev/tests/test_daily_pick.py` | Ranking + artifact tests (temp dirs) |
| `skills/veins/SKILL.md` | Document quality pass + daily pick |

Out of v1 plan (spec §10): hub filter, Discord daily chunk, multi-video rejudge, preference learning.

---

### Task 1: `quality_lib` tier map (pure)

**Files:**
- Create: `skills/veins/quality_lib.py`
- Test: `skills/veins/_dev/tests/test_quality_lib.py`

**Interfaces:**
- Produces:
  - `ORIGIN_VALUES = frozenset({"primary", "derivative", "curation", "unclear"})`
  - `DENSITY_VALUES = frozenset({"high", "mid", "low"})`
  - `TIER_VALUES = frozenset({"core", "watch", "noise"})`
  - `def map_tier(origin: str | None, mechanism_density: str | None, *, has_transcript: bool) -> str`
  - `DAILY_N_DEFAULT = 3`

- [ ] **Step 1: Write failing tests for tier map**

```python
# skills/veins/_dev/tests/test_quality_lib.py
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import quality_lib as ql

def test_map_tier_primary_high_is_core():
    assert ql.map_tier("primary", "high", has_transcript=True) == "core"

def test_map_tier_primary_mid_or_low_is_watch():
    assert ql.map_tier("primary", "mid", has_transcript=True) == "watch"
    assert ql.map_tier("primary", "low", has_transcript=True) == "watch"

def test_map_tier_unclear_is_watch():
    assert ql.map_tier("unclear", "high", has_transcript=True) == "watch"

def test_map_tier_derivative_or_curation_is_noise():
    assert ql.map_tier("derivative", "high", has_transcript=True) == "noise"
    assert ql.map_tier("curation", "low", has_transcript=True) == "noise"

def test_map_tier_no_transcript_is_watch():
    assert ql.map_tier("primary", "high", has_transcript=False) == "watch"

def test_map_tier_unknown_origin_is_watch():
    assert ql.map_tier("bogus", "high", has_transcript=True) == "watch"
```

- [ ] **Step 2: Run tests — expect fail (import or missing map_tier)**

```bash
cd skills/veins && python3 -m pytest _dev/tests/test_quality_lib.py -v
```

Expected: FAIL (module or function missing)

- [ ] **Step 3: Implement `quality_lib.map_tier`**

```python
# skills/veins/quality_lib.py
from __future__ import annotations

ORIGIN_VALUES = frozenset({"primary", "derivative", "curation", "unclear"})
DENSITY_VALUES = frozenset({"high", "mid", "low"})
TIER_VALUES = frozenset({"core", "watch", "noise"})
DAILY_N_DEFAULT = 3

def map_tier(
    origin: str | None,
    mechanism_density: str | None,
    *,
    has_transcript: bool,
) -> str:
    if not has_transcript:
        return "watch"
    o = (origin or "").strip().lower()
    d = (mechanism_density or "").strip().lower()
    if o not in ORIGIN_VALUES:
        return "watch"
    if o in ("derivative", "curation"):
        return "noise"
    if o == "unclear":
        return "watch"
    # primary
    if d == "high":
        return "core"
    return "watch"
```

- [ ] **Step 4: Run tests — expect pass**

```bash
cd skills/veins && python3 -m pytest _dev/tests/test_quality_lib.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/veins/quality_lib.py skills/veins/_dev/tests/test_quality_lib.py
git commit -m "feat(veins): pure map_tier for quality core/watch/noise"
```

---

### Task 2: `channel_quality` schema + db helpers

**Files:**
- Modify: `skills/veins/db.py` (`SCHEMA`, `init_db` path)
- Test: `skills/veins/_dev/tests/test_channel_quality_db.py`

**Interfaces:**
- Consumes: existing `connect`, `init_db`
- Produces:
  - table `channel_quality` as in spec §7.1
  - `def upsert_channel_quality(conn, channel_id, *, tier, origin, origin_why, mechanism_density, evidence_video_id, judged_at, judge_model, raw_json=None) -> None`
  - `def get_channel_quality(conn, channel_id) -> sqlite3.Row | None`
  - `def channel_ids_with_tier(conn, tier: str) -> list[str]`

- [ ] **Step 1: Write failing tests on temp db**

```python
# skills/veins/_dev/tests/test_channel_quality_db.py
import os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import db

def _conn(tmp):
    path = os.path.join(tmp, "t.db")
    c = db.connect(path)
    db.init_db(c)
    return c

def test_channel_quality_roundtrip(tmp_path):
    conn = _conn(str(tmp_path))
    conn.execute(
        "INSERT INTO channels(channel_id, status) VALUES (?, ?)",
        ("UC_test", "roster"),
    )
    conn.commit()
    db.upsert_channel_quality(
        conn,
        "UC_test",
        tier="core",
        origin="primary",
        origin_why="own procedure",
        mechanism_density="high",
        evidence_video_id="vid1",
        judged_at="2026-08-02T00:00:00+00:00",
        judge_model="test",
        raw_json='{"ok":true}',
    )
    row = db.get_channel_quality(conn, "UC_test")
    assert row["tier"] == "core"
    assert row["origin"] == "primary"
    assert "UC_test" in db.channel_ids_with_tier(conn, "core")
    conn.close()

def test_upsert_channel_quality_does_not_change_status(tmp_path):
    conn = _conn(str(tmp_path))
    conn.execute(
        "INSERT INTO channels(channel_id, status) VALUES (?, ?)",
        ("UC_x", "roster"),
    )
    conn.commit()
    db.upsert_channel_quality(
        conn, "UC_x", tier="noise", origin="curation", origin_why="news",
        mechanism_density="low", evidence_video_id=None,
        judged_at="2026-08-02T00:00:00+00:00", judge_model="test",
    )
    st = conn.execute(
        "SELECT status FROM channels WHERE channel_id=?", ("UC_x",)
    ).fetchone()[0]
    assert st == "roster"
    conn.close()
```

- [ ] **Step 2: Run — expect fail**

```bash
cd skills/veins && python3 -m pytest _dev/tests/test_channel_quality_db.py -v
```

- [ ] **Step 3: Extend `db.py`**

Append to `SCHEMA` (after `visited` table):

```sql
CREATE TABLE IF NOT EXISTS channel_quality (
    channel_id          TEXT PRIMARY KEY,
    tier                TEXT NOT NULL CHECK (tier IN ('core','watch','noise')),
    origin              TEXT NOT NULL CHECK (origin IN ('primary','derivative','curation','unclear')),
    origin_why          TEXT,
    mechanism_density   TEXT NOT NULL CHECK (mechanism_density IN ('high','mid','low')),
    evidence_video_id   TEXT,
    judged_at           TEXT,
    judge_model         TEXT,
    raw_json            TEXT
);
CREATE INDEX IF NOT EXISTS idx_channel_quality_tier ON channel_quality(tier);
```

Implement helpers:

```python
def upsert_channel_quality(conn, channel_id, *, tier, origin, origin_why,
                           mechanism_density, evidence_video_id, judged_at,
                           judge_model, raw_json=None):
    conn.execute(
        """INSERT INTO channel_quality(
             channel_id, tier, origin, origin_why, mechanism_density,
             evidence_video_id, judged_at, judge_model, raw_json)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(channel_id) DO UPDATE SET
             tier=excluded.tier,
             origin=excluded.origin,
             origin_why=excluded.origin_why,
             mechanism_density=excluded.mechanism_density,
             evidence_video_id=excluded.evidence_video_id,
             judged_at=excluded.judged_at,
             judge_model=excluded.judge_model,
             raw_json=excluded.raw_json
        """,
        (channel_id, tier, origin, origin_why, mechanism_density,
         evidence_video_id, judged_at, judge_model, raw_json),
    )
    conn.commit()

def get_channel_quality(conn, channel_id):
    return conn.execute(
        "SELECT * FROM channel_quality WHERE channel_id=?", (channel_id,)
    ).fetchone()

def channel_ids_with_tier(conn, tier: str) -> list[str]:
    return [
        r["channel_id"]
        for r in conn.execute(
            "SELECT channel_id FROM channel_quality WHERE tier=? ORDER BY channel_id",
            (tier,),
        )
    ]
```

Ensure `init_db` executes full `SCHEMA` (existing pattern) so new table appears on connect+init.

- [ ] **Step 4: Run tests — pass**

```bash
cd skills/veins && python3 -m pytest _dev/tests/test_channel_quality_db.py -v
```

- [ ] **Step 5: Commit**

```bash
git add skills/veins/db.py skills/veins/_dev/tests/test_channel_quality_db.py
git commit -m "feat(veins): channel_quality table and upsert helpers"
```

---

### Task 3: `quality_apply.py` single writer

**Files:**
- Create: `skills/veins/quality_apply.py`
- Test: `skills/veins/_dev/tests/test_quality_apply.py`

**Interfaces:**
- Consumes: `quality_lib.map_tier`, `db.upsert_channel_quality`
- Produces:
  - `def normalize_verdict(item: dict) -> dict` — fills tier from origin/density/has_transcript
  - `def apply_quality_verdicts(path: str | Path, *, judge_model: str = "unknown") -> dict` returns counts `{core, watch, noise, errors}`
  - CLI: `python3 quality_apply.py path/to/verdicts.json`

Verdict item shape (judge output):

```json
{
  "channel_id": "UC...",
  "origin": "primary",
  "origin_why": "...",
  "mechanism_density": "high",
  "evidence_video_id": "vid",
  "has_transcript": true
}
```

- [ ] **Step 1: Failing tests**

```python
# skills/veins/_dev/tests/test_quality_apply.py
import json, os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import db
import quality_apply as qa

def test_normalize_sets_tier():
    out = qa.normalize_verdict({
        "channel_id": "UC1",
        "origin": "primary",
        "mechanism_density": "high",
        "has_transcript": True,
    })
    assert out["tier"] == "core"

def test_apply_writes_quality_not_status(tmp_path):
    db_path = tmp_path / "v.db"
    # point db module at temp by monkeypatching DB_PATH if needed:
    # tests should pass db_path into apply if supported
    conn = db.connect(str(db_path))
    db.init_db(conn)
    conn.execute(
        "INSERT INTO channels(channel_id,status) VALUES ('UC1','roster')"
    )
    conn.commit()
    conn.close()
    payload = [{
        "channel_id": "UC1",
        "origin": "curation",
        "origin_why": "news roundup",
        "mechanism_density": "low",
        "has_transcript": True,
        "evidence_video_id": "v1",
    }]
    p = tmp_path / "v.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    stats = qa.apply_quality_verdicts(p, judge_model="test", db_path=str(db_path))
    assert stats["noise"] == 1
    conn = db.connect(str(db_path))
    assert conn.execute(
        "SELECT status FROM channels WHERE channel_id='UC1'"
    ).fetchone()[0] == "roster"
    assert conn.execute(
        "SELECT tier FROM channel_quality WHERE channel_id='UC1'"
    ).fetchone()[0] == "noise"
    conn.close()
```

- [ ] **Step 2: Run — fail**

```bash
cd skills/veins && python3 -m pytest _dev/tests/test_quality_apply.py -v
```

- [ ] **Step 3: Implement `quality_apply.py`**

Key logic:

```python
def normalize_verdict(item: dict) -> dict:
    has_tx = bool(item.get("has_transcript", True))
    origin = item.get("origin") or "unclear"
    dens = item.get("mechanism_density") or "low"
    tier = map_tier(origin, dens, has_transcript=has_tx)
    return {**item, "origin": origin, "mechanism_density": dens, "tier": tier,
            "has_transcript": has_tx}

def apply_quality_verdicts(path, *, judge_model="unknown", db_path=None):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit("verdicts must be a JSON array")
    conn = db.connect(db_path) if db_path else db.connect()
    db.init_db(conn)
    counts = {"core": 0, "watch": 0, "noise": 0, "errors": 0}
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    try:
        for raw in data:
            try:
                v = normalize_verdict(raw)
                cid = v["channel_id"]
                db.upsert_channel_quality(
                    conn, cid,
                    tier=v["tier"], origin=v["origin"],
                    origin_why=v.get("origin_why") or "",
                    mechanism_density=v["mechanism_density"],
                    evidence_video_id=v.get("evidence_video_id"),
                    judged_at=now, judge_model=judge_model,
                    raw_json=json.dumps(raw, ensure_ascii=False),
                )
                counts[v["tier"]] += 1
            except Exception:
                counts["errors"] += 1
    finally:
        conn.close()
    return counts
```

Wire `db.connect` / `upsert` to accept optional `db_path` if not already (Task 2 helpers already take `conn`; apply opens conn with `db.connect(db_path)` — extend `connect` to accept path, already does).

If `upsert_channel_quality` always `commit`s, fine for tests.

- [ ] **Step 4: Tests pass**

- [ ] **Step 5: Commit**

```bash
git commit -m "feat(veins): quality_apply single-writer into channel_quality"
```

---

### Task 4: Quality rubric + prep (transcript resolve + batches)

**Files:**
- Create: `skills/veins/_dev/quality-rubric.md`
- Create: `skills/veins/quality_prep.py`
- Test: `skills/veins/_dev/tests/test_quality_prep.py`

**Interfaces:**
- Produces:
  - `def find_transcript(channel_id, video_id, *, campaign_root=None, lib_root=None) -> Path | None`
  - `def list_roster_targets(conn) -> list[dict]` each `{channel_id, name, handle, video_id}`
  - `def build_batches(targets, *, batch_size=12) -> list[list[dict]]`
  - CLI: `python3 quality_prep.py --out-dir DIR [--run-id roster-...] [--limit N]`

Search order for transcript file (implement exactly):

1. `~/.claude/veins-lib/campaign/<run-id>/wave-*/transcripts/tx-<channel_id>.txt` if exists and non-empty
2. Any `wave-*/transcripts/*<video_id>*` under campaign run if run-id given
3. `None` → prep marks `has_transcript=false` (still emit target for watch-without-judge or auto watch)

For missing transcript, prep may write a stub verdict row `{origin: unclear, mechanism_density: low, has_transcript: false}` into `DIR/auto-no-tx.json` for apply without LLM.

- [ ] **Step 1: Test `find_transcript` with temp tree**

```python
def test_find_transcript_prefers_channel_file(tmp_path):
    camp = tmp_path / "campaign" / "run1" / "wave-001" / "transcripts"
    camp.mkdir(parents=True)
    f = camp / "tx-UC1.txt"
    f.write_text("hello", encoding="utf-8")
    p = qp.find_transcript(
        "UC1", "vid",
        campaign_roots=[tmp_path / "campaign" / "run1"],
    )
    assert p is not None and p.read_text() == "hello"
```

- [ ] **Step 2: Implement rubric (English) covering origin primary/derivative/curation/unclear, density high/mid/low, ban popularity, ban reject, output JSON keys matching apply**

- [ ] **Step 3: Implement prep CLI writing `DIR/batches/batch-NN.json` + `batch-NN.prompt.md` listing channel_id, path to transcript, rubric pointer**

Prompt must include: "Do not use subscriber counts or popularity. Do not emit reject status. Output JSON array only."

- [ ] **Step 4: Tests pass + commit**

```bash
git commit -m "feat(veins): quality-rubric and quality_prep batch builder"
```

---

### Task 5: `daily_pick` ranking + artifacts

**Files:**
- Modify: `skills/veins/quality_lib.py` (add rank + render)
- Create: `skills/veins/daily_pick.py`
- Test: `skills/veins/_dev/tests/test_daily_pick.py`

**Interfaces:**
- Produces:
  - `def rank_daily_candidates(rows: list[dict], *, n: int, watermark: set[str], ingested: set[str]) -> list[dict]`
  - `def render_daily_md(date: str, picks: list[dict], *, core_pool_size: int) -> str`
  - `def load_watermark(path) -> dict` / `def save_watermark(path, data)`
  - CLI: `python3 daily_pick.py [--n 3] [--date YYYY-MM-DD] [--lib DIR]`

Candidate row shape from SQL join:

```python
{
  "channel_id": str,
  "name": str | None,
  "handle": str | None,
  "video_id": str,          # chosen id
  "source": "latest" | "representative",
  "latest_upload_date": str | None,
  "title": str | None,      # optional
}
```

Ranking rules (spec §6.5):

1. Drop if `video_id in ingested` or `video_id in watermark`
2. Prefer `source == "latest"` before `representative` (sort key)
3. Then `latest_upload_date` desc (empty string last)
4. Then `channel_id` asc
5. Take first `n`

`pick_why` v1 (no LLM): Japanese template  
`core · 未ingest · {source} · {latest_upload_date or '日付不明'}`

- [ ] **Step 1: Pure rank tests**

```python
def test_rank_skips_ingested_and_watermark():
    rows = [
        {"channel_id": "A", "video_id": "v1", "source": "latest",
         "latest_upload_date": "2026-08-01", "name": "A"},
        {"channel_id": "B", "video_id": "v2", "source": "latest",
         "latest_upload_date": "2026-08-02", "name": "B"},
    ]
    picks = ql.rank_daily_candidates(
        rows, n=3, watermark={"v2"}, ingested={"v1"},
    )
    assert picks == []

def test_rank_prefers_newer_latest():
    rows = [
        {"channel_id": "A", "video_id": "v1", "source": "latest",
         "latest_upload_date": "2026-07-01", "name": "A"},
        {"channel_id": "B", "video_id": "v2", "source": "latest",
         "latest_upload_date": "2026-08-01", "name": "B"},
    ]
    picks = ql.rank_daily_candidates(rows, n=1, watermark=set(), ingested=set())
    assert picks[0]["video_id"] == "v2"
```

- [ ] **Step 2: Implement rank + md render**

```python
def render_daily_md(date, picks, *, core_pool_size):
    lines = [
        f"# veins daily pick {date}",
        f"{len(picks)} 本 / core pool size {core_pool_size}",
        "",
    ]
    for i, p in enumerate(picks, 1):
        title = p.get("title") or p["video_id"]
        ch = p.get("name") or p["channel_id"]
        lines.append(f"{i}. {title}")
        lines.append(f"   {ch} · {p.get('pick_why') or ''}")
        lines.append(f"   video: {p['video_id']}")
        lines.append("")
    lines.append("運用: 見るだけでも可。deep は対話 /veins の select gate。")
    return "\n".join(lines) + "\n"
```

- [ ] **Step 3: CLI `daily_pick.py`**

```
structure
connect db, init_db
core_ids = channel_ids_with_tier(conn, "core")
for each core channel join channels row:
  if latest_video_id: candidate source=latest
  elif representative_video_id: source=representative
ingested = all video_id from ingests
watermark = load ~/.claude/veins-lib/daily/watermark.json
picks = rank...
for each pick set pick_why template
write daily/DATE.json and DATE.md
update watermark with shown_at ISO
print path
```

- [ ] **Step 4: Tests pass + commit**

```bash
git commit -m "feat(veins): daily_pick N videos from core tier"
```

---

### Task 6: SKILL.md + smoke checklist (no full 953 judge in CI)

**Files:**
- Modify: `skills/veins/SKILL.md`
- Optional: `_dev/TODO.md` Active line for "run quality pass on roster"

- [ ] **Step 1: Document in SKILL.md**

Add under pipeline / files:

```
Quality tier (v1): quality_prep → external judge batches → quality_apply
  → channel_quality.tier core|watch|noise (status unchanged).
Daily pick: python3 daily_pick.py [--n 3] → veins-lib/daily/YYYY-MM-DD.md
```

- [ ] **Step 2: Manual smoke (operator, not CI)**

```bash
cd skills/veins
# tiny apply
python3 -c "import json; json.dump([{...}], open('/tmp/q.json','w'))"
python3 quality_apply.py /tmp/q.json
python3 daily_pick.py --n 3
```

- [ ] **Step 3: Commit SKILL**

```bash
git commit -m "docs(veins): document quality tier and daily pick"
```

---

### Task 7: Operator runbook for full roster pass (doc only in plan; execute later)

Not automated code — steps the session owner runs after Tasks 1–6:

1. `python3 quality_prep.py --out-dir ~/.claude/veins-lib/quality/run-YYYYMMDD --limit 0` (0=all roster)
2. Dispatch grok batches per `batch-*.prompt.md` (parallel 2–4; write `verdicts/batch-NN.json`)
3. Merge: `python3 -c "import json,glob; ..."` or small `quality_apply` on each file
4. `python3 quality_apply.py merged.json --judge-model grok-4.7`
5. `python3 daily_pick.py --n 3`
6. Open `~/.claude/veins-lib/daily/$(date +%F).md`

Acceptance from spec §12 checked by:

```bash
sqlite3 ~/.claude/veins-lib/veins.db "select tier,count(*) from channel_quality group by 1"
# reject count unchanged:
sqlite3 ~/.claude/veins-lib/veins.db "select count(*) from channels where status='rejected'"
```

---

## Self-review (plan vs spec)

| Spec requirement | Task |
|------------------|------|
| channel_quality table | T2 |
| origin + density + tier map | T1, T3 |
| no status change / no reject | T2 test, T3 test |
| one transcript, campaign reuse | T4 |
| quality rubric English | T4 |
| batch judge write-only + apply | T3, T4, T7 |
| daily N videos from core | T5 |
| watermark + daily md/json | T5 |
| no popularity in prompts | T4 rubric + global constraints |
| SKILL docs | T6 |
| v1.1 hub/discord/delta | explicitly out |

Placeholder scan: none intentional.  
Type consistency: `map_tier` / `upsert_channel_quality` / `rank_daily_candidates` names stable across tasks.

---

## Execution handoff

Plan complete and saved to `_dev/archive/superpowers/plans/2026-08-02-veins-quality-tier-daily-pick.md`.

**Two execution options:**

1. **Subagent-Driven (recommended)** — fresh subagent per task, review between tasks  
2. **Inline Execution** — this session, executing-plans with checkpoints  

Which approach?
