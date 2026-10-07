#!/usr/bin/env python3
"""Run seats dispatch with mechanically derived unit/acceptance context.

Keep the dispatch's run-file validation, sandbox gates, replay and ledger. The
only brief addition is input from the admitted unit and its rows, pinned to the
seat's starting head by the controller; there is no caller-authored task brief.
"""
import base64
import json
import os
from pathlib import Path
import time

from round_adapter import load_tool
from process_scope import adapter_scope, invoke, StepError


def extend_brief(brief, context):
    return (brief + "\n\nADMITTED UNIT " + context["unit"] + "\n" + context["unit_text"]
            + "\nROWS AND ACCEPTANCE (null/absent means reviewer only):\n"
            + json.dumps(context["rows"], ensure_ascii=False)
            + "\nAssess this seat's locus against these unit rules and row checks. "
            "The installed manifest qualifies replay oracles; it is not this unit's acceptance.\n")


def owned_bridges(tool):
    """Replace the dispatch's two Popen boundaries, retaining its protocols."""
    def blobs(repo, oids):
        if not oids:
            return {}
        result = invoke(["git", "-C", str(repo), "cat-file", "--batch"],
                        timeout=float(os.environ.get("GRILL_STEP_SECONDS", 1800)),
                        payload=("\n".join(oids) + "\n").encode(), text=False)
        if result.returncode:
            raise tool.materialise.MaterialiseError(result.stderr.decode("utf-8", "replace"))
        output, position, values = result.stdout, 0, {}
        while position < len(output):
            newline = output.index(b"\n", position)
            parts = output[position:newline].decode().split(" ")
            if len(parts) != 3 or parts[1] != "blob":
                raise tool.materialise.MaterialiseError("invalid cat-file blob header")
            oid, _, size = parts
            size = int(size)
            position = newline + 1
            values[oid] = output[position:position + size]
            position += size + 1
        return values

    def sandbox(argv, *, cwd, env, copy, scratch, timeout_s, max_output_bytes, stdin_bytes=None):
        original = tool.sandbox
        if not original.available():
            raise RuntimeError("sandbox-exec is not available; the replay is blocked:sandbox")
        profile = original.write_profile(copy, scratch)
        started = time.monotonic()
        timed_out = False
        try:
            result = invoke([original.SANDBOX_EXEC, "-f", str(profile), *argv], cwd=cwd, env=env,
                            timeout=timeout_s, payload=stdin_bytes or b"", text=False)
            code, out, err = result.returncode, result.stdout, result.stderr
        except StepError:
            timed_out, code, out, err = True, None, b"", b""
        return dict(exit=code if code is not None and code >= 0 else None,
                    signal=-code if code is not None and code < 0 else None,
                    wall_s=round(time.monotonic() - started, 3), timed_out=timed_out,
                    stdout_b64=base64.b64encode(out[:max_output_bytes]).decode(),
                    stderr_b64=base64.b64encode(err[:max_output_bytes]).decode(),
                    truncated=len(out) > max_output_bytes or len(err) > max_output_bytes,
                    sandboxed=True, profile=original.PROFILE_VERSION)
    if hasattr(tool, "materialise"):
        tool.materialise._blobs = blobs
    if hasattr(tool, "sandbox"):
        tool.sandbox.run = sandbox


def main():
    tool = load_tool(os.environ["GRILL_SEATS_TOOL"], "grill_existing_seats")
    context = json.loads(Path(os.environ["GRILL_SEAT_CONTEXT"]).read_text())
    original = tool.lc.seat_brief
    def brief(seat, **kwargs):
        return extend_brief(original(seat, **kwargs), context)
    tool.lc.seat_brief = brief
    owned_bridges(tool)
    with adapter_scope():
        return tool.main()


if __name__ == "__main__":
    raise SystemExit(main())
