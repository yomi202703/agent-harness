import { describe, it, expect } from 'vitest';
import type { FeatureLedger, PartLedger } from '../coverage/ledger.ts';
import { renderManifest, sheetSlug, type ManifestInput } from './manifest.ts';

function emptyParts (): PartLedger {
  return {
    entries: [],
    consumed: [],
    no_information: [],
    unsupported: [],
  };
}

function emptyFeatures (): FeatureLedger {
  return {
    limitation:
      'Feature axis is not exhaustive: the set of features is hand-enumerated and may miss capabilities that exist only as content inside consumed parts.',
    entries: [],
  };
}

function baseInput (over: Partial<ManifestInput> = {}): ManifestInput {
  return {
    sheets: [
      {
        name: 'Sheet1',
        file: 'Sheet1.html',
        format: 'html',
        rows: 2,
        cols: 3,
        cells: 4,
        shapes: 1,
        comments: 0,
      },
    ],
    parts: emptyParts(),
    features: emptyFeatures(),
    warnings: [],
    names: [ { name: 'Total', value: 'Sheet1!$A$1' } ],
    tables: [ { name: 'Table1', sheet: 'Sheet1', ref: 'A1:B2' } ],
    ...over,
  };
}

describe('renderManifest', () => {
  it('says 原本を開く必要はない when unsupported and unrepresented are both empty', () => {
    const md = renderManifest(baseInput({
      parts: {
        ...emptyParts(),
        entries: [
          { path: 'xl/workbook.xml', status: 'consumed' },
          {
            path: 'xl/calcChain.xml',
            status: 'no_information',
            reason: 'calcChain records formula calculation order only',
          },
        ],
        consumed: [ { path: 'xl/workbook.xml', status: 'consumed' } ],
        no_information: [ {
          path: 'xl/calcChain.xml',
          status: 'no_information',
          reason: 'calcChain records formula calculation order only',
        } ],
      },
      features: {
        ...emptyFeatures(),
        entries: [
          { feature: 'definedNames', status: 'represented', count: 1 },
          {
            feature: 'conditionalFormatting',
            type: 'expression',
            status: 'inert',
            reason: 'cfRule formula contains #REF!; rule cannot evaluate',
            count: 1,
          },
        ],
      },
    }));

    expect(md).toContain('原本を開く必要はない');
    expect(md).not.toContain('この問いに触れるなら原本が要る');

    // Sheet list, ledgers, names/tables, and warnings section are present.
    expect(md).toContain('Sheet1');
    expect(md).toMatch(/Sheet1\.html/);
    expect(md).toMatch(/\bhtml\b/);
    expect(md).toContain('Total');
    expect(md).toContain('Table1');
    expect(md).toContain('xl/calcChain.xml');
    expect(md).toContain('definedNames');
    expect(md).toContain('Feature axis is not exhaustive');
  });

  it('says この問いに触れるなら原本が要る and names unsupported / unrepresented items', () => {
    const md = renderManifest(baseInput({
      parts: {
        entries: [ {
          path: 'xl/customXml/item1.xml',
          status: 'unsupported',
          reason: 'part is not in the known consumed set and has no no_information rule',
        } ],
        consumed: [],
        no_information: [],
        unsupported: [ {
          path: 'xl/customXml/item1.xml',
          status: 'unsupported',
          reason: 'part is not in the known consumed set and has no no_information rule',
        } ],
      },
      features: {
        ...emptyFeatures(),
        entries: [
          {
            feature: 'pivotTables',
            status: 'unrepresented',
            reason: 'pivot tables are parsed into JSF but not rendered into the artifact HTML',
            count: 1,
          },
          {
            feature: 'conditionalFormatting',
            type: 'colorScale',
            status: 'unrepresented',
            reason: 'cfRule type "colorScale" is not evaluated in the artifact HTML',
            count: 2,
          },
        ],
      },
      warnings: [ 'Unknown standard font: Arial' ],
    }));

    expect(md).toContain('この問いに触れるなら原本が要る');
    expect(md).not.toContain('原本を開く必要はない');

    // Named gaps: unsupported part path and unrepresented features.
    expect(md).toContain('xl/customXml/item1.xml');
    expect(md).toContain('pivotTables');
    expect(md).toContain('colorScale');
    expect(md).toContain('Unknown standard font: Arial');
  });
});

describe('sheetSlug', () => {
  it('keeps safe sheet names and replaces path-unsafe characters', () => {
    expect(sheetSlug('Sheet1')).toBe('Sheet1');
    expect(sheetSlug('売上/明細')).toBe('売上_明細');
    expect(sheetSlug('a:b*c?')).toBe('a_b_c_');
  });
});

