#!/usr/bin/env python3
"""Atomically publish a freeform report for its assigned attempt (G7)."""
import argparse
import _reports


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True)
    parser.add_argument("--attempt-id", required=True)
    args = parser.parse_args(argv)
    try:
        _reports.publish(args.report, args.attempt_id, args.report + ".tmp")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f"report publication refused: {exc}\n")


if __name__ == "__main__":
    main()
