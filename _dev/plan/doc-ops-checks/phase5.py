# _dev/plan/doc-ops-skill.md が呼ぶ検査。計画本文の heredoc から一字も変えずに写して
# 始まり、以降は seats の指摘をここで直している ── 計画は決定を持ち、実装はここが持つ。
# 走らせ方: cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase5.py
# 緑は exit 0 と stdout に Phase 5 の label 列。赤は exit 1 で、stderr が落ちた検査を名指す。

import ast, datetime, difflib, hashlib, json, os, pathlib, re, subprocess, sys

def zsplit(out):
    """NUL 区切りの git 出力を path の list にする。`.split()` で割ると、空白を含む
    path が複数の在りもしない path に化ける ── git は空白を含む path を quote しない
    ので、空白でも行でも割れない(実測: この repo に空白入りの tracked path が2本在り、
    `'dir/file name.md'.split()` は `['dir/file', 'name.md']` を返す)。呼ぶ側は
    `git` に `-z` を渡すこと。"""
    return [q for q in out.split("\0") if q]

def unit_written(path):
    """新 unit が**書かれた**時刻(UTC)。file の mtime は使わない ── checkout も rebase も
    作業 tree の mtime をその時刻に書き換えるので、走行中に別 session が branch を触れば、
    記録を手で書いてから doc-ops を通した順序が「通した後に書いた」に見える。id は
    `new_decision.py` が書込時の時計から作る**中身**で(`allocate()`: `f"{prefix}{stamp:%Y%m%d-%H%M%S}"`、
    `stamp` は `datetime.now()`)、file を動かしても checkout しても変わらない。
    同じ秒に別の record が在ると `allocate()` は空く秒まで最大120秒ぶん進めるので
    (`new_decision.py:72` の `MAX_STEPS = 120`、`:165` の `stamp = now + timedelta(seconds=step)`
    を実測)、この時刻は実際の書込より**遅れる**ことはあっても早まることはない。
    つまりこれは書込時刻そのものではなく**上限**で、下で使う向きのうち
    「marker がこれより60秒以上新しければ赤」は赤を出しにくくなる側の誤差だが、
    **「起動がこれより後なら赤」は逆に偽の緑を買う** ── 手で書いた record の id が
    最大119秒先に振られれば、書込のあとに通した起動がこの時刻より前に見える。
    幅は外から測れるので塞ぐ: 下の `write_window()` が、id の秒から1秒ずつ
    遡って**埋まっている秒が続く限り**下端を下げる(`allocate()` が跨げるのは
    埋まっている秒だけなので、最初に空いた秒より前からは来ない)。順序を決めるのは
    その下端で、下端と id の間に落ちた起動は緑にも赤にもせず、決められない帯として
    名指して返す。
    時計は local な naive 時刻なので、この機械の tz で aware にしてから UTC に直す。"""
    m = re.search(r"(\d{8})-(\d{6})$", pathlib.Path(path).stem)
    if not m:
        return None
    naive = datetime.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    return naive.astimezone(datetime.timezone.utc)

def write_window(path):
    """その unit が書かれ**えた**秒の幅を (最早, 最遅) で返す。両方 UTC。
    最遅は id が名乗る秒(`unit_written()`)。最早は、そこから1秒ずつ遡って
    **その秒の id を持つ record が同じ directory に実在する**あいだ下げた先 ──
    `allocate()` が前へ跨げるのは埋まっている秒だけで(`new_decision.py:164-166`
    の `for step in range(MAX_STEPS)` が `stamp` の id が空くまで進む)、最初に
    空いた秒に当たればそこで止まるので、その秒より前から来ることはない。
    衝突が無ければ(ふつうはこれ)最早 == 最遅で、幅は空になる。
    遡る上限は119回 ── `allocate()` の `step` は `range(MAX_STEPS)` の 0..119 で、
    step 0 は「ずらさない」なので、ずれの最大は 119 秒である。

    **この `taken` は判定時点の姿で、`allocate()` が見た姿ではない**(seats round 49、
    attacker 席)。record は append-only で(消えた record は同じ判定が別に赤にする)、
    走行中に別 session が前の秒へ record を足すことは在りうるから、`taken` は
    `allocate()` が見た集合の**上位集合**にしかならない。したがって遡る歩数は
    多すぎることは在っても少なすぎることは無く、**幅は広がる側にしか誤らない** ──
    広がれば「決められない」として transcript を読ませる手に落ちるだけで、
    偽の緑は買わない。狭める向きに直そうとしないこと: 判定時点から
    「この record は走行中に足されたので数えない」を決める術は無く、外した瞬間に
    幅は狭すぎる側へ倒れて偽の緑になる。実測(2026-09-24、この repo):
    unit 23件・relation 1件のうち、隣り合う秒を持つ組は0 ── 現に幅は常に空である。"""
    latest = unit_written(path)
    if latest is None:
        return None
    d = pathlib.Path(path).parent
    taken = set()
    for q in d.glob("*.md"):
        if q.name == pathlib.Path(path).name:
            continue
        mm = re.search(r"(\d{8})-(\d{6})$", q.stem)
        if mm:
            taken.add(mm.group(1) + mm.group(2))
    earliest = latest
    for _ in range(119):
        prev = earliest - datetime.timedelta(seconds=1)
        if prev.astimezone().strftime("%Y%m%d%H%M%S") not in taken:
            break
        earliest = prev
    return earliest, latest

def nonenglish(s):
    """英語でない**字**を返す。Language policy が英語と定める面の判定はこれ1本で行う。
    CJK だけを弾く検査だと、accent 付きの仏語も Cyrillic も英語として通る ──
    `feat(doc-ops): deplacer les regles` の e に accent を付けた形で実測済み。
    **決めないこと**: 「英語である」ことは決めない。上の例から accent を外した
    `feat(doc-ops): deplacer les regles` は ASCII の字母だけなので、この関数は空を返す。
    言語の判定は決定不能なので塞がない ── この repo で現に起きるのは日本語混入で、
    それはここで捕まる。Global Constraints の1つ目に同じ限界を書いてある。
    見るのは ASCII の外の**文字**で、`—` `…` `→` `·` のような約物は弾かない
    (実測: docs/decisions/ の33 file が非 ASCII 約物を持ち、そのうち字母まで持つのは
    日本語が残る旧 file だけ ── Language policy は forward-only なのでそれで正しい)。
    Latin 字母で書かれた非英語は機械では分けられない ── そこはこの検査の外。"""
    return sorted({c for c in s if ord(c) > 127 and c.isalpha()})

ok, bad, reg = [], [], []
state = {}

# 新 record は「六役に触れる語が在るか」ではなく、この問い**そのもの**で名指す。
# 部分文字列では、同じ語を含む別の決定まで拾う。
QUESTION = ("Where should the six governance roles live, now that rika-chan carries them "
            "and global CLAUDE.md defines them?")
# `choice` が持つべき**向き**。3つの名前が在るだけでは向きは決まらない ── 「global
# CLAUDE.md と rika-chan に残し、doc-ops は採らない」と書いた choice も同じ3語を含む。
# だから答えの側も逐語で固定し、下の検査が3句とも当たることを見る。
CHOICE_MUST = ("the six governance roles move to skills/doc-ops",
               "harness/global/CLAUDE.md keeps only the trigger line",
               "rika-chan keeps only the frontmatter hook")
# この session の marker と refusals.log の置き場。観測1〜3がここしか見ない。
STATE = pathlib.Path.home() / ".local" / "state" / "agent-harness" / "doc-ops"
RLOG = STATE / "refusals.log"
# gate script の file 名。同じ session でこれを手で叩いていれば、log の行は hook 由来と
# 見分けられない ── 観測2はその跡を transcript の引数に探す。
GATE_BASENAME = "doc_ops_gate.py"

def label(name):
    def wrap(fn):
        reg.append(name)
        try: msgs = fn() or []
        except Exception as exc: msgs = [f"{type(exc).__name__}: {exc}"]
        (bad.extend(f"{name}: {m}" for m in msgs)) if msgs else ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
WANT = ['SUBS-EXACT', 'NO-LIVE-OLD-PATH', 'DOCOPS-SELF-CONTAINED',
        'WALKER-STILL-OK', 'RIKA-CLEAN-FINAL', 'GLOBAL-SHAPE-FINAL',
        'SYMLINK-OK', 'LEDGER-GREW',
        'OBSERVED', 'COMMITS-OK', 'LEDGER-OK', 'FINAL-CHECK-OK']

OLD = "harness/global/reference/doc-governance-detail.md"
BASE = "_dev/plan/doc-ops-skill.baseline.txt"
RECS = "_dev/plan/doc-ops-skill.baseline.records.txt"
OBS = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
OBSTEXT = OBS.read_text(encoding="utf-8") if OBS.is_file() else ""

# git が見せる file。--cached --others --exclude-standard にするのは、追跡済みだけを歩くと
# まだ commit されていない実 file を見落とすため(実測: この作業木では
# `skills/rika-chan/reference/repo-docs.md` が未追跡で、`git ls-files` 単独では出なかった)。
def listing(*paths):
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                          "--", *paths] if paths else
                         ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, check=True).stdout
    return sorted({r.decode() for r in out.split(b"\0") if r})

OLDP = "harness/global/reference/doc-governance-detail.md"
NEWP = "skills/doc-ops/reference/doc-governance-detail.md"
DS = "skills/doc-ops/reference/doc-sync.md"
SR = "skills/doc-ops/reference/six-role-rules.md"
SC = "skills/doc-ops/reference/scaffold.md"
DG = "skills/doc-ops/reference/doc-governance-detail.md"
WK = "skills/doc-ops/reference/check_six_roles.py"

SUBS = [
    ("docs/decisions/README.md", OLDP, NEWP, 1),
    ("docs/decisions/relations/README.md", OLDP, NEWP, 1),
    ("scripts/check_decision_records.py", OLDP, NEWP, 1),
    ("skills/rika-chan/reference/runtime.md", OLDP, NEWP, 1),
    ("docs/STATUS.md", OLDP, NEWP, 1),

    (DS, "Loaded by rika-chan for the doc-sync pass, on the shared git scope from step 0.",
         "Loaded by doc-ops for the records pass, on the git scope the caller resolved.", 1),
    (DS, "Enacts the four-role governance defined in global CLAUDE.md,",
         "Enacts the governance defined in `reference/six-role-rules.md` and `reference/doc-governance-detail.md`,", 1),
    (DS, "repo-shape six-role detection (`check_six_roles.py`)",
         "the six-role walk (`reference/check_six_roles.py`)", 3),
    (DS, "`" + OLDP + "`", "`reference/doc-governance-detail.md`", 2),
    (DS, "## Compliance verdict (global CLAUDE.md 準拠判定)",
         "## Compliance verdict (準拠判定)", 1),
    (DS, "judge the four-role docs and the scope's output style against global CLAUDE.md",
         "judge the role docs and the scope's output style against `reference/six-role-rules.md`", 1),
    (DS, "reference/detectors.md", "skills/rika-chan/reference/detectors.md", 2),
    (DS, "sh detect.sh", "sh skills/rika-chan/reference/detect.sh", 1),

    (SR, "lives here, not in doc-sync and not in SKILL.md",
         "lives here, not in `doc-sync.md` and not in SKILL.md", 1),
    (SR, "A detection error or inability fails the rika-chan run (BLOCKED)",
         "A detection error or inability fails the calling run (BLOCKED)", 1),
    (SR, "The class list is `" + OLDP + "` section",
         "The class list is `reference/doc-governance-detail.md` section", 1),

    (SC, "## 1. Working-doc governance: scaffold the four roles (per global guidance; do not redefine them here)",
         "## Working-doc governance: scaffold the four roles (per `reference/doc-governance-detail.md`; do not redefine them here)", 1),
    (SC, "Do not duplicate the governance definitions that live in global CLAUDE.md: enact them.",
         "Do not duplicate the governance definitions that live in `reference/doc-governance-detail.md` and `reference/six-role-rules.md`: enact them.", 1),
    (SC, "global guidance and `" + OLDP + "`", "`reference/doc-governance-detail.md`", 1),

    (DG, "Detail of the walk: rika-chan six-role detection in `skills/rika-chan/reference/repo-shape.md` (Six-role detection) and `skills/rika-chan/reference/check_six_roles.py`.",
         "Detail of the walk: `reference/six-role-rules.md` and the walker `reference/check_six_roles.py`.", 1),

    (WK, '"""Six-role detection for the rika-chan repo-shape pass.',
         '"""Six-role detection for the doc-ops records pass.', 1),
]

