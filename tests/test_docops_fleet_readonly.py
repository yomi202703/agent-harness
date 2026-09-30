"""The fleet sweep reads the repositories it inspects and writes nothing into them.

Phase 6 of the docops plan runs `sweep_fleet.py` against seven repositories this
round deliberately does not migrate. Those are the owner's live working trees, so
the read-only property is asserted here against `tempfile` fixtures instead: the
live repos move without this plan, and a test that reads them would go stale or,
worse, would be the thing that wrote to them.

The property is checked in both directions that matter — a repository that passes
every check and one that fails one — because a sweep could be read-only only on
the path where it finds nothing to say.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_docops_check_repo import init_repo, ledger, ROOT

SCRIPT = ROOT / 'skills/docops/scripts/sweep_fleet.py'


def snapshot(root):
    """Every path under root with its size, content digest and mtime.

    `.git` is included deliberately: a check that quietly refreshed an index or
    wrote a ref would still leave the working tree byte-identical.
    """
    state = {}
    for path in sorted(root.rglob('*')):
        relative = str(path.relative_to(root))
        if path.is_symlink():
            state[relative] = ('symlink', str(path.readlink()))
        elif path.is_dir():
            state[relative] = ('dir',)
        else:
            raw = path.read_bytes()
            state[relative] = ('file', len(raw), hashlib.sha256(raw).hexdigest(),
                               path.stat().st_mtime_ns)
    return state


class FleetReadOnlyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        # Two fixtures: one that passes every check, one that fails the pointer rule.
        self.clean = self.base / 'clean'
        self.clean.mkdir()
        init_repo(self.clean)
        unit_id = ledger(self.clean)
        (self.clean / 'AGENTS.md').write_text(f'- A fact ({unit_id})\n', encoding='utf-8')
        (self.clean / 'docs/TODO.jsonl').write_text(
            json.dumps({'body': 'do the thing', 'p': 1, 'done': 'test -f done.txt'},
                       ensure_ascii=False) + '\n',
            encoding='utf-8')

        self.dirty = self.base / 'dirty'
        self.dirty.mkdir()
        init_repo(self.dirty)
        ledger(self.dirty)
        (self.dirty / 'AGENTS.md').write_text('- A fact with no pointer\n', encoding='utf-8')

        self.record = self.base / 'record.json'

    def sweep(self):
        roots = [self.clean, self.dirty]
        before = {root: snapshot(root) for root in roots}
        result = subprocess.run(
            [sys.executable, str(SCRIPT), '--repos', ','.join(str(r) for r in roots),
             '--out', str(self.record)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for root in roots:
            self.assertEqual(before[root], snapshot(root),
                             f'{root}: the sweep changed a repository it only read')
        return json.loads(self.record.read_text())

    def test_sweep_changes_neither_a_passing_nor_a_failing_repository(self):
        payload = self.sweep()
        codes = {row['root']: row['exit'] for row in payload['rows']}
        # Both paths through the checker were actually taken, or the property
        # above was only proved for the one that reports nothing.
        self.assertEqual(codes[str(self.clean)], 0, payload)
        self.assertEqual(codes[str(self.dirty)], 1, payload)

    def test_every_row_names_its_own_root_and_no_other(self):
        payload = self.sweep()
        judged = subprocess.run(
            [sys.executable, str(SCRIPT), '--check', str(self.record), '--expect-rows', '2'],
            capture_output=True, text=True)
        self.assertEqual(judged.returncode, 0, judged.stdout)

    def test_recording_into_an_inspected_repository_is_refused(self):
        # The one way a sweep could write to a repo it inspects is its own --out.
        inside = self.clean / 'record.json'
        before = snapshot(self.clean)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), '--repos', str(self.clean), '--out', str(inside)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertFalse(inside.exists())
        self.assertEqual(before, snapshot(self.clean))


if __name__ == '__main__':
    unittest.main()
