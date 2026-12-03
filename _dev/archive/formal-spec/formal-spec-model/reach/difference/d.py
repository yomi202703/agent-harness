"""Findings inside the difference of their run, by lines and by words."""
import json,re,difflib,sys
from pathlib import Path
h={e["run"]:e for e in json.load(open(sys.argv[1]))}; E=Path(sys.argv[2])
V={int(m[1]):p for p in E.glob("formal-spec-before-review*.md") if (m:=re.search(r"review(\d+)\.md",p.name))}; V[18]=Path(sys.argv[3])
def words(t): return [(m[0],t.count("\n",0,m.start())+1) for m in re.finditer(r"\S+",t)]
def changed(a,b):
    ch=set()
    for t,i1,i2,j1,j2 in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if t!="equal": ch|=set(range(j1,j2)) if j2>j1 else {j1-1,j1}
    return ch
def rewrap(t):  # the same text with every paragraph's line breaks moved
    import textwrap
    return "\n".join(t.splitlines())
def sents(t):
    """Unit id of every word: list item, table row, heading or paragraph, split into sentences."""
    u=[];k=0
    for l in t.splitlines():
        if not l.strip() or re.match(r"\s*(- |\d+\. |\||#|>)",l): k+=1
        for w in l.split():
            u.append(k)
            if re.search(r"[.:;]$",w) and not re.match(r"\d+\.$",w): k+=1
    return u
def units(t):
    u=[];k=0
    for l in t.splitlines():
        if not l.strip() or re.match(r"\s*(- |\d+\. |\||#)",l): k+=1
        u+= [k]*len(l.split())
    return u
tot=[0,0,0,0]; S=I=0
for n in sorted(V):
    if n-1 not in V or n not in h: continue
    A,B=V[n-1].read_text(),V[n].read_text(); a,b=words(A),words(B); wa,wb=[x[0] for x in a],[x[0] for x in b]
    cw=changed(wa,wb); us,ui=sents(B),units(B); gs={us[i] for i in cw if i<len(us)}; gi={ui[i] for i in cw if i<len(ui)}; cl=changed(A.splitlines(),B.splitlines()); L=W=N=amb=0
    for f in h[n]["findings"]:
        q=f["passage"]; t=q["text"].split(); k=len(t); at=[]
        s=" ".join(wb); pos=[m.start() for m in re.finditer(re.escape(" ".join(t)),s)]
        at=[s.count(" ",0,p) for p in pos]
        if not at: print(n,"not found",t[:5]); continue
        amb+=len(at)>1
        rng=lambda i:set(range(i,i+k))
        pick=[min(at,key=lambda i:abs(b[i][1]-q["line"]))]
        w=any(rng(i)&cw for i in pick); l=any({b[j][1]-1 for j in rng(i)}&cl for i in at)
        se=any(us[j] in gs for j in rng(pick[0])); it=any(ui[j] in gi for j in rng(pick[0])); S+=se; I+=it
        N+=1; W+=w; L+=l; print("  ",n,"line" if l else "-","word" if w else "-","sentence" if se else "-","item" if it else "-",f["finding"][:70])
    print(f"run {n}: {N} findings, inside by lines {L}, by words {W}; text at several places {amb}; changed lines {len(cl)}/{len(B.splitlines())}, words {len(cw)}/{len(wb)}")
    tot[0]+=N;tot[1]+=L;tot[2]+=W;tot[3]+=amb
print(tot,"sentence",S,"item",I)
