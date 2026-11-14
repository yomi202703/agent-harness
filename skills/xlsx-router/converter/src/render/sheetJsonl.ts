import type { Cell, Person, Style, Worksheet } from '@jsfkit/types';
import type { SheetSidecar, SidecarItem } from '../geometry/sidecar.ts';
import { cellRef, columnLetter } from '../geometry/coverage.ts';
import { fromA1 } from '../utils/fromA1.ts';
import { nfkcKey } from '../utils/nfkcKey.ts';
import { toA1 } from '../utils/toA1.ts';
import { isoFromSerial } from './dateIso.ts';
import type { SheetOutputFormat } from './manifest.ts';
import { sheetSlug } from './manifest.ts';
import { resolveCellFormula } from './resolveFormula.ts';
import {
  evaluateCf,
  renderSheetResult,
  type SheetRenderContext,
} from './sheetHtml.ts';
import type { ConditionalFormatRule } from './conditionalFormatting.ts';

/**
 * Value-holding cells above this count are written as jsonl instead of HTML.
 * Plan S7: 閾値は値持ちセル 20000。
 */
export const LARGE_SHEET_VALUE_CELL_THRESHOLD = 20_000;

/**
 * One jsonl line: A1 ref plus the JSF value and resolved formula fields present
 * on the cell.
 *
 * - `v` is the raw JSF value (date serials stay numbers).
 * - `f` is the resolved formula text (never a bare index into `wb.formulas`).
 * - `iso` is set when `v` is a date serial under a date number format: one of
 *   `YYYY-MM-DD`, `YYYY-MM-DDTHH:MM:SS`, or `HH:MM:SS`. Omitted when the cell
 *   is not a date or the serial cannot be converted.
 * - `nfkc` is the NFKC form of a string `v` when that form differs from `v`.
 *   Verbatim `v` is never rewritten; the key exists so a search for ASCII or
 *   full-width katakana can hit full-width digits / half-width katakana.
 * - Style index is omitted: the artifact does not ship `wb.styles`, so a bare
 *   index would be a dangling pointer with no reader use.
 */
export type JsonlCellLine = {
  ref: string;
  v?: string | number | boolean | null;
  /** Resolved formula text, or an explicit unresolved marker. Never an index. */
  f?: string;
  /** ISO wall-clock string for a date-formatted serial; see type doc. */
  iso?: string;
  /** NFKC of string `v` when it differs; omitted when equal or non-string. */
  nfkc?: string;
  /**
   * Conditional-formatting labels for this cell (same text as HTML `data-cf`).
   * Omitted when no evaluated rule matches.
   */
  cf?: string;
};

/** Shape fields kept in `<slug>.meta.json` for an AI reader (図形注記). */
export type SheetMetaShape = {
  id: string;
  kind: SidecarItem['kind'];
  coverage: string;
  mediaPath?: string;
  coversEmptyCells: boolean;
  groupId?: string;
  mediaId?: string;
  desc?: string;
  text?: string;
  rotation?: number;
  flip?: SidecarItem['flip'];
  geometryUnavailable?: string;
  connection?: SidecarItem['connection'];
  /** Left-to-right index within a same-band group, when known. */
  bandOrder?: { index: number; total: number };
};

/**
 * One column that holds at least one value-bearing cell.
 * Empty columns are omitted so the index is the shape an agent can query.
 */
export type SheetMetaColumn = {
  /** Column letter (A, B, … AA, …). */
  col: string;
  /** Value-bearing cells in this column. */
  count: number;
  /** First 1-based row with a value in this column. */
  firstRow: number;
  /** Last 1-based row with a value in this column. */
  lastRow: number;
};

/**
 * One note or threaded comment kept in `<slug>.meta.json`.
 * Merge-dependent refs are redirected to the merge anchor, same as HTML.
 * `nfkc` is the NFKC form of `text` only when that form differs.
 */
export type SheetMetaComment = {
  ref: string;
  author: string;
  text: string;
  nfkc?: string;
};

/**
 * Contents of `<slug>.meta.json`: merges, shape annotations, comments, and a
 * text index of the value-bearing sheet shape.
 *
 * No SQLite (or any binary) companion: the artifact is text so an agent can
 * read every byte with tools it already has. A binary index would need a
 * separate client that may not be installed on the machine running the agent.
 */
