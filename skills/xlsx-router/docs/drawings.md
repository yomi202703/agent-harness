# Shapes and images in the artifact

Every drawing reaches the artifact. There is no "has drawings" flag to act on,
because there is no path where a drawing is silently absent: the count gate
compares the number of `pic` / `sp` / `cxnSp` / `grpSp` elements in the original
against the number of records written, and reports the pair in `counts` on
stdout.

This is the difference from the previous Python converter, which annotated only
shapes carrying text. Measured on 28 business workbooks: it placed 35 of 484.
The other 449 are ellipses over fields, arrows between boxes, pasted screenshots
spanning empty cells. Their meaning is where they sit, not what they say.

## What a note looks like

On the cell a drawing covers:

```
〔図形: 種別=bitmap 範囲=E2:F3 media=media/image1-c0eed979.png 左右=1/2 下のセルが空〕
```

- `種別`: `bitmap` / `shape` / `connectionShape` / `group` / `chart`
- `範囲`: the cell range the drawing covers, derived from the anchor rectangle
  and the resolved column widths and row heights, not from the anchor cell alone
- `media`: relative path to the extracted file. Open it with the Read tool when
  the surrounding text cannot answer the question. Read handles images natively.
- `左右=1/2`: position within a band of drawings sharing the same rows. This is
  the whole reason the geometry layer exists: two pictures anchored on the same
  cell differ only in `colOff`, and per-cell recording loses the ordering.
- `下のセルが空`: every cell under the covered range is empty, so the picture is
  the content there rather than decoration over data.
- rotation, flip, shape text and connector endpoints appear when present.

A drawing whose anchor does not resolve to a finite rectangle is listed at the
end of the sheet as 位置不明 rather than given a plausible range.

## sidecar.json

The notes are rendered from `sidecar.json`, which holds the geometry itself:

```
sheets: { "<sheet name>": { items: [...], relations: {...} } }
```

Each item carries `id`, `kind`, `coverage` (A1 range), `rect` (points), `z`
(document order), `coversEmptyCells`, and optionally `groupId`, `mediaId`,
`mediaPath`, `desc`, `text`, `rotation`, `flip`, `connection`,
`geometryUnavailable`.

`relations` carries three lists of ids: `sameBand` (groups sharing rows, ordered
left to right), `overlaps` (pairs, stable order), `contains` (`[outer, inner]`).

Read the sidecar when you need the relationship between drawings rather than the
drawings themselves: which arrow connects which two boxes, which label sits
inside which frame, which of three pictures is the middle one.

## Groups

A group's children are placed inside the group's box, as a fraction of the
group's `chOff` / `chExt` child coordinate space. They do not inherit the
group's rectangle: that would stack every child on the group and give them all
its covered range. Group membership is kept in `groupId`, and the group itself is
excluded from overlap and containment relations, since a container overlapping
its own children says nothing.

## Edge cases

- `mc:AlternateContent`: `mc:Choice` is preferred, `mc:Fallback` is the fallback.
- Connectors usually carry no logical endpoints. Real workbooks draw arrows by
  coordinates, so `stCxn` / `endCxn` are read when present and the proximity and
  overlap relations carry the rest.
- Charts: none in the measured corpus. A chart drawing is recorded as an item of
  kind `chart` and the feature ledger names charts as unrepresented.
- EMF: extracted as a file like any other image, not rasterised. macOS Preview
  cannot display it. The feature ledger names it.
- VML: comment chrome. Classified by reading its `ObjectType`, not by its name:
  `Note` only means it carries nothing the artifact needs, anything else makes
  the part unsupported and the manifest says so.
