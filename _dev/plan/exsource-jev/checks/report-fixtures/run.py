#!/usr/bin/env python3
"""Exercise checks/report.sh against 27 hand-written reports.

`report.sh` decides whether the report main writes is faithful to `verdict.json` and
`table-gaps.json` (the five requirements in `verdict.md` section "What the report must
satisfy"). Every requirement in it was added because a looser test passed a report that said
something else, so each one keeps a fixture here: three reports that must pass, and twenty-four
that must fail for a stated reason. A remedy that makes any of the twenty-four pass is a
regression, which is the whole point of the suite.

    python3 _dev/plan/exsource-jev/checks/report-fixtures/run.py

Prints one line per fixture and `FIXTURES-OK <n>` last, or the mismatches and exit 1.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPORT = HERE.parent / "report.sh"
RD = HERE / "rd"

# fixture -> the substrings its LAST printed line must contain. "REPORT-OK" means it must pass.
EXPECT = {
    "good": ["REPORT-OK"],
    "jgood": ["REPORT-OK"],
    # a particle or a verb between the label and its number is NOT accepted: no boundary rule
    # can read a negation, so the gap admits punctuation only and every one of these four fails.
    "jparticle": ["unlabelled-counts=['graded', 'reached', 'handed', 'gaps']"],
    "jneg2": ["unlabelled-counts=['reached']"],       # 未到達 contains 到達
    "jnegverb": ["unlabelled-counts=['reached']"],    # 到達していない
    "jnegzu": ["unlabelled-counts=['reached']"],      # 到達せず -- two kana, accepted by one draft
    "jnashi": ["unlabelled-counts=['reached']"],      # 到達なし -- three kana, ditto
    "multiline": ["REPORT-OK"],                       # a gap spread over one bullet's own lines
    "decoyrow": ["four_picks:verdict-token-in-prose"],
    "unreached": ["unlabelled-counts=['reached']"],
    "contra": ["one_merge_independent:verdict-token-in-prose"],
    "twotokens": ["four_picks:cell-not-a-verdict-token"],
    "norow": ["one_merge_independent:no-row", "four_picks:no-row"],
    "tworows": ["four_picks:rows-2"],
    "wrongverdict": ["four_picks:verdict-FAIL-not-stated"],
    "exp": ["unlabelled-counts=['graded']"],
    "decimal": ["unlabelled-counts=['graded']"],
    "nineteen": ["unlabelled-counts=['graded']"],
    "wide": ["unlabelled-counts=['graded']"],
    "otherlabel": ["unlabelled-counts=['graded']"],
    "heading": ["incomplete-gaps=['https://g1.example/x']"],
    "mixed": ["incomplete-gaps=['https://g1.example/x', 'https://g2.example/y']"],
    "onebullet": ["incomplete-gaps=['https://g1.example/x', 'https://g2.example/y']"],
    "invented": ["invented=['https://elsewhere.example/z']"],
    "nomissed": ["missed=False"],
    "neg": ["one_merge_independent:cell-not-a-verdict-token"],
    "jnegcell": ["two_main_unread:cell-not-a-verdict-token"],
}

bad = []
for name in sorted(EXPECT):
    md = HERE / (name + ".md")
    if not md.is_file():
        bad.append("%s: no fixture file" % name)
        continue
    r = subprocess.run(["bash", str(REPORT), str(RD), str(md)],
                       capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    want = EXPECT[name]
    ok_wanted = want == ["REPORT-OK"]
    missing = [w for w in want if w not in last]
    exit_ok = (r.returncode == 0) if ok_wanted else (r.returncode == 1)
    print("%-13s %s" % (name, last))
    if missing or not exit_ok:
        bad.append("%s: wanted %s at exit %d, got exit %d: %s"
                   % (name, want, 0 if ok_wanted else 1, r.returncode, last))

print()
if bad:
    print("\n".join(bad))
    sys.exit(1)
print("FIXTURES-OK %d" % len(EXPECT))
