import { describe, it, expect } from 'vitest';
import { relations } from './relations.js';

const box = (id: string, x: number, y: number, width = 40, height = 20, z = 0) => (
  { id, rect: { x, y, width, height }, z }
);

describe('relations', () => {
  it('orders a shared band from left to right', () => {
    // The real case: two pictures anchored on the same cell, told apart only
    // by their horizontal offset.
    const r = relations([ box('right', 200, 100), box('left', 100, 100) ]);
    expect(r.sameBand).toEqual([ [ 'left', 'right' ] ]);
  });

  it('does not band two items whose rows do not meet', () => {
    expect(relations([ box('a', 100, 100), box('b', 200, 400) ]).sameBand).toEqual([]);
  });

  it('reports an overlap once, in stable order', () => {
    const r = relations([ box('a', 100, 100), box('b', 120, 110) ]);
    expect(r.overlaps).toEqual([ [ 'a', 'b' ] ]);
  });

  it('reports containment as [outer, inner] and not as an overlap', () => {
    const r = relations([ box('outer', 100, 100, 200, 200), box('inner', 120, 120, 20, 20) ]);
    expect(r.contains).toEqual([ [ 'outer', 'inner' ] ]);
    expect(r.overlaps).toEqual([]);
  });

  it('treats touching edges as neither overlap nor containment', () => {
    const r = relations([ box('a', 100, 100, 40, 20), box('b', 140, 100, 40, 20) ]);
    expect(r.overlaps).toEqual([]);
    expect(r.contains).toEqual([]);
  });

  it('orders a band of three and keeps them in one band', () => {
    const r = relations([ box('c', 300, 100), box('a', 100, 100), box('b', 200, 100) ]);
    expect(r.sameBand).toEqual([ [ 'a', 'b', 'c' ] ]);
  });

  it('is stable when two items share a left edge', () => {
    const r = relations([ box('b', 100, 100, 10, 20), box('a', 100, 100, 10, 20) ]);
    expect(r.sameBand).toEqual([ [ 'a', 'b' ] ]);
  });

  it('returns empty relations for a single item', () => {
    expect(relations([ box('only', 0, 0) ]))
      .toEqual({ sameBand: [], overlaps: [], contains: [] });
  });
});
