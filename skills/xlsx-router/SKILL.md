---
name: xlsx-router
description: Convert an existing `.xlsx` or `.xlsm` into structure-preserving HTML/JSONL/PNG plus coverage checks for LLM reading or extraction; not for spreadsheet authoring or editing.
---

# xlsx-router

Entry point: `~/harness/agent-harness/skills/xlsx-router/scripts/xlsx_artifact.sh <file.xlsx>`. Executable `--help` describes conversion, bounded package reading, coverage checks and reporting. Package notation: `docs/artifact.md` beside this skill.

## Choices

1. Choose an exceptional destination when the project's conventions make `data/` unsuitable, or existing recent outputs should be preserved elsewhere. Replacement needs the owner's authority.
2. Decide whether the question depends on layout beyond the annotations. Use `scripts/xlsx_visual.py` when it does; drawings alone are insufficient reason. `docs/p6_visual.md` explains this judgment.
3. Interpret cross-sheet relationships as heuristic findings, with human confirmation before building joins. Decide which slices establish enough evidence for the question; a sampling coverage check cannot establish understanding. `docs/multi_sheet.md` describes relationship interpretation.
4. In chat, protect workbook content: describe cell lengths, types or short prefixes instead of disclosing raw cell values. The reader's source-content slices are for local interpretation; a script cannot police your final wording. Report the summary's output directory, manifest path, one line per sheet, every named gap and the original-needed verdict, and answer only what the package represents.

The downstream reader is a fresh LLM without the original: it must be able to answer from the package alone.