describe('renderManifest defined names', () => {
  it('lists a live name and collapses the dead ones into a count', () => {
    const md = renderManifest(baseInput({
      names: [
        { name: 'Live', value: 'Sheet1!$A$1' },
        { name: 'Dead1', value: '#REF!' },
        { name: 'Dead2', value: "'[6]#REF'!#REF!" },
        { name: 'Dead3', value: '#REF!#REF!' },
      ],
    }));

    expect(md).toContain('- Live = Sheet1!$A$1');
    expect(md).not.toContain('Dead1');
    expect(md).toContain('参照切れの定義名 3 件は省略した');
  });

  it('keeps a name that only mentions #REF! beside something resolvable', () => {
    // Narrow on purpose: such a name can still point at a real cell.
    const md = renderManifest(baseInput({
      names: [ { name: 'Partial', value: 'Sheet1!A1+#REF!' } ],
    }));

    expect(md).toContain('- Partial = Sheet1!A1+#REF!');
    expect(md).not.toContain('参照切れの定義名');
  });

  it('says so when every name is dead', () => {
    const md = renderManifest(baseInput({
      names: [ { name: 'Dead', value: '#REF!' } ],
    }));

    expect(md).toContain('(生きている定義名なし)');
    expect(md).toContain('参照切れの定義名 1 件は省略した');
  });

  it('names the cell column for what it counts', () => {
    // The column is every cell the converter kept, styled-empty ones included.
    expect(renderManifest(baseInput())).toContain('記録セル数(空セル含む)');
  });

  it('names JSONL record fields and the meta index only when a sheet is jsonl', () => {
    const htmlOnly = renderManifest(baseInput());
    expect(htmlOnly).not.toContain('JSONL 各行フィールド');

    const withJsonl = renderManifest(baseInput({
      sheets: [ {
        name: 'Big',
        file: 'Big.jsonl',
        format: 'jsonl',
        rows: 100,
        cols: 5,
        cells: 500,
        shapes: 0,
        comments: 0,
      } ],
    }));
    expect(withJsonl).toContain('JSONL 各行フィールド');
    expect(withJsonl).toContain('`ref`');
    expect(withJsonl).toContain('`v`');
    expect(withJsonl).toContain('`nfkc`');
    expect(withJsonl).toContain('`cf`');
    expect(withJsonl).toContain('.meta.json');
    expect(withJsonl).toContain('usedRange');
    expect(withJsonl).toContain('valueCellCount');
    expect(withJsonl).toContain('firstRow');
    expect(withJsonl).toContain('lastRow');
    expect(withJsonl).toContain('hasUnevaluatedCf');
  });
});

describe('renderManifest count gate', () => {
  const pair = (source: number, artifact: number) => ({ source, artifact, match: source === artifact });

  const counts = (over: Record<string, { source: number; artifact: number; match: boolean }> = {}) => {
    const base = {
      cells: pair(4, 4),
      drawings: pair(1, 1),
      media: pair(1, 1),
      notes: pair(0, 0),
      comments: pair(0, 0),
      ...over,
    };
    return { ...base, ok: Object.values(base).every(p => p.match) };
  };

  it('states the gate matched and shows every axis', () => {
    const md = renderManifest(baseInput({ counts: counts() }));
    expect(md).toContain('## 件数ゲート');
    expect(md).toContain('原本と成果物の件数は全軸で一致');
    for (const label of [ '値持ちセル', '図形', 'メディア', 'ノート', 'スレッドコメント' ]) {
      expect(md).toContain(label);
    }
    expect(md).toContain('原本を開く必要はない');
  });

  it('a mismatch names the axis and demands the original', () => {
    // The 2026-08-02 case: a picture wrapped in AlternateContent and its media
    // file were both dropped, the gate saw it, and the manifest said nothing.
    const md = renderManifest(baseInput({
      counts: counts({ drawings: pair(20, 19), media: pair(9, 8) }),
    }));
    expect(md).toContain('この問いに触れるなら原本が要る');
    expect(md).toContain('件数不一致: 図形 原本 20 / 成果物 19');
    expect(md).toContain('件数不一致: メディア 原本 9 / 成果物 8');
    expect(md).not.toContain('原本を開く必要はない');
  });

  it('renders without a gate result at all', () => {
    const md = renderManifest(baseInput());
    expect(md).not.toContain('## 件数ゲート');
    expect(md).toContain('原本を開く必要はない');
  });
});
