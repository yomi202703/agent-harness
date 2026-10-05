"""Workflow invariants of rika.py, driven through its CLI over throwaway repos.

Leak scan, the concurrency probe and the pre-commit hook are stubbed by
command so each exit code can be forced; blind_sweep.py and evidence_state are the real primitives.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RIKA = Path(__file__).resolve().parents[1] / "rika.py"


class RikaCase(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(os.path.realpath(self._td.name))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        gitconfig = self.tmp / "gitconfig"
        gitconfig.write_text("[user]\n\tname = t\n\temail = t@example.invalid\n"
                             "[init]\n\tdefaultBranch = main\n")
        self.codes = self.tmp / "codes"
        self.codes.mkdir()
        stub = self.tmp / "stub.sh"
        stub.write_text('#!/bin/sh\nf="$1"; shift\nc=$(cat "$f" 2>/dev/null || echo 0)\n'
                        'echo "stub $f $*"\nexit "$c"\n')
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(gitconfig),
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "RIKA_STATE_ROOT": str(self.tmp / "state"),
                    "RIKA_BLIND_ROOT": str(self.tmp / "blind"),
                    "RIKA_LEAK_SCAN": f"sh {stub} {self.codes / 'leak'}",
                    "RIKA_PROBE": f"sh {stub} {self.codes / 'probe'}",
                    "RIKA_HOOK": f"sh {stub} {self.codes / 'hook'}"}
        self.git("init", "-q")
        (self.repo / "keep.txt").write_text("keep\n")
        (self.repo / "mod.py").write_text("def foo_func():\n    return 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "seed")

    def tearDown(self) -> None:
        self._td.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *args], env=self.env,
                              capture_output=True, text=True, check=True).stdout

    def rika(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(RIKA), *args], env=self.env,
                              capture_output=True, text=True)

    def start(self, *extra: str) -> str:
        p = self.rika("start", str(self.repo), *extra)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(p.stdout)["run_id"]

    def next(self, run: str) -> tuple[int, dict | str]:
        p = self.rika("next", run)
        if p.returncode == 3:
            return 3, json.loads(p.stdout)
        return p.returncode, p.stdout + p.stderr

    def submit(self, run: str, port: str, ans: dict) -> subprocess.CompletedProcess:
        f = self.tmp / f"{port}.json"
        f.write_text(json.dumps(ans))
        return self.rika("submit", run, port, str(f))

    def answer_pass(self, run: str, port: str, **over) -> None:
        ans = self.cleanup_answer(run, port)
        if port == "deadcode":
            ans["reintroduced_inconsistency"] = False
        ans.update(over)
        p = self.submit(run, port, ans)
        self.assertEqual(p.returncode, 0, p.stderr)

    def cleanup_answer(self, run: str, port: str, disposition: str = "dismissed") -> dict:
        items = self.state(run).get("candidates", {}).get(port, {}).get("items", [])
        return {"status": "CLEAN", "extra_unobserved": 0, "unobserved_detail": "-",
                "summary": f"{port} nothing", "removed_identifiers": [],
                "candidates": {c["id"]: {"disposition": disposition, "note": "read"}
                               for c in items}}

    def expect_await(self, run: str, port: str) -> dict:
        code, out = self.next(run)
        self.assertEqual(code, 3, out)
        self.assertEqual(out["await"], port)
        return out["request"]

    def state(self, run: str) -> dict:
        return json.loads((self.tmp / "state" / run / "state.json").read_text())


class HappyPath(RikaCase):
    def test_full_run_commits_c0_and_close_with_trailers(self):
        (self.repo / "dirty.txt").write_text("dirty\n")
        run = self.start("--skip-blind-sweep", "owner said so", "--verify-cmd", "true",
                         "--trailer", "Co-Authored-By: x <x@example.invalid>")
        req = self.expect_await(run, "ripple")
        self.assertIn("candidates", req)
        self.assertIn("candidates_total", req)
        c0 = self.state(run)["c0"]
        self.assertIn(f"Rika-Run: {run}", self.git("log", "-1", "--format=%B", c0))
        self.assertIn("Rika-Phase: C0", self.git("log", "-1", "--format=%B", c0))
        (self.repo / "keep.txt").unlink()
        self.answer_pass(run, "ripple", status="RAN", summary="removed keep.txt")
        self.expect_await(run, "supersession")
        self.answer_pass(run, "supersession")
        self.expect_await(run, "deadcode")
        self.answer_pass(run, "deadcode")
        self.expect_await(run, "disposition")
        self.submit(run, "disposition", {"destination": "none", "ref": None, "note": "-"})
        code, out = self.next(run)
        self.assertEqual(code, 0, out)
        self.assertIn("DONE rika-chan(総合) ── UNKNOWN 0件", out)
        self.assertIn("- 検証: CLEAN", out)
        self.assertIn("- skill-shape: SKIPPED", out)
        self.assertIn("Rika-Phase: close", self.git("log", "-1", "--format=%B"))
        self.assertIn("Co-Authored-By: x", self.git("log", "-1", "--format=%B"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_clean_tree_seeds_c0_from_head(self):
        head = self.git("rev-parse", "HEAD").strip()
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.assertEqual(self.state(run)["c0"], head)
        self.assertTrue(self.state(run)["c0_seed"])


class Gates(RikaCase):
    def test_probe_unmeasured_blocks(self):
        (self.codes / "probe").write_text("2")
        run = self.start("--skip-blind-sweep", "x")
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("PROBE_UNMEASURED", out)

    def test_visible_writer_asks_owner_and_stop_blocks(self):
        (self.codes / "probe").write_text("1")
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "concurrency")
        self.submit(run, "concurrency", {"proceed": False, "owner_words": "やめて"})
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("OWNER_STOP", out)
        self.assertIsNone(self.state(run)["c0"])

    def test_committed_leak_blocks_before_anything(self):
        (self.codes / "leak").write_text("1")
        run = self.start("--skip-blind-sweep", "x")
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("LEAK_TRACKED", out)

    def test_submit_refuses_wrong_port_and_bad_shape(self):
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.assertEqual(self.submit(run, "deadcode", {}).returncode, 2)
        bad = self.submit(run, "ripple", {**self.cleanup_answer(run, "ripple"),
                                          "status": "MAYBE"})
        self.assertEqual(bad.returncode, 2)
        self.assertIn("status", bad.stderr)
        neg = self.submit(run, "ripple", {**self.cleanup_answer(run, "ripple"),
                                          "extra_unobserved": -1})
        self.assertEqual(neg.returncode, 2)

    def test_blind_sweep_without_finalize_cannot_claim_verdict(self):
        run = self.start()
        req = self.expect_await(run, "blind_sweep")
        self.assertIn("lane_prompt", req)
        self.submit(run, "blind_sweep", {"outcome": "verdict", "coverage": "all", "reason": "-"})
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("BLIND_NO_VERDICT", out)
        self.assertIsNone(self.state(run)["c0"])

    def _fake_final(self, run: str) -> None:
        b = self.state(run)["blind"]
        path = Path(b["root"]) / b["run_id"] / "run.json"
        doc = json.loads(path.read_text())
        doc["final"] = {"clean": True, "manifest_hash": b["manifest_hash"]}
        path.write_text(json.dumps(doc))

    def test_blind_sweep_verdict_opens_c0(self):
        run = self.start()
        self.expect_await(run, "blind_sweep")
        self._fake_final(run)
        self.submit(run, "blind_sweep", {"outcome": "verdict", "coverage": "all", "reason": "-"})
        self.expect_await(run, "ripple")
        self.assertIsNotNone(self.state(run)["c0"])

    def test_target_edit_during_sweep_is_an_order_violation(self):
        run = self.start()
        self.expect_await(run, "blind_sweep")
        self._fake_final(run)
        (self.repo / "keep.txt").write_text("edited mid-sweep\n")
        self.submit(run, "blind_sweep", {"outcome": "verdict", "coverage": "all", "reason": "-"})
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("ORDER", out)

    def test_bootstrap_allows_c0(self):
        run = self.start()
        self.expect_await(run, "blind_sweep")
        self.submit(run, "blind_sweep", {"outcome": "bootstrap", "coverage": "partial",
                                         "reason": "primitive fix"})
        self.expect_await(run, "ripple")


class Verification(RikaCase):
    def _through_cleanup(self, run: str, **ripple) -> None:
        self.expect_await(run, "ripple")
        ripple.get("act", lambda: None)()
        self.answer_pass(run, "ripple", status="RAN",
                         removed_identifiers=ripple.get("ids", []))
        self.expect_await(run, "supersession")
        self.answer_pass(run, "supersession")
        self.expect_await(run, "deadcode")
        self.answer_pass(run, "deadcode")

    def test_new_red_after_deletion_blocks(self):
        run = self.start("--skip-blind-sweep", "x", "--verify-cmd", "test -f keep.txt")
        self._through_cleanup(run, act=lambda: (self.repo / "keep.txt").unlink())
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("VERIFY_RED", out)
        self.assertIn("keep.txt", out)

    def test_red_baseline_without_comparable_failures_is_unknown(self):
        run = self.start("--skip-blind-sweep", "x", "--verify-cmd", "false")
        self._through_cleanup(run, act=lambda: (self.repo / "keep.txt").unlink())
        self.expect_await(run, "disposition")
        self.assertEqual(self.state(run)["passes"]["検証"]["status"], "UNKNOWN")

    def test_grep_fallback_finds_residue(self):
        run = self.start("--skip-blind-sweep", "x")
        self._through_cleanup(run, ids=["foo_func"])
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("VERIFY_RESIDUE", out)

    def test_grep_fallback_passes_when_identifier_is_gone(self):
        run = self.start("--skip-blind-sweep", "x")
        self._through_cleanup(run, ids=["foo_func"],
                              act=lambda: (self.repo / "mod.py").write_text("x = 1\n"))
        self.expect_await(run, "disposition")
        self.assertEqual(self.state(run)["passes"]["検証"]["status"], "CLEAN")

    def test_no_structural_change_skips_verify(self):
        run = self.start("--skip-blind-sweep", "x")
        self._through_cleanup(run, act=lambda: (self.repo / "notes.md").write_text("n\n"))
        self.expect_await(run, "disposition")
        self.assertEqual(self.state(run)["passes"]["検証"]["status"], "SKIPPED")

    def test_in_place_code_edit_is_verified(self):
        run = self.start("--skip-blind-sweep", "x", "--verify-cmd", "grep -q 'return 1' mod.py")
        self._through_cleanup(run, act=lambda: (self.repo / "mod.py").write_text(
            "def foo_func():\n    return 2\n"))
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("VERIFY_RED", out)


class Flow(RikaCase):
    def test_deadcode_reintroduction_reruns_ripple_once(self):
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.answer_pass(run, "ripple")
        self.expect_await(run, "supersession")
        self.answer_pass(run, "supersession")
        self.expect_await(run, "deadcode")
        self.answer_pass(run, "deadcode", reintroduced_inconsistency=True)
        self.expect_await(run, "ripple_rerun")
        self.answer_pass(run, "ripple_rerun")
        self.expect_await(run, "disposition")

    def test_skill_doc_in_scope_opens_skill_shape(self):
        sk = self.repo / "skills" / "demo"
        (sk / "reference").mkdir(parents=True)
        (sk / "SKILL.md").write_text("---\nname: demo\ndescription: d\n---\nBody\n")
        (sk / "reference" / "r.md").write_text("# r\n")
        run = self.start("--only", "skill-shape")
        req = self.expect_await(run, "skill_shape")
        self.assertIn("skills/demo/SKILL.md", req["docs"])
        self.assertIn(str(sk), req["shape_gate"])
        s = self.state(run)
        self.assertEqual(s["passes"]["blind-sweep"]["status"], "SKIPPED")
        self.assertEqual(s["passes"]["ripple"]["status"], "SKIPPED")
        self.assertEqual(s["passes"]["leak-check"]["status"], "SKIPPED")

    def test_disposition_ref_must_exist(self):
        run = self.start("--skip-blind-sweep", "x", "--disable", "cleanup")
        self.expect_await(run, "disposition")
        self.submit(run, "disposition", {"destination": "decision", "ref": "d-x-1", "note": "-"})
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("DISPOSITION", out)

    def test_interrupted_commit_is_recovered_from_trailers(self):
        (self.repo / "dirty.txt").write_text("dirty\n")
        run = self.start("--skip-blind-sweep", "x")
        # Simulate a crash after git commit and before the state recorded C0.
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"c0\n\nRika-Run: {run}\nRika-Phase: C0\n")
        st = self.state(run)
        st["pending"] = "C0"
        st["cursor"] = 4
        st["gate"] = "disabled"
        st["answers"]["concurrency"] = {"proceed": True, "owner_words": "-"}
        (self.tmp / "state" / run / "state.json").write_text(json.dumps(st))
        self.expect_await(run, "ripple")
        self.assertEqual(self.state(run)["c0"], self.git("rev-parse", "HEAD").strip())
        self.assertFalse(self.state(run)["c0_seed"])


if __name__ == "__main__":
    unittest.main()


class HookPreflight(RikaCase):
    def test_red_hook_blocks_before_any_commit(self):
        (self.codes / "hook").write_text("1")
        (self.repo / "dirty.txt").write_text("dirty\n")
        head = self.git("rev-parse", "HEAD")
        run = self.start("--skip-blind-sweep", "x")
        code, out = self.next(run)
        self.assertEqual(code, 1)
        self.assertIn("HOOK_PREFLIGHT", out)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertIsNone(self.state(run)["c0"])

    def test_hook_sees_the_c0_set_and_the_real_index_is_untouched(self):
        seen = self.tmp / "seen.txt"
        hook = self.tmp / "hook.sh"
        hook.write_text(f'#!/bin/sh\ngit diff --cached --name-only > "{seen}"\n')
        self.env["RIKA_HOOK"] = f"sh {hook}"
        (self.repo / "dirty.txt").write_text("dirty\n")
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.assertIn("dirty.txt", seen.read_text())
        self.assertIn("hook preflight: CLEAN", self.rika("report", run).stdout)


class Candidates(RikaCase):
    def _remove_foo(self) -> None:
        (self.repo / "caller.md").write_text("call foo_func here\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "caller")
        (self.repo / "mod.py").write_text("def other_func():\n    return 2\n")
        self.git("commit", "-q", "-am", "drop foo_func")

    def test_supersession_proposes_a_removed_name_still_referenced(self):
        self._remove_foo()
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.answer_pass(run, "ripple")
        req = self.expect_await(run, "supersession")
        names = {(c["kind"], c["name"]) for c in req["candidates"]}
        self.assertIn(("identifier", "foo_func"), names)
        hit = next(c for c in req["candidates"] if c["name"] == "foo_func")
        self.assertTrue(any(h.startswith("caller.md:") for h in hit["hits"]))
        self.assertTrue(Path(req["candidates_file"]).is_file())

    def test_answer_must_cover_every_candidate_and_unobserved_is_computed(self):
        self._remove_foo()
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.answer_pass(run, "ripple")
        self.expect_await(run, "supersession")
        full = self.cleanup_answer(run, "supersession")
        self.assertTrue(full["candidates"])
        short = {**full, "candidates": {}}
        p = self.submit(run, "supersession", short)
        self.assertEqual(p.returncode, 2)
        self.assertIn("missing", p.stderr)
        p = self.submit(run, "supersession", {**full, "unobserved": 0})
        self.assertEqual(p.returncode, 2)
        self.assertIn("computed", p.stderr)
        first = next(iter(full["candidates"]))
        p = self.submit(run, "supersession", {**full, "candidates": {
            **full["candidates"], first: {"disposition": "unobserved", "note": ""}}})
        self.assertEqual(p.returncode, 2)
        acted = {**full, "candidates": {
            **full["candidates"], first: {"disposition": "acted", "note": "fixed"}}}
        p = self.submit(run, "supersession", acted)
        self.assertEqual(p.returncode, 2)
        self.assertIn("CLEAN", p.stderr)
        ok = {**full, "extra_unobserved": 2, "unobserved_detail": "intent untraced x2",
              "candidates": {**full["candidates"],
                             first: {"disposition": "unobserved", "note": "cross-repo"}}}
        p = self.submit(run, "supersession", ok)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.expect_await(run, "deadcode")
        row = self.state(run)["passes"]["supersession"]
        self.assertEqual(row["unobserved"], 3)
        self.assertIn("unobserved 1", row["summary"])

    def test_deadcode_proposes_an_unreferenced_file(self):
        (self.repo / "lonely.py").write_text("def lonely_fn():\n    return 0\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "lonely")
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.answer_pass(run, "ripple")
        self.expect_await(run, "supersession")
        self.answer_pass(run, "supersession")
        req = self.expect_await(run, "deadcode")
        self.assertIn(("file", "lonely.py"),
                      {(c["kind"], c["name"]) for c in req["candidates"]})


class RippleParse(unittest.TestCase):
    def test_drift_output_becomes_one_candidate_per_pair(self):
        sys.path.insert(0, str(RIKA.parent))
        import candidates
        out = ("drift: doc-code 協調ドリフト候補 1 件(...)\n"
               "  scripts/a.py\n"
               "    ↳ 参照 doc(未変更・3回参照): docs/a.md\n"
               "    ↳ 参照 doc(未変更・1回参照): README.md\n")
        got = candidates.ripple(out)
        self.assertEqual([(c["mechanism"], c["doc"], c["refs"]) for c in got],
                         [("scripts/a.py", "docs/a.md", 3),
                          ("scripts/a.py", "README.md", 1)])
        self.assertEqual(got[0]["id"], candidates.cid("R", "pair", "scripts/a.py", "docs/a.md"))
        self.assertEqual(candidates.ripple("drift: 候補なし\n"), [])


class VerifyCommand(RikaCase):
    def test_package_test_script_wins_over_a_tests_directory(self):
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "index.ts").write_text("// ts\n")
        (self.repo / "package.json").write_text('{"scripts": {"test": "true"}}\n')
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "ts")
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.assertEqual(self.state(run)["baseline"]["cmd"], "npm test --silent")

    def test_a_tests_directory_without_python_is_not_pytest(self):
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "index.ts").write_text("// ts\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "ts")
        run = self.start("--skip-blind-sweep", "x")
        self.expect_await(run, "ripple")
        self.assertIsNone(self.state(run)["baseline"])


class DeadcodeGenerator(unittest.TestCase):
    def test_test_files_are_not_candidates_and_ts_exports_are(self):
        sys.path.insert(0, str(RIKA.parent))
        import candidates
        with tempfile.TemporaryDirectory() as td:
            r = Path(os.path.realpath(td))
            env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
            (r / "src").mkdir()
            (r / "src" / "a.spec.ts").write_text("import { used } from './used.ts';\n")
            (r / "src" / "used.ts").write_text("export function used () {}\n"
                                               "export function orphanFn () {}\n")
            subprocess.run(["git", "-C", str(r), "init", "-q"], env=env, check=True)
            subprocess.run(["git", "-C", str(r), "add", "-A"], env=env, check=True)
            got, skipped, _ = candidates.deadcode(r, r)
        names = {(c["kind"], c["name"]) for c in got}
        self.assertNotIn(("file", "src/a.spec.ts"), names)
        self.assertIn(("definition", "orphanFn"), names)
        self.assertNotIn(("definition", "used"), names)
        self.assertEqual(skipped, 0)
