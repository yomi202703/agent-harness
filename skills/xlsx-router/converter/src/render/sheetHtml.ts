import type { Cell, Person, Style, Worksheet } from '@jsfkit/types';
import type { SheetSidecar, SidecarItem } from '../geometry/sidecar.ts';
import { cellRef } from '../geometry/coverage.ts';
import { fromA1 } from '../utils/fromA1.ts';
import { nfkcKey } from '../utils/nfkcKey.ts';
import { toA1 } from '../utils/toA1.ts';
import {
  EVALUATED_CF_RULE_TYPES,
  type ConditionalFormatRule,
} from './conditionalFormatting.ts';
import { isoFromSerial } from './dateIso.ts';
import { resolveCellFormula } from './resolveFormula.ts';

export type { ConditionalFormatRule } from './conditionalFormatting.ts';
export { EVALUATED_CF_RULE_TYPES } from './conditionalFormatting.ts';

/**
 * Optional inputs the HTML renderer needs that are not on a bare Worksheet.
 * Callers may pass a Workbook (has `people` / `styles` / `formulas`), a
 * ConversionContext (has `workbook.people`), or a plain object with `people` /
 * `conditionalFormatting`.
 */
export type SheetRenderContext = {
  people?: Person[];
  /**
   * Conditional formatting rules for this sheet. Not present on JSF Worksheet today;
   * the artifact pipeline supplies them when it has re-read the worksheet XML.
   */
  conditionalFormatting?: ConditionalFormatRule[];
  workbook?: {
    people?: Person[];
    styles?: Style[];
    /** R1C1 formula list; cell.f is an index into this when numeric. */
    formulas?: string[];
  } | null;
  /** JSF styles list (index = cell.s). Present when a Workbook is passed as ctx. */
  styles?: Style[];
  /**
   * Shared formula list (index = cell.f when numeric). Present when a Workbook
   * is spread into ctx, or when passed explicitly.
   */
  formulas?: string[];
  /**
   * style index → numFmtId from xl/styles.xml. Required to detect locale-only
   * date builtins (50-58) that carry no format code on the JSF style.
   */
  styleNumFmtIds?: ReadonlyMap<number, number>;
};

/** HTML body plus how many value-bearing cells were written into the table. */
export type SheetHtmlResult = {
  html: string;
  /** Feeds the count gate; must equal cells with `v != null` that got a `<td>`. */
  valueCellCount: number;
};

type MergeSpan = { rowspan: number; colspan: number };
type BandOrder = { index: number; total: number };

const ESC: Record<string, string> = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
};

