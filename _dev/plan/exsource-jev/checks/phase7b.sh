#!/usr/bin/env bash
# Phase 7b validation — the four gate checks and the skill's own words
#
# usage: bash phase7b.sh <the run id Phase 7's phase7.sh printed as `SMOKE-RUN <id>`>
#
# This file is the Validation body of Phase 7b of _dev/plan/exsource-jev.md. The plan
# carries the command and the expected token; the assertions live here (grill-plan
# SKILL.md, the 200-line phase cap). Run it from any directory.
#
# Expected: the last line printed is `PHASE7B-PASS` and the exit status is 0.
#
# A PASS on a run with nothing to check is not evidence, so each of the four checks gets a
# planted negative: an always-PASS stub of any of them fails the phase. Every plant is made
# in a `mktemp -d` copy, so the shelf's own run file and rows are never edited.
#
# The tree under test is the one THIS SCRIPT lives in, not the installed skill.
# $HOME/.claude/skills is a symlink into the main tree, so a $HOME default makes a
# check run from a farm lane worktree validate a tree nobody changed -- measured
# 2026-09-30, it cost the first grill-exec phase (d-ah-20260930-210728). An explicit
# EXSOURCE_HOME still wins, for a run against a tree this script is not inside.
: "${EXSOURCE_HOME:=$(cd "$(dirname "$0")/../../../.." && pwd)/skills/exsource}"
export EXSOURCE_HOME
[ -d "$EXSOURCE_HOME" ] || { echo "FAIL: no exsource tree at $EXSOURCE_HOME"; exit 1; }
set -e
S=$EXSOURCE_HOME/scripts
SHELF=~/Projects/exsource-shelf
SMOKE="${1:?usage: phase7b.sh <the run id phase7.sh printed as SMOKE-RUN>}"
[ -d "$SHELF/runs/$SMOKE" ] || { echo "PHASE7B-FAIL: no run $SMOKE in $SHELF"; exit 1; }
python3 -c "
import sys; sys.path.insert(0, '$S')
import gate
need = ('no_foreign_api', 'main_unread', 'sources_fetchable', 'wave0_unadopted')
print('REG-OK' if all(n in gate.CHECK_NAMES and n in gate.CHECKS for n in need)
      else 'REG-FAIL')" | tee /dev/stderr | grep -qx REG-OK
! grep -q 'def http_status' $S/gate.py
# each of the four must PASS by name; a bare 'GATE PASS' would also print with them absent
G7OUT=$(mktemp -t exsource-gate)
# the status is kept, not discarded. `|| true` alone let `gate.py all` BLOCK on some OTHER
# check and still reach PHASE7-PASS, as long as these four printed PASS — the phase would
# then have shipped a run the gate rejects. `if`, because an `if` condition is exempt from
# `set -e` and the output is still needed for the per-name greps below.
if python3 $S/gate.py all --shelf $SHELF --run "$SMOKE" > "$G7OUT"
then GRC=0; else GRC=$?; fi
[ "$GRC" = 0 ]
for C in no_foreign_api main_unread sources_fetchable wave0_unadopted; do
  grep -qE "^PASS .*$C" "$G7OUT"
done
# a PASS on a run with nothing to check is not evidence, so each of the four gets a
# planted negative below: an always-PASS stub of any of them fails the phase
# the planted-curl negative, in a throwaway shelf: `gate.py check` takes --shelf/--run,
# and has no --run-dir (verified gate.py:858-862)
TMP=$(mktemp -d -t exsource-p7)
mkdir -p "$TMP/runs" "$TMP/rows"
cp -R "$SHELF/runs/$SMOKE" "$TMP/runs/$SMOKE"
# gate.py:117-126 rows_for_run walks <shelf>/rows and filters on row["run"], so the
# adopted rows come too or sources_fetchable sees an empty set and cannot BLOCK.
# adopt writes nothing when every hit was grade C or already on the shelf, and a bare
# glob would die under set -e with no explanation, so say so:
# `find`, not a glob: under zsh an unmatched `*` is a NOMATCH error raised by the shell
# before `ls` runs, which `2>/dev/null` cannot suppress and `set -e` turns into a silent
# abort -- killing the very guard this line exists to print.
ADOPTED=$(find "$SHELF/rows" -maxdepth 1 -name "$SMOKE-*.json" | wc -l | tr -d ' ')
[ "$ADOPTED" -gt 0 ] || { echo "PHASE7B-FAIL: $SMOKE adopted no row; the negatives below" \
  "have nothing to check. Re-run the smoke on a question with an A or B hit."; exit 1; }
