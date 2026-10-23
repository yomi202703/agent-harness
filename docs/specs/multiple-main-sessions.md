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
- To one question (06:40:51Z): 「作業用セッションを「閉じる」とき、main に合流していない作業や保存していない変更が残っていたらどうしますか。いまの書き方では、タブは閉じますが、その作業（ブランチとフォルダ）は消さずに残します。消してよいですか。残す場合は、後で誰が片付けますか。」:
  「1merge.」 (the same message's 「2まとめる 3良い」 answers questions about
  row `t-ah-20261020-160327` and about when the controller starts, not this
  Spec).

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

- Run from inside the session's own worktree, it still finds the main
  checkout and works on it. `TAB` is the tab `open` printed; the session
  itself can pass its own `$HERDR_TAB_ID`.
- Brings the session's work into main before cleaning up (「1merge」),
  in this order, and never forces a git command:
  1. If the session's worktree has uncommitted changes, untracked files
     included, it merges nothing and removes nothing. 「merge」 names a merge;
     it does not say to commit changes the owner has not committed, and a
     commit made for the owner cannot be told apart from the owner's own, so
     they stay in the worktree as they are.
  2. Otherwise, if the branch is not yet in main, it merges the branch into
     main in the main checkout with an ordinary `git merge --no-edit`. The
     merge goes into main from the main checkout (「2はい」). The owner's word
     to close is the owner's order to merge (「7私」, 「5私が命令する」,
     「1merge」); no second order is asked for.
  3. It merges only when the main checkout is on main and has no uncommitted
     changes to tracked files, so the main session's unfinished edits are
     neither mixed into the merge nor put at risk when a merge is undone.
     Otherwise it merges nothing and removes nothing.
  4. If the merge fails or conflicts, it undoes it with `git merge --abort`.
     Main stays where it was, and it removes nothing.
  5. When the branch is in main and the worktree is clean, it removes the
     session's worktree and deletes its branch with `git branch -d`, and only
     then closes the tab (「6mainが消すかそのブランチのやつを先に消してからタブ閉じる」).
  6. In every case it closes the tab and does not stop (「1閉じる」), and
     prints whether it merged and, for anything kept, the worktree, the branch
     and why. Whatever is kept is not deleted: nothing that is not in main is
     ever removed.
- Not settled by the owner's words, and so left as above until the owner
  says otherwise: whether uncommitted changes should be committed and merged
  at close (step 1); who brings in and cleans up work kept by steps 1, 3 and
  4, and when; and whether 「2はい」 means only the main session may run a
  `close` that merges, rather than the session itself.
- Moves main only by the merge in step 2.
- Makes no herdr call other than that one tab close.

What main does with the session in between is what the owner tells main
(「6それは人間が指定する」, 「3mainに伝える」). The started session may write the
TODO queue and commit to main like any session (「8OK」); this Spec adds no
rule against it. The msp/tdf peer-identity problem is withdrawn and is not part
of this Spec (「8取り下げ」).

### Facts this rests on (main at `d4c13287`)

- herdr 0.9.0 has `tab create --cwd --label --no-focus`, `tab close <tab_id>`
  and `agent start <NAME> --kind claude --pane <ID> [-- AGENT_ARG...]`;
  Claude Code 2.1.309 has `-n/--name`.
- The farm's ref gate judges only merges into main of commits on lane
  branches, so cutting, merging and deleting a non-lane branch is not refused.
- No tracked script opens a session for the owner to work in.
- Carried from the 2026-10-19 Spec: the TODO queue and the human-input ledger
  are committed straight to main by whichever session writes them, and the
  planned history rewrite needs every session that commits to main stopped
  while it runs.

## Owned paths

- `docs/specs/multiple-main-sessions.md`
- `scripts/open_session.py`

## Acceptance

