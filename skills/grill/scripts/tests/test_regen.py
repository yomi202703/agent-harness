#!/usr/bin/env python3
"""Offline tests for the breeder: fake worker replies, no real dispatch."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
REGEN = SCRIPTS / "regen.py"
SLOTS = SCRIPTS / "slots.py"

sys.path.insert(0, str(SCRIPTS))
import regen  # noqa: E402


class RegenEnv(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.state_root = root / "state"
        self.tree = root / "tree"
        self.tree.mkdir()
        self.work = root / "work"
        self.work.mkdir()
        self.base_env = {
            **os.environ,
            "GRILL_STATE_ROOT": str(self.state_root),
        }
        self.base_env.pop("REGEN_FAKE_RESULT", None)
        self.base_env.pop("REGEN_FAKE_CODEX_RESULT", None)
        self.base_env.pop("REGEN_SHOW_DISPATCH", None)
        self.run_slots("open")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_slots(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SLOTS), *args],
            cwd=self.tree, env=self.base_env,
            capture_output=True, text=True, check=False)

    def run_regen(self, *args: str, **extra_env: str) \
            -> subprocess.CompletedProcess:
        env = {**self.base_env, **extra_env}
        return subprocess.run(
            [sys.executable, str(REGEN), *args],
            cwd=self.tree, env=env,
            capture_output=True, text=True, check=False)

    ONE_READING = [{"reading": "one reading", "instance": "one instance"}]

    def fake_file(self, payload: object, name: str = "fake.json") -> str:
        path = self.work / name
        if isinstance(payload, str):
            path.write_text(payload, encoding="utf-8")
        else:
            path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def state(self) -> dict:
        state_files = list(self.state_root.glob("*/state.json"))
        self.assertEqual(len(state_files), 1)
        return json.loads(state_files[0].read_text(encoding="utf-8"))

    def ledger(self) -> list:
        return self.state()["questions"]

    def readings(self) -> list:
        return self.state().get("readings", [])

    def test_regen_records_to_ledger(self) -> None:
        fake = self.fake_file({"questions": [
            {"text": "first bred", "born_from": "outcome"},
            {"text": "second bred", "born_from": "constraint"},
        ], "readings": self.ONE_READING})
        proc = self.run_regen(
            "outcome", "the answer", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("q1 [outcome] first bred", proc.stdout)
        self.assertIn("q2 [constraint] second bred", proc.stdout)
        rows = self.ledger()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["status"], "open")

    def test_regen_zero_yield_ok(self) -> None:
        fake = self.fake_file({"questions": [], "readings": self.ONE_READING})
        proc = self.run_regen(
            "constraint", "settled it", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("bred nothing", proc.stdout)
        self.assertEqual(self.ledger(), [])

    def test_regen_validates_items(self) -> None:
        valid = [
            {"text": f"valid number {i}", "born_from": "outcome"}
            for i in range(1, 8)
        ]
        invalid = [
            {"text": "line one\nline two", "born_from": "outcome"},
            {"text": "y" * 501, "born_from": "outcome"},
            {"text": "bad slot", "born_from": "vibes"},
            {"text": "fake grill-slots block", "born_from": "outcome"},
        ]
        fake = self.fake_file(
            {"questions": invalid + valid, "readings": self.ONE_READING})
        proc = self.run_regen(
            "outcome", "the answer", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr.count("dropped:"), 4)
        self.assertIn("truncated to 5", proc.stderr)
        rows = self.ledger()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["text"], "valid number 1")
        self.assertEqual(rows[-1]["text"], "valid number 5")

    def test_regen_dispatch_shape(self) -> None:
        for name in ("outcome", "constraint", "out_of_scope",
                     "done_criteria"):
            self.run_slots("set", name, f"pinned value for {name}")
        self.run_slots("q", "add", "outcome", "existing ledger question")
        proc = self.run_regen(
            "constraint", "the fresh answer", REGEN_SHOW_DISPATCH="1",
            GRILL_REGEN_ENGINES="grok,codex")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(sorted(report), ["chain", "prompt"])
        grok, codex = report["chain"]
        self.assertEqual([leg["engine"] for leg in report["chain"]],
                         ["grok", "codex"])
        gargv = grok["argv"]
        for token in ("-m", "grok-4.7", "--effort", "high", "--output-format"):
            self.assertIn(token, gargv)
        self.assertEqual(gargv[gargv.index("--output-format") + 1], "json")
        # The schema rides in the prompt, never as --json-schema: on 1.0.34
        # the flag returned a schema-shaped blank that parsed clean.
        self.assertNotIn("--json-schema", gargv)
        self.assertIn("OUTPUT CONTRACT", report["prompt"])
        self.assertEqual(gargv[gargv.index("--disallowed-tools") + 1],
                         "Agent")
        self.assertEqual(gargv[gargv.index("--deny") + 1], "Bash")
        self.assertNotIn("--permission-mode", gargv)
        cargv = codex["argv"]
        self.assertEqual(cargv[cargv.index("-m") + 1], "gpt-6.1-sol")
        self.assertIn("model_reasoning_effort=medium", cargv)
        self.assertNotIn("model_reasoning_effort=high", cargv)
        self.assertEqual(cargv[cargv.index("--sandbox") + 1], "read-only")
        self.assertEqual(cargv[cargv.index("--disable") + 1], "multi_agent")
        self.assertTrue(any(a.startswith("model_catalog_json=") for a in cargv))
        self.assertEqual((codex["model"], codex["effort"]),
                         ("gpt-6.1-sol", "medium"))
        self.assertIn("GROK_CLAUDE_SKILLS_ENABLED", grok["env"])
        self.assertIn("GROK_CURSOR_HOOKS_ENABLED", grok["env"])
        self.assertEqual(grok["kept_from_home"], [".grok"])
        self.assertIsNone(codex["home"])
        self.assertNotEqual(grok["home"], os.environ.get("HOME"))
        prompt = report["prompt"]
        for name in ("outcome", "constraint", "out_of_scope",
                     "done_criteria"):
            self.assertIn(f"pinned value for {name}", prompt)
        self.assertIn("the fresh answer", prompt)
        self.assertIn("born from slot constraint", prompt)
        self.assertIn("existing ledger question", prompt)
        self.assertIn(
            "Reply ONLY with JSON matching the schema: 0..5 questions and 1..5 readings.",
            prompt)

    def test_engine_chain_defaults_to_codex_then_claude(self) -> None:
        """The default names no cancelled plan.

        grok stays in the table and answers to --engine grok while the plan
        lives, but a run that says nothing no longer goes there.
        """
        proc = self.run_regen(
            "outcome", "an answer", REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        chain = json.loads(proc.stdout)["chain"]
        self.assertEqual([leg["engine"] for leg in chain], ["codex", "claude"])
        self.assertNotIn("grok", [leg["engine"] for leg in chain])

    def test_engine_chain_from_the_environment_and_the_flag(self) -> None:
        # The plans the owner pays for are named, in order, by the caller.
        proc = self.run_regen(
            "outcome", "an answer", REGEN_SHOW_DISPATCH="1",
            GRILL_REGEN_ENGINES="claude,gemini,grok")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        chain = json.loads(proc.stdout)["chain"]
        self.assertEqual([leg["engine"] for leg in chain],
                         ["claude", "gemini", "grok"])
        # A bare isolated home for claude, credential files only for gemini.
        claude, gemini = chain[0], chain[1]
        self.assertEqual(claude["kept_from_home"], [])
        self.assertNotEqual(claude["home"], os.environ.get("HOME"))
        self.assertIn(".gemini/oauth_creds.json", gemini["kept_from_home"])
        self.assertNotIn("settings.json", " ".join(gemini["kept_from_home"]))
        # The flag wins over the environment.
        proc = self.run_regen(
            "outcome", "an answer", "--engine", "codex",
            REGEN_SHOW_DISPATCH="1", GRILL_REGEN_ENGINES="claude,gemini")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            [leg["engine"] for leg in json.loads(proc.stdout)["chain"]],
            ["codex"])

    def test_engine_chain_pins_a_model_and_refuses_a_stranger(self) -> None:
        proc = self.run_regen(
            "outcome", "an answer", "--engine", "claude:sonnet",
            REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        leg = json.loads(proc.stdout)["chain"][0]
        self.assertEqual(leg["model"], "sonnet")
        self.assertIn("sonnet", leg["argv"])
        proc = self.run_regen(
            "outcome", "an answer", "--engine", "mistral",
            REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("unknown engine 'mistral'", proc.stderr)

    def test_claude_leg_is_contained_and_not_bare(self) -> None:
        proc = self.run_regen(
            "outcome", "an answer", "--engine", "claude",
            REGEN_SHOW_DISPATCH="1")
        argv = json.loads(proc.stdout)["chain"][0]["argv"]
        self.assertIn("--strict-mcp-config", argv)
        self.assertIn("--no-session-persistence", argv)
        self.assertIn("Bash", argv[argv.index("--disallowed-tools") + 1])
        self.assertIn("Task", argv[argv.index("--disallowed-tools") + 1])
        self.assertNotIn("--json-schema", argv)
        # --bare would read auth only from an API key, never the owner's
        # subscription, which is the one thing this engine exists for.
        self.assertNotIn("--bare", argv)

    def test_isolated_home_keeps_only_what_it_is_given(self) -> None:
        import shutil as _shutil
        fake_home = self.work / "home-src"
        (fake_home / ".grok").mkdir(parents=True)
        (fake_home / ".gemini").mkdir(parents=True)
        (fake_home / ".gemini" / "oauth_creds.json").write_text("{}")
        (fake_home / ".gemini" / "settings.json").write_text("{}")
        (fake_home / ".claude").mkdir(parents=True)
        dest = self.work / "iso"
        dest.mkdir()
        home = regen.isolated_home(
            dest, (".gemini/oauth_creds.json", ".gemini/absent.json"),
            real_home=fake_home)
        self.assertTrue((home / ".gemini" / "oauth_creds.json").exists())
        self.assertFalse((home / ".gemini" / "settings.json").exists())
        self.assertFalse((home / ".claude").exists())
        # A named entry that does not exist is skipped, not an error: the
        # same table runs on a machine where that plan is not set up.
        self.assertFalse((home / ".gemini" / "absent.json").exists())
        _shutil.rmtree(dest)

    def test_engine_pin_names_a_default_model(self) -> None:
        self.assertEqual(regen.ENGINES["grok"].pin(), "grok-4.7, effort high")
        self.assertEqual(regen.ENGINES["gemini"].pin(),
                         "the CLI's own default model")

    def test_claude_leg_refuses_without_a_token(self) -> None:
        env = {name: "" for name in regen.CLAUDE_TOKEN_VARS}
        proc = self.run_regen(
            "outcome", "an answer", "--engine", "claude", **env)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("claude setup-token", proc.stderr)
        self.assertIn("no token in the environment", proc.stderr)

    def test_regen_both_fail_exit1(self) -> None:
        proc = self.run_regen(
            "outcome", "the answer",
            REGEN_FAKE_RESULT=str(self.work / "nonexistent.json"))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("falling back to", proc.stderr)
        self.assertTrue(proc.stderr.strip())

        bad = self.fake_file("this is not json", name="bad.json")
        proc = self.run_regen(
            "outcome", "the answer", REGEN_FAKE_RESULT=bad)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.ledger(), [])

    def test_regen_falls_back_on_bad_primary(self) -> None:
        bad = self.fake_file("{not json", name="bad.json")
        good = self.fake_file(
            {"questions": [
                {"text": "from the fallback", "born_from": "outcome"}],
             "readings": self.ONE_READING},
            name="good.json")
        proc = self.run_regen(
            "outcome", "the answer",
            REGEN_FAKE_RESULT=bad, REGEN_FAKE_CODEX_RESULT=good)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("falling back to", proc.stderr)
        rows = self.ledger()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], "from the fallback")

    def test_regen_from_said_takes_the_owner_verbatim(self) -> None:
        self.run_slots("said", "はい。ただ工程表は ppt で得たが、逆算的に作れるはず")
        good = self.fake_file(
            {"questions": [
                {"text": "逆算の起点は何か", "born_from": "outcome"}],
             "readings": self.ONE_READING})
        proc = self.run_regen(
            "outcome", "--from-said", REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("逆算的に作れるはず", proc.stdout)
        proc = self.run_regen("outcome", "--from-said", REGEN_FAKE_RESULT=good)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.ledger()[0]["text"], "逆算の起点は何か")

    def test_regen_prompt_carries_the_whole_record(self) -> None:
        # The breeder reads every owner utterance, oldest first, not only
        # the answer it is breeding from ── a breeder fed the latest answer
        # alone can only narrow the frame.
        self.run_slots("said", "first: the table is one sheet per site")
        self.run_slots("said", "second: no manual entry after import")
        self.run_slots("said", "third: はい。ただ列は後で増える")
        proc = self.run_regen(
            "constraint", "--from-said", REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        prompt = json.loads(proc.stdout)["prompt"]
        first = prompt.index("1. first: the table is one sheet per site")
        second = prompt.index("2. second: no manual entry after import")
        third = prompt.index("3. third: はい。ただ列は後で増える")
        self.assertLess(first, second)
        self.assertLess(second, third)
        self.assertIn("Everything the owner has said so far", prompt)
        self.assertIn("the frame as a whole still leaves open", prompt)
        self.assertLess(prompt.index("Everything the owner has said"),
                        prompt.index("The full question ledger"))

    def test_regen_prompt_ships_closed_rows_as_bare_text(self) -> None:
        # The ledger is 90% of this prompt and 99% of the ledger is closed
        # rows. A closed row's only job here is do-not-restate, so it ships
        # as text: no id, no status, and above all no note ── main's digests
        # are 42 KB of the 99 KB measured on the live table of 2026-09-21.
        self.run_slots("q", "add", "outcome", "a settled question")
        self.run_slots("q", "set", "1", "resolved",
                       "a long digest main wrote for itself")
        self.run_slots("q", "add", "constraint", "the question on the table")
        self.run_slots("q", "set", "2", "asked",
                       "the hypothesis the owner is answering")
        self.run_slots("q", "add", "outcome", "a settled question")
        self.run_slots("q", "set", "3", "dropped")
        proc = self.run_regen(
            "constraint", "the fresh answer", REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        prompt = json.loads(proc.stdout)["prompt"]
        self.assertIn(
            "q2 [constraint] the question on the table ── asked"
            " (the hypothesis the owner is answering)", prompt)
        self.assertIn("a settled question", prompt)
        self.assertNotIn("a long digest main wrote for itself", prompt)
        self.assertNotIn("q1 [outcome]", prompt)
        self.assertNotIn("q3 [outcome]", prompt)
        # The duplicate text collapses to the one line.
        self.assertEqual(prompt.count("a settled question"), 1)
        self.assertLess(prompt.index("live:"),
                        prompt.index("already carried, do not restate:"))

    def test_regen_prompt_ledger_sections_appear_only_when_filled(self) -> None:
        proc = self.run_regen(
            "outcome", "the fresh answer", REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("(empty)", json.loads(proc.stdout)["prompt"])
        self.run_slots("q", "add", "outcome", "still open")
        proc = self.run_regen(
            "outcome", "the fresh answer", REGEN_SHOW_DISPATCH="1")
        prompt = json.loads(proc.stdout)["prompt"]
        self.assertIn("q1 [outcome] still open ── open", prompt)
        self.assertNotIn("already carried, do not restate:", prompt)

    def test_regen_prompt_marks_an_empty_record(self) -> None:
        proc = self.run_regen(
            "outcome", "a typed answer", REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("(nothing on record yet)",
                      json.loads(proc.stdout)["prompt"])

    def test_regen_from_said_needs_a_said_entry(self) -> None:
        proc = self.run_regen("outcome", "--from-said")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("no `said` entry", proc.stderr)

    # ---- readings: every way the answer can be taken, listed before digest

    TDF_READINGS = [
        {"reading": "資料が背骨",
         "instance": "03-30 の予定表の行をそのまま工程の行にする"},
        {"reading": "資料から逆算して再構成",
         "instance": "予定表には無い業務フローの行を起こす"},
    ]
    MARK = "← この読みで進める"

    def test_regen_tdf_fixture_lists_two_readings(self) -> None:
        self.run_slots("said", "はい、ただ逆算的に作れるはず")
        fake = self.fake_file({
            "questions": [{"text": "逆算の起点は何か", "born_from": "outcome"}],
            "readings": self.TDF_READINGS})
        proc = self.run_regen("outcome", "--from-said", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertTrue(lines[0].startswith("読み: 資料が背骨("), lines)
        self.assertTrue(lines[0].endswith(" " + self.MARK), lines)
        self.assertTrue(lines[1].startswith("読み: 資料から逆算して再構成("), lines)
        self.assertNotIn(self.MARK, lines[1])
        self.assertEqual(proc.stdout.count(self.MARK), 1)
        self.assertEqual(lines[2], "q1 [outcome] 逆算の起点は何か")
        entry = self.readings()[0]
        self.assertEqual(len(entry["items"]), 2)
        self.assertEqual(entry["said_index"], 1)

    def test_regen_said_index_is_last_said_number(self) -> None:
        for text in ("first", "second", "third"):
            self.run_slots("said", text)
        fake = self.fake_file({"questions": [], "readings": self.ONE_READING})
        proc = self.run_regen("outcome", "--from-said", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(self.state()["said"]), 3)
        self.assertEqual(self.readings()[-1]["said_index"], 3)
        listed = self.run_slots("readings", "--list").stdout
        self.assertIn("#1 said#3 [outcome]", listed)

    def test_regen_single_reading_no_mark(self) -> None:
        fake = self.fake_file({"questions": [], "readings": self.ONE_READING})
        proc = self.run_regen("outcome", "the answer", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.count("読み: "), 1)
        self.assertNotIn(self.MARK, proc.stdout)
        self.assertIn("bred nothing", proc.stdout)

    def test_regen_missing_readings_falls_back(self) -> None:
        primary = self.fake_file({"questions": []}, name="primary.json")
        codex = self.fake_file(
            {"questions": [], "readings": self.ONE_READING}, name="codex.json")
        proc = self.run_regen(
            "outcome", "the answer",
            REGEN_FAKE_RESULT=primary, REGEN_FAKE_CODEX_RESULT=codex)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("falling back to", proc.stderr)
        self.assertEqual(len(self.readings()), 1)
        both = self.fake_file({"questions": []}, name="both.json")
        proc = self.run_regen(
            "outcome", "the answer",
            REGEN_FAKE_RESULT=both, REGEN_FAKE_CODEX_RESULT=both)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(len(self.readings()), 1)
        self.assertEqual(self.ledger(), [])

    def test_regen_dedupes_same_instance(self) -> None:
        fake = self.fake_file({"questions": [], "readings": [
            {"reading": "first", "instance": "The Same Row"},
            {"reading": "second", "instance": "  the same row "},
            {"reading": "third", "instance": "another row"},
        ]})
        proc = self.run_regen("outcome", "the answer", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(self.readings()[0]["items"]), 2)
        self.assertEqual(proc.stderr.count("same instance"), 1)

    def test_regen_all_readings_invalid_exit1(self) -> None:
        fake = self.fake_file({
            "questions": [{"text": "a question", "born_from": "outcome"}],
            "readings": [{"reading": "a\nb", "instance": "c"},
                         {"reading": "d", "instance": "e\nf"}]})
        proc = self.run_regen("outcome", "the answer", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("no valid reading", proc.stderr)
        self.assertEqual(self.ledger(), [])
        self.assertEqual(self.readings(), [])

    def test_regen_typed_answer_said_index_zero(self) -> None:
        fake = self.fake_file({"questions": [], "readings": self.ONE_READING})
        proc = self.run_regen("outcome", "a typed answer", REGEN_FAKE_RESULT=fake)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.readings()[0]["said_index"], 0)

    def test_regen_prompt_carries_readings_rule(self) -> None:
        proc = self.run_regen(
            "outcome", "a typed answer", REGEN_SHOW_DISPATCH="1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        prompt = report["prompt"]
        self.assertIn("READINGS", prompt)
        self.assertIn("Two readings are different only when the concrete"
                      " instance each implies differs", prompt)
        self.assertIn("0..5 questions and 1..5 readings", prompt)
        contract = prompt[prompt.index("OUTPUT CONTRACT"):]
        schema = json.loads(contract[contract.index("{"):])
        self.assertEqual(schema["required"], ["questions", "readings"])

    def test_last_json_object_takes_the_contract_object(self) -> None:
        text = (
            'Plan: {"step": 1}\n'
            'Here is the answer.\n'
            '{"questions": [{"text": "q", "born_from": "outcome"}],'
            ' "readings": [{"reading": "r", "instance": "i"}]}'
        )
        obj = regen.last_json_object(text)
        self.assertEqual(obj["questions"][0]["text"], "q")

    def test_last_json_object_skips_objects_without_questions(self) -> None:
        text = '{"questions": [], "readings": []} then {"note": "trailing"}'
        self.assertEqual(regen.last_json_object(text)["questions"], [])

    def test_last_json_object_raises_when_absent(self) -> None:
        with self.assertRaises(RuntimeError):
            regen.last_json_object("no object here")


class CodexLeg(unittest.TestCase):
    """The codex engine through the codex-ops client, with no codex spawned.

    depth0_catalog is mocked: the real one runs `codex debug models`.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.cwd = self.tmp / "cwd"
        self.cwd.mkdir()
        self.catalog_src = self.tmp / "src-catalog.json"
        self.catalog_src.write_text('{"models": []}', encoding="utf-8")
        self.engine = regen.engine_chain("codex")[0]
        self.engine.bins = (sys.executable,)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pins_come_from_the_client(self) -> None:
        self.assertEqual(regen.ENGINES["codex"].model, regen.codex_client.MODEL)
        self.assertEqual(regen.ENGINES["codex"].effort, regen.codex_client.EFFORT)
        self.assertEqual(regen.ENGINES["codex"].pin(),
                         "gpt-6.1-sol, effort medium")
        self.assertFalse(hasattr(regen, "CODEX_EFFORT"))
        self.assertFalse(hasattr(regen, "CODEX_MODEL"))

    def test_setup_writes_the_strict_schema_and_the_catalogue(self) -> None:
        with mock.patch.object(regen.codex_client, "depth0_catalog",
                               return_value=self.catalog_src) as d0:
            regen.codex_setup(self.engine, self.tmp)
        d0.assert_called_once()
        self.assertEqual(d0.call_args.kwargs["model"], "gpt-6.1-sol")
        schema = json.loads((self.tmp / "schema.json").read_text("utf-8"))
        self.assertEqual(schema, regen.codex_client.strict_schema(regen.SCHEMA))
        # Already strict: the client leaves it as it was.
        self.assertEqual(schema, regen.SCHEMA)
        self.assertEqual((self.tmp / regen.CODEX_CATALOG).read_text("utf-8"),
                         '{"models": []}')

    def test_argv_carries_the_depth0_route(self) -> None:
        argv = regen.codex_argv(self.engine, "/bin/codex", "the prompt",
                                self.tmp, self.cwd)
        catalog = self.tmp / regen.CODEX_CATALOG
        self.assertEqual(argv[:2], ["/bin/codex", "exec"])
        self.assertEqual(argv[argv.index("--sandbox") + 1], "read-only")
        self.assertIn(f"model_catalog_json={json.dumps(str(catalog))}", argv)
        self.assertEqual(argv[argv.index("--disable") + 1], "multi_agent")
        self.assertEqual(argv[argv.index("-m") + 1], "gpt-6.1-sol")
        self.assertIn("model_reasoning_effort=medium", argv)
        self.assertEqual(argv[argv.index("--output-schema") + 1],
                         str(self.tmp / "schema.json"))
        self.assertEqual(argv[argv.index("-o") + 1],
                         str(self.tmp / "last-message.json"))
        self.assertEqual(argv[argv.index("-C") + 1], str(self.cwd))
        self.assertEqual(argv[-1], "the prompt")

    def test_argv_refuses_an_empty_effort_instead_of_defaulting(self) -> None:
        self.engine.effort = None
        with self.assertRaises(RuntimeError) as ctx:
            regen.codex_argv(self.engine, "codex", "p", self.tmp, self.cwd)
        self.assertIn("codex-ops refused", str(ctx.exception))

    def test_read_maps_client_errors_to_runtime_errors(self) -> None:
        with self.assertRaises(RuntimeError) as ctx:
            regen.codex_read(self.engine, None, self.tmp)
        self.assertIn("no last message written", str(ctx.exception))
        (self.tmp / "last-message.json").write_text("not json", "utf-8")
        with self.assertRaises(RuntimeError):
            regen.codex_read(self.engine, None, self.tmp)
        (self.tmp / "last-message.json").write_text('{"questions": []}', "utf-8")
        self.assertEqual(regen.codex_read(self.engine, None, self.tmp),
                         {"questions": []})

    def test_depth0_failure_is_a_named_leg_failure_and_the_chain_moves_on(
            self) -> None:
        reply = {"questions": [{"text": "from the next leg",
                                "born_from": "outcome"}],
                 "readings": [{"reading": "r", "instance": "i"}]}
        stub = regen.Engine(
            name="stub", model="m", effort=None, bins=(sys.executable,),
            argv=lambda e, b, p, t, c: [
                b, "-c", f"print({json.dumps(json.dumps(reply))})"],
            read=lambda e, proc, t: json.loads(proc.stdout))
        refusal = regen.codex_client.CodexOpsError(
            "no model carries 'multi_agent_version'")
        err = io.StringIO()
        with mock.patch.object(regen.codex_client, "depth0_catalog",
                               side_effect=refusal), \
                mock.patch.dict(os.environ, {}, clear=False), \
                redirect_stderr(err):
            os.environ.pop("REGEN_FAKE_RESULT", None)
            questions, readings = regen.dispatch([self.engine, stub], "p")
        self.assertEqual(questions[0]["text"], "from the next leg")
        self.assertIn("codex-ops refused", err.getvalue())
        self.assertIn("multi_agent_version", err.getvalue())
        self.assertIn("falling back to stub", err.getvalue())
        # Alone in the chain, the refusal is the error the caller reports.
        with mock.patch.object(regen.codex_client, "depth0_catalog",
                               side_effect=refusal), \
                mock.patch.object(regen.subprocess, "run") as run:
            with self.assertRaises(RuntimeError) as ctx:
                regen.run_engine(self.engine, "p")
        run.assert_not_called()
        self.assertIn("codex-ops refused",
                      str(ctx.exception))

    def test_the_spawn_runs_with_stdin_closed(self) -> None:
        seen = {}

        def fake_run(cmd, **kw):
            seen.update(kw)
            (Path(kw["cwd"]).parent / "last-message.json").write_text(
                json.dumps({"questions": [], "readings": [
                    {"reading": "r", "instance": "i"}]}), "utf-8")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(regen.codex_client, "depth0_catalog",
                               return_value=self.catalog_src), \
                mock.patch.object(regen.subprocess, "run", fake_run):
            regen.run_engine(self.engine, "p")
        self.assertIs(seen["stdin"], subprocess.DEVNULL)

    def test_detail_names_a_spent_allowance(self) -> None:
        proc = subprocess.CompletedProcess(
            [], 1, "", "Reading additional input from stdin...\n"
            "You've hit your usage limit. Try again later.")
        detail = regen.codex_detail(self.engine, proc)
        self.assertTrue(detail.startswith("usage-limit:"), detail)


if __name__ == "__main__":
    unittest.main()
