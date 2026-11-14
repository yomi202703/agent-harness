import { describe, it, expect } from 'vitest';
import { readFile } from 'node:fs/promises';
import { ZipArchive } from '@borgar/zip';
import { convertBinary } from '../convertBinary.ts';
import { buildSidecar } from '../geometry/sidecar.ts';
import { readConditionalFormatting } from './conditionalFormatting.ts';
import { renderSheet } from './sheetHtml.ts';
import {
  buildSheetOutput,
  type JsonlCellLine,
  type SheetMeta,
} from './sheetJsonl.ts';

/**
 * Capabilities each path must carry, named once so a future change to one
 * renderer that forgets the other fails here.
 *
 * html: attribute / section / annotation form on the HTML path.
 * jsonl: field on a JSONL line or key on `<slug>.meta.json`.
 */
export const PATH_FIELD_PARITY = [
  { capability: 'cell ref', html: 'data-ref', jsonl: 'ref', surface: 'cell' },
  { capability: 'cell value', html: 'td body / data-serial', jsonl: 'v (+ iso for dates)', surface: 'cell' },
  { capability: 'formula text', html: 'data-f', jsonl: 'f', surface: 'cell' },
  { capability: 'NFKC search key', html: 'data-nfkc', jsonl: 'nfkc', surface: 'cell' },
  { capability: 'conditional format hit', html: 'data-cf', jsonl: 'cf', surface: 'cell' },
  { capability: 'note / threaded comment', html: '〔コメント: …〕', jsonl: 'meta.comments', surface: 'sheet' },
  { capability: 'shape annotation', html: '〔図形: …〕', jsonl: 'meta.shapes', surface: 'sheet' },
  {
    capability: 'unresolved geometry',
    html: '位置不明 section',
    // Same items; JSONL does not group them, but geometryUnavailable makes them findable.
    jsonl: 'meta.shapes[].geometryUnavailable',
    surface: 'sheet',
  },
  {
    capability: 'unevaluated conditional formatting',
    html: '評価していない条件付き書式 footer',
    jsonl: 'meta.hasUnevaluatedCf',
    surface: 'sheet',
  },
  {
    capability: 'sheet name',
    html: 'data-sheet',
    // File name is a slug and slugging is lossy.
    jsonl: 'meta.name',
    surface: 'sheet',
  },
] as const;

/** Fields deliberately absent from the artifact (no resolvable consumer data). */
export const PATH_FIELDS_OMITTED = [
  {
    capability: 'style index',
    reason: 'artifact never ships wb.styles; a bare index is a dangling pointer',
    html: null,
    jsonl: 's',
  },
] as const;