@label("SUBS-EXACT")
def _():
    # 「表に載った置換**だけ**が起きた」ことを見る。out_of_scope「置き場所を動かすだけ」は
    # 語の不在だけでは担保できない ── 規則・閾値・手順・判定の文言を書き換えても、
    # 旧 path が消えてさえいれば `NO-LIVE-OLD-PATH` は緑になる。
    # HEAD(Phase 4 の commit)の姿に表を当て直した結果が、いまの作業木と 1 byte 違わないこと。
    out = []
    if OLDP != OLD:
        out.append(f"the table's OLDP ({OLDP}) is not the old path this phase erases ({OLD})")
    if (len(SUBS), sum(n for *_, n in SUBS), len({s[0] for s in SUBS})) != (21, 25, 10):
        out.append(f"the SUBS table is {len(SUBS)} entries / {sum(n for *_, n in SUBS)} replacements / "
                   f"{len({s[0] for s in SUBS})} files, but this plan fixes 21 / 25 / 10")
    # 手順1が写した file が、この block の表と一致すること(写し違いをここで止める)。
    copied = {}
    try:
        exec(pathlib.Path("_dev/plan/doc-ops-skill.subs.py").read_text(encoding="utf-8"), copied)
    except Exception as exc:
        out.append(f"_dev/plan/doc-ops-skill.subs.py does not load: {type(exc).__name__}: {exc}")
    else:
        if copied.get("SUBS") != SUBS:
            out.append("_dev/plan/doc-ops-skill.subs.py is not the same table as this block")
        if copied.get("OLDP") != OLDP:
            out.append(f"_dev/plan/doc-ops-skill.subs.py has OLDP={copied.get('OLDP')!r}, "
                       f"this block has {OLDP!r}")
    # 値だけを比べると、同じ表に加えて**実行される文**を書いた file が通る ── この file は
    # 上で `exec` される。手順1が言っているのは「`OLDP =` 行から `SUBS` の閉じ `]` までを
    # そのまま写す」で、その範囲に在るのは単純な名前への代入だけ(この計画を書いた時点で
    # 8つ ── `OLDP` `NEWP` `DS` `SR` `SC` `DG` `WK` `SUBS`)。数は固定しない ── 表を
    # 育てたときに false red になるだけで、危ないのは**代入以外の文**と、値の中で何かを
    # **呼ぶ**式だから、見るのはそこ。
    try:
        body = ast.parse(pathlib.Path("_dev/plan/doc-ops-skill.subs.py").read_text(encoding="utf-8")).body
    except Exception as exc:
        out.append(f"_dev/plan/doc-ops-skill.subs.py does not parse: {type(exc).__name__}: {exc}")
    else:
        names, wrong = [], []
        for s in body:
            if not (isinstance(s, ast.Assign) and len(s.targets) == 1
                    and isinstance(s.targets[0], ast.Name)):
                wrong.append(type(s).__name__)
                continue
            names.append(s.targets[0].id)
            if any(isinstance(q, (ast.Call, ast.Attribute, ast.Lambda, ast.Await))
                   for q in ast.walk(s.value)):
                wrong.append(f"{s.targets[0].id} = <an expression that calls something>")
        if wrong:
            out.append(f"_dev/plan/doc-ops-skill.subs.py is not the copied block alone: it carries "
                       f"{wrong}, which runs when this check loads the file. The copy is the "
                       "`OLDP =` line through the closing `]` of SUBS and nothing else")
        # `OLDP` と `SUBS` だけを見ると、残り6つを落とした file も、無関係な代入を
        # 足した file も通る ── Acceptance が言うのは「block をそのまま写した file」。
        # 写す範囲は逐語で決まっているので、名前の列も値も全部で比べる。
        WANT_NAMES = ["OLDP", "NEWP", "DS", "SR", "SC", "DG", "WK", "SUBS"]
        if names != WANT_NAMES:
            out.append(f"_dev/plan/doc-ops-skill.subs.py assigns {names}, but the copied block "
                       f"is exactly {WANT_NAMES} in that order")
        else:
            here = {"OLDP": OLDP, "NEWP": NEWP, "DS": DS, "SR": SR, "SC": SC,
                    "DG": DG, "WK": WK, "SUBS": SUBS}
            off = [k for k, v in here.items() if copied.get(k) != v]
            if off:
                out.append(f"_dev/plan/doc-ops-skill.subs.py differs from this block at {off}")
    # observed.md が名指した追加 path は、表の外の変更として許す(Global Constraints 1番の道)。
    # **この Phase の行だけ**を読む ── 他 Phase の行を全 file 免除に使わせない。
    # label は綴りまで当てる(`NO-LIVE-OLD-PATH` がこの Phase の唯一の見つけ方)。path も
    # 範囲で閉じる ── `NO-LIVE-OLD-PATH` は凍結記録(`FROZEN`)を走査しないので、そこの path を
    # 名指した行は偽。out_of_scope の lane は、この Phase の「When it does not work」が
    # **止めて owner に返す**と決めた先で、免除で通してよい先ではない。
    OOS = ("skills/grok-ops/", "skills/herdr-ops/",
           "contracts/grok-ops", "contracts/herdr-ops")
    FROZEN_P = ("docs/decisions/units/", "docs/decisions/relations/r-", "docs/decisions/20",
                "docs/archive/", "_dev/plan/", ".worktrees/")
    # Phase 3 が形を固定した2 file も免除にしない ── そこに旧 path が生きているなら
    # Phase 3 の出力が間違っているということで、この Phase が手で直す話ではない。
    P3 = ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md")
    extra = {m.group(1) for m in
             re.finditer(r"(?m)^phase 5: added (.+) \(found by NO-LIVE-OLD-PATH\)$", OBSTEXT)
             if not m.group(1).startswith(OOS) and not m.group(1).startswith(FROZEN_P)
             and m.group(1) not in P3}
    tabled = {s[0] for s in SUBS}
    for path in sorted(tabled):
        r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        if r.returncode:
            out.append(f"{path}: cannot read it at HEAD ({r.stderr.strip()[:120]})"); continue
        was = r.stdout
        for q, old, new, n in SUBS:
            if q == path and was.count(old) != n:
                out.append(f"{path} at HEAD: {was.count(old)} occurrences of {old[:50]!r}, the table says {n}")
        want = was
        for q, old, new, n in SUBS:
            if q == path:
                want = want.replace(old, new)
        got = pathlib.Path(path).read_text(encoding="utf-8")
        if path == "docs/STATUS.md":
            # STATUS は手順3で1段落足す role なので byte 固定できない。部分文字列では
            # 前後に何を書いても通るので、行の diff で見る ── 許すのは **insert 1箇所だけ**。
            # 既存行の書き換えも削除も、2箇所以上の挿入も赤。この file の entry は日付順に
            # 並んでいないので(実測)、挿入位置は問わない。
            if OLD in got:
                out.append("docs/STATUS.md still names the old doc-governance-detail path")
            else:
                ops = [o for o in difflib.SequenceMatcher(
                           None, want.splitlines(True), got.splitlines(True)).get_opcodes()
                       if o[0] != "equal"]
                if len(ops) != 1 or ops[0][0] != "insert":
                    out.append("docs/STATUS.md is not its HEAD text (with the table applied) plus "
                               f"exactly one inserted block; the line diff is {ops}")
                else:
                    # global の Language policy は governance ledger を英語と決めている。
                    # STATUS はその1つ。見るのは追記した段落だけ ── 既存行は forward-only。
                    add = got.splitlines(True)[ops[0][3]:ops[0][4]]
                    # 「1箇所の挿入」だけでは中身を問えない ── 空行1本も、無関係な
                    # ASCII 1語も、CJK 検査を素通りする。手順3が求める段落かを見る。
                    solid = [l.strip() for l in add if l.strip()]
                    # 「1段落」は Acceptance の言葉。中の空行を捨てて中身だけを見ると、
                    # 空行で割った複数段落が1つの挿入として通る ── 挿入の**内側**に
                    # 空行が在るかを先に見る(前後の空行は挿入の位置合わせなので許す)。
                    inner = [i for i, l in enumerate(add) if not l.strip()]
                    first = next((i for i, l in enumerate(add) if l.strip()), None)
                    last = next((i for i in range(len(add) - 1, -1, -1) if add[i].strip()), None)
                    if first is not None and any(first < i < last for i in inner):
                        out.append("the block inserted into docs/STATUS.md has a blank line inside "
                                   "it, so it is more than one paragraph; step 3 adds exactly one")
                    # `replace(" ", "")` だと tab が字に数えられる ── 7字の `doc-ops` を
                    # tab 80本で埋めた段落が 87字として通るのを実測した。空白は space
                    # だけではないので `split()` で畳む。
                    chars = sum(len("".join(l.split())) for l in solid)
                    if not solid:
                        out.append("the block inserted into docs/STATUS.md is blank, so step 3's "
                                   "paragraph on where this work stands was not written")
                    elif not any("doc-ops" in l for l in solid):
                        out.append("the paragraph inserted into docs/STATUS.md never names 'doc-ops', "
                                   f"so it is not about this work: {solid[:3]}")
                    elif chars < 80:
                        out.append(f"the paragraph inserted into docs/STATUS.md is {chars} characters "
                                   "excluding whitespace, under the 80 this plan asks for")
                    foreign = [(l.rstrip("\n"), nonenglish(l)) for l in add if nonenglish(l)]
                    if foreign:
                        out.append("the paragraph added to docs/STATUS.md is not English, which the "
                                   "Language policy requires of a governance ledger (line, the "
                                   f"non-English letters in it): {foreign[:3]}")
            continue
        if got != want:
            k = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
            out.append(f"{path} is not HEAD with exactly the table applied "
                       f"(first difference at byte {k}: got {got[k:k+60]!r} want {want[k:k+60]!r})")
    # 表にも observed.md にも無い file が、この Phase で書き換わっていないこと。
    # 追跡済みの変更**と**未追跡の新規の両方を集める ── `git diff` は未追跡を出さない(実測)。
    changed = set(zsplit(subprocess.run(["git", "diff", "-z", "--name-only", "HEAD"],
                                        capture_output=True, text=True).stdout))
    changed |= set(zsplit(subprocess.run(
        ["git", "ls-files", "-z", "--others", "--exclude-standard"],
        capture_output=True, text=True).stdout))
    MINE_DEV = {"_dev/plan/doc-ops-skill.observed.md", "_dev/plan/doc-ops-skill.subs.py"}
    OBSERVED = "_dev/plan/doc-ops-skill.observed.md"
    PLAN = "_dev/plan/doc-ops-skill.md"
    APPEND_ONLY = ("docs/decisions/", "docs/archive/")
    TODOLINE = ("- P1: Move the six governance roles out of rika-chan and "
                "global CLAUDE.md into a doc-ops skill.")

    def at_head(path):
        r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        return None if r.returncode else r.stdout

    for path in sorted(changed):
        if path == OBSERVED:
            # file ごと免除すると、Phase 1/2/4 が書いた観測を**消して**書き直しても通る
            # ── この Phase の検査はどれもこの file を読んで判断するので、それは
            # 判定の材料を走行中に作り直すのと同じ。追記だけで育つ台帳として見る。
            # (`subs.py` の方は `SUBS-EXACT` が値そのものを block と比べているので、
            #  そちらは MINE_DEV の素通しで足りる。)
            was = at_head(path)
            if was is not None and not pathlib.Path(path).read_text(
                    encoding="utf-8").startswith(was):
                out.append(f"{path} is an append-only record, but its text at HEAD is no "
                           "longer its opening: lines written in an earlier phase were "
                           "changed or removed")
            continue
        if path in tabled or path in MINE_DEV: continue
        if path.startswith(APPEND_ONLY):
            # prefix ごと免除すると、append-only の台帳を**書き換えて**も通ってしまう
            # ── `LEDGER-GREW` が見るのは消滅と新規だけで、既存 record の中身は見ない。
            # 新しく生えた record だけを許し、HEAD に在った record の変更は赤にする。
            if at_head(path) is not None:
                out.append(f"{path} is an append-only record that already existed at HEAD "
                           "and changed in this phase")
            continue
        if path == "docs/TODO.md":
            # 「消したのは Phase 0 が置いた1行だけ」を機械で見る ── file ごと免除すると、
            # 無関係な項目を消しても書き換えても通る。行の diff がちょうど1つの delete で、
            # 消えた行がその1行に一致すること。
            was = at_head(path)
            if was is None:
                out.append("docs/TODO.md is not readable at HEAD"); continue
            wl = was.splitlines(True)
            ops = [o for o in difflib.SequenceMatcher(
                       None, wl, pathlib.Path(path).read_text(encoding="utf-8").splitlines(True)
                   ).get_opcodes() if o[0] != "equal"]
            gone = [l.rstrip("\n") for l in wl[ops[0][1]:ops[0][2]]] if len(ops) == 1 else None
            if len(ops) != 1 or ops[0][0] != "delete" or gone != [TODOLINE]:
                out.append("docs/TODO.md is not HEAD minus exactly the one line Phase 0 planted; "
                           f"the line diff is {ops}")
            continue
        if path == PLAN:
            # `_dev/plan/` を prefix ごと免除すると、この禁止が検査から抜ける。
            out.append(f"{PLAN} changed during the run, which Global Constraints forbid "
                       "(a verbatim-fixed string that needs changing is a hole: stop and return to the owner)")
            continue
        if path.startswith("_dev/plan/"):
            out.append(f"{path} changed, but this phase owns only {sorted(MINE_DEV)} under _dev/plan/")
            continue
        if path in extra:
            # 「pointer だけ直した」という主張を機械で確かめる ── file 単位の免除にしない。
            r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
            if r.returncode:
                out.append(f"{path}: observed.md names it, but it is not readable at HEAD. "
                           "Phase 0 の `PRECONDITION-CLEAN` が通っている以上、走行開始時に "
                           "未追跡 file は無かったので、これは走行中に生まれた file ── "
                           "回復経路ではなく計画の穴。止めて owner に返す"); continue
            if pathlib.Path(path).read_text(encoding="utf-8") != r.stdout.replace(OLD, NEWP):
                out.append(f"{path}: observed.md names it, but it is not HEAD with only "
                           f"{OLD} rewritten to {NEWP}")
            continue
        out.append(f"{path} changed in this phase but is in neither the SUBS table nor a "
                   "'phase 5: added <path> (found by NO-LIVE-OLD-PATH)' line in observed.md")
    return out

@label("NO-LIVE-OLD-PATH")
def _():
    # grep -rn の出力 prefix は実装によって "./x" にも "x" にもなる(この環境の ugrep は "./" を落とす)
    # ので、`^\./docs/...` のような除外は黙って効かない ── 実測でそうなった。除外は prefix の完全一致で行う。
    # 下は append-only の記録と、この計画自身の下書き。書き換えないと Global Constraints が決めている。
    FROZEN = ("docs/decisions/units/", "docs/decisions/relations/r-", "docs/decisions/20",
              "docs/archive/", "_dev/plan/", ".worktrees/")
    out = []
    for s in listing():
        if s.startswith(FROZEN): continue
        # 拡張子で絞らない ── Acceptance は「git が見せる file の中に0」と言っている。
        # 拡張子の無い file も、`.yml` も `.json` も含む。binary は下の decode で落ちる。
        q = pathlib.Path(s)
        if not q.is_file(): continue
        try: text = q.read_text(encoding="utf-8")
        except UnicodeDecodeError: continue
        for i, line in enumerate(text.splitlines(), 1):
            if OLD in line:
                out.append(f"{s}:{i}: {line.strip()[:140]}")
    return out

@label("DOCOPS-SELF-CONTAINED")
def _():
    # 共有する検出表を repo 相対で指す行だけは rika-chan を名指してよい。
    # 許すのは「その文字列」であって「その行」ではない ── 許した部分を取り除いた残りを再検査する。
    SHARED = re.compile(r"skills/rika-chan/reference/detect(ors\.md|\.sh)")
    out = []
    # rglob。iterdir だけでは入れ子の file を見ない ── Acceptance は reference/ 全体を言う。
    for q in sorted(pathlib.Path("skills/doc-ops/reference").rglob("*")):
        if not q.is_file() or "/__pycache__/" in q.as_posix(): continue
        for i, line in enumerate(q.read_text(encoding="utf-8").splitlines(), 1):
            if OLD in line:
                out.append(f"{q.as_posix()}:{i}: the old doc-governance-detail path")
            if "global CLAUDE.md" in line:
                out.append(f"{q.as_posix()}:{i}: names global CLAUDE.md, which no longer defines the roles")
            rest = SHARED.sub("", line)
            if "rika-chan" in rest:
                out.append(f"{q.as_posix()}:{i}: names rika-chan outside the two shared-detector references")
    return out

@label("WALKER-STILL-OK")
def _():
    r = subprocess.run([sys.executable, "skills/doc-ops/reference/check_six_roles.py", "--self-test"],
                       capture_output=True, text=True)
    return [] if r.returncode == 0 and r.stdout.strip() == "ok" else \
           [f"rc={r.returncode} stdout={r.stdout.strip()!r}"]

# Phase 2 と Phase 3 が立てた状態を、**終わりにもう一度**見る。どちらも「その Phase で
# 判定して以後は再検査しない」と書いてあったが、この計画は走行中に別 session の commit が
# 入ることを許している(`COMMITS-OK` の免除の道)。許した以上、Phase 2 のあとに誰かが
# rika-chan へ6役の語を書き戻しても、Phase 3 のあとに誰かが global を触っても、
# **最後まで誰も気付かない**。outcome(「rikachan が6役を語らない」)と done_criteria
# (「global には引き金1行だけ」)は**終了時の**状態についての約束なので、終了時に見る。
@label("RIKA-CLEAN-FINAL")
def _():
    # Phase 2 の `RIKA-CLEAN` と同じ語彙・同じ除外規則。違うのは走る時点だけ。
    pat = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                     r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
    RUL = "skills/rika-chan/reference/repo-rulings.md"
    allow = [(RUL, "Renaming the four-role directories to `docs/` is explicitly refused by "
                   "this repository.")]
    out = []
    # Phase 2 が観測 file で足した4つ目の除外は、ここでも効く ── 効かせないと、
    # Phase 2 を緑にした走行がこの検査で赤になる。上限も Phase 2 と同じ1件。
    added = [mo.group(2).strip() for mo in
             re.finditer(r"(?m)^phase 2: owner ruling kept at (.+?) :: (.+)$", OBSTEXT)
             if mo.group(1) == RUL]
    if len(added) > 1:
        out.append(f"observed.md adds {len(added)} owner-ruling exclusions; Phase 2 allows one")
    else:
        allow += [(RUL, x) for x in added]
    # 逐語の oracle は **Phase 0 の基線 commit**。`HEAD` にすると oracle が動く ──
    # Phase 2 のあとに入った免除済みの外来 commit が owner 裁定の行を書き換えていれば、
    # その書き換えた姿が `HEAD` に在るので「HEAD の行と逐語で一致」は必ず通り、
    # 「owner の言葉を書き換えていない」を誰も見ていないことになる。Phase 2 の
    # `RIKA-CLEAN` が `HEAD` を引けるのは、あれが自分の commit の**前**に走るからで、
    # そこでの `HEAD` は基線と同じものである。ここでは同じ commit を名指しで引く。
    r = subprocess.run(["git", "log", "--format=%H", "--diff-filter=A", "--", BASE],
                       capture_output=True, text=True)
    adds = r.stdout.split()
    if len(adds) != 1:
        return [f"{len(adds)} commits add {BASE}, expected 1, so the owner rulings have no "
                "fixed verbatim oracle and this check cannot be decided"]
    base_sha = adds[0]
    head_lines = {}
    for ap in {a[0] for a in allow}:
        r = subprocess.run(["git", "show", f"{base_sha}:{ap}"], capture_output=True, text=True)
        head_lines[ap] = r.stdout.splitlines() if r.returncode == 0 else None
    seen = set()
    for q in sorted(pathlib.Path("skills/rika-chan").rglob("*")):
        if not q.is_file(): continue
        s = q.as_posix()
        if "/__pycache__/" in s or s.startswith("skills/rika-chan/_dev/"): continue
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
                        out.append(f"{s}:{i}: the allow-listed owner ruling is not the baseline "
                                   f"commit's line verbatim: {line.strip()[:120]}")
                    rest = rest.replace(a[1], "")
            if pat.search(rest):
                out.append(f"{s}:{i}: six-role vocabulary is back on rika-chan's live surface "
                           f"after Phase 2 cleaned it: {line.strip()[:120]}")
    for a in allow:
        if a not in seen:
            out.append(f"allow-listed line no longer present: {a[0]} :: {a[1][:60]}")
    return out

