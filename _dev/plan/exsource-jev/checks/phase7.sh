#!/usr/bin/env bash
# Phase 7 validation — one wired run, new through adopt
#
# This file is the Validation body of Phase 7 of _dev/plan/exsource-jev.md. The plan
# carries the command and the expected token; the assertions and the reason each one is
# shaped the way it is live here, because a validation written out inside the plan is
# attack surface (grill-plan SKILL.md, the 200-line phase cap). Run it from any directory.
#
# Expected: the last two lines printed are `SMOKE-RUN <id>` and `PHASE7-PASS`, and the exit
# status is 0. The run id on that first line is what Phase 7b takes as its argument: the
# gate checks are asserted against this very run, and re-deriving the id from the date would
# pick the wrong one on a day with two smokes.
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
HERE=$(cd "$(dirname "$0")" && pwd)   # the fixture suites sit beside this script
# Q and CLASSES are overridable because Phase 7's two "When it does not work" entries are
# re-runs with a different question or a wider class list. A script with them hardcoded would
# have made both alternatives require editing the checker, which is not an alternative.
Q="${Q:-typed decision model}"
CLASSES="${CLASSES:-literature}"
python3 -m pytest -q $S/tests/test_wiring.py $S/tests/test_jevterms.py
# one wired run, one class, both waves, adopted -- the first run this plan can produce
SMOKE=$(python3 $S/run.py new --shelf $SHELF --question "$Q" \
  --target wiring-smoke-$(date +%H%M%S) --genre agent-harness --classes "$CLASSES")
ORD=$(mktemp -t exsource-order); QF=$(mktemp -t exsource-queries)
python3 $S/run.py wave --shelf $SHELF --run "$SMOKE" >/dev/null
python3 $S/runhelp.py write-order --shelf $SHELF --run "$SMOKE" --wave 00 --out "$ORD"
python3 $S/run.py rank --shelf $SHELF --run "$SMOKE" --wave 00 --order "$ORD" >/dev/null
python3 $S/run.py qa --shelf $SHELF --run "$SMOKE" --wave 00 --continue >/dev/null
# G16: wave 00 must have reached web-chatgpt, not skipped it as wave-0-shelf-only.
W0=$SHELF/runs/$SMOKE/waves/00
python3 -c "
import json, pathlib, sys
d = pathlib.Path('$W0')
disp = {p.stem for p in (d / 'dispatch').glob('*.json')}
skips = {s.get('source'): s.get('reason')
         for s in (json.loads((d / 'new.json').read_text()).get('skips') or [])}
# the dispatch must have SUCCEEDED, not merely have written a record. chase_prep skips a
# row whose rec is not ok -- the test is run.py:1404-1405 and the skip itself is the
# continue on run.py:1406 -- before it writes any web-chase.* file, while
# a hole still writes dispatch/web-chatgpt.json -- so on G16's alive-false path the two
# arms below would both pass with the 'if wave_n == 0: continue' absent. A wave-00 hole
# also leaves jevterms with no material, so it is a smoke failure in its own right.
rec = json.loads((d / 'dispatch' / 'web-chatgpt.json').read_text()) \
      if (d / 'dispatch' / 'web-chatgpt.json').is_file() else {}
# the second run.py line, asserted on its own: chase_prep's 'if wave_n == 0: continue'.
# A shared web-chase writes web-chase.<source-id>.pointers.json / .brief.md / .json into
# the wave's dispatch dir (SKILL.md line 109), and web-chatgpt is pointer-only, so with a
# successful dispatch and without that continue this glob is never empty. Dispatch alone
# would print WAVE0-OK with the chase still firing, which is what this arm exists to stop.
chased = sorted(q.name for q in (d / 'dispatch').glob('web-chase.*'))
print('WAVE0-OK' if ('web-chatgpt' in disp
                     and rec.get('ok') is True
                     and skips.get('web-chatgpt') != 'wave-0-shelf-only'
                     and not chased)
      else 'WAVE0-FAIL disp=%s ok=%s skip=%s chased=%s'
           % (sorted(disp), rec.get('ok'), skips.get('web-chatgpt'), chased))
