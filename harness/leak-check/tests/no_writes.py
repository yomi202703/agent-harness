#!/usr/bin/env python3
"""ACC-1..4 evidence on macOS; fixtures are authored before sandboxed scans.

Run: python3 harness/leak-check/tests/no_writes.py [--large]
The base scanner is read directly from the admitted revision. Compare stdout
apart from the ERROR/NEXT additions required by script-owned-leak-check.md,
and exact stderr/status. Compare the candidate's complete output with and
without file writes denied.
Both allow-default and deny-default outer profiles are exercised.
The sandbox applies to every descendant; controls prove denied creation, write
opens, truncation, rename, deletion and network access. stdout and
stderr are inherited pipes. No file descriptor aliases receive exemptions.
Fixtures and evidence files live in a temporary directory beside this test and
are removed on success or failure; the evidence rows are also printed to stdout.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[3]
SCAN = ROOT / 'harness/leak-check/leak_scan.sh'
BASE = '0b8044362ad291c316f4b22b988fb6e4c1faeb9c'
SPEC_HASH = '81d4ad385f2e5831360dacc4b140a883c05b919b032819f5d1de71b2d654c2a5'
# file-write-data permits device opening in Seatbelt. The controls below show
# it does not grant device creation/deletion, or any ordinary filesystem write.
PROFILE = '''(version 1)
(allow default)
(deny file-write*)
(allow file-write-data (literal "/dev/null") (literal "/dev/tty") (literal "/dev/dtracehelper"))
(deny network*)'''
# Deny-default reproduces the refusal of nested sandbox_apply, with all
# ordinary writes denied and reads allowed to isolate that boundary condition.
DENY_DEFAULT_PROFILE = '''(version 1)
(deny default)
(allow process*)
(allow sysctl-read)
(allow mach-lookup)
(allow signal)
(allow ipc-posix-shm)
(allow file-read*)
(allow file-write-data (literal "/dev/null") (literal "/dev/tty") (literal "/dev/dtracehelper"))
(deny network*)'''
BOUNDARIES = (False, True, 'deny-default')
PYTHON = shutil.which('python3')
LEAK_EMAIL = 'person@' + 'fixture-mail.org\n'
ENV = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
           GIT_TERMINAL_PROMPT='0')
for key in tuple(ENV):
    if key.startswith('GIT_TRACE'):
        ENV.pop(key)


def run(cmd, cwd, *, input=None, env=None, timeout=600):
    return subprocess.run([str(c) for c in cmd], cwd=cwd, input=input,
                          capture_output=True, env=env or ENV, timeout=timeout)


def git(repo, *args, input=None):
    p = run(['git', *args], repo, input=input)
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout


def repo(path):
    path.mkdir(parents=True)
    git(path, 'init', '-q')
    for key, value in [('core.hooksPath', '/dev/null'), ('user.name', 'fixture'),
                       ('user.email', 'fixture@example.invalid')]:
        git(path, 'config', key, value)
    return path


def result(p):
    return p.returncode, p.stdout, p.stderr


# docs/specs/relative-paths.md rewords the [HOMEPATH] header for the commit
# case and adds the HOMEPATH-OWN line the commit gate reads; BASE has neither.
HOMEPATH_TITLE = ('絶対ホームパス ── commit 時は自機ホーム配下だけなら gate が相対パスへ書き換えて通す。'
                  '他は ~ / $HOME へ相対化').encode()
HOMEPATH_TITLE_BASE = '絶対ホームパス ── ~ / $HOME へ相対化'.encode()


def historical_result(p):
    # Only the newly required diagnostic lines, including recursive child
    # diagnostics prefixed with their submodule path, may differ from BASE.
    stdout = b''.join(line.replace(HOMEPATH_TITLE, HOMEPATH_TITLE_BASE)
                      for line in p.stdout.splitlines(keepends=True)
                      if not line.startswith((b'ERROR:', b'NEXT:', b'HOMEPATH-OWN:'))
                      and not (line.startswith(b'    ') and
                               (b'/ ERROR:' in line or b'/ NEXT:' in line)))
    return p.returncode, stdout, p.stderr


def compatible(candidate, baseline):
    assert historical_result(candidate) == result(baseline), (result(baseline), result(candidate))


def scan(repo, args, *, scanner=SCAN, denied=False, env=None):
    cmd = ['/bin/sh', scanner, *args]
    if denied:
        profile = DENY_DEFAULT_PROFILE if denied == 'deny-default' else PROFILE
        cmd = ['/usr/bin/sandbox-exec', '-p', profile, *cmd]
    return run(cmd, repo, env=env)


def verdict(p):
    gates = [s for s in p.stdout.decode(errors='replace').splitlines() if s.startswith('GATE:')]
    assert gates, result(p)
    return gates[-1].split()[1]


class Evidence:
    def __init__(self, path):
        self.path = path
        self.rows = []

    def record(self, name, p, seconds=None):
        row = {'case': name, 'exit': p.returncode, 'verdict': verdict(p),
               'stdout_sha256': hashlib.sha256(p.stdout).hexdigest(),
               'stderr_sha256': hashlib.sha256(p.stderr).hexdigest()}
        if seconds is not None:
            row['seconds'] = round(seconds, 3)
        self.rows.append(row)
        (self.path / (name + '.stdout')).write_bytes(p.stdout)
        (self.path / (name + '.stderr')).write_bytes(p.stderr)
        print(json.dumps(row), flush=True)

    def save(self):
        (self.path / 'results.json').write_text(json.dumps(self.rows, indent=2) + '\n')


def sandbox_controls(path):
    existing = path / 'existing'
    existing.write_text('unchanged')
    controls = [
        "open('created','w')",
        "open('existing','a')",
        "open('existing','w')",
        "__import__('os').truncate('existing',0)",
        "__import__('os').rename('existing','renamed')",
        "__import__('os').unlink('existing')",
        "__import__('os').mkdir('newdir')",
        "__import__('subprocess').run(['/bin/sh','-c','touch child-created'],check=True)",
        "__import__('socket').socket().connect(('127.0.0.1',9))",
    ]
    for label, profile in [('allow-default', PROFILE), ('deny-default', DENY_DEFAULT_PROFILE)]:
        for code in controls:
            p = run(['/usr/bin/sandbox-exec', '-p', profile, PYTHON, '-B', '-I', '-S', '-c', code], path)
            assert p.returncode != 0 and (b'Operation not permitted' in p.stderr or b'PermissionError' in p.stderr), (label, code, result(p))
        print(f'SANDBOX: {label}: {len(controls)} negative controls passed', flush=True)
    # A passing scan under deny-default must take the nested-sandbox fallback.
    p = run(['/usr/bin/sandbox-exec', '-p', DENY_DEFAULT_PROFILE,
             '/usr/bin/sandbox-exec', '-p', PROFILE, '/usr/bin/true'], path)
    assert p.returncode == 71 and b'sandbox_apply: Operation not permitted' in p.stderr, result(p)
    assert existing.read_text() == 'unchanged'
    assert not any((path / name).exists() for name in ('created', 'renamed', 'newdir', 'child-created'))
    print('SANDBOX: deny-default refuses nested sandbox_apply', flush=True)


def compatibility(work, baseline, evidence):
    r = repo(work / 'compat')
    # Includes paths requiring NUL transport, Unicode and CR;
    # ordinary detection, archives, binary skips, suppressions and declarations.
    names = ['safe.md', '日本語\tline\nname.md', 'return\r.md']
    for name in names:
        (r / name).write_text('safe text\n')
    (r / 'table.csv').write_text('heading,value\nsafe,1\n')
    (r / 'image.bin').write_bytes(b'\x00\x01\x02')
    with zipfile.ZipFile(r / 'bundle.zip', 'w') as z:
        z.writestr('member.txt', 'safe archive text\n')
    (r / '.leak-allowhome').write_text('/home/' + 'fixture-design\n')
    (r / '.leak-dataok').write_text('# no acknowledgements\n')
    git(r, 'add', '.')
    git(r, 'commit', '-qm', 'fixture')

    def matrix(label):
        records = work / f'{label}.records'
        records.write_bytes(git(r, 'ls-files', '-s', '-z'))
        nulnames = work / f'{label}.names'
        nulnames.write_bytes(git(r, 'ls-files', '-z'))
        lines = work / f'{label}.lines'
        lines.write_text('safe.md\nreturn\r.md\n')
        modes = [[], ['--auto'], ['--tracked'], ['--staged'],
                 ['--records-from', str(records)], ['--files-from', str(nulnames)],
                 ['--files-from', str(lines)], names]
        for i, args in enumerate(modes):
            base = scan(r, args, scanner=baseline)
            assert not base.stderr, result(base)
            candidate = scan(r, args)
            compatible(candidate, base)
            for denied in BOUNDARIES:
                p = scan(r, args, denied=denied)
                assert result(p) == result(candidate), (label, args, denied, result(candidate), result(p))
                evidence.record(f'compat-{label}-{i}-{denied}', p)

    matrix('committed')  # auto fallback; staged empty
    (r / 'safe.md').write_text(LEAK_EMAIL)
    (r / names[1]).write_text('/home/' + 'fixture-person/project\n')
    git(r, 'add', '.')
    (r / 'safe.md').write_text('worktree is safe\n')
    matrix('staged')  # index and worktree differ
    # No-warning clean case and empty case in every mode.
    clean = repo(work / 'clean')
    (clean / 'safe.md').write_text('safe\n')
    git(clean, 'add', '.')
    git(clean, 'commit', '-qm', 'fixture')
    for empty in (False, True):
        if empty:
            git(clean, 'rm', 'safe.md')
            git(clean, 'commit', '-qm', 'empty')
        rec = work / 'clean.records'
        rec.write_bytes(git(clean, 'ls-files', '-s', '-z'))
        nam = work / 'clean.names'
        nam.write_bytes(git(clean, 'ls-files', '-z'))
        modes = [[], ['--auto'], ['--tracked'], ['--staged'],
                 ['--records-from', str(rec)], ['--files-from', str(nam)]]
        if not empty:
            modes.append(['safe.md'])
        for i, args in enumerate(modes):
            base = scan(clean, args, scanner=baseline)
            candidate = scan(clean, args)
            compatible(candidate, base)
            for denied in BOUNDARIES:
                p = scan(clean, args, denied=denied)
                assert result(p) == result(candidate), (args, empty, result(candidate), result(p))
                evidence.record(f'compat-clean-{empty}-{i}-{denied}', p)


def submodules(work, baseline, evidence):
    parent = repo(work / 'parent')
    sub = repo(parent / 'sub')
    (sub / 'safe.md').write_text('safe\n')
    git(sub, 'add', '.')
    git(sub, 'commit', '-qm', 'fixture')
    oid = git(sub, 'rev-parse', 'HEAD').strip().decode()
    (parent / 'safe.md').write_text('safe\n')
    git(parent, 'add', 'safe.md')
    git(parent, 'update-index', '--add', '--cacheinfo', f'160000,{oid},sub')
    git(parent, 'commit', '-qm', 'fixture')
    records = work / 'parent.records'
    records.write_bytes(git(parent, 'ls-files', '-s', '-z'))
    for i, args in enumerate([[], ['--auto'], ['--tracked'], ['--records-from', str(records)]]):
        base = scan(parent, args, scanner=baseline)
        candidate = scan(parent, args)
        compatible(candidate, base)
        for denied in BOUNDARIES:
            p = scan(parent, args, denied=denied)
            assert result(p) == result(candidate), (args, result(candidate), result(p))
            assert b'[SUBMODULE]' in p.stdout
            evidence.record(f'recurse-{i}-{denied}', p)
    # staged recursion, including a leak inside the recorded commit.
    (sub / 'safe.md').write_text(LEAK_EMAIL)
    git(sub, 'add', '.')
    git(sub, 'commit', '-qm', 'leak fixture')
    leak_oid = git(sub, 'rev-parse', 'HEAD').strip().decode()
    git(parent, 'update-index', '--cacheinfo', f'160000,{leak_oid},sub')
    for denied in BOUNDARIES:
        base = scan(parent, ['--staged'], scanner=baseline)
        candidate = scan(parent, ['--staged'])
        compatible(candidate, base)
        p = scan(parent, ['--staged'], denied=denied)
        assert result(p) == result(candidate), (result(candidate), result(p))
        evidence.record(f'recurse-leak-{denied}', p)
    git(parent, 'update-index', '--cacheinfo', f'160000,{oid},sub')

    def expect(label, expected, rc, args=('--tracked',), env=None):
        for denied in BOUNDARIES:
            p = scan(parent, list(args), denied=denied, env=env)
            assert (verdict(p), p.returncode) == (expected, rc), (label, result(p))
            if expected == 'error':
                assert b'OPERATIONAL-ERROR' in p.stdout
            evidence.record(f'failure-{label}-{denied}', p)

    # Expected unavailable states, with readable siblings (avoid all-blind shortcut).
    shutil.move(sub / '.git', work / 'sub.git')
    expect('uninitialised', 'warn', 0)
    shutil.move(work / 'sub.git', sub / '.git')
    missing = '1' * 40
    git(parent, 'update-index', '--cacheinfo', f'160000,{missing},sub')
    expect('absent-commit', 'warn', 0)
    git(parent, 'update-index', '--cacheinfo', f'160000,{oid},sub')
    # Invalid .git is an operational failure, not unavailability.
    shutil.move(sub / '.git', work / 'sub.git')
    (sub / '.git').write_text('gitdir: missing-repository\n')
    expect('broken-repository', 'error', 2)
    (parent / 'safe.md').write_text(LEAK_EMAIL)
    expect('leak-and-broken-repository', 'fail', 1)
    (parent / 'safe.md').write_text('safe\n')
    (sub / '.git').unlink()
    shutil.move(work / 'sub.git', sub / '.git')
    # Existing wrong-type object must not be confused with absent commit.
    blob = git(sub, 'rev-parse', 'HEAD:safe.md').strip().decode()
    git(parent, 'update-index', '--cacheinfo', f'160000,{blob},sub')
    expect('wrong-type-commit', 'error', 2)
    git(parent, 'update-index', '--cacheinfo', f'160000,{oid},sub')
    tree = git(sub, 'rev-parse', f'{oid}^{{tree}}').strip().decode()
    object_path = sub / '.git/objects' / tree[:2] / tree[2:]
    saved = object_path.read_bytes()
    object_path.unlink()
    expect('missing-submodule-tree', 'error', 2)
    object_path.write_bytes(saved)
    commit_path = sub / '.git/objects' / oid[:2] / oid[2:]
    commit_saved = commit_path.read_bytes()
    commit_path.unlink()
    commit_path.write_bytes(b'corrupt object')
    expect('corrupt-commit', 'error', 2)
    commit_path.write_bytes(commit_saved)
    # Recursive scanner error (invalid declaration) must propagate despite
    # the parent having a successfully scanned ordinary file.
    (sub / '.leak-allowhome').write_text('/home\n')
    expect('recursive-scan', 'error', 2)
    (parent / 'safe.md').write_text(LEAK_EMAIL)
    expect('leak-and-recursive-scan', 'fail', 1)
    (parent / 'safe.md').write_text('safe\n')
    (sub / '.leak-allowhome').unlink()
    # Real command failures and malformed probe responses via a read-only shim.
    shims = work / 'fault-shims'
    shims.mkdir()
    real_git = shutil.which('git')
    if os.path.realpath(real_git) == '/usr/bin/git':
        selected = run(['/usr/bin/xcode-select', '--print-path'], work)
        assert selected.returncode == 0, result(selected)
        real_git = str(Path(os.fsdecode(selected.stdout).strip()) / 'usr/bin/git')
    (shims / 'git').write_text("""#!/bin/sh
