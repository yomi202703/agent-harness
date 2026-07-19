#!/usr/bin/env python3
"""
Validate SVG assets before they ship (embedded or on disk).

Why this exists: SVGs are XML, and a generated file can look fine as text but
still be malformed in ways that break strict renderers. The most common one is a
descriptive comment containing "--" (illegal inside an XML comment per spec),
which several browsers render as a broken image instead of ignoring. This is
invisible unless the file is parsed or rendered: catching it here is cheaper than
catching it in a screenshot review.

Usage:
    python3 validate_svg.py <file_or_directory> [...]

Exits nonzero if any file fails to parse. Prints one line per file.
"""

import sys
import os
import re
import xml.etree.ElementTree as ET


def find_svgs(paths):
    for path in paths:
        if os.path.isdir(path):
            for root, _, files in os.walk(path):
                for f in files:
                    if f.lower().endswith(".svg"):
                        yield os.path.join(root, f)
        elif path.lower().endswith(".svg"):
            yield path


def check_double_hyphen_in_comments(text):
    # The most common real-world failure: a "--" inside a <!-- --> comment,
    # illegal XML that trips strict parsers even when the rest is fine.
    for match in re.finditer(r"<!--(.*?)-->", text, re.DOTALL):
        if "--" in match.group(1):
            return True
    return False


def validate(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    if check_double_hyphen_in_comments(text):
        return False, "double-hyphen ('--') inside an XML comment: illegal, breaks strict SVG rendering"

    try:
        ET.fromstring(text)
    except ET.ParseError as e:
        return False, f"XML parse error: {e}"

    return True, "ok"


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 validate_svg.py <file_or_directory> [...]", file=sys.stderr)
        sys.exit(1)

    files = list(find_svgs(sys.argv[1:]))
    if not files:
        print("No .svg files found under given paths.")
        sys.exit(0)

    any_failed = False
    for path in files:
        ok, msg = validate(path)
        status = "OK  " if ok else "FAIL"
        print(f"[{status}] {path} : {msg}")
        if not ok:
            any_failed = True

    sys.exit(1 if any_failed else 0)


if __name__ == "__main__":
    main()
