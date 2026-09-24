# _dev/plan/doc-ops-skill.md が呼ぶ検査。計画本文から一字も変えずに写した。
# 走らせ方: cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase2.py
# 緑は exit 0 と stdout に Phase 2 の label 列。赤は exit 1 で、stderr が落ちた検査を名指す。

import difflib, hashlib, pathlib, re, subprocess, sys

def zsplit(out):
    """NUL 区切りの git 出力を path の list にする。`.split()` で割ると、空白を含む
    path が複数の在りもしない path に化ける ── git は空白を含む path を quote しない
    ので、空白でも行でも割れない(実測: この repo に空白入りの tracked path が2本在り、
    `'dir/file name.md'.split()` は `['dir/file', 'name.md']` を返す)。呼ぶ側は
    `git` に `-z` を渡すこと。"""
    return [q for q in out.split("\0") if q]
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
WANT = ['RIKA-CLEAN', 'REPOSHAPE-EXACT', 'STEPS-RENUMBERED',
        'CODE-UNCHANGED', 'NO-COLLATERAL', 'VALIDATE-OK',
        'TESTS-OK']

@label("RIKA-CLEAN")
def _():
    # 語彙は Global Constraints が数え上げたものと同じ。変えたのは当たり方だけ ──
    # 大小を問わず(`SIX-ROLE`)、区切りは1つ以上の `-` か空白(`Six Role`、`six  role`)。
    # `.` を escape しない `[Ss]ix.role` は `sixXrole` にも当たっていた(実測)。
    # `governance` を挟む形(`four governance roles`)はここでは拾わない ── それは
    # tree の形と owner 裁定の語彙で、frame が rika-chan に残すと決めた側(下の境界の節)。
    pat = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                     r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
    # 名指しの除外は行番号ではなく逐語(行番号はこの Phase の編集で動く)。
    # owner 自身が書いた裁定行。文言を書き換えるのは owner の言葉を書き換えること。
    RUL = "skills/rika-chan/reference/repo-rulings.md"
    allow = [
        (RUL, "Renaming the four-role directories to `docs/` is explicitly refused by this repository."),
    ]
    out = []
    # 裁定行がもう1行出てきたときの道。計画 file は走行中に書き換えられないので、例外は
    # 観測 file の1行で足す ── 足した事実が必ず file に残る。足せるのは repo-rulings.md
    # の行だけで、しかも下で HEAD の行と逐語照合されるので、任意の行は通らない。
    obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    added_rulings = []
    for mo in re.finditer(r"(?m)^phase 2: owner ruling kept at (.+?) :: (.+)$",
                          obsp.read_text(encoding="utf-8") if obsp.is_file() else ""):
        if mo.group(1) != RUL:
            out.append(f"observed.md keeps an owner ruling at {mo.group(1)}; only {RUL} may carry one")
        else:
            added_rulings.append(mo.group(2).strip())
    # 足せるのは **1行だけ**。計画は「裁定行が**もう1行**出てきた場合に限り、4つ目の除外を
    # 足せる」と書いている(Acceptance も除外を3つと数えている)。何行でも足せる形にすると、
    # `repo-rulings.md` に6役語彙を持つ行が何行も在る repo では、その全部を除外へ回せる
    # ── 逐語照合は「その文言が HEAD に在る」ことしか言わないので、行数の歯止めにならない。
    if len(added_rulings) > 1:
        out.append(f"observed.md adds {len(added_rulings)} owner-ruling exclusions, but this plan "
                   "counts three exclusions and allows exactly one more: "
                   f"{[x[:60] for x in added_rulings[:3]]}. Two or more is a situation the plan "
                   "did not count -- stop and take it to the owner instead of widening the "
                   "exclusion list during the run")
    else:
        allow += [(RUL, x) for x in added_rulings]
    # 許すのは文言だが、その文言が載っている**行が HEAD のまま**であることまで見る。
    # 部分文字列で許すだけだと、同じ行の残り(`Do not propose it.`)を消しても緑になり、
    # Acceptance の「owner の行を逐語で残す」が誰にも検査されない。
    head_lines = {}
    for ap in {a[0] for a in allow}:
        rh = subprocess.run(["git", "show", f"HEAD:{ap}"], capture_output=True, text=True)
        head_lines[ap] = None if rh.returncode else set(rh.stdout.splitlines())
        if head_lines[ap] is None:
            out.append(f"{ap} is not readable at HEAD, so its owner-authored lines cannot be held fixed")
    seen = set()
    for q in sorted(pathlib.Path("skills/rika-chan").rglob("*")):
        if not q.is_file(): continue
        s = q.as_posix()
        if "/__pycache__/" in s or s.startswith("skills/rika-chan/_dev/"): continue
        # 拡張子で絞らない ── Acceptance は「生きた面に残さない」と言っている。
        # 実測: この面には `.yaml` も在る(`skills/rika-chan/agents/openai.yaml`)。
        # binary は下の decode で落ちる。
        try: text = q.read_text(encoding="utf-8")
        except UnicodeDecodeError: continue
        for i, line in enumerate(text.splitlines(), 1):
            if not pat.search(line): continue
            rest = line
            for a in allow:
                if a[0] == s and a[1] in rest:
                    seen.add(a)
                    hl = head_lines.get(a[0])
                    if hl is not None and line not in hl:
                        out.append(f"{s}:{i}: the allow-listed owner ruling sits on a line that is "
                                   f"not HEAD's line verbatim: {line.strip()[:120]}")
                    # 許すのは「その文言」であって「その行」ではない。許した部分を取り除いた
                    # 残りをもう一度かける ── 同じ行に禁止語を書き足す抜け道を塞ぐ。
                    rest = rest.replace(a[1], "")
            if pat.search(rest):
                out.append(f"{s}:{i}: {line.strip()[:120]}")
    for a in allow:
        if a not in seen:
            out.append(f"allow-listed line no longer present, so the exception is stale: {a[0]} :: {a[1][:60]}")
    return out

