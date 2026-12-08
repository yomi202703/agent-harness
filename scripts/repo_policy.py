#!/usr/bin/env python3
"""Repository settings and the scan before a push, shared by the PR scripts.

This module reads `.agent-harness.json` (`settings`), resolves the selected
main (`selected_main`), and scans what a push would publish. It installs no git
hook and judges no commit when it is made. `scan_text` scans one text before
it leaves: a PR's title and body before they are sent to the host, and, for
`scripts/todo_v3.py` `admit` in a hosted repository, the Spec and the
adoption's own text before admission writes or commits anything
(docs/specs/email-version.md).

`scan-publication REF...`, `confirm-publication` and `publication_scan` judge
by one rule, confirmed or not: they scan the commits reachable from the named
refs and from no ref of the configured remote, with their blobs (deleted ones
included) and messages, and drop the identities the remote's refs already hold;
the owner's home path stays a finding. A checkout with no ref of that remote
scans everything reachable. A commit that adds a path the common ignore block,
`harness/global/gitignore.common`, matches is refused too, by name; the block
alone is read, not the repository's own `.gitignore` (docs/specs/git-hooks.md
item 3). `scripts/open_pr.py`, `scripts/land_records.py` and
`harness/farm/integrate.py` call `publication_scan` on what they push, before
the push.

Nothing here refuses a move of local main, nor a push that deletes, rewinds or
adds a root to remote main: the scan reads what a push publishes, not where it
moves a ref. Nor does anything here refuse a commit when it is made, by its
content, its author or its paths; the scan before a push reads those in the
commits it publishes, and the admission scan reads texts before any commit. `confirm-publication` is the read-back of the owner's
Phase 0 publication. Nothing can constrain a caller who deliberately pushes by
another route, nor changes made directly on the server.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser  # noqa: E402

INSTALL = Path(__file__).resolve().parents[1]
CONFIG = '.agent-harness.json'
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
    """The first committed setting in HEAD or `main`.

    Another branch's setting, an unlanded lane's among them, governs nothing here.
    """
    refs = ['HEAD', 'refs/heads/main']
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
    # setting is corrupt.
    if committed(root) is not None:
        return True
    # A setting only staged so far. With no other evidence, an unreadable
    # index is not this policy's to judge: the commit that would stage the
    # setting needs that index.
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


def added_paths(root, commit, parents):
    """The paths `commit` holds that none of its parents holds.

    A commit with no parent adds every path it holds; for a merge, a path that
    either parent already holds is not added.
    """
    if not parents:
        listed = git(root, 'ls-tree', '-r', '--name-only', '-z', commit).stdout
        return {path for path in listed.split(b'\0') if path}
    added = None
    for parent in parents:
        found = {path for path in git(root, 'diff-tree', '-r', '--no-renames', '--diff-filter=A',
                                      '--name-only', '-z', parent, commit).stdout.split(b'\0') if path}
        added = found if added is None else added & found
    return added


def matched_paths(excludes, paths):
    """Of `paths`, those the `.gitignore`-syntax file `excludes` matches.

    The file alone is read (`core.excludesFile`) in an empty scratch
    repository with no template, never a repository's own `.gitignore`. git
    knows a path is a directory by its trailing `/`.
    """
    if not paths:
        return set()
    with tempfile.TemporaryDirectory(prefix='ignore-match-') as scratch:
        made = subprocess.run(['git', 'init', '-q', '--template=', scratch], capture_output=True)
        found = subprocess.run(['git', '-C', scratch, '-c', f'core.excludesFile={excludes}',
                                'check-ignore', '--no-index', '-z', '--stdin'],
                               input=b'\0'.join(sorted(paths)) + b'\0', capture_output=True)
    if made.returncode or found.returncode not in (0, 1):
        raise PolicyError(f'{excludes} could not be matched: '
                          + (made.stderr + found.stderr).decode(errors='replace').strip())
    return {path for path in found.stdout.split(b'\0') if path}


def common_ignored(paths):
    """Of `paths`, those the common ignore block matches, never the
    repository's own `.gitignore`."""
    if paths and not COMMON_IGNORE.is_file():
        raise PolicyError('required common ignore block missing')
    return matched_paths(COMMON_IGNORE, paths)


def publication_scan(root, refs):
    """Scan the published blobs, every path alias, messages and identities.

    Use the existing leak scanner's blob interface. Whether or not Phase 0 is
    confirmed, only the commits reachable from `refs` and from no ref of the
    configured remote (`--remotes=REMOTE`) are scanned, with their blobs
    (files deleted in those commits included) and messages, and the
    identities the remote's refs already hold are dropped (owner 2026-11-13,
    narrowing d-ah-20261108-052025). The owner's home path stays a finding.
    A checkout with no ref of the configured remote scans everything reachable.
    A scanned commit that adds a path the common ignore block matches is
    refused too, by name.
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
        # Drop the pusher's exact identity: Git writes it into every commit, so
        # scanning it would block every push from that machine, while any other
        # identity is still scanned.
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
        added = {}
        for line in value(root, 'rev-list', '--parents', *unpublished).splitlines():
            commit, *parents = line.split()
            added[commit] = added_paths(root, commit, parents)
        matched = common_ignored(set().union(*added.values()))
        refused = [(commit, path) for commit, paths in added.items() for path in sorted(paths & matched)]
        for commit, path in refused:
            print(f'publication: commit {commit[:12]} adds {os.fsdecode(path)}, which the common ignore '
                  f'block ({COMMON_IGNORE.relative_to(INSTALL)}) matches', file=sys.stderr)
        listing.write_bytes(b'\0'.join(sorted(pairs)) + b'\0' + os.fsencode(messages) + b'\0')
        result = subprocess.run(['sh', str(scanner), '--records-from', str(listing)], cwd=root)
        if result.returncode or private_home or refused:
            raise PolicyError(f'publication history leak scan failed (scanner exit {result.returncode}, '
                              f'private-home={private_home}, ignored-additions={len(refused)})')
    return commits


def scan_text(root, text, what='PR title and body'):
    """Scan one text before it is sent to the host or committed; `what` names
    it in a refusal.

    The text is written to a file in a temporary directory outside the
    repository, which goes when the scan ends; the scanner is the one
    `publication_scan` runs, with `root` as its working directory so that
    repository's denylist applies.
    """
    scanner = INSTALL / 'harness/leak-check/leak_scan.sh'
    if not scanner.is_file():
        raise PolicyError('text scan needs an installed leak scanner')
    with tempfile.TemporaryDirectory(prefix='publication-text-') as temporary:
        path = Path(temporary) / 'scanned-text.md'
        path.write_text(text, encoding='utf-8')
        result = subprocess.run(['sh', str(scanner), str(path)], cwd=root)
    if result.returncode:
        raise PolicyError(f'{what} leak scan failed (scanner exit {result.returncode})')


def main(argv=None):
    parser = OneLineParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('action', choices=['scan-publication', 'confirm-publication', 'selected-main'])
    parser.add_argument('arguments', nargs='*')
    args = parser.parse_args(argv)
    try:
        root = Path(value(args.root, 'rev-parse', '--show-toplevel'))
        config = settings(root, required=True)
        if args.action == 'selected-main':
            # The commit `selected_main` resolves, after refreshing a hosted ref;
            # a lane sent back is given this commit (docs/specs/farm-rebuild.md item 4).
            print(selected_main(root, config))
            return 0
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
            print('Phase 0 confirmed. Historical f8481bbe ancestry criterion no longer applies after rewrite.')
        return 0
    except (ValueError, OSError, subprocess.SubprocessError, IndexError, KeyError) as e:
        print(f'repo-policy: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
