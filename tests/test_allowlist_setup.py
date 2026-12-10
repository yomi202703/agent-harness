"""Setup of a repository whose .gitignore is an allow-list (docs/specs/allowlist-setup.md)."""

from fnmatch import fnmatchcase
import os
from pathlib import Path
import random
import subprocess
import sys

from git_fixtures import reached_without_mark, unmarked

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import setup_repo  # noqa: E402

# jev-radar's .gitignore at 0f6d2f9, before its setup.
JEV_RADAR_IGNORE = """\
# Allow-list: everything is ignored, then only what may be tracked comes back.
/*
!/.gitignore
!/.gitattributes
!/README.md
!/requirements.txt
!/run-radar.ps1
!/seed.sh
!/radar/
!/config/
!/.github/
!/tests/
/tests/*
!/tests/test_site_company.py

# Inside the restored directories, state, secrets and caches still stay out.
**/.DS_Store
**/__pycache__/
**/*.pyc
**/.venv/
**/.env
**/*.env
!**/.env.example
.leak-denylist
"""


def git(root, *args, check=True):
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True,
                          check=check, env=unmarked())


def ignored(root, path):
    return git(root, 'check-ignore', '-q', '--no-index', path, check=False).returncode == 0


def test_setup_tracks_the_governance_files_under_an_allow_list(tmp_path):
    root, home = tmp_path / 'radar', tmp_path / 'home'
    root.mkdir()
    home.mkdir()
    git(root, 'init', '-q', '-b', 'main')
    git(root, 'config', 'user.name', 'Test')
    git(root, 'config', 'user.email', 'test@example.invalid')
    (root / 'README.md').write_text('# radar\n')
    (root / '.gitignore').write_text(JEV_RADAR_IGNORE)
    git(root, 'add', '-A')
    git(root, 'commit', '-q', '-m', 'Initial commit')

    done = subprocess.run(
        [sys.executable, str(ROOT / 'scripts/setup_repo.py'), '--root', str(root), '--hosting', 'local'],
        capture_output=True, text=True, env=dict(os.environ, HOME=str(home)))

    landed = git(root, 'ls-tree', '-r', '--name-only', 'main').stdout.splitlines()
    wanted = {'AGENTS.md', 'CLAUDE.md', 'TEAM.md', 'CONTRIBUTING.md', '.env.example', '.agent-harness.json',
              '.agent-harness-check', 'tests/EVIDENCE.jsonl'}
    assert wanted - set(landed) == set(), done.stderr
    assert len([path for path in landed if path.startswith('docs/decisions/units/')]) == 1
    for path in ('.env', 'data/probe', 'outputs/probe', '_dev/explore/probe', 'tests/.env'):
        assert ignored(root, path), path
    violations = done.stderr.splitlines()
    assert len(violations) == 1, done.stderr
    for named in ('tests/', '.gitignore', '/tests/*'):
        assert named in violations[0]
    assert done.stdout.splitlines()[-1] == (
        f'repo-setup: {root}: set up and registered; the shape keeps the violations printed above')
    assert done.returncode == 1


# ---- generated .gitignore files ----------------------------------------------

ROOT_PATTERNS = (
    '/*',
    *(f'/{d}/*' for d in ('docs', 'docs/decisions', 'docs/failures', 'docs/lanes', 'tests', 'contracts', 'source')),
    *(f'{d}/' for d in ('docs', 'docs/lanes', 'lanes', 'decisions', 'units', 'tests', 'source', 'contracts', 'other')),
    '**/.env', '**/__pycache__/',
    *(f'!/{p}' for p in ('docs/', 'docs/lanes/', 'docs/specs/', 'tests/', 'tests/EVIDENCE.jsonl', 'AGENTS.md',
                         'README.md', '.gitignore', 'contracts/', 'other/', 'other.txt', 'tests/other.py')),
)
# Where the generator may write a .gitignore below the root, and what in it.
BELOW = ('docs', 'docs/lanes', 'docs/decisions', 'docs/failures', 'tests')
BELOW_PATTERNS = ('*', '/*', 'lanes/', 'opened/', 'units/', 'records/', 'README.md', 'EVIDENCE.jsonl',
                  '**/.env', '!opened/')
# Paths no setup file stands at, to see what stays ignored.
OTHERS = ('other.txt', 'other/file', 'data/probe', 'outputs/probe', '_dev/explore/probe', 'tests/.env',
          'tests/other.py', 'tests/__pycache__/x', 'docs/.env', 'docs/other.md', 'docs/lanes/other',
          'docs/lanes/opened/.env', 'docs/decisions/units/unit.md', 'contracts/lane.toml', 'source/__pycache__/x')


