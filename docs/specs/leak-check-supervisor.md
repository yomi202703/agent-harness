## Scope

On 2026-11-05 the owner proposed adopting three GitHub Actions workflows:
「GitHub Actions / CI 自動テスト・品質検証 GitHub Actions / Security セキュリティ検査 GitHub Actions / Merge check マージ前の検証を採用しようか.」
The session said that CI and Merge check are mostly covered by
`docs/specs/cross-platform-mac-linux.md`, and that Security is in no Spec.
The owner then said about Security:
「securityに関してはactionというよりもleakcheckの拡張かもしれないわ.加えてleakcheckもsupervisorにしたいまとめて1つのtodoに残しておいて」

The intent, in two parts kept in one row:

- Security checks are an extension of leak-check (`skills/leak-check/`),
  which already scans staged content and pushes, rather than a GitHub
  Actions workflow.
- leak-check is run by the Supervisor of `docs/specs/agent-supervisor2.md`
  rather than only by hooks and by hand.

Files the change is expected to touch:

- `skills/leak-check/leak_scan.py`
- `skills/leak-check/SKILL.md`
- `docs/specs/agent-supervisor2.md`

Open questions, not settled: which security checks are added (for example
dependency or code scanning) and on what; what "leakcheck も supervisor に"
means in behaviour (a resident watcher that scans, or the Supervisor
delivering leak-check results); and how it relates to the leak gate before
push and the publication scan.

Finished behaviour: not settled yet. This row is a note to settle later.
The Acceptance stays the placeholder until the owner settles the approach.

## Owned paths

- `docs/failures/f-ah-20261031-021032.md`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/commit-auto.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/leak-scan-no-writes.json`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/session-claim-unchecked.md`
- `skills/leak-check/SKILL.md`
- `skills/leak-check/leak_scan.py`
- `skills/leak-check/leak_scan.sh`
- `skills/leak-check/tests/EVIDENCE.jsonl`
- `skills/leak-check/tests/test_guards.py`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261105-154437`

## Source text

# leak-check carries the security checks and runs under the Supervisor

## Scope

On 2026-11-05 the owner proposed adopting three GitHub Actions workflows:
「GitHub Actions / CI 自動テスト・品質検証 GitHub Actions / Security セキュリティ検査 GitHub Actions / Merge check マージ前の検証を採用しようか.」
The session said that CI and Merge check are mostly covered by
`docs/specs/cross-platform-mac-linux.md`, and that Security is in no Spec.
The owner then said about Security:
「securityに関してはactionというよりもleakcheckの拡張かもしれないわ.加えてleakcheckもsupervisorにしたいまとめて1つのtodoに残しておいて」

The intent, in two parts kept in one row:

- Security checks are an extension of leak-check (`skills/leak-check/`),
  which already scans staged content and pushes, rather than a GitHub
  Actions workflow.
- leak-check is run by the Supervisor of `docs/specs/agent-supervisor2.md`
  rather than only by hooks and by hand.

Files the change is expected to touch:

- `skills/leak-check/leak_scan.py`
- `skills/leak-check/SKILL.md`
- `docs/specs/agent-supervisor2.md`

Open questions, not settled: which security checks are added (for example
dependency or code scanning) and on what; what "leakcheck も supervisor に"
means in behaviour (a resident watcher that scans, or the Supervisor
delivering leak-check results); and how it relates to the leak gate before
push and the publication scan.

Finished behaviour: not settled yet. This row is a note to settle later.
The Acceptance stays the placeholder until the owner settles the approach.

## Owned paths

- `skills/leak-check/leak_scan.py`
- `skills/leak-check/SKILL.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/leak-check-supervisor.md`
