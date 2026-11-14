import { describe, it, expect } from 'vitest';
import { ZipArchive } from '@borgar/zip';
import { convertBinary } from '../convertBinary.ts';
import { checkCounts } from '../coverage/counts.ts';
import { buildSidecar } from '../geometry/sidecar.ts';
import { readConditionalFormatting } from './conditionalFormatting.ts';
import {
  LARGE_SHEET_VALUE_CELL_THRESHOLD,
  buildMetaComments,
  buildSheetMeta,
  buildSheetOutput,
  buildValueCellIndex,
  countSheetValueCells,
  renderSheetJsonl,
  type JsonlCellLine,
  type SheetMetaComment,
} from './sheetJsonl.ts';
import { renderManifest, sheetManifestRow } from './manifest.ts';
import { readFile } from 'node:fs/promises';
/** Minimal package shell shared by synthetic books in this file. */
async function writePackageShell (
  zip: ZipArchive,
  options?: { withComments?: boolean },
): Promise<void> {
  const withComments = options?.withComments === true;
  const contentTypes = `<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
${withComments ? '  <Override PartName="/xl/comments1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml"/>\n' : ''}</Types>`;
  await zip.write('[Content_Types].xml', contentTypes);
  await zip.write('_rels/.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>`);
  await zip.write('xl/workbook.xml', `<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Sheet1" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>`);
  await zip.write('xl/_rels/workbook.xml.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>`);
  await zip.write('xl/styles.xml', `<?xml version="1.0" encoding="UTF-8"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="1"><font/></fonts>
  <fills count="1"><fill/></fills>
  <borders count="1"><border/></borders>
  <cellXfs count="1"><xf/></cellXfs>
</styleSheet>`);
}

/** Synthetic book with `n` value-holding cells in column A (one per row). */
async function largeBook (
  n: number,
  options?: { note?: { ref: string; author: string; text: string } },
): Promise<ArrayBuffer> {
  const parts: string[] = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
    // One merge so meta.json is non-trivial when shapes are absent.
    '<mergeCells count="1"><mergeCell ref="B1:C1"/></mergeCells>',
    '<sheetData>',
  ];
  for (let i = 1; i <= n; i++) {
    parts.push(`<row r="${i}"><c r="A${i}"><v>${i}</v></c></row>`);
  }
  parts.push('</sheetData></worksheet>');

  const zip = new ZipArchive();
  await writePackageShell(zip, { withComments: options?.note != null });
  await zip.write('xl/worksheets/sheet1.xml', parts.join(''));
  if (options?.note) {
    const { ref, author, text } = options.note;
    await zip.write('xl/worksheets/_rels/sheet1.xml.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="../comments1.xml"/>
</Relationships>`);
    await zip.write('xl/comments1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<comments xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <authors><author>${author}</author></authors>
  <commentList>
    <comment ref="${ref}" authorId="0"><text><t>${text}</t></text></comment>
  </commentList>
</comments>`);
  }
  return zip.toArrayBuffer();
}

describe('large sheet jsonl', () => {
  it('emits jsonl for a 25000-cell book with one line per value cell', async () => {
    const cellCount = 25_000;
    expect(cellCount).toBeGreaterThan(LARGE_SHEET_VALUE_CELL_THRESHOLD);

    const bin = await largeBook(cellCount);
    const wb = await convertBinary(bin, 'large-25k.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const sheet = wb.sheets[0]!;
    const sidecar = buildSidecar(wb).sheets[sheet.name];

    const valueCells = countSheetValueCells(sheet);
    expect(valueCells).toBe(cellCount);

    const out = buildSheetOutput(sheet, sidecar, wb);
    expect(out.format).toBe('jsonl');
    expect(out.file).toBe('Sheet1.jsonl');
    expect(out.metaFile).toBe('Sheet1.meta.json');

    const lines = out.content.split('\n').filter(line => line.length > 0);
    expect(lines.length).toBe(valueCells);

    // Spot-check first and last rows and the line shape from the plan.
    const first = JSON.parse(lines[0]!) as { ref: string; v: unknown };
    const last = JSON.parse(lines[lines.length - 1]!) as { ref: string; v: unknown };
    expect(first).toEqual({ ref: 'A1', v: 1 });
    expect(last).toEqual({ ref: `A${cellCount}`, v: cellCount });

    // renderSheetJsonl alone agrees with the orchestrator content.
    expect(renderSheetJsonl(sheet)).toBe(out.content);

    // meta.json carries merges, shapes, comments, and the value-cell index.
    expect(out.metaContent).toBeTruthy();
    const meta = JSON.parse(out.metaContent!) as {
      merges: string[];
      shapes: unknown[];
      comments: SheetMetaComment[];
      usedRange?: string;
      valueCellCount: number;
      columns: { col: string; count: number; firstRow: number; lastRow: number }[];
    };
    expect(meta.merges).toContain('B1:C1');
    expect(Array.isArray(meta.shapes)).toBe(true);
    expect(Array.isArray(meta.comments)).toBe(true);

    // Manifest names the format so an AI reader does not open an HTML that is not there.
    const row = sheetManifestRow(sheet, sidecar, { format: out.format, file: out.file });
    expect(row.format).toBe('jsonl');
    expect(row.file).toBe('Sheet1.jsonl');

    // Meta carries the value-cell index so the sheet is queryable before a linear read.
    expect(meta.valueCellCount).toBe(cellCount);
    expect(meta.usedRange).toBe(`A1:A${cellCount}`);
    expect(meta.columns).toEqual([
      { col: 'A', count: cellCount, firstRow: 1, lastRow: cellCount },
    ]);
  });

  it('carries a note into meta.json on an oversized sheet and fails the count gate when dropped', async () => {
    const cellCount = LARGE_SHEET_VALUE_CELL_THRESHOLD + 1;
    const noteText = 'keep me on the jsonl path';
    const bin = await largeBook(cellCount, {
      note: { ref: 'A1', author: 'Author', text: noteText },
    });
    const wb = await convertBinary(bin, 'large-with-note.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const sheet = wb.sheets[0]!;
    expect(sheet.notes?.length).toBe(1);
    expect(countSheetValueCells(sheet)).toBeGreaterThan(LARGE_SHEET_VALUE_CELL_THRESHOLD);

    const sidecar = buildSidecar(wb).sheets[sheet.name];
    const out = buildSheetOutput(sheet, sidecar, wb);
    expect(out.format).toBe('jsonl');
    expect(out.emitted.notes).toBe(1);

    const meta = JSON.parse(out.metaContent!) as { comments: SheetMetaComment[] };
    expect(meta.comments).toEqual([
      { ref: 'A1', author: 'Author', text: noteText },
    ]);

    // Emitted counts match the package when the renderer wrote the note.
    const ok = await checkCounts(bin, {
      filename: 'large-with-note.xlsx',
      mediaExtracted: 0,
      annotations: out.emitted.annotations,
      notes: out.emitted.notes,
      comments: out.emitted.comments,
      cells: out.emitted.cells,
    });
    expect(ok.ok, JSON.stringify(ok)).toBe(true);
    expect(ok.notes.match).toBe(true);

    // Drop: same gate the old code could not see (artifact side claims zero notes).
    const dropped = await checkCounts(bin, {
      filename: 'large-with-note.xlsx',
      mediaExtracted: 0,
      annotations: out.emitted.annotations,
      notes: 0,
      comments: out.emitted.comments,
      cells: out.emitted.cells,
    });
    expect(dropped.ok).toBe(false);
    expect(dropped.notes.match).toBe(false);
    expect(dropped.notes.source).toBe(1);
    expect(dropped.notes.artifact).toBe(0);
  });

  it('reports cell count from what was rendered and fails the gate when one cell is dropped', async () => {
    const cellCount = LARGE_SHEET_VALUE_CELL_THRESHOLD + 1;
    const bin = await largeBook(cellCount);
    const wb = await convertBinary(bin, 'large-cells.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const sheet = wb.sheets[0]!;
    const sidecar = buildSidecar(wb).sheets[sheet.name];
    const out = buildSheetOutput(sheet, sidecar, wb);
    expect(out.format).toBe('jsonl');
    expect(out.emitted.cells).toBe(cellCount);

    // Gate matches when fed the renderer's emitted cell count.
    const ok = await checkCounts(bin, {
      filename: 'large-cells.xlsx',
      mediaExtracted: 0,
      annotations: out.emitted.annotations,
      notes: out.emitted.notes,
      comments: out.emitted.comments,
      cells: out.emitted.cells,
    });
    expect(ok.ok, JSON.stringify(ok)).toBe(true);
    expect(ok.cells.match).toBe(true);
    expect(ok.cells.artifact).toBe(cellCount);

    // Drop one value-bearing line from the written body and recount: the gate
    // must see source cellCount against artifact cellCount - 1.
    const lines = out.content.split('\n').filter(line => line.length > 0);
    expect(lines.length).toBe(cellCount);
    const reducedLines = lines.slice(0, -1);
    const reducedCount = reducedLines.length;
    expect(reducedCount).toBe(cellCount - 1);

    const dropped = await checkCounts(bin, {
      filename: 'large-cells.xlsx',
      mediaExtracted: 0,
      annotations: out.emitted.annotations,
      notes: out.emitted.notes,
      comments: out.emitted.comments,
      cells: reducedCount,
    });
    expect(dropped.ok).toBe(false);
    expect(dropped.cells.match).toBe(false);
    expect(dropped.cells.source).toBe(cellCount);
    expect(dropped.cells.artifact).toBe(cellCount - 1);
  });

  it('does not write an unresolvable style index on JSONL records', async () => {
    const bin = await readFile('./tests/excel/simple-formulas.xlsx');
    const wb = await convertBinary(bin, 'simple-formulas.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
    });
    const sheet = wb.sheets[1]!;
    // Sheet2 has many cells with cell.s set; none may appear as line.s.
    const hasStyle = Object.values(sheet.cells).some(c => c.s != null && c.v != null);
    expect(hasStyle).toBe(true);

    const lines = renderSheetJsonl(sheet, wb)
      .split('\n')
      .filter(Boolean)
      .map(line => JSON.parse(line) as JsonlCellLine & { s?: number });
    for (const line of lines) {
      expect(line).not.toHaveProperty('s');
      if (line.f !== undefined) {
        expect(typeof line.f).toBe('string');
      }
    }
  });

  it('meta comment entries carry ref, author, text, and nfkc only when NFKC differs', () => {
    const sheet = {
      name: 'Sheet1',
      cells: { A1: { v: 1 } },
      notes: [
        { ref: 'A1', author: 'Alice', text: 'plain ascii' },
        { ref: 'B1', author: 'Bob', text: 'ｶﾀｶﾅ' },
      ],
      comments: [
        { id: 'c1', ref: 'C1', personId: 'p1', text: '２０２６' },
      ],
    };
    const people = [ { id: 'p1', displayName: 'Carol' } ];
    const { entries, noteCount, commentCount } = buildMetaComments(sheet as never, people);

    expect(noteCount).toBe(2);
    expect(commentCount).toBe(1);
    expect(entries).toHaveLength(3);

    expect(entries[0]).toEqual({ ref: 'A1', author: 'Alice', text: 'plain ascii' });
    expect(entries[0]).not.toHaveProperty('nfkc');

    expect(entries[1]).toEqual({
      ref: 'B1',
      author: 'Bob',
      text: 'ｶﾀｶﾅ',
      nfkc: 'カタカナ',
    });

    // Threaded comment resolves personId; NFKC key when the body needs one.
    expect(entries[2]).toEqual({
      ref: 'C1',
      author: 'Carol',
      text: '２０２６',
      nfkc: '2026',
    });
  });

  it('redirects a comment on a merge-dependent cell to the merge anchor in meta', () => {
    // B2 is inside merge B1:C2; HTML puts the note on B1, and meta must match.
    const sheet = {
      name: 'Sheet1',
      cells: { A1: { v: 1 } },
      merges: [ 'B1:C2' ],
      notes: [ { ref: 'B2', author: 'Author', text: 'on dependent' } ],
    };
    const { entries } = buildMetaComments(sheet as never, []);
    expect(entries).toEqual([
      { ref: 'B1', author: 'Author', text: 'on dependent' },
    ]);

    const meta = buildSheetMeta(sheet as never, null);
    expect(meta.comments).toEqual(entries);
  });

  it('emits nfkc for full-width string values and omits it for plain ASCII', () => {
    const sheet = {
      name: 'Sheet1',
      cells: {
        A1: { v: '２０２６' },
        B1: { v: 'hello' },
        C1: { v: 42 },
      },
    };
    const lines = renderSheetJsonl(sheet as never)
      .split('\n')
      .filter(line => line.length > 0)
      .map(line => JSON.parse(line) as { ref: string; v: unknown; nfkc?: string });

    const byRef = Object.fromEntries(lines.map(l => [ l.ref, l ]));
    expect(byRef.A1).toEqual({ ref: 'A1', v: '２０２６', nfkc: '2026' });
    expect(byRef.B1).toEqual({ ref: 'B1', v: 'hello' });
    expect(byRef.C1).toEqual({ ref: 'C1', v: 42 });
    expect(byRef.B1).not.toHaveProperty('nfkc');
    expect(byRef.C1).not.toHaveProperty('nfkc');

    // Verbatim v is byte-identical to the input string.
    expect(byRef.A1!.v).toBe('２０２６');
    expect(Buffer.from(String(byRef.A1!.v), 'utf8').equals(Buffer.from('２０２６', 'utf8'))).toBe(true);
    expect(Buffer.from(String(byRef.B1!.v), 'utf8').equals(Buffer.from('hello', 'utf8'))).toBe(true);
  });

  it('indexes value-bearing columns and omits empty ones', () => {
    // A has A1; C has C1 and C3; B holds nothing and must be absent.
    const sheet = {
      name: 'Sheet1',
      cells: {
        A1: { v: 'a' },
        C1: { v: 'c1' },
        C3: { v: 'c3' },
        // Styled-empty key with no value: must not enter the index.
        B2: { s: 0 },
      },
      merges: [ 'D1:E1' ],
    };

    const index = buildValueCellIndex(sheet as never);
    expect(index.valueCellCount).toBe(3);
    expect(index.usedRange).toBe('A1:C3');
    expect(index.columns).toEqual([
      { col: 'A', count: 1, firstRow: 1, lastRow: 1 },
      { col: 'C', count: 2, firstRow: 1, lastRow: 3 },
    ]);
    expect(index.columns.map(c => c.col)).not.toContain('B');
    expect(index.columns.map(c => c.col)).not.toContain('D');

    const meta = buildSheetMeta(sheet as never, null);
    expect(meta.merges).toEqual([ 'D1:E1' ]);
    expect(meta.valueCellCount).toBe(3);
    expect(meta.usedRange).toBe('A1:C3');
    expect(meta.columns).toEqual(index.columns);
  });
});

describe('manifest names jsonl record shape', () => {
  it('lists JSONL fields and the meta index for a sheet on that path', () => {
    const md = renderManifest({
      sheets: [ {
        name: 'Big',
        file: 'Big.jsonl',
        format: 'jsonl',
        rows: 10,
        cols: 3,
        cells: 30,
        shapes: 0,
        comments: 0,
      } ],
      parts: {
        entries: [],
        consumed: [],
        no_information: [],
        unsupported: [],
      },
      features: {
        limitation: 'Feature axis is not exhaustive.',
        entries: [],
      },
    });

    expect(md).toContain('`ref`');
    expect(md).toContain('`v`');
    expect(md).toContain('`f`');
    expect(md).not.toContain('`s` (スタイル索引)');
    expect(md).toContain('`iso`');
    expect(md).toContain('`nfkc`');
    expect(md).toContain('`cf`');
    expect(md).toContain('.meta.json');
    expect(md).toContain('`name`');
    expect(md).toContain('usedRange');
    expect(md).toContain('valueCellCount');
    expect(md).toContain('columns');
    expect(md).toContain('comments[].ref|author|text|nfkc');
    expect(md).toContain('hasUnevaluatedCf');
    expect(md).toContain('geometryUnavailable');
  });
});

describe('JSONL conditional formatting parity with HTML', () => {
  it('puts cf on matching records and hasUnevaluatedCf on meta', async () => {
    const bin = await readFile('./tests/excel/cf-cellis-duplicate.xlsx');
    const wb = await convertBinary(bin, 'cf-cellis-duplicate.xlsx');
    const zip = new ZipArchive(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength));
    const rules = (await readConditionalFormatting(zip)).get(wb.sheets[0]!.name) ?? [];
    const sheet = wb.sheets[0]!;
    const ctx = { ...wb, conditionalFormatting: rules };

    // Force the JSONL path so meta + line fields are both exercised.
    const out = buildSheetOutput(sheet, null, ctx, { threshold: 0 });
    expect(out.format).toBe('jsonl');
    expect(out.metaContent).toBeTruthy();

    const meta = JSON.parse(out.metaContent!);
    expect(meta.hasUnevaluatedCf).toBe(true);

    const lines: JsonlCellLine[] = out.content
      .split('\n')
      .filter(Boolean)
      .map(line => JSON.parse(line) as JsonlCellLine);
    const byRef = new Map(lines.map(l => [ l.ref, l ]));

    expect(byRef.get('A1')?.cf).toBeUndefined();
    expect(byRef.get('A2')?.cf).toMatch(/fill=#FFFF00/);
    expect(byRef.get('A3')?.cf).toMatch(/fill=#FFFF00/);
    expect(byRef.get('B1')?.cf).toMatch(/fill=#FF0000/);
    expect(byRef.get('B2')?.cf).toBeUndefined();
    expect(byRef.get('B3')?.cf).toMatch(/fill=#FF0000/);
  });
});

