#!/usr/bin/env python3
"""Freeze, dedupe, fold and stratify the local assistant-response store.

Why the freeze argument is mandatory: a number computed over a moving window
cannot be checked by anyone else later, so this script refuses to run without
one. Exit 2 is that refusal.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)

DEFAULT_DIMS = ("model", "cwd", "effort", "sidechain")


def load_rows(store: Path, before: str) -> list[dict]:
    """Rows that count: assistant, carrying usage, stamped before the freeze.

    Deduped by `uuid` because one row can appear in more than one transcript
    file after a resume or a copy.
    """
    seen: set[str] = set()
    out: list[dict] = []
    # `*/*.jsonl` only reaches top-level session files. Subagent turns are
    # written to nested files under `<project>/<session>/subagents/**/*.jsonl`
    # (and further nested under `subagents/workflows/*/` for a subagent that
    # itself spawns subagents), so a one-level glob silently excludes every
    # row where isSidechain is true and flattens the sidechain dimension to
    # a constant. Recurse to reach them.
    for path in sorted(store.rglob("*.jsonl")):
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


def fold_by_message_id(rows: list[dict]) -> list[dict]:
    """One API response is one row here, whatever the transcript did.

    A transcript writes one row per content block, each carrying the same
    `message.id` and the same usage, so counting rows double-counts. Folding by
    id and taking the max of each usage field is the arithmetic that survives
    both the duplicated-usage case and the split-usage case. Rows with no id are
    not folded together: an empty id is not evidence of sameness.
    """
    folded: dict[str, dict] = {}
    loose: list[dict] = []
    for row in rows:
        mid = row.get("id") or ""
        if not mid:
            loose.append({**row, "rows_folded": 1})
            continue
        prior = folded.get(mid)
        if prior is None:
            folded[mid] = {**row, "usage": dict(row["usage"]), "rows_folded": 1}
            continue
        for field in USAGE_FIELDS:
            prior["usage"][field] = max(prior["usage"][field], row["usage"][field])
        prior["rows_folded"] += 1
    return list(folded.values()) + loose


def stratify(responses: list[dict], dims: list[str], min_n: int) -> dict:
    """Cells below the floor keep their n and lose their statistics.

    Dropping a thin cell silently reads afterwards as if it had never existed,
    which is the same failure as reporting its median: both hide that the
    stratum was measured and thin. So the cell stays, marked.
    """
    buckets: dict[tuple, list[dict]] = {}
    for item in responses:
        key = tuple(str(item.get(d)) for d in dims)
        buckets.setdefault(key, []).append(item)
    cells = []
    suppressed_cells = 0
    suppressed_responses = 0
    for key, members in sorted(buckets.items()):
        n = len(members)
        thin = n < min_n
        if thin:
            suppressed_cells += 1
            suppressed_responses += n
        outputs = [m["usage"]["output_tokens"] for m in members]
        cells.append({
            "key": dict(zip(dims, key)),
            "n": n,
            "suppressed": thin,
            "median_output_tokens": None if thin else statistics.median(outputs),
        })
    return {
        "cells": cells,
        "suppressed_cells": suppressed_cells,
        "suppressed_responses": suppressed_responses,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True,
                        help="freeze point, ISO8601 (e.g. 2026-08-05T00:00:00Z)")
    parser.add_argument("--store", default=str(Path.home() / ".claude" / "projects"))
    parser.add_argument("--by", default=",".join(DEFAULT_DIMS))
    parser.add_argument("--min", type=int, default=50, dest="min_n")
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
    responses = fold_by_message_id(rows)
    dims = [d.strip() for d in args.by.split(",") if d.strip()]
    strata = stratify(responses, dims, args.min_n)
    print(json.dumps({
        "frozen_at": args.before,
        "store": str(Path(args.store).expanduser()),
        "rows_scanned": len(rows),
        "responses": len(responses),
        "dims": dims,
        "min_n": args.min_n,
        **strata,
    }, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
