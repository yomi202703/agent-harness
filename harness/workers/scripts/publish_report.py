#!/usr/bin/env python3
import _reports
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser


def main(argv=None):
    parser = OneLineParser()
    parser.add_argument("--report", required=True)
    parser.add_argument("--attempt-id", required=True)
    args = parser.parse_args(argv)
    try:
        _reports.publish(args.report, args.attempt_id, args.report + ".tmp")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f"report publication refused: {exc}\n")


if __name__ == "__main__":
    main()
