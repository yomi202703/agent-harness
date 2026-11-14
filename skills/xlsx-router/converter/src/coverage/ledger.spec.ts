import { describe, it, expect } from 'vitest';
import { readFile } from 'node:fs/promises';
import { ZipArchive } from '@borgar/zip';
import { EVALUATED_CF_RULE_TYPES } from '../render/conditionalFormatting.ts';
import { partLedger, featureLedger } from './ledger.ts';

/** Minimal package parts shared by every synthetic book in this file. */
async function writePackageShell (zip: ZipArchive): Promise<void> {
  await zip.write('[Content_Types].xml', `<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>`);
  await zip.write('_rels/.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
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
  await zip.write('docProps/app.xml', `<?xml version="1.0" encoding="UTF-8"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"/>`);
  await zip.write('docProps/core.xml', `<?xml version="1.0" encoding="UTF-8"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"/>`);
}

function statusOf (ledger: Awaited<ReturnType<typeof partLedger>>, path: string) {
  return ledger.entries.find(e => e.path === path);
}

describe('partLedger', () => {
  it('reports empty unsupported for a set of synthetic books', async () => {
    // Book A: bare sheet + calcChain reached by a calcChain relationship.
    const a = new ZipArchive();
    await writePackageShell(a);
    await a.write('xl/worksheets/sheet1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData>
</worksheet>`);
    await a.write('xl/_rels/workbook.xml.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/calcChain" Target="calcChain.xml"/>
</Relationships>`);
    await a.write('xl/calcChain.xml', `<?xml version="1.0" encoding="UTF-8"?>
<calcChain xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <c r="A1" i="1"/>
</calcChain>`);

    // Book B: Note-only VML + comments, both reached from the sheet.
    const b = new ZipArchive();
    await writePackageShell(b);
    await b.write('xl/worksheets/sheet1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData/>
</worksheet>`);
    await b.write('xl/worksheets/_rels/sheet1.xml.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/vmlDrawing" Target="../drawings/vmlDrawing1.vml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="../comments1.xml"/>
</Relationships>`);
    await b.write('xl/drawings/vmlDrawing1.vml', `<xml>
  <v:shape id="_x0000_s1025" type="#_x0000_t202" style="position:absolute">
    <x:ClientData ObjectType="Note"><x:Row>0</x:Row><x:Column>0</x:Column></x:ClientData>
  </v:shape>
  <v:shape id="_x0000_s1026" type="#_x0000_t202">
    <x:ClientData ObjectType="Note"><x:Row>1</x:Row><x:Column>1</x:Column></x:ClientData>
  </v:shape>
</xml>`);
    await b.write('xl/comments1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<comments xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <authors><author>A</author></authors>
  <commentList/>
</comments>`);
    await b.write('_rels/.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
  <Relationship Id="rId4" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail" Target="docProps/thumbnail.jpeg"/>
</Relationships>`);
    await b.write('docProps/thumbnail.jpeg', 'not-a-real-image');
    await b.write('xl/worksheets/_rels/sheet1.xml.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/vmlDrawing" Target="../drawings/vmlDrawing1.vml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="../comments1.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/printerSettings" Target="../printerSettings/printerSettings1.bin"/>
</Relationships>`);
    await b.write('xl/printerSettings/printerSettings1.bin', '\x00\x01\x02');

    for (const zip of [ a, b ]) {
      const ledger = await partLedger(zip);
      expect(ledger.unsupported, JSON.stringify(ledger.unsupported)).toEqual([]);
      expect(ledger.entries.length).toBeGreaterThan(0);
    }
  });

  it('reports one unsupported entry when an unknown part is added', async () => {
    const zip = new ZipArchive();
    await writePackageShell(zip);
    await zip.write('xl/worksheets/sheet1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData/>
</worksheet>`);
    // Orphan: present in the ZIP but no relationship reaches it.
    await zip.write('xl/customXml/item1.xml', '<root/>');

    const ledger = await partLedger(zip);
    expect(ledger.unsupported).toHaveLength(1);
    const unknown = ledger.unsupported[0]!;
    expect(unknown.path).toBe('xl/customXml/item1.xml');
    expect(unknown.reason?.length).toBeGreaterThan(0);
  });

  it('classifies a part reached by an invented relationship type as unsupported', async () => {
    const zip = new ZipArchive();
    await writePackageShell(zip);
    await zip.write('xl/worksheets/sheet1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData/>
</worksheet>`);
    await zip.write('xl/_rels/workbook.xml.rels', `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rId9" Type="http://example.com/relationships/inventedPayload" Target="invented.xml"/>
</Relationships>`);
    await zip.write('xl/invented.xml', '<root/>');

    const ledger = await partLedger(zip);
    const entry = statusOf(ledger, 'xl/invented.xml');
    expect(entry?.status).toBe('unsupported');
    expect(entry?.reason).toMatch(/inventedPayload/);
  });

  it('classifies a ZIP part no relationship reaches as unsupported', async () => {
    const zip = new ZipArchive();
    await writePackageShell(zip);
    await zip.write('xl/worksheets/sheet1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData/>
</worksheet>`);
    await zip.write('xl/orphan-part.xml', '<root/>');

    const ledger = await partLedger(zip);
    const entry = statusOf(ledger, 'xl/orphan-part.xml');
    expect(entry?.status).toBe('unsupported');
    expect(entry?.reason).toMatch(/no relationship reaches/i);
  });

  it('classifies the three reachability fixtures without path patterns', async () => {
    const fixtures: { file: string; path: string; status: string }[] = [
      {
        file: 'tests/excel/reach-comments-subdir.xlsx',
        path: 'xl/comments/comment1.xml',
        status: 'consumed',
      },
      {
        file: 'tests/excel/reach-metadata-nosuffix.xlsx',
        path: 'xl/metadata',
        status: 'consumed',
      },
      {
        file: 'tests/excel/reach-comments-drawing.xlsx',
        path: 'xl/drawings/commentsDrawing1.vml',
        status: 'no_information',
      },
    ];

    for (const f of fixtures) {
      const bin = await readFile(f.file);
      const copy = new Uint8Array(bin.byteLength);
      copy.set(bin);
      const zip = new ZipArchive(copy.buffer);
      const ledger = await partLedger(zip);
      const entry = statusOf(ledger, f.path);
      expect(entry, f.file).toBeDefined();
      expect(entry!.status, f.file).toBe(f.status);
      // The part must not appear under unsupported.
      expect(
        ledger.unsupported.find(e => e.path === f.path),
        f.file,
      ).toBeUndefined();
    }
  });
});

describe('featureLedger', () => {
  it('breaks conditional formatting down by cfRule type', async () => {
    const zip = new ZipArchive();
    await writePackageShell(zip);
    await zip.write('xl/worksheets/sheet1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
    <row r="1"><c r="A1"><v>1</v></c><c r="B1"><v>1</v></c></row>
  </sheetData>
  <conditionalFormatting sqref="A1">
    <cfRule type="cellIs" dxfId="0" priority="1" operator="greaterThan">
      <formula>0</formula>
    </cfRule>
    <cfRule type="duplicateValues" dxfId="1" priority="2"/>
    <cfRule type="expression" dxfId="2" priority="3">
      <formula>ISBLANK(A1)</formula>
    </cfRule>
    <cfRule type="expression" dxfId="3" priority="4">
      <formula>#REF!</formula>
    </cfRule>
    <cfRule type="colorScale" dxfId="4" priority="5"/>
  </conditionalFormatting>
</worksheet>`);
    // Defined name + table so represented features also show up.
    await zip.write('xl/workbook.xml', `<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Sheet1" sheetId="1" r:id="rId1"/>
  </sheets>
  <definedNames>
    <definedName name="Total">Sheet1!$A$1</definedName>
  </definedNames>
</workbook>`);
    await zip.write('xl/tables/table1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<table xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" id="1" name="Table1" displayName="Table1" ref="A1:B1">
  <autoFilter ref="A1:B1"/>
  <tableColumns count="2">
    <tableColumn id="1" name="A"/>
    <tableColumn id="2" name="B"/>
  </tableColumns>
  <tableStyleInfo name="TableStyleMedium2"/>
</table>`);

    const ledger = await featureLedger(zip);

    // Limitation must be recorded on the ledger itself.
    expect(ledger.limitation.length).toBeGreaterThan(0);

    const byKey = (type: string, status: string) => {
      return ledger.entries.filter(
        e => e.feature === 'conditionalFormatting' && e.type === type && e.status === status,
      );
    };

    expect(byKey('cellIs', 'represented')).toHaveLength(1);
    expect(byKey('cellIs', 'represented')[0]!.count).toBe(1);

    expect(byKey('duplicateValues', 'represented')).toHaveLength(1);
    expect(byKey('duplicateValues', 'represented')[0]!.count).toBe(1);

    expect(byKey('expression', 'unrepresented')).toHaveLength(1);
    expect(byKey('expression', 'unrepresented')[0]!.count).toBe(1);

    expect(byKey('expression', 'inert')).toHaveLength(1);
    expect(byKey('expression', 'inert')[0]!.count).toBe(1);
    expect(byKey('expression', 'inert')[0]!.reason).toMatch(/#REF!/);

    expect(byKey('colorScale', 'unrepresented')).toHaveLength(1);
    expect(byKey('colorScale', 'unrepresented')[0]!.count).toBe(1);

    // Defined names and tables are represented (manifest will list them).
    expect(ledger.entries.some(e => e.feature === 'definedNames' && e.status === 'represented')).toBe(true);
    expect(ledger.entries.some(e => e.feature === 'tables' && e.status === 'represented')).toBe(true);
  });

  it('classifies as represented only the CF types the renderer evaluates', async () => {
    // Synthetic book with every evaluated type plus one outsider.
    const zip = new ZipArchive();
    await writePackageShell(zip);
    const evaluatedRules = [ ...EVALUATED_CF_RULE_TYPES ].map((type, i) => {
      if (type === 'cellIs') {
        return `<cfRule type="cellIs" dxfId="${i}" priority="${i + 1}" operator="greaterThan"><formula>0</formula></cfRule>`;
      }
      return `<cfRule type="${type}" dxfId="${i}" priority="${i + 1}"/>`;
    }).join('\n    ');
    await zip.write('xl/worksheets/sheet1.xml', `<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData>
  <conditionalFormatting sqref="A1">
    ${evaluatedRules}
    <cfRule type="colorScale" dxfId="99" priority="99"/>
  </conditionalFormatting>
</worksheet>`);

    const ledger = await featureLedger(zip);
    const represented = new Set(
      ledger.entries
        .filter(e => e.feature === 'conditionalFormatting' && e.status === 'represented')
        .map(e => e.type!),
    );
    // Fail if someone adds a type to EVALUATED_CF_RULE_TYPES and forgets the
    // renderer branch, or hardcodes represented types in the ledger again.
    expect(represented).toEqual(EVALUATED_CF_RULE_TYPES);
    expect(
      ledger.entries.find(
        e => e.feature === 'conditionalFormatting' && e.type === 'colorScale',
      )?.status,
    ).toBe('unrepresented');
  });
});

