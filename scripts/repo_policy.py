#!/usr/bin/env python3
"""Repository commit/PR policy, shared by both hook sets and integration.

Install with `python3 scripts/repo_policy.py install`. This sets an absolute
common hooksPath and verifies every registered worktree (including old lanes).
`hooks` only observes wiring. `scan-publication REF...` scans the entire reachable
history, including deleted blobs and commit messages.
`begin-publication` lets the checkout performing the owner's Phase 0 replace
history its remote already holds until `confirm-publication REF...` reads it
back. No hook can constrain a
caller who deliberately disables it, nor changes made directly on the server.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

INSTALL = Path(__file__).resolve().parents[1]
CONFIG = '.agent-harness.json'
ZERO = '0' * 40
HUMAN = 'docs/human-input.jsonl'
DONE = 'docs/TODO.done.jsonl'
COLLECTED = 'docs/failures/collected.jsonl'
FAILURES = 'docs/failures/failures.jsonl'
# Not a failure record: check_failure_records.py skips it, so only the
# direct-main scope's creation-only rule reaches it.
FAILURE_README = 'docs/failures/README.md'
HOOKS = ('pre-commit', 'commit-msg', 'pre-push', 'reference-transaction')
# governance_gate.py's ledger names; the old shell dispatcher repeated them too.
LEDGER_DIRS = ('docs/decisions', 'report/decisions', 'decisions')


class PolicyError(ValueError):
    pass


def git(root, *args, check=True, input=None):
    # Preserve GIT_INDEX_FILE for partial commits; do not inherit another
    # worktree's GIT_DIR when evaluating the candidate or linked worktrees.
    env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE')}
    p = subprocess.run(['git', '-C', str(root), *args], input=input,
                       capture_output=True, env=env)
    if check and p.returncode:
        raise PolicyError(f"git {' '.join(args)}: {(p.stderr or b'').decode(errors='replace').strip()}")
    return p


def value(root, *args):
    return git(root, *args).stdout.decode().strip()


def blob(root, rev, path):
    spec = f':{path}' if rev == ':' else f'{rev}:{path}'
    p = git(root, 'cat-file', '-e', spec, check=False)
    if p.returncode:
        # Distinguish absent paths from unreadable commits/indexes.
        if rev != ':':
            git(root, 'rev-parse', '--verify', f'{rev}^{{tree}}')
        else:
            git(root, 'ls-files', '--stage')
        return None
    return git(root, 'cat-file', 'blob', spec).stdout


def parse_config(raw):
    try:
        c = json.loads(raw)
    except (ValueError, TypeError, UnicodeError) as e:
        raise PolicyError(f'invalid {CONFIG}: {e}') from e
    if not isinstance(c, dict):
        raise PolicyError(f'{CONFIG} must be an object')
    for key in ('service', 'repository', 'remote', 'main_branch'):
        if not isinstance(c.get(key), str) or not c[key].strip():
            raise PolicyError(f'{CONFIG}: missing {key}')
    if c['service'] != 'github':
        raise PolicyError(f"unsupported hosting service: {c['service']}")
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', c['repository']):
        raise PolicyError('repository must be owner/name')
    if (c['remote'].startswith('-') or not re.fullmatch(r'[A-Za-z0-9_.-]+', c['remote'])
            or c['main_branch'].startswith('-') or '..' in c['main_branch']
            or not re.fullmatch(r'[A-Za-z0-9_./-]+', c['main_branch'])):
        raise PolicyError('invalid remote or main branch')
    c.setdefault('landing_mode', 'pr')
    if c['landing_mode'] != 'pr':
        raise PolicyError('only pr landing mode is supported')
    patterns = c.get('direct_commit_scope')
    if not isinstance(patterns, list) or not patterns or any(
            not isinstance(p, str) or not p or p.startswith('/') or '..' in p.split('/')
            for p in patterns):
        raise PolicyError('direct_commit_scope must contain repository-relative patterns')
    return c


def committed(root):
    """The first committed setting in HEAD or known main.

    Known main is `main` or the main branch `install` recorded. Another
    branch's setting, an unlanded lane's among them, governs nothing here.
    """
    refs = ['HEAD', 'refs/heads/main']
    installed = git(root, 'config', '--local', '--get', 'agent-harness.mainBranch',
                    check=False).stdout or b''
    installed = installed.decode().strip()
    if installed:
        refs.append('refs/heads/' + installed)
    # One batch query: the global reference-transaction hook asks this on
    # every ref update in every repository on the machine.
    query = ''.join(f'{ref}:{CONFIG}\n' for ref in dict.fromkeys(refs)).encode()
    for line in git(root, 'cat-file', '--batch-check', input=query).stdout.decode().splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[1] == 'blob':
            return git(root, 'cat-file', 'blob', fields[0]).stdout
    return None


def enabled(root):
    if (Path(root) / CONFIG).exists() or (Path(root) / CONFIG).is_symlink():
        return True
    # Recover configured main from committed settings, even if the checkout
    # setting is corrupt. The common hooks installation is independent evidence.
    if committed(root) is not None:
        return True
    # `install` records its root; another project's own scripts/git-hooks is
    # not an installation of this policy.
    if git(root, 'config', '--local', '--get', 'agent-harness.installRoot',
           check=False).stdout.strip():
        return True
    # A setting only staged so far. With no other evidence, an unreadable
    # index is not this policy's to judge: the global hooks act on every
    # repository, and the commit that would stage the setting needs that index.
    staged_setting = git(root, 'ls-files', '--stage', '--', CONFIG, check=False)
    return staged_setting.returncode == 0 and bool(staged_setting.stdout.strip())


def settings(root, required=False):
    if not enabled(root):
        if required:
            raise PolicyError(f'repository is not configured: {CONFIG}')
        return None
    path = Path(root) / CONFIG
    head = git(root, 'rev-parse', '--verify', 'HEAD', check=False).returncode == 0
    if (not path.exists() and not path.is_symlink() and blob(root, ':', CONFIG) is None
            and (not head or blob(root, 'HEAD', CONFIG) is None)):
        # A checkout that predates the setting (an older lane) never held it:
        # enforce the committed setting instead of opting out or refusing.
        raw = committed(root)
        if raw is not None:
            return parse_config(raw)
    try:
        if not path.stat().st_mode & 0o444:
            raise OSError('setting has no read permission')
        config = parse_config(path.read_bytes())
    except OSError as e:
        raise PolicyError(f'enabled repository requires readable {CONFIG}: {e}') from e
    # Working-tree edits cannot silently change which branch or paths a
    # pending commit is judged under. Settings take effect when committed.
    if head:
        raw = blob(root, 'HEAD', CONFIG)
        if raw is not None:
            return parse_config(raw)
    return config


def paths(root, old, new):
    if old is None:
        return value(root, 'ls-tree', '-r', '--name-only', '-z', new).split('\0')
    return git(root, 'diff', '--no-renames', '--name-only', '-z', old, new).stdout.decode().split('\0')


def unique_keys(pairs):
    # The queue readers (todo_v3.object_pairs) refuse a repeated key.
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError('duplicate JSON key')
    return dict(pairs)


def main_ref(root):
    """The configured main branch's ref; `main` where no setting exists."""
    if git(root, 'rev-parse', '--git-dir', check=False).returncode:
        return 'refs/heads/main'  # not a checkout: no ref resolves anyway
    config = settings(root)
    return 'refs/heads/' + (config['main_branch'] if config else 'main')


