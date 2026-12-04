"""Unused-code candidates for the lane reviewer's brief (docs/specs/unused-code.md).

Vulture, deadcode and Ruff read the Python files, Knip reads each JS/TS
package, and a literal-reference search names scripts, hooks, tests and
reference files that no other file mentions. A candidate is not proof: dynamic
and external callers are unseen. No detector is installed and no file is edited.
Git inventory includes tracked and untracked nonignored files; symlinks are not
followed.
"""
from __future__ import annotations

import ast
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tokenize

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


def finding(path, line, symbol, unit, detector, evidence, level='medium'):
    return {'path': path, 'line': line, 'symbol': symbol, 'unit': unit,
            'detectors': [detector], 'level': level, 'evidence': evidence}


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
                             'vulture', text, 'high' if number >= 90 else 'medium'))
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
                             'symbol', 'ruff', row['code'] + ': ' + row['message'], 'high'))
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


def run_adapter(name, root, files):
    """One detector's findings and why it did not run, None when it ran or had no file to read."""
    read = [p for p in files if (Path(p).name == 'package.json' if name == 'knip' else p.endswith('.py'))]
    if not read:
        return [], None
    tool = TOOLS[name]
    if not tool.is_file() or not os.access(tool, os.X_OK):
        return [], 'detector not installed at ' + str(tool)
    try:
        if name == 'knip':
            # Separate nested projects; a root workspace already owns its packages.
            roots = ['.'] if 'package.json' in read else sorted({str(Path(p).parent) for p in read})
            commands = [[tool, '--directory', str(root / p), '--reporter', 'json', '--no-progress',
                         '--include', 'files,exports,types,nsExports,nsTypes,dependencies', '--no-config-hints'] for p in roots]
        else:
            options = {'vulture': ['--min-confidence', '60'],
                       'deadcode': ['--no-color'],
                       'ruff': ['check', '--isolated', '--no-cache', '--select', 'F401,F841', '--output-format', 'json']}[name]
            commands = [[tool, *options, *read]]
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
        return findings, None
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as exc:
        return [], str(exc)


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
        found.append(finding(p, None, None, 'script' if script else 'file', 'references', evidence, 'low'))
    return found


def merge(findings):
    """One candidate per path, line, symbol and unit: every detector, the highest level, the first evidence."""
    script_paths = {f['path'] for f in findings if f['unit'] == 'script'}
    merged = {}
    for original in findings:
        f = dict(original)
        if f['unit'] == 'file' and f['path'] in script_paths and f['symbol'] is None:
            f['unit'] = 'script'
        prev = merged.setdefault((f['path'], f['line'], f['symbol'], f['unit']), f)
        prev['detectors'] = sorted(set(prev['detectors'] + f['detectors']))
        if RANK[f['level']] > RANK[prev['level']]:
            prev['level'] = f['level']
    return sorted(merged.values(), key=lambda f: (-RANK[f['level']], f['path'], f['line'] or 0, f['symbol'] or '', f['unit']))


def scan(root):
    """The candidates of the tree at `root`, and {detector: reason} for those that did not run."""
    files = inventory(root)
    findings, not_run = [], {}
    for name in TOOLS:
        rows, reason = run_adapter(name, root, files)
        findings.extend(rows)
        if reason is not None:
            not_run[name] = reason
    findings.extend(find_orphans(root, files))
    return merge(findings), not_run


def added(base, branch, unread_on_base):
    """The `branch` candidates that no `base` candidate pairs with.

    The same path, line, symbol and unit pairs first; the rest of the same path,
    symbol and unit pair in line order, since an edit shifts lines. A candidate
    named only by detectors that did not run on the base is left out: nothing
    says the branch added it.
    """
    def place(f):
        return f['path'], f['line'], f['symbol'], f['unit']

    def subject(f):
        return f['path'], f['symbol'], f['unit']

    in_base, in_branch = {place(f) for f in base}, {place(f) for f in branch}
    spare = Counter(subject(f) for f in base if place(f) not in in_branch)
    only_branch = set()
    for f in sorted((f for f in branch if place(f) not in in_base), key=lambda f: f['line'] or 0):
        if spare[subject(f)]:
            spare[subject(f)] -= 1
        elif not set(f['detectors']) <= set(unread_on_base):
            only_branch.add(place(f))
    return [f for f in branch if place(f) in only_branch]
