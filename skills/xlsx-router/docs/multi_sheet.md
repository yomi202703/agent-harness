# Multi-sheet handling

When a workbook has 2+ sheets, process every sheet independently. Never ask "which sheet". Never present a menu.

## Pipeline

1. `xlsx_artifact.sh` writes the manifest, the per-sheet output, the sidecar and the media in one call. Act on each sheet's `format` (`html` / `jsonl`) from the JSON on stdout - just execute each.
2. Create output directory at `<project>/data/<workbook_slug>/`.
   - `workbook_slug` = filename (no extension) sanitized: spaces/brackets/slashes → `_`, collapse runs, trim to 64 chars. Pass it as `--out`.
3. Sheet output names come from the converter, one per sheet, plus `<slug>.meta.json` for a `jsonl` sheet. Do not rename them: the manifest and the stdout JSON both cite them.
4. Always write `_manifest.md` at the workbook folder root (see `manifest.md` template). It sits beside the converter's own `manifest.md` and summarises across sheets; it does not replace it.
5. Report to user:
   - Output directory path
   - Manifest path
   - One-line summary per sheet
   - The converter's 原本要否 verdict, and any `unsupported` / `unrepresented` entry by name

## Do not ask the user for output destination

Unless:
- `data/` doesn't make sense for the current project (check CLAUDE.md / conventions)
- Workbook folder already exists with recent outputs → ask whether to overwrite

## Reporting to user

When done, in chat, tell the user:
- Absolute path to `_manifest.md` (the entry point)
- Absolute path to the output directory
- One-line summary per sheet (path, output file name, row count)

## Cross-sheet relationship detection (heuristic)

While processing, run these cheap checks:

- Shared column names (case-insensitive, trimmed): FK candidate
- Shared ID patterns (same regex across sheets): potential join key even if column names differ
- Reference-master pattern: one sheet has small unique set of values for a column; another sheet's values are a subset → master/detail candidate

For a `jsonl` sheet, the `<slug>.meta.json` column index gives each column's
first row, last row and value count without reading the records, which is enough
for the first two checks.

Record findings in `_manifest.md` under `Detected relationships (heuristic)`. Label every finding as heuristic: user must confirm before building JOINs. If nothing is found, write `なし` in that section. Do not omit the section.