export type SheetMeta = {
  /**
   * Sheet name from the workbook. The file name is a slug and slugging is
   * lossy, so a reader that has only this meta file needs the name here.
   */
  name: string;
  merges: string[];
  shapes: SheetMetaShape[];
  /** Notes and threaded comments (merge-anchor redirected). */
  comments: SheetMetaComment[];
  /** Bounding A1 range of value-bearing cells (e.g. `A1:C10`). Omitted when none. */
  usedRange?: string;
  /** Count of value-bearing cells (matches JSONL line count). */
  valueCellCount: number;
  /** Per-column value extent; columns that hold nothing are absent. */
  columns: SheetMetaColumn[];
  /**
   * True when the sheet has cfRule types the renderer does not evaluate.
   * Same signal as the HTML footer line; omitted when every rule is evaluated.
   */
  hasUnevaluatedCf?: boolean;
};

/**
 * How many shape annotations, comments, and value cells this sheet's files
 * actually carry. The count gate must use these rather than re-reading the
 * in-memory workbook.
 */
export type SheetEmittedCounts = {
  annotations: number;
  notes: number;
  comments: number;
  /** Value-bearing cells written into the primary file (HTML td or JSONL line). */
  cells: number;
};

/** Primary sheet artifact plus optional meta companion for large sheets. */
export type SheetOutput = {
  format: SheetOutputFormat;
  slug: string;
  /** Relative path from the artifact root (e.g. `Sheet1.jsonl`). */
  file: string;
  /** Primary file body (HTML or JSONL). */
  content: string;
  /** Relative path of the meta companion when format is jsonl. */
  metaFile?: string;
  /** JSON body of the meta companion when format is jsonl. */
  metaContent?: string;
  /** Counts of annotations / notes / comments written into this sheet's files. */
  emitted: SheetEmittedCounts;
};

/**
 * Count value-holding cells on a converted worksheet.
 * Matches the artifact side of the S6 gate (`cell.v != null`).
 */
export function countSheetValueCells (sheet: Worksheet): number {
  let n = 0;
  for (const cell of Object.values(sheet.cells ?? {})) {
    if (cell.v != null) {
      n++;
    }
  }
  return n;
}

/**
 * Choose the sheet output form from the value-cell count.
 * Exceeding the threshold (not merely equalling it) selects jsonl.
 */
export function chooseSheetOutputFormat (
  sheet: Worksheet,
  threshold: number = LARGE_SHEET_VALUE_CELL_THRESHOLD,
): SheetOutputFormat {
  return countSheetValueCells(sheet) > threshold ? 'jsonl' : 'html';
}

function cellSortKey (ref: string): [ number, number ] | null {
  const range = fromA1(ref);
  if (range?.top == null || range.left == null) {
    return null;
  }
  return [ range.top, range.left ];
}

/**
 * Stable row-major order of cell refs (A1, B1, … then A2, …).
 * Refs that fail A1 parse sort after valid ones, then by string.
 */
export function sortedCellRefs (refs: string[]): string[] {
  return refs.slice().sort((a, b) => {
    const ka = cellSortKey(a);
    const kb = cellSortKey(b);
    if (ka && kb) {
      if (ka[0] !== kb[0]) {
        return ka[0] - kb[0];
      }
      if (ka[1] !== kb[1]) {
        return ka[1] - kb[1];
      }
      return 0;
    }
    if (ka && !kb) {
      return -1;
    }
    if (!ka && kb) {
      return 1;
    }
    return a < b ? -1 : a > b ? 1 : 0;
  });
}

function stylesOf (ctx: SheetRenderContext | null | undefined): Style[] {
  if (!ctx) {
    return [];
  }
  if (Array.isArray(ctx.styles)) {
    return ctx.styles;
  }
  if (ctx.workbook && Array.isArray(ctx.workbook.styles)) {
    return ctx.workbook.styles;
  }
  return [];
}

function formulasOf (ctx: SheetRenderContext | null | undefined): string[] | undefined {
  if (!ctx) {
    return undefined;
  }
  if (Array.isArray(ctx.formulas)) {
    return ctx.formulas;
  }
  if (ctx.workbook && Array.isArray(ctx.workbook.formulas)) {
    return ctx.workbook.formulas;
  }
  return undefined;
}

