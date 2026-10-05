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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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


class ChangeCase(unittest.TestCase):
    """A seed commit, then one change commit; generators read seed..change."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.repo = Path(os.path.realpath(self._td.name)) / "r"

    def tearDown(self):
        self._td.cleanup()

    def change(self, seed: dict[str, str], edits: dict[str, str | None]):
        build(self.repo, seed)
        for path, body in edits.items():
            f = self.repo / path
            if body is None:
                git(self.repo, "rm", "-q", path)
            else:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(body)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "change")

    def ripple(self):
        review, _, scr = candidates.ripple(self.repo, ["HEAD~1..HEAD"])
        return review, scr

    def supersession(self):
        review, _, scr = candidates.supersession(self.repo, "HEAD~1")
        return review, scr


class Ripple(ChangeCase):
    def test_removed_definition_named_by_a_current_doc_is_reviewed(self):
        self.change({"tool.py": "def old_api():\n    pass\n",
                     "docs/use.md": "Call `old_api` to start.\n",
                     "_dev/plan/x-impl.md": "Step 2: write `old_api`.\n",
                     "docs/notes.md": "# Notes\n\n## History\n\n`old_api` was added.\n",
                     "docs/prose.md": "an old_api in passing\n"},
                    {"tool.py": "def new_api():\n    pass\n"})
        review, scr = self.ripple()
        self.assertEqual([(c["kind"], c["anchor"], c["doc"]) for c in review],
                         [("anchor", "old_api", "docs/use.md")])
        hist = {c["doc"] for c in scr["screened"] if c["class"] == "history"}
        self.assertEqual(hist, {"_dev/plan/x-impl.md", "docs/notes.md"})

    def test_a_removed_flag_is_an_anchor(self):
        self.change({"run.sh": "case $1 in --dry-run) echo;; esac\n",
                     "README.md": "Pass --dry-run to preview.\n"},
                    {"run.sh": "case $1 in --preview) echo;; esac\n"})
        review, _ = self.ripple()
        self.assertIn(("--dry-run", "README.md"), {(c["anchor"], c["doc"]) for c in review})

    def test_a_changed_signature_needs_a_call_shaped_mention(self):
        self.change({"lib.py": "def fetch(url):\n    pass\n",
                     "docs/a.md": "Use `fetch(url)`.\n", "docs/b.md": "fetch is fast.\n"},
                    {"lib.py": "def fetch(url, timeout):\n    pass\n"})
        review, _ = self.ripple()
        self.assertEqual({c["doc"] for c in review}, {"docs/a.md"})

    def test_a_bare_file_mention_is_screened(self):
        self.change({"lib.py": "x = 1\n", "docs/a.md": "See lib.py.\n"},
                    {"lib.py": "x = 2\n"})
        review, scr = self.ripple()
        self.assertEqual(review, [])
        self.assertEqual([c["class"] for c in scr["screened"]], ["mention"])

    def test_one_contract_candidate_per_governing_doc_over_changed_code(self):
        self.change({"src/a.ts": "export const a = 1;\n", "AGENTS.md": "Never rewrite text.\n",
                     "other/AGENTS.md": "rules\n"},
                    {"src/a.ts": "export const a = 2;\n"})
        review, _ = self.ripple()
        self.assertEqual([(c["kind"], c["doc"], c["changed_files"]) for c in review],
                         [("contract", "AGENTS.md", ["src/a.ts"])])

    def test_a_governing_doc_changed_in_scope_is_not_a_candidate(self):
        self.change({"a.py": "x = 1\n", "AGENTS.md": "rules\n"},
                    {"a.py": "x = 2\n", "AGENTS.md": "rules, updated\n"})
        review, _ = self.ripple()
        self.assertEqual(review, [])


class Supersession(ChangeCase):
    def test_deleted_path_named_by_live_config_is_residue_and_by_a_plan_is_history(self):
        self.change({"old/x.py": "pass\n", "conf.json": '{"run": "old/x.py"}\n',
                     "main.py": "pass\n"},
                    {"old/x.py": None})
        review, scr = self.supersession()
        self.assertIn(("path", "old/x.py"), {(c["kind"], c["name"]) for c in review})
        self.change_more({"conf.json": "{}\n", "_dev/plan/p.md": "moved old/x.py\n"})
        review, scr = self.supersession_from("HEAD~2")
        self.assertNotIn("old/x.py", {c["name"] for c in review})
        self.assertIn(("old/x.py", "history"), {(c["name"], c["class"]) for c in scr["screened"]})

    def change_more(self, edits):
        for path, body in edits.items():
            f = self.repo / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(body)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "more")

    def supersession_from(self, base):
        review, _, scr = candidates.supersession(self.repo, base)
        return review, scr

    def test_a_rename_that_keeps_the_basename_does_not_search_it(self):
        self.change({"a/index.ts": "export const v = 1;\n", "b/index.ts": "x\n",
                     "docs/d.md": "see a/index.ts\n"},
                    {"a/index.ts": None, "c/index.ts": "export const v = 1;\n"})
        review, scr = self.supersession()
        names = {c["name"] for c in review + scr["screened"]}
        self.assertNotIn("index.ts", names)
        self.assertIn("a/index.ts", {c["name"] for c in review})

    def test_a_basename_another_file_still_carries_is_not_searched(self):
        self.change({"sub/README.md": "x\n", "README.md": "y\n", "docs/a.md": "see README.md\n"},
                    {"sub/README.md": None})
        review, scr = self.supersession()
        self.assertEqual(review, [])
        self.assertEqual(scr["screened"], [])

    def test_a_common_basename_is_screened(self):
        self.change({"sub/utils.py": "x = 1\n", "docs/a.md": "see utils.py\n"},
                    {"sub/utils.py": None})
        review, scr = self.supersession()
        self.assertEqual(review, [])
        self.assertIn(("sub/utils.py", "common_name"), {(c["name"], c["class"]) for c in scr["screened"]})

    def test_prose_words_and_longer_names_do_not_count(self):
        self.change({"lib/faq.md.py": "pass\n", "tool.py": "def survey():\n    pass\n",
                     "docs/a.md": "We ran a survey. See governance-faq.md.py\n", "main.py": "pass\n"},
                    {"lib/faq.md.py": None, "tool.py": "pass\n"})
        review, scr = self.supersession()
        self.assertEqual(review, [])

    def test_a_definition_moved_to_another_file_is_screened_and_a_removed_one_is_residue(self):
        self.change({"a.py": "def shifted():\n    pass\ndef dropped():\n    pass\n",
                     "b.py": "pass\n",
                     "docs/x.md": "`shifted` and `dropped()`\n"},
                    {"a.py": "pass\n", "b.py": "def shifted():\n    pass\n"})
        review, scr = self.supersession()
        self.assertEqual({c["name"] for c in review}, {"dropped"})
        self.assertIn(("shifted", "moved"), {(c["name"], c["class"]) for c in scr["screened"]})

    def test_only_real_uses_in_code_count(self):
        self.change({"lib.py": "def stale_helper():\n    pass\n",
                     "noise.py": "# stale_helper used to live in lib\nx = 'stale_helper'\n"
                                 "import os\nos.stale_helper\n",
                     "local.py": "def f():\n    stale_helper = 1\n    return stale_helper\n",
                     "docs/a.md": "`os` and `x` but stale_helper only in prose\n",
                     "main.py": "pass\n"},
                    {"lib.py": "pass\n"})
        review, _ = self.supersession()
        self.assertEqual(review, [])
        (self.repo / "caller.py").write_text("from lib import stale_helper\nstale_helper()\n")
        git(self.repo, "add", "-A")
        review, _, _ = candidates.supersession(self.repo, "HEAD~1")
        self.assertEqual([(c["name"], c["count"]) for c in review], [("stale_helper", 2)])

    def test_a_removed_flag_still_documented_is_residue(self):
        self.change({"run.sh": "[ \"$1\" = --legacy-mode ] && echo\n",
                     "README.md": "Use --legacy-mode for old files.\n"},
                    {"run.sh": "echo\n"})
        review, _ = self.supersession()
        self.assertIn(("flag", "--legacy-mode"), {(c["kind"], c["name"]) for c in review})


class StrictGit(unittest.TestCase):
    def test_a_failed_git_call_raises_instead_of_reading_as_empty(self):
        with tempfile.TemporaryDirectory() as td:
            repo = build(Path(os.path.realpath(td)) / "r", {"a.py": "x = 1\n"})
            with self.assertRaises(candidates.GitError):
                candidates.supersession(repo, "no-such-rev..HEAD")
            self.assertEqual(candidates._run(repo, "grep", "-e", "absent_token_q", ok=(0, 1)), "")


if __name__ == "__main__":
    unittest.main()
