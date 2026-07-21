# File-mediated traces: deposit / sense / decay

Convention for asynchronous, file-mediated coordination across sessions and
skills. One run leaves a mark in a file; a later run reads the local marks and
acts on them; stale marks expire and are cleaned. No message bus, no central
dispatcher, no direct handoff. This is a blackboard-plus-gc pattern and claims
no traffic amplification or emergent optimization; the deposit/sense/decay
shape is the whole convention.

## Deposit

A trace is a small file (or file section) written at the end of a run. Every
trace format carries, explicitly or by documented convention:

- writer: which tool/skill wrote it.
- date: when it was written (ISO timestamp or date).
- ttl: how long it stays authoritative (hours/days), when the trace decays.
  Fold-on-read traces (consumed and emptied, like strikes) may omit ttl.
- consumer: who is expected to sense it (a skill, a loop phase, the owner).
- fold rule: what the consumer does to mark it handled ── truncate it, overwrite
  it, or let it expire. A sensed trace must not keep re-firing forever.
- schema (machine-read JSON/JSONL traces only): an integer stamped on every
  deposit, bumped when the trace shape changes. Prose ledgers (STATUS, decisions)
  are exempt ── a human or model reads those adaptively.

A machine-read trace is deposited atomically: write a sibling tmp file, then
rename/replace it over the target. A crash mid-write then leaves either the
prior trace or nothing ── never a torn interior a later sense would have to eat.

## Sense-and-act

A run senses before it acts: read the traces in scope at start, act on the
fresh ones, ignore the expired ones. Sensing an expired trace as if fresh is
the defect this convention exists to prevent ── check date+ttl before trusting.

Corruption is not staleness. A torn or absent trace regenerates silently ──
that is decay ── but a machine-read trace the consumer cannot use for a knowable
reason (an unknown schema from a newer writer, or well-formed data that is not a
valid trace) is surfaced, not swallowed: silently treating a real corruption as
a cold start hides the defect. Across a schema change, sense migrates an older
trace forward or ignores it, and ignores a newer one rather than misparse it
field-for-field.

## Decay

Expiry is what keeps the medium honest: an expired trace is ignored and may be
overwritten or garbage-collected without ceremony. Decay applies to STATE and
SIGNAL traces only.

Out of scope, never decays: decisions ledgers (append-only, permanent), and any
archive/frozen-history role. Those are governance records, not traces; nothing
in this convention licenses expiring or truncating them.

## Conforming instances

Already conforming:

- ivy strikes (`.ivy/*.strikes.md`): writer = the ivy view page, consumer = the
  session at start; fold rule = read, fold into the docs, truncate to 0. A
  fold-on-read trace with no ttl.
- vault freshness TTL (arxiv `refresh_ttl` frontmatter + `trawl gc`):
  writer = the ingesting cycle, consumer = the next cycle's P0; decay = TTL
  expiry reopens the node as frontier, gc prunes unreferenced raw artifacts.

New (first deposit designed under this convention):

- gate verdict (`<vault>/gate-verdict.json`): writer/date/ttl_hours/consumer are
  literal JSON fields; consumer = the loop's P0 pre-cycle / P5 pre-conclusion
  consult, which surfaces an unexpired verdict as `previous_verdict`; fold rule =
  overwritten by the next run, expired traces are ignored and regenerated. RETIRED
  as a live mechanism: its writer `scripts/gate.py` went to
  `skills/arxiv/_dev/archive/loop/` with the unattended loop, and nothing writes
  these files now (two stale ones survive under `~/research/`). Kept here because
  the field layout is still the worked example this convention was designed from.
