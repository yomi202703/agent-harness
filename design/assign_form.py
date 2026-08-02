#!/usr/bin/env python3
"""Assign one macrostructure from the eligible set, and print the key.

The die exists because a ranked pick converges: the top-ranked shape is what
every run would ship. Ranking is not merely forbidden here, it is impossible,
because the eligible set is computed from the owner's answers rather than
written by the session. That is the whole difference from a weaker version
where the session lists candidates and a script picks among them: there the
ranking just moves into the listing.

    python3 design/assign_form.py --mode persuade --facts facts.json
    python3 design/assign_form.py --from a3f19c4e
    python3 design/assign_form.py --mode persuade --facts facts.json \
            --exclude 04 --reason "no supplied number, and inventing one is barred"
"""
import argparse
import hashlib
import json
import os
import pathlib
import secrets
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FORMS_DIR = ROOT / "skills" / "hallmark" / "references" / "macrostructures"
STATE = pathlib.Path(
    os.environ.get("XDG_STATE_HOME", pathlib.Path.home() / ".local" / "state")
) / "agent-harness" / "hallmark" / "form-keys.json"

SURFACES = ("persuade", "operate", "read", "experience")


def parse_frontmatter(path: pathlib.Path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"{path.name} has no frontmatter")
    body = text.split("\n---\n", 1)[0][4:]
    out = {}
    for line in body.split("\n"):
        if not line.strip():
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if value.startswith("["):
            out[key.strip()] = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        else:
            out[key.strip()] = value.strip('"')
    out["file"] = path.name
    return out


def read_forms(dirpath: pathlib.Path = FORMS_DIR) -> list:
    return [parse_frontmatter(p) for p in sorted(dirpath.glob("*.md"))]


def eligible(forms: list, mode: str, facts: dict):
    """(kept, why). why maps an excluded id to the first requires token that
    excluded it. A missing fact is a false fact: the owner did not say yes."""
    kept, why = [], {}
    for form in forms:
        if mode not in form["surfaces"]:
            why[form["id"]] = f"surfaces does not carry {mode}"
            continue
        unmet = next((t for t in form["requires"] if not facts.get(t, False)), None)
        if unmet:
            why[form["id"]] = unmet
        else:
            kept.append(form)
    return kept, why


def assign(forms: list, seed: str) -> dict:
    """Pick one, deterministically in the seed. The seed is drawn per run, not
    derived from the inputs: a hash of the inputs would make the same fact
    sheet always return the same shape and make a re-roll a no-op."""
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    index = int.from_bytes(digest[:8], "big") % len(forms)
    return sorted(forms, key=lambda f: f["id"])[index]


def load_keys() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {}


def save_key(key: str, record: dict) -> None:
    keys = load_keys()
    keys[key] = record
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(keys, ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mode", choices=SURFACES)
    ap.add_argument("--facts", help="JSON file of the owner's yes/no answers")
    ap.add_argument("--exclude", action="append", default=[], metavar="ID")
    ap.add_argument("--reason", action="append", default=[], metavar="TEXT")
    ap.add_argument("--from", dest="from_key", metavar="KEY")
    args, unknown = ap.parse_known_args(argv)

    if unknown:
        print(
            f"unrecognised: {' '.join(unknown)}\n"
            "This script takes the owner's answers, not the brief. A brief string as "
            "input leaves the same hole one level up: the session would be paraphrasing "
            "the brief into facts.",
            file=sys.stderr,
        )
        return 2

    if args.from_key:
        record = load_keys().get(args.from_key)
        if not record:
            print(f"no record for key {args.from_key}", file=sys.stderr)
            return 1
        print(f"Macrostructure: {record['assigned']} (key {args.from_key})")
        return 0

    if not args.mode or not args.facts:
        print("--mode and --facts are both required", file=sys.stderr)
        return 2

    if len(args.exclude) != len(args.reason):
        print(
            "each --exclude needs its own --reason. An exclusion with no reason is a "
            "taste re-roll wearing a factual name.",
            file=sys.stderr,
        )
        return 2

    facts = json.loads(pathlib.Path(args.facts).read_text(encoding="utf-8"))
    forms = read_forms()
    keep, why = eligible(forms, args.mode, facts)

    excluded = dict(zip(args.exclude, args.reason))
    keep = [f for f in keep if f["id"] not in excluded]
    for form_id, reason in excluded.items():
        why[form_id] = f"excluded by the owner: {reason}"

    if not keep:
        print(f"eligible set is empty for --mode {args.mode}.")
        print("what excluded each shape:")
        for form_id in sorted(why):
            print(f"  {form_id}  {why[form_id]}")
        return 1

    key = secrets.token_hex(4)
    chosen = assign(keep, key)
    save_key(key, {
        "mode": args.mode,
        "facts": facts,
        "excluded": excluded,
        "eligible": [f["id"] for f in keep],
        "assigned": chosen["file"],
    })

    if len(keep) == 1:
        print(f"one shape is eligible; no die was rolled: {chosen['file']} (key {key})")
    else:
        print(f"Macrostructure: {chosen['file']} (key {key})")
        print(f"eligible set was {len(keep)}: {', '.join(f['id'] for f in keep)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
