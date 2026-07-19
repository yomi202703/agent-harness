#!/usr/bin/env python3
"""metacognitive gate for the superdeepresearch loop.

Turns machine signals into a typed loop verdict:
    continue | escalate | switch | stop-and-report

so the P0/P5 "keep going / raise / switch tactic / stop and report" call is made
from inspectable signals and rules, not from executor mood.

Inputs are MACHINE SIGNALS ONLY. Model self-reported confidence (how sure the
model "feels") is a FORBIDDEN input class and must never reach this gate ── it is
exactly the unreliable channel the gate exists to replace. Permitted inputs:
  - gaps.py signals (frontier gap report: refutation debt, assumption risk,
    missing grounding, unlocalized, frontier size, stale count, ...),
  - lint.py counts (dead links / orphans / page count),
  - an optional external signal JSON merged via --signals (the second-consumer
    port; see the --signals contract below), which must itself carry only
    machine signals.

Rules live in gate_rules.json (same dir), readable and tunable without reading
this code: each named rule exposes an `enabled` flag and its `thresholds`.
Rules are evaluated in file order; the first rule that fires wins; `default`
is the catch-all. Compound rule *logic* stays here (keyed by rule name); JSON
carries only what a human tunes (enabled + thresholds + verdict + reason).

--signals contract (second consumer, e.g. orchestrate):
  A flat JSON object mapping signal-name -> scalar (int/number). It is merged
  OVER the internally collected signals, so an external consumer can supply its
  own machine signals or override a vault-derived one. Keys are the same signal
  names this tool collects (see collect_signals). Forbidden: any self-reported
  confidence field. There is no schema enforcement of that ── it is a discipline
  the caller owns, stated here so the contract is explicit.

Trace (stigmergy, reduced scope ── see agent-harness docs/traces.md):
  After deciding, the verdict is DEPOSITED to <vault>/gate-verdict.json as a
  decaying trace (deposit). On the next run, an unexpired trace is SENSED and
  reported back as previous_verdict; an expired one is ignored and overwritten
  (decay). ttl_hours comes from gate_rules.json.

Usage:
    python3 scripts/gate.py --vault <v> [--signals <extra.json>]
                            [--context pre-cycle|pre-conclusion]
Output: JSON {verdict, reasons[], signals_used{}, rule_fired, previous_verdict}
Exit 0 on success.
"""
import os, sys, json, subprocess, argparse, datetime, ast

HERE = os.path.dirname(os.path.abspath(__file__))
RULES_PATH = os.path.join(HERE, "gate_rules.json")
GAPS_PATH = os.path.join(HERE, "gaps.py")
CURRENT_NUMBERS_PATH = os.path.join(HERE, "current_numbers.py")
LINT_PATH = os.path.join(HERE, "lint.py")
TRACE_NAME = "gate-verdict.json"
WRITER = "gate.py"
CONSUMER = "superdeepresearch loop (P0 pre-cycle / P5 pre-conclusion)"
# Schema version stamped on every deposited trace. Bump when the trace shape
# changes; sense_previous migrates/ignores across it so a trace written by a
# different code version is never misparsed field-for-field.
SCHEMA_VERSION = 2


