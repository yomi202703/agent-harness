"""attestation ── integrate.sh が全門を通した時だけ置く一回限りの印。"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "attest.py"
SHA = "a" * 40


def load_module():
    # Python 3.14 dataclasses need the module registered before exec_module
    # when present; keep the same registration for every dynamic load.
    spec = importlib.util.spec_from_file_location("farm_attest", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class AttestTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_minted_then_consumed(self):
        self.mod.mint(self.dir, SHA, now=1000.0)
        self.assertIsNone(self.mod.consume(self.dir, SHA, now=1010.0))

    def test_consuming_twice_fails(self):
        """一回限り。同じ印で 2 度統合できてはならない。"""
        self.mod.mint(self.dir, SHA, now=1000.0)
        self.mod.consume(self.dir, SHA, now=1010.0)
        self.assertIsNotNone(self.mod.consume(self.dir, SHA, now=1011.0))

    def test_never_minted_fails(self):
        self.assertIsNotNone(self.mod.consume(self.dir, SHA, now=1000.0))

    def test_stale_attestation_fails(self):
        self.mod.mint(self.dir, SHA, now=1000.0)
        reason = self.mod.consume(self.dir, SHA, now=1000.0 + 3600, ttl=300)
        self.assertIn("stale", reason)

    def test_an_attestation_for_another_commit_does_not_apply(self):
        self.mod.mint(self.dir, SHA, now=1000.0)
        self.assertIsNotNone(self.mod.consume(self.dir, "b" * 40, now=1010.0))

    def test_a_commit_id_that_is_not_a_sha_is_refused(self):
        """path 片を commit 名として渡されても dir の外を触らせない。"""
        with self.assertRaises(ValueError):
            self.mod.mint(self.dir, "../../etc/passwd", now=1000.0)


if __name__ == "__main__":
    unittest.main()
