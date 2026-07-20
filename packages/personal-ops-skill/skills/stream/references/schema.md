# Storage schema

## Root

```text
personal-ops/
├── CLAUDE.md
├── STATUS.md
├── INDEX.md
├── 00-inbox/
├── 10-ideas/
├── 20-work/
├── 30-reviews/
├── 40-investigations/
└── 90-system/
```

`CLAUDE.md` contains the read protocol. `STATUS.md` contains operational counts. `INDEX.md` is a generated projection.

`20-work/`, `10-ideas/promoted/`, and capsule-scoped `decisions/` are legacy roots. They hold records written before shaping and execution moved to grill and to per-repository governance. Keep them readable, indexable, and rebuildable; do not write new records into them. The shapes below still document them so existing capsules stay valid.

## Memory capsule contract

Use a capsule for an idea or project that must survive across sessions:

```text
<id>-<slug>/
├── meta.json
├── FRAME.md
├── STATUS.md
├── NEXT.md
├── decisions/
│   └── INDEX.md
├── sources/
│   └── INDEX.md
├── links/
└── archive/
```

Idea capsules also contain `QUESTIONS.md` and `BRANCHES.md`. Project capsules contain `tasks/{open,waiting,scheduled,done,dropped}` and `evidence/`.

- `FRAME.md`: identity, why, scope, non-goals, relations. Change rarely.
- `STATUS.md`: current understanding only. Rewrite; do not append history.
- `NEXT.md`: next question for an idea or next action for a project.
- `meta.json`: machine state and stable links. Markdown remains the reading surface.

Atomic tasks are JSON records rather than directories. A task that accumulates branches or decisions must become a project or idea capsule.

## Lifecycles

Ideas: `active -> parked | promoted | dropped`.

Projects: `active -> waiting | scheduled | done | dropped`.

Tasks: `open -> waiting | scheduled | done | dropped`.

Do not promote an idea without `outcome`, `done_when`, and `next_action`.

## Decisions

Place decisions under the capsule they affect, or under `90-system/decisions` for system-wide policy:

```text
decisions/
├── INDEX.md
└── capture/
    └── implicit/
        ├── CURRENT.md
        ├── current.json
        └── history/
            ├── D-....md
            └── D-....md
```

The stable target `capture.implicit` determines the path. `CURRENT.md` is the normal read model. `history/` is append-only audit material. Replacing a decision creates a history record and sets `supersedes` in the new current record.

The generated decision index contains target, active decision, one-line rule, and update time. Dates never determine retrieval.

## Multi-device writes

Use timestamp-and-random IDs instead of shared counters. Append events to device-specific daily shards:

```text
00-inbox/routed/<YYYY-MM-DD>.<device>.jsonl
```

Generated global indexes may be rebuilt after sync and are not conflict authority.

## Investigations and telemetry

An investigation is a time-bounded personal question, not a task:

```text
40-investigations/
├── INDEX.md
├── active/Q-.../
│   ├── meta.json
│   ├── FRAME.md
│   ├── STATUS.md
│   ├── HYPOTHESES.md
│   ├── EXPERIMENT.md
│   └── EVIDENCE.md
├── resolved/
└── parked/
```

Raw attention telemetry stays machine-local under `~/.local/share/personal-ops-telemetry/raw/`. Only the normalized allowlist is written to device-specific `00-inbox/pending/telemetry/*.jsonl` shards. The normalized schema contains timestamp, device, source, event kind, session/project/cwd identifiers, and a small allowlisted data object. It excludes prompt text, notification bodies, full URLs, screenshots, and audio.

Daily `EVIDENCE.md` and `EVIDENCE.json` files are rebuildable reductions under the matching review directory. They are not decisions or causal conclusions.