def records(raw, name, root='.', before=b'', tree=None):
    if raw is None:
        raise PolicyError(f'{name} may not be deleted')
    if raw and not raw.endswith(b'\n'):
        raise PolicyError(f'{name}: incomplete JSONL record')
    out, seen = [], set()
    for line in raw.split(b'\n')[:-1]:
        try:
            r = json.loads(line, object_pairs_hook=unique_keys)
        except (ValueError, UnicodeError) as e:
            raise PolicyError(f'{name}: invalid JSONL record') from e
        if not isinstance(r, dict) or not isinstance(r.get('id'), str) or not r['id'] or r['id'] in seen:
            raise PolicyError(f'{name}: missing/duplicate record identity')
        seen.add(r['id'])
        if name == HUMAN:
            if (r.get('type') not in ('LANDING', 'IRREVERSIBLE', 'RECURRENCE', 'ESCALATION')
                    or r.get('status') not in ('pending', 'answered', 'withdrawn', 'closed')
                    or r.get('recipient') not in ('owner', 'session')
                    # An environment-failure escalation may name no row.
                    or not isinstance(r.get('rows'), list)
                    or (not r['rows'] and r['type'] != 'ESCALATION')
                    or any(not isinstance(i, str) or not i for i in r['rows'])
                    or not isinstance(r.get('decision'), str) or not r['decision'].strip()
                    or not isinstance(r.get('evidence'), dict if r.get('type') == 'ESCALATION' else list)
                    or (r['status'] == 'answered' and
                        (not isinstance(r.get('answer'), str) or not r['answer'].strip()))):
                raise PolicyError(f'{name}: invalid existing-format human input')
        elif name == DONE:
            # The archive is a v2 queue. Use its existing row validator as well
            # as identity/completeness checks; do not invent a new record shape.
            if (not re.fullmatch(r't-[a-z][a-z0-9]*-\d{8}-\d{3,}', r['id'])
                    or not isinstance(r.get('body'), str) or not r['body'].strip()
                    or type(r.get('p')) is not int or r.get('status') not in ('done', 'dropped')):
                raise PolicyError(f'{name}: invalid archived TODO record')
        out.append(r)
    if name == DONE:
        import check_todo
        # Hold the appended rows to the queue's own committed policy (its
        # grandfathered ids and inventoried rule), read from the judged tree;
        # the bytes already committed were judged when they were appended.
        label = Path(root) / 'docs' / check_todo.POLICY_NAME
        text = blob(root, tree, 'docs/' + check_todo.POLICY_NAME) if tree else (
            label.read_bytes() if label.is_file() else None)
        appended = raw[len(before or b''):].decode('utf-8')
        if text is None:
            # A tree with no queue policy sets no further row rules to apply.
            validation = check_todo.Policy(label, frozenset(r['id'] for r in out))
        else:
            validation, problem = check_todo.parse_policy(label, text.decode('utf-8', errors='replace'))
            if problem:
                raise PolicyError(f'{name}: {problem}')
        result = check_todo.check_text(Path(root) / name, appended, validation)
        if result.violations or result.errors:
            raise PolicyError(f'{name}: ' + '; '.join((*result.violations, *result.errors)))
    return out


