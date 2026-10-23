# Open a Claude session the owner works in, in a new herdr tab on its own branch

## Scope

This Spec merges `t-ah-20261019-224528` (several main sessions) and
`t-ah-20261021-153821` (formerly session peer identity) on the owner's answer
「9まとめる」. It is the surviving row's file.

### Owner's words (verbatim)

Row `t-ah-20261019-224528`, 2026-10-19 (transcript
`<HOME>/.claude/projects/-Users-ivymee-Projects/cede492a-9589-4c60-9387-989009236d69.jsonl`,
user messages at 13:44:38Z and 13:45:03Z):

- 「これは私の勝手なメモだが知識を蓄積するためにはやっぱagent-harnessだけで会話した方が良いよねぇってね.感じた。そこで複数mainを起動して別々の作業をさせるみたいな感じ. mainは1つじゃなくていい」
- 「このめもを今度考えるとtodoに残しておいて」 (the end of the message
  「レーンは閉じる、バックアップは~/backupsで　このめもを今度考えるとtodoに残しておいて」)

Row `t-ah-20261021-153821`, when admitted (2026-10-21, same transcript,
05:14:26Z and 06:37:04Z):

- 「うんmspが誰がtdfかをわかっていないんだよね。というケースが結構あってね.」
- 「じゃあtodoにしてください.」

2026-10-23 (same transcript, 04:26:35Z, 04:27:41Z, 05:06:38Z, 05:35:34Z):

- 「なんだろうあれだ.やりたいのは私がagentを立ち上げさせて、そこで作業する、というケースなんだよね。たとえば検証の時に何度もmainでやると別作業を圧迫するから、それを回避するのが一番の目的.」
- 「はい。本人です。だからherdropsとはちょっとやり方が違う」
- To nine questions (1 agent kind, 2 where it opens, 3 focus, 4 folder,
  5 starting content, 6 what main may do afterwards, 7 who ends it, 8 the
  msp/tdf problem, 9 merging with `t-ah-20261019-224528`):
  「1claude, 2herdrの新しいたぶ, 3自分で切り替え 4ブランチ切った方が良いだろう. 5名前だけ、mainがroleを認識しておくべき
  6それは人間が指定する. 7私 8取り下げ 9まとめる」
- To eight questions (1 who decides the role and where main keeps it, 2 who
  names the session, 3 whether 「人間が指定する」 means telling main each time
  or once at the start, 4 the branch name and whether it is cut from main's
  latest commit, 5 who brings the branch into main and how, 6 whether the
  branch and folder are kept or removed after the tab closes and by whom,
  7 agent-harness only or other repositories, 8 whether the session may write
  the TODO queue or commit to main):
  「1役割は私が決める,何も言っていない場合は質問もするように. 2main 3mainに伝える 4はい 5私が命令する 6mainが消すかそのブランチのやつを先に消してからタブ閉じる. 7agent-harnessのみ. 8OK」
  (the message opens with 「おすすめでOK,」, which follows the main session's
  recommendations for row `t-ah-20261021-154515` sent at 05:25:49Z and is not
  read as part of this Spec).
- To two questions (05:55:15Z): 「作業用セッションを終えるとき、まだ main に合流していない作業や、保存していない変更が残っていたら、どうしますか? 今の下書きでは、何も消さずに止まり、タブも残します。消したものは元に戻せないからです。」 and 「あなたが合流を命令したとき、合流をするのは main ですか?」:
  「1閉じる. 2はい」 (the same message's 「3OK」 answers a question about
  the TODO queue, not this Spec).

### Finished behaviour

At the owner's request, the main session opens another Claude session in
which the owner works personally, so that repeated work such as verification
does not crowd the main session. This is not the herdr-ops shape, in which the
session briefs workers and reads their reports.

Create `scripts/open_session.py` with two verbs.

`python3 scripts/open_session.py open --name NAME --role ROLE`:

- Works on the agent-harness checkout the script itself belongs to, whatever
  the current directory (「7agent-harnessのみ」). Another repository is never
  touched.
- `--name` is required: main chooses the name (「2main」).
- `--role` is required and is the role the owner gave (「1役割は私が決める」).
  Without one it refuses before doing anything, saying to ask the owner
  (「何も言っていない場合は質問もするように」). The role stays with main: it is
  printed in the result for main and is not given to the started session.
