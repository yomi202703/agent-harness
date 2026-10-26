# Human Input Queue: the main session sees results that what it started wrote

## Scope

On 2026-10-24 the round of lane 154916-1 finished at 18:02 and wrote LANDING request e54be40cceb959529498 to the Human Input Queue. The session did not notice until the owner asked (f-ah-20261024-183301). The owner said: 「書き残すだけ、だと十分ではないの？mainが起動したやつが書き残したらそれを確認するhookを設けていたら十分に見えるんだけど」. The session answered that `harness/hooks/human_input_stale.py` already runs on every owner message but reports only stale requests, and only when the session's cwd is the agent-harness checkout, while this session runs in `<HOME>/Projects`. It asked whether to fix the hook. The owner said: 「直して」.

Today `harness/hooks/human_input_stale.py`, on SessionStart and UserPromptSubmit:

- stays silent unless the payload `cwd` is inside a git repository on branch `main` with a v3 queue;
- reports only stale requests: non-ESCALATION records whose rows are all done or dropped, or that overlap another pending record. A fresh pending LANDING request and every ESCALATION addressed to the session are not reported.

The owner then answered three questions (2026-10-24, `_dev/explore/hook-notify/owner-answers.md`):

1. 「この会話は agent-harness の外（~/Projects）で動いています。そのとき hook はどこの記録を読めばよいですか？」 Owner: 「agent-harness」 (hook が置いてある agent-harness の記録を読みます).
2. 「作業の結果がファイルに書かれただけで、あなたや私へのお願いが出ていないとき、それも知らせますか？」 Owner: 「お願いだけ」.
3. 「返事待ちのお願いは、いま31件あります。何回知らせますか？」 Owner: 「新しいものを1回」 (一度知らせたものは、次から出しません。どこまで知らせたかを覚えておく場所が要ります。).

Finished behaviour:

- When the session's cwd is not on a main-branch v3 queue, the hook reads the Human Input Queue of the agent-harness checkout that holds the hook, if that checkout is on `main`. A lane worktree on another branch stays quiet. (Answer 1.)
- The hook reports only pending Human Input Queue records addressed to the owner or to the session, including a LANDING request written moments before and ESCALATION records. Records that are answered or withdrawn are not named. A round result that wrote no Human Input Queue record, such as a round record alone, is not reported. (Answer 2.)
- Each pending record is named once. A record already named on an earlier prompt or in an earlier session is not named again. A record that becomes pending later is named on the next prompt. (Answer 3.)
- The hook remembers the named record ids in `human-input-shown.json` inside the checkout's git common directory (`git rev-parse --git-common-dir`, normally `.git/human-input-shown.json`). Git never tracks files there, so no ignore rule and no tracked file changes. The hook writes it itself, so no `settings.json` change is needed. It is a file on disk, so it survives across prompts and sessions, and every worktree and session of the checkout shares it. It holds only ids that are still pending. It is replaced atomically.
- If that file is missing or unreadable, the hook treats no record as named: it names every pending record again and rewrites the file. If the file is unreadable, or cannot be written, the report says so. Repeating records is preferred over hiding a new one.
- The stale report added for row t-ah-20261019-020725 keeps its behaviour: every stale record is listed on every prompt while it stays stale. The answers did not change it.
- The hook reads the queue read-only, writes only its own remembered-state file, never blocks the session, and needs no change to the Claude Code or Codex settings.

A hook runs only on events of its own session. It cannot wake an idle session; that is outside this Spec.

Choices the owner's words leave open, settled here as stated:

- "Once" is per checkout, not per session. If two sessions run on the checkout at the same time, only the one whose prompt comes first sees a new record.
- The stale report is not limited to once, because the answers did not change it.
- When there are no new records and no stale records, the hook prints nothing; it does not count the records named before.

## Owned paths

- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/config/hooks.toml`
- `harness/hooks/human_input_stale.py`

## Acceptance

`python3 -c 'import json,shutil,subprocess as s,sys,tempfile,pathlib as p;t=p.Path(tempfile.mkdtemp());r=t/"r";o=t/"o";o.mkdir();k="harness/hooks/human_input_stale.py";[((r/f).parent.mkdir(parents=True,exist_ok=True),shutil.copy(f,r/f)) for f in (k,"scripts/todo_v3.py")];w="t-ah-20990101-000000";d="t-ah-20990101-000001";(r/"docs").mkdir();(r/"docs/TODO.jsonl").write_text("".join(json.dumps(dict(id=n,spec="docs/specs/"+n+".md",status=z,p=1,depends_on=[]))+"\n" for n,z in ((w,"open"),(d,"done"))));i=r/"docs/human-input.jsonl";i.write_text("");g=lambda *a:s.run(["git","-C",str(r),"-c","user.name=x","-c","user.email=x@example.invalid",*a],check=True,capture_output=True);g("init","-b","main");g("add","-A");g("commit","-m","x");a="a"*19;L=[];q=lambda *v:(L.extend(v),i.write_text("".join(json.dumps(dict(id=a+n,type=y,recipient=c,status=z,rows=[x],decision="x"))+"\n" for n,y,c,z,x in L)));R=lambda:s.run([sys.executable,str(r/k)],input=json.dumps(dict(hook_event_name="UserPromptSubmit",cwd=str(o))),capture_output=True,text=True,cwd=o).stdout;S=r/".git/human-input-shown.json";q(("1","LANDING","owner","pending",w),("2","ESCALATION","session","pending",w),("3","LANDING","owner","answered",w),("s","LANDING","owner","pending",d));x=R();assert all(a+n in x for n in "12s") and a+"3" not in x,x;x=R();assert a+"1" not in x and a+"2" not in x and a+"s" in x,x;q(("4","ESCALATION","owner","pending",w));x=R();assert a+"4" in x and a+"1" not in x,x;S.write_text("{");q(("5","ESCALATION","session","pending",w));x=R();assert a+"5" in x,x;S.unlink();q(("6","ESCALATION","owner","pending",w));x=R();assert a+"6" in x,x'`

## Execution notes

Reconciliation dd2660474b06d7474c3264ea854753c317cf413b t-ah-20261024-192330 DONE: Landed on owner word 取り込み

