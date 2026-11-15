import { createHash } from 'node:crypto';
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import type { Sidecar } from '../geometry/sidecar.ts';
import { pathBasename } from '../utils/path.ts';

/**
 * Writes workbook images under `<outDir>/media/` via `ConversionOptions.imageCallback`.
 *
 * Filenames are `<original-stem>-<sha1[:8]>.<ext>`. The same package path is written only
 * once even when multiple sheets reference it (convertBinary may invoke the callback once
 * per sheet for the same `xl/media/...` target).
 */
export type MediaWriter = {
  /** Pass as `ConversionOptions.imageCallback`. Returns the relative `mediaPath`. */
  imageCallback: (data?: ArrayBuffer, filename?: string) => Promise<string>;
  /** Package path (`xl/media/image1.png`) → relative media path (`media/image1-deadbeef.png`). */
  paths: Map<string, string>;
  /** Relative paths actually written (one entry per unique package path). */
  written: string[];
};

/**
 * Build an image callback that extracts media into `outDir/media/`.
 *
 * @param outDir Artifact root directory. Files land under `outDir/media/`.
 */
export function createMediaWriter (outDir: string): MediaWriter {
  const paths = new Map<string, string>();
  const written: string[] = [];
  let dirReady: Promise<void> | undefined;

  const ensureMediaDir = (): Promise<void> => {
    dirReady ??= mkdir(join(outDir, 'media'), { recursive: true }).then(() => undefined);
    return dirReady;
  };

  return {
    paths,
    written,
    async imageCallback (data, filename) {
      if (data == null || filename == null || filename === '') {
        throw new Error('imageCallback requires image data and a package path filename');
      }

      const existing = paths.get(filename);
      if (existing != null) {
        return existing;
      }

      const base = pathBasename(filename);
      const dot = base.lastIndexOf('.');
      const stem = dot > 0 ? base.slice(0, dot) : base;
      const ext = dot > 0 ? base.slice(dot + 1) : '';
      const hash = createHash('sha1')
        .update(new Uint8Array(data))
        .digest('hex')
        .slice(0, 8);
      const mediaPath = ext !== ''
        ? `media/${stem}-${hash}.${ext}`
        : `media/${stem}-${hash}`;

      await ensureMediaDir();
      await writeFile(join(outDir, mediaPath), Buffer.from(data));
      paths.set(filename, mediaPath);
      written.push(mediaPath);
      return mediaPath;
    },
  };
}

/**
 * Copy package-path → relative-media-path mappings onto sidecar bitmap items.
 *
 * Items without a `mediaId`, or whose `mediaId` was never extracted, are left unchanged.
 */
export function attachMediaPaths (
  sidecar: Sidecar,
  mediaPaths: ReadonlyMap<string, string>,
): void {
  for (const sheet of Object.values(sidecar.sheets)) {
    for (const item of sheet.items) {
      if (item.mediaId == null) {
        continue;
      }
      const mediaPath = mediaPaths.get(item.mediaId);
      if (mediaPath != null) {
        item.mediaPath = mediaPath;
      }
    }
  }
}
