# decisions in this repo

## Frozen prose ADRs

Every `YYYY-MM-DD-*.md` file in this directory (the dated prose ADRs that already exist) is frozen. Do not append to them, do not migrate them into the unit form in the same change that introduced the form, and do not rewrite them. They remain the historical ledger for pre-unit decisions. Migration is a separate later job.

## Where new decisions go

This repo has adopted the per-unit decision record form. Full format: `harness/global/reference/doc-governance-detail.md` (section "per-unit decision record").

- New decision units: `docs/decisions/units/{id}.md`
- New relation records: `docs/decisions/relations/{id}.md`

Namespace prefixes for this repo: decision ids use `d-ah-`, relation ids use `r-ah-`.

The first unit record is `docs/decisions/units/d-ah-20260726-001.md` (adoption of this form).

## Checking a record

Run `python3 scripts/check_decision_records.py` after adding or editing anything under `units/` or `relations/`. It reads the format above and fails the whole set on a defect: exit 0 when clean, exit 1 with `path[:line]: message` on stderr. The frozen prose ADRs in this directory are outside its scope.
