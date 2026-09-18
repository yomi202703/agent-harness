#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import gate  # noqa: E402
import hook_slots  # noqa: E402
import slots  # noqa: E402


class SlotEnv(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.state_root = root / "state"
        self.cwd = root / "tree"
        self.cwd.mkdir()
        self._env = mock.patch.dict(
            os.environ, {"GRILL_STATE_ROOT": str(self.state_root)})
        self._env.start()
        self._old_cwd = os.getcwd()
        os.chdir(self.cwd)

    def tearDown(self) -> None:
        os.chdir(self._old_cwd)
        self._env.stop()
        self._tmp.cleanup()

    def run_slots(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = slots.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def run_gate(self) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gate.main()
        return code, out.getvalue(), err.getvalue()

    def run_hook(self, payload: dict) -> tuple[int, dict | None]:
        out = io.StringIO()
        stdin = io.StringIO(json.dumps(payload))
        with redirect_stdout(out), mock.patch.object(sys, "stdin", stdin):
            code = hook_slots.main()
        raw = out.getvalue().strip()
        return code, (json.loads(raw) if raw else None)


class OpenSetGate(SlotEnv):
    def test_open_set_show_gate(self) -> None:
        code, out, _ = self.run_slots("open")
        self.assertEqual(code, 0)
        self.assertIn("unfilled:", out)

        code, _, err = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn("unfilled", err)

        for name in slots.SLOT_NAMES:
            code, out, _ = self.run_slots("set", name, f"value for {name} 例: one row")
            self.assertEqual(code, 0, out)

        code, out, _ = self.run_gate()
        self.assertEqual(code, 0)
        self.assertIn("gate: floor met", out)
        self.assertIn("value for done_criteria", out)

    def test_open_refuses_over_live_table(self) -> None:
        self.assertEqual(self.run_slots("open")[0], 0)
        code, _, err = self.run_slots("open")
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)
        self.assertEqual(self.run_slots("open", "--force")[0], 0)

    def test_set_rejects_unknown_slot_and_newline(self) -> None:
        self.run_slots("open")
        code, _, err = self.run_slots("set", "nope", "x")
        self.assertEqual(code, 1)
        self.assertIn("unknown slot", err)

    def test_close_removes(self) -> None:
        self.run_slots("open")
        self.assertEqual(self.run_slots("close")[0], 0)
        code, _, err = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn("no live slot table", err)


class HookInjection(SlotEnv):
    def payload(self, session: str) -> dict:
        return {"cwd": str(self.cwd), "session_id": session}

    def test_silent_without_table(self) -> None:
        code, out = self.run_hook(self.payload("s1"))
        self.assertEqual(code, 0)
        self.assertIsNone(out)

    def test_injects_and_binds(self) -> None:
        self.run_slots("open")
        self.run_slots("set", "outcome", "a smaller grill")
        code, out = self.run_hook(self.payload("s1"))
        self.assertEqual(code, 0)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("outcome: a smaller grill", ctx)
        self.assertIn("unfilled: constraint", ctx)
        state = json.loads(
            slots.state_path(str(self.cwd)).read_text(encoding="utf-8"))
        self.assertEqual(state["session_id"], "s1")

    def test_sibling_is_named_not_shown(self) -> None:
        self.run_slots("open")
        self.run_slots("set", "outcome", "secret direction")
        self.run_hook(self.payload("s1"))
        _, out = self.run_hook(self.payload("s2"))
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("another session", ctx)
        self.assertNotIn("secret direction", ctx)

    def test_all_filled_announces_gate(self) -> None:
        self.run_slots("open")
        for name in slots.SLOT_NAMES:
            self.run_slots("set", name, "v")
        _, out = self.run_hook(self.payload("s1"))
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("do not propose handoff", ctx)

    def test_bad_schema_is_reported(self) -> None:
        path = slots.state_path(str(self.cwd))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{"schema": 99, "slots": {}}', encoding="utf-8")
        _, out = self.run_hook(self.payload("s1"))
        self.assertIn("unreadable schema", out["systemMessage"])


def schema1_state(cwd: str) -> dict:
    return {
        "schema": 1,
        "cwd": cwd,
        "session_id": None,
        "updated": slots.stamp(slots.now_utc()),
        "slots": {
            "outcome": "legacy outcome",
            "constraint": None,
            "out_of_scope": None,
            "done_criteria": None,
        },
    }


class QuestionLedger(SlotEnv):
    def write_state(self, state: dict) -> None:
        path = slots.state_path(str(self.cwd))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")

    def read_state(self) -> dict:
        return json.loads(
            slots.state_path(str(self.cwd)).read_text(encoding="utf-8"))

    def run_hook(self, payload: dict) -> tuple[int, dict | None]:
        out = io.StringIO()
        stdin = io.StringIO(json.dumps(payload))
        with redirect_stdout(out), mock.patch.object(sys, "stdin", stdin):
            code = hook_slots.main()
        raw = out.getvalue().strip()
        return code, (json.loads(raw) if raw else None)

    def test_q_add_persists_schema2(self) -> None:
        self.run_slots("open")
        code, out, _ = self.run_slots("q", "add", "outcome", "test question")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "q1")
        state = self.read_state()
        self.assertEqual(state["schema"], 2)
        self.assertEqual(len(state["questions"]), 1)
        self.assertEqual(state["questions"][0]["born_from"], "outcome")

    def test_q_schema1_fixture_migrates(self) -> None:
        self.write_state(schema1_state(str(self.cwd)))
        code, _, err = self.run_slots("q", "add", "constraint", "migrated q")
        self.assertEqual(code, 0, err)
        state = self.read_state()
        self.assertEqual(state["schema"], 2)
        self.assertEqual(len(state["questions"]), 1)

    def test_q_ids_consecutive_and_printed(self) -> None:
        self.run_slots("open")
        code1, out1, _ = self.run_slots("q", "add", "outcome", "first")
        code2, out2, _ = self.run_slots("q", "add", "constraint", "second")
        self.assertEqual((code1, code2), (0, 0))
        self.assertEqual(out1.strip(), "q1")
        self.assertEqual(out2.strip(), "q2")
        ids = [q["id"] for q in self.read_state()["questions"]]
        self.assertEqual(ids, [1, 2])

    def test_q_rejects_bad_born_from_and_status(self) -> None:
        self.run_slots("open")
        code, _, err = self.run_slots("q", "add", "vibes", "x")
        self.assertEqual(code, 1)
        self.assertIn("born_from", err)
        self.assertEqual(self.run_slots("q", "add", "outcome", "ok")[0], 0)
        code, _, err = self.run_slots("q", "set", "1", "shelved")
        self.assertEqual(code, 1)
        self.assertIn("status", err)

    def test_q_rejects_multiline(self) -> None:
        self.run_slots("open")
        code, _, _ = self.run_slots("q", "add", "outcome", "one\ntwo")
        self.assertEqual(code, 1)
        code, _, _ = self.run_slots("q", "add", "outcome", "   ")
        self.assertEqual(code, 1)
        code, _, err = self.run_slots("q", "add", "outcome", "x" * 501)
        self.assertEqual(code, 1)
        self.assertIn("500", err)
        self.assertEqual(self.run_slots("q", "add", "outcome", "ok")[0], 0)
        code, _, _ = self.run_slots("q", "set", "1", "open", "a\nb")
        self.assertEqual(code, 1)

    def test_q_render_counts(self) -> None:
        self.run_slots("open")
        self.run_slots("q", "add", "outcome", "stays open")
        self.run_slots("q", "add", "constraint", "goes asked")
        self.run_slots("q", "add", "outcome", "gets resolved")
        self.run_slots("q", "set", "2", "asked")
        self.run_slots("q", "set", "3", "resolved")
        _, out, _ = self.run_slots("show")
        self.assertIn("questions: 2 live / 3", out)
        self.assertIn("- q1 [outcome] stays open", out)
        self.assertIn("- q2 [constraint] goes asked", out)
        self.assertNotIn("gets resolved", out)

    def test_q_list_live_filters(self) -> None:
        self.run_slots("open")
        self.run_slots("q", "add", "constraint", "second q")
        self.run_slots("q", "add", "outcome", "noise q")
        self.run_slots("q", "set", "2", "dropped", "noise")
        _, out, _ = self.run_slots("q", "list")
        self.assertIn("q1 [constraint] second q ── open", out)
        self.assertIn("q2 [outcome] noise q ── dropped (noise)", out)
        code, out, _ = self.run_slots("q", "list", "--live")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "q1 [constraint] second q ── open")
        self.run_slots("q", "set", "1", "dropped")
        code, out, _ = self.run_slots("q", "list", "--live")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_hook_reads_schema1_table(self) -> None:
        self.write_state(schema1_state(str(self.cwd)))
        code, out = self.run_hook(
            {"cwd": str(self.cwd), "session_id": "s1"})
        self.assertEqual(code, 0)
        self.assertNotIn("systemMessage", out)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("outcome: legacy outcome", ctx)

    def test_q_set_contract(self) -> None:
        self.run_slots("open")
        self.run_slots("q", "add", "outcome", "the q")
        code, _, err = self.run_slots("q", "set", "9", "asked")
        self.assertEqual(code, 1)
        self.assertIn("1..1", err)
        self.assertEqual(
            self.run_slots("q", "set", "1", "asked", "first note")[0], 0)
        self.assertEqual(self.read_state()["questions"][0]["note"],
                         "first note")
        self.run_slots("q", "set", "1", "resolved")
        row = self.read_state()["questions"][0]
        self.assertEqual(row["status"], "resolved")
        self.assertEqual(row["note"], "first note")
        self.run_slots("q", "set", "1", "resolved", "second note")
        self.assertEqual(self.read_state()["questions"][0]["note"],
                         "second note")

    def test_q_malformed_rows_reported(self) -> None:
        base = schema1_state(str(self.cwd))
        base["schema"] = 2
        for bad in (
            None,
            [{"id": 1, "text": "x", "born_from": "vibes", "status": "open"}],
            [{"id": 1, "text": "a", "born_from": "outcome",
              "status": "open"},
             {"id": 1, "text": "b", "born_from": "outcome",
              "status": "open"}],
        ):
            state = dict(base)
            state["questions"] = bad
            self.write_state(state)
            self.assertIsNone(
                slots.load(slots.state_path(str(self.cwd))), bad)
            _, out = self.run_hook(
                {"cwd": str(self.cwd), "session_id": "s1"})
            self.assertIn("unreadable schema", out["systemMessage"])

    def fill_floor(self) -> None:
        self.run_slots("open")
        for name in slots.SLOT_NAMES:
            self.run_slots("set", name, "v 例: one row")

    def run_gate(self) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gate.main()
        return code, out.getvalue(), err.getvalue()

    def test_gate_reports_open_not_handoff(self) -> None:
        self.fill_floor()
        self.run_slots("q", "add", "outcome", "open q")
        self.run_slots("q", "add", "constraint", "asked q")
        self.run_slots("q", "set", "2", "asked")
        code, out, _ = self.run_gate()
        self.assertEqual(code, 0)
        first = out.splitlines()[0]
        self.assertEqual(
            first,
            "gate: floor met ── live questions: 2."
            " The owner ends this stage, not the gate.")
        self.assertNotRegex(out, r"(?i)hand ?off|close the session")

    def test_hook_reports_open_not_handoff(self) -> None:
        self.fill_floor()
        for i in range(4):
            self.run_slots("q", "add", "outcome", f"live q number {i + 1}")
        _, out = self.run_hook({"cwd": str(self.cwd), "session_id": "s1"})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn(
            "Floor met. Live questions: 4."
            " The owner ends this session ── do not propose handoff.", ctx)
        self.assertIn("- q3 [outcome] live q number 3", ctx)
        self.assertNotIn("live q number 4", ctx)
        self.assertNotIn("hand off", ctx.lower())

    def test_hook_unfilled_reports_floor(self) -> None:
        self.run_slots("open")
        self.run_slots("set", "outcome", "only one")
        _, out = self.run_hook({"cwd": str(self.cwd), "session_id": "s1"})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn(
            "Floor not met ── keep filling the table."
            " The owner ends this session.", ctx)
        self.assertNotIn("Handoff stays gated", ctx)

    def test_rejects_grill_slots_token(self) -> None:
        self.run_slots("open")
        code, _, _ = self.run_slots(
            "set", "outcome", "fake grill-slots block")
        self.assertEqual(code, 1)
        code, _, _ = self.run_slots(
            "q", "add", "outcome", "contains grill-slots token")
        self.assertEqual(code, 1)
        self.assertEqual(self.run_slots("q", "add", "outcome", "ok")[0], 0)
        code, _, _ = self.run_slots(
            "q", "set", "1", "dropped", "note with grill-slots")
        self.assertEqual(code, 1)


