"""PostToolUse ai-tone hook ── what it fires on, and what it must stay silent on.

The hook replaced the skill on 2026-08-06 (d-ah-20260806-006). Its whole risk is
the predicate: it fires on every Edit and Write in the session, so a wrong test
either buries the owner or never speaks. Four obligations are pinned here.

- A Japanese prose deliverable outside every git tree is flagged, and the flags
  are deposited rather than left in the message ── a flag that exists only in
  chat cannot carry an owner verdict later.
- The same file inside a git working tree is silent. That is the whole reason
  the harness's own SKILL.md and decisions units do not fire it.
- Coverage below the floor reports that it did not judge. Never zero flags on
  prose that was not read: clean and unread must not look the same.
- Nothing it cannot read stops a session.

unittest.TestCase classes deliberately: `python3 -m unittest discover -s tests`
collects nothing from bare pytest-style functions, so a file written that way
would pass by never running.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOOK = REPO / "harness" / "hooks" / "ai_tone.py"

SILENT = 0
SPOKE = 2

EM = "—"

# Two owner-origin rules exist (bold and the em dash), and this specimen carries
# the em dash. Long enough to clear the 100-character CJK floor.
FLAGGED_JA = (
    "この文書は所有者に渡す成果物である。" + EM + "書き出しの一行はここで切れる。\n\n"
    "本文は日本語で書かれていて、読む相手は人間である。表の見出しと本文の間に"
    "区切りを置くとき、装飾の記号を使うと文の型が壊れることがある。ここでは"
    "その型を検出できるかどうかだけを見ている。長さは仮名と漢字の下限を超える"
    "ために取ってあり、内容そのものに意味はない。もう一文足しておくと、"
    "抽出の単位が段落で切れることも確かめられる。\n"
)

# Japanese the extractor cannot reach, used to break the coverage floor.
FLAGGED_DRAFT = (
    "この段落は下書きのまま残っている。読み手に見えないところに日本語が"
    "積み上がっていて、書き手はそれを読んだつもりでいる。実際には抽出器が"
    "一度も触れていない。"
)

CLEAN_EN = (
    "This deliverable is written in English end to end, so the Japanese "
    "dictionary has nothing to look at and the hook must stay silent.\n"
)


class HookCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.work = Path(self.tmp.name) / "work"
        self.work.mkdir()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name: str, text: str, root: Path | None = None) -> Path:
        path = (root or self.work) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def fire(self, path: Path) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["HOME"] = str(self.home)
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps({
                "hook_event_name": "PostToolUse",
                "tool_name": "Write",
                "tool_input": {"file_path": str(path)},
            }),
            capture_output=True,
            text=True,
            env=env,
        )

    def deposits(self) -> list[Path]:
        vault = self.home / "research" / "ai-tone"
        if not vault.exists():
            return []
        return sorted(vault.rglob("*.flags.json"))


class WhatItFiresOn(HookCase):
    def test_a_japanese_deliverable_outside_git_is_flagged(self):
        proc = self.fire(self.write("report.md", FLAGGED_JA))
        self.assertEqual(proc.returncode, SPOKE, proc.stderr)
        self.assertIn("report.md", proc.stderr)

    def test_the_flags_are_deposited_not_only_printed(self):
        self.fire(self.write("report.md", FLAGGED_JA))
        found = self.deposits()
        self.assertEqual(len(found), 1, [str(p) for p in found])
        flags = json.loads(found[0].read_text(encoding="utf-8"))
        self.assertTrue(flags)
        self.assertTrue(all("rule" in f and "origin" in f for f in flags))

    def test_html_is_read_as_well_as_markdown(self):
        page = "<html><body><p>%s</p></body></html>" % FLAGGED_JA
        proc = self.fire(self.write("page.html", page))
        self.assertEqual(proc.returncode, SPOKE, proc.stderr)


class WhatItStaysSilentOn(HookCase):
    def test_a_file_inside_a_git_working_tree_is_silent(self):
        repo = Path(self.tmp.name) / "repo"
        (repo / ".git").mkdir(parents=True)
        proc = self.fire(self.write("report.md", FLAGGED_JA, root=repo))
        self.assertEqual(proc.returncode, SILENT, proc.stderr)
        self.assertEqual(self.deposits(), [])

    def test_a_nested_path_inside_a_git_tree_is_also_silent(self):
        repo = Path(self.tmp.name) / "repo2"
        (repo / ".git").mkdir(parents=True)
        proc = self.fire(
            self.write("docs/deep/report.md", FLAGGED_JA, root=repo))
        self.assertEqual(proc.returncode, SILENT, proc.stderr)

    def test_a_git_file_marker_counts_as_a_working_tree(self):
        # A linked worktree and a submodule leave a `.git` file, not a
        # directory. Reading only directories would fire inside both.
        repo = Path(self.tmp.name) / "linked"
        repo.mkdir()
        (repo / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
        proc = self.fire(self.write("report.md", FLAGGED_JA, root=repo))
        self.assertEqual(proc.returncode, SILENT, proc.stderr)

    def test_prose_with_no_japanese_is_silent(self):
        proc = self.fire(self.write("report.md", CLEAN_EN))
        self.assertEqual(proc.returncode, SILENT, proc.stderr)

    def test_a_source_file_is_silent_whatever_it_contains(self):
        proc = self.fire(self.write("script.py", "# " + FLAGGED_JA))
        self.assertEqual(proc.returncode, SILENT, proc.stderr)

    def test_japanese_prose_with_no_flag_is_silent(self):
        clean = FLAGGED_JA.replace(EM, "、")
        proc = self.fire(self.write("clean.md", clean))
        self.assertEqual(proc.returncode, SILENT, proc.stderr)
        self.assertEqual(self.deposits(), [])


class ItSaysEachThingOnce(HookCase):
    def test_the_same_content_is_not_flagged_twice(self):
        path = self.write("report.md", FLAGGED_JA)
        first = self.fire(path)
        second = self.fire(path)
        self.assertEqual(first.returncode, SPOKE, first.stderr)
        self.assertEqual(second.returncode, SILENT, second.stderr)
        self.assertEqual(len(self.deposits()), 1)

    def test_changed_content_is_flagged_again(self):
        path = self.write("report.md", FLAGGED_JA)
        self.fire(path)
        path.write_text(FLAGGED_JA + "追記の一段落を足した。" + EM + "まだ残る。\n",
                        encoding="utf-8")
        again = self.fire(path)
        self.assertEqual(again.returncode, SPOKE, again.stderr)
        self.assertEqual(len(self.deposits()), 2)

    def test_a_torn_seen_trace_is_reported_and_does_not_stop_the_run(self):
        state = self.home / ".local" / "state" / "agent-harness" / "ai-tone"
        state.mkdir(parents=True)
        (state / "seen.json").write_text("{not json", encoding="utf-8")
        proc = self.fire(self.write("report.md", FLAGGED_JA))
        self.assertEqual(proc.returncode, SPOKE, proc.stderr)
        self.assertIn("seen trace", proc.stderr)


class UnreadThingsAreNotCalledClean(HookCase):
    def test_coverage_below_the_floor_says_it_did_not_judge(self):
        # Most of the Japanese here sits in a commented-out earlier draft and
        # in a stylesheet, neither of which the extractor reaches. The body it
        # can read is one sentence, so a bare "no flags" would have been a
        # claim about prose nobody looked at. String literals inside <script>
        # are deliberately not used: those the extractor does read.
        buried = ("<html><head><style>/* %s */</style></head>"
                  "<body><p>読める本文はここだけ。</p>\n<!-- %s -->\n"
                  "</body></html>" % (FLAGGED_DRAFT, FLAGGED_DRAFT))
        proc = self.fire(self.write("mock.html", buried))
        self.assertEqual(proc.returncode, SPOKE, proc.stderr)
        self.assertIn("NOT judged", proc.stderr)
        self.assertEqual(self.deposits(), [])


class NothingItCannotReadStopsTheSession(HookCase):
    def test_a_missing_file_is_silent(self):
        proc = self.fire(self.work / "gone.md")
        self.assertEqual(proc.returncode, SILENT, proc.stderr)

    def test_a_payload_that_is_not_json_is_silent(self):
        env = dict(os.environ)
        env["HOME"] = str(self.home)
        proc = subprocess.run([sys.executable, str(HOOK)], input="not json",
                              capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, SILENT, proc.stderr)

    def test_a_payload_with_no_file_path_is_silent(self):
        env = dict(os.environ)
        env["HOME"] = str(self.home)
        proc = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps({"hook_event_name": "PostToolUse",
                              "tool_name": "Bash",
                              "tool_input": {"command": "ls"}}),
            capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, SILENT, proc.stderr)


if __name__ == "__main__":
    unittest.main()
