---
name: xlsx-router
description: Convert an existing `.xlsx` or `.xlsm` into structure-preserving HTML/JSONL/PNG plus coverage checks for LLM reading or extraction; not for spreadsheet authoring or editing.
---

# xlsx-router

`S=~/harness/agent-harness/skills/xlsx-router`. One command converts: `$S/scripts/xlsx_artifact.sh <file.xlsx>` writes the package (manifest, one file per sheet, sidecar, media) and prints one JSON report on stdout, `sheets[].format` naming each sheet's file kind. A refusal prints ERROR and NEXT lines: do what NEXT says. The script's header is its manual; the package's notation is in `$S/docs/artifact.md`, to read when a mark is unfamiliar. What is yours:

## Choices

1. **Where it goes.** Omit `--out`: the script writes `data/<slug>` under the working directory and derives the slug itself, and it refuses a directory that already holds files, so replacing one is the owner's word and `--force`. Pass `--out` only for the two exceptions in `$S/docs/multi_sheet.md`; do not ask otherwise.
2. **Trust the manifest.** Read `manifest.md` first. It opens with the verdict on whether the original is needed and names the missing part or feature when it is; do not re-decide it, and do not eyeball a large HTML to check it.
3. **Per sheet, by its `format`.** `html`: read the file and answer from it. `jsonl`: grep or read a slice, guided by the column index in `<slug>.meta.json` beside it in the package; never load it whole. A PNG render (`$S/scripts/xlsx_visual.py`) only when meaning lives in a layout the annotations cannot convey; `$S/docs/p6_visual.md` says when that is, and drawings alone are not a reason.
4. **Every sheet.** Process all of them; never ask which sheet or which format. With two or more, after reading them, write `_manifest.md` beside the converter's own from `$S/templates/manifest.md`, cross-sheet relationships marked heuristic as `$S/docs/multi_sheet.md` shows.
5. **Hygiene.** One workbook at a time; never print raw cell values into the chat (lengths, types, a first few characters).
6. **Report.** The output directory, the manifest path, one line per sheet, the verdict, and every entry of the report's `unsupported` and `unrepresented` lists by name. When the verdict says the original is needed, say so, name the part, and answer only what the package holds.

The downstream reader is a fresh LLM without the original: it must be able to answer from the package alone.
