"""All added checks of item 5 in one TLC run: owed progress, fairness, actors, memory."""
import re,subprocess,sys,tempfile,time
from pathlib import Path
JAR,M=Path(sys.argv[1]),Path(sys.argv[2]); D=Path(__file__).parent
def body(text,I):
    m=re.findall(rf"(?m)^{I} ==((?:.*)(?:\n[ \t]+.*)*)",text)
    return " ".join(m[0].split()) if len(m)==1 else None
def prop(text,I):
    """(is progress, owed predicate) or None when the definition has no form of item 4."""
    b=body(text,I); a=r"((?:\([^()]*\))?)"; B=r"((?:\\A [^:]+? : )*)"
    if b is None: return None
    if re.fullmatch(r"\[\]\[.*\]_\w+",b): return False,None
    n=re.fullmatch(B+rf"{I}_When{a} ~> {I}_Then{a}",b)
    if n: return True,n[1].replace("\\A","\\E")+f"({I}_When{n[2]} /\\ ~{I}_Then{n[3]})"
    n=re.fullmatch(B+rf"(<>|\[\]<>|<>\[\]){I}_Then{a}",b)
    if n: return True,n[1].replace("\\A","\\E")+('(Init /\\ ' if n[2]=="<>" else "(TRUE /\\ ")+f"~{I}_Then{n[3]})"
def spec(text,I):
    b=body(text,I); m=re.match(r"Init /\\ \[\]\[Next\]_(\w+)(.*)$",b or "")
    if not m: return None
    v,rest,out,bind=m[1],m[2],[],""
    while rest.strip():
        n=re.match(r"\s*/\\\s*((?:\\A \w+ \\in \w+ : )*)(?:WF|SF)_"+v+r"\(",rest)
        if not n: return None
        bind+=n[1]; i=n.end(); d=1
        while d: d+={"(":1,")":-1}.get(rest[i],0); i+=1
        out.append((bind,rest[n.end():i-1],v)); rest=rest[i:]
    return out or None
def run(name,text,cfg,props,mem="2g",S="Spec"):
    X=re.search(r"MODULE (\w+)",text)[1]; P={p:prop(text,p) for p in props}; F=spec(text,S)
    if None in P.values() or F is None or not any(x[0] for x in P.values()):
        print(f"{name}: refused before TLC"); return
    sets=sorted(set(re.findall(r"\\A \w+ \\in (\w+) :"," ".join(b for b,_,_ in F)))|set(re.findall(r"\\E \w+ \\in (\w+) ?:",body(text,"Next"))))
    L=[f"---- MODULE {X}_Added ----",f"EXTENDS {X}, TLC, FiniteSets"]+[f"ASSUME Cardinality({s}) >= 2" for s in sets]; inv=[]
    for n,(p,(prog,owed)) in enumerate(P.items(),9000):
        if prog: L+=[f"ASSUME TLCSet({n}, FALSE)",f'Owed_{p} == TLCGet({n}) \\/ ~({owed}) \\/ (PrintT("OWED {p}") /\\ TLCSet({n}, TRUE))']; inv.append(f"Owed_{p}")
    for n,(b,a,v) in enumerate(F): L.append(f"Fair_{n} == {b}(ENABLED <<{a}>>_{v} => ENABLED <<({a}) /\\ Next>>_{v})"); inv.append(f"Fair_{n}")
    w=Path(tempfile.mkdtemp(dir=D)); (w/"t").mkdir(); (w/f"{X}.tla").write_text(text); (w/f"{X}_Added.tla").write_text("\n".join(L+["===="])+"\n")
    (w/f"{X}_Added.cfg").write_text(cfg+"\n"+"".join(f"PROPERTY {p}\n" for p in props)+"".join(f"INVARIANT {i}\n" for i in inv))
    t=time.time(); r=subprocess.run(["java","-Xss64m","-Xmx"+mem,"-XX:+ExitOnOutOfMemoryError",f"-Djava.io.tmpdir={w/'t'}","-cp",str(JAR),"tlc2.TLC","-workers","1","-coverage","1","-metadir","m","-config",f"{X}_Added.cfg",f"{X}_Added.tla"],cwd=w,capture_output=True,text=True)
    got=set(re.findall(r"OWED (\w+)",r.stdout)); never=sorted(p for p,x in P.items() if x[0] and p not in got)
    zero=sorted({a for a,c in re.findall(r"(?m)^<(\w+) line[^>]*>: \d+:(\d+)",r.stdout[r.stdout.rfind("The coverage statistics"):]) if c=="0"})
    why=[l[:75] for l in r.stdout.splitlines() if "violated" in l or "is false" in l][:1]
    v="pass" if r.returncode==0 and not never and not zero else "vacuous" if r.returncode==0 else "too large" if r.returncode==3 else "fails"
    print(f"{name}: {v}, exit {r.returncode}, sets {sets}, never owed {never}, never taken {zero}, {why} {time.time()-t:.1f}s")
