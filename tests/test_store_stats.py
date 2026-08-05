"""store-stats ── 凍結必須と行選別。stdlib only."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "metrics" / "store-stats.py"


def load():
    spec = importlib.util.spec_from_file_location("store_stats", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_store(tmp_path: Path, rows: list[dict]) -> Path:
    store = tmp_path / "projects" / "-p"
    store.mkdir(parents=True)
    with (store / "a.jsonl").open("w") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    return tmp_path / "projects"


def row(uuid: str, mid: str, ts: str, out: int = 5, **kw) -> dict:
    base = {
        "uuid": uuid,
        "type": "assistant",
        "timestamp": ts,
        "cwd": kw.get("cwd", "/w"),
        "effort": kw.get("effort", "high"),
        "isSidechain": kw.get("sidechain", False),
        "message": {
            "id": mid,
            "role": "assistant",
            "model": kw.get("model", "m1"),
            "usage": {"input_tokens": 10, "output_tokens": out,
                      "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
        },
    }
    return base


class StoreStatsTest(unittest.TestCase):
    def test_missing_before_exits_2(self):
        proc = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--before", proc.stderr)

    def test_rows_after_freeze_are_dropped(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            store = write_store(Path(tmp), [
                row("u1", "m-1", "2026-08-01T00:00:00Z"),
                row("u2", "m-2", "2026-08-09T00:00:00Z"),
            ])
            rows = mod.load_rows(store, "2026-08-05T00:00:00Z")
            self.assertEqual([r["id"] for r in rows], ["m-1"])

    def test_non_assistant_and_usageless_rows_are_dropped(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            bad_type = row("u3", "m-3", "2026-08-01T00:00:00Z")
            bad_type["type"] = "user"
            no_usage = row("u4", "m-4", "2026-08-01T00:00:00Z")
            del no_usage["message"]["usage"]
            store = write_store(Path(tmp), [bad_type, no_usage,
                                            row("u5", "m-5", "2026-08-01T00:00:00Z")])
            rows = mod.load_rows(store, "2026-08-05T00:00:00Z")
            self.assertEqual([r["id"] for r in rows], ["m-5"])

    def test_subagent_rows_in_nested_files_are_found_and_flagged(self):
        # Subagent turns land in <session>/subagents/**/*.jsonl, not beside the
        # top-level session file. A one-level glob misses them entirely, which
        # is how the sidechain dimension went constant in the real store.
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            store = write_store(Path(tmp), [row("u1", "m-1", "2026-08-01T00:00:00Z",
                                                 sidechain=False)])
            nested = store / "-p" / "sess-1" / "subagents"
            nested.mkdir(parents=True)
            with (nested / "agent-1.jsonl").open("w") as fh:
                fh.write(json.dumps(row("u2", "m-2", "2026-08-01T00:00:00Z",
                                         sidechain=True)) + "\n")
            deeper = nested / "workflows" / "wf-1"
            deeper.mkdir(parents=True)
            with (deeper / "agent-2.jsonl").open("w") as fh:
                fh.write(json.dumps(row("u3", "m-3", "2026-08-01T00:00:00Z",
                                         sidechain=True)) + "\n")
            rows = mod.load_rows(store, "2026-08-05T00:00:00Z")
            self.assertEqual(sorted(r["id"] for r in rows), ["m-1", "m-2", "m-3"])
            by_id = {r["id"]: r["sidechain"] for r in rows}
            self.assertEqual(by_id, {"m-1": False, "m-2": True, "m-3": True})
            strata = mod.stratify(rows, ["sidechain"], min_n=1)
            keys = sorted(json.dumps(c["key"], sort_keys=True) for c in strata["cells"])
            self.assertEqual(keys, ['{"sidechain": "False"}', '{"sidechain": "True"}'])

    def test_same_uuid_in_two_files_counted_once(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            store = write_store(Path(tmp), [row("u6", "m-6", "2026-08-01T00:00:00Z")])
            dup = store / "-q"
            dup.mkdir()
            with (dup / "b.jsonl").open("w") as fh:
                fh.write(json.dumps(row("u6", "m-6", "2026-08-01T00:00:00Z")) + "\n")
            rows = mod.load_rows(store, "2026-08-05T00:00:00Z")
            self.assertEqual(len(rows), 1)

    def test_fold_takes_per_field_max_over_one_message_id(self):
        mod = load()
        a = {"uuid": "u1", "id": "m-1", "model": "m", "cwd": "/w", "effort": "high",
             "sidechain": False,
             "usage": {"input_tokens": 10, "output_tokens": 5,
                       "cache_read_input_tokens": 100, "cache_creation_input_tokens": 0}}
        b = {"uuid": "u2", "id": "m-1", "model": "m", "cwd": "/w", "effort": "high",
             "sidechain": False,
             "usage": {"input_tokens": 10, "output_tokens": 7,
                       "cache_read_input_tokens": 90, "cache_creation_input_tokens": 3}}
        folded = mod.fold_by_message_id([a, b])
        self.assertEqual(len(folded), 1)
        self.assertEqual(folded[0]["usage"], {"input_tokens": 10, "output_tokens": 7,
                                              "cache_read_input_tokens": 100,
                                              "cache_creation_input_tokens": 3})
        self.assertEqual(folded[0]["rows_folded"], 2)

    def test_fold_keeps_distinct_ids_apart(self):
        mod = load()
        rows = [
            {"uuid": "u1", "id": "m-1", "model": "m", "cwd": "/w", "effort": "high",
             "sidechain": False, "usage": {k: 1 for k in mod.USAGE_FIELDS}},
            {"uuid": "u2", "id": "m-2", "model": "m", "cwd": "/w", "effort": "high",
             "sidechain": False, "usage": {k: 2 for k in mod.USAGE_FIELDS}},
        ]
        self.assertEqual(len(mod.fold_by_message_id(rows)), 2)

    def test_rows_without_message_id_are_kept_separate(self):
        mod = load()
        rows = [
            {"uuid": "u1", "id": "", "model": "m", "cwd": "/w", "effort": "high",
             "sidechain": False, "usage": {k: 1 for k in mod.USAGE_FIELDS}},
            {"uuid": "u2", "id": "", "model": "m", "cwd": "/w", "effort": "high",
             "sidechain": False, "usage": {k: 1 for k in mod.USAGE_FIELDS}},
        ]
        self.assertEqual(len(mod.fold_by_message_id(rows)), 2)

    def test_small_cells_are_suppressed_but_still_counted(self):
        mod = load()
        responses = [
            {"id": f"a{i}", "model": "m1", "cwd": "/w", "effort": "high",
             "sidechain": False, "usage": {"output_tokens": 10, "input_tokens": 1,
                                           "cache_read_input_tokens": 0,
                                           "cache_creation_input_tokens": 0}}
            for i in range(3)
        ]
        out = mod.stratify(responses, ["model"], min_n=50)
        self.assertEqual(len(out["cells"]), 1)
        cell = out["cells"][0]
        self.assertEqual(cell["n"], 3)
        self.assertTrue(cell["suppressed"] is True)
        self.assertIsNone(cell["median_output_tokens"])
        self.assertEqual(out["suppressed_cells"], 1)
        self.assertEqual(out["suppressed_responses"], 3)

    def test_large_cell_reports_median(self):
        mod = load()
        responses = [
            {"id": f"a{i}", "model": "m1", "cwd": "/w", "effort": "high",
             "sidechain": False, "usage": {"output_tokens": i, "input_tokens": 1,
                                           "cache_read_input_tokens": 0,
                                           "cache_creation_input_tokens": 0}}
            for i in range(51)
        ]
        out = mod.stratify(responses, ["model"], min_n=50)
        cell = out["cells"][0]
        self.assertEqual(cell["n"], 51)
        self.assertTrue(cell["suppressed"] is False)
        self.assertEqual(cell["median_output_tokens"], 25)
        self.assertEqual(out["suppressed_cells"], 0)

    def test_dims_split_cells(self):
        mod = load()
        base = {"usage": {"output_tokens": 1, "input_tokens": 1,
                          "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}
        responses = [
            {"id": "a", "model": "m1", "cwd": "/w", "effort": "high",
             "sidechain": False, **base},
            {"id": "b", "model": "m2", "cwd": "/w", "effort": "high",
             "sidechain": False, **base},
        ]
        out = mod.stratify(responses, ["model", "effort"], min_n=1)
        keys = sorted(json.dumps(c["key"], sort_keys=True) for c in out["cells"])
        self.assertEqual(keys, ['{"effort": "high", "model": "m1"}',
                                '{"effort": "high", "model": "m2"}'])

    def test_output_carries_freeze_and_per_cell_n(self):
        mod = load()
        with tempfile.TemporaryDirectory() as tmp:
            store = write_store(Path(tmp), [row(f"u{i}", f"m-{i}", "2026-08-01T00:00:00Z")
                                            for i in range(3)])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = mod.main(["--before", "2026-08-05T00:00:00Z",
                                 "--store", str(store), "--by", "model", "--min", "2"])
            self.assertEqual(code, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["frozen_at"], "2026-08-05T00:00:00Z")
            self.assertEqual(payload["cells"][0]["n"], 3)


if __name__ == "__main__":
    unittest.main()
