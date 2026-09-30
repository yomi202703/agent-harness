#!/usr/bin/env python3
"""The plan's own consistency sweep: run it after every edit to the plan or its companions.

It decides the things a reader cannot be trusted to re-check by eye, and nothing else:

  1. every phase is within grill-plan's 200-line cap (`seats/scripts/rounds.py`)
  2. every `checks/*.sh` passes `bash -n`
  3. every heredoc in them closes, every python one compiles, every json one parses
  4. every companion `*.py` compiles
  5. every `<file>.md section "<name>"` pointer resolves to a real heading in that file
  6. fenced json parses and code fences balance
  7. no grill-plan placeholder pattern appears (TBD, TODO, "same as Phase N", ...)
  8. no absolute home path is written anywhere (the shelf's leak check rejects them)
  9. the two fixture suites still pass

    python3 _dev/plan/exsource-jev/checks/sweep.py

Prints one line per group and `SWEEP-OK` last, or every failure and exit 1.
"""
import ast
import json
import pathlib
import re
import subprocess
import sys

CHECKS = pathlib.Path(__file__).resolve().parent
ROOT = CHECKS.parent.parent                      # <repo>/_dev/plan
PLAN = ROOT / "exsource-jev.md"
COMP = ROOT / "exsource-jev"
SEATS = pathlib.Path.home() / ".claude/skills/seats/scripts"

md = [PLAN] + sorted(f for f in COMP.rglob("*.md") if "fixtures" not in f.parts)
sh = sorted(COMP.rglob("*.sh"))
py = sorted(COMP.rglob("*.py"))
bad: list[str] = []

# 1. the phase cap
sys.path.insert(0, str(SEATS))
import rounds                                                   # noqa: E402
over = rounds.oversized_phases(PLAN, rounds.PHASE_CAP)
if over:
    bad += ["over the %d-line cap: %s (%d)" % (rounds.PHASE_CAP, name, n) for name, n in over]
print("phase cap: %d over the %d-line limit" % (len(over), rounds.PHASE_CAP))

# 2-3. shell syntax, and every heredoc by kind
for f in sh:
    r = subprocess.run(["bash", "-n", str(f)], capture_output=True, text=True)
    if r.returncode:
        bad.append("bash -n %s: %s" % (f.name, r.stderr.strip()))
    lines = f.read_text().splitlines()
    kinds = {"py": 0, "json": 0, "other": 0}
    i = 0
    while i < len(lines):
        m = re.search(r"<<'(\w+)'", lines[i])
        if not m:
            i += 1
            continue
        tag, opener = m.group(1), lines[i]
        j = i + 1
        body: list[str] = []
        while j < len(lines) and lines[j].strip() != tag:
            body.append(lines[j])
            j += 1
        if j >= len(lines):
            bad.append("%s: heredoc %s never closed" % (f.name, tag))
            break
        text = "\n".join(body)
        if "python3" in opener or ".py" in opener or tag in ("PY", "STUDY", "PLANT", "CARRIED"):
            kinds["py"] += 1
            try:
                ast.parse(text)
            except SyntaxError as e:
                bad.append("%s heredoc %s: %s" % (f.name, tag, e))
        elif ".json" in opener:
            kinds["json"] += 1
            try:
                json.loads(text)
            except Exception as e:
                bad.append("%s heredoc %s: json does not parse: %s" % (f.name, tag, e))
        else:
            kinds["other"] += 1
        i = j + 1
    print("%-16s python %d, json %d, other %d" % (f.name, kinds["py"], kinds["json"], kinds["other"]))

# 4. companion python
for f in py:
    try:
        ast.parse(f.read_text())
    except SyntaxError as e:
        bad.append("%s: %s" % (f.name, e))

# 5. section pointers
heads: dict[str, set[str]] = {}
for f in md:
    heads[f.name] = {" ".join(ln.lstrip("#").split()).strip("*")
                     for ln in f.read_text().splitlines() if ln.startswith("#")}
PTR = re.compile(r"`([a-z0-9.]+\.md)`\s*(?:§|section)\s*\"([^\"]+)\"", re.S)
ptrs = 0
for f in md:
    for target, sec in PTR.findall(f.read_text()):
        sec = " ".join(sec.split())
        ptrs += 1
        if target not in heads:
            bad.append("%s: pointer to unknown file %s" % (f.name, target))
        elif sec not in heads[target]:
            bad.append("%s: %s has no heading %r" % (f.name, target, sec))
print("pointers: %d resolved" % ptrs)

# 6. fences and fenced json
for f in md:
    t = f.read_text()
    if t.count("```") % 2:
        bad.append("%s: odd number of code fences" % f.name)
    for block in re.findall(r"```json\n(.*?)```", t, re.S):
        try:
            json.loads(block)
        except Exception as e:
            bad.append("%s: fenced json does not parse: %s" % (f.name, e))

# 7-8. placeholders, and home paths written out
PLACE = ("TBD", "TODO", "fill this in later", "details covered elsewhere",
         "handle errors appropriately", "add validation", "cover the edge cases",
         "same as Phase")
SELF = pathlib.Path(__file__).resolve()
for f in md + sh + py:
    if f.resolve() == SELF:
        continue                      # this file names every pattern it looks for
    for i, ln in enumerate(f.read_text().splitlines(), 1):
        for pat in PLACE:
            if pat in ln:
                bad.append("%s:%d placeholder %r" % (f.name, i, pat))
        if "/Users/" in ln:
            bad.append("%s:%d absolute home path" % (f.name, i))

# 9. the fixture suites
for runner, token in ((CHECKS / "report-fixtures/run.py", "FIXTURES-OK"),
                      (CHECKS / "study-fixtures/run.py", "STUDY-FIXTURES-OK")):
    r = subprocess.run([sys.executable, str(runner)], capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    print("%-16s %s" % (runner.parent.name, last))
    if r.returncode or token not in last:
        bad.append("%s: %s" % (runner.parent.name, last or r.stderr.strip()[-300:]))

print()
if bad:
    print("\n".join(bad))
    sys.exit(1)
print("SWEEP-OK")
