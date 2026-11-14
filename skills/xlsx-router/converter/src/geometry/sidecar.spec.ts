import { describe, it, expect } from 'vitest';
import { readFile } from 'fs/promises';
import { convertBinary } from '../index.js';
import { buildSidecar } from './sidecar.js';

const load = async (name: string) => {
  const src = await readFile(`tests/excel/${name}`);
  return buildSidecar(await convertBinary(src, name));
};

describe('buildSidecar', () => {
  it('gives every drawing a covered range and a document-order z', async () => {
    const sheet = (await load('geometry-side-by-side.xlsx')).sheets.geometry;

    expect(sheet.items).toHaveLength(2);
    expect(sheet.items.every(i => /^[A-Z]+\d+(:[A-Z]+\d+)?$/.test(i.coverage))).toBe(true);
    expect(sheet.items.map(i => i.z)).toEqual([ 0, 1 ]);
    expect(sheet.items.every(i => i.kind === 'bitmap')).toBe(true);
    // Without the media reference the artifact cannot point the agent at a
    // file to open, which is the whole point of the sidecar.
    expect(sheet.items.every(i => (i.mediaId ?? '').startsWith('xl/media/'))).toBe(true);
  });

  it('orders the two pictures of a shared band left to right', async () => {
    const sheet = (await load('geometry-side-by-side.xlsx')).sheets.geometry;

    expect(sheet.relations.sameBand).toHaveLength(1);
    const [ band ] = sheet.relations.sameBand;
    const byId = new Map(sheet.items.map(i => [ i.id, i ]));
    expect(byId.get(band[0])!.rect.x).toBeLessThan(byId.get(band[1])!.rect.x);
  });

  it('says a picture sits over empty cells', async () => {
    const sheet = (await load('geometry-side-by-side.xlsx')).sheets.geometry;
    // Both pictures are anchored past the text in B and C.
    expect(sheet.items.every(i => i.coversEmptyCells)).toBe(true);
  });

  it('places a group\'s children inside the group rather than on top of it', async () => {
    const workbook = await load('rotated-groups-shapes.xlsx');
    const sheet = Object.values(workbook.sheets)[0];
    const group = sheet.items.find(i => i.kind === 'group');
    expect(group).toBeDefined();

    const children = sheet.items.filter(i => i.groupId === group!.id);
    expect(children.length).toBeGreaterThan(1);
    // If the children had simply inherited the anchor rectangle they would all
    // be identical to the group and to each other.
    const boxes = new Set(children.map(c => JSON.stringify(c.rect)));
    expect(boxes.size).toBe(children.length);
    expect(children.some(c => JSON.stringify(c.rect) === JSON.stringify(group!.rect)))
      .toBe(false);
  });

  it('keeps every child inside its group box', async () => {
    const workbook = await load('rotated-groups-shapes.xlsx');
    const sheet = Object.values(workbook.sheets)[0];
    const group = sheet.items.find(i => i.kind === 'group')!;
    for (const child of sheet.items.filter(i => i.groupId === group.id)) {
      expect(child.rect.x).toBeGreaterThanOrEqual(group.rect.x - 0.001);
      expect(child.rect.y).toBeGreaterThanOrEqual(group.rect.y - 0.001);
      expect(child.rect.x + child.rect.width)
        .toBeLessThanOrEqual(group.rect.x + group.rect.width + 0.001);
      expect(child.rect.y + child.rect.height)
        .toBeLessThanOrEqual(group.rect.y + group.rect.height + 0.001);
    }
  });

  it('carries rotation through for a rotated shape', async () => {
    const workbook = await load('rotated-groups-shapes.xlsx');
    const rotated = Object.values(workbook.sheets)
      .flatMap(s => s.items)
      .filter(i => i.rotation != null);
    expect(rotated.length).toBeGreaterThan(0);
  });

  it('produces an empty sidecar for a workbook with no drawings', async () => {
    const workbook = await load('numbers.xlsx');
    for (const sheet of Object.values(workbook.sheets)) {
      expect(sheet.items).toEqual([]);
      expect(sheet.relations).toEqual({ sameBand: [], overlaps: [], contains: [] });
    }
  });
});

describe('buildSidecar failure handling', () => {
  it('records an unresolvable anchor instead of naming a cell range for it', () => {
    const wb = {
      name: 'w',
      sheets: [ {
        name: 'broken',
        cells: {},
        columns: [],
        rows: [],
        merges: [],
        defaults: { colWidth: 50, rowHeight: 20 },
        drawings: [ {
          anchor: {
            type: 'oneCell',
            from: { col: 0, colOff: Number.NaN, row: 0, rowOff: 0 },
            ext: { cx: 12700, cy: 12700 },
          },
          content: [ { type: 'bitmap', id: '1', name: 'p', mediaId: 'xl/media/image1.png' } ],
        } ],
      } ],
    } as any;

    const [ item ] = buildSidecar(wb).sheets.broken.items;
    expect(item.geometryUnavailable).toMatch(/finite/);
    expect(item.coverage).toBe('');
  });
});
