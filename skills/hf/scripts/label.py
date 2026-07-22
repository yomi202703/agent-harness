#!/usr/bin/env python3
"""Label every surviving row. Never drop one.

    label.py prompt --out label-prompt.md
    label.py split kept.json --batch 100 --out batches/ --cache ~/research/models/.labels.jsonl
    label.py check kept.json labels.json
    label.py learn kept.json labels.json --cache ~/research/models/.labels.jsonl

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

The prompt carries no query. A label answers what an artifact is and where it
came from, never whether it fits the search, which is what makes the same row
labellable once and reusable forever. Handing the executor a want it must not
act on invites it to act on the want anyway, and it is the reason the cache
below is sound rather than a guess.

Labelling is the expensive stage: the first live run judged 852 rows, which
cost more than every request the run made. `--cache` is an append-only JSONL
outside any vault, keyed on id and `lastModified`, so a row whose artifact has
not changed since it was judged is never sent to an executor twice. A moved
`lastModified` means the repository changed under the label, so that row goes
back into a batch.

`split` writes a projection, not the record. A record carries its chat
template verbatim, so a hundred of them is tens of thousands of tokens of
jinja and no executor can read the batch at all; the first live run had to
build its own column view by hand to get through the pass.
"""
import argparse
import json
import os
import re
import sys

LABELS = ("origin", "derived", "requant", "eval-only", "unclear")
WHY_MIN = 12        # shorter than this is a shrug, not a reason

PROMPT = """\
You are labelling HuggingFace model repositories so a human can scan them in
groups. You are not deciding what is worth keeping. Every record you are given
gets a label and stays on the page. What the owner is searching for is
deliberately not shown: a label says what an artifact is and where it came
from, never whether it fits a search.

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


def build_prompt():
    return PROMPT.format(why_min=WHY_MIN)


NOISE = re.compile(r"^(region:|endpoints_|autotrain|has_space|doi:|license:|"
                   r"arxiv:|dataset:|safetensors|transformers|pytorch|"
                   r"conversational|text-generation-inference|compressed-tensors|"
                   r"deploy:|model-index|base_model:)")


def project(record):
    """The columns a labeller needs, and nothing that would drown them.

    A record holds `config.chat_template_jinja` verbatim. At a hundred records
    a batch that is tens of thousands of tokens of template with the seven
    fields anyone actually labels from buried inside it.
    """
    total = ((record.get("safetensors") or {}).get("total")) or 0
    base = [t.split("base_model:", 1)[-1]
            for t in (record.get("tags") or [])
            if t.startswith("base_model:") and t.count(":") > 1]
    return {
        "id": record["id"],
        "model_type": (record.get("config") or {}).get("model_type"),
        "params": round(total / 1e9, 1) if total else None,
        "downloads": record.get("downloads", 0),
        "likes": record.get("likes", 0),
        "createdAt": (record.get("createdAt") or "")[:10],
        "base_model": base,
        "tags": [t for t in (record.get("tags") or []) if not NOISE.match(t)][:12],
        "arms": record.get("_arms", []),
    }


def cache_key(record):
    """An artifact is the same artifact while its `lastModified` has not moved."""
    return (record["id"], (record.get("lastModified") or "")[:19])


def load_cache(path):
    """id -> entry, last line wins. A missing or unreadable line is skipped, not
    fatal: a corrupt cache must cost re-labelling, never the run.

    An entry is admitted only when it carries everything `partition` will read
    back out and everything `check` will later demand of it. Validating fewer
    fields than that turns a truncated line into a KeyError one call later,
    which is the same run-ending failure this docstring promises against.
    """
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not entry.get("id") or entry.get("label") not in LABELS:
                continue
            if len(str(entry.get("why") or "").strip()) < WHY_MIN:
                continue
            if not str(entry.get("lastModified") or "").strip():
                continue
            out[entry["id"]] = entry
    return out


def partition(records, cache):
    """(records still needing a label, labels reused from the cache)."""
    fresh, reused = [], []
    for record in records:
        rid, stamp = cache_key(record)
        hit = cache.get(rid)
        if hit and hit.get("lastModified") == stamp:
            reused.append({"id": rid, "label": hit["label"], "why": hit["why"]})
        else:
            fresh.append(record)
    return fresh, reused


def cache_lines(records, labels):
    """New cache entries for `labels`, stamped with each record's lastModified."""
    stamps = dict(cache_key(r) for r in records)
    out = []
    for entry in labels:
        rid = entry.get("id")
        if rid in stamps:
            out.append({"id": rid, "lastModified": stamps[rid],
                        "label": entry["label"], "why": entry["why"]})
    return out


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
    text = build_prompt()
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    return 0


def cmd_split(args):
    records = json.load(open(args.records, encoding="utf-8"))
    fresh, reused = partition(records, load_cache(args.cache))
    os.makedirs(args.out, exist_ok=True)
    batches = split_batches([project(r) for r in fresh], args.batch)
    for i, batch in enumerate(batches):
        path = os.path.join(args.out, "batch-%03d.json" % i)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(batch, fh, ensure_ascii=False, indent=1)
    cached_out = os.path.join(args.out, "cached.json")
    with open(cached_out, "w", encoding="utf-8") as fh:
        json.dump(reused, fh, ensure_ascii=False, indent=1)
    print("%d records: %d reused from cache -> %s, %d to label -> %d batches in %s"
          % (len(records), len(reused), cached_out, len(fresh), len(batches), args.out))
    print("concatenate the batch results WITH cached.json into labels.json; "
          "`check` counts every row, cached or not")
    return 0


def cmd_learn(args):
    records = json.load(open(args.records, encoding="utf-8"))
    labels = json.load(open(args.labels, encoding="utf-8"))
    check(records, labels)          # never cache a labelling that did not pass
    lines = cache_lines(records, labels)
    with open(args.cache, "a", encoding="utf-8") as fh:
        for entry in lines:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print("appended %d entries -> %s" % (len(lines), args.cache))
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
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_prompt)
    s = sub.add_parser("split", help="batch surviving records for labelling")
    s.add_argument("records")
    s.add_argument("--batch", type=int, default=100)
    s.add_argument("--out", required=True)
    s.add_argument("--cache", help="append-only JSONL of labels from earlier runs")
    s.set_defaults(func=cmd_split)
    c = sub.add_parser("check", help="every record labelled exactly once")
    c.add_argument("records")
    c.add_argument("labels")
    c.set_defaults(func=cmd_check)
    l = sub.add_parser("learn", help="append a checked labelling to the cache")
    l.add_argument("records")
    l.add_argument("labels")
    l.add_argument("--cache", required=True)
    l.set_defaults(func=cmd_learn)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
