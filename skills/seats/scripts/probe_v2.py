#!/usr/bin/env python3
"""The three checks spec section 8 requires before the v2 body is built.

Each one can stop the design, so each is a committed script rather than a
sentence in a plan: a measurement nobody can re-run is a claim.

  a  the flat assertion object survives every launcher's wire schema
  b  the pinned rg invocation actually differs from bare rg on a tree with
     a .gitignore -- if it does not, pinning bought nothing
  c  assertion_capable picks out external, and only external

a spends plan allowance through codex-ops' client. b and c are free and local.
"""

import json
import os
import subprocess
import sys
import tempfile

import catalog
import codex_client

# The v2 wire assertion, flattened. Written here rather than imported from
# dispatch so this probe can run before Task 4 exists.
FLAT_ASSERTION = {
    "type": ["object", "null"],
    "properties": {
        "type": {"type": "string"},
        "path": {"type": ["string", "null"]},
        "line": {"type": ["integer", "null"]},
        "line_end": {"type": ["integer", "null"]},
        "text": {"type": ["string", "null"]},
        "scope": {"type": ["string", "null"]},
        "symbol": {"type": ["string", "null"]},
        "pattern": {"type": ["string", "null"]},
        "match": {"type": ["string", "null"]},
        "relation": {"type": ["string", "null"]},
        "value": {"type": ["integer", "null"]},
        "unit": {"type": ["string", "null"]},
        "argv": {"type": ["array", "null"], "items": {"type": "string"}},
        "expect_exit": {"type": ["integer", "null"]},
        "expect_stream": {"type": ["string", "null"]},
        "expect_contains": {"type": ["string", "null"]},
    },
}

PROBE_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "assertion": FLAT_ASSERTION,
                    "significance": {"type": "string"},
                    "kind": {"type": "string"},
                },
                "required": ["assertion", "significance", "kind"],
            },
        },
        "looked_at": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["findings"],
}

PROMPT = (
    "Return exactly one finding. Its assertion must have type "
    '"text_at", path "x.py", line 1, text "hello world", and null for every '
    "other assertion field. significance: any sentence. "
    'kind: "probe".'
)


def probe_a_codex():
    """Send the flat schema through codex-ops' exec_command and report what came back."""
    hardened = codex_client.strict_schema(PROBE_SCHEMA)
    tmp = tempfile.mkdtemp(prefix="probe-v2-")
    schema_path = os.path.join(tmp, "schema.json")
    last_path = os.path.join(tmp, "last.json")
    with open(schema_path, "w", encoding="utf-8") as handle:
        json.dump(hardened, handle)
    try:
        codex_client.check_version()
    except codex_client.CodexOpsError as exc:
        print(f"  FAIL: codex-ops refused: {exc}")
        return False
    cmd = codex_client.exec_command(
        PROMPT, sandbox=codex_client.READ_ONLY,
        schema_path=schema_path, last_message_path=last_path)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300,
                          stdin=subprocess.DEVNULL)
    print(f"  exit {proc.returncode}")
    if "invalid_json_schema" in (proc.stdout or ""):
        print("  FAIL: codex rejected the flat schema")
        for line in (proc.stdout or "").split("\n"):
            if "invalid_json_schema" in line:
                print(f"    {line[:400]}")
        return False
    try:
        with open(last_path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError) as exc:
        print(f"  FAIL: no usable payload: {exc}")
        return False
    print(f"  payload: {json.dumps(payload)[:400]}")
    ok = isinstance(payload.get("findings"), list) and payload["findings"]
    print("  PASS" if ok else "  FAIL: findings empty or wrong type")
    return bool(ok)


def probe_b_rg():
    """Does --no-ignore --hidden --no-config change the answer? It must."""
    tmp = tempfile.mkdtemp(prefix="probe-rg-")
    os.makedirs(os.path.join(tmp, "sub"), exist_ok=True)
    with open(os.path.join(tmp, ".gitignore"), "w") as handle:
        handle.write("sub/\n")
    with open(os.path.join(tmp, "sub", "hit.txt"), "w") as handle:
        handle.write("NEEDLE_TOKEN\n")
    with open(os.path.join(tmp, ".hidden.txt"), "w") as handle:
        handle.write("NEEDLE_TOKEN\n")
    subprocess.run(["git", "init", "-q", tmp], check=False,
                   capture_output=True)

    def count(argv):
        proc = subprocess.run(argv, capture_output=True, text=True, cwd=tmp)
        return proc.returncode, (proc.stdout or "").strip()

    bare = ["rg", "--fixed-strings", "--count-matches", "--",
            "NEEDLE_TOKEN", "."]
    # Call through verify.rg_argv so a flag gain/loss in the pin set is what
    # the probe measures -- a literal here would keep proving the old set.
    import verify
    pinned = verify.rg_argv("NEEDLE_TOKEN", ".", word=False, unit="matches")
    bare_code, bare_out = count(bare)
    pin_code, pin_out = count(pinned)
    print(f"  bare   exit {bare_code}: {bare_out!r}")
    print(f"  pinned exit {pin_code}: {pin_out!r}")
    differs = (bare_code, bare_out) != (pin_code, pin_out)
    print("  PASS: pinning changes the answer" if differs
          else "  FAIL: no difference; pinning bought nothing")
    return differs


def probe_c_capable():
    """Every seat in the catalogue can carry an assertion.

    This used to re-implement the test by hand -- intersecting each seat's
    tools with TREE_REACHING_TOOLS -- while its docstring named
    `assertion_capable`, so it could not have caught the two drifting apart.
    It also asserted the wrong answer, and said FAIL on a correct catalogue:
    `assertion_capable` is tree-reaching OR web, because a web-only seat
    asserts `url_resolves` and verify.py fetches the URL itself. `external`
    and `outside` are the two seats that cannot reach the tree, and both can
    still be verified. Measured 2026-10-01, n=17 seats: none is incapable.
    """
    import ledger
    seats = catalog.load()
    incapable = sorted(s.id for s in seats if not ledger.assertion_capable(s))
    no_tree = sorted(s.id for s in seats
                     if not (set(s.tools) & ledger.TREE_REACHING_TOOLS))
    print(f"  incapable: {incapable}")
    print(f"  web-only (assert url_resolves, not text_at): {no_tree}")
    ok = incapable == []
    print("  PASS" if ok else "  FAIL: every seat must be assertion_capable")
    return ok


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    want = set(argv) or {"a", "b", "c"}
    results = {}
    if "b" in want:
        print("probe b: pinned rg vs bare rg")
        results["b"] = probe_b_rg()
    if "c" in want:
        print("probe c: assertion_capable over the catalogue")
        results["c"] = probe_c_capable()
    if "a" in want:
        print("probe a: flat assertion through the codex runtime (spends allowance)")
        results["a"] = probe_a_codex()
    print("\n" + "  ".join(f"{k}={'pass' if v else 'FAIL'}"
                           for k, v in sorted(results.items())))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