function peopleOf (ctx: SheetRenderContext | null | undefined): Person[] {
  if (!ctx) {
    return [];
  }
  if (Array.isArray(ctx.people)) {
    return ctx.people;
  }
  if (ctx.workbook && Array.isArray(ctx.workbook.people)) {
    return ctx.workbook.people;
  }
  return [];
}

/** Top-left A1 of a merge that contains `ref`, or `ref` when outside every merge. */
function redirectToMergeAnchor (ref: string, merges: string[] | undefined): string {
  const range = fromA1(ref);
  if (!range) {
    return ref;
  }
  for (const m of merges ?? []) {
    const mr = fromA1(m);
    if (!mr) {
      continue;
    }
    const top = mr.top ?? 0;
    const left = mr.left ?? 0;
    const bottom = mr.bottom ?? top;
    const right = mr.right ?? left;
    const r = range.top ?? 0;
    const c = range.left ?? 0;
    if (r >= top && r <= bottom && c >= left && c <= right) {
      return toA1(left, top);
    }
  }
  return ref;
}

function authorForComment (personId: string, people: Person[]): string {
  const hit = people.find(p => p.id === personId);
  return hit?.displayName ?? personId;
}

/**
 * Notes then threaded comments, each with merge-anchor redirection and an
 * NFKC side key when the body needs one. Counts stay split for the count gate.
 */
export function buildMetaComments (
  sheet: Worksheet,
  people: Person[] = [],
): { entries: SheetMetaComment[]; noteCount: number; commentCount: number } {
  const entries: SheetMetaComment[] = [];
  let noteCount = 0;
  let commentCount = 0;

  const push = (ref: string, author: string, text: string) => {
    const entry: SheetMetaComment = {
      ref: redirectToMergeAnchor(ref, sheet.merges),
      author,
      text,
    };
    const nfkc = nfkcKey(text);
    if (nfkc != null) {
      entry.nfkc = nfkc;
    }
    entries.push(entry);
  };

  for (const note of sheet.notes ?? []) {
    push(note.ref, note.author, note.text);
    noteCount++;
  }
  for (const c of sheet.comments ?? []) {
    push(c.ref, authorForComment(c.personId, people), c.text);
    commentCount++;
  }
  return { entries, noteCount, commentCount };
}

function cfRulesOf (
  sheet: Worksheet,
  ctx: SheetRenderContext | null | undefined,
): ConditionalFormatRule[] {
  if (ctx?.conditionalFormatting) {
    return ctx.conditionalFormatting;
  }
  const extra = (sheet as Worksheet & { conditionalFormatting?: ConditionalFormatRule[] })
    .conditionalFormatting;
  return extra ?? [];
}

function toJsonlLine (
  ref: string,
  cell: Cell,
  sheet: Worksheet,
  styles: Style[],
  formulas: readonly string[] | undefined,
  styleNumFmtIds: ReadonlyMap<number, number> | undefined,
  cfLabel: string | undefined,
): JsonlCellLine {
  // Key order: ref, v, f, iso, nfkc, cf (new keys last so older readers skip them).
  const line: JsonlCellLine = { ref };
  if (cell.v !== undefined) {
    line.v = cell.v;
  }
  const formula = resolveCellFormula(cell, sheet, formulas);
  if (formula != null) {
    line.f = formula;
  }
  if (typeof cell.v === 'number' && cell.s != null) {
    const iso = isoFromSerial(
      cell.v,
      styles[cell.s]?.numberFormat,
      styleNumFmtIds?.get(cell.s),
    );
    if (iso != null) {
      line.iso = iso;
    }
  }
  if (typeof cell.v === 'string') {
    const nfkc = nfkcKey(cell.v);
    if (nfkc != null) {
      line.nfkc = nfkc;
    }
  }
  if (cfLabel != null && cfLabel !== '') {
    line.cf = cfLabel;
  }
  return line;
}

/** JSONL body plus how many value-bearing lines were written. */
export type SheetJsonlResult = {
  content: string;
  valueCellCount: number;
};

/**
 * Render one worksheet as NDJSON: one value-holding cell per line.
 * Line shape: `{"ref":"A1","v":...,"f":...,"iso":...,"nfkc":...}` with
 * absent fields omitted. `v` stays the raw serial; `f` is resolved formula
 * text; `iso` carries the wall-clock string; `nfkc` is present only when a
 * string `v` changes under NFKC.
 *
 * Returns the body plus the line count (for the count gate).
 */
