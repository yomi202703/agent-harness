# _dev/plan/doc-ops-skill.md が呼ぶ検査。計画本文から一字も変えずに写した。
# 走らせ方: cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase1.py
# 緑は exit 0 と stdout に Phase 1 の label 列。赤は exit 1 で、stderr が落ちた検査を名指す。

import hashlib, pathlib, re, shutil, subprocess, sys, tempfile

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

def label(name):
    """検査1つを登録する decorator。例外も失敗として扱う。"""
    def wrap(fn):
        reg.append(name)
        try:
            msgs = fn() or []
        except Exception as exc:
            msgs = [f"{type(exc).__name__}: {exc}"]
        if msgs:
            bad.extend(f"{name}: {m}" for m in msgs)
        else:
            ok.append(name)
        return fn
    return wrap

# この block が登録するはずの検査、この順番ちょうど。末尾で `reg` と突き合わせる。
WANT = ['BYTE-IDENTICAL-4', 'EXTRACTS-VERBATIM', 'SKILLMD-OK',
        'REGISTRY-OK', 'VALIDATE-OK', 'HOOKS-TEST-HOOKS',
        'HOOKS-TEST-UNEXPECTED', 'HOOKS-TEST-OTHER', 'SKILLCTL-TESTS-OK',
        'SELFTEST-1-OK', 'SELFTEST-2-OK']

BASE = "_dev/plan/doc-ops-skill.baseline.txt"

@label("BYTE-IDENTICAL-4")
def _():
    base = {}
    for line in pathlib.Path(BASE).read_text().splitlines():
        q = line.split()
        if len(q) == 3 and q[0] == "sha256":
            base[q[1]] = q[2]
    moved = {
      "skills/rika-chan/reference/check_six_roles.py": "skills/doc-ops/reference/check_six_roles.py",
      "skills/rika-chan/reference/list_six_role_targets.py": "skills/doc-ops/reference/list_six_role_targets.py",
      "skills/rika-chan/reference/doc-sync.md": "skills/doc-ops/reference/doc-sync.md",
      "harness/global/reference/doc-governance-detail.md": "skills/doc-ops/reference/doc-governance-detail.md",
    }
    out = []
    for old, new in moved.items():
        if old not in base:
            out.append(f"baseline has no sha256 row for {old}"); continue
        q = pathlib.Path(new)
        if not q.exists():
            out.append(f"{new} does not exist"); continue
        got = hashlib.sha256(q.read_bytes()).hexdigest()
        if base[old] != got:
            out.append(f"{new}: {got} != {base[old]}")
        if pathlib.Path(old).exists():
            out.append(f"{old} still exists")
    # 4 file の hash を当てるだけでは、**7 file 目**が見えない。Targets は
    # `skills/doc-ops/reference/` を6 file ちょうどと数えているのに、prefix で持つ限り
    # 余分な file は commit 検査も素通りする(`in_phase` は prefix 一致)。顔ぶれを当てる。
    # `rglob` で見るのは、入れ子の directory に置かれた file も6つの外だから。
    WANT_REF = {"doc-sync.md", "check_six_roles.py", "list_six_role_targets.py",
                "doc-governance-detail.md", "six-role-rules.md", "scaffold.md"}
    refdir = pathlib.Path("skills/doc-ops/reference")
    if not refdir.is_dir():
        out.append("skills/doc-ops/reference/ is not there")
    else:
        got = {q.relative_to(refdir).as_posix() for q in refdir.rglob("*") if q.is_file()}
        if got != WANT_REF:
            out.append(f"skills/doc-ops/reference/ holds {sorted(got)}, expected exactly "
                       f"{sorted(WANT_REF)} (missing {sorted(WANT_REF - got)}, "
                       f"unexpected {sorted(got - WANT_REF)})")
    return out

def section(text, heading):
    """`## X` 見出しの本文(次の `## ` 見出しの手前まで)。見出しが無ければ None。"""
    m = re.search(rf"(?m)^{re.escape(heading)}\s*$", text)
    if not m: return None
    rest = text[m.end():]
    n = re.search(r"(?m)^## ", rest)
    return rest[:n.start()] if n else rest

