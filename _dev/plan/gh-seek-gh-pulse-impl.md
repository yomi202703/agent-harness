# gh-seek / gh-pulse Implementation Plan

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Per the owner's global CLAUDE.md, every subagent dispatched for this plan MUST be pinned to model opus or sonnet, never a Fable agent.

Goal: Build two GitHub skills in `harness/agent-harness/skills/`: gh-seek (want-driven repo search with a shared safety-vet layer) and gh-pulse (scheduled GitHub discovery feed, zeitgeist successor), with every filter threshold measured against the real GitHub API before it is adopted.

Architecture: Phase 0 measures the API and A/B-tests candidate filters against a labelled benchmark; its output (reference/api-facts.md) is the only legitimate source of constants. Phase 1 builds the shared vet layer (metadata gate + 3-tier deep screen ported from harvest). Phase 2 builds gh-seek on top of it; Phase 3 builds gh-pulse, which imports the same vet layer by path.

Tech stack: Python 3 stdlib only (urllib, json, subprocess), matching hf/zeitgeist script style. Auth via `gh auth token`. Tests with pytest, kept under each skill's `_dev/tests/` (gitignored by house convention; run locally, not shipped).

Spec: `_dev/plan/gh-seek-gh-pulse-design.md` (owner-approved 2026-07-23).

## Global constraints

- OWNER DIRECTIVE (non-negotiable): the API-measurement and filter-A/B phase runs BEFORE any filter is implemented. No threshold constant may appear in vet.py or fetch.py that is not recorded, with the measurement that produced it, in `skills/gh-seek/reference/api-facts.md`.
- Never execute fetched repo code. Tarball inspection is read-only. `git clone` of a candidate repo is forbidden in every task; use tarball download only.
- Python 3 stdlib only; no pip installs into the repo.
- Token: `gh auth token` at runtime or `GITHUB_TOKEN` env. Never hardcode, never commit, never echo a token into a file.
- Model-facing docs (SKILL.md, reference/) in English. House style everywhere: no `**` bold, no em-dash (use hyphen, colon, or ──).
- Skill sources live in `skills/gh-seek/` and `skills/gh-pulse/`; each needs a `registry.toml` entry; runtime install is `python3 scripts/harnessctl.py --machine mac-main install` (this Mac is mac-main).
- Working dir for all commands: `~/harness/agent-harness`.
- Commits: message style `gh-seek: <what>`, ending with `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`. `_dev/` paths are gitignored; only `scripts/`, `reference/`, `SKILL.md`, `registry.toml` changes get committed.
- Vaults and outputs live outside the repo: gh-seek reports in `~/research/gh/<topic>/`, gh-pulse state and feeds in `~/research/gh-pulse/`.
- gh-pulse state is capped at three things: watermark, previous snapshot, target-repo ledger. No preference learning, no click tracking, no read-tracking.
- API etiquette: honor `X-RateLimit-Remaining`; sleep-and-retry once on 403/429 with `Retry-After`; a probe or sweep that still fails records the failure and exits non-zero rather than silently truncating.

---

## Phase 0: measure first (mandatory gate for everything below)

### Task 1: scaffold + probe harness

Files:
- Create: `skills/gh-seek/scripts/ghapi.py` (shared HTTP helper)
- Create: `skills/gh-seek/scripts/probe.py`
- Test: `skills/gh-seek/_dev/tests/test_probe.py`

Interfaces:
- Produces: `ghapi.get(path, accept=...) -> (status, headers, body)`, `ghapi.graphql(query, variables) -> dict`, `ghapi.token() -> str`. Every later script imports ghapi via `sys.path.insert(0, str(Path(__file__).parent))`.
- Produces: `probe.py run --out _dev/measure/probes.json` writes one JSON object per probe with raw numbers.

- [ ] Step 1: write the failing test for the pure helpers

```python
# skills/gh-seek/_dev/tests/test_probe.py
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import probe


def test_day_slices_cover_window_without_overlap():
    slices = probe.day_slices("2026-07-01", "2026-07-05")
    assert slices[0] == ("2026-07-01", "2026-07-01")
    assert slices[-1] == ("2026-07-05", "2026-07-05")
    assert len(slices) == 5


def test_jaccard():
    assert probe.jaccard({1, 2, 3}, {2, 3, 4}) == 0.5
    assert probe.jaccard(set(), set()) == 1.0
```

- [ ] Step 2: run the test, verify it fails with `ModuleNotFoundError` / `AttributeError`

Run: `python3 -m pytest skills/gh-seek/_dev/tests/test_probe.py -q`

- [ ] Step 3: implement `ghapi.py`

