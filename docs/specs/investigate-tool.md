# A tool that briefs, runs and checks pre-Spec investigations

## Scope

The owner said: 「1裏で問題なさそうだ. 2会社？ 3seats使わない 4毎回必須 5作る」 and 「A」, answering how pre-Spec investigations run. The rules are d-ah-20261020-125722 and d-ah-20261020-130139.

Finished: create `scripts/investigate.py` with two commands.

1. `python3 scripts/investigate.py brief --name NAME --owner-words TEXT [--owner-words TEXT ...] --observations FILE [--dry-run]`
   - `FILE` is a JSON list. Each item is either `{"path","line","text"}` (the text occurs in that line of that repository file) or `{"argv":[...],"expect_contains":"..."}` (running argv, without a shell, prints that text). Any other key, or an item whose source does not check, refuses the whole brief before anything is written or run.
   - It writes `_dev/explore/NAME/brief.md`. The brief holds only the owner's words verbatim, the checked observations, the five fixed questions of d-ah-20261020-125722 (how it behaves now; what decides that; what depends on it; what constrains a change; counts), the fixed prohibitions, and the answer format below. The fixed questions use the words now, decide, depend, constrain and count.
   - Without `--dry-run` it runs two read-only headless investigators on that brief at the same time, in the repository: Claude through `claude -p` with file reading and search tools only, and codex through the read-only route of `skills/codex-ops/scripts/client.py`. Each answer is saved under `_dev/explore/NAME/`, every claim is re-checked as in `verify`, and `_dev/explore/NAME/report.md` shows each question's claims from both, each marked verified, refuted or unverified, with the claims only one investigator made listed as disagreements, and both `looked_at` lists.
2. `python3 scripts/investigate.py verify --answer FILE` prints one JSON object whose `claims` give, for each claim in order, its `status`: `verified` when its source `{"path","line","text"}` holds, `refuted` when it does not, `unverified` when it has no source. Commands in an investigator's answer are never run.

Answer format: `{"answers":[{"question":N,"claims":[{"statement":"...","source":{"path","line","text"} or null}]}],"looked_at":["..."]}`.

Execution notes record one real run without `--dry-run`, with its run time.

The acceptance writes `o.json`, `a.json` and `_dev/explore/zz/brief.md` only inside a temporary clone.

Do not add kept tests.

## Owned paths

- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-013019.md`
- `docs/failures/f-ah-20261005-013020.md`
- `docs/specs/t-ah-20261015-182517.md`
- `scripts/investigate.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/flags.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s,pathlib as p;t=p.Path(tempfile.mkdtemp())/"r";s.run(["git","clone","-q",".",str(t)],check=True);T=lambda *a:s.run([sys.executable,"scripts/investigate.py",*a],cwd=t,capture_output=True,text=True);o=(t.parent/"o.json");w=lambda x:o.write_text(json.dumps(x));line=(t/"README.md").read_text().splitlines()[0];w([{"path":"README.md","line":1,"text":line}]);B=["brief","--name","zz","--owner-words","調べて","--observations",str(o),"--dry-run"];r=T(*B);assert r.returncode==0,r;b=(t/"_dev/explore/zz/brief.md").read_text();assert "調べて" in b and line in b,b;assert all(k in b for k in ("now","decide","depend","constrain","count")),b;w([{"path":"README.md","line":1,"text":"no such text zz"}]);assert T(*B).returncode;w([{"path":"README.md","line":1,"text":line,"hypothesis":"x"}]);assert T(*B).returncode;a=(t.parent/"a.json");a.write_text(json.dumps({"answers":[{"question":1,"claims":[{"statement":"s","source":{"path":"README.md","line":1,"text":line}},{"statement":"f","source":{"path":"README.md","line":1,"text":"no such text zz"}},{"statement":"u","source":None}]}],"looked_at":["README.md"]}));v=T("verify","--answer",str(a));assert v.returncode==0,v;st=[c["status"] for c in json.loads(v.stdout)["claims"]];assert st==["verified","refuted","unverified"],st'`

## Non-goals

Writing the Spec from the report; changing herdr-ops; using seats.

## Execution notes

## Source text

「1裏で問題なさそうだ. 2会社？ 3seats使わない 4毎回必須 5作る」
「A」