@label("EXTRACTS-VERBATIM")
def _():
    # 行番号を抽出と検査の両方に直書きすると、見出しがずれたときに「ずれた範囲で作り、
    # ずれた範囲と比べて」通ってしまう。境界は見出しから導き、計画が数えた範囲と
    # 一致することを併せて見る ── ずれていたら実測値を添えて赤にする。
    out = []
    for dst, src, hd, lo, hi, head in (
        ("skills/doc-ops/reference/six-role-rules.md", "skills/rika-chan/reference/repo-shape.md",
         "## Six-role detection", 89, 155, "# Six-role rules"),
        ("skills/doc-ops/reference/scaffold.md", "skills/rika-chan/reference/repo-docs.md",
         "## 1. Working-doc governance: scaffold the four roles "
         "(per global guidance; do not redefine them here)", 5, 13, "# Scaffolding the roles"),
    ):
        o, s = pathlib.Path(dst), pathlib.Path(src)
        if not o.exists(): out.append(f"{dst} missing"); continue
        if not s.exists(): out.append(f"{src} missing (Phase 2 must not run before this check)"); continue
        src_lines = s.read_text(encoding="utf-8").splitlines()
        # 行**ちょうど**で当てる。`startswith` だと `## Six-role detection extra` が
        # 節の頭として通り、逐語のはずの抽出が別の範囲を写したまま緑になる。
        starts = [i + 1 for i, l in enumerate(src_lines) if l.rstrip() == hd]
        if len(starts) != 1:
            out.append(f"{src}: {len(starts)} lines are exactly {hd!r}, expected exactly 1"); continue
        a = starts[0]
        b = next((i for i in range(a, len(src_lines)) if src_lines[i].startswith("## ")), len(src_lines))
        if (a, b) != (lo, hi):
            out.append(f"{src}: the section {hd!r} now spans {a}-{b}, but this plan extracts {lo}-{hi}; "
                       "the sed command above cut the wrong lines"); continue
        # 行末まで含めて比べる(`keepends=True`)。`splitlines()` だけで比べると、
        # 末尾の改行が在っても無くても同じ列になるので、改行を1 byte 落とした抽出が
        # 「逐語」として通る(実測: 2つの元 file はどちらも改行で終わり、それを削っても
        # `splitlines()` の結果は変わらない)。
        keep = s.read_text(encoding="utf-8").splitlines(keepends=True)
        got = o.read_text(encoding="utf-8").splitlines(keepends=True)
        want = [head + "\n"] + keep[a-1:b]
        if got != want:
            k = next((i+1 for i,(x,y) in enumerate(zip(got,want)) if x!=y), min(len(got),len(want))+1)
            same = [x.rstrip("\n") for x in got] == [x.rstrip("\n") for x in want]
            out.append(f"{dst} is not the verbatim slice {src}:{lo}-{hi} plus one heading "
                       f"(first difference at line {k}"
                       + (", and only in line endings -- a trailing newline was added or "
                          "dropped)" if same else ")"))
    return out

