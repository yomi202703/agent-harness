#!/usr/bin/env python3
"""Build upstream.json from a pinned, complete clone.

The population is extracted rather than listed by hand, because a hand-written
list hides what it dropped: it can only count what it already counted, so
"everything is here" has no way to be false. Three populations come out of
this: the modules, the rule ids inside the retained modules, and the files
inside them. The modules matter most. Upstream is a monorepo, so "the whole
tree" is not a predicate, and narrowing it silently would be the hand-written
boundary this file exists to remove.

    python3 design/absorption/extract_upstream.py --from <clone> --write
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys

MARKER = re.compile(r"<!--\s*rule:([a-z0-9-]+)\s*-->")
REGISTRY_ENTRY = re.compile(
    r"\{[^{}]*?\bid:\s*'([a-z0-9-]+)'[^{}]*?\bcategory:\s*'(?:slop|quality)'[^{}]*?\}",
    re.S,
)
HERE = pathlib.Path(__file__).resolve().parent
MANIFEST = HERE / "upstream.json"
REPO = "https://github.com/pbakaus/impeccable"
RETAINING = {"absorbed", "present", "deferred"}


def rule_slugs(text: str) -> list:
    """Two written forms, never a guess at a third.

    The HTML-comment marker is how upstream's prose names a rule. Prose that
    happens to say 'rule:' is not one: 'Server restart rule: start ...' in
    live.md put three wrong numbers into the spec before this was pinned down.

    The second form is upstream's detector registry, where a rule is an object
    literal carrying both an `id` and a `category` drawn from upstream's own
    two-word vocabulary (`slop`, `quality`). Requiring the category is what
    keeps the form from reading every `id:` in a JavaScript file as a rule.
    Before this form existed, the 59 statements under `cli/` produced no rows
    at all and were accounted for only by their module's single deferred row,
    which is a population hidden behind a boundary rather than recorded at it
    (d-ah-20260803-001)."""
    return MARKER.findall(text) + REGISTRY_ENTRY.findall(text)


def git(clone: pathlib.Path, *args) -> str:
    out = subprocess.run(
        ["git", "-C", str(clone), *args], capture_output=True, text=True, check=True
    )
    return out.stdout.strip()


def extract(clone: pathlib.Path, modules: dict) -> dict:
    """modules maps a top-level directory name to its disposition. Every
    top-level entry must appear, so narrowing the population is a set of
    recorded rows rather than an unwritten filter."""
    if git(clone, "rev-parse", "--is-shallow-repository") == "true":
        raise ValueError(
            "the clone is shallow. A shallow tree can be missing content, and a "
            "smaller population makes completeness trivially provable"
        )
    if git(clone, "status", "--porcelain"):
        raise ValueError("the clone is not clean; commit, stash or remove local changes")

    tops = sorted(
        p.name for p in clone.iterdir() if p.name != ".git"
    )
    missing = [t for t in tops if t not in modules]
    if missing:
        raise ValueError(f"no disposition for: {', '.join(missing)}")

    files = []
    for name in tops:
        if modules[name] not in RETAINING:
            continue
        base = clone / name
        paths = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for p in paths:
            raw = p.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = ""
            files.append({
                "path": str(p.relative_to(clone)),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "rules": rule_slugs(text),
            })

    return {
        "repo": REPO,
        "commit": git(clone, "rev-parse", "HEAD"),
        "clone_is_complete": True,
        "extracted": datetime.date.today().isoformat(),
        "modules": [{"path": t, "disposition": modules[t]} for t in tops],
        "files": files,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from", dest="clone", required=True)
    ap.add_argument("--modules", help="JSON file mapping module name to disposition")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    modules = {}
    if args.modules:
        modules = json.loads(pathlib.Path(args.modules).read_text(encoding="utf-8"))
    elif MANIFEST.exists():
        prior = json.loads(MANIFEST.read_text(encoding="utf-8"))
        modules = {m["path"]: m["disposition"] for m in prior["modules"]}

    try:
        manifest = extract(pathlib.Path(args.clone).expanduser(), modules)
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    rules = sorted({r for f in manifest["files"] for r in f["rules"]})
    kept = [m["path"] for m in manifest["modules"] if m["disposition"] in RETAINING]
    print(f"[OK] {manifest['commit'][:12]}  modules kept: {', '.join(kept)}")
    print(f"     {len(manifest['files'])} files, {len(rules)} unique rule ids")
    if args.write:
        MANIFEST.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"     wrote {MANIFEST.relative_to(HERE.parents[1])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
