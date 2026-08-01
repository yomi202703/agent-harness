#!/usr/bin/env python3
"""Validate a Design System Project package against the open-design contract.

The contract is nexu-io/open-design's `design-systems/_schema`: a fixed package
shape plus 56 named tokens over four layers. Upstream enforces it with
TypeScript that needs their monorepo, so the contract is transcribed here as
data and checked with the stdlib.

Transcribed from packages/contracts/src/design-systems/token-schema.ts at
2026-08-02. When upstream moves, re-derive rather than patch: a hand-edited
copy of someone else's contract drifts silently.

    python3 design/check_design_package.py <package_dir>

Exit 0 when the package satisfies the contract, 1 when it does not, 2 when the
package cannot be read at all.
"""
import json
import pathlib
import re
import sys

REQUIRED_TOKENS = {
    # A1-identity: the brand must decide these. No fallback is meaningful.
    "--bg": "A1-identity",
    "--surface": "A1-identity",
    "--fg": "A1-identity",
    "--muted": "A1-identity",
    "--border": "A1-identity",
    "--accent": "A1-identity",
    "--font-display": "A1-identity",
    "--font-body": "A1-identity",
    # A1-structure: the skeleton of type scale, rhythm and container.
    "--text-xs": "A1-structure",
    "--text-sm": "A1-structure",
    "--text-base": "A1-structure",
    "--text-lg": "A1-structure",
    "--text-xl": "A1-structure",
    "--text-2xl": "A1-structure",
    "--text-3xl": "A1-structure",
    "--text-4xl": "A1-structure",
    "--leading-body": "A1-structure",
    "--leading-tight": "A1-structure",
    "--tracking-display": "A1-structure",
    "--section-y-desktop": "A1-structure",
    "--section-y-tablet": "A1-structure",
    "--section-y-phone": "A1-structure",
    "--container-max": "A1-structure",
    "--container-gutter-desktop": "A1-structure",
    "--container-gutter-tablet": "A1-structure",
    "--container-gutter-phone": "A1-structure",
    # A2: the brand may lean on a fallback, but the artifact still needs the
    # declaration because a generated page carries one :root block and nothing
    # else. A missing --motion-fast silently breaks every transition using it.
    "--accent-on": "A2",
    "--accent-hover": "A2",
    "--accent-active": "A2",
    "--success": "A2",
    "--warn": "A2",
    "--danger": "A2",
    "--font-mono": "A2",
    "--space-1": "A2",
    "--space-2": "A2",
    "--space-3": "A2",
    "--space-4": "A2",
    "--space-5": "A2",
    "--space-6": "A2",
    "--space-8": "A2",
    "--space-12": "A2",
    "--radius-sm": "A2",
    "--radius-md": "A2",
    "--radius-lg": "A2",
    "--radius-pill": "A2",
    "--elev-flat": "A2",
    "--elev-ring": "A2",
    "--elev-raised": "A2",
    "--focus-ring": "A2",
    "--motion-fast": "A2",
    "--motion-base": "A2",
    "--ease-standard": "A2",
    # B-slot: may collapse onto a sibling with var(), but must be declared so
    # the collapse is a choice on the record rather than an omission.
    "--surface-warm": "B-slot",
    "--fg-2": "B-slot",
    "--meta": "B-slot",
    "--border-soft": "B-slot",
}

SCHEMA_VERSION = "od-design-system-project/v1"
MANIFEST_REQUIRED = ("schemaVersion", "id", "name", "files")
DECLARATION = re.compile(r"(--[a-z0-9-]+)\s*:", re.IGNORECASE)


def declared_tokens(css: str) -> set:
    """Every custom property this stylesheet declares.

    Deliberately loose about which block a declaration sits in: a package may
    split :root from a dark-theme block, and a token declared in either is
    declared. Usage sites like var(--fg) are not declarations, so the pattern
    requires the colon to follow the name directly.
    """
    return {m.group(1) for m in DECLARATION.finditer(css)}


def validate(package_dir: pathlib.Path) -> list:
    """Return one message per contract violation. An empty list means valid."""
    problems = []

    manifest_path = package_dir / "manifest.json"
    if not manifest_path.exists():
        problems.append("manifest.json is missing")
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"manifest.json does not parse: {exc}")
            manifest = {}
        for field in MANIFEST_REQUIRED:
            if field not in manifest:
                problems.append(f"manifest.json is missing the required field {field}")
        if manifest.get("schemaVersion") not in (None, SCHEMA_VERSION):
            problems.append(
                f"manifest.json schemaVersion is {manifest['schemaVersion']!r}, "
                f"expected {SCHEMA_VERSION!r}"
            )

    for name in ("DESIGN.md", "tokens.css"):
        if not (package_dir / name).exists():
            problems.append(f"{name} is missing and is required by the v1 package shape")

    tokens_path = package_dir / "tokens.css"
    if tokens_path.exists():
        declared = declared_tokens(tokens_path.read_text(encoding="utf-8"))
        for name, layer in REQUIRED_TOKENS.items():
            if name not in declared:
                problems.append(f"tokens.css does not declare {name} ({layer})")

    return problems


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        print("usage: check_design_package.py <package_dir>", file=sys.stderr)
        return 2
    package_dir = pathlib.Path(argv[1]).expanduser()
    if not package_dir.is_dir():
        print(f"not a directory: {package_dir}", file=sys.stderr)
        return 2
    problems = validate(package_dir)
    if not problems:
        print(f"[PASS] {package_dir.name}: 56 tokens declared, package shape complete")
        return 0
    print(f"[FAIL] {package_dir.name}: {len(problems)} problems")
    for p in problems:
        print(f"  {p}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
