import re,subprocess,tempfile,time,sys
from pathlib import Path
F=Path(sys.argv[1]); M=Path(sys.argv[2]); T=Path(__file__).parent; JAR=F/"tools/tla2tools.jar"
def conj(text,spec="Spec"):
    """[(binders, action, vars)] of `Spec == Init /\\ [][Next]_v /\\ fairness`, or None."""
    m=re.search(rf"(?m)^{spec} ==((?:.*)(?:\n[ \t]+.*)*)",text); b=" ".join(m[1].split())
    m=re.match(r"Init /\\ \[\]\[Next\]_(\w+)(.*)$",b)
    if not m: return None
    v,rest=m[1],m[2]; out=[]; bind=""
    while rest.strip():
        n=re.match(r"\s*/\\\s*((?:\\A \w+ \\in \w+ : )?)(?:WF|SF)_"+v+r"\(",rest)
        if not n: return None
        if n[1]: bind=n[1]
        i=n.end(); d=1
        while d: d+={"(":1,")":-1}.get(rest[i],0); i+=1
        out.append((bind,rest[n.end():i-1],v)); rest=rest[i:]
    return out
def run(name,tla,cfgtext,sub=lambda s:s):
    text=sub(Path(tla).read_text()); mod=re.search(r"MODULE (\w+)",text)[1]; c=conj(text)
    if c is None: print(name,"refused: form"); return
    w=Path(tempfile.mkdtemp(dir=T)); (w/f"{mod}.tla").write_text(text); (w/"t").mkdir()
    L=[f"---- MODULE {mod}_Reach ----",f"EXTENDS {mod}, TLC, FiniteSets"]
    for s in sorted({re.search(r"\\in (\w+)",b)[1] for b,_,_ in c if b}): L.append(f'ASSUME Cardinality({s}) >= 2')
    for n,(b,a,v) in enumerate(c): L.append(f"Fair_{n} == {b}(ENABLED <<{a}>>_{v} => ENABLED <<({a}) /\\ Next>>_{v})")
    (w/f"{mod}_Reach.tla").write_text("\n".join(L+["===="])+"\n")
    for fair in (0,1):
        (w/"c.cfg").write_text(cfgtext+"\n"+("".join(f"INVARIANT Fair_{n}\n" for n in range(len(c))) if fair else ""))
        t=time.time(); r=subprocess.run(["java",f"-Djava.io.tmpdir={w/'t'}","-Xss64m","-Xmx2g","-cp",str(JAR),"tlc2.TLC","-workers","1","-metadir",f"m{fair}","-config","c.cfg",f"{mod}_Reach.tla" if fair else f"{mod}.tla"],cwd=w,capture_output=True,text=True)
        st=re.findall(r"(\d+) distinct states",r.stdout); er=[l for l in r.stdout.splitlines() if l.startswith("Error")][:1]
        print(name,"with checks" if fair else "as written","exit",r.returncode,st[-1:],f"{time.time()-t:.1f}s",er)
run("Review",M/"v3/Review.tla",(M/"v3/Review.cfg").read_text())
run("Investigation v2",M/"v2/Investigation.tla",(M/"v2/Investigation.cfg").read_text())
run("LaneRound v2",M/"v2/LaneRound.tla",(M/"v2/LaneRound.cfg").read_text())
run("RowEnd",M/"v2/RowEnd.tla",(M/"v2/RowEnd.cfg").read_text())
rl=F/"model-C/runlock/model.tla"; rc=(F/"model-C/runlock/model.cfg").read_text()
for k in (1,2,3):
    run(f"runlock {k} procs",rl,rc.replace("{p1, p2, p3}","{"+", ".join(f"p{i}" for i in range(1,k+1))+"}"))
print("-- runlock whose Try ignores the lock")
bad=lambda s:s.replace('/\\ IF lock = "none"\n               THEN lock\' = p','/\\ IF TRUE\n               THEN lock\' = p',1)
assert bad(rl.read_text())!=rl.read_text()
for k in (1,2,3):
    run(f"broken runlock {k} procs",rl,rc.replace("{p1, p2, p3}","{"+", ".join(f"p{i}" for i in range(1,k+1))+"}"),bad)
