#!/usr/bin/env python3
"""Check that every number asserted in the run's report.md is carried by a quoted
ledger line somewhere in the run.

Retargeted 2026-07-20. It used to audit each hub's `## current` against that
hub's own `## ledger`. The hubs are gone with the unattended loop, but the defect
they were shielding is not: summarizing is where rounding, generalization and
dropped qualifiers enter, and the summary layer simply moved into the report.
Auditing the report is the same check pointed at where the prose lives now.

Why this exists. A live run produced four wrong claims in one cycle and ALL FOUR
sat in `## current` prose, while every `## ledger` quote in the same vault was
correct:

  "up to 4x" input tokens      -> the primary's range is 1.8x-3.4x
  "near-zero" quality gain     -> near-zero on one dataset, +3.5 F1 on another
  hit rate 0.41 -> 0.04        -> no quoted line, read off a flattened table
  "USR 0.0%"                   -> 0.0% on one dataset, 1.5% on the other

The asymmetry is structural, not bad luck. A ledger line is one claim plus one
verbatim span, so it can barely be written without opening the original; the
summary is a restatement of those lines, and restating is where rounding,
generalization and dropped qualifiers enter. quotes.py checks ledger lines and
dictionary entries; it never looks at the summary -- so the least verified layer
is also the first thing any reader opens.

The check: pull the numeric tokens out of the report, pull the numeric tokens out
of the quoted spans in every ledger, and report any number asserted upstairs that
no quote downstairs carries. That is a PROVENANCE check, not a truth check: it
cannot catch a dropped scope qualifier (the "0.0%" case above was a real number
attached to the wrong population), so it closes three of the four and the fourth
stays a judgement call for the refutation pass.

Deliberately permissive about form: 4x matches "4x", "4×", "4 times"; 0.0%
matches "0.0" and "0%"; a number appearing in any quote anywhere counts, because
a report legitimately restates and recombines across sub-questions.

Usage: current_numbers.py --vault PATH [--report report.md] [--strict]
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


def ledger_backing(vault_files):
    """Every number any ledger line carries, across the whole run.

    Per-hub scoping is gone with the hubs. It was the tighter check -- a number
    quoted under sub-question A no longer vouches for a sentence about
    sub-question B -- but the report is deliberately cross-cutting prose, so
    scoping it per section would fire on every legitimate recombination. What
    survives is the property that actually caught the four wrong claims: a number
    in the summary that NO quote anywhere carries was not read off a primary.
    """
    backing = set()
    for f in vault_files:
        led = open(f, encoding="utf-8").read()
        quoted = " ".join(QUOTE_RE.findall(led))
        # Also accept a number stated in the ledger LINE itself (outside the
        # quote): a refutation line often states the corrected figure in its own
        # words while quoting the prose around it.
        backing |= numbers(quoted, keep_small=True) | numbers(led, keep_small=True)
    return backing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--report", default="report.md",
                    help="the summary layer to audit (relative to --vault)")
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 when any unbacked number is found")
    a = ap.parse_args()
    os.chdir(a.vault)
    if not os.path.exists(a.report):
        print(json.dumps({"error": "no report at %s" % a.report}, ensure_ascii=False))
        return 1 if a.strict else 0
    ledgers = sorted(glob.glob("questions/*.md")) + sorted(glob.glob("*/*.md"))
    ledgers = [f for f in dict.fromkeys(ledgers)
               if not f.startswith("raw" + os.sep) and os.path.basename(f) != a.report]
    backing = ledger_backing(ledgers)
    report_text = open(a.report, encoding="utf-8").read()
    # The reduction header (`enumerated 412 → unique 380 → in-scope 47 → read 12`)
    # is process accounting, not a claim about the literature, and nothing quotes
    # it by construction. Auditing it would fire on every well-formed report.
    report_text = re.sub(r"^.*enumerated.*→.*$", "", report_text, flags=re.M | re.I)
    missing = sorted(numbers(report_text) - backing)
    print(json.dumps({"report": a.report,
                      "ledgers_scanned": len(ledgers),
                      "unbacked_report_numbers": missing,
                      "unbacked_total": len(missing)},
                     ensure_ascii=False, indent=2))
    return 1 if (missing and a.strict) else 0


if __name__ == "__main__":
    raise SystemExit(main())
