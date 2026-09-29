# _dev/plan/doc-ops-skill.md が呼ぶ検査。計画本文の heredoc から一字も変えずに写して
# 始まり、以降は seats の指摘をここで直している ── 計画は決定を持ち、実装はここが持つ。
# 走らせ方: cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phase4.py
# 緑は exit 0 と stdout に Phase 4 の label 列。赤は exit 1 で、stderr が落ちた検査を名指す。

import ast, datetime, difflib, json, os, pathlib, re, subprocess, sys, tempfile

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
WANT = ['MECHANISM-OBSERVED', 'HOOKS-DECLARED', 'CODEX-HOOK-DECLARED',
        'CODEX-HOOK-INSTALLED', 'HOTPATH-MARK',
        'RIKA-VOCAB-OK', 'SKILLS-DELTA-DOC-OPS', 'VALIDATE-ALL-OK']

MARK = "skills/doc-ops/scripts/mark_ran.py"
GATE = "skills/rika-chan/reference/doc_ops_gate.py"
# hot path の5手目。Global Constraints が逐語で固定した文言の1つ。下の2つの検査は
# 「この句を含む行」ではなく「strip したらこの文字列ちょうど」で当てる ── 含む行を
# 許すと、同じ行に別の command や註を書き足した5手目が通る。
HOTLINE = ("- Mark the run: the skill's PostToolUse hook runs `scripts/mark_ran.py` on this run's "
           "first successful tool call; nothing to type here.")
# refusals.log の時刻。UTC・末尾 `Z` だけを通す ── offset 形式や tz 無しを許すと、
# Phase 5 が aware な cutoff と比べたときに TypeError になる。
TS = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)"

def codex_refused(r):
    """codex 面の拒否は2つの形のどちらかで出る、という前提で読む。

    claude 面は測れている(exit 2 + stderr)。codex の `UserPromptSubmit` は測れて
    いない ── binary の schema `user-prompt-submit.command.output` が
    `{"decision": {"enum": ["block"]}, "reason": ...}` を持つので stdout 形が在ることは
    判るが、exit 2 も同時に効くかは判らない。どちらかに決め打った検査は、計画が
    `CODEX-BLOCK` で測るより先に答を固定してしまい、測った結果が違えば正しい実装を
    赤にする(seats round 54、assumption 席)。だからここでは**どちらの形も拒否と読む**。
    どちらが codex に実際に効くかは `CODEX-BLOCK` probe の仕事で、どちらも効かない
    場合は計画の穴として owner へ返す ── それは Escalation に書いてある。"""
    if r.returncode == 2:
        return True
    if r.returncode == 0:
        try:
            return json.loads(r.stdout or "{}").get("decision") == "block"
        except json.JSONDecodeError:
            return False
    return False

# 拒否を2つの形で読む以上、通過も2つの形の**どちらでもない**ことを要る。
# exit code だけを見る通過 probe は、exit 0 のまま `{"decision":"block"}` を返して
# 全 prompt を塞ぐ gate を緑で通す ── 拒否 probe を厳しくした分だけ、通過 probe が
# 甘くなっていた(seats round 55: coldread・attacker・citation の3席が同じ穴を指した)。
def codex_passed(r):
    return r.returncode == 0 and not codex_refused(r)

def feed(script, payload, home):
    env = dict(os.environ, HOME=str(home))
    return subprocess.run([sys.executable, script], input=json.dumps(payload),
                          capture_output=True, text=True, env=env)

