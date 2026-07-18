import json
import platform
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mutation_guard import mutation_lock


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
