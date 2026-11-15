import type { Workbook, Worksheet } from '@jsfkit/types';
import { resolveGrid, type SheetGrid } from './resolveGrid.ts';
import { anchorRect, type Rect } from './anchorRect.ts';
import { coverage, cellRef } from './coverage.ts';
import { relations, type Placed, type Relations } from './relations.ts';
import { shapeText } from './shapeText.ts';

export type ConnectionEnd = { id: string; idx: string };

export type SidecarItem = {
  id: string;
  kind: 'bitmap' | 'shape' | 'connectionShape' | 'group' | 'chart';
  sheet: string;
  coverage: string;
  rect: Rect;
  z: number;
  coversEmptyCells: boolean;
  groupId?: string;
  mediaId?: string;
  /**
   * Relative path from the artifact directory to the extracted media file
   * (e.g. `media/image1-a1b2c3d4.png`). Set by media extraction after conversion.
   */
  mediaPath?: string;
  desc?: string;
  text?: string;
  rotation?: number;
  flip?: 'x' | 'y' | 'xy';
  /** Set when the anchor did not yield a usable rectangle; `coverage` is then empty. */
  geometryUnavailable?: string;
  connection?: { start?: ConnectionEnd; end?: ConnectionEnd };
};

export type SheetSidecar = { items: SidecarItem[]; relations: Relations };
export type Sidecar = { sheets: Record<string, SheetSidecar> };

/**
 * Place one child of a group inside the group's box.
 *
 * A group's `xfrm` carries `chOff` / `chExt`: the coordinate space its children
 * are authored in. A child's own `off` / `ext` are points in that space, not on
 * the sheet, so handing the child the group's rectangle unchanged would stack
 * every child on top of the group and give them all its covered range. The
 * child's position is taken as a fraction of the child space and applied to the
 * group's box.
 *
 * A group with no child space shares its box with its children.
 */
function childRect (rect: Rect, xfrm: any, child: any): Rect {
  const chOff = xfrm?.chOff;
  const chExt = xfrm?.chExt;
  const own = child?.type === 'group' ? child?.xfrm : child?.shape?.xfrm;
  if (!chExt?.cx || !chExt?.cy || !own?.off || !own?.ext) {
    return rect;
  }
  const fx = (own.off.x - (chOff?.x ?? 0)) / chExt.cx;
  const fy = (own.off.y - (chOff?.y ?? 0)) / chExt.cy;
  return {
    x: rect.x + fx * rect.width,
    y: rect.y + fy * rect.height,
    width: (own.ext.cx / chExt.cx) * rect.width,
    height: (own.ext.cy / chExt.cy) * rect.height,
  };
}

/**
 * Flatten one drawing's graphic tree, keeping group membership.
 *
 * `next()` is the document-order counter, which is what z order means here, so
 * the value it hands out must not be re-sorted later.
 */
function flatten (
  content: any[],
  sheetName: string,
  rect: Rect,
  next: () => number,
  groupId: string | undefined,
  out: SidecarItem[],
): void {
  for (const graphic of content) {
    const id = String(graphic.id || `${sheetName}#${out.length}`);
    // A group carries its transform at the top level; every other graphic
    // carries it under `shape`. Measured on rotated-groups-shapes.xlsx.
    const xfrm = graphic.type === 'group' ? graphic.xfrm : graphic.shape?.xfrm;

    if (graphic.type === 'group') {
      out.push({
        id,
        kind: 'group',
        sheet: sheetName,
        coverage: '',
        rect,
        z: next(),
        coversEmptyCells: false,
        groupId,
        rotation: xfrm?.rot,
        flip: xfrm?.flip,
      });
      for (const child of graphic.content ?? []) {
        flatten([ child ], sheetName, childRect(rect, xfrm, child), next, id, out);
      }
      continue;
    }

    out.push({
      id,
      kind: graphic.type,
      sheet: sheetName,
      coverage: '',
      rect,
      z: next(),
      coversEmptyCells: false,
      groupId,
      mediaId: graphic.mediaId,
      desc: graphic.desc,
      text: shapeText(graphic.text),
      rotation: xfrm?.rot,
      flip: xfrm?.flip,
      connection: graphic.connection,
    });
  }
}

/**
 * Whether every cell under a covered range is empty.
 *
 * An agent reading the artifact needs to tell "there is nothing here" from
 * "the picture is the content here". A pasted screenshot spans a wide range
 * whose cells hold nothing, and without this flag that region reads as absent
 * information rather than as a reason to open the image.
 */
function coversEmptyCells (sheet: Worksheet, from: { col: number; row: number },
  to: { col: number; row: number }): boolean {
  for (let row = from.row; row <= to.row; row++) {
    for (let col = from.col; col <= to.col; col++) {
      const cell = sheet.cells?.[cellRef(col, row)];
      if (cell?.v != null && cell.v !== '') {
        return false;
      }
    }
  }
  return true;
}

const isFiniteRect = (r: Rect): boolean => Number.isFinite(r.x) && Number.isFinite(r.y) &&
  Number.isFinite(r.width) && Number.isFinite(r.height);

function sheetSidecar (sheet: Worksheet): SheetSidecar {
  const grid: SheetGrid = resolveGrid(sheet);
  const items: SidecarItem[] = [];
  let counter = 0;
  const next = () => counter++;

  for (const drawing of (sheet as any).drawings ?? []) {
    const rect = anchorRect(drawing.anchor, grid);
    flatten(drawing.content ?? [], sheet.name, rect, next, undefined, items);
  }

  for (const item of items) {
    // A non-finite rectangle cannot name a cell range. Emitting a range
    // anyway would state a position the file does not support, so the
    // failure is recorded instead of being filled in with a default.
    if (!isFiniteRect(item.rect)) {
      item.geometryUnavailable = 'anchor did not resolve to a finite rectangle';
      continue;
    }
    const cov = coverage(item.rect, grid);
    item.coverage = cov.ref;
    item.coversEmptyCells = coversEmptyCells(sheet, cov.from, cov.to);
  }

  // A group is a container, not a placed object: including its box would
  // report a containment relation with every one of its own children.
  const placed: Placed[] = items
    .filter(i => i.kind !== 'group' && !i.geometryUnavailable)
    .map(i => ({ id: i.id, rect: i.rect, z: i.z, groupId: i.groupId }));

  return { items, relations: relations(placed) };
}

/** Build the geometry sidecar for a whole workbook. */
export function buildSidecar (wb: Workbook): Sidecar {
  const sheets: Sidecar['sheets'] = {};
  for (const sheet of wb.sheets) {
    sheets[sheet.name] = sheetSidecar(sheet);
  }
  return { sheets };
}
