import type { Rect } from './anchorRect.ts';

export type Placed = { id: string; rect: Rect; z: number; groupId?: string };

export type Relations = {
  sameBand: string[][];
  overlaps: [string, string][];
  contains: [string, string][];
};

const right = (r: Rect): number => r.x + r.width;
const bottom = (r: Rect): number => r.y + r.height;

/** True when the two rectangles share interior area, not merely an edge. */
function intersects (a: Rect, b: Rect): boolean {
  return a.x < right(b) && b.x < right(a) && a.y < bottom(b) && b.y < bottom(a);
}

/** True when `outer` strictly encloses `inner`. */
function encloses (outer: Rect, inner: Rect): boolean {
  return outer.x <= inner.x && outer.y <= inner.y &&
    right(outer) >= right(inner) && bottom(outer) >= bottom(inner) &&
    (outer.width > inner.width || outer.height > inner.height);
}

/** True when the two rectangles share vertical extent. */
function sharesRows (a: Rect, b: Rect): boolean {
  return a.y < bottom(b) && b.y < bottom(a);
}

/**
 * Derive the placement relations an agent needs from a set of rectangles.
 *
 * `sameBand` is the one real workbooks turn on: two pictures anchored on the
 * same cell are told apart only by their horizontal offset, so the left-to-right
 * order of a shared row band is information that exists nowhere else. A band of
 * one carries no such information and is dropped.
 */
export function relations (items: Placed[]): Relations {
  const overlaps: [string, string][] = [];
  const contains: [string, string][] = [];

  for (let i = 0; i < items.length; i++) {
    for (let j = i + 1; j < items.length; j++) {
      const a = items[i];
      const b = items[j];
      if (encloses(a.rect, b.rect)) {
        contains.push([ a.id, b.id ]);
      }
      else if (encloses(b.rect, a.rect)) {
        contains.push([ b.id, a.id ]);
      }
      else if (intersects(a.rect, b.rect)) {
        overlaps.push([ a.id, b.id ]);
      }
    }
  }

  const bands: Placed[][] = [];
  for (const item of [ ...items ].sort((a, b) => a.rect.y - b.rect.y)) {
    const band = bands.find(members => members.some(m => sharesRows(m.rect, item.rect)));
    if (band) {
      band.push(item);
    }
    else {
      bands.push([ item ]);
    }
  }

  const sameBand = bands
    .filter(members => members.length > 1)
    .map(members => [ ...members ]
      .sort((a, b) => a.rect.x - b.rect.x || a.id.localeCompare(b.id))
      .map(m => m.id));

  return { sameBand, overlaps, contains };
}
