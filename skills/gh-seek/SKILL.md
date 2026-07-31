---
name: gh-seek
description: >-
  Discover GitHub repositories for a stated capability and hand back a precision-first candidate report, never a coverage claim. Mines the search API's vocabulary (topics, name tokens) since a broad want saturates at 1000 results, walks the owner-approved arms to exhaustion, runs a measured metadata gate and a mandatory three-tier payload/lifecycle/lineage screen before anything is read as a candidate, and folds surviving repos by fork lineage into one report. Every vet-dropped repo stays visible with its reasons, never a silent omission; nothing fetched is ever executed. Fires on "find repos that can X", "こういうことができる repo 探して", "GitHub でこういうツール探して". Not for a single repo already named (fetch and read it directly, do not run a discovery sweep for one target), not for papers (use arxiv), not for models (use hf).
---

# gh-seek

Find candidate GitHub repositories for a stated capability. Precision over coverage, an owner approval stop on the arms, and a mandatory screen before any candidate is read as more than untrusted bytes.

## Invariants

Set these once and use them in every command below. Never `cd` into the vault: the scripts live in the skill package and the vault is a destination for artifacts, so a relative `scripts/...` path taken from inside the vault resolves to nothing.

    SEEK=<repo>/skills/gh-seek
    VAULT=~/research/gh/<topic>
    mkdir -p "$VAULT"

On PowerShell the same two settings are `$SEEK = "<repo>/skills/gh-seek"`, `$VAULT = "$HOME/research/gh/<topic>"`, `New-Item -ItemType Directory -Force $VAULT`, and `python3` reads as `py`.

Every artifact lives in `$VAULT`, never in a session scratchpad: `query.txt`, `mined.json`, `approval.md`, `arms.json`, `budget.json`, `recs.json`, `manifest.json`, `vetted.json`, `screen.json`, `labels.json`, `parents.json`, `report.md`. A recorded screen verdict or adoption label is exactly as durable as `vetted.json`; scratchpad is gone when the session ends, the owner can never open it, and no future run can re-derive a verdict a prior reading agent already decided.

The lines below hold at every step, at every verdict:

- Never execute fetched code. `git clone` of a candidate is forbidden in every gh-seek task; the only fetch path is a read-only tarball extraction (`screen.py fetch`).
- SUSPECT is MALICIOUS for execution purposes until resolved.
- No coverage claim. "Exhausted this arm" is not "covered this topic."
- Every drop is visible with its reasons. A dropped row is a row, never an omission.
- Precision-first: the screened, deep-read shortlist handed to the owner stays in the 10-50 range. The folded report legitimately carries the full vetted population, drops included, so a report of hundreds of rows is not a broken promise; a sweep that passes hundreds is a signal to narrow the arms before the shortlist stage, not a bigger shortlist.

Supporting files, loaded when the step names them: `reference/api-facts.md` holds every measured API number this skill relies on (rate limits, saturation, the committed gate, fork behavior); `reference/screen.md` holds the screen's full tier-1/2/3 discipline.

## What this proves and what it does not

An arm walked to exhaustion (its own `total_count`, or every date-split sub-window when it saturates) is complete for that arm. That is the only completeness claim available. Arms are hand-approved candidate vocabulary mined from a sample, not a partition of GitHub, so topical coverage is never claimed and no report sentence may upgrade the first into the second.

A CLEAR verdict from the screen licenses reading a candidate's tree. It never licenses running anything from it.

## Settle the want first

Ask a few questions, one at a time, until the want is one sentence the owner agrees with, and write it to `$VAULT/query.txt`. Standing defaults carry everything else (result size, sort order, field scope) so this is not a long interview.

State the recency bound while settling and let the owner override it, recording any override in the vault alongside `query.txt`. AI-domain sweeps run with `--active-months 3` (repos pushed within ~3 months). The bound is on pushed, deliberately not created: a superseded repo stops being pushed, while a surviving old repo is the derivative war's winner, so a created floor cuts the winners and a pushed floor cuts only the stale.

Ask the reading budget here too, as its own question: how many candidates can actually be read deeply this run. It is the binding constraint on a sweep, not the fetch cost, and a run that fetches thousands and reads twenty has spent everything on rows nobody opens. Record the answer in the vault beside `query.txt`. Ask for a count, never for a star floor: the owner knows their reading capacity and cannot know what floor produces it, because that depends on a population nobody has measured yet. The floor is derived at the approval step below.

