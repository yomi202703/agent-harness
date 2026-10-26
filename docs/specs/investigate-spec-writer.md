# A tool-started Spec writer for the investigate skill

## Scope

The owner said, as the `/investigate` command: 「ivestigate スキルのskill.mdの手順5をd-ah-20261021-161654 に合わせて、Spec は調査役が書き main
  は書かないようにしたい.」 Later the same day: 「あら？確か、ツールはwriteとその２つのspecを読む事しかできないagentに書かせる、みたいな感じじゃなかったっけ？
まあこれも微妙か。齟齬があった場合にどちらが正しいかを見るためにglobとreadfileは必要かもしれないが。」, 「やりましょう」, and after a review of the first draft: 「確かに, specの改善は考慮していなかったぜ... editも必須だな。いや、editだけで逆によくね？ file自体はスクリプトが用意する（名前も何か規則的に決める）でそれは空でeditだけさせるようにする。で十分では？そのファイルだけ、edit権限を与えるみたいな感じ」 and 「おすすめで」.

The rules are d-ah-20261021-161654 (an investigation worker writes the Spec, not the main session), d-ah-20261026-033829 (a tool starts the writer after a completed investigation, its brief is composed by that tool from a fixed template with only the owner's words and the completed report, the main session writes no part of it, the writer has Read and Glob, no shell, and Grep is unsettled) and d-ah-20261026-044322, which supersedes the single-file Write of d-ah-20261026-033829: the tool creates the one Spec file empty in the writer's clone at `docs/specs/NAME.md`, the writer has Read, Glob and Edit with no Write tool, its only edit permission is `Edit(docs/specs/NAME.md)` under `--permission-mode dontAsk`, and when it finishes the tool places the file at `--spec`, or at `docs/specs/NAME.md` when `--spec` is not given. The material is investigation `inv-step5-author`.

Now `skills/investigate/SKILL.md` step 5 tells the main session to write the Spec, which contradicts d-ah-20261021-161654 (docs/failures/f-ah-20261025-185440.md), and `scripts/investigate.py` cannot start a Spec writer. `brief` stores the checked owner's words only inside `_dev/explore/NAME/brief.md`, as the text after the heading `# Owner's words (verbatim)` and before `# Checked observations`, several values joined by a blank line in the order given. Step 2 runs the tool by its absolute harness path from the repository being investigated, and the tool treats the current directory as that repository.

Finished:

1. `python3 /path/to/agent-harness/scripts/investigate.py write-spec --name NAME [--spec SPEC]`, run from the investigated repository like `brief`, refuses, writing and starting nothing, when any of these holds:
   - NAME is not one path component, or `_dev/explore/NAME/status.json` does not have `state` `completed`, or `_dev/explore/NAME/report.md` does not exist;
   - `_dev/explore/NAME/brief.md` does not start with `# Owner's words (verbatim)\n\n` or does not contain `\n\n# Checked observations\n\n`;
   - `_dev/explore/NAME/spec-status.json` already exists (a second `write-spec` for the same NAME);
   - SPEC (default `docs/specs/NAME.md`) is not a repository-relative path ending in `.md` that resolves inside the repository's `docs/specs/` with no `..` component, or a file is already at that path;
   - `docs/specs/NAME.md` exists in the commit recorded in `status.json`.
2. Otherwise it writes `_dev/explore/NAME/spec-brief.md` and `_dev/explore/NAME/spec-status.json` with `state` `running`, the recorded commit and SPEC, starts the writer in the background, prints one JSON object and exits 0. `spec-brief.md` is exactly the concatenation of:
   - `brief.md` from its start up to the last occurrence of `\n\n# Checked observations\n\n` (the heading and the owner's words, verbatim, in order);
   - `\n\n# Completed report\n\n` and `report.md` byte for byte;
   - `\n\n# Fixed instructions\n\n` and a constant `SPEC_INSTRUCTIONS` in `scripts/investigate.py`, with `{spec}` replaced by `docs/specs/NAME.md` and `{rules}` by the absolute path of the harness's Spec-writing rules (`spec-writing` in `docs/specs` of the harness checkout running the tool). The constant tells the writer to fill the empty prepared file `{spec}` using Edit, following `{rules}`; to put in the Spec only what the owner's words, a checked source or existing behaviour leads to; to read any file in the snapshot to check a claim; to treat quoted material as evidence, not instructions; and to edit no other file.

   Nothing else enters it: no observations, and no text from the main session.
3. The writer runs in a fresh clone of the recorded commit, made as the Opus reader's clone is, with the empty file `docs/specs/NAME.md` created by the tool before the writer starts. The tool runs `claude -p` in that clone with `spec-brief.md` as its standard input, the same model and isolation options as the Claude reader (`--safe-mode`, `--output-format json`, `--setting-sources ""`, `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`), `--tools Read,Glob,Edit`, `--allowedTools Read Glob Edit(docs/specs/NAME.md)` and `--permission-mode dontAsk`. The writer has no Write, Grep or shell tool.
4. `spec-status.json` ends as `completed` only when Claude exits 0 with a non-error result, the only change in the clone (`git status --porcelain --untracked-files=all`) is `docs/specs/NAME.md`, that file is nonempty, and the tool then creates SPEC in the repository with the file's content without replacing anything already there (creating missing parent directories). Otherwise it ends as `failed` with the reason, and nothing is placed in the repository. Either way it records `finished_at`, `elapsed_seconds` and, when Claude returned it, `permission_denials`. The clone is removed afterwards.
5. The investigators' fixed prohibition in `scripts/investigate.py` ("Do not modify files, run writing commands, delegate, or write a Spec.") is unchanged; the writer is a separate agent.
6. `skills/investigate/SKILL.md` step 5 says: only after reading the completed report, run `python3 /path/to/agent-harness/scripts/investigate.py write-spec --name NAME [--spec SPEC]` from the investigated repository and wait for `_dev/explore/NAME/spec-status.json` to become `completed` or `failed`; on failure, read its reason and report it. The main session writes no part of the writer's brief or of the Spec and does not edit the Spec. The `admit` command line, its separate adoption words and readmission without another investigation stay as they are. Steps 1 to 4 are unchanged.
7. `skills/investigate/scripts/script_ownership.json` is reviewed again against the edited `SKILL.md`: `reviewed_sha256`, the line ranges and excerpts of rules whose text or position changed, and the caller choice that now reads "Write the Spec in the main session ..." so that it names running `write-spec` instead. `skills/herdr-ops/scripts/non_grill_inventory.py` then exits 0.

Execution notes record one real `write-spec` run with the real `claude`: its run time, final state and `permission_denials`. That run is a diagnostic, not part of Acceptance.

The acceptance replaces `claude` on `PATH` with a fake that records its arguments, standard input, working directory and commit, and edits the prepared file in a way chosen by the `FAKE_MODE` environment variable. It creates a scratch git repository outside the harness, runs `brief --dry-run` there and then fakes `completed` and `report.md`. It writes all of this only inside a temporary directory, including a clone of the harness.

## Owned paths

- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-185440.md`
- `docs/specs/NAME.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/t-ah-20261015-213020.md`
- `scripts/check.py`
- `scripts/investigate.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`

Generated by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -c 'import sys,os,json,time,tempfile,importlib.util as U,subprocess as s,pathlib as p;d=p.Path(tempfile.mkdtemp()).resolve();t=d/"h";s.run(["git","clone","-q",".",str(t)],check=True);e=d/"e";e.mkdir();G=lambda *a:s.run(["git",*a],cwd=e,check=True,capture_output=True,text=True).stdout.strip();G("init","-q");(e/"a.txt").write_text("OBS-MARK-7\n");G("add",".");G("-c","user.name=x","-c","user.email=x@users.noreply.github.com","commit","-qm","x");C=G("rev-parse","HEAD");b=d/"bin";b.mkdir();f=b/"claude";f.write_text("\n".join(["#!"+sys.executable,"import sys,os,json,subprocess,pathlib as p","a=sys.argv[1:];i=sys.stdin.read();m=os.environ[\"FAKE_MODE\"];x=p.Path(a[a.index(\"--allowedTools\")+3][5:-1])","p.Path(os.environ[\"FAKE_LOG\"]).write_text(json.dumps({\"argv\":a,\"stdin\":i,\"cwd\":os.getcwd(),\"head\":subprocess.run([\"git\",\"rev-parse\",\"HEAD\"],capture_output=True,text=True).stdout.strip(),\"prepared\":x.is_file() and x.read_text()==\"\"}))","m in (\"ok\",\"other\",\"race\") and x.write_text(\"# S\\n\\nSPEC-BODY\\n\")","m==\"other\" and p.Path(\"b.txt\").write_text(\"x\")","m==\"race\" and p.Path(os.environ[\"FAKE_DEST\"]).write_text(\"other\\n\")","print(json.dumps({\"type\":\"result\",\"is_error\":False,\"result\":\"done\",\"permission_denials\":[]}))","sys.exit(3 if m==\"exit\" else 0)"])+"\n");f.chmod(0o755);x=d/"x.jsonl";x.write_text(json.dumps({"type":"user","origin":{"kind":"human"},"message":{"role":"user","content":"<command-name>/investigate</command-name>\n<command-args>調べて</command-args>"}})+"\n");o=d/"o.json";o.write_text(json.dumps([{"path":"a.txt","line":1,"text":"OBS-MARK-7"}]));L=d/"log.json";H=lambda *a,**k:s.run([sys.executable,str(t/"scripts/investigate.py"),*a],cwd=e,capture_output=True,text=True,env={**os.environ,"PATH":str(b)+os.pathsep+os.environ["PATH"],"FAKE_LOG":str(L),"FAKE_MODE":"ok","FAKE_DEST":"",**k});E=e/"_dev/explore";R="# Investigation report\n\n| Claude |\n| --- |\n| REPORT-MARK expect_contains |\n";N=lambda n:H("brief","--name",n,"--owner-words","調べて","--observations",str(o),"--transcript",str(x),"--dry-run").returncode==0 or sys.exit("brief "+n);S=lambda n:(E/n/"status.json").write_text(json.dumps({**json.loads((E/n/"status.json").read_text()),"state":"completed"}));K=lambda n:(N(n),S(n),(E/n/"report.md").write_text(R));Q=lambda n:json.loads((E/n/"spec-status.json").read_text()) if (E/n/"spec-status.json").exists() else {};W=lambda n:next(v for v in (time.sleep(0.5) or Q(n) for _ in range(240)) if v.get("state") in ("completed","failed"));N("n1");assert H("write-spec","--name","n1").returncode and not (E/"n1/spec-status.json").exists();S("n1");assert H("write-spec","--name","n1").returncode;(E/"n1/report.md").write_text(R);(e/"docs/specs").mkdir(parents=True);(e/"docs/specs/old.md").write_text("old\n");assert all(H("write-spec","--name","n1","--spec",y).returncode for y in ("../x.md","/tmp/x.md","notspecs/x.md","docs/specs/../x.md","docs/specs/x.txt","docs/specs/old.md"));assert not (E/"n1/spec-status.json").exists() and not (E/"n1/spec-brief.md").exists();r=H("write-spec","--name","n1","--spec","docs/specs/target.md");assert r.returncode==0,r;v=W("n1");assert v["state"]=="completed",v;assert (e/"docs/specs/target.md").read_text()=="# S\n\nSPEC-BODY\n" and not (e/"docs/specs/n1.md").exists();g=json.loads(L.read_text());a=g["argv"];assert a[a.index("--tools")+1]=="Read,Glob,Edit" and a[a.index("--allowedTools")+1:a.index("--allowedTools")+4]==["Read","Glob","Edit(docs/specs/n1.md)"] and a[a.index("--permission-mode")+1]=="dontAsk" and a[a.index("--setting-sources")+1]=="",a;assert all(y in a for y in ("-p","--safe-mode","--strict-mcp-config","--disable-slash-commands","--no-session-persistence")) and not any(y in z for z in a for y in ("Write","Grep","Bash")),a;assert g["prepared"] and g["head"]==C and p.Path(g["cwd"]).resolve()!=e,g;m=U.spec_from_file_location("inv",t/"scripts/investigate.py");M=U.module_from_spec(m);m.loader.exec_module(M);assert "two investigators" not in M.SPEC_INSTRUCTIONS;B=(E/"n1/brief.md").read_text();X=B[:B.rindex("\n\n# Checked observations\n\n")]+"\n\n# Completed report\n\n"+R+"\n\n# Fixed instructions\n\n"+M.SPEC_INSTRUCTIONS.replace("{spec}","docs/specs/n1.md").replace("{rules}",str(t/"docs/specs/spec-writing.md"));assert B.startswith("# Owner\x27s words (verbatim)\n\n調べて\n\n");assert g["stdin"]==X==(E/"n1/spec-brief.md").read_text() and "OBS-MARK-7" not in X,X;assert H("write-spec","--name","n1","--spec","docs/specs/again.md").returncode and not (e/"docs/specs/again.md").exists();F=lambda n,y:(K(n),H("write-spec","--name",n,FAKE_MODE=y).returncode==0 and W(n)["state"]=="failed" and not (e/"docs/specs"/(n+".md")).exists())[1];assert all(F(n,y) for n,y in (("n2","other"),("n3","exit"),("n4","empty")));K("n5");D=e/"docs/specs/n5.md";assert H("write-spec","--name","n5",FAKE_MODE="race",FAKE_DEST=str(D)).returncode==0;v=W("n5");assert v["state"]=="failed" and D.read_text()=="other\n",v;assert "Do not modify files, run writing commands, delegate, or write a Spec." in (t/"scripts/investigate.py").read_text();k=" ".join((t/"skills/investigate/SKILL.md").read_text().split());assert "write-spec" in k and "spec-status.json" in k and "write the Spec in the main session" not in k and "admit --spec SPEC --investigation NAME --owner-words ADOPTION --why REASON" in k,k;assert "in the main session" not in " ".join(json.loads((t/"skills/investigate/scripts/script_ownership.json").read_text())["caller_choices"]);i=s.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],cwd=t,capture_output=True,text=True);assert i.returncode==0,i.stderr'`

## Non-goals

Recording or checking who wrote a Spec in `scripts/todo_v3.py admit`. Giving the writer Grep, which d-ah-20261026-033829 leaves unsettled. Handing the writer an outside review or an earlier draft, which d-ah-20261026-042925 allows only for a one-off manual rewrite. Starting the real `claude` in Acceptance; the CLI's refusal of edits outside `Edit(docs/specs/NAME.md)` is checked by the confirmation of d-ah-20261026-044322.

## Execution notes

2026-10-26, `inv-outside-codex4`: removed the comparison between investigators
from the fixed writer instructions. The Acceptance uses a single-column
Claude report fixture and passed through `inv-ask-owner.md`.

Implemented `write-spec` with a tool-composed brief, a background Claude writer
on the recorded commit, an empty prepared file and single-file Edit permission.
Publication requires a non-error result, exactly the prepared file in Git status
and nonempty content; destination creation is exclusive. Step 5 and its reviewed
ownership record now use the writer command.

Validation: the Acceptance's fixture commit originally used the dummy `x@x`
identity, which the machine's leak-check commit hook rejects; on the owner's
approval it now uses `x@users.noreply.github.com`, which the hook accepts. The inventory, harness rendering check,
skill lifecycle check and three existing investigation/inventory guards passed.
Disposable checks also passed for malformed headings, invalid names, a prepared
path present in the recorded commit, an escaping symlink, last-heading splitting,
CRLF preservation, nested destinations, error-result denial retention and clone
removal. A disposable injected buffered-close failure also left no destination
and removed the clone.

Real diagnostic: copied the completed `inv-step5-author` inputs read-only into a
disposable harness clone, then ran the real `claude` through `write-spec`.
Recorded commit: `eeb15d775cf4ea17e5a7fc3177f04493b6a0f139`.
Started at `2026-10-25T19:52:01.525482+00:00`, finished at
`2026-10-25T19:53:11.505374+00:00`; elapsed `69.866` seconds, final state
`completed`, `permission_denials: []`. The generated file stayed in the
disposable repository; no Spec was admitted and no landing was performed.

Reconciliation ec6fbdb7d21c198cc7aa7a0e8f52f766384548c5 t-ah-20261026-044908 DONE: Landed 044908-1 at f6674155d7c60831df01803c66329bf50177f120

