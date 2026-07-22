---
name: hf
description: >-
  Find models on the HuggingFace Hub for a stated purpose, and hand back one report folded by upstream lineage rather than a relevance ranking. Full-text search over model cards saturates at 1000 and cannot be paged past it, so it is mined for the tags the community actually writes; those tags, plus arxiv paper-id tags as a second orthogonal instrument, are walked to exhaustion on the enumerable endpoint. Per-arm exhaustion is proved and said so; topical coverage is never claimed, because the arms are voluntary strings rather than a partition. Nothing is dropped for being off-topic: rows are labelled and folded by upstream lineage, and only what is measurably dead or stale is cut, offline, so the line can move without refetching. One approval stop, on the arms. Fires when the owner wants candidates for a capability (「こういうことができるモデル探して」, "what is out there for X"). Not for looking up one model already known by name (fetch it directly), and not for papers (use arxiv).
---

# hf

Find models on the HuggingFace Hub for a stated purpose. Two orthogonal
instruments over an enumerable index, one approval stop, and a report that
folds rather than filters. Reasoning lives in `_dev/decisions.md`; the measurements
behind every number here are in `reference/api-facts.md`.

## What this proves and what it does not

An arm walked until its cursor runs out is complete, and that is the only
completeness claim available. Arms are voluntary strings in an unmoderated label
space, not a partition, so topical coverage is never claimed. Do not let a report
sentence upgrade the first into the second.

The cost of blurring them was measured: the seven-tag union for speculative
decoding holds 1,727 models and excludes `yuhuili/EAGLE-LLaMA3.1-Instruct-8B`
(619,972 downloads) and `yuhuili/EAGLE3-LLaMA3.1-Instruct-8B` (395,881), the
EAGLE authors' own reference checkpoints, whose tags are `pytorch`, `llama`,
three `arxiv:` ids and a license. The union's own top model has 24,460.

## Open the vault first

    mkdir -p ~/research/models/<topic> && cd ~/research/models/<topic>

Every path below is inside it, and the report is written there, not into a
session scratchpad. The first live run baked its report under `/private/tmp`,
where the owner could not open it and where the session deleted it. Scratchpads
are for intermediates nobody wants tomorrow; the report is the thing the run
exists to produce. `reference/vault-schema.md` lists what a finished vault
holds, and why `~/research/models/` sits beside the arxiv vaults rather than
inside them.

## Settle the want first

Ask a few questions, one at a time, until the want is one sentence the owner
agrees with. Write it to `query.txt` in the vault, then use it as the `QUERY`
argument below: it has to be the same string in both places that take one,
`mine.py harvest` and `bake.py render --query`. Nothing in this skill enforces
that, and `query.txt` is a record rather than a contract, since both still read
the sentence from the command line. One takes it as a positional argument and
the other as a required flag, and both are typed by the agent, so a wording
that drifts between the mine and the report's own title reports one search as
another with no error anywhere. The labelling prompt used to be a third place;
it no longer takes the want at all, because a label answers what an artifact is
and not whether it fits a search.

## Mine the vocabulary, do not pool it

    python3 scripts/mine.py harvest "QUERY" --want 500 --out mined.json
    python3 scripts/mine.py sheet mined.json --top 12 --out approval.md \
        --live-out live.json

Full-text search reads model cards and is the only thing that does, but it
saturates at 1,000 on eight of ten realistic queries and `skip=1000` returns
nothing. So it is a vocabulary mine, not a pool: it tells you the community
writes `dflash`, `eagle3` and `speculators`, and those walk to exhaustion.

Post `approval.md` in full and stop. That stop is the approval, and it holds
because an agent cannot author the owner's turn. The sheet carries the union,
the row count, the containment matrix, the case and separator variants, and the
language-code collisions, because per-arm counts alone do not distinguish seven
arms totalling 3,111 distinct models from seven totalling 1,727 with 58% overlap.

Three things on the sheet always need a ruling. Variants like `Eagle3` (13),
`MTP` (55) and `DFlash` (4) are disjoint populations holding NVIDIA's official
line, and mining cannot see them. A tag that collides with an ISO-639-3 code
(`mtp` is also Wichi Lhamtes Nocten) drags multilingual models into the arm. A
candidate that is a curated pipeline tag or a language code ranks high because
almost every model in a topical sample carries one, not because it describes
the topic: on the worked query `text-generation` came second and `en` third,
and each holds hundreds of thousands of models. Those are flagged, and a
candidate too large to walk at all is shown with a marker instead of a count
rather than dropped. Nothing is hidden from the ruling.

Always add `arxiv:<paper-id>` arms. One instrument is not enough to look at a
topic, and paper ids are what the arxiv skill already produces.

## Enumerate

    python3 scripts/enumerate.py sweep --arms arms.json --live live.json \
        --out recs.json --manifest manifest.json
    python3 scripts/enumerate.py lineage recs.json --out lineage.json

Write `arms.json` yourself once the owner has ruled: a JSON list of tag
strings, exactly the arms approved, including the `arxiv:<paper-id>` ones and
any case variant the sheet turned up. Not a dict, not the markdown table.