def integrity(root, old, new):
    """Unconditional parent/index or current-main/candidate record guards."""
    changed = [p for p in paths(root, old, new) if p]
    structured = blob(root, new, FAILURES)
    previous_json = blob(root, old, FAILURES) if old else None
    migrated = set()
    if structured is not None or previous_json is not None:
        try:
            import check_failure_records as failures
        except ImportError:
            raise PolicyError('required checker is missing: check_failure_records.py') from None
        after, issues = failures.parse_json((structured or b'').decode('utf-8'), Path(FAILURES))
        # The committed copy's own defects (a reused id from a merge, a
        # malformed line) are what a staged change repairs; refuse only the
        # judged tree's own.
        before = failures.parse_json((previous_json or b'').decode('utf-8'), Path(FAILURES))[0]
        if issues:
            raise PolicyError('; '.join(i.message for i in issues))
        for path in changed:
            raw = blob(root, old, path) if old and failure_md(path) and path != FAILURE_README else None
            if raw is not None and blob(root, new, path) is None:
                record, problems = failures.parse_record(Path(path), raw.decode('utf-8'))
                if problems:
                    raise PolicyError(f'{path}: cannot migrate malformed failure')
                before.append(record.fields)
                migrated.add(path)
        problems = failures.immutable_changes(before, after)
        if problems or (previous_json is not None and structured is None):
            raise PolicyError('; '.join(problems) or 'committed failures file cannot be deleted')
    for path in changed:
        before = blob(root, old, path) if old else None
        after = blob(root, new, path)
        if path == CONFIG:
            if after is None:
                raise PolicyError(f'{CONFIG} may not be deleted')
            parse_config(after)
        if failure_md(path) and path != FAILURE_README and before is not None and path not in migrated:
            raise PolicyError(f'{path}: committed failure records cannot be changed')
        if path in (COLLECTED, DONE):
            if after is None or (before is not None and not after.startswith(before)):
                raise PolicyError(f'{path}: must append to the exact committed bytes; deletion is refused')
            if path == DONE:
                records(after, path, root, before, new)
        if path == HUMAN:
            previous = records(before, path) if before is not None else []
            proposed = records(after, path)
            if [r['id'] for r in proposed[:len(previous)]] != [r['id'] for r in previous]:
                raise PolicyError(f'{path}: existing identities must remain in the same positions')
    return changed


def failure_md(path):
    return re.fullmatch(r'docs/failures/[^/]+\.md', path) is not None


def owner_words(message):
    # Git's trailer parser defines the trailing block, including folding and
    # excluding markers in the prose body. No truth/provenance assertion here.
    p = subprocess.run(['git', 'interpret-trailers', '--parse'], input=message,
                       text=True, capture_output=True, check=True)
    return any(k.strip().lower() == 'owner-words' and v.strip()
               for line in p.stdout.splitlines() if ':' in line
               for k, v in [line.split(':', 1)])


def in_scope(path, pattern):
    # PurePath.full_match needs Python 3.13; hooks run whichever python3 Git finds.
    # `**` spans whole segments, `*` and `?` stay within one.
    parts = ['(?:[^/]+/)*[^/]+' if part == '**' else
             ''.join('[^/]*' if c == '*' else '[^/]' if c == '?' else re.escape(c) for c in part)
             for part in pattern.split('/')]
    return re.fullmatch('/'.join(parts), path) is not None


def authorize(config, changed, message, existing=()):
    # The scope admits docs/failures/*.md by creation only; a committed one
    # that integrity() does not hold (the README) is outside it.
    outside = [p for p in changed if p and (p in existing or not any(in_scope(p, pattern)
                for pattern in config['direct_commit_scope']))]
    if outside and not owner_words(message):
        raise PolicyError('direct main change needs a nonempty trailing Owner-words: trailer'
                          ' (in the message\'s last paragraph, after a blank line): ' + ', '.join(outside))


def blobs(root, oids):
    """Read blobs in order through one `git cat-file --batch`."""
    if not oids:
        return []
    out = git(root, 'cat-file', '--batch', input=b''.join(o + b'\n' for o in oids)).stdout
    result, at = [], 0
    for oid in oids:
        end = out.index(b'\n', at)
        header = out[at:end].split()
        if len(header) != 3 or header[0] != oid or header[1] != b'blob':
            raise PolicyError(f'ledger blob unreadable: {oid.decode()}')
        size = int(header[2])
        result.append(out[end + 1:end + 1 + size])
        at = end + 1 + size + 1
    return result


