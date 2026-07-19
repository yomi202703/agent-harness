#!/usr/bin/env python3
"""Check that every number asserted in a hub's `## current` is carried by a
quoted `## ledger` line in the SAME hub.

Why this exists. A live run produced four wrong claims in one cycle and ALL FOUR
sat in `## current` prose, while every `## ledger` quote in the same vault was
correct:

  "up to 4x" input tokens      -> the primary's range is 1.8x-3.4x
  "near-zero" quality gain     -> near-zero on one dataset, +3.5 F1 on another
  hit rate 0.41 -> 0.04        -> no quoted line, read off a flattened table
  "USR 0.0%"                   -> 0.0% on one dataset, 1.5% on the other

The asymmetry is structural, not bad luck. A ledger line is one claim plus one
verbatim span, so it can barely be written without opening the original;
`## current` is the SUMMARY of those lines, and summarizing is where rounding,
generalization and dropped qualifiers enter. quotes.py checks ledger lines and
dictionary entries. It does not look at `## current` -- so the least verified
layer is also the first thing any reader (and the morning report) reads.

The check: pull the numeric tokens out of `## current`, pull the numeric tokens
out of the quoted spans in `## ledger`, and report any number asserted upstairs
that no quote downstairs carries. That is a PROVENANCE check, not a truth check:
it cannot catch a dropped scope qualifier (the "0.0%" case above was a real
number attached to the wrong population), so it closes three of the four and the
fourth stays a judgement call for the refutation pass.

Deliberately permissive about form: 4x matches "4x", "4×", "4 times"; 0.0%
matches "0.0" and "0%"; a number appearing anywhere in any quote of the same hub
counts, because `## current` legitimately restates and recombines.

Usage: current_numbers.py --vault PATH [--strict]
Exit 0 = clean (or non-strict), 1 = unbacked numbers found with --strict.
"""
import os, re, glob, json, argparse

# A bare number, optionally with a unit we care about. Skips dates and citation
# years, which are provenance rather than measurement.
NUM_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|x|×)?(?![\w])", re.I)
QUOTE_RE = re.compile(r'\bq(?:@[^\s:"]+)?:\s*"([^"]+)"')
SKIP_BARE = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"}


def numbers(text, keep_small=False):
    """Numeric tokens as canonical strings. A bare small integer is dropped by
    default: `## current` says "three mechanisms" and "two cautions" constantly,
    and those are prose, not measurements. A small number WITH a unit (4x, 2%)
    is kept -- that is a measurement."""
    out = set()
    for m in NUM_RE.finditer(text):
        val, unit = m.group(1), (m.group(2) or "").lower()
        if unit in ("×",):
            unit = "x"
        if not unit and not keep_small and val in SKIP_BARE:
            continue
        if not unit and re.fullmatch(r"(19|20|21|22|23|24|25|26)\d{2}", val):
            continue  # a year: citation provenance, not a measured quantity
        out.add(val.rstrip("0").rstrip(".") if "." in val else val)
    return out


def section(text, name):
    m = re.search(r"^##\s+" + re.escape(name) + r"\s*$(.*?)(?=^##\s|\Z)",
                  text, re.M | re.S)
    return m.group(1) if m else ""


def check_hub(path):
    t = open(path, encoding="utf-8").read()
    cur, led = section(t, "current"), section(t, "ledger")
    if not cur.strip():
        return []
    quoted = " ".join(QUOTE_RE.findall(led))
    # Also accept a number stated in the ledger LINE itself (outside the quote):
    # a refutation line often states the corrected figure in its own words while
    # quoting the prose around it.
    backing = numbers(quoted, keep_small=True) | numbers(led, keep_small=True)
    missing = sorted(numbers(cur) - backing)
    return [{"hub": path, "unbacked": missing}] if missing else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 when any unbacked number is found")
    a = ap.parse_args()
    os.chdir(a.vault)
    findings = []
    for d in ("concepts", "methods"):
        for f in sorted(glob.glob(d + "/*.md")):
            findings.extend(check_hub(f))
    print(json.dumps({"unbacked_current_numbers": findings,
                      "hubs_flagged": len(findings)},
                     ensure_ascii=False, indent=2))
    return 1 if (findings and a.strict) else 0


if __name__ == "__main__":
    raise SystemExit(main())
