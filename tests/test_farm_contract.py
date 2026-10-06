"""契約 file ── 欄の検証と、file 名や書式ゆらぎに依らない hash。"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "contract.py"

GOOD = """
lane = "demo"
owned_paths = ["harness/farm/**"]
forbidden_paths = ["docs/decisions/**"]
on_deviation = "stop_and_report"

[[acceptance]]
name = "tests"
command = ["python3", "-m", "unittest", "discover", "-s", "tests"]
"""


def load_module():
    spec = importlib.util.spec_from_file_location("farm_contract", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    # Python 3.14 dataclasses looks up cls.__module__ in sys.modules while
    # processing annotations; without this registration that lookup is None.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, text: str, name: str = "c.toml") -> Path:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_load_returns_all_five_fields(self):
        c = self.mod.load(self.write(GOOD))
        self.assertEqual(c.lane, "demo")
        self.assertEqual(c.owned_paths, ["harness/farm/**"])
        self.assertEqual(c.forbidden_paths, ["docs/decisions/**"])
        self.assertEqual(c.on_deviation, "stop_and_report")
        self.assertEqual(c.acceptance[0].name, "tests")
        self.assertEqual(c.acceptance[0].command[:3], ["python3", "-m", "unittest"])

    def test_test_paths_has_a_default(self):
        c = self.mod.load(self.write(GOOD))
        self.assertIn("tests/**", c.test_paths)

    def test_red_at_base_is_optional(self):
        c = self.mod.load(self.write(GOOD))
        self.assertIsNone(c.acceptance[0].red_at_base)

    def test_red_at_base_reason_is_preserved(self):
        c = self.mod.load(self.write(GOOD + 'red_at_base = "adds the named test"\n'))
        self.assertEqual(c.acceptance[0].red_at_base, "adds the named test")

    def test_red_at_base_must_be_a_non_empty_string(self):
        for value in ('""', '"   "', '42', 'false', '[]'):
            with self.subTest(value=value):
                with self.assertRaisesRegex(self.mod.ContractError, "red_at_base"):
                    self.mod.load(self.write(GOOD + f"red_at_base = {value}\n"))

    def test_red_at_base_changes_the_contract_hash(self):
        original = self.write(GOOD, "original.toml")
        declared = self.write(GOOD + 'red_at_base = "adds the named test"\n')
        self.assertNotEqual(self.mod.sha256_of(original), self.mod.sha256_of(declared))

    def test_missing_owned_paths_is_refused(self):
        text = GOOD.replace('owned_paths = ["harness/farm/**"]\n', "")
        with self.assertRaises(self.mod.ContractError):
            self.mod.load(self.write(text))

    def test_empty_acceptance_is_refused(self):
        """受入条件ゼロの契約は、門を通したことにならない。"""
        text = GOOD.split("[[acceptance]]")[0]
        with self.assertRaises(self.mod.ContractError):
            self.mod.load(self.write(text))

    def test_on_deviation_must_be_stop_and_report(self):
        text = GOOD.replace('"stop_and_report"', '"continue"')
        with self.assertRaises(self.mod.ContractError):
            self.mod.load(self.write(text))

    def test_hash_ignores_comments_and_key_order(self):
        """空白と註釈の差で hash が動くと、錨が意味を失う。"""
        a = self.write(GOOD, "a.toml")
        reordered = "\n".join(reversed(GOOD.strip().splitlines()))
        # 逆順そのものは toml として壊れるので、順序だけ入れ替えた等価物を書く
        text_b = (
            'forbidden_paths = ["docs/decisions/**"]\n'
            '# a comment that must not move the hash\n'
            'lane = "demo"\n'
            'on_deviation = "stop_and_report"\n'
            'owned_paths = ["harness/farm/**"]\n'
            '\n[[acceptance]]\n'
            'command = ["python3", "-m", "unittest", "discover", "-s", "tests"]\n'
            'name = "tests"\n'
        )
        b = self.write(text_b, "b.toml")
        self.assertEqual(self.mod.sha256_of(a), self.mod.sha256_of(b))
        self.assertTrue(reordered)

    def test_hash_moves_when_a_value_changes(self):
        a = self.write(GOOD, "a.toml")
        b = self.write(GOOD.replace("harness/farm/**", "harness/**"), "b.toml")
        self.assertNotEqual(self.mod.sha256_of(a), self.mod.sha256_of(b))


if __name__ == "__main__":
    unittest.main()