@label("SKILLMD-OK")
def _():
    out = []
    q = pathlib.Path("skills/doc-ops/SKILL.md")
    if not q.is_file():
        return ["skills/doc-ops/SKILL.md does not exist"]
    text = q.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return ["SKILL.md does not open with a --- frontmatter block"]
    fm = m.group(1).splitlines()
    keys = [l.split(":", 1)[0] for l in fm if re.match(r"^[A-Za-z0-9_-]+:", l)]
    if keys != ["name", "description"]:
        out.append(f"frontmatter top-level keys are {keys}, expected exactly ['name', 'description'] at this phase")
    if "name: doc-ops" not in fm:
        out.append("frontmatter has no exact line 'name: doc-ops'")
    # 行を**列挙**で当てる。`startswith("description:")` の1行だけを見ると、YAML では
    # その下に字下げした継続行を足して値を伸ばせる ── 継続行は `^[A-Za-z0-9_-]+:` に
    # 当たらないので `keys` は 2 個のまま、逐語比較も先頭行だけを見て通る(実測: 継続行を
    # 足した frontmatter で keys が `['name', 'description']`、先頭行一致が `True`)。
    # Acceptance は「`name` と `description` の2 key ちょうど」なので、空行を除いた
    # frontmatter が**その2行ちょうど**であることを見る。
    solid = [l for l in fm if l.strip()]
    d = next((l for l in fm if l.startswith("description:")), None)
    want = ("description: Read after a decision has been reached. Assigns the decision to one of "
            "the six governance roles (TODO / STATUS / decisions / archive / knowledge / rulings) "
            "and brings the repo's records current. Does not redefine the roles; reference/ holds "
            "their definitions.")
    if d is None:
        out.append("frontmatter has no description")
    elif d != want:
        out.append(f"description is not the line this plan fixes.\n  want: {want}\n  got : {d}")
    if solid and solid != ["name: doc-ops", want]:
        out.append("the frontmatter is not exactly the two lines this plan fixes (a continuation "
                   "line, a duplicate key or a comment would change what YAML reads while the "
                   f"key list and the first line still match): {[x[:70] for x in solid]}")
    body = text[m.end():]
    # 見出しは「その行ちょうど」で当てる。`startswith` だと `# doc-ops extra` が通り、
    # しかも下の冒頭段落の照合は `im` が None になって**黙って飛ぶ** ── 緩い検査が
    # 厳しい検査を無効にする経路なので、ここで落とす。
    # `\s*$` だと `# doc-ops   ` が通る ── Acceptance が言うのは「その行ちょうど」。
    im = re.search(r"(?m)^# doc-ops$", body)
    first = next((l for l in body.splitlines() if l.strip()), "")
    if im is None:
        out.append("the body has no line that is exactly '# doc-ops' (its first non-blank line is "
                   f"{first[:80]!r})")
    # `rstrip()` を噛ませると `# doc-ops   ` で始まる本文が通る ── 下の `im` は逐語で
    # 当てるので、もっと下に正しい見出しが在れば そちらを拾って黙る。比較は逐語で。
    elif first != "# doc-ops":
        # 「どこかに在る」では足りない。Acceptance は「本文が `# doc-ops` **ちょうどの行**で
        # 始まる」と言っているので、見出しの前に書かれた散文はここでしか落ちない。
        out.append("the body does not begin with '# doc-ops': something is written above it "
                   f"(the first non-blank line is {first[:80]!r})")
    # Global Constraints の Language policy は model-facing doc を英語と定めている。
    # 語だけを見る検査だと、見出しの下に日本語の散文を足しても通る。
    foreign = [(l.strip()[:80], nonenglish(l)) for l in text.splitlines() if nonenglish(l)]
    if foreign:
        out.append("SKILL.md carries non-English lines, which the Language policy forbids in a "
                   f"model-facing doc (line, the non-English letters in it): {foreign[:3]}")
    # 冒頭1段落。`# doc-ops` と `## Hot path` の間はこの3文**ちょうど** ── 「含む」で見ると
    # 後ろに何を書き足しても通り、Phase の Acceptance が言う「1段落」が検査されない。
    INTRO = ("Read this right after a decision has been reached. It assigns that decision to a "
             "role and brings the repo's records current. The role definitions are in "
             "`reference/`, not here.")
    hm = re.search(r"(?m)^## Hot path\s*$", body)
    # 飛ばさない。見出しが片方でも無い、順番が逆、のどれもここで名指す ── 条件が
    # 揃わなかったときに黙って通すと、冒頭段落は「書けば検査される」だけになる。
    if im is None or hm is None:
        out.append("the introductory paragraph cannot be checked because the body lacks an exact "
                   f"'# doc-ops' line ({im is not None}) or an exact '## Hot path' line ({hm is not None})")
    elif hm.start() <= im.end():
        out.append("'## Hot path' does not come after '# doc-ops', so there is no introductory "
                   "paragraph between them")
    else:
        span = body[im.end():hm.start()]
        # 空白を畳んでから比べるので、**段落の境目まで畳まれる** ── 空行で2段落に
        # 割った本文も `lead` としては一致する(実測: 割った文字列で一致が `True`)。
        # Acceptance は「1段落」と言っているので、畳む前に空行の有無を見る。
        if re.search(r"\n[ \t]*\n", span.strip("\n")):
            out.append("the text between '# doc-ops' and '## Hot path' is split by a blank line "
                       "into more than one paragraph; this plan fixes it as a single paragraph")
        lead = " ".join(span.split())
        if lead != " ".join(INTRO.split()):
            out.append(f"the text between '# doc-ops' and '## Hot path' is not the paragraph this "
                       f"plan fixes.\n  want: {INTRO}\n  got : {lead}")
    for h in ("## Hot path", "## Read next"):
        if not re.search(rf"(?m)^{re.escape(h)}\s*$", body):
            out.append(f"no {h!r} heading in the body")
    # 節を切り出してから探す。body 全体を探すと、4手が別の見出しの下に散っていても通る。
    hot = section(body, "## Hot path")
    if hot is None:
        out.append("cannot read the '## Hot path' section, so its steps cannot be judged")
    else:
        # hot path の4手を**逐語で**要求する。見出し語だけを探すと、その句を含む
        # 空の operator card が通る ── 手順の中身こそがこの skill の hot path。
        # 5手目 "Mark the run" は Phase 4 が hook と同じ commit で足す行なので、ここでは
        # 在ってはならない ── 足されたことは Phase 4 の HOTPATH-MARK が見る。
        def bulletlist(sec):
            """`- ` で始まる行から、次の `- ` か空行までを1つの箇条として畳んで返す。
            折り返した続きの行は同じ箇条に繋ぐ ── 見るのは箇条の**列**であって行ではない。"""
            items, cur = [], None
            for l in sec.splitlines():
                if l.lstrip().startswith("- "):
                    if cur is not None:
                        items.append(" ".join(cur.split()))
                    cur = l.lstrip()[2:]
                elif cur is not None:
                    if l.strip():
                        cur += " " + l
                    else:
                        items.append(" ".join(cur.split()))
                        cur = None
            if cur is not None:
                items.append(" ".join(cur.split()))
            return items
        STEPS = [
          "Read the repo, do not assume: which directory holds the records, whether the "
          "decisions ledger is prose or unit form (a freeze pointer naming a unit path), "
          "whether knowledge/rulings are adopted (a startup mechanism naming them; file "
          "presence is not adoption).",
          "Route each decision: why and what was chosen to decisions (unit form: "
          "`python3 scripts/new_decision.py unit`, one file per judgment, id from the clock); "
          "what is true now to STATUS, rewritten as a snapshot; what happens next to TODO, "
          "with completed lines the pass itself authored moved out to decisions; a durable "
          "fact that causes an accident "
          "when forgotten to knowledge; the owner's standing will to rulings. Adopting repos "
          "only for the last two.",
          "Bring current: STATUS older than the latest decision gets rewritten. A completed "
          "item still in TODO Active that the pass itself authored moves out; an "
          "owner-authored one is surfaced, never deleted. Surface a reverse orphan (a "
          "decision with no TODO line and no enacting code) rather than fixing it.",
          "Run the walker once: `python3 <this-skill>/reference/check_six_roles.py <repo>`. "
          "Surface every finding; never delete an owner-authored line. Exit 1 or 2 is a stop, "
          "not an UNKNOWN.",
        ]
        # 節を**箇条の列**に畳んで、表と1対1で突き合わせる。空白の詰め方(改行での
        # 折り返し)は問わないが、語は1字も落とさない。
        # 「部分文字列として在るか」だけを見ると、順序を替えても、2度書いても、
        # 別の箇条を間に挟んでも緑になる。箇条の**数**を足しても足りない ── 偽の箇条を
        # 4本置き、本物の4手順を箇条ではない地の文に落とせば、数も部分文字列も揃う
        # (実測でその形が通った)。列として比べれば、そのどれも列の不一致で落ちる。
        want_steps = [" ".join(s.split()) for s in STEPS]
        got_steps = bulletlist(hot)
        for i in range(max(len(got_steps), len(want_steps))):
            g = got_steps[i] if i < len(got_steps) else "(no bullet here)"
            w = want_steps[i] if i < len(want_steps) else "(no step here)"
            if g != w:
                out.append(f"the Hot path's bullet {i + 1} is not the step this plan writes: "
                           f"has {g[:70]!r}, wants {w[:70]!r}")
        if "Mark the run" in hot:
            out.append("the Hot path already carries 'Mark the run', which this phase must not write "
                       "(Phase 4 adds it together with the hook that runs it)")
    # file 名が節の**どこかに**在るかだけでは、4つの案内を任意の散文に置き換えても
    # 緑になる。Hot path と同じく、箇条の列として逐語で突き合わせる。
    NEXT = [
      "`reference/doc-sync.md`: the full pass \u2500\u2500 staleness signatures, the compliance "
      "verdict, the fix-vs-surface confidence gate. Open it when the hot path is not enough.",
      "`reference/six-role-rules.md`: the rule table the walker enforces, three kinds per role.",
      "`reference/scaffold.md`: only when the repo has no records yet.",
      "`reference/doc-governance-detail.md`: the unit form's field list, id shape, relation "
      "types, and the must-read-minimum state layer. Open it when writing a record, not to "
      "recall that records exist.",
    ]
    nxt = section(body, "## Read next")
    if nxt is None:
        out.append("the body has no '## Read next' section")
    else:
        want_next = [" ".join(s.split()) for s in NEXT]
        got_next = bulletlist(nxt)
        for i in range(max(len(got_next), len(want_next))):
            g = got_next[i] if i < len(got_next) else "(no bullet here)"
            w = want_next[i] if i < len(want_next) else "(no entry here)"
            if g != w:
                out.append(f"the 'Read next' bullet {i + 1} is not the entry this plan writes: "
                           f"has {g[:70]!r}, wants {w[:70]!r}")
    return out

