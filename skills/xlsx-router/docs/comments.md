# Cell comments in the artifact

Rendered on the anchor cell, right after the cell value:

```
〔コメント: 著者: 本文〕
```

The count gate compares the number of comments in the original against the number written, and reports the pair in `counts` on stdout. A comment cannot go missing without the gate saying so.

## Two comment systems

Excel has two, and a workbook can mix them.

- Legacy comments / メモ live in a part reached by a `comments` relationship
  from the sheet. Producers place them at `xl/commentsN.xml` or under
  `xl/comments/`, and the converter follows the relationship rather than a path,
  so both work. The author comes from the part's own `<authors>` list.
- Threaded comments / スレッドコメント live in a part reached by a
  `threadedComment` relationship. Each carries a `personId`, and the display
  name comes from the people table; when it cannot be resolved the `personId` is
  shown rather than an invented name. A thread is several entries sharing one
  `ref`, kept in document order so root then reply reads correctly.

## The back-compat mirror

When you add a threaded comment, Excel also writes a legacy comment on the same cell whose author is `tc={GUID}`. Emitting both would duplicate the content, so a mirror is dropped when a threaded comment on the same sheet has the same `ref`.

It is not dropped otherwise. A workbook can carry several comments parts and no threaded comments part at all, and the mirrors are often the substantive text while the notes beside them are one line. An orphaned mirror is kept, with an empty author, because its own text opens with the display name and `tc={...}` is not a person.

## Anchoring

The anchor is the comment's `ref`. When it lands on a merged non-anchor cell the note is redirected to the merge anchor, the same path shape notes take. A comment anchored beyond the used grid is listed at the end of the sheet.

## Search

A comment whose body changes under NFKC also carries the normalised form in `data-nfkc`, so a search for `2026` finds a comment written with full-width digits. The body itself is never rewritten.

## Oversized sheets

A sheet past 20000 value cells goes to JSONL. Its comments are in `<slug>.meta.json` under `comments`, one entry per comment with `ref`, `author`, `text`, and `nfkc` when the text needs it. They are not dropped, and there is no `comments_dropped` flag because there is no loss to flag. The count gate counts what was written to disk, not the converted workbook in memory, so a comment missing from the JSONL path shows up as a gate failure.
