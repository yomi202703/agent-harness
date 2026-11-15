import { describe, it, expect } from 'vitest';
import { readFile } from 'fs/promises';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { writeArtifact } from '../artifact.ts';
import { buildRunSummary } from './summary.ts';

async function summaryFor (name: string) {
  const dir = await mkdtemp(join(tmpdir(), 'xlsx-summary-'));
  try {
    const bin = await readFile(`tests/excel/${name}`);
    return buildRunSummary(await writeArtifact(bin, dir, { filename: name }));
  }
  finally {
    await rm(dir, { recursive: true, force: true });
  }
}

describe('buildRunSummary', () => {
  it('accounts for every sheet and survives a JSON round trip', async () => {
    const summary = await summaryFor('geometry-side-by-side.xlsx');

    // The caller parses stdout, so anything unserialisable is a defect here.
    const parsed = JSON.parse(JSON.stringify(summary));
    expect(parsed.sheets.length).toBeGreaterThan(0);
    expect(parsed.sheets[0].file).toMatch(/\.(html|jsonl)$/);
    expect(parsed.files).toContain('manifest.md');
    expect(typeof parsed.needsOriginal).toBe('boolean');
    expect(parsed.exitCode).toBe(summary.exitCode);
  });

  it('reports the two pictures as shape records and extracted media', async () => {
    const summary = await summaryFor('geometry-side-by-side.xlsx');

    expect(summary.counts.shapeRecords).toBe(2);
    expect(summary.counts.mediaExtracted).toBeGreaterThan(0);
  });

  it('says the original is still needed when a feature is unrepresented', async () => {
    const summary = await summaryFor('external-refs.xlsx');

    // This fixture links to another workbook, which the artifact does not expand.
    expect(summary.unrepresented.length).toBeGreaterThan(0);
    expect(summary.needsOriginal).toBe(true);
    expect(summary.unrepresented.every(g => g.kind === 'feature')).toBe(true);
  });

  it('orders files so two runs of one input compare cleanly', async () => {
    const summary = await summaryFor('geometry-side-by-side.xlsx');

    expect(summary.files).toEqual([ ...summary.files ].sort());
  });

  it('places a picture wrapped in AlternateContent, and its media', async () => {
    // Without the AlternateContent fix this fixture reports 1 drawing and 1 media
    // file in the package against 0 and 0 in the artifact.
    const summary = await summaryFor('alternate-content-picture.xlsx');

    expect(summary.counts.shapeRecords).toBe(1);
    expect(summary.counts.mediaExtracted).toBe(1);
    expect(summary.counts.countGateOk).toBe(true);
    expect(summary.needsOriginal).toBe(false);
  });

  it('a count gate failure alone demands the original', async () => {
    // Before 2026-08-02 `counts.ok` fed neither this flag nor the exit code, so
    // a run that provably lost a picture could still report a clean artifact.
    // Built by hand rather than from a fixture: a workbook the converter loses
    // something from is a defect, not something to keep in tests/excel.
    const clean = await summaryFor('geometry-side-by-side.xlsx');
    expect(clean.counts.countGateOk).toBe(true);
    expect(clean.needsOriginal).toBe(false);

    const dir = await mkdtemp(join(tmpdir(), 'xlsx-summary-'));
    try {
      const bin = await readFile('tests/excel/geometry-side-by-side.xlsx');
      const result = await writeArtifact(bin, dir, { filename: 'geometry-side-by-side.xlsx' });
      result.counts.drawings = { source: 2, artifact: 1, match: false };
      result.counts.ok = false;

      const summary = buildRunSummary(result);
      expect(summary.counts.countGateOk).toBe(false);
      expect(summary.needsOriginal).toBe(true);
      expect(summary.unsupported).toEqual([]);
      expect(summary.unrepresented).toEqual([]);
    }
    finally {
      await rm(dir, { recursive: true, force: true });
    }
  });
});