- Cuts a new branch from main's latest commit (「4ブランチ切った方が良いだろう」,
  「4はい」) into a worktree of its own outside the checkout, because a work
  tree has one checked-out branch and checking the branch out in the main
  checkout would move the main session too. The main checkout stays on main
  and main does not move.
- Opens a new herdr tab in that worktree without moving focus
  (「2herdrの新しいたぶ」, 「3自分で切り替え」).
- Starts Claude there under that name with nothing else: no brief, no first
  prompt (「1claude」, 「5名前だけ」).
- Makes no other herdr call.

`python3 scripts/open_session.py close --name NAME --tab TAB`, run by main or
by the session itself on the owner's word (「7私」,
「6mainが消すかそのブランチのやつを先に消してからタブ閉じる」):

- When the worktree is clean and the branch is merged into main, removes the
  session's worktree and deletes its branch first, and only then closes the
  tab. Run from inside the session's own worktree, it still finds
  the main checkout. `TAB` is the tab `open` printed; the session itself can
  pass its own `$HERDR_TAB_ID`.
- Never merges the branch into main and never moves main. The branch comes into
  main only when the owner orders it (「5私が命令する」), and then main does the
  merge (「2はい」), as an ordinary merge outside this script.
- If the worktree has uncommitted changes or the branch is not merged into
  main, it still closes the tab (「1閉じる」) and does not stop. It removes
  neither the worktree nor the branch in that case, forces no git command,
  and prints the kept worktree and branch and why they were kept. 「閉じる」 answers whether to
  stop; it does not say the work is deleted, and a deletion cannot be undone,
  so this Spec keeps the work. Whether kept work is deleted later, and by
  whom, is not decided here.
- Makes no herdr call other than that one tab close.

What main does with the session in between is what the owner tells main
(「6それは人間が指定する」, 「3mainに伝える」). The started session may write the
TODO queue and commit to main like any session (「8OK」); this Spec adds no
rule against it. The msp/tdf peer-identity problem is withdrawn and is not part
of this Spec (「8取り下げ」).

### Facts this rests on (main at `150c96b6`)

- herdr 0.9.0 has `tab create --cwd --label --no-focus`, `tab close <tab_id>`
  and `agent start <NAME> --kind claude --pane <ID> [-- AGENT_ARG...]`;
  Claude Code 2.1.309 has `-n/--name`.
- The farm's ref gate judges only merges into main of commits on lane
  branches, so cutting and deleting a non-lane branch is not refused.
- No tracked script opens a session for the owner to work in.
- Carried from the 2026-10-19 Spec: the TODO queue and the human-input ledger
  are committed straight to main by whichever session writes them, and the
  planned history rewrite needs every session that commits to main stopped
  while it runs.

## Owned paths

- `docs/specs/multiple-main-sessions.md`
- `scripts/open_session.py`

## Acceptance

