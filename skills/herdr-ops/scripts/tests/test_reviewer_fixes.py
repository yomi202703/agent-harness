"""Regression replays for reviewer-fixes round 2, using only sacrificial lanes."""
from unittest.mock import patch

import round as Q
from tests.test_round import RoundFixture


class CleanCommitTests(RoundFixture):
    def test_absent_acceptance_still_requires_clean_worktree(self):
        self.row.pop("acceptance")
        self.write_queue(self.row)
        (self.lane / "stray.txt").write_text("uncommitted")
        code, result = self.run_round(self.fake())
        self.assertEqual(code, 10, result)
        record = self.record(1)
        self.assertFalse(record["done"])
        self.assertFalse(record["clean"])
        self.assertEqual(record["open_items"][0]["source"], "worktree")

    def test_absent_acceptance_still_checks_head(self):
        self.row.pop("acceptance")
        self.write_queue(self.row)
        def moved(*args, **kwargs):
            self.commit("Concurrent change", "moved.txt", "moved")
            return self.row
        with patch.object(Q, "row_of", side_effect=moved):
            code, result = self.run_round(self.fake())
        self.assertEqual((code, result["error"]["code"]), (2, "round_commit_moved"))
