---
name: gh-seek
description: >-
  Discover GitHub repositories for a stated capability and hand back a precision-first candidate report, never a coverage claim. Mines the search API's vocabulary (topics, name tokens) since a broad want saturates at 1000 results, walks the owner-approved arms to exhaustion, runs a measured metadata gate and a mandatory three-tier payload/lifecycle/lineage screen before anything is read as a candidate, and folds surviving repos by fork lineage into one report. Every vet-dropped repo stays visible with its reasons, never a silent omission; nothing fetched is ever executed. Fires on "find repos that can X", "こういうことができる repo 探して", "GitHub でこういうツール探して". Not for a single repo already named (fetch and read it directly, do not run a discovery sweep for one target), not for papers (use arxiv), not for models (use hf).
---

# gh-seek

Find candidate GitHub repositories for a stated capability. Precision over coverage, an owner approval stop on the arms, and a mandatory screen before any candidate is read as more than untrusted bytes. Reasoning lives in `_dev/decisions.md`; every measured number this skill relies on is in `reference/api-facts.md`; the screen's full tier-1/2/3 discipline is in `reference/screen.md`.

## What this proves and what it does not

An arm walked to exhaustion (its own `total_count`, or every date-split sub-window when it saturates) is complete for that arm. That is the only completeness claim available. Arms are hand-approved candidate vocabulary mined from a sample, not a partition of GitHub, so topical coverage is never claimed and no report sentence may upgrade the first into the second. Precision-first governs the screened, deep-read shortlist: the repos the owner is actually asked to consider, out of the screen and adoption deep-read stages, stays in the 10-50 range -- a wider shortlist is a worse ask of the owner's attention, not a more thorough one. The folded report is a different artifact from the shortlist: it legitimately carries the full vetted population, passes and drops both, with every drop's reasons visible, so a report showing hundreds of rows is not a broken promise. A sweep that passes hundreds is still a signal to consider narrowing the arms before the shortlist stage, so the owner's attention stays scarce where it matters.

A CLEAR verdict from the screen licenses reading a candidate's tree. It never licenses running anything from it. SUSPECT is treated as MALICIOUS for every execution purpose until resolved. `git clone` of a candidate is forbidden in every gh-seek task regardless of verdict; the only fetch path is a read-only tarball extraction (`screen.py fetch`).

## Open the vault first

    mkdir -p ~/research/gh/<topic>/ && cd ~/research/gh/<topic>/

Every artifact below lives here, not in a session scratchpad: `query.txt`, `mined.json`, `approval.md`, `arms.json`, `recs.json`, `manifest.json`, `vetted.json`, `screen.json`, `labels.json`, `parents.json`, `report.md`. A recorded screen verdict or adoption label is exactly as durable as `vetted.json` -- scratchpad is gone when the session ends and the owner can never open it, and neither can a future run re-derive a verdict a prior reading agent already decided.

## Settle the want first

Ask a few questions, one at a time, until the want is one sentence the owner agrees with, and write it to `query.txt` in the vault. Standing defaults carry everything else (result size, sort order, field scope) so this is not a long interview.

One standing default worth restating at settle: the recency bound. AI-domain sweeps run with `--active-months 3` (repos pushed within ~3 months) by owner ruling -- the bound is on pushed, deliberately not created, because a superseded repo stops being pushed while a surviving old repo is the derivative war's winner (measurement in `_dev/decisions.md`, 2026-07-23 entry: a created-2026 floor would have cut 15 of a live run's 21 CLEAR shortlist repos; pushed floors cut only stale ones). Mention the bound when settling and let the owner override it; record any override in the vault alongside `query.txt`.

## Mine the vocabulary, do not pool it

    python3 scripts/mine.py harvest --query-file query.txt --want 500 --out mined.json
    python3 scripts/mine.py sheet mined.json --top 15 --out approval.md

`/search/repositories` saturates at 1000 retrievable results regardless of `total_count`, so `harvest` is a vocabulary mine over a best-match sample, never a coverage pass. `sheet` probes each mined candidate's live `total_count` and flags `oversized` (needs `sweep.py`'s date-split) and `generic` (likely too broad to usefully bound a sweep) -- both are markers for the owner's ruling, never filters.

Post `approval.md` in full and STOP. That stop is the owner's ruling on which arms to walk; an agent does not choose the arms and does not proceed past this point unattended. Write the approved arms to `arms.json` yourself: a JSON list of `{"kind": "topic"|"query"|"code", "value": "..."}` objects, exactly what was approved.

## Sweep the approved arms to exhaustion

    python3 scripts/sweep.py run --arms arms.json --out recs.json --manifest manifest.json \
        --active-months 3

