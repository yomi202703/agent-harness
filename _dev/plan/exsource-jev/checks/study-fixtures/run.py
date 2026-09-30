#!/usr/bin/env python3
"""Exercise the study-guide assertion block against nine hand-written guides.

The block lives inside `checks/phase7.sh` and `checks/phase8.sh` as a `STUDY` heredoc, because
both phases must assert the same contract. This runner EXTRACTS it from both scripts, asserts
the two copies are byte-identical except for the one-line `TAG`, and runs it against one
faithful guide and eight that each break one requirement -- the block's whole purpose being that
a guide filled with arbitrary constants must not pass.

    python3 _dev/plan/exsource-jev/checks/study-fixtures/run.py

Prints one line per fixture and `STUDY-FIXTURES-OK <n>` last, or the mismatches and exit 1.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

# The tree under test is the one this file lives in (<repo>/_dev/plan/exsource-jev/checks/study-fixtures/<this>), never the
# installed skill: $HOME/.claude/skills symlinks into the main tree, so a $HOME
# default makes a lane run validate a tree nobody changed (d-ah-20260930-210728).
EX = pathlib.Path(os.environ.get(
    'EXSOURCE_HOME',
    str(pathlib.Path(__file__).resolve().parents[5] / 'skills/exsource')))
HERE = pathlib.Path(__file__).resolve().parent
CHECKS = HERE.parent
SCRIPTS = EX / "scripts"

# fixture -> a substring the block's output must contain. "STUDY-FILLED" means it must pass.
EXPECT = {
    "good": "STUDY-FILLED",
    "constant": "数字 fragments in no document's claim",
    "qualified": "proposals that are not one of",
    "emptyq1": "Q1 is empty",
    "doubleq1": "Q1 carries the label twice",
    "leftover": "placeholders left at lines",
    "droppedkey": "keys run.py rank wrote are no longer in the guide",
    "inventedship": "何を出したか entries in no document's master.shipped",
    "noproposal": "no 'planner 案:' line",
}


def extract(script: pathlib.Path) -> str:
    text = script.read_text()
    m = re.search(r"<<'STUDY'\n(.*?)\nSTUDY\n", text, re.S)
    if not m:
        sys.exit("no STUDY heredoc in %s" % script)
    return m.group(1)


blocks = {p.name: extract(CHECKS / p.name) for p in (CHECKS / "phase7.sh", CHECKS / "phase8.sh")}
norm = {k: re.sub(r'^TAG = "[A-Z0-9-]+".*$', "TAG", v, count=1, flags=re.M)
        for k, v in blocks.items()}
if norm["phase7.sh"] != norm["phase8.sh"]:
    sys.exit("the STUDY block differs between phase7.sh and phase8.sh beyond its TAG line")
block = blocks["phase8.sh"]

bad = []
for name in sorted(EXPECT):
    with tempfile.TemporaryDirectory() as td:
        wave = pathlib.Path(td) / "waves" / "01"
        wave.mkdir(parents=True)
        shutil.copy(HERE / "waves" / "01" / "new.json", wave / "new.json")
        shutil.copy(HERE / (name + ".md"), wave / "study.ja.md")
        r = subprocess.run([sys.executable, "-c", block, str(SCRIPTS), str(wave)],
                           capture_output=True, text=True)
    out = (r.stdout.strip().splitlines() or [r.stderr.strip()])[-1]
    want = EXPECT[name]
    passes = want == "STUDY-FILLED"
    print("%-13s %s" % (name, out[:150]))
    if want not in out or r.returncode != (0 if passes else 1):
        bad.append("%s: wanted %r at exit %d, got exit %d: %s"
                   % (name, want, 0 if passes else 1, r.returncode, out))

print()
if bad:
    print("\n".join(bad))
    sys.exit(1)
print("STUDY-FIXTURES-OK %d" % len(EXPECT))
