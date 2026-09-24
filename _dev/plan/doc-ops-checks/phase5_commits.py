# _dev/plan/doc-ops-skill.md が呼ぶ検査。計画本文の heredoc から一字も変えずに写して
# 始まり、以降は seats の指摘をここで直している ── 計画は決定を持ち、実装はここが持つ。
# 走らせ方: cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase5_commits.py
# 緑は exit 0 と stdout に `COMMITS-FINAL-OK` の1語。赤は exit 1 で、stderr が落ちた検査を名指す。

import pathlib, re, subprocess, sys

def zsplit(out):
    """NUL 区切りの git 出力を path の list にする。`.split()` で割ると、空白を含む
    path が複数の在りもしない path に化ける ── git は空白を含む path を quote しない
    ので、空白でも行でも割れない(実測: この repo に空白入りの tracked path が2本在り、
    `'dir/file name.md'.split()` は `['dir/file', 'name.md']` を返す)。呼ぶ側は
    `git` に `-z` を渡すこと。"""
    return [q for q in out.split("\0") if q]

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

BASE = "_dev/plan/doc-ops-skill.baseline.txt"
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

QUESTION = ("Where should the six governance roles live, now that rika-chan carries them "
            "and global CLAUDE.md defines them?")
TODO_LINE = ("- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a "
             "doc-ops skill.")
# 引用が本文のどこかに在るだけでは足りない ── この計画の問いを引いただけの別の新 unit が、
# commit から落ちた本物の身代わりになる。`LEDGER-GREW` と同じ見方で名指す: `- question:` の
# 値が逐語一致で、`- choice:` が計画の固定した3句を全部持つこと。
CHOICE_MUST = ("the six governance roles move to skills/doc-ops",
               "harness/global/CLAUDE.md keeps only the trigger line",
               "rika-chan keeps only the frontmatter hook")

def head_text(q):
    r = subprocess.run(["git", "show", f"HEAD:{q}"], capture_output=True, text=True)
    return None if r.returncode else r.stdout

def head_list(prefix):
    r = subprocess.run(["git", "ls-tree", "-r", "--name-only", "HEAD", prefix],
                       capture_output=True, text=True)
    return [x for x in r.stdout.splitlines() if x.endswith(".md")]

def rec_fields(text):
    """decisions record の `- key: value` を field にする(`LEDGER-GREW` の `fields` と同じ形)。"""
    out, cur = {}, None
    for line in (text or "").splitlines():
        m = re.match(r"^- ([a-z-]+): ?(.*)$", line)
        if m: cur = m.group(1); out[cur] = m.group(2)
        elif cur is not None: out[cur] += "\n" + line
    return out

# 名指しは question の逐語一致だけで行う。choice で絞り込むと、同じ問いを引用した
# 2件目が「条件に合わない」として落ち、`len(units) == 1` が成り立ったまま緑になる
# ── 問いはこの計画が逐語で固定した1本なので、2件在ることは重複であって別件ではない。
def is_this_runs_unit(q):
    return rec_fields(head_text(q)).get("question", "").strip() == QUESTION

bad = []
# 数えるのは**基線より後に増えた** record だけ。HEAD の全 unit を数えると、基線の時点で
# 既に同じ問いを引用している unit が1件でも在る branch では、この走行が正しく1件書いても
# 2件と数えて赤になる ── 新旧の別は Phase 0 の `baseline.records.txt` が持っている
# (`LEDGER-GREW` も同じ file の差集合で新 record を特定する)。
recs = head_text("_dev/plan/doc-ops-skill.baseline.records.txt")
if recs is None:
    bad.append("_dev/plan/doc-ops-skill.baseline.records.txt is not readable at HEAD, so the "
               "records this run added cannot be told from the ones that were already there")
    recs = ""
was_recs = set(recs.splitlines())
units = [q for q in head_list("docs/decisions/units/")
         if f"units/{pathlib.Path(q).name}" not in was_recs and is_this_runs_unit(q)]