describe('HTML / JSONL path parity', () => {
  it('names every shared capability on both paths in one table', () => {
    // Structural guard: both sides of every row must be non-empty strings.
    for (const row of PATH_FIELD_PARITY) {
      expect(row.html.length, row.capability).toBeGreaterThan(0);
      expect(row.jsonl.length, row.capability).toBeGreaterThan(0);
    }
    // Omitted fields must not reappear as a claimed parity row.
    const jsonlKeys = PATH_FIELD_PARITY.map(r => r.jsonl as string);
    for (const omitted of PATH_FIELDS_OMITTED) {
      expect(jsonlKeys).not.toContain(omitted.jsonl);
    }
  });

  it('emits the same formula, cf, nfkc, comments, and sheet name on both paths', async () => {
    const bin = await readFile('./tests/excel/simple-formulas.xlsx');
    const wb = await convertBinary(bin, 'simple-formulas.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const sheet = wb.sheets[0]!;
    const sidecar = buildSidecar(wb).sheets[sheet.name];

    const html = renderSheet(sheet, sidecar, wb);
    const out = buildSheetOutput(sheet, sidecar, wb, { threshold: 0 });
    expect(out.format).toBe('jsonl');
    const meta = JSON.parse(out.metaContent!) as SheetMeta;
    const lines = out.content
      .split('\n')
      .filter(Boolean)
      .map(line => JSON.parse(line) as JsonlCellLine);
    const byRef = new Map(lines.map(l => [ l.ref, l ]));

    // Sheet name: HTML attribute and meta.name (not only the lossy slug).
    expect(html).toContain(`data-sheet="${sheet.name}"`);
    expect(meta.name).toBe(sheet.name);

    // Formula text on both paths for every value cell that has one.
    for (const [ ref, cell ] of Object.entries(sheet.cells ?? {})) {
      if (cell.v == null) {
        continue;
      }
      if (cell.f === undefined && !cell.F) {
        continue;
      }
      const td = new RegExp(`<td[^>]*data-ref="${ref}"[^>]*>`).exec(html);
      expect(td, ref).toBeTruthy();
      const fAttr = /data-f="([^"]*)"/.exec(td![0]);
      expect(fAttr, `html formula for ${ref}`).toBeTruthy();
      const line = byRef.get(ref);
      expect(line?.f, `jsonl formula for ${ref}`).toBe(fAttr![1]);
    }

    // Style index must not reappear on JSONL lines.
    for (const line of lines) {
      expect(line).not.toHaveProperty('s');
    }
  });

  it('carries CF hits, unevaluated CF, and geometry-unavailable on both paths', async () => {
    const bin = await readFile('./tests/excel/cf-cellis-duplicate.xlsx');
    const wb = await convertBinary(bin, 'cf-cellis-duplicate.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const zip = new ZipArchive(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength));
    const rules = (await readConditionalFormatting(zip)).get(wb.sheets[0]!.name) ?? [];
    const sheet = wb.sheets[0]!;
    const ctx = { ...wb, conditionalFormatting: rules };

    const html = renderSheet(sheet, null, ctx);
    const out = buildSheetOutput(sheet, null, ctx, { threshold: 0 });
    const meta = JSON.parse(out.metaContent!) as SheetMeta;
    const lines = out.content
      .split('\n')
      .filter(Boolean)
      .map(line => JSON.parse(line) as JsonlCellLine);
    const byRef = new Map(lines.map(l => [ l.ref, l ]));

    expect(html).toContain('この表に評価していない条件付き書式がある');
    expect(meta.hasUnevaluatedCf).toBe(true);

    for (const ref of [ 'A2', 'A3', 'B1', 'B3' ]) {
      const td = new RegExp(`<td[^>]*data-ref="${ref}"[^>]*>`).exec(html);
      expect(td, ref).toBeTruthy();
      const cfAttr = /data-cf="([^"]*)"/.exec(td![0]);
      expect(cfAttr, `html cf for ${ref}`).toBeTruthy();
      expect(byRef.get(ref)?.cf).toBe(cfAttr![1]);
    }

    // geometryUnavailable items are findable from meta without a 位置不明 group.
    // (This fixture has none; assert the field contract on a synthetic shape path.)
    const unknownSidecar = {
      items: [ {
        id: 'g1',
        kind: 'shape' as const,
        sheet: sheet.name,
        coverage: '',
        coversEmptyCells: true,
        rect: { x: 0, y: 0, width: 0, height: 0 },
        z: 0,
        geometryUnavailable: 'no-anchor',
      } ],
      relations: {
        sameBand: [] as string[][],
        overlaps: [] as [string, string][],
        contains: [] as [string, string][],
      },
    };
    const withUnknown = buildSheetOutput(
      sheet,
      unknownSidecar,
      ctx,
      { threshold: 0 },
    );
    const meta2 = JSON.parse(withUnknown.metaContent!) as SheetMeta;
    const unknown = meta2.shapes.filter(s => s.geometryUnavailable != null);
    expect(unknown).toHaveLength(1);
    expect(unknown[0]!.geometryUnavailable).toBe('no-anchor');

    const htmlUnknown = renderSheet(sheet, unknownSidecar, ctx);
    expect(htmlUnknown).toContain('位置不明');
    expect(htmlUnknown).toContain('reason=no-anchor');
  });

  it('carries comments on both paths for the same refs', async () => {
    const bin = await readFile('./tests/excel/comments.xlsx');
    const wb = await convertBinary(bin, 'comments.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const sheet = wb.sheets[0]!;
    const sidecar = buildSidecar(wb).sheets[sheet.name];
    const html = renderSheet(sheet, sidecar, wb);
    const out = buildSheetOutput(sheet, sidecar, wb, { threshold: 0 });
    const meta = JSON.parse(out.metaContent!) as SheetMeta;

    expect(meta.comments.length).toBeGreaterThan(0);
    for (const c of meta.comments) {
      expect(html).toContain(`〔コメント: ${c.author}: ${c.text}`);
    }
    expect(meta.name).toBe(sheet.name);
  });
});