```python
#!/usr/bin/env python3
"""GitHub API access for gh-seek and gh-pulse. stdlib only.

Token comes from GITHUB_TOKEN or `gh auth token`, never from source.
Every caller gets rate-limit courtesy for free: one retry on 403/429
honoring Retry-After, and a hard error after that so no sweep silently
truncates."""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
_TOKEN = None


def token():
    global _TOKEN
    if _TOKEN is None:
        _TOKEN = os.environ.get("GITHUB_TOKEN") or subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True
        ).stdout.strip()
        if not _TOKEN:
            sys.exit("no GitHub token: set GITHUB_TOKEN or run `gh auth login`")
    return _TOKEN


def get(path, accept="application/vnd.github+json"):
    """Return (status, headers-dict, parsed-body). Raises on double failure."""
    url = path if path.startswith("http") else API + path
    for attempt in (1, 2):
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token()}",
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "gh-seek",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
                try:
                    parsed = json.loads(body)
                except ValueError:
                    parsed = body.decode("utf-8", "replace")
                return r.status, dict(r.headers), parsed
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and attempt == 1:
                wait = int(e.headers.get("Retry-After") or 60)
                time.sleep(min(wait, 120))
                continue
            body = e.read().decode("utf-8", "replace")
            return e.code, dict(e.headers), body


def graphql(query, variables=None):
    data = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(API + "/graphql", data=data, headers={
        "Authorization": f"Bearer {token()}",
        "User-Agent": "gh-seek",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())
```

- [ ] Step 4: implement `probe.py`

Probes, each an isolated function writing one keyed entry (a probe that throws records `{"error": ...}` and the run continues). All windows are parameters with defaults chosen at run time relative to today; nothing hardcodes a date older than 60 days.

```python
#!/usr/bin/env python3
"""Measure what the GitHub API actually provides.

Every number in reference/api-facts.md comes from a run of this file.
Nothing in vet.py or fetch.py may cite a number this file did not print."""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ghapi


def day_slices(start, end):
    s = dt.date.fromisoformat(start)
    e = dt.date.fromisoformat(end)
    out = []
    while s <= e:
        d = s.isoformat()
        out.append((d, d))
        s += dt.timedelta(days=1)
    return out


def jaccard(a, b):
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def search_ids(q, sort=None, pages=10):
    ids, total = [], None
    for page in range(1, pages + 1):
        qs = f"/search/repositories?q={q}&per_page=100&page={page}"
        if sort:
            qs += f"&sort={sort}&order=desc"
        status, hdr, body = ghapi.get(qs)
        if status != 200:
            return ids, total, {"status": status, "page": page, "body": str(body)[:200]}
        total = body["total_count"]
        items = body["items"]
        ids += [(i["id"], i["full_name"]) for i in items]
        if len(items) < 100:
            break
        time.sleep(2)  # search quota is per-minute; measured in probe_rate_limit
    return ids, total, None


def probe_rate_limit():
    _, _, body = ghapi.get("/rate_limit")
    return {k: v for k, v in body["resources"].items()
            if k in ("core", "search", "code_search", "graphql")}


def probe_saturation(window_start, window_end):
    q = f"stars:>50+created:{window_start}..{window_end}"
    ids, total, err = search_ids(q, pages=10)
    status_p11, _, _ = ghapi.get(f"/search/repositories?q={q}&per_page=100&page=11")
    return {"query": q, "total_count": total, "retrievable": len(ids),
            "page11_status": status_p11, "error": err}


def probe_sort_stability(window_start, window_end):
    q = f"stars:>50+created:{window_start}..{window_end}"
    a, _, _ = search_ids(q, sort="stars", pages=3)
    time.sleep(10)
    b, _, _ = search_ids(q, sort="stars", pages=3)
    return {"query": q, "run_a": len(a), "run_b": len(b),
            "jaccard": jaccard({i for i, _ in a}, {i for i, _ in b})}


def probe_partition_additivity(window_start, window_end):
    whole_q = f"stars:>10+created:{window_start}..{window_end}"
    _, whole_total, _ = search_ids(whole_q, pages=1)
    parts = []
    for s, e in day_slices(window_start, window_end):
        _, t, _ = search_ids(f"stars:>10+created:{s}..{e}", pages=1)
        parts.append({"day": s, "total_count": t})
        time.sleep(2)
    return {"whole_total": whole_total, "parts": parts,
            "parts_sum": sum(p["total_count"] or 0 for p in parts)}


def probe_field_inventory(sample="karpathy/nanoGPT"):
    _, _, search_body = ghapi.get(
        f"/search/repositories?q=repo:{sample.replace('/', '%2F')}")
    item = search_body["items"][0] if search_body.get("items") else {}
    _, _, full = ghapi.get(f"/repos/{sample}")
    _, _, owner = ghapi.get(f"/users/{sample.split('/')[0]}")
    return {"search_item_keys": sorted(item.keys()),
            "repo_get_extra_keys": sorted(set(full.keys()) - set(item.keys())),
            "owner_keys_of_interest": {k: owner.get(k) for k in
                                       ("created_at", "followers", "public_repos", "type")}}


def probe_starred_at(sample="simonw/llm"):
    status, hdr, body = ghapi.get(f"/repos/{sample}/stargazers?per_page=100",
                                  accept="application/vnd.github.star+json")
    has_ts = bool(body and isinstance(body, list) and body[0].get("starred_at"))
    return {"status": status, "starred_at_present": has_ts,
            "link_header": hdr.get("Link", "")[:300]}


def probe_code_search():
    t0 = time.time()
    status, hdr, body = ghapi.get('/search/code?q=%22model_context_protocol%22+language:python&per_page=10')
    return {"status": status, "elapsed_s": round(time.time() - t0, 1),
            "total_count": body.get("total_count") if isinstance(body, dict) else None,
            "ratelimit_limit": hdr.get("X-RateLimit-Limit"),
            "ratelimit_remaining": hdr.get("X-RateLimit-Remaining")}


def probe_commit_count(sample="karpathy/nanoGPT"):
    status, hdr, body = ghapi.get(f"/repos/{sample}/commits?per_page=1")
    return {"status": status, "link_header_gives_count": hdr.get("Link", "")[:300]}


def probe_graphql_batch(samples):
    parts = []
    for i, full in enumerate(samples):
        o, n = full.split("/")
        parts.append(
            f'r{i}: repository(owner: "{o}", name: "{n}") '
            "{ stargazerCount forkCount createdAt pushedAt diskUsage "
            "owner { login ... on User { createdAt } ... on Organization { createdAt } } "
            "defaultBranchRef { target { ... on Commit { history(first: 1) { totalCount } } } } }")
    q = "query { " + " ".join(parts) + " rateLimit { cost remaining } }"
    body = ghapi.graphql(q)
    return {"batch_size": len(samples),
            "cost": body.get("data", {}).get("rateLimit"),
            "errors": body.get("errors"),
            "sample_r0": body.get("data", {}).get("r0")}


PROBES_LIVE = {
    "rate_limit": probe_rate_limit,
    "field_inventory": probe_field_inventory,
    "starred_at": probe_starred_at,
    "code_search": probe_code_search,
    "commit_count": probe_commit_count,
}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--out", required=True)
    run.add_argument("--window-days", type=int, default=7)
    args = ap.parse_args()

    end = dt.date.today() - dt.timedelta(days=2)
    start = end - dt.timedelta(days=args.window_days - 1)
    ws, we = start.isoformat(), end.isoformat()

    results = {"ran_at": dt.datetime.now().isoformat(), "window": [ws, we]}
    jobs = dict(PROBES_LIVE)
    jobs["saturation"] = lambda: probe_saturation(ws, we)
    jobs["sort_stability"] = lambda: probe_sort_stability(ws, we)
    jobs["partition_additivity"] = lambda: probe_partition_additivity(ws, we)
    jobs["graphql_batch"] = lambda: probe_graphql_batch(
        ["karpathy/nanoGPT", "simonw/llm", "ggml-org/llama.cpp"])
    for name, fn in jobs.items():
        try:
            results[name] = fn()
        except Exception as e:  # a dead probe is data, not a crash
            results[name] = {"error": repr(e)}
        print(f"[probe] {name}: done", file=sys.stderr)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(results, indent=1))
    print(json.dumps(results, indent=1)[:4000])


if __name__ == "__main__":
    main()
```

