#!/usr/bin/env python3
"""Deterministic metadata vet gate for gh-seek and gh-pulse (Task 5).

The gate itself is never a constant chosen here: it is parsed out of the
fenced ```measured-gate``` JSON block in reference/api-facts.md at import
time (Task 4's vet_ab.py measured it; this module only applies it). A
missing or malformed block is a hard error telling the caller to run
vet_ab first -- there is no fallback threshold baked into this file.

Signal EXTRACTION is not duplicated here: every pure signal function
(fork_ratio, description_url_only, typosquat_distance, bulk_history,
apply_op) and the network-backed per-repo extractor (extract_repo, with
its cached_get etiquette) are imported from vet_ab.py, the single source.
Per-clause gate evaluation (the AND/None-propagation semantics of a
combine_with clause) is ALSO not re-derived here: vet_ab.clause_flag is
the one place that logic lives, used by both vet_ab.evaluate_gate (the
sweep) and this module's build_verdict (the gate). This module owns only
the gate: parsing it, walking clause_flag's per-clause verdicts to render
"reasons" and "tripped", and applying advisory marking (vet_ab keeps the
sweep, vet keeps the gate -- see vet_ab.py's own docstring).

Cost model (read this before wiring gh-pulse's bulk feed to `batch`):

  item-only signals (zero extra network calls; computed straight from a
  raw `/search/repositories` item, the same shape gh-pulse's feed already
  holds): stars, repo_age_days, stars_per_day, fork_ratio,
  description_url_only. typosquat_distance is also item-only in the sense
  that it makes no network call from here, but it is only SCORABLE if
  _dev/measure/popular.json is already cached (built once via
  `vet_ab.py popular`); if that cache is absent, typosquat_distance comes
  back None (unscorable) rather than triggering a fresh fetch -- `batch`
  never calls the network unless --deep is passed.

  --deep signals (one extra REST call per repo, plus one per distinct
  owner, deduped): owner_age_days, contributors_leq, has_binary_release,
  commit_count, bulk_history. Pass --deep only when the extra calls are
  affordable for the batch size in hand; gh-pulse's bulk feed use is
  expected to stay item-only (no --deep) to keep it cheap.

  RULING: --deep does not merely ADD those five deep-only signals -- it
  refreshes EVERY signal vet_ab.extract_repo recomputes from the live API
  (stars, repo_age_days, stars_per_day, fork_ratio, description_url_only,
  typosquat_distance included), overwriting whatever extract_offline_signals
  already derived from the (possibly stale) search item. This is
  deliberate: a fresh live GET is more current than a cached search-result
  item, and --deep is explicitly the "pay for freshness" path. A caller
  that wants the item's original offline values preserved alongside a
  deep re-check should not rely on --deep for that; it will not see them.

  `one <owner/name>` always goes deep (a single live extract_repo call),
  since it exists for one-off interactive lookups, not bulk feed use.

Subcommands:
  batch  repos.json --out vetted.json [--deep] [--popular popular.json]
         repos.json is a raw GitHub search-result payload: either a bare
         list of search items, or a dict with an "items" key (the shape
         GitHub's own /search/repositories response uses). Writes
         vetted.json: a list of
         {"full_name", "verdict": "pass"|"drop", "reasons": [...],
          "tripped": [...], "scorable_clauses": int, "gate_clauses": int,
          "unscorable": bool, "signals": {...}} -- nothing is ever dropped
         from the output list itself; a "drop" verdict always carries its
         reasons, never a silent removal. "tripped" is the machine-stable
         list of signal names that fired (e.g. ["stars"], [] on a pass) --
         for a histogram-by-signal consumer, use this, not "reasons"
         (free text meant for a human/log, not for parsing).
  one    <owner/name>
         Live single-repo lookup via vet_ab.extract_repo (full deep
         signal set, cached under _dev/vet-cache/ -- separate from
         vet_ab's own _dev/measure/ab-cache/ measurement cache, so a
         live vet.py run never mutates the frozen A/B benchmark cache).
         Prints the verdict object as JSON.

A row where every gate clause is unscorable (missing data on every
signal the gate names) is NOT a third verdict state: it verdicts "pass"
(fail open -- a gate that can prove nothing about a row does not drop
it) with an empty reasons list. This is a deliberate, documented default,
not an accidental fallthrough.

What was NOT documented, and cost a real misreading on 2026-07-30, is that
such a row was indistinguishable in the output from a row the gate actually
cleared. A five-arm code-search sweep produced 2048 rows and the run printed
"0 drop, 2048 pass", which reads as a clean population; every one of those
rows was unscorable, because /search/code items carry no stargazers_count,
created_at, pushed_at or topics and so no clause could fire. The verdict
semantics are unchanged (fail open stays), but every row now carries
`scorable_clauses`, `gate_clauses` and `unscorable`, the batch summary says
how many rows the gate could not read, and report.py surfaces the count
rather than folding them into the passed list unremarked. A gate that can
prove nothing must still say that it proved nothing.
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import vet_ab

HERE = Path(__file__).parent
API_FACTS_PATH = (HERE.parent / "reference" / "api-facts.md").resolve()
VET_CACHE_DIR = (HERE.parent / "_dev" / "vet-cache").resolve()

GATE_FENCE_RE = re.compile(r"```measured-gate\n(.*?)```", re.S)


# =========================================================================
# Gate: parsed from api-facts.md, never hand-authored here (Step 2)
# =========================================================================

def load_gate(path=None):
    """Parse the fenced ```measured-gate``` JSON block out of api-facts.md
    (or a fixture at `path`). Missing or malformed is a hard error naming
    the fix ("run vet_ab first") rather than a silent default threshold."""
    path = Path(path) if path is not None else API_FACTS_PATH
    text = path.read_text()
    m = GATE_FENCE_RE.search(text)
    if not m:
        raise RuntimeError(
            f"no fenced 'measured-gate' block found in {path} -- "
            "run vet_ab first (vet_ab.py popular && extract && evaluate, "
            "then record the winner in reference/api-facts.md)")
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        raise RuntimeError(
            f"measured-gate block in {path} is not valid JSON -- "
            f"run vet_ab first: {e}")
    gate = data.get("gate")
    if not isinstance(gate, list) or not gate:
        raise RuntimeError(
            f"measured-gate block in {path} has no non-empty 'gate' list -- "
            "run vet_ab first")
    return data


_GATE_DATA = load_gate()
GATE = _GATE_DATA["gate"]
ADVISORY_ONLY = bool(_GATE_DATA.get("advisory_only", False))
ADVISORY_REASON = _GATE_DATA.get("advisory_reason")


# =========================================================================
# Offline signal extraction from a raw search item (Step 2, item-only)
# =========================================================================

def _age_days(created_at):
    return vet_ab.age_days(created_at)


def extract_offline_signals(item, popular_entries):
    """Every signal computable from a raw search item plus an already-
    cached popular-names list, zero network calls. Reuses vet_ab's pure
    signal functions rather than re-deriving them."""
    full_name = item["full_name"]
    owner, name = full_name.split("/", 1)
    stars = item.get("stargazers_count")
    forks = item.get("forks_count")
    created_at = item.get("created_at")
    description = item.get("description")

    row = {"full_name": full_name, "owner": owner, "name": name, "stars": stars}

    age_days = _age_days(created_at)
    row["repo_age_days"] = age_days
    row["stars_per_day"] = (
        stars / max(age_days, 1) if (stars is not None and age_days is not None) else None)
    row["fork_ratio"] = (
        vet_ab.fork_ratio(forks, stars) if (forks is not None and stars is not None) else None)
    row["description_url_only"] = vet_ab.description_url_only(description, stars)

    dist, matched = vet_ab.typosquat_distance(name, full_name, popular_entries)
    row["typosquat_distance"] = dist
    row["_typosquat_matched"] = matched

    return row


def load_popular_entries(popular_path=None):
    """Read the cached popular-names list if it exists; never fetches
    (fetching is vet_ab's `popular` subcommand's job, a one-time setup
    step, not something `batch` should pay for per invocation)."""
    popular_path = Path(popular_path) if popular_path else vet_ab.POPULAR_PATH
    if popular_path.exists():
        return json.loads(popular_path.read_text())["entries"]
    return []


# =========================================================================
# Gate evaluation + verdict rendering (Step 2, the part vet.py owns)
# =========================================================================

def _clause_reason(clause, value):
    text = f"{clause['signal']} {clause['op']} {clause['value']} (value={value!r})"
    combine = clause.get("combine_with")
    if combine is not None:
        text += f" AND {combine['signal']} {combine['op']} {combine['value']}"
    return text


def build_verdict(full_name, row, gate=None, advisory_only=None, advisory_reason=None):
    """Evaluate `row` against `gate` (default: the module-level measured
    gate parsed from api-facts.md). verdict is "drop" only if at least one
    clause is scorable and tripped; otherwise "pass" (unscorable rows pass,
    fail-open, see module docstring). A drop always carries reasons naming
    every tripped clause; when advisory_only is set, every dropped row also
    carries "advisory: <advisory_reason>" alongside the signal reasons, so
    no downstream consumer can mistake an advisory drop for a
    strongly-grounded one.

    Per-clause evaluation delegates to vet_ab.clause_flag (the single
    source for a clause's AND/None-propagation semantics, shared with
    vet_ab.evaluate_gate) -- this function only renders human reasons and
    the machine-stable "tripped" signal-name list on top of that."""
    gate = GATE if gate is None else gate
    advisory_only = ADVISORY_ONLY if advisory_only is None else advisory_only
    advisory_reason = ADVISORY_REASON if advisory_reason is None else advisory_reason

    tripped_reasons = []
    tripped_signals = []
    scorable = 0
    for clause in gate:
        flag, value = vet_ab.clause_flag(row, clause)
        if flag is not None:
            scorable += 1
        if flag:
            tripped_reasons.append(_clause_reason(clause, value))
            if clause["signal"] not in tripped_signals:
                tripped_signals.append(clause["signal"])

    verdict = "drop" if tripped_reasons else "pass"
    reasons = list(tripped_reasons)
    if tripped_reasons and advisory_only:
        reasons.append(f"advisory: {advisory_reason}")

    return {
        "full_name": full_name,
        "verdict": verdict,
        "reasons": reasons,
        "tripped": tripped_signals,
        # How much of the gate could actually run on this row. A pass with
        # scorable_clauses == 0 is fail-open (see the module docstring), and
        # counting it as a pass alongside a row the gate really cleared is the
        # error this pair of fields exists to make impossible. Measured
        # 2026-07-30: a code-search sweep produced 2048 rows with every signal
        # null and reported "0 drop", which read as a clean population.
        "scorable_clauses": scorable,
        "gate_clauses": len(gate),
        "unscorable": scorable == 0,
        "signals": {k: v for k, v in row.items() if k != "full_name"},
    }


# =========================================================================
# batch (offline by default, --deep opts into vet_ab.extract_repo)
# =========================================================================

def vet_item(item, popular_entries, deep=False, cache_dir=None, owner_cache=None,
             gate=None, advisory_only=None, advisory_reason=None):
    row = extract_offline_signals(item, popular_entries)
    if deep:
        owner_cache = {} if owner_cache is None else owner_cache
        known = {}
        if "stargazers_count" in item:
            known["stargazers_count"] = item["stargazers_count"]
        if "created_at" in item:
            known["created_at"] = item["created_at"]
        owner_login = (item.get("owner") or {}).get("login")
        if owner_login:
            known["owner_login"] = owner_login
        deep_row = vet_ab.extract_repo(
            item["full_name"], popular_entries, owner_cache,
            cache_dir=cache_dir or VET_CACHE_DIR, known=known)
        for k, v in deep_row.items():
            if k not in ("full_name", "owner", "name"):
                row[k] = v
    return build_verdict(item["full_name"], row, gate=gate,
                          advisory_only=advisory_only, advisory_reason=advisory_reason)


def batch(repos_path, out_path=None, deep=False, cache_dir=None, popular_path=None):
    data = json.loads(Path(repos_path).read_text())
    items = data["items"] if isinstance(data, dict) and "items" in data else data
    popular = load_popular_entries(popular_path)
    owner_cache = {}
    results = [
        vet_item(item, popular, deep=deep, cache_dir=cache_dir, owner_cache=owner_cache)
        for item in items
    ]
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(json.dumps(results, indent=1))
    return results


# =========================================================================
# one (always deep, a single live lookup)
# =========================================================================

def one(full_name, cache_dir=None):
    popular = vet_ab.fetch_popular_names()["entries"]
    owner_cache = {}
    row = vet_ab.extract_repo(full_name, popular, owner_cache, cache_dir=cache_dir or VET_CACHE_DIR)
    return build_verdict(full_name, row)


# =========================================================================
# CLI
# =========================================================================

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    batch_p = sub.add_parser("batch", help="vet a raw search-result payload")
    batch_p.add_argument("repos_json")
    batch_p.add_argument("--out", default="vetted.json")
    batch_p.add_argument("--deep", action="store_true",
                          help="also fetch owner/contributors/releases/commits/tree "
                               "per repo (one extra REST call per repo, plus one per "
                               "distinct owner) -- costly for a bulk feed, off by default")
    batch_p.add_argument("--popular", default=None,
                          help="path to a cached popular-names list (default: "
                               "vet_ab's own _dev/measure/popular.json); typosquat_distance "
                               "is unscorable if this cache is absent -- batch never "
                               "fetches it fresh")

    one_p = sub.add_parser("one", help="vet a single live repo")
    one_p.add_argument("full_name", help="owner/name")

    args = ap.parse_args()

    if args.cmd == "batch":
        results = batch(args.repos_json, out_path=args.out, deep=args.deep,
                         popular_path=args.popular)
        n_drop = sum(1 for r in results if r["verdict"] == "drop")
        n_unscorable = sum(1 for r in results if r.get("unscorable"))
        print(f"[vet] {len(results)} items -> {n_drop} drop, "
              f"{len(results) - n_drop} pass -> {args.out}")
        # The pass count alone is what got misread on 2026-07-30. Say it here,
        # at the moment the operator sees the number, not only in the report.
        if n_unscorable:
            print(f"[vet] {n_unscorable} of those rows were UNSCORABLE: the gate "
                  f"had no data to read, so they passed fail-open and are not a "
                  f"cleared population. /search/code items carry no stars, dates "
                  f"or topics; re-run those rows with hydrated /repos metadata "
                  f"before treating the pass as evidence.")
        return

    if args.cmd == "one":
        result = one(args.full_name)
        print(json.dumps(result, indent=1))
        return


if __name__ == "__main__":
    main()