" | tee /dev/stderr | grep -qx WAVE0-OK
# G17, edits 3 and 4: the owner's x leads enter the run. Planted BEFORE wave 01 is dispatched,
# because the fold happens inside that `wave` call. Nothing else in the plan exercises this
# path, and the draft it replaces put the condition inside `chase_prep`'s loop -- which
# iterates `to_dispatch`, from which both `community-x` (a stub under G19) and
# `community-x-chase` (a partner) are excluded, so the branch could never fire.
#
# The real lead is a primary artefact, which is what the owner writes under option A: the
# partner's job is to judge what a lead points at, and this smoke must not depend on x being
# reachable -- it never opens x at all. The refusal of an x host is asserted further down,
# AFTER wave 01's queries.json exists: `cmd_wave` dies `QUERIES-MISSING waves/01/queries.json`
# at run.py:1259 before it reaches any fold, so a refusal arm placed here would have been
# passing on the wrong exception.
cat > "$SHELF/runs/$SMOKE/x-leads.json" <<'LEADS'
[{"url": "https://github.com/python/cpython"}]
LEADS
# G16: wave 01's queries come from the lift, and the lift is additive. Both are asserted:
# jevterms' output must contain write-queries' items as a prefix, and may add to them.
BASEQ=$(mktemp -t exsource-baseq)
python3 $S/runhelp.py write-queries --shelf $SHELF --run "$SMOKE" --wave 01 --out "$BASEQ"
python3 $S/jevterms.py --wave0 "$W0" --question "$Q" \
  --base "$BASEQ" --out "$QF"
python3 -c "
import json
b = json.load(open('$BASEQ'))['shared']; c = json.load(open('$QF'))['shared']
print('LIFT-OK' if c[:len(b)] == b and len(c) <= 3 * len(b) else 'LIFT-FAIL')
" | tee /dev/stderr | grep -qx LIFT-OK
python3 $S/run.py queries --shelf $SHELF --run "$SMOKE" --wave 01 --file "$QF" >/dev/null
# G17, the negative arm, now that waves/01/queries.json exists and `wave` can reach the fold.
# A lead whose host is x must DIE -- this is the one arm that makes out_of_scope's
# "jevワーカーがxを閲覧すること" a property of the code (owner's ruling 2026-09-27, option A)
# rather than of the owner's care. Three things are asserted per form, because each can fail
# alone: run.py's EXIT STATUS is 2 (a command that merely printed the token and carried on
# would satisfy a grep), the token is on stdout, and no pointer file was written (a build that
# complained and folded anyway is the failure that matters most).
#
# Every host form the contract promises is exercised, not just x.com: three hostnames, a
# www. prefix, an upper-case spelling, and a fully-qualified trailing dot. A guard written as
# `host == "x.com"`, or one that lower-cases but does not strip `www.`, or one that compares
# before stripping the FQDN dot, passes on x.com alone and fails here.
for BAD in \
  'https://x.com/someone/status/1234567890' \
  'https://twitter.com/someone/status/1234567890' \
  'https://mobile.twitter.com/someone' \
  'https://www.twitter.com/someone/status/1' \
  'https://X.CoM/someone/status/1' \
  'https://x.com./someone/status/1'
do
  python3 - "$SHELF/runs/$SMOKE/x-leads.json" "$BAD" <<'PLANT'
import json, pathlib, sys
pathlib.Path(sys.argv[1]).write_text(json.dumps([{"url": sys.argv[2]}]) + "\n")
PLANT
  OUT=$(python3 $S/run.py wave --shelf $SHELF --run "$SMOKE" 2>&1) && RC=0 || RC=$?
  printf '%s\n' "$OUT" >&2
  [ "$RC" -eq 2 ] \
    || { echo "PHASE7-FAIL: $BAD gave exit $RC, not the exit 2 die() gives"; exit 1; }
  printf '%s\n' "$OUT" | grep -q '^LEAD-X-URL ' \
    || { echo "PHASE7-FAIL: $BAD died without printing LEAD-X-URL"; exit 1; }
  [ ! -f "$SHELF/runs/$SMOKE/waves/01/dispatch/community-x-chase.pointers.json" ] \
    || { echo "PHASE7-FAIL: $BAD was refused but a pointer file was written anyway"; exit 1; }