- [ ] Step 5: run the unit tests, verify PASS

Run: `python3 -m pytest skills/gh-seek/_dev/tests/test_probe.py -q`
Expected: 2 passed

- [ ] Step 6: commit

```bash
git add skills/gh-seek/scripts/ghapi.py skills/gh-seek/scripts/probe.py
git commit -m "gh-seek: add API helper and measurement probe harness

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

### Task 2: run the probes and author reference/api-facts.md

Files:
- Create: `skills/gh-seek/reference/api-facts.md`
- Create (untracked): `skills/gh-seek/_dev/measure/probes.json`

Interfaces:
- Produces: api-facts.md sections `## rate limits`, `## search saturation`, `## sort stability`, `## partition additivity`, `## field inventory`, `## per-repo deep calls`, `## graphql batch cost`. Later tasks cite these section names.

- [ ] Step 1: live probe run

Run: `python3 skills/gh-seek/scripts/probe.py run --out skills/gh-seek/_dev/measure/probes.json --window-days 7`
Expected: JSON summary on stdout; `probes.json` exists; no probe entry may be `{"error": ...}`. If one errors, fix probe.py and rerun before proceeding (this file is the foundation of every later threshold).

- [ ] Step 2: author `reference/api-facts.md` from probes.json only

Structure (numbers must be copied from probes.json, never remembered from training data; every claim carries the probe name that produced it):

