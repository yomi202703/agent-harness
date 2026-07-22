#!/usr/bin/env python3
"""Label every surviving row. Never drop one.

    label.py prompt "QUERY" --out label-prompt.md
    label.py split kept.json --batch 100 --out batches/
    label.py check kept.json labels.json

The owner's constraint is that nothing gets deleted, which is not the same as
nothing gets judged. Without a per-row label a dirty arm is unusable as a whole:
`filter=eagle` holds 67 genuine draft models that no other arm reaches, and also
nvidia/Eagle2.5-8B and nvidia/LocateAnything-3B, which are vision-language models
with nothing to do with the topic. Including the arm puts two VLMs at the top of
the page; excluding it loses 67 real models. A label lets both happen.

So the judgement here decides where a row goes, never whether it exists. The one
thing that must not happen is a silent drop: an agent handed 400 rows can return
380 and read as confident. `check` refuses anything short, doubled, unknown, or
addressed to a record that was never sent.
"""
import argparse
import json
import os
import sys

LABELS = ("origin", "derived", "requant", "eval-only", "unclear")
WHY_MIN = 12        # shorter than this is a shrug, not a reason

PROMPT = """\
You are labelling HuggingFace model repositories so a human can scan them in
groups. You are not deciding what is worth keeping. Every record you are given
gets a label and stays on the page.

## What the owner is looking for

{query}

## Labels

- `origin`: the repository publishing the method or the trained artifact itself,
  by the group that made it; a method's own reference checkpoint keeps this
  label even when it is trained on top of someone else's base model, because
  this grouping exists to answer where a method came from
- `derived`: trained or adapted from something else and adding weights of its own
  (fine-tune, draft head, adapter, distillation), by someone other than the
  method's own authors
- `requant`: the same artifact repackaged in another precision or format (GGUF,
  AWQ, MLX, FP8, exl2) without new training
- `eval-only`: benchmark results, configs, or evaluation harnesses with no usable
  weights
- `unclear`: the card does not say enough to place it

## Rules

- Exactly one label per record, for every record. Returning fewer records than
  you were given is the one failure that matters here.
- `why` is one sentence naming the evidence you used. Fewer than {why_min}
  characters of "looks fine" will be rejected.
- Off-topic is not a label. A vision-language model that landed in the pool by a
  tag collision still gets its real label, and the page will show it.

## Output

A JSON list, nothing else:

[{{"id": "owner/name", "label": "derived", "why": "eagle3 draft head for Qwen3.6-27B"}}]
"""


class CoverageError(Exception):
    """Labelling did not cover the input exactly once. Never continue past this."""


def build_prompt(query):
    return PROMPT.format(query=query, why_min=WHY_MIN)


def split_batches(records, size):
    if size <= 0:
        raise ValueError("batch size must be a positive integer, got %r" % (size,))
    return [records[i:i + size] for i in range(0, len(records), size)]


def check(records, labels):
    """Every input id carries exactly one valid label with a real reason."""
    wanted = [r["id"] for r in records]
    wanted_set = set(wanted)
    seen = {}
    problems = []
    seen_wanted = set()
    for rid in wanted:
        if rid in seen_wanted:
            problems.append("%s: duplicated in records input" % rid)
        seen_wanted.add(rid)
    for entry in labels:
        if not isinstance(entry, dict):
            problems.append("labelled entry is not an object: %r" % (entry,))
            continue
        rid = entry.get("id")
        if rid not in wanted_set:
            problems.append("%s: labelled but never sent" % rid)
            continue
        if rid in seen:
            problems.append("%s: labelled twice" % rid)
            continue
        seen[rid] = entry
        if entry.get("label") not in LABELS:
            problems.append("%s: unknown label %r (expected one of %s)"
                            % (rid, entry.get("label"), ", ".join(LABELS)))
        if len((entry.get("why") or "").strip()) < WHY_MIN:
            problems.append("%s: `why` is shorter than %d characters"
                            % (rid, WHY_MIN))
    for rid in wanted:
        if rid not in seen:
            problems.append("%s: no label" % rid)
    if problems:
        raise CoverageError(
            "labelling did not cover the input exactly once:\n  "
            + "\n  ".join(problems[:40])
            + ("\n  ... and %d more" % (len(problems) - 40) if len(problems) > 40 else ""))
    return {"covered": len(seen)}


def cmd_prompt(args):
    text = build_prompt(args.query)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    return 0


def cmd_split(args):
    records = json.load(open(args.records, encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)
    batches = split_batches(records, args.batch)
    for i, batch in enumerate(batches):
        path = os.path.join(args.out, "batch-%03d.json" % i)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(batch, fh, ensure_ascii=False)
    print("%d records -> %d batches in %s" % (len(records), len(batches), args.out))
    return 0


def cmd_check(args):
    records = json.load(open(args.records, encoding="utf-8"))
    labels = json.load(open(args.labels, encoding="utf-8"))
    result = check(records, labels)
    print("covered %d / %d" % (result["covered"], len(records)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("prompt", help="build the labelling prompt")
    p.add_argument("query")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_prompt)
    s = sub.add_parser("split", help="batch surviving records for labelling")
    s.add_argument("records")
    s.add_argument("--batch", type=int, default=100)
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_split)
    c = sub.add_parser("check", help="every record labelled exactly once")
    c.add_argument("records")
    c.add_argument("labels")
    c.set_defaults(func=cmd_check)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