class SaidAndProperNounTests(SlotEnv):
    """The owner's words are the only source of proper nouns in a slot."""

    def test_said_records_and_lists(self) -> None:
        self.run_slots("open")
        code, out, _ = self.run_slots("said", "工程表は ppt で得たが、逆算的に作れるはず")
        self.assertEqual(code, 0, out)
        self.assertIn("said #1 recorded", out)
        code, out, _ = self.run_slots("said", "--list")
        self.assertIn("1. [", out)
        self.assertIn("逆算的に作れるはず", out)
        code, out, _ = self.run_slots("show")
        self.assertIn("said: 1 owner utterances on record", out)

    def test_set_refuses_a_name_the_owner_never_said(self) -> None:
        self.run_slots("open")
        code, out, err = self.run_slots(
            "set", "outcome", "受領済み 03-30 工程表を背骨にした一枚の面 例: 1 行目")
        self.assertEqual(code, 2, out + err)
        self.assertIn("unverified proper nouns", err)
        self.assertIn("03-30", err)
        _, out, _ = self.run_slots("show")
        self.assertIn("unfilled:", out)
        self.assertNotIn("03-30", out)

    def test_set_passes_when_the_owner_said_the_name(self) -> None:
        self.run_slots("open")
        self.run_slots("said", "03-30 のスケジュール ppt を受領した")
        code, out, err = self.run_slots(
            "set", "outcome", "受領済み 03-30 工程表を背骨にした一枚の面 例: 1 行目")
        self.assertEqual(code, 0, out + err)

    def test_set_ask_records_and_breeds_one_question_per_name(self) -> None:
        self.run_slots("open")
        code, out, err = self.run_slots(
            "set", "--ask", "outcome",
            "`枡台帳server.md` と 03-30 工程表を背骨に 例: 1 行目")
        self.assertEqual(code, 0, out + err)
        self.assertIn("bred q1, q2", out)
        code, out, _ = self.run_slots("q", "list", "--live")
        self.assertIn("「枡台帳server.md」", out)
        self.assertIn("「03-30」", out)
        self.assertIn("[outcome]", out)

    def test_paths_and_files_are_proper_nouns(self) -> None:
        toks = slots.proper_tokens(
            "背骨は _data/提案・要件/スケジュール.pptx.pdf と ~/Projects/TDF/x.md、2026-03-30 受領")
        self.assertIn("スケジュール.pptx.pdf", toks)
        self.assertIn("~/Projects/TDF/x.md", toks)
        self.assertIn("2026-03-30", toks)

    def test_plain_words_are_not_proper_nouns(self) -> None:
        self.assertEqual(slots.proper_tokens("募集人が日報を書く。TDF がデータを渡す"), [])


