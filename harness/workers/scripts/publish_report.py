#!/usr/bin/env python3
"""Atomically publish a freeform report for its assigned attempt (G7)."""
import _reports
import sys  # noqa: E402
from pathlib import Path  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402


def main(argv=None):
    parser = OneLineParser(description=__doc__)
    parser.add_argument("--report", required=True)
    parser.add_argument("--attempt-id", required=True)
    args = parser.parse_args(argv)
    try:
        _reports.publish(args.report, args.attempt_id, args.report + ".tmp")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f"report publication refused: {exc}\n")


if __name__ == "__main__":
    main()
