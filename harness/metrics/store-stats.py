#!/usr/bin/env python3
"""Freeze, dedupe, fold and stratify the local assistant-response store.

Why the freeze argument is mandatory: a number computed over a moving window
cannot be checked by anyone else later, so this script refuses to run without
one. Exit 2 is that refusal.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


def load_rows(store: Path, before: str) -> list[dict]:
    """Rows that count: assistant, carrying usage, stamped before the freeze.

    Deduped by `uuid` because one row can appear in more than one transcript
    file after a resume or a copy.
    """
    seen: set[str] = set()
    out: list[dict] = []
    for path in sorted(store.glob("*/*.jsonl")):
        with path.open(errors="ignore") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("type") != "assistant":
                    continue
                msg = row.get("message")
                if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                    continue
                stamp = row.get("timestamp") or ""
                if not stamp or stamp >= before:
                    continue
                uuid = row.get("uuid") or ""
                if uuid in seen:
                    continue
                seen.add(uuid)
                usage = msg["usage"]
                out.append({
                    "uuid": uuid,
                    "id": msg.get("id") or "",
                    "model": msg.get("model") or "",
                    "cwd": row.get("cwd") or "",
                    "effort": str(row.get("effort") or ""),
                    "sidechain": bool(row.get("isSidechain")),
                    "usage": {k: int(usage.get(k) or 0) for k in USAGE_FIELDS},
                })
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True,
                        help="freeze point, ISO8601 (e.g. 2026-08-05T00:00:00Z)")
    parser.add_argument("--store", default=str(Path.home() / ".claude" / "projects"))
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print("store-stats: --before <ISO8601> is mandatory. A number without a "
              "freeze point cannot be rechecked.", file=sys.stderr)
        return 2
    rows = load_rows(Path(args.store).expanduser(), args.before)
    print(json.dumps({"frozen_at": args.before, "rows": len(rows)}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