def collect_signals(vault):
    """Collect machine signals from gaps.py (JSON) and lint.py (counts).

    Returns a flat dict of scalar signal values. List-valued gaps fields are
    reduced to their length (the count is what the rules compare); scalar gaps
    fields pass through. gaps.py/lint.py are invoked as-is (this tool is a pure
    consumer and never changes their output)."""
    out = subprocess.run(
        [sys.executable, GAPS_PATH, "--vault", vault],
        capture_output=True, text=True, check=True,
    )
    g = json.loads(out.stdout)
    sig = {
        "unrefuted_load_bearing": len(g.get("unrefuted_load_bearing", [])),
        "grounding_claim_violation": len(g.get("grounding_claim_violation", [])),
        "refute_missing_provenance": len(g.get("refute_missing_provenance", [])),
        "sources_total": g.get("sources_total", 0),
        "_fingerprint": g.get("progress_fingerprint", {}),
        "arrival_gap": len(g.get("arrival_gap", [])),
        "quote_not_found": len(g.get("quote_not_found", [])),
        "claim_without_quote": len(g.get("claim_without_quote", [])),
        "quote_unresolvable": len(g.get("quote_unresolvable", [])),
        "assumption_risk": len(g.get("assumption_risk", [])),
        "missing_grounding": len(g.get("missing_grounding", [])),
        "unlocalized": len(g.get("unlocalized", [])),
        "orphans": len(g.get("orphans", [])),
        "single_inbound": len(g.get("single_inbound", [])),
        "sources_missing_verdict": len(g.get("sources_missing_verdict", [])),
        "stale": len(g.get("stale", [])),
        "frontier_size": g.get("frontier_size", 0),
    }
    # `## current` numbers with no quoted ledger line behind them. Separate tool
    # because it reads the hub BODY, not frontmatter: quotes.py verifies ledger
    # lines and dictionary entries, and a live run put all four of its wrong
    # claims in the one layer neither of them looks at.
    cn = subprocess.run(
        [sys.executable, CURRENT_NUMBERS_PATH, "--vault", vault],
        capture_output=True, text=True, check=True,
    )
    sig["unbacked_current_numbers"] = json.loads(cn.stdout).get("hubs_flagged", 0)
    # lint.py: parse its three summary lines into counts (rules do not currently
    # use them, but they belong to the signal contract for future rules).
    try:
        lp = subprocess.run(
            [sys.executable, LINT_PATH, "--vault", vault],
            capture_output=True, text=True,
        )
        for line in lp.stdout.splitlines():
            if line.startswith("pages:"):
                sig["lint_pages"] = int(line.split(":", 1)[1].strip())
            elif line.startswith("unresolved:"):
                sig["lint_unresolved"] = _count_listish(line.split(":", 1)[1].strip())
            elif line.startswith("orphans:"):
                sig["lint_orphans"] = _count_listish(line.split(":", 1)[1].strip())
    except Exception:
        pass  # lint counts are advisory; a lint failure must not block the gate
    return sig


def _count_listish(s):
    """lint.py prints either 'none' or a Python list repr; return its length."""
    if s == "none":
        return 0
    try:
        v = ast.literal_eval(s)
        return len(v) if isinstance(v, (list, set, tuple)) else 0
    except Exception:
        return 0


# --- named rule conditions (compound logic lives here; JSON tunes thresholds) --
# Each returns (fired: bool, evidence: list[str]).

def _rule_refutation_debt(sig, th):
    ev, fired = [], False
    lim_u = th.get("unrefuted_load_bearing")
    lim_a = th.get("assumption_risk")
    if lim_u is not None and sig.get("unrefuted_load_bearing", 0) >= lim_u:
        fired = True
        ev.append(f"unrefuted_load_bearing={sig.get('unrefuted_load_bearing', 0)} >= {lim_u}")
    if lim_a is not None and sig.get("assumption_risk", 0) >= lim_a:
        fired = True
        ev.append(f"assumption_risk={sig.get('assumption_risk', 0)} >= {lim_a}")
    return fired, ev


def _rule_grounding_claim_violation(sig, th):
    # fires if any listed signal meets its threshold (same shape as the guard).
    # a positive claim on non-primary grounding is a doctrine violation independent
    # of fanout ── switch to re-grounding/re-grading before adding coverage.
    ev, fired = [], False
    for k, lim in th.items():
        if sig.get(k, 0) >= lim:
            fired = True
            ev.append(f"{k}={sig.get(k, 0)} >= {lim}")
    return fired, ev


def _rule_converged(sig, th):
    # An EMPTY vault trivially has an empty frontier and no stale nodes, so without
    # a corpus floor cycle 1 of a fresh run declares convergence before doing any
    # work. Convergence means "explored and exhausted", never "never started".
    lim_f = th.get("frontier_size", 0)
    lim_s = th.get("stale", 0)
    lim_src = th.get("min_sources", 1)
    have = sig.get("sources_total", 0)
    fired = (sig.get("frontier_size", 0) == lim_f
             and sig.get("stale", 0) == lim_s
             and have >= lim_src)
    ev = [f"frontier_size={sig.get('frontier_size', 0)} == {lim_f}",
          f"stale={sig.get('stale', 0)} == {lim_s}",
          f"sources_total={have} >= {lim_src}"] if fired else []
    return fired, ev