@label("REGISTRY-OK")
def _():
    # `tomllib` は python 3.11 から。Phase 0 の block 冒頭が走行の最初に版を確かめて
    # いるので、ここは無条件に読む ── 検査ごとに迂回路を持たせると、迂回した側が
    # 何を見ていないのかが検査ごとに散る。
    import tomllib
    data = tomllib.loads(pathlib.Path("registry.toml").read_text(encoding="utf-8"))
    row = data.get("skills", {}).get("doc-ops")
    if row is None: return ["registry.toml has no [skills.doc-ops]"]
    out = []
    if row.get("source") != "skills/doc-ops": out.append(f"source={row.get('source')!r}")
    if sorted(row.get("targets", [])) != ["claude", "codex"]: out.append(f"targets={row.get('targets')!r}")
    # doc-ops の行だけを見る検査では、同じ file の他 skill の block を書き換えても緑で通る
    # ── out_of_scope は grok-ops / herdr-ops を触らないと言っているのに、Phase 5 の hash は
    # skill directory しか見ないので、registry.toml の巻き添えはどの Phase からも見えない。
    # この Phase の編集は「末尾に1 block 足す」ちょうどなので、HEAD の全文が今の file の
    # **先頭にそのまま**残っていることを byte で見る(他 session が別 block を足していても
    # 先頭は動かないので、それは赤にならない ── 名前の差は Phase 4 が見る)。
    r = subprocess.run(["git", "show", "HEAD:registry.toml"], capture_output=True, text=True)
    if r.returncode:
        out.append("registry.toml is not readable at HEAD, so collateral edits to the other "
                   "skills' entries cannot be ruled out")
    else:
        now = pathlib.Path("registry.toml").read_text(encoding="utf-8")
        if not now.startswith(r.stdout):
            k = next((i for i, (x, y) in enumerate(zip(now, r.stdout)) if x != y),
                     min(len(now), len(r.stdout)))
            out.append("registry.toml is not HEAD with a block appended: it differs at byte "
                       f"{k} (got {now[k:k+60]!r}, HEAD has {r.stdout[k:k+60]!r}), so an entry "
                       "that was already there was edited or removed")
        else:
            # 「doc-ops を含む」では、余分な key を足した block も通る。Acceptance は
            # 「上で逐語に固定した1 block」と言っているので、その4行を逐語で当てる。
            # 末尾に別 session の block が続いていること自体は赤にしない ── 名前の差は
            # Phase 4 の SKILLS-DELTA-DOC-OPS が観測 file の道つきで judge する持ち分。
            want = ('[skills.doc-ops]\n'
                    'source = "skills/doc-ops"\n'
                    '# the six governance roles. claude writes them; the codex surface '
                    '(~/.agents/skills) reads the same rules.\n'
                    'targets = ["claude", "codex"]')
            # 「含む」で見ると、block に注釈や別 table を添えても通る ── Acceptance が
            # 言うのは「block が1つ足された姿」ちょうど。前後の空行だけを許す。
            suffix = now[len(r.stdout):]
            # 足された部分を table ごとに割ってから見る。丸ごと1つの文字列として
            # `want` と比べると、**別 session が同じ末尾に足した skill の block** まで
            # 「余分」として赤になる ── すぐ上の注記は、それを赤にしないと言っている
            # (名前の差は Phase 4 の持ち分)。実測: doc-ops の block の後ろに別 block を
            # 足した文字列で、丸ごとの比較は `False` を返した。
            # 別 session が足す block は、その table の**前**に注釈行を連れて来ることが
            # ある。`^(?=\[)` は `[` の行でしか割らないので、その注釈は手前の chunk の
            # 末尾に残る ── doc-ops の block に他人の注釈がくっついて、逐語比較が落ちる
            # (実測: 注釈を添えた suffix で `mineb == [want]` が `False`)。末尾の注釈の
            # 塊は後ろの table のものとして繰り上げ、比較は先頭の注釈を外した本体で行う。
            # 後ろに table が無い末尾の注釈だけはその場に残る ── doc-ops の block の
            # すぐ後ろに宙ぶらりんの注釈が足されたことは、下の `stray_t` が赤にする。
            def _tables(text):
                got, carry = [], []
                for chunk in re.split(r"(?m)^(?=\[)", text):
                    if not chunk.strip():
                        continue
                    lines = chunk.rstrip("\n").split("\n")
                    tail = []
                    while lines and (not lines[-1].strip()
                                     or lines[-1].lstrip().startswith("#")):
                        tail.insert(0, lines.pop())
                    got.append("\n".join(carry + lines).strip())
                    carry = tail
                if any(x.strip() for x in carry):
                    got.append("\n".join(carry).strip())
                return [x for x in got if x]

            def _body(chunk):
                """先頭の注釈・空行を外した本体。table の中ほどの注釈は残す ──
                doc-ops の block は3行目に注釈を持つので、落とすと `want` に当たらない。"""
                lines = chunk.split("\n")
                i = 0
                while i < len(lines) and (not lines[i].strip()
                                          or lines[i].lstrip().startswith("#")):
                    i += 1
                return "\n".join(lines[i:]).strip()

            tables = _tables(suffix)
            mineb = [_body(x) for x in tables if _body(x).startswith("[skills.doc-ops]")]
            if len(mineb) != 1 or mineb[0] != want:
                out.append("what was appended to registry.toml is not exactly the block this "
                           f"plan fixes.\n--- want ---\n{want}\n--- got ---\n{suffix[:400]}")
            stray_t = [x[:80] for x in tables if not _body(x).startswith("[skills.")]
            if stray_t:
                out.append("registry.toml gained something that is not a [skills.*] table: "
                           + "; ".join(stray_t[:3]))
            if set(row) != {"source", "targets"}:
                out.append(f"[skills.doc-ops] carries keys {sorted(row)}, expected exactly "
                           "['source', 'targets']")
    return out

