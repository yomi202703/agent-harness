# veins quality tier + daily pick

Date: 2026-08-02  
Status: design approved (owner OK in session)  
Skill: veins  
Related: roster campaign closeout 2026-08-01; audition-rubric domain+mechanism only

## 1. Problem

After the roster exhaustive campaign, `veins.db` holds ~953 roster channels. Existing audition only asks domain + mechanism on one representative transcript. It does not ask whether the channel is original, a curator, or a kotatsu-style rehash of others. The owner can watch only a few YouTube videos per day and cannot see which few maximize knowledge gain. Preference learning is out of scope for v1.

## 2. Success condition

On a given day, the system can emit at most **N videos** (default **3**) such that:

- watching those N is a high-ROI use of the owner's daily attention budget;
- the pick is explainable in one Japanese line per video (`pick_why`);
- the parent channel set is layerable so noise does not dominate the pool.

Roster row count need not shrink. Permanent `reject` is not the tool for this.

## 3. Non-goals

- Personal preference model, click/read tracking, or ranking-by-taste profile.
- Popularity (subscribers, views, likes) as a quality or ordering signal.
- Auto `reject` for curation/kotatsu (would fight reject-is-permanent + single-video error).
- Auto report / deep / curation on the pick (pick is "watch candidates"; ingest stays main-select).
- Multi-video evidence per channel in v1 (that is v1.1+).

## 4. Decisions fixed in brainstorming

| Item | Choice |
|------|--------|
| Channel handling | **B** tiers: `core` / `watch` / `noise` (orthogonal to `status`) |
| Daily unit | **Video**, not channel |
| Daily N | default 3 (constant, overridable) |
| Origin evidence | **One** representative transcript |
| Preference analysis | Not in v1 |
| Approach | Two-phase: channel tier pass, then daily video pick |

## 5. Architecture

```
structure
Phase A  channel quality (batch, once or re-run)
  roster channels
    │ evidence: 1 transcript (prefer campaign cache)
    ▼ LLM judge: origin + mechanism_density
    ▼ deterministic map → tier
    ▼ write channel_quality (or columns)  status stays roster

Phase B  daily video pick
  pool ⊂ core × (latest uningested | representative)
    │ exclude watched watermark / already ingested
    ▼ sort: uningested first, then recency (delta LLM optional v1.1)
    ▼ top N
    ▼ daily/YYYY-MM-DD.{json,md}  (+ optional Discord one chunk)
```

### 5.1 Relationship to existing gates

- `status=roster` still means "passed domain+mechanism once" and may remain an expand hub candidate until a later heartbeat change.
- Tier only affects: (1) daily pick pool, (2) later optional hub filter (v1.1).
- `noise` is still `status=roster`; it is excluded from the daily pool and (v1.1) from hub expand if owner enables that.

### 5.2 Popularity line

Judges and scorers must not receive `popularity_display` or any subscriber/view field. Same line as audition-rubric and campaign floor (floor is inventory-only, not quality).

## 6. Metrics and tier rules

### 6.1 Channel judgment fields (Phase A)

| Field | Values | Meaning |
|-------|--------|---------|
| `origin` | `primary` \| `derivative` \| `curation` \| `unclear` | First-party claim vs rehash vs link-farm |
| `origin_why` | short text | Grounded in transcript behavior |
| `mechanism_density` | `high` \| `mid` \| `low` | Same spirit as gate 2 concentration |
| `tier` | `core` \| `watch` \| `noise` | Derived, not free-form |

### 6.2 Origin rubric (v1, one transcript)

- **primary**: speaker states their own design, experiment, failure, numbers, or procedure in enough detail to treat as first-party.
- **derivative** (kotatsu-leaning): mostly summary of others' launches/posts; little or no own mechanism.
- **curation**: news roundup, link list, "today in AI" collage as the main product.
- **unclear**: one video cannot decide → **watch**, never permanent punish.

### 6.3 Deterministic tier map

```
structure
primary + high     → core
primary + mid      → watch
primary + low      → watch
unclear            → watch
derivative         → noise
curation           → noise
no transcript      → watch   (missing evidence ≠ bad evidence)
```

### 6.4 Daily video fields (Phase B)

