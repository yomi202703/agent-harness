import subprocess,tempfile,re,sys
from pathlib import Path
F=Path(sys.argv[1]);M=Path(sys.argv[2]);JAR=F/"tools/tla2tools.jar"
def go(name,mod,cfg,spec=None):
    t=mod.read_text(); n=re.search(r"MODULE (\w+)",t)[1]
    if spec: t=re.sub(r"(?m)^Spec ==.*(\n[ \t]+.*)*",lambda m:spec,t)
    nx=re.search(r"(?m)^Next ==((?:.*)(?:\n[ \t]+.*)*)",t)[1]; S=sorted(set(re.findall(r"\\E \w+ \\in (\w+) ?:",nx)))
    for on in (0,1):
        w=Path(tempfile.mkdtemp(dir="."));(w/f"{n}.tla").write_text(t)
        (w/"W.tla").write_text(f"---- MODULE W ----\nEXTENDS {n}, FiniteSets\n"+("".join(f"ASSUME Cardinality({s}) >= 2\n" for s in S) if on else "")+"====\n");(w/"W.cfg").write_text(cfg)
        r=subprocess.run(["java","-cp",str(JAR),f"-Djava.io.tmpdir={w.resolve()}","tlc2.TLC","-workers","1","-metadir","m","-config","W.cfg","W.tla"],cwd=w,capture_output=True,text=True)
        print(name,S,"checked" if on else "as written",r.returncode)
rl=F/"model-C/runlock/model.tla"
sp="Spec == Init /\\ [][Next]_vars /\\ WF_vars(Next)"
for k in (1,2): go(f"broken lock, WF of Next only, {k} procs",Path("bad.tla") ,"SPECIFICATION Spec\nCONSTANTS Procs = {"+",".join(f"p{i}" for i in range(k))+"}\n Calls = 2\nINVARIANT OnePass\n",sp)
go("RowEnd",M/"v2/RowEnd.tla",(M/"v2/RowEnd.cfg").read_text())
print(re.search(r"(?m)^Next ==((?:.*)(?:\n[ \t]+.*)*)",(F/"model-B/model.tla").read_text())[0]); print(re.findall(r"(?m)^A ==.*|.*\bA\b *(?:=|,).*",(F/"model-B/model.tla").read_text())[:4])
