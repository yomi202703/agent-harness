"""Which trial findings block: a passage inside the difference (Terms), by sentences."""
import json, re, difflib
from pathlib import Path
T = Path(__file__).resolve().parent
E = Path("_dev/explore")
PREV = {"now": E / "formal-spec-before-review18.md", "r18": E / "formal-spec-before-review17.md",
        "r10": E / "formal-spec-before-review9.md"}


def words(t): return [(m[0], t.count("\n", 0, m.start()) + 1) for m in re.finditer(r"\S+", t)]


def sents(t):
    u, k = [], 0
    for l in t.splitlines():
        if not l.strip() or re.match(r"\s*(- |\d+\. |\||#|>)", l): k += 1
        for w in l.split():
            u.append(k)
            if re.search(r"[.:;]$", w) and not re.match(r"\d+\.$", w): k += 1
    return u


for label, prev in PREV.items():
    if not (T / f"out/{label}.json").exists(): print(label, "not done"); continue
    B = (T / f"out/{label}/spec.md").read_text(); A = prev.read_text()
    wa, wb = [w for w, _ in words(A)], words(B); b = [w for w, _ in wb]; ch = set()
    for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, b, autojunk=False).get_opcodes():
        if t != "equal": ch |= set(range(j1, j2)) if j2 > j1 else {j1 - 1, j1}
    us = sents(B); gs = {us[i] for i in ch if i < len(us)}; s = " ".join(b)
    n = first = 0; fs = json.loads((T / f"out/{label}.json").read_text())["findings"]
    for i, f in enumerate(fs, 1):
        ins = []
        for p in f["passages"]:
            t = p["text"].split()
            at = [s.count(" ", 0, m.start()) for m in re.finditer(re.escape(" ".join(t)), s)]
            j = min(at, key=lambda k: abs(wb[k][1] - p["line"]))
            ins.append(any(us[x] in gs for x in range(j, j + len(t))))
        n += any(ins); first += ins[0]; print("  ", label, i, f["label"], ins)
    print(f"{label}: {len(fs)} findings, {n} block by any passage, {first} by the first passage; "
          f"difference {len(gs)} of {len(set(us))} sentences")