`python3 -c 'exec("import os, sys, json, shutil, tempfile, subprocess as s, pathlib as p\nsrc = p.Path(\"scripts/open_session.py\")\nassert src.is_file(), \"scripts/open_session.py does not exist\"\nd = p.Path(tempfile.mkdtemp())\ntry:\n    def g(w, *a):\n        return s.run([\"git\", \"-C\", str(w), *a], check=True, capture_output=True, text=True).stdout.strip()\n    def repo(w):\n        w.mkdir()\n        g(w, \"init\", \"-q\", \"-b\", \"main\")\n        (w / \"f.txt\").write_text(\"x\\n\")\n        g(w, \"add\", \"-A\")\n        g(w, \"-c\", \"user.name=t\", \"-c\", \"user.email=t@users.noreply.github.com\", \"commit\", \"-qm\", \"c1\")\n    proj = d / \"proj\"; other = d / \"other\"\n    repo(proj); repo(other)\n    (proj / \"f.txt\").write_text(\"x\\ny\\n\")\n    (proj / \"scripts\").mkdir()\n    shutil.copy(src, proj / \"scripts/open_session.py\")\n    g(proj, \"add\", \"-A\")\n    g(proj, \"-c\", \"user.name=t\", \"-c\", \"user.email=t@users.noreply.github.com\", \"commit\", \"-qm\", \"c2\")\n    head = g(proj, \"rev-parse\", \"main\")\n    fake = d / \"herdr\"; log = d / \"herdr.log\"; n = d / \"n\"\n    fake.write_text(\"#!/bin/sh\\nprintf \\\"%s\\\\n\\\" \\\"$*\\\" >> \\\"$FAKE_LOG\\\"\\ncase \\\"$1 $2\\\" in\\n\"\n        \"\\\"tab create\\\") i=$(($(cat \\\"$FAKE_N\\\" 2>/dev/null || echo 0)+1)); echo $i > \\\"$FAKE_N\\\"; \"\n        \"echo \\\"{\\\\\\\"result\\\\\\\":{\\\\\\\"tab\\\\\\\":{\\\\\\\"tab_id\\\\\\\":\\\\\\\"t$i\\\\\\\"},\\\\\\\"root_pane\\\\\\\":{\\\\\\\"pane_id\\\\\\\":\\\\\\\"p$i\\\\\\\"}}}\\\" ;;\\n\"\n        \"\\\"tab close\\\") w=0; [ -e \\\"$FAKE_WT\\\" ] && w=1; b=0; git -C \\\"$FAKE_REPO\\\" rev-parse -q --verify \\\"refs/heads/$FAKE_BRANCH\\\" >/dev/null && b=1; \"\n        \"echo \\\"STATE wt=$w br=$b\\\" >> \\\"$FAKE_LOG\\\"; echo \\\"{}\\\" ;;\\n*) echo \\\"{}\\\" ;;\\nesac\\n\")\n    fake.chmod(0o755)\n    env = dict(os.environ, HERDR_BIN_PATH=str(fake), FAKE_LOG=str(log), FAKE_N=str(n))\n    L = str(proj / \"scripts/open_session.py\")\n    def run(argv, cwd, **e):\n        return s.run([sys.executable, *argv], capture_output=True, text=True, cwd=cwd, env=dict(env, **e))\n    def calls():\n        return [x.split() for x in log.read_text().splitlines()] if log.exists() else []\n    def trees(w):\n        t = {}; path = None\n        for x in g(w, \"worktree\", \"list\", \"--porcelain\").splitlines():\n            if x.startswith(\"worktree \"): path = x[9:]\n            elif x.startswith(\"branch refs/heads/\"): t[x[18:]] = path\n            elif x == \"detached\": t[\"(detached)\" + path] = path\n        return t\n    def branches(w):\n        return set(g(w, \"for-each-ref\", \"--format=%(refname:short)\", \"refs/heads\").split())\n    r = run([L, \"open\", \"--name\", \"verify0\"], other)\n    assert r.returncode!=0 and branches(proj) == {\"main\"} and not calls(), \"the session opened without a role from the owner; main must ask for it\"\n    r = run([L, \"open\", \"--role\", \"verification\"], other)\n    assert r.returncode!=0 and branches(proj) == {\"main\"} and not calls(), \"the session opened without a name chosen by main\"\n    r = run([L, \"open\", \"--name\", \"verify1\", \"--role\", \"verification\"], other)\n    assert r.returncode==0, (\"open failed\", r.stdout, r.stderr[-400:])\n    assert branches(other) == {\"main\"} and len(trees(other)) == 1, \"the session was opened in the repository of the cwd, not the launcher own repository\"\n    assert g(proj, \"branch\", \"--show-current\") == \"main\" and g(proj, \"rev-parse\", \"main\") == head, \"the main checkout left main or main moved\"\n    t = {b: w for b, w in trees(proj).items() if b != \"main\"}\n    assert len(t) == 1 and not next(iter(t)).startswith(\"(detached)\"), (\"expected one new branch with its own worktree\", t)\n    b1, w1 = next(iter(t.items()))\n    assert g(proj, \"rev-parse\", b1) == head, \"the new branch does not start at main latest commit\"\n    c = calls()\n    tabs = [x for x in c if x[:2] == [\"tab\", \"create\"]]\n    assert len(tabs) == 1, (\"expected one tab create\", tabs)\n    assert \"--no-focus\" in tabs[0] and \"--focus\" not in tabs[0], \"the tab is focused; the owner switches to it\"\n    assert \"--cwd\" in tabs[0] and os.path.realpath(tabs[0][tabs[0].index(\"--cwd\") + 1]) == os.path.realpath(w1), \"the tab does not open in the new branch worktree\"\n    st = [x for x in c if x[:2] == [\"agent\", \"start\"]]\n    assert len(st) == 1 and st[0][2] == \"verify1\" and st[0][st[0].index(\"--kind\") + 1] == \"claude\", (\"expected one claude start under the name\", st)\n    extra = st[0][st[0].index(\"--\") + 1:] if \"--\" in st[0] else []\n    assert not [a for a in extra if a not in (\"--name\", \"-n\", \"verify1\")], (\"the agent starts with more than its name\", extra)\n    assert len(c) == 2, (\"herdr calls beyond opening the session\", c)\n    r = run([L, \"open\", \"--name\", \"verify2\", \"--role\", \"verification\"], proj)\n    assert r.returncode==0, (\"second open failed\", r.stderr[-400:])\n    b2, w2 = [(b, w) for b, w in trees(proj).items() if b not in (\"main\", b1)][0]\n    (p.Path(w2) / \"g.txt\").write_text(\"z\\n\")\n    g(w2, \"add\", \"-A\")\n    g(w2, \"-c\", \"user.name=t\", \"-c\", \"user.email=t@users.noreply.github.com\", \"commit\", \"-qm\", \"work\")\n    work = g(proj, \"rev-parse\", b2)\n    k = len(calls())\n    r = run([L, \"close\", \"--name\", \"verify2\", \"--tab\", \"t2\"], proj, FAKE_WT=w2, FAKE_BRANCH=b2, FAKE_REPO=str(proj))\n    assert g(proj, \"rev-parse\", \"main\") == head and not (proj / \"g.txt\").exists(), \"closing merged the session branch into main without the owner command\"\n    assert r.returncode==0 and [\"tab\", \"close\", \"t2\"] in calls()[k:], (\"closing a session with work not merged into main left the tab open; the owner said close\", r.stdout, r.stderr[-400:])\n    assert b2 in branches(proj) and g(proj, \"rev-parse\", b2) == work and (p.Path(w2) / \"g.txt\").is_file(), \"closing deleted work not merged into main\"\n    r = run([L, \"open\", \"--name\", \"verify3\", \"--role\", \"verification\"], proj)\n    assert r.returncode==0, (\"third open failed\", r.stderr[-400:])\n    b3, w3 = [(b, w) for b, w in trees(proj).items() if b not in (\"main\", b1, b2)][0]\n    (p.Path(w3) / \"h.txt\").write_text(\"unsaved\\n\")\n    k = len(calls())\n    r = run([L, \"close\", \"--name\", \"verify3\", \"--tab\", \"t3\"], proj, FAKE_WT=w3, FAKE_BRANCH=b3, FAKE_REPO=str(proj))\n    assert r.returncode==0 and [\"tab\", \"close\", \"t3\"] in calls()[k:], (\"closing a session with uncommitted changes left the tab open; the owner said close\", r.stdout, r.stderr[-400:])\n    assert (p.Path(w3) / \"h.txt\").read_text() == \"unsaved\\n\" and b3 in branches(proj), \"closing deleted uncommitted changes\"\n    k = len(calls())\n    r = run([str(p.Path(w1) / \"scripts/open_session.py\"), \"close\", \"--name\", \"verify1\", \"--tab\", \"t1\"], w1, FAKE_WT=w1, FAKE_BRANCH=b1, FAKE_REPO=str(proj))\n    assert r.returncode==0, (\"close from inside the session failed\", r.stdout, r.stderr[-400:])\n    c = calls()[k:]\n    assert [\"tab\", \"close\", \"t1\"] in c, (\"the tab was not closed\", c)\n    assert c[c.index([\"tab\", \"close\", \"t1\"]) + 1] == [\"STATE\", \"wt=0\", \"br=0\"], (\"the tab closed before the branch and its worktree were removed\", c)\n    assert not p.Path(w1).exists() and b1 not in branches(proj), \"the branch or its worktree is still there\"\n    assert all(x[:2] == [\"tab\", \"close\"] or x[0] == \"STATE\" for x in c), (\"herdr calls beyond closing the tab\", c)\n    assert g(proj, \"rev-parse\", \"main\") == head, \"main moved\"\n    print(\"open-session: ok\")\nfinally:\n    shutil.rmtree(d, True)\n")'`
