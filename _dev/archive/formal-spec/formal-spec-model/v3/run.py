"""Write one cfg per variant and run TLC on each: run.py MODULE NAME=K1:V1,K2:V2 ..."""
import subprocess, sys, time
from pathlib import Path

JAR = "~/harness/agent-harness/_dev/explore/fv-exp/tools/tla2tools.jar"
here = Path(__file__).parent
module, common, invs, props, variants = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
for variant in variants:
    name, _, extra = variant.partition("=")
    consts = [c for c in (common.split(";") + extra.split(";")) if c]
    cfg = "CONSTANTS\n" + "".join(f"  {c}\n" for c in consts)
    cfg += f"SPECIFICATION Spec\nINVARIANTS {invs}\n"
    if props:
        cfg += f"PROPERTIES {props}\n"
    (here / f"{name}.cfg").write_text(cfg)
    start = time.time()
    out = subprocess.run(["/usr/bin/java", "-XX:+UseParallelGC", "-cp", JAR, "tlc2.TLC", "-workers", "1",
                          "-nowarning", "-metadir", str(here / "meta" / name), "-config", f"{name}.cfg",
                          f"{module}.tla"], cwd=here, capture_output=True, text=True)
    (here / f"{name}.log").write_text(out.stdout + out.stderr)
    lines = out.stdout.splitlines()
    verdict = [l for l in lines if l.startswith("Error:") or "No error has been found" in l
               or "distinct states found" in l][:3]
    print(f"== {name} exit={out.returncode} {time.time() - start:.1f}s")
    for l in verdict:
        print("  ", l)