rels = []
if len(units) == 1:
    stem = pathlib.Path(units[0]).stem
    rels = [q for q in head_list("docs/decisions/relations/")
            if f"relations/{pathlib.Path(q).name}" not in was_recs
            and re.search(rf"(?m)^- subject: *{re.escape(stem)} *$", head_text(q) or "")]
# commit 検査に渡す「decisions の中でこの走行が載せてよい path」。1件に絞れていなければ
# 空 ── そのときは下の件数判定が既に赤なので、commit 側で重ねて逃がさない。
records = set(units + rels) if len(units) == 1 and len(rels) == 1 else set()

r = subprocess.run(["git", "log", "--format=%H", "--diff-filter=A", "--", BASE],
                   capture_output=True, text=True)
adds = r.stdout.split()
if len(adds) != 1:
    bad.append(f"{len(adds)} commits add {BASE}, expected 1, so the range cannot be bounded")
else:
    r = subprocess.run(["git", "log", "--format=%H\x1f%s"], capture_output=True, text=True)
    rows = [l.split("\x1f", 1) for l in r.stdout.splitlines() if "\x1f" in l]
    ids = [a for a, _ in rows]
    if adds[0] not in ids:
        bad.append(f"the commit that added {BASE} is not an ancestor of HEAD")
    else:
        obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
        obst = obsp.read_text(encoding="utf-8") if obsp.is_file() else ""
        # 免除は subject を**逐語で引用**させる。sha だけの行だと、自分の不出来な commit の
        # sha を写すだけで判定を黙らせられる ── 引用が要れば、何を免除したのかが file に残る。
        exempt = dict(re.findall(r"(?m)^phase 5: commit ([0-9a-f]{40}) is another session's :: (.+)$",
                                 obst))
        mine = []
        for h, s in rows[:ids.index(adds[0]) + 1]:
            if exempt.get(h) == s and not re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase [0-5]\)$", s):
                continue
            paths = zsplit(subprocess.run(["git", "show", "-z", "--name-only", "--format=", h],
                                          capture_output=True, text=True).stdout)
            if any(ours(q) for q in paths):
                mine.append((h, s, paths))
        tags = {}
        for h, s, paths in mine:
            m = re.match(r"^[a-z]+\(doc-ops\): \S.*\(phase ([0-5])\)$", s)
            if m is None:
                bad.append(f"commit {h[:8]} touches this plan's Targets but its subject is not "
                           f"`<type>(doc-ops): <what> (phase N)`: {s!r}")
            elif nonenglish(s):
                bad.append(f"commit {h[:8]}: subject is not English ({nonenglish(s)}): {s!r}")
            else:
                okd = observed_adds(m.group(1))
                stray = [q for q in paths
                         if not in_phase(q, m.group(1), records) and q not in okd]
                if stray:
                    lab = OBSERVED_LABELS.get(m.group(1), ())
                    how = (f"'phase {m.group(1)}: added <path> (found by {'|'.join(lab)})'"
                           if lab else
                           f"any observed.md line -- phase {m.group(1)} has no route in the plan "
                           "that adds a path outside its Targets")
                    bad.append(f"commit {h[:8]} ({s!r}) carries {len(stray)} path(s) that are not "
                               f"in phase {m.group(1)}'s Targets and are not recorded as "
                               f"{how} in observed.md: {sorted(stray)[:5]}")
                tags.setdefault(m.group(1), []).append(h[:8])
        if not bad:
            found = {k: v for k, v in sorted(tags.items())}
            if set(tags) != {str(i) for i in range(6)} or any(len(v) > 1 for v in tags.values()):
                bad.append(f"the plan's commits are not one per phase: {found}, expected exactly "
                           "one subject tagged (phase 0) through (phase 5)")
            bad += plan_frozen(tags)

# commit 検査が見るのは「載っている path が正しいか」だけで、**載せ忘れ**はそこに出ない
# ── Validation が全部緑でも、その変更が index に入っていなければ commit には載らない。
# 走り終えた時点で、この計画の持ち分に未 commit の変更(追跡外の新 file も含む)が1つも
# 無いことを見る。他 session の path は素通し ── この計画の責任の外。
raw = subprocess.run(["git", "status", "--porcelain", "-z"],
                     capture_output=True, check=True).stdout.split(b"\0")