def checkers(root, old, new, staged=False):
    """Invoke the existing guards and validate the proposed blobs, not disk edits."""
    for name in ('governance_gate.py', 'check_decision_records.py', 'check_failure_records.py'):
        if not (INSTALL / 'scripts' / name).is_file():
            raise PolicyError(f'required checker is missing: {name}')
    def run(script, args, cwd, env=None):
        p = subprocess.run([sys.executable, str(INSTALL / 'scripts' / script), *args],
                           cwd=cwd, capture_output=True, text=True, env=env)
        if p.returncode:
            raise PolicyError(f'{script}: {p.stdout.strip()} {p.stderr.strip()}')
    if staged:
        run('governance_gate.py', ['--root', str(root)], root)
        run('check_failure_records.py', ['--root', str(root)], root)
    # Existing guards read their form from disk and their index gates (the
    # numeric claim among them) from `git diff --cached`. Commit the two
    # ledgers of the baseline in a private repository and stage the proposed
    # ones, so every guard judges the proposed blobs rather than disk edits.
    # No GIT_* variable may reach it: the hook's own index stays untouched.
    clean = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    def keep_ledger(target):
        if old and git(root, 'ls-tree', '--name-only', old, '--', 'docs/decisions').stdout.strip():
            # The gate skips a repository with no ledger directory, so a
            # proposal deleting the committed ledger keeps one for it to judge.
            (target / 'docs/decisions').mkdir(parents=True, exist_ok=True)
    def holds_failures(tree):
        # ls-tree, not cat-file: the ledger's blobs are read in one batch below.
        return bool(git(root, 'ls-tree', '--name-only', tree, '--', FAILURES).stdout.strip())
    if holds_failures(new) or (old and holds_failures(old)):
        # Trials need the actual historical commits and the mechanism files,
        # rather than the docs-only synthetic history used by legacy ledgers.
        with tempfile.TemporaryDirectory(prefix='repo-policy-failures-') as temp:
            target = Path(temp) / 'checkout'
            clone = subprocess.run(['git', '-c', 'core.hooksPath=/dev/null',
                                    'clone', '--quiet', '--shared', '--no-checkout',
                                    '--', str(root), str(target)], env=clean, capture_output=True)
            if clone.returncode:
                raise PolicyError('cannot create failure validation checkout: ' +
                                  clone.stderr.decode(errors='replace').strip())
            def private(*args):
                p = subprocess.run(['git', '-C', str(target), '-c', 'core.hooksPath=/dev/null', *args],
                                   env=clean, capture_output=True)
                if p.returncode:
                    raise PolicyError(p.stderr.decode(errors='replace').strip())
            if old:
                private('checkout', '--quiet', '--detach', old)
            else:
                # A root commit has an empty baseline: an unborn HEAD, not the
                # source repository's default branch the clone points at.
                unborn = 'refs/heads/repo-policy-empty-baseline'
                private('update-ref', '-d', unborn)
                private('symbolic-ref', 'HEAD', unborn)
            private('read-tree', '--reset', '-u', new)
            keep_ledger(target)
            run('governance_gate.py', ['--root', str(target)], target, clean)
            run('check_failure_records.py', ['--root', str(target)], target, clean)
        return
    with tempfile.TemporaryDirectory(prefix='repo-policy-') as temp:
        target = Path(temp)
        def private(*args):
            p = subprocess.run(['git', '-C', str(target), '-c', 'core.hooksPath=/dev/null',
                                '-c', 'user.name=repo-policy', '-c', 'user.email=repo-policy@invalid',
                                '-c', 'commit.gpgsign=false', *args],
                               capture_output=True, env=clean)
            if p.returncode:
                raise PolicyError(f"private ledger git {' '.join(args)}: {p.stderr.decode(errors='replace').strip()}")
        def materialise(tree):
            shutil.rmtree(target / 'docs', ignore_errors=True)
            listing = git(root, 'ls-tree', '-r', '-z', tree, '--', 'docs/decisions', 'docs/failures').stdout
            entries = []
            for entry in listing.split(b'\0'):
                if not entry:
                    continue
                meta, raw_path = entry.split(b'\t', 1)
                mode, kind, oid = meta.split()
                if kind != b'blob' or mode not in (b'100644', b'100755'):
                    raise PolicyError('ledger entry must be a regular blob')
                entries.append((raw_path, oid))
            # One batch reader for the whole ledger: a process per file cost
            # about 3000 spawns and 40 s per judged range.
            for (raw_path, _), data in zip(entries, blobs(root, [oid for _, oid in entries])):
                path = target / os.fsdecode(raw_path)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            private('add', '-A')
        private('init', '-q')
        if old:
            materialise(old)
        private('commit', '-q', '--allow-empty', '-m', 'baseline')
        materialise(new)
        keep_ledger(target)
        run('governance_gate.py', ['--root', str(target)], target, clean)
        run('check_failure_records.py', ['--root', str(target)], target, clean)


def evaluate(root, old, new, config, message=None, direct=False, staged=False, guards=True):
    changed = integrity(root, old, new)
    if guards:
        checkers(root, old, new, staged)
    if direct and message is not None:
        existing = [p for p in changed if p and failure_md(p) and old and blob(root, old, p) is not None]
        authorize(config, changed, message, existing)


def evaluate_range(root, config, commits, direct):
    """Judge introduced first-parent commits; the external guards run once.

    Each commit keeps its own record integrity and Owner-words check. The
    subprocess guards judge the range's net change from its base to its tip,
    once, instead of once per commit (owner, 2026-11-06).
    """
    base = None
    for index, commit in enumerate(commits):
        parents = value(root, 'rev-list', '--parents', '-n', '1', commit).split()[1:]
        if index == 0:
            base = parents[0] if parents else None
        evaluate(root, parents[0] if parents else None, commit, config,
                 value(root, 'show', '-s', '--format=%B', commit), direct=direct(parents), guards=False)
    if commits:
        checkers(root, base, commits[-1])


