import type { CellOffset, GraphicAnchor } from '@jsfkit/types';
import type { SheetGrid } from './resolveGrid.ts';

/** JSF pixels are 72 DPI, so one pixel is one point, which is 12700 EMU. */
export const EMU_PER_POINT = 12700;

export type Rect = { x: number; y: number; width: number; height: number };

const emuToPx = (emu: number): number => emu / EMU_PER_POINT;

/**
 * Resolve a cell-grid point to pixels.
 *
 * `row` and `col` are 0-based here. `@jsfkit/types` documents them as
 * 1-indexed, but the reader passes the raw OOXML values through unchanged and
 * OOXML counts from zero; measured on a real workbook, raw `col 2, row 16`
 * arrives as `col 2, row 16`.
 */
function pointPx (point: CellOffset, grid: SheetGrid): { x: number; y: number } {
  return {
    x: grid.columnEdge(point.col) + emuToPx(point.colOff),
    y: grid.rowEdge(point.row) + emuToPx(point.rowOff),
  };
}

/**
 * The pixel rectangle a drawing anchor occupies on its sheet.
 *
 * A twoCell anchor names both corners, so an inverted pair would yield a
 * negative extent; that is clamped to zero rather than propagated.
 */
export function anchorRect (anchor: GraphicAnchor, grid: SheetGrid): Rect {
  if (anchor.type === 'absolute') {
    return {
      x: emuToPx(anchor.pos.x),
      y: emuToPx(anchor.pos.y),
      width: emuToPx(anchor.ext.cx),
      height: emuToPx(anchor.ext.cy),
    };
  }
  const from = pointPx(anchor.from, grid);
  if (anchor.type === 'oneCell') {
    return {
      x: from.x,
      y: from.y,
      width: emuToPx(anchor.ext.cx),
      height: emuToPx(anchor.ext.cy),
    };
  }
  const to = pointPx(anchor.to, grid);
  return {
    x: from.x,
    y: from.y,
    width: Math.max(0, to.x - from.x),
    height: Math.max(0, to.y - from.y),
  };
}
