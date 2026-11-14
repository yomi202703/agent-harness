import { describe, it, expect } from 'vitest';
import { resolveGrid } from './resolveGrid.js';
import type { Worksheet } from '@jsfkit/types';

const sheet = (over: Partial<Worksheet> = {}): Worksheet => ({
  name: 'S',
  cells: {},
  columns: [],
  rows: [],
  merges: [],
  defaults: { colWidth: 50, rowHeight: 20 },
  ...over,
} as unknown as Worksheet);

describe('resolveGrid', () => {
  it('uses the sheet defaults where nothing is specified', () => {
    const g = resolveGrid(sheet());
    expect(g.columnEdge(0)).toBe(0);
    expect(g.columnEdge(3)).toBe(150);
    expect(g.rowEdge(2)).toBe(40);
    expect(g.columnWidth(9)).toBe(50);
  });

  it('applies a run-length band, which is 1-based and inclusive', () => {
    // start 2, end 3 covers columns B and C, i.e. 0-based 1 and 2.
    const g = resolveGrid(sheet({ columns: [ { start: 2, end: 3, size: 100 } ] }));
    expect(g.columnWidth(0)).toBe(50);
    expect(g.columnWidth(1)).toBe(100);
    expect(g.columnWidth(2)).toBe(100);
    expect(g.columnWidth(3)).toBe(50);
    expect(g.columnEdge(3)).toBe(250);
  });

  it('treats a zero size as a hidden track that occupies no space', () => {
    const g = resolveGrid(sheet({ columns: [ { start: 2, end: 2, size: 0 } ] }));
    expect(g.columnEdge(2)).toBe(50);
  });

  it('maps a pixel back to the track that contains it', () => {
    const g = resolveGrid(sheet());
    expect(g.columnAt(0)).toBe(0);
    expect(g.columnAt(49)).toBe(0);
    expect(g.columnAt(50)).toBe(1);
    expect(g.rowAt(41)).toBe(2);
  });

  it('never returns a hidden track for a pixel', () => {
    const g = resolveGrid(sheet({ columns: [ { start: 2, end: 2, size: 0 } ] }));
    // Column B occupies no pixels, so pixel 50 belongs to C.
    expect(g.columnAt(50)).toBe(2);
  });

  it('falls back to its own defaults when the sheet declares none', () => {
    const g = resolveGrid({ name: 'S', cells: {}, merges: [] } as unknown as Worksheet);
    expect(g.columnWidth(0)).toBe(64);
    expect(g.rowHeight(0)).toBe(20);
  });
});
