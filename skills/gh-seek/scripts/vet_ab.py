#!/usr/bin/env python3
"""Signal A/B and measured gate constants for gh-seek vet filtering (Task 4).

OWNER DIRECTIVE: no threshold constant may reach vet.py that was not measured
here and recorded, with the sweep that produced it, in reference/api-facts.md.
This file: extracts signal vectors for the benchmark repos in bench.json
(caching every raw response under _dev/measure/ab-cache/), sweeps thresholds
per signal, evaluates 2-3 signal combinations, and prints the full table the
gate constants are chosen from. stdlib only.

Subcommands:
  popular   fetch/cache top-starred repo names (typosquat reference list)
  extract   run signal extraction over bench.json -> ab-signals.json
  evaluate  sweep thresholds + combinations over ab-signals.json, print table
  domain-ab fetch a topic-unrestricted mid-tier sample and compare gate fpr
            against the topic:llm-restricted mid-tier slice already in bench.json
"""
import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bench
import ghapi

HERE = Path(__file__).parent
MEASURE_DIR = (HERE.parent / "_dev" / "measure").resolve()
CACHE_DIR = MEASURE_DIR / "ab-cache"
POPULAR_PATH = MEASURE_DIR / "popular.json"
BENCH_PATH = MEASURE_DIR / "bench.json"
SIGNALS_PATH = MEASURE_DIR / "ab-signals.json"
DOMAIN_AB_PATH = MEASURE_DIR / "domain-ab.json"

BINARY_EXTS = {".exe", ".dll", ".msi", ".scr", ".bat", ".apk"}
POPULAR_N = 1000

SIGNAL_NAMES = (
    "owner_age_days", "repo_age_days", "stars", "stars_per_day", "fork_ratio",
    "contributors_leq", "has_binary_release", "commit_count", "bulk_history",
    "typosquat_distance", "description_url_only",
)


# =========================================================================
# Pure functions (Step 2: unit-tested, no network)
# =========================================================================