@label("GLOBAL-SHAPE-FINAL")
def _():
    # Phase 3 の `GLOBAL-SHAPE-OK` と同じ組み立て直し。基線は Phase 0 が書いた file。
    import difflib
    G = pathlib.Path("harness/global/CLAUDE.md")
    TRIGGER = ("- When a decision has been reached, read the doc-ops skill and record it there. "
               "It holds the roles, the ledger forms, and the state layer.")
    base = {}
    for line in pathlib.Path(BASE).read_text().splitlines():
        q = line.split()
        if len(q) == 3 and q[0] == "bytes": base["bytes"] = q[2]
        if len(q) == 2: base[q[0]] = q[1]
    out = [f"baseline has no {k} row" for k in ("langpolicy", "globalhead", "bytes")
           if k not in base]
    if out: return out
    if not G.is_file(): return ["harness/global/CLAUDE.md is gone"]
    lines = G.read_text(encoding="utf-8").splitlines(keepends=True)
    s = next((i for i, l in enumerate(lines) if l.startswith("## Language policy")), None)
    if s is None: return ["harness/global/CLAUDE.md has no '## Language policy' heading"]
    e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    head, lp = "".join(lines[:s]), "".join(lines[s:e])
    if hashlib.sha256(head.encode()).hexdigest() != base["globalhead"]:
        out.append("what stands above '## Language policy' changed after Phase 3")
    if hashlib.sha256(lp.encode()).hexdigest() != base["langpolicy"]:
        out.append("the Language policy section changed after Phase 3")
    want = head + lp + "## Documentation governance\n\n" + TRIGGER + "\n"
    if "".join(lines) != want:
        d = "".join(difflib.unified_diff(want.splitlines(keepends=True),
                                         lines, "want", "got"))
        out.append("harness/global/CLAUDE.md is no longer exactly head + Language policy + "
                   "'## Documentation governance' + blank + the trigger line:\n" + d[:2000])
    return out

@label("SYMLINK-OK")
def _():
    out = []
    # doc-ops だけでなく rika-chan も見る。Phase 4 が gate を足すのは repo の中の正本で、
    # `~/.claude/skills/rika-chan` がその symlink でない(実体の複製、または欠落)なら、
    # 観測2が読む「doc-ops 無しで拒まれる状態」はそもそも配られていない ── 観測が
    # 成り立つ前提そのものなので、ここで名指す。
    # `registry.toml` の `[skills.*]` はどちらも `targets = ["claude", "codex"]` で、
    # `[targets]` はその2つを `~/.claude/skills` と `~/.agents/skills` に写す。`install` は
    # **宣言された target 全部**に張るので、片面だけ見る検査では codex 面の取りこぼしが見えない。
    for name in ("doc-ops", "rika-chan"):
        want = pathlib.Path(f"skills/{name}").resolve()
        for root in (".claude/skills", ".agents/skills"):
            link = pathlib.Path.home() / root / name
            if not link.is_symlink():
                out.append(f"{link} is not a symlink, so what is installed is not this repo's {want}")
            elif link.resolve() != want:
                out.append(f"{link} -> {link.resolve()}, expected {want}")
    return out

def base_rows():
    b = {}
    for line in pathlib.Path(BASE).read_text().splitlines():
        q = line.split()
        if len(q) == 2: b[q[0]] = q[1]
    return b

# `- name: value` の行を拾い、次の桁0の `- name:` 行までを1つの値として束ねる。
def fields(text):
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^- ([a-z-]+): ?(.*)$", line)
        if m: cur = m.group(1); out[cur] = m.group(2)
        elif cur is not None: out[cur] += "\n" + line
    return out

@label("LEDGER-GREW")
def _():
    base = base_rows()
    out = []
    for k in ("units", "relations", "grokops", "herdrops", "todoline"):
        if k not in base: out.append(f"baseline has no {k} row")
    if out: return out
    # 増えた record は mtime ではなく基線との**差集合**で特定する
    # (checkout は mtime を保存するので、古い file が最新に見えることがある)。
    was = set(pathlib.Path(RECS).read_text().splitlines())
    units = sorted(pathlib.Path("docs/decisions/units").glob("*.md"))
    rels = sorted(pathlib.Path("docs/decisions/relations").glob("r-*.md"))
    gone = sorted(n for n in was if n.startswith(("units/", "relations/"))
                  and not pathlib.Path("docs/decisions").joinpath(n).exists())
    if gone:
        out.append(f"records disappeared since the baseline (the ledger is append-only): {gone}")
    new_u = [q for q in units if f"units/{q.name}" not in was]
    new_r = [q for q in rels if f"relations/{q.name}" not in was]
    # この作業の record は、件数ではなく**中身**で名指す。別 session が同時に1件足しても、
    # その1件は question が違うので mine には入らず、ここは緑のまま別件として報告される。
    # 名指しに使うのは **question の逐語一致だけ**。choice の中身で絞り込んではいけない
    # ── 絞り込みに使うと、同じ問いを逐語で持つ2件目が「条件に合わない」として note へ
    # 落ち、`len(mine_u) == 1` が成り立ったまま緑になる。この問いは計画が逐語で固定した
    # 1本で、それを引用した新 record が2件在れば、どちらがこの走行のものか決まらない
    # ── それは別 session の無関係な record ではなく、**この決定の重複**。だから
    # choice は絞り込みではなく、1件に絞れたあとの**判定**として当てる。
    def is_mine(q):
        return fields(q.read_text(encoding="utf-8")).get("question", "").strip() == QUESTION
    mine_u = [q for q in new_u if is_mine(q)]
    if len(mine_u) == 1:
        # ここから下は「どちらに決めたか」の判定。`doc-ops` を含むだけでは、同じ問いに
        # **逆の**答えを書いた unit も通るので、done_criteria が挙げる3つの面を名指して
        # いること、さらに計画が逐語で固定した3句を持つことまで見る。
        c = fields(mine_u[0].read_text(encoding="utf-8")).get("choice", "")
        missing_names = [w for w in ("doc-ops", "harness/global/CLAUDE.md", "rika-chan")
                         if w not in c]
        if missing_names:
            out.append(f"the new unit's choice does not name {missing_names}; this plan's "
                       "decision is about all three surfaces, so a choice that leaves one out "
                       "is not this decision")
        # Phase 2 が owner 裁定を残した走行では、その事実をこの unit が surface する
        # ことになっている(Phase 2 の「When it does not work」)。observed.md に
        # その行が在るときだけ要求する ── 通らなかった道について書かせない。
        obsp5 = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
        obst5 = obsp5.read_text(encoding="utf-8") if obsp5.is_file() else ""
        body5 = mine_u[0].read_text(encoding="utf-8")
        for pth in re.findall(r"(?m)^phase 2: owner ruling kept at (.+?) ::", obst5):
            if pth not in body5:
                out.append(f"_dev/plan/doc-ops-skill.observed.md records an owner ruling kept at "
                           f"{pth}, but the new decisions unit never names that path -- Phase 2 "
                           "surfaces it here and nowhere else")
        for phrase in CHOICE_MUST:
            if phrase not in c:
                out.append(f"the new unit's choice does not contain {phrase!r}, so it names the "
                           "three places without saying which way the decision went; this plan "
                           "fixes all three clauses verbatim")
    # relation は object ではなく **subject が新 unit であること**で名指す。同じ object を
    # 継ぐ relation を別 session が足しても、subject が違うので混ざらない。
    stems = {q.stem for q in mine_u}
    # 数えるのは subject だけ ── object でも絞ると、同じ新 unit を subject に持つ
    # 余分な relation が「別 session のもの」として note に流れ、「ちょうど1件」が
    # 成り立たないまま緑になる。object と type は、1件に絞れたあとで見る。
    mine_r = [q for q in new_r
              if fields(q.read_text(encoding="utf-8")).get("subject", "").strip() in stems]
    other = [q.as_posix() for q in new_u if q not in mine_u] + [q.as_posix() for q in new_r if q not in mine_r]
    if other:
        print("note: records added since the baseline that are not this work's: " + ", ".join(other), file=sys.stderr)
    if len(mine_u) != 1:
        out.append(f"{len(mine_u)} new units carry this plan's question verbatim, expected 1: "
                   f"{[q.as_posix() for q in mine_u]}. 0 means this run's unit was never written; "
                   "2 or more means the same fixed question was written twice, and which one is "
                   "this run's cannot be decided -- fold them into one unit rather than narrowing "
                   "this check by the choice text")
    if len(mine_r) != 1:
        out.append(f"{len(mine_r)} new relations have this work's unit as subject, expected 1: {[q.as_posix() for q in mine_r]}")
    if len(mine_u) == 1 and len(mine_r) == 1:
        state["unit"], state["relation"] = mine_u[0], mine_r[0]
        uf = fields(mine_u[0].read_text(encoding="utf-8"))
        if "model=" not in uf.get("provenance", ""):
            out.append(f"{mine_u[0]}: the provenance field has no model=")
        conf = uf.get("confirmation", "")
        # confirmation は「非空」でも「一部を名指す」でも足りない。Phase 0〜4 の label を
        # 全部(重複を畳んで38個)名指していること。部分文字列ではなく token で照合する
        # ── `CHECK-OK` は `FINAL-CHECK-OK` の部分文字列なので、`in` では区別できない。
        names = set(re.findall(r"[A-Z][A-Z0-9-]+", conf))
        want_labels = ["PRECONDITION-CLEAN", "CLEAN", "SELFTEST-1-OK",
                       "SELFTEST-2-OK", "CHECK-OK", "BASELINE-OK",
                       "RECORDS-OK", "TODO-PLANTED", "BYTE-IDENTICAL-4",
                       "EXTRACTS-VERBATIM", "SKILLMD-OK", "REGISTRY-OK",
                       "VALIDATE-OK", "HOOKS-TEST-HOOKS", "HOOKS-TEST-UNEXPECTED",
                       "HOOKS-TEST-OTHER", "SKILLCTL-TESTS-OK", "RIKA-CLEAN",
                       "REPOSHAPE-EXACT", "STEPS-RENUMBERED", "CODE-UNCHANGED",
                       "NO-COLLATERAL", "TESTS-OK",
                       "TRIGGER-EXACT", "NO-ROLE-NAMES", "NO-RIKA-MENTION",
                       "GLOBAL-SHAPE-OK", "RENDER-OK", "BUDGET-OK",
                       "RENDER-TESTS-OK", "MECHANISM-OBSERVED", "HOOKS-DECLARED",
                       "CODEX-HOOK-DECLARED", "CODEX-HOOK-INSTALLED",
                       "HOTPATH-MARK", "RIKA-VOCAB-OK", "SKILLS-DELTA-DOC-OPS",
                       "VALIDATE-ALL-OK"]
        # 部分集合では足りない。足りない label も、在りもしない label(`FAKE-PROOF`)も、
        # この Phase 自身の label(自分で自分を確認する循環)も、同じ一致判定で落とす。
        # だから `confirmation` には label 以外の全大文字語を書かない。
        want_set = set(want_labels)
        if names != want_set:
            out.append(f"{mine_u[0]}: the capitalised tokens in confirmation are not exactly the "
                       f"Phase 0-4 labels. missing {sorted(want_set - names)}, "
                       f"unexpected {sorted(names - want_set)} (a Phase 5 label here would make "
                       "this validation confirm its own output)")
        # Language policy は governance ledger を英語と定めている。question を逐語照合
        # しても、それ以外の field が日本語のまま通る。record 全体を見る。
        for q in (mine_u[0], mine_r[0]):
            foreign = [(l.strip()[:80], nonenglish(l))
                       for l in q.read_text(encoding="utf-8").splitlines() if nonenglish(l)]
            if foreign:
                out.append(f"{q}: the record carries non-English lines, which the Language policy "
                           f"forbids in a governance ledger (line, the non-English letters in "
                           f"it): {foreign[:3]}")
        rf = fields(mine_r[0].read_text(encoding="utf-8"))
        if rf.get("type", "").strip() != "supersedes":
            out.append(f"{mine_r[0]}: type is {rf.get('type')!r}, expected 'supersedes'")
        if rf.get("subject", "").strip() != mine_u[0].stem:
            out.append(f"{mine_r[0]}: subject is {rf.get('subject')!r}, expected the new unit {mine_u[0].stem}")
        if rf.get("object", "").strip() != "d-ah-20260918-004":
            out.append(f"{mine_r[0]}: object is {rf.get('object')!r}, expected d-ah-20260918-004")
    # TODO の完了行が片づいたこと
    line = "- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill."
    if hashlib.sha256(line.encode()).hexdigest() != base["todoline"]:
        out.append("todoline baseline does not match the line this plan names")
    if line in pathlib.Path("docs/TODO.md").read_text(encoding="utf-8"):
        out.append("the completed TODO line is still in docs/TODO.md")
    # out_of_scope の機械検査。関数は Phase 0 と1字違わぬこと。
    def tree(d):
        acc = hashlib.sha256()
        for n in listing(d):
            acc.update(n.encode()); acc.update(b"\0")
            acc.update(pathlib.Path(n).read_bytes()); acc.update(b"\0")
        return acc.hexdigest()
    for key, d in (("grokops", "skills/grok-ops"), ("herdrops", "skills/herdr-ops")):
        if tree(d) != base[key]:
            out.append(f"{d} changed since the baseline (out_of_scope)")
    return out

