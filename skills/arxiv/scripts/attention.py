#!/usr/bin/env python3
"""Attention annotation over triaged survivors: weights, never decides.

    attention.py annotate VAULT_DIR [--out attention.json]

The enumerate+triage line says which papers are in scope; it says nothing
about which to read first, and a hurried preprint gets the same one line as
a landmark. This script annotates the `in` survivors with external
attention signals so the deliverable can carry a reading order. The line it
never crosses (owner ruling, same shape as gh-seek's screen tier 3): the
signals WEIGHT the presentation and never touch a verdict -- attention is
buyable (citation rings, bot mentions; the owner has met bought GitHub
stars), so filtering by it would hand the filter to whoever buys it, while
merely ordering by it costs at worst a misordered read.

Both sources were probed live 2026-07-23 (_dev/decisions.md) before this
was written -- what each actually returns, not what its docs imply:

- Semantic Scholar Graph API `POST /graph/v1/paper/batch` with
  `ids=["ARXIV:<id>", ...]`: free, no key, returns `citationCount` and
  `influentialCitationCount` per paper in one call (measured: 3 ids in one
  POST, fresh preprints 0/0, a hot report 3634/968). Fresh windows will be
  mostly zeros; a nonzero here days after submission is exactly the early
  signal worth surfacing.
- Hugging Face `GET /api/daily_papers?date=YYYY-MM-DD`: free, returns that
  day's curated picks with `paper.id` (an arxiv id), `paper.upvotes`,
  `paper.githubRepo`, `paper.githubStars` (measured 2026-07-15: 15 rows,
  all fields live). One endpoint therefore carries three distinct signals:
  editorial pick membership, community upvotes, and implementation-repo
  existence with its star count -- no GitHub API spend needed.

Output rows: {id, citations, influential, hf_daily, hf_upvotes,
github_repo, github_stars}, one per `in` survivor, plus a stdout digest of
the top rows by (hf_daily, citations, hf_upvotes). Missing signals are 0 /
false / null, never a dropped row -- every survivor stays annotated, so an
all-zeros row still reads as "no external attention yet", which is
information, not absence.
"""
import argparse
import datetime as dt
import json
import sys
import time
import urllib.request
from pathlib import Path

S2_BATCH = "https://api.semanticscholar.org/graph/v1/paper/batch"
S2_FIELDS = "citationCount,influentialCitationCount"
S2_CHUNK = 100       # batch endpoint accepts hundreds; 100 keeps payloads small
HF_DAILY = "https://huggingface.co/api/daily_papers?date={date}"
PAUSE_S = 1          # spacing between calls against both free endpoints


def in_ids(vault):
    verdicts = json.loads((vault / "verdicts.json").read_text(encoding="utf-8"))
    return [v["id"] for v in verdicts if v.get("verdict") == "in"]


def fetch_s2(ids, opener=None, sleep=None):
    """{arxiv_id: {citations, influential}} via the batch endpoint."""
    opener = opener or urllib.request.urlopen
    sleep = sleep or time.sleep
    out = {}
    for i in range(0, len(ids), S2_CHUNK):
        chunk = ids[i:i + S2_CHUNK]
        req = urllib.request.Request(
            S2_BATCH + "?fields=" + S2_FIELDS,
            data=json.dumps({"ids": [f"ARXIV:{x}" for x in chunk]}).encode(),
            headers={"Content-Type": "application/json"})
        with opener(req, timeout=60) as r:
            body = json.load(r)
        for arx_id, row in zip(chunk, body):
            if row:
                out[arx_id] = {"citations": row.get("citationCount") or 0,
                               "influential": row.get("influentialCitationCount") or 0}
        if i + S2_CHUNK < len(ids):
            sleep(PAUSE_S)
    return out


def day_range(since, until):
    d = dt.date.fromisoformat(since)
    end = dt.date.fromisoformat(until)
    while d <= end:
        yield d.isoformat()
        d += dt.timedelta(days=1)


def fetch_hf_daily(since, until, opener=None, sleep=None):
    """{arxiv_id: {hf_upvotes, github_repo, github_stars}} across every
    daily_papers page the window touches. A day whose page 404s or errors is
    reported (stderr) and skipped, never silently treated as an empty pick
    list."""
    opener = opener or urllib.request.urlopen
    sleep = sleep or time.sleep
    out = {}
    for day in day_range(since, until):
        try:
            with opener(HF_DAILY.format(date=day), timeout=60) as r:
                body = json.load(r)
        except Exception as exc:
            print(f"hf daily {day}: fetch failed ({exc}) -- day skipped, "
                  "membership for it unknown", file=sys.stderr)
            continue
        for row in body or []:
            paper = row.get("paper") or {}
            pid = paper.get("id")
            if pid:
                out[pid] = {"hf_upvotes": paper.get("upvotes") or 0,
                            "github_repo": paper.get("githubRepo"),
                            "github_stars": paper.get("githubStars")}
        sleep(PAUSE_S)
    return out


def annotate(ids, s2, hf):
    rows = []
    for i in ids:
        s = s2.get(i, {})
        h = hf.get(i, {})
        rows.append({
            "id": i,
            "citations": s.get("citations", 0),
            "influential": s.get("influential", 0),
            "hf_daily": i in hf,
            "hf_upvotes": h.get("hf_upvotes", 0),
            "github_repo": h.get("github_repo"),
            "github_stars": h.get("github_stars"),
        })
    return rows


def cmd_annotate(args):
    vault = Path(args.vault).expanduser()
    manifest = json.loads((vault / "manifest.json").read_text(encoding="utf-8"))
    since = manifest["since"]
    until = manifest.get("effective_until") or manifest["until"]
    ids = in_ids(vault)
    if not ids:
        print("no `in` verdicts in this vault; nothing to annotate")
        return 0

    s2 = fetch_s2(ids)
    hf = fetch_hf_daily(since, until)
    rows = annotate(ids, s2, hf)

    out_path = vault / (args.out or "attention.json")
    out_path.write_text(json.dumps(rows, indent=1, ensure_ascii=False),
                        encoding="utf-8")
    nonzero = [r for r in rows if r["citations"] or r["hf_daily"]]
    print(f"attention: {len(rows)} survivors annotated, "
          f"{len(nonzero)} with nonzero external attention -> {out_path.name}")
    ranked = sorted(rows, key=lambda r: (r["hf_daily"], r["citations"],
                                         r["hf_upvotes"]), reverse=True)
    for r in ranked[:10]:
        marks = []
        if r["hf_daily"]:
            marks.append(f"HF+{r['hf_upvotes']}")
        if r["citations"]:
            marks.append(f"cite {r['citations']}({r['influential']})")
        if r["github_repo"]:
            marks.append(f"code {r['github_repo']} {r['github_stars']}★")
        print(f"  {r['id']}  {' '.join(marks) or '-'}")
    print("annotation only: verdicts are untouched, ordering is the sole use.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("annotate", help="annotate `in` survivors with S2 + HF "
                                        "daily attention signals")
    a.add_argument("vault")
    a.add_argument("--out", default=None)
    a.set_defaults(func=cmd_annotate)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
