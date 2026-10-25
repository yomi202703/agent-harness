# Multi-sheet interpretation

`xlsx_artifact.sh` checks its converter inventory against every workbook sheet,
including hidden sheets, and saves `report.json`. The bounded package reader
routes by each sheet's format and tracks primary-file sampling. Its executable
`--help` describes pagination, metadata access and `--check-coverage`, which
generates `_manifest.md` from the complete inventory. The converter's
`manifest.md` remains the authority for the original-needed verdict.

Sampling proves that a sheet was accessed, not that its contents were understood.
Choose further slices and metadata based on the question. When comparing sheets,
consider shared column names (trimmed and case-insensitive), repeated ID patterns,
and a small unique master set that contains another sheet's values. A JSONL
companion's column index gives first/last row and count; it does not prove that
two columns have the same values or are safe to join.

Supply findings with the reader's `--relationships <file>` option after assessing
them. The generated manifest labels those findings heuristic; human confirmation
is needed before building joins. Without supplied findings, it says relationships
are unassessed rather than claiming none exist.

An exceptional output location is a caller choice: project conventions may make
`data/` unsuitable, or recent outputs may warrant preservation elsewhere.
Replacing existing outputs requires the owner's authority.