| Field | Meaning |
|-------|---------|
| `video_id` | pick |
| `channel_id` | parent (must be core in v1) |
| `pick_rank` | 1..N |
| `pick_why` | one Japanese line for the owner |
| `delta_hint` | optional; wiki gap note (v1.1 if costly) |

### 6.5 Daily ranking (v1)

```
structure
eligible =
  channels.tier = core
  AND latest_video_id (or representative_video_id) present
  AND video not in ingests
  AND video not in daily watermark

order =
  1. prefer latest_video_id over representative fallback
  2. latest_upload_date desc (nulls last)
  3. stable channel_id

take N (default 3)
```

Optional v1.1: LLM `delta_hint` against thickest wiki concepts to break ties toward sparse concepts.

## 7. Data model

### 7.1 Preferred: table `channel_quality`

Keeps `upsert_channel` / audition apply paths clean.

```
structure
channel_quality
  channel_id          TEXT PK  → channels.channel_id
  tier                TEXT NOT NULL   -- core|watch|noise
  origin              TEXT NOT NULL
  origin_why          TEXT
  mechanism_density   TEXT NOT NULL
  evidence_video_id   TEXT
  judged_at           TEXT ISO
  judge_model         TEXT
  raw_json            TEXT optional full judge blob
```

### 7.2 Daily artifacts (gitignored under veins-lib)

- `~/.claude/veins-lib/daily/YYYY-MM-DD.json` — machine pick
- `~/.claude/veins-lib/daily/YYYY-MM-DD.md` — owner Japanese surface
- `~/.claude/veins-lib/daily/watermark.json` — `{video_id: shown_at}` cap growth with prune

### 7.3 Transcript reuse

Phase A should prefer, in order:

1. Campaign wave transcript for the same `representative_video_id` if present under `veins-lib/campaign/.../transcripts/`
2. Existing local fetch cache if any
3. Fresh `fetch_transcripts` / `video.py` for missing only

Do not re-bill YouTube for videos already on disk.

## 8. Pipeline components (implementation sketch)

| Piece | Role |
|-------|------|
| `_dev/quality-rubric.md` | origin + density rubric for the judge (English, model-facing) |
| `quality_judge` batches | external grok or sonnet: read transcript → JSON fields; no apply |
| `quality_apply.py` | single writer into `channel_quality` |
| `daily_pick.py` | deterministic rank + write daily md/json + watermark |
| optional `report_discord` hook | one short chunk of today's N (not full 18-chunk wiki digest) |

Batch shape mirrors campaign audition: workers write verdict files; main applies once.

## 9. Owner surface (daily md)

Japanese, short:

```
structure
# veins daily pick YYYY-MM-DD
N 本 / core pool size P

1. title or video_id
   channel · pick_why
2. ...
3. ...

運用: 見るだけでも可。deep は対話 /veins の select gate。
```

## 10. Phased delivery

### v1 (this design)

1. Schema `channel_quality` + apply path  
2. Quality rubric + batch judge over roster (reuse tx)  
3. `daily_pick.py` N=3  
4. Owner md surface  

### v1.1 (explicitly later)

- Hub expand restricted to `core` (+ optional `watch`)  
- Discord daily pick chunk on heartbeat  
- LLM delta against wiki gaps  
- Optional 2–3 video re-judge for `watch` only  

### Out of design

- Preference learning  
- Auto-reject noise  

## 11. Risks and mitigations

| Risk | Mitigation |
|------|------------|
| One-video mis-tier (primary day on a curation channel) | `unclear`→watch; never reject; re-judge command later |
| Core still huge | Daily N cap is the attention gate; core can be large |
| Cost of re-fetch | Hard preference for campaign transcript cache |
| Judge invents origin without evidence | Rubric: quote behavior from transcript; no name/popularity |

## 12. Acceptance

- After Phase A, every roster channel has a tier (or explicit skip log).  
- `daily_pick.py` produces ≤N videos, all from `core`, none already ingested.  
- Owner can open one md and know what to watch today without scanning 953 channels.  
- No path writes popularity into judge prompts (grep / review).  
- Reject ledger unchanged by quality apply.

## 13. Open constants (defaults)

| Constant | Default |
|----------|---------|
| `DAILY_N` | 3 |
| `JUDGE_MODEL` | grok-4.7 or sonnet (pin in plan) |
| Batch size | 12 channels (same as audition) |

Owner may raise/lower `DAILY_N` without redesign.