Two things belong in that conversation, because they set the price. First, the floor buys depth per candidate and pays in discovery yield, and the rate is steep: on the sweeps that carry repos whose mechanisms were later adopted, a floor tight enough to leave a few dozen candidates keeps almost none of them. Second, no cheaper signal substitutes for it, because every candidate tried reads self-declared metadata while what decided those adoptions lived in the trees. Quote the measured rate from `docs/decisions/units/d-ah-20260731-005.md`, which holds both figures; do not restate them here, where they would drift from the record. When the yield matters more than the depth, narrow the arms instead of raising the floor: that is the same ruling as the precision-first line below.

## Mine the vocabulary, do not pool it

    python3 "$SEEK/scripts/mine.py" harvest --query-file "$VAULT/query.txt" --want 500 --out "$VAULT/mined.json"
    python3 "$SEEK/scripts/mine.py" sheet "$VAULT/mined.json" --top 15 --out "$VAULT/approval.md"

`/search/repositories` saturates at 1000 retrievable results regardless of `total_count`, so `harvest` is a vocabulary mine over a best-match sample, never a coverage pass. `sheet` probes each mined candidate's live `total_count` and flags `oversized` (needs `sweep.py`'s date-split) and `generic` (likely too broad to usefully bound a sweep); both are markers for the owner's ruling, never filters.

Post `approval.md` in full and stop. That stop is the owner's ruling on which arms to walk; an agent does not choose the arms and does not proceed past this point unattended. Write the approved arms to `$VAULT/arms.json` yourself: a JSON list of `{"kind": "topic"|"query"|"code", "value": "..."}` objects, exactly what was approved.

Then turn the settled budget into a floor, and post that with the arms:

    python3 "$SEEK/scripts/sweep.py" budget --arms "$VAULT/arms.json" \
        --target <candidates> --active-months 3 --out "$VAULT/budget.json"

`total_count` is exact and carries no 1000-result ceiling, so the whole ladder is priced before any walk is paid for; the cost is one search call per arm per rung. It recommends the LEAST aggressive floor that fits, since raising a floor never adds rows and a higher one discards more of the want for no gain. Two refusals are deliberate: a rung yielding zero is never recommended (it satisfies the arithmetic and sweeps nothing), and when no rung fits, the answer is that the arms are too broad for this budget. Narrow the arms then; do not invent a higher floor, which keeps only the few most-starred repos in the field and discards the rest of the want.

Counts on that ladder are gross, summed per arm without dedup, so the union runs lower and a floor picked off the table lands slightly under its target rather than over: read the target as a ceiling, not an estimate. The measured spread is in `sweep.probe_budget`'s docstring. Code arms take no `stars:` qualifier and are listed separately rather than folded into a total the bound never touched.

## Sweep the approved arms to exhaustion

    python3 "$SEEK/scripts/sweep.py" run --arms "$VAULT/arms.json" --out "$VAULT/recs.json" \
        --manifest "$VAULT/manifest.json" --active-months 3 [--min-stars N]

Walks every arm with `sort=stars&order=desc`, recursively date-splitting any arm whose `total_count` exceeds 1000. `--active-months 3` is the recency bound from the settle step (`pushed:>=` on every repo-search arm; `--pushed-since YYYY-MM-DD` is the absolute-date spelling; omit both only when the owner explicitly asked for an unbounded sweep). `--min-stars N` is the budget bound from the same step (`stars:>=N`, and it composes with `pushed:` without interference). Both bounds are recorded in the manifest and surfaced in the report header, and code arms (which take neither qualifier) are flagged `UNBOUNDED(code-arm)` rather than silently pretending a bound applied.

A row under either bound is never fetched, so it cannot appear in the report even as a drop. That is why the header states the bound: the population is bounded, not incomplete, and the two must never read alike. Keep the budget bound out of `vet.py`: its `stars < 2` clause is a measured constant parsed from `reference/api-facts.md`, gh-pulse imports the same module, and "I can only read N" is a different fact from "this looks like a scam".

`manifest.json` carries, per arm, whether it was `split`, its `oversized_windows`, and its `count_drift` (a mid-walk total_count mismatch: a possible skip, not proof of one). Both markers qualify that arm's completeness and are never dropped from the report. An arm with `total_count` 0 stops the run before any fetch: an empty vocabulary is a fact worth reporting, not a mistake to paper over. A walk that dies partway still writes every record already fetched, marks the manifest `partial`, and exits non-zero; never bake a partial manifest as if it were a finished sweep.

## Vet the union

    python3 "$SEEK/scripts/vet.py" batch "$VAULT/recs.json" --out "$VAULT/vetted.json" [--deep] [--popular popular.json]

