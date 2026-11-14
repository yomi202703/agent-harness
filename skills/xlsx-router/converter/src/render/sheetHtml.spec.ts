import { describe, it, expect } from 'vitest';
import { mkdtemp, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ZipArchive } from '@borgar/zip';
import { convertBinary } from '../convertBinary.ts';
import { featureLedger } from '../coverage/ledger.ts';
import { buildSidecar } from '../geometry/sidecar.ts';
import { fromA1 } from '../utils/fromA1.ts';
import { attachMediaPaths, createMediaWriter } from '../media/extract.ts';
import { writeArtifact } from '../artifact.ts';
import {
  EVALUATED_CF_RULE_TYPES,
  readConditionalFormatting,
} from './conditionalFormatting.ts';
import { renderSheet } from './sheetHtml.ts';

describe('renderSheet', () => {
  it('emits rowspan/colspan that match the workbook merges', async () => {
    const bin = await readFile('./tests/excel/merged-cells.xlsx');
    const wb = await convertBinary(bin, 'merged-cells.xlsx');
    const sheet = wb.sheets[0]!;
    const sidecar = buildSidecar(wb).sheets[sheet.name];
    const html = renderSheet(sheet, sidecar, wb);

    expect(sheet.merges?.length).toBeGreaterThan(0);
    for (const merge of sheet.merges ?? []) {
      const range = fromA1(merge);
      expect(range, merge).toBeTruthy();
      const top = range!.top!;
      const left = range!.left!;
      const bottom = range!.bottom ?? top;
      const right = range!.right ?? left;
      const rowspan = bottom - top + 1;
      const colspan = right - left + 1;
      const anchor = merge.split(':')[0]!;

      const td = new RegExp(`<td[^>]*data-ref="${anchor}"[^>]*>`).exec(html);
      expect(td, `missing td for merge anchor ${anchor} (${merge})`).toBeTruthy();
      const tag = td![0];
      if (rowspan > 1) {
        expect(tag).toContain(`rowspan="${rowspan}"`);
      }
      else {
        expect(tag).not.toMatch(/rowspan=/);
      }
      if (colspan > 1) {
        expect(tag).toContain(`colspan="${colspan}"`);
      }
      else {
        expect(tag).not.toMatch(/colspan=/);
      }

      // Dependent cells of the merge must not appear as their own <td>.
      for (let r = top; r <= bottom; r++) {
        for (let c = left; c <= right; c++) {
          if (r === top && c === left) {
            continue;
          }
          const dep = String.fromCharCode(65 + c) + (r + 1);
          // Only assert simple single-letter columns used by this fixture.
          if (c > 25) {
            continue;
          }
          expect(html).not.toMatch(new RegExp(`data-ref="${dep}"`));
        }
      }
    }
  });

  it('puts both same-anchor pictures on one cell with left-right order', async () => {
    const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-html-'));
    const writer = createMediaWriter(outDir);
    const bin = await readFile('./tests/excel/geometry-same-anchor.xlsx');
    const wb = await convertBinary(bin, 'geometry-same-anchor.xlsx', {
      imageCallback: writer.imageCallback,
    });
    const sidecar = buildSidecar(wb);
    attachMediaPaths(sidecar, writer.paths);
    const sheet = wb.sheets[0]!;
    const sheetSc = sidecar.sheets[sheet.name]!;
    const html = renderSheet(sheet, sheetSc, wb);

    // Both items cover E2 as top-left; both annotations live on that cell.
    const items = sheetSc.items.filter(i => !i.geometryUnavailable);
    expect(items).toHaveLength(2);
    expect(items.every(i => i.coverage.startsWith('E2'))).toBe(true);

    const e2 = /<td[^>]*data-ref="E2"[^>]*>[\s\S]*?<\/td>/.exec(html);
    expect(e2).toBeTruthy();
    const cellHtml = e2![0];

    for (const item of items) {
      expect(item.mediaPath).toBeTruthy();
      expect(cellHtml).toContain(item.mediaPath!);
    }

    // sameBand orders left→right; annotations must carry that order.
    const band = sheetSc.relations.sameBand[0];
    expect(band).toEqual([ items[0]!.id, items[1]!.id ]);
    expect(cellHtml).toMatch(/左右[=:：]1\/2|左右順[=:：]?1\/2|1\/2/);
    expect(cellHtml).toMatch(/左右[=:：]2\/2|左右順[=:：]?2\/2|2\/2/);
    // Order of appearance in the cell follows left-to-right.
    const i1 = cellHtml.indexOf('1/2');
    const i2 = cellHtml.indexOf('2/2');
    expect(i1).toBeGreaterThanOrEqual(0);
    expect(i2).toBeGreaterThan(i1);
  });

  it('renders note and threaded-comment authors by name', async () => {
    const bin = await readFile('./tests/excel/comments.xlsx');
    const wb = await convertBinary(bin, 'comments.xlsx');
    const sheet = wb.sheets[0]!;
    const sidecar = buildSidecar(wb).sheets[sheet.name];
    const html = renderSheet(sheet, sidecar, wb);

    // Notes use author directly.
    expect(html).toContain('〔コメント: Jón Jónsson: A note, with some rich text, on an empty cell.〕');
    expect(html).toContain('〔コメント: Jón Jónsson: A note on a cell with data.〕');

    // Threaded comments resolve personId through wb.people.
    expect(html).toContain('Jón Jónsson');
    expect(html).toContain('Jóna Jónsdóttir');
    expect(html).toMatch(/〔コメント: Jón Jónsson: It's a comment!/);
    expect(html).toContain('〔コメント: Jóna Jónsdóttir: Here\'s a comment with a link to https://grid.is in the text.〕');
  });

  it('emits data-nfkc for full-width digits and omits it for plain ASCII', () => {
    const sheet = {
      name: 'Sheet1',
      cells: {
        A1: { v: '２０２６' },
        B1: { v: 'hello' },
      },
    };
    const html = renderSheet(sheet as never, null);

    const a1 = /<td[^>]*data-ref="A1"[^>]*>/.exec(html);
    expect(a1).toBeTruthy();
    expect(a1![0]).toContain('data-nfkc="2026"');
    // Verbatim body stays full-width; the key is a sibling attribute only.
    expect(html).toMatch(/data-ref="A1"[^>]*>２０２６</);

    const b1 = /<td[^>]*data-ref="B1"[^>]*>/.exec(html);
    expect(b1).toBeTruthy();
    expect(b1![0]).not.toMatch(/data-nfkc=/);
    expect(html).toMatch(/data-ref="B1"[^>]*>hello</);
  });

  it('keeps verbatim cell text byte-identical whether or not NFKC differs', () => {
    const fullWidth = '２０２６';
    const ascii = 'plain-ascii';
    const sheet = {
      name: 'Sheet1',
      cells: {
        A1: { v: fullWidth },
        B1: { v: ascii },
      },
    };
    const html = renderSheet(sheet as never, null);

    // Capture the text node of each td (attributes may differ; body must not).
    const bodyOf = (ref: string): string => {
      const m = new RegExp(`<td[^>]*data-ref="${ref}"[^>]*>([^<]*)`).exec(html);
      expect(m, ref).toBeTruthy();
      return m![1]!;
    };
    expect(bodyOf('A1')).toBe(fullWidth);
    expect(bodyOf('B1')).toBe(ascii);
    // Byte-identical to the workbook value, not a re-encoded form.
    expect(Buffer.from(bodyOf('A1'), 'utf8').equals(Buffer.from(fullWidth, 'utf8'))).toBe(true);
    expect(Buffer.from(bodyOf('B1'), 'utf8').equals(Buffer.from(ascii, 'utf8'))).toBe(true);
  });

  it('emits data-nfkc on a comment annotation whose body has half-width katakana', () => {
    const body = 'ｶﾀｶﾅ';
    const sheet = {
      name: 'Sheet1',
      cells: { A1: { v: 'x' } },
      notes: [ { ref: 'A1', author: 'Author', text: body } ],
    };
    const html = renderSheet(sheet as never, null);

    // Verbatim comment body stays half-width; the key is on the annotation.
    expect(html).toContain(`〔コメント: Author: ${body}〕`);
    expect(html).toMatch(
      /<span data-nfkc="カタカナ">〔コメント: Author: ｶﾀｶﾅ〕<\/span>/,
    );
  });

  it('marks matching cellIs cells with data-cf and leaves non-matches in the same sqref bare', async () => {
    const bin = await readFile('./tests/excel/cf-cellis-duplicate.xlsx');
    const wb = await convertBinary(bin, 'cf-cellis-duplicate.xlsx');
    const zip = new ZipArchive(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength));
    const cfBySheet = await readConditionalFormatting(zip);
    const sheet = wb.sheets[0]!;
    const rules = cfBySheet.get(sheet.name) ?? [];
    expect(rules.some(r => r.type === 'cellIs')).toBe(true);

    const html = renderSheet(sheet, null, {
      ...wb,
      conditionalFormatting: rules,
    });

    const td = (ref: string): string => {
      const m = new RegExp(`<td[^>]*data-ref="${ref}"[^>]*>`).exec(html);
      expect(m, ref).toBeTruthy();
      return m![0];
    };

    // cellIs greaterThan 5 on A1:A3: 3 no, 10 yes, 7 yes.
    expect(td('A1')).not.toMatch(/data-cf=/);
    expect(td('A2')).toMatch(/data-cf="[^"]*fill=#FFFF00/);
    expect(td('A3')).toMatch(/data-cf="[^"]*fill=#FFFF00/);

    // duplicateValues on B1:B4: 1 appears twice, 2 and 3 once.
    expect(td('B1')).toMatch(/data-cf="[^"]*fill=#FF0000/);
    expect(td('B2')).not.toMatch(/data-cf=/);
    expect(td('B3')).toMatch(/data-cf="[^"]*fill=#FF0000/);
    expect(td('B4')).not.toMatch(/data-cf=/);
  });

  it('writes the unevaluated-rules line when a non-evaluated type is present', async () => {
    const bin = await readFile('./tests/excel/cf-cellis-duplicate.xlsx');
    const wb = await convertBinary(bin, 'cf-cellis-duplicate.xlsx');
    const zip = new ZipArchive(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength));
    const cfBySheet = await readConditionalFormatting(zip);
    const sheet = wb.sheets[0]!;
    const rules = cfBySheet.get(sheet.name) ?? [];
    expect(rules.some(r => r.type === 'expression')).toBe(true);

    const html = renderSheet(sheet, null, {
      ...wb,
      conditionalFormatting: rules,
    });
    expect(html).toContain('この表に評価していない条件付き書式がある');

    const ledger = await featureLedger(zip);
    const expression = ledger.entries.find(
      e => e.feature === 'conditionalFormatting' && e.type === 'expression',
    );
    expect(expression?.status).toBe('unrepresented');
  });

  it('writeArtifact supplies CF rules so data-cf appears without manual context', async () => {
    const bin = await readFile('./tests/excel/cf-cellis-duplicate.xlsx');
    const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-cf-'));
    const result = await writeArtifact(bin, outDir, { filename: 'cf-cellis-duplicate.xlsx' });
    const sheetFile = result.sheets[0]!.file;
    expect(sheetFile.endsWith('.html')).toBe(true);
    const html = await readFile(join(outDir, sheetFile), 'utf8');
    expect(html).toMatch(/data-ref="A2"[^>]*data-cf=/);
    expect(html).toContain('この表に評価していない条件付き書式がある');
  });
});

describe('CF ledger/renderer type agreement', () => {
  it('represented ledger types equal the set the renderer evaluates', async () => {
    const bin = await readFile('./tests/excel/cf-cellis-duplicate.xlsx');
    const zip = new ZipArchive(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength));
    const ledger = await featureLedger(zip);
    const represented = new Set(
      ledger.entries
        .filter(e => e.feature === 'conditionalFormatting' && e.status === 'represented')
        .map(e => e.type!),
    );
    // Adding a type to EVALUATED_CF_RULE_TYPES without a fixture rule would still
    // fail once a book carries it; here the fixture carries exactly the evaluated set.
    expect(represented).toEqual(EVALUATED_CF_RULE_TYPES);

    // Cross-check the constant is what evaluateCf / featureLedger both consult:
    // a type outside the set must not be classified represented.
    for (const entry of ledger.entries.filter(e => e.feature === 'conditionalFormatting')) {
      if (entry.status === 'represented') {
        expect(EVALUATED_CF_RULE_TYPES.has(entry.type!)).toBe(true);
      }
      if (!EVALUATED_CF_RULE_TYPES.has(entry.type!) && entry.status !== 'inert') {
        expect(entry.status).toBe('unrepresented');
      }
    }
  });
});

