import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { ZipArchive } from '@borgar/zip';
import type { Workbook } from '@jsfkit/types';
import { convertBinary } from './convertBinary.ts';
import { checkCounts, type CountsReport } from './coverage/counts.ts';
import {
  featureLedger,
  partLedger,
  type FeatureLedger,
  type PartLedger,
} from './coverage/ledger.ts';
import { buildSidecar, type Sidecar } from './geometry/sidecar.ts';
import { attachMediaPaths, createMediaWriter } from './media/extract.ts';
import { localeAmbiguousWarnings } from './render/dateIso.ts';
import {
  renderManifest,
  sheetManifestRow,
  type ManifestName,
  type ManifestTable,
  type SheetManifestRow,
} from './render/manifest.ts';
import { readConditionalFormatting } from './render/conditionalFormatting.ts';
import { buildSheetOutput } from './render/sheetJsonl.ts';
import { readStyleNumFmtIds } from './render/styleNumFmtIds.ts';

/** Options for {@link writeArtifact}. */
export type WriteArtifactOptions = {
  /** Filename passed to convertBinary (warnings / context only). */
  filename?: string;
};

/**
 * Result of writing a full AI-readable artifact package under `outDir`.
 *
 * Artifacts are always written even when the part ledger reports `unsupported`
 * entries; callers should exit non-zero when `ok` is false.
 */
export type ArtifactResult = {
  outDir: string;
  /** Relative paths written under `outDir` (manifest, sheets, sidecar, media). */
  files: string[];
  /** One row per sheet, in workbook order, as listed in the manifest. */
  sheets: SheetManifestRow[];
  parts: PartLedger;
  features: FeatureLedger;
  warnings: string[];
  counts: CountsReport;
  sidecar: Sidecar;
  /**
   * True when the part ledger has no `unsupported` entries AND the count gate
   * matched on every axis.
   *
   * The gate used to feed neither this nor the exit code, so a workbook could
   * lose a picture and its media file and the run still ended 0.
   */
  ok: boolean;
  /** Recommended process exit code: 0 when `ok`, else 1. */
  exitCode: number;
};

function toArrayBuffer (buffer: Buffer | ArrayBuffer): ArrayBuffer {
  if (buffer instanceof ArrayBuffer) {
    return buffer;
  }
  const ab = new ArrayBuffer(buffer.byteLength);
  new Uint8Array(ab).set(new Uint8Array(buffer.buffer, buffer.byteOffset, buffer.byteLength));
  return ab;
}

function namesFrom (wb: Workbook): ManifestName[] {
  return (wb.names ?? []).map(n => {
    const row: ManifestName = { name: n.name, value: n.value };
    if (n.scope != null) {
      row.scope = n.scope;
    }
    return row;
  });
}

function tablesFrom (wb: Workbook): ManifestTable[] {
  return (wb.tables ?? []).map(t => ({
    name: t.name,
    sheet: t.sheet,
    ref: t.ref,
  }));
}

/**
 * Convert a workbook binary into the artifact package under `outDir`:
 *
 * ```
 * <out>/
 *   manifest.md
 *   <sheet-slug>.html | <sheet-slug>.jsonl [+ .meta.json]
 *   sidecar.json
 *   media/<name>-<hash>.<ext>
 * ```
 *
 * Always writes the package. `exitCode` is non-zero when any ZIP part is
 * classified `unsupported` (artifacts still exist for inspection).
 */
export async function writeArtifact (
  buffer: Buffer | ArrayBuffer,
  outDir: string,
  options?: WriteArtifactOptions,
): Promise<ArtifactResult> {
  const filename = options?.filename ?? 'workbook.xlsx';
  const ab = toArrayBuffer(buffer);

  await mkdir(outDir, { recursive: true });
  const media = createMediaWriter(outDir);

  let warnings: string[] = [];
  const wb = await convertBinary(ab, filename, {
    // Keep every value-bearing cell so the artifact and the S6 gate agree.
    skipMerged: false,
    skipStyledEmptyCells: false,
    imageCallback: media.imageCallback,
    collectWarnings: w => {
      warnings = w;
    },
  });

  const sidecar = buildSidecar(wb);
  attachMediaPaths(sidecar, media.paths);

  const zip = new ZipArchive(ab);
  // Style index → numFmtId, read here so convertBinary's fixture surface is
  // unchanged while locale-only date builtins (50-58) are still detectable.
  const styleNumFmtIds = await readStyleNumFmtIds(zip);
  // CF rules are not on the JSF Worksheet; re-read worksheet XML the same way
  // style numFmt ids are re-read, without changing convertBinary output.
  const cfBySheet = await readConditionalFormatting(zip);
  const ambiguousCells: { v?: unknown; s?: number }[] = [];
  for (const sheet of wb.sheets) {
    for (const cell of Object.values(sheet.cells ?? {})) {
      ambiguousCells.push(cell);
    }
  }
  warnings = [
    ...warnings,
    ...localeAmbiguousWarnings(ambiguousCells, styleNumFmtIds),
  ];

  const parts = await partLedger(zip);
  const features = await featureLedger(zip);

  const files: string[] = [];
  const sheetRows: SheetManifestRow[] = [];
  // Sum what the renderer actually put into files. The count gate must not
  // re-derive cells/notes/comments/annotations from the in-memory workbook alone.
  let emittedAnnotations = 0;
  let emittedNotes = 0;
  let emittedComments = 0;
  let emittedCells = 0;

  for (const sheet of wb.sheets) {
    const sheetSc = sidecar.sheets[sheet.name];
    const renderCtx = {
      ...wb,
      styleNumFmtIds,
      conditionalFormatting: cfBySheet.get(sheet.name) ?? [],
    };
    const out = buildSheetOutput(sheet, sheetSc, renderCtx);
    emittedAnnotations += out.emitted.annotations;
    emittedNotes += out.emitted.notes;
    emittedComments += out.emitted.comments;
    emittedCells += out.emitted.cells;
    await writeFile(join(outDir, out.file), out.content);
    files.push(out.file);
    if (out.metaFile != null && out.metaContent != null) {
      await writeFile(join(outDir, out.metaFile), out.metaContent);
      files.push(out.metaFile);
    }
    sheetRows.push(sheetManifestRow(sheet, sheetSc, {
      format: out.format,
      file: out.file,
    }));
  }

  // Geometry + relations only. No generation timestamp.
  const sidecarBody = `${JSON.stringify(sidecar, null, 2)}\n`;
  await writeFile(join(outDir, 'sidecar.json'), sidecarBody);
  files.push('sidecar.json');

  for (const rel of media.written) {
    files.push(rel);
  }

  // The gate runs before the manifest, because the manifest states its result.
  const counts = await checkCounts(ab, {
    filename,
    mediaExtracted: media.written.length,
    annotations: emittedAnnotations,
    notes: emittedNotes,
    comments: emittedComments,
    cells: emittedCells,
  });

  const manifest = renderManifest({
    sheets: sheetRows,
    parts,
    features,
    warnings,
    names: namesFrom(wb),
    tables: tablesFrom(wb),
    counts,
  });
  await writeFile(join(outDir, 'manifest.md'), manifest);
  files.push('manifest.md');

  const ok = parts.unsupported.length === 0 && counts.ok;
  return {
    outDir,
    files,
    sheets: sheetRows,
    parts,
    features,
    warnings,
    counts,
    sidecar,
    ok,
    exitCode: ok ? 0 : 1,
  };
}
