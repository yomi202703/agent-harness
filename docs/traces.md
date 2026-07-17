# File-mediated traces: deposit / sense / decay

Convention for asynchronous, file-mediated coordination across sessions and
skills. One run leaves a mark in a file; a later run reads the local marks and
acts on them; stale marks expire and are cleaned. No message bus, no central
dispatcher, no direct handoff. (Origin: the reduced-scope stigmergy idea in the
superdeepresearch agent-design vault, adopted 2026-07-17 ── deliberately WITHOUT
any traffic-amplification claim; this is a blackboard-plus-gc pattern, and the
biology only contributed the deposit/sense/decay shape.)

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

## Sense-and-act

A run senses before it acts: read the traces in scope at start, act on the
fresh ones, ignore the expired ones. Sensing an expired trace as if fresh is
the defect this convention exists to prevent ── check date+ttl before trusting.

## Decay

Expiry is what keeps the medium honest: an expired trace is ignored and may be
overwritten or garbage-collected without ceremony. Decay applies to STATE and
SIGNAL traces only.

Out of scope, never decays: decisions ledgers (append-only, permanent), and any
archive/frozen-history role. Those are governance records, not traces; nothing
in this convention licenses expiring or truncating them.

## Conforming instances

Already conforming (recognized retroactively, no change needed):

- ivy strikes (`.ivy/*.strikes.md`): writer = the ivy view page, consumer = the
  session at start; fold rule = read, fold into the docs, truncate to 0. A
  fold-on-read trace with no ttl.
- vault freshness TTL (superdeepresearch `refresh_ttl` frontmatter + `trawl gc`):
  writer = the ingesting cycle, consumer = the next cycle's P0; decay = TTL
  expiry reopens the node as frontier, gc prunes unreferenced raw artifacts.

New (first deposit designed under this convention):

- gate verdict (`<vault>/gate-verdict.json`, written by superdeepresearch
  `scripts/gate.py`): writer/date/ttl_hours/consumer are literal JSON fields;
  consumer = the loop's P0 pre-cycle / P5 pre-conclusion consult, which surfaces
  an unexpired verdict as `previous_verdict`; fold rule = overwritten by the
  next run, expired traces are ignored and regenerated.
