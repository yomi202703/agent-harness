# What the artifact carries

Read this when a mark in a sheet file is unfamiliar, or when a question is about something the HTML alone does not seem to hold. The converter copies structure verbatim: no header-guessing, no splitting choice cells, no collapsing merges; the consuming LLM interprets it. Carried over from SKILL.md on 2026-10-05, when that file was cut to the caller's choices.

## Per sheet

- `html`: the `.html` is the artifact. Headers, merged-label groups (`rowspan` / `colspan`) and transposed layouts reconstruct straight from it. Each cell carries `data-ref`.
- `jsonl`: the sheet was past 20000 value cells. One JSON record per line (`ref`, `v`, `f` as the formula text, `iso`, `nfkc`, `cf`); `<slug>.meta.json` beside it carries the sheet name, the merges, the shape annotations, the comments, the used range, the value-cell count, a per-column index (first row, last row, count) and `hasUnevaluatedCf`. The package reader streams bounded slices.

## Marks on cells

- Shapes and images: every one of them, as `〔図形: 種別=… 範囲=… media=… 左右=1/2 下のセルが空〕` on the cell it covers. `sidecar.json` holds the geometry behind those notes: covered range, left-to-right order within a shared band, overlap, containment, group membership, z order, connector endpoints. Two pictures anchored on the same cell are told apart there. See `drawings.md`.
- Comments: legacy and threaded, as `〔コメント: 著者: 本文〕` on the anchor cell, the author resolved through the people table. On a JSONL sheet they are in the meta file under `comments`. See `comments.md`.
- Dates: as `1987-11-19`, `1987-11-19T12:00:00` or `02:57:07`, with the original serial in `data-serial`.
- Formulas: the resolved text on the cell that carries one (`data-f`, `f` in JSONL), including a cell that takes its formula from a shared-formula anchor. This is how to answer where a number came from.
- Search: a cell or comment whose text changes under NFKC also carries `data-nfkc` (`nfkc` in JSONL), so a search for `2026` finds `２０２６`. The verbatim text is never rewritten.
- Conditional formatting: `cellIs` and `duplicateValues` are evaluated, and a matching cell carries `data-cf` (`cf` in JSONL) naming the fill the rule applies. Any other rule type is not evaluated; the sheet says so at its end and the ledger calls that type unrepresented. A rule whose formula cannot resolve is `inert`: it exists and colours nothing, so the absence of colour carries no meaning.
- Media: extracted under `media/`, named `<original>-<sha1 prefix>.<ext>`, cited by the notes that need them.

## The manifest

`manifest.md` opens with the verdict: 原本を開く必要はない, or この問いに触れるなら原本が要る followed by exactly which part or feature is missing. Its two-axis ledger is the coverage claim. The part axis is machine-complete: every ZIP part is classified by the relationship that reached it. The feature axis is hand-enumerated and says so in its own output. The count gate compares value cells, shapes, media, notes and threaded comments between the original and the package; stdout's `counts.countGateOk` is the same fact.

Known gaps, all named in the manifest when present: pivot tables and autofilter state are not shown, external links are not expanded, EMF images are not rasterised, charts are not rendered. Builtin number format ids 27-36 are locale-dependent and stay on their en-US reading, with a warning naming the count.

## The other scripts

- `xlsx_read.py <package>`: inventory, original-needed verdict and all named gaps, without cell values. `--sheet <name>` routes from the validated converter report to bounded HTML/JSONL slices; `--section metadata` reads JSONL merges, annotations, comments and column index in character slices. `nextOffset` and `more` drive pagination. `--check-coverage` refuses until each primary sheet has been sampled, then, for two or more sheets, generates `_manifest.md`; this does not certify exhaustive reading. `--relationships <file>` adds caller findings under an explicitly heuristic heading. See executable `--help` for bounds and examples. Given an original workbook instead, `xlsx_read.py <file.xlsx> --sheet <name> --range A1:H20 [--include-merges] [--format json]` reads one range of it with merges, for a gap the package names.
- `xlsx_materialize.py` then `xlsx_verify.py`: huge sheet to SQLite, for when SQL beats grep. Not part of the artifact. The verifier's verdict is the permission to answer from the SQLite; it refuses a short one.
- `xlsx_visual.py`: sheet to PNG through LibreOffice and poppler; `p6_visual.md` says when that is warranted, which is rarely.
- `xlsx_to_html.py`, `xlsx_drawings.py`, `xlsx_comments.py`, `xlsx_primitives.py`: a secondary Python converter; `xlsx_materialize.py` builds on its primitives and drawing extraction. It drops any shape without text, so it under-places drawings; it is not the entry point and refuses to be answered from when a sheet is not 100% faithful.