left, i = [], 0
while i < len(raw):
    rec = raw[i].decode(); i += 1
    if not rec: continue
    xy, path = rec[:2], rec[3:]
    if "R" in xy or "C" in xy:
        if i < len(raw) and raw[i]:
            src = raw[i].decode(); i += 1
            if ours(src): left.append(src)
    if ours(path): left.append(path)
if left:
    bad.append("this plan's paths still carry uncommitted changes after the phase 5 commit: "
               + ", ".join(sorted(set(left))) + " -- each phase's work belongs in that phase's "
               "commit, so either it was never staged or something was edited afterwards")

# 上の掃き出しは `ours()` を使うので、`docs/TODO.md` と `docs/decisions/units|relations/` は
# 見ていない ── その3つは、外来 commit をこの計画のものと読まないために `OURS` から
# **わざと**外してある(そこの注記)。だからその3つは、掃き出しではなく **HEAD に在るか**で
# 見る。`LEDGER-GREW` も `OBSERVED` も作業 tree の file を見て緑になるので、staging し忘れれば
# 「検証は緑、commit には無い」が成り立ってしまう。ここは commit の側から数え直す。
if len(units) != 1:
    bad.append(f"HEAD holds {len(units)} decisions units that are new since the phase 0 baseline "
               f"and carry this plan's question verbatim, expected 1: {units} -- the unit this run "
               "wrote is not in any commit, or the same question was written twice")
else:
    # 1件に絞れたあとで、**どちらに決めたか**を HEAD の側でも当てる(絞り込みに使わない)。
    c = rec_fields(head_text(units[0])).get("choice", "")
    for phrase in CHOICE_MUST:
        if phrase not in c:
            bad.append(f"{units[0]} at HEAD: choice does not contain {phrase!r}, so the committed "
                       "unit names the places without saying which way the decision went")
    if len(rels) != 1:
        bad.append(f"HEAD holds {len(rels)} relations new since the baseline whose subject is "
                   f"{pathlib.Path(units[0]).stem}, expected 1: {rels} -- the relation this run "
                   "wrote is not in any commit")
    else:
        # `subject` で1件に絞れただけでは、**載った record が正しい**ことにならない。
        # `LEDGER-GREW` が読むのは作業 tree なので、正しい姿を tree に置いたまま別の姿を
        # stage すれば、あちらは緑・こちらは「ちょうど1件」で、両方とも通ってしまう。
        # 残りの field を HEAD の側で読み直す。`confirmation` の36 label も**ここで数え
        # 直す** ── 下の「tree と HEAD が1 byte 違わない」は *今この瞬間* の同一性でしか
        # なく、`LEDGER-GREW` が読んだあとに disk の record を書き換えてその姿で commit
        # すれば、tree も HEAD もその書き換えた姿で一致するので、あちらの判定はもう
        # この record について何も言っていない。37 の顔ぶれは Phase 5 の Validation が
        # 持つ `want_labels` と同じ並びを写したもので、片方だけを直せばここが赤になる。
        uf5 = rec_fields(head_text(units[0]))
        WANT37 = ["PRECONDITION-CLEAN", "CLEAN", "SELFTEST-1-OK",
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
                  "CODEX-HOOK-DECLARED",
                  "HOTPATH-MARK", "RIKA-VOCAB-OK", "SKILLS-DELTA-DOC-OPS",
                  "VALIDATE-ALL-OK"]
        if len(set(WANT37)) != 37:
            bad.append(f"this check's own label list holds {len(set(WANT37))} distinct names, "
                       "not 37, so it cannot decide the confirmation field")
        got37 = set(re.findall(r"[A-Z][A-Z0-9-]+", uf5.get("confirmation", "")))
        if got37 != set(WANT37):
            bad.append(f"{units[0]} at HEAD: the capitalised tokens in confirmation are not "
                       f"exactly the Phase 0-4 labels. missing {sorted(set(WANT37) - got37)}, "
                       f"unexpected {sorted(got37 - set(WANT37))}")
        rf = rec_fields(head_text(rels[0]))
        if rf.get("type", "").strip() != "supersedes":
            bad.append(f"{rels[0]} at HEAD: type is {rf.get('type')!r}, expected 'supersedes'")
        if rf.get("object", "").strip() != "d-ah-20260918-004":
            bad.append(f"{rels[0]} at HEAD: object is {rf.get('object')!r}, "
                       "expected d-ah-20260918-004")
        for q in (units[0], rels[0]):
            head = head_text(q) or ""
            if "model=" not in rec_fields(head).get("provenance", ""):
                bad.append(f"{q} at HEAD: the provenance field has no model=, which "
                           "check_decision_records.py requires of every record")
            foreign = [(l.strip()[:80], nonenglish(l))
                       for l in head.splitlines() if nonenglish(l)]
            if foreign:
                bad.append(f"{q} at HEAD: the record carries non-English lines, which the "
                           f"Language policy forbids in a governance ledger (line, the "
                           f"non-English letters in it): {foreign[:3]}")
            live = pathlib.Path(q)
            if not live.is_file():
                bad.append(f"{q} is in a commit but gone from the working tree, so the record "
                           "every worktree check read is not there any more")
            elif live.read_text(encoding="utf-8") != head:
                bad.append(f"{q} on disk is not what HEAD holds, so LEDGER-GREW read one form "
                           "of the record and another got committed -- decisions records are "
                           "append-only and the committed form is the one that counts")

