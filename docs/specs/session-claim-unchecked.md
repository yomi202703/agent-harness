# Sessions state facts they have not checked

## Scope

On 2026-11-05 the owner read 30 failure records in which a session told the
owner, or wrote into a brief, plan or answer, a fact about the tree, its tools,
decisions or external products that turned out wrong while the tools behaved as
built. The owner said: 「まあ確認しない、はtodoに残しておいて。このfailureはtodoと紐づけておいて。これは今後ちゃんと考える必要がある。」
Before that the owner said, of claims checked with a search that missed:
「grepならもう仕方ない気がするんだよな.」

The question left open is whether such statements are checked by a command
(each claim carries a `path:line` or a command re-run at HEAD before it is
shown) or stay a policy line in the always-loaded layer.

By each record's `source` field, as the session read it on 2026-11-05:

- A command was run but covered too little (5): `docs/failures/f-ah-20261023-045002.md`,
  `docs/failures/f-ah-20261021-162335.md`, `docs/failures/f-ah-20261024-015334.md`, `docs/failures/f-ah-20261026-135105.md`,
  `docs/failures/f-ah-20261020-152026.md`.
- No command was run; the session spoke from memory, earlier-loaded text or an
  assumed tool behaviour (19): `docs/failures/f-ah-20261021-150809.md`, `docs/failures/f-ah-20261021-163826.md`,
  `docs/failures/f-ah-20261023-012151.md`, `docs/failures/f-ah-20261023-020450.md`, `docs/failures/f-ah-20261028-213359.md`,
  `docs/failures/f-ah-20261023-012150.md`, `docs/failures/f-ah-20261023-010012.md`, `docs/failures/f-ah-20261023-012152.md`,
  `docs/failures/f-ah-20261026-032010.md`, `docs/failures/f-ah-20261023-020448.md`, `docs/failures/f-ah-20261023-035125.md`,
  `docs/failures/f-ah-20261006-212550.md`, `docs/failures/f-ah-20261023-024351.md`, `docs/failures/f-ah-20261026-140945.md`,
  `docs/failures/f-ah-20261028-194516.md`, `docs/failures/f-ah-20261030-040950.md`, `docs/failures/f-ah-20261102-123436.md`,
  `docs/failures/f-ah-20261103-231805.md`, `docs/failures/f-ah-20261030-192720.md`.
- A worker's report was passed on unchecked (2): `docs/failures/f-ah-20261021-184124.md`,
  `docs/failures/f-ah-20261021-184453.md`.
- Grouped here but of another kind (4): `docs/failures/f-ah-20261103-210050.md`,
  `docs/failures/f-ah-20261020-184343.md`, `docs/failures/f-ah-20261009-144252.md`, `docs/failures/f-ah-20261024-032428.md`.

`docs/failures/f-ah-20261104-200327.md` (an /investigate name the session said was free) is of
the second kind and belongs with them.

Finished behaviour: not settled yet. This row is a note to think about later.
The Acceptance stays the placeholder until the owner settles the approach.

## Owned paths

- `docs/failures/f-ah-20261006-212550.md`
- `docs/failures/f-ah-20261009-144252.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-150809.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261021-163826.md`
- `docs/failures/f-ah-20261021-184124.md`
- `docs/failures/f-ah-20261021-184453.md`
- `docs/failures/f-ah-20261023-010012.md`
- `docs/failures/f-ah-20261023-012150.md`
- `docs/failures/f-ah-20261023-012151.md`
- `docs/failures/f-ah-20261023-012152.md`
- `docs/failures/f-ah-20261023-020448.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-024351.md`
- `docs/failures/f-ah-20261023-035125.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261024-015334.md`
- `docs/failures/f-ah-20261024-032428.md`
- `docs/failures/f-ah-20261026-032010.md`
- `docs/failures/f-ah-20261026-135105.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261028-194516.md`
- `docs/failures/f-ah-20261028-213359.md`
- `docs/failures/f-ah-20261030-040950.md`
- `docs/failures/f-ah-20261030-192720.md`
- `docs/failures/f-ah-20261102-123436.md`
- `docs/failures/f-ah-20261103-210050.md`
- `docs/failures/f-ah-20261103-231805.md`
- `docs/failures/f-ah-20261104-200327.md`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/todo-drop.md`
- `tests/EVIDENCE.jsonl`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261105-120618`
