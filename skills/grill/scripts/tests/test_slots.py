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


if __name__ == "__main__":
    unittest.main()