def levenshtein(a, b):
    """Classic edit-distance DP, 15 lines."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[-1]


def normalized_levenshtein(a, b):
    denom = max(len(a), len(b))
    if denom == 0:
        return 0.0
    return levenshtein(a, b) / denom


def typosquat_distance(name, full_name, popular_entries):
    """Min normalized Levenshtein distance of `name` against the popular-names
    list, excluding an exact self-match (a repo that IS in the top-N list is
    not a typosquat of itself). Returns (distance, matched_name), or
    (None, None) if the popular list is empty (unscorable)."""
    best_dist, best_name = None, None
    for entry in popular_entries:
        if entry.get("full_name") == full_name:
            continue
        d = normalized_levenshtein(name.lower(), entry["name"].lower())
        if best_dist is None or d < best_dist:
            best_dist, best_name = d, entry["name"]
    return (best_dist, best_name) if best_dist is not None else (None, None)


def fork_ratio(forks, stars):
    return forks / max(stars, 1)


LINK_LAST_RE = re.compile(r'[?&]page=(\d+)>;\s*rel="last"')


def parse_link_last_page(link_header):
    if not link_header:
        return None
    m = LINK_LAST_RE.search(link_header)
    return int(m.group(1)) if m else None


URL_ONLY_RE = re.compile(r"^\s*https?://\S+\s*$")


def description_url_only(description, stars, star_threshold=50):
    if stars is None or stars <= star_threshold:
        return False
    if description is None or description.strip() == "":
        return True
    return bool(URL_ONLY_RE.match(description))


def bulk_history(commit_count, file_count, truncated, commit_threshold=3, file_threshold=50):
    if commit_count is None or file_count is None:
        return None
    if truncated:
        return commit_count <= commit_threshold
    return commit_count <= commit_threshold and file_count > file_threshold


def median(values):
    """None-safe median, used for the domain A/B distribution comparison."""
    vals = sorted(v for v in values if v is not None)
    n = len(vals)
    if n == 0:
        return None
    mid = n // 2
    return vals[mid] if n % 2 else (vals[mid - 1] + vals[mid]) / 2


def apply_op(value, op, threshold):
    if value is None:
        return None
    if op == "<":
        return value < threshold
    if op == "<=":
        return value <= threshold
    if op == ">":
        return value > threshold
    if op == ">=":
        return value >= threshold
    if op == "==":
        return value == threshold
    if op == "!=":
        return value != threshold
    raise ValueError(f"unknown op {op!r}")


def clause_flag(row, clause):
    """Evaluate ONE gate clause against `row`. Returns (flag, value): flag
    is True/False/None (None = unscorable) and value is the row's raw
    value for clause['signal'] (the primary signal, useful to callers that
    render a human reason against the tripped clause, e.g. vet.py). A
    combine_with sub-condition AND's another signal in; either side
    unscorable makes the whole clause unscorable (None), never a silent
    False. This is the single-clause primitive both evaluate_gate below
    and vet.py's gate application are built on -- AND/None-propagation
    semantics for one clause live here and only here."""
    v = row.get(clause["signal"])
    flag = apply_op(v, clause["op"], clause["value"])
    combine = clause.get("combine_with")
    if combine is not None:
        cv = row.get(combine["signal"])
        cflag = apply_op(cv, combine["op"], combine["value"])
        flag = None if (flag is None or cflag is None) else (flag and cflag)
    return flag, v


def evaluate_gate(row, gate):
    """OR across clauses (each clause itself evaluated by clause_flag, so
    its combine_with AND and None-propagation are not re-derived here). A
    row is unscorable (None) only if every clause is unscorable; a single
    scored-False clause plus unscorable ones still yields a definite
    False, not None."""
    saw_scored = False
    flagged_any = False
    for clause in gate:
        flag, _value = clause_flag(row, clause)
        if flag is not None:
            saw_scored = True
            if flag:
                flagged_any = True
    if not saw_scored:
        return None
    return flagged_any


def threshold_rates(good_rows, bad_rows, signal, op, threshold):
    """bad-recall, good-fpr, and n_scorable for one signal at one threshold."""
    def rates(rows):
        scorable = [r.get(signal) for r in rows if r.get(signal) is not None]
        if not scorable:
            return None, 0
        flagged = sum(1 for v in scorable if apply_op(v, op, threshold))
        return flagged / len(scorable), len(scorable)

    good_fpr, n_good = rates(good_rows)
    bad_recall, n_bad = rates(bad_rows)
    return {
        "good_fpr": good_fpr, "n_scorable_good": n_good,
        "bad_recall": bad_recall, "n_scorable_bad": n_bad,
    }


def gate_rates(good_rows, bad_rows, gate):
    def rates(rows):
        scored = [evaluate_gate(r, gate) for r in rows]
        scorable = [s for s in scored if s is not None]
        if not scorable:
            return None, 0
        return sum(scorable) / len(scorable), len(scorable)

    good_fpr, n_good = rates(good_rows)
    bad_recall, n_bad = rates(bad_rows)
    return {
        "good_fpr": good_fpr, "n_scorable_good": n_good,
        "bad_recall": bad_recall, "n_scorable_bad": n_bad,
    }


# =========================================================================
# Caching (every raw response keyed by URL path)
# =========================================================================

def cache_key(url_path):
    safe = re.sub(r"[^A-Za-z0-9]+", "_", url_path.strip("/"))
    return safe[:200] or "root"


def cached_get(url_path, accept="application/vnd.github+json", cache_dir=None):
    """A dead call is data, not a crash: ghapi.get raises RuntimeError on a
    double 403/429 (ToS-blocked repos and transient rate-limit both do this
    the same way -- see reference/api-facts.md). Catching here, at the one
    call site every signal goes through, means every downstream status==200
    / status==404 / status==409 check already treats status=None as the
    unscorable case with zero further changes, and the failure itself is
    still cached so a rerun does not re-pay the retry-and-raise cost."""
    cache_dir = cache_dir or CACHE_DIR
    p = cache_dir / f"{cache_key(url_path)}.json"
    if p.exists():
        return json.loads(p.read_text())
    try:
        status, hdr, body = ghapi.get(url_path, accept=accept)
        entry = {"status": status, "link": hdr.get("Link"), "body": body, "error": None}
    except Exception as e:
        entry = {"status": None, "link": None, "body": None, "error": repr(e)}
    cache_dir.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(entry))
    return entry


# =========================================================================
# popular-names list (typosquat reference), cached
# =========================================================================

def fetch_popular_names(n=POPULAR_N, cache_path=None):
    cache_path = cache_path or POPULAR_PATH
    if cache_path.exists():
        return json.loads(cache_path.read_text())
    entries, page = [], 1
    while len(entries) < n and page <= 10:
        status, hdr, body = ghapi.get(
            f"/search/repositories?q=stars:%3E1&sort=stars&order=desc&per_page=100&page={page}")
        if status != 200:
            raise RuntimeError(f"popular-names search failed: {status} {body!r}")
        items = body["items"]
        entries += [{"name": i["name"], "full_name": i["full_name"],
                     "stars": i["stargazers_count"]} for i in items]
        if len(items) < 100:
            break
        page += 1
        time.sleep(2)
    data = {"fetched_at": dt.datetime.now().isoformat(), "n": len(entries[:n]),
            "entries": entries[:n]}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(data, indent=1))
    return data


# =========================================================================
# Per-repo signal extraction (network, cached)
# =========================================================================

def _binary_release_from_body(body):
    if not isinstance(body, dict) or "assets" not in body:
        return None
    for asset in body.get("assets", []):
        name = asset.get("name", "")
        if any(name.lower().endswith(ext) for ext in BINARY_EXTS):
            return True
    return False


def extract_repo(full_name, popular_entries, owner_cache, cache_dir=None, known=None):
    """known: pre-fetched free fields from bench.json (good side): stars,
    created_at, owner_login -- used only as a fallback if the live repo GET
    itself fails (repo gone/blocked), never in place of a fresh call when one
    succeeds, so live signals stay measured, not remembered."""
    known = known or {}
    owner, name = full_name.split("/", 1)
    row = {"full_name": full_name, "owner": owner, "name": name}

    repo_resp = cached_get(f"/repos/{full_name}", cache_dir=cache_dir)
    repo_body = repo_resp["body"] if repo_resp["status"] == 200 else None

    stars = repo_body["stargazers_count"] if repo_body else known.get("stargazers_count")
    forks = repo_body["forks_count"] if repo_body else None
    created_at = repo_body["created_at"] if repo_body else known.get("created_at")
    description = repo_body.get("description") if repo_body else None
    row["_repo_status"] = repo_resp["status"]
    row["stars"] = stars

    if created_at:
        age_days = (dt.datetime.now(dt.timezone.utc)
                    - dt.datetime.fromisoformat(created_at.replace("Z", "+00:00"))).days
        row["repo_age_days"] = age_days
        row["stars_per_day"] = stars / max(age_days, 1) if stars is not None else None
    else:
        row["repo_age_days"] = None
        row["stars_per_day"] = None

    row["fork_ratio"] = fork_ratio(forks, stars) if (forks is not None and stars is not None) else None

    owner_login = (repo_body or {}).get("owner", {}).get("login") if repo_body else known.get("owner_login")
    if owner_login:
        if owner_login not in owner_cache:
            oresp = cached_get(f"/users/{owner_login}", cache_dir=cache_dir)
            owner_cache[owner_login] = oresp["body"].get("created_at") if oresp["status"] == 200 else None
        owner_created = owner_cache[owner_login]
        if owner_created:
            row["owner_age_days"] = (
                dt.datetime.now(dt.timezone.utc)
                - dt.datetime.fromisoformat(owner_created.replace("Z", "+00:00"))).days
        else:
            row["owner_age_days"] = None
    else:
        row["owner_age_days"] = None

    contrib_resp = cached_get(f"/repos/{full_name}/contributors?per_page=2", cache_dir=cache_dir)
    if contrib_resp["status"] == 200 and isinstance(contrib_resp["body"], list):
        row["contributors_leq"] = len(contrib_resp["body"])
    else:
        row["contributors_leq"] = None

    rel_resp = cached_get(f"/repos/{full_name}/releases/latest", cache_dir=cache_dir)
    if rel_resp["status"] == 404:
        row["has_binary_release"] = False
    elif rel_resp["status"] == 200:
        row["has_binary_release"] = _binary_release_from_body(rel_resp["body"])
    else:
        row["has_binary_release"] = None

    commits_resp = cached_get(f"/repos/{full_name}/commits?per_page=1", cache_dir=cache_dir)
    if commits_resp["status"] == 200:
        last_page = parse_link_last_page(commits_resp.get("link"))
        row["commit_count"] = last_page if last_page is not None else len(commits_resp["body"])
    elif commits_resp["status"] == 409:  # empty repo, no commits yet
        row["commit_count"] = 0
    else:
        row["commit_count"] = None

    tree_resp = cached_get(f"/repos/{full_name}/git/trees/HEAD?recursive=1", cache_dir=cache_dir)
    if tree_resp["status"] == 200 and isinstance(tree_resp["body"], dict):
        file_count = len(tree_resp["body"].get("tree", []))
        truncated = bool(tree_resp["body"].get("truncated"))
        row["_file_count"] = file_count
        row["_truncated"] = truncated
        row["bulk_history"] = bulk_history(row["commit_count"], file_count, truncated)
    else:
        row["_file_count"] = None
        row["_truncated"] = None
        row["bulk_history"] = None

    row["description_url_only"] = description_url_only(description, stars)

    dist, matched = typosquat_distance(name, full_name, popular_entries)
    row["typosquat_distance"] = dist
    row["_typosquat_matched"] = matched

    return row


def extract_gone_row(entry):
    """A gone repo has only archived_meta (per-repo numeric signals almost
    always unscorable). typosquat_distance is the one exception: it needs
    only the recorded full_name string, no live API call."""
    full_name = entry["full_name"]
    owner, name = full_name.split("/", 1)
    row = {"full_name": full_name, "owner": owner, "name": name,
           "_repo_status": None, "status": "gone"}
    for s in SIGNAL_NAMES:
        row.setdefault(s, None)
    return row


def extract_bench(bench_path=None, out_path=None, cache_dir=None, popular_path=None, n=None):
    bench_path = bench_path or BENCH_PATH
    out_path = out_path or SIGNALS_PATH
    data = json.loads(Path(bench_path).read_text())
    popular = fetch_popular_names(cache_path=popular_path)["entries"]
    owner_cache = {}

    def process_side(entries, side):
        rows = []
        count = len(entries) if n is None else min(n, len(entries))
        for e in entries[:count]:
            if e.get("status") == "gone":
                row = extract_gone_row(e)
                full_name = e["full_name"]
                r_name = full_name.split("/", 1)[1]
                dist, matched = typosquat_distance(r_name, full_name, popular)
                row["typosquat_distance"] = dist
                row["_typosquat_matched"] = matched
            else:
                known = {k: e[k] for k in ("stargazers_count", "created_at", "owner_login") if k in e}
                try:
                    row = extract_repo(e["full_name"], popular, owner_cache, cache_dir=cache_dir, known=known)
                except Exception as exc:
                    # a dead repo is data, not a crash: record unscorable + why, keep going
                    row = {"full_name": e["full_name"],
                           "owner": e["full_name"].split("/", 1)[0],
                           "name": e["full_name"].split("/", 1)[1],
                           "_repo_status": None, "_extract_error": repr(exc)}
                    for s in SIGNAL_NAMES:
                        row.setdefault(s, None)
                    print(f"[vet_ab] WARN {side}/{e['full_name']} extraction failed: {exc!r}",
                          file=sys.stderr)
                row["status"] = "live"
            row["side"] = side
            row["why"] = e.get("why")
            rows.append(row)
            print(f"[vet_ab] extracted {side}/{e['full_name']}", file=sys.stderr)
        return rows

    good_rows = process_side(data.get("good", []), "good")
    bad_rows = process_side(data.get("bad", []), "bad")

    out = {"extracted_at": dt.datetime.now().isoformat(), "good": good_rows, "bad": bad_rows}
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps(out, indent=1))
    return out


# =========================================================================
# Evaluation: grid sweep + combinations (Step 4)
# =========================================================================

# direction chosen per signal for the "suspicious" side, fixed in advance of
# seeing the sweep numbers (see api-facts.md / decisions.md for rationale)
SIGNAL_DIRECTIONS = {
    "owner_age_days": "<",
    "repo_age_days": "<",
    "stars": "<",
    "stars_per_day": ">",
    "fork_ratio": ">",
    "contributors_leq": "<=",
    "commit_count": "<",
    "typosquat_distance": "<=",
}
BOOLEAN_SIGNALS = ("has_binary_release", "bulk_history", "description_url_only")

# Task 4.5 fix round: for these two signals, "which direction is suspicious"
# is NOT a priori obvious the way it is for the others -- a bought-star
# repo's signature is HIGH stars_per_day/stars paired with LOW fork_ratio,
# the opposite of the original bad cohort's cheat/stealer repos (reposted
# and forked a lot relative to their low star counts, i.e. HIGH fork_ratio).
# Both directions are swept as part of the pre-registered candidate space
# for these two signals (the bad-recall/good-fpr TARGETS are unchanged; only
# the set of thresholds+directions considered is widened) -- this is
# disclosed here, in the sweep code itself, not chosen after looking at
# results. See _dev/decisions.md's Task-4.5 fix-round-1 entry.
BOTH_DIRECTIONS_SIGNALS = ("fork_ratio", "stars_per_day")
_BOTH_DIRECTIONS_OPS = ("<=", ">")

BAD_RECALL_TARGET = 0.85
GOOD_FPR_CAP = 0.05


def observed_thresholds(good_rows, bad_rows, signal):
    values = sorted({r[signal] for r in good_rows + bad_rows if r.get(signal) is not None})
    return values


def sweep_signal(good_rows, bad_rows, signal):
    if signal in BOOLEAN_SIGNALS:
        rates = threshold_rates(good_rows, bad_rows, signal, "==", True)
        return [{"signal": signal, "op": "==", "value": True, **rates}]
    if signal in BOTH_DIRECTIONS_SIGNALS:
        out = []
        for op in _BOTH_DIRECTIONS_OPS:
            for t in observed_thresholds(good_rows, bad_rows, signal):
                rates = threshold_rates(good_rows, bad_rows, signal, op, t)
                out.append({"signal": signal, "op": op, "value": t, **rates})
        return out
    op = SIGNAL_DIRECTIONS[signal]
    out = []
    for t in observed_thresholds(good_rows, bad_rows, signal):
        rates = threshold_rates(good_rows, bad_rows, signal, op, t)
        out.append({"signal": signal, "op": op, "value": t, **rates})
    return out


def sweep_all(good_rows, bad_rows):
    return {s: sweep_signal(good_rows, bad_rows, s) for s in SIGNAL_NAMES}


def conservativeness(op, value):
    """Lower = less aggressive (flags fewer rows as the threshold moves
    toward the permissive end of its sweep direction). For a "<"/"<=" op a
    SMALLER threshold flags fewer rows (more conservative); for a ">"/">="
    op a LARGER threshold flags fewer rows (more conservative) -- negate so
    ascending sort on this key always puts the least-aggressive threshold
    first regardless of direction. Boolean ("==") signals have no threshold
    to rank; treated as a flat tie (0)."""
    if isinstance(value, bool) or op == "==":
        return 0
    if op in ("<", "<="):
        return value
    if op in (">", ">="):
        return -value
    raise ValueError(f"unknown op {op!r}")


def pick_best_single(sweep_rows):
    """Selection rule fixed in advance: among thresholds that already meet
    bad-recall>=0.85 at good-fpr<=0.05, prefer the LEAST aggressive (most
    conservative) one, not the one with the highest recall -- a more
    aggressive threshold that clears the same bar by a wider margin is not
    "better", it is undisclosed extra false-positive risk against any
    population the benchmark doesn't already contain (see the stars<163 vs
    stars<15 case in decisions.md). Ties are broken toward the conservative
    end even in the max-recall fallback path when the target is unreachable.

    Returns (winner_or_None, rejected_alternatives): every other threshold
    that also met the target, most conservative first, so the sweep
    narrative can name what was passed over and why."""
    eligible = [r for r in sweep_rows
                if r["good_fpr"] is not None and r["bad_recall"] is not None
                and r["good_fpr"] <= GOOD_FPR_CAP]
    if not eligible:
        return None, []
    meeting = [r for r in eligible if r["bad_recall"] >= BAD_RECALL_TARGET]
    if meeting:
        meeting_sorted = sorted(meeting, key=lambda r: conservativeness(r["op"], r["value"]))
        return meeting_sorted[0], meeting_sorted[1:]
    max_recall = max(r["bad_recall"] for r in eligible)
    tied = [r for r in eligible if r["bad_recall"] == max_recall]
    tied_sorted = sorted(tied, key=lambda r: conservativeness(r["op"], r["value"]))
    return tied_sorted[0], []


# =========================================================================
# 2-signal AND-compound clause sweep ("stars without engagement")
# =========================================================================
#
# Task 4.5 fix round: the owner's bought-star hypothesis is "many stars, but
# almost no forks" -- a shape that a single signal in a single direction
# cannot express (a lone fork_ratio<=Y clause also flags plenty of honest,
# simply-undiscovered low-star repos with zero forks; a lone stars>=X clause
# also flags plenty of honest, popular, well-forked repos). The compound
# clause (primary_signal primary_op X) AND (secondary_signal secondary_op Y)
# is pre-registered here, before re-running the sweep, as the shape needed to
# test it properly: "stars high" AND "forks low" together, not separately.
AND_COMBO_SPECS = (
    ("stars", ">=", "fork_ratio", "<="),
    ("stars_per_day", ">=", "fork_ratio", "<="),
)


def sweep_and_combo(good_rows, bad_rows, primary_signal, primary_op, secondary_signal, secondary_op):
    """Grid-sweep a single 2-signal AND-compound clause -- (primary_signal
    primary_op value) AND (secondary_signal secondary_op value) -- over every
    observed threshold pair for both signals. Reuses gate_rates([clause])
    at each grid cell, so the AND/None-propagation semantics are exactly
    vet_ab.clause_flag's, not re-derived here. Returns a flat list of
    {"signal", "op", "value", "combine_with": {...}, bad_recall, good_fpr,
    n_scorable_bad, n_scorable_good} rows, one per (primary, secondary)
    threshold pair."""
    primary_thresholds = observed_thresholds(good_rows, bad_rows, primary_signal)
    secondary_thresholds = observed_thresholds(good_rows, bad_rows, secondary_signal)
    out = []
    for pv in primary_thresholds:
        for sv in secondary_thresholds:
            clause = {"signal": primary_signal, "op": primary_op, "value": pv,
                      "combine_with": {"signal": secondary_signal, "op": secondary_op, "value": sv}}
            rates = gate_rates(good_rows, bad_rows, [clause])
            out.append({**clause, **rates})
    return out


def and_combo_conservativeness(row):
    """conservativeness() extended to a 2-signal compound clause: the least
    aggressive compound is the one whose primary AND secondary legs are
    BOTH least aggressive (compared lexicographically, primary leg first),
    the natural 2D extension of pick_best_single's tie-break rule."""
    cw = row["combine_with"]
    return (conservativeness(row["op"], row["value"]), conservativeness(cw["op"], cw["value"]))


