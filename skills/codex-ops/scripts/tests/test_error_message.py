"""Guard for failure f-ah-20261005-013020: a refused request is one ERROR line.

When the API refuses a request, codex puts the API's whole JSON error object,
pretty-printed, inside the `error` event's `message` string (measured
2026-10-04 on codex-cli 0.159.3). The report must carry the nested message on
its ERROR line, with NEXT on the line right after it.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import client  # noqa: E402

FAILURE = "f-ah-20261005-013020"
API_MESSAGE = ("Invalid schema for response_format 'codex_output_schema': "
               "In context=(), 'allOf' is not permitted.")


def test_a_refused_request_reports_the_api_message_on_one_error_line():
    api_error = {"error": {"message": API_MESSAGE, "type": "invalid_request_error",
                           "param": "text.format.schema", "code": "invalid_json_schema"}}
    dump = json.dumps(api_error, indent=2)
    events = [{"type": "thread.started", "thread_id": "t-1"},
              {"type": "turn.started"},
              {"type": "error", "message": dump},
              {"type": "turn.failed", "error": {"message": dump}}]
    stdout = "\n".join(json.dumps(e) for e in events) + "\n"

    try:
        client.outcome(1, stdout, "")
    except client.CodexOpsError as exc:
        report = exc.report()
    else:
        raise AssertionError("a refused request returned a Run")

    lines = report.splitlines()
    assert len(lines) == 2, report
    assert lines[0] == f"ERROR: schema-refused: {API_MESSAGE}", lines[0]
    assert lines[1].startswith("NEXT: "), lines[1]
    print(f"protected {FAILURE}: read docs/failures/failures.jsonl id {FAILURE} for the reason")
