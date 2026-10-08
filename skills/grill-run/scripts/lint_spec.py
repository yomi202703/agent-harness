#!/usr/bin/env python3
"""Check spec structure, references and declared paths; not semantic correctness."""
import argparse
from pathlib import Path
import sys
from spec_contract import lint_bytes, sha256
from process_scope import RunError


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    try:
        data = args.spec.read_bytes()
        lint_bytes(data, args.repo)
        print(f"SPEC-OK sha256={sha256(data)}")
        return 0
    except (OSError, RunError) as error:
        print(f"SPEC-INVALID: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