done
# and back to the owner's real lead for the wave that is actually graded
cat > "$SHELF/runs/$SMOKE/x-leads.json" <<'LEADS'
[{"url": "https://github.com/python/cpython"}]
LEADS
python3 $S/run.py wave --shelf $SHELF --run "$SMOKE" >/dev/null
python3 $S/runhelp.py write-order --shelf $SHELF --run "$SMOKE" --wave 01 --out "$ORD"
python3 $S/run.py rank --shelf $SHELF --run "$SMOKE" --wave 01 --order "$ORD" >/dev/null
# The study guide, BEFORE qa, and this order is the whole of the assertion. `rank` writes the
# skeleton from templates/study.md (`run.py:882-897`) and the placeholders are filled from the
# ranked survivors' own spans by `runhelp.py write-study` -- in code, opening no material path
# (G6), which is what the SKILL.md edit means by "main writes the study guide's placeholders
# from the ranked survivors".
#
# `study_present` is a REGISTERED gate check (`gate.py:52`, `:839`, `check_study_present` at
# :732) and it is machine-checkable, but only until qa exists: `_note` routes every complaint
# into `decisions` instead of `bad` once `qa.md` is present (gate.py:748-753). An earlier draft
# of this script ran qa immediately after rank, so the unfilled guide came back as a
# non-blocking decision every time and the phase passed without the work its SKILL edit
# requires. Asserting it here, before qa, is what makes the contract bite.
# The fixture suites, run before the assertions they guard. They read no shelf and no run: the
# study suite extracts the STUDY heredoc below out of both phase scripts, asserts the two copies
# are identical except for their TAG line, and runs it over nine hand-written guides; the report
# suite does the same for report.sh over 27 hand-written reports. They are HERE rather than only
# in the audit trail because a suite no command runs is a suite a regression walks past.
python3 "$HERE/study-fixtures/run.py" >/dev/null \
  || { echo "PHASE7-FAIL: the study-guide fixtures do not pass. Which one, and why:"
       echo "  python3 $HERE/study-fixtures/run.py"
       exit 1; }
python3 $S/runhelp.py write-study --shelf $SHELF --run "$SMOKE" --wave 01
# `PASS waves [1-9]`, never a bare `PASS`: the check returns `PASS, f"waves {checked}"`
# (gate.py:774) over waves that are >= 1, hold non-word-only docs and are ranked
# (gate.py:739-744). A smoke run whose one wave failed any of those prints `PASS waves 0`, and
# that is a pass over nothing -- exactly the shape of assertion this plan keeps having to fix.
python3 $S/gate.py check study_present --shelf $SHELF --run "$SMOKE" \
  | tee /dev/stderr | grep -qE '^PASS waves [1-9]' \
  || { echo "PHASE7-FAIL: study_present did not PASS over at least one wave before qa"; exit 1; }
# and the gate asks only for a `^## 節` section and 1..STUDY_MAX_QUESTIONS filled questions
# (gate.py:765-769). Two weaker drafts of this block are worth naming, because the division of
# labour here is not what either assumed. `run.py`'s own `write_study` already substitutes
# `{{wave}}`, `{{n}}`, `{{question}}`, `{{sources}}`, `{{sns_items}}` and, per cluster,
# `{{project}}`, `{{count}}`, `{{grades}}` and `{{keys}}` (run.py:912-943, read 2026-09-28). So
# asserting that the keys and the question appear tests `rank`, not `runhelp.py write-study`. What
# write-study actually fills is TEN: the nine `templates/study.md` still carries -- `{{criteria}}`,
# `{{shipped}}`, `{{numbers}}`, `{{proposal}}`, `{{off_axis}}` and `{{q1}}`..`{{q4}}`, of which
# q2..q4 are written empty -- plus `{{disposition}}`, which is in no template: run.py WRITES it
# into each SNS line as a literal (:930-932) and leaves it standing. A check for a remaining `{{`
# catches an unfilled one but passes an arbitrary constant, so three of the ten are read against
# the wave they claim to describe.
python3 - "$S" "$SHELF/runs/$SMOKE/waves/01" <<'STUDY'
TAG = "PHASE7-FAIL"
import pathlib, re, sys
S, wave = sys.argv[1], pathlib.Path(sys.argv[2])
sys.path.insert(0, S)
import json, gate                                        # noqa: E402  (after the path insert)
guides = sorted(wave.glob("study.*.md"))
if len(guides) != 1:
    print("%s one study.<lang>.md expected in %s, found %s"
          % (TAG, wave, [g.name for g in guides]))
    sys.exit(1)
text = guides[0].read_text()
live = [d for d in gate.study_docs(json.loads((wave / "new.json").read_text()).get("docs"))
        if not d.get("merged-into")]
claims = " ".join(str(d.get("claim") or "") for d in live)
shipped = " ".join(str((d.get("master") or {}).get("shipped") or "") for d in live)
bad = []

left = [i + 1 for i, ln in enumerate(text.splitlines()) if "{{" in ln]
if left:
    bad.append("placeholders left at lines %s" % left)

