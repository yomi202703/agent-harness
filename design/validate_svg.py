#!/usr/bin/env python3
"""
Validate SVG assets before they ship (embedded or on disk).

Why this exists: SVGs are XML, and a generated file can look fine as text but
still be malformed in ways that break strict renderers. The most common one is a
descriptive comment containing "--" (illegal inside an XML comment per spec),
which several browsers render as a broken image instead of ignoring. This is
invisible unless the file is parsed or rendered: catching it here is cheaper than
catching it in a screenshot review.

Inline SVG counts. A chart drawn straight into a page is the same XML with
the same failure mode, and passing an .html file used to print "No .svg files
found" and exit 0 - a clean verdict on a document the gate had not looked at.
Every <svg> element inside an .html/.htm file is now pulled out and parsed on
its own.

Usage:
    python3 validate_svg.py <file_or_directory> [...]

Exits nonzero if any file fails to parse. Prints one line per file.
"""

import sys
import os
import re
import xml.etree.ElementTree as ET


MARKUP = (".html", ".htm")
SVG_BLOCK = re.compile(r"<svg\b.*?</svg\s*>", re.DOTALL | re.IGNORECASE)
SCRIPT_BLOCK = re.compile(r"<script\b.*?</script\s*>", re.DOTALL | re.IGNORECASE)


def find_svgs(paths):
    for path in paths:
        if os.path.isdir(path):
            for root, _, files in os.walk(path):
                for f in files:
                    if f.lower().endswith((".svg",) + MARKUP):
                        yield os.path.join(root, f)
        elif path.lower().endswith((".svg",) + MARKUP):
            yield path


def inline_svgs(text):
    """The <svg> elements written into a page. A page that builds its SVG in JS
    at run time is not visible here and never will be: this reads source.

    Script bodies are cut out first. A generator that concatenates
    `'<svg viewBox="0 0 ' + W + ...` looks exactly like markup to a regex, and
    parsing that half-written string reported a defect in a page that had
    none."""
    return SVG_BLOCK.findall(SCRIPT_BLOCK.sub("", text))


def check_double_hyphen_in_comments(text):
    # The most common real-world failure: a "--" inside a <!-- --> comment,
    # illegal XML that trips strict parsers even when the rest is fine.
    for match in re.finditer(r"<!--(.*?)-->", text, re.DOTALL):
        if "--" in match.group(1):
            return True
    return False


def validate_text(text, label):
    if check_double_hyphen_in_comments(text):
        return False, f"{label}double-hyphen ('--') inside an XML comment: illegal, breaks strict SVG rendering"
    try:
        ET.fromstring(text)
    except ET.ParseError as e:
        return False, f"{label}XML parse error: {e}"
    return True, "ok"


def validate(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    if path.lower().endswith(MARKUP):
        blocks = inline_svgs(text)
        if not blocks:
            return True, "no inline svg"
        for i, block in enumerate(blocks, 1):
            ok, msg = validate_text(block, f"inline svg {i}/{len(blocks)}: ")
            if not ok:
                return False, msg
        return True, f"ok ({len(blocks)} inline svg)"

    return validate_text(text, "")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 validate_svg.py <file_or_directory> [...]", file=sys.stderr)
        sys.exit(1)

    files = list(find_svgs(sys.argv[1:]))
    if not files:
        print("No .svg or .html files found under given paths.")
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
