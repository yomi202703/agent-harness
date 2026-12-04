# decisions in this repo

## Frozen prose ADRs

The dated prose ADRs now live in `_dev/archive/decisions/`. Every
`YYYY-MM-DD-*.md` file there is frozen. Do not append to them, do not migrate them into the unit form in the same change that introduced the form, and do not rewrite them. They remain the historical ledger for pre-unit decisions. Migration into unit form is a separate later job.

This is the freeze pointer for citations using the former
`docs/decisions/YYYY-MM-DD-*.md` paths. Resolve them by keeping the filename
and looking under `_dev/archive/decisions/`; `git log --follow -- <new-path>`
retains the history across the move (d-ah-20261007-011723).

The frozen prose files also contain self-references and other citations using
their pre-move `docs/` paths. Those citations describe the tree at the time of
writing; the relocation map below resolves them without rewriting the ledger.

## Other relocated documents

Other historical material formerly under `docs/archive/`, `docs/superpowers/` and `docs/views/`
is now under `_dev/archive/`, `_dev/archive/superpowers/` and
`_dev/archive/views/`, respectively. The former `docs/prior-art-rika-chan.md`
is `_dev/archive/prior-art-rika-chan.md`. Current guidance formerly at
`docs/HARNESS.md`, `docs/traces.md` and `docs/absorbed-agency-agents.md` keeps
its filename under `harness/global/reference/`. Append-only records retain
their original citations; use these paths or Git history to follow them.

## Where new decisions go

This repo has adopted the per-unit decision record form. Full format: `harness/global/reference/governance-decisions.md` (section "per-unit decision record").

- New decision units: `docs/decisions/units/{id}.json`
- New relation records: `docs/decisions/relations/{id}.json`

Each is one JSON object, created once and never rewritten (docs/specs/decisions-json.md), but for one change: `new_decision.py` writes `"relation": true` directly after the `id` of a unit a `supersedes` relation replaces, which says that a newer one exists (docs/specs/relation-auto.md). Read a decision with `python3 scripts/new_decision.py show <id>`, which follows its `supersedes` relations to the current answer to its question.

Namespace prefixes for this repo: decision ids use `d-ah-`, relation ids use `r-ah-`.

The first unit record is `docs/decisions/units/d-ah-20260726-001.json` (adoption of this form).

## Allocating an id

Never pick the id by hand and never read the directory for the next free number. Write the record with

```bash
python3 scripts/new_decision.py unit < body.md        # or: relation
```

where the body is the markdown field list with no title line and no `id` field; the script writes it as the record's JSON object under the id it allocates, and prints the path of the new record.

A unit that changes an earlier one is written with its relation by the same `unit` run: its body also holds one line, not indented, for each relation, `- supersedes: ID EXTENT DESCRIPTION` (EXTENT `whole` or `partial`), `- constrained-by: ID DESCRIPTION` or `- enabled-by: ID DESCRIPTION`. The run writes the unit and a relation record for each line, in one commit and landing where it commits, and prints the unit's path and then each relation's. `relation` links two units that both exist.

The id is `d-ah-YYYYMMDD-HHMMSS` taken from the clock at the moment the file is created, and the file is created with `O_EXCL`, so a name already in use fails the create and the script steps to the next free second. Reading the directory and adding one is the defect this replaces: the read happens when a session starts thinking and the write happens when it finishes, so the numbers it saw free have since been taken, and the redirect that wrote the file overwrote somebody else's record without saying so.

Existing records keep their `-NNN` sequence ids. Nothing is renumbered, and both forms validate.

## Checking a record

Run `python3 scripts/new_decision.py check` (the same validation as `python3 scripts/check_decision_records.py`) after adding anything under `units/` or `relations/`. It reads the format above and fails the whole set on a defect: exit 0 when clean, exit 1 with `path[:line]: message` on stderr. It also fails a staged change that rewrites or deletes a record that already exists, other than one that only adds the mark to a unit: the ledger is append-only, so a decision is corrected by a new record and a `supersedes` relation, and a rewrite nobody intended is the tail of an id collision. The frozen prose ADRs in `_dev/archive/decisions/` are outside its scope.