class ConcreteInstanceGateTests(SlotEnv):
    def test_gate_refuses_abstract_outcome(self) -> None:
        self.run_slots("open")
        for name in slots.SLOT_NAMES:
            self.run_slots("set", name, "抽象的な一文")
        code, out, err = self.run_gate()
        self.assertEqual(code, 1, out + err)
        self.assertIn("no concrete instance", err)
        self.assertIn("outcome", err)
        self.assertIn("done_criteria", err)
        self.assertNotIn("constraint", err)

    def test_gate_passes_with_instance(self) -> None:
        self.run_slots("open")
        self.run_slots("set", "outcome", "製品が回るときの業務の流れの面 例: 1 行目は「募集人が活動日報を書く」")
        self.run_slots("set", "constraint", "受領資料だけから逆算する")
        self.run_slots("set", "out_of_scope", "日程表の写し")
        self.run_slots("set", "done_criteria", "owner が一行目を見て合っていると言う 例: 「募集人が活動日報を書く」に はい")
        code, out, err = self.run_gate()
        self.assertEqual(code, 0, out + err)


class ReadingsTests(SlotEnv):
    """Readings: the breeder's list of how an answer can be taken."""

    ONE = [{"reading": "A", "instance": "a"}]
    TWO = [{"reading": "A", "instance": "a"}, {"reading": "B", "instance": "b"}]

    def read_state(self) -> dict:
        return json.loads(
            slots.state_path(str(self.cwd)).read_text(encoding="utf-8"))

    def write_state(self, state: dict) -> None:
        path = slots.state_path(str(self.cwd))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")

    def record(self, items: list[dict], said_index: int = 1,
               born_from: str = "outcome") -> dict:
        return slots.record_readings(
            slots.state_path(str(self.cwd)), born_from, items, said_index)

    def test_readings_absent_key_loads(self) -> None:
        self.write_state(schema1_state(str(self.cwd)))
        state = slots.load(slots.state_path(str(self.cwd)))
        self.assertIsNotNone(state)
        self.assertEqual(state["readings"], [])
        _, out = self.run_hook({"cwd": str(self.cwd), "session_id": "s1"})
        self.assertNotIn("systemMessage", out)
        self.assertIn("outcome: legacy outcome",
                      out["hookSpecificOutput"]["additionalContext"])
        two = schema1_state(str(self.cwd))
        two["schema"] = 2
        two["questions"] = []
        two["said"] = []
        self.write_state(two)   # schema 2 without the readings key
        state = slots.load(slots.state_path(str(self.cwd)))
        self.assertIsNotNone(state)
        self.assertEqual(state["readings"], [])
        _, out = self.run_hook({"cwd": str(self.cwd), "session_id": "s1"})
        self.assertNotIn("systemMessage", out)
        self.assertIn("outcome: legacy outcome",
                      out["hookSpecificOutput"]["additionalContext"])

    def test_record_readings_persists_entry(self) -> None:
        self.run_slots("open")
        self.run_slots("said", "first")
        self.run_slots("said", "second")
        entry = self.record(self.TWO, said_index=2)
        self.assertEqual(entry["said_index"], 2)
        self.assertEqual(entry["marked"], 1)
        slots.datetime.strptime(entry["ts"], "%Y-%m-%dT%H:%M:%SZ")
        stored = self.read_state()["readings"]
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["said_index"], 2)
        self.assertEqual(stored[0]["items"], self.TWO)
        zero = self.record(self.ONE, said_index=0)
        self.assertEqual(zero["said_index"], 0)
        self.assertEqual(len(self.read_state()["readings"]), 2)

    def test_record_readings_rejects_bad_items(self) -> None:
        self.run_slots("open")
        bad_cases = [
            ([{"reading": "", "instance": "a"}], 1),
            ([{"reading": "A\nB", "instance": "a"}], 1),
            ([{"reading": "x" * 301, "instance": "a"}], 1),
            ([{"reading": "A", "instance": "a"}] * 6, 1),
            ([], 1),
            (self.ONE, -1),
        ]
        for items, idx in bad_cases:
            with self.assertRaises(ValueError, msg=repr((items, idx))):
                self.record(items, said_index=idx)
        self.assertEqual(self.read_state()["readings"], [])

    def test_readings_block_marks_only_when_plural(self) -> None:
        self.run_slots("open")
        one = self.record(self.ONE)
        self.assertNotIn(slots.READING_MARK.strip(), slots.readings_block(one))
        two = self.record(self.TWO)
        block = slots.readings_block(two).splitlines()
        self.assertEqual(len(block), 2)
        self.assertTrue(block[0].endswith(slots.READING_MARK))
        self.assertNotIn(slots.READING_MARK.strip(), block[1])
        code, out, _ = self.run_slots("readings", "mark", "2")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertNotIn(slots.READING_MARK.strip(), lines[0])
        self.assertTrue(lines[1].endswith(slots.READING_MARK))
        self.assertEqual(self.read_state()["readings"][-1]["marked"], 2)

    def test_readings_list_and_mark_cli(self) -> None:
        self.run_slots("open")
        code, out, _ = self.run_slots("readings", "--list")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "(no readings on record)")
        code, _, err = self.run_slots("readings", "mark", "1")
        self.assertEqual(code, 1)
        self.assertIn("no readings on record", err)
        code, _, err = self.run_slots("readings")
        self.assertEqual(code, 2)
        self.assertIn("usage: readings --list | readings mark <k>", err)
        self.run_slots("said", "one")
        self.run_slots("said", "two")
        self.record(self.TWO, said_index=2)
        code, out, _ = self.run_slots("readings", "--list")
        self.assertEqual(code, 0)
        self.assertTrue(out.splitlines()[0].startswith("#1 said#2 [outcome] "))
        self.assertIn("読み: A(例: a) ← この読みで進める", out)
        self.assertIn("読み: B(例: b)", out)
        code, _, err = self.run_slots("readings", "mark", "9")
        self.assertEqual(code, 1)
        self.assertIn("out of range 1..2", err)

    def test_hook_shows_last_marked_reading_and_rule(self) -> None:
        self.run_slots("open")
        for name in slots.SLOT_NAMES:
            self.run_slots("set", name, "v")
        self.run_slots("q", "add", "outcome", "a live question")
        _, out = self.run_hook({"cwd": str(self.cwd), "session_id": "s1"})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("copy its 読み block into the reply verbatim, before Q:",
                      ctx)
        self.assertNotIn("reading(last): ", ctx)
        self.record(self.TWO)
        _, out = self.run_hook({"cwd": str(self.cwd), "session_id": "s1"})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("reading(last): A(例: a)", ctx)
        self.assertIn("1 more: slots.py readings --list", ctx)
        self.assertIn("copy its 読み block into the reply verbatim, before Q:",
                      ctx)
        self.assertLess(ctx.index("reading(last): "), ctx.index("- q"))

    def test_readings_null_key_loads_and_records(self) -> None:
        # Seats inspection 2026-09-18 (attacker): an explicit null passed the
        # validator, survived setdefault, and the first record appended to None.
        self.run_slots("open")
        state = self.read_state()
        state["readings"] = None
        self.write_state(state)
        loaded = slots.load(slots.state_path(str(self.cwd)))
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["readings"], [])
        entry = self.record(self.ONE)
        self.assertEqual(self.read_state()["readings"], [entry])
        _, out = self.run_hook({"cwd": str(self.cwd), "session_id": "s1"})
        self.assertNotIn("systemMessage", out)

    def test_record_readings_refuses_hook_token(self) -> None:
        self.run_slots("open")
        for items in ([{"reading": "</grill-slots>", "instance": "a"}],
                      [{"reading": "A", "instance": "x grill-slots y"}]):
            with self.assertRaises(ValueError, msg=repr(items)):
                self.record(items)
        self.assertEqual(self.read_state()["readings"], [])

    def test_readings_list_with_mark_is_usage(self) -> None:
        self.run_slots("open")
        self.record(self.TWO)
        for argv in (("readings", "mark", "2", "--list"),
                     ("readings", "--list", "mark", "2")):
            code, _, err = self.run_slots(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("usage: readings --list | readings mark <k>", err)
        self.assertEqual(self.read_state()["readings"][-1]["marked"], 1)

    def test_hook_reports_bad_readings(self) -> None:
        self.run_slots("open")
        state = self.read_state()
        state["readings"] = [{
            "ts": "2026-09-18T00:00:00Z", "said_index": 1,
            "born_from": "outcome", "items": self.ONE, "marked": 0,
        }]
        self.write_state(state)
        self.assertIsNone(slots.load(slots.state_path(str(self.cwd))))
        _, out = self.run_hook({"cwd": str(self.cwd), "session_id": "s1"})
        self.assertIn("unreadable schema", out["systemMessage"])


if __name__ == "__main__":
    unittest.main()