```markdown
# GitHub API facts (measured)

Every number here was printed by scripts/probe.py or scripts/vet_ab.py on the
date given. A constant in vet.py or gh-pulse fetch.py that does not appear
here with its measurement does not exist. Re-run the probes before moving a
constant; do not move one from memory.

## rate limits (probe: rate_limit, YYYY-MM-DD)
...actual numbers for core / search / code_search / graphql...

## search saturation (probe: saturation)
...total_count vs retrievable, page-11 status...
Consequence for design: search is a vocabulary mine and a per-partition
enumerator, never a full enumerator.

## sort stability (probe: sort_stability)
...jaccard between back-to-back identical queries...

## partition additivity (probe: partition_additivity)
...whole_total vs parts_sum over the measured window...
Consequence: date partition is (or is not) additive within tolerance X%,
so a windowed sweep can (or cannot) claim per-window completeness.

## field inventory (probe: field_inventory)
...search_item_keys vs repo_get_extra_keys vs owner fields...
Consequence: which vet signals are free (in the search item), which cost
one extra call per repo, which cost one extra call per owner.

## per-repo deep calls (probes: starred_at, commit_count, code_search)
...starred_at availability + paging cap, commit-count trick, code search
latency and per-minute quota...

## graphql batch cost (probe: graphql_batch)
...batch size vs rateLimit cost; whether owner createdAt batches...
```

- [ ] Step 3: self-check: grep api-facts.md for any number not present in probes.json

Run: `python3 - <<'EOF'` (write a 10-line checker that extracts integers from api-facts.md and asserts each appears in probes.json; date strings exempt) `EOF`
Expected: no orphan numbers.

- [ ] Step 4: commit

```bash
git add skills/gh-seek/reference/api-facts.md
git commit -m "gh-seek: record measured GitHub API facts

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

### Task 3: labelled benchmark set for filter A/B

Files:
- Create: `skills/gh-seek/scripts/bench.py`
- Create (untracked): `skills/gh-seek/_dev/measure/bench.json`
- Test: `skills/gh-seek/_dev/tests/test_bench.py`

Interfaces:
- Produces: `bench.json` = `{"good": [entry...], "bad": [entry...]}` where entry = `{"full_name", "why", "source_url", "status": "live"|"gone"}`. vet_ab.py (Task 4) consumes it.

- [ ] Step 1: write `bench.py` with two subcommands

`bench.py seed --out bench.json`: writes the good side deterministically: (a) 25 top AI repos by stars from a live search `topic:llm stars:>5000`, (b) 25 mid-tier legit repos from a live search `topic:llm stars:100..1000 created:<180 days ago` sampled by rank stride (every Nth), each entry tagged `why: "top-tier sample"` / `"mid-tier sample"`. The bad side starts empty.

`bench.py check bench.json`: validates schema, counts, and that no full_name appears on both sides; exits non-zero below minimums (good >= 50, bad >= 30).

- [ ] Step 2: assemble the bad set by research (this step is agent work, not script work)

Method, in order, recording provenance (source_url) per entry:
- WebSearch for documented malicious/fake GitHub repos: the Stargazers-ghost/fake-star research (Dagster's analysis, "StarJacking" writeups, Checkmarx/Phylum/ReversingLabs advisories on malicious GitHub repos, the 2024 "SSH-Snake"-era fake PoC waves, gitgub/keyzetsu campaign reports).
- For each named repo: `ghapi.get("/repos/<name>")`: status 200 keeps `status: "live"`; 404/451 keeps the entry with `status: "gone"` plus whatever metadata the advisory recorded (stars, age) inlined under `"archived_meta"`. Gone entries still count toward the 30 minimum: signals measurable from archived_meta stay usable in Task 4, and the report there must say per-signal how many bad rows could actually be scored.
- Add typosquat rows: for 5 famous repos (e.g. langchain, transformers, llama.cpp, vllm, comfyui) search name variants (`langchian`, `transformerss`, etc.) live on GitHub; any live hit that is not the real project and shadows its name joins the bad set with `why: "typosquat of X"`.
- Stop at bad >= 30 live+gone with at least 15 live.

- [ ] Step 3: unit test for check logic (schema + overlap + minimum counts) with an inline fixture; run pytest, PASS

- [ ] Step 4: run `python3 skills/gh-seek/scripts/bench.py check skills/gh-seek/_dev/measure/bench.json`
Expected: exit 0, printed counts.

- [ ] Step 5: commit bench.py (bench.json stays untracked in _dev)

```bash
git add skills/gh-seek/scripts/bench.py
git commit -m "gh-seek: add benchmark set builder for filter A/B

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

### Task 4: signal A/B and measured gate constants

Files:
- Create: `skills/gh-seek/scripts/vet_ab.py`
- Modify: `skills/gh-seek/reference/api-facts.md` (append `## measured filter constants`)
- Create: `skills/gh-seek/_dev/decisions.md` (first entry)
- Test: `skills/gh-seek/_dev/tests/test_vet_ab.py`

Interfaces:
- Produces: for each benchmark repo a signal vector; a precision/recall table per signal and per combination; a chosen gate spec written as JSON into api-facts.md inside a fenced block tagged `measured-gate`, e.g.:

