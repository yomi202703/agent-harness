import type { GridSize, Worksheet } from '@jsfkit/types';

const DEFAULT_COL_WIDTH = 64;
const DEFAULT_ROW_HEIGHT = 20;

/** Excel's own ceiling, used only to stop a walk that would otherwise not end. */
const MAX_TRACKS = 1_048_576;

export type SheetGrid = {
  columnEdge (index0: number): number;
  rowEdge (index0: number): number;
  columnAt (px: number): number;
  rowAt (px: number): number;
  columnWidth (index0: number): number;
  rowHeight (index0: number): number;
};

/**
 * Build a size lookup over a run-length encoded track list.
 *
 * `GridSize.start` and `GridSize.end` are 1-based and inclusive while every
 * caller here works in 0-based indices, so a band covers 0-based
 * [start - 1, end - 1].
 */
function sizeLookup (bands: GridSize[] | undefined, fallback: number) {
  const explicit = new Map<number, number>();
  for (const band of bands ?? []) {
    if (band.size == null) {
      continue;
    }
    for (let i = band.start - 1; i <= band.end - 1; i++) {
      explicit.set(i, band.size);
    }
  }
  return (index0: number): number => explicit.get(index0) ?? fallback;
}

/**
 * The track that contains `px`.
 *
 * Zero-sized (hidden) tracks occupy no pixels, so the walk steps over them
 * rather than ever returning one.
 */
function trackAt (px: number, size: (i: number) => number): number {
  let edge = 0;
  let index = 0;
  while (edge <= px && index < MAX_TRACKS) {
    const width = size(index);
    if (width > 0 && edge + width > px) {
      return index;
    }
    edge += width;
    index += 1;
  }
  return index;
}

/**
 * Resolve a sheet's column and row bands into a pixel coordinate system.
 *
 * JSF records track sizes in pixels already, so this only has to expand the
 * run-length encoding and accumulate edges.
 */
export function resolveGrid (sheet: Worksheet): SheetGrid {
  const colSize = sizeLookup(sheet.columns, sheet.defaults?.colWidth ?? DEFAULT_COL_WIDTH);
  const rowSize = sizeLookup(sheet.rows, sheet.defaults?.rowHeight ?? DEFAULT_ROW_HEIGHT);

  const edge = (index0: number, size: (i: number) => number): number => {
    let total = 0;
    for (let i = 0; i < index0; i++) {
      total += size(i);
    }
    return total;
  };

  return {
    columnWidth: colSize,
    rowHeight: rowSize,
    columnEdge: index0 => edge(index0, colSize),
    rowEdge: index0 => edge(index0, rowSize),
    columnAt: px => trackAt(px, colSize),
    rowAt: px => trackAt(px, rowSize),
  };
}