function escapeHtml (s: string): string {
  return s.replace(/[&<>"]/g, ch => ESC[ch] ?? ch);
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

function parseMergeMap (merges: string[] | undefined): {
  spanAt: Map<string, MergeSpan>;
  skip: Set<string>;
} {
  const spanAt = new Map<string, MergeSpan>();
  const skip = new Set<string>();
  for (const ref of merges ?? []) {
    const range = fromA1(ref);
    if (!range) {
      continue;
    }
    const top = range.top ?? 0;
    const left = range.left ?? 0;
    const bottom = range.bottom ?? top;
    const right = range.right ?? left;
    const anchor = toA1(left, top);
    spanAt.set(anchor, {
      rowspan: bottom - top + 1,
      colspan: right - left + 1,
    });
    for (let r = top; r <= bottom; r++) {
      for (let c = left; c <= right; c++) {
        const id = toA1(c, r);
        if (id !== anchor) {
          skip.add(id);
        }
      }
    }
  }
  return { spanAt, skip };
}

function expandSqref (sqref: string): string[] {
  const out: string[] = [];
  for (const part of sqref.trim().split(/\s+/).filter(Boolean)) {
    const range = fromA1(part);
    if (!range) {
      continue;
    }
    const top = range.top ?? 0;
    const left = range.left ?? 0;
    const bottom = range.bottom ?? top;
    const right = range.right ?? left;
    for (let r = top; r <= bottom; r++) {
      for (let c = left; c <= right; c++) {
        out.push(toA1(c, r));
      }
    }
  }
  return out;
}

function parseFormulaScalar (raw: string | undefined): string | number | boolean | null {
  if (raw == null) {
    return null;
  }
  const t = raw.trim();
  if (t === '') {
    return null;
  }
  if (t.startsWith('"') && t.endsWith('"')) {
    return t.slice(1, -1);
  }
  if (/^true$/i.test(t)) {
    return true;
  }
  if (/^false$/i.test(t)) {
    return false;
  }
  const n = Number(t);
  if (!Number.isNaN(n) && t !== '') {
    return n;
  }
  return t;
}

function cellComparable (cell: Cell | undefined): string | number | boolean | null {
  if (cell?.v == null || cell.v === '') {
    return null;
  }
  return cell.v as string | number | boolean;
}

function compareValues (
  a: string | number | boolean | null,
  b: string | number | boolean | null,
): number | null {
  if (a == null || b == null) {
    return null;
  }
  if (typeof a === 'number' && typeof b === 'number') {
    return a < b ? -1 : a > b ? 1 : 0;
  }
  const sa = String(a);
  const sb = String(b);
  return sa < sb ? -1 : sa > sb ? 1 : 0;
}

function evalCellIs (
  cell: Cell | undefined,
  operator: string | undefined,
  formulas: string[] | undefined,
): boolean {
  const v = cellComparable(cell);
  const f0 = parseFormulaScalar(formulas?.[0]);
  const f1 = parseFormulaScalar(formulas?.[1]);
  const op = operator ?? 'equal';

  if (op === 'between' || op === 'notBetween') {
    const c0 = compareValues(v, f0);
    const c1 = compareValues(v, f1);
    if (c0 == null || c1 == null) {
      return false;
    }
    // Formulas may be unordered; Excel treats between as inclusive of both ends.
    const lo = compareValues(f0, f1)! <= 0 ? f0 : f1;
    const hi = compareValues(f0, f1)! <= 0 ? f1 : f0;
    const ge = compareValues(v, lo);
    const le = compareValues(v, hi);
    if (ge == null || le == null) {
      return false;
    }
    const inside = ge >= 0 && le <= 0;
    return op === 'between' ? inside : !inside;
  }

  const cmp = compareValues(v, f0);
  if (op === 'equal') {
    return cmp === 0;
  }
  if (op === 'notEqual') {
    return cmp != null && cmp !== 0;
  }
  if (op === 'greaterThan') {
    return cmp != null && cmp > 0;
  }
  if (op === 'greaterThanOrEqual') {
    return cmp != null && cmp >= 0;
  }
  if (op === 'lessThan') {
    return cmp != null && cmp < 0;
  }
  if (op === 'lessThanOrEqual') {
    return cmp != null && cmp <= 0;
  }
  if (op === 'containsText') {
    return v != null && f0 != null && String(v).includes(String(f0));
  }
  if (op === 'notContains') {
    return v != null && f0 != null && !String(v).includes(String(f0));
  }
  if (op === 'beginsWith') {
    return v != null && f0 != null && String(v).startsWith(String(f0));
  }
  if (op === 'endsWith') {
    return v != null && f0 != null && String(v).endsWith(String(f0));
  }
  return false;
}

/**
 * Evaluate rules whose type is in {@link EVALUATED_CF_RULE_TYPES}.
 * Other types set hasUnevaluated so HTML and JSONL can both surface that fact.
 */
export function evaluateCf (
  sheet: Worksheet,
  rules: ConditionalFormatRule[],
): { hits: Map<string, string[]>; hasUnevaluated: boolean } {
  const hits = new Map<string, string[]>();
  let hasUnevaluated = false;

  const push = (ref: string, label: string) => {
    const list = hits.get(ref);
    if (list) {
      if (!list.includes(label)) {
        list.push(label);
      }
    }
    else {
      hits.set(ref, [ label ]);
    }
  };

  for (const rule of rules) {
    if (!EVALUATED_CF_RULE_TYPES.has(rule.type)) {
      hasUnevaluated = true;
      continue;
    }
    if (rule.type === 'cellIs') {
      // Prefer the dxf-derived meaning; fall back without inventing a colour.
      const meaning = rule.meaning ?? 'matched';
      for (const ref of expandSqref(rule.sqref)) {
        if (evalCellIs(sheet.cells[ref], rule.operator, rule.formulas)) {
          push(ref, meaning);
        }
      }
      continue;
    }
    if (rule.type === 'duplicateValues') {
      const refs = expandSqref(rule.sqref);
      const counts = new Map<string, string[]>();
      for (const ref of refs) {
        const v = cellComparable(sheet.cells[ref]);
        if (v == null) {
          continue;
        }
        const key = `${typeof v}:${String(v)}`;
        const list = counts.get(key);
        if (list) {
          list.push(ref);
        }
        else {
          counts.set(key, [ ref ]);
        }
      }
      const meaning = rule.meaning ?? 'matched';
      for (const group of counts.values()) {
        if (group.length > 1) {
          for (const ref of group) {
            push(ref, meaning);
          }
        }
      }
      continue;
    }
    // Type is listed as evaluated but has no branch: treat as unevaluated so
    // the ledger claim cannot silently outrun the implementation.
    hasUnevaluated = true;
  }

  return { hits, hasUnevaluated };
}

function bandOrders (sidecar: SheetSidecar | null | undefined): Map<string, BandOrder> {
  const map = new Map<string, BandOrder>();
  for (const band of sidecar?.relations.sameBand ?? []) {
    const total = band.length;
    band.forEach((id, i) => {
      map.set(id, { index: i + 1, total });
    });
  }
  return map;
}

/** Top-left A1 of a coverage range (`E2:F4` → `E2`, bare `E2` → `E2`). */
function coverageTopLeft (coverage: string): string | null {
  if (!coverage) {
    return null;
  }
  const head = coverage.split(':')[0];
  return head || null;
}

function formatShapeNote (item: SidecarItem, order: BandOrder | undefined): string {
  const parts: string[] = [ `種別=${item.kind}` ];
  if (item.coverage) {
    parts.push(`範囲=${item.coverage}`);
  }
  if (item.mediaPath) {
    parts.push(`media=${item.mediaPath}`);
  }
  if (order) {
    parts.push(`左右=${order.index}/${order.total}`);
  }
  parts.push(item.coversEmptyCells ? '下のセルが空' : '下のセルに値あり');
  if (item.rotation != null) {
    parts.push(`回転=${item.rotation}`);
  }
  if (item.flip) {
    parts.push(`反転=${item.flip}`);
  }
  if (item.text) {
    parts.push(`テキスト=${item.text}`);
  }
  if (item.connection) {
    const ends: string[] = [];
    if (item.connection.start) {
      ends.push(`start=${item.connection.start.id}@${item.connection.start.idx}`);
    }
    if (item.connection.end) {
      ends.push(`end=${item.connection.end.id}@${item.connection.end.idx}`);
    }
    if (ends.length) {
      parts.push(`コネクタ=${ends.join(',')}`);
    }
  }
  if (item.desc) {
    parts.push(`desc=${item.desc}`);
  }
  return `〔図形: ${parts.join(' ')}〕`;
}

function authorForComment (
  personId: string,
  people: Person[],
): string {
  const hit = people.find(p => p.id === personId);
  return hit?.displayName ?? personId;
}

function formatCommentNote (author: string, text: string): string {
  return `〔コメント: ${author}: ${text}〕`;
}

/** Comment annotation text, with an NFKC search key when the body needs one. */
type CommentAnno = {
  display: string;
  /** NFKC of the comment body only; set only when it differs from the body. */
  nfkc?: string;
};

function commentAnno (author: string, text: string): CommentAnno {
  const display = formatCommentNote(author, text);
  const nfkc = nfkcKey(text);
  return nfkc != null ? { display, nfkc } : { display };
}

function renderCommentAnno (anno: CommentAnno): string {
  const body = escapeHtml(anno.display);
  if (anno.nfkc != null) {
    return `<span data-nfkc="${escapeHtml(anno.nfkc)}">${body}</span>`;
  }
  return body;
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

/**
 * Cell display text plus optional raw serial when a date format was converted.
 * ISO is wall-clock only (no JS Date); the serial is kept in data-serial.
 */
function cellDisplay (
  cell: Cell | undefined,
  styles: Style[],
  styleNumFmtIds: ReadonlyMap<number, number> | undefined,
): { text: string; serial?: number } {
  if (cell?.v == null) {
    return { text: '' };
  }
  if (typeof cell.v === 'boolean') {
    return { text: cell.v ? 'TRUE' : 'FALSE' };
  }
  if (typeof cell.v === 'number' && cell.s != null) {
    const numberFormat = styles[cell.s]?.numberFormat;
    const numFmtId = styleNumFmtIds?.get(cell.s);
    const iso = isoFromSerial(cell.v, numberFormat, numFmtId);
    if (iso != null) {
      return { text: iso, serial: cell.v };
    }
  }
  // JSF values as-is: number/string stringified without locale formatting.
  return { text: String(cell.v) };
}

function usedBounds (
  sheet: Worksheet,
  sidecar: SheetSidecar | null | undefined,
  noteRefs: Iterable<string>,
): { maxRow: number; maxCol: number } {
  let maxRow = 0;
  let maxCol = 0;

  const absorb = (ref: string) => {
    const range = fromA1(ref);
    if (!range) {
      return;
    }
    maxRow = Math.max(maxRow, (range.bottom ?? range.top ?? 0) + 1);
    maxCol = Math.max(maxCol, (range.right ?? range.left ?? 0) + 1);
  };

  for (const id of Object.keys(sheet.cells ?? {})) {
    absorb(id);
  }
  for (const m of sheet.merges ?? []) {
    absorb(m);
  }
  for (const ref of noteRefs) {
    absorb(ref);
  }
  for (const item of sidecar?.items ?? []) {
    if (item.coverage) {
      absorb(item.coverage);
    }
  }

  // At least a 1×1 table so empty sheets still render.
  if (maxRow < 1) {
    maxRow = 1;
  }
  if (maxCol < 1) {
    maxCol = 1;
  }
  return { maxRow, maxCol };
}

/**
 * Render one worksheet as structure-preserving HTML for an AI reader.
 *
 * - Merges become rowspan/colspan; dependent cells are omitted.
 * - Cell values are the JSF `v` values, except date-formatted numbers which
 *   become ISO wall-clock strings with the raw serial in `data-serial`.
 * - Formula text is resolved from `wb.formulas` into `data-f` (never a bare index).
 * - Notes and threaded comments become `〔コメント: 著者: 本文〕` on the anchor cell.
 * - Sidecar shapes/images become `〔図形: …〕` on the coverage top-left cell.
 * - Unresolved geometry is listed after the table under 位置不明.
 * - Evaluated cellIs / duplicateValues CF rules set `data-cf` on matching cells.
 *
 * Returns the HTML plus the count of value-bearing cells written (for the gate).
 */
export function renderSheetResult (
  sheet: Worksheet,
  sidecarSheet: SheetSidecar | null | undefined,
  ctx?: SheetRenderContext | null,
): SheetHtmlResult {
  const people = peopleOf(ctx);
  const styles = stylesOf(ctx);
  const formulas = formulasOf(ctx);
  const styleNumFmtIds = ctx?.styleNumFmtIds;
  const { spanAt, skip } = parseMergeMap(sheet.merges);
  const orders = bandOrders(sidecarSheet);
  const cf = evaluateCf(sheet, cfRulesOf(sheet, ctx));

  // Notes + threaded comments keyed by cell ref.
  const commentsByRef = new Map<string, CommentAnno[]>();
  const addComment = (ref: string, anno: CommentAnno) => {
    const list = commentsByRef.get(ref);
    if (list) {
      list.push(anno);
    }
    else {
      commentsByRef.set(ref, [ anno ]);
    }
  };

  for (const note of sheet.notes ?? []) {
    addComment(note.ref, commentAnno(note.author, note.text));
  }
  for (const c of sheet.comments ?? []) {
    const author = authorForComment(c.personId, people);
    addComment(c.ref, commentAnno(author, c.text));
  }

  // Shapes/images by coverage top-left. Geometry failures go to the footer.
  const shapesByRef = new Map<string, string[]>();
  const unknown: SidecarItem[] = [];
  // Emit shape notes in left-to-right order within a band, then by z, then by id.
  const placeable = (sidecarSheet?.items ?? [])
    .filter(i => {
      if (i.geometryUnavailable || !i.coverage) {
        if (i.geometryUnavailable) {
          unknown.push(i);
        }
        return false;
      }
      return true;
    })
    .slice()
    .sort((a, b) => {
      const oa = orders.get(a.id);
      const ob = orders.get(b.id);
      const sameBand = sidecarSheet?.relations.sameBand
        .some(band => band.includes(a.id) && band.includes(b.id)) ?? false;
      if (sameBand && oa != null && ob != null) {
        return oa.index - ob.index;
      }
      if (a.rect.y !== b.rect.y) {
        return a.rect.y - b.rect.y;
      }
      if (a.rect.x !== b.rect.x) {
        return a.rect.x - b.rect.x;
      }
      return a.z - b.z || a.id.localeCompare(b.id);
    });

  for (const item of placeable) {
    const tl = coverageTopLeft(item.coverage);
    if (!tl) {
      unknown.push(item);
      continue;
    }
    const note = formatShapeNote(item, orders.get(item.id));
    const list = shapesByRef.get(tl);
    if (list) {
      list.push(note);
    }
    else {
      shapesByRef.set(tl, [ note ]);
    }
  }

  // Redirect annotations that landed on a merge dependent cell to the merge anchor.
  const redirectToAnchor = (ref: string): string => {
    const range = fromA1(ref);
    if (!range) {
      return ref;
    }
    // Walk merges: if ref is inside one, return its anchor.
    for (const m of sheet.merges ?? []) {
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
  };

  const foldMap = <T>(src: Map<string, T[]>): Map<string, T[]> => {
    const out = new Map<string, T[]>();
    for (const [ ref, notes ] of src) {
      const tgt = redirectToAnchor(ref);
      const list = out.get(tgt);
      if (list) {
        list.push(...notes);
      }
      else {
        out.set(tgt, [ ...notes ]);
      }
    }
    return out;
  };

  const commentsFolded = foldMap(commentsByRef);
  const shapesFolded = foldMap(shapesByRef);

  const allAnnoRefs = [
    ...commentsFolded.keys(),
    ...shapesFolded.keys(),
    ...cf.hits.keys(),
  ];
  const { maxRow, maxCol } = usedBounds(sheet, sidecarSheet, allAnnoRefs);

  const rows: string[] = [];
  let valueCellCount = 0;
  for (let r = 0; r < maxRow; r++) {
    const cells: string[] = [];
    for (let c = 0; c < maxCol; c++) {
      const ref = cellRef(c, r);
      if (skip.has(ref)) {
        continue;
      }
      const cell = sheet.cells[ref];
      if (cell?.v != null) {
        // Only cells that receive a <td> count toward the gate.
        valueCellCount++;
      }
      const span = spanAt.get(ref);
      const attrs: string[] = [ `data-ref="${ref}"` ];
      if (span) {
        if (span.rowspan > 1) {
          attrs.push(`rowspan="${span.rowspan}"`);
        }
        if (span.colspan > 1) {
          attrs.push(`colspan="${span.colspan}"`);
        }
      }
      const cfLabels = cf.hits.get(ref);
      if (cfLabels && cfLabels.length > 0) {
        attrs.push(`data-cf="${escapeHtml(cfLabels.join('; '))}"`);
      }

      const formula = resolveCellFormula(cell, sheet, formulas);
      if (formula != null) {
        attrs.push(`data-f="${escapeHtml(formula)}"`);
      }

      const display = cellDisplay(cell, styles, styleNumFmtIds);
      if (display.serial != null) {
        attrs.push(`data-serial="${display.serial}"`);
      }
      // Search key only: the cell body stays the workbook's verbatim text.
      const cellNfkc = nfkcKey(display.text);
      if (cellNfkc != null) {
        attrs.push(`data-nfkc="${escapeHtml(cellNfkc)}"`);
      }
      const value = escapeHtml(display.text);
      const shapeNotes = (shapesFolded.get(ref) ?? []).map(escapeHtml).join('');
      const commentNotes = (commentsFolded.get(ref) ?? []).map(renderCommentAnno).join('');
      // Shapes first (left-to-right already ordered), then comments.
      cells.push(`<td ${attrs.join(' ')}>${value}${shapeNotes}${commentNotes}</td>`);
    }
    rows.push(`  <tr>${cells.join('')}</tr>`);
  }

  const parts: string[] = [
    `<table data-sheet="${escapeHtml(sheet.name)}">`,
    ...rows,
    '</table>',
  ];

  if (unknown.length > 0) {
    parts.push('<section class="geometry-unknown">');
    parts.push('<p>位置不明</p>');
    parts.push('<ul>');
    for (const item of unknown) {
      const bits = [ `id=${item.id}`, `kind=${item.kind}` ];
      if (item.geometryUnavailable) {
        bits.push(`reason=${item.geometryUnavailable}`);
      }
      if (item.mediaPath) {
        bits.push(`media=${item.mediaPath}`);
      }
      if (item.text) {
        bits.push(`text=${item.text}`);
      }
      parts.push(`  <li>${escapeHtml(bits.join(' '))}</li>`);
    }
    parts.push('</ul>');
    parts.push('</section>');
  }

  if (cf.hasUnevaluated) {
    parts.push('<p>この表に評価していない条件付き書式がある</p>');
  }

  return {
    html: parts.join('\n') + '\n',
    valueCellCount,
  };
}

/** HTML only; see {@link renderSheetResult} when the cell count is needed. */
export function renderSheet (
  sheet: Worksheet,
  sidecarSheet: SheetSidecar | null | undefined,
  ctx?: SheetRenderContext | null,
): string {
  return renderSheetResult(sheet, sidecarSheet, ctx).html;
}
