import re,subprocess,shutil,tempfile
from pathlib import Path
JAR="~/harness/agent-harness/_dev/explore/fv-exp/tools/tla2tools.jar"
D=Path(__file__).parent
BIND=r"((?:\\A [^:]+? : )*)"
def form(text, I):
    """(kind, trigger) of the definition of I, or None when it has none of the forms."""
    m=re.search(r"(?m)^"+I+r" ==((?:.*)(?:\n[ \t]+.*)*)",text)
    if not m: return None
    body=" ".join(m[1].split())
    if re.fullmatch(r"\[\]\[.*\]_.+",body): return ("safety",None)
    a=r"(\([^()]*\))?"
    n=re.fullmatch(BIND+rf"{I}_When{a} ~> {I}_Then{a}",body)
    if n: return ("progress",n[1].replace("\\A","\\E")+I+"_When"+(n[2] or ""))
    n=re.fullmatch(BIND+rf"(?:<>|\[\]<>|<>\[\]){I}_Then{a}",body)
    if n: return ("progress",n[1].replace("\\A","\\E")+"TRUE")
    return None
def check(mod,text,cfg,props):
    forms={p:form(text,p) for p in props}
    if None in forms.values(): return "refused: form "+str([p for p,f in forms.items() if f is None])
    w=Path(tempfile.mkdtemp(dir=D)); (w/"tmp").mkdir(); (w/f"{mod}.tla").write_text(text)
    trig={p:f[1] for p,f in forms.items() if f[1]}
    out=[f"---- MODULE {mod}_Reach ----",f"EXTENDS {mod}, TLC"]
    for n,(p,t) in enumerate(trig.items(),9000):
        out+=[f"ASSUME TLCSet({n}, FALSE)",f'Reach_{p} == ({t}) => (TLCGet({n}) \\/ (PrintT("REACHED {p}") /\\ TLCSet({n}, TRUE)))']
    (w/f"{mod}_Reach.tla").write_text("\n".join(out+["===="])+"\n")
    (w/f"{mod}_Reach.cfg").write_text(cfg+"\n"+"".join(f"PROPERTY {p}\n" for p in props)+"".join(f"INVARIANT Reach_{p}\n" for p in trig))
    r=subprocess.run(["java",f"-Djava.io.tmpdir={w/'tmp'}","-Xss64m","-Xmx2g","-cp",JAR,"tlc2.TLC","-workers","1","-coverage","1","-metadir","m","-config",f"{mod}_Reach.cfg",f"{mod}_Reach.tla"],cwd=w,capture_output=True,text=True)
    got=set(re.findall(r"REACHED (\w+)",r.stdout))
    zero=[n for n,t in re.findall(r"(?m)^<(\w+) line[^>]*>: \d+:(\d+)",r.stdout[r.stdout.rfind("The coverage statistics"):]) if t=="0"]
    return f"exit {r.returncode} unreached={sorted(set(trig)-got)} never={zero}"
Q=r'''---- MODULE Q ----
EXTENDS Naturals
CONSTANT P
VARIABLE x
Init == x = [p \in P |-> 0]
Step(p) == x[p] < 2 /\ x' = [x EXCEPT ![p] = @ + 1]
Done == (\A p \in P : x[p] = 2) /\ UNCHANGED x
Next == (\E p \in P : Step(p)) \/ Done
Spec == Init /\ [][Next]_x /\ \A p \in P : WF_x(Step(p))
Good_When(p, k) == x[p] >= k
Good_Then(p) == x[p] = 2
Good ==
  \A p \in P : \A k \in 1..1 :
    Good_When(p, k) ~> Good_Then(p)
Empty_When == \E p \in P : x[p] = 9
Empty_Then == FALSE
Empty == Empty_When ~> Empty_Then
Ends_Then == \A p \in P : x[p] = 2
Ends == <>Ends_Then
Each_Then(p) == x[p] = 2
Each == \A p \in P : <>Each_Then(p)
Up == [][\A p \in P : x'[p] >= x[p]]_x
Bad == [](Empty_When => <>Empty_Then)
Trick_When == TRUE
Trick_Then == FALSE
Trick == Trick_When ~> Trick_Then
           => TRUE
====
'''
two='SPECIFICATION Spec\nCONSTANT P = {"a","b"}'; none='SPECIFICATION Spec\nCONSTANT P = {}'
for c,ps in [(two,["Good","Ends","Each","Up"]),(two,["Good","Empty"]),(two,["Bad"]),(two,["Trick"]),(none,["Each"])]:
    print(ps,"P={}" if c is none else "", "->", check("Q",Q,c,ps))
R=Path("_dev/explore/formal-spec-model/v3/Review.tla").read_text()
R2=re.sub(r"GoodIsAdopted ==\n.*\n","GoodIsAdopted_When == edits = MaxEdits /\\\\ snap[2] \\\\in Good\nGoodIsAdopted_Then == adopted /= None\nGoodIsAdopted == GoodIsAdopted_When ~> GoodIsAdopted_Then\n",R)
cfg=Path("_dev/explore/formal-spec-model/v3/Review.cfg").read_text().replace("PROPERTIES GoodIsAdopted","")
print("Review ->",check("Review",R2,cfg,["GoodIsAdopted"]))
print("Review, as written ->",check("Review",R,cfg,["GoodIsAdopted"]))
