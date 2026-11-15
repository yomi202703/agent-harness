import type { ArtifactResult } from '../artifact.ts';

/** One sheet's entry in the run summary. */
export type SummarySheet = {
  name: string;
  file: string;
  format: 'html' | 'jsonl';
  rows: number;
  cols: number;
  /** Cells the converter kept, including cells that carry only styling. */
  recordedCells: number;
  shapes: number;
  comments: number;
};

/** One ledger entry reduced to what a caller has to act on. */
export type SummaryGap = {
  kind: 'part' | 'feature';
  name: string;
  reason: string;
};

/**
 * Machine-readable account of one artifact run.
 *
 * The only consumer of this tool is a coding agent, and until this existed the
 * command printed nothing at all: a caller had to open and parse `manifest.md`
 * to learn whether the run was usable. Nothing here varies between two runs of
 * the same input, so a caller can diff two summaries and see only real change.
 */
export type RunSummary = {
  outDir: string;
  sheets: SummarySheet[];
  files: string[];
  counts: {
    shapeRecords: number;
    comments: number;
    mediaExtracted: number;
    /** True when every count axis matched the original package. */
    countGateOk: boolean;
  };
  unsupported: SummaryGap[];
  unrepresented: SummaryGap[];
  warnings: string[];
  /**
   * Whether an agent must still open the original workbook. False only when
   * nothing is unsupported, nothing is unrepresented, and the count gate
   * matched on every axis.
   */
  needsOriginal: boolean;
  exitCode: number;
};

export function buildRunSummary (result: ArtifactResult): RunSummary {
  const sheets: SummarySheet[] = result.sheets.map(s => ({
    name: s.name,
    file: s.file,
    format: s.format,
    rows: s.rows,
    cols: s.cols,
    recordedCells: s.cells,
    shapes: s.shapes,
    comments: s.comments,
  }));
  const unsupported: SummaryGap[] = result.parts.unsupported.map(e => ({
    kind: 'part',
    name: e.path,
    reason: e.reason ?? '',
  }));
  const unrepresented: SummaryGap[] = result.features.entries
    .filter(e => e.status === 'unrepresented')
    .map(e => ({ kind: 'feature', name: e.feature, reason: e.reason ?? '' }));

  return {
    outDir: result.outDir,
    sheets,
    files: [ ...result.files ].sort(),
    counts: {
      shapeRecords: sheets.reduce((n, s) => n + s.shapes, 0),
      comments: sheets.reduce((n, s) => n + s.comments, 0),
      mediaExtracted: result.counts.media.artifact ?? 0,
      countGateOk: result.counts.ok,
    },
    unsupported,
    unrepresented,
    warnings: result.warnings,
    needsOriginal:
      unsupported.length > 0 || unrepresented.length > 0 || !result.counts.ok,
    exitCode: result.exitCode,
  };
}
