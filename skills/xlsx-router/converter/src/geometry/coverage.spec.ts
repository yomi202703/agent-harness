import { describe, it, expect } from 'vitest';
import { coverage, columnLetter } from './coverage.js';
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

describe('columnLetter', () => {
  it('counts past Z the way Excel does', () => {
    expect(columnLetter(0)).toBe('A');
    expect(columnLetter(25)).toBe('Z');
    expect(columnLetter(26)).toBe('AA');
    expect(columnLetter(51)).toBe('AZ');
    expect(columnLetter(52)).toBe('BA');
    expect(columnLetter(701)).toBe('ZZ');
    expect(columnLetter(702)).toBe('AAA');
  });
});

describe('coverage', () => {
  it('names the single cell a small rectangle sits in', () => {
    expect(coverage({ x: 10, y: 5, width: 20, height: 10 }, grid))
      .toEqual({ from: { col: 0, row: 0 }, to: { col: 0, row: 0 }, ref: 'A1' });
  });

  it('includes every track the rectangle crosses', () => {
    // x 60..190 crosses columns B, C, D; y 25..70 crosses rows 2, 3, 4
    expect(coverage({ x: 60, y: 25, width: 130, height: 45 }, grid))
      .toEqual({ from: { col: 1, row: 1 }, to: { col: 3, row: 3 }, ref: 'B2:D4' });
  });

  it('does not extend into the next track when the edge is exact', () => {
    // x 50..100 ends exactly on the C boundary, so C is not covered
    expect(coverage({ x: 50, y: 0, width: 50, height: 20 }, grid).ref).toBe('B1');
  });

  it('covers the cell it sits in even with no extent', () => {
    expect(coverage({ x: 120, y: 45, width: 0, height: 0 }, grid).ref).toBe('C3');
  });

  it('uses two letters past column Z', () => {
    expect(coverage({ x: 26 * 50, y: 0, width: 1, height: 1 }, grid).ref).toBe('AA1');
  });
});
