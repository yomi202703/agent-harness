---
name: xlsx-router
description: >-
  Convert an existing business .xlsx into a faithful, LLM-readable artifact for reading/extraction (not authoring). One command writes a manifest plus one structure-preserving HTML per sheet (merges→rowspan/colspan, date serials→ISO, every shape and image→a note on the cell it covers with its media path, cell comments→anchored notes, full-width text→a searchable side key); oversized sheets go to JSONL with a column index; layout/diagram sheets to PNG on request. A two-axis coverage ledger names anything the artifact does not represent, and a count gate compares the artifact against the original on cells, drawings, media and comments. Use when asked to read, extract from, summarize, or convert/ingest a spreadsheet (.xlsx/.xlsm) for an LLM: especially complex Japanese business workbooks with merged cells, multi-tier headers, transposed layouts, cell comments, or embedded drawings. Not for creating or editing spreadsheets.
---

# XLSX → LLM-native converter

The converter copies structure verbatim: no header-guessing, no splitting choice cells, no collapsing merges; the consuming LLM interprets it.

## Workflow

1. Convert (one call = convert + write + self-verify):
   ```bash
   ~/.claude/skills/xlsx-router/scripts/xlsx_artifact.sh <file.xlsx> --out data/<workbook_slug>
   ```
   stdout is one JSON object: `sheets` (name, file, format, rows, cols, recordedCells, shapes, comments), `counts` (with `countGateOk`), `unsupported`, `unrepresented`, `warnings`, `needsOriginal`, `exitCode`. Diagnostics go to stderr. Exit is non-zero when a ZIP part is unsupported; the artifact is written either way.

2. Read `data/<workbook_slug>/manifest.md` first. It opens with the verdict: either 原本を開く必要はない, or この問いに触れるなら原本が要る followed by exactly which part or feature is missing. Do not re-decide what it settled.

3. Act per sheet:
   - `html` → the `.html` is the artifact; read it to answer. Headers, merged-label groups (rowspan/colspan), and transposed layouts reconstruct straight from it.
   - `jsonl` → the sheet was past 20000 value cells. One JSON record per line (`ref`, `v`, `f` as the formula text, `iso`, `nfkc`, `cf`); `<slug>.meta.json` beside it carries the sheet name, the merges, the shape annotations, the comments, the used range, the value-cell count, a per-column index (first row, last row, count), and `hasUnevaluatedCf`. Grep or read a slice; do not load the whole file.
   - A PNG render (`xlsx_visual.py`, `docs/p6_visual.md`) is for the case where meaning depends on layout that the annotations cannot convey. Every shape is already annotated with the range it covers and its left-to-right order, so this is rarer than it used to be. Expensive; one sheet at a time.

4. Multi-sheet: process every sheet; write `_manifest.md` from `templates/manifest.md` (see `docs/multi_sheet.md`). Never ask "which sheet" or "which format".

## What the artifact carries

- Shapes and images: every one of them, as `〔図形: 種別=… 範囲=… media=… 左右=1/2 下のセルが空〕` on the cell it covers. `sidecar.json` holds the geometry behind those notes: covered range, left-to-right order within a shared band, overlap, containment, group membership, z order, connector endpoints. Two pictures anchored on the same cell are told apart there.
- Comments: legacy and threaded, as `〔コメント: 著者: 本文〕` on the anchor cell, author resolved through the people table. On a JSONL sheet they are in the meta file under `comments`.
- Dates: as `1987-11-19`, `1987-11-19T12:00:00` or `02:57:07`, with the original serial in `data-serial`.
- Formulas: the resolved text on the cell that carries one (`data-f`, `f` in JSONL), including a cell that takes its formula from a shared-formula anchor. This is how to answer where a number came from.
- Search: a cell or comment whose text changes under NFKC also carries `data-nfkc` (`nfkc` in JSONL), so a search for `2026` finds `２０２６`. The verbatim text is never rewritten.
- Media: extracted under `media/`, named `<original>-<sha1 prefix>.<ext>`, cited by the notes that need them.

## Notes

- The manifest's two-axis ledger is the coverage claim. The part axis is machine-complete (every ZIP part is classified by the relationship that reached it). The feature axis is hand-enumerated and says so in its own output.
- Conditional formatting: `cellIs` and `duplicateValues` are evaluated, and a matching cell carries `data-cf` (`cf` in JSONL) naming the fill the rule applies. Any other rule type is not evaluated; the sheet says so at its end and the ledger calls that type unrepresented. A rule whose formula cannot resolve is `inert`: it exists and colours nothing, which is worth knowing because it means the absence of colour carries no meaning.
- Known gaps, all named in the manifest when present: pivot tables and autofilter state are not shown, external links are not expanded, EMF images are not rasterised, charts are not rendered. Builtin number format ids 27-36 are locale-dependent and stay on their en-US reading, with a warning naming the count.
- Hygiene: one file at a time; never print raw cell values (use `len`/`type`/first ~20 chars); trust the manifest, don't eyeball huge HTML.

## Scripts

- `xlsx_artifact.sh`: the entry point. Wraps the xlsx-jsf converter (`~/harness/xlsx-jsf`, or `XLSX_JSF_HOME`), rebuilding its bundle when a source file is newer.
- `xlsx_visual.py`: sheet → PNG (`docs/p6_visual.md`)
- `xlsx_read.py`: ad-hoc range read with merges
- `xlsx_materialize.py`: huge sheet → SQLite, for when SQL beats grep. Not part of the artifact: the artifact is text so it needs no extra tool.
- `xlsx_verify.py <xlsx> <sqlite>`: xlsx ↔ SQLite fidelity check (positional args)
- `xlsx_to_html.py`, `xlsx_drawings.py`, `xlsx_comments.py`, `xlsx_primitives.py`: the previous Python converter, kept for comparison and for the two paths above. It places 35 of 484 drawings where the current converter places all 484, because it drops any shape without text; do not use it as the entry point.

Downstream consumer: a fresh, cache-cleared LLM - it must answer from the artifact alone, without the original xlsx.