@label("REPOSHAPE-EXACT")
def _():
    want = None
    for line in pathlib.Path("_dev/plan/doc-ops-skill.baseline.txt").read_text().splitlines():
        q = line.split()
        if len(q) == 2 and q[0] == "reposhapebody": want = q[1]
    if want is None: return ["baseline has no reposhapebody row"]
    got = hashlib.sha256(pathlib.Path("skills/rika-chan/reference/repo-shape.md").read_bytes()).hexdigest()
    return [] if got == want else [f"repo-shape.md {got} != baseline {want}"]

@label("STEPS-RENUMBERED")
def _():
    # 番号を数えるのは**走行 step の節**だけ。file 全体を走査すると、別の節に番号付きの
    # 箇条が1つ在るだけで、正しく振り直した走行列が赤になる ── 節の外の番号はこの
    # Phase の持ち分ではない。節は `## 走行` の行から次の `## ` の行まで。
    text = pathlib.Path("skills/rika-chan/SKILL.md").read_text(encoding="utf-8")
    # 見出し行の残りを `.*` で取ると、`re.S` が効いているので改行まで飲み、節が
    # 空になる(実測: 走行列が `[]` になった)。行末までは `[^\n]*` で止める。
    sec = re.search(r"(?m)^## 走行[^\n]*\n(.*?)(?=^## |\Z)", text, re.S)
    if sec is None:
        return ["skills/rika-chan/SKILL.md has no '## 走行' heading, so the run steps cannot "
                "be located (this Phase renumbers that section and nothing else)"]
    steps = [m.group(1) for m in re.finditer(r'(?m)^(\d+(?:\.\d+)?)\. ', sec.group(1))]
    want = ["0", "0.5", "1", "2", "3", "4", "5", "6", "7", "8"]
    return [] if steps == want else [f"steps {steps} != {want}"]

