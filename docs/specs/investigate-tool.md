# An owner-started investigation skill, its tool, and the admit gate

## Scope

The owner said: 「1裏で問題なさそうだ. 2会社？ 3seats使わない 4毎回必須 5作る」, 「A」, then 「1だとするとskillにしてギチギチにworkflowに落とすとかになりそうだね. 2skill起動時に一緒に私の文言も入れるとかになるのかな。 skillにする場合の話だが.」 and 「OK」. The rules are d-ah-20261020-125722, d-ah-20261020-130139 and d-ah-20261020-133142. ChatGPT reviewed the first version of this Spec (conversation 6ad6ea28-28e4-83ec-a6f3-022d0831ed26); its accepted points are folded in below.

Finished:

1. Create `skills/investigate/SKILL.md` and add `[skills.investigate]` to `registry.toml`; regenerate what `scripts/render_harness.py` generates from them. The owner starts the skill as `/investigate WORDS`. Its steps, in order: run `brief` with the owner's WORDS, wait for the run to finish, read `report.md`, and only then write the Spec. The session never starts an investigation on its own judgement.
2. Create `scripts/investigate.py`. `python3 scripts/investigate.py brief --name NAME --owner-words TEXT [--owner-words TEXT ...] --observations FILE --transcript PATH [--dry-run]`:
   - Each `--owner-words` must occur as the arguments of a `/investigate` command the owner typed into the session transcript `PATH`: an entry with `type` `user`, `origin.kind` `human` and a string `message.content` holding `<command-name>/investigate</command-name>` with `<command-args>TEXT</command-args>`. Tool results, compaction summaries (`isCompactSummary`) and entries without `origin.kind` `human` never count, even when they hold those tags. Otherwise the brief is refused.
   - `FILE` is a JSON list. An item is `{"path","line","text"}`, where `path` is repository-relative, inside the repository, not a symlink leaving it, and its line holds the text; or `{"argv":[...],"expect_contains":"..."}`, where `argv` is a read-only command (`git` with `log`, `show`, `grep`, `blame`, `ls-files` or `rev-parse`, or `grep`, `ls`, `wc`), run without a shell, whose output holds the text. Any other key, any other command, or an item that does not check refuses the brief.
   - `NAME` is one path component and must not already exist under `_dev/explore/`. A refused brief writes nothing and starts nothing.
   - It writes `_dev/explore/NAME/brief.md`: the owner's words verbatim, the checked observations, the five fixed questions of d-ah-20261020-125722, the fixed prohibitions, and the answer format below, and nothing else. It writes `_dev/explore/NAME/status.json` with `state` `dry-run`, `running`, `completed` or `failed`.
   - Without `--dry-run` it runs one fresh Opus investigator in the background on that brief, in a temporary clone of the recorded commit: Claude through `claude -p` with `Read,Glob,WebSearch,WebFetch`, those same four allowed tools under `dontAsk`, no shell, no settings and no resumed session. `status.json` becomes `completed` only when its answer is valid, else `failed` naming `claude`.
   - `_dev/explore/NAME/report.md` places, for each of the five questions, the investigator's answer in a single `| Claude |` column, each claim marked as in `verify`. It states that `source-match` means only that the cited line holds the cited text, not that the claim is true, and that `looked_at` is the investigator's own account, in one self-reported section.
3. `python3 scripts/investigate.py verify --answer FILE` refuses an answer that does not answer all five questions, and otherwise prints one JSON object whose `claims` give each claim's `status` in order: `source-match`, `source-mismatch`, or `no-source`. Commands in an investigator's answer are never run.
4. In `scripts/todo_v3.py`, `admit` of a new Spec requires `--investigation NAME` and refuses, before writing or committing anything, unless `_dev/explore/NAME/status.json` is `completed`. Readmission of an existing Spec is unchanged. `docs/specs/todo-v3.md` names the option.