todo = head_text("docs/TODO.md")
if todo is None:
    bad.append("docs/TODO.md is not readable at HEAD")
elif TODO_LINE in todo:
    bad.append("the completed TODO line is still in docs/TODO.md at HEAD, so phase 5's edit to it "
               "was validated in the worktree but never committed")
elif len(adds) == 1:
    # 不在だけでは片側しか見ていない ── `docs/TODO.md` は `ours()` の外なので、この計画の
    # commit がこの file について stage した姿は誰も逐語で見ていない。P1 の行を消しつつ
    # 他の行も書き換えた blob は、ここまでの検査を全部通る。基線 commit の姿と引き比べ、
    # **消えた行がちょうどその1行**であることを見る。足された行は見ない ── 他 session が
    # 日次でここに追記するのは想定内で、それがこの file を `ours()` から外した理由そのもの。
    import difflib
    was = subprocess.run(["git", "show", f"{adds[0]}:docs/TODO.md"],
                         capture_output=True, text=True)
    if was.returncode != 0:
        bad.append("docs/TODO.md is not readable at the baseline commit, so what this run "
                   "removed from it cannot be decided")
    else:
        gone = [l[2:] for l in difflib.ndiff(was.stdout.splitlines(), todo.splitlines())
                if l.startswith("- ")]
        if gone != [TODO_LINE]:
            bad.append("docs/TODO.md at HEAD drops lines other than the one this plan completes; "
                       f"removed {len(gone)} line(s): {[x[:80] for x in gone]}")
# HEAD を見るだけでは逆向き ── commit したあとに tree で行を戻しても誰も見ない。掃き出しは
# この file を `ours()` から外しているので、ここで tree の側も見る。見るのはこの計画が消した
# **その1行**だけ: 他 session が同じ file に足した未 commit の行はこの計画の責任の外で、
# それが理由で `ours()` から外してある。
live_todo = pathlib.Path("docs/TODO.md")
if not live_todo.is_file():
    bad.append("docs/TODO.md is gone from the working tree")
elif TODO_LINE in live_todo.read_text(encoding="utf-8"):
    bad.append("the completed TODO line is back in the working tree's docs/TODO.md, so what is "
               "on disk and what is committed disagree about phase 5's edit to it")

if bad:
    print("COMMITS-FINAL-OK failed:", file=sys.stderr)
    for b in bad:
        print("  " + b, file=sys.stderr)
    sys.exit(1)
print("COMMITS-FINAL-OK")
