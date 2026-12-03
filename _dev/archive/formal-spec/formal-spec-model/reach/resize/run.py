"""tlaplus issue 1523: how often a cycle of N states whose false `<>[]` property TLC must refuse (13) passes (0).

run.py JAR N FP [N FP ...]: one TLC run for each pair; prints the exit status of each.
"""
import subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

JAR, pairs = sys.argv[1], [tuple(map(int, a.split(","))) for a in sys.argv[2:]]
MODULE = """---- MODULE Ring ----
EXTENDS Naturals
CONSTANT N
VARIABLE x
vars == <<x>>
Init == x = 0
Next == x' = (x + 1) % N
Spec == Init /\\ [][Next]_vars /\\ WF_vars(Next)
Settles == <>[](x # 0)
====
"""


def run(pair):
    n, fp = pair
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "Ring.tla").write_text(MODULE)
        (d / "Ring.cfg").write_text(f"CONSTANT N = {n}\nSPECIFICATION Spec\nPROPERTY Settles\n")
        (d / "tmp").mkdir()
        r = subprocess.run(["java", "-Xss64m", "-Xmx2g", f"-Djava.io.tmpdir={d / 'tmp'}", "-cp", JAR, "tlc2.TLC",
                            "-workers", "1", "-coverage", "1", "-metadir", str(d / "meta"), "-fp", str(fp),
                            "-config", "Ring.cfg", "Ring.tla"], cwd=d, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return n, fp, r.returncode


with ThreadPoolExecutor(4) as pool:
    for n, fp, code in pool.map(run, pairs):
        print(n, fp, code, flush=True)
