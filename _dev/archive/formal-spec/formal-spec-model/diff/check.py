import re, sys
def good(s):   # a faithful translation
    held = [r for r in s.values() if r != "none"]
    return len(held) == len(set(held))
def bad(s):    # the mistranslation from the example: "at most 2 lanes"
    return len(s) <= 2
rows = []
for line in open("table.txt"):
    pairs = dict(re.findall(r'(l\d) \|-> "(\w+)"', line))
    rows.append((pairs, line.strip().endswith("TRUE>>")))
for name, f in (("good", good), ("bad", bad)):
    diff = [p for p, v in rows if f(p) != v]
    print(name, "disagrees on", len(diff), "of", len(rows), "states", diff[:1])