```json
{"measured_on": "YYYY-MM-DD", "gate": [
  {"signal": "owner_age_days", "op": "<", "value": 30, "flags": "bad-precision 0.93, good-fpr 0.02"},
  {"signal": "typosquat_distance", "op": "<=", "value": 2, "flags": "..."},
  {"signal": "contributors", "op": "<=", "value": 1, "combine_with": "stars_per_day > X"}
]}
```

- [ ] Step 1: implement signal extraction in vet_ab.py

Signals per repo (source noted; cheap ones from the search item, deep ones via the calls whose cost Task 2 measured): `owner_age_days` (one owner GET or GraphQL batch), `repo_age_days`, `stars`, `stars_per_day`, `fork_ratio` (forks/max(stars,1)), `contributors_leq` (GET /contributors?per_page=2: 0, 1, or 2+), `has_binary_release` (latest release assets with extension in .exe .dll .msi .scr .bat .apk), `commit_count` (Link-header trick), `bulk_history` (commit_count <= 3 and repo tree > 50 files via GET /repos/x/git/trees/HEAD?recursive=0 truncated flag or contents count), `typosquat_distance` (min Levenshtein of repo name against the popular-names list, normalized; ship `popular_names(n=1000)` fetching top-starred repo names, cached to `_dev/measure/popular.json`), `description_url_only` (description that is only a URL or empty plus stars > 50). Levenshtein is a 15-line DP, unit-tested.

- [ ] Step 2: unit tests for pure functions (levenshtein, fork_ratio, gate evaluation on synthetic vectors); pytest PASS

- [ ] Step 3: run extraction over bench.json (cache raw API responses to `_dev/measure/ab-cache/` so reruns are free); emit `_dev/measure/ab-signals.json`

- [ ] Step 4: grid evaluation

`vet_ab.py evaluate ab-signals.json`: for each signal sweep thresholds over its observed range; print per-threshold: bad-recall (share of bad rows flagged), good-fpr (share of good rows flagged), and n_scorable (rows where the signal was measurable, so gone-repos with partial archived_meta do not silently inflate precision). Then evaluate 2-3 signal combinations (OR of the strongest single signals). Selection rule, fixed in advance: choose the smallest gate whose bad-recall >= 0.85 with good-fpr <= 0.05 on scorable rows; if unreachable, choose the max-bad-recall gate under good-fpr <= 0.05 and record the shortfall honestly.

- [ ] Step 5: append `## measured filter constants` to api-facts.md with the full table (every swept threshold, not only the winner) and the `measured-gate` JSON block; write the first `_dev/decisions.md` entry: date, what was swept, why the winning gate won, what it provably misses (e.g. gone-repo signals that could not be scored), and the A/B answer to the standing question from the design doc: whether an AI-domain restriction changed precision (run the same evaluation on the good mid-tier slice with and without `topic:llm` and record the delta).

- [ ] Step 6: commit

