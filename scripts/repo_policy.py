#!/usr/bin/env python3
"""Repository commit/PR policy, shared by both hook sets and integration.

Local Git protects main with the checked base, source and merge commit of its
local PR. Hosted settings follow the configured remote's main and guard
outgoing publication.

Install with `python3 scripts/repo_policy.py install`. This sets an absolute
common hooksPath and verifies every registered worktree (including old lanes).
`hooks` only observes wiring. `scan-publication REF...`, `confirm-publication`
and the pre-push scan judge by one rule, confirmed or not: they scan the commits
reachable from the named refs and from no ref of the configured remote, with
their blobs (deleted ones included) and messages, and drop the identities the
remote's refs already hold; the owner's home path stays a finding. A checkout
with no ref of that remote scans everything reachable.
`begin-publication` lets the checkout performing the owner's Phase 0 replace
history its remote already holds until `confirm-publication REF...` reads it
back. No hook can constrain a
caller who deliberately disables it, nor changes made directly on the server.

The pre-commit refuses a commit whose index adds a path that the common block
of this install, `harness/global/gitignore.common`, matches, and names those
paths; the repository's own `.gitignore` is not read, and no repository can
declare an exception. A modified or deleted tracked path passes, and a commit
that adds no path does not read the block (docs/specs/new-repo-shape.md
item 1).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

INSTALL = Path(__file__).resolve().parents[1]
CONFIG = '.agent-harness.json'
ZERO = '0' * 40
HOOKS = ('pre-commit', 'post-commit', 'pre-push', 'reference-transaction')
LOCAL_PRS = 'agent-harness-local-prs'
COMMON_IGNORE = INSTALL / 'harness/global/gitignore.common'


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


# The hosting services a setting may name: the host of a remote URL that is
# the configured repository, and what `repository` names there.
SERVICES = {'github': ('github.com', 'owner/name'),
            'bitbucket': ('ssh.bitbucket.org', 'workspace/repo_slug')}


def repository_url(service, url):
    """The `repository` a remote URL names on `service`, or None.

    GitHub: `github.com[:/]owner/name`. Bitbucket: only the SSH form
    `git@ssh.bitbucket.org:workspace/repo_slug`. Either may end in `.git`.
    """
    pattern = {'github': r'github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$',
               'bitbucket': r'^git@ssh\.bitbucket\.org:([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?$'}
    found = re.search(pattern[service], url or '', re.I)
    return found.group(1) if found else None


def names_repository(config, url):
    """Whether a remote URL is the configured repository on the configured service."""
    found = repository_url(config['service'], url)
    return found is not None and found.lower() == config['repository'].lower()


def parse_config(raw):
    try:
        c = json.loads(raw)
    except (ValueError, TypeError, UnicodeError) as e:
        raise PolicyError(f'invalid {CONFIG}: {e}') from e
    if not isinstance(c, dict):
        raise PolicyError(f'{CONFIG} must be an object')
    for key in ('service', 'main_branch'):
        if not isinstance(c.get(key), str) or not c[key].strip():
            raise PolicyError(f'{CONFIG}: missing {key}')
    c.setdefault('landing_mode', 'pr')
    if c['landing_mode'] != 'pr':
        raise PolicyError('only pr landing mode is supported')
    if c['service'] == 'local':
        if c['main_branch'] != 'main' or 'remote' in c or 'repository' in c:
            raise PolicyError('local hosting requires main and has no remote or hosted repository')
        return c
    if c['service'] not in SERVICES:
        raise PolicyError(f"unsupported hosting service: {c['service']}")
    for key in ('repository', 'remote'):
        if not isinstance(c.get(key), str) or not c[key].strip():
            raise PolicyError(f'{CONFIG}: missing {key}')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', c['repository']):
        raise PolicyError('repository must be ' + SERVICES[c['service']][1])
    if (c['remote'].startswith('-') or not re.fullmatch(r'[A-Za-z0-9_.-]+', c['remote'])
            or c['main_branch'].startswith('-') or '..' in c['main_branch']
            or not re.fullmatch(r'[A-Za-z0-9_./-]+', c['main_branch'])):
        raise PolicyError('invalid remote or main branch')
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


def main_ref(root):
    """The configured main branch's ref."""
    return 'refs/heads/' + settings(root, required=True)['main_branch']


