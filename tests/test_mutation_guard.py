import json
import platform
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mutation_guard import fingerprint, fingerprints_agree, mutation_lock


class FingerprintAgreementTest(unittest.TestCase):
    # Measured on mac-main 2026-07-31: 27 of 61 managed entries recorded an
    # absolute link target while the live link was relative, so every one of
    # them read as a retirement collision and the only way past it was deleting
    # the link by hand, outside the transaction (d-ah-20260731-001).
    def test_the_same_target_spelled_two_ways_agrees(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "source" / "thing"
            target.parent.mkdir()
            target.write_text("x\n", encoding="utf-8")
            link = root / "surface" / "thing"
            link.parent.mkdir()
            link.symlink_to("../source/thing")

            recorded = {"kind": "symlink", "target": str(target)}
            self.assertNotEqual(fingerprint(link), recorded)
            self.assertTrue(fingerprints_agree(link, fingerprint(link), recorded))

    def test_a_different_target_does_not_agree(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            link = root / "surface" / "thing"
            link.parent.mkdir(parents=True)
            link.symlink_to("../source/thing")
            recorded = {"kind": "symlink", "target": str(root / "source" / "other")}
            self.assertFalse(fingerprints_agree(link, fingerprint(link), recorded))

    def test_a_changed_file_does_not_agree(self):
        # The forgiveness is for symlink spelling only. Bytes still decide.
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "thing"
            path.write_text("before\n", encoding="utf-8")
            recorded = fingerprint(path)
            path.write_text("after\n", encoding="utf-8")
            self.assertFalse(fingerprints_agree(path, fingerprint(path), recorded))


class MutationGuardTest(unittest.TestCase):
    def test_concurrent_mutation_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary)
            with mutation_lock(state):
                with self.assertRaises(TimeoutError):
                    with mutation_lock(state, timeout=0.05):
                        pass

    def test_dead_local_owner_is_recovered(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary)
            lock = state / "mutation.lock"
            lock.mkdir()
            (lock / "owner.json").write_text(
                json.dumps(
                    {"token": "dead", "pid": 99999999, "hostname": platform.node()}
                ),
                encoding="utf-8",
            )
            with mutation_lock(state, timeout=0.2):
                self.assertTrue(lock.is_dir())
            self.assertFalse(lock.exists())


if __name__ == "__main__":
    unittest.main()
