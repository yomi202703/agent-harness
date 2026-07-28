# x-pulse Implementation Plan

> **For agentic workers:** execute task-by-task with TDD. Checkbox tracking optional when running inline.

**Goal:** Ship `skills/x-pulse` as an X-only themed digest skill: grok acquire protocol + Python classify/merge, gh-pulse/hn-pulse philosophy.

**Architecture:** `fetch.py` owns state, floor, new/riser classification, feed.json. `render.py` owns notes fold, count conservation, supersede. `acquire_prompt.md` is the grok worker contract. No X API.

**Tech Stack:** Python 3, pytest, JSON files under `~/research/x-pulse/`.

## Global Constraints

- X only; never X API (now or later)
- state keys exactly `{watermark, posts}`
- no consult/targets
- no unmeasured-constant fiction: floor and JUMP are provisional and must be labeled in decisions
- identity key is `post_id` everywhere (notes use `post_id`, not `id`)
- URL-less posts never enter feed

## Files

| Path | Role |
|------|------|
| `skills/x-pulse/SKILL.md` | Run steps for the reading agent |
| `skills/x-pulse/scripts/fetch.py` | run --posts, state, classify |
| `skills/x-pulse/scripts/render.py` | merge notes → dated md |
| `skills/x-pulse/scripts/acquire_prompt.md` | grok worker protocol |
| `skills/x-pulse/_dev/decisions.md` | append-only constants ledger |
| `skills/x-pulse/_dev/tests/test_x_pulse.py` | unit + fixture e2e |
| `skills/x-pulse/_dev/fixtures/posts.json` | sample acquired posts |
| `registry.toml` | `[skills.x-pulse]` targets = ["codex"] (install for grok; claude via right-research tree) |

## Tasks

### Task 1: state + classify (TDD)

- Test load_state refuses extra keys
- Test classify_post new → quiet → riser on likes JUMP_FACTOR
- Test floor drops low-likes posts from pool
- Test URL-less rejected
- Implement `fetch.py` to pass

### Task 2: render + merge (TDD)

- Test conservation with unclustered tail
- Test unknown post_id hard error
- Test same-day different feed supersede
- Implement `render.py` to pass

### Task 3: run CLI + fixture e2e

- `fetch.py run --posts fixture` writes feed+state under tmp home
- second run quiet-suppresses
- merge produces dated md

### Task 4: docs + registry

- SKILL.md, acquire_prompt.md, decisions.md, registry entry

### Task 5: verify

- pytest green
- fixture full path once more
