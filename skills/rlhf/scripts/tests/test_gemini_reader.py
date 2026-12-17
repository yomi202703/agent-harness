import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemini_reader

TREES = Path(__file__).resolve().parent / "gemini_trees"


def test_gemini_reader_reads_a_reply_holding_a_table_copy_control():
    tree = json.loads((TREES / "automation-poc-check.json").read_text(encoding="utf-8"))
    turns = gemini_reader.read_turns(tree)
    assert [t["assistant"] for t in turns] == [
        "GEMINI-POC-OK\n10\n",
        "### Result\n| Word | Letters |\n|---|---|\n| gemini | 6 |\n| harness | 7 |\nFOLLOWUP-OK\n"]
    assert turns[0]["user"].startswith("PoC check from an automation test.")
    assert turns[1]["user"].startswith("## Request\nFollow-up from the automation test.")
