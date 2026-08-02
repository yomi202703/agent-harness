# Documentation governance: optional roles and finer rules

Conditional detail from the global working preferences. The four core roles (TODO, STATUS, decisions, archive) stay in the global doc; read this when a repo needs an optional role, when a decisions ledger grows large enough to split, when writing or adopting the per-unit decision record form, or when you need the "won't do" lookup rule.

## per-unit decision record (unit form)

The existing decisions role stays: append-only, never rewrite past entries, record why a choice was made and what happened. The unit form is a refinement of that role, not a fifth role. It exists because a prose ADR that bundles several decisions into one entry cannot support reversal detection, and because a future failure catalogue - (trigger condition, the question that would have caught it) - should be a projection of the decision record rather than something excavated from prose.

Two fields carry that projection: `unknown-then` (what was unknown at decision time, which becomes the catalogue question) and `retrigger` (when this decision becomes relevant again, which becomes the catalogue trigger). A field that cannot be filled honestly is recorded as UNKNOWN, never guessed. Fabricating `unknown-then` poisons the catalogue this form exists to feed.

### When a repo adopts the unit form

```structure
┌─ adopt path (open to any repo; adoption is per-repo and explicit)
│  a repo joins by placing the freeze pointer, never by a fleet-wide sweep
│  a repo without a pointer stays on the plain prose ledger and nothing moves it
│
│  freeze the existing prose ledger in place
│  │  do not migrate old entries here
│  │  migration is a separate later job so failure stays attributable
│  │
│  put new unit files beside the freeze, under a path the freeze pointer names
│  │  one file per decision, not blocks in a single ledger
│  │  (blocks grow when the writer is tired, which reproduces the defect)
│  │
│  put relation records in a sibling directory the freeze pointer also names
│  │  (subject-id, relation-type, object-id); never nest relations inside a unit
│  │
│  └ first new record should be the adoption decision itself
│     if the form cannot express its own adoption, the design has failed
```

The freeze pointer is a short README (or equivalent) next to the frozen ledger that says, in plain language, that old prose entries are frozen and that new decisions go to the unit path. Do not delete or rewrite frozen entries. The pointer is the switch and the only one: a repo is on the unit form once it carries one and on the plain prose ledger while it does not. Read that switch off the repo instead of assuming a form, and never convert a repo silently ── adoption is itself a decision, recorded as the first unit.

### Decision unit file

One markdown file per decision. Filename is `{id}.md`. The body is a field list, not free prose with optional headings. Every field below is required; use the literal token `UNKNOWN` when a value cannot be stated honestly. Two fields are the exception and can never be UNKNOWN: `id`, because a record with no identifier cannot be named by any relation, and a relation's `type`, because UNKNOWN is not a member of the closed relation-type list.

```structure
┌─ fields of one decision unit
│
│  id            stable, opaque, never reused
│  │              prefix with a short repo namespace (e.g. d-ah- for agent-harness)
│  │              then a date and a sequence: d-ah-20260726-001
│  │
│  question      the question that was decided - the question, not the answer
│  │              future situations are matched against the question
│  │
│  choice        the option taken
│  │
│  rejected      each rejected option, with the criterion that ruled it out
│  │              one bullet per option; empty only if none were considered
│  │              if none were considered, write UNKNOWN rather than inventing
│  │
│  unknown-then  what was unknown at the time this was decided
│  │              projects to the failure-catalogue question
│  │
│  retrigger     conditions under which this decision becomes relevant again
│  │              projects to the failure-catalogue trigger
│  │
│  confirmation  how you would check the decision is actually being followed
│  │              not whether it was right; whether it is in force
│  │              (from 2026-07-31)
│  │
│  provenance    when; who (human / LLM / code, named if known); what it rested on
│  │              basis may be a path, a conversation date, a measured fact
│  │              model= names the model that wrote it, or UNKNOWN
│  │              (model= from 2026-07-31)
│  │
│  └ a field that cannot be filled honestly is UNKNOWN, never guessed
```

A requirement added after records already exist binds only records dated on or
after the day it was adopted, and the date is read off the record id. The ledger
is append-only, so a frozen record cannot grow a field it was never written
with; a flat requirement would either fail the whole back catalogue or force an
edit the form forbids. `scripts/check_decision_records.py` holds the cutoffs in
`VERSIONED_UNIT_FIELDS` and `VERSIONED_PROVENANCE_KEYS`. Do not read the date
off `provenance` (prose the author typed, editable until commit) or off the
file's mtime (a fact about the filesystem, not about the decision).

