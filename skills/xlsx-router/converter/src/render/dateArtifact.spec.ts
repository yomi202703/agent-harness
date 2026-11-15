import { describe, it, expect } from 'vitest';
import { mkdtemp, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { writeArtifact } from '../artifact.ts';
import { convertBinary } from '../convertBinary.ts';
import { buildSidecar } from '../geometry/sidecar.ts';
import { renderSheet } from './sheetHtml.ts';
import { renderSheetJsonl } from './sheetJsonl.ts';

describe('date-time.xlsx artifact', () => {
  it('renders 1987-11-19 and keeps the serial on the HTML cell', async () => {
    const bin = await readFile('./tests/excel/date-time.xlsx');
    const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-date-'));
    const result = await writeArtifact(bin, outDir, { filename: 'date-time.xlsx' });

    const htmlFile = result.files.find(f => f.endsWith('.html'));
    expect(htmlFile).toBeTruthy();
    const html = await readFile(join(outDir, htmlFile!), 'utf8');

    expect(html).toContain('1987-11-19');
    // A2 is serial 32100 under m/d/yy; must not appear as the bare number alone.
    const a2 = /<td[^>]*data-ref="A2"[^>]*>[\s\S]*?<\/td>/.exec(html);
    expect(a2).toBeTruthy();
    expect(a2![0]).toContain('1987-11-19');
    expect(a2![0]).toMatch(/data-serial="32100"/);
    expect(a2![0]).not.toMatch(/>32100</);
  });
});

describe('locale-numfmt-56.xlsx', () => {
  it('renders builtin numFmtId 56 as an ISO date', async () => {
    const bin = await readFile('./tests/excel/locale-numfmt-56.xlsx');
    const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-nf56-'));
    const result = await writeArtifact(bin, outDir, { filename: 'locale-numfmt-56.xlsx' });

    const htmlFile = result.files.find(f => f.endsWith('.html'));
    expect(htmlFile).toBeTruthy();
    const html = await readFile(join(outDir, htmlFile!), 'utf8');
    expect(html).toContain('1987-11-19');
    expect(html).toMatch(/data-serial="32100"/);
    expect(html).not.toMatch(/>32100</);
  });
});

describe('locale-numfmt-27.xlsx', () => {
  it('warns and does not convert id 27', async () => {
    const bin = await readFile('./tests/excel/locale-numfmt-27.xlsx');
    const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-nf27-'));
    const result = await writeArtifact(bin, outDir, { filename: 'locale-numfmt-27.xlsx' });

    expect(result.warnings.some(w => w.includes('numFmtId 27'))).toBe(true);

    const htmlFile = result.files.find(f => f.endsWith('.html'));
    expect(htmlFile).toBeTruthy();
    const html = await readFile(join(outDir, htmlFile!), 'utf8');
    // Still the raw number; no ISO conversion.
    expect(html).toContain('32100');
    expect(html).not.toContain('1987-11-19');
    expect(html).not.toMatch(/data-serial=/);
  });
});

describe('jsonl iso field', () => {
  it('keeps v as the serial and adds iso', () => {
    const sheet = {
      name: 'Sheet1',
      cells: {
        A1: { v: 32100, s: 1 },
        B1: { v: 0.5, s: 2 },
        C1: { v: 42, s: 0 },
      },
      columns: [],
      rows: [],
      merges: [],
      defaults: { colWidth: 65, rowHeight: 16 },
      hidden: 0 as const,
    };
    const ctx = {
      styles: [
        {},
        { numberFormat: 'm/d/yy' },
        { numberFormat: 'h:mm:ss' },
      ],
    };
    const lines = renderSheetJsonl(sheet as never, ctx as never)
      .trim()
      .split('\n')
      .map(l => JSON.parse(l) as { ref: string; v: number; iso?: string });

    const a1 = lines.find(l => l.ref === 'A1')!;
    expect(a1.v).toBe(32100);
    expect(a1.iso).toBe('1987-11-19');

    const b1 = lines.find(l => l.ref === 'B1')!;
    expect(b1.v).toBe(0.5);
    expect(b1.iso).toBe('12:00:00');

    const c1 = lines.find(l => l.ref === 'C1')!;
    expect(c1.v).toBe(42);
    expect(c1.iso).toBeUndefined();
  });
});

describe('html shapes via renderSheet', () => {
  it('emits each ISO shape with data-serial', () => {
    const sheet = {
      name: 'Sheet1',
      cells: {
        A1: { v: 32100, s: 1 },
        B1: { v: 32100.5, s: 2 },
        C1: { v: 0.123, s: 3 },
      },
      columns: [],
      rows: [],
      merges: [],
      defaults: { colWidth: 65, rowHeight: 16 },
      hidden: 0 as const,
    };
    const ctx = {
      styles: [
        {},
        { numberFormat: 'yyyy-mm-dd' },
        { numberFormat: 'yyyy-mm-dd hh:mm:ss' },
        { numberFormat: 'h:mm:ss' },
      ],
    };
    const html = renderSheet(sheet as never, null, ctx as never);
    expect(html).toMatch(/data-ref="A1"[^>]*data-serial="32100"[^>]*>1987-11-19</);
    expect(html).toMatch(
      /data-ref="B1"[^>]*data-serial="32100\.5"[^>]*>1987-11-19T12:00:00</,
    );
    expect(html).toMatch(/data-ref="C1"[^>]*data-serial="0\.123"[^>]*>02:57:07</);
  });
});

describe('convertBinary fixture surface unchanged for date-time', () => {
  it('still exposes raw serials on cells (no convertBinary change)', async () => {
    const bin = await readFile('./tests/excel/date-time.xlsx');
    const wb = await convertBinary(bin, 'date-time.xlsx');
    expect(wb.sheets[0]!.cells.A2!.v).toBe(32100);
    // Render path is what turns it into ISO.
    const html = renderSheet(wb.sheets[0]!, buildSidecar(wb).sheets[wb.sheets[0]!.name], wb);
    expect(html).toContain('1987-11-19');
  });
});