def selected_main_ref(config):
    """The local or remote-tracking ref used to judge against main."""
    branch = config['main_branch']
    if config['service'] == 'local':
        return f'refs/heads/{branch}'
    return f"refs/remotes/{config['remote']}/{branch}"


def selected_main(root, config):
    """Resolve main to a commit, refreshing the configured hosted ref first."""
    ref = selected_main_ref(config)
    if config['service'] != 'local':
        git(root, 'fetch', '--no-tags', config['remote'],
            f"+refs/heads/{config['main_branch']}:{ref}")
    return value(root, 'rev-parse', '--verify', f'{ref}^{{commit}}')


def common_dir(root):
    return Path(value(root, 'rev-parse', '--path-format=absolute', '--git-common-dir'))


def configured_remote(root, config, remote, url=None):
    """Git hands pre-push a remote name, or the URL twice; aliases count too."""
    if remote == config['remote']:
        return True
    known = set()
    for extra in ((), ('--push',)):
        known.update(git(root, 'remote', 'get-url', '--all', *extra, config['remote'],
                         check=False).stdout.decode().split())
    return any(u in known or names_repository(config, u) for u in (remote, url) if u)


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
        _, new, target, old = parts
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
            if not value(root, 'rev-list', '--parents', '-n', '1', commit).split()[1:]:
                raise PolicyError('new root on main is refused')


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

    Use the existing leak scanner's blob interface. Whether or not Phase 0 is
    confirmed, only the commits reachable from `refs` and from no ref of the
    configured remote (`--remotes=REMOTE`) are scanned, with their blobs
    (files deleted in those commits included) and messages, and the
    identities the remote's refs already hold are dropped (owner 2026-11-13,
    narrowing d-ah-20261108-052025). The owner's home path stays a finding.
    A checkout with no ref of the configured remote scans everything reachable.
    """
    scanner = INSTALL / 'harness/leak-check/leak_scan.sh'
    if not scanner.is_file() or not refs:
        raise PolicyError('publication scan needs refs and an installed leak scanner')
    commits = value(root, 'rev-list', *refs).splitlines()
    # History the configured remote already holds is not published again.
    held = [f"--remotes={settings(root, required=True)['remote']}"]
    unpublished = [*refs, '--not', *held]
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
        # As harness/leak-check/hooks/pre-push does, drop the pusher's exact
        # identity: Git writes it into every commit, so scanning it would block
        # every push from that machine, while any other identity is still scanned.
        name, email = (git(root, 'config', key, check=False).stdout.decode().strip()
                       for key in ('user.name', 'user.email'))
        def people(*revs):
            return set(git(root, 'log', '--format=%an <%ae>%n%cn <%ce>', *revs).stdout.decode(
                errors='surrogateescape').splitlines())
        # Its baseid filter also drops identities the remote already holds.
        identities = sorted(people(*unpublished) - {f'{name} <{email}>'} - people(*held))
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
    if config['service'] != 'local' and not confirmed(root):
        raise PolicyError('finish owner Phase 0 publication and confirm-publication before installing routine push restrictions')
    git(root, 'config', '--local', 'agent-harness.installRoot', str(INSTALL))
    git(root, 'config', '--local', 'agent-harness.mainBranch', config['main_branch'])
    git(root, 'config', '--local', 'core.hooksPath', str(INSTALL / 'scripts/git-hooks'))
    return wiring(root)


def pruned(root, ref, current):
    """Whether this deletion is `git pack-refs` removing the loose copy of a ref
    it has just packed at the same value.

    The pruning runs after the packed-refs file is committed and unlocked, and
    skips the packed-refs transaction; a real deletion of a packed ref locks
    packed-refs first, so the lock is there while it is judged.
    """
    common = common_dir(root)
    if (common / 'packed-refs.lock').exists() or not (common / 'packed-refs').is_file():
        return False
    for line in (common / 'packed-refs').read_text(errors='replace').splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1] == ref:
            return fields[0] == current
    return False


def local_main_move(root, current, new):
    """Accept the initial setup or the exact merge stored for a local PR."""
    parents = value(root, 'show', '-s', '--format=%P', new).split()
    if current is None:
        initial = git(root, 'config', '--get', 'agent-harness.initialSetup', check=False)
        raw = blob(root, new, CONFIG)
        if initial.stdout.strip() == b'true' and not parents and raw is not None:
            return parse_config(raw)['service'] == 'local'
        return False
    number = git(root, 'config', '--get', 'agent-harness.localPR', check=False).stdout.strip()
    if not number.isdigit():
        return False
    path = common_dir(root) / LOCAL_PRS / (number.decode() + '.json')
    if not path.is_file():
        return False
    pr = json.loads(path.read_text(encoding='utf-8'))
    return (pr['state'] == 'open' and pr['destination_branch'] == 'main'
            and pr['base_commit'] == current and pr['merge_commit'] == new
            and pr.get('checked_merge') == new
            and parents == [current, pr['source_commit']])


def main_moves(root, config, text):
    """Allow a checked local PR merge or a fast-forward to hosted main.

    Judged in the `prepared` state, after git has locked the refs. The current
    value is read here rather than taken from the old value git passes, which is
    all zeroes for `git update-ref` without an old value, `git branch -f` and a
    creation alike (githooks). `git pack-refs` (and so `git gc`) runs this hook
    for the removal of main's loose copy once it is packed at the same value;
    main is not deleted there, so that removal is not judged.
    """
    main = 'refs/heads/' + config['main_branch']
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 3:
            raise PolicyError('invalid reference transaction')
        old, new, ref = fields
        if ref != main:
            continue
        found = git(root, 'rev-parse', '-q', '--verify', main + '^{commit}', check=False)
        current = found.stdout.decode().strip() if found.returncode == 0 else None
        if new == ZERO:
            if current is not None and old == current and pruned(root, main, current):
                continue
            raise PolicyError(f"deleting local {config['main_branch']} is refused")
        if config['service'] == 'local':
            if local_main_move(root, current, new):
                continue
            raise PolicyError('local main moves only through setup or a checked local PR merge')
        remote = selected_main_ref(config)
        tip = git(root, 'rev-parse', '-q', '--verify', remote + '^{commit}', check=False)
        upstream = tip.stdout.decode().strip() if tip.returncode == 0 else None
        if (upstream is not None
                and (current is None or not git(root, 'merge-base', '--is-ancestor', current, new,
                                                check=False).returncode)
                and not git(root, 'merge-base', '--is-ancestor', new, upstream, check=False).returncode):
            continue
        raise PolicyError(
            f"local {config['main_branch']} moves only by a fast-forward to {remote}; "
            f"this update of {config['main_branch']} is refused (commit on a branch and open a PR)")


def ignored_additions(root):
    """The paths the index adds that the install's common block matches."""
    added = git(root, 'diff', '-z', '--cached', '--name-only', '--no-renames',
                '--diff-filter=A').stdout.split(b'\0')
    added = [path for path in added if path]
    if not added:
        return []
    if not COMMON_IGNORE.is_file():
        raise PolicyError('required common ignore block missing')
    matched = set(git(root, 'ls-files', '-z', '--cached', '--ignored',
                      f'--exclude-from={COMMON_IGNORE}').stdout.split(b'\0'))
    return [os.fsdecode(path) for path in added if path in matched]