def shell(name, cmd, want_stdout=None):
    @label(name)
    def _():
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if r.returncode != 0:
            return [f"exited {r.returncode}\n{r.stdout[-1500:]}{r.stderr[-1500:]}"]
        if want_stdout is not None and r.stdout.strip() != want_stdout:
            return [f"stdout was {r.stdout.strip()!r}, expected {want_stdout!r}"]
        return []

shell("VALIDATE-OK", "python3 scripts/skillctl.py validate doc-ops")
def mutant_survives(testname, old, new):
    """`scripts/` と `tests/` を写した tmpdir で、`skillctl.py` の1箇所を `old` → `new` に
    替えてから同じ test を走らせ、**落ちなければ**その旨を返す。test が緑であることだけを
    見る検査は、中身の空な test も無条件に通る test も緑にする ── この Phase が足す3件は
    どれも「こう書き換えたら赤くなる」という形の約束なので、書き換えた世界で1度走らせる。
    写しで走らせられるのは、`tests/test_skillctl.py` が `Path(__file__).parents[1] /
    "scripts" / "skillctl.py"` を読む作りだから(実測)── 写した tree の中で自足する。"""
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        shutil.copytree("scripts", root / "scripts")
        shutil.copytree("tests", root / "tests")
        f = root / "scripts" / "skillctl.py"
        s = f.read_text(encoding="utf-8")
        if s.count(old) != 1:
            return [f"the mutation anchor {old!r} occurs {s.count(old)} times in "
                    "scripts/skillctl.py, so this test could not be checked against a "
                    "skillctl.py with the change undone"]
        f.write_text(s.replace(old, new), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "unittest",
                            f"tests.test_skillctl.SkillctlTest.{testname}"],
                           capture_output=True, text=True, cwd=root)
        if r.returncode == 0:
            return [f"{testname} still passes against a skillctl.py where {old!r} became "
                    f"{new!r}, so it does not check the behaviour this phase adds -- an empty "
                    "test body, or one that asserts nothing, passes exactly like this"]
    return []

