#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""harvest ledger ── one entry per analyzed donor. stdlib only.

State-lane, not the permanent decisions ledger (deposit/sense/decay convention,
docs/traces.md). Non-committed generated state at ~/.claude/harvest-lib/ledger.jsonl.
Its job: make re-analysis cheap (same url returns a diff, not a full re-read) and
make "deliberately not adopted" durable across sessions.

entry shape (one JSON object per line):
  {"logged": "2026-07-19", "target": "github.com/anomalyco/opencode",
   "ref": "b95fe7b2d74b",                 # commit / version / build id pinned at read time
   "medium": "gh|closed|web|binary",
   "adopted": ["mutation lock-directory invariant", ...],   # invariants taken (mechanism names)
   "not_adopted": ["session storage", "todo replacement", ...],  # the other half of the deliverable
   "verdict": "clear|suspect|malicious",  # stage-0 provenance screen; absent = legacy entry
   "confidence": "high|mid|low",
   "brief": "path or note"}

usage:
  python3 ledger.py add <notes.json>     # merge entries (dedup by target; re-read appends to `seen`)
  python3 ledger.py recall <query>       # have I harvested this before? (name/url/adopted/not_adopted)
  python3 ledger.py seen <target> [ref]  # exit 0 + print prior entry if target harvested; 1 if new
                                         #   with ref: 0 only if same ref (else 3 = stale, re-read diff)
  python3 ledger.py digest [--days N]     # recent entries (default 30d)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

LIB = os.path.expanduser("~/.claude/harvest-lib")
LEDGER = os.path.join(LIB, "ledger.jsonl")


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _norm(target: str) -> str:
    """Normalize a target key so the same donor dedups across url spellings."""
    t = (target or "").strip().lower()
    for pre in ("https://", "http://", "git@", "ssh://"):
        if t.startswith(pre):
            t = t[len(pre):]
    return t.rstrip("/").removesuffix(".git")


def read_ledger() -> list:
    if not os.path.exists(LEDGER):
        return []
    out = []
    for line in open(LEDGER):
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def write_ledger(entries: list) -> None:
    os.makedirs(LIB, exist_ok=True)
    with open(LEDGER, "w") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def cmd_add(path: str) -> int:
    notes = json.load(open(path))
    if isinstance(notes, list):
        incoming = notes
    elif isinstance(notes, dict):
        incoming = notes.get("entries", [notes])
    else:
        raise SystemExit(f"ledger add: {path} must be a list or an object, got {type(notes).__name__}")
    ledger = read_ledger()
    by_key = {_norm(e.get("target", "")): e for e in ledger}
    added = reread = 0
    for e in incoming:
        target = e.get("target")
        if not target:
            continue
        e.setdefault("logged", today())
        e.setdefault("medium", "gh")
        e.setdefault("confidence", "mid")
        key = _norm(target)
        if key in by_key:
            prev = by_key[key]
            # re-analysis: record the new read (ref + date), keep first-seen date
            prev.setdefault("seen", []).append(
                {"logged": e["logged"], "ref": e.get("ref")})
            for field in ("adopted", "not_adopted", "confidence", "brief", "ref"):
                if e.get(field):
                    prev[field] = e[field]
            reread += 1
        else:
            by_key[key] = e
            ledger.append(e)
            added += 1
    write_ledger(ledger)
    print(f"harvest ledger: +{added} new / {reread} re-read / {len(ledger)} total")
    return 0


def cmd_recall(query: str) -> int:
    q = query.lower()
    hits = []
    for e in read_ledger():
        hay = " ".join([
            e.get("target", ""), " ".join(e.get("adopted", [])),
            " ".join(e.get("not_adopted", [])), e.get("brief", "")]).lower()
        if q in hay:
            hits.append(e)
    if not hits:
        print(f"harvest recall '{query}': not in ledger ── new donor, full analysis.")
        return 1
    print(f"harvest recall '{query}': {len(hits)} already harvested")
    for e in sorted(hits, key=lambda e: e.get("logged", "")):
        reread = f"  (re-read x{len(e['seen'])})" if e.get("seen") else ""
        print(f"  {e.get('logged')}  [{e.get('confidence','?')}] {e.get('target')}"
              f"  @{e.get('ref','?')}{reread}")
        if e.get("adopted"):
            print(f"           adopted: {', '.join(e['adopted'])}")
        if e.get("not_adopted"):
            print(f"           not adopted: {', '.join(e['not_adopted'])}")
    return 0


def cmd_seen(target: str, ref: str | None) -> int:
    key = _norm(target)
    for e in read_ledger():
        if _norm(e.get("target", "")) == key:
            verdict = str(e.get("verdict", "")).lower()
            if verdict in ("malicious", "suspect"):
                # Short-circuit ahead of the stale-ref path: a newer ref is no reason
                # to re-open a donor already screened as an attack.
                print(f"!! {verdict.upper()} donor ── screened {e.get('logged')} @{e.get('ref','?')}. "
                      f"Do not clone, install, or execute.")
                for n in e.get("not_adopted", []):
                    print(f"  - {n}")
                if e.get("brief"):
                    print(f"  brief: {e['brief']}")
                return 4
            if ref and e.get("ref") and ref != e["ref"]:
                print(f"harvested before @{e['ref']}; now @{ref} ── re-read the DIFF only "
                      f"(adopted: {', '.join(e.get('adopted', [])) or 'none'}).")
                return 3
            print(f"already harvested {e.get('logged')} @{e.get('ref','?')} "
                  f"[{e.get('confidence','?')}] ── skip full re-analysis.")
            if e.get("adopted"):
                print(f"  adopted: {', '.join(e['adopted'])}")
            if e.get("not_adopted"):
                print(f"  not adopted: {', '.join(e['not_adopted'])}")
            return 0
    print(f"'{target}' not harvested ── new donor.")
    return 1


def cmd_digest(days: int) -> int:
    cut = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    rows = [e for e in read_ledger() if e.get("logged", "") >= cut]
    print(f"harvest ledger, last {days}d: {len(rows)} entries")
    for e in sorted(rows, key=lambda e: e.get("logged", ""), reverse=True):
        flag = ""
        if str(e.get("verdict", "")).lower() in ("malicious", "suspect"):
            flag = f" !!{str(e['verdict']).upper()}"
        print(f"  {e.get('logged')}  [{e.get('confidence','?')}]{flag} {e.get('target')}")
        if e.get("adopted"):
            print(f"           adopted: {', '.join(e['adopted'])}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("path")
    r = sub.add_parser("recall"); r.add_argument("query")
    s = sub.add_parser("seen"); s.add_argument("target"); s.add_argument("ref", nargs="?")
    d = sub.add_parser("digest"); d.add_argument("--days", type=int, default=30)
    args = ap.parse_args()
    if args.cmd == "add":
        sys.exit(cmd_add(args.path))
    elif args.cmd == "recall":
        sys.exit(cmd_recall(args.query))
    elif args.cmd == "seen":
        sys.exit(cmd_seen(args.target, args.ref))
    elif args.cmd == "digest":
        sys.exit(cmd_digest(args.days))


if __name__ == "__main__":
    main()