Minimal shape a writer can copy:

```markdown
# d-ah-YYYYMMDD-NNN

- id: d-ah-YYYYMMDD-NNN
- question: ...
- choice: ...
- rejected:
  - option A ── criterion that ruled it out
  - option B ── criterion that ruled it out
- unknown-then: ...
- retrigger: ...
- confirmation: ...
- provenance: date=YYYY-MM-DD; actor=...; model=...; basis=...; kind=human|llm|code|mixed
```

Do not add free-form sections that re-bundle several decisions into one file. If two questions were decided, write two unit files and, when one depends on the other, a relation record.

### Relation record file

Relations are independent records. Nesting a relation inside a decision unit is the defect this form rejects: it makes edges unaddressable and makes supersession something a reader has to infer from prose.

```structure
┌─ fields of one relation record
│
│  id        stable, opaque, never reused
│  │          prefix with a short repo namespace (e.g. r-ah- for agent-harness)
│  │
│  subject   id of the decision that holds the relation (the later or active one)
│  type      one of: supersedes | constrained-by | enabled-by
│  object    id of the other decision
│  │
│  provenance  when; who; what it rested on (same shape as a unit's provenance)
│  │
│  └ type meanings
│     supersedes      subject replaces object        ← reversal detection is this edge
│     constrained-by  object narrowed subject's options
│     enabled-by      object made subject possible
```

Minimal shape:

```markdown
# r-ah-YYYYMMDD-NNN

- id: r-ah-YYYYMMDD-NNN
- subject: d-ah-...
- type: supersedes
- object: d-ah-...
- provenance: date=YYYY-MM-DD; actor=...; basis=...; kind=human|llm|code|mixed
```

One relation per file. If a decision both supersedes one prior decision and is constrained by another, write two relation files. Reversal detection reads `type: supersedes` edges; it does not parse prose.

### What the unit form deliberately does not change

- Append-only: never rewrite a past unit or relation. Correct a mistake by a new unit plus a `supersedes` relation.
- Ledgers and archives never decay (see agent-harness `docs/traces.md`).
- Topic split of a large pre-unit prose ledger remains available during transition (next section). Once a repo is on the unit form, split is unnecessary: each unit is already one file.

## decisions ledger split (once large)

- decisions may be split into one append-only file per topic (mirroring the repo's modules) once a single ledger grows large enough to bloat context on read: the point of the split is that you open only the relevant topic file, not the whole history. When split, freeze the pre-split monolith in archive and route new entries to the topic files; pointers name the topic (e.g. "decisions/<topic> <date>"). Routing a new entry to its topic is the writer's (the AI's) judgment call; do not ask the user which file, default to the cross-cutting bucket when unsure. This rule applies to pre-unit prose ledgers. A repo on the unit form does not need it.

## optional roles (a repo takes one only when it needs it)

The 5th role, narrative, is repo-local (a durable, append-only frozen flow of settled decisions), which is why this list numbers bugs 6th and sources 7th.

- bugs (任意・第6の役) = 症状台帳。1件1md、修正しても消さない ── 直った症状の並びが、次に同じ形を踏むかどうかの唯一の証拠だから。以前はここに teardown の scar 辞書という消費者がいたが、その線は 2026-08-01 に消えている(d-ah-20260801-001)。機構(コード)を更新したら、その機構を説明する doc も同じ commit で更新する。「機構更新=関連ドキュメント同時更新」を1つの単位にし、号令を待たない。
- sources (optional, 7th role) = origin index for material that came from outside. One line per item: what it is and where it came from (project, license), and whether it was borrowed or deliberately passed over. Passed-over items earn a line too: the evidence of a sweep is usually a clone directory that will not survive, and the index is what remains of it. Do NOT record what was changed locally: git already holds the diff, and a "what we changed" field rots on the next edit and starts lying. A source line is write-once and stays true.

## the "won't do" lookup

- A "won't do" is recorded in decisions only (the dated call, with rationale) and removed from TODO; do NOT keep a "won't-do" index in TODO (it duplicates decisions and bloats the queue). When you need the list of rejected items to avoid re-proposing one, grep decisions (and archive) for the dated "won't do" calls before proposing. Under the unit form, a "won't do" is an ordinary unit whose `choice` states the rejection; grep `docs/decisions/units/` (or the path the freeze pointer names) the same way.
