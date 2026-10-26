# Investigators ask the owner before the Spec is written

## Scope

The owner said, as the `/investigate` command: 「調査役がわからないところを私に質問してから仕様を書くように設計したい。」 The material is investigation `inv-ask-owner`.

The rules are d-ah-20261020-125722 (a reader's brief holds only the owner's words and re-checked observations; the tool attaches the fixed questions, prohibitions and answer format), d-ah-20261020-130139 as replaced by `inv-outside-codex4` (one fresh read-only background Opus investigator, with Read, Glob, WebSearch and WebFetch, no shell and no herdr tab), d-ah-20261020-133142 (owner words are only the verbatim arguments of a human `/investigate` command in the session transcript, because the session can write or paraphrase any text), d-ah-20261021-161654 (an investigation worker writes the Spec, not the main session), d-ah-20261026-033829 (a tool composes the writer's brief from a fixed template with only the owner's words and the completed report; the main session writes no part of it) and d-ah-20261026-044322 (the writer has Read, Glob and Edit of one prepared file under `dontAsk`).

Now nobody asks the owner anything between `/investigate` and the Spec. The readers' answer may hold only `answers` and `looked_at` (`SCHEMA` and `verify` in `scripts/investigate.py`); a reader that cannot answer can only leave a question's claims empty, which `report.md` shows as "No claims (unanswered).". `write-spec` starts the writer as soon as the run is `completed` and `report.md` exists, and `skills/investigate/SKILL.md` goes from step 4 (read the report) straight to step 5 (`write-spec`).

This Spec keeps both briefs inside those decisions. The readers ask their questions in their own answer, so the questions reach the writer as part of the completed report. The owner answers by typing `/investigate ANSWERS`, so the answers are checked against the transcript in the same way as the owner's first words and reach the writer as owner's words. The main session only shows the report's question section unchanged and passes the answer through verbatim.

Finished:

1. In `scripts/investigate.py`, `SCHEMA` gains a required top-level property `owner_questions` with the schema `{"type":"array","items":{"type":"string"}}`. `ANSWER_FORMAT` shows `"owner_questions": ["..."]`. `PROHIBITIONS` keeps every sentence it has now, including "Do not modify files, run writing commands, delegate, or write a Spec.". It gains an instruction to put in `owner_questions` each question that the snapshot cannot settle, that only the owner can answer, and that a Spec for the owner's words needs answered, and to leave it empty when there is no such question. The five fixed questions do not change.
2. `verify` accepts an answer whose keys are `answers` and `looked_at`, with or without `owner_questions`. If `owner_questions` is present, it must be a list of strings; if it is absent, there are no questions. Any other key, or an `owner_questions` that is not a list of strings, is refused as now. Its result, as printed by `verify --answer`, gains `owner_questions` (the list, or `[]`).
3. `report.md` gains a section `## Questions for the owner` after the fifth question and before `## claude: looked_at (self-reported)`. Like the other sections, it has a single-column `| Claude |` table with one row. Its cell lists the investigator's questions, numbered from 1 and escaped in the same way as claims, joined by `<br><br>`; an investigator with none shows `No questions.`.
4. When `_run` ends as `completed`, `status.json` gains `owner_questions`: the number of questions from both sides together. A `status.json` without this key counts as 0. The state names, and the `completed` gate of `scripts/todo_v3.py admit`, do not change.
5. A new mode, `python3 /path/to/agent-harness/scripts/investigate.py answer --name NAME --owner-words TEXT [--owner-words TEXT ...] --transcript PATH`, is run from the investigated repository like `brief`. It refuses, writing nothing, in any of these cases:
   - NAME is not one path component;
   - `status.json` is not `completed`, or `report.md` does not exist;
   - `owner_questions` in `status.json` is not greater than 0;
   - `_dev/explore/NAME/owner-answers.md` or `_dev/explore/NAME/spec-status.json` already exists;
   - any TEXT is not a human `/investigate` command's verbatim arguments in PATH, checked by `check_owner_words`.

   Otherwise it creates `_dev/explore/NAME/owner-answers.md` exclusively. The file holds exactly `# Owner's answers (verbatim)\n\n` followed by the TEXT values in the order given, joined by `\n\n`, with no trailing newline. The command then prints one JSON object and exits 0.
6. `write-spec` also refuses, writing and starting nothing, when `owner_questions` in `status.json` is greater than 0 and `owner-answers.md` does not exist. When `owner-answers.md` exists, `spec-brief.md` is built from these parts, in this order:
   - the part of `brief.md` it takes now;
   - `\n\n` and `owner-answers.md`, byte for byte;
   - `\n\n# Completed report\n\n` with `report.md`;
   - `\n\n# Fixed instructions\n\n` with the instructions.

   Otherwise its composition is unchanged. `SPEC_INSTRUCTIONS` gains a statement that the owner's answers, when present, are the owner's words answering the report's questions for the owner. Its other content stays as `docs/specs/investigate-spec-writer.md` item 2 states.