Every row in `recs.json` gets a verdict in `vetted.json`, `pass` or `drop`, never an omission: a drop stays in the list with its `reasons`. The committed gate is recorded in `reference/api-facts.md`'s `measured-gate` block, and it is `advisory_only`: every drop's `reasons` carries a trailing `"advisory: ..."` entry stating the gate's limits. Treat an advisory drop as "read the reason," never as strong evidence of malice on its own.

`pass` is not a clearance. The gate answers one question, whether a scam signal fired, so a pass means only that none did; it says nothing about whether the repo is worth reading, which no stage before the screen answers. Every row also carries `scorable_clauses` and `unscorable`: when the gate could not score a single clause the row passes fail-open, which is the documented default and is not evidence about the row. Code arms produce this by construction, because `/search/code` items carry no `stargazers_count`, `created_at`, `pushed_at` or `topics`, so an all-code sweep passes everything while proving nothing. Both `vet.py batch` and the report header say how many rows were unscorable; the measured spread against a repo-search sweep on the same want is in `docs/decisions/units/d-ah-20260731-006.md`. When a code arm's rows matter, hydrate `/repos/{owner}/{name}` for them and re-vet before treating the pass as anything.

## Screen the top candidates before reading any of them

    python3 "$SEEK/scripts/screen.py" fetch <owner/name> --dest <dir>
    python3 "$SEEK/scripts/screen.py" flags <dir> --out "$VAULT/flags.json"

Run this on the shortlist you actually intend to read deeply (the top survivors of vetting, not the whole union). `screen.py` collects tier-1 evidence mechanically (payload inventory, lifecycle hooks, hidden-exec grep) and never assigns a verdict itself; `flags.json` carries no MALICIOUS/SUSPECT/CLEAR field. You are the reading agent: read `reference/screen.md` in full, read `flags.json`, and if anything is non-empty run tier-2 lineage reasoning before forming an opinion about what the flag means. Record your own verdict per repo. An all-empty `flags.json` still gets a look at the tree before a CLEAR is recorded: tier 1 alone cannot see a tier-2 impersonation or a tier-3 distribution anomaly. On MALICIOUS: stop, write the rejection brief, report to the owner immediately, do not fold it into a batch summary.

## CLEAR repos only: the adoption deep-read

For every repo you recorded CLEAR, read it as a candidate: the skeleton (what is actually in the tree), the tests (pinned invariants), and issues/PRs (primary evidence of why it is built the way it is). Never the README, which is marketing copy the maintainer wrote about themselves. Write the one-line what-it-is label from that reading, not from the description field; it is the label `report.py` attaches to the row.

## Bake the report

    python3 "$SEEK/scripts/report.py" parents "$VAULT/recs.json" --out "$VAULT/parents.json"
    python3 "$SEEK/scripts/report.py" render --recs "$VAULT/recs.json" --vetted "$VAULT/vetted.json" \
        --query-file "$VAULT/query.txt" --out "$VAULT/report.md" \
        [--manifest "$VAULT/manifest.json"] [--screen "$VAULT/screen.json"] \
        [--labels "$VAULT/labels.json"] [--parents "$VAULT/parents.json"]

`report.py parents` batch-resolves each fork row's upstream parent via one GraphQL query per chunk; the cost measurement is in `reference/api-facts.md`'s graphql section. `render` folds passed rows by that lineage so a fork's own row is drawn beside its named upstream, sections the survivors by arm, and never lets a row vanish: a dropped repo appears under `## Dropped` with its reasons, a repo present in `recs.json` with no `vetted.json` entry appears under `## Unvetted`, and any arm the manifest flagged `count_drift` or `oversized_windows` gets a note on its section saying its completeness is qualified. `screen.json` and `labels.json` are files you write by hand (a JSON list of `{"full_name", "verdict", "note"}` and `{"full_name", "label"}` objects) from the screen and deep-read steps; `report.py` has no way to invent either.

Limitation, measured and not a bug: GitHub repository search excludes forks unless the query carries `fork:true`. gh-seek's repo-search arms never add that qualifier, so the fold is usually a no-op. "0 fork rows" or an empty `parents.json` means the instrument did not look at forks, not that no derivation exists. Copy-paste derivation with no fork edge is common in AI tooling and is invisible to this fold; do not read lineage silence as independence. See `reference/api-facts.md` "repository search excludes forks by default".

## Anti-triggers

- One repo already named: fetch and read it directly, screening it first if you intend to read it as a candidate. Do not run a discovery sweep to rediscover a target you already have.
- A paper or research question: use `arxiv`.
- A model on HuggingFace: use `hf`.