# 外部 validator が在る機械でしか意味を持たない test が1件ある(`skipUnless` を付ける
# と決めた3件目)。その条件をここでも同じ形で測り、無い機械では mutant を要求しない
# ── 走らなかった test は「落ちなかった」のではなく「何も言っていない」。
QV = pathlib.Path("~/.codex/skills/.system/skill-creator/scripts/quick_validate.py").expanduser()
HAVE_QV = QV.is_file() and pathlib.Path("/usr/bin/python3").is_file()

def hooks_test(label_name, testname, old, new, needs_qv=False):
    @label(label_name)
    def _():
        r = subprocess.run([sys.executable, "-m", "unittest",
                            f"tests.test_skillctl.SkillctlTest.{testname}"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            return [f"exited {r.returncode}\n{r.stdout[-1500:]}{r.stderr[-1500:]}"]
        if needs_qv and not HAVE_QV:
            print(f"note: {testname} was not checked against a mutant because "
                  f"{QV} is not on this machine, which is also why the test itself skips",
                  file=sys.stderr)
            return []
        return mutant_survives(testname, old, new)

# 1件目は `hooks` を許可 tuple に足したこと自体を見る ── 足す前の tuple に戻せば赤。
hooks_test("HOOKS-TEST-HOOKS", "test_hooks_frontmatter_key_with_nested_block_passes",
           '    "hooks",\n', '')
# 2件目は握りつぶしが広がっていないことを見る ── 許可 tuple に `compatibility` を
# 足すと skillctl 自身も通し、`_only_unexpected_allowed_keys` が validator の苦情も
# 飲むので、demo が error に載らなくなる。そこで赤にならない test は何も見ていない。
hooks_test("HOOKS-TEST-UNEXPECTED", "test_unexpected_key_outside_the_allow_list_still_fails",
           '    "hooks",\n', '    "hooks",\n    "compatibility",\n')
# 3件目は「別の理由の苦情は今までどおり出る」ことを見る ── 握りつぶしを無条件に
# すれば赤になるはず。
# 変異させるのは**複製経路**そのもの。`_revalidate_without` が常に空を返す = 握りつぶす
# だけの実装に戻す、ということで、test の (b) が落ちなければ (b) は書かれていない。
hooks_test("HOOKS-TEST-OTHER", "test_other_skill_creator_complaints_still_surface",
           '    if not again.returncode:\n        return ""\n',
           '    return ""\n', needs_qv=True)
shell("SKILLCTL-TESTS-OK", "python3 -m unittest tests.test_skillctl")
shell("SELFTEST-1-OK", "python3 skills/doc-ops/reference/check_six_roles.py --self-test", "ok")
shell("SELFTEST-2-OK", "python3 skills/doc-ops/reference/list_six_role_targets.py --self-test", "ok")

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