def staged(root, config, message=None):
    proposed = value(root, 'write-tree')
    old = value(root, 'rev-parse', 'HEAD') if git(root, 'rev-parse', '--verify', 'HEAD', check=False).returncode == 0 else None
    if blob(root, proposed, CONFIG) is None:
        # Only a checkout whose parent also predates the setting may omit it.
        if old is None or blob(root, old, CONFIG) is not None:
            raise PolicyError(f'enabled repository requires staged {CONFIG}')
    else:
        parse_config(blob(root, proposed, CONFIG))
    branch = git(root, 'symbolic-ref', '--quiet', '--short', 'HEAD', check=False).stdout.decode().strip()
    if old is not None and amending():
        # The amended commit replaces HEAD, so its parent is the baseline.
        old = git(root, 'rev-parse', '--verify', '--quiet', 'HEAD^1', check=False).stdout.decode().strip() or None
    evaluate(root, old, proposed, config, message, branch == config['main_branch'], staged=True)


def argv(pid):
    """The exact argument vector of `pid`, or None where it cannot be read.

    `ps` joins arguments with spaces, so a message word would read as a flag.
    """
    proc = Path(f'/proc/{pid}/cmdline')
    if proc.exists():
        try:
            return [a.decode(errors='replace') for a in proc.read_bytes().split(b'\0')[:-1]]
        except OSError:
            return None
    if sys.platform != 'darwin':
        return None
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    size = ctypes.c_size_t(1 << 20)
    buf = ctypes.create_string_buffer(size.value)
    mib = (ctypes.c_int * 3)(1, 49, pid)  # CTL_KERN, KERN_PROCARGS2
    if libc.sysctl(mib, 3, buf, ctypes.byref(size), None, 0) != 0 or size.value < 4:
        return None
    raw = buf.raw[:size.value]
    count = int.from_bytes(raw[:4], sys.byteorder)
    rest = raw[4:]
    rest = rest[rest.index(b'\0'):].lstrip(b'\0')  # executable path and padding
    parts = rest.split(b'\0')
    if len(parts) < count:
        return None
    return [a.decode(errors='replace') for a in parts[:count]]


# `git commit` options whose value is the next argument when not attached.
COMMIT_VALUE_SHORT = set('mFCct')
COMMIT_VALUE_LONG = {'--message', '--file', '--reuse-message', '--reedit-message', '--template',
                     '--author', '--date', '--cleanup', '--fixup', '--squash', '--trailer',
                     '--pathspec-from-file'}


def amend_flag(args):
    """Whether a `git ...` argument vector runs `commit` with `--amend`."""
    i = 1
    while i < len(args) and args[i].startswith('-'):
        i += 2 if args[i] in ('-c', '-C') else 1  # global options before the command
    if i >= len(args) or args[i] != 'commit':
        return False
    rest = iter(args[i + 1:])
    for a in rest:
        if a == '--':
            return False
        if a.startswith('--'):
            name = a.split('=', 1)[0]
            # Git accepts any unambiguous prefix of a long option.
            if '=' not in a and len(a) > 4 and '--amend'.startswith(a):
                return True
            if '=' not in a and any(o.startswith(name) for o in COMMIT_VALUE_LONG) and len(name) > 4:
                next(rest, None)
        elif a.startswith('-') and len(a) > 1:
            for j, c in enumerate(a[1:], 1):
                if c in 'Su':  # optional values attach only
                    break
                if c in COMMIT_VALUE_SHORT:
                    if j == len(a) - 1:
                        next(rest, None)
                    break
    return False


def amending():
    """Whether the `git commit` running this hook was given `--amend`.

    Git tells pre-commit/commit-msg nothing of it, so read the invoking
    command line. Unknown means an ordinary commit, judged against HEAD.
    """
    pid = os.getppid()
    for _ in range(8):  # hook dispatchers sit between git and this process
        p = subprocess.run(['ps', '-o', 'ppid=', '-p', str(pid)], capture_output=True, text=True)
        args = argv(pid)
        if p.returncode or not p.stdout.strip() or not args:
            return False
        if Path(args[0]).name == 'git' and 'commit' in args:
            return amend_flag(args)
        pid = int(p.stdout.split()[0])
    return False


def common_dir(root):
    return Path(value(root, 'rev-parse', '--path-format=absolute', '--git-common-dir'))


def attested(root, commit, old):
    # Persistent evidence written by the successful legacy landing route;
    # a merge subject or a lane branch name alone is not an attestation.
    path = common_dir(root) / 'agent-harness-integrations' / f'{commit}.json'
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return False
    return (data.get('commit') == commit and data.get('main') == old
            and data.get('tree') == value(root, 'rev-parse', f'{commit}^{{tree}}')
            and data.get('head') == value(root, 'rev-parse', f'{commit}^2'))


def configured_remote(root, config, remote, url=None):
    """Git hands pre-push a remote name, or the URL twice; aliases count too."""
    if remote == config['remote']:
        return True
    known = set()
    for extra in ((), ('--push',)):
        known.update(git(root, 'remote', 'get-url', '--all', *extra, config['remote'],
                         check=False).stdout.decode().split())
    repository = re.escape(config['repository'])
    return any(u in known or re.search(rf'github\.com[:/]{repository}(?:\.git)?/?$', u, re.I)
               for u in (remote, url) if u)


def confirmed(root):
    """Whether the owner's Phase 0 publication was read back (confirm-publication)."""
    return bool(git(root, 'config', '--local', '--get', 'agent-harness.publicationBase',
                    check=False).stdout.strip())