def own_rule(files, path, is_dir):
    """The (file's directory, pattern) that decides `path` itself, whatever its
    parents, for the forms of pattern generated here; None when none matches."""
    parts = path.split('/')
    for depth in range(len(parts) - 1, -1, -1):
        base = '/'.join(parts[:depth])
        for line in reversed(files.get(base, [])):
            pattern = line.removeprefix('!')
            if not pattern or pattern.startswith('#') or (pattern.endswith('/') and not is_dir):
                continue
            pattern = pattern.rstrip('/')
            if pattern.startswith('**/'):
                pattern = pattern[3:]
            if '/' in pattern:
                wanted, held = pattern.lstrip('/').split('/'), parts[depth:]
                matched = len(wanted) == len(held) and all(map(fnmatchcase, held, wanted))
            else:
                matched = fnmatchcase(parts[-1], pattern)
            if matched:
                return base, line
    return None


def excluding(root, files, path):
    """Each prefix of `path` that a pattern matching it excludes, with that rule."""
    parts = path.split('/')
    found = {}
    for end in range(1, len(parts) + 1):
        prefix = '/'.join(parts[:end])
        rule = own_rule(files, prefix, (root / prefix).is_dir())
        if rule and not rule[1].startswith('!'):
            found[prefix] = rule
    return found


def ignored_among(root, paths):
    done = subprocess.run(['git', '-C', str(root), 'check-ignore', '--no-index', '-z', '--stdin'],
                          input=''.join(f'{path}\0' for path in paths), capture_output=True, text=True,
                          env=unmarked())
    assert done.returncode in (0, 1), done.stderr
    return set(filter(None, done.stdout.split('\0')))


def is_git_guard(path):
    return path.is_file() and b'agent-harness:git-guard-script' in path.read_bytes()[:200]


def test_re_including_drawn_entries_over_generated_ignore_files(tmp_path, monkeypatch):
    # Setup runs without the mark. Every copy of the guard is taken off PATH
    # too: each starts Python for each of the thousands of calls made here.
    reached_without_mark(monkeypatch)
    monkeypatch.setenv('PATH', os.pathsep.join(
        entry for entry in os.environ['PATH'].split(os.pathsep) if not is_git_guard(Path(entry) / 'git')))
    root = tmp_path / 'repo'
    root.mkdir()
    git(root, 'init', '-q', '-b', 'main')
    entries = setup_repo.setup(root)
    drawn = setup_repo.drawn_tracked(entries)
    taken = {path.rstrip('/') for path in setup_repo.with_parents(drawn)}
    for path in OTHERS:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text('')
    paths = sorted(p.relative_to(root).as_posix() for p in root.rglob('*')
                   if '.git' not in p.relative_to(root).parts and not (p.name == '.gitignore' and p.parent != root))
    common = setup_repo.COMMON_IGNORE.read_text()
    outcomes = set()

    for seed in range(60):
        chance = random.Random(seed)
        lines = chance.sample(ROOT_PATTERNS, chance.randint(1, 9))
        if chance.random() < 0.7:
            lines.insert(chance.randrange(len(lines) + 1), '/*')
        if chance.random() < 0.7:
            lines.insert(chance.randrange(len(lines) + 1), common.rstrip('\n'))
        original = ''.join(f'{line}\n' for line in lines)
        (root / '.gitignore').write_text(original)
        below = {}
        if chance.random() < 0.35:
            below[chance.choice(BELOW)] = chance.sample(BELOW_PATTERNS, chance.randint(1, 3))
        for directory in BELOW:
            (root / directory / '.gitignore').unlink(missing_ok=True)
            if directory in below:
                (root / directory / '.gitignore').write_text(''.join(f'{line}\n' for line in below[directory]))
        files = {'': original.splitlines(), **below}
        context = f'seed {seed}: {files}'

        before = ignored_among(root, paths)
        # The matcher the assertions below rest on agrees with git.
        assert before == {path for path in paths if excluding(root, files, path)}, context
        try:
            setup_repo.include_drawn(root, entries)
            refused = False
        except ValueError:
            refused = True
        outcomes.add(refused)
        written = (root / '.gitignore').read_text()
        assert written.startswith(original), context
        for line in written[len(original):].splitlines():
            assert line.startswith('!/') and line[2:] in setup_repo.with_parents(drawn), (context, line)

        after = ignored_among(root, paths)
        files[''] = written.splitlines()
        kept = [entry.rstrip('/') for entry in drawn if entry.rstrip('/') in after]
        assert refused == bool(kept), (context, kept)
        for entry in kept:
            assert any(base for base, _ in excluding(root, files, entry).values()), (context, entry)
        files[''] = original.splitlines()
        for path in before - after:
            assert path in taken or set(excluding(root, files, path)) <= taken, (context, path)

    assert outcomes == {True, False}
