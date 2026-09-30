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
# Each of the four checks must be reported WITH ITS VERDICT, on the same line as its name.
# Name-presence alone was not enough: a report that listed all four names and marked every one
# FAIL, or gave no verdict at all, still passed -- and the report's whole job is to say which
# of the four the run satisfied. The verdict wanted is the boolean in verdict.json, rendered as
# one of a small fixed vocabulary so main is not forced into one wording.
#
# The four verdicts are a TABLE, and this checks the table. Phase 8 fixes the form because no
# looser test survived: `'PASS' in 'not PASS'` is true, `'ok'` sits inside `'broken'`, Japanese
# negates after the verb so 「達成していない」 contains 達成, an English contraction negates with no
# word a list holds (`didn't PASS`), and a line merely *containing* the name and a token accepts
# prose and accepts `one_merge_independent PASS OK` -- two verdicts, no decision.
#
# The contract: one row per check, `| <check name> | <one token> |`, the token from the vocabulary
# below and nothing else in that cell. Prose anywhere else in the report is free, and the four
# names may appear in it -- only rows are read as verdicts. A check with no row, two rows, or a row
# whose cell is not exactly one token fails.
WORDS = {True: ('PASS', 'OK', '満たす', '達成'),
         False: ('FAIL', 'BLOCK', '未達', '不合格')}
VERDICT = {w.casefold(): want for want, ws in WORDS.items() for w in ws}
ROW = re.compile(r'^\s*\|([^|]*)\|([^|]*)\|\s*$')

def _tokens(word: str, line: str) -> bool:
    """Is `word` in `line` as a whole token? ASCII needs boundaries; CJK does not have them."""
    if word.isascii():
        pat = r'(?<![0-9A-Za-z])' + re.escape(word) + r'(?![0-9A-Za-z])'
        return bool(re.search(pat, line, re.IGNORECASE))
    return word in line

def _rows_for(check: str) -> list[str]:
    """The second cell of every table row whose FIRST cell is exactly this check's name."""
    out = []
    for ln in text.splitlines():
        m = ROW.match(ln)
        if m and m.group(1).strip().strip('`*_ ') == check:
            out.append(m.group(2).strip().strip('`*_ '))
    return out

lines = text.splitlines()
checks = ('one_merge_independent', 'two_main_unread', 'three_no_foreign_api', 'four_picks')
missing_checks = []
for c in checks:
    cells = _rows_for(c)
    want = bool(v[c]['pass'])
    if not cells:
        missing_checks.append(c + ':no-row')
    elif len(cells) > 1:
        missing_checks.append(c + ':rows-' + str(len(cells)))
    elif cells[0].casefold() not in VERDICT:
        missing_checks.append(c + ':cell-not-a-verdict-token')
    elif VERDICT[cells[0].casefold()] is not want:
        missing_checks.append(c + ':verdict-' + ('PASS' if want else 'FAIL') + '-not-stated')
    # The row is the verdict and prose is free, with one prohibition: a prose line may not name a
    # check AND carry a verdict token. Without it, a report whose table says PASS and whose prose
    # says the check FAILed passes, and the owner reads the prose. With it the rule is one line
    # long and Phase 8 states it, so a faithful report is never surprised: keep the tokens in the
    # table. Rows are skipped here; they were judged above.
    for ln in lines:
        m = ROW.match(ln)
        if c not in ln or (m and m.group(1).strip().strip('`*_ ') == c):
            continue
        # A row is exempt only when it is THIS check's verdict row. `| note four_picks | FAIL |` is
        # a syntactic row that `_rows_for` does not collect, so exempting every row let it
        # contradict the collected one in silence.
        if any(_tokens(w, ln) for ws in WORDS.values() for w in ws):
            missing_checks.append(c + ':verdict-token-in-prose')
            break

# Every gap must appear WHOLE and as ONE ENTRY: url, site and why, each byte-identical, inside
# the same entry. Checking `why` alone let a report carry the sentences and drop the url and the
# site name -- which is most of what the 指摘 is for. Then checking all three "somewhere in the
# file" let a markdown table of three gaps pass while every row mixed up whose url went with
# whose reason, which is worse than dropping a field: the owner would chase the wrong page.
#
# An entry is **one bullet or one table row**, which is what the plan promises and all it
# promises. A blank-line-delimited prose block and a heading were accepted by an earlier draft, so
# three fields scattered down a section passed. The url's own line must start the entry: a list
# bullet (`-`, `*`, `+`, `1.`) or a table row (`|`). A bullet carries its indented continuation
# lines; a row is itself. A block holding a second gap's url is not one entry either.
BULLET = re.compile(r'\s*(?:[-*+]\s|\d+[.)]\s)')
TABLE_ROW = re.compile(r'\s*\|')
ANY_START = re.compile(r'\s*(?:[-*+]\s|\d+[.)]\s|\||#{1,6}\s)')