# rank's own substitutions must still be there: write-study may fill, never overwrite
gone = [d["key"] for d in live if d.get("key") and d["key"] not in text]
if gone:
    bad.append("keys run.py rank wrote are no longer in the guide: %s" % gone)

# {{proposal}}: one of the three words the template's own legend names, and nothing else
props = re.findall(r"^planner 案: *([^(\n]*)", text, re.M)
if not props:
    bad.append("no 'planner 案:' line, so no proposal was written")
off = [x for x in (p.strip() for p in props) if x not in ("採る", "落とす", "保留")]
if off:
    bad.append("proposals that are not one of 採る/落とす/保留: %r" % off)

# {{numbers}}: every fragment must be a substring of some live document's claim -- this is the
# one assertion that an arbitrary constant cannot satisfy
nums = [f.strip() for line in re.findall(r"^数字: *(.*)$", text, re.M)
        for f in re.split(r"[、,]", line) if f.strip()]
stray = [f for f in nums if f not in claims]
if stray:
    bad.append("数字 fragments in no document's claim: %r" % stray)

# {{shipped}}: same test against master.shipped, and empty is a legal answer
ships = [f.strip() for line in re.findall(r"^何を出したか: *(.*)$", text, re.M)
         for f in re.split(r"[、,\s]+", line) if f.strip()]
strayed = [f for f in ships if f not in shipped]
if strayed:
    bad.append("何を出したか entries in no document's master.shipped: %r" % strayed)

# at least Q1 answered, which is what _study_filled_questions counts (gate.py:699-713)
if not re.search(r"^Q1: *\S", text, re.M):
    bad.append("Q1 is empty, which gate.py:768 counts as zero filled questions")
if re.search(r"^Q1: *Q1:", text, re.M):
    # templates/study.md:28 is already `Q1: {{q1}}`, so a value carrying the label renders
    # `Q1: Q1: ...` and the non-empty test above passes it.
    bad.append("Q1 carries the label twice; the placeholder value must not repeat 'Q1: '")

print("STUDY-FILLED %s over %d live documents, %d proposals, %d 数字 fragments"
      % (guides[0].name, len(live), len(props), len(nums)) if not bad
      else "%s %s: %s" % (TAG, guides[0].name, "; ".join(bad)))
sys.exit(0 if not bad else 1)
STUDY
python3 $S/run.py qa --shelf $SHELF --run "$SMOKE" --wave 01 --stop --by planner \
  --reason "wiring smoke: one class, checks only" >/dev/null
python3 $S/run.py adopt --shelf $SHELF --run "$SMOKE" --wave 01 >/dev/null
# Phase 7's Acceptance is "at least one adopted rows/<id>.json", and `adopt` does NOT report
# an empty adoption through its exit status: `run.py:2374` prints `ADOPT-NOTHING wave <n>`
# and `return 0`. Without this count the script prints PHASE7-PASS over a no-op adopt and the
# `PHASE7-FAIL: <id> adopted no row` alternative the phase names is never reachable.
# `find`, not a glob: under zsh an unmatched `*` is a NOMATCH error the shell raises before
# the command runs, which `2>/dev/null` cannot suppress and `set -e` turns into a silent abort.
ADOPTED=$(find "$SHELF/rows" -maxdepth 1 -name "$SMOKE-*.json" | wc -l | tr -d ' ')
[ "$ADOPTED" -gt 0 ] || { echo "PHASE7-FAIL: $SMOKE adopted no row"; exit 1; }
# the lead reached new.json, under the partner's id and not the stub's. Two arms, because
# edit 3 without edit 4 runs the chase and then discards its documents: the pointer file
# proves the fold happened, the new.json document proves the append did.
python3 - "$SHELF/runs/$SMOKE" <<'LEAD'
import json, pathlib, sys
rd = pathlib.Path(sys.argv[1]); w = rd / 'waves' / '01'
pp = w / 'dispatch' / 'community-x-chase.pointers.json'
folded = pp.is_file() and any(p.get('from-post') == 'owner'
                             for p in json.loads(pp.read_text()))
docs = json.loads((w / 'new.json').read_text()).get('docs') or []
landed = [d for d in docs if d.get('source') == 'community-x-chase']
print('LEAD-OK' if (folded and landed) else
      'LEAD-FAIL folded=%s landed=%s' % (folded, len(landed)))
sys.exit(0 if (folded and landed) else 1)
LEAD
echo "SMOKE-RUN $SMOKE"
echo PHASE7-PASS