7. `skills/investigate/SKILL.md` gains a step between reading the report and running `write-spec`. When the report's `Questions for the owner` section holds any question, the session shows that section to the owner as it stands, with no question, summary, suggested answer or opinion added, and waits. The owner answers by typing `/investigate ANSWERS`. That command answers NAME's questions and does not start a new investigation. The session then runs `python3 /path/to/agent-harness/scripts/investigate.py answer --name NAME --owner-words ANSWERS --transcript PATH` with ANSWERS verbatim. When the section holds no question, the step is skipped. The other steps keep their text, including the `admit` command line and its separate adoption words.
8. `skills/investigate/scripts/script_ownership.json` is reviewed again against the edited `SKILL.md`. This covers `reviewed_sha256`, the lines and excerpts of rules whose text or position changed, and a caller choice for showing the questions unchanged and passing the owner's answer verbatim to `answer`. No caller choice contains "in the main session". `skills/herdr-ops/scripts/non_grill_inventory.py` then exits 0.
9. The Acceptance commands of `docs/specs/investigate-tool.md` and `docs/specs/investigate-spec-writer.md` still pass.

Execution notes record one real `brief` run without `--dry-run`, with its run time and the value of `owner_questions` in its `status.json`. That run is a diagnostic, not part of Acceptance.

The acceptance replaces `claude` on `PATH` with a fake that records its standard input and fills the prepared file. It creates a scratch git repository outside the harness, runs `brief --dry-run` there, then fakes `completed`, `owner_questions` and `report.md`. It writes only inside a temporary directory, including a clone of the harness, and it runs the two earlier Acceptance commands in that clone.

## Owned paths