Walks every arm with `sort=stars&order=desc`, recursively date-splitting any arm whose `total_count` exceeds 1000. `--active-months 3` is the standing recency bound from the settle step (`pushed:>=` on every repo-search arm; `--pushed-since YYYY-MM-DD` is the absolute-date spelling; omit both only when the owner explicitly asked for an unbounded sweep). The bound is recorded in the manifest and surfaced in the report header, and code arms (which take no `pushed:` qualifier) are flagged `UNBOUNDED(code-arm)` rather than silently pretending the bound applied. `manifest.json` carries, per arm, whether it was `split`, its `oversized_windows`, and its `count_drift` (a mid-walk total_count mismatch -- a possible skip, not proof of one). Both markers qualify that arm's completeness; they are never silently dropped from the report. An arm with `total_count` 0 stops the run before any fetch (an empty vocabulary is a fact worth reporting, not a mistake to paper over). A walk that dies partway still writes every record already fetched, marks the manifest `partial`, and exits non-zero -- never bake a partial manifest as if it were a finished sweep.

## Vet the union

    python3 scripts/vet.py batch recs.json --out vetted.json [--deep] [--popular popular.json]

Every row in `recs.json` gets a verdict in `vetted.json`, `pass` or `drop`, never an omission -- a drop stays in the list with its `reasons`. The committed gate is measured and recorded in `reference/api-facts.md`'s `measured-gate` block, and it is currently `advisory_only`: every drop's `reasons` carries a trailing `"advisory: ..."` entry stating the gate's current limits. Treat an advisory drop as "read the reason," never as strong evidence of malice on its own.

## Screen the top candidates before reading any of them

    python3 scripts/screen.py fetch <owner/name> --dest <dir>
    python3 scripts/screen.py flags <dir> --out flags.json

Run this on the shortlist you actually intend to read deeply (the top survivors of vetting, not the whole union). `screen.py` collects tier-1 evidence mechanically -- payload inventory, lifecycle hooks, hidden-exec grep -- and never assigns a verdict itself; `flags.json` carries no MALICIOUS/SUSPECT/CLEAR field. You are the reading agent: read `reference/screen.md` in full, read `flags.json`, and if anything is non-empty run tier-2 lineage reasoning before forming an opinion about what the flag means. Record your own verdict (MALICIOUS, SUSPECT, or CLEAR) per repo. An all-empty `flags.json` still gets a human look at the tree before a CLEAR is recorded -- tier 1 alone cannot see a tier-2 impersonation or a tier-3 distribution anomaly. On MALICIOUS: stop, write the rejection brief, report to the owner immediately, do not fold it into a batch summary.

## CLEAR repos only: the adoption deep-read

For every repo you recorded CLEAR, read it as a candidate: the skeleton (what is actually in the tree), the tests (pinned invariants), and issues/PRs (primary evidence of why it is built the way it is) -- never the README, which is marketing copy the maintainer wrote about themselves. Write the one-line what-it-is label from that reading, not from the description field. This is the adoption deep-read absorbed from `harvest-gh`; it earns the label that `report.py` attaches to the row.

## Bake the report

    python3 scripts/report.py parents recs.json --out parents.json
    python3 scripts/report.py render --recs recs.json --vetted vetted.json \
        --query-file query.txt --out report.md \
        [--manifest manifest.json] [--screen screen.json] \
        [--labels labels.json] [--parents parents.json]

`report.py parents` batch-resolves each fork row's upstream parent via one GraphQL query per chunk (api-facts.md's graphql-batch measurement: three repos' full parent chain is near-free; measured cost in `reference/api-facts.md`'s graphql section). `render` folds passed rows by that lineage -- a fork's own row is drawn beside its named upstream, never presented as if it had no history -- sections the survivors by arm, and never lets a row vanish: a dropped repo appears under `## Dropped` with its reasons, a repo present in `recs.json` with no `vetted.json` entry at all still appears under `## Unvetted` rather than silently missing, and any arm the manifest flagged `count_drift` or `oversized_windows` gets a note on its own section saying its completeness is qualified. `screen.json` and `labels.json` are files you write by hand (a JSON list of `{"full_name", "verdict", "note"}` and `{"full_name", "label"}` objects respectively) from the screen and deep-read steps above -- `report.py` has no way to invent either.

Limitation (measured, not a bug): GitHub repository search excludes forks unless the query carries `fork:true`. gh-seek's repo-search arms never add that qualifier, so the fold is usually a no-op -- "0 fork rows" / empty `parents.json` means the instrument did not look at forks, not that no derivation exists. Copy-paste derivation with no fork edge is common in AI tooling and is invisible to this fold; do not read lineage silence as independence. See `reference/api-facts.md` "repository search excludes forks by default".

## Hard lines, restated

- Never execute fetched code, ever, at any verdict. `git clone` of a candidate is forbidden in every task.
- SUSPECT is MALICIOUS for execution purposes until resolved.
- Precision-first: the screened, deep-read shortlist handed to the owner stays in the 10-50 range; the folded report legitimately carries the full vetted population, drops included. A sweep that passes hundreds is a signal to narrow the arms before the shortlist stage, not a bigger shortlist.
- No coverage claim, ever. "Exhausted this arm" is not "covered this topic."
- Every drop is visible with its reasons. A dropped row is a row, never an omission.

## Anti-triggers

- One repo already named -- fetch and read it directly (screen it first if you intend to read it as a candidate); do not run a discovery sweep to rediscover a target you already have.
- A paper or research question -- use `arxiv`.
- A model on HuggingFace -- use `hf`.
