# Rendering a sheet to PNG

The last resort, and rarer than it used to be. Reach for it only when the
meaning of a sheet lives in a layout that no annotation conveys.

## When it is warranted

The artifact already carries, for every drawing, the cell range it covers, its
left-to-right order within a band of drawings sharing the same rows, whether the
cells underneath are empty, its rotation and flip, its text when it has any, and
its connector endpoints when it has them. `sidecar.json` carries the overlap and
containment relations behind those notes. Most of what a picture of the sheet
used to be needed for is in there.

What is left:

- conditional formatting whose colour carries meaning and whose rule is not
  `cellIs` or `duplicateValues`, so the artifact does not evaluate it. The sheet
  says so at its end and the ledger names the type. A `cellIs` or
  `duplicateValues` match is already in the artifact as `data-cf` naming the
  fill, so it is not a reason to render.
- a chart, which is recorded as present but not rendered.
- an EMF image, which is extracted as a file but not rasterised, and which macOS
  Preview cannot display.
- a genuinely spatial composition that the covered ranges do not settle, where
  you have read the notes and the sidecar and still cannot answer.

Do not render because a sheet has drawings. That is no longer a signal.

## Pipeline

`xlsx_visual.py` runs:
1. `soffice --headless --convert-to pdf:calc_pdf_Export` (LibreOffice 26.x)
2. poppler's `pdftoppm -png -r <dpi>` renders each PDF page to PNG (default 150 DPI)

Two modes:
- workbook (default): one PDF for the whole workbook, pages under
  `<out_dir>/pages/page_NN.png`. Fast, but the sheet-to-page boundary must be
  inferred.
- `--per-sheet`: builds a one-sheet xlsx in a tempdir per sheet, so
  `<out_dir>/<sheet>/page_NN.png` is unambiguous. Slower; use it when sheet
  grouping matters, which is most of the time now that this tier is only reached
  for one specific sheet.

## Using the output

1. Read images one at a time, only the ones the current question needs. A sheet
   at 150 DPI costs roughly 1.5k to 2k input tokens per page.
2. Prefer `--per-sheet` for the one sheet you need.
3. The notes and `sidecar.json` remain the compact representation. The PNG
   supplements them; it does not replace them.
4. Page order is the natural reading order: left to right, then top to bottom.
   Wide sheets split vertically across pages.

## Failure modes

- Very wide or very tall sheets produce dozens of pages. A 7472-row sheet
  renders to 50 or more: do not. Read its JSONL and column index instead.
- DPI tradeoff: 150 DPI is readable for Japanese but large; 100 DPI halves the
  token cost and makes small text unreadable.
- LibreOffice sometimes leaves background `soffice` processes. If conversions
  start failing, `pkill soffice`.

## Why per-sheet mode edits the zip directly (do NOT change)

`_single_sheet_xlsx` rebuilds the per-sheet xlsx by rewriting `xl/workbook.xml`
through `zipfile`. It deliberately does not use `openpyxl.load_workbook().save()`,
because openpyxl discards shapes, text boxes and grouped drawings on save
("DrawingML support is incomplete and limited to charts and images only"). That
is exactly the content this tier exists to show. If you refactor it, verify with
a roundtrip: the shape count before and after must match.