@label("CODE-UNCHANGED")
def _():
    # Global Constraints は「動作するコードは変えない、comment と docstring の1行書き換えだけ」
    # と言っている。語彙走査と test ではそれを見ていない ── test が通る code 変更は通る。
    # comment は AST に載らないので、docstring を落とした AST を before/after で比べれば、
    # 「comment と docstring しか変わっていない」がそのまま判定になる。**何に**書き換えた
    # かはこの検査からは見えない ── そちらは NO-COLLATERAL が FRAG の逐語で固定する。
    # 二重に見えるが向きが逆で、ここは code、あちらは散文を押さえている。
    import ast

    def skeleton(src, where):
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                b = node.body
                if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) \
                   and isinstance(b[0].value.value, str):
                    node.body = b[1:] or [ast.Pass()]
        return ast.dump(ast.fix_missing_locations(tree))

    out = []
    for q in ("skills/rika-chan/reference/detector_rules.py",
              "skills/rika-chan/reference/fleet_survey.py",
              "skills/rika-chan/reference/shape_gate.py"):
        r = subprocess.run(["git", "show", f"HEAD:{q}"], capture_output=True, text=True)
        if r.returncode:
            out.append(f"{q}: cannot read it at HEAD ({r.stderr.strip()[:120]})"); continue
        try:
            was = skeleton(r.stdout, q)
            now = skeleton(pathlib.Path(q).read_text(encoding="utf-8"), q)
        except SyntaxError as exc:
            out.append(f"{q}: does not parse ({exc})"); continue
        if was != now:
            out.append(f"{q}: the code changed, not only comments and docstrings "
                       "(the docstring-stripped AST differs from HEAD)")
    return out

# この Phase が触る file の、逐語で名指した置換。(path, old, new, 件数)
# 下の NO-COLLATERAL だけが読む。件数はすべて1で、実測したのは **Phase 0 の
# precondition が commit させる作業 tree** ── `NO-COLLATERAL` はそれを `HEAD:` から
# 読むので、両者が同じであることは `PRECONDITION-CLEAN` が保証している。
# (計画を書いた時点では `repo-docs.md` が未追跡で、`SKILL.md` の2行も未 commit だった
#  ── どれも owner が先に commit する側。`git show HEAD:` で測ると 0 件に見える。)
R = "skills/rika-chan/reference/"
SK = "skills/rika-chan/SKILL.md"
FRAG = [
    (R + "supersession.md",
     "Four-role ledger currency (STATUS/TODO/decisions staleness) is the doc-sync pass, "
     "run just before this one; do not re-author ledgers here.",
     "Ledger currency is the doc-ops skill's pass, not this one; do not re-author ledgers here.", 1),
    (R + "supersession.md", "two masks from doc-sync still hold here:",
     "two masks from that pass still hold here:", 1),
    (R + "supersession.md", "Four-role ledgers (STATUS/TODO) stay doc-sync's.",
     "Ledgers stay the doc-ops skill's.", 1),
    (R + "verification.md",
     "The writing that invites the wrong resolution is a real finding for doc-sync; the absence is not.",
     "The writing that invites the wrong resolution is a real finding; the absence is not.", 1),
    (R + "detectors.md", "doc-sync の準拠判定と skill-shape の ship gate が両方ここを参照する",
     "記録パスの判定と skill-shape の ship gate が両方ここを参照する", 1),
    (R + "detectors.md", "doc-sync's compliance verdict and skill-shape's ship gate both apply this list",
     "The records pass's compliance verdict and skill-shape's ship gate both apply this list", 1),
    (R + "detectors.md", "four-role docs", "governance docs", 1),
    (R + "detect.sh", "doc-sync の準拠判定 / skill-shape の ship gate が",
     "記録パスの判定 / skill-shape の ship gate が", 1),
    (R + "repo-docs.md",
     "Two responsibilities, both method-not-boilerplate: (1) maintain working-doc governance, "
     "(2) maintain orientation and secret discipline.",
     "One responsibility, method-not-boilerplate: maintain orientation and secret discipline.", 1),
    (R + "repo-docs.md", "## 2. Orientation map + .gitignore", "## Orientation map + .gitignore", 1),
    (R + "repo-docs.md", "repo の四役 doc・", "", 1),
    (SK, "Six-role detection already ran: a blocked 0.5 still returns those lines. "
         "Six-role exit 1 or 2 is BLOCKED for the whole run and does not name DONE.", "", 1),
    (SK, "Six-role detection is the exception: exit 1 or 2 is BLOCKED for the whole run.", "", 1),
    (SK, "repo-docs パス(reference/repo-docs.md): 四役 doc・README/orientation map を整備する。",
         "repo-docs パス(reference/repo-docs.md): README/orientation map を整備する。", 1),
    (SK, "中心=掃除3パスと doc-sync が読む対象", "中心=掃除3パスが読む対象", 1),
    (SK, "(後発 doc-sync が先発の台帳を上書きして項目を落とす)",
         "(後発の走行が先発の記録を上書きして項目を落とす)", 1),
    (SK, "検索半径=参照追従の grep と四役台帳の照合が見る範囲",
         "検索半径=参照追従の grep が見る範囲", 1),
    (SK, "README と四役 doc・build/依存", "README・build/依存", 1),
    # .py の3 file。RIKA-CLEAN の語彙走査はここを「消せ」としか言わず、CODE-UNCHANGED は
    # comment と docstring を**落としてから**比べるので、この3 file の comment は何をどう
    # 書き換えても誰も見ていなかった。他の散文 file と同じく逐語で固定する。
    (R + "detector_rules.py", "# deliberate audit (`detect.sh`, a doc-sync pass) still runs it.",
     "# deliberate audit (`detect.sh`, a records pass) still runs it.", 1),
    (R + "fleet_survey.py", "The one directory holding the four roles, whose name is the repo's own.",
     "The one directory holding the governance records, whose name is the repo's own.", 1),
    (R + "shape_gate.py", "ordinary orientation docs, the four-role ledgers, and",
     "ordinary orientation docs, the governance ledgers, and", 1),
    # `check_repo` の docstring は段落ごと。末尾の行き先だけを替えると6役の列挙が
    # 残り、outcome が言う「rika-chan に6役の記述を残さない」が果たされない
    # (`RIKA-CLEAN` の語彙は `governance` を挟む形を拾わないので、そこも素通りする)。
    (R + "shape_gate.py",
     "    The six governance roles (TODO / STATUS / decisions / archive / knowledge /\n"
     "    rulings) belong to check_six_roles.py. Restating one of their rules here\n"
     "    would put the same rule in two places, which is the drift this pass exists\n"
     "    to catch.\n",
     "    The governance-record rules belong to the doc-ops skill. Restating one of\n"
     "    them here would put the same rule in two places, which is the drift this\n"
     "    pass exists to catch.\n", 1),
]