case "$PWD" in */parent/sub)
  for arg do
    case "$LEAK_TEST_FAULT:$arg" in
      probe:--batch-check|tree:ls-tree) exit 97 ;;
      malformed:--batch-check) printf 'invalid-response\\n'; exit 0 ;;
    esac
  done ;;
esac
exec """ + real_git + ' "$@"\n')
    (shims / 'git').chmod(0o755)
    (shims / 'sh').write_text('#!/bin/sh\nexit 97\n')
    (shims / 'sh').chmod(0o755)
    for fault in ('probe', 'malformed', 'tree', 'recursive-launch'):
        env = dict(ENV, PATH=str(shims) + ':' + ENV['PATH'], LEAK_TEST_FAULT=fault)
        expect('injected-' + fault, 'error', 2, env=env)
    # Nested unavailability exercises warning precedence across recursion.
    (sub / 'safe.md').write_text('safe\n')
    git(sub, 'add', 'safe.md')
    git(sub, 'update-index', '--add', '--cacheinfo', f'160000,{missing},nested')
    git(sub, 'commit', '-qm', 'nested unavailable fixture')
    nested_oid = git(sub, 'rev-parse', 'HEAD').strip().decode()
    git(parent, 'update-index', '--cacheinfo', f'160000,{nested_oid},sub')
    expect('nested-uninitialised', 'warn', 0)


def missing_objects(work, evidence):
    r = repo(work / 'missing')
    (r / 'safe.md').write_text('safe\n')
    (r / 'absent.md').write_text('recorded text\n')
    git(r, 'add', '.')
    git(r, 'commit', '-qm', 'fixture')
    oid = git(r, 'rev-parse', 'HEAD:absent.md').strip().decode()
    records = work / 'missing.records'
    records.write_bytes(git(r, 'ls-files', '-s', '-z'))
    obj = r / '.git/objects' / oid[:2] / oid[2:]
    obj.unlink()
    # A real promisor setup: if lazy fetching starts, Git invokes our remote
    # helper. The helper can only print its witness on inherited stderr.
    helper_dir = work / 'helpers'
    helper_dir.mkdir()
    helper = helper_dir / 'git-remote-witness'
    helper.write_text('#!/bin/sh\nprintf "FETCH-STARTED\\n" >&2\nexit 91\n')
    helper.chmod(0o755)
    git(r, 'config', 'extensions.partialClone', 'origin')
    git(r, 'config', 'remote.origin.url', 'witness::fixture')
    git(r, 'config', 'remote.origin.promisor', 'true')
    env = dict(ENV, PATH=str(helper_dir) + ':' + ENV['PATH'])
    # Control proves the missing object would fetch without the scanner guard.
    control_env = dict(env)
    control_env.pop('GIT_NO_LAZY_FETCH', None)
    control = run(['git', 'cat-file', '-p', oid], r, env=control_env)
    assert b'FETCH-STARTED' in control.stderr, result(control)
    print('FETCH: positive control invoked real promisor remote helper', flush=True)
    for ext in ('md', 'pdf'):
        # Exercise both normal content and binary-data get_content sites.
        custom = work / f'missing-{ext}.records'
        custom.write_bytes(f'100644 blob {oid}\tabsent.{ext}\0'.encode())
        for fallback in (False, True):
            (r / f'absent.{ext}').unlink(missing_ok=True)
            if fallback:
                (r / f'absent.{ext}').write_text('safe fallback\n')
            for leak in (False, True):
                (r / f'absent.{ext}').unlink(missing_ok=True)
                if fallback:
                    (r / f'absent.{ext}').write_text(LEAK_EMAIL if leak else 'safe fallback\n')
                # A leak sibling ensures fail outranks the missing object error.
                (r / 'safe.md').write_text(LEAK_EMAIL if leak else 'safe\n')
                sibling_oid = git(r, 'hash-object', '-w', 'safe.md').strip().decode()
                custom.write_bytes(custom.read_bytes().split(b'\0')[0] + b'\0' +
                                   f'100644 blob {sibling_oid}\tsafe.md\0'.encode())
                for denied in BOUNDARIES:
                    p = scan(r, ['--records-from', str(custom)], denied=denied, env=env)
                    assert (verdict(p), p.returncode) == (('fail', 1) if leak else ('error', 2)), result(p)
                    assert b'OPERATIONAL-ERROR' in p.stdout and b'FETCH-STARTED' not in p.stderr
                    evidence.record(f'missing-{ext}-{fallback}-{leak}-{denied}', p)
    (r / 'absent.md').unlink(missing_ok=True)
    # Tracked fallback needs a missing local blob, even with readable siblings.
    for denied in BOUNDARIES:
        p = scan(r, ['--tracked'], denied=denied, env=env)
        assert (verdict(p), p.returncode) == ('fail', 1), result(p)
        assert b'OPERATIONAL-ERROR' in p.stdout and b'FETCH-STARTED' not in p.stderr
        evidence.record(f'missing-tracked-{denied}', p)
    # Poison all Git trace sinks and fsmonitor. Nothing may be opened for writing.
    clean = repo(work / 'poisoned')
    (clean / 'safe.md').write_text('safe\n')
    git(clean, 'add', '.')
    git(clean, 'commit', '-qm', 'fixture')
    monitor = work / 'fsmonitor.sh'
    monitor.write_text('#!/bin/sh\nprintf "FSMONITOR-STARTED\\n" >&2\nexit 92\n')
    monitor.chmod(0o755)
    git(clean, 'config', 'core.fsmonitor', str(monitor))
    trace = work / 'forbidden-trace'
    trace_config = work / 'trace.gitconfig'
    trace_config.write_text('[trace2]\n\teventTarget = ' + str(trace) + '\n\tperfTarget = ' + str(trace) + '\n\tnormalTarget = ' + str(trace) + '\n')
    env = dict(ENV, **{k: str(trace) for k in ('GIT_TRACE', 'GIT_TRACE_SETUP',
                     'GIT_TRACE_PERFORMANCE', 'GIT_TRACE2', 'GIT_TRACE2_EVENT',
                     'GIT_TRACE2_PERF', 'GIT_TRACE_PACK_ACCESS')})
    env['GIT_CONFIG_GLOBAL'] = str(trace_config)
    for denied in BOUNDARIES:
        p = scan(clean, ['--tracked'], denied=denied, env=env)
        assert (verdict(p), p.returncode) == ('pass', 0), result(p)
        assert not trace.exists() and b'FSMONITOR-STARTED' not in p.stderr
        evidence.record(f'poisoned-config-{denied}', p)


def large(work, baseline, evidence):
    r = repo(work / 'large')
    for n in range(50000):
        (r / f'f{n:05}.txt').write_text('safe text\n')
    git(r, 'add', '.')
    count = git(r, 'ls-files', '-z').count(b'\0')
    assert count == 50000, count
    outputs = []
    for name, scanner, denied in [('base', baseline, False), ('candidate', SCAN, False),
                                  ('denied', SCAN, True),
                                  ('deny-default', SCAN, 'deny-default')]:
        start = time.monotonic()
        p = scan(r, ['--tracked'], scanner=scanner, denied=denied)
        elapsed = time.monotonic() - start
        assert elapsed < 600 and p.returncode == 0, (elapsed, result(p))
        assert b'50000' in p.stdout and verdict(p) == 'pass', result(p)
        outputs.append(result(p))
        evidence.record(f'large-{name}', p, elapsed)
    assert all(output == outputs[0] for output in outputs), outputs


def verify(work, *, include_large=False):
    print(f'EVIDENCE: {work}', flush=True)
    baseline_dir = work / 'base'
    baseline_dir.mkdir()
    baseline = baseline_dir / 'leak_scan.sh'
    # BASE predates the move from skills/ to harness/.
    baseline.write_bytes(git(ROOT, 'show', f'{BASE}:skills/leak-check/leak_scan.sh'))
    global_deny = SCAN.parent / '.leak-denylist'
    if global_deny.exists():
        shutil.copyfile(global_deny, baseline_dir / '.leak-denylist')
    evidence = Evidence(work)
    try:
        sandbox_controls(work)
        control_repo = repo(work / 'baseline-control')
        (control_repo / 'safe.md').write_text('safe\n')
        git(control_repo, 'add', '.')
        control = scan(control_repo, ['--tracked'], scanner=baseline, denied=True)
        assert control.returncode != 0, result(control)
        print('SANDBOX: historical scanner fails under the identical boundary', flush=True)
        compatibility(work, baseline, evidence)
        submodules(work, baseline, evidence)
        missing_objects(work, evidence)
        if include_large:
            large(work, baseline, evidence)
    finally:
        evidence.save()
    return len(evidence.rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--large', action='store_true')
    args = parser.parse_args()
    assert sys.platform == 'darwin', 'macOS Seatbelt is required for this evidence'
    assert hashlib.sha256((ROOT / 'docs/specs/leak-scan-no-writes.json').read_bytes()).hexdigest() == SPEC_HASH
    # Keep even interrupted setup and evidence-save failures inside the cleanup
    # boundary. No verification run leaves files outside the admitted test path.
    with tempfile.TemporaryDirectory(prefix='verify-', dir=Path(__file__).resolve().parent) as directory:
        count = verify(Path(directory), include_large=args.large)
    print(f'PASS: {count} scans; temporary evidence cleaned', flush=True)


if __name__ == '__main__':
    main()
