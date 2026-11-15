import { describe, it, expect } from 'vitest';
import { anchorRect, EMU_PER_POINT } from './anchorRect.js';
import { resolveGrid } from './resolveGrid.js';
import type { Worksheet } from '@jsfkit/types';

const grid = resolveGrid({
  name: 'S',
  cells: {},
  columns: [],
  rows: [],
  merges: [],
  defaults: { colWidth: 50, rowHeight: 20 },
} as unknown as Worksheet);

describe('anchorRect', () => {
  it('places a twoCell anchor from its two corners', () => {
    const rect = anchorRect({
      type: 'twoCell',
      from: { col: 1, colOff: EMU_PER_POINT * 10, row: 2, rowOff: 0 },
      to: { col: 3, colOff: 0, row: 4, rowOff: EMU_PER_POINT * 5 },
    }, grid);
    // column 1 starts at 50px, plus a 10pt offset
    expect(rect.x).toBe(60);
    expect(rect.y).toBe(40);
    // column 3 starts at 150px, so the width is 150 - 60
    expect(rect.width).toBe(90);
    expect(rect.height).toBe(45);
  });

  it('places a oneCell anchor from its corner and extent', () => {
    const rect = anchorRect({
      type: 'oneCell',
      from: { col: 2, colOff: 0, row: 1, rowOff: 0 },
      ext: { cx: EMU_PER_POINT * 30, cy: EMU_PER_POINT * 15 },
    }, grid);
    expect(rect).toEqual({ x: 100, y: 20, width: 30, height: 15 });
  });

  it('places an absolute anchor from its position and extent', () => {
    const rect = anchorRect({
      type: 'absolute',
      pos: { x: EMU_PER_POINT * 7, y: EMU_PER_POINT * 3 },
      ext: { cx: EMU_PER_POINT * 20, cy: EMU_PER_POINT * 10 },
    }, grid);
    expect(rect).toEqual({ x: 7, y: 3, width: 20, height: 10 });
  });

  it('never returns a negative extent when the corners are inverted', () => {
    const rect = anchorRect({
      type: 'twoCell',
      from: { col: 3, colOff: 0, row: 4, rowOff: 0 },
      to: { col: 1, colOff: 0, row: 2, rowOff: 0 },
    }, grid);
    expect(rect.width).toBe(0);
    expect(rect.height).toBe(0);
  });

  it('reads the offsets in EMU, not in pixels', () => {
    // The whole point of the conversion: a 914400 EMU offset is one inch,
    // which is 72 of these pixels.
    const rect = anchorRect({
      type: 'oneCell',
      from: { col: 0, colOff: 914400, row: 0, rowOff: 0 },
      ext: { cx: 914400, cy: 914400 },
    }, grid);
    expect(rect.x).toBe(72);
    expect(rect.width).toBe(72);
  });
});
