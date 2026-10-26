# admit writes the placeholder Acceptance with the row id it allocates

## Scope

The owner asked 「そのミスは何だよ。」 about the placeholder that named the wrong row. The session answered that admit allocates the row id itself, that the placeholder must be passed before admit runs, and that the tool has no way to put the placeholder in after the id is fixed, so anyone can make the same mistake. The owner replied:

「それはスクリプトで強制できそうだな.todoにしましょう」

On 2026-10-23 the session asked: 「4. どうやって防ぎますか。(a) 登録の道具が、決まった番号で自分で書き直す (b) 番号が違っていたら、登録を断る (c) 両方 5. 合格テストのない Spec が来たとき、どうしますか。道具が仮のテストを付けて、登録する／今のまま断る 6. 同じ直しが、別の行 030831 の中にも入っています。両方そのまま残す／154515 を 030831 にまとめる／030831 からこの部分を外して、154515 に移す」. Asked 「おすすめは？」, it gave its opinion: 4 → (a) 登録の道具が、決まった番号で自分で書き直す; 5 → 道具が仮のテストを付けて、登録する; 6 → 030831 からこの部分を外して、154515 に移す. The owner answered:

「おすすめでOK,」

So this row also carries what row t-ah-20261020-030831 listed as "Admit cannot write the placeholder with the right id"; that item leaves 030831.

Observed (sources):

- `docs/failures/f-ah-20261021-153846.md`: the session passed `--acceptance "python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261021-153820"` and admit allocated t-ah-20261021-153821 (df7d122f; corrected by hand in a661570b).
- `scripts/todo_v3.py` `execution_header` takes the Acceptance from the Spec or from `--acceptance`, and refuses a Spec with neither ("controller must supply --acceptance for a spec missing its execution check").
- `scripts/todo_v3.py` `admit` allocates the row id after that, inside the queue lock; nothing compares the id named in the placeholder with the allocated one.
- The placeholder is `python3 scripts/todo_v3.py acceptance-missing --row <id>`, where `<id>` is the row's own id (`docs/specs/controller.md`, Placeholder).

Finished:

- When `scripts/todo_v3.py` `admit` adds a new row whose Acceptance, from the Spec or from `--acceptance`, runs `python3 scripts/todo_v3.py acceptance-missing --row <value>`, it writes the id it allocates for that row as `<value>`. The written Spec is the one committed, and the SHA-256 in the new decision unit is that written Spec's.
- `admit` given a Spec with no Acceptance and no `--acceptance` admits it with the placeholder naming the allocated id, instead of refusing it.
- A Spec whose Acceptance is not the placeholder is admitted as today.

## Owned paths

- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`

## Acceptance

`python3 -c 'import sys,tempfile,hashlib,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);g=t/"_dev/explore/zz-inv";g.mkdir(parents=True);(g/"status.json").write_text(__import__("json").dumps({"state":"completed"}));(g/"report.md").write_text("x\n");sys.path[:0]=[str(t/"scripts"),str(t/"harness/farm")];import todo_v3 as V,controller as C;c=C.Controller(t);q=chr(96);n="docs/specs/zz-{}.md";m="python3 scripts/todo_v3.py acceptance-missing --row ";v="python3 scripts/todo_v3.py validate";[(t/n.format(k)).write_text("# "+k+"\n\n## Scope\n\nThe owner said: x. Edit README.md.\n"+("\n## Acceptance\n\n"+q+{"c":v,"d":m+"PENDING"}[k]+q+"\n" if k in "cd" else "")) for k in "abcd"];d=lambda r:hashlib.sha256((t/r["spec"]).read_bytes()).hexdigest() in "".join(f.read_text() for f in (t/"docs/decisions/units").glob("*.md"));f=lambda r:(r,V.acceptance_command(t,r),c.start_check(r),d(r));a=f(V.admit(t,n.format("a"),owner_words="x",why="y",investigation="zz-inv",acceptance=m+"t-ah-19990101-000000"));assert a[1]==m+a[0]["id"] and a[2] and a[2]["reason"]=="acceptance-missing" and a[3],a;b=f(V.admit(t,n.format("b"),owner_words="x",why="y",investigation="zz-inv"));assert b[1]==m+b[0]["id"] and b[2] and b[2]["reason"]=="acceptance-missing" and b[3],b;e=f(V.admit(t,n.format("c"),owner_words="x",why="y",investigation="zz-inv"));assert e[1]==v and e[2] is None and e[3],e;g=f(V.admit(t,n.format("d"),owner_words="x",why="y",investigation="zz-inv"));assert g[1]==m+g[0]["id"] and g[2] and g[2]["reason"]=="acceptance-missing" and g[3],g;print("admit-placeholder-id: ok")'`

## Execution notes

Owned paths re-derived on readmission: the owner approved the Spec on 2026-10-23 (「3OK」)

- `admit` supplies a missing Acceptance and binds placeholder invocations to the
  new row id under the queue lock, before final validation, hashing and commit.
  Other commands and archived Source text are preserved.
- The supplied Acceptance exits 1 before its assertions because new admission
  now requires `investigation` (`docs/specs/investigate-tool.md`). With only a
  disposable completed-investigation fixture and that argument added to its
  admission calls, the unchanged assertions reproduced the wrong-id defect on
  base `1087e8e7` and passed on implementation `8f982394`.
- Disposable checks passed for 11 admissions, including command precedence,
  quoted and fenced placeholders, missing/empty Acceptance, headerless replies,
  hold/dependency metadata and Python code quoting the placeholder. They also
  verified committed Spec bytes and decision hashes, idempotent readmission,
  commit-failure rollback and preservation of the investigation gate. Six
  relevant existing failure guards and the v3 queue validator passed. No
  permanent tests were added.

Acceptance adjusted under docs/specs/todo-v3.md section 2.6 on the owner's word 「書き換えてOK」 (2026-10-27): main requires --investigation for a new Spec, so each probe admit now passes a completed disposable investigation, zz-inv.
