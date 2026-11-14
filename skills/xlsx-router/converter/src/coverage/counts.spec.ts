import { describe, it, expect } from 'vitest';
import { mkdtemp, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ZipArchive } from '@borgar/zip';
import { convertBinary } from '../convertBinary.ts';
import { buildSidecar } from '../geometry/sidecar.ts';
import { createMediaWriter } from '../media/extract.ts';
import {
  checkCounts,
  compareCounts,
  countArtifact,
  countNotesInCommentsXml,
  countSource,
} from './counts.ts';

/**
 * Synthetic fixtures that together exercise every gate dimension:
 * value cells, drawings/annotations, media, notes, threaded comments.
 */
const SYNTHETIC_BOOKS = [
  'tests/excel/strings.xlsx',
  'tests/excel/comments.xlsx',
  'tests/excel/geometry-side-by-side.xlsx',
  'tests/excel/images-duplicate.xlsx',
  'tests/excel/rotated-groups-shapes.xlsx',
  'tests/excel/geometry-same-anchor.xlsx',
] as const;

function zipFrom (bin: Buffer): ZipArchive {
  const copy = new Uint8Array(bin.byteLength);
  copy.set(bin);
  return new ZipArchive(copy.buffer);
}

describe('counts gate', () => {
  it('matches every counted dimension on synthetic books', async () => {
    for (const path of SYNTHETIC_BOOKS) {
      const bin = await readFile(path);
      const name = path.split('/').pop()!;
      const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-counts-'));
      const writer = createMediaWriter(outDir);

      // Extract media the same way the artifact pipeline does, then gate.
      await convertBinary(bin, name, { imageCallback: writer.imageCallback });

      const report = await checkCounts(bin, {
        filename: name,
        mediaExtracted: writer.written.length,
      });

      expect(report.ok, `${path}: ${JSON.stringify(report)}`).toBe(true);
      expect(report.cells.match, `${path} cells`).toBe(true);
      expect(report.drawings.match, `${path} drawings`).toBe(true);
      expect(report.media.match, `${path} media`).toBe(true);
      expect(report.notes.match, `${path} notes`).toBe(true);
      expect(report.comments.match, `${path} comments`).toBe(true);
    }
  });

  it('reports a mismatch when one annotation is dropped', async () => {
    const path = 'tests/excel/geometry-side-by-side.xlsx';
    const bin = await readFile(path);
    const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-counts-drop-'));
    const writer = createMediaWriter(outDir);

    const wb = await convertBinary(bin, 'geometry-side-by-side.xlsx', {
      skipMerged: false,
      skipStyledEmptyCells: false,
      imageCallback: writer.imageCallback,
    });
    const sidecar = buildSidecar(wb);
    const trueAnnotations = Object.values(sidecar.sheets)
      .flatMap(s => s.items)
      .length;
    expect(trueAnnotations).toBeGreaterThan(0);

    const source = await countSource(zipFrom(bin));
    const artifact = countArtifact(wb, sidecar, writer.written.length);
    expect(compareCounts(source, artifact).ok).toBe(true);

    // Drop one annotation: drawings pair fails, overall gate fails.
    const dropped = { ...artifact, annotations: artifact.annotations - 1 };
    const bad = compareCounts(source, dropped);
    expect(bad.ok).toBe(false);
    expect(bad.drawings.match).toBe(false);
    expect(bad.drawings.source).toBe(trueAnnotations);
    expect(bad.drawings.artifact).toBe(trueAnnotations - 1);
    // Other dimensions stay aligned.
    expect(bad.cells.match).toBe(true);
    expect(bad.media.match).toBe(true);
    expect(bad.notes.match).toBe(true);
    expect(bad.comments.match).toBe(true);

    // Same failure through the high-level entry point.
    const viaCheck = await checkCounts(bin, {
      filename: 'geometry-side-by-side.xlsx',
      mediaExtracted: writer.written.length,
      annotations: trueAnnotations - 1,
    });
    expect(viaCheck.ok).toBe(false);
    expect(viaCheck.drawings.match).toBe(false);
  });

  it('reports a mismatch when emitted notes are zero while the package has notes', async () => {
    const path = 'tests/excel/comments.xlsx';
    const bin = await readFile(path);
    const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-counts-notes-'));
    const writer = createMediaWriter(outDir);
    await convertBinary(bin, 'comments.xlsx', { imageCallback: writer.imageCallback });

    const source = await countSource(zipFrom(bin));
    expect(source.notes).toBeGreaterThan(0);

    // Simulate a renderer that dropped every note from the artifact files.
    const viaCheck = await checkCounts(bin, {
      filename: 'comments.xlsx',
      mediaExtracted: writer.written.length,
      notes: 0,
    });
    expect(viaCheck.ok).toBe(false);
    expect(viaCheck.notes.match).toBe(false);
    expect(viaCheck.notes.source).toBe(source.notes);
    expect(viaCheck.notes.artifact).toBe(0);
  });

  it('reports a mismatch when the renderer emits one fewer value cell', async () => {
    const path = 'tests/excel/strings.xlsx';
    const bin = await readFile(path);
    const source = await countSource(zipFrom(bin));
    expect(source.cells).toBeGreaterThan(0);

    // Renderer wrote every cell: gate matches.
    const ok = await checkCounts(bin, {
      filename: 'strings.xlsx',
      mediaExtracted: 0,
      cells: source.cells,
    });
    expect(ok.ok, JSON.stringify(ok)).toBe(true);
    expect(ok.cells.match).toBe(true);

    // Renderer dropped one value-bearing cell from the written file.
    const dropped = await checkCounts(bin, {
      filename: 'strings.xlsx',
      mediaExtracted: 0,
      cells: source.cells - 1,
    });
    expect(dropped.ok).toBe(false);
    expect(dropped.cells.match).toBe(false);
    expect(dropped.cells.source).toBe(source.cells);
    expect(dropped.cells.artifact).toBe(source.cells - 1);
  });

  describe('orphaned tc={ mirror notes', () => {
    const mirrorXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
      <comments xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
        <authors>
          <author>Ordinary</author>
          <author>tc={CF327984-011D-6749-8C27-A358EC5BE04A}</author>
        </authors>
        <commentList>
          <comment ref="A1" authorId="0"><text><t>plain</t></text></comment>
          <comment ref="D13" authorId="1"><text><t>orphan body</t></text></comment>
        </commentList>
      </comments>`;

    it('counts an orphaned tc={ mirror as a note', () => {
      // No threaded comment refs in the package: the mirror is the sole carrier.
      expect(countNotesInCommentsXml(mirrorXml, new Set())).toBe(2);
    });

    it('does not count a covered tc={ mirror as a note', () => {
      // Threaded comment at D13: mirror is redundant and stays excluded.
      expect(countNotesInCommentsXml(mirrorXml, new Set([ 'D13' ]))).toBe(1);
    });
  });
});