Walks sort by `createdAt`, always. The default sort keys the cursor on
`trendingScore`, which is recomputed while the walk runs, so records can be
skipped or repeated; `createdAt` keys it on the immutable `_id`, and hands you
the watermark for free. An arm that returns nothing stops the run, and so does
an empty arm list. Passing `--live live.json` from the sheet refuses the walk
outright when the approved arms hold more than 20,000 records between them:
that is the plan's escape from an arm nobody meant to approve at that size. A
walk that dies partway still writes what it fetched, marks the manifest
`partial` with the arm that failed, and exits non-zero. Never bake a partial
manifest; rerun the sweep.

## Floor, label, bake

    python3 scripts/floor.py apply recs.json --today YYYY-MM-DD --out kept.json --stats floor.json
    python3 scripts/label.py prompt --out label-prompt.md
    python3 scripts/label.py split kept.json --batch 100 --out batches/ \
        --cache ~/research/models/.labels.jsonl
    python3 scripts/label.py check kept.json labels.json
    python3 scripts/label.py learn kept.json labels.json \
        --cache ~/research/models/.labels.jsonl
    python3 scripts/mine.py residue mined.json recs.json --out residue.json
    python3 scripts/bake.py render --kept kept.json --labels labels.json \
        --manifest manifest.json --lineage lineage.json --floor floor.json \
        --query "QUERY" --out report.md --residue residue.json

The floor drops what is measurably dead or stale, never what is off-topic, and
it runs offline so moving the line costs zero requests. Its six constants are
measured, not chosen; they live in `floor.py` and a run does not move them. A
record whose `createdAt` cannot be read as a complete date is dropped too, but
under a third reason of its own, `unknown-date`, kept apart from the two
reasons that mean provably old and unused, so the breakdown never overstates
how much of the drop was actually staleness.

`label.py split` writes `batches/batch-000.json`, `batch-001.json` and so on,
plus `batches/cached.json`. Label each batch against `label-prompt.md` in turn,
then concatenate the batch results TOGETHER WITH `cached.json` into
`labels.json`, a single JSON list of objects each carrying `id`, `label` and
`why`. `check` reads that file, and it is the only thing standing between a
batch quietly returning 80 rows for 100 and a page that looks fine; it counts
cached rows too, so forgetting `cached.json` fails there rather than silently.

Labelling is what this skill actually spends. The first live run judged 852
rows, more than every request it made put together, so `--cache` reuses a
label whenever the artifact has not moved: the key is the repository id plus
its `lastModified`, and a moved timestamp sends that row back into a batch. Run
`learn` after `check` passes, never before, so a labelling that did not cover
its input cannot poison the store. The cache lives outside every vault, since
it is the one thing a run leaves for the next one.

The prompt carries no query, which is what makes that reuse sound rather than a
guess. A label answers what an artifact is and where it came from, never
whether it fits the search, so the same row is judged once and reused forever.
It also means the want has to be identical in two places rather than three.

Labelling never drops a row. That is what makes a dirty arm usable: `filter=eagle`
holds 67 draft models no other arm reaches alongside two unrelated NVIDIA
vision-language models, and a label lets both onto the page in different places.
`label.py check` must exit 0 before baking, because a silent drop is the one
catastrophic failure.

`--out` picks the format by extension and refuses any other, since silently
baking a page for someone who asked for markdown wastes the whole run. Render
`report.md`: the deliverable is ids, labels, counts and one-line reasons, which
markdown loses no structure carrying, and it diffs between runs and opens in
whatever the owner already reads in. `report.html` is the same content with
collapsible requantisation blocks and a dark theme; both are written from one
computed block list, so neither can show a model or a caveat the other does not.

Rows inside a family are ordered by 30-day downloads. That is the only number
that decides what is read first, and it claims nothing new: the floor already
deletes a row for having too few. Sections and families stay ordered by size,
which says which arm and which lineage are large, not which model is good.

`bake.py` puts no model in its path. Sections are arms, except that a category
arm renders as a residual and a zero-contribution arm gets none. Two arms that
each swallow the other completely are both zero-contribution, and any row that
survives under one of those and nowhere else still needs a page: a final
catch-all section holds whatever no rendered section claimed, so folding rows
by arm can never make one vanish from the report the way a silent label could.

`mine.py residue` closes the other gap: names the full-text mine already read
but that no approved arm's enumeration ever claimed, hydrated with the columns
`bake.py` needs. Its lookup treats a 401 or a 404 as gone-or-private either
way, since an anonymous caller cannot tell a deleted repo from a private one,
but anything else the wire returns is not folded into that guess; it is skipped
and reported back as a failure so the run's summary can say the result is short
rather than pretend it is complete. Feed that file to `bake.py render --residue`
and those rows get their own section, held out of every arm count and out of the
catch-all above, since they were never part of the arm population to begin with.
Those rows also passed neither the floor nor the labelling, and the section says
so on the page: an empty label there means never judged.
