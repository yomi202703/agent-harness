#!/usr/bin/env python3
"""Read-only candidate scanner. Python standard library; see --help and protocol.md.

Units: symbol (including imports/locals), unreachable, export, file, script,
dependency. Confidence is detector evidence strength, never deletion permission.
Git inventory includes tracked and untracked nonignored files. Symlinks are not
followed. Builtin references are bounded literal basename/path tokens in UTF-8
text; no dynamic command, generated name, external caller or implicit hook proof.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tokenize

UNITS = {'symbol', 'unreachable', 'export', 'file', 'script', 'dependency'}
SKIP = {'_dev', '.venv', 'venv', 'node_modules', '__pycache__', '.git'}
TOOLS = {'vulture': Path.home() / '.local/bin/vulture',
         'deadcode': Path.home() / '.local/bin/deadcode',
         'ruff': Path.home() / '.local/bin/ruff',
         'knip': Path('/opt/homebrew/bin/knip')}
RANK = {'low': 0, 'medium': 1, 'high': 2}


def run_command(argv, root):
    return subprocess.run([str(x) for x in argv], cwd=root, capture_output=True,
                          text=True, timeout=180,
                          env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'NO_COLOR': '1'})


def inventory(root):
    result = run_command(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', '.'], root)
    if result.returncode:
        raise ValueError('git ls-files failed: ' + result.stderr.strip())
    return sorted({p for p in result.stdout.split('\0') if p and
                   not (set(Path(p).parts) & SKIP) and
                   (root / p).is_file() and not (root / p).is_symlink()})


def finding(path, line, symbol, unit, detector, evidence, level='medium', rule=None, numeric=None):
    confidence = {'level': level, 'rule': rule or 'static unused-name diagnostic; dynamic use unproved'}
    if numeric is not None:
        confidence['numeric'] = numeric
    return {'path': path, 'line': line, 'symbol': symbol, 'unit': unit,
            'detectors': [detector], 'confidence': confidence, 'evidence': evidence}


def relative(path, root):
    p = Path(path)
    return p.relative_to(root).as_posix() if p.is_absolute() else p.as_posix().removeprefix('./')


def parse_vulture(output, root):
    found = []
    for text in output.splitlines():
        m = re.fullmatch(r'(.+?):(\d+): (.+) \((\d+)% confidence\)', text)
        if not m:
            if text.strip():
                raise ValueError('unrecognized vulture output: ' + text[:200])
            continue
        path, line, message, number = m.groups()
        number = int(number)
        symbol = re.search(r"'([^']+)'", message)
        found.append(finding(relative(path, root), int(line), symbol[1] if symbol else None,
                             'unreachable' if 'unreachable' in message else 'symbol',
                             'vulture', text, 'high' if number >= 90 else 'medium' if number >= 60 else 'low',
                             'vulture numeric confidence: high >=90, medium >=60, otherwise low', number))
    return found


def parse_deadcode(output, root):
    found = []
    # deadcode 2.4.1 styles its success banner even with --no-color/NO_COLOR.
    output = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', output)
    for text in output.splitlines():
        if not text.strip() or text.strip().startswith('Well done!'):
            continue
        m = re.fullmatch(r'(.+?):(\d+):(\d+):?\s+(DC\d+)\s+(.+)', text)
        if not m:
            raise ValueError('unrecognized deadcode output: ' + text[:200])
        path, line, _col, code, message = m.groups()
        if code == 'DC12':  # commented-out text is outside the detection contract
            continue
        symbol = re.search(r'[`\'\"]([^`\'\"]+)[`\'\"]', message)
        found.append(finding(relative(path, root), None if code == 'DC11' else int(line), symbol[1] if symbol else None,
                             'unreachable' if code in {'DC09', 'DC13'} else 'file' if code == 'DC11' else 'symbol',
                             'deadcode', text))
    return found


def parse_ruff(output, root):
    found = []
    imports = {}
    for row in json.loads(output):
        if row['code'] not in {'F401', 'F841'}:
            raise ValueError('unexpected Ruff rule')
        match = re.search(r'`([^`]+)`', row['message'])
        symbol = match[1].split('.')[-1] if match else None
        path = relative(row['filename'], root)
        if row['code'] == 'F401':
            if path not in imports:
                try:
                    with tokenize.open(root / path) as source_file:
                        source = source_file.read()
                    imports[path] = (source.splitlines(), [node for node in ast.walk(ast.parse(source))
                                     if isinstance(node, ast.alias) and node.asname])
                except (OSError, SyntaxError, UnicodeError):
                    imports[path] = ([], [])
            lines, aliases = imports[path]
            line = row['location']['row']
            if aliases and 1 <= line <= len(lines):
                # AST columns count UTF-8 bytes; Ruff columns count characters.
                position = (line, len(lines[line - 1][:row['location']['column'] - 1].encode('utf-8')))
                for alias in aliases:
                    if (alias.lineno, alias.col_offset) <= position < (alias.end_lineno, alias.end_col_offset):
                        symbol = alias.asname
                        break
        found.append(finding(path, row['location']['row'], symbol,
                             'symbol', 'ruff', row['code'] + ': ' + row['message'], 'high',
                             'Ruff F401/F841 lexical unused import/local'))
    return found


def parse_knip(output, root):
    data = json.loads(output)
    if not isinstance(data, dict) or not isinstance(data.get('issues'), list):
        raise ValueError('unknown Knip JSON schema')
    found = []
    for row in data['issues']:
        path = relative(row['file'], root)
        for item in row.get('files', []):
            name = item['name'] if isinstance(item, dict) else item
            found.append(finding(path, None, None, 'file', 'knip', 'Knip files: ' + name))
        for key in ('exports', 'types', 'nsExports', 'nsTypes', 'dependencies', 'devDependencies', 'optionalPeerDependencies'):
            for item in row.get(key, []):
                name = item['name'] if isinstance(item, dict) else item
                line = item.get('line') if isinstance(item, dict) else None
                found.append(finding(path, line, name, 'dependency' if 'ependencies' in key else 'export',
                                     'knip', f'Knip {key}: {name}'))
    return found


PARSERS = {'vulture': parse_vulture, 'deadcode': parse_deadcode, 'ruff': parse_ruff, 'knip': parse_knip}


def run_adapter(name, root, files, min_confidence):
    status = {'name': name, 'version': None, 'status': 'not_run', 'reason': ''}
    tool = TOOLS[name]
    if not tool.is_file() or not os.access(tool, os.X_OK):
        status['reason'] = 'detector not installed at ' + str(tool)
        return status, []
    try:
        version = run_command([tool, '--version'], root)
        if version.returncode:
            raise ValueError('version command failed: ' + version.stderr[:300])
        status['version'] = (version.stdout or version.stderr).strip()
        python_files = [p for p in files if p.endswith('.py')]
        if name == 'knip':
            packages = [p for p in files if Path(p).name == 'package.json']
            if not packages:
                status['reason'] = 'no package.json in scan inventory'
                return status, []
            # Separate nested projects; a root workspace already owns its packages.
            roots = ['.'] if 'package.json' in packages else sorted({str(Path(p).parent) for p in packages})
            commands = [[tool, '--directory', str(root / p), '--reporter', 'json', '--no-progress',
                         '--include', 'files,exports,types,nsExports,nsTypes,dependencies', '--no-config-hints'] for p in roots]
        else:
            if not python_files:
                status['reason'] = 'no Python files in scan inventory'
                return status, []
            options = {'vulture': ['--min-confidence', str(min_confidence)],
                       'deadcode': ['--no-color'],
                       'ruff': ['check', '--isolated', '--no-cache', '--select', 'F401,F841', '--output-format', 'json']}[name]
            commands = [[tool, *options, *python_files]]
        findings = []
        allowed = set(files)
        for argv in commands:
            result = run_command(argv, root)
            # Vulture uses 3 for findings; deadcode/Ruff/Knip use 1.
            valid_codes = {0, 3} if name == 'vulture' else {0, 1}
            if result.returncode not in valid_codes or result.stderr.strip():
                raise ValueError(f'exit {result.returncode}: {(result.stderr or result.stdout)[:500]}')
            package_root = Path(argv[2]) if name == 'knip' else root
            parsed = PARSERS[name](result.stdout, package_root)
            if name == 'knip':
                for f in parsed:
                    f['path'] = relative(package_root / f['path'], root)
            if result.returncode and not parsed:
                raise ValueError('nonzero exit without parseable findings')
            findings.extend(f for f in parsed if f['path'] in allowed)
        status.update(status='ran', reason='')
        return status, findings
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as exc:
        status['reason'] = str(exc)
        return status, []


def is_test(path):
    p = Path(path)
    return 'tests' in p.parts or 'test' in p.parts or p.name.startswith('test_') or p.stem.endswith('_test') or '.test.' in p.name or '.spec.' in p.name


def own_test(source, target):
    a, b = Path(source), Path(target)
    return is_test(source) and (a.stem in {'test_' + b.stem, b.stem + '_test'} or
                               (b.parent / 'tests') in a.parents)


def find_orphans(root, files):
    texts = {}
    for path in files:
        raw = (root / path).read_bytes()
        if b'\0' in raw:
            continue
        try:
            texts[path] = raw.decode('utf-8')
        except UnicodeDecodeError:
            continue
    candidates = [p for p, t in texts.items() if Path(p).suffix in {'.sh', '.py', '.js', '.ts'} or
                  t.startswith('#!') or is_test(p) or any(part in {'hooks', '.githooks', 'reference'} for part in Path(p).parts)]
    by_name = {}
    for p in candidates:
        by_name.setdefault(Path(p).name, []).append(p)
    # Basename is deliberately conservative: collisions preserve all candidates.
    pattern = re.compile(r'(?<![\w.-])(' + '|'.join(re.escape(x) for x in sorted(by_name, key=len, reverse=True)) + r')(?![\w-]|\.[\w])') if by_name else None
    refs = {p: [] for p in candidates}
    for source, text in texts.items():
        for name in {m[1] for m in pattern.finditer(text)} if pattern else []:
            for target in by_name[name]:
                refs[target].append(source)
    found = []
    for p, references in refs.items():
        if references and not all(s == p or own_test(s, p) for s in references):
            continue
        classification = 'test-only' if references else 'orphan'
        script = Path(p).suffix in {'.sh', '.py', '.js', '.ts'} or texts[p].startswith('#!')
        evidence = f'{classification}: basename {Path(p).name!r} and relative path {p!r}; searched {len(texts)} UTF-8 git-visible files; '
        evidence += 'only self/own-test references: ' + ', '.join(sorted(references)) if references else 'no other literal references'
        f = finding(p, None, None, 'script' if script else 'file', 'references', evidence, 'low',
                    'absence of bounded literal basename/path references is heuristic; implicit/external use UNKNOWN')
        f['classification'] = classification
        found.append(f)
    return found


def merge(findings):
    findings = list(findings)
    script_paths = {f['path'] for f in findings if f['unit'] == 'script'}
    merged = {}
    for original in findings:
        f = dict(original)
        if f['unit'] == 'file' and f['path'] in script_paths and f['symbol'] is None:
            f['unit'] = 'script'
        key = (f['path'], f['line'], f['symbol'], f['unit'])
        if key not in merged:
            merged[key] = {**f, 'detectors': list(f['detectors']), 'evidence': f['evidence'],
                           'detector_confidence': {d: f['confidence'] for d in f['detectors']}}
            continue
        prev = merged[key]
        if 'classification' in f:
            prev['classification'] = f['classification']
        prev['detector_confidence'].update({d: f['confidence'] for d in f['detectors']})
        prev['detectors'] = sorted(set(prev['detectors'] + f['detectors']))
        if f['evidence'] not in prev['evidence']:
            prev['evidence'] += '\n' + f['evidence']
        if RANK[f['confidence']['level']] > RANK[prev['confidence']['level']] or (
            RANK[f['confidence']['level']] == RANK[prev['confidence']['level']] and
            f['confidence'].get('numeric', -1) > prev['confidence'].get('numeric', -1)):
            prev['confidence'] = f['confidence']
    return sorted(merged.values(), key=lambda f: (-RANK[f['confidence']['level']], f['path'], f['line'] or 0, f['symbol'] or '', f['unit']))


def scan(root, only=None, min_confidence=60):
    files = inventory(root)
    statuses, findings = [], []
    for name in TOOLS:
        status, rows = run_adapter(name, root, files, min_confidence)
        statuses.append(status)
        findings.extend(rows)
    findings.extend(find_orphans(root, files))
    statuses.append({'name': 'references', 'version': '1', 'status': 'ran', 'reason': ''})
    findings = [f for f in merge(findings) if not only or f['unit'] in only]
    return {'root': str(root), 'detectors': statuses, 'findings': findings,
            'counts': dict(sorted(Counter(f['unit'] for f in findings).items()))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    command = sub.add_parser('scan')
    command.add_argument('root', nargs='?', default='.')
    command.add_argument('--json', metavar='OUT')
    command.add_argument('--only', help='comma-separated units: ' + ','.join(sorted(UNITS)))
    command.add_argument('--min-confidence', type=int, default=60, choices=range(0, 101), metavar='0..100')
    command.add_argument('--fail-on-findings', action='store_true')
    args = parser.parse_args(argv)
    try:
        root = Path(args.root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError('ROOT is not a directory')
        only = set(args.only.split(',')) if args.only else None
        if only and only - UNITS:
            raise ValueError('unknown units: ' + ','.join(sorted(only - UNITS)))
        report = scan(root, only, args.min_confidence)
        if args.json:
            Path(args.json).write_text(json.dumps(report, indent=2) + '\n')
        print('DETECTOR | VERSION | STATUS | REASON')
        for d in report['detectors']:
            print(f"{d['name']} | {d['version'] or 'UNKNOWN'} | {d['status']} | {d['reason']}")
        print('\nCONFIDENCE | UNIT | PATH:LINE | SYMBOL | DETECTORS | EVIDENCE')
        for f in report['findings']:
            print(f"{f['confidence']['level']} | {f['unit']} | {f['path']}:{f['line'] or '-'} | {f['symbol'] or '-'} | {','.join(f['detectors'])} | {f['evidence'].replace(chr(10), '; ')}")
        print('\nCOUNTS: ' + json.dumps(report['counts'], sort_keys=True))
        return 1 if args.fail_on_findings and report['findings'] else 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr)
        print('NEXT: supply a readable git worktree ROOT and writable JSON output path.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