Q=r'''---- MODULE Q ----
EXTENDS Naturals
CONSTANT P
VARIABLE x
Init == x = [p \in P |-> 0]
Step(p) == x[p] < 2 /\ x' = [x EXCEPT ![p] = @ + 1]
Done == (\A p \in P : x[p] = 2) /\ UNCHANGED x
Next == (\E p \in P : Step(p)) \/ Done
Spec == Init /\ [][Next]_x /\ \A p \in P : WF_x(Step(p))
Whole == Init /\ [][Next]_x /\ WF_x(Next)
Ghost == Init /\ [][Next]_x /\ WF_x(x' = [p \in P |-> 9])
NoFair == Init /\ [][Next]_x
End_When(p) == x[p] = 1
End_Then(p) == x[p] = 2
End == \A p \in P : End_When(p) ~> End_Then(p)
Same_When == \E p \in P : x[p] = 1
Same_Then == \E p \in P : x[p] >= 1
Same == Same_When ~> Same_Then
Start_Then == \A p \in P : x[p] # 1
Start == <>Start_Then
All_Then == \A p \in P : x[p] = 2
All == <>All_Then
Stay == <>[]All_Then
Stays_Then == \A p \in P : x[p] = 2
Stays == <>[]Stays_Then
Up == [][\A p \in P : x'[p] >= x[p]]_x
====
'''
def q(S,n): return f"SPECIFICATION {S}\nCONSTANT P = {{"+",".join(f'"p{i}"' for i in range(n))+"}"
run("sound",Q,q("Spec",2),["End","All","Stays","Up"])
run("goal met wherever the condition holds",Q,q("Spec",2),["Same"])
run("goal met at the start, later not",Q,q("Spec",2),["Start"])
run("only a step property",Q,q("Spec",2),["Up"])
run("another property's goal",Q,q("Spec",2),["Stay"])
run("one actor",Q,q("Spec",1),["End"])
run("one actor, fairness of Next",Q,q("Whole",1),["End"],S="Whole")
run("fairness of no step",Q,q("Ghost",2),["All"],S="Ghost")
run("no fairness",Q,q("NoFair",2),["All"],S="NoFair")
def then(t,I,a,b): return re.sub(rf"(?m)^{I} ==.*(\n[ \t]+.*)*",lambda m:f"{a}{I} == {b}",t)
R=then((M/"v3/Review.tla").read_text(),"GoodIsAdopted","GoodIsAdopted_When == edits = MaxEdits /\\ snap[2] \\in Good\nGoodIsAdopted_Then == adopted /= None\n","GoodIsAdopted_When ~> GoodIsAdopted_Then")
run("[M13]",R,re.sub(r"(?m)^PROPERT.*$","",(M/"v3/Review.cfg").read_text()),["GoodIsAdopted"])
W=then((M/"v2/RowEnd.tla").read_text(),"RowEndFinishes",'RowEndFinishes_Then == mat = "gone" /\\ kept = "full"\n',"<>RowEndFinishes_Then")
NR="[M9], the step only a variant takes removed"
def no(t,A): return "\n".join(l for l in t.splitlines() if not re.search(rf"\\E r \\in Runs : {A}\(r\)",l)).replace(f"WF_vars({A}(r))","WF_vars(Copy(r))")+"\n"
for nm,f,I,then_,when in (("[M4]","v2/Investigation","GoodContentIsAdopted","adopted /= None","edits = MaxEdits /\\ content \\in Good"),("[M7]","v2/LaneRound","LaneEnds","stage \\in Final",None)):
    t=(M/(f+".tla")).read_text(); t=then(t,I,(f"{I}_When == {when}\n" if when else "")+f"{I}_Then == {then_}\n",f"{I}_When ~> {I}_Then" if when else f"<>{I}_Then")
    run(nm,t,re.sub(r"(?m)^PROPERT.*$","",(M/(f+".cfg")).read_text()),[I])
run(NR,no(W,"CopyRest"),re.sub(r"(?m)^PROPERT.*$","",(M/"v2/RowEnd.cfg").read_text()),["RowEndFinishes"])
run("[M9]",W,re.sub(r"(?m)^PROPERT.*$","",(M/"v2/RowEnd.cfg").read_text()),["RowEndFinishes"])
B=r'''---- MODULE Big ----
EXTENDS Naturals, Sequences
VARIABLE s
Init == s = <<>>
Next == \E a \in SUBSET (1..12) : s' = Append(s, a)
Spec == Init /\ [][Next]_s /\ WF_s(Next)
End_Then == Len(s) = 900
End == <>End_Then
====
'''
run("out of memory while checking progress",B,"SPECIFICATION Spec",["End"],"48m")
V=r'''---- MODULE Huge ----
EXTENDS Naturals, FiniteSets
VARIABLE s
Init == s = 0
Next == s < 3 /\ s' = s + Cardinality({x \cup {99} : x \in SUBSET (1..28)})
Spec == Init /\ [][Next]_s /\ WF_s(Next)
End_Then == s > 0
End == <>End_Then
====
'''
run("out of memory while evaluating a step",V,"SPECIFICATION Spec",["End"],"48m")