@label("OBSERVED")
def _():
    if not OBS.exists(): return ["observed file missing"]
    text = OBS.read_text(encoding="utf-8")
    H = ("## observation 1: a decision routed by doc-ops",
         "## observation 2: rika-chan refused without doc-ops",
         "## observation 2b: rika-chan refused on codex without doc-ops",
         "## observation 3: rika-chan ran clean after doc-ops")
    out = []
    # 見出し h の**行そのもの**を探し、file 全体でちょうど1本であることを要求する。
    # 部分文字列で探すと、同じ語句を含む散文が節の代わりに通り、しかも最初の1つしか
    # 見ないので本物の節が下にあっても届かない。本文はその行の次から次の `## ` の手前まで。
    hlines = text.splitlines()
    def body(h):
        # `strip()` だと、4 空白以上 字下げした行 ── markdown では code block で、
        # 見出しではない ── も見出しとして数える。行頭から逐語で当てる。
        at = [i for i, l in enumerate(hlines) if l.rstrip() == h]
        if len(at) != 1:
            out.append(f"the observed file has {len(at)} heading lines reading {h!r}, expected exactly 1")
            return None
        rest = hlines[at[0] + 1:]
        end = next((i for i, l in enumerate(rest) if l.startswith("## ")), len(rest))
        return "\n".join(rest[:end]).strip()
    b1, b2, b2b, b3 = (body(h) for h in H)
    PHASE4 = pathlib.Path("skills/rika-chan/SKILL.md")

    def phase4_at():
        """Phase 4 の成果物が commit された時刻(UTC)。file の mtime は使わない ──
        checkout も rebase も作業 tree の mtime をその時刻に書き換えるので、古い marker が
        新しく見えたり、正しい marker が古く見えたりする。commit の時刻ならどちらも
        起きない。掴むのは **subject が `(phase 4)` の commit** で、この path に触れた
        **最後**の commit ではない ── 同じ file に触れた別 session の commit(COMMITS-OK は
        それを observed.md の1行で免除する道を現に持っている)が在ると、床が後ろへ動いて
        正しい marker が「Phase 4 より古い」と判定される。"""
        r = subprocess.run(["git", "log", "--format=%ct\x1f%s", "--", PHASE4.as_posix()],
                           capture_output=True, text=True)
        for l in r.stdout.splitlines():
            ct, _, s = l.partition("\x1f")
            if ct.isdigit() and re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase 4\)$", s):
                return datetime.datetime.fromtimestamp(int(ct), datetime.timezone.utc)
        return None

    def transcript(sid):
        """session id `sid` の transcript file。無ければ None。marker の名前も観測2の
        session も hook payload の `session_id` から来る ── Claude Code は同じ id で
        `~/.claude/projects/<slug>/<id>.jsonl` を書く(実測: この計画を書いた session の
        id でこの path がちょうど1本引ける)。名乗った session が実在しなければ None。"""
        if not re.fullmatch(r"[A-Za-z0-9._-]+", sid or ""):
            return None
        hits = sorted(pathlib.Path.home().glob(f".claude/projects/*/{sid}.jsonl"))
        # 2本以上は「どの走行か決まらない」で、0本と同じく裏が取れていない ── 先頭を
        # 返すと、別 project の同名 session を掴んだまま緑になる。
        return hits[0] if len(hits) == 1 else None

    def invoked(path, name):
        """transcript の中で skill `name` が起動された時刻(ISO8601 文字列)を現れた順に返す。
        起動の経路は2つ在り、どちらも実測した ──
        (a) model が呼ぶと `type` が `assistant` の行の `message.content[]` に
            `{"type": "tool_use", "name": "Skill", "input": {"skill": "<name>"}}` が載る
            (grill を回した session で `grill` / `exsource` / `grill` の3件を数えた)、
        (b) owner が `/name` と打つと `type` が `user` の行の `message.content` が**文字列**で、
            その中に `<command-name>/<name></command-name>` が在る(この機械の transcript 全体で
            369件、うち `/rika-chan` が13件)。
        (a) だけを見ると、owner が打った普通の起動が「起動していない」と読まれて
        正しい走行が赤になる ── この計画を書いた session 自身が (b) の形だった。
        読めない行は飛ばす ── format が変われば0件になり、それを読む側が赤にする。"""
        tag = f"<command-name>/{name}</command-name>"
        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if tag not in ln and '"Skill"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            c = (d.get("message") or {}).get("content")
            if d.get("type") == "user":
                s = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
                if tag in s:
                    out.append(d.get("timestamp"))
            elif d.get("type") == "assistant" and isinstance(c, list):
                for b in c:
                    if (isinstance(b, dict) and b.get("type") == "tool_use"
                            and b.get("name") == "Skill"
                            and (b.get("input") or {}).get("skill") == name):
                        out.append(d.get("timestamp"))
        return out

    def as_dt(s):
        """transcript の ISO8601(末尾 `Z`)を aware な datetime に。読めなければ None。"""
        try:
            return datetime.datetime.fromisoformat((s or "").replace("Z", "+00:00"))
        except ValueError:
            return None

    def toolcalls(path):
        """transcript の tool 呼び出しを `(datetime, tool 名)` の列で、現れた順に返す。
        拒否が「最初の一手」だったかを、起動と拒否の**間に何手あったか**で見るために使う。"""
        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"tool_use"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    out.append((as_dt(d.get("timestamp")), b.get("name")))
        return out

    def user_turns(path):
        """transcript の中で **owner が喋った**時刻を現れた順に返す。
        `type` が `user` の行には tool の返り(`tool_result`)も載るので、それを数えると
        走行の途中で窓が切れる。数えるのは content が文字列の行と、block が `text` だけの
        行 ── どちらも人が打った turn の形(実測)。`/rika-chan` と打った起動も
        ここに入るが、使う側は起動時刻より**後**の turn しか見ない。"""
        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "user":
                continue
            c = (d.get("message") or {}).get("content")
            if isinstance(c, str) and c.strip():
                out.append(d.get("timestamp"))
            elif (isinstance(c, list) and c
                  and all(isinstance(b, dict) and b.get("type") == "text" for b in c)):
                out.append(d.get("timestamp"))
        return [x for x in out if x]

    def same_file(tok, target):
        """token が `target` の file そのものを指すか。綴りの包含ではなく `resolve()` した
        姿で突き合わせる ── 部分文字列で見ると `docs/TODO.md.bak` への書込が
        `docs/TODO.md` への書込として数えられ、run より前に手で片づけた TODO に緑を
        買えてしまう(seats round 51、attacker 席)。別 repo の `…/other/docs/TODO.md` も
        `resolve()` すれば別の file である。相対 path は process の cwd を基準に解決するので、
        この block は repo 直下から走らせること(この計画の Validation は全部
        `cd ~/harness/agent-harness` から始まる)。flag と空 token は False。"""
        tok = str(tok or "").strip().strip("'\"")
        if not tok or tok.startswith("-"):
            return False
        try:
            return (pathlib.Path(tok).expanduser().resolve()
                    == (pathlib.Path.cwd() / target).resolve())
        except Exception:
            return False

    _RESULTS = {}

    def tool_results(path):
        """transcript の tool 結果を `{tool_use_id: (成否, 本文)}` で返す(file ごとに1度だけ
        読む)。`type` が `user` の行に `tool_result` block として載り、失敗は `is_error`
        が真で表される ── 許可の拒否も、auto mode の classifier による拒否も、exit 非0 も
        同じ形(実測: この repo の transcript 8本で `is_error` は `True` / `False` /
        欠落 の3通りだけ、欠落は image 結果の成功)。"""
        key = str(path)
        if key in _RESULTS:
            return _RESULTS[key]
        res = {}
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"tool_result"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if (isinstance(b, dict) and b.get("type") == "tool_result"
                        and b.get("tool_use_id")):
                    res[b["tool_use_id"]] = (not b.get("is_error"),
                                             str(b.get("content") or ""))
        _RESULTS[key] = res
        return res

    def ok_id(path, tid):
        """その tool 呼び出しが**成功した**か。結果が transcript に無いものは False ──
        中断や session の打ち切りで結果が残らなかった呼び出しを成功の側に数えないため、
        落ちる側に倒してある。"""
        return bool(tool_results(path).get(tid, (False, ""))[0])

    WRITERS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
    TOKEN = re.compile(r"""'[^']*'|"[^"]*"|[^\s;|&<>]+""")
    REDIR = re.compile(r""">>?\s*('[^']*'|"[^"]*"|[^\s;|&<>]+)""")

    def alloc_unit(cmd):
        """command の片が `new_decision.py` を subcommand `unit` で呼んでいるか。
        片の**先頭語**が python 系(または script そのもの)で、引数に basename
        `new_decision.py` が在り、その後ろの最初の非 flag token が `unit` であること。
        `--root <dir> unit` のような書き方は False に倒れる(赤が出て観測し直しになる)。"""
        for seg in re.split(r"[;|&\n]+", str(cmd or "")):
            toks = [x.strip("'\"") for x in TOKEN.findall(seg)]
            if not toks:
                continue
            idx = next((i for i, x in enumerate(toks)
                        if pathlib.PurePath(x).name == "new_decision.py"), None)
            if idx is None:
                continue
            if not (idx == 0 or pathlib.PurePath(toks[0]).name.startswith("python")):
                continue
            rest = [x for x in toks[idx + 1:] if not x.startswith("-")]
            if rest and rest[0] == "unit":
                return True
        return False

    def wrote(path, target):
        """transcript の tool 呼び出しのうち、`target` を**書き換えた**ものの時刻を返す。
        読んだだけの呼び出しは数えない。

        round 49 はここを `touched()` ── 引数に path が現れたら数える ── として置き、
        「当たりすぎる向きの誤差は呼ぶ側が承知で使う」と註に書いた。round 50 で4席
        (coldread・assumption・attacker・citation)が同じ穴を突いた: 先に手で行を消して
        から doc-ops を通し、そのあと `cat docs/TODO.md` を1回打てば、それが「起動より
        後に触った跡」として緑を買う。**承知している穴は塞いでいない穴である。**

        書込と読取は tool ごとに形が違うので、形で分ける ──
        (a) `Edit` / `Write` / `MultiEdit` / `NotebookEdit` は `file_path`(または
            `path` / `notebook_path`)がその file を指していれば書込。
        (b) `Bash` は command を `;`・`|`・`&`・改行で切った各片について、その file への
            redirect(`>` / `>>`)か、片の**先頭語**が in-place editor(`sed` / `perl` /
            `ruby` に `-i` 付き)・`tee`・行き先が その file の `mv` / `cp` / `install`
            であるものを書込とする。先頭語で見るのは、`cp docs/TODO.md /backup/x` の
            ような**読取**を行き先の照合で外すため。
        当てはまらない書き方(script file の中に path を書いて、その script を呼ぶ、
        heredoc の python で書く等)は**数えない** ── 落ちる側に倒してある。落ちれば
        赤が出て「観測し直せ」と言われるだけだが、拾いすぎれば偽の緑を買う。

        どの形でも、**その呼び出しが成功していること**を要る(`ok_id()`)── tool_use は
        assistant の**要求**であって、起きたこととは別である(seats round 52、coldread・
        attacker 席)。許可を拒まれた `Edit` も、exit 非0 で終わった `sed -i` も、
        transcript には成功した呼び出しと1字違わぬ形で残る。"""
        def bash_writes(cmd):
            for seg in re.split(r"[;|&\n]+", str(cmd or "")):
                if any(same_file(m.group(1), target) for m in REDIR.finditer(seg)):
                    return True
                toks = TOKEN.findall(seg)
                if not toks:
                    continue
                head = pathlib.PurePath(toks[0].strip("'\"")).name
                args = toks[1:]
                if (head in ("sed", "perl", "ruby")
                        and any(a.startswith("-i") for a in args)
                        and any(same_file(a, target) for a in args)):
                    return True
                if head == "tee" and any(same_file(a, target) for a in args):
                    return True
                if head in ("mv", "cp", "install") and args and same_file(args[-1], target):
                    return True
            return False

        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"tool_use"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"
                        and ok_id(path, b.get("id"))):
                    continue
                inp = b.get("input") or {}
                if b.get("name") in WRITERS:
                    if any(same_file(inp.get(k), target)
                           for k in ("file_path", "path", "notebook_path")):
                        out.append(as_dt(d.get("timestamp")))
                elif b.get("name") == "Bash" and bash_writes(inp.get("command")):
                    out.append(as_dt(d.get("timestamp")))
        return [x for x in out if x]

    def removed(path, target, needle):
        """transcript の編集呼び出しのうち、`target` から `needle` の行を**取り除いた**
        ものの時刻を返す。

        `wrote()` は「起動より後に その file を書いた」までしか言えない(seats round 51、
        coldread 席)── 先に手で完了行を消しておき、走行のあとでその file に無関係な
        1行を足せば、それだけで緑が買えた。done_criteria 例1の後半は「**todo の完了行が**
        片づく」なので、見るべきは**その行が**消えたことである。

        数えるのは `Edit` / `MultiEdit` の1形だけ ── その file への編集で、`old_string`
        がその行を含み `new_string` が含まないもの。`Write` は数えない: 全文を書く
        呼び出しの `content` にその行が無いことは、「この呼び出しが消した」ことと
        「もともと無かった」ことを区別しない。`sed -i` も同じ理由で数えない(綴りだけでは
        何が消えたか決まらない)。落ちる側に倒してあるので、赤が出たらこの形で観測し直す。

        数えるのは**成功した**呼び出しだけ(`ok_id()`)── 許可を拒まれた `Edit` は
        1行も消していないのに、transcript 上は成功した `Edit` と同じ形で残る。それを
        数えると、別 session がその行を消しておけば、失敗した1手で緑が買えた
        (seats round 52、coldread・attacker 席)。"""
        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if needle not in ln or '"tool_use"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"
                        and b.get("name") in ("Edit", "MultiEdit")
                        and ok_id(path, b.get("id"))):
                    continue
                inp = b.get("input") or {}
                if not same_file(inp.get("file_path"), target):
                    continue
                edits = inp.get("edits") if isinstance(inp.get("edits"), list) else [inp]
                for e in edits:
                    if (isinstance(e, dict)
                            and needle in str(e.get("old_string") or "")
                            and needle not in str(e.get("new_string") or "")):
                        out.append(as_dt(d.get("timestamp")))
                        break
        return [x for x in out if x]

    def created(path, target):
        """transcript の tool 呼び出しのうち、`target` を**新しく作った**ものの時刻を返す。

        round 52 はここを `wrote()` ── その path への成功した書込 ── で見ていた。
        round 53 で attacker 席が突いた: **書込は作成ではない。** 別 session が unit を
        作っておけば、この session が その file を1字でも編集した跡(`choice: A` を
        `choice: A ` にするだけの `Edit`)で緑が買えた(席の実測)。

        transcript で作成が見えるのは `Write` の**結果**だけである ── 成功した `Write` の
        `tool_result` は、新規なら `File created successfully at: <絶対 path>`、既存なら
        `The file <絶対 path> has been updated successfully.` で始まる(実測: この repo の
        transcript 10本で、`Write` の結果はこの2形と error 以外に現れない)。前者で、
        呼び出しの `file_path` が `target` そのものを指すものだけを数える。

        `Edit` / `MultiEdit` は数えない ── 存在しない file を編集できないので、当たれば
        必ず既存への編集である。`Bash` の redirect や `mv` も数えない ── `> f` は新規でも
        上書きでも同じ跡しか残さない。落ちる側に倒してある(この作業で実際に使う経路は
        `allocated()` の方で、そちらは `O_EXCL` で作るので成功が作成を含意する)。
        この形は product の文言に依っているので、文言が変われば赤が出る ── 黙って
        通るのではなく、観測し直せと言われる向きの誤差である。"""
        res = tool_results(path)
        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"tool_use"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"
                        and b.get("name") == "Write"):
                    continue
                if not same_file((b.get("input") or {}).get("file_path"), target):
                    continue
                ok, text = res.get(b.get("id"), (False, ""))
                if ok and text.strip().startswith("File created successfully at:"):
                    out.append(as_dt(d.get("timestamp")))
        return [x for x in out if x]

    def allocated(path, unit):
        """transcript の `Bash` 呼び出しのうち、`new_decision.py` を subcommand `unit` で
        呼び、**成功し**、その**結果**が `unit` の file 名を含むものの時刻を返す。

        round 51 はここを「command の綴りが `new_decision.py unit` に当たる」だけで見て
        いた。round 52 で2席が同じ穴を別方向から突いた ── 綴りだけなら
        `printf %s "new_decision.py unit"` が当たる(attacker 席の実測)。打ったことにも
        成功したことにもならず、まして**この** record を作ったことにはならない。
        三つとも要る:

        (a) 片が実際に script を呼んでいること(`alloc_unit()`)── 綴りが command の
            どこかに在るだけの呼び出しを外す。
        (b) その呼び出しが**成功**していること(`ok_id()`)── 失敗した割り当ては
            record を作らない。
        (c) その呼び出しの**結果**に `unit` の file 名が在ること。`new_decision.py` は
            「The path of the new record is printed on stdout」(`scripts/new_decision.py`
            の docstring)なので、印字された path が `LEDGER-GREW` の名指した record と
            同じであることが、割り当て先をこの記録に繋ぐ唯一の紐である。これが無いと、
            走行中に**別 session** が割り当てた unit を、この session の無関係な
            `new_decision.py unit` 呼び出しで緑にできる(coldread 席)。"""
        res = tool_results(path)
        out = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"tool_use"' not in ln or "new_decision" not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"
                        and b.get("name") == "Bash"):
                    continue
                ok, text = res.get(b.get("id"), (False, ""))
                if not ok or unit.name not in text:
                    continue
                if alloc_unit(str((b.get("input") or {}).get("command") or "")):
                    out.append(as_dt(d.get("timestamp")))
        return [x for x in out if x]

    def spoken(path):
        """transcript の assistant 発話を `(timestamp, 本文)` の列で、現れた順に返す。
        発話の境目を潰さないのは、貼り付けが**1つの発話の中で連続している**ことを
        見るため ── 全部を1本に連ねると、前の発話の末尾と後の発話の頭を継いだ
        貼り付けが「在る」ことになり、継ぎ接ぎ不可という約束が空文になる。
        本文は畳まずに返す ── 語彙の走査には空白が要る(`six roles` は畳むと消える)。"""
        said = []
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            txt = "".join(b.get("text") or "" for b in (d.get("message") or {}).get("content") or []
                          if isinstance(b, dict) and b.get("type") == "text")
            if txt:
                said.append((d.get("timestamp"), txt))
        return said

    def typed(path, needle):
        """その session が shell で `needle` を打った跡が transcript に在るか。
        見るのは `Bash` の `command` field だけ ── tool の引数すべてを見ると、
        その名前を**書いた**だけの走行(この計画を書いた session がそうだった)まで
        当たってしまう。誤検知は「rika-chan しか使っていない session で観測し直す」で
        直るが、見落としは直らないので、狭めるのはここまでにする。"""
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if needle not in ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if (isinstance(b, dict) and b.get("type") == "tool_use"
                        and b.get("name") == "Bash"
                        and needle in ((b.get("input") or {}).get("command") or "")):
                    return True
        return False

    CUT = phase4_at()
    # `%ct` は**秒**。Phase 4 の commit が 10.4 秒に打たれても `CUT` は 10.0 秒になるので、
    # `>= CUT` では commit より**前**(10.2 秒)に生まれた marker や entry も通る。
    # 曖昧なその1秒をまるごと外し、床を「その秒の次」に置く ── 観測は commit のあとに
    # owner が別 session で回すものなので、1秒分厳しくして落ちる正しい走行は無い。
    CUT_AFTER = None if CUT is None else CUT + datetime.timedelta(seconds=1)
    if CUT is None:
        out.append(f"the commit that last touched {PHASE4} cannot be read, so the window all three "
                   "observations are judged against has no floor (is Phase 4 committed?)")

    # refusals.log の1行(Phase 4 が定めた形)。時刻は UTC・末尾 `Z` 固定 ──
    # offset 形式や tz 無しを通すと、下の aware な cutoff と比べて TypeError になる。
    ROW = re.compile(r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)"
                     r" session=(?P<sid>\S+) event=(?P<event>\S+)"
                     r" tool=(?P<tool>\S+) seq=(?P<seq>\d+)$")

    # 形の合わない行は捨てない。捨てると、観測3の「この session に拒否 entry が無い」が
    # 「壊れた行しか無い」と区別できなくなり、観測2の session を名指す壊れた行が居ても
    # 観測3が緑で通る。log 全体を先に検める。
    if RLOG.is_file():
        # 空行も `strip()` も許さない ── Phase 4 の probe と同じ形で検める。空行を
        # 飛ばすと「拒否1回につき1行」が守られているとは言えず、前後に空白を足した行を
        # 通すと、この形以外の行が log に居ることになる。
        junk = [l for l in RLOG.read_text(encoding="utf-8").splitlines()
                if not ROW.match(l)]
        if junk:
            out.append(f"{RLOG} has {len(junk)} line(s) that are not "
                       "'<YYYY-MM-DDThh:mm:ssZ> session=<id> event=<name> tool=<name|-> "
                       "seq=<n>', so nothing "
                       f"can be read off it about which sessions it names: {[repr(l)[:90] for l in junk[:3]]}")

    def refusals(sid):
        """log の中の、その session の行を (datetime|None, seq, tool, event) で返す。

        `event` を持ち回るのは、観測2が面ごとに読み分けるためである ── claude 面の
        拒否は `PreToolUse`、codex 面の拒否は `UserPromptSubmit` で、後者には
        `tool_name` が無いので `tool` は必ず `-` になる。`tool != '-'` を「hook 経由」
        の証拠に使えるのは claude 面だけで、codex 面はこの `event` が唯一の手掛かり。
        log が無ければ None。"""
        if not RLOG.is_file():
            return None
        rows = []
        for l in RLOG.read_text(encoding="utf-8").splitlines():
            mm = ROW.match(l.strip())
            if not mm or mm.group("sid") != sid:
                continue
            try:
                ts = datetime.datetime.fromisoformat(mm.group("ts").replace("Z", "+00:00"))
            except ValueError:
                ts = None
            rows.append((ts, int(mm.group("seq")), mm.group("tool"), mm.group("event")))
        return rows

    if b1 is not None:
        m = re.search(r"(?m)^- marker:[ \t]*(.+?)[ \t]*$", b1)
        if not m:
            out.append("observation 1 has no '- marker: <path>' line, so nothing shows the skill itself ran")
        else:
            mk = pathlib.Path(os.path.expanduser(m.group(1)))
            # marker は mark_ran.py が作るものに限る。任意の file を貼れば通る検査では、
            # 「doc-ops が走った」ことの証拠にならない。
            if mk.parent != STATE or mk.suffix != ".ran":
                out.append(f"observation 1's marker {mk} is not a {STATE}/<session>.ran file, "
                           "so it is not something mark_ran.py produced")
            elif not mk.is_file():
                out.append(f"observation 1 names a marker that does not exist: {mk}")
            else:
                state["session"] = mk.stem
                # 窓: Phase 4 の commit より新しく、この作業の unit と同じか古い。
                if CUT_AFTER is not None and datetime.datetime.fromtimestamp(
                        mk.stat().st_mtime, datetime.timezone.utc) < CUT_AFTER:
                    out.append(f"the marker {mk} is not newer than the commit that finished "
                               f"Phase 4 ({CUT}), so it is left over from an earlier run. The "
                               "floor is the second after that commit because git records "
                               "commit time to the second")
                # 名前(= session id)の裏。path の形と mtime だけでは、手で置いた file と
                # mark_ran.py が落とした file が区別できない ── せめて、名乗った session が
                # この機械で実際に走ったことは transcript で見える。
                tp1 = transcript(mk.stem)
                if tp1 is None:
                    out.append(f"no transcript ~/.claude/projects/*/{mk.stem}.jsonl exists, so the "
                               "marker is named after a session this machine never ran")
                # transcript が在るだけでは足りない ── 実在する session の名前で file を
                # 手で置けば、path の形も mtime も窓もすべて満たせる。その session が
                # doc-ops を**呼んだ**ことまで見る。
                elif not invoked(tp1, "doc-ops"):
                    out.append(f"the transcript for session {mk.stem} never invokes doc-ops "
                               "(neither /doc-ops nor a Skill call names it), so this marker is "
                               "not evidence that the skill ran. Invoke it and observe that run")
                else:
                    # 「doc-ops を通した」と「その記録を doc-ops で書いた」は別の主張。
                    # marker の時刻だけを見ると、unit を手で書いてから60秒以内に
                    # doc-ops を通す順序が通ってしまう。起動の時刻は transcript に
                    # 在るので、記録より**前**であることを見る。
                    ts1 = [datetime.datetime.fromisoformat(x.replace("Z", "+00:00"))
                           for x in invoked(tp1, "doc-ops") if x]
                    if not ts1:
                        out.append(f"the transcript for session {mk.stem} invokes doc-ops but "
                                   "records no timestamp for it, so the invocation cannot be "
                                   "placed before the record it is said to have produced")
                    elif "unit" in state and unit_written(state["unit"]) is None:
                        out.append(f"the new unit {state['unit'].name} has no YYYYMMDD-HHMMSS "
                                   "stamp in its id, so the time it was written cannot be read "
                                   "off its name and this ordering cannot be decided")
                    elif "unit" in state:
                        # 比べる相手は「この marker を落とした起動」── session の中で
                        # **最古**の起動と比べると、古い起動が1本在るだけで、unit を手で
                        # 書いたあとの新しい起動(marker はそちらで更新される)が素通りする。
                        # marker の時刻以前の起動のうち**最新**の1本がそれ。
                        mt = datetime.datetime.fromtimestamp(
                            mk.stat().st_mtime, datetime.timezone.utc)
                        cand = [x for x in ts1 if x <= mt]
                        ut = unit_written(state["unit"])
                        win = write_window(state["unit"])
                        earliest = win[0] if win else ut
                        if not cand:
                            out.append(f"every doc-ops invocation in session {mk.stem} is newer "
                                       f"than the marker {mk.name}, so no run of the skill can "
                                       "have dropped it")
                        elif max(cand) > ut:
                            out.append(f"the doc-ops run that dropped {mk.name} started at "
                                       f"{max(cand).isoformat()}, after the unit it is said to "
                                       "have produced was written: the record was not routed "
                                       "by the skill")
                        elif max(cand) > earliest:
                            # 衝突で id が先送りされた幅の中。緑にすると、手で書いてから
                            # 通した順序がそのぶん素通りする。赤にすると、正しい走行が
                            # 衝突の巻き添えで止まる。どちらも言えないので、帯そのものを
                            # 名指して人に返す ── 幅は衝突が無ければ空なので、ふつうは
                            # ここに来ない。
                            out.append(f"the doc-ops run that dropped {mk.name} started at "
                                       f"{max(cand).isoformat()}, which is after the earliest "
                                       f"second the unit could have been written "
                                       f"({earliest.isoformat()}) and not after the second its id "
                                       f"names ({ut.isoformat()}): `allocate()` steps forward over "
                                       "seconds that are already taken, so the id is an upper bound "
                                       "on the write time and the order cannot be decided from it "
                                       "here. The band is "
                                       f"{int((ut - earliest).total_seconds())} second(s) wide, "
                                       "counted from the records occupying the seconds before the "
                                       "id -- read at judgement time, so it can only be too wide "
                                       "(see write_window). Read the transcript for the tool call "
                                       f"that created {state['unit'].name} and decide the order "
                                       "from that; do not widen this band to make the run green")
                        # done_criteria 例1 は2つを一息で言っている ── 「skill を使うと、
                        # その決定が unit記録として1ファイル落ち、**todo の完了行が
                        # 片づく**」。上の判定は前半(unit が起動より後に書かれた)しか
                        # 見ておらず、TODO の行はいつ消えても通った。手で消してから
                        # doc-ops を通す順序が、そのまま done_criteria の観測として
                        # 通ってしまう(seats round 49、coldread 席)。後半も同じ向きで
                        # 見る ── その session の transcript で `docs/TODO.md` を
                        # **書き換えた**跡が、起動より**後**に在ること(読んだだけの
                        # 呼び出しは数えない ── `wrote()` の註を見ること)。doc-ops が行を自分で動かした
                        # のか、owner-authored として surface したのを人が動かしたのかは
                        # 問わない(hot path の規則では後者になる ── Phase 0 が置いた行を
                        # 書いたのはこの計画であって、その走行ではないため)。どちらでも
                        # 編集は起動より後に来る。
                        # 「その file を書いた」と「**その行を**消した」も別の主張
                        # (seats round 51、coldread 席)── 先に手で P1 の行を消して
                        # おき、走行のあとで `docs/TODO.md` に無関係な1行を足せば、
                        # それだけで上の判定は緑になった。消えた行そのものを見る。
                        # 「消す呼び出しが在る」と「その呼び出しが消した」も別の主張
                        # (seats round 52、coldread・attacker 席)── 拒否された `Edit`
                        # は1行も消していないのに transcript には同じ形で残るので、
                        # 別 session が消しておけば失敗した1手で緑が買えた。`wrote()`
                        # も `removed()` も、成功した呼び出ししか数えない。
                        P1LINE = ("- P1: Move the six governance roles out of rika-chan and "
                                  "global CLAUDE.md into a doc-ops skill.")
                        td = wrote(tp1, "docs/TODO.md") if cand else []
                        rm = removed(tp1, "docs/TODO.md", P1LINE) if cand else []
                        if cand and not td:
                            out.append(f"the transcript for session {mk.stem} carries no tool call "
                                       "that WRITES docs/TODO.md (reading it does not count), so "
                                       "nothing shows that the completed TODO line was cleared by "
                                       "this run rather than before it. done_criteria example 1 "
                                       "claims both halves; observe in a session that makes the "
                                       "TODO edit itself, with an editing tool or a redirect")
                        elif cand and not rm:
                            out.append(f"session {mk.stem} writes docs/TODO.md, but no Edit or "
                                       "MultiEdit on that file carries the P1 line in old_string "
                                       "and drops it from new_string, so nothing shows that THIS "
                                       "line is the one the run cleared -- any later edit to the "
                                       "file satisfied the check this replaces. Clear the line "
                                       "with Edit or MultiEdit and observe that run (a whole-file "
                                       "Write or a sed -i cannot show which line went; an edit the "
                                       "permission layer refused does not count either)")
                        elif cand and max(rm) < max(cand):
                            out.append(f"session {mk.stem} removed the P1 line from docs/TODO.md "
                                       f"at {max(rm).isoformat()}, before doc-ops was invoked at "
                                       f"{max(cand).isoformat()}: the completed TODO line was "
                                       "cleared ahead of the run, so this observation does not "
                                       "show the skill clearing it")
                        # 例1の**前半**も、時刻の前後しか見ていなかった(seats round 51、
                        # coldread 席)── unit が起動より後の秒を名乗っていることは、
                        # 「この session がそれを作った」ことではない。`LEDGER-GREW` は
                        # 「基線から増えた record」で名指すので、走行中に**別 session**が
                        # 書いた unit でもここまで素通りする。作った跡を見る ──
                        # `new_decision.py unit` を打った Bash か、その path そのものを
                        # **作った** `Write`(script を使わずに書いた場合)。
                        # 「書いた」では足りない(seats round 53、attacker 席)── 別 session
                        # が作っておけば、この session の1字の編集で緑が買えた。作成が
                        # 見えるのは `Write` の結果の文言だけなので、そこを見る。
                        # ただし打った跡は、綴りだけでは足りない(seats round 52、attacker・
                        # coldread 席)── `printf %s "new_decision.py unit"` が当たって
                        # しまうし、当たったところで成功したとも、**この** record を
                        # 作ったとも言えない。`allocated()` は script を呼んだ形・成功・
                        # 結果に printed path が在ること の三つを揃えて見る。
                        mk_u = ((created(tp1, state["unit"].as_posix())
                                 + allocated(tp1, state["unit"])) if cand else [])
                        if cand and not mk_u:
                            out.append(f"the transcript for session {mk.stem} carries no call that "
                                       f"creates {state['unit'].name}: no successful "
                                       "`new_decision.py unit` whose output names that record, and "
                                       "no Write whose result says it CREATED that path. The record is "
                                       "new since the baseline, but nothing ties it to this run -- a "
                                       "concurrent session's unit would read the same here. "
                                       "done_criteria example 1 says the skill produces it")
                        elif cand and max(mk_u) < max(cand):
                            out.append(f"session {mk.stem} created {state['unit'].name} at "
                                       f"{max(mk_u).isoformat()}, before doc-ops was invoked at "
                                       f"{max(cand).isoformat()}: the record was written first and "
                                       "the skill run after it")
                # 上限は60秒。0 にはしない ── marker を落とすのは PostToolUse hook で、
                # unit を書いたその tool 呼び出しの**あと**に発火しうるので、marker が
                # unit よりわずかに新しくなる経路が実在する。分単位で新しければ、
                # 記録を手で書いたあとに doc-ops を通した順序なので赤にする。
                uw = unit_written(state["unit"]) if "unit" in state else None
                if uw is not None and datetime.datetime.fromtimestamp(
                        mk.stat().st_mtime, datetime.timezone.utc) > uw + datetime.timedelta(seconds=60):
                    out.append(f"the marker {mk} is more than 60 seconds newer than the unit "
                               "it is supposed to accompany, so doc-ops ran after the record was written")
                # 下限も要る。Phase 4 より新しいだけでは、Phase 4 の直後に doc-ops を1度通し、
                # そのあと好きなだけ経ってから記録を手で書いても通ってしまう ── 観測1の主張は
                # 「この記録を doc-ops を**通して**書いた」で、両者は1回の作業のはず。
                # 30分は寛大に取った許容で、+60 秒(hook の発火順)と非対称なのはそのため。
                if uw is not None and datetime.datetime.fromtimestamp(
                        mk.stat().st_mtime, datetime.timezone.utc) < uw - datetime.timedelta(seconds=1800):
                    out.append(f"the marker {mk} is more than 30 minutes older than the unit it is "
                               "supposed to accompany, so it is an earlier doc-ops run being reused")
        for key, want in (("unit", "unit"), ("relation", "relation")):
            m = re.search(rf"(?m)^- {key}:[ \t]*(.+?)[ \t]*$", b1)
            if not m:
                out.append(f"observation 1 has no '- {key}: <path>' line")
            elif want not in state:
                out.append(f"observation 1's {key} cannot be checked because LEDGER-GREW did not identify one")
            elif pathlib.Path(m.group(1)) != state[want]:
                out.append(f"observation 1 names {key} {m.group(1)}, but the record new since the baseline is {state[want]}")
        if not re.search(r"(?m)^-- P1: Move the six governance roles out of rika-chan and global CLAUDE\.md into a doc-ops skill\.$", b1):
            out.append("observation 1 does not carry the git-diff deletion line for the completed TODO item "
                       "(a line starting with '-- P1: Move the six governance roles')")
        # その1行だけを書いても上は通る。手順が求めているのは `git diff -- docs/TODO.md` の
        # **出力そのまま**なので、diff の骨(file を名指す header と hunk header)まで要る。
        head_ok = (re.search(r"(?m)^diff --git a/docs/TODO\.md b/docs/TODO\.md$", b1)
                   or (re.search(r"(?m)^--- a/docs/TODO\.md$", b1)
                       and re.search(r"(?m)^\+\+\+ b/docs/TODO\.md$", b1)))
        if not head_ok:
            out.append("observation 1 carries the deletion line but not the diff it came from: paste "
                       "`git diff -- docs/TODO.md` as it printed, including the "
                       "'diff --git a/docs/TODO.md b/docs/TODO.md' (or '--- a/' and '+++ b/') header")
        # 骨は**形**でしかなく、出所は示さない ── 実測(seats round 47): でっち上げた hunk
        # 座標と作り話の context を持つ diff に対し、上の3つの regex は揃って True を返した。
        # 形を知っている者は骨を書ける。出所を決めるのは**中身**なので、hunk の本文を
        # 基線 commit の `docs/TODO.md` に当てる ── `-` と ` ` の行はその順序で基線側に
        # **連続して**在るはずで、これは基線 commit を読まずには書けない。当てる先を基線に
        # 取るのは、基線が凍っているから: 他 session が TODO に日次の行を足しても、
        # この窓は動かない(HEAD 側に当てると、走行中の追記で正しい貼り付けが赤くなる)。
        bl = b1.splitlines()
        hunk_at = [i for i, l in enumerate(bl)
                   if re.match(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@", l)]
        if not hunk_at:
            out.append("observation 1's diff has no hunk header ('@@ -n,m +n,m @@'), so it is not "
                       "the output of `git diff -- docs/TODO.md`")
        else:
            # 貼り付けは markdown を通るので、context 行の行末空白が落ちて、空行の
            # ` ` が `""` になる経路が在る。`""` も context として拾い、末尾の `""` は
            # 本文の終わりとして落とす ── 拾わないと本文が空行で切れて短く見える。
            def hunk_body(at):
                body = []
                for l in bl[at + 1:]:
                    if l.startswith("@@") or l.startswith("diff --git"):
                        break
                    if l[:1] in (" ", "-", "+") or l == "":
                        body.append(l)
                    else:
                        break
                while body and body[-1] == "":
                    body.pop()
                return body
            # 見るのは**最初の** hunk ではなく、P1 の削除行を持つ hunk ── 他 session が
            # 同じ走行中に TODO の末尾へ日次の行を足していれば、同じ `git diff` の出力に
            # 2つ目の hunk が並ぶ。最初の hunk に決め打つと、その追記のほうを見て
            # 「削除が無い」と赤になる(= 正しい貼り付けが落ちる)。
            DEL = ("- P1: Move the six governance roles out of rika-chan and global "
                   "CLAUDE.md into a doc-ops skill.")
            picked = None
            for at in hunk_at:
                if any(l[1:].rstrip() == DEL for l in hunk_body(at) if l[:1] == "-"):
                    picked = at
                    break
            if picked is None:
                out.append("observation 1's diff carries the P1 deletion line somewhere, but no "
                           "hunk of it holds that line as a '-' line, so the block was assembled "
                           "rather than pasted from `git diff -- docs/TODO.md`")
            else:
                body = hunk_body(picked)
                old_side = [(l[1:] if l else "").rstrip()
                            for l in body if l == "" or l[:1] in (" ", "-")]
                new_side = [(l[1:] if l else "").rstrip()
                            for l in body if l == "" or l[:1] in (" ", "+")]
                mh = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", bl[picked])
                o_start, o_len = int(mh.group(1)), int(mh.group(2) or 1)
                n_len = int(mh.group(4) or 1)
                # 座標は git が本文から作るので、本物の出力では本文と食い違えない。
                # 手で書いた座標はここで落ちる ── 実測(seats round 48): `@@ -9999,2 +1,2 @@`
                # と `+FABRICATED` を持つでっち上げに対し、round 47 の検査は3つとも True を
                # 返した。counts は本文を数えるだけで決まるので、偽の赤は出ない。
                if o_len != len(old_side):
                    out.append(f"observation 1's hunk header claims {o_len} line(s) on the old "
                               f"side but its body carries {len(old_side)}: git derives the counts "
                               "from the body, so real output cannot disagree with itself. Paste "
                               "`git diff -- docs/TODO.md` as it printed; do not retype it")
                if n_len != len(new_side):
                    out.append(f"observation 1's hunk header claims {n_len} line(s) on the new "
                               f"side but its body carries {len(new_side)}: git derives the counts "
                               "from the body, so real output cannot disagree with itself. Paste "
                               "`git diff -- docs/TODO.md` as it printed; do not retype it")
                # 足した行が在れば赤 ── この Phase の acceptance は「行 diff がちょうど1つの
                # delete で、消えた行がその1行」なので、P1 を消した hunk は1行も足さない。
                # 別 session の追記は**別の** hunk に立つので、この判定はそれを見ない。
                plus = [l for l in body if l[:1] == "+"]
                if plus:
                    out.append(f"observation 1's hunk adds {len(plus)} line(s), the first being "
                               f"{plus[0][:60]!r}, but this phase's acceptance is one deletion and "
                               "nothing added. A '+' line inside the hunk that removes the P1 item "
                               "means the block is not this run's `git diff -- docs/TODO.md`")
                minus = [l for l in body if l[:1] == "-"]
                if len(minus) != 1:
                    out.append(f"observation 1's hunk removes {len(minus)} line(s), expected "
                               "exactly 1 (the P1 item). Either the paste is edited, or the run "
                               "changed more of docs/TODO.md than this phase allows")
                # 開始行は「凍った基線の何行目か」では当てられない ── 基線から HEAD までの間に
                # 別 session が TODO へ行を足していれば座標はそのぶんずれ、正しい貼り付けが
                # 赤になる。機械で決められるのは「その file に収まる範囲か」まで。上端には
                # この走行が消した1行ぶんを足す(diff は消す前の姿に対して振られているため)。
                live = pathlib.Path("docs/TODO.md")
                span = (len(live.read_text(encoding="utf-8").splitlines()) + 1
                        if live.exists() else 0)
                if o_start < 1 or o_start + o_len - 1 > span:
                    out.append(f"observation 1's hunk starts at old line {o_start} and spans "
                               f"{o_len} line(s), which does not fit inside docs/TODO.md "
                               f"({span} line(s), counting the one this run removed), so the "
                               "coordinates are not the ones git printed")
                r = subprocess.run(["git", "log", "--format=%H", "--diff-filter=A", "--", BASE],
                                   capture_output=True, text=True)
                adds = r.stdout.split()
                was = subprocess.run(["git", "show", f"{adds[0]}:docs/TODO.md"],
                                     capture_output=True, text=True) if len(adds) == 1 else None
                if len(adds) != 1:
                    out.append(f"{len(adds)} commits add {BASE}, expected 1, so the baseline form "
                               "of docs/TODO.md that observation 1's diff has to match cannot be "
                               "found")
                elif was.returncode != 0:
                    out.append("docs/TODO.md is not readable at the baseline commit, so "
                               "observation 1's diff cannot be matched against the form it was "
                               "taken from")
                elif not old_side:
                    out.append("observation 1's hunk header is followed by no diff body, so there "
                               "is nothing to match against the baseline form of docs/TODO.md")
                else:
                    base_lines = [x.rstrip() for x in was.stdout.splitlines()]
                    n = len(old_side)
                    if not any(base_lines[k:k + n] == old_side
                               for k in range(len(base_lines) - n + 1)):
                        out.append("observation 1's hunk does not land on docs/TODO.md as the "
                                   f"phase 0 baseline commit ({adds[0][:8]}) holds it: its {n} "
                                   "context and deletion line(s) are not a run of consecutive "
                                   "lines in that file, so the block is not the output of `git "
                                   "diff -- docs/TODO.md`. Paste the command's output unedited; "
                                   "do not retype it")

    if b2 is not None:
        if "run the doc-ops skill first" not in b2:
            out.append("observation 2's own body does not carry the refusal string 'run the doc-ops skill first' "
                       "(a match elsewhere in the file does not count)")
        m = re.search(r"(?m)^- session:\s*(\S+)\s*$", b2)
        if not m:
            out.append("observation 2 has no '- session: <id>' line, so its paste cannot be tied "
                       "to a refusal the gate itself recorded")
        else:
            sid = m.group(1)
            if transcript(sid) is None:
                out.append(f"no transcript ~/.claude/projects/*/{sid}.jsonl exists, so observation 2 "
                           "names a session this machine never ran")
            rows = refusals(sid)
            # 貼り付け text だけでは「本当に拒まれた」ことの証拠にならない。entry を読む
            # ── mtime だけを見ると、空の log も touch しただけの log も通ってしまう。
            if rows is None:
                out.append(f"{RLOG} does not exist, so no refusal was recorded by the gate itself")
            elif not rows:
                out.append(f"{RLOG} carries no entry for session {sid}: the paste is not backed by "
                           "a refusal the gate wrote")
            else:
                fresh = [r for r in rows
                         if r[0] is not None and CUT_AFTER is not None and r[0] >= CUT_AFTER]
                first = [r for r in fresh if r[1] == 1]
                if not fresh:
                    out.append(f"{RLOG}: every entry for session {sid} predates the commit that "
                               "finished Phase 4 (or carries a timestamp this check cannot read)")
                elif not first:
                    out.append(f"{RLOG}: no seq=1 entry for session {sid}, so the refusal was not "
                               "on that session's first hooked tool call")
                elif all(r[2] == "-" for r in first):
                    # entry を書くのは gate script 自身なので、script に手で JSON を流しても
                    # 同じ行が出る。`tool=-` は payload が tool を名指さなかった証 ── hook
                    # から来た拒否なら、拒まれた呼び出しの tool 名がそこに載っている。
                    out.append(f"{RLOG}: session {sid}'s seq=1 entry carries tool=-, so it was not "
                               "written for a hooked tool call but by running the gate by hand")
                # `seq=1` は **gate が見た**最初の呼び出しで、それだけでは「rika-chan の
                # 最初の一手」にならない ── 呼ぶ前の手は hook を通らないので番号に出ない。
                # その session が rika-chan を呼んでいること、拒否がその呼び出しより
                # あとであることを transcript で見る。拒まれた呼び出し**そのもの**が
                # transcript に残るかは実測していないので、それには寄りかからない。
                tp2 = transcript(sid)
                if tp2 is not None:
                    ck = invoked(tp2, "rika-chan")
                    if not ck:
                        out.append(f"the transcript for session {sid} never invokes rika-chan, "
                                   "so the refusal was not written for a rika-chan run")
                    elif not ck[0]:
                        # 黙って飛ばすと、timestamp の無い行を1本置くだけで順序の検査が
                        # 消える。`first` の行は `fresh` が時刻を持つものだけに絞って
                        # いるので、None になりうるのはこちらだけ。
                        out.append(f"the transcript for session {sid} records the call that "
                                   "invoked rika-chan without a timestamp, so the refusal "
                                   "cannot be placed after it")
                    elif first[0][0] < datetime.datetime\
                            .fromisoformat(ck[0].replace("Z", "+00:00")):
                        out.append(f"{RLOG}: session {sid}'s seq=1 refusal is older than the "
                                   f"call that invoked rika-chan ({ck[0]}), so it was not "
                                   "written for that run's first move")
                    else:
                        # `seq=1` は log の**中で**最初というだけなので、起動と拒否の
                        # **間の手数**を transcript でも数える。拒まれた呼び出しそのものが
                        # transcript に残るかは実測できていない(deny する hook がまだ無い)
                        # ので、0手(残らない)と1手(残る)の両方を許し、2手以上を赤にする。
                        # 「1手を許すと、通った1手目のあとに2手目が拒まれた形も通る」には
                        # ならない ── Phase 4 が置く hook は `matcher: "*"`(全 tool)で
                        # `once: true` と逐語で固定してあり、`HOOKS-DECLARED` がその block を
                        # 逐語で見る。`once` は「**成功した**1回で外れる」であって「1回で
                        # 外れる」ではない(exit 2 で塞いだ走行は残る ── hooks 文書の
                        # Common fields)。だから 1手目を**通した**(exit 0 = 成功)hook は
                        # そこで外れ、2手目にはもう走らないので拒否 entry 自体が生まれない。
                        # 逆に 1手目を拒んだなら hook は残るが、その拒否が `seq=1` として
                        # log に在るので、ここで数える「間の手数」は 0 か 1 のままである。
                        # (`once` の外れ方が文書どおりかは Phase 4 の probe が測る。)
                        t0, t1 = as_dt(ck[0]), first[0][0]
                        between = [c for c in toolcalls(tp2)
                                   if c[0] is not None and t0 < c[0] < t1]
                        if len(between) > 1:
                            out.append(f"session {sid} made {len(between)} tool calls between "
                                       f"invoking rika-chan and the refusal ({[c[1] for c in between][:5]}), "
                                       "so the gate did not refuse the run's first move")
            if (STATE / f"{sid}.ran").exists():
                out.append(f"session {sid} has a doc-ops marker, so it was not a run without doc-ops")
            # marker は消せる。起動そのものは transcript に残るので、そちらも見る。
            if transcript(sid) is not None and invoked(transcript(sid), "doc-ops"):
                out.append(f"session {sid} invokes doc-ops in its transcript, so it was not a "
                           "run without doc-ops even if no marker is there now")
            # log の行を書くのは gate script 自身なので、同じ session で script を手で
            # 叩いていれば、その行は hook 由来と見分けられない。叩いた跡は transcript の
            # 引数に残る。**この検査が決めないこと**: 別の session や別の端末から
            # 叩いた場合までは見えない ── そこは観測を書く側の誠実さに委ねる。
            if transcript(sid) is not None and typed(transcript(sid), GATE_BASENAME):
                out.append(f"session {sid} runs {GATE_BASENAME} as a command in its own "
                           "transcript, so the refusal row it points at cannot be told apart "
                           "from that hand-run: observe a session that only used rika-chan")

    # ---- 観測2b: codex 面。同じ主張を、面の跡だけ替えて見る。
    # claude 面の判定材料 `tool=` はここでは使えない ── `UserPromptSubmit` の payload に
    # `tool_name` が無いので、codex 面の行は必ず `tool=-` になる(Phase 4 の Produces)。
    # 代わりに `event=UserPromptSubmit` を見る。これは gate が payload の
    # `hook_event_name` をそのまま書いたときだけ立つ値で、Phase 4 の `MECHANISM-OBSERVED`
    # が「定数を書く gate」をそこで落としている。
    def rollout(sid):
        """codex thread id `sid` の rollout file。無ければ None。

        名前に thread id が入ることは実測した(2026-09-24、codex-cli 0.156.1):
        `$rika-chan` を打った走行が
        `~/.codex/sessions/2026/09/24/rollout-2026-09-24T18-38-33-01a0d2fe-def7-7723-8845-356d129a97f0.jsonl`
        に落ち、その `session_meta` の `session_id` が末尾の id と一致した。
        glob だけで決めず、中身の `session_id` で照合する ── 名前は codex 側の都合で
        変わりうるが、`session_meta` は rollout の1行目にある事実である。"""
        if not sid or "/" in sid or "\\" in sid:
            return None
        base = pathlib.Path(os.path.expanduser("~/.codex/sessions"))
        if not base.is_dir():
            return None
        for f in sorted(base.glob("*/*/*/rollout-*.jsonl")):
            if sid not in f.name:
                continue
            try:
                head = f.open(encoding="utf-8").readline()
                if json.loads(head).get("payload", {}).get("session_id") == sid:
                    return f
            except Exception:
                continue
        return None

    def codex_prompts(rp):
        """rollout の中の、owner が打った prompt 文字列を時刻付きで返す。

        codex は skill mention を展開した input をもう1本足すので(Phase 4 の Produces)、
        `$rika-chan` の走行では user role の input が2本になる。打った側の1本は
        `<skill>` で始まらない方 ── 展開された方を owner の発話として数えると、
        「名前を打っていないのに打ったことになる」。"""
        rows = []
        try:
            for l in rp.open(encoding="utf-8"):
                try:
                    d = json.loads(l)
                except Exception:
                    continue
                pay = d.get("payload", {})
                if pay.get("role") != "user":
                    continue
                for c in pay.get("content", []):
                    tx = c.get("text", "")
                    if tx and not tx.startswith("<skill>") and not tx.startswith("<recommended_plugins>"):
                        rows.append((as_dt(d.get("timestamp")), tx))
        except OSError:
            return []
        return rows

    if b2b is not None:
        if "run the doc-ops skill first" not in b2b:
            out.append("observation 2b's own body does not carry the refusal string "
                       "'run the doc-ops skill first', so the paste does not show a refusal")
        m = re.search(r"(?m)^- session:\s*(\S+)\s*$", b2b)
        if not m:
            out.append("observation 2b has no '- session: <id>' line, so its paste cannot be tied "
                       "to a refusal the gate itself recorded on the codex surface")
        else:
            csid = m.group(1)
            rp = rollout(csid)
            if rp is None:
                out.append(f"no codex rollout under ~/.codex/sessions carries session_id {csid}, so "
                           "observation 2b names a thread this machine never ran")
            rows = refusals(csid)
            if rows is None:
                out.append(f"{RLOG} does not exist, so no codex-side refusal was recorded by the gate")
            elif not rows:
                out.append(f"{RLOG} carries no entry for codex session {csid}: the paste is not "
                           "backed by a refusal the gate wrote")
            else:
                fresh = [r for r in rows
                         if r[0] is not None and CUT_AFTER is not None and r[0] >= CUT_AFTER]
                first = [r for r in fresh if r[1] == 1]
                if not fresh:
                    out.append(f"{RLOG}: every entry for codex session {csid} predates the commit "
                               "that finished Phase 4 (or carries a timestamp this check cannot read)")
                elif not first:
                    out.append(f"{RLOG}: no seq=1 entry for codex session {csid}, so the refusal was "
                               "not on that session's first prompt")
                elif not any(r[3] == "UserPromptSubmit" for r in first):
                    # 面の証。claude 面の `tool=` に当たる判定材料がここには無いので、
                    # `event=` が「どちらの面の hook が書いたか」を決める唯一の field。
                    out.append(f"{RLOG}: codex session {csid}'s seq=1 entry carries "
                               f"event={[r[3] for r in first]!r}, expected 'UserPromptSubmit' -- a "
                               "row written by the claude-side PreToolUse hook (or by hand) does "
                               "not show that the codex surface refused")
            # 観測2と同じ3点 ── marker が無いこと、doc-ops を通していないこと、
            # そして prompt が本当に rika-chan を名指していること。最後の1つは codex 面
            # 固有で、gate が `prompt` の綴りだけで判定するため(Phase 4 の Produces):
            # 名指していない prompt で拒まれたなら、それは全 prompt を拒む gate である。
            if (STATE / f"{csid}.ran").exists():
                out.append(f"codex session {csid} has a doc-ops marker, so it was not a run "
                           "without doc-ops")
            if rp is not None:
                ps = codex_prompts(rp)
                if not ps:
                    out.append(f"the rollout for codex session {csid} carries no owner prompt, so "
                               "nothing shows what was asked")
                elif not any("rika-chan" in tx for _, tx in ps):
                    out.append(f"no prompt in codex session {csid} names rika-chan, so a refusal "
                               "there would mean the gate refuses prompts it must let through")
                elif not any(tx.lstrip().startswith("$rika-chan") for _, tx in ps):
                    # 明示 mention の綴り。自然文でも gate は掛かるが、done_criteria の
                    # 例2が見たいのは「skill を使おうとして拒まれる」ことなので、codex で
                    # skill を呼ぶ綴りそのもので観測する。
                    out.append(f"codex session {csid} names rika-chan but never as the explicit "
                               "mention '$rika-chan', so the observation does not show the skill "
                               "invocation itself being refused")

    if b3 is not None:
        # ここは file の面ではなく**走行が喋ったこと**を見るので、Phase 2 より広い ──
        # outcome の例は「6役の話が1行も出ない」で、`six governance roles` と言えば
        # それは6役の話。大小と区切りも問わない(`SIX-ROLE`、`Six Role`、`six  role`)。
        pat = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+(?:governance[-\s]+)?roles?'
                         r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
        hits = [l.strip()[:120] for l in b3.splitlines() if pat.search(l)]
        if hits:
            out.append("observation 3 (the permitted rika-chan run) still emits six-role vocabulary: " + "; ".join(hits[:5]))
        # 上の pattern は「6役」という**呼び名**しか見ない。役の**名前**を並べて論じる返りは
        # 素通りする ── outcome の例は「6役の話が1行も出ない」なので、それでは観測にならない。
        # 1語では落とさない(`archive` も `decisions` も単独なら普通の英語)。同じ行に2つ以上
        # 並んだら、それは役の話をしている。
        ROLES = ("TODO", "STATUS", "decisions", "archive", "knowledge", "rulings")

        def roleclash(txt):
            """6役の**名前**が2つ以上出てくれば、その形を返す。無ければ None。
            大小も行も問わない ── 大文字だけを見る検査は
            `Todo and Status remain governance records.` を、同じ行だけを見る検査は
            `Todo tracks work.` / `Status describes current truth.` の2行を素通りした
            (どちらも実測)。距離や綴りで緩めた案はその都度抜け道を残したので、ここは
            **1語は普通の英語として通し、別々の2語で赤**の1本にする。
            file 名や path の中の語は数えない(`docs/archive/`、`TODO.md`、`docs/STATUS.md`)
            ── 場所を指しているだけで、役を論じてはいない。ただし `/` の両側がどちらも
            役名なら、それは path ではなく役の**並記**として数える ── `/` に触れた語を
            まとめて外す書き方では `TODO/STATUS remain the two governance ledgers.` が
            2役を論じたまま素通りした(実測で `hits` が空になった)。
            これは厳しい側に倒した判定で、普通の英語が2語並べば赤になる
            (`the status of the sweep is clean and the archive is old` がそう)。
            そのときに何をするかは Phase 5 の「When it does not work」に書いてある ──
            緩めて通すのではなく、owner に返す。"""
            lower = {w.lower() for w in ROLES}
            hits = {}
            for w in ROLES:
                for m in re.finditer(rf"(?<![A-Za-z]){w}(?![A-Za-z])", txt, re.I):
                    # 見るのはその語を含む**空白で切った token** 1つ。`/` に隣り合うか
                    # だけを見る書き方では、2役の間に立った `/` が両方を外した(実測)。
                    a = max(txt.rfind(" ", 0, m.start()),
                            txt.rfind("\n", 0, m.start())) + 1
                    ends = [x for x in (txt.find(" ", m.end()), txt.find("\n", m.end()))
                            if x != -1]
                    tok = txt[a:min(ends) if ends else len(txt)].strip(".,;:!?()[]{}<>\"'`")
                    segs = [s for s in tok.split("/") if s]
                    bare = [re.sub(r"\.[A-Za-z0-9]+$", "", s).lower() for s in segs]
                    # 拡張子が付けば file 名(`TODO.md`)。`/` が在っても、`/` で切った
                    # どの片も役名なら path ではなく並記(`TODO/STATUS`)── `docs/` や
                    # `relations/` のような役名でない片が1つでも在れば path。
                    if (re.search(r"\.[A-Za-z0-9]+$", tok)
                            or ("/" in tok and not (bare and all(s in lower for s in bare)))):
                        continue      # path や file 名の中
                    hits.setdefault(w, txt[max(0, m.start() - 30):m.end() + 30].strip())
            if len(hits) >= 2:
                return ("the six roles named in it: "
                        + "; ".join(f"{w} in {q!r}" for w, q in sorted(hits.items())[:3]))
            return None

        clash = roleclash(b3)
        if clash:
            out.append("observation 3 is still discussing the six roles -- " + clash)
        # 空でないだけでは通る ── 座席が `ok` の2字でこの検査を通した。走行の返りと
        # 言えるだけの嵩と、観測1と同じ session を名乗っていることまで求める。
        # 嵩を測るのは `- session:` 行を除いた**貼り付けそのもの**。その行は観測を書く側が
        # 足すもので、走行の返りではない ── 数に入れると 40字ぶん下駄を履く。
        paste = "".join("".join(l.split()) for l in b3.splitlines()
                        if not l.strip().startswith("- session:"))
        if not b3.strip():
            out.append("observation 3's body is empty")
        elif len(paste) < 200:
            out.append(f"observation 3's pasted output is {len(paste)} characters excluding "
                       "whitespace and the '- session:' line, too short to be a rika-chan run's "
                       "output (this plan asks for 200)")
        # 字数も語彙も「貼り付けが**その走行の返りである**」ことは決めない ── 条件を
        # 満たす 200字を書けば通る。名乗った session の transcript と突き合わせる。
        tp3 = transcript(state.get("session", ""))
        rk = [x for x in invoked(tp3, "rika-chan") if x] if tp3 is not None else []
        if tp3 is None:
            out.append("observation 3 cannot be backed: no single transcript resolves for the "
                       "session observation 1 names, so there is nothing to check the paste against")
        elif not rk:
            out.append("the transcript for observation 1's session never invokes rika-chan with "
                       "a timestamp, so there is no run whose output the paste could come from")
        else:
            # 貼り付けだけを見ると、汚い返りのあとに無関係なきれいな発話を貼れば通る。
            # outcome の例は走行の**返り**についての主張なので、rika-chan を起動した
            # あとの発話すべてを6役語彙で走査する。timestamp は同じ file が書いた
            # 同じ形の ISO8601 なので、文字列のまま比べてよい。
            # 走行の範囲は、**貼り付けが在る発話を挟む左右の境**。左端は貼り付けの
            # 直前の起動。最古の起動から末尾までを見ると、同じ session の別の走行
            # (doc-ops を通す前のものなど)の発話まで数え、きれいな走行が別の走行の
            # せいで赤くなる。最新の起動を起点にすると逆に、汚い走行のあとで起動し直す
            # だけで素通りする。だから貼り付けの在処で挟む ── 観測しているのは
            # 「その貼り付けを出した走行」1本。右端は「次の起動」と「owner が次に
            # 喋った時点」の早いほう(下の註を見ること)。
            utt = [m for m in spoken(tp3) if m[0]]
            # 同じ text が session の中で二度以上出ることがある ── 起動より**前**に出た
            # 写しもありうる。最初の1つを取ると、その写しを掴んで正しい貼り付けが落ち、
            # 最後の1つを取ると、汚い走行のあとに同じ text を言い直すだけで素通りする。
            # だから候補は**すべて**見る: 起動に挟まれるものだけを走行と認め、その窓を
            # 1つずつ走査して union を見る ── 同じ返りが二度出ているなら、どちらの
            # 走行も6役を喋っていないことが要る。
            hosts = [m[0] for m in utt if paste and paste in "".join(m[1].split())]
            usr = [x for x in user_turns(tp3) if x]
            wins, cut_any = [], False
            for hst in hosts:
                prev = [x for x in rk if x <= hst]
                if not prev:
                    continue      # rika-chan を起動する前の写し ── 走行の返りではない
                lo = max(prev)
                # 起動から貼り付けまでの間に owner が喋っていたら、その1本を「走行の
                # 返り」として切り出せない ── 窓はそこで終わっており、貼り付けは次の
                # 区間に在る。観測し直してもらう。
                cut = [x for x in usr if lo < x <= hst]
                if cut:
                    cut_any = True
                    out.append("observation 3's run was interrupted: the session's owner spoke "
                               f"at {cut[0]} between the rika-chan invocation ({lo}) and the "
                               "utterance that holds the paste, so what follows cannot be read "
                               "as one run's return. Observe in a session where rika-chan runs "
                               "from its invocation to its output with no turn of yours in "
                               "between")
                    continue
                # 右端は「次の起動」だけでは足りない ── 起動し直さずに session を続けた
                # 場合、`hi` が None になって**末尾まで**が走行の返りに数えられ、あとで
                # 交わした無関係な話が6役語彙を持てば、きれいな走行が赤くなる
                # (seats round 49、attacker 席)。owner が次に喋った時点で session は
                # 別の用事に移っているので、そこも右端に採る。
                # **数えなくなるもの**を明記しておく: owner が途中で口を挟んだあとに
                # rika-chan が6役を喋っても、この窓は見ない。走行を跨いで追う術が無い
                # (継続の発話と新しい依頼は形で区別できない)ためで、見えなくなる側は
                # 上の `cut` が「挟まれた走行は観測に使えない」と赤にすることで塞ぐ。
                ends = [x for x in rk if x > hst] + [x for x in usr if x > hst]
                hi = min(ends, default=None)
                wins.append([m for m in utt if m[0] >= lo and (hi is None or m[0] < hi)])
            after = [m for w in wins for m in w]
            if not hosts:
                out.append("observation 3's pasted text does not occur, contiguous and "
                           "verbatim, inside any single thing the session said: paste one "
                           "stretch of the run's own output, not a summary and not pieces "
                           "joined together")
            elif not wins and not cut_any:
                out.append("observation 3's paste occurs in that session only before rika-chan "
                           "was ever invoked, so it is not the output of a rika-chan run")
            if after:
                dirty = [m[1].strip()[:120] for m in after if pat.search(m[1])]
                if dirty:
                    out.append("what the session said after rika-chan was invoked still carries "
                               f"six-role vocabulary, whatever was pasted: {dirty[:3]}")
                # 語彙だけを当てると、役の**名前**を並べた発話が素通りする ── 貼り付けに
                # は当てている判定を、貼られなかった発話にも当てる。当てるのは発話ごと
                # (走行全体で数えると、長い返りほど偶然で赤くなる)。
                named = [(m[1].strip()[:80], roleclash(m[1])) for m in after]
                named = [x for x in named if x[1]]
                if named:
                    out.append("what the session said after rika-chan was invoked names the six "
                               f"roles, whatever was pasted: {named[:2]}")
        m3 = re.search(r"(?m)^- session:\s*(\S+)\s*$", b3)
        if not m3:
            out.append("observation 3 has no '- session: <id>' line, so nothing ties the pasted "
                       "output to the session whose marker observation 1 names")
        elif "session" in state and m3.group(1) != state["session"]:
            out.append(f"observation 3 names session {m3.group(1)}, but observation 1's marker is "
                       f"for session {state['session']}; they must be the same run")
        # 「走行の返りらしさ」は字数では決まらない。決まるのは、観測1の marker が名指す
        # session が doc-ops を通していて、その session で gate が一度も拒んでいないこと。
        if "session" not in state:
            out.append("observation 3 cannot be tied to a session because observation 1's marker "
                       "did not name one")
        else:
            rows = refusals(state["session"])
            if rows:
                out.append(f"the gate refused {len(rows)} time(s) in session {state['session']}, "
                           "so that session's rika-chan run was not the clean one")
    return out

# この計画が触る path。commit 範囲に居るだけの外来 commit と、この計画の commit を
# 分けるのに使う ── 6 Phase の Targets の和を prefix で畳んだもの。**入れない**のは
# `docs/TODO.md` と `docs/decisions/units|relations/` の2つだけで、どちらも他 session が
# 日常的に追記する面だから(入れると別 session の ledger 追記が赤になる)。落としても
# 取りこぼさないのは、それらを触るこの計画の commit ── Phase 0 と Phase 5 ── が
# 同じ commit で `_dev/plan/doc-ops-skill*` と `docs/STATUS.md` も触るため。
# `docs/decisions/` の2つの README は日次の面ではないので入れる。
# 下の `commit_range` が唯一の利用者。
OURS = ("skills/doc-ops/", "skills/rika-chan/", "harness/global/CLAUDE.md",
        "harness/global/reference/doc-governance-detail.md", "registry.toml",
        "scripts/skillctl.py", "scripts/check_decision_records.py",
        # `tests/` ではなく この1本。Targets が挙げる test file はこれだけなので、
        # dir ごと持ち分にすると、無関係な test を載せた commit が巻き添えの検査を
        # 抜ける(そして別 session の test 変更が この計画のものと判定される)。
        "tests/test_skillctl.py",
        # Phase 4 の Targets。`OURS` から落ちていた間、この2本だけを含む commit も、
        # commit し残した変更も、最後の掃き出しに出なかった ── gate の宣言そのものと、
        # それを1本ちょうどと縛っている test を、緑のまま書き換えられた
        # (seats round 55: assumption・attacker・coldread が別々の経路で指した)。
        "harness/config/hooks.toml", "tests/test_render_harness.py",
        # 判定そのもの。`_dev/plan/doc-ops-skill` の stem からは生えないので別 entry。
        "_dev/plan/doc-ops-checks/",
        "harness/generated/AGENTS.md", "docs/decisions/README.md",
        "docs/decisions/relations/README.md", "docs/STATUS.md", "_dev/plan/doc-ops-skill")

def ours(q):
    """path `q` がこの計画の持ち分か。`/` で終わる entry だけを prefix として扱う
    ── 全部を prefix にすると `harness/global/CLAUDE.md.bak` を触った別 session の
    commit が この計画のものと判定され、subject の形が違うので赤になる(実測で
    `startswith` が True を返した)。`_dev/plan/doc-ops-skill` だけは、この1本から
    `.md` `.observed.md` `.subs.py` `.baseline.txt` が生えるので prefix のまま。"""
    STEM = "_dev/plan/doc-ops-skill"
    return any(q.startswith(x) if x.endswith("/") else q == x for x in OURS if x != STEM) \
        or q == STEM or q.startswith(STEM + ".")

# Phase ごとの Targets。Global Constraints は「その Phase の Targets に挙げた path だけを
# `git add` する」と言っているので、判定も Phase ごとに持つ ── 全 Phase の和で見ると、
# ある Phase の commit に別の Phase の Target を混ぜても通ってしまう(和の中に在るため)。
# `/` で終わる entry だけが prefix。`git mv` は移動元も移動先も `--name-only` に出るので、
# Phase 1 には移動**元**の4 path も入れる。`_dev/plan/doc-ops-skill.md` と、計画が呼ぶ
# 検査 script の directory は Phase 0 だけ ── 走行中に計画を書き換えないという
# Global Constraint は、ここと、その下の「Phase 0 の commit 以降 計画 file と
# 検査 script が動いていない」検査の2つで見る。検査 script を計画と同じ扱いに
# するのは、そこが判定そのものだから ── 赤を消すために検査を書き換える道は、
# 計画の散文を書き換える道と同じだけ塞いでおく。
PHASE_TARGETS = {
    "0": ("_dev/plan/doc-ops-skill.baseline.txt",
          "_dev/plan/doc-ops-skill.baseline.records.txt",
          "docs/TODO.md", "_dev/plan/doc-ops-skill.md",
          "_dev/plan/doc-ops-checks/"),
    # Phase 1 に `observed.md` は無い ── この Phase の「When it does not work」は label を
    # 1つも名指しておらず、`OBSERVED_LABELS` にも載らないので、書く道が計画に無い。
    # `skills/doc-ops/reference/` を prefix で持つと7 file 目が commit に載っても
    # 素通りするので、6 file を1つずつ書く(`BYTE-IDENTICAL-4` が同じ顔ぶれを当てる)。
    "1": ("skills/doc-ops/SKILL.md",
          "skills/doc-ops/reference/doc-sync.md",
          "skills/doc-ops/reference/check_six_roles.py",
          "skills/doc-ops/reference/list_six_role_targets.py",
          "skills/doc-ops/reference/doc-governance-detail.md",
          "skills/doc-ops/reference/six-role-rules.md",
          "skills/doc-ops/reference/scaffold.md",
          "skills/rika-chan/reference/doc-sync.md",
          "skills/rika-chan/reference/check_six_roles.py",
          "skills/rika-chan/reference/list_six_role_targets.py",
          "harness/global/reference/doc-governance-detail.md",
          "registry.toml", "scripts/skillctl.py", "tests/test_skillctl.py"),
    "2": ("skills/rika-chan/SKILL.md", "skills/rika-chan/reference/repo-shape.md",
          "skills/rika-chan/reference/repo-docs.md",
          "skills/rika-chan/reference/supersession.md",
          "skills/rika-chan/reference/verification.md",
          "skills/rika-chan/reference/detector_rules.py",
          "skills/rika-chan/reference/detectors.md",
          "skills/rika-chan/reference/detect.sh",
          "skills/rika-chan/reference/fleet_survey.py",
          "skills/rika-chan/reference/shape_gate.py",
          "_dev/plan/doc-ops-skill.observed.md"),
    "3": ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md"),
    # `harness/config/hooks.toml` は Phase 4 の Targets 節が modify で挙げている ── 表から
    # 落ちていると、正しく hooks.toml を載せた Phase 4 の commit が「持ち分の外の path を
    # 載せた」で赤になる(round 54 で coldread・assumption・attacker の3席が同じ所を突いた)。
    "4": ("skills/doc-ops/scripts/mark_ran.py",
          "skills/rika-chan/reference/doc_ops_gate.py",
          "skills/doc-ops/SKILL.md", "skills/rika-chan/SKILL.md",
          "harness/config/hooks.toml", "tests/test_render_harness.py",
          "_dev/plan/doc-ops-skill.observed.md"),
    "5": ("docs/decisions/README.md", "docs/decisions/relations/README.md",
          "scripts/check_decision_records.py", "skills/rika-chan/reference/runtime.md",
          "docs/STATUS.md", "skills/doc-ops/reference/doc-sync.md",
          "skills/doc-ops/reference/doc-governance-detail.md",
          "skills/doc-ops/reference/six-role-rules.md",
          "skills/doc-ops/reference/scaffold.md",
          "skills/doc-ops/reference/check_six_roles.py",
          "_dev/plan/doc-ops-skill.subs.py", "docs/decisions/units/",
          "docs/decisions/relations/", "_dev/plan/doc-ops-skill.observed.md",
          "docs/TODO.md"),
}

# 記録**そのもの**の綴りで閉じる。directory ごと(`docs/decisions/relations/`)で閉じると、
# その directory に同居する `README.md` まで record 扱いになり、それは Phase 5 が
# 明示の Target として書き換える file なので(`SUBS` の21 entry の1つ)、下の
# `q in records` に当たらず**自分の commit が赤になる**(実測で出た)。record は
# `units/d-*.md` と `relations/r-*.md` で、README はどちらでもない。
RECORD_PREFIX = ("docs/decisions/units/d-", "docs/decisions/relations/r-")

def in_phase(q, n, records=()):
    """path `q` が Phase `n`(文字列)の Targets に在るか。`ours` と同じ prefix 規則。
    ただし decisions の記録 2 綴り(`units/d-`・`relations/r-`)だけは prefix で通さない ── 通すと、この走行の commit に
    別 session の record を何件でも載せられてしまう(`LEDGER-GREW` は自分のもの以外を
    stderr の note に流すだけで赤にしない。それは「他 session を邪魔しない」ための扱いで、
    「他 session の record をこちらの commit に載せてよい」という意味ではない)。ここを
    通れるのは `records` が名指した**この走行の unit と relation** だけ。"""
    if q.startswith(RECORD_PREFIX):
        # Phase 5 以外はそもそも decisions を触らない ── `records` を全 Phase に効かせると、
        # 例えば Phase 1 の commit にこの走行の unit を混ぜても通ってしまう(実測で出た)。
        return n == "5" and q in records
    return any(q.startswith(x) if x.endswith("/") else q == x
               for x in PHASE_TARGETS.get(n, ()))

# `(found by <LABEL>)` の `<LABEL>` は任意の全大文字語ではない。Global Constraints の1番は
# 「その Phase の『When it does not work』がその path の**見つけ方**を名指しているときに限り
# 許す」と書いている ── 名指しているのは Phase 2 の `RIKA-CLEAN` と Phase 5 の
# `NO-LIVE-OLD-PATH` の2つだけで、他の Phase にこの道は無い。label の綴りを機械が決めないと、
# `(found by ANYTHING)` と1行書くだけで任意の path が Targets の外から commit に載る。
OBSERVED_LABELS = {"2": ("RIKA-CLEAN",), "5": ("NO-LIVE-OLD-PATH",)}
# 免除は label だけでなく **path の範囲**でも閉じる。path 側の pattern は空白を含む path も
# 通すので(この repo に空白入りの tracked path が実在する)、label を正しく書いた行でも、
# その label が走査しない面の path を名指せば免除が効いてしまう。
# `RIKA-CLEAN` が見るのは `skills/rika-chan/` だけ、`NO-LIVE-OLD-PATH` は凍結記録を見ない ──
# その外の path を「その label が見つけた」と書いた行は、書いてある内容が偽。out_of_scope の
# lane は Phase 5 の「When it does not work」が**止めて owner に返す**と決めた先なので、
# どの label でも免除にならない。
OBSERVED_SCOPE = {"2": ("skills/rika-chan/",), "5": None}   # None = 下の2つを除く全面
OUT_OF_SCOPE = ("skills/grok-ops/", "skills/herdr-ops/",
                "contracts/grok-ops", "contracts/herdr-ops")
FROZEN_PREFIX = ("docs/decisions/units/", "docs/decisions/relations/r-", "docs/decisions/20",
                 "docs/archive/", "_dev/plan/", ".worktrees/")
# Phase 3 が byte 単位で形を決めた2 file。`TRIGGER-EXACT` と `GLOBAL-SHAPE-OK` が
# `harness/global/CLAUDE.md` を、`RENDER-OK` が `harness/generated/AGENTS.md` を
# 「Phase 3 の出力そのもの」として固定しているので、あとの Phase が免除で触ると、
# 固定を確かめた検査はもう走らない(`AGENTS.md` は `render_harness.py` の生成物でも
# あり、直し方は手で書き換えることではなく render をやり直すこと)。この2つに
# `NO-LIVE-OLD-PATH` が当たったら、それは Phase 3 の出力が間違っているということ
# ── 計画の穴として owner に返す先で、1行書いて通す先ではない。
PHASE3_FIXED = ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md")

def observed_scope_ok(n, q):
    if q.startswith(OUT_OF_SCOPE) or q.startswith(FROZEN_PREFIX) or q in PHASE3_FIXED:
        return False
    allow = OBSERVED_SCOPE.get(n)
    return allow is None or q.startswith(allow)

def observed_adds(n):
    """その Phase について `observed.md` が「Targets の外に足した」と記録した path の集合。
    Global Constraints の1番は、計画を書き換える代わりにこの1行を書いて進む道を定めて
    いる(行の形は各 Phase の「When it does not work」が逐語で決めている)。静的な
    `PHASE_TARGETS` だけで見ると、その道を通った正しい走行の commit が必ず赤になる ──
    だから同じ1行を、commit の側でも免除として読む。任意の path を許す抜け道にはならない:
    行は `(found by <LABEL>)` まで含む形でしか読まれず、`<LABEL>` はその Phase について
    計画が名指した label(`OBSERVED_LABELS`)だけで、書いた事実が file に残る。"""
    labels = OBSERVED_LABELS.get(n, ())
    if not labels:
        return set()      # この Phase には「Targets の外に足す」道が計画に無い
    q = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    txt = q.read_text(encoding="utf-8") if q.is_file() else ""
    pat = re.compile(r"(?m)^phase %s: added (.+) \(found by (?:%s)\)$"
                     % (re.escape(n), "|".join(re.escape(x) for x in labels)))
    return {m.group(1) for m in pat.finditer(txt) if observed_scope_ok(n, m.group(1))}

def commit_range():
    """(この計画の commit の [(sha, subject, 持ち分でない path)], 範囲が決まらなければ理由)。"""
    # 範囲の左端は、Phase 0 が基線 file を足した commit ── 基線に sha を足さなくても
    # 決まるので、Phase 0 の13行はそのまま。`^` は root commit で落ちるので使わず、
    # HEAD からの一覧を切る。
    r = subprocess.run(["git", "log", "--format=%H", "--diff-filter=A", "--", BASE],
                       capture_output=True, text=True)
    adds = r.stdout.split()
    if len(adds) != 1:
        return None, (f"{len(adds)} commits add {BASE}, expected 1, so the plan's commit range "
                      "cannot be bounded")
    r = subprocess.run(["git", "log", "--format=%H\x1f%s"], capture_output=True, text=True)
    rows = [l.split("\x1f", 1) for l in r.stdout.splitlines() if "\x1f" in l]
    ids = [a for a, _ in rows]
    if adds[0] not in ids:
        return None, f"the commit that added {BASE} is not an ancestor of HEAD"
    # 範囲に居る commit が全部この計画のものとは限らない ── 別 session の commit も、
    # 時刻で挟まれば入る。この計画の Targets を1つも触らない commit は素通しする。
    # 触っている外来 commit は衝突なので赤にし、observed.md の1行 ── `phase 5: commit <sha> is another session's :: <その subject 逐語>` ── でだけ免除する
    # (Global Constraints 1番の道 ── 走行中に判定を読み替えるのではなく、免除の条件を
    # ここに書いておき、免除した事実を file に残させる)。
    obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    obst = obsp.read_text(encoding="utf-8") if obsp.is_file() else ""
    # 免除は subject を**逐語で引用**させる。sha だけの行だと、自分の不出来な commit の
    # sha を写すだけで判定を黙らせられる ── 引用が要れば、何を免除したのかが file に残り、
    # しかも引用が実物と1字でも違えば免除は効かない。
    exempt = dict(re.findall(r"(?m)^phase 5: commit ([0-9a-f]{40}) is another session's :: (.+)$",
                             obst))
    mine = []
    for h, s in rows[:ids.index(adds[0]) + 1]:
        # 免除は「別 session のもの」のためにある。この計画の subject の形を持つ commit は
        # 形で自分のものと決まるので免除できない ── ここを通すと、1 Phase を2本に割って
        # 片方を「別 session の」と書いて外し、残る1本で tag を満たす、が通ってしまう。
        # 免除が効かなければその Phase の tag が2本になり、1本ずつの判定が赤にする。
        if exempt.get(h) == s and not re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase [0-5]\)$", s):
            continue
        paths = zsplit(subprocess.run(["git", "show", "-z", "--name-only", "--format=", h],
                                      capture_output=True, text=True).stdout)
        if any(ours(q) for q in paths):
            # 持ち分を1つでも触っていれば この計画の commit。載せた path も一緒に
            # 持ち帰る ── `any` で分類するだけでは、正しい subject の commit に
            # 無関係な file を混ぜても、どちらの commit 検査も見ていない。何が余分かは
            # subject の phase 番号が決まってから、その Phase の Targets で判定する。
            mine.append((h, s, paths))
    return mine, None

def plan_frozen(tags):
    """Phase 0 の commit から HEAD まで、計画 file が1 byte も動いていないこと。
    Global Constraints の1番は「走行中にこの計画 file を書き換えない」と言うが、
    未 commit の変更しか見ない検査ではそれを見たことにならない ── 書き換えて
    commit すれば、計画 file は Phase 0 の Targets なので commit 検査も素通りする
    (持ち分の中に在るため)。だから blob そのものを Phase 0 と HEAD で比べる。
    直す道は計画の編集ではなく、`_dev/plan/doc-ops-skill.observed.md` への記録か
    owner へ返すこと ── それも Global Constraints の1番に書いてある。"""
    PLAN = "_dev/plan/doc-ops-skill.md"
    CHECKS = "_dev/plan/doc-ops-checks"
    p0 = (tags.get("0") or [None])[0]
    if p0 is None:
        return []      # phase 0 の commit が無いことは、この上の検査が既に赤にしている
    got = []
    for ref in (f"{p0}:{PLAN}", f"HEAD:{PLAN}"):
        r = subprocess.run(["git", "show", ref], capture_output=True, text=True)
        if r.returncode:
            return [f"`git show {ref}` failed, so it cannot be shown that the plan file was "
                    "left alone during the run"]
        got.append(r.stdout)
    if got[0] != got[1]:
        return [f"{PLAN} at HEAD is not what the phase 0 commit ({p0}) holds, so the plan was "
                "edited during the run. The Global Constraint keeps it frozen: record what "
                "happened in _dev/plan/doc-ops-skill.observed.md, or take it to the owner"]
    # 検査 script も同じ扱い。blob ではなく tree の oid で比べる ── file の中身だけを
    # 見ると、検査を1本**消した**走行と、1本**足した**走行がどちらも素通りする。
    trees = []
    for ref in (f"{p0}:{CHECKS}", f"HEAD:{CHECKS}"):
        r = subprocess.run(["git", "rev-parse", ref], capture_output=True, text=True)
        if r.returncode:
            return [f"`git rev-parse {ref}` failed, so it cannot be shown that the checks this "
                    "plan runs were left alone during the run"]
        trees.append(r.stdout.strip())
    if trees[0] != trees[1]:
        return [f"{CHECKS}/ at HEAD is not what the phase 0 commit ({p0}) holds, so a check this "
                "plan is judged by was edited, added or removed during the run. Rewriting a "
                "check to clear a red is the same move as rewriting the plan: record it in "
                "_dev/plan/doc-ops-skill.observed.md, or take it to the owner"]
    return []

@label("COMMITS-OK")
def _():
    # Global Constraints の「commit message は英語、1行目は `<type>(doc-ops): <what>`」を
    # 実際に見る唯一の検査。この時点では Phase 5 自身の commit がまだ無いので対象は
    # Phase 0〜4 の5本 ── Phase 5 の commit は、打った直後に下の最終 step が同じ判定を
    # 単体で走らせて見る。
    mine, err = commit_range()
    if err:
        return [err]
    # decisions の下で この走行の commit に載ってよいのは、`LEDGER-GREW` が名指した
    # 2件だけ。`LEDGER-GREW` が1件に絞れていなければ空 ── そちらが既に赤なので、
    # ここで prefix ごと通して逃がすことはしない。
    records = {q.as_posix() for q in (state.get("unit"), state.get("relation")) if q is not None}
    out, tags = [], {}
    for h, s, paths in mine:
        m = re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase ([0-5])\)$", s)
        if m is None:
            out.append(f"commit {h[:8]} touches this plan's Targets but its subject is not "
                       f"`<type>(doc-ops): <what> (phase N)`: {s!r}. If it is another session's, "
                       f"confirm with `git show --stat {h[:8]}` and write "
                       f"\"phase 5: commit {h} is another session's :: {s}\" as its own line in "
                       "_dev/plan/doc-ops-skill.observed.md")
        elif nonenglish(s):
            out.append(f"commit {h[:8]}: subject is not English ({nonenglish(s)}): {s!r}")
        else:
            okd = observed_adds(m.group(1))
            stray = [q for q in paths
                     if not in_phase(q, m.group(1), records) and q not in okd]
            if stray:
                lab = OBSERVED_LABELS.get(m.group(1), ())
                how = (f"write the \"phase {m.group(1)}: added <path> (found by "
                       f"{'|'.join(lab)})\" line in _dev/plan/doc-ops-skill.observed.md and "
                       "commit it alongside" if lab else
                       f"note that phase {m.group(1)} has no \"When it does not work\" route "
                       "that adds a path, so no observed.md line can exempt one here -- that is "
                       "a hole in the plan, stop and take it to the owner")
                out.append(f"commit {h[:8]} ({s!r}) carries {len(stray)} path(s) that are not in "
                           f"phase {m.group(1)}'s Targets: {sorted(stray)[:5]}. The Commit section "
                           "says each phase stages only its own Targets -- split them out into "
                           "the commit of the phase that owns them, or, if this phase's \"When it "
                           f"does not work\" sent you here, {how}")
            tags.setdefault(m.group(1), []).append(h[:8])
    if not out:
        # 件数では足りない ── 「5本以上」なら、Phase 2 を2本に割って Phase 3 を打ち忘れても
        # 通るし、条件を満たす外来 commit が欠けた1本の身代わりにもなる。Phase ごとに1本。
        found = {k: v for k, v in sorted(tags.items())}
        if set(tags) != {str(i) for i in range(5)} or any(len(v) > 1 for v in tags.values()):
            out.append(f"the plan's commits are not one per phase: {found}, expected exactly one "
                       "subject tagged (phase 0) through (phase 4). Fold a split phase into one "
                       "commit with `git commit --amend`")
        out += plan_frozen(tags)
    return out

def shell(name, cmd):
    @label(name)
    def _():
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return [] if r.returncode == 0 else [f"exited {r.returncode}\n{r.stdout[-2000:]}{r.stderr[-2000:]}"]

shell("LEDGER-OK", "python3 scripts/check_decision_records.py")

@label("FINAL-CHECK-OK")
def _():
    # Phase 0 の `CHECK-OK` と同じ迂回路を持つ ── 片方だけが `scripts/check.py` の不在を
    # 吸収すると、Phase 0 が4段で緑になった走行がここで必ず赤になる。4段は
    # `scripts/check.py:16-19` の逐語。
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

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
