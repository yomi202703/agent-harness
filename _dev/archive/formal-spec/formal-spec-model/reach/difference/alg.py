"""Do the marks depend on the word comparison? And how many block against a fixed baseline?"""
import json,re,difflib,sys,subprocess,tempfile
from pathlib import Path
src=Path("d.py").read_text().split("tot=[0,0,0,0]")[0]
exec(src)
def sm(junk):
    return lambda a,b:changed2(a,b,junk)
def changed2(a,b,junk):
    ch=set()
    for t,i1,i2,j1,j2 in difflib.SequenceMatcher(None,a,b,autojunk=junk).get_opcodes():
        if t!="equal": ch|=set(range(j1,j2)) if j2>j1 else {j1-1,j1}
    return ch
def gitd(alg):
    def g(a,b):
        with tempfile.TemporaryDirectory() as d:
            A,B=Path(d)/"a",Path(d)/"b"; A.write_text("\n".join(a)+"\n"); B.write_text("\n".join(b)+"\n")
            o=subprocess.run(["git","diff","--no-index","-U0","--diff-algorithm="+alg,str(A),str(B)],capture_output=True,text=True).stdout
        ch=set()
        for m in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@",o,re.M):
            s,n=int(m[1]),int(m[2] or 1)
            ch|=set(range(s-1,s-1+n)) if n else {s-1,s}
        return ch
    return g
M={"difflib":sm(False),"difflib-junk":sm(True),"myers":gitd("myers"),"minimal":gitd("minimal"),"patience":gitd("patience"),"histogram":gitd("histogram")}
tot={k:0 for k in M}; fix=0; N=0; differ=[]; sent={k:[] for k in M}
first=min(V)
W=lambda n:V[n].read_text().split()
for n in sorted(V):
    if n-1 not in V or n not in h: continue
    B=V[n].read_text(); wb=B.split(); b=words(B); us=sents(B); marks={}
    gs={}
    for k,f in M.items():
        c=f(W(n-1),wb); gs[k]={us[i] for i in c if i<len(us)}; sent[k].append(len(gs[k]))
    cf=changed2(W(first),wb,False); gf={us[i] for i in cf if i<len(us)}
    s=" ".join(wb); r=[0,0]
    for x in h[n]["findings"]:
        t=x["passage"]["text"].split(); at=[s.count(" ",0,m.start()) for m in re.finditer(re.escape(" ".join(t)),s)]
        if not at: continue
        p=min(at,key=lambda i:abs(b[i][1]-x["passage"]["line"])); N+=1
        v={k:any(us[j] in gs[k] for j in range(p,p+len(t))) for k in M}
        for k in M: tot[k]+=v[k]
        if len(set(v.values()))>1: differ.append((n,v,x["finding"][:60]))
        ff=any(us[j] in gf for j in range(p,p+len(t))); fix+=ff; r[0]+=v["difflib"]; r[1]+=ff
    print("run",n,"findings",len(h[n]["findings"]),"previous",r[0],"since run",first,r[1])
print(N,tot,"fixed baseline",fix); print("sentences in the difference",sent)
for d in differ: print(d)
