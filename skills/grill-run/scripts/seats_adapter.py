#!/usr/bin/env python3
"""Run seats dispatch with mechanically derived unit/acceptance context.

Keep the dispatch's run-file validation, sandbox gates, replay and ledger. The
only brief addition is input from the admitted unit and its rows, pinned to the
seat's starting head by the controller; there is no caller-authored task brief.
"""
import json
import os
from pathlib import Path

from round_adapter import load_tool
from process_scope import adapter_scope


def extend_brief(brief, context):
    return (brief + "\n\nADMITTED UNIT " + context["unit"] + "\n" + context["unit_text"]
            + "\nROWS AND ACCEPTANCE (null/absent means reviewer only):\n"
            + json.dumps(context["rows"], ensure_ascii=False)
            + "\nAssess this seat's locus against these unit rules and row checks. "
            "The installed manifest qualifies replay oracles; it is not this unit's acceptance.\n")


def main():
    tool = load_tool(os.environ["GRILL_SEATS_TOOL"], "grill_existing_seats")
    context = json.loads(Path(os.environ["GRILL_SEAT_CONTEXT"]).read_text())
    original = tool.lc.seat_brief
    def brief(seat, **kwargs):
        return extend_brief(original(seat, **kwargs), context)
    tool.lc.seat_brief = brief
    with adapter_scope():
        return tool.main()


if __name__ == "__main__":
    raise SystemExit(main())
