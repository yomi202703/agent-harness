# _dev/plan/doc-ops-skill.md が呼ぶ検査。計画本文の heredoc から一字も変えずに写して
# 始まり、以降は seats の指摘をここで直している ── 計画は決定を持ち、実装はここが持つ。
# 走らせ方: cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase0.py
# 緑は exit 0 と stdout に Phase 0 の label 列。赤は exit 1 で、stderr が落ちた検査を名指す。

import difflib, hashlib, os, pathlib, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checkset
ok, bad, reg = [], [], []

def label(name):
    """検査1つを登録する decorator。返り値が空なら緑、行が返れば赤。例外も赤。"""
    def wrap(fn):
        reg.append(name)
        try: msgs = fn() or []
        except Exception as exc: msgs = [f"{type(exc).__name__}: {exc}"]
        (bad.extend(f"{name}: {m}" for m in msgs)) if msgs else ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
# この計画の検査は3箇所で `tomllib` を読む(Phase 0 の RECORDS-OK、Phase 1 の
# REGISTRY-OK、Phase 4 の SKILLS-DELTA-DOC-OPS)。3.11 からの標準 library なので、
# 走り出す前に1度だけ確かめる ── 足りない python で走ると、3つの Phase が別々の
# 場所で ImportError を出し、原因が検査の中に埋もれる。各検査に迂回路を持たせる道は
# 取らない: block 末尾が `reg == WANT` で検査の顔ぶれを見るので、1つだけ外部 command に
# 替えることができない(実測: この機械の `python3` は 3.14.7 で、`tomllib` が在る)。
if sys.version_info < (3, 11):
    print("this plan's checks need python 3.11+ for tomllib; this interpreter is "
          f"{'.'.join(map(str, sys.version_info[:3]))}. Stop here and take it to the owner: "
          "three phases parse registry.toml with it, and no phase carries a way around it.",
          file=sys.stderr)
    sys.exit(1)

WANT = ['CLEAN', 'SELFTEST-1-OK', 'SELFTEST-2-OK',
        'CHECK-OK', 'BASELINE-OK', 'RECORDS-OK',
        'TODO-PLANTED']

BASE = "_dev/plan/doc-ops-skill.baseline.txt"
RECS = "_dev/plan/doc-ops-skill.baseline.records.txt"
TODO_LINE = "- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill."

def h(b): return hashlib.sha256(b).hexdigest()

def listing(*paths):
    args = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    if paths: args += ["--", *paths]
    out = subprocess.run(args, capture_output=True, check=True).stdout
    return sorted({x.decode() for x in out.split(b"\0") if x})

@label("CLEAN")
def _():
    # この Phase の Targets 以外に未 commit の変更が無いこと。
    allowed = {"_dev/plan/doc-ops-skill.baseline.txt",
               "_dev/plan/doc-ops-skill.baseline.records.txt",
               "_dev/plan/doc-ops-skill.md",
               "docs/TODO.md"}
    # 計画が呼ぶ検査 script は計画 file と同じ commit に入るので、同じ扱い。
    # prefix ではなく**顔ぶれ**で読む ── `checkset.CHECKS` が定義の1箇所で、
    # precondition.py も同じものを読む。prefix で許していた間は、検査を1本足した
    # 走行も1本消した走行もここを素通りした(seats round 55)。
    # --porcelain -z は path を NUL 区切りで出すので、空白や引用符を含む名前でも壊れない。
    # 各 record は "XY <path>"、rename だけ "XY <to>\0<from>"。
    raw = subprocess.run(["git", "status", "--porcelain", "-z"],
                         capture_output=True, check=True).stdout.split(b"\0")
    dirty, i = [], 0
    while i < len(raw):
        rec = raw[i].decode(); i += 1
        if not rec: continue
        xy, path = rec[:2], rec[3:]
        if "R" in xy or "C" in xy:
            if i < len(raw) and raw[i]:
                src = raw[i].decode(); i += 1
                if src not in allowed:
                    dirty.append(src)
        if path not in allowed:
            # 完全一致のみ。検査 script はここでは許さない ── 走行前から commit されて
            # いるので、汚れていれば判定そのものを走行中に書き換えたということ
            dirty.append(path)
    out = ["uncommitted outside this phase's targets: " + ", ".join(sorted(set(dirty)))] if dirty else []
    # この Phase が commit した検査が、そのまま以降の凍結の正本になる。顔ぶれが
    # 欠けていても、中身が弱められていても、正本になるのはそちらのほうで、以降
    # どの Phase もそれに気づけない ── 赤を消すために検査を書き換える道は、計画の
    # 散文を書き換える道と同じだけ塞いでおく(Global Constraints 1)。
    return out + checkset.set_errors(".") + checkset.head_errors(".")

def selftest(name, script):
    @label(name)
    def _():
        r = subprocess.run([sys.executable, script, "--self-test"], capture_output=True, text=True)
        return [] if r.returncode == 0 and r.stdout.strip() == "ok" else \
               [f"rc={r.returncode} stdout={r.stdout.strip()!r}"]

