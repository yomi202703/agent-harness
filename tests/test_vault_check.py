"""vault_check ── held-out の境界が kernel 側に立っているかの検査。stdlib only."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "verify" / "vault_check.py"


def load():
    spec = importlib.util.spec_from_file_location("vault_check", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build(tmp_path: Path, root_mode=0o700, drop_mode=0o730):
    root = tmp_path / "heldout"
    drop = tmp_path / "drop"
    bin_dir = tmp_path / "bin"
    for path in (root, drop, bin_dir):
        path.mkdir()
    (bin_dir / "heldout-run").write_text("#!/bin/sh\n", encoding="utf-8")
    os.chmod(root, root_mode)
    os.chmod(drop, drop_mode)
    os.chmod(bin_dir, 0o755)
    os.chmod(bin_dir / "heldout-run", 0o755)
    return root, bin_dir, drop


def test_missing_root_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path)
    root.rmdir()
    problems = mod.check(root, bin_dir, expect_uid=os.getuid() + 1, drop=drop)
    assert any("does not exist" in p for p in problems)


def test_group_readable_vault_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path, root_mode=0o750)
    problems = mod.check(root, bin_dir, expect_uid=os.getuid() + 1, drop=drop)
    assert any("mode" in p and "heldout" in p for p in problems)


def test_readable_drop_dir_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path, drop_mode=0o770)
    problems = mod.check(root, bin_dir, expect_uid=os.getuid() + 1, drop=drop)
    assert any("drop" in p for p in problems)


def test_wrapper_writable_by_us_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path)
    problems = mod.check(root, bin_dir, expect_uid=os.getuid() + 1, drop=drop)
    assert any("heldout-run" in p for p in problems)


def test_checking_as_the_vault_owner_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path)
    problems = mod.check(root, bin_dir, expect_uid=os.getuid(), drop=drop)
    assert any("same uid" in p for p in problems)
