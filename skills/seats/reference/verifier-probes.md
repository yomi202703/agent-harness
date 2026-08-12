# Verifier pre-checks (measured)

Run: `python3 scripts/probe_v2.py [a b c]` from `skills/seats/`.
Re-measure before trusting any of this against a newer CLI or ripgrep.

## a — flat assertion through codex exec

Date: 2026-08-09. Result: pass. Exit: 0.
Payload returned: {"findings": [{"assertion": {"type": "text_at", "path": "x.py", "line": 1, "line_end": null, "text": "hello world", "scope": null, "symbol": null, "pattern": null, "match": null, "relation": null, "value": null, "unit": null, "argv": null, "expect_exit": null, "expect_stream": null, "expect_contains": null}, "significance": "This is the requested probe finding.", "confidence": 3, "kind": "probe"}]}

## b — pinned rg vs bare rg

Date: 2026-08-09. bare: exit 1, ''. pinned: exit 0, './.hidden.txt:1\n./sub/hit.txt:1'.
Pinning changes the answer: yes.

## c — assertion_capable over the catalogue

Date: 2026-08-09. Seats with no read/grep/shell token: ['external'].
