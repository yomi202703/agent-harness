import type { Worksheet } from '@jsfkit/types';
import type { CountsReport } from '../coverage/counts.ts';
import type { FeatureEntry, FeatureLedger, PartEntry, PartLedger } from '../coverage/ledger.ts';
import type { SheetSidecar } from '../geometry/sidecar.ts';
import { fromA1 } from '../utils/fromA1.ts';

/** Output form written for one sheet under the artifact directory. */
export type SheetOutputFormat = 'html' | 'jsonl';

/** One row of the sheet list in the manifest. */
export type SheetManifestRow = {
  name: string;
  /** Relative path from the artifact root (e.g. `Sheet1.html`). */
  file: string;
  format: SheetOutputFormat;
  rows: number;
  cols: number;
  cells: number;
  shapes: number;
  comments: number;
};

/** Defined name listed in the manifest (subset of JSF DefinedName). */
export type ManifestName = {
  name: string;
  value: string;
  scope?: string;
};

/** Table listed in the manifest (subset of JSF Table). */
export type ManifestTable = {
  name: string;
  sheet: string;
  ref: string;
};

/** Inputs required to render `manifest.md`. */
export type ManifestInput = {
  sheets: SheetManifestRow[];
  parts: PartLedger;
  features: FeatureLedger;
  warnings?: string[];
  names?: ManifestName[];
  tables?: ManifestTable[];
  /** Count gate result. Omitted only by callers that render a manifest alone. */
  counts?: CountsReport;
};

/** The count gate axes, in the order the manifest lists them. */
const COUNT_AXES: { key: keyof Omit<CountsReport, 'ok'>; label: string }[] = [
  { key: 'cells', label: '値持ちセル' },
  { key: 'drawings', label: '図形' },
  { key: 'media', label: 'メディア' },
  { key: 'notes', label: 'ノート' },
  { key: 'comments', label: 'スレッドコメント' },
];

/** Axes where the artifact does not hold as much as the original package does. */
function countGateFailures (counts: CountsReport | undefined) {
  if (counts == null) {
    return [];
  }
  return COUNT_AXES
    .filter(axis => !counts[axis.key].match)
    .map(axis => ({ ...axis, pair: counts[axis.key] }));
}

/**
 * A defined name whose value resolves to nothing.
 *
 * Workbooks that have outlived their source links accumulate these: across a
 * 28-workbook corpus 2672 defined names were exactly `#REF!`, and one manifest
 * ran to 1147 lines of which 601 were dead names, burying the ledger an agent
 * actually needs. The test is deliberately narrow. A value that merely mentions
 * `#REF!` somewhere can still carry a resolvable part (`Sheet1!A1+#REF!`), so
 * only a value that is nothing but `#REF!` counts as dead.
 */
function isDeadName (name: ManifestName): boolean {
  const value = name.value.trim();
  return /^(?:'[^']*'!|[^!]*!)?#REF!$/.test(value);
}

/**
 * Turn a sheet name into a filesystem-safe slug for artifact filenames.
 * Keeps CJK and most printable characters; replaces path-unsafe ones with `_`.
 */