def pending(root, config):
    """Whether this checkout is still before the owner's Phase 0 publication.

    It is when it has fetched nothing from the configured remote, or when the
    owner declared the replacement of history the remote already holds
    (begin-publication). A clone of the published repository is neither, a
    single-branch or pruned one included: it tracks some remote ref.
    """
    if confirmed(root):
        return False
    tracked = value(root, 'for-each-ref', '--count=1', '--format=%(refname)',
                    f"refs/remotes/{config['remote']}/")
    return (not tracked
            or bool(git(root, 'config', '--local', '--get', 'agent-harness.publicationPending',
                        check=False).stdout.strip()))


def push_updates(root, config, text, remote, url=None):
    # Only before the owner's initial publication or history replacement is
    # confirmed, and only in a checkout still before it, may that push create
    # or replace remote main (spec item 8). A fresh clone of the published
    # repository has the routine restrictions from the start.
    routine = not pending(root, config)
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 4:
            raise PolicyError('invalid pre-push input')
        local_ref, new, target, old = parts
        if (target != 'refs/heads/' + config['main_branch']
                or not configured_remote(root, config, remote, url)):
            continue
        if new == ZERO:
            raise PolicyError('remote main deletion is refused')
        if not routine:
            # Only the creation or replacement itself is deferred: a
            # fast-forward before confirmation is judged like any other.
            if (old == ZERO or git(root, 'cat-file', '-e', f'{old}^{{commit}}', check=False).returncode
                    or git(root, 'merge-base', '--is-ancestor', old, new, check=False).returncode):
                continue
        if old == ZERO:
            raise PolicyError('initial publication belongs to the owner Phase 0 migration')
        git(root, 'cat-file', '-e', f'{old}^{{commit}}')
        if git(root, 'merge-base', '--is-ancestor', old, new, check=False).returncode:
            raise PolicyError('remote main update must be fast-forward (history rewind/force replacement refused)')
        commits = value(root, 'rev-list', '--first-parent', '--reverse', f'{old}..{new}').splitlines()
        for commit in commits:
            parents = value(root, 'rev-list', '--parents', '-n', '1', commit).split()[1:]
            if not parents:
                raise PolicyError('new root on main is refused')
            if len(parents) > 1 and not attested(root, commit, parents[0]):
                raise PolicyError(f'unauthenticated local merge on main: {commit}')
        evaluate_range(root, config, commits, lambda parents: len(parents) == 1)


def private_home_hits(root, pairs, messages):
    """The owner's home path is a finding even on scanner-suppressed lines."""
    needle = os.fsencode(Path.home())
    oids = sorted({entry.split(b'\t', 1)[0].split()[2] for entry in pairs})
    output = git(root, 'cat-file', '--batch', input=b'\n'.join(oids) + b'\n').stdout if oids else b''
    hits, offset = set(), 0
    for oid in oids:
        end = output.index(b'\n', offset)
        header = output[offset:end].split()
        if len(header) != 3 or header[0] != oid or header[1] != b'blob':
            raise PolicyError('publication blob enumeration failed')
        size = int(header[2])
        content = output[end + 1:end + 1 + size]
        if needle in content:
            hits.add(oid)
        offset = end + size + 2
    for entry in sorted(pairs):
        meta, path = entry.split(b'\t', 1)
        if meta.split()[2] in hits:
            print(f'publication: private-home finding: {os.fsdecode(path)} (blob {meta.split()[2].decode()})',
                  file=sys.stderr)
    if needle in messages:
        print('publication: private-home finding in commit metadata', file=sys.stderr)
    return bool(hits) or needle in messages


def publication_scan(root, refs):
    """Scan the published blobs, every path alias, messages and identities.

    Use the existing leak scanner's blob interface. The initial scan reads
    everything reachable; once Phase 0 is confirmed, history the configured
    remote already holds is subtracted (d-ah-20261108-052025, owner 2026-11-08
    「全履歴とはしない。」), and the identities it holds are dropped.
    """
    scanner = INSTALL / 'skills/leak-check/leak_scan.sh'
    if not scanner.is_file() or not refs:
        raise PolicyError('publication scan needs refs and an installed leak scanner')
    commits = value(root, 'rev-list', *refs).splitlines()
    # Only after Phase 0: the initial scan judges everything it publishes.
    config = settings(root) if confirmed(root) else None
    held = [f"--remotes={config['remote']}"] if config else []
    unpublished = [*refs, '--not', *held] if held else list(refs)
    with tempfile.TemporaryDirectory(prefix='publication-scan-') as temporary:
        temp = Path(temporary)
        pairs = set()
        raw = git(root, 'log', '-m', '--root', '--raw', '-z', '--no-renames',
                  '--no-abbrev', '--format=', *unpublished).stdout.split(b'\0')
        for index, field in enumerate(raw[:-1]):
            if field.lstrip(b'\n').startswith(b':'):
                meta = field.lstrip(b'\n')[1:].split()
                if len(meta) >= 4 and meta[1] in (b'100644', b'100755', b'120000'):
                    pairs.add(meta[1] + b' blob ' + meta[3] + b'\t' + raw[index + 1])
        listing = temp / 'records'
        messages = temp / 'commit-messages.txt'
        # As skills/leak-check/hooks/pre-push does, drop the pusher's exact
        # identity: Git writes it into every commit, so scanning it would block
        # every push from that machine, while any other identity is still scanned.
        name, email = (git(root, 'config', key, check=False).stdout.decode().strip()
                       for key in ('user.name', 'user.email'))
        def people(*revs):
            return set(git(root, 'log', '--format=%an <%ae>%n%cn <%ce>', *revs).stdout.decode(
                errors='surrogateescape').splitlines())
        # Its baseid filter also drops identities the remote already holds.
        identities = sorted(people(*unpublished) - {f'{name} <{email}>'} - (people(*held) if held else set()))
        messages.write_bytes(git(root, 'log', '--format=%H%n%B', *unpublished).stdout
                             + ''.join(f'{i}\n' for i in identities).encode(errors='surrogateescape'))
        private_home = private_home_hits(root, pairs, messages.read_bytes())
        listing.write_bytes(b'\0'.join(sorted(pairs)) + b'\0' + os.fsencode(messages) + b'\0')
        result = subprocess.run(['sh', str(scanner), '--records-from', str(listing)], cwd=root)
        if result.returncode or private_home:
            raise PolicyError(f'publication history leak scan failed (scanner exit {result.returncode}, private-home={private_home})')
    return commits


