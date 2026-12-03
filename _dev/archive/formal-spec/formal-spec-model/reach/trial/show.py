import json,sys
for l in sys.argv[1:]:
    d=json.load(open(f"out/{l}.json")); print("=====",l,d["seconds"],"s",len(d["findings"]))
    for i,f in enumerate(d["findings"],1):
        print(f"\n{i}. [{f['label']}] {f['finding']}")
        for p in f["passages"]: print("    ",p["line"],"" if p["literal"] else "NOT LITERAL"," ".join(p["text"].split())[:160])