selftest("SELFTEST-1-OK", "skills/rika-chan/reference/check_six_roles.py")
selftest("SELFTEST-2-OK", "skills/rika-chan/reference/list_six_role_targets.py")

@label("CHECK-OK")
def _():
    # `scripts/check.py` が無ければ、それが束ねている4段をそのまま並べる。迂回路を散文の
    # 側だけに書くことはできない ── この block の末尾は `reg == WANT` で label の顔ぶれを
    # 見るので、`CHECK-OK` を別 command に差し替えれば他が全部緑でも exit 1 になる。だから
    # 迂回路はこの label の中に持つ。4段は `scripts/check.py:16-19` の逐語。
    STAGES = [[sys.executable, "scripts/render_harness.py", "--check"],
              [sys.executable, "scripts/skillctl.py", "validate", "--all"],
              [sys.executable, "scripts/check_decision_records.py"],
              [sys.executable, "-m", "unittest", "discover", "-s", "tests"]]
    runs = ([[sys.executable, "scripts/check.py"]]
            if pathlib.Path("scripts/check.py").is_file() else STAGES)
    out = []
    for cmd in runs:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            out.append(f"{' '.join(cmd[1:])} exited {r.returncode}\n"
                       f"{r.stdout[-2000:]}{r.stderr[-2000:]}")
    return out

@label("BASELINE-OK")
def _():
    # 桁数や型が合っているだけでは、基線が「測った値」である保証にならない。
    # 後続 Phase はこの file を正として1 byte 判定をするので、ここで13 key を全部引き直す。
    out = []
    rows = [r.split() for r in pathlib.Path(BASE).read_text().splitlines() if r.strip()]
    if len(rows) != 13:
        out.append(f"{len(rows)} rows, expected 13")
    want_sha = {"skills/rika-chan/reference/check_six_roles.py",
                "skills/rika-chan/reference/list_six_role_targets.py",
                "skills/rika-chan/reference/doc-sync.md",
                "harness/global/reference/doc-governance-detail.md"}
    sha_rows = [r for r in rows if r[0] == "sha256"]
    if {r[1] for r in sha_rows if len(r) == 3} != want_sha:
        out.append(f"sha256 paths {sorted(r[1] for r in sha_rows)} != {sorted(want_sha)}")
    for r in sha_rows:
        if len(r) != 3 or not re.fullmatch(r"[0-9a-f]{64}", r[2]):
            out.append(f"sha256 row is not 3 fields with a lowercase 64-hex digest: {r}"); continue
        live = h(pathlib.Path(r[1]).read_bytes())
        if live != r[2]:
            out.append(f"sha256 {r[1]}: baseline says {r[2]}, the file hashes to {live}")
    n = [r for r in rows if r[0] == "bytes"]
    if len(n) != 1 or len(n[0]) != 3 or n[0][1] != "harness/global/CLAUDE.md" or not n[0][2].isdigit():
        out.append(f"bad bytes row: {n}")
    elif int(n[0][2]) != pathlib.Path("harness/global/CLAUDE.md").stat().st_size:
        out.append("bytes row does not match the file's current size")

    two = {}
    for k in ("langpolicy", "globalhead", "reposhapebody", "todoline", "grokops", "herdrops", "units", "relations"):
        n = [r for r in rows if r[0] == k]
        if len(n) != 1 or len(n[0]) != 2:
            out.append(f"expected exactly one 2-field row for {k}, got {n}")
        else:
            two[k] = n[0][1]

    # 上の「基線を書く」block と同じ式で引き直す。1つでも違えば、書いた値が測った値ではない。
    g = pathlib.Path("harness/global/CLAUDE.md").read_text(encoding="utf-8").splitlines(keepends=True)
    s = next((i for i, l in enumerate(g) if l.startswith("## Language policy")), None)
    e = next((i for i in range(s + 1, len(g)) if g[i].startswith("## ")), None) if s is not None else None
    if s is None or e is None:
        out.append("harness/global/CLAUDE.md has no '## Language policy' section followed by another '## ' heading")
    else:
        if two.get("langpolicy") != h("".join(g[s:e]).encode()):
            out.append("langpolicy does not match the Language policy section as it stands now")
        if two.get("globalhead") != h("".join(g[:s]).encode()):
            out.append("globalhead does not match what stands above '## Language policy' as it is now")

    rs = "".join(pathlib.Path("skills/rika-chan/reference/repo-shape.md")
                 .read_text(encoding="utf-8").splitlines(keepends=True)[:88])
    for a, b in (("The four-role governance docs, README orientation, and secret discipline",
                  "The README orientation and secret discipline"),
                 ("- repo-docs: owns four-role governance, README/orientation content, and secret discipline.",
                  "- repo-docs: owns README/orientation content and secret discipline.")):
        if rs.count(a) != 1:
            out.append(f"repo-shape.md lines 1-88 contain {rs.count(a)} occurrences of {a[:50]!r}, expected 1")
        rs = rs.replace(a, b)
    if "four-role" in rs:
        out.append("repo-shape.md lines 1-88 still contain 'four-role' after the two planned replacements")
    if two.get("reposhapebody") != h(rs.encode()):
        out.append("reposhapebody does not match repo-shape.md lines 1-88 with the two planned replacements applied")

    if two.get("todoline") != h(TODO_LINE.encode()):
        out.append("todoline does not hash the line this plan names")

    def tree(d):
        acc = hashlib.sha256()
        for nm in listing(d):
            acc.update(nm.encode()); acc.update(b"\0")
            acc.update(pathlib.Path(nm).read_bytes()); acc.update(b"\0")
        return acc.hexdigest()
    for k, d in (("grokops", "skills/grok-ops"), ("herdrops", "skills/herdr-ops")):
        if two.get(k) != tree(d):
            out.append(f"{k} does not match {d} as it stands now")

    if two.get("units") != str(len(list(pathlib.Path("docs/decisions/units").glob("*.md")))):
        out.append("units is not the current count of docs/decisions/units/*.md")
    if two.get("relations") != str(len(list(pathlib.Path("docs/decisions/relations").glob("r-*.md")))):
        out.append("relations is not the current count of docs/decisions/relations/r-*.md")
    return out

