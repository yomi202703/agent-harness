# repo 別の裁定

Open only the section for a repository in this run's scope. Skip the rest.

A repository's own documents hold its primary truth. What lives here is what reading the repository does not produce: the owner's rulings, approved exemptions, and facts about the world the repository cannot state. The placement test, applied to every line before it is added: something a run would learn by looking at the repository for thirty seconds does not belong here; something a run would wrongly correct without the note does. A line describing a repository rather than adjudicating it is in the wrong file.

## Ivy (`~/Projects/ivy`)
Primary truth is ivy's own docs: invariants and the four roles in `CLAUDE.md`, the API contract at the head of `templates/ivy-serve.py`, the design in `_dev/architecture.md`. App internals are not copied here.

ivy is a pure viewer (serve, plus strike injection at delivery). The methodology skill and the baking mechanism (rebake, view-rules, the bakers and their gates) are gone, so a `skills/ivy/…` spelling in an older document is a record and not a live path. The only executing asset for visual design is agent-harness's `harness/design-guard/`.

The untracked `.ivy/*.html` (stream, selfmodel, attention, foundation) are frozen output from the removed bakers: leave them. Only the tracked views are a human surface, and `git ls-files .ivy` is what says which those are. Repairing one means reading the body, not the heading comment.

## lab_akatsuki_pipeline
pipeline_13's freeze (the verification reference arm) was lifted by owner ruling. Changes are adjudicated case by case from there, and the default of deferring to what was handed forward does not apply.

Renaming the four-role directories to `docs/` is explicitly refused by this repository. Do not propose it.

The old convention of committing `.ivy` views is withdrawn. The reading surface is on the `<module>/成果物/` side.

`leak_scan --tracked` raises two DATAFILE warnings (`deploy/db/tables.csv`, `_shared/rules.db`) and both are passed by owner ruling. Two tracked PII files were removed from the index and kept on disk. Removing them from history needs `git-filter-repo` and a force push to Bitbucket, which waits on the owner.

Bold emphasis and em-dashes in TODO and STATUS are the owner's own prose. Unless the line was added by this run, surface it rather than repairing it.

aegis governs itself under `aegis/成果物/`. A pipe13-side run does not raise aegis's references to its removed layer (`axes/`, `judges/`, `engine.py`, `brain.md`).

## MSprimary (`~/Projects/MSprimary`)
133 real data files are uncollected: 36 application-form PDFs under `data/sampledata/` and the answer data. The procedure is `_dev/migration-2026-07-23/RECOVERY-ORDER.md`, run on the original machine. Reading every absent reference in this repository as stale is therefore wrong: the collection list is deliberate, and `SPEC_XLSX` at `OCRエンジン/scripts/spec_overlay.py:32` is waiting on the same collection.  <!-- detect-ok: the date is inside a directory name, not a history record -->

`.git.broken` and `_dev/migration-2026-07-23/` are the quarantine and the diagnosis from the history loss. They stay until collection is finished and every gate passes.  <!-- detect-ok: the date is inside a directory name, not a history record -->

The repository's own CLAUDE.md is the kind that says not to trust it too far and to look at the tree first.

The vault at `/Users/Shared/msvault` (owned by msscorer, mode 700) is recorded in the ledger as removed and is physically still present. Teardown needs sudo and is owner work, so the vault ritual scripts under `wall/` are tools until the physical removal happens, not residue. <!-- leak-ok: fixed path of a pending-removal vault in a shared area, not a personal home; the next run uses it to confirm presence -->

The lint lines from `audit.py check` (four-or-more digits, example, the twenty existing prompts) are advisory and pre-existing. Only a tamper line is actionable, and a legitimate change to worker or audit is re-frozen with `audit.py baseline`.

## xlsx-jsf (`~/harness/xlsx-jsf`)
The TODO opens by declaring that rationale never lives there while every Active item carries its reason. The divergence from global is unrecorded in decisions and unadjudicated, so whether to fold it or record it is the owner's. Do not raise it as a new finding each run.

The measurement corpus is scattered across live working directories outside the repository with no index. Building that index is a P1 in the TODO.

## dotfiles
The leak_scan email pattern matching a `git@github.com:` clone URL is resolved. Do not raise it again.