def _rule_pre_conclusion_guard(sig, th):
    ev, fired = [], False
    for k, lim in th.items():
        if sig.get(k, 0) >= lim:
            fired = True
            ev.append(f"{k}={sig.get(k, 0)} >= {lim} (nonempty)")
    return fired, ev


def _rule_stalled_cycle(sig, th):
    """No grounded work since the previous cycle WHILE the frontier still has work.

    Compound on purpose: an unchanged fingerprint with an EMPTY frontier is
    convergence (nothing left to do); an unchanged fingerprint with a NON-empty
    frontier means the cycle failed to do work that was available ── a dead or
    broken executor, which must not be read as convergence."""
    if sig.get("no_progress", 0) < th.get("no_progress", 1):
        return False, []
    if sig.get("frontier_size", 0) < th.get("frontier_size", 1):
        return False, []
    return True, [f"no_progress=1 (fingerprint unchanged since the previous cycle)",
                  f"frontier_size={sig.get('frontier_size', 0)} >= {th.get('frontier_size', 1)} (work was available)"]


def _rule_default(sig, th):
    return True, []


CONDITIONS = {
    # same "any listed signal meets its threshold" shape as the grounding/claim rule:
    # a quote that does not occur in the original is the same species of violation
    # (a claim not read off the primary), just caught by re-derivation instead of
    # by a self-reported field.
    # same any-threshold shape; exogenous coverage debt, see gate_rules.json
    "arrival-debt": _rule_grounding_claim_violation,
    "quote-not-found": _rule_grounding_claim_violation,
    "grounding-claim-violation": _rule_grounding_claim_violation,
    "refutation-debt": _rule_refutation_debt,
    "converged": _rule_converged,
    "stalled-cycle": _rule_stalled_cycle,
    "pre-conclusion-guard": _rule_pre_conclusion_guard,
    "default": _rule_default,
}


def decide(signals, rules, context):
    """Evaluate rules in order; first firing rule wins."""
    for rule in rules:
        if not rule.get("enabled", True):
            continue
        # context-gated rules apply only under a matching --context.
        rctx = rule.get("context")
        if rctx is not None and rctx != context:
            continue
        cond = CONDITIONS.get(rule["name"])
        if cond is None:
            continue  # unknown rule name in JSON is skipped, not fatal
        fired, evidence = cond(signals, rule.get("thresholds", {}))
        if fired:
            reasons = [rule.get("reason", rule["name"])] + evidence
            return rule["name"], rule["verdict"], reasons
    # No rule fired (config removed default): safe fallback.
    return "none", "continue", ["no rule fired; defaulting to continue"]


def sense_previous(vault):
    """Read an existing trace. Return (previous_verdict|None, expired: bool).

    Fresh (unexpired) -> surface it as previous_verdict. Expired -> ignored
    (decay); caller overwrites.

    Corruption is not staleness. A torn tail (crash mid-write) or an absent file
    is treated as "no trace" and regenerates silently ── that is decay. But a
    trace this consumer cannot use for a knowable reason (a newer schema, or
    well-formed JSON that is not a valid trace) is SURFACED on stderr, never
    swallowed: silently returning None there would mask a real defect as an
    ordinary cold start."""
    path = os.path.join(vault, TRACE_NAME)
    if not os.path.exists(path):
        return None, False
    try:
        prev = json.load(open(path, encoding="utf-8"))
    except (ValueError, OSError):
        # unparseable (torn mid-write) or unreadable -> absent -> regenerate (decay)
        return None, False
    # Schema gate: never misparse a trace written by a different code version.
    schema = prev.get("schema", 0)
    if schema > SCHEMA_VERSION:
        sys.stderr.write(
            f"gate: trace schema {schema} > known {SCHEMA_VERSION} at {path} "
            f"(written by a newer gate); ignoring rather than misparsing\n")
        return None, False
    if schema < SCHEMA_VERSION:
        # No forward migration defined yet: an older shape decays rather than
        # be read field-for-field. Add a migration branch here when one exists.
        return None, False
    try:
        stamp = datetime.datetime.fromisoformat(prev["date"])
        ttl = float(prev.get("ttl_hours", 0))
    except (KeyError, ValueError, TypeError) as exc:
        # Present, current-schema, parseable JSON that is not a usable trace:
        # a real corruption, not a cold start. Surface it, then decay.
        sys.stderr.write(
            f"gate: trace at {path} is well-formed JSON but not a valid trace "
            f"({exc!r}); surfacing rather than swallowing\n")
        return None, False
    age_h = (datetime.datetime.now() - stamp).total_seconds() / 3600.0
    if age_h <= ttl:
        return prev, False
    return prev, True  # present but expired


