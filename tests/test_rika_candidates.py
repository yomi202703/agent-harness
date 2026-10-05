"""The reachability generator's classification, one tiny repository per rule.

Each case builds the smallest tree that gives its subject exactly one reason
to land where it does, so a regression names the rule that broke.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "rika"))
import candidates  # noqa: E402

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], env=ENV, check=True,
                          capture_output=True, text=True).stdout


def build(root: Path, files: dict[str, str], modes: dict[str, str] | None = None) -> Path:
    for path, body in files.items():
        f = root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    for path, mode in (modes or {}).items():
        git(root, "update-index", f"--chmod={mode}", path)
    git(root, "commit", "-q", "-m", "seed")
    return root


PKG_CLOSED = json.dumps({"name": "p", "exports": {".": "./src/index.ts"}})


class Classify(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self._td.name))

    def tearDown(self):
        self._td.cleanup()

    def run_on(self, files, modes=None):
        repo = build(self.root / "r", files, modes)
        review, skipped, screening = candidates.deadcode(repo, repo)
        subjects = {s["name"]: s for s in review + screening["screened"]}
        return subjects, screening

    def assertClass(self, subjects, name, cls, tier):
        self.assertIn(name, subjects, f"{name} not proposed at all: {sorted(subjects)}")
        self.assertEqual((subjects[name]["class"], subjects[name]["tier"]), (cls, tier),
                         subjects[name]["reasons"])

    def test_unexported_orphan_without_a_package_is_reviewed(self):
        s, scr = self.run_on({"lib.py": "def lonely_helper():\n    pass\n",
                              "main.py": "import lib\n"})
        self.assertClass(s, "lonely_helper", "internal", "review")
        self.assertEqual(scr["review"], 1)

    def test_tool_directory_shebang_and_mode_are_protected(self):
        s, _ = self.run_on({"_dev/scripts/make_fixture.py": "print(1)\n",
                            "odd/runme.sh": "#!/bin/sh\necho\n",
                            "odd/exe.py": "print(1)\n"},
                           modes={"odd/exe.py": "+x"})
        self.assertClass(s, "_dev/scripts/make_fixture.py", "tool", "protected")
        self.assertClass(s, "odd/runme.sh", "tool", "protected")
        self.assertClass(s, "odd/exe.py", "tool", "protected")

    def test_closed_exports_split_star_reached_from_unreached(self):
        s, _ = self.run_on({
            "package.json": PKG_CLOSED,
            "src/index.ts": "export * from './api';\nimport { used } from './internal';\nused();\n",
            "src/api.ts": "export function publicOnly () {}\n",
            "src/internal.ts": "export function used () {}\nexport function strandedFn () {}\n",
        })
        self.assertClass(s, "publicOnly", "public", "protected")
        self.assertClass(s, "strandedFn", "internal", "review")

    def test_namespace_import_then_export_exposes_the_module(self):
        s, _ = self.run_on({
            "package.json": PKG_CLOSED,
            "src/index.ts": "import * as tools from './tools';\nexport { tools };\n",
            "src/tools.ts": "export function viaNamespace () {}\n",
        })
        self.assertClass(s, "viaNamespace", "public", "protected")

    def test_commented_out_star_export_is_not_an_edge(self):
        s, _ = self.run_on({
            "package.json": PKG_CLOSED,
            "src/index.ts": "// export * from './gone';\nimport { x } from './gone';\nx();\n",
            "src/gone.ts": "export function x () {}\nexport function hiddenFn () {}\n",
        })
        self.assertClass(s, "hiddenFn", "internal", "review")

    def test_open_package_keeps_exports_possibly_public(self):
        s, _ = self.run_on({
            "package.json": json.dumps({"name": "p", "main": "./src/index.ts"}),
            "src/index.ts": "import { a } from './m';\na();\n",
            "src/m.ts": "export function a () {}\nexport function deepImportable () {}\n",
        })
        self.assertClass(s, "deepImportable", "possible_public", "shadow")

    def test_dist_entry_maps_through_a_literal_build_entry(self):
        pkg = {"name": "p", "exports": {".": {"import": "./dist/index.js", "types": "./dist/index.d.ts"}},
               "tsdown": {"entry": ["src/index.ts"]}}
        s, _ = self.run_on({
            "package.json": json.dumps(pkg),
            "src/index.ts": "export * from './api';\nimport { u } from './priv';\nu();\n",
            "src/api.ts": "export function mappedPublic () {}\n",
            "src/priv.ts": "export function u () {}\nexport function mappedDead () {}\n",
        })
        self.assertClass(s, "mappedPublic", "public", "protected")
        self.assertClass(s, "mappedDead", "internal", "review")

    def test_dist_entry_without_a_mapping_is_unknown(self):
        s, _ = self.run_on({
            "package.json": json.dumps({"name": "p", "exports": {".": "./dist/index.js"}}),
            "src/index.ts": "import { u } from './priv';\nu();\n",
            "src/priv.ts": "export function u () {}\nexport function unprovable () {}\n",
        })
        self.assertClass(s, "unprovable", "unknown", "shadow")
        self.assertIn("maps to no source module", s["unprovable"]["reasons"][0])

    def test_subpath_pattern_and_commonjs_are_unknown(self):
        s, _ = self.run_on({
            "package.json": json.dumps({"name": "p", "exports": {"./*": "./src/*.ts"}}),
            "src/m.ts": "export function patterned () {}\n",
            "src/n.ts": "import './m';\n",
        })
        self.assertClass(s, "patterned", "unknown", "shadow")
        s2, _ = self.run_on_fresh({
            "package.json": PKG_CLOSED,
            "src/index.ts": "module.exports = require('./m');\n",
            "src/m.ts": "export function viaCjs () {}\n",
        })
        self.assertClass(s2, "viaCjs", "unknown", "shadow")

    def run_on_fresh(self, files):
        self.root = self.root / "again"
        self.root.mkdir()
        return self.run_on(files)

    def test_upstream_identical_is_protected_and_modified_is_shadow(self):
        up = build(self.root / "up", {"keep.ts": "export const k = 1;\n",
                                      "edit.ts": "export const e = 1;\n",
                                      "user.ts": "import './nothing';\n"})
        fork = self.root / "fork"
        subprocess.run(["git", "clone", "-q", "-o", "upstream", str(up), str(fork)],
                       env=ENV, check=True)
        (fork / "edit.ts").write_text("export const e = 2;\n")
        (fork / "mine.ts").write_text("export const m = 1;\n")
        git(fork, "add", "-A")
        git(fork, "commit", "-q", "-m", "fork work")
        review, _, scr = candidates.deadcode(fork, fork)
        s = {x["name"]: x for x in review + scr["screened"]}
        self.assertClass(s, "keep.ts", "upstream", "protected")
        self.assertClass(s, "edit.ts", "upstream_modified", "shadow")
        self.assertClass(s, "mine.ts", "internal", "review")
        self.assertEqual(scr["upstream"]["ref"], "refs/remotes/upstream/main")

    def test_upstream_remote_without_a_head_is_unknown(self):
        repo = build(self.root / "r", {"alone.ts": "export const a = 1;\n"})
        git(repo, "remote", "add", "upstream", "https://example.invalid/x.git")
        review, _, scr = candidates.deadcode(repo, repo)
        self.assertEqual(review, [])
        self.assertEqual(scr["screened"][0]["class"], "unknown")

    def test_ids_do_not_move_when_another_candidate_appears(self):
        s1, _ = self.run_on({"b.py": "def zeta_orphan():\n    pass\n",
                             "a.py": "import b\n", "main.py": "import a\n"})
        first = s1["zeta_orphan"]["id"]
        (self.root / "r" / "a.py").write_text("import b\ndef alpha_orphan():\n    pass\n")
        git(self.root / "r", "add", "-A")
        review, _, _ = candidates.deadcode(self.root / "r", self.root / "r")
        ids = {c["name"]: c["id"] for c in review}
        self.assertEqual(ids["zeta_orphan"], first)
        self.assertIn("alpha_orphan", ids)


class StrictGit(unittest.TestCase):
    def test_a_failed_git_call_raises_instead_of_reading_as_empty(self):
        with tempfile.TemporaryDirectory() as td:
            repo = build(Path(os.path.realpath(td)) / "r", {"a.py": "x = 1\n"})
            with self.assertRaises(candidates.GitError):
                candidates._run(repo, "rev-parse", "--verify", "no-such-rev")
            self.assertEqual(candidates._run(repo, "grep", "-e", "absent_token_q", ok=(0, 1)), "")


if __name__ == "__main__":
    unittest.main()
