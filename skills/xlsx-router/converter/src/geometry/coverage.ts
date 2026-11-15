import type { Rect } from './anchorRect.ts';
import type { SheetGrid } from './resolveGrid.ts';

export type Coverage = {
  from: { col: number; row: number };
  to: { col: number; row: number };
  ref: string;
};

/** 0-based column index to Excel letters: 0 to A, 25 to Z, 26 to AA. */
export function columnLetter (index0: number): string {
  let n = index0 + 1;
  let out = '';
  while (n > 0) {
    const rem = (n - 1) % 26;
    out = String.fromCharCode(65 + rem) + out;
    n = Math.floor((n - 1) / 26);
  }
  return out;
}

/** 0-based (col, row) to an A1 cell reference. */
export function cellRef (col: number, row: number): string {
  return `${columnLetter(col)}${row + 1}`;
}

/**
 * The tracks a rectangle covers, as a closed 0-based range.
 *
 * The far edge is resolved from the last pixel inside the rectangle rather
 * than from the edge itself, so a rectangle ending exactly on a boundary does
 * not claim the track beyond it. A zero-extent rectangle still covers the one
 * cell it sits in.
 */
export function coverage (rect: Rect, grid: SheetGrid): Coverage {
  const lastX = rect.x + Math.max(0, rect.width - 1);
  const lastY = rect.y + Math.max(0, rect.height - 1);
  const from = { col: grid.columnAt(rect.x), row: grid.rowAt(rect.y) };
  const to = {
    col: Math.max(from.col, grid.columnAt(lastX)),
    row: Math.max(from.row, grid.rowAt(lastY)),
  };
  const start = cellRef(from.col, from.row);
  const end = cellRef(to.col, to.row);
  return { from, to, ref: start === end ? start : `${start}:${end}` };
}
