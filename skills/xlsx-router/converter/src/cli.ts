#!/usr/bin/env node
import { readFile, writeFile } from 'node:fs/promises';
import { basename, extname } from 'node:path';
import { convertBinary, convertCSV } from './index.ts';
import { writeArtifact } from './artifact.ts';
import { buildRunSummary } from './render/summary.ts';
import type { Workbook } from '@jsfkit/types';

type ConvertCliOptions = {
  mode: 'convert';
  input?: string;
  output?: string;
  cellFormulas?: boolean;
};

type ArtifactCliOptions = {
  mode: 'artifact';
  input?: string;
  out?: string;
};

type CliOptions = ConvertCliOptions | ArtifactCliOptions;

function printUsage (): void {
  const usage = [
    'Usage:',
    '  xlsx-convert <input> [-o <output>] [-f]',
    '  xlsx-convert artifact <input.xlsx> --out <dir>',
    '',
    'Convert mode writes JSF JSON from .xlsx/.xlsm (convertBinary) or .csv (convertCSV).',
    'Artifact mode writes an AI-readable package (manifest, sheet HTML/jsonl, sidecar, media).',
    '',
    'Convert options:',
    '  -o, --output <file>    Write JSON output to a file (defaults to stdout)',
    '  -f, --cell-formulas    Emit A1 formulas inline on cells instead of R1C1',
    '                         index references into a shared formula list',
    '',
    'Artifact options:',
    '  --out, -o <dir>        Directory to write the artifact package into (required)',
    '',
    '  -h, --help             Show this help text',
  ].join('\n');
  process.stdout.write(usage + '\n');
}

function parseArtifactArgs (args: string[]): ArtifactCliOptions | null {
  const opts: ArtifactCliOptions = { mode: 'artifact' };
  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '-h' || arg === '--help') {
      return null;
    }
    if (arg === '--out' || arg === '-o') {
      const next = args[i + 1];
      if (!next) {
        throw new Error('Missing value for --out/-o');
      }
      opts.out = next;
      i++;
      continue;
    }
    if (arg.startsWith('-')) {
      throw new Error(`Unknown option: ${arg}`);
    }
    if (opts.input) {
      throw new Error(`Unexpected argument: ${arg}`);
    }
    opts.input = arg;
  }
  return opts;
}

function parseConvertArgs (args: string[]): ConvertCliOptions | null {
  const opts: ConvertCliOptions = { mode: 'convert' };
  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '-h' || arg === '--help') {
      return null;
    }
    if (arg === '-o' || arg === '--output') {
      const next = args[i + 1];
      if (!next) {
        throw new Error('Missing value for -o/--output');
      }
      opts.output = next;
      i++;
      continue;
    }
    if (arg === '-f' || arg === '--cell-formulas') {
      opts.cellFormulas = true;
      continue;
    }
    if (arg.startsWith('-')) {
      throw new Error(`Unknown option: ${arg}`);
    }
    if (opts.input) {
      throw new Error(`Unexpected argument: ${arg}`);
    }
    opts.input = arg;
  }
  return opts;
}

function parseArgs (args: string[]): CliOptions | null {
  if (args[0] === 'artifact') {
    return parseArtifactArgs(args.slice(1));
  }
  return parseConvertArgs(args);
}

async function runConvert (parsed: ConvertCliOptions): Promise<void> {
  if (!parsed.input) {
    process.stderr.write('Error: No input file specified.\n');
    process.exit(1);
  }

  const input = parsed.input;
  const lower = input.toLowerCase();
  const ext = extname(lower);
  let workbook: Workbook;

  if (ext === '.csv') {
    const csvText = await readFile(input, 'utf8');
    workbook = convertCSV(csvText, basename(input));
  }
  else if (ext === '.xlsx' || ext === '.xlsm') {
    const bin = await readFile(input);
    workbook = await convertBinary(bin, input, { cellFormulas: !!parsed.cellFormulas });
  }
  else {
    throw new Error('Unsupported file type. Expected .xlsx, .xlsm, or .csv.');
  }
  const outputJson = JSON.stringify(workbook, null, 2);

  if (parsed.output) {
    await writeFile(parsed.output, outputJson + '\n');
  }
  else {
    process.stdout.write(outputJson + '\n');
  }
}

async function runArtifact (parsed: ArtifactCliOptions): Promise<void> {
  if (!parsed.input) {
    process.stderr.write('Error: No input file specified for artifact mode.\n');
    process.exit(1);
  }
  if (!parsed.out) {
    process.stderr.write('Error: --out <dir> is required for artifact mode.\n');
    process.exit(1);
  }

  const input = parsed.input;
  const lower = input.toLowerCase();
  const ext = extname(lower);
  if (ext !== '.xlsx' && ext !== '.xlsm') {
    throw new Error('Artifact mode expects .xlsx or .xlsm.');
  }

  const bin = await readFile(input);
  const result = await writeArtifact(bin, parsed.out, {
    filename: basename(input),
  });

  if (!result.ok) {
    const names = result.parts.unsupported.map(e => e.path).join(', ');
    process.stderr.write(
      `Warning: unsupported parts present (${names || String(result.parts.unsupported.length)}). ` +
      'Artifacts were written; exit code is non-zero.\n',
    );
  }

  // stdout carries the summary and nothing else, so a caller can pipe it into a
  // parser. Everything diagnostic goes to stderr.
  process.stdout.write(`${JSON.stringify(buildRunSummary(result), null, 2)}\n`);

  process.exit(result.exitCode);
}

async function main (): Promise<void> {
  const parsed = parseArgs(process.argv.slice(2));
  if (!parsed) {
    printUsage();
    process.exit(0);
  }
  if (parsed.mode === 'artifact') {
    await runArtifact(parsed);
    return;
  }
  await runConvert(parsed);
}

main().catch(err => {
  const message = err instanceof Error ? err.message : String(err);
  process.stderr.write(`Error: ${message}\n`);
  process.exit(1);
});