export function renderSheetJsonlResult (
  sheet: Worksheet,
  ctx?: SheetRenderContext | null,
): SheetJsonlResult {
  const styles = stylesOf(ctx);
  const formulas = formulasOf(ctx);
  const styleNumFmtIds = ctx?.styleNumFmtIds;
  const cf = evaluateCf(sheet, cfRulesOf(sheet, ctx));
  const cells = sheet.cells ?? {};
  const refs = sortedCellRefs(
    Object.keys(cells).filter(ref => cells[ref]?.v != null),
  );
  const lines: string[] = [];
  for (const ref of refs) {
    const cell = cells[ref];
    if (cell?.v == null) {
      continue;
    }
    const labels = cf.hits.get(ref);
    const cfLabel = labels && labels.length > 0 ? labels.join('; ') : undefined;
    lines.push(JSON.stringify(
      toJsonlLine(ref, cell, sheet, styles, formulas, styleNumFmtIds, cfLabel),
    ));
  }
  // Trailing newline so `split('\n').filter(Boolean)` and `wc -l` agree on count.
  return {
    content: lines.length === 0 ? '' : `${lines.join('\n')}\n`,
    valueCellCount: lines.length,
  };
}

/** JSONL body only; see {@link renderSheetJsonlResult} when the line count is needed. */
export function renderSheetJsonl (
  sheet: Worksheet,
  ctx?: SheetRenderContext | null,
): string {
  return renderSheetJsonlResult(sheet, ctx).content;
}

function bandOrders (sidecar: SheetSidecar | null | undefined): Map<string, { index: number; total: number }> {
  const map = new Map<string, { index: number; total: number }>();
  for (const band of sidecar?.relations.sameBand ?? []) {
    const total = band.length;
    band.forEach((id, i) => {
      map.set(id, { index: i + 1, total });
    });
  }
  return map;
}

function shapeForMeta (
  item: SidecarItem,
  order: { index: number; total: number } | undefined,
): SheetMetaShape {
  const shape: SheetMetaShape = {
    id: item.id,
    kind: item.kind,
    coverage: item.coverage,
    coversEmptyCells: item.coversEmptyCells,
  };
  if (item.mediaPath != null) {
    shape.mediaPath = item.mediaPath;
  }
  if (item.groupId != null) {
    shape.groupId = item.groupId;
  }
  if (item.mediaId != null) {
    shape.mediaId = item.mediaId;
  }
  if (item.desc != null) {
    shape.desc = item.desc;
  }
  if (item.text != null) {
    shape.text = item.text;
  }
  if (item.rotation != null) {
    shape.rotation = item.rotation;
  }
  if (item.flip != null) {
    shape.flip = item.flip;
  }
  if (item.geometryUnavailable != null) {
    shape.geometryUnavailable = item.geometryUnavailable;
  }
  if (item.connection != null) {
    shape.connection = item.connection;
  }
  if (order) {
    shape.bandOrder = order;
  }
  return shape;
}

/**
 * Per-column index and used range for value-bearing cells.
 * Columns that hold nothing are omitted; first/last rows are 1-based Excel rows.
 */
export function buildValueCellIndex (sheet: Worksheet): {
  usedRange?: string;
  valueCellCount: number;
  columns: SheetMetaColumn[];
} {
  type ColAcc = { count: number; firstRow: number; lastRow: number };
  const byCol = new Map<number, ColAcc>();
  let minRow = Infinity;
  let maxRow = -Infinity;
  let minCol = Infinity;
  let maxCol = -Infinity;
  let valueCellCount = 0;

  for (const [ ref, cell ] of Object.entries(sheet.cells ?? {})) {
    if (cell?.v == null) {
      continue;
    }
    const range = fromA1(ref);
    if (range?.top == null || range.left == null) {
      continue;
    }
    const row0 = range.top;
    const col0 = range.left;
    const row1 = row0 + 1;
    valueCellCount++;
    minRow = Math.min(minRow, row0);
    maxRow = Math.max(maxRow, row0);
    minCol = Math.min(minCol, col0);
    maxCol = Math.max(maxCol, col0);

    const cur = byCol.get(col0);
    if (cur) {
      cur.count++;
      if (row1 < cur.firstRow) {
        cur.firstRow = row1;
      }
      if (row1 > cur.lastRow) {
        cur.lastRow = row1;
      }
    }
    else {
      byCol.set(col0, { count: 1, firstRow: row1, lastRow: row1 });
    }
  }

  const columns: SheetMetaColumn[] = [ ...byCol.entries() ]
    .sort((a, b) => a[0] - b[0])
    .map(([ col0, acc ]) => ({
      col: columnLetter(col0),
      count: acc.count,
      firstRow: acc.firstRow,
      lastRow: acc.lastRow,
    }));

  if (valueCellCount === 0) {
    return { valueCellCount: 0, columns };
  }

  const start = cellRef(minCol, minRow);
  const end = cellRef(maxCol, maxRow);
  return {
    usedRange: start === end ? start : `${start}:${end}`,
    valueCellCount,
    columns,
  };
}