@label("MECHANISM-OBSERVED")
def _():
    # 両 script を、hook が渡すのと同じ形の JSON で直接動かす。tmpdir を HOME に見立てる。
    out = []
    with tempfile.TemporaryDirectory() as d:
        home = pathlib.Path(d)
        sid = "probe-session-0001"
        # hook payload と同じ key。`tool_name` を入れるのは、log の `tool=` が本当に
        # payload から来ているかを下で見るため ── 定数を書く gate でも `tool=(\S+)` の
        # 形だけは満たしてしまい、Phase 5 の観測2の `tool=-` 判定が空になる。
        # `hook_event_name` を入れるのは、gate が両面で1本だからである ── これが
        # `PreToolUse` なら gate は `tool_input` の command を、`UserPromptSubmit` なら
        # `prompt` を見る。下でその両方を流し、分岐が本当に在ることを見る。
        payload = {"session_id": sid, "hook_event_name": "PreToolUse",
                   "tool_name": "Bash",
                   "tool_input": {"command": "cat ~/.agents/skills/rika-chan/SKILL.md"}}
        marker = home / ".local" / "state" / "agent-harness" / "doc-ops" / f"{sid}.ran"
        r = feed(GATE, payload, home)
        if r.returncode != 2:
            out.append(f"gate with no marker exited {r.returncode}, expected 2")
        if "run the doc-ops skill first" not in (r.stderr + r.stdout):
            out.append("gate's refusal does not carry 'run the doc-ops skill first'")
        # 拒んだ gate が自分で marker を置いていないこと。置く gate でも下の
        # 「mark して通る」列はそのまま緑になるので、ここで見なければ marker は
        # 「doc-ops が走った」ことの証拠でなくなり、Phase 5 の観測1が空証明になる。
        if marker.exists():
            out.append(f"the gate created {marker} while refusing, so the marker no longer proves "
                       "that doc-ops itself ran")
        # 同じ session で**二度**拒ませる。拒否が1回きりの probe では、`seq` に定数 1 を
        # 書く gate がそのまま通り、「session ごとに1から数える」という約束を誰も見て
        # いないことになる。二度目は tool 名も変える ── `tool=` が payload から来て
        # いることも、1件だけの一致では決まらない。
        r = feed(GATE, {"session_id": sid, "hook_event_name": "PreToolUse",
                        "tool_name": "Read",
                        "tool_input": {"file_path": "/x/skills/rika-chan/SKILL.md"}}, home)
        if r.returncode != 2:
            out.append(f"the gate's second refusal in the same session exited {r.returncode}, "
                       "expected 2")
        # claude 面の最初の一手が rika-chan の綴りを**含まない**とき。ここが exit 0 を
        # 返す gate は、その成功で `once: true` に外され、二度と走らない ── done_criteria
        # 例2 は満たされない。claude 面の hook は rika-chan を起動した session にしか
        # 登録されないので、走っていること自体が絞り込みであり、綴りは見てはならない。
        # (seats round 54: 5席が runtime をまたいでここを突いた。)
        r = feed(GATE, {"session_id": sid, "hook_event_name": "PreToolUse",
                        "tool_name": "Bash",
                        "tool_input": {"command": "git status --short"}}, home)
        if r.returncode != 2:
            out.append(f"the gate let through a claude first call that does not spell rika-chan "
                       f"(exit {r.returncode}, expected 2). On the claude surface the hook is "
                       "registered only in a session that invoked rika-chan, so passing here is "
                       "a successful run and `once: true` removes the gate for good")
        r = feed(MARK, payload, home)
        if r.returncode != 0:
            out.append(f"mark_ran exited {r.returncode}: {r.stderr.strip()[:200]}")
        if not marker.is_file():
            out.append(f"mark_ran did not create {marker}")
        r = feed(GATE, payload, home)
        if not codex_passed(r):
            out.append(f"gate after the marker exited {r.returncode} with stdout "
                       f"{(r.stdout or '').strip()[:120]!r}, expected a pass")
        # 別 session の marker では通らないこと。この1本は **codex 面の形**で流す ──
        # `UserPromptSubmit` には `tool_name` が無く、判定材料は `prompt` だけである。
        # claude 面の payload しか流さない probe では、gate が `tool_input` しか読めなく
        # ても全部緑になり、codex 面は Phase 5 で初めて落ちる。
        r = feed(GATE, {"session_id": "probe-session-0002",
                        "hook_event_name": "UserPromptSubmit",
                        "prompt": "$rika-chan go"}, home)
        if not codex_refused(r):
            out.append(f"gate for a different session exited {r.returncode} with stdout "
                       f"{r.stdout.strip()[:120]!r}, which is neither refusal form "
                       "(exit 2, or exit 0 with {\"decision\": \"block\"} on stdout). "
                       "This payload is the codex leg: it names rika-chan only in `prompt`")
        # codex 面で **rika-chan を名指さない** prompt は素通りすること。ここが通らない
        # gate は codex の全 session を拒む gate で、out_of_scope の「対象の agent は
        # rikachan だけ」を破る。
        r = feed(GATE, {"session_id": "probe-session-0003",
                        "hook_event_name": "UserPromptSubmit",
                        "prompt": "list the files in this directory"}, home)
        if not codex_passed(r):
            out.append(f"the gate refused an unrelated codex prompt (exit {r.returncode}, stdout "
                       f"{r.stdout.strip()[:120]!r}); it must only refuse prompts that name "
                       "rika-chan. Passing means exit 0 **and** no block decision on stdout -- "
                       "a gate that always writes the decision json refuses every codex session")
        # codex 面の marker 経路。codex は SKILL.md frontmatter の hook を読まないので
        # `mark_ran.py` はそこでは走らず、`[surfaces.codex].events` に `PostToolUse` も
        # 無い ── `UserPromptSubmit` の prompt に `doc-ops` の綴りが在るときに、この
        # gate 自身が marker を置くのが codex 面で唯一の経路である。これが無いと、
        # codex で doc-ops を通しても marker が生まれず、gate は永久に拒み続ける
        # (seats round 54: 4席・3 runtime。owner 裁定 2026-09-24 で「非対称を受け入れる」)。
        csid = "probe-session-0004"
        cmarker = home / ".local" / "state" / "agent-harness" / "doc-ops" / f"{csid}.ran"
        r = feed(GATE, {"session_id": csid, "hook_event_name": "UserPromptSubmit",
                        "prompt": "$doc-ops route today's decision"}, home)
        if not codex_passed(r):
            out.append(f"the codex leg refused a doc-ops prompt (exit {r.returncode}, stdout "
                       f"{(r.stdout or '').strip()[:120]!r}, expected a pass)")
        if not cmarker.is_file():
            out.append(f"a codex prompt naming doc-ops did not create {cmarker.name}; on codex this "
                       "gate is the only path that writes the marker, so without it rika-chan is "
                       "refused forever")
        r = feed(GATE, {"session_id": csid, "hook_event_name": "UserPromptSubmit",
                        "prompt": "$rika-chan go"}, home)
        if not codex_passed(r):
            out.append(f"the codex leg refused rika-chan in a session where doc-ops had already "
                       f"been asked for (exit {r.returncode}, stdout "
                       f"{(r.stdout or '').strip()[:120]!r}, expected a pass)")
        # 同じ prompt が両方を名指したとき ── 先に置いて、あとで見るので通る。
        # owner が順序どおりに頼んでいる形であり、拒むのは裁定の読み違いになる。
        r = feed(GATE, {"session_id": "probe-session-0005",
                        "hook_event_name": "UserPromptSubmit",
                        "prompt": "run $doc-ops first, then $rika-chan"}, home)
        if not codex_passed(r):
            out.append(f"the codex leg refused a prompt that asks for doc-ops before rika-chan "
                       f"(exit {r.returncode}, stdout {(r.stdout or '').strip()[:120]!r}): "
                       "the gate must mark first, then check")
        # 冪等: 二度目の mark も成功する(`once: true` が効かなかった場合の吸収)
        r = feed(MARK, payload, home)
        if r.returncode != 0:
            out.append(f"a second mark_ran exited {r.returncode}, expected 0 (it must be idempotent)")
        # session を名指さない stdin は**両側とも** exit 2(推測で通さない)。
        # mark 側だけ見ても、gate が session 無しを素通りさせないことは示せない。
        r = feed(MARK, {}, home)
        if r.returncode != 2:
            out.append(f"mark_ran with no session id exited {r.returncode}, expected 2")
        r = feed(GATE, {}, home)
        if r.returncode != 2:
            out.append(f"the gate with no session id exited {r.returncode}, expected 2 "
                       "(a sessionless stdin must not be read as a marked session)")
        # Phase 5 の観測2は、gate が残す log の**形**に全面的に依存している。
        # exit code だけを見て通すと、log を書かない gate や field 名の違う gate が
        # この Phase を抜けて、Phase 5 で初めて落ちる。ここで形を確かめる。
        log = home / ".local" / "state" / "agent-harness" / "doc-ops" / "refusals.log"
        if not log.is_file():
            out.append(f"the gate refused four times but wrote no {log.name}")
        else:
            # 空行を飛ばさない。飛ばすと、正しい行の間に空行を挟む gate が通り、
            # 「拒否1回につき1行」という log の形が守られているとは言えなくなる
            # (飛ばした上で元の行と `zip` していたので、空行が1本在るだけで
            # `bad_lines` が別の行を指す取り違えも起きていた)。`strip()` も外す ──
            # 前後に空白を足した行も、この形の行ではない。
            lines = log.read_text(encoding="utf-8").splitlines()
            rows = [re.match(r"^" + TS + r" session=(?P<sid>\S+) event=(?P<event>\S+)"
                             r" tool=(?P<tool>\S+) seq=(?P<seq>\d+)$", l)
                    for l in lines]
            if any(m is None for m in rows):
                bad_lines = [repr(l) for l, m in zip(lines, rows) if m is None]
                out.append("refusals.log has lines that are not "
                           "'<YYYY-MM-DDThh:mm:ssZ> session=<id> event=<name> "
                           "tool=<name|-> seq=<n>': "
                           + "; ".join(bad_lines[:3]))
            else:
                # log に居てよい session はこの2つだけ。session を名指さない stdin での
                # 拒否は「書かない」が仕様なので、3つ目の session id が現れたら赤。
                seen_ids = {m.group("sid") for m in rows}
                if seen_ids != {sid, "probe-session-0002"}:
                    out.append(f"refusals.log names sessions {sorted(seen_ids)}, expected "
                               f"exactly {sorted({sid, 'probe-session-0002'})} "
                               "(a sessionless refusal must not be logged)")
                mine = [m for m in rows if m.group("sid") == sid]
                other = [m for m in rows if m.group("sid") == "probe-session-0002"]
                # `event=` は payload の `hook_event_name` そのもの。claude 面の2本は
                # `PreToolUse`、codex 面の1本は `UserPromptSubmit` ── ここが定数なら、
                # Phase 5 が面ごとに読み分ける判定材料が消える。
                if [m.group("event") for m in mine] != ["PreToolUse"] * 3:
                    out.append(f"refusals.log event for {sid} is "
                               f"{[m.group('event') for m in mine]}, expected three PreToolUse "
                               "(the gate must write the payload's own hook_event_name)")
                if [m.group("event") for m in other] != ["UserPromptSubmit"]:
                    out.append("refusals.log event for the codex-leg session is "
                               f"{[m.group('event') for m in other]}, expected "
                               "['UserPromptSubmit'] (a constant here hides which surface refused)")
                # tool 名は payload から来たものちょうど。`tool_name` を渡した側は
                # `Bash`、渡さなかった側は `-`。どちらかが定数なら、そこで割れる。
                # 3本目は rika-chan の綴りを含まない claude 面の呼び出し。claude 面で
                # 綴りを見ない gate だけがこれを拒み、log に残す。
                if [m.group("tool") for m in mine] != ["Bash", "Read", "Bash"]:
                    out.append(f"refusals.log tool for {sid} is {[m.group('tool') for m in mine]}, "
                               "expected ['Bash', 'Read', 'Bash'] (the gate must write each "
                               "payload's own tool_name, not a constant; the third is the call "
                               "that does not spell rika-chan)")
                if [m.group("tool") for m in other] != ["-"]:
                    out.append("refusals.log tool for the second session is "
                               f"{[m.group('tool') for m in other]}, expected ['-'] (a payload with "
                               "no tool_name must write '-', which is every codex-leg refusal)")
                if [m.group("seq") for m in mine] != ["1", "2", "3"]:
                    out.append(f"refusals.log seq for {sid} is {[m.group('seq') for m in mine]}, "
                               "expected ['1', '2', '3'] (three refusals before the mark: seq "
                               "counts within one session and starts at 1, so a constant fails "
                               "here)")
                if [m.group("seq") for m in other] != ["1"]:
                    out.append("refusals.log seq for the second session is "
                               f"{[m.group('seq') for m in other]}, expected ['1'] "
                               "(seq counts per session, not across the log)")
                for m in rows:
                    try:
                        ts = datetime.datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
                    except ValueError:
                        out.append(f"refusals.log timestamp {m.group(1)!r} is not ISO 8601"); continue
                    if ts.utcoffset() != datetime.timedelta(0):
                        out.append(f"refusals.log timestamp {m.group(1)!r} is not UTC")
    return out

