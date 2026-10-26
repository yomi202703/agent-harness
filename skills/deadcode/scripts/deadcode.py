#!/usr/bin/env python3
"""Static candidate scan and verification receipts. Python standard library.

Units: symbol (including imports/locals), unreachable, export, file, script,
dependency. Confidence is detector evidence strength, never deletion permission.
Git inventory includes tracked and untracked nonignored files. Symlinks are not
followed. Builtin references are bounded literal basename/path tokens in UTF-8
text; no dynamic command, generated name, external caller or implicit hook proof.
No detector is installed, and no candidate is edited or deleted by this CLI.
Python symbols/unreachable code use Vulture/deadcode/Ruff; JS/TS exports, files
and dependencies use Knip. Stale CI jobs, Python unused dependencies, other
languages' semantic graphs and private consumers outside ROOT are unsupported.
Coverage describes configured adapters, not semantic reachability.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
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
ADAPTER_UNITS = {
    'vulture': {'symbol', 'unreachable'},
    'deadcode': {'symbol', 'unreachable', 'file'},
    'ruff': {'symbol'},
    'knip': {'export', 'file', 'dependency'},
    'references': {'file', 'script'},
}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f'ERROR: {message}\nNEXT: run {self.prog} --help\n')


class Refusal(ValueError):
    def __init__(self, message, next_move):
        super().__init__(message)
        self.next_move = next_move


def diagnostic(error, next_move):
    print('ERROR: ' + error, file=sys.stderr)
    print('NEXT: ' + next_move, file=sys.stderr)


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
    status = {'name': name, 'version': None, 'status': 'not_run', 'reason': '',
              'next': f'Repair {name} execution/output using the recorded reason, then rerun scan.'}
    tool = TOOLS[name]
    if not tool.is_file() or not os.access(tool, os.X_OK):
        status['reason'] = 'detector not installed at ' + str(tool)
        status['next'] = f'Provide an executable {name} at {tool}, then rerun scan; otherwise retain UNKNOWN coverage.'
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
                status['next'] = 'Choose a git worktree containing package.json for Knip, or retain UNKNOWN JS/TS coverage.'
                return status, []
            # Separate nested projects; a root workspace already owns its packages.
            roots = ['.'] if 'package.json' in packages else sorted({str(Path(p).parent) for p in packages})
            commands = [[tool, '--directory', str(root / p), '--reporter', 'json', '--no-progress',
                         '--include', 'files,exports,types,nsExports,nsTypes,dependencies', '--no-config-hints'] for p in roots]
        else:
            if not python_files:
                status['reason'] = 'no Python files in scan inventory'
                status['next'] = 'Choose a git worktree containing Python files, or retain UNKNOWN Python coverage.'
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
        status.update(status='ran', reason='', next='')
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
    statuses.append({'name': 'references', 'version': '1', 'status': 'ran', 'reason': '', 'next': ''})
    findings = [f for f in merge(findings) if not only or f['unit'] in only]
    for f in findings:
        subject = [f[k] for k in ('path', 'line', 'symbol', 'unit')]
        f['id'] = hashlib.sha256(json.dumps(subject).encode()).hexdigest()[:20]
    coverage = {}
    for unit in sorted(only or UNITS):
        adapters = [d for d in statuses if unit in ADAPTER_UNITS[d['name']]]
        ran = [d['name'] for d in adapters if d['status'] == 'ran']
        gaps = [d['name'] for d in adapters if d['status'] != 'ran']
        coverage[unit] = {'status': 'PARTIAL' if ran and gaps else 'RAN' if ran else 'UNKNOWN',
                          'ran': ran, 'not_run': gaps}
    counts = Counter(f['unit'] for f in findings)
    # A worktree without commits still scans; only receipts need a revision.
    head = run_command(['git', 'rev-parse', '--verify', '-q', 'HEAD'], root)
    revision = head.stdout.strip() if head.returncode == 0 else None
    return {'root': str(root), 'revision': revision, 'detectors': statuses, 'findings': findings,
            'coverage': {'status': 'RAN' if all(c['status'] == 'RAN' for c in coverage.values()) else 'UNKNOWN',
                         'scope': 'configured static adapters only; semantic reachability UNKNOWN',
                         'units': coverage},
            'counts': {unit: counts[unit] for unit in sorted(only or UNITS)}}


def coverage_diagnostics(report):
    # Only adapters for the requested units are coverage gaps.
    gaps = {name for unit in report['coverage']['units'].values() for name in unit['not_run']}
    for d in report['detectors']:
        if d['name'] in gaps:
            diagnostic(f"{d['name']} not_run: {d['reason']}", d['next'])


def git(root, *args):
    result = run_command(['git', *args], root)
    if result.returncode:
        raise Refusal('git ' + args[0] + ': ' + result.stderr.strip(),
                      'Repair the recorded git failure in ROOT, then rerun the same deadcode command.')
    return result.stdout


def write_json(path, report):
    path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


def state_path(path, root):
    path = Path(path).resolve()
    # Receipts must not change the inventory they describe.
    if path.is_relative_to(root):
        relative_path = path.relative_to(root).as_posix()
        ignored = run_command(['git', 'check-ignore', '-q', '--', relative_path], root)
        if ignored.returncode != 0 or git(root, 'ls-files', '--', relative_path):
            raise Refusal('state must be outside ROOT or in an ignored, untracked directory',
                          'Choose --state outside ROOT or in an existing ignored, untracked directory.')
    return path


def clean(root):
    if git(root, 'status', '--porcelain', '--untracked-files=all'):
        raise Refusal('baseline requires a clean worktree, including untracked files',
                      'Preserve unrelated work separately, then retry baseline.')


def required_checks(root, paths, commands):
    commands = list(commands)
    if (root / 'scripts/skillctl.py').is_file() and (root / 'scripts/render_harness.py').is_file():
        skills = {Path(p).parts[1] for p in paths if len(Path(p).parts) > 2 and Path(p).parts[0] == 'skills'}
        for skill in sorted(skills):
            suite = f'skills/{skill}/scripts/tests'
            if (root / suite).is_dir():
                commands.append('python3 -m pytest -q ' + shlex.quote(suite))
        commands += ['python3 scripts/skillctl.py validate --all', 'python3 scripts/render_harness.py --check']
    return list(dict.fromkeys(commands))


def run_checks(root, commands):
    results = []
    for command in commands:
        try:
            result = run_command(['sh', '-c', command], root)
            results.append({'command': command, 'returncode': result.returncode,
                            'stdout': result.stdout, 'stderr': result.stderr})
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout.decode(errors='replace') if isinstance(exc.stdout, bytes) else exc.stdout or ''
            stderr = exc.stderr.decode(errors='replace') if isinstance(exc.stderr, bytes) else exc.stderr or ''
            results.append({'command': command, 'returncode': None, 'stdout': stdout,
                            'stderr': stderr, 'error': str(exc)})
        except OSError as exc:
            results.append({'command': command, 'returncode': None, 'stdout': '', 'stderr': str(exc)})
    return results


def failed_commands(results):
    return [r['command'] for r in results if r['returncode'] != 0]


def baseline(args, root):
    path = state_path(args.state, root)
    if path.exists():
        raise Refusal('state already exists', 'Choose a new --state path for this batch; preserve the existing receipt.')
    if Path(git(root, 'rev-parse', '--show-toplevel').strip()).resolve() != root:
        raise Refusal('baseline ROOT must be the git worktree root', 'Use git rev-parse --show-toplevel as baseline ROOT.')
    clean(root)
    paths = sorted(set(args.path))
    tracked = set(git(root, 'ls-files', '-z').split('\0'))
    if any(p not in tracked or (root / p).is_symlink() for p in paths):
        raise Refusal('--path must name individual tracked, nonsymlink files relative to ROOT',
                      'Choose exact relative tracked file names from git ls-files for each --path.')
    if not args.reason.strip():
        raise Refusal('--reason is empty', 'Supply --reason explaining the shared cleanup reason and verification scope.')
    if any(not command.strip() for command in args.check):
        raise Refusal('--check is empty', 'Choose a nonempty existing verification command for each --check.')
    revision = git(root, 'rev-parse', 'HEAD').strip()
    before = scan(root, min_confidence=args.min_confidence)
    triage = json.loads(Path(args.triage).read_text(encoding='utf-8'))
    known = {f['id']: f for f in before['findings']}
    if not isinstance(triage, dict) or triage.keys() - known.keys():
        raise Refusal('triage must be an object keyed by finding id from the current scan',
                      'Rerun scan --json OUT with this --min-confidence, then key the --triage JSON object by its current finding ids.')
    removing = False
    for f in before['findings']:
        choice = triage.get(f['id'])
        if choice is None and f['path'] not in paths:
            choice = {'decision': 'unreviewed', 'triage': 'unreviewed', 'reason': 'outside selected batch'}
        elif (not isinstance(choice, dict) or choice.get('decision') not in {'keep', 'remove'} or
              any(not isinstance(choice.get(k), str) or not choice[k].strip() for k in ('triage', 'reason'))):
            raise Refusal(f"finding {f['id']} requires decision keep/remove and nonempty triage/reason",
                          'Review this selected candidate and fill its decision, triage class and reason in --triage JSON.')
        if choice['decision'] == 'remove':
            if f['path'] not in paths:
                raise Refusal('remove decisions must be inside the selected --path batch',
                              'Keep this candidate or include its file in the small batch with --path.')
            removing = True
        f['triage'] = choice
    if not removing:
        raise Refusal('batch requires at least one caller-triaged remove decision',
                      'Choose a justified removal in --triage JSON, or retain candidates without preparing a cleanup batch.')
    commands = required_checks(root, paths, args.check)
    report = {'root': str(root), 'revision': revision, 'status': 'baseline_failed',
              'min_confidence': args.min_confidence, 'paths': paths, 'reason': args.reason, 'before': before, 'commands': commands,
              'baseline_checks': run_checks(root, commands)}
    write_json(path, report)
    clean(root)
    if git(root, 'rev-parse', 'HEAD').strip() != report['revision']:
        raise Refusal('baseline checks changed HEAD',
                      'Preserve the receipt, inspect the check commands and restore the original baseline before another batch.')
    # Existing failures are recorded; only baseline-green checks verify the batch,
    # and appended checks never stand in for the caller's wiring checks.
    report['existing_failures'] = failed_commands(report['baseline_checks'])
    if set(args.check) - set(report['existing_failures']):
        report['status'] = 'prepared'
    write_json(path, report)
    coverage_diagnostics(before)
    if report['status'] != 'prepared':
        diagnostic('no caller --check passes on this baseline; results retained in ' + str(path),
                   'Choose an existing --check that passes on this baseline and exercises the batch, '
                   'then run baseline with a new --state; do not edit this batch.')
        return 2
    if report['existing_failures']:
        print('EXISTING FAILURES: ' + '; '.join(report['existing_failures']))
    print('PREPARED: ' + str(path))
    return 0


def isolated(root, report):
    # The batch may be committed, staged or unstaged; it is measured from the baseline revision.
    if run_command(['git', 'merge-base', '--is-ancestor', report['revision'], 'HEAD'], root).returncode:
        raise Refusal('HEAD does not descend from the baseline revision',
                      'Preserve this receipt and return to the baseline revision or a commit on top of it before verifying this batch.')
    if git(root, 'ls-files', '--others', '--exclude-standard', '-z'):
        raise Refusal('untracked work is outside this tracked-file batch',
                      'Preserve untracked work separately before rerunning verify; this CLI never removes it.')
    changed = set(git(root, 'diff', '--name-only', '--no-renames', '-z', report['revision']).split('\0')) - {''}
    if changed - set(report['paths']):
        raise Refusal('changes outside selected batch: ' + ', '.join(sorted(changed - set(report['paths']))),
                      'Preserve unrelated edits separately, then rerun verify with only the selected batch changed.')
    return git(root, 'diff', '--binary', '--no-ext-diff', '--no-renames', report['revision'])


def rescan_matches(before, after):
    """Map before ids to after ids; ids embed lines, which a batch edit shifts."""
    after_ids = {g['id'] for g in after}
    matched = {f['id']: f['id'] for f in before if f['id'] in after_ids}
    pool = {}
    for g in sorted(after, key=lambda g: g['line'] or 0):
        if g['id'] not in matched:
            pool.setdefault((g['path'], g['symbol'], g['unit']), []).append(g['id'])
    # Unmatched same-subject findings pair in line order.
    for f in sorted(before, key=lambda f: f['line'] or 0):
        candidates = pool.get((f['path'], f['symbol'], f['unit']))
        if f['id'] not in matched and candidates:
            matched[f['id']] = candidates.pop(0)
    return matched


def verify(args):
    path = Path(args.state).resolve()
    report = json.loads(path.read_text(encoding='utf-8'))
    root = Path(report['root'])
    state_path(path, root)
    if report['status'] not in {'prepared', 'verification_failed'}:
        raise Refusal('verify requires a prepared or verification_failed receipt',
                      'Prepare a new batch with baseline; preserve completed and failed-baseline receipts.')
    if (report['status'] == 'verification_failed') != args.reverted:
        raise Refusal('verify --reverted is required only after a failed batch',
                      'For a failed batch revert only its saved diff and run verify --reverted; for a prepared batch omit --reverted.')
    diff = isolated(root, report)
    if args.reverted and diff:
        raise Refusal('reverted batch must restore the baseline revision tree',
                      'Revert only the recorded batch diff or commit, preserving unrelated work separately, then retry.')
    if not args.reverted:
        if not diff:
            raise Refusal('batch has no changes to verify', 'Apply the selected reversible cleanup before running verify.')
        report['diff'] = diff
    results = run_checks(root, report['commands'])
    report['revert_checks' if args.reverted else 'verification_checks'] = results
    existing = set(report.get('existing_failures', []))
    red = any(command not in existing for command in failed_commands(results))
    if red:
        report['status'] = 'verification_failed'
    # Save red checks even if a check itself changed files; never reset them.
    write_json(path, report)
    if isolated(root, report) != diff:
        report['status'] = 'verification_failed'
        write_json(path, report)
        raise Refusal('verification commands changed the batch',
                      'Inspect and preserve check-produced edits; revert only the batch and run verify --reverted.')
    if red:
        if args.reverted:
            diagnostic('checks that passed at baseline fail on the reverted original revision; results retained in ' + str(path),
                       'Compare revert_checks with baseline_checks in the receipt, repair the check environment without '
                       'editing tracked files, then rerun verify --state ' + str(path) + ' --reverted.')
        else:
            diagnostic('verification failed; exact results and batch diff retained in ' + str(path),
                       'Revert only the recorded batch diff or commit, then run verify --state ' + str(path) + ' --reverted.')
        return 2
    report['after'] = scan(root, min_confidence=report.get('min_confidence', 60))
    matched = rescan_matches(report['before']['findings'], report['after']['findings'])
    report['observations'] = [
        {'id': f['id'], 'decision': f['triage']['decision'],
         'observation': 'still reported' if f['id'] in matched else 'no longer reported',
         'after_id': matched.get(f['id']),
         'retained_after_revert': args.reverted and f['triage']['decision'] == 'remove'}
        for f in report['before']['findings']]
    report['status'] = 'reverted' if args.reverted else 'verified'
    # A check red at baseline cannot show whether this batch added failures.
    report['unverified_by'] = sorted(existing & set(failed_commands(results)))
    write_json(path, report)
    coverage_diagnostics(report['after'])
    if report['unverified_by']:
        diagnostic('checks red at baseline do not verify this batch: ' + '; '.join(report['unverified_by']),
                   'Compare their results with baseline_checks in ' + str(path) + ' before relying on this receipt; '
                   'repair those failures and prepare a new batch to verify through them.')
    print(report['status'].upper() + ': ' + str(path))
    return 0


def emit_report(args):
    report = json.loads(Path(args.state).read_text(encoding='utf-8'))
    if report['status'] not in {'verified', 'reverted'}:
        raise Refusal('report requires completed verification and rescan',
                      'Run verify --state on the prepared batch, or revert a failed batch and run verify --reverted.')
    root = Path(report['root'])
    expected = report['diff'] if report['status'] == 'verified' else ''
    if isolated(root, report) != expected:
        raise Refusal('batch changed after verification',
                      'Restore the verified diff to emit this receipt, or preserve it and prepare a new batch from a clean baseline.')
    print(json.dumps(report, indent=2))
    return 0


def main(argv=None):
    parser = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    command = sub.add_parser('scan', help='emit static candidates and derived adapter coverage; ERROR/NEXT for coverage gaps')
    command.add_argument('root', nargs='?', default='.')
    command.add_argument('--json', metavar='OUT')
    command.add_argument('--only', help='comma-separated units: ' + ','.join(sorted(UNITS)))
    command.add_argument('--min-confidence', type=int, default=60, choices=range(0, 101), metavar='0..100')
    command.add_argument('--fail-on-findings', action='store_true',
                         help='exit 1 for findings; exit 2 for none under UNKNOWN coverage')
    command = sub.add_parser('baseline', help='record a clean baseline and caller triage before editing one batch',
                             description='Select individual tracked files sharing one cleanup reason. Checks are shell commands '
                             'run verbatim with a 180-second timeout each before and after editing; choose existing integration/build/typecheck commands. '
                             'A check failing at baseline is recorded as an existing failure and does not verify the batch. '
                             'Agent-harness skill tests (where present), skillctl and render checks are appended automatically; '
                             'at least one --check must pass at baseline, since appended checks do not substitute for it.')
    command.add_argument('root', nargs='?', default='.')
    command.add_argument('--state', required=True, help='new JSON receipt outside ROOT or in an ignored directory')
    command.add_argument('--path', action='append', required=True, help='tracked file in the batch; repeat as needed')
    command.add_argument('--reason', required=True, help='caller-selected shared reason and verification scope')
    command.add_argument('--check', action='append', required=True, help='existing shell verification command; repeat as needed')
    command.add_argument('--min-confidence', type=int, default=60, choices=range(0, 101), metavar='0..100',
                         help='same threshold as the scan the --triage ids come from; verify rescans with it')
    command.add_argument('--triage', required=True, help='JSON object keyed by scan finding id; values have decision '
                         '(keep/remove), triage class and reason. All findings in selected files need a choice. '
                         'Other candidates default to unreviewed, retained outside this batch.')
    command = sub.add_parser('verify', help='run the saved checks, retain a diff, and rescan; never revert automatically')
    command.add_argument('--state', required=True)
    command.add_argument('--reverted', action='store_true', help='after a failed check, require a clean original baseline '
                         'and rerun its checks; retain failed batch evidence')
    command = sub.add_parser('report', help='emit the completed receipt, refusing incomplete or subsequently changed batches')
    command.add_argument('--state', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'verify':
            return verify(args)
        if args.command == 'report':
            return emit_report(args)
        root = Path(args.root).resolve(strict=True)
        if not root.is_dir():
            raise Refusal('ROOT is not a directory', 'Supply a readable git worktree directory as ROOT.')
        if args.command == 'baseline':
            return baseline(args, root)
        only = set(args.only.split(',')) if args.only else None
        if only and only - UNITS:
            raise Refusal('unknown units: ' + ','.join(sorted(only - UNITS)),
                          'Choose --only from: ' + ','.join(sorted(UNITS)))
        report = scan(root, only, args.min_confidence)
        if args.json:
            write_json(Path(args.json), report)
        print('COVERAGE: ' + json.dumps(report['coverage'], sort_keys=True))
        print('DETECTOR | VERSION | STATUS | REASON')
        for d in report['detectors']:
            print(f"{d['name']} | {d['version'] or 'UNKNOWN'} | {d['status']} | {d['reason']}")
        print('\nCONFIDENCE | UNIT | PATH:LINE | SYMBOL | DETECTORS | EVIDENCE')
        for f in report['findings']:
            print(f"{f['confidence']['level']} | {f['unit']} | {f['path']}:{f['line'] or '-'} | {f['symbol'] or '-'} | {','.join(f['detectors'])} | {f['evidence'].replace(chr(10), '; ')}")
        print('\nCOUNTS: ' + json.dumps(report['counts'], sort_keys=True))
        coverage_diagnostics(report)
        if not args.fail_on_findings:
            return 0
        if report['findings']:
            diagnostic('static candidates remain', 'Triage the recorded evidence; choose retained candidates or prepare a verified batch with baseline.')
            return 1
        # Zero findings under a coverage gap is not a clean result.
        return 2 if report['coverage']['status'] == 'UNKNOWN' else 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        diagnostic(str(exc), exc.next_move if isinstance(exc, Refusal) else
                   'Supply readable ROOT/input JSON and a writable output path; inspect the recorded error, then rerun '
                   'deadcode.py ' + args.command + ' --help for its inputs.')
        return 2


if __name__ == '__main__':
    sys.exit(main())
