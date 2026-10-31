# Outside checks alternate Opus and a shell-less Codex; one Opus investigator

## Scope

The owner said, as the `/investigate` command: 「点検を既定でcodexにしたい。chatgptは引数で限定的に使う感じにしたいです。」, 「あと私の認識としてはglob, readfile,websearch,webfetchの4toolを持たせるみたいな認識だ.」, 「じゃあもうchatgptは点検では送らない、設計で良いだろう。」, 「点検はopusとcodexを交互にやる、は変わらない. こいつらも4tool構成だ。 5奇数回がopus, 偶数回がcodex. 6arxivもなしでいいだろう.」 and 「答え シェルを持たせない。点検役のみ。調査役も」. Answering the investigation's questions: 「2交互、です。」, 「arxivapiなしでいい.普通のwebsearchだけで十分だと考えている.」, 「やっぱ検索役いらないや,あんま使い道が思いつかなかった。一旦なしでお願いします.」, 「5消す」 (HERDR_OPS_OUTSIDE and the ChatGPT off-file check), 「シェルを持たせない。点検役のみ。検索役はなし。」, 「私が言いたかったのは,chatgptを使うかcodex,opusを使うかみたいな判断はする余地がないようにしてほしいというもの。chatgptを不採用にした今は関係ない」 and 「調査役を複数持たせるのって微妙だな。仕様が複雑になってしまう。ちょっとopusのみに限定しようか」, 「調査役だけ。」. The material is investigation `inv-outside-codex4`.

These words replace three earlier rules: the "Codex on every loop round" default of d-ah-20261026-125400 (the owner keeps the round alternation), the bare agent's arXiv API of d-ah-20261010-161500, and the two investigators of d-ah-20261020-130139 (now one Opus investigator). d-ah-20261026-125053 (outside checks never go to ChatGPT) stands. No client-selection argument is added: with ChatGPT gone from checks, the round alone fixes the client and nobody chooses.

Now `client_for` in `skills/herdr-ops/scripts/outside_check.py` returns bare Opus on odd loop rounds and ChatGPT on even ones, unless `~/.local/state/chatgpt-app/off` exists or `HERDR_OPS_OUTSIDE=opus` is set; no Codex client exists. Opus has Read, Glob, WebSearch and WebFetch, with WebFetch allowed only for `export.arxiv.org` and GitHub domains disallowed. Codex in `skills/codex-ops/scripts/client.py` has no per-tool allow list: every access mode keeps its shell, and under `READ_ONLY_NETWORK` a measured run used shell `curl` beside native web search (`skills/codex-ops/reference/codex-manual.md` §6). `scripts/investigate.py` runs a Claude reader with Read, Glob and Grep and a Codex reader through `client.READ_ONLY`.

Finished:

1. In `outside_check.py`, `client_for(loop_round)` returns `opus` for odd loop rounds and `codex` for even ones, always. It reads neither `HERDR_OPS_OUTSIDE` nor the ChatGPT off file. The ChatGPT client goes completely: `ask_chatgpt`, `load_chatgpt`, the chatgpt-app client path, `TransportLimit` and its `chatgpt-argv` details, `CHATGPT_PROMPT_TARGET_BYTES` and the `HERDR_OPS_CHATGPT_ASK` seam. `skills/chatgpt-app` itself, and its own off switch, are unchanged.
2. Bare Opus keeps exactly the four tools Read, Glob, WebSearch and WebFetch, with no shell. `OPUS_ALLOWED` becomes `WebSearch` and `WebFetch` with no domain limit; the arXiv limit is gone. The GitHub WebFetch domains stay in `OPUS_DISALLOWED`, as do Bash, Grep and the other refused tools. Its prompt says web search and web fetch are available, and no longer names the arXiv API.
3. The Codex check has no shell. `client.py` gains an access mode `WEB_NO_SHELL` in `ACCESS`, accepted by `exec_argv` and `run_exec` on fresh and resumed turns. Its argv holds `READ_ONLY_NETWORK_ARGS` (read-only filesystem, live native web search) and a new constant `NO_SHELL_ARGS`: the codex setting that removes the shell command tool on the admitted build. `codex-manual.md` §6 records that measurement: under `WEB_NO_SHELL`, a run asked to run a shell command produced no `command_execution` item and still completed. `skills/codex-ops/scripts/remeasure.py --live` re-checks it, and also checks that native web search still returns results. Other access modes keep their argv.
4. Codex reaches the four capabilities without a shell. Web search and web fetch are Codex's native live web search. For reading files, the check sends repository text, as the even-round ChatGPT check does now: the same first message (row, authority, named documents, diff with 20 lines of context), the same `need` rally, packing to `FIRST_MESSAGE_TARGET_BYTES`, the conversation budget and splitting. Each further turn resumes the same Codex thread (`resume=` its thread id). For globbing, a `need` entry containing `*`, `?` or `[` is a pattern. It is answered with the tracked paths at the judged commit that match it under `fnmatch.fnmatchcase`, names only, or with a line saying nothing matches. A repeated pattern counts like a repeated path, and in the split logic it is handled like a path answered unavailable. The Codex prompt says there is no repository access and no shell, that web search is available, and that `need` takes exact paths or glob patterns. Codex runs in an empty directory inside its conversation directory.
5. A Codex check fails closed on any shell use. A turn whose stream holds a `command_execution` item stops the check as `outside_incomplete` and names the item. Any other `CodexOpsError` is `outside_incomplete` with its kind and message, except an answer that is not JSON, which is `outside_unreadable`. Findings, `complete` and `need` are validated by the existing `needs_of` and `findings_of`.
6. `skills/herdr-ops/scripts/round.py` loses the `chatgpt-argv` branch in `stop`. Its docstring, the module docstring of `outside_check.py` and `skills/herdr-ops/reference/ops/readers-writers.md` say that odd rounds use bare Opus and even rounds use a shell-less Codex. `skills/herdr-ops/scripts/tests/test_guards.py` covers the Codex client and no longer tests ChatGPT; it passes.
7. `scripts/investigate.py` runs one investigator: Opus through `claude_answer`, with `--tools Read,Glob,WebSearch,WebFetch` and `--allowedTools Read Glob WebSearch WebFetch` under `dontAsk`, and no Grep or shell. Its other options stay as they are. `codex_answer` is removed. `status.json` becomes `completed` only when that answer is valid, otherwise `failed` naming `claude`. `report.md` keeps its sections but has a single `| Claude |` column in each table and one `looked_at` section. The answer schema, `verify`, the five questions, the prohibitions and the `completed` gate of `scripts/todo_v3.py admit` do not change. `SPEC_INSTRUCTIONS` drops "especially where the two investigators differ"; the rest of its text stays.
8. `skills/investigate/SKILL.md` step 3 says the tool starts one fresh background Opus reader on a clone of the commit. It drops "Codex dispatch follows the codex-ops skill.". Step 4 speaks of that one answer and drops the instruction about differences between investigators. `skills/investigate/scripts/script_ownership.json` is reviewed again against the edited file, and `skills/herdr-ops/scripts/non_grill_inventory.py` exits 0.
9. `docs/specs/investigate-tool.md`, `docs/specs/investigate-spec-writer.md` and `docs/specs/inv-ask-owner.md` are updated to one Opus investigator, and their Acceptance commands to the single-column report. All three Acceptance commands pass. `tests/test_failure_guards.py` passes.

Execution notes record one live `remeasure.py --live` result for the new checks on the installed codex build, with the measured value of `NO_SHELL_ARGS`. That run is a diagnostic, not part of Acceptance.

The acceptance puts fake `codex` and `claude` binaries on `PATH` and points `HOME` and `CODEX_HOME` at a temporary directory that holds the ChatGPT off file, with `HERDR_OPS_OUTSIDE=opus` set. It runs `outside_check.py` for loop round 2 on a scratch repository and checks:

- the client is Codex, which resumes its thread;
- every Codex argv holds `NO_SHELL_ARGS` and `READ_ONLY_NETWORK_ARGS`;
- a requested file arrives in full;
- a glob arrives as names only;
- a `command_execution` item stops the check.

It also checks the investigator's argv and report, then runs the inventory, the two test files and the Acceptance of `docs/specs/inv-ask-owner.md`, which runs the other two investigate Specs' Acceptance.

## Owned paths

- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-012844.md`
- `docs/failures/f-ah-20261005-013018.md`
- `docs/failures/f-ah-20261005-013019.md`
- `docs/failures/f-ah-20261005-013020.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-145437.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-012151.md`
- `docs/failures/f-ah-20261023-020448.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-035125.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-185440.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-021734.md`
- `docs/failures/f-ah-20261026-030330.md`
- `docs/failures/f-ah-20261026-030544.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-130034.md`
- `docs/failures/f-ah-20261026-130149.md`
- `docs/failures/f-ah-20261026-132650.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-150752.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/operations.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/scripts/collect.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`

Generated by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -c 'import sys,os,json,tempfile,importlib.util as U,subprocess as s,pathlib as p;E0=dict(os.environ);H=p.Path.cwd();d=p.Path(tempfile.mkdtemp()).resolve();q=chr(96);(d/".local/state/chatgpt-app").mkdir(parents=True);(d/".local/state/chatgpt-app/off").write_text("");(d/"ch").mkdir();(d/"bin").mkdir();os.environ.update(HOME=str(d),HERDR_OPS_OUTSIDE="opus",CODEX_HOME=str(d/"ch"),FAKE_CL=str(d/"cl.json"),PATH=str(d/"bin")+os.pathsep+os.environ["PATH"]);L=lambda n,f:(lambda m:(sys.modules.__setitem__(n,U.module_from_spec(m)),m.loader.exec_module(sys.modules[n]),sys.modules[n])[2])(U.spec_from_file_location(n,f));S=H/"skills/herdr-ops/scripts";sys.path.insert(0,str(S));O=L("oc",S/"outside_check.py");K=L("kc",H/"skills/codex-ops/scripts/client.py");assert [O.client_for(n) for n in (1,2,3,4)]==["opus","codex","opus","codex"];T=(S/"outside_check.py").read_text();assert "HERDR_OPS_OUTSIDE" not in T and "chatgpt-app" not in T and "def ask_chatgpt" not in T and "arxiv" not in T.lower();assert sorted(O.OPUS_TOOLS.split(","))==["Glob","Read","WebFetch","WebSearch"] and {"WebSearch","WebFetch"}<=set(O.OPUS_ALLOWED) and {"Bash","Grep","WebFetch(domain:github.com)"}<=set(O.OPUS_DISALLOWED);assert "chatgpt-argv" not in (S/"round.py").read_text();assert K.WEB_NO_SHELL in K.ACCESS and K.NO_SHELL_ARGS;F=lambda n,x:((d/"bin"/n).write_text("\n".join(["#!"+sys.executable,*x])+"\n"),(d/"bin"/n).chmod(0o755));F("codex",["import sys,os,json,pathlib as p","a=sys.argv[1:]","a[:1]==[\x27--version\x27] and (print(\x27codex-cli \x27+os.environ[\x27FAKE_V\x27]),sys.exit(0))","assert a[-1]==\x27-\x27,a","a[-1]=sys.stdin.read()","g=p.Path(os.environ[\x27FAKE_LOG\x27]);n=len(g.read_text().splitlines()) if g.exists() else 0","g.open(\x27a\x27).write(json.dumps(a)+chr(10))","p.Path(a[a.index(\x27-o\x27)+1]).write_text(json.dumps({\x27complete\x27:n>0,\x27findings\x27:[],\x27need\x27:[] if n else [\x27z/*.txt\x27,\x27r/w.txt\x27]}))","print(json.dumps({\x27type\x27:\x27thread.started\x27,\x27thread_id\x27:\x27T-1\x27}))","os.environ.get(\x27FAKE_SHELL\x27) and print(json.dumps({\x27type\x27:\x27item.completed\x27,\x27item\x27:{\x27type\x27:\x27command_execution\x27,\x27command\x27:\x27ls\x27}}))","print(json.dumps({\x27type\x27:\x27turn.completed\x27,\x27usage\x27:{}}))"]);F("claude",["import sys,os,json","open(os.environ[\x27FAKE_CL\x27],\x27w\x27).write(json.dumps(sys.argv[1:]))","print(json.dumps({\x27type\x27:\x27result\x27,\x27is_error\x27:False,\x27structured_output\x27:{\x27answers\x27:[{\x27question\x27:n,\x27claims\x27:[]} for n in range(1,6)],\x27looked_at\x27:[],\x27owner_questions\x27:[]}}))"]);e=d/"e";(e/"docs/specs").mkdir(parents=True);(e/"z").mkdir();(e/"r").mkdir();G=lambda *a:s.run(["git",*a],cwd=e,check=True,capture_output=True,text=True).stdout.strip();G("init","-q");(e/"docs/specs/s.md").write_text("# S\n\nSPEC-MARK\n");(e/"docs/TODO.jsonl").write_text(json.dumps({"id":"r1","spec":"docs/specs/s.md"})+"\n");(e/"z/q9.txt").write_text("Q9-BODY\n");(e/"r/w.txt").write_text("W-BODY\n");(e/"a.txt").write_text("A1\n");c=lambda:(G("add","."),G("-c","user.name=x","-c","user.email=x@users.noreply.github.com","commit","-qm","x"),G("rev-parse","HEAD"))[2];B=c();(e/"a.txt").write_text("A2\n");C=c();X=lambda o,**k:s.run([sys.executable,str(S/"outside_check.py"),"--worktree",str(e),"--base",B,"--commit",C,"--row","r1","--round","2","--out-dir",str(d/o)],capture_output=True,text=True,env={**os.environ,"FAKE_V":K.TESTED_VERSION,**k});r=X("o1",FAKE_LOG=str(d/"l1"));assert r.returncode==0,r;R=json.loads((d/"o1/outside.json").read_text());assert R["client"]=="codex" and R["complete"] is True and R["findings"]==[],R;A=[json.loads(l) for l in (d/"l1").read_text().splitlines()];Sub=lambda x,y:any(x[i:i+len(y)]==list(y) for i in range(len(x)));assert len(A)==2 and A[0][0]=="exec" and A[1][:3]==["exec","resume","T-1"],A;assert all(Sub(x,K.NO_SHELL_ARGS) and Sub(x,K.READ_ONLY_NETWORK_ARGS) for x in A),A;assert "SPEC-MARK" in A[0][-1] and "W-BODY" not in A[0][-1] and "W-BODY" in A[1][-1] and "z/q9.txt" in A[1][-1] and "Q9-BODY" not in A[1][-1],A;r=X("o2",FAKE_LOG=str(d/"l2"),FAKE_SHELL="1");assert r.returncode and "outside_incomplete" in r.stdout,r;I=L("inv",H/"scripts/investigate.py");Z=I.claude_answer("x",e);a=json.loads((d/"cl.json").read_text());assert a[a.index("--tools")+1]=="Read,Glob,WebSearch,WebFetch" and a[a.index("--allowedTools")+1:a.index("--allowedTools")+5]==["Read","Glob","WebSearch","WebFetch"] and not any("Grep" in z for z in a),a;assert not hasattr(I,"codex_answer");Rp=I.report({"claude":I.verify(Z,e)});assert "codex" not in Rp.lower() and "| Claude |" in Rp and "## Questions for the owner" in Rp,Rp;assert "two investigators" not in I.SPEC_INSTRUCTIONS;k=" ".join((H/"skills/investigate/SKILL.md").read_text().split());assert "Codex" not in k and "codex-ops" not in k,k;P=lambda *a:s.run([sys.executable,*a],cwd=H,env=E0,capture_output=True,text=True);i=P("skills/herdr-ops/scripts/non_grill_inventory.py");assert i.returncode==0,i.stderr;t=P("-m","pytest","-q","skills/herdr-ops/scripts/tests/test_guards.py","tests/test_failure_guards.py");assert t.returncode==0,t.stdout[-3000:];w=s.run((H/"docs/specs/inv-ask-owner.md").read_text().split("## Acceptance\n\n"+q,1)[1].split(q+"\n",1)[0],shell=True,cwd=H,env=E0);assert w.returncode==0'`

## Non-goals

- ChatGPT for design work. The owner moved it there (「設計で良いだろう」); this Spec only removes it from checks and leaves `skills/chatgpt-app` alone.
- A search investigator, the arXiv API or the GitHub API for any agent. The owner dropped the search role, and with it the reason given for those APIs.
- Web citations as claim sources. Investigator claim sources stay repository citations, so a web-based claim shows as `no-source`.
- Any change to the Spec writer's tools (Read, Glob, `Edit` of one prepared file) under `docs/specs/investigate-spec-writer.md`.
- Wording changes in `skills/herdr-ops/SKILL.md` or `skills/codex-ops/SKILL.md`. The owner's concern about agent choice was the ChatGPT-versus-Codex/Opus choice, which no longer exists.

## Execution notes

Reconciliation 24f4905b8cdb9d418f4bbcf623ffb9f0f5726b7b t-ah-20261026-184406 DONE: Landed 184406-1 at d72ca0aec75e3dc5cb11d5229bdfd2239fb07dbc