@label("HOOKS-DECLARED")
def _():
    # 部分文字列の有無では、event・matcher・command・once が同じ1つの hook に属することを示せない。
    # 計画は block を逐語で固定しているので、切り出した block を1字単位で照合する。
    want = {
     "skills/doc-ops/SKILL.md": '''hooks:
  PostToolUse:
    - matcher: "*"
      hooks:
        - type: command
          command: "python3 $HOME/.claude/skills/doc-ops/scripts/mark_ran.py"
          once: true''',
     "skills/rika-chan/SKILL.md": '''hooks:
  PreToolUse:
    - matcher: "*"
      hooks:
        - type: command
          command: "python3 $HOME/.claude/skills/rika-chan/reference/doc_ops_gate.py"
          once: true''',
    }
    out = []
    for path, block in want.items():
        text = pathlib.Path(path).read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        if not m:
            out.append(f"{path}: no --- frontmatter block at the top of the file"); continue
        fm = m.group(1).splitlines()
        # top-level key の重複を先に潰す。YAML は後勝ちなので、2つ目の空の `hooks:` を
        # 足せば機構は死ぬのに、1つ目だけを見る検査は緑のままになる。
        # 実測: `skillctl.py` の frontmatter 検査も外部 validator も重複 key を弾かない。
        tops = [re.match(r"^([A-Za-z0-9_-]+):", l) for l in fm]
        names = [x.group(1) for x in tops if x]
        dup = sorted({k for k in names if names.count(k) > 1})
        if dup:
            out.append(f"{path}: frontmatter declares {dup} more than once (YAML takes the last)")
        if names.count("hooks") != 1:
            out.append(f"{path}: frontmatter has {names.count('hooks')} top-level 'hooks:' lines, expected 1")
            continue
        i = next(k for k, l in enumerate(fm) if l.startswith("hooks:"))
        j = next((k for k in range(i + 1, len(fm)) if re.match(r"^[A-Za-z0-9_-]+:", fm[k])), len(fm))
        got = "\n".join(fm[i:j]).rstrip()
        if got != block:
            out.append(f"{path}: the hooks block is not the one this plan fixes.\n--- want ---\n{block}\n--- got ---\n{got}")
            continue
        # block が逐語でも、file の残りが HEAD のままとは限らない。HEAD からの行 diff が
        # **insert だけ**で、足された行が hooks block(と doc-ops 側の hot path 1行)に
        # 尽きることを見る ── この Phase は「宣言を足す」だけで、他の行には触らない。
        r = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        if r.returncode:
            out.append(f"{path}: not readable at HEAD, so the added lines cannot be isolated"); continue
        # 行末まで含めて取る ── `splitlines()` だけだと、末尾の改行を落とした書き換えが
        # diff に出ず、「足しただけ」の検査が素通りする(実測: 今の rika-chan の SKILL.md は
        # 改行で終わり、それを削っても `splitlines()` の結果は変わらない)。改行の増減は
        # 下の `insert だけ` の判定で replace として出る。
        was, now = r.stdout.splitlines(keepends=True), text.splitlines(keepends=True)
        ops = [o for o in difflib.SequenceMatcher(None, was, now).get_opcodes() if o[0] != "equal"]
        if any(o[0] != "insert" for o in ops):
            out.append(f"{path}: lines present at HEAD were changed or deleted, not only added to; "
                       f"the line diff is {ops}")
            continue
        # 空行も「足された行」として数える。捨てると、両 SKILL.md のどこにでも空行を
        # 足せてしまい、Acceptance の「足されたのは hooks block(と hot path の1行)に
        # 尽きる」が空文になる。この Phase が足すのは下の `allowed` の行ちょうどで、
        # その中に空行は無いので、空行が1本でも足されていればここで名指される。
        added = [l.rstrip("\n") for o in ops for l in now[o[3]:o[4]]]
        allowed = list(block.splitlines())
        if path == "skills/doc-ops/SKILL.md":
            # 許すのは「その句を含む行」ではなく**この行そのもの**。含む行を許して
            # それをそのまま allowed に積むと、同じ行に書き足した command や散文が
            # 「許した行」として自分を通してしまう。
            hot = [l for l in added if l.strip() == HOTLINE]
            near = [l.strip()[:90] for l in added if "mark_ran.py" in l and l.strip() != HOTLINE]
            if len(hot) != 1:
                out.append(f"{path}: {len(hot)} added lines are the hot-path mark line verbatim, "
                           f"expected 1 (near misses: {near[:3]})")
            allowed += hot
        if sorted(added) != sorted(allowed):
            out.append(f"{path}: the added lines are not exactly the ones this plan fixes: "
                       f"unexpected {[l for l in added if l not in allowed][:5]}, "
                       f"missing {[l for l in allowed if l not in added][:5]}")
    return out

