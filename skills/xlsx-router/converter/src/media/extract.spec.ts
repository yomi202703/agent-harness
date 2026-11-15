import { describe, it, expect } from 'vitest';
import { createHash } from 'node:crypto';
import { access, mkdtemp, readdir, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ZipArchive } from '@borgar/zip';
import { convertBinary } from '../convertBinary.ts';
import { buildSidecar } from '../geometry/sidecar.ts';
import { attachMediaPaths, createMediaWriter } from './extract.ts';

async function tempOutDir (): Promise<string> {
  return mkdtemp(join(tmpdir(), 'xlsx-jsf-media-'));
}

describe('media extraction', () => {
  it('writes every sidecar mediaPath so the file exists on disk', async () => {
    const outDir = await tempOutDir();
    const writer = createMediaWriter(outDir);
    const bin = await readFile('./tests/excel/geometry-side-by-side.xlsx');
    const wb = await convertBinary(bin, 'geometry-side-by-side.xlsx', {
      imageCallback: writer.imageCallback,
    });
    const sidecar = buildSidecar(wb);
    attachMediaPaths(sidecar, writer.paths);

    const withMedia = Object.values(sidecar.sheets)
      .flatMap(s => s.items)
      .filter(i => i.mediaPath != null);
    expect(withMedia.length).toBeGreaterThan(0);

    for (const item of withMedia) {
      expect(item.mediaPath).toMatch(/^media\/.+/);
      await access(join(outDir, item.mediaPath!));
    }
    for (const rel of writer.written) {
      await access(join(outDir, rel));
    }
  });

  it('writes a shared image only once when two sheets reference it', async () => {
    // images-duplicate.xlsx: one xl/media/image1.png, drawings on Sheet1 and Sheet1 (2).
    const outDir = await tempOutDir();
    const writer = createMediaWriter(outDir);
    const bin = await readFile('./tests/excel/images-duplicate.xlsx');
    const wb = await convertBinary(bin, 'images-duplicate.xlsx', {
      imageCallback: writer.imageCallback,
    });
    const sidecar = buildSidecar(wb);
    attachMediaPaths(sidecar, writer.paths);

    const bitmaps = Object.values(sidecar.sheets)
      .flatMap(s => s.items)
      .filter(i => i.kind === 'bitmap');
    expect(bitmaps.length).toBeGreaterThan(1);
    expect(bitmaps.every(i => i.mediaId === 'xl/media/image1.png')).toBe(true);
    expect(bitmaps.every(i => i.mediaPath != null)).toBe(true);

    const uniquePaths = new Set(bitmaps.map(i => i.mediaPath));
    expect(uniquePaths.size).toBe(1);
    expect(writer.written).toHaveLength(1);

    const mediaFiles = await readdir(join(outDir, 'media'));
    expect(mediaFiles).toHaveLength(1);

    // Name is <stem>-<sha1[:8]>.<ext> of the package bytes.
    const zip = new ZipArchive(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength));
    const raw = await zip.read('xl/media/image1.png');
    expect(raw).toBeTruthy();
    const hash = createHash('sha1')
      .update(new Uint8Array(raw!))
      .digest('hex')
      .slice(0, 8);
    expect(writer.written[0]).toBe(`media/image1-${hash}.png`);
    expect(mediaFiles[0]).toBe(`image1-${hash}.png`);
  });
});