@label("RECORDS-OK")
def _():
    import tomllib
    rec = pathlib.Path(RECS).read_text().splitlines()
    live = sorted(["units/" + q.name for q in pathlib.Path("docs/decisions/units").iterdir()]
                + ["relations/" + q.name for q in pathlib.Path("docs/decisions/relations").iterdir()]
                + ["skills/" + k for k in tomllib.loads(
                      pathlib.Path("registry.toml").read_text(encoding="utf-8"))["skills"]])
    out = []
    # 3種の prefix がそれぞれ1行以上あること(Acceptance)。数えるのは基線 file の側。
    pref = {"units/": 0, "relations/": 0, "skills/": 0}
    for l in rec:
        for k in pref:
            if l.startswith(k): pref[k] += 1; break
        else:
            out.append(f"records.txt has a row with none of the three prefixes: {l!r}")
    for k, c in pref.items():
        if c == 0: out.append(f"records.txt has no {k} row")
    if rec != live:
        only_file = [x for x in rec if x not in live]
        only_live = [x for x in live if x not in rec]
        out.append("baseline.records.txt is not the current listing"
                   + (f"; in the file but not live: {only_file[:5]}" if only_file else "")
                   + (f"; live but not in the file: {only_live[:5]}" if only_live else "")
                   + ("; same members, wrong order (it must be LC_ALL=C sorted)"
                      if not only_file and not only_live else ""))
    if "skills/doc-ops" in rec:
        out.append("baseline.records.txt already lists skills/doc-ops, so this is not a pre-work baseline")
    return out

@label("TODO-PLANTED")
def _():
    out = []
    # この file の見出しは `# Active` / `# Deferred` の単一 `#`(実測)。`## ` で探すと節が見つからない。
    text = pathlib.Path("docs/TODO.md").read_text(encoding="utf-8")
    todo = text.splitlines()
    a = next((i for i, l in enumerate(todo) if l.strip().lower() == "# active"), None)
    if a is None:
        return ["docs/TODO.md has no '# Active' heading, so 'in the Active section' cannot be judged"]
    b = next((i for i in range(a + 1, len(todo)) if todo[i].startswith("# ")), len(todo))
    if TODO_LINE not in todo[a:b]:
        where = "elsewhere in the file" if TODO_LINE in todo else "not in the file at all"
        out.append(f"the TODO line is {where}, not in the Active section (lines {a+1}..{b})")
    # 行が在ることだけでは足りない ── `CLEAN` は `docs/TODO.md` を丸ごと除外しているので、
    # 同じ commit で別の行を消しても、この Phase では誰も見ていない。手順は「1行足すだけ」
    # なので、HEAD からの差が**この1行の挿入ちょうど**であることまで見る。行末も込みで
    # 比べる(`keepends=True`)── 末尾の改行を落とす書き換えは、それが無いと diff に出ない。
    r = subprocess.run(["git", "show", "HEAD:docs/TODO.md"], capture_output=True, text=True)
    if r.returncode:
        out.append("docs/TODO.md is not readable at HEAD, so 'one line added, nothing else "
                   "touched' cannot be judged")
        return out
    was, now = r.stdout.splitlines(keepends=True), text.splitlines(keepends=True)
    ops = [o for o in difflib.SequenceMatcher(None, was, now).get_opcodes() if o[0] != "equal"]
    added = [l.rstrip("\n") for o in ops for l in now[o[3]:o[4]]]
    if any(o[0] != "insert" for o in ops):
        out.append("docs/TODO.md has lines that were changed or deleted since HEAD, not only "
                   f"added to; the line diff is {ops}")
    elif added != [TODO_LINE]:
        out.append(f"docs/TODO.md gained {added[:4]} since HEAD, expected exactly one added line, "
                   "this plan's TODO line")
    return out

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
