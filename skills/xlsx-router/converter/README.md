# XLSX-convert

This is a utility to convert Excel XLSX files to JSON format. It supports only XLSX files and outputs JSF, [JSON spreadsheet format](https://github.com/jsfkit/types) ([see below](#output)).

The library will run in a browser as well as in server environments (Node, Deno, Bun, etc.).

This utility was developed as tooling for [GRID – The new face of spreadsheets](https://grid.is/), to which it owes a debt of gratitude.


## This fork

This is a fork of [`@borgar/xlsx-convert`](https://github.com/borgar/xlsx-convert)
5.6.2 (MIT). Everything below this section is upstream's documentation and still
describes the library accurately. The fork adds one thing on top: an `artifact`
command that writes a package a coding agent can answer from without opening the
original workbook.

    $ npm run build && node dist/cli.mjs artifact <file.xlsx> --out <dir>
    $ node --experimental-transform-types src/cli.ts artifact <file.xlsx> --out <dir>

Both produce byte-identical output, checked file by file over 28 real workbooks.
The first starts about three times faster and is what the calling skill uses.

It writes:

| File | What it holds |
| ---- | ------------- |
| `manifest.md` | Entry point. It opens with the verdict on whether the original is still needed, then the sheet list, the two-axis coverage ledger, the collected warnings, and the live defined names and tables. |
| `<sheet>.html` | One per sheet. Merges as `rowspan`/`colspan`, comments with resolved authors, and shape/image annotations placed on the cell they cover. |
| `<sheet>.jsonl` | Replaces the HTML past 20000 value-bearing cells. One JSON object per cell, with `<sheet>.meta.json` alongside it for the merges, shape annotations, comments, and a per-column index. |
| `sidecar.json` | Drawing geometry: covered cell range, left-to-right order within a shared band, overlap, containment, group membership, z order, connector endpoints. |
| `media/` | Extracted images, named `<original>-<sha1 prefix>.<ext>`. Annotations cite these paths. |

stdout carries one JSON object describing the run: the sheets and their files,
the counts with whether the count gate matched the original, every unsupported
part and unrepresented feature with its reason, the warnings, and
`needsOriginal`. Diagnostics go to stderr, so stdout can be piped into a parser.
The exit code is non-zero when anything is unsupported; the artifact is written
either way. Two runs of one input produce identical bytes, as do two timezones.

Inside a sheet:

- a date renders as `1987-11-19`, `1987-11-19T12:00:00` or `02:57:07` according
  to what its number format shows, with the serial kept in `data-serial`
- a cell or comment whose text changes under NFKC also carries the normalised
  form, so a search for `2026` finds `２０２６`; the verbatim text is never
  rewritten
- every drawing is annotated, not only the ones carrying text, because a shape's
  meaning is usually the range it covers

Fork-specific development notes, the design, and the measurements are indexed
in [_dev/README.md](./_dev/README.md). The decision ledger and its frozen prose
archive are indexed in [docs/decisions/README.md](./docs/decisions/README.md).


## Installing

The library is also provided as an NPM package:

    $ npm install @borgar/xlsx-convert


## Usage


```js
// import the converter
import xlsxConvert from '@borgar/xlsx-convert';

// read the file
const jsf = await xlsxConvert('path/to/workbook.xlsx', options);

// emit results
console.log(jsf);
```

This will emit a structure like this:

```js
{
  "filename": "workbook.xlsx",
  "sheets": [
    {
      "cells": {
        "A1": { "v": 12 },
        "B1": { "v": 123.1 },
        "A2": { "v": "Total" },
        "B2": { "v": 135.1, "f": "SUM(A1:B1)", },
      },
      "merges": [],
      "colWidths": [],
      "rowHeights": [],
      "hidden": 0,
      "name": "Sheet1"
    }
  ],
  "names": [],
  "styles": [
    { "font-size": 12 }
  ]
}
```

### <a name="output" href="#output">#</a> Output:

The [JSON spreadsheet format](https://jsfkit.github.io/types/) is similar to, but not compatible with the [CSF structure](https://github.com/SheetJS/sheetjs#common-spreadsheet-format) used by the [`xlsx` package](https://github.com/SheetJS/sheetjs).

Supported cell properties are:

| Cell. | Note |
|- |-
| `v` | Value of the cell in its correct type.
| `f` | An integer index into a list of formula expressions in R1C1-syntax, or an expression string in A1-syntax.
| `F` | The A1-style range of enclosing array if the formula is an array formula.
| `c` | A list of comments attached to the cell.
| `s` (optional) | Index of style information associated with the cell.
| `t` (optional) | A type for the value in the cell (this library only emits an `"e"` when the value is an error).
| `l` (optional) | A URL attached to the cell.

Only cells that have "relevant data" are emitted, which in praxis means cells that have such things as values, formula, and visible styles attached to them.


## Documentation

* The API is documented in [API.md](./API.md), generated by `npm run docs`.
* The JSF output is documented at [jsfkit.github.io](https://jsfkit.github.io/types/).
