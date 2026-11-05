"""explore_sweep ── stale scratch leaves `_dev/explore/`, investigate's records stay.

Real directories with real mtimes and a real hardlink, because the decisive facts
are filesystem facts: an old copy, a record investigate reads back, and a clone
whose packs are hardlinks of a freshly touched origin.
"""
from __future__ import annotations

import importlib.util
import io
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "explore_sweep.py"
OLD = time.time() - 30 * 86400


def load():
    spec = importlib.util.spec_from_file_location("explore_sweep_under_test", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_old(path: Path) -> None:
    for base, dirs, files in os.walk(path, topdown=False):
        for name in files + dirs:
            os.utime(os.path.join(base, name), (OLD, OLD), follow_symlinks=False)
    os.utime(path, (OLD, OLD))


class ExploreSweep(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.explore = self.root / "_dev" / "explore"
        self.explore.mkdir(parents=True)
        self.trash = Path(self.tmp.name) / "trash"

    def tearDown(self):
        self.tmp.cleanup()

    def dir_with(self, name: str, files: dict[str, str], old: bool = True) -> Path:
        d = self.explore / name
        for rel, text in files.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text)
        if old:
            make_old(d)
        return d

    def run_sweep(self, *extra: str, held=()) -> str:
        out = io.StringIO()
        with patch.object(self.mod, "open_paths", return_value=list(held)), redirect_stdout(out):
            code = self.mod.main(["--root", str(self.root), "--trash", str(self.trash), *extra])
        self.assertEqual(code, 0, out.getvalue())
        return out.getvalue()

    def test_stale_scratch_is_swept_and_records_kept(self):
        self.dir_with("old-copy", {"scratch/clone/a.txt": "x"})
        self.dir_with("inv-old", {"brief.md": "brief", "rev1/a.txt": "x"})
        self.dir_with("asked", {"owner-words.md": "words"})
        self.dir_with("fresh", {"note.md": "today"}, old=False)
        out = self.run_sweep("--apply")
        self.assertTrue((self.trash / "old-copy" / "scratch/clone/a.txt").is_file(), out)
        for kept in ("inv-old", "asked", "fresh"):
            self.assertTrue((self.explore / kept).is_dir(), f"{kept} must stay\n{out}")
        self.assertFalse((self.explore / "old-copy").exists(), out)

    def test_hardlinked_pack_does_not_keep_a_stale_dir(self):
        origin = Path(self.tmp.name) / "origin-pack"
        d = self.dir_with("clone-round", {"scratch/notes.txt": "x"})
        origin.write_text("pack")
        pack = d / "scratch/clone/.git/objects/pack/pack-1.pack"
        pack.parent.mkdir(parents=True)
        os.link(origin, pack)                 # git clone --local shares the origin's inode
        make_old(d)
        now = time.time()
        os.utime(origin, (now, now))          # the origin touches its pack today
        out = self.run_sweep("--apply")
        self.assertFalse((self.explore / "clone-round").exists(),
                         f"a hardlinked pack's mtime must not keep the round\n{out}")

    def test_open_directory_is_kept(self):
        d = self.dir_with("running", {"runner.log": "x"})
        out = self.run_sweep("--apply", held=[os.path.realpath(d / "runner.log")])
        self.assertTrue(d.is_dir(), out)
        self.assertIn("open by a running process", out)

    def test_dry_run_moves_nothing(self):
        d = self.dir_with("old-copy", {"a.txt": "x"})
        out = self.run_sweep()
        self.assertTrue(d.is_dir(), out)
        self.assertIn("sweep old-copy", out)
        self.assertFalse(self.trash.exists(), out)

    def test_apply_refuses_without_open_file_listing(self):
        d = self.dir_with("old-copy", {"a.txt": "x"})
        with patch.object(self.mod, "open_paths", return_value=None), \
                redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
            code = self.mod.main(["--root", str(self.root), "--trash", str(self.trash), "--apply"])
        self.assertEqual(code, 2)
        self.assertTrue(d.is_dir())

    def test_discover_finds_repos_but_not_copies_inside_explore(self):
        base = Path(self.tmp.name)
        nested = self.explore / "round" / "clone" / "_dev" / "explore"
        nested.mkdir(parents=True)             # a whole-repo copy inside a round
        hidden = base / ".cache" / "x" / "_dev" / "explore"
        hidden.mkdir(parents=True)
        found = self.mod.discover([str(base)], depth=8)  # deep enough to reach the copy
        self.assertEqual(found, [self.root.resolve()])

    def test_trash_command_failure_keeps_dir_and_fails(self):
        d = self.dir_with("old-copy", {"a.txt": "x"})
        out = io.StringIO()
        with patch.object(self.mod, "open_paths", return_value=[]), \
                patch.object(self.mod, "TRASH_CMD", "/usr/bin/false"), redirect_stdout(out):
            code = self.mod.main(["--root", str(self.root), "--apply"])
        self.assertEqual(code, 1, out.getvalue())
        self.assertTrue(d.is_dir())
        self.assertIn("FAIL  old-copy", out.getvalue())

    def test_trash_command_receives_the_swept_dir(self):
        d = self.dir_with("old-copy", {"a.txt": "x"})
        stub = Path(self.tmp.name) / "trash-stub"
        stub.write_text(f'#!/bin/sh\nmkdir -p "{self.trash}" && mv "$1" "{self.trash}/"\n')
        stub.chmod(0o755)
        out = io.StringIO()
        with patch.object(self.mod, "open_paths", return_value=[]), \
                patch.object(self.mod, "TRASH_CMD", str(stub)), redirect_stdout(out):
            code = self.mod.main(["--root", str(self.root), "--apply"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertFalse(d.exists(), out.getvalue())
        self.assertTrue((self.trash / "old-copy" / "a.txt").is_file(), out.getvalue())


if __name__ == "__main__":
    unittest.main()