@label("CODEX-HOOK-DECLARED")
def _():
    """codex 面の gate は skill file ではなく config 層に在るので、`HOOKS-DECLARED` は
    それを一切見ない。この label が無いと `harness/config/hooks.toml` は Targets に
    在って検査の無い path になり、done_criteria の codex 側が宣言すらされないまま
    Phase 5 の観測2bで初めて落ちる。

    見るのは3つ ── (1) 足した宣言が計画の固定どおりであること、(2) 既存の宣言を
    1 byte も動かしていないこと、(3) render がその宣言を codex 面へ実際に出すこと。
    (3) が要るのは、`hooks.toml` に書いただけでは `~/.codex/hooks.json` に出ない
    経路が在るため ── `harness/config/surfaces.toml` の `[surfaces.codex].events` に
    その event が無ければ `render_harness.py:249` が例外を上げる(この計画は
    `UserPromptSubmit` が既に宣言済みなので surfaces.toml に触らない。触らないことの
    裏は、下で HEAD との一致を見ることで取る)。"""
    out = []
    HOOKS = pathlib.Path("harness/config/hooks.toml")
    SURF = pathlib.Path("harness/config/surfaces.toml")

    # (2) 既存の宣言は動かさない。HEAD と行単位で比べ、`insert` 以外の opcode が
    # 出たら赤 ── 既存 hook の event を1つ足すような「足しただけ」に見える改変も、
    # 行の置換として出る。
    r = subprocess.run(["git", "show", f"HEAD:{HOOKS.as_posix()}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        out.append(f"cannot read HEAD:{HOOKS} to compare against")
    else:
        was, now = r.stdout.splitlines(keepends=True), HOOKS.read_text(encoding="utf-8").splitlines(keepends=True)
        ops = [o for o in difflib.SequenceMatcher(None, was, now).get_opcodes() if o[0] != "equal"]
        if any(o[0] != "insert" for o in ops):
            out.append(f"{HOOKS}: declarations present at HEAD were changed or deleted, not only "
                       f"added to; the line diff is {ops}")

    # surfaces.toml は触らない。HEAD と 1 byte 違えば赤 ── この計画がそこへ手を
    # 入れる理由は無く、入っていれば説明のつかない差分である。
    rs = subprocess.run(["git", "show", f"HEAD:{SURF.as_posix()}"],
                        capture_output=True, text=True)
    if rs.returncode != 0:
        out.append(f"cannot read HEAD:{SURF} to compare against")
    elif rs.stdout != SURF.read_text(encoding="utf-8"):
        out.append(f"{SURF} differs from HEAD; this plan declares it untouched because "
                   "[surfaces.codex].events already carries UserPromptSubmit")

    # (1) 足した宣言そのもの。`tomllib` で読む ── 文字列一致では、同じ語を註に
    # 書いただけの file が通る。
    import tomllib
    try:
        cfg = tomllib.loads(HOOKS.read_text(encoding="utf-8"))
    except Exception as exc:
        return out + [f"{HOOKS} does not parse as TOML: {exc}"]
    rows = [h for h in cfg.get("hooks", []) if h.get("id") == "doc-ops-gate"]
    if len(rows) != 1:
        return out + [f"{HOOKS} declares {len(rows)} hooks with id 'doc-ops-gate', expected 1"]
    h = rows[0]
    if h.get("claude_events") != []:
        out.append(f"the doc-ops-gate declaration has claude_events={h.get('claude_events')!r}, "
                   "expected [] -- the claude surface is carried by the SKILL.md frontmatter hook, "
                   "and declaring it here too would run the gate twice")
    if h.get("codex_events") != ["UserPromptSubmit"]:
        out.append(f"the doc-ops-gate declaration has codex_events={h.get('codex_events')!r}, "
                   "expected ['UserPromptSubmit'] -- PreToolUse never fires for a codex skill use "
                   "because the SKILL.md body is expanded into the prompt before the model runs")
    # 走らせる script そのもの。event の顔ぶれだけを見る検査は、`render_harness.py` が
    # 受けてしまう**別の**実在 script を指した行を緑にする(`:198-203` は「ちょうど一方が
    # 在り、repo 相対で実在する」までしか要求しない)── その世界では codex 面の gate は
    # 宣言されているのに rika-chan と無関係な script を走らせる。
    if h.get("script") != GATE:
        out.append(f"the doc-ops-gate declaration has script={h.get('script')!r}, expected {GATE!r} "
                   "-- render_harness.py:198-203 accepts any existing repo-relative path, so the "
                   "event lists alone do not establish that this row runs the gate")
    if "external_script" in h:
        out.append("the doc-ops-gate declaration carries external_script; this gate is owned by "
                   "this repo and must be declared with `script` so render resolves and checks it "
                   "(render_harness.py:198-199 refuses both keys together anyway)")
    # 4つの値を名指すだけでは足りない。`render_harness.py:240-271` は同じ行の
    # `matchers` / `timeouts` / `status_messages` / `default_timeout` も読むので、
    # 名指していない key を足した宣言が緑のまま render を通る ── `matchers` を
    # 足せば掛かる prompt が絞られ、`timeouts` を 0 にすれば gate は毎回時間切れで
    # 死ぬ。どちらも「宣言は計画どおり」を保ったまま門を開ける(seats round 55、
    # attacker 席)。だから許す key を**顔ぶれで**閉じる。
    ALLOWED_KEYS = {"id", "script", "claude_events", "codex_events"}
    extra = sorted(set(h) - ALLOWED_KEYS)
    if extra:
        out.append(f"the doc-ops-gate declaration carries keys this plan does not fix: {extra}. "
                   "render_harness.py:240-271 acts on matchers/timeouts/status_messages/"
                   "default_timeout from this same row, so a key left unnamed here can narrow "
                   "or disable the gate while every value above still reads as declared. Add it "
                   "to the plan's Targets line with its value, or remove it.")
    # surfaces.toml が実際にその event を codex へ許していること。ここを読まずに
    # render まで進むと、落ち方が `render_harness.py` の例外になって理由が遠くなる。
    try:
        surf = tomllib.loads(SURF.read_text(encoding="utf-8"))
        ev = surf.get("surfaces", {}).get("codex", {}).get("events", [])
    except Exception as exc:
        ev = []
        out.append(f"{SURF} does not parse as TOML: {exc}")
    if "UserPromptSubmit" not in ev:
        out.append(f"[surfaces.codex].events is {ev!r} and does not carry 'UserPromptSubmit', so "
                   "render_harness.py:249 will raise instead of emitting this hook")

    # (3) render が黙って通ること。`--check` は静的な生成物が最新かを見る。
    rr = subprocess.run(["python3", "scripts/render_harness.py", "--check"],
                        capture_output=True, text=True)
    if rr.returncode != 0:
        out.append("render_harness.py --check is not clean after adding the codex declaration: "
                   + (rr.stderr or rr.stdout).strip()[:300])

    # (4) codex 面へ実際に出ること。**`--check` だけでは足りない** ──
    # `render_harness.py:447-453` は `--runtime-out` が在るときにしか
    # `runtime_expected()` / `render_hooks()` を呼ばないので、`--check` 単体は
    # codex-hooks.json を一度も作らない。つまりこの行が render を通るかどうかを
    # `--check` は見ていない(seats round 54、3席)。呼ぶのは CLI ではなく関数そのもの
    # ── CLI を `--runtime-out` 付きで走らせると静的な生成物まで書き直しに行くので、
    # 検査が作業 tree を触ることになる。tmpdir は runtime_expected が返す dict の
    # key になるだけで、書き込みはしない。
    import tempfile, json as _json
    try:
        sys.path.insert(0, "scripts")
        import render_harness
        with tempfile.TemporaryDirectory() as d:
            expected = render_harness.runtime_expected(
                pathlib.Path(d), render_harness.machine_context())
        codex = _json.loads(next(v for k, v in expected.items() if k.name == "codex-hooks.json"))
    except Exception as exc:
        out.append(f"rendering the runtime hooks raised {type(exc).__name__}: {exc} -- the codex "
                   "declaration does not survive render_hooks(), and `--check` alone never calls it")
        return out
    rows = _json.dumps(codex, ensure_ascii=False)
    if "UserPromptSubmit" not in codex.get("hooks", {}):
        out.append(f"the rendered codex hooks carry no UserPromptSubmit event: {rows[:200]}")
    elif GATE.rsplit("/", 1)[-1] not in rows:
        out.append(f"the rendered codex hooks carry a UserPromptSubmit event that does not run "
                   f"{GATE.rsplit('/', 1)[-1]}: {rows[:300]}")

    # (5) codex 面を1本ちょうどと縛っている test が、**2本ちょうど**に直っていること。
    # Targets は「数と顔ぶれだけを直し、assert の形は変えない」と書いている。その
    # 約束を誰も見ていなかったので、この Target の中では緩めても消しても緑だった
    # ── `assertEqual` を `assertIn` にすれば、以後この repo は codex 面に何本
    # 生えても気づかない(seats round 55、attacker・coldread 席)。
    TRH = pathlib.Path("tests/test_render_harness.py")
    if not TRH.is_file():
        out.append(f"{TRH} is missing")
        return out
    trh = TRH.read_text(encoding="utf-8")
    m = re.search(r"self\.assertEqual\(list\(codex\[.hooks.\]\),\s*(\[[^\]]*\])\)", trh)
    if not m:
        out.append(f"{TRH} no longer asserts the codex event list with assertEqual(list(...), [...]). "
                   "This plan adds one codex event and fixes the count and the membership there; "
                   "weakening the assertion (assertIn, a subset, a deletion) is how the repo stops "
                   "noticing the next hook that appears on that surface.")
    else:
        try:
            got = sorted(ast.literal_eval(m.group(1)))
        except (ValueError, SyntaxError):
            got = None
        if got != ["SessionStart", "UserPromptSubmit"]:
            out.append(f"{TRH} asserts the codex events are {m.group(1)}; after this phase they are "
                       "exactly SessionStart and UserPromptSubmit")
    # 直すのは数と顔ぶれだけ。同じ test が持っていた他の assert は残っていること。
    for needle in ('self.assertIn("lavish-axi", commands[0])',
                   'self.assertIn(str(render_harness.ROOT / "harness" / "hooks"), claude)'):
        if needle not in trh:
            out.append(f"{TRH} no longer carries `{needle}`: this plan fixes the count and the "
                       "membership of the codex event list and changes nothing else in that test")
    return out

@label("CODEX-HOOK-INSTALLED")
def _():
    """宣言と render が通っても、codex の面にはまだ何も届いていない。

    `~/.codex/hooks.json` は `harnessctl.py` が install のたびに新しい
    `rendered/<machine>/<stamp>/codex-hooks.json` を作って張り替える symlink で
    (`harnessctl.py:270-271`)、`render_harness.py --check` はその張り替えを一切
    しない。つまり `CODEX-HOOK-DECLARED` が全部緑でも、codex は古い render を
    読み続ける ── そして Phase 5 の観測2b は owner に「新しい hook を trust しろ」
    と頼む。配っていない hook は trust のしようがない(seats round 55: coldread と
    assumption が同じ穴を別の経路で指した)。

    machine 名を省かない。裸の `install` は `--device <hostname>` で render するが、
    この機械の管理名は `mac-main` で hostname ではない ── 省くと device identity が
    分岐して、既存の symlink 群と衝突する(docs/decisions/2026-07-19-harvest-family.md)。
    `--replace` は必須 ── `codex/hooks` の `_surface_status` は中身で判定する label で
    (`harnessctl.py:331-339`)、この計画は中身を変えるのだから必ず `drift` になり、
    `install_surfaces` は `ok-link` でない dest に対して `replace` 無しでは
    `collision` を上げる(`:461-467`。`dry_run` より手前なので preview も走らない)。
    その前に `audit` を走らせて、`GOOD_STATUSES` の外に出た行が、この Phase が
    起こした `codex/hooks` の drift と、Phase 1 が登録して Phase 5 が導入する
    doc-ops の2行(`claude`/`codex` とも `missing`)だけであることを確かめる ──
    `--replace` はそれ以外の行も書き直す。`audit` は repo を触らないが読むだけでも
    なく、走らせるたびに render directory を1つ state に残す。戻し方は
    `python3 scripts/harnessctl.py rollback <transaction_id>` で、install が出す id は
    skill 側と surface 側を束ねた group id、1回で両方戻る(`:777-788`)。"""
    out = []
    live = pathlib.Path.home() / ".codex" / "hooks.json"
    if not live.exists():
        return [f"{live} does not exist: codex has no managed hooks at all. This plan does not "
                "create that file by hand -- read `harnessctl.py --machine mac-main audit` "
                "first, then run `python3 scripts/harnessctl.py --machine mac-main install "
                "--replace` and record the transaction id it prints."]
    try:
        doc = json.loads(live.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{live} is not readable as JSON ({type(exc).__name__}: {exc})"]
    hooks = doc.get("hooks", {})
    blob = json.dumps(doc, ensure_ascii=False)
    if "UserPromptSubmit" not in hooks:
        out.append(f"{live} carries no UserPromptSubmit event, so the gate is declared and "
                   f"rendered but not installed. Its events are {sorted(hooks)}. Run "
                   "`python3 scripts/harnessctl.py --machine mac-main install --replace` -- "
                   "not a bare `install` (this machine's managed name is mac-main, not its "
                   "hostname) and not without --replace (codex/hooks is drift by construction "
                   "here, and install refuses a drifted dest). Read `audit` before you do.")
    elif "AGENT_HARNESS_HOOK=doc-ops-gate" not in blob:
        out.append(f"{live} carries a UserPromptSubmit event that is not this gate: no command "
                   f"under it names AGENT_HARNESS_HOOK=doc-ops-gate. Installed: {blob[:300]}")
    elif GATE.rsplit("/", 1)[-1] not in blob:
        out.append(f"{live} runs doc-ops-gate but the command does not name "
                   f"{GATE.rsplit('/', 1)[-1]}: {blob[:300]}")
    # 足すだけ。既に住んでいる SessionStart を落としていないこと ── install は
    # 面ごと張り替えるので、宣言を1つ消した状態で install すると黙って消える。
    if "SessionStart" not in hooks:
        out.append(f"{live} no longer carries SessionStart. This plan adds a hook and removes "
                   "none; a render that dropped it means harness/config/hooks.toml lost a "
                   "declaration. Do not re-install over it -- take it to the owner.")
    return out

@label("HOTPATH-MARK")
def _():
    # Phase 1 は hot path を4手で書き、この行を書かないことになっている(Phase 1 の
    # SKILLMD-OK が書いてあれば赤にする)。足すのはこの Phase ── hook と同じ commit で。
    # file 全体ではなく `## Hot path` 節の中を見る ── 別の見出しの下に置いても通る検査では、
    # 「hot path の5手目」を見たことにならない。
    body = pathlib.Path("skills/doc-ops/SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"(?m)^## Hot path\s*$", body)
    if not m:
        return ["skills/doc-ops/SKILL.md に '## Hot path' 見出しが無い"]
    rest = body[m.end():]
    n = re.search(r"(?m)^## ", rest)
    hot = rest[:n.start()] if n else rest
    # 「含む」ではなく、strip したら HOTLINE ちょうどの行がちょうど1本。
    at = [l for l in hot.splitlines() if l.strip() == HOTLINE]
    # 1本在るだけでは「5手目」にならない ── Phase 1 の4手順の**前**に置いても通る。
    # 節を箇条の列に畳んで、長さが5で、最後がこの行であることまで見る。
    def bulletlist(sec):
        """`- ` で始まる行から、次の `- ` か空行までを1つの箇条として畳んで返す。"""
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
    items = bulletlist(hot)
    want_last = " ".join(HOTLINE[2:].split())
    if len(at) == 1 and len(items) == 5 and items[-1] == want_last:
        return []
    if len(at) == 1:
        tail = items[-1][:70] if items else "(no bullets)"
        return [f"skills/doc-ops/SKILL.md の '## Hot path' 節は、Phase 1 の4手順のあとに "
                f"この行を**5手目として最後に**置く形であるべきだが、箇条は {len(items)} 本で "
                f"末尾は {tail!r}"]
    near = [l.strip()[:90] for l in hot.splitlines() if "mark_ran.py" in l and l.strip() != HOTLINE]
    where = " (file の別の場所には在る)" if HOTLINE in body else ""
    return [f"skills/doc-ops/SKILL.md の '## Hot path' 節に {HOTLINE!r} の行が {len(at)} 本、"
            f"1本であるべき{where} ── この Phase が hook と一緒に足す5手目。惜しい行: {near[:3]}"]

@label("RIKA-VOCAB-OK")
def _():
    # Phase 2 の `RIKA-CLEAN` は Phase 2 の時点の rika-chan しか見ていない。この Phase は
    # そのあとに**新しい生きた file** を rika-chan へ足す(`doc_ops_gate.py`)ので、そこに
    # 6役の語を書いても、どの Phase の Acceptance にも掛からない。同じ語彙でここで見る。
    pat = re.compile(r'6役|四役|六役|(?:six|four)[-\s]+roles?'
                     r'|doc-sync|準拠判定|check_six_roles|list_six_role_targets', re.I)
    out = []
    g = pathlib.Path(GATE)
    if not g.is_file():
        out.append(f"{GATE} is not there")
    else:
        hits = [f"{i}: {l.strip()[:100]}"
                for i, l in enumerate(g.read_text(encoding="utf-8").splitlines(), 1) if pat.search(l)]
        if hits:
            out.append(f"{GATE} carries six-role vocabulary: " + "; ".join(hits[:5]))
    # この Phase が rika-chan で触ってよいのはその2つだけ。`RIKA-CLEAN` はもう走らないので、
    # ここで面を閉じておかないと、他の file への書き足しが Phase 2 の判定をすり抜ける。
    allowed = {GATE, "skills/rika-chan/SKILL.md"}
    changed = set(zsplit(subprocess.run(
        ["git", "diff", "-z", "--name-only", "HEAD", "--", "skills/rika-chan"],
        capture_output=True, text=True).stdout))
    changed |= set(zsplit(subprocess.run(
        ["git", "ls-files", "-z", "--others", "--exclude-standard",
         "--", "skills/rika-chan"],
        capture_output=True, text=True).stdout))
    stray = sorted(q for q in changed
                   if q not in allowed and not q.startswith("skills/rika-chan/_dev/"))
    if stray:
        out.append(f"this phase changed files under skills/rika-chan that it does not own: {stray} "
                   f"(it may touch {sorted(allowed)} only)")
    return out

@label("SKILLS-DELTA-DOC-OPS")
def _():
    import tomllib
    was = {l.split("/", 1)[1] for l in
           pathlib.Path("_dev/plan/doc-ops-skill.baseline.records.txt").read_text().splitlines()
           if l.startswith("skills/")}
    if not was: return ["baseline.records.txt has no skills/ rows"]
    now = set(tomllib.loads(pathlib.Path("registry.toml").read_text(encoding="utf-8"))["skills"])
    out = []
    added = now - was
    if "doc-ops" not in added:
        out.append(f"registry.toml does not add 'doc-ops' relative to the baseline "
                   f"(it adds {sorted(added)})")
    # 基線を取ったあとに別 session が skill を足していることがある。黙って許さず、観測 file
    # に1行書かせてから通す ── 判定を走行中に読み替えるのではなく、読み替えの条件そのものを
    # ここに書いておく。何が増えたかは必ず file に残る。
    obsp = pathlib.Path("_dev/plan/doc-ops-skill.observed.md")
    obst = obsp.read_text(encoding="utf-8") if obsp.is_file() else ""
    for name in sorted(added - {"doc-ops"}):
        want = f"phase 4: foreign skill {name} added to registry.toml outside this plan"
        # 部分文字列で見ると、観測 file の散文のどこかにこの語が入っているだけで免除に
        # なる。指示は「それ自身を1行で書く」なので、行として当てる。
        if not re.search(rf"(?m)^{re.escape(want)}$", obst):
            out.append(f"registry.toml also added {name!r}, which this plan did not. Confirm with "
                       "`git log --oneline -- registry.toml` that it is another session's, then write "
                       f"{want!r} as its own line in _dev/plan/doc-ops-skill.observed.md — or remove it")
            continue
        # observed.md の行は「別 session のもの」と主張するだけ。主張のまま通すと、
        # 自分で足した entry にこの1行を書けば免除になる。主張の裏を git で取る。
        # **範囲では決まらない** ── 別 session の commit も、この計画を走らせている間に
        # 打たれれば基線 commit から HEAD までの祖先に入る。決め手は subject の形で、
        # この計画の commit は Commit 節が `<type>(doc-ops): <what> (phase N)` と定めている。
        # 先に HEAD を見る。commit 歴だけを見ると、昔 別 session が足して**消した**
        # skill を この走行が今 足し直した場合、最新の toggle は その「削除」になり、
        # 外来の subject を持つので免除が通ってしまう。HEAD に entry が在ることを
        # 確かめて初めて、「最新の toggle は追加の側」が成り立つ。
        head = subprocess.run(["git", "show", "HEAD:registry.toml"],
                              capture_output=True, text=True)
        if head.returncode or not re.search(rf"(?m)^\[skills\.{re.escape(name)}\]$",
                                            head.stdout):
            out.append(f"registry.toml's entry for {name!r} is not in HEAD, so it is an "
                       "uncommitted edit of this run and not another session's, whatever "
                       "_dev/plan/doc-ops-skill.observed.md says about it")
            continue
        r = subprocess.run(["git", "log", "--format=%H\x1f%s", "-S", f"[skills.{name}]",
                            "--", "registry.toml"], capture_output=True, text=True)
        rows = [l.split("\x1f", 1) for l in r.stdout.splitlines() if "\x1f" in l]
        if not rows:
            out.append(f"registry.toml's entry for {name!r} is in no commit, so it is an "
                       "uncommitted edit of this run and not another session's")
        else:
            # `-S` は その文字列の出現数が変わった commit を**新しい順**に出す。
            # 今在る entry を入れたのは その中の**最新**の1本 ── 最後の1本(最古)を
            # 取ると、一度消してから入れ直した skill で最初の追加を掴み、外来判定が
            # 逆に出る。HEAD に在ることを上で確かめた以上、最新の toggle は「追加」の側。
            h, s = rows[0]
            if re.match(r"^[a-z]+\(doc-ops\): .*\(phase [0-5]\)$", s):
                out.append(f"the commit that put {name!r} into registry.toml ({h[:8]}) carries this "
                           f"plan's own subject form: {s!r}, so it is this run's work, not another "
                           "session's")
    if was - now:
        out.append(f"skills removed since the baseline: {sorted(was - now)}")
    return out

@label("VALIDATE-ALL-OK")
def _():
    r = subprocess.run("python3 scripts/skillctl.py validate --all", shell=True,
                       capture_output=True, text=True)
    return [] if r.returncode == 0 else [f"exited {r.returncode}\n{r.stdout[-2000:]}{r.stderr[-2000:]}"]

for b in bad: print(b, file=sys.stderr)
# 登録された検査の顔ぶれと順番そのものを見る ── `@label` を1つ書き落としても
# `bad` が空なら exit 0 になってしまうため。`ok` ではなく `reg` で見るので、
# 「検査が緑か」とは独立に「書いてあるはずの検査が在るか」を判定できる。
if reg != WANT:
    print(f"registered checks: {reg}\n    this plan says : {WANT}", file=sys.stderr)
print(" ".join(ok))
sys.exit(1 if bad or reg != WANT else 0)