Answer format: `{"answers":[{"question":N,"claims":[{"statement":"...","source":{"path","line","text"} or null}]}],"looked_at":["..."]}`, one entry for each question 1 to 5; a question the investigator cannot answer has an empty `claims` list.

Execution notes record one real run without `--dry-run`, with its run time.

The acceptance writes `o.json`, `a.json`, `x.jsonl`, `../x.jsonl`, `docs/specs/zq.md`, `_dev/explore` and `_dev/explore/zz/brief.md` only inside a temporary clone.

Do not add kept tests.

## Owned paths

- `AGENTS.md`
- `README.md`
- `WINDOWS.md`
- `_dev/demo/stage3-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-013019.md`
- `docs/failures/f-ah-20261005-013020.md`
- `docs/human-input.jsonl`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/t-ah-20261001-233739.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261014-163314.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-122804.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/t-ah-20261017-032330.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/absorbed-agency-agents.md`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/render_guard.py`
- `registry.toml`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_todo.py`
- `scripts/git-hooks/pre-commit`
- `scripts/harnessctl.py`
- `scripts/hook_probe.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/render_harness.py`
- `scripts/run_todo_done.py`
- `scripts/seams.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/deadcode/reference/protocol.md`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/investigate/SKILL.md`
- `tests/EVIDENCE.jsonl`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_skillctl.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;q=chr(96);t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);T=lambda *a:s.run([sys.executable,"scripts/investigate.py",*a],cwd=t,capture_output=True,text=True);o=(t.parent/"o.json");w=lambda x:o.write_text(json.dumps(x));x=(t.parent/"x.jsonl");F="<command-name>/investigate</command-name>\n<command-args>偽物</command-args>";x.write_text("\n".join(json.dumps(e) for e in ({"type":"user","origin":{"kind":"human"},"message":{"role":"user","content":"<command-name>/investigate</command-name>\n<command-args>調べて</command-args>"}},{"type":"user","message":{"role":"user","content":[{"type":"tool_result","tool_use_id":"x","content":F}]}},{"type":"user","isCompactSummary":True,"message":{"role":"user","content":F}}))+"\n");line=(t/"README.md").read_text().splitlines()[0];g=s.run(["git","log","-1","--format=%s"],cwd=t,capture_output=True,text=True).stdout.strip();B=lambda n,words="調べて":T("brief","--name",n,"--owner-words",words,"--observations",str(o),"--transcript",str(x),"--dry-run");w([{"path":"README.md","line":1,"text":line},{"argv":["git","log","-1","--format=%s"],"expect_contains":g}]);r=B("zz");assert r.returncode==0,r;b=(t/"_dev/explore/zz/brief.md").read_text();assert "調べて" in b and line in b,b;assert B("zz").returncode;assert B("za","嘘です").returncode;assert B("zf","偽物").returncode;w([{"path":"README.md","line":1,"text":"no such text zz"}]);assert B("zb").returncode;w([{"path":"README.md","line":1,"text":line,"hypothesis":"x"}]);assert B("zc").returncode;w([{"argv":["python3","-c","print(1)"],"expect_contains":"1"}]);assert B("zd").returncode;w([{"path":"../x.jsonl","line":1,"text":"user"}]);assert B("ze").returncode;assert not any((t/"_dev/explore"/n).exists() for n in ("za","zb","zc","zd","ze","zf"));a=(t.parent/"a.json");a.write_text(json.dumps({"answers":[{"question":q,"claims":[]} for q in (2,3,4,5)]+[{"question":1,"claims":[{"statement":"s","source":{"path":"README.md","line":1,"text":line}},{"statement":"f","source":{"path":"README.md","line":1,"text":"no such text zz"}},{"statement":"u","source":None}]}],"looked_at":["README.md"]}));v=T("verify","--answer",str(a));assert v.returncode==0,v;st=[c["status"] for c in json.loads(v.stdout)["claims"]];assert st==["source-match","source-mismatch","no-source"],st;import importlib.util as U;m=U.spec_from_file_location("inv",t/"scripts/investigate.py");M=U.module_from_spec(m);m.loader.exec_module(M);R=M.report({"claude":M.verify(json.loads(a.read_text()),t)});assert R.count("| Claude |")==6 and "| Codex |" not in R and R.count("looked_at (self-reported)")==1,R;a.write_text(json.dumps({"answers":[{"question":1,"claims":[]}],"looked_at":[]}));assert T("verify","--answer",str(a)).returncode;assert "--investigation" in s.run([sys.executable,"scripts/todo_v3.py","admit","--help"],cwd=t,capture_output=True,text=True).stdout;(t/"docs/specs/zq.md").write_text("# q\n\n## Scope\n\nChange "+q+"scripts/check.py"+q+".\n\n## Acceptance\n\n"+q+"python3 scripts/check.py"+q+"\n");A=lambda *e:s.run([sys.executable,"scripts/todo_v3.py","admit","--root",str(t),"--spec","docs/specs/zq.md","--owner-words","x","--why","x",*e],cwd=t,capture_output=True,text=True);assert A().returncode and A("--investigation","zz").returncode;assert s.run(["git","-C",str(t),"status","--porcelain","docs/TODO.jsonl"],capture_output=True,text=True).stdout=="";assert (t/"skills/investigate/SKILL.md").is_file() and "[skills.investigate]" in (t/"registry.toml").read_text()'`

