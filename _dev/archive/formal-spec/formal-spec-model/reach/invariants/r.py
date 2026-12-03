import re,subprocess,shutil,concurrent.futures as cf
from pathlib import Path
F=Path("~/harness/agent-harness/_dev/explore/fv-exp"); M=Path("_dev/explore/formal-spec-model").resolve(); D=Path(__file__).parent; J=F/"tools/tla2tools.jar"
jobs=[]
for d,pre in [(M,None),(M/"v2",{"Investigation":"Inv","LaneRound":"Lane","RowEnd":"Row"}),(M/"v3",None),(F/"model-A",None),(F/"model-B",None),(F/"model-C",None),(F/"model-C/runlock",None)]:
    for t in sorted(d.glob("*.tla")):
        x=t.read_text()
        for c in sorted([*d.glob("*.cfg"),*d.glob("cfg/*.cfg")]):
            if pre and not c.stem.startswith(pre.get(t.stem,"#")): continue
            if d==M and not c.stem.startswith(t.stem): continue
            txt=c.read_text(); names=set()
            for m in re.findall(r"(?m)^\s*INVARIANTS?\s+(.*(?:\n[ \t]+\w.*)*)",txt): names|=set(re.findall(r"\w+",m))
            for i in sorted(names):
                m=re.search(rf"(?m)^{i} ==((?:.*)(?:\n[ \t]+.*)*)",x)
                if not m: continue
                b=" ".join(re.sub(r"\\\*.*","",m[1]).split()); n=re.match(r"((?:\\A [^:]+? : )*)(.*)",b); r=n[2]; dep=0; cut=None
                if r.startswith("/\\"): continue
                for k in range(len(r)-1):
                    dep+=(r[k] in "([{")-(r[k] in ")]}")
                    if dep==0 and r[k:k+2]=="=>": cut=k;break
                if cut is None: continue
                q=n[1].replace("\\A","\\E"); jobs.append((t,i,c,q+"("+r[:cut]+")"))
def run(j):
    t,i,c,p=j; w=D/f"{t.parent.name}-{t.stem}-{i}-{c.stem}"; (w/"jt").mkdir(parents=True); shutil.copy(t,w)
    (w/"Probe.tla").write_text(f"---- MODULE Probe ----\nEXTENDS {t.stem}\nNever == ~({p})\n====\n")
    keep=re.sub(r"(?m)^\s*(INVARIANTS?|PROPERT\w+)\s+.*(\n[ \t]+\w+[ \t]*$)*","",c.read_text())
    (w/"Probe.cfg").write_text(keep+"\nINVARIANT Never\n"+("" if "CHECK_DEADLOCK" in keep else "CHECK_DEADLOCK FALSE\n"))
    try: r=subprocess.run(["java","-Xss64m","-Xmx2g",f"-Djava.io.tmpdir={w/'jt'}","-cp",str(J),"tlc2.TLC","-workers","1","-metadir",str(w/"m"),"-config","Probe.cfg","Probe.tla"],cwd=w,capture_output=True,text=True,timeout=120); (w/"log").write_text(r.stdout); code=r.returncode
    except subprocess.TimeoutExpired: code="timeout"
    return f"{t.parent.name}/{t.stem}",i,c.stem,code
with cf.ThreadPoolExecutor(5) as ex: res=list(ex.map(run,jobs))
from collections import defaultdict
g=defaultdict(list)
for a,b,c,k in res: g[a,b].append((c,k))
for k,v in g.items(): print(k,"met",sum(x[1]==12 for x in v),"of",len(v),[x for x in v if x[1]!=12])
print(len(g),"invariants",len(res),"pairs",sum(x[3]==12 for x in res),"met")
