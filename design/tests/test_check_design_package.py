import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from check_design_package import REQUIRED_TOKENS, validate


def write_package(root, tokens, manifest=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "DESIGN.md").write_text("# Design\n", encoding="utf-8")
    body = "\n".join(f"  {name}: {value};" for name, value in tokens.items())
    (root / "tokens.css").write_text(":root {\n" + body + "\n}\n", encoding="utf-8")
    m = manifest if manifest is not None else {
        "schemaVersion": "od-design-system-project/v1",
        "id": "sample",
        "name": "Sample",
        "files": {"design": "DESIGN.md", "tokens": "tokens.css"},
    }
    (root / "manifest.json").write_text(json.dumps(m), encoding="utf-8")


class ContractTest(unittest.TestCase):
    def test_contract_holds_fifty_six_tokens_over_four_layers(self):
        self.assertEqual(len(REQUIRED_TOKENS), 56)
        counts = {}
        for layer in REQUIRED_TOKENS.values():
            counts[layer] = counts.get(layer, 0) + 1
        self.assertEqual(counts["A1-identity"], 8)
        self.assertEqual(counts["A1-structure"], 18)
        self.assertEqual(counts["A2"], 26)
        self.assertEqual(counts["B-slot"], 4)

    def test_a_complete_package_passes(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d) / "pkg"
            write_package(root, {name: "0" for name in REQUIRED_TOKENS})
            self.assertEqual(validate(root), [])

    def test_a_missing_token_is_named_with_its_layer(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d) / "pkg"
            tokens = {name: "0" for name in REQUIRED_TOKENS}
            del tokens["--accent"]
            write_package(root, tokens)
            problems = validate(root)
            self.assertEqual(len(problems), 1)
            self.assertIn("--accent", problems[0])
            self.assertIn("A1-identity", problems[0])

    def test_a_missing_required_file_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d) / "pkg"
            write_package(root, {name: "0" for name in REQUIRED_TOKENS})
            (root / "DESIGN.md").unlink()
            problems = validate(root)
            self.assertTrue(any("DESIGN.md" in p for p in problems))

    def test_a_wrong_schema_version_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d) / "pkg"
            write_package(root, {name: "0" for name in REQUIRED_TOKENS},
                          manifest={"schemaVersion": "wrong", "id": "x", "name": "X",
                                    "files": {"design": "DESIGN.md", "tokens": "tokens.css"}})
            problems = validate(root)
            self.assertTrue(any("schemaVersion" in p for p in problems))

    def test_an_alias_satisfies_a_b_slot(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d) / "pkg"
            tokens = {name: "0" for name in REQUIRED_TOKENS}
            tokens["--fg-2"] = "var(--fg)"
            write_package(root, tokens)
            self.assertEqual(validate(root), [])


if __name__ == "__main__":
    unittest.main()