def _entry(i: int):
    """The bullet or table row that ENCLOSES line i, or None if line i is in neither."""
    if TABLE_ROW.match(lines[i]):
        return lines[i]
    # Walk back to the bullet this line belongs to. A blank line, a heading or a table row ends
    # the search: those are not bullets, so line i is loose prose and not an entry. Calling this
    # from the url's own line was the earlier bug -- a bullet whose first line names the site and
    # whose continuation lines carry the url and the why is one entry, and was rejected.
    s = i
    while s >= 0 and not BULLET.match(lines[s]):
        if not lines[s].strip() or ANY_START.match(lines[s]):
            return None
        s -= 1
    if s < 0:
        return None
    e = s + 1
    while e < len(lines) and lines[e].strip() and not ANY_START.match(lines[e]):
        e += 1
    return '\n'.join(lines[s:e])

def _whole_gap(g: dict) -> bool:
    others = [o['url'] for o in gaps if o['url'] != g['url']]
    for i, ln in enumerate(lines):
        if g['url'] not in ln:
            continue
        block = _entry(i)
        if block is None:
            continue
        if g['site'] in block and g['why'] in block and not any(o in block for o in others):
            return True
    return False

incomplete = [g['url'] for g in gaps if not _whole_gap(g)]
# and the four counts, each beside ITS OWN LABEL and each a WHOLE NUMBER. Three ways a looser
# test passed a report that stated something else: with graded=9 and reached=9 the bare digit 9
# anywhere in the file satisfied both; `19` satisfied `9`, and so did `9.5` and `-9` once the
# lookarounds were digits only; and "label and number somewhere on the same line" let
# `graded: 8; reached: 9` satisfy an expected graded of 9. So the number must be adjacent to its
# own label — at most four characters between them, none of them a letter, a digit or a kana or
# kanji — on either side, since a table row puts the label first and a parenthetical puts it last.
four = v['four_picks']
LABELS = {'graded': ('graded', '母数'), 'reached': ('reached', '到達'),
          'handed': ('handed', '渡した'), 'gaps': ('gaps', '指摘')}
# The gap between a label and its number holds punctuation and whitespace only: at most four
# characters, none of them a digit, a letter, a kana or a kanji. Kana were allowed for one draft,
# so that 「母数は 9 件」 would read -- and that draft accepted 「到達せず 8 件」 and
# 「到達なし: 8」, which state the opposite quantity in two or three kana. No boundary rule can
# read a negation, so the gap admits none of it: the contract is 「到達: 8」 or 「8(到達)」, label
# and number with nothing but punctuation between them, which is also how `verdict.json`'s own
# numbers are written down.
GAP = r'[^0-9A-Za-z\u3040-\u30ff\u4e00-\u9fff]{0,4}'

def _labelled(k: str) -> bool:
    # no alphanumeric or decimal neighbour on either side: 19, 90, 9.5, -9, 9e2 and 9items are
    # each something other than the count 9, and an earlier boundary accepted the last three.
    num = (r'(?<![0-9A-Za-z.\-\u2212])' + re.escape(str(four[k]))
           + r'(?![0-9A-Za-z]|\.[0-9])')
    for lab in LABELS[k]:
        # `unreached: 3` is not `reached: 3`, and `ungraded` is not `graded`: an ASCII label gets
        # the same whole-token boundaries the verdict tokens get. A Japanese label needs a boundary
        # too, and asymmetric: 到達 sits inside 未到達 and 渡した inside 未渡した, so no kana or
        # kanji may PRECEDE it -- while a particle or an auxiliary may follow, because 「母数は 9
        # 件」 and 「到達した 8 件」 are how the count is written. So kana is allowed on the right
        # and a kanji is not, which also keeps 到達件数 out: the contract asks for the bare label.
        if lab.isascii():
            L = r'(?<![0-9A-Za-z])' + re.escape(lab) + r'(?![0-9A-Za-z])'
        else:
            L = (r'(?<![0-9A-Za-z\u3040-\u30ff\u4e00-\u9fff])' + re.escape(lab)
                 + r'(?![0-9A-Za-z\u4e00-\u9fff])')
        for pat in (L + GAP + num, num + GAP + L):
            if any(re.search(pat, ln) for ln in lines):
                return True
    return False

bad_counts = [k for k in LABELS if not _labelled(k)]
counts_present = not bad_counts
missed_listed = all(m['url'] in text for m in four['missed'])

ok = (not invented and not missing_checks and not incomplete
      and counts_present and missed_listed)
print('REPORT-OK' if ok else
      'REPORT-FAIL invented=%s checks=%s incomplete-gaps=%s unlabelled-counts=%s missed=%s'
      % (invented, missing_checks, incomplete, bad_counts, missed_listed))
sys.exit(0 if ok else 1)
PY
