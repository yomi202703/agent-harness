# _dev/plan/doc-ops-skill.md が呼ぶ検査。計画本文から一字も変えずに写した。
# 走らせ方: cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase3.py
# 緑は exit 0 と stdout に Phase 3 の label 列。赤は exit 1 で、stderr が落ちた検査を名指す。

import hashlib, pathlib, re, subprocess, sys
ok, bad, reg = [], [], []

def label(name):
    def wrap(fn):
        reg.append(name)
        try: msgs = fn() or []
        except Exception as exc: msgs = [f"{type(exc).__name__}: {exc}"]
        (bad.extend(f"{name}: {m}" for m in msgs)) if msgs else ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
WANT = ['TRIGGER-EXACT', 'NO-ROLE-NAMES', 'NO-RIKA-MENTION',
        'GLOBAL-SHAPE-OK', 'RENDER-OK', 'BUDGET-OK',
        'RENDER-TESTS-OK']

G = pathlib.Path("harness/global/CLAUDE.md")
TRIGGER = ("- When a decision has been reached, read the doc-ops skill and record it there. "
           "It holds the roles, the ledger forms, and the state layer.")

@label("TRIGGER-EXACT")
def _():
    # 逐語1行。shell の grep は使わない ── pattern が `-` で始まると option として読まれ、
    # この環境の grep(ugrep 7.8.4)は `invalid option` を返して exit 2 になる(実測)。
    return [] if TRIGGER in G.read_text(encoding="utf-8").splitlines() else \
           ["the trigger line is not in harness/global/CLAUDE.md verbatim"]

@label("NO-ROLE-NAMES")
def _():
    # 役名は大小を問わず数える。引き金1行だけは、単数形 `a decision has been reached` で
    # 役名 `decisions` を含まないので、行ごと除いてから数えてよい(TRIGGER-EXACT が逐語を保証する)。
    pat = re.compile(r"\bTODO\b|\bSTATUS\b|\bdecisions\b|\barchive\b|\bknowledge\b|\brulings\b"
                     r"|\bFour roles\b|\bMust-read\b", re.I)
    out = []
    for i, line in enumerate(G.read_text(encoding="utf-8").splitlines(), 1):
        if line == TRIGGER: continue
        if pat.search(line):
            out.append(f"{i}: {line.strip()[:120]}")
    return out

@label("NO-RIKA-MENTION")
def _():
    # `.` を escape しない `rika.chan` は `rikaXchan` にも当たる。区切りは `-` か空白だけ。
    pat = re.compile(r"rika[-\s]?chan", re.I)
    return [f"{i}: {l.strip()[:120]}"
            for i, l in enumerate(G.read_text(encoding="utf-8").splitlines(), 1) if pat.search(l)]

@label("GLOBAL-SHAPE-OK")
def _():
    # 見出しと bullet を「数える」のはやめる ── 数が合ったまま節の中に散文を
    # 足せば通ってしまい、done_criteria の「language 規則と引き金1行だけ」を
    # 見ていない。file 全体を組み立て直して1 byte 照合する。
    import difflib
    base = {}
    for line in pathlib.Path("_dev/plan/doc-ops-skill.baseline.txt").read_text().splitlines():
        q = line.split()
        if len(q) == 3 and q[0] == "bytes": base["bytes"] = q[2]
        if len(q) == 2: base[q[0]] = q[1]
    out = [f"baseline has no {k} row" for k in ("langpolicy", "globalhead", "bytes") if k not in base]
    if out: return out
    lines = G.read_text(encoding="utf-8").splitlines(keepends=True)
    s = next((i for i, l in enumerate(lines) if l.startswith("## Language policy")), None)
    if s is None: return ["harness/global/CLAUDE.md has no '## Language policy' heading"]
    e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    head, lp = "".join(lines[:s]), "".join(lines[s:e])
    if hashlib.sha256(head.encode()).hexdigest() != base["globalhead"]:
        out.append("what stands above '## Language policy' changed; this phase must not touch it")
    if hashlib.sha256(lp.encode()).hexdigest() != base["langpolicy"]:
        out.append("the Language policy section changed; this phase must not touch it")
    want = head + lp + "## Documentation governance\n\n" + TRIGGER + "\n"
    got = "".join(lines)
    if got != want:
        d = "".join(difflib.unified_diff(want.splitlines(keepends=True),
                                         got.splitlines(keepends=True), "want", "got"))
        out.append("the file is not exactly head + Language policy + "
                   "'## Documentation governance' + blank + the trigger line:\n" + d[:2000])
    if G.stat().st_size >= int(base["bytes"]):
        out.append(f"did not shrink: {G.stat().st_size} vs {base['bytes']}")
    return out

def shell(name, cmd):
    @label(name)
    def _():
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return [] if r.returncode == 0 else [f"exited {r.returncode}\n{r.stdout[-1500:]}{r.stderr[-1500:]}"]

shell("RENDER-OK", "python3 scripts/render_harness.py --check")
shell("BUDGET-OK", "python3 -m unittest tests.test_context_budget")
shell("RENDER-TESTS-OK", "python3 -m unittest tests.test_render_harness")

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