def pick_best_and_combo(rows):
    """Same selection rule as pick_best_single (fixed in advance, unchanged
    targets): among compound clauses that already meet bad-recall>=0.85 at
    good-fpr<=0.05, prefer the one least aggressive on BOTH legs; else the
    max-recall compound under the fpr cap, tie broken the same way. Returns
    (winner_or_None, rejected_alternatives)."""
    eligible = [r for r in rows
                if r["good_fpr"] is not None and r["bad_recall"] is not None
                and r["good_fpr"] <= GOOD_FPR_CAP]
    if not eligible:
        return None, []
    meeting = [r for r in eligible if r["bad_recall"] >= BAD_RECALL_TARGET]
    if meeting:
        meeting_sorted = sorted(meeting, key=and_combo_conservativeness)
        return meeting_sorted[0], meeting_sorted[1:]
    max_recall = max(r["bad_recall"] for r in eligible)
    tied = [r for r in eligible if r["bad_recall"] == max_recall]
    tied_sorted = sorted(tied, key=and_combo_conservativeness)
    return tied_sorted[0], []


def format_value(value):
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def format_table(sweep):
    """Deterministic text rendering of a sweep result. Used both for the
    fenced measured-sweep block in api-facts.md and by check_facts.py, which
    recomputes this same table from ab-signals.json and diffs it against
    what is committed -- so the table in the doc traces to the cached
    measurement, not to a hand transcription."""
    lines = []
    for signal, rows in sweep.items():
        lines.append(f"### {signal}")
        lines.append("op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good")
        for r in rows:
            br = "None" if r["bad_recall"] is None else f"{r['bad_recall']:.3f}"
            fp = "None" if r["good_fpr"] is None else f"{r['good_fpr']:.3f}"
            lines.append(f"{r['op']:<3} {format_value(r['value']):<12} {br:<10}  {fp:<8}  "
                          f"{r['n_scorable_bad']:<14}  {r['n_scorable_good']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def format_combinations(combos):
    """Deterministic text rendering of the OR-combination rates, mirroring
    format_table's role: check_facts.py recomputes this from ab-signals.json
    and diffs it against the committed doc text."""
    lines = []
    for c in combos:
        br = "None" if c["bad_recall"] is None else f"{c['bad_recall']:.3f}"
        fp = "None" if c["good_fpr"] is None else f"{c['good_fpr']:.3f}"
        lines.append(f"{c['signals']}: bad_recall={br} good_fpr={fp} "
                      f"n_scorable_bad={c['n_scorable_bad']} n_scorable_good={c['n_scorable_good']}")
    return "\n".join(lines) + "\n"


# A specific non-stars OR gate cited in api-facts.md/decisions.md as evidence
# that no non-stars signal (alone or in this combination) reaches the
# selection target -- named here, not just typed inline into prose, so
# check_facts.py can recompute and verify the two numbers rather than trust
# a hand transcription.
NONSTARS_REFERENCE_GATE = [
    {"signal": "contributors_leq", "op": "<=", "value": 1},
    {"signal": "fork_ratio", "op": ">", "value": 0.2},
    {"signal": "commit_count", "op": "<", "value": 11},
]


def and_combo_name(primary_signal, primary_op, secondary_signal, secondary_op):
    return f"{primary_signal}{primary_op}X_AND_{secondary_signal}{secondary_op}Y"


def format_and_combo(named_winners, named_rejected):
    """Deterministic text rendering of the AND-compound-clause selection,
    mirroring format_table/format_combinations's role: check_facts.py
    recomputes this from ab-signals.json and diffs it against the committed
    doc text. named_winners/named_rejected are keyed by and_combo_name()."""
    lines = []
    for name, winner in named_winners.items():
        lines.append(f"### {name}")
        if winner is None:
            lines.append("no candidate met the good-fpr cap at all")
            lines.append("")
            continue
        cw = winner["combine_with"]
        br = "None" if winner["bad_recall"] is None else f"{winner['bad_recall']:.3f}"
        fp = "None" if winner["good_fpr"] is None else f"{winner['good_fpr']:.3f}"
        lines.append(
            f"winner: {winner['signal']} {winner['op']} {format_value(winner['value'])} "
            f"AND {cw['signal']} {cw['op']} {format_value(cw['value'])} -- "
            f"bad_recall={br} good_fpr={fp} "
            f"n_scorable_bad={winner['n_scorable_bad']} n_scorable_good={winner['n_scorable_good']}")
        alts = named_rejected.get(name, [])
        if alts:
            lines.append(f"rejected alternatives (also met the target, more aggressive): "
                          f"{len(alts)}")
            for a in alts:
                acw = a["combine_with"]
                lines.append(
                    f"  {a['signal']} {a['op']} {format_value(a['value'])} AND "
                    f"{acw['signal']} {acw['op']} {format_value(acw['value'])} "
                    f"(bad_recall={a['bad_recall']:.3f}, good_fpr={a['good_fpr']:.3f})")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_combinations(good_rows, bad_rows, best_singles):
    """2-3 signal combinations: OR of the strongest single signals (by
    bad_recall among those meeting the fpr cap, or by bad_recall alone if
    none meet it)."""
    ranked = sorted(
        [(s, r) for s, r in best_singles.items() if r is not None],
        key=lambda sr: (sr[1]["bad_recall"] or 0), reverse=True)
    combos = []
    for k in (2, 3):
        if len(ranked) < k:
            continue
        chosen = ranked[:k]
        gate = [{"signal": s, "op": r["op"], "value": r["value"]} for s, r in chosen]
        rates = gate_rates(good_rows, bad_rows, gate)
        combos.append({"signals": [s for s, _ in chosen], "gate": gate, **rates})
    return combos


def choose_gate(good_rows, bad_rows):
    sweep = sweep_all(good_rows, bad_rows)
    picked = {s: pick_best_single(rows) for s, rows in sweep.items()}
    best_singles = {s: winner for s, (winner, _alts) in picked.items()}
    rejected_alternatives = {s: alts for s, (_winner, alts) in picked.items() if alts}
    combos = build_combinations(good_rows, bad_rows, best_singles)

    # Task 4.5 fix round: the "stars-without-engagement" AND-compound grid
    # (see AND_COMBO_SPECS/sweep_and_combo) is a genuinely different
    # candidate shape from a plain single-signal or OR-of-singles clause --
    # computed and selected under the SAME fixed rule, then folded into the
    # same candidate pool below so the overall winner is chosen fairly
    # across single, OR-of-singles, and AND-compound shapes alike.
    and_combo_picked = {}
    for primary_signal, primary_op, secondary_signal, secondary_op in AND_COMBO_SPECS:
        name = and_combo_name(primary_signal, primary_op, secondary_signal, secondary_op)
        rows = sweep_and_combo(good_rows, bad_rows, primary_signal, primary_op,
                                secondary_signal, secondary_op)
        and_combo_picked[name] = pick_best_and_combo(rows)
    and_combo_winners = {name: winner for name, (winner, _alts) in and_combo_picked.items()}
    and_combo_rejected = {name: alts for name, (_winner, alts) in and_combo_picked.items() if alts}

    ranked_singles = sorted(
        [(s, r) for s, r in best_singles.items() if r is not None],
        key=lambda sr: (sr[1]["bad_recall"] or 0), reverse=True)
    top_single = ranked_singles[0] if ranked_singles else None

    candidates = []
    for s, r in best_singles.items():
        if r is None:
            continue
        candidates.append({
            "gate": [{"signal": s, "op": r["op"], "value": r["value"]}],
            **{k: r[k] for k in ("bad_recall", "good_fpr", "n_scorable_bad", "n_scorable_good")},
        })
    for c in combos:
        candidates.append({
            "gate": c["gate"],
            "bad_recall": c["bad_recall"], "good_fpr": c["good_fpr"],
            "n_scorable_bad": c["n_scorable_bad"], "n_scorable_good": c["n_scorable_good"],
        })
    for name, r in and_combo_winners.items():
        if r is None:
            continue
        and_clause = {"signal": r["signal"], "op": r["op"], "value": r["value"],
                      "combine_with": r["combine_with"]}
        # the AND-compound clause alone, as a 1-clause candidate
        candidates.append({
            "gate": [and_clause],
            **{k: r[k] for k in ("bad_recall", "good_fpr", "n_scorable_bad", "n_scorable_good")},
        })
        # OR'd with the strongest plain single-signal clause (e.g. a
        # stars<2-style near-zero-star clause) -- catches both the
        # near-zero-star scam profile and the bought-star profile in one
        # gate, exactly the shape requested for this fix round
        if top_single is not None:
            s, tr = top_single
            single_clause = {"signal": s, "op": tr["op"], "value": tr["value"]}
            or_gate = [single_clause, and_clause]
            or_rates = gate_rates(good_rows, bad_rows, or_gate)
            candidates.append({"gate": or_gate, **or_rates})

    eligible = [c for c in candidates if c["good_fpr"] is not None and c["good_fpr"] <= GOOD_FPR_CAP]
    meeting = [c for c in eligible if (c["bad_recall"] or 0) >= BAD_RECALL_TARGET]
    if meeting:
        winner = min(meeting, key=lambda c: (len(c["gate"]), c["good_fpr"]))
        shortfall = None
    elif eligible:
        winner = max(eligible, key=lambda c: (c["bad_recall"] or 0))
        shortfall = (f"target bad-recall {BAD_RECALL_TARGET} not reached under "
                      f"good-fpr<={GOOD_FPR_CAP}: best achieved bad-recall "
                      f"{winner['bad_recall']:.3f}")
    else:
        winner = max(candidates, key=lambda c: (c["bad_recall"] or 0)) if candidates else None
        shortfall = f"no candidate met good-fpr<={GOOD_FPR_CAP} at all"

    # Named explicitly (not just folded anonymously into `candidates`) so the
    # doc/report can cite its exact numbers and check_facts.py can recompute
    # and verify the citation, the same way NONSTARS_REFERENCE_GATE is cited
    # and verified below: `stars<2` (the near-zero-star scam clause) OR'd
    # with the strongest stars-vs-fork_ratio AND-compound clause -- the
    # single gate shape that could plausibly cover BOTH threat models the
    # bench now measures (near-zero-star scams and bought-star reputation
    # farming) at once.
    near_target_combined_gate = None
    stars_combo_name = and_combo_name("stars", ">=", "fork_ratio", "<=")
    stars_and_combo_winner = and_combo_winners.get(stars_combo_name)
    if top_single is not None and stars_and_combo_winner is not None:
        s, tr = top_single
        single_clause = {"signal": s, "op": tr["op"], "value": tr["value"]}
        and_clause = {"signal": stars_and_combo_winner["signal"],
                      "op": stars_and_combo_winner["op"],
                      "value": stars_and_combo_winner["value"],
                      "combine_with": stars_and_combo_winner["combine_with"]}
        gate = [single_clause, and_clause]
        rates = gate_rates(good_rows, bad_rows, gate)
        near_target_combined_gate = {"gate": gate, **rates}

    return {"sweep": sweep, "best_singles": best_singles, "combinations": combos,
            "winner": winner, "shortfall": shortfall,
            "rejected_alternatives": rejected_alternatives,
            "and_combo_winners": and_combo_winners,
            "and_combo_rejected": and_combo_rejected,
            "near_target_combined_gate": near_target_combined_gate}


# =========================================================================
# Domain-restriction A/B (topic:llm vs unrestricted, mid-tier good slice)
# =========================================================================

def fetch_unrestricted_mid_tier(n=25):
    cutoff = bench.gh_date(180)
    q = f"stars:100..1000+created:>{cutoff}"
    items = bench.search_all(q, max_pages=5)
    stride = max(1, len(items) // n)
    picked = items[::stride][:n]
    return [bench._good_entry(i, "mid-tier sample, no topic:llm restriction") for i in picked]


def _fpr_of(rows, gate):
    scored = [evaluate_gate(r, gate) for r in rows]
    scorable = [s for s in scored if s is not None]
    return (sum(scorable) / len(scorable) if scorable else None), len(scorable)


def domain_ab(signals_data, gate, cache_dir=None, n=25):
    """The full domain-restriction A/B: fetches a topic:llm-unrestricted
    mid-tier cohort (same star/age window as bench.json's restricted
    mid-tier slice), scores it under both the winning gate and the named
    NONSTARS_REFERENCE_GATE, and compares signal-distribution medians. This
    is the entire computation cited in api-facts.md/decisions.md and dumped
    to _dev/measure/domain-ab.json by the `domain-ab` CLI command -- nothing
    about this comparison lives only in a one-off, uncommitted script."""
    popular = fetch_popular_names()["entries"]
    owner_cache = {}
    restricted_rows = [r for r in signals_data["good"] if r.get("why") == "mid-tier sample"]

    unrestricted_entries = fetch_unrestricted_mid_tier(n=n)
    unrestricted_rows = []
    for e in unrestricted_entries:
        known = {k: e[k] for k in ("stargazers_count", "created_at", "owner_login")}
        row = extract_repo(e["full_name"], popular, owner_cache, cache_dir=cache_dir, known=known)
        row["status"] = "live"
        unrestricted_rows.append(row)

    restricted_fpr, n_restricted = _fpr_of(restricted_rows, gate)
    unrestricted_fpr, n_unrestricted = _fpr_of(unrestricted_rows, gate)
    delta = (None if restricted_fpr is None or unrestricted_fpr is None
             else unrestricted_fpr - restricted_fpr)

    ns_restricted_fpr, ns_n_restricted = _fpr_of(restricted_rows, NONSTARS_REFERENCE_GATE)
    ns_unrestricted_fpr, ns_n_unrestricted = _fpr_of(unrestricted_rows, NONSTARS_REFERENCE_GATE)
    ns_delta = (None if ns_restricted_fpr is None or ns_unrestricted_fpr is None
                else ns_unrestricted_fpr - ns_restricted_fpr)

    def med(rows, key):
        return median(r.get(key) for r in rows)

    return {
        "computed_at": dt.datetime.now().isoformat(),
        "gate": gate,
        "winner_gate_fpr": {
            "restricted_topic_llm": {"fpr": restricted_fpr, "n": n_restricted},
            "unrestricted": {"fpr": unrestricted_fpr, "n": n_unrestricted},
            "delta_fpr_unrestricted_minus_restricted": delta,
        },
        "nonstars_gate_fpr": {
            "restricted_topic_llm": {"fpr": ns_restricted_fpr, "n": ns_n_restricted},
            "unrestricted": {"fpr": ns_unrestricted_fpr, "n": ns_n_unrestricted},
            "delta": ns_delta,
        },
        "distribution_comparison": {
            "restricted_median_stars": med(restricted_rows, "stars"),
            "unrestricted_median_stars": med(unrestricted_rows, "stars"),
            "restricted_median_owner_age_days": med(restricted_rows, "owner_age_days"),
            "unrestricted_median_owner_age_days": med(unrestricted_rows, "owner_age_days"),
            "restricted_median_contributors_leq": med(restricted_rows, "contributors_leq"),
            "unrestricted_median_contributors_leq": med(unrestricted_rows, "contributors_leq"),
            "restricted_median_fork_ratio": med(restricted_rows, "fork_ratio"),
            "unrestricted_median_fork_ratio": med(unrestricted_rows, "fork_ratio"),
        },
        "unrestricted_rows": unrestricted_rows,
    }


# =========================================================================
# CLI
# =========================================================================

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    pop = sub.add_parser("popular")
    pop.add_argument("--out", default=str(POPULAR_PATH))
    pop.add_argument("--n", type=int, default=POPULAR_N)

    ext = sub.add_parser("extract")
    ext.add_argument("--bench", default=str(BENCH_PATH))
    ext.add_argument("--out", default=str(SIGNALS_PATH))
    ext.add_argument("--n", type=int, default=None, help="cap rows per side (debug)")

    ev = sub.add_parser("evaluate")
    ev.add_argument("signals", nargs="?", default=str(SIGNALS_PATH))

    dab = sub.add_parser("domain-ab")
    dab.add_argument("signals", nargs="?", default=str(SIGNALS_PATH))
    dab.add_argument("--n", type=int, default=25)
    dab.add_argument("--out", default=str(DOMAIN_AB_PATH))

    args = ap.parse_args()

    if args.cmd == "popular":
        data = fetch_popular_names(n=args.n, cache_path=Path(args.out))
        print(f"[vet_ab] popular names cached: {data['n']} entries -> {args.out}")
        return

    if args.cmd == "extract":
        out = extract_bench(bench_path=args.bench, out_path=args.out, n=args.n)
        print(f"[vet_ab] extracted good={len(out['good'])} bad={len(out['bad'])} -> {args.out}")
        return

    if args.cmd == "evaluate":
        data = json.loads(Path(args.signals).read_text())
        result = choose_gate(data["good"], data["bad"])
        print(format_table(result["sweep"]))
        print("\n### combinations")
        print(format_combinations(result["combinations"]))
        print("### rejected alternatives (also met the target, more aggressive than the winner)")
        for s, alts in result["rejected_alternatives"].items():
            print(f"{s}: {[a['value'] for a in alts]}")
        print("\n### winner")
        print(json.dumps(result["winner"], indent=1))
        if result["shortfall"]:
            print(f"SHORTFALL: {result['shortfall']}")
        return

    if args.cmd == "domain-ab":
        data = json.loads(Path(args.signals).read_text())
        result_eval = choose_gate(data["good"], data["bad"])
        gate = result_eval["winner"]["gate"]
        result = domain_ab(data, gate, n=args.n)
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=1))
        print(json.dumps({k: v for k, v in result.items() if k != "unrestricted_rows"}, indent=1))
        print(f"[vet_ab] wrote {out_path}")
        return


if __name__ == "__main__":
    main()