export function sheetSlug (name: string): string {
  const cleaned = name
    .trim()
    .replace(/[/\\?%*:|"<>]/g, '_')
    .replace(/\s+/g, '-');
  return cleaned.length > 0 ? cleaned : 'sheet';
}

/**
 * Count rows/cols used by cells, merges, notes, and comments (0-based bounds + 1).
 * Cell count is the number of keys in `sheet.cells`.
 */
export function sheetDimensions (sheet: Worksheet): { rows: number; cols: number; cells: number } {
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

  const cells = sheet.cells ?? {};
  for (const id of Object.keys(cells)) {
    absorb(id);
  }
  for (const m of sheet.merges ?? []) {
    absorb(m);
  }
  for (const n of sheet.notes ?? []) {
    absorb(n.ref);
  }
  for (const c of sheet.comments ?? []) {
    absorb(c.ref);
  }

  return {
    rows: maxRow,
    cols: maxCol,
    cells: Object.keys(cells).length,
  };
}

/**
 * Build one sheet list row from a worksheet, optional sidecar, and chosen output form.
 */
export function sheetManifestRow (
  sheet: Worksheet,
  sidecarSheet: SheetSidecar | null | undefined,
  output?: { format?: SheetOutputFormat; file?: string },
): SheetManifestRow {
  const format = output?.format ?? 'html';
  const slug = sheetSlug(sheet.name);
  const file = output?.file ?? (format === 'jsonl' ? `${slug}.jsonl` : `${slug}.html`);
  const dims = sheetDimensions(sheet);
  const shapes = sidecarSheet?.items.length ?? 0;
  const comments = (sheet.notes?.length ?? 0) + (sheet.comments?.length ?? 0);
  return {
    name: sheet.name,
    file,
    format,
    rows: dims.rows,
    cols: dims.cols,
    cells: dims.cells,
    shapes,
    comments,
  };
}

function formatPartLine (e: PartEntry): string {
  const reason = e.reason ? ` - ${e.reason}` : '';
  return `- \`${e.path}\` (${e.status}${reason})`;
}

function formatFeatureLine (e: FeatureEntry): string {
  const type = e.type != null ? ` type=${e.type}` : '';
  const count = e.count != null ? ` count=${e.count}` : '';
  const reason = e.reason ? ` - ${e.reason}` : '';
  return `- ${e.feature}${type}${count} (${e.status}${reason})`;
}

function nameUnsupportedOrUnrepresented (
  parts: PartLedger,
  features: FeatureLedger,
): { unsupported: PartEntry[]; unrepresented: FeatureEntry[] } {
  return {
    unsupported: parts.unsupported,
    unrepresented: features.entries.filter(e => e.status === 'unrepresented'),
  };
}

/**
 * Render the artifact entry document (`manifest.md`).
 *
 * Includes the sheet list, part-axis and feature-axis ledgers, warnings, defined
 * names, tables, and a verdict: either that the original need not be opened, or
 * that it is required for questions touching named unsupported / unrepresented items.
 */
export function renderManifest (input: ManifestInput): string {
  const warnings = input.warnings ?? [];
  const names = input.names ?? [];
  const tables = input.tables ?? [];
  const { unsupported, unrepresented } = nameUnsupportedOrUnrepresented(
    input.parts,
    input.features,
  );
  // A count mismatch is the strongest reason of the three to keep the original:
  // it is not a named capability the artifact chose to omit, it is a thing the
  // package holds that the artifact provably does not.
  const countFailures = countGateFailures(input.counts);
  const needsOriginal =
    unsupported.length > 0 || unrepresented.length > 0 || countFailures.length > 0;

  const lines: string[] = [];

  lines.push('# 成果物 manifest');
  lines.push('');

  // --- Verdict (must be near the top so an AI reader sees it first) ---
  lines.push('## 原本について');
  lines.push('');
  if (needsOriginal) {
    lines.push('この問いに触れるなら原本が要る');
    lines.push('');
    lines.push('該当:');
    for (const f of countFailures) {
      lines.push(
        `- 件数不一致: ${f.label} 原本 ${f.pair.source} / 成果物 ${f.pair.artifact}` +
        ' - 原本にあって成果物に無いものがある',
      );
    }
    for (const e of unsupported) {
      const reason = e.reason ? ` - ${e.reason}` : '';
      lines.push(`- unsupported part: \`${e.path}\`${reason}`);
    }
    for (const e of unrepresented) {
      const type = e.type != null ? ` type=${e.type}` : '';
      const count = e.count != null ? ` count=${e.count}` : '';
      const reason = e.reason ? ` - ${e.reason}` : '';
      lines.push(`- unrepresented feature: ${e.feature}${type}${count}${reason}`);
    }
  }
  else {
    lines.push('原本を開く必要はない');
  }
  lines.push('');

  // --- Count gate ---
  // Until 2026-08-02 the gate ran and its result reached nothing a reader sees:
  // not this document, not the exit code. A workbook could lose a picture and
  // its media file and the run still ended 0.
  if (input.counts != null) {
    lines.push('## 件数ゲート');
    lines.push('');
    lines.push(input.counts.ok
      ? '原本と成果物の件数は全軸で一致'
      : '不一致あり。上の「原本について」を見ること');
    lines.push('');
    lines.push('| 軸 | 原本 | 成果物 | 一致 |');
    lines.push('| --- | ---: | ---: | --- |');
    for (const axis of COUNT_AXES) {
      const pair = input.counts[axis.key];
      lines.push(`| ${axis.label} | ${pair.source} | ${pair.artifact} | ${pair.match ? 'はい' : 'いいえ'} |`);
    }
    lines.push('');
  }

  // --- Sheet list ---
  lines.push('## シート一覧');
  lines.push('');
  // The cell column counts every cell the converter kept, which includes cells
  // that carry only styling. Calling it セル数 read as "cells holding something".
  lines.push('| 名前 | 行数 | 列数 | 記録セル数(空セル含む) | 図形数 | コメント数 | 出力 | 形式 |');
  lines.push('| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |');
  for (const s of input.sheets) {
    lines.push(
      `| ${s.name} | ${s.rows} | ${s.cols} | ${s.cells} | ${s.shapes} | ${s.comments} | \`${s.file}\` | ${s.format} |`,
    );
  }
  lines.push('');

  // JSONL sheets need their record shape named here: the agent otherwise has to
  // open a line and guess field names, and has no pointer to the meta index.
  if (input.sheets.some(s => s.format === 'jsonl')) {
    lines.push(
      'JSONL 各行フィールド: `ref` (A1), `v` (値), `f` (解決済みの式テキスト。索引ではない), `iso` (日付壁時計), `nfkc` (NFKC 形。原文と異なるときのみ), `cf` (条件付き書式ラベル。評価で一致したときのみ)。存在するキーのみ。',
    );
    lines.push(
      'シート名・列索引・使用範囲・値持ちセル数・図形・コメントは同名の `.meta.json` (`name`, `usedRange`, `valueCellCount`, `columns[].col|count|firstRow|lastRow`, `shapes` (位置不明は `geometryUnavailable`), `comments[].ref|author|text|nfkc`, `hasUnevaluatedCf`)。',
    );
    lines.push('');
  }

  // --- Defined names ---
  lines.push('## 定義名');
  lines.push('');
  if (names.length === 0) {
    lines.push('(なし)');
  }
  else {
    const live = names.filter(n => !isDeadName(n));
    const dead = names.length - live.length;
    for (const n of live) {
      const scope = n.scope != null ? ` scope=${n.scope}` : '';
      lines.push(`- ${n.name} = ${n.value}${scope}`);
    }
    if (dead > 0) {
      if (live.length === 0) {
        lines.push('(生きている定義名なし)');
      }
      lines.push(`- 参照切れの定義名 ${dead} 件は省略した (値が #REF! のみで、指す先が無い)`);
    }
  }
  lines.push('');

  // --- Tables ---
  lines.push('## テーブル');
  lines.push('');
  if (tables.length === 0) {
    lines.push('(なし)');
  }
  else {
    for (const t of tables) {
      lines.push(`- ${t.name} sheet=${t.sheet} ref=${t.ref}`);
    }
  }
  lines.push('');

  // --- Part axis ---
  lines.push('## パート軸台帳');
  lines.push('');
  lines.push(`consumed: ${input.parts.consumed.length}`);
  lines.push(`no_information: ${input.parts.no_information.length}`);
  lines.push(`unsupported: ${input.parts.unsupported.length}`);
  lines.push('');
  if (input.parts.entries.length === 0) {
    lines.push('(エントリなし)');
  }
  else {
    for (const e of input.parts.entries) {
      lines.push(formatPartLine(e));
    }
  }
  lines.push('');

  // --- Feature axis ---
  lines.push('## 機能軸台帳');
  lines.push('');
  lines.push(input.features.limitation);
  lines.push('');
  if (input.features.entries.length === 0) {
    lines.push('(エントリなし)');
  }
  else {
    for (const e of input.features.entries) {
      lines.push(formatFeatureLine(e));
    }
  }
  lines.push('');

  // --- Warnings ---
  lines.push('## 警告');
  lines.push('');
  if (warnings.length === 0) {
    lines.push('(なし)');
  }
  else {
    for (const w of warnings) {
      lines.push(`- ${w}`);
    }
  }
  lines.push('');

  return lines.join('\n');
}
