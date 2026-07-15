#!/usr/bin/env python3
"""Compatibility launcher for the renamed stream hook."""
import runpy
import sys
from pathlib import Path

target = Path(__file__).resolve().parents[2] / "stream" / "scripts" / "hook_collect.py"
sys.path.insert(0, str(target.parent))
runpy.run_path(str(target), run_name="__main__")