/**
 * Build the meta payload for a large sheet: merges, shapes, comments, value index.
 * Returns the payload plus note/threaded splits so the gate need not re-scan.
 */
export function buildSheetMetaWithCounts (
  sheet: Worksheet,
  sidecarSheet: SheetSidecar | null | undefined,
  ctx?: SheetRenderContext | null,
): { meta: SheetMeta; noteCount: number; commentCount: number } {
  const orders = bandOrders(sidecarSheet);
  const shapes = (sidecarSheet?.items ?? []).map(item => shapeForMeta(item, orders.get(item.id)));
  const { entries: comments, noteCount, commentCount } = buildMetaComments(sheet, peopleOf(ctx));
  const index = buildValueCellIndex(sheet);
  const cf = evaluateCf(sheet, cfRulesOf(sheet, ctx));
  const meta: SheetMeta = {
    name: sheet.name,
    merges: [ ...(sheet.merges ?? []) ],
    shapes,
    comments,
    valueCellCount: index.valueCellCount,
    columns: index.columns,
  };
  if (index.usedRange != null) {
    meta.usedRange = index.usedRange;
  }
  // Same signal as the HTML footer; omit when every rule type is evaluated.
  if (cf.hasUnevaluated) {
    meta.hasUnevaluatedCf = true;
  }
  return { meta, noteCount, commentCount };
}

/**
 * Build the meta payload for a large sheet: merges, shapes, comments, value index.
 */
export function buildSheetMeta (
  sheet: Worksheet,
  sidecarSheet: SheetSidecar | null | undefined,
  ctx?: SheetRenderContext | null,
): SheetMeta {
  return buildSheetMetaWithCounts(sheet, sidecarSheet, ctx).meta;
}

/**
 * Choose HTML vs jsonl and produce the artifact file bodies for one sheet.
 *
 * Large sheets get `<slug>.jsonl` plus `<slug>.meta.json` (merges + shapes +
 * comments). Ordinary sheets get `<slug>.html` from the S4 renderer.
 *
 * `emitted` is what the files actually carry, for the count gate.
 */
export function buildSheetOutput (
  sheet: Worksheet,
  sidecarSheet: SheetSidecar | null | undefined,
  ctx?: SheetRenderContext | null,
  options?: { threshold?: number },
): SheetOutput {
  const threshold = options?.threshold ?? LARGE_SHEET_VALUE_CELL_THRESHOLD;
  const format = chooseSheetOutputFormat(sheet, threshold);
  const slug = sheetSlug(sheet.name);

  if (format === 'jsonl') {
    const { meta, noteCount, commentCount } = buildSheetMetaWithCounts(sheet, sidecarSheet, ctx);
    const jsonl = renderSheetJsonlResult(sheet, ctx);
    return {
      format: 'jsonl',
      slug,
      file: `${slug}.jsonl`,
      content: jsonl.content,
      metaFile: `${slug}.meta.json`,
      metaContent: `${JSON.stringify(meta, null, 2)}\n`,
      emitted: {
        annotations: meta.shapes.length,
        notes: noteCount,
        comments: commentCount,
        cells: jsonl.valueCellCount,
      },
    };
  }

  // HTML path writes every note, threaded comment, and sidecar item it is given.
  const html = renderSheetResult(sheet, sidecarSheet, ctx);
  return {
    format: 'html',
    slug,
    file: `${slug}.html`,
    content: html.html,
    emitted: {
      annotations: sidecarSheet?.items.length ?? 0,
      notes: sheet.notes?.length ?? 0,
      comments: sheet.comments?.length ?? 0,
      cells: html.valueCellCount,
    },
  };
}
