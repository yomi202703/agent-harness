import re,subprocess,shutil,collections,concurrent.futures as cf
from pathlib import Path
JAR="~/harness/agent-harness/_dev/explore/fv-exp/tools/tla2tools.jar"
D=Path(__file__).parent; V=Path("_dev/explore/formal-spec-model/v3")
def run(a):
    own,i=a; w=D/f"{own}-{i}"; w.mkdir(); shutil.copy(V/"Review.tla",w); shutil.copy(V/"Review.cfg",w)
    o=[]
    if own: (w/"tmp").mkdir(); o=[f"-Djava.io.tmpdir={w/'tmp'}"]
    r=subprocess.run(["java",*o,"-Xss64m","-Xmx2g","-cp",JAR,"tlc2.TLC","-workers","1","-metadir","m","-config","Review.cfg","Review.tla"],cwd=w,capture_output=True,text=True)
    return r.returncode
for own in (0,1):
    with cf.ThreadPoolExecutor(6) as ex: print("own tmpdir" if own else "shared tmpdir", collections.Counter(ex.map(run,[(own,i) for i in range(90)])))
# the trigger check, generated from the property's text
pat=lambda I: re.compile(r"(?m)^"+I+r" ==\s+((?:\\A [^:]+ : )*)"+I+r"_When(\([^)]*\))? ~> ")
def wrapper(mod,ids):
    t=(D/f"{mod}.tla").read_text(); out=[f"---- MODULE {mod}_Reach ----",f"EXTENDS {mod}, TLC"]
    for n,I in enumerate(ids):
        m=pat(I).search(t); assert m,I
        trig=m[1].replace("\\A","\\E")+I+"_When"+(m[2] or "")
        out+= [f"ASSUME TLCSet({9000+n}, FALSE)",f'Reach_{I} == ({trig}) => (TLCGet({9000+n}) \\/ (PrintT("REACHED {I}") /\\ TLCSet({9000+n}, TRUE)))']
    (D/f"{mod}_Reach.tla").write_text("\n".join(out+["===="])+"\n")
(D/"Q.tla").write_text(r'''---- MODULE Q ----
EXTENDS Naturals
CONSTANT P
VARIABLE x
Init == x = [p \in P |-> 0]
Step(p) == x[p] < 2 /\ x' = [x EXCEPT ![p] = @ + 1]
Done == (\A p \in P : x[p] = 2) /\ UNCHANGED x
Next == (\E p \in P : Step(p)) \/ Done
Spec == Init /\ [][Next]_x /\ \A p \in P : WF_x(Step(p))
Good_When(p, k) == x[p] >= k
Good == \A p \in P : \A k \in 1..1 : Good_When(p, k) ~> (x[p] = 2)
Empty_When == \E p \in P : x[p] = 9
Empty == Empty_When ~> (\A p \in P : x[p] = 99)
====
''')
wrapper("Q",["Good","Empty"])
(D/"Q_Reach.cfg").write_text('SPECIFICATION Spec\nCONSTANT P = {"a","b"}\nPROPERTIES Good Empty\nINVARIANTS Reach_Good Reach_Empty\n')
r=subprocess.run(["java","-cp",JAR,"tlc2.TLC","-workers","1","-coverage","1","-metadir","mq","-config","Q_Reach.cfg","Q_Reach.tla"],cwd=D,capture_output=True,text=True)
print("Q exit",r.returncode,re.findall(r"REACHED \w+",r.stdout))