`python3 -c 'exec("import os, sys, json, shutil, tempfile, subprocess as s, pathlib as p\nsrc = p.Path(\"scripts/open_session.py\")\nassert src.is_file(), \"scripts/open_session.py does not exist\"\nd = p.Path(tempfile.mkdtemp())\ntry:\n    def g(w, *a):\n        return s.run([\"git\", \"-C\", str(w), *a], check=True, capture_output=True, text=True).stdout.strip()\n    def repo(w):\n        w.mkdir()\n        g(w, \"init\", \"-q\", \"-b\", \"main\")\n        (w / \"f.txt\").write_text(\"x\\n\")\n        g(w, \"add\", \"-A\")\n        g(w, \"-c\", \"user.name=t\", \"-c\", \"user.email=t@users.noreply.github.com\", \"commit\", \"-qm\", \"c1\")\n    proj = d / \"proj\"; other = d / \"other\"\n    repo(proj); repo(other)\n    (proj / \"f.txt\").write_text(\"x\\ny\\n\")\n    (proj / \"scripts\").mkdir()\n    shutil.copy(src, proj / \"scripts/open_session.py\")\n    g(proj, \"add\", \"-A\")\n    g(proj, \"-c\", \"user.name=t\", \"-c\", \"user.email=t@users.noreply.github.com\", \"commit\", \"-qm\", \"c2\")\n    head = g(proj, \"rev-parse\", \"main\")\n    fake = d / \"herdr\"; log = d / \"herdr.log\"; n = d / \"n\"\n    fake.write_text(\"#!/bin/sh\\nprintf \\\"%s\\\\n\\\" \\\"$*\\\" >> \\\"$FAKE_LOG\\\"\\ncase \\\"$1 $2\\\" in\\n\"\n        \"\\\"tab create\\\") i=$(($(cat \\\"$FAKE_N\\\" 2>/dev/null || echo 0)+1)); echo $i > \\\"$FAKE_N\\\"; \"\n        \"echo \\\"{\\\\\\\"result\\\\\\\":{\\\\\\\"tab\\\\\\\":{\\\\\\\"tab_id\\\\\\\":\\\\\\\"t$i\\\\\\\"},\\\\\\\"root_pane\\\\\\\":{\\\\\\\"pane_id\\\\\\\":\\\\\\\"p$i\\\\\\\"}}}\\\" ;;\\n\"\n        \"\\\"tab close\\\") w=0; [ -e \\\"$FAKE_WT\\\" ] && w=1; b=0; git -C \\\"$FAKE_REPO\\\" rev-parse -q --verify \\\"refs/heads/$FAKE_BRANCH\\\" >/dev/null && b=1; \"\n        \"echo \\\"STATE wt=$w br=$b\\\" >> \\\"$FAKE_LOG\\\"; echo \\\"{}\\\" ;;\\n*) echo \\\"{}\\\" ;;\\nesac\\n\")\n    fake.chmod(0o755)\n    env = dict(os.environ, HERDR_BIN_PATH=str(fake), FAKE_LOG=str(log), FAKE_N=str(n), GIT_AUTHOR_NAME=\"t\", GIT_AUTHOR_EMAIL=\"t@users.noreply.github.com\", GIT_COMMITTER_NAME=\"t\", GIT_COMMITTER_EMAIL=\"t@users.noreply.github.com\")\n    L = str(proj / \"scripts/open_session.py\")\n    def run(argv, cwd, **e):\n        return s.run([sys.executable, *argv], capture_output=True, text=True, cwd=cwd, env=dict(env, **e))\n    def calls():\n        return [x.split() for x in log.read_text().splitlines()] if log.exists() else []\n    def trees(w):\n        t = {}; path = None\n        for x in g(w, \"worktree\", \"list\", \"--porcelain\").splitlines():\n            if x.startswith(\"worktree \"): path = x[9:]\n            elif x.startswith(\"branch refs/heads/\"): t[x[18:]] = path\n            elif x == \"detached\": t[\"(detached)\" + path] = path\n        return t\n    def branches(w):\n        return set(g(w, \"for-each-ref\", \"--format=%(refname:short)\", \"refs/heads\").split())\n    r = run([L, \"open\", \"--name\", \"verify0\"], other)\n    assert r.returncode!=0 and branches(proj) == {\"main\"} and not calls(), \"the session opened without a role from the owner; main must ask for it\"\n    r = run([L, \"open\", \"--role\", \"verification\"], other)\n    assert r.returncode!=0 and branches(proj) == {\"main\"} and not calls(), \"the session opened without a name chosen by main\"\n    r = run([L, \"open\", \"--name\", \"verify1\", \"--role\", \"verification\"], other)\n    assert r.returncode==0, (\"open failed\", r.stdout, r.stderr[-400:])\n    assert branches(other) == {\"main\"} and len(trees(other)) == 1, \"the session was opened in the repository of the cwd, not the launcher own repository\"\n    assert g(proj, \"branch\", \"--show-current\") == \"main\" and g(proj, \"rev-parse\", \"main\") == head, \"the main checkout left main or main moved\"\n    t = {b: w for b, w in trees(proj).items() if b != \"main\"}\n    assert len(t) == 1 and not next(iter(t)).startswith(\"(detached)\"), (\"expected one new branch with its own worktree\", t)\n    b1, w1 = next(iter(t.items()))\n    assert g(proj, \"rev-parse\", b1) == head, \"the new branch does not start at main latest commit\"\n    c = calls()\n    tabs = [x for x in c if x[:2] == [\"tab\", \"create\"]]\n    assert len(tabs) == 1, (\"expected one tab create\", tabs)\n    assert \"--no-focus\" in tabs[0] and \"--focus\" not in tabs[0], \"the tab is focused; the owner switches to it\"\n    assert \"--cwd\" in tabs[0] and os.path.realpath(tabs[0][tabs[0].index(\"--cwd\") + 1]) == os.path.realpath(w1), \"the tab does not open in the new branch worktree\"\n    st = [x for x in c if x[:2] == [\"agent\", \"start\"]]\n    assert len(st) == 1 and st[0][2] == \"verify1\" and st[0][st[0].index(\"--kind\") + 1] == \"claude\", (\"expected one claude start under the name\", st)\n    extra = st[0][st[0].index(\"--\") + 1:] if \"--\" in st[0] else []\n    assert not [a for a in extra if a not in (\"--name\", \"-n\", \"verify1\")], (\"the agent starts with more than its name\", extra)\n    assert len(c) == 2, (\"herdr calls beyond opening the session\", c)\n    def commit(w, f, text, msg):\n        (p.Path(w) / f).write_text(text)\n        g(w, \"add\", \"-A\")\n        g(w, \"-c\", \"user.name=t\", \"-c\", \"user.email=t@users.noreply.github.com\", \"commit\", \"-qm\", msg)\n        return g(w, \"rev-parse\", \"HEAD\")\n    def opened(nm):\n        before = set(trees(proj))\n        r = run([L, \"open\", \"--name\", nm, \"--role\", \"verification\"], proj)\n        assert r.returncode==0, (\"open failed\", nm, r.stderr[-400:])\n        return [(b, w) for b, w in trees(proj).items() if b not in before][0]\n    def merging(w):\n        return s.run([\"git\", \"-C\", str(w), \"rev-parse\", \"-q\", \"--verify\", \"MERGE_HEAD\"], capture_output=True).returncode==0\n    b2, w2 = opened(\"verify2\")\n    b3, w3 = opened(\"verify3\")\n    b4, w4 = opened(\"verify4\")\n    b5, w5 = opened(\"verify5\")\n    (p.Path(w3) / \"h.txt\").write_text(\"unsaved\\n\")\n    k = len(calls())\n    r = run([L, \"close\", \"--name\", \"verify3\", \"--tab\", \"t3\"], proj, FAKE_WT=w3, FAKE_BRANCH=b3, FAKE_REPO=str(proj))\n    assert r.returncode==0 and [\"tab\", \"close\", \"t3\"] in calls()[k:], (\"closing a session with uncommitted changes left the tab open; the owner said close\", r.stdout, r.stderr[-400:])\n    assert g(proj, \"rev-parse\", \"main\") == head and not (proj / \"h.txt\").exists(), \"closing committed and merged changes the owner had not committed\"\n    assert (p.Path(w3) / \"h.txt\").is_file() and (p.Path(w3) / \"h.txt\").read_text() == \"unsaved\\n\" and b3 in branches(proj), \"closing deleted uncommitted changes\"\n    work4 = commit(w4, \"f.txt\", \"x\\nsession\\n\", \"work4\")\n    work5 = commit(w5, \"i.txt\", \"five\\n\", \"work5\")\n    (proj / \"f.txt\").write_text(\"x\\nmain edit\\n\")\n    k = len(calls())\n    r = run([L, \"close\", \"--name\", \"verify5\", \"--tab\", \"t5\"], proj, FAKE_WT=w5, FAKE_BRANCH=b5, FAKE_REPO=str(proj))\n    assert r.returncode==0 and [\"tab\", \"close\", \"t5\"] in calls()[k:], (\"closing while the main checkout had uncommitted changes left the tab open\", r.stdout, r.stderr[-400:])\n    assert g(proj, \"rev-parse\", \"main\") == head and (proj / \"f.txt\").read_text() == \"x\\nmain edit\\n\", \"closing merged into a main checkout with uncommitted changes\"\n    assert b5 in branches(proj) and g(proj, \"rev-parse\", b5) == work5 and p.Path(w5).is_dir(), \"closing deleted work it did not merge\"\n    head = commit(proj, \"f.txt\", \"x\\nmain\\n\", \"main moves\")\n    k = len(calls())\n    r = run([L, \"close\", \"--name\", \"verify4\", \"--tab\", \"t4\"], proj, FAKE_WT=w4, FAKE_BRANCH=b4, FAKE_REPO=str(proj))\n    assert not merging(proj) and not g(proj, \"status\", \"--porcelain\", \"--untracked-files=no\"), \"a failed merge was left in the main checkout\"\n    assert g(proj, \"rev-parse\", \"main\") == head, \"a failed merge moved main\"\n    assert b4 in branches(proj) and g(proj, \"rev-parse\", b4) == work4 and p.Path(w4).is_dir(), \"closing deleted work whose merge failed\"\n    assert r.returncode==0 and [\"tab\", \"close\", \"t4\"] in calls()[k:], (\"closing a session whose merge failed left the tab open\", r.stdout, r.stderr[-400:])\n    work2 = commit(w2, \"g.txt\", \"z\\n\", \"work2\")\n    k = len(calls())\n    r = run([L, \"close\", \"--name\", \"verify2\", \"--tab\", \"t2\"], proj, FAKE_WT=w2, FAKE_BRANCH=b2, FAKE_REPO=str(proj))\n    assert r.returncode==0, (\"close of committed work failed\", r.stdout, r.stderr[-400:])\n    assert s.run([\"git\", \"-C\", str(proj), \"merge-base\", \"--is-ancestor\", work2, \"main\"]).returncode==0 and (proj / \"g.txt\").is_file(), \"closing did not merge the session work into main; the owner said merge\"\n    assert s.run([\"git\", \"-C\", str(proj), \"merge-base\", \"--is-ancestor\", head, \"main\"]).returncode==0, \"the merge dropped main history\"\n    c = calls()[k:]\n    assert [\"tab\", \"close\", \"t2\"] in c and c[c.index([\"tab\", \"close\", \"t2\"]) + 1] == [\"STATE\", \"wt=0\", \"br=0\"], (\"after the merge the tab closed before the branch and its worktree were removed\", c)\n    head = g(proj, \"rev-parse\", \"main\")\n    k = len(calls())\n    r = run([str(p.Path(w1) / \"scripts/open_session.py\"), \"close\", \"--name\", \"verify1\", \"--tab\", \"t1\"], w1, FAKE_WT=w1, FAKE_BRANCH=b1, FAKE_REPO=str(proj))\n    assert r.returncode==0, (\"close from inside the session failed\", r.stdout, r.stderr[-400:])\n    c = calls()[k:]\n    assert [\"tab\", \"close\", \"t1\"] in c, (\"the tab was not closed\", c)\n    assert c[c.index([\"tab\", \"close\", \"t1\"]) + 1] == [\"STATE\", \"wt=0\", \"br=0\"], (\"the tab closed before the branch and its worktree were removed\", c)\n    assert not p.Path(w1).exists() and b1 not in branches(proj), \"the branch or its worktree is still there\"\n    assert all(x[:2] == [\"tab\", \"close\"] or x[0] == \"STATE\" for x in c), (\"herdr calls beyond closing the tab\", c)\n    assert g(proj, \"rev-parse\", \"main\") == head, \"main moved\"\n    print(\"open-session: ok\")\nfinally:\n    shutil.rmtree(d, True)\n")'`