- `_dev/explore/NAME/owner-answers.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145437.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-185440.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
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
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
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
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-213020.md`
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
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`

Generated by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -c 'import sys,os,json,time,tempfile,importlib.util as U,subprocess as s,pathlib as p;q=chr(96);d=p.Path(tempfile.mkdtemp()).resolve();t=d/"h";s.run(["git","clone","-q",".",str(t)],check=True);e=d/"e";e.mkdir();G=lambda *a:s.run(["git",*a],cwd=e,check=True,capture_output=True,text=True).stdout.strip();G("init","-q");(e/"a.txt").write_text("OBS\n");G("add",".");G("-c","user.name=x","-c","user.email=x@users.noreply.github.com","commit","-qm","x");b=d/"bin";b.mkdir();f=b/"claude";f.write_text("\n".join(["#!"+sys.executable,"import sys,os,json,pathlib as p","a=sys.argv[1:];i=sys.stdin.read();x=p.Path(a[a.index(\"--allowedTools\")+3][5:-1])","p.Path(os.environ[\"FAKE_LOG\"]).write_text(i)","x.write_text(\"# S\\n\")","print(json.dumps({\"type\":\"result\",\"is_error\":False,\"result\":\"done\",\"permission_denials\":[]}))"])+"\n");f.chmod(0o755);C=lambda w:json.dumps({"type":"user","origin":{"kind":"human"},"message":{"role":"user","content":"<command-name>/investigate</command-name>\n<command-args>"+w+"</command-args>"}});x=d/"x.jsonl";x.write_text(C("調べて")+"\n"+C("答えMARK")+"\n");o=d/"o.json";o.write_text("[]");L=d/"log.txt";H=lambda *a:s.run([sys.executable,str(t/"scripts/investigate.py"),*a],cwd=e,capture_output=True,text=True,env={**os.environ,"PATH":str(b)+os.pathsep+os.environ["PATH"],"FAKE_LOG":str(L)});E=e/"_dev/explore";m=U.spec_from_file_location("inv",t/"scripts/investigate.py");M=U.module_from_spec(m);m.loader.exec_module(M);Z={"answers":[{"question":n,"claims":[]} for n in range(1,6)],"looked_at":[]};assert "owner_questions" in M.SCHEMA["required"] and M.SCHEMA["properties"]["owner_questions"]=={"type":"array","items":{"type":"string"}} and "owner_questions" in M.ANSWER_FORMAT;assert "Do not modify files, run writing commands, delegate, or write a Spec." in M.PROHIBITIONS and "owner_questions" in M.PROHIBITIONS;af=d/"a.json";V=lambda v:(af.write_text(json.dumps(v)),H("verify","--answer",str(af)))[1];assert V(Z).returncode==0 and json.loads(V(Z).stdout)["owner_questions"]==[] and json.loads(V({**Z,"owner_questions":["Q?"]}).stdout)["owner_questions"]==["Q?"];assert all(V({**Z,"owner_questions":y}).returncode for y in ("Q",[1],None)) and V({**Z,"x":[]}).returncode;R=M.report({"claude":M.verify({**Z,"owner_questions":["Q-ONE a|b","Q-TWO"]},e)});assert R.index("## 5.")<R.index("## Questions for the owner")<R.index("## claude: looked_at") and "Q-ONE a&#124;b" in R and "Q-TWO" in R and "| Claude |" in R and "Codex" not in R and "No questions." in M.report({"claude":M.verify(Z,e)}),R;N=lambda n:H("brief","--name",n,"--owner-words","調べて","--observations",str(o),"--transcript",str(x),"--dry-run").returncode==0 or sys.exit("brief "+n);S=lambda n,k:(E/n/"status.json").write_text(json.dumps({**json.loads((E/n/"status.json").read_text()),"state":"completed","owner_questions":k}));K=lambda n,k:(N(n),S(n,k),(E/n/"report.md").write_text(R));Q=lambda n:json.loads((E/n/"spec-status.json").read_text()) if (E/n/"spec-status.json").exists() else {};W=lambda n:next(v for v in (time.sleep(0.5) or Q(n) for _ in range(240)) if v.get("state") in ("completed","failed"));A=lambda n,*w:H("answer","--name",n,*[z for y in w for z in ("--owner-words",y)],"--transcript",str(x));K("n1",2);assert "owner_questions" in (E/"n1/brief.md").read_text();assert H("write-spec","--name","n1").returncode and not (E/"n1/spec-status.json").exists();assert A("n1","嘘").returncode and not (E/"n1/owner-answers.md").exists();r=A("n1","答えMARK");assert r.returncode==0,r;assert (E/"n1/owner-answers.md").read_text()=="# Owner\x27s answers (verbatim)\n\n答えMARK";assert A("n1","答えMARK").returncode;B=(E/"n1/brief.md").read_text();P=B[:B.rindex("\n\n# Checked observations\n\n")];I=lambda n:"\n\n# Completed report\n\n"+R+"\n\n# Fixed instructions\n\n"+M.SPEC_INSTRUCTIONS.replace("{spec}","docs/specs/"+n+".md").replace("{rules}",str(t/"docs/specs/spec-writing.md"));assert H("write-spec","--name","n1").returncode==0 and W("n1")["state"]=="completed";assert L.read_text()==(E/"n1/spec-brief.md").read_text()==P+"\n\n# Owner\x27s answers (verbatim)\n\n答えMARK"+I("n1");K("n2",0);assert A("n2","答えMARK").returncode and not (E/"n2/owner-answers.md").exists();assert H("write-spec","--name","n2").returncode==0 and W("n2")["state"]=="completed" and L.read_text()==P+I("n2");K("n3",1);(E/"n3/spec-status.json").write_text("{}");assert A("n3","答えMARK").returncode;N("n4");assert A("n4","答えMARK").returncode;k=" ".join((t/"skills/investigate/SKILL.md").read_text().split());assert "investigate.py answer --name NAME" in k and "Questions for the owner" in k and "admit --spec SPEC --investigation NAME --owner-words ADOPTION --why REASON" in k,k;assert "in the main session" not in " ".join(json.loads((t/"skills/investigate/scripts/script_ownership.json").read_text())["caller_choices"]);i=s.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],cwd=t,capture_output=True,text=True);assert i.returncode==0,i.stderr;assert all(s.run((t/"docs/specs"/n).read_text().split("## Acceptance\n\n"+q,1)[1].split(q+"\n",1)[0],shell=True,cwd=t).returncode==0 for n in ("investigate-tool.md","investigate-spec-writer.md"))'`

## Non-goals

- Asking the owner while a reader or the writer is still running. The readers and the writer stay one-shot and headless under d-ah-20261020-130139 and d-ah-20261026-044322.
- A second round of questions after the owner answers, or a new investigation run started by the answer.
- The writer asking its own questions.
- Making `scripts/todo_v3.py admit` check the owner's answers. `write-spec` holds the order.
- Changing the five fixed questions, the observations or the readers' brief beyond the tool-attached prohibitions and answer format.

## Execution notes

2026-10-26, `inv-outside-codex4`: the questions section now has one Claude
column. Updated Acceptance checks question escaping, the single-column report
and the empty-questions case, then runs both other investigate Specs; all passed.
The outer `inv-outside-codex4.md` Acceptance also passed, including the required
herdr-ops and failure guard suites and the reviewed skill inventory.

- Acceptance passed on 95d655e6.
- Diagnostic: one real `brief` run without `--dry-run`, from a scratch clone of the harness at e9802ae4, with the owner's words above and no observations, ended `completed` after 107.694 seconds with `owner_questions` 8 in `status.json` (Claude 4, Codex 4). Both readers asked which role 調査役 means.

Reconciliation 731abca24c4f37dc20b9873828e43bf7cc4a6d2c t-ah-20261026-140844 DONE: Landed 140844-1 at 79c651db0af10b6e2fc948e01963e69c982d9384

