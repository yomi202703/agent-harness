#!/usr/bin/env python3
"""Fail closed unless the herdr client, server and socket all match the pin.

Pin: herdr 0.9.0 / protocol 22 / endpoint_protocol_generation 1, measured
2026-09-09. The probes are `cli/herdr-status.json` and `socket/ping.json` under
`_dev/plan/herdr-api-skill/research/probes-0.9.0/`. That tree is under
`_dev/plan/`, not the repository root: there is no `research/` beside this
skill, and a bare `research/probes-0.9.0/...` resolves nowhere.
Does not call `herdr --skill`; that prints the upstream skill, not a version.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402

VERB = "pin_check"
STATUS_TIMEOUT_S = 10
SOCKET_TIMEOUT_S = 5


def main(argv: list[str] | None = None) -> None:
    parser = C.ArgumentParser(prog="pin_check.py", description=__doc__,
                              formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--expect-version", default="0.9.0")
    parser.add_argument("--expect-protocol", type=int, default=22)
    parser.add_argument("--expect-generation", type=int, default=1)
    args = parser.parse_args(argv)
    C.set_trace_path(None)
    C.emit_result(VERB, check(args.expect_version, args.expect_protocol, args.expect_generation))


def check(expect_version="0.9.0", expect_protocol=22, expect_generation=1, verb=VERB):
    """Check the pin without emitting a success envelope; errors carry the caller's verb."""
    C.require_herdr_env()

    call = C.run_herdr(["status", "--json"], STATUS_TIMEOUT_S)
    if call["exit"] != 0 or "client" not in call["json"]:
        C.emit_error(verb, "server_down", f"herdr status --json failed: {call['json']}")
    client = call["json"].get("client") or {}
    server = call["json"].get("server") or {}
    if not server.get("running"):
        C.emit_error(verb, "server_down", f"server.running={server.get('running')!r}")

    expected = {
        "client.version": expect_version,
        "client.protocol": expect_protocol,
        "client.endpoint_protocol_generation": expect_generation,
        "server.version": expect_version,
        "server.protocol": expect_protocol,
        "server.compatible": True,
        "server.endpoint_compatible": True,
        "server.restart_needed": False,
    }
    observed = {
        "client.version": client.get("version"),
        "client.protocol": client.get("protocol"),
        "client.endpoint_protocol_generation": client.get("endpoint_protocol_generation"),
        "server.version": server.get("version"),
        "server.protocol": server.get("protocol"),
        "server.compatible": server.get("compatible"),
        "server.endpoint_compatible": server.get("endpoint_compatible"),
        "server.restart_needed": server.get("restart_needed"),
    }

    try:
        pong = C.socket_call("ping", {}, SOCKET_TIMEOUT_S)
    except (OSError, ValueError) as exc:
        C.emit_error(verb, "socket_error", f"ping failed: {exc}")
    result = pong.get("result") or {}
    caps = result.get("capabilities") or {}
    expected.update(
        {
            "ping.version": expect_version,
            "ping.protocol": expect_protocol,
            "ping.endpoint_protocol_generation": expect_generation,
        }
    )
    observed.update(
        {
            "ping.version": result.get("version"),
            "ping.protocol": result.get("protocol"),
            "ping.endpoint_protocol_generation": caps.get("endpoint_protocol_generation"),
        }
    )

    mismatches = [f"{k}: expected {expected[k]!r}, observed {observed[k]!r}" for k in expected if observed[k] != expected[k]]
    if mismatches:
        C.emit_error(verb, "pin_mismatch", "; ".join(mismatches))
    return {
            "client": {
                "version": client.get("version"),
                "protocol": client.get("protocol"),
                "endpoint_protocol_generation": client.get("endpoint_protocol_generation"),
            },
            "server": {"version": server.get("version"), "protocol": server.get("protocol")},
            "ping": {
                "version": result.get("version"),
                "protocol": result.get("protocol"),
                "endpoint_protocol_generation": caps.get("endpoint_protocol_generation"),
            },
        }


if __name__ == "__main__":
    main()
