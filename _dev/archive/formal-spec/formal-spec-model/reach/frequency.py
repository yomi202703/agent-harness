import re, shutil, subprocess, time, concurrent.futures as cf
from pathlib import Path
JAR="~/harness/agent-harness/_dev/explore/fv-exp/tools/tla2tools.jar"
F=Path("~/harness/agent-harness/_dev/explore/fv-exp"); M=Path("_dev/explore/formal-spec-model")
D=Path(__file__).parent
T=[
 (M/"Investigation.tla","GoodContentBecomesAdoptable","edits = MaxEdits /\\ content \\in Good",[M]),
 (M/"v2/Investigation.tla","GoodContentIsAdopted","edits = MaxEdits /\\ content \\in Good",[M/"v2"]),
 (M/"v3/Review.tla","GoodIsAdopted","edits = MaxEdits /\\ snap[2] \\in Good",[M/"v3"]),
 (M/"other/Guard.tla","Handled",'pending /= "none"',[M/"other"]),
 (M/"other/Case.tla","Handled",'pending /= "none"',[M/"other"]),
 (F/"model-A/model.tla","AnsweredWaitResumes",'\\E r \\in Rows : ls[r] = "waiting" /\\ Resumable(r) /\\ esc[<<r, wait[r]>>] = "answered"',[F/"model-A"]),
 (F/"model-A/model.tla","OpenRowEventuallyStarts",'\\E r \\in Rows : row[r] = "open" /\\ ~regOpen[r]',[F/"model-A"]),
 (F/"model-A/model.tla","CallSeen",'\\E c \\in Callers : lpending[c]',[F/"model-A"]),
 (F/"model-C/model.tla","L1_ResetTerminates",'pcCL = "reset"',[F/"model-C/cfg"]),
 (F/"model-C/model.tla","L2_CasEnds",'pcCL = "build"',[F/"model-C/cfg"]),
 (F/"model-C/model.tla","L2b_CasPublishes",'pcCL = "build"',[F/"model-C/cfg"]),
 (F/"model-C/model.tla","A_AnswerCommitted",'ansWritten',[F/"model-C/cfg"]),
 (F/"model-C/runlock/model.tla","NoLostCall",'\\E p \\in Procs : \\E k \\in 1..Calls : writes[p] >= k',[F/"model-C/runlock"]),
]
jobs=[]
for mod,prop,trig,dirs in T:
    for d in dirs:
        for c in sorted(d.glob("*.cfg")):
            t=c.read_text()
            m=re.findall(r"(?m)^PROPERT(?:Y|IES)\s+(.*)$",t)
            if prop not in " ".join(m).split(): continue
            if mod.parent==M/"other" and not c.stem.startswith(mod.stem): continue
            if mod.parent==M/"v2" and not c.stem.startswith(("Inv",)): continue
            jobs.append((mod,prop,trig,c))
def run(j):
    mod,prop,trig,c=j; w=D/f"{mod.parent.name}-{mod.stem}-{prop}-{c.stem}"; w.mkdir(exist_ok=True)
    shutil.copy(mod,w)
    (w/"Probe.tla").write_text(f"---- MODULE Probe ----\nEXTENDS {mod.stem}\nNever == ~({trig})\n====\n")
    keep=[l for l in c.read_text().splitlines() if not re.match(r"(INVARIANT|PROPERT)",l)]
    (w/"Probe.cfg").write_text("\n".join(keep)+"\nINVARIANT Never\nCHECK_DEADLOCK FALSE\n")
    s=time.time()
    try:
        r=subprocess.run(["java","-Xss64m","-Xmx2g","-cp",JAR,"tlc2.TLC","-workers","1","-nowarning","-metadir",str(w/"m"),"-config","Probe.cfg","Probe.tla"],cwd=w,capture_output=True,text=True,timeout=90)
        code=r.returncode; (w/"log").write_text(r.stdout+r.stderr)
    except subprocess.TimeoutExpired: code="timeout"
    return mod.parent.name+"/"+mod.stem,prop,c.stem,code,round(time.time()-s,1)
with cf.ThreadPoolExecutor(4) as ex: res=list(ex.map(run,jobs))
from collections import defaultdict
g=defaultdict(list)
for a,b,c,code,t in res: g[a,b].append((c,code,t))
for k,v in g.items(): print(k, "reached",sum(x[1]==12 for x in v),"of",len(v),[x for x in v if x[1]!=12], "max s",max(x[2] for x in v))
print(len(g),"properties",len(res),"runs")