def wiring(root):
    problems, resolved = [], []
    output = git(root, 'worktree', 'list', '--porcelain', '-z').stdout.decode()
    # Records are separated by an empty field. A prunable registration has no
    # checkout left to commit from, so it has no hook to resolve.
    for record in output.split('\0\0'):
        fields = record.split('\0')
        if not fields[0].startswith('worktree ') or any(f.startswith('prunable') for f in fields):
            continue
        tree = Path(fields[0][len('worktree '):])
        for hook in HOOKS:
            result = git(tree, 'rev-parse', '--path-format=absolute', '--git-path', 'hooks/' + hook)
            path = Path(result.stdout.decode().strip())
            resolved.append((str(tree), hook, str(path)))
            if not path.is_file() or not os.access(path, os.X_OK):
                problems.append(f'{tree}: missing executable {hook}: {path}')
            elif 'repo_policy.py' not in path.read_text():
                problems.append(f'{tree}: {hook} does not invoke repo_policy.py: {path}')
    if problems:
        raise PolicyError('; '.join(problems))
    return resolved


def install(root):
    config = settings(root, required=True)
    if value(root, 'symbolic-ref', '--short', 'HEAD') != config['main_branch']:
        raise PolicyError('install the shared hooks from configured main')
    if not confirmed(root):
        raise PolicyError('finish owner Phase 0 publication and confirm-publication before installing routine push restrictions')
    git(root, 'config', '--local', 'agent-harness.installRoot', str(INSTALL))
    git(root, 'config', '--local', 'agent-harness.mainBranch', config['main_branch'])
    git(root, 'config', '--local', 'core.hooksPath', str(INSTALL / 'scripts/git-hooks'))
    return wiring(root)


def introduced(root, config, old, new, ref):
    """Whether a local ref update makes a new commit rather than moving to one.

    A reset or rewind to the ref's own history, fetched remote history, or
    another branch created at an existing commit makes no new direct commit.
    Main still judges a commit taken from any other branch, including a lane
    already pushed for its PR; only the configured remote main holds main's
    history.
    """
    return bool(value(root, 'rev-list', '-n', '1', new, '--not', *held(root, config, old, ref)))


def held(root, config, old, ref):
    if ref == 'refs/heads/' + config['main_branch']:
        remote = f"refs/remotes/{config['remote']}/{config['main_branch']}"
        exists = not git(root, 'rev-parse', '-q', '--verify', remote + '^{commit}', check=False).returncode
        return ([remote] if exists else []) + ([old] if old != ZERO else [])
    return ['--all']