def deposit(vault, ttl_hours, verdict, reasons, rule_fired, fingerprint=None):
    """Write the decaying verdict trace (deposit).

    Carries the progress fingerprint so the NEXT run can tell "this cycle did no
    grounded work" apart from "there is no work left". Without it the gate reads
    only vault state and a silently-dead cycle is indistinguishable from a
    converged one."""
    trace = {
        "schema": SCHEMA_VERSION,
        "writer": WRITER,
        "date": datetime.datetime.now().isoformat(timespec="seconds"),
        "ttl_hours": ttl_hours,
        "consumer": CONSUMER,
        "verdict": verdict,
        "reasons": reasons,
        "rule_fired": rule_fired,
        "fingerprint": fingerprint or {},
    }
    # Atomic deposit: write a sibling tmp then os.replace, so a crash mid-write
    # leaves either the prior trace or nothing ── never a torn interior that a
    # later sense would have to swallow. (tmp + rename is atomic within a dir.)
    final = os.path.join(vault, TRACE_NAME)
    tmp = final + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(trace, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, final)
    return trace


def main():
    ap = argparse.ArgumentParser(description="metacognitive gate for superdeepresearch")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--signals", default=None,
                    help="external machine-signal JSON merged over collected signals")
    ap.add_argument("--context", default="pre-cycle",
                    choices=["pre-cycle", "pre-conclusion"])
    a = ap.parse_args()
    vault = os.path.abspath(os.path.expanduser(a.vault))

    cfg = json.load(open(RULES_PATH, encoding="utf-8"))
    rules = cfg.get("rules", [])
    ttl_hours = cfg.get("ttl_hours", 24)

    signals = collect_signals(vault)
    if a.signals:
        ext = json.load(open(os.path.expanduser(a.signals), encoding="utf-8"))
        if not isinstance(ext, dict):
            print(json.dumps({"error": "--signals must be a flat JSON object"}))
            sys.exit(2)
        signals.update(ext)  # external machine signals override/extend

    # sense before deposit: report the trace that existed at startup (if fresh).
    prev, expired = sense_previous(vault)
    previous_verdict = None
    if prev is not None and not expired:
        previous_verdict = {
            "verdict": prev.get("verdict"),
            "rule_fired": prev.get("rule_fired"),
            "date": prev.get("date"),
            "ttl_hours": prev.get("ttl_hours"),
        }

    # progress sense: compare this run's fingerprint against the previous trace's.
    # Only a FRESH (unexpired) trace is comparable ── an expired or absent one means
    # "unknown", never "no progress" (decay must not manufacture a stall).
    fingerprint = signals.pop("_fingerprint", {})
    signals["no_progress"] = 0
    if prev is not None and not expired and fingerprint:
        if prev.get("fingerprint") == fingerprint:
            signals["no_progress"] = 1

    rule_fired, verdict, reasons = decide(signals, rules, a.context)
    deposit(vault, ttl_hours, verdict, reasons, rule_fired, fingerprint)

    result = {
        "verdict": verdict,
        "reasons": reasons,
        "signals_used": signals,
        "rule_fired": rule_fired,
        "context": a.context,
        "previous_verdict": previous_verdict,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0)


if __name__ == "__main__":
    main()