@label("NO-COLLATERAL")
def _():
    # RIKA-CLEAN は「6役の語が消えたか」しか見ない。6役と無関係な規則をこの Phase で
    # 書き直しても、その検査は緑のまま通る ── out_of_scope は「置き場所を動かすだけ」。
    # なので、書き換わった file が **HEAD にこの計画が名指した編集を当てたもの**で
    # あることを直接見る。repo-shape.md だけは REPOSHAPE-EXACT が sha256 で固定して
    # いるのでここでは扱わない。3つの .py はここで扱う ── CODE-UNCHANGED は comment と
    # docstring を落としてから比べるので、まさにこの Phase が書き換える面を見ていない。
    out = []

    def head(path):
        r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        return None if r.returncode else r.stdout

    def apply(path, want):
        for q, old, new, n in FRAG:
            if q != path: continue
            if want.count(old) != n:
                out.append(f"{path} at HEAD: {want.count(old)} occurrences of {old[:50]!r}, "
                           f"this plan says {n}")
            want = want.replace(old, new)
        return want

    def same(path, want):
        got = pathlib.Path(path).read_text(encoding="utf-8")
        if got == want: return
        k = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
        out.append(f"{path} is not HEAD with exactly the named edits applied "
                   f"(first difference at byte {k}: got {got[k:k+60]!r} want {want[k:k+60]!r})")

    # 1. 置換しか入らない file は byte 単位で固定できる(.py の3 file もここ ──
    #    この Phase の編集は comment と docstring の置換だけなので同じ形で固定できる)。
    for path in (R + "supersession.md", R + "verification.md", R + "detectors.md", R + "detect.sh",
                 R + "detector_rules.py", R + "fleet_survey.py", R + "shape_gate.py"):
        was = head(path)
        if was is None: out.append(f"{path}: not readable at HEAD"); continue
        same(path, apply(path, was))

    # 2. repo-docs.md は節が1つ落ちる。範囲は行番号ではなく見出しから導く。
    path = R + "repo-docs.md"
    was = head(path)
    if was is None:
        out.append(f"{path}: not readable at HEAD")
    else:
        wl = was.splitlines(True)
        a = [i for i, l in enumerate(wl) if l.startswith("## 1. Working-doc governance:")]
        b = [i for i, l in enumerate(wl) if l.startswith("## 2. Orientation map")]
        if len(a) != 1 or len(b) != 1 or a[0] >= b[0]:
            out.append(f"{path} at HEAD: expected one '## 1. Working-doc governance:' line above "
                       f"one '## 2. Orientation map' line, found {len(a)} and {len(b)}")
        else:
            same(path, apply(path, "".join(wl[:a[0]] + wl[b[0]:])))

    # 2b. 表にも `phase 2: added` にも無い file が、この面で動いていないこと。表の path を
    #     回るだけでは、回復手順で足した file が**そのあと何をされても**緑になる ── 消しても、
    #     丸ごと書き換えても、表に無いので誰も読まない。
    obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    obst = obsp.read_text(encoding="utf-8") if obsp.is_file() else ""
    # label は綴りまで当てる。`RIKA-CLEAN` はこの Phase の「When it does not work」が
    # 名指した唯一の見つけ方で、`(found by ANYTHING)` を免除として読んではいけない。
    # path も範囲で閉じる: `RIKA-CLEAN` が走査するのは `skills/rika-chan/` だけなので、
    # その外を名指した行は「`RIKA-CLEAN` が出した」と書いてあること自体が偽 ── この
    # Phase の Targets も Acceptance も rika-chan の面しか持たない。
    extra = {m.group(1) for m in re.finditer(
        r"(?m)^phase 2: added (.+) \(found by RIKA-CLEAN\)$", obst)
        if m.group(1).startswith("skills/rika-chan/")}
    known = {q for q, *_ in FRAG} | {SK, R + "repo-shape.md"} | extra
    moved = set(zsplit(subprocess.run(
        ["git", "diff", "-z", "--name-only", "HEAD", "--", "skills/rika-chan"],
        capture_output=True, text=True).stdout))
    moved |= set(zsplit(subprocess.run(
        ["git", "ls-files", "-z", "--others", "--exclude-standard",
         "--", "skills/rika-chan"],
        capture_output=True, text=True).stdout))
    stray = sorted(q for q in moved
                   if q not in known and not q.startswith("skills/rika-chan/_dev/"))
    if stray:
        out.append(f"files under skills/rika-chan changed that this plan does not name: {stray}. "
                   "If RIKA-CLEAN found one, write \"phase 2: added <path> (found by RIKA-CLEAN)\" "
                   "as its own line in _dev/plan/doc-ops-skill.observed.md and commit it with the file")
    V2 = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                    r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
    for q in sorted(extra):
        if not pathlib.Path(q).is_file():
            out.append(f"observed.md says {q} was edited under this phase's recovery path, but the "
                       "file is not there now -- that path removes the six-role passage, not the file")
            continue
        # 在るだけでは足りない。回復手順が許すのは「6役の語を持つ行を直す」ことなので、
        # HEAD 側で語を持たなかった行が動いていたら、それはこの Phase の持ち分を越えている。
        was = head(q)
        if was is None:
            out.append(f"{q}: not readable at HEAD. Phase 0 の `PRECONDITION-CLEAN` が通って "
                       "いる以上、走行開始時に未追跡 file は1つも無かったので、この file は "
                       "走行中に生まれたものであって回復経路の対象ではない ── 計画の穴。"
                       "止めて owner に返す")
            continue
        wl2 = was.splitlines()
        ops2 = [o for o in difflib.SequenceMatcher(
            None, wl2, pathlib.Path(q).read_text(encoding="utf-8").splitlines()).get_opcodes()
            if o[0] != "equal"]
        untouched = [wl2[i] for o in ops2 for i in range(o[1], o[2]) if not V2.search(wl2[i])]
        if untouched:
            out.append(f"{q}: the recovery path may only rewrite lines that carry six-role "
                       "vocabulary, but these HEAD lines were changed or removed as well: "
                       f"{[l.strip()[:70] for l in untouched[:5]]}")
        # HEAD 側だけを見ても、語を持つ行を**別の指示に差し替える**のは止まらない
        # ── 新しい行が語を持たなければ `RIKA-CLEAN` も黙る。免除 commit と同じ手で、
        # 置換は observed.md に前後を逐語で書かせ、その対だけを許す。
        nl2 = pathlib.Path(q).read_text(encoding="utf-8").splitlines()
        recorded = {(a, b) for f, a, b in re.findall(
            r"(?m)^phase 2: (.+?) :: (.+) :: (.+)$", obst) if f == q}
        for o in ops2:
            if o[0] == "insert":
                out.append(f"{q}: the recovery path removes a six-role passage; it may not add "
                           f"lines, but it added {[l.strip()[:70] for l in nl2[o[3]:o[4]]][:3]}")
            elif o[0] == "replace":
                olds, news = wl2[o[1]:o[2]], nl2[o[3]:o[4]]
                if len(olds) != len(news):
                    out.append(f"{q}: a recovery rewrite turned {len(olds)} lines into "
                               f"{len(news)}; rewrite line for line so each one can be recorded")
                    continue
                for a, b in zip(olds, news):
                    # 記録の欄は `a.strip()` / `b.strip()` なので、記録は**本文**の
                    # 書き換えしか授権できない。両側を strip して当てるだけだと、
                    # 同じ本文を別の字下げで書き直した行まで「記録済み」になる ──
                    # markdown でも YAML でも字下げは意味(入れ子・code block)を
                    # 持つので、本文が同じでも別の文書になりうる。だから記録は
                    # 本文についてだけ効かせ、字下げは変えていないことを別に見る。
                    ind = lambda s: s[:len(s) - len(s.lstrip())]
                    if ind(a) != ind(b):
                        out.append(f"{q}: a recovery rewrite changed a line's indentation "
                                   f"({ind(a)!r} -> {ind(b)!r}); the record form only carries the "
                                   "stripped text, so it cannot authorise a re-indent. Keep the "
                                   "indentation and rewrite the text only")
                        continue
                    if (a.strip(), b.strip()) not in recorded:
                        out.append(f"{q}: this line was rewritten without a record. Write "
                                   f"\"phase 2: {q} :: {a.strip()} :: {b.strip()}\" as its own "
                                   "line in _dev/plan/doc-ops-skill.observed.md and commit it "
                                   "with the file")

    # 3. SKILL.md は行の削除と番号の繰り上げが入るので byte では固定しない。
    #    「今在る行は HEAD の行から、この計画が許した書き換えだけで導けるか」と
    #    「消えた行は6役の語を持つか」の2方向で見る。空白の詰め方は問わない。
    was = head(SK)
    if was is None:
        out.append(f"{SK}: not readable at HEAD")
    else:
        VOCAB = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                           r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
        STEP = re.compile(r"^(\d)\. ")
        subs = [(o, n) for q, o, n, _ in FRAG if q == SK]
        norm = lambda l: " ".join(l.split())

        def derived(l):
            """HEAD の1行から、この計画が許した書き換えだけで到達できる行(正規化済み)。"""
            acc = {l}
            for o, n in subs:
                acc |= {x.replace(o, n) for x in acc if o in x}
            for x in list(acc):
                m = STEP.match(x)
                if m and m.group(1) != "0":
                    acc.add(f"{int(m.group(1)) - 1}. " + x[3:])
            return {norm(x) for x in acc}

        wl = was.splitlines()
        gl = pathlib.Path(SK).read_text(encoding="utf-8").splitlines()
        allowed = set().union(*(derived(l) for l in wl)) if wl else set()
        nowset = {norm(l) for l in gl}
        added = [l for l in gl if l.strip() and norm(l) not in allowed]
        if added:
            out.append(f"{SK} carries lines that are neither a HEAD line, nor one of this plan's "
                       f"named substitutions, nor a step line renumbered down by one: {added[:5]}")
        stray = [l for l in wl if l.strip() and not (derived(l) & nowset) and not VOCAB.search(l)]
        if stray:
            out.append(f"{SK} lost lines that carry none of the six-role vocabulary, so removing "
                       f"them is not part of this move: {stray[:5]}")
        # 上の2つは `l.strip()` で空行を落としている ── 空行だけを足し引きすれば、どちらも
        # 素通りする(seats round 50、attacker 席)。markdown は空行で段落を切り list を
        # 終わらせるので、空行1本の挿入は「名指した編集だけ」という acceptance を破る
        # 見た目の変更である。HEAD で**隣り合う**2本の非空行が現物でも隣り合っているなら、
        # 間の空行の数は変わっていないはずである ── 節ごと消した箇所は隣り合わなくなるので、
        # 削除は赤を出さない。置換で文面が変わった行は `derived()` の形のどれかで当てる。
        def gaps(ls):
            """(非空行そのもの, その直後に続く空行の数) の列。"""
            rows, k = [], 0
            while k < len(ls):
                if not ls[k].strip():
                    k += 1
                    continue
                j, blanks = k + 1, 0
                while j < len(ls) and not ls[j].strip():
                    blanks += 1
                    j += 1
                rows.append((ls[k], blanks))
                k = j
            return rows
        hg, cg = gaps(wl), gaps(gl)
        spacing = []
        for hi in range(len(hg) - 1):
            araw, blanks = hg[hi]
            aset, bset = derived(araw), derived(hg[hi + 1][0])
            for ci in range(len(cg) - 1):
                if norm(cg[ci][0]) in aset and norm(cg[ci + 1][0]) in bset:
                    if cg[ci][1] != blanks:
                        spacing.append((araw.strip()[:60], blanks, cg[ci][1]))
                    break
        # 上の loop は**対**しか見ないので、最後の非空行の**あと**に続く空行は誰も
        # 数えていなかった(seats round 51、attacker 席。`['A','B']` と `['A','B','']`
        # を入れて空だった)。HEAD の最後の非空行が現物でも最後の非空行であるときに
        # 限り、そのあとの空行の数も引き比べる ── 末尾の節ごと消した走行では両者が
        # 一致しないので、削除は赤を出さない。
        if hg and cg and norm(cg[-1][0]) in derived(hg[-1][0]) and hg[-1][1] != cg[-1][1]:
            spacing.append((hg[-1][0].strip()[:60], hg[-1][1], cg[-1][1]))
        if spacing:
            out.append(f"{SK} changed the blank lines between lines that are still neighbours "
                       f"(line, blanks at HEAD, blanks now): {spacing[:3]}. markdown separates "
                       "paragraphs and ends lists on a blank line, so this is an edit the "
                       "acceptance does not name")
        # 上の2つは集合で見ている ── 集合は**並べ替え**と**重複**を見逃す。HEAD の段落を
        # 入れ替えても、HEAD の1行を2箇所に複製しても、どちらも緑で通ってしまう。
        # HEAD で1度しか現れない行だけを順に辿って見る(重複行はどの1本に対応するか
        # 決まらないので順番の証拠にならない。HEAD の重複は ``` と --- の2種だけ ── 実測)。
        cur = [norm(l) for l in gl if l.strip()]
        uniq = [l for l in wl if l.strip() and sum(1 for x in wl if norm(x) == norm(l)) == 1]
        i, misorder = 0, []
        for l in uniq:
            d = derived(l)
            cand = [k for k, v in enumerate(cur) if v in d]
            if not cand:
                continue                      # 消えた行 ── 直前の stray が見ている
            if len(cand) > 1:
                out.append(f"{SK}: the HEAD line {l.strip()[:80]!r} occurs once at HEAD but "
                           f"{len(cand)} times now, so a line was duplicated")
            elif cand[0] < i:
                misorder.append(l.strip()[:80])
            else:
                i = cand[0]
        if misorder:
            out.append(f"{SK}: lines that survive the move no longer appear in HEAD's order, so "
                       f"the file was reordered as well as cut: {misorder[:5]}")
    return out

def shell(name, cmd):
    @label(name)
    def _():
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return [] if r.returncode == 0 else [f"exited {r.returncode}\n{r.stdout[-1500:]}{r.stderr[-1500:]}"]

shell("VALIDATE-OK", "python3 scripts/skillctl.py validate rika-chan")
shell("TESTS-OK", "python3 -m unittest discover -s tests")

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
