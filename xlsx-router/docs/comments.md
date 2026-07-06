# Cell comments → anchored notes

`xlsx_comments.py` extracts cell comments and hands them to `xlsx_to_html.py`,
which renders each on its anchor cell as `〔コメント: 作者: 本文〕` (right after
the cell value, in the same `<span class="anno">` used for shape notes).

## Two comment systems

Excel has two, and a workbook can mix them:

- **Legacy comments / メモ** — `xl/comments{N}.xml`, linked from the sheet's
  `.rels` (rel type ending `/comments`). Author comes from the file's
  `<authors>` list by `authorId`. openpyxl can read these via `cell.comment`,
  but we parse the OOXML directly (same posture as `xlsx_drawings.py`) to
  control dedup and author resolution ourselves.
- **Threaded comments / スレッドコメント** — `xl/threadedComments/threadedComment{N}.xml`
  (rel type ending `/threadedComment`). Each `<threadedComment>` carries a
  `personId`; display names live in `xl/persons/person*.xml`. A thread is
  several `<threadedComment>` elements sharing one `ref` — kept in document
  order so root→reply reads correctly.

## Threaded-wins dedup

When you add a threaded comment, Excel ALSO writes a legacy comment on the same
cell as a back-compat shadow (often `"Author:\n\t\ttext"`). Emitting both would
duplicate the content. So per cell: if a `ref` has a threaded comment, the
legacy comment on that same `ref` is dropped. Cells with only a legacy comment
are unaffected.

## Anchoring & merges

Anchors are 1-indexed `(row, col)` from the comment's `ref`. If the anchor lands
on a merged non-anchor cell, `sheet_to_html` redirects the note to the merge
anchor (same path as shape notes). Comments anchored beyond the used grid fall
to the trailing `<ul class="drawings">` list as `〔コメント <ref>: …〕`.

## Coverage & limits

- The faithfulness hard gate checks source **cell values** only. Comments are
  additive and not gated — same as shape text. The manifest reports
  `comment_count` per HTML sheet so their presence is visible.
- **Huge (SQLite-path) sheets**: comments are not carried into materialization.
  The manifest flags `comments_dropped: true` (and logs a `[warn]`). Read such a
  sheet's comments directly with `xlsx_comments.py <file> --sheet "<sheet>"` if
  they matter.
- Rel types are matched by suffix, so namespace/version drift in the MS
  extensions doesn't break detection.

## Standalone

```bash
python3 ~/.claude/skills/xlsx-router/scripts/xlsx_comments.py <file.xlsx>
python3 ~/.claude/skills/xlsx-router/scripts/xlsx_comments.py <file.xlsx> --sheet "<sheet>"
```

Prints `{sheet: {"<A1 ref>": ["作者: 本文", ...]}}`.