def hook(root, event, arguments):
    if event == 'reference-transaction':
        updates = sys.stdin.read()
        # Fetching remote PR history creates remote-tracking refs. It is not
        # a local commit or local-main push and needs no direct-main trailer.
        local = [line.split() for line in updates.splitlines()
                 if len(line.split()) == 3 and line.split()[2].startswith('refs/heads/')
                 and line.split()[1] != ZERO]
        if not local:
            return
        config = settings(root)
        if config:
            for line in updates.splitlines():
                fields = line.split()
                if len(fields) != 3:
                    raise PolicyError('invalid reference transaction')
                old, new, ref = fields
                if not ref.startswith('refs/heads/') or new == ZERO or not introduced(root, config, old, new, ref):
                    continue
                if (ref == 'refs/heads/' + config['main_branch'] and old != ZERO and pending(root, config)
                        and git(root, 'merge-base', '--is-ancestor', old, new, check=False).returncode):
                    # The owner's Phase 0 history rewrite replaces main's
                    # existing commits rather than adding direct ones; like its
                    # push, it is deferred until confirm-publication (item 8).
                    continue
                # A fast-forward to a local-only branch introduces each of its
                # first-parent commits, not just the tip.
                main = ref == 'refs/heads/' + config['main_branch']
                evaluate_range(root, config,
                               value(root, 'rev-list', '--first-parent', '--reverse', new,
                                     '--not', *held(root, config, old, ref)).splitlines(),
                               lambda parents: main and len(parents) < 2)
        if (Path(root) / 'contracts/lanes.jsonl').is_file():
            checker = INSTALL / 'harness/farm/hookcheck.py'
            if not checker.is_file():
                raise PolicyError('required integration hookcheck.py missing')
            p = subprocess.run([sys.executable, str(checker), '--transaction', str(root)],
                               input=updates, text=True, cwd=root)
            if p.returncode:
                raise PolicyError('integration reference check failed')
        return
    config = settings(root)
    if event == 'pre-commit':
        leak = INSTALL / 'skills/leak-check/hooks/pre-commit'
        if not leak.is_file():
            raise PolicyError('required leak pre-commit hook missing')
        if subprocess.run(['sh', str(leak)], cwd=root).returncode:
            raise PolicyError('leak pre-commit failed')
    if config:
        if event in ('pre-commit', 'commit-msg'):
            message = Path(arguments[0]).read_text() if event == 'commit-msg' else None
            staged(root, config, message)
        elif event == 'pre-push':
            updates = sys.stdin.read()
            push_updates(root, config, updates, *arguments[:2])
            refs = [l.split()[1] for l in updates.splitlines() if l.strip() and l.split()[1] != ZERO]
            if refs:
                publication_scan(root, refs)
    else:
        # The global dispatcher continues to protect unconfigured repositories:
        # the decision guard runs once per commit, and only where a ledger is.
        if event == 'pre-commit' and any((Path(root) / d).is_dir() for d in LEDGER_DIRS):
            guard = INSTALL / 'scripts/governance_gate.py'
            if subprocess.run([sys.executable, str(guard), '--root', str(root)], cwd=root).returncode:
                raise PolicyError('governance check failed')
        elif event == 'pre-push':
            leak = INSTALL / 'skills/leak-check/hooks/pre-push'
            if not leak.is_file() or subprocess.run(['sh', str(leak), *arguments], cwd=root).returncode:
                raise PolicyError('leak pre-push failed')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('action', choices=['pre-commit', 'commit-msg', 'pre-push', 'reference-transaction', 'check',
                                          'install', 'hooks', 'scan-publication', 'begin-publication',
                                          'confirm-publication'])
    parser.add_argument('arguments', nargs='*')
    args = parser.parse_args(argv)
    try:
        if args.action == 'reference-transaction' and os.environ.get('GIT_DIR'):
            # git clone runs this hook from the caller's directory with GIT_DIR
            # naming the new repository. Judge the repository whose refs move,
            # not one the caller happens to stand in: a clone made inside this
            # checkout would otherwise judge its unpushed main history.
            own = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                                 cwd=args.root, capture_output=True)
            here = git(args.root, 'rev-parse', '--path-format=absolute', '--git-common-dir', check=False)
            if own.returncode == 0 and (here.returncode or here.stdout.strip() != own.stdout.strip()):
                common = Path(own.stdout.decode().strip())
                if common.name != '.git':
                    return 0  # a bare repository, as below
                args.root = common.parent
        if (args.action in HOOKS and
                git(args.root, 'rev-parse', '--is-inside-work-tree', check=False).stdout.strip() != b'true'):
            # Bare repositories (a push target, a bare clone) have no checkout
            # under this policy; a hook that misfires there breaks every git
            # operation on the machine. Their outgoing history still passes the
            # machine-wide leak gate.
            if args.action == 'pre-push':
                leak = INSTALL / 'skills/leak-check/hooks/pre-push'
                if not leak.is_file() or subprocess.run(['sh', str(leak), *args.arguments]).returncode:
                    raise PolicyError('leak pre-push failed')
            return 0
        root = Path(value(args.root, 'rev-parse', '--show-toplevel'))
        if args.action == 'check':
            config = settings(root)
            if config:
                staged(root, config)
        elif args.action in ('install', 'hooks'):
            print(json.dumps(install(root) if args.action == 'install' else wiring(root), indent=2))
        elif args.action == 'begin-publication':
            # The owner declares Phase 0 in the checkout that performs it;
            # no ongoing exception survives confirmation.
            settings(root, required=True)
            if confirmed(root):
                raise PolicyError('Phase 0 is already confirmed; remote main restrictions stay on')
            git(root, 'config', '--local', 'agent-harness.publicationPending', 'true')
        elif args.action in ('scan-publication', 'confirm-publication'):
            config = settings(root, required=True)
            publication_scan(root, args.arguments)
            if args.action == 'confirm-publication':
                if not args.arguments:
                    raise PolicyError('name every ref initially published')
                # Read back the owner's publication: no push or history edit.
                for ref in args.arguments:
                    tip = value(root, 'rev-parse', ref)
                    advertised = value(root, 'ls-remote', '--exit-code', config['remote'], ref).split()
                    if not advertised or advertised[0] != tip:
                        raise PolicyError(f'published ref differs from scanned ref: {ref}')
                main = 'refs/heads/' + config['main_branch']
                if main not in args.arguments:
                    raise PolicyError('published refs must include configured main')
                git(root, 'config', '--local', 'agent-harness.publicationBase', value(root, 'rev-parse', main))
                git(root, 'config', '--local', '--unset-all', 'agent-harness.publicationPending', check=False)
                print('Phase 0 confirmed. Historical f8481bbe ancestry criterion no longer applies after rewrite.')
        else:
            hook(root, args.action, args.arguments)
        return 0
    except (PolicyError, OSError, subprocess.SubprocessError, IndexError) as e:
        print(f'repo-policy: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
