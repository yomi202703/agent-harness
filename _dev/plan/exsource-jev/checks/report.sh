#!/usr/bin/env bash
# Phase 8, second half — the report main writes is faithful to its two inputs
#
# `exsource-jev.verdict.md` is a Phase 8 Target, but it is written by main AFTER
# checks/phase8.sh has printed VERDICT-OK, so that script cannot assert it and an earlier
# draft left the Target with no command behind it at all. This is that command. The phase's
# Validation is both scripts, in this order.
#
# usage: bash report.sh <run-dir> <report-path>
# Expected: the last line printed is `REPORT-OK` and the exit status is 0.
#
# What it can and cannot decide: it cannot judge prose. What it CAN decide is the one property
# the frame actually asks for -- that main moved strings rather than writing them (G6, 「main
# はページを開かず文字を移すだけ」). So every url the report names must already appear in
# verdict.json or table-gaps.json, and every gap's `why` must appear byte-identical. A report
# naming a url that is in neither file is a report main got from somewhere else, which is the
# single failure this check exists to catch.
set -e
RD="${1:?usage: report.sh <run-dir> <report-path>}"
REPORT="${2:?usage: report.sh <run-dir> <report-path>}"
[ -f "$REPORT" ] || { echo "REPORT-FAIL: no $REPORT"; exit 1; }
python3 - "$RD" "$REPORT" <<'PY'
import json, pathlib, re, sys
rd, rp = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
v = json.loads((rd / 'verdict.json').read_text())
gaps = json.loads((rd / 'table-gaps.json').read_text())
text = rp.read_text()

known = {g['url'] for g in gaps} | {m['url'] for m in v['four_picks']['missed']}
named = {u.rstrip('.,;:)]') for u in re.findall(r'https?://[^\s)\]<>"\']+', text)}
invented = sorted(u for u in named if u not in known)
# the four check names must each be reported, or the report is not the four verdict lines
checks = ('one_merge_independent', 'two_main_unread', 'three_no_foreign_api', 'four_picks')
missing_checks = [c for c in checks if c not in text]
# Every gap must appear WHOLE: url, site and why, each byte-identical. Checking `why` alone
# let a report carry the sentences and drop the url and the site name -- which is most of what
# the 指摘 is for, since the point of the artefact is to tell the owner which page and which
# site the 24 rows failed to reach.
incomplete = [g['url'] for g in gaps
              if not (g['url'] in text and g['site'] in text and g['why'] in text)]
# and the counts, because a report without them is not the four verdict lines either: the
# missed list is what escalation 1 acts on and gaps/graded are what done_criteria (4) is read as.
four = v['four_picks']
counts_present = all(str(four[k]) in text for k in ('graded', 'reached', 'handed', 'gaps'))
missed_listed = all(m['url'] in text for m in four['missed'])

ok = (not invented and not missing_checks and not incomplete
      and counts_present and missed_listed)
print('REPORT-OK' if ok else
      'REPORT-FAIL invented=%s missing-checks=%s incomplete-gaps=%s counts=%s missed-listed=%s'
      % (invented, missing_checks, incomplete, counts_present, missed_listed))
sys.exit(0 if ok else 1)
PY