find "$SHELF/rows" -maxdepth 1 -name "$SMOKE-*.json" -exec cp {} "$TMP/rows/" \;
echo '{"binary":"curl","argv":["curl","https://example.com"]}' >> "$TMP/runs/$SMOKE/api-calls.jsonl"
python3 $S/gate.py check no_foreign_api --shelf "$TMP" --run "$SMOKE" | grep -q '^BLOCK'
# main_unread clause 1, both arms of its scoping, in order. First the PASS arm: a
# non-jev doc over the ceiling must NOT block, or wave 00 and every historical run die.
# Both arms are planted on wave 01, whose docs the BLOCK arm below already proves exist.
# Wave 00 is NOT used for this: `cmd_wave` filters `new_docs` through `url_dup_of_known`
# (`run.py:1655`), so a shelf that already holds web-chatgpt's hits leaves wave 00's docs
# empty on a dispatch the smoke correctly accepted -- an assert there would fail the phase
# for a healthy run. Stripping `jev` from a wave-01 doc gives the same non-jev doc
# deterministically.
python3 - "$TMP/runs/$SMOKE" <<'NEG1A'
import json, pathlib, sys
nj = pathlib.Path(sys.argv[1]) / 'waves' / '01' / 'new.json'
d = json.loads(nj.read_text())
assert d['docs'], 'wave 01 adopted nothing; the wiring smoke found no document'
doc = d['docs'][0]
doc['jev-was'] = doc.pop('jev', None)   # NEG1 puts it back on this same doc
doc['why'] = 'y' * 240
nj.write_text(json.dumps(d))
NEG1A
python3 $S/gate.py check main_unread --shelf "$TMP" --run "$SMOKE" | grep -q '^PASS'
# then the BLOCK arm: the same over-length why on a jev doc. Wave 01 by name -- that is
# the jev-worked wave; the assert names the failure rather than letting an IndexError
# die inside set -e with no explanation.
python3 - "$TMP/runs/$SMOKE" <<'NEG1'
import json, pathlib, sys
nj = pathlib.Path(sys.argv[1]) / 'waves' / '01' / 'new.json'
d = json.loads(nj.read_text())
doc = d['docs'][0]
was = doc.pop('jev-was', None)
assert was is not None, ('wave 01 produced no jev doc; clause 1 why-arm is scoped to '
                         'those, so there is nothing here that can BLOCK')
doc['jev'] = was            # the same doc NEG1A just proved does not block without it
doc['why'] = 'x' * 240
nj.write_text(json.dumps(d))
NEG1
python3 $S/gate.py check main_unread --shelf "$TMP" --run "$SMOKE" | grep -q '^BLOCK'
# sources_fetchable: mark one persisted visit failed, in a copy of the material root
python3 - "$TMP" "$SMOKE" <<'NEG2'
import json, os, pathlib, shutil, sys
tmp, run_id = pathlib.Path(sys.argv[1]), sys.argv[2]
src = pathlib.Path(os.path.expanduser('~/.local/state/exsource/material')) / run_id
dst = tmp / 'material' / run_id
shutil.copytree(src, dst)
# a worker writes one visit per shortlist slot (candidates defaults to 30) and
# sources_fetchable opens only the visits ADOPTED docs name, so plant on one of those.
# adopt takes A/B only (run.py:2239) and leaves a seen-in-shelf hit on its prior run id
sys.path.insert(0, os.environ['EXSOURCE_HOME'] + '/scripts')
import canon
rows = [json.loads(f.read_text()) for f in (tmp / 'rows').glob('*.json')]
# the same join sources_fetchable uses: row source-urls -> canon key -> wave doc url
adopted = {canon.key(u) for r in rows if r.get('run') == run_id
           for u in (r.get('source-urls') or [])}
wave = json.loads((tmp / 'runs' / run_id / 'waves' / '01' / 'new.json').read_text())
target = next(d for d in wave['docs']
              if canon.key(d['url']) in adopted and (d.get('material') or {}).get('visit'))
v = dst / target['source'] / target['material']['visit']
assert v.is_file(), f'adopted doc names a visit that is not on disk: {v}'
d = json.loads(v.read_text()); d['status'] = 'timeout'; v.write_text(json.dumps(d))
NEG2
EXSOURCE_MATERIAL_ROOT="$TMP/material" \
  python3 $S/gate.py check sources_fetchable --shelf "$TMP" --run "$SMOKE" | grep -q '^BLOCK'
# wave0_unadopted: set one adopted row's wave to 0 in the throwaway shelf. The live
# shelf has no row at wave 0 (census 2026-09-24), so this is the only way to make the
# check fire, and it fires on the copy, never on $SHELF.
python3 - "$TMP/rows" "$SMOKE" <<'NEG3'
import json, pathlib, sys
rows = sorted(pathlib.Path(sys.argv[1]).glob(sys.argv[2] + '-*.json'))
assert rows, 'no adopted row copied into the throwaway shelf'
d = json.loads(rows[0].read_text()); d['wave'] = 0
rows[0].write_text(json.dumps(d))
NEG3
python3 $S/gate.py check wave0_unadopted --shelf "$TMP" --run "$SMOKE" | grep -q '^BLOCK'
# and the unplanted run must still PASS it, or the check BLOCKs everything
python3 $S/gate.py check wave0_unadopted --shelf $SHELF --run "$SMOKE" | grep -q '^PASS'
# SKILL.md line 17 already contains the words "talk material", so grep for the new sentence
grep -q 'never opening a material path' $EXSOURCE_HOME/SKILL.md
! grep -q 'fill each `claim:` line' $EXSOURCE_HOME/SKILL.md
# the two wave-0 SKILL.md clauses, by their new text and the absence of their old
grep -q 'never on wave 00' $EXSOURCE_HOME/SKILL.md
! grep -q 'Wave 00 dispatches shelf only' $EXSOURCE_HOME/SKILL.md
echo PHASE7B-PASS
