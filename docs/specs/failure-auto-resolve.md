# Main agents work each record-only failure through to a resolution

## Scope

### The owner's words (verbatim)

- 2026-10-29: 「並行して考えたいことがある。failureについてだ。これを自動的に改善する仕組みを導入したい。現時点では、ただ記録するだけとなっている。で私が明示的に連絡しないとmainはそれを見ようとしない。ということで、failureにstatusを設けるのが良いと持っている。つまりただの記録であるのか、それともスクリプトで強制され２度と起こらないものなのかを確認する設計かだ。後者については問題ない。前者だが,それをrepoのmainのagentに自動的に存在していると送られ、再現するかの確認→原因分析→テストケース作成→テスト実行（失敗）→修正→テスト実行（成功）という一連のe2eを自動的に行うように設計してほしい。それが成功したら記録を自動的に、解決したとして残されるようにしたい。扱うのはmainにいるagentのみでlaneにはその通知はされないようにする。」
- 2026-10-29: 「失敗の記録に原因や直し方を書くことは禁じられています→もちろん書かない。これは書くのではなく、mainがやるべきworkflowだ。」
- 2026-10-29: 「なるほど.加えて再現しないのは何か条件があるということか、それがわからない場合はそのfailureは閉じない方が良いだろうね。でそれについては人間側にエスカレーションされる方が理想だろう。もしくは別の、たとえばネット環境を確認したり別のmetadataと紐づけるみたいなのも考えられるがそこまでいくと冗長だ。」
- 2026-10-29: 「まるにはtodoに残しておいて」

### Now

- Failure records are `docs/failures/*.md`, filed by `scripts/new_decision.py
  failure` and checked by `scripts/check_failure_records.py`. A record holds
  premise, source, broke, decision and provenance; cause and fix fields are
  refused. Records are append-only.
- Nothing tells a main session that a record exists. Review starts only on the
  owner's word (`harness/global/reference/governance-failures.md`).
- Investigation `failures-json` (2026-10-29) is defining a structured JSON
  record with a status that separates a record-only failure from one a script
  enforces.

### Finished

1. A record-only failure is sent automatically to the agents on `main` of its
   repository. Lane sessions are not told.
2. A main agent that receives it runs, in order: check that it reproduces,
   analyse the cause, write a test case, run it and see it fail, fix, run it
   and see it pass.
3. When that sequence succeeds, the failure is recorded as resolved
   automatically. The cause and the fix are not written into the failure
   record.
4. A failure that does not reproduce and whose condition is not known stays
   open and is escalated to the owner. Network checks and links to other
   metadata are not added.

Create `tests/test_failure_auto_resolve.py`.

## Owned paths

- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-015947.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/human-input.jsonl`
- `docs/specs/guard-removal.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/t-ah-20261015-132553.md`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/git-hooks/pre-commit`
- `scripts/governance_docs.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/todo_v3.py`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `tests/test_failure_auto_resolve.py`

Derived by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -m pytest -q tests/test_failure_auto_resolve.py`
