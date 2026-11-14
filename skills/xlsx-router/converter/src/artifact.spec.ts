import { describe, it, expect } from 'vitest';
import { createHash } from 'node:crypto';
import { spawn } from 'node:child_process';
import { access, mkdtemp, readdir, readFile, stat } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { ZipArchive } from '@borgar/zip';
import { partLedger } from './coverage/ledger.ts';
import { writeArtifact } from './artifact.ts';

const FIXTURE = 'tests/excel/geometry-side-by-side.xlsx';
const TIMEZONES = [ 'UTC', 'Asia/Tokyo', 'America/New_York', 'Pacific/Kiritimati' ] as const;

async function listFilesRecursive (dir: string, base: string = dir): Promise<string[]> {
  const out: string[] = [];
  for (const name of await readdir(dir)) {
    const full = join(dir, name);
    const st = await stat(full);
    if (st.isDirectory()) {
      out.push(...await listFilesRecursive(full, base));
    }
    else {
      out.push(full.slice(base.length + 1).split('\\').join('/'));
    }
  }
  return out.sort();
}

/** Content-only fingerprint of an artifact tree (paths + bytes, no mtimes). */
async function fingerprintDir (dir: string): Promise<string> {
  const h = createHash('sha256');
  for (const rel of await listFilesRecursive(dir)) {
    h.update(rel);
    h.update('\0');
    h.update(await readFile(join(dir, rel)));
    h.update('\0');
  }
  return h.digest('hex');
}

function runCli (
  args: string[],
  env: NodeJS.ProcessEnv = {},
): Promise<{ code: number | null; stdout: string; stderr: string }> {
  return new Promise(resolvePromise => {
    const child = spawn(
      process.execPath,
      [ '--experimental-transform-types', 'src/cli.ts', ...args ],
      {
        cwd: resolve('.'),
        env: { ...process.env, ...env },
      },
    );
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (chunk: Buffer | string) => { stdout += String(chunk); });
    child.stderr.on('data', (chunk: Buffer | string) => { stderr += String(chunk); });
    child.on('close', code => {
      resolvePromise({ code, stdout, stderr });
    });
  });
}

describe('artifact e2e', () => {
  it('writes a complete package, passes the count gate, and is TZ-stable', async () => {
    const bin = await readFile(FIXTURE);
    const outDir = await mkdtemp(join(tmpdir(), 'xlsx-jsf-artifact-e2e-'));

    const result = await writeArtifact(bin, outDir, {
      filename: 'geometry-side-by-side.xlsx',
    });

    // --- complete package ---
    expect(result.files).toContain('manifest.md');
    expect(result.files).toContain('sidecar.json');
    await access(join(outDir, 'manifest.md'));
    await access(join(outDir, 'sidecar.json'));

    const sheetHtml = result.files.find(f => f.endsWith('.html'));
    expect(sheetHtml, 'expected a sheet HTML file').toBeTruthy();
    await access(join(outDir, sheetHtml!));

    const mediaFiles = result.files.filter(f => f.startsWith('media/'));
    expect(mediaFiles.length).toBeGreaterThan(0);
    for (const rel of mediaFiles) {
      await access(join(outDir, rel));
    }

    const manifest = await readFile(join(outDir, 'manifest.md'), 'utf8');
    expect(manifest).toContain('geometry');
    expect(manifest).toContain(sheetHtml!);
    expect(manifest).toMatch(/html|jsonl/);

    const sidecarJson = await readFile(join(outDir, 'sidecar.json'), 'utf8');
    const sidecar = JSON.parse(sidecarJson) as { sheets: Record<string, unknown> };
    expect(Object.keys(sidecar.sheets).length).toBeGreaterThan(0);
    // No generation timestamp, no absolute home paths.
    expect(sidecarJson).not.toMatch(/"generatedAt"|T\d{2}:\d{2}:\d{2}/);
    expect(sidecarJson).not.toMatch(/\/Users\//);
    expect(sidecarJson).not.toMatch(/\/home\//);

    // --- S6 count gate ---
    expect(result.counts.ok, JSON.stringify(result.counts)).toBe(true);
    expect(result.counts.cells.match).toBe(true);
    expect(result.counts.drawings.match).toBe(true);
    expect(result.counts.media.match).toBe(true);
    expect(result.counts.notes.match).toBe(true);
    expect(result.counts.comments.match).toBe(true);

    // This fixture has no unsupported parts → exit 0.
    const parts = await partLedger(
      new ZipArchive(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength)),
    );
    expect(parts.unsupported).toHaveLength(0);
    expect(result.ok).toBe(true);
    expect(result.exitCode).toBe(0);

    // --- CLI wiring ---
    const cliOut = await mkdtemp(join(tmpdir(), 'xlsx-jsf-artifact-cli-'));
    const cli = await runCli([ 'artifact', FIXTURE, '--out', cliOut ]);
    expect(cli.code, cli.stderr).toBe(0);
    await access(join(cliOut, 'manifest.md'));
    await access(join(cliOut, 'sidecar.json'));
    await access(join(cliOut, sheetHtml!));
    // API and CLI produce the same tree for the same book.
    expect(await fingerprintDir(cliOut)).toBe(await fingerprintDir(outDir));

    // Existing convert path is unchanged (still accepts a bare input file).
    const convert = await runCli([ FIXTURE ]);
    expect(convert.code, convert.stderr).toBe(0);
    expect(convert.stdout.length).toBeGreaterThan(0);
    expect(() => JSON.parse(convert.stdout) as unknown).not.toThrow();

    // --- TZ stability: same bytes under four zones ---
    const digests: string[] = [];
    for (const tz of TIMEZONES) {
      const tzOut = await mkdtemp(join(tmpdir(), `xlsx-jsf-artifact-${tz.replace(/\//g, '_')}-`));
      const run = await runCli([ 'artifact', FIXTURE, '--out', tzOut ], { TZ: tz });
      expect(run.code, `${tz}: ${run.stderr}`).toBe(0);
      digests.push(await fingerprintDir(tzOut));
    }
    expect(new Set(digests).size).toBe(1);
  }, 120_000);
});