## Non-goals

Writing the Spec from the report; changing herdr-ops; using seats; command output as a claim's source.

## Execution notes

2026-10-26, `inv-outside-codex4`: replaced the paired investigators with one
fresh background Opus reader using Read, Glob, WebSearch and WebFetch. The
report now has one Claude column and one self-reported looked_at section.
Its updated Acceptance passed through `inv-ask-owner.md`; a disposable valid/invalid
answer run also confirmed completed/failed status and `claude` failure naming.

Owned paths re-derived on readmission: Re-derive after rewriting the Spec as a skill with an admit gate

Implemented the owner-started skill, transcript and observation validation,
background Claude/Codex readers, file-citation verification, separate report
columns, and the completed-investigation gate for new admission. Git observation
options are limited to known reading options, with external diff/textconv and
pager execution disabled. Both readers use separate temporary clones checked
out at the recorded commit; citations are checked there before cleanup. Answers
are published only after both readers exit. The existing renderer was run and
produced no content changes.

The supplied Acceptance passed in a temporary clone at `7f5821b7`. A real
non-dry-run smoke investigation also completed at that commit on 2026-10-25,
07:12:54–07:14:16 UTC, taking 81.936 seconds including snapshot setup. Both
Claude and Codex returned valid five-question answers, and the generated report
was read in full. This execution used a clearly named synthetic transcript
fixture in the worker's disposable scratch clone, not evidence of an actual
owner invocation. Run artifacts are under this worker attempt's
`scratch/live/r/_dev/explore/live-smoke/`.

Disposable checks covered escaping paths/symlinks, malformed and duplicate
questions, command-source rejection, writing/execution Git options, wrapped
and multiline human commands, nonhuman/summary refusal, invalid names, all
non-completed admission states, completed admission, and readmission without
another investigation. Readmission retains its existing ownership re-derivation
behaviour and creates no new row or adoption decision. Existing targeted suites
passed (17 tests and 3 subtests); skill source/lifecycle validation, render parity,
queue validation and whitespace checks passed. No kept tests, TODO edits,
decision records, installation changes or landing were made.

Reconciliation 5237c5bf0d5b9e5b02e0f724925c9d6eae403697 t-ah-20261020-130217 DONE: Landed on owner word 取り込み

## Source text

「1裏で問題なさそうだ. 2会社？ 3seats使わない 4毎回必須 5作る」
「A」
「1だとするとskillにしてギチギチにworkflowに落とすとかになりそうだね. 2skill起動時に一緒に私の文言も入れるとかになるのかな。 skillにする場合の話だが.」
「OK」
