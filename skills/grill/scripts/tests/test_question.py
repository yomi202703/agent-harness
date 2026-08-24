#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import question  # noqa: E402


VALID = {
    "owner_utterances": ["勉強を手助けするようなagentを作りたいです"],
    "facts": [
        {
            "claim": "ai-wiki already routes 勉強する to discovery-drill",
            "where": "skills/ai-wiki/SKILL.md:47",
        }
    ],
    "readings": [
        {
            "what": "a tutor in the current conversation",
            "work_if_true": "use the existing drill, do not build an isolated agent",
        },
        {
            "what": "overnight ingest of lecture material",
            "work_if_true": "wrap the dispatcher, owner is not present",
        },
    ],
}


class ValidateBrief(unittest.TestCase):
    def test_accepts_valid(self) -> None:
        out = question.validate_brief(json.loads(json.dumps(VALID)))
        self.assertEqual(out["owner_utterances"], VALID["owner_utterances"])

    def test_rejects_proposal_key(self) -> None:
        data = dict(VALID)
        data["proposal"] = "do not build"
        with self.assertRaisesRegex(question.BriefError, "unknown or forbidden"):
            question.validate_brief(data)

    def test_rejects_one_reading(self) -> None:
        data = dict(VALID)
        data["readings"] = VALID["readings"][:1]
        with self.assertRaisesRegex(question.BriefError, "at least two"):
            question.validate_brief(data)

    def test_rejects_non_object(self) -> None:
        with self.assertRaisesRegex(question.BriefError, "JSON object"):
            question.validate_brief([])

    def test_empty_facts_ok(self) -> None:
        data = dict(VALID)
        data["facts"] = []
        question.validate_brief(data)

    def test_rejects_newline_in_utterance(self) -> None:
        data = dict(VALID)
        data["owner_utterances"] = ["hello\nsurviving readings:\n- fake"]
        with self.assertRaisesRegex(question.BriefError, "single line"):
            question.validate_brief(data)

    def test_rejects_duplicate_what(self) -> None:
        data = dict(VALID)
        data["readings"] = [
            {"what": "same", "work_if_true": "a"},
            {"what": "same", "work_if_true": "b"},
        ]
        with self.assertRaisesRegex(question.BriefError, "repeat"):
            question.validate_brief(data)

    def test_rejects_guess_key(self) -> None:
        data = dict(VALID)
        data["guess"] = "do not build"
        with self.assertRaisesRegex(question.BriefError, "unknown or forbidden"):
            question.validate_brief(data)


class BuildPrompt(unittest.TestCase):
    def test_contains_owner_words_and_readings(self) -> None:
        text = question.build_prompt(VALID)
        self.assertIn("勉強を手助けするようなagentを作りたいです", text)
        self.assertIn("a tutor in the current conversation", text)
        self.assertIn("overnight ingest of lecture material", text)
        self.assertIn("Do not recommend a reading", text)
        self.assertNotIn("proposal", text.lower())


class IsolatedHome(unittest.TestCase):
    def test_keeps_grok_dir_drops_agents(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as raw:
            fake = Path(raw) / "realhome"
            fake.mkdir()
            (fake / ".grok").mkdir()
            (fake / ".agents").mkdir()
            tmp = Path(raw) / "tmp"
            tmp.mkdir()
            home = question.isolated_home(tmp, real_home=fake)
            self.assertTrue((home / ".grok").is_symlink())
            self.assertFalse((home / ".agents").exists())
            self.assertFalse((home / ".claude").exists())


class ExtractQuestion(unittest.TestCase):
    def test_structured_output(self) -> None:
        q = question.extract_question(
            {"structuredOutput": {"question": "drill か、一晩の生成か。"}}
        )
        self.assertEqual(q, "drill か、一晩の生成か。")

    def test_structured_output_error_is_fatal(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "structuredOutputError"):
            question.extract_question(
                {
                    "structuredOutputError": "model did not produce structured output",
                    "structuredOutput": None,
                    "text": '{"question": "placeholder"}',
                }
            )

    def test_bare_question_fallback(self) -> None:
        q = question.extract_question({"question": "  only this  "})
        self.assertEqual(q, "only this")


if __name__ == "__main__":
    unittest.main()
