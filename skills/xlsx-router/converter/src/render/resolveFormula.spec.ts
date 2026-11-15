import { describe, it, expect } from 'vitest';
import { readFile } from 'node:fs/promises';
import { convertBinary } from '../convertBinary.ts';
import { resolveCellFormula } from './resolveFormula.ts';
import { renderSheet } from './sheetHtml.ts';
import { renderSheetJsonl, type JsonlCellLine } from './sheetJsonl.ts';

describe('resolveCellFormula', () => {
  it('resolves an index into wb.formulas on both HTML and JSONL paths', async () => {
    const bin = await readFile('./tests/excel/a-single-lambda.xlsx');
    const wb = await convertBinary(bin, 'a-single-lambda.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const sheet = wb.sheets[0]!;
    const cell = sheet.cells.A1!;
    expect(cell.f).toBe(0);
    expect(wb.formulas?.[0]).toBe('LAMBDA(a,b,a*b)');

    const text = resolveCellFormula(cell, sheet, wb.formulas);
    expect(text).toBe('LAMBDA(a,b,a*b)');

    const html = renderSheet(sheet, null, wb);
    const a1 = /<td[^>]*data-ref="A1"[^>]*>/.exec(html);
    expect(a1).toBeTruthy();
    expect(a1![0]).toContain('data-f="LAMBDA(a,b,a*b)"');
    // Must not leave the bare index on the attribute.
    expect(a1![0]).not.toMatch(/data-f="0"/);

    const lines = renderSheetJsonl(sheet, wb)
      .split('\n')
      .filter(Boolean)
      .map(line => JSON.parse(line) as JsonlCellLine);
    expect(lines).toHaveLength(1);
    expect(lines[0]!.f).toBe('LAMBDA(a,b,a*b)');
    expect(typeof lines[0]!.f).toBe('string');
  });

  it('gives a shared-formula dependent the anchor formula text', async () => {
    const bin = await readFile('./tests/excel/simple-formulas.xlsx');
    const wb = await convertBinary(bin, 'simple-formulas.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const sheet = wb.sheets[1]!;
    const anchor = sheet.cells.D2!;
    const dependent = sheet.cells.D3!;
    expect(anchor.F).toBe('D2:D7');
    expect(anchor.f).toBe(3);
    expect(dependent.F).toBe('D2:D7');
    expect(dependent.f).toBeUndefined();

    const expected = wb.formulas![3]!;
    expect(expected).toBe('ROUND(RC[-1]:R[5]C[-1]*100,1)');
    expect(resolveCellFormula(dependent, sheet, wb.formulas)).toBe(expected);
    expect(resolveCellFormula(anchor, sheet, wb.formulas)).toBe(expected);

    const html = renderSheet(sheet, null, wb);
    for (const ref of [ 'D2', 'D3', 'D7' ]) {
      const td = new RegExp(`<td[^>]*data-ref="${ref}"[^>]*>`).exec(html);
      expect(td, ref).toBeTruthy();
      expect(td![0]).toContain(`data-f="${expected}"`);
    }

    const byRef = Object.fromEntries(
      renderSheetJsonl(sheet, wb)
        .split('\n')
        .filter(Boolean)
        .map(line => {
          const row = JSON.parse(line) as JsonlCellLine;
          return [ row.ref, row ];
        }),
    );
    expect(byRef.D2!.f).toBe(expected);
    expect(byRef.D3!.f).toBe(expected);
    expect(byRef.D7!.f).toBe(expected);
  });

  it('says so when the formula index cannot be resolved', () => {
    const sheet = {
      name: 'S',
      cells: {
        A1: { v: 1, f: 99 as number },
        B1: { v: 2, F: 'B1:B2' },
      },
    };
    expect(resolveCellFormula(sheet.cells.A1, sheet as never, [])).toBe(
      'unresolved formula (index 99)',
    );
    expect(resolveCellFormula(sheet.cells.B1, sheet as never, [])).toBe(
      'unresolved formula (range B1:B2)',
    );
    // Never emit a bare index or an empty string.
    const html = renderSheet(sheet as never, null, { formulas: [] });
    expect(html).toContain('data-f="unresolved formula (index 99)"');
    expect(html).toContain('data-f="unresolved formula (range B1:B2)"');
    const lines = renderSheetJsonl(sheet as never, { formulas: [] })
      .split('\n')
      .filter(Boolean)
      .map(line => JSON.parse(line) as JsonlCellLine);
    expect(lines.find(l => l.ref === 'A1')!.f).toBe('unresolved formula (index 99)');
    expect(lines.find(l => l.ref === 'B1')!.f).toBe('unresolved formula (range B1:B2)');
  });
});