```bash
git add skills/gh-seek/scripts/vet_ab.py skills/gh-seek/reference/api-facts.md
git commit -m "gh-seek: A/B-measure vet signals and fix the gate constants

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

## Phase 1: shared vet layer (lives in gh-seek, called by both skills)

### Task 5: vet.py metadata gate

Files:
- Create: `skills/gh-seek/scripts/vet.py`
- Test: `skills/gh-seek/_dev/tests/test_vet.py`

Interfaces:
- Consumes: the `measured-gate` JSON block in reference/api-facts.md (vet.py parses it out of the markdown at import; a missing or malformed block is a hard error saying "run vet_ab first").
- Produces: `vet.py batch repos.json --out vetted.json` where repos.json is a list of search items (raw GitHub JSON) and vetted.json is `[{"full_name", "verdict": "pass"|"drop", "reasons": [...], "signals": {...}}]`. Also `vet.py one <owner/name>`. Nothing is silently removed: a drop always carries its reasons.

- [ ] Step 1: failing tests: synthetic search items (a fresh-account high-star repo, a typosquat name, a clean old repo) against a fixture gate block; assert verdicts and that reasons name the signal
- [ ] Step 2: implement: reuse signal extraction by importing from vet_ab.py (single source for signal code; vet_ab keeps the sweep, vet keeps the gate)
- [ ] Step 3: pytest PASS
- [ ] Step 4: live smoke: `python3 skills/gh-seek/scripts/vet.py one karpathy/nanoGPT` expects pass; `vet.py one <one live bad-set repo>` expects drop with reasons
- [ ] Step 5: commit (`gh-seek: add measured metadata vet gate`)

### Task 6: deep screen: inspect.py + reference/screen.md

Files:
- Create: `skills/gh-seek/reference/screen.md`
- Create: `skills/gh-seek/scripts/inspect.py`
- Test: `skills/gh-seek/_dev/tests/test_inspect.py`

Interfaces:
- Consumes: a repo full_name plus the vault dir.
- Produces: `inspect.py fetch <owner/name> --dest <dir>` (tarball via `/repos/x/tarball`, extracted read-only, never executed) and `inspect.py flags <dir> --out flags.json` emitting `{"payload": [...], "lifecycle": [...], "hidden_exec": [...]}`. The MALICIOUS/SUSPECT/CLEAR verdict is NOT emitted by the script: screen.md assigns it to the reading agent, script output is evidence only.

- [ ] Step 1: port the 3-tier screen from `skills/harvest/reference/re-core.md` into `skills/gh-seek/reference/screen.md`

Port rules: tier definitions, the tier-2 "run lineage before analyzing the flag" order, the tier-3 "weights, never decides" line, the verdict semantics (SUSPECT is MALICIOUS for execution purposes; CLEAR licenses reading, not running), and the malicious-verdict deliverable (rejection brief + immediate owner report) move verbatim in meaning. Add what harvest lacked: inspect.py automates tier-1 evidence collection; the agent reads flags.json plus the tree, then records the verdict. State in screen.md that this file is the successor of harvest re-core.md sections screen/tiers and will outlive harvest's retirement.

- [ ] Step 2: failing tests for flags: build two fixture trees in tmp_path: (a) planted `package.json` with a `postinstall` curl-pipe-sh, a `.bin` blob, and an `eval(atob(` line: expect all three flag lists non-empty and naming the file; (b) clean tree: expect all empty
- [ ] Step 3: implement inspect.py

Tier-1 collection: payload inventory = walk tree, flag non-text files by extension and by null-byte sniff, plus archives/minified blobs; lifecycle = parse package.json scripts (pre/post/install/prepare) and bin, setup.py, Makefile install targets, .githooks/, .github/workflows, Dockerfile ENTRYPOINT, and the harness surfaces from screen.md (hooks/, monitors/, `!`-prefixed lines in md); hidden-exec = the grep list from screen.md verbatim (`powershell -enc`, `ExecutionPolicy Bypass`, `curl|sh`, `base64 -d |`, `eval(atob`, `Invoke-Expression`, `rundll32`, `regsvr32`, `windowsHide`, `detached`).

- [ ] Step 4: pytest PASS
- [ ] Step 5: live smoke on one small real repo: fetch + flags run end-to-end, output inspected by hand for sanity
- [ ] Step 6: commit (`gh-seek: port the 3-tier deep screen and automate tier-1 evidence`)

---

## Phase 2: gh-seek assembly

### Task 7: mine.py + sweep.py

Files:
- Create: `skills/gh-seek/scripts/mine.py`
- Create: `skills/gh-seek/scripts/sweep.py`
- Test: `skills/gh-seek/_dev/tests/test_mine_sweep.py`

Interfaces:
- Consumes: `query.txt` (the settled want, one sentence) in the vault.
- Produces: `mine.py harvest --query-file query.txt --out mined.json` (search over name/description/readme; tally `topics` frequencies and name tokens from the result pool; output candidate arms table as `approval.md` via `mine.py sheet`). `sweep.py run --arms arms.json --out recs.json` where arms.json is a JSON list of `{"kind": "topic"|"query"|"code", "value": "..."}`; per-arm cap honors the saturation fact from api-facts.md (date-split any arm whose total_count exceeds the retrievable cap); recs.json rows carry per-arm provenance and are deduped by repo id keeping all arm tags.

- [ ] Step 1: failing tests for pure parts: name tokenizer, topic tally, dedup-preserving-provenance, the date-split decision function (given total_count and the measured cap, returns the partition plan)
- [ ] Step 2: implement mine.py (vocabulary mine only: it never claims coverage; the sheet lists candidate topics/queries with counts and flags candidates that are too generic by live total_count, mirroring hf's oversized-arm marker)
- [ ] Step 3: implement sweep.py (arms walk; code-search arms rate-limited per api-facts; a failed arm marks the manifest partial and exits non-zero, never bakes silently)
- [ ] Step 4: pytest PASS, then live mini-run: mine on a real want (use "LLM agent memory frameworks"), eyeball approval.md; sweep 2 small approved arms; verify recs.json provenance
- [ ] Step 5: rule on the two remaining candidate axes from the design doc: dependents (GET /repos/x/network or the dependents HTML page, which has no API) and awesome-list mining. Prototype each for 15 minutes against the live want; adopt as an arm kind only if it surfaces repos the other arms missed, and record adopt-or-reject with the evidence in `skills/gh-seek/_dev/decisions.md`
- [ ] Step 5: commit (`gh-seek: add vocabulary mine and multi-arm sweep`)

### Task 8: report + SKILL.md + registration

Files:
- Create: `skills/gh-seek/scripts/report.py`
- Create: `skills/gh-seek/SKILL.md`
- Modify: `registry.toml` (add `[skills.gh-seek]` with `source = "skills/gh-seek"`, `targets = ["claude", "codex"]`, alphabetical position after `[skills.grill-plan]`)
- Test: `skills/gh-seek/_dev/tests/test_report.py`

Interfaces:
- Consumes: recs.json + vetted.json + flags/verdicts recorded by the agent.
- Produces: `report.py render --recs recs.json --vetted vetted.json --query-file query.txt --out report.md` in the vault: sections by arm, rows folded by fork-lineage (parent chain from the repo GET, batched via GraphQL per api-facts cost), each row: full_name, one-line what-it-is (agent-written label merged like zeitgeist notes), vet verdict, evidence one-liner; a dropped section listing every vet-dropped repo with reasons (no silent drop); a screen section for the inspected shortlist with the recorded MALICIOUS/SUSPECT/CLEAR.

- [ ] Step 1: failing test: render a fixture recs+vetted pair, assert dropped repos appear with reasons and no row vanishes (row count conservation)
- [ ] Step 2: implement report.py; pytest PASS
- [ ] Step 3: write SKILL.md (English, description follows house skill style: what it does, what it proves and does not, triggers 「こういうことができる repo 探して」/ "find repos that can X", anti-triggers: one known repo -> read it directly, papers -> arxiv, models -> hf)

Flow it prescribes: settle the want into query.txt (few questions, one sentence, standing defaults carry everything else) -> mine -> post approval.md and STOP for owner ruling on arms -> sweep -> vet batch -> top candidates through inspect + screen.md verdict -> for CLEAR repos only, the adoption deep-read absorbed from harvest-gh: read the skeleton, the tests, and issues/PRs as primary evidence, never the README, and write the one-line what-it-is label from that reading -> report.md into the vault. Hard lines restated: never execute fetched code, SUSPECT = MALICIOUS for execution, precision-first (10-50 candidates), no coverage claim ever, every drop visible.

- [ ] Step 4: register + install

```bash
python3 scripts/harnessctl.py --machine mac-main install
ls -la ~/.claude/skills/gh-seek   # expect symlink into the repo
```

- [ ] Step 5: end-to-end live run (acceptance): full flow on the real want "LLM agent memory frameworks" with the owner's arm approval simulated by the executor choosing the obvious arms; verify vault contains query.txt, approval.md, recs.json, vetted.json, report.md; verify at least one repo went through inspect with a recorded verdict
- [ ] Step 6: commit (`gh-seek: assemble skill: report bake, SKILL.md, registry entry`)

---

## Phase 3: gh-pulse

### Task 9: fetch.py with watermark + velocity

Files:
- Create: `skills/gh-pulse/scripts/fetch.py`
- Test: `skills/gh-pulse/_dev/tests/test_fetch.py`

Interfaces:
- Consumes: `skills/gh-seek/scripts/vet.py` via path import (`REPO_ROOT/skills/gh-seek/scripts`); state at `~/research/gh-pulse/state.json`.
- Produces: `fetch.py run [--domain ai|none] [--window-days N]` writes `~/research/gh-pulse/feed.json` and prints a digest; `fetch.py merge <notes.json>` bakes `~/research/gh-pulse/YYYY-MM-DD.md`. feed.json = `{"generated_at", "new": [...], "risers": [...], "vet_dropped": {"count": n, "reasons_histogram": {...}}}` where each item carries `{"full_name", "url", "stars", "velocity", "why_now", "first_seen"}`.

- [ ] Step 1: failing tests for pure logic:

```python
def test_velocity_new_repo_uses_age():
    v = fetch.velocity(stars=120, prev=None, age_hours=48, hours_since_prev=None)
    assert v == 2.5

def test_velocity_seen_repo_uses_two_point_delta():
    v = fetch.velocity(stars=150, prev=100, age_hours=500, hours_since_prev=25)
    assert v == 2.0

def test_riser_needs_velocity_jump():
    st = {"stars": 100, "last_shown_stars": 100}
    assert not fetch.is_riser(stars=110, state=st, jump_factor=3, base_velocity=1.0, hours=24)
    assert fetch.is_riser(stars=400, state=st, jump_factor=3, base_velocity=1.0, hours=24)

def test_state_prune_drops_stale():
    st = {"a": {"last_seen": "2026-01-01T00:00:00"}}
    assert fetch.prune(st, now="2026-07-01T00:00:00", keep_days=60) == {}
```

- [ ] Step 2: implement fetch.py

Discovery: day-partitioned `created:` window (default window-days from api-facts partition fact), `stars:>=FLOOR` where FLOOR is taken from the measured filter constants block (the A/B in Task 4 must have swept a discovery floor; if it did not, extend Task 4 first rather than inventing one here). Domain `ai` = an arms list of topic/keyword qualifiers kept as a constant with a decisions pointer; `--domain none` runs unqualified for the standing domain-fix experiment. Union + dedup -> vet batch -> velocity via state two-point delta -> new = first_seen this run; risers = previously shown repos whose velocity jumped by the measured factor. State update: snapshot stars/timestamps, prune beyond keep_days. State is exactly `{"watermark": ts, "repos": {...}, "targets": [...]}` and the file refuses to grow other keys (schema check on load): that is the three-item state cap made structural. Also implement the target ledger subcommands consult depends on: `fetch.py targets add <name> <path> [note]`, `targets list`, `targets rm <name>`, mirroring zeitgeist's repos commands; targets never influence fetch, vet, or ordering.

- [ ] Step 3: pytest PASS
- [ ] Step 4: two live runs back-to-back: first run populates state and yields all-new; second immediate run yields near-empty new and no risers (nothing moved in minutes): this verifies the watermark actually suppresses re-presentation
- [ ] Step 5: commit (`gh-pulse: add discovery fetch with measured floor, vet gate, watermark velocity`)

### Task 10: markdown feed + SKILL.md + registration

Files:
- Create: `skills/gh-pulse/SKILL.md`
- Modify: `skills/gh-pulse/scripts/fetch.py` (merge/render subcommand if split out)
- Modify: `registry.toml` (add `[skills.gh-pulse]`, targets claude+codex)
- Test: `skills/gh-pulse/_dev/tests/test_render.py`

Interfaces:
- Consumes: feed.json + notes.json (`{"clusters": [{"theme", "why_now", "items": [{"full_name", "note"}]}], "consult": [...]}`) written by the agent.
- Produces: `~/research/gh-pulse/YYYY-MM-DD.md`: header (generated_at, window, counts incl. vet-dropped histogram), one section per theme cluster with why-now line and per-repo notes, a risers section, and a consult section when targets were consulted. Every feed.json item must appear in exactly one cluster or an explicit "unclustered" tail: render fails on a lost item (count conservation, same rule as gh-seek report).

- [ ] Step 1: failing test: fixture feed+notes render; assert count conservation and that an item missing from notes lands in the unclustered tail rather than vanishing
- [ ] Step 2: implement render; pytest PASS
- [ ] Step 3: write SKILL.md

Contents: division of labor (coverage = script, judgment = LLM, inherited from zeitgeist); run steps (fetch run -> agent clusters the pool into themes, writes why-now and notes, optional consult against `fetch.py targets` ledger -> merge -> tell the owner the file path and a 10-line digest); the state line verbatim: allowed state is watermark + previous snapshot + target ledger, never preference learning, click tracking, or read tracking; feed order is never personalized; consult only ever runs on items the owner or the run explicitly names, and reads primary sources before judging (README distrust inherited from gh-seek); triggers 「最近何が来てる」/ "gh-pulse" / scheduled run; anti-triggers: a specific question (WebSearch), a stated want (gh-seek).

- [ ] Step 4: register + install (same harnessctl command), verify `~/.claude/skills/gh-pulse` symlink
- [ ] Step 5: full live run including agent clustering: produce a real `~/research/gh-pulse/<today>.md`, open it, hand-check that themes are coherent and vet-dropped counts are visible
- [ ] Step 6: commit (`gh-pulse: assemble skill: themed markdown feed, SKILL.md, registry entry`)

### Task 11: scheduling + domain experiment + ledgers

Files:
- Create: `skills/gh-pulse/_dev/decisions.md`
- Modify: `skills/gh-seek/_dev/decisions.md` (append)

- [ ] Step 1: register the scheduled run

Preferred: Claude Code cron (CronCreate tool) with a daily schedule (07:00 local) and prompt `/gh-pulse` so the agent-judgment half (clustering, notes) runs too, not only the fetch. If CronCreate is unavailable in the executing session, load it via ToolSearch first; if genuinely unavailable, fall back to documenting a launchd job that runs `fetch.py run` only and note in SKILL.md that script-only runs produce feed.json without the themed md (the next interactive `/gh-pulse` folds them in).

- [ ] Step 2: run the domain experiment once for real: `fetch.py run --domain ai` vs `--domain none` on the same day; sample 30 vet-passed items from each by rank stride; label relevance by hand; record precision delta in `skills/gh-pulse/_dev/decisions.md` as the first evidence on the standing question "should the domain stay fixed to AI"
- [ ] Step 3: write decisions entries: gh-pulse birth (what it absorbed from zeitgeist, the state cap, the measured constants it imports), gh-seek entry appending the end-to-end acceptance result
- [ ] Step 4: report to the owner: paths of both skills, the acceptance artifacts, the measured-gate table, and the explicit note that zeitgeist/harvest/harvest-gh retirement is a separate owner-triggered step after a validation period (per the design doc), including the recorded loss: harvest's closed-app/binary lanes are not absorbed

## Explicitly out of scope

- Retiring zeitgeist, harvest, harvest-gh (owner decides after validation; the design doc records the order).
- hf integration or shared code with hf (owner ruled gh-seek independent of hf).
- Any preference-learning state in gh-pulse.