def hook(root, event, arguments):
    if event == 'reference-transaction':
        # The shell wrapper passes only the `prepared` state; the others are
        # not judged, since git ignores their exit status.
        updates = sys.stdin.read()
        if (arguments[:1] == ['prepared']
                and any(len(l.split()) == 3 and l.split()[2].startswith('refs/heads/')
                        for l in updates.splitlines())):
            config = settings(root)
            if config:
                main_moves(root, config, updates)
        return
    config = settings(root)
    if event == 'pre-commit':
        refused = ignored_additions(root)
        if refused:
            raise PolicyError(f'commit adds paths the common ignore block ({COMMON_IGNORE}) '
                              f"matches: {', '.join(refused)}")
        leak = INSTALL / 'harness/leak-check/hooks/pre-commit'
        if not leak.is_file():
            raise PolicyError('required leak pre-commit hook missing')
        if subprocess.run(['sh', str(leak)], cwd=root).returncode:
            raise PolicyError('leak pre-commit failed')
    if event == 'post-commit':
        # Stages again the files the leak pre-commit relativized, which a
        # pathspec commit leaves unstaged in the index kept for the next commit.
        leak = INSTALL / 'harness/leak-check/hooks/post-commit'
        if not leak.is_file():
            raise PolicyError('required leak post-commit hook missing')
        if subprocess.run(['sh', str(leak)], cwd=root).returncode:
            raise PolicyError('leak post-commit failed')
    if event == 'pre-push':
        if config:
            if config['service'] == 'local':
                raise PolicyError('local hosting has no publication remote')
            updates = sys.stdin.read()
            push_updates(root, config, updates, *arguments[:2])
            refs = [l.split()[1] for l in updates.splitlines() if l.strip() and l.split()[1] != ZERO]
            if refs:
                publication_scan(root, refs)
        else:
            leak = INSTALL / 'harness/leak-check/hooks/pre-push'
            if not leak.is_file() or subprocess.run(['sh', str(leak), *arguments], cwd=root).returncode:
                raise PolicyError('leak pre-push failed')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('action', choices=['pre-commit', 'post-commit', 'pre-push', 'reference-transaction', 'install', 'hooks', 'scan-publication', 'begin-publication',
                                          'confirm-publication'])
    parser.add_argument('arguments', nargs='*')
    args = parser.parse_args(argv)
    try:
        if args.action == 'reference-transaction' and os.environ.get('GIT_DIR'):
            # git clone runs this hook from the caller's directory with GIT_DIR
            # naming the new repository. Judge the repository whose refs move,
            # not one the caller happens to stand in.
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
                leak = INSTALL / 'harness/leak-check/hooks/pre-push'
                if not leak.is_file() or subprocess.run(['sh', str(leak), *args.arguments]).returncode:
                    raise PolicyError('leak pre-push failed')
            return 0
        root = Path(value(args.root, 'rev-parse', '--show-toplevel'))
        if args.action in ('install', 'hooks'):
            print(json.dumps(install(root) if args.action == 'install' else wiring(root), indent=2))
        elif args.action == 'begin-publication':
            # The owner declares Phase 0 in the checkout that performs it;
            # no ongoing exception survives confirmation.
            if settings(root, required=True)['service'] == 'local':
                raise PolicyError('local hosting has no initial publication')
            if confirmed(root):
                raise PolicyError('Phase 0 is already confirmed; remote main restrictions stay on')
            git(root, 'config', '--local', 'agent-harness.publicationPending', 'true')
        elif args.action in ('scan-publication', 'confirm-publication'):
            config = settings(root, required=True)
            if config['service'] == 'local':
                raise PolicyError('local hosting has no publication remote')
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
    except (ValueError, OSError, subprocess.SubprocessError, IndexError, KeyError) as e:
        print(f'repo-policy: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
