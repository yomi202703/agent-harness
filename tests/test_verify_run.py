"""run.sh ── receipt を書く wrapper。argv と exit と tree を残す。"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

WRAPPER = Path(__file__).resolve().parents[1] / "harness" / "verify" / "run.sh"


def test_receipt_records_argv_and_zero_exit(tmp_path):
    out = tmp_path / "r.json"
    proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out), "--", "true"],
                          capture_output=True, text=True)
    assert proc.returncode == 0
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert receipt["argv"] == ["true"]
    assert receipt["exit"] == 0
    assert receipt["started_at"] and receipt["finished_at"]


def test_receipt_records_failure_and_wrapper_exits_with_it(tmp_path):
    out = tmp_path / "r.json"
    proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out),
                           "--", "bash", "-c", "exit 3"],
                          capture_output=True, text=True)
    assert proc.returncode == 3
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert receipt["exit"] == 3


def test_receipt_carries_tree_id_inside_a_repo(tmp_path):
    out = tmp_path / "r.json"
    repo = Path(__file__).resolve().parents[1]
    proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out), "--", "true"],
                          capture_output=True, text=True, cwd=str(repo))
    assert proc.returncode == 0
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert len(receipt["tree"]) == 40


def test_missing_out_is_usage_error(tmp_path):
    proc = subprocess.run(["bash", str(WRAPPER), "--", "true"],
                          capture_output=True, text=True)
    assert proc.returncode == 2
