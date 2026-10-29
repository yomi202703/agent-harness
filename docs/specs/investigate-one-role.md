# One investigator role that investigates, writes the Spec and asks the owner

## Scope

### The owner's words (verbatim, 2026-10-28)

- 「役割が変わること自体がおかしいんだよな。specをeditする、は機能として同じでかつプログラムがspecをwriteするなら結局役割は同じであるはず。　全部同じ+そのあとはuserの発言を加えていく、だけにするべきでは？」
- 「調査役は仕様を書く、仕様を磨くために質問をする。　調査と書く役で分ける必要はない。1つでいい。」
- 「でも1人だけど、今の仕様だとやるべきはbranch上で使い捨てを繰り返す、ことだよね？」
- 「私が言いたいのは一人ではなく,１役の何人もにするべきだということです」
- 「あなたがspecを書いてくださいその後 /chatgpt-app」

The last sentence asks for two one-time acts: the main session writes this Spec, then sends it to ChatGPT for review. Neither act becomes a rule of the investigation workflow. Both are limited to this Spec, and d-ah-20261021-161654 still applies to every other Spec.

"Many in one role" is implemented as instances that run one after another on the investigation's branch. This follows the owner's question about repeating disposable runs on a branch. No two rounds of one investigation run at the same time.

### Now

`scripts/investigate.py` runs two different roles one after the other:

- `brief` starts a reader (`_run`). The reader has Read, Glob, WebSearch and WebFetch. `PROHIBITIONS` tells it "Do not modify files, run writing commands, delegate, or write a Spec." It returns claims for the five fixed `QUESTIONS` and `owner_questions`.
- `answer` only stores the owner's words in `owner-answers.md`. It is refused when the round has no questions, and it starts nothing.
- `write-spec` starts a second role (`_run-spec`) on the completed report and the answers. That role has Read, Glob and `Edit(docs/specs/NAME.md)`, and no web tools. It fills a file that the tool creates empty; investigation `herdr-ops-md1` produced its Spec this way.

So the owner's answers never reach anyone who can investigate again. One investigation therefore cannot follow an answer that asks for more investigation (docs/failures/f-ah-20261028-222449.md). This split comes from d-ah-20261026-033829 and d-ah-20261026-044322. d-ah-20261026-042925 handed an outside review to that second role.

### Finished

1. **One role.** Every run of an investigation is a fresh, disposable instance of one role. The instance investigates, writes the Spec at `docs/specs/NAME.md` and asks the owner the questions the Spec needs answered. It is not a separate reader and writer. Each instance gets:
   - the same tools: `--tools Read,Glob,WebSearch,WebFetch,Edit`, with `--allowedTools Read Glob WebSearch WebFetch Edit(docs/specs/NAME.md)`;
   - the same options as the reader has now, including `--permission-mode dontAsk`, `--no-session-persistence` and `--json-schema` with `SCHEMA`;
   - the same fixed brief template.

   `write-spec` and `_run-spec` are removed, and so are `SPEC_INSTRUCTIONS` and the reader-only sentence "Do not modify files, run writing commands, delegate, or write a Spec." In its place, `PROHIBITIONS` says:
   - write and refine the Spec only by editing the prepared file `docs/specs/NAME.md`, following the Spec-writing rules at the harness's `docs/specs/spec-writing.md` (absolute path);
   - put in the Spec only what the owner's words, a checked source or existing behaviour leads to;
   - modify no other file, run no writing command and delegate nothing;
   - put in `owner_questions` the questions that would make the Spec better and that only the owner can answer.

   `SCHEMA`, the answer format, the five fixed `QUESTIONS` and the claim checks keep their present shape. `verify --answer FILE` still checks one answer file against the snapshot it is run from.

2. **Rounds.** An investigation is a sequence of rounds, numbered from 1. Round 1 starts with `brief`. Every later round starts with `answer`. Both commands start the same `_run`. They differ only in the owner's words they carry. Each round does the following, in this order:
   - **Snapshot.** It makes a snapshot commit whose parent is the investigated repository's HEAD at that moment. The commit holds HEAD's tree plus `visible_files`. When the repository has a published Spec (item 4), the snapshot also holds that file at `docs/specs/NAME.md`, byte for byte, whether or not `visible_files` lists it. HEAD may differ from round to round; each round sees the repository as it is when the round starts.
   - **Ref.** It moves `refs/heads/investigate/NAME` to that commit, by compare-and-swap from the commit the previous round recorded. Round 1 creates the ref. The ref names only the latest round's snapshot, and a move that is not a fast-forward is intended. The round is refused when the ref is not at the recorded commit.
   - **Instance.** It clones the snapshot into a temporary directory under `_dev/explore/NAME/`. When the clone has no `docs/specs/NAME.md`, the tool creates that file empty, which is the case whenever no Spec has been published yet. It then runs one instance in the clone. The temporary directory is removed when the round ends.
3. **Round outcome.** The round is `completed` only when all of these hold:
   - the instance exited 0 and returned an answer that `verify` accepts;
   - `git status --porcelain --untracked-files=all` in the clone shows no path other than `docs/specs/NAME.md`;
   - the clone's `docs/specs/NAME.md` is a regular, non-empty file;
   - the repository's `docs/specs/NAME.md` still matches the expected state (item 4) immediately before publication.

   A completed round publishes the clone's file to the repository's `docs/specs/NAME.md` by write-then-rename. Otherwise the round is `failed`, the repository's `docs/specs/NAME.md` is left as it was, and `status.json` names the failed condition.
4. **Published Spec.** `status.json` keeps `spec_sha256`: the SHA-256 of the last Spec a round published. A failed round leaves it unchanged. Until a round publishes, the field is absent. The expected state of the repository's `docs/specs/NAME.md` is:
   - the file is absent, while `spec_sha256` is absent;
   - the file's SHA-256 equals `spec_sha256`, once it is present.

   `answer` checks this when it starts, and a round checks it again just before it publishes.
5. **The brief.** Every round's brief has the same template. The main session supplies no text in it beyond the owner's words. The template has these sections:
   - `# Owner's words (verbatim)`. It holds only verified owner words: every round's words, in round order, each under `## Round N`.
   - `# Questions the investigators asked`. It holds every earlier round's `owner_questions` verbatim, each under `## Round N`, so a numbered answer can be read. A round that failed before returning a valid answer shows `(no questions: round N failed)`, and a round with no questions shows `(none)`.
   - `# Checked observations`. It holds round 1's observations, verbatim, as checked when `brief` ran.
   - The fixed questions, the fixed prohibitions and the answer format, as now.
6. **Files.** `_dev/explore/NAME/` holds:
   - `owner-words.md`, which holds the `# Owner's words (verbatim)` section of the latest brief. It holds owner words only.
   - `status.json`, which describes the latest round. Its fields are `state` (`running`, `completed`, `failed` or `dry-run`), `round`, `commit`, `spec` (`docs/specs/NAME.md`), `owner_questions` (the latest round's count, 0 for a failed round), `spec_sha256` (item 4), and the existing timing and failure fields.
   - `round-N/`, one directory per round. It holds that round's `brief.md`, `claude.json`, `report.md` and `runner.log`.

   `visible_files` takes an investigation's owner words from `owner-words.md` when that file exists. When it does not, `visible_files` falls back to reading `brief.md` and `owner-answers.md` as it does now, so earlier investigations still show their words.
7. **`brief`** keeps its arguments and its present refusals. No command takes `--spec`. `brief` is also refused, writing nothing, when `docs/specs/NAME.md` exists in the repository or in HEAD. `--dry-run` writes round 1's files and starts nothing, as now. A dry-run investigation is not continued; a real run uses a fresh NAME.
8. **`answer --name NAME --owner-words TEXT [--owner-words TEXT ...] --transcript PATH`** starts the next round. It checks owner words with `check_owner_words`, unchanged: each TEXT must be one human `/investigate` command's verbatim arguments in PATH. It is refused, writing and starting nothing, in any of these cases:
   - NAME has no `status.json`, or its `status.json` has no `round`. That covers investigations made before this change.
   - The latest round is `running` or `dry-run`.
   - The repository's `docs/specs/NAME.md` is not in the expected state (item 4).
   - Any TEXT fails `check_owner_words`.

   It is accepted whether the latest round asked questions or not, and whether it `completed` or `failed`. A round left `running` by a dead process stays refused, as a running investigation is now.
9. `scripts/todo_v3.py admit --investigation NAME` keeps its present gate: `status.json` must have `state` `completed`. Unanswered questions do not block admission, because adopting the Spec is the owner's separate act.
10. `skills/investigate/SKILL.md` describes the rounds:
    - After a round completes, read that round's `report.md` and the Spec in full.
    - When the round has questions, show its `Questions for the owner` section unchanged.
    - The owner's next `/investigate` about NAME's Spec is passed verbatim with `answer`, which starts the next round.
    - The main session writes no part of any brief and does not edit the Spec.
    - Admission needs the owner's separate adoption words.

    `write-spec` is no longer mentioned. `skills/investigate/scripts/script_ownership.json` is reviewed again against the new SKILL.md and `scripts/investigate.py`, so that `skills/herdr-ops/scripts/non_grill_inventory.py` passes. That review updates `reviewed_sha256`, every `caller_choices` entry, and each remaining rule's `lines`, `excerpt` and `code_sites` anchors. Today two anchors are `write-spec` refusal messages ("a Spec writer requires a completed investigation and report.md" and "answer the questions for the owner before starting a Spec writer"), and one caller choice names `write-spec`.
11. Create `tests/test_investigate_rounds.py`. It uses a scratch Git repository and a fake `claude` first on `PATH`. The fake logs its argv and stdin, edits files in its working directory and prints a result envelope. Its tests cover:
    - **Round 1.** `brief` runs the fake once with the tool arguments of item 1. It publishes the Spec the fake wrote, and records `round` 1, `owner_questions` and `spec_sha256`.
    - **Later rounds.** Round 2 runs a fresh fake in a clone holding the published draft. Its brief holds both rounds' owner words under `# Owner's words (verbatim)`, and round 1's questions under `# Questions the investigators asked`. Round 3's brief holds all three rounds' words and both earlier rounds' questions. `owner-words.md` holds no question text.
    - **Failures.** Each of these fails the round and leaves the repository's Spec and `spec_sha256` unchanged: a fake that also writes another file, one that leaves the Spec empty, one that exits non-zero, one that returns an invalid answer, and a repository Spec changed while the round runs.
    - **After a failure.** After a failed round 1, the next round starts with an empty prepared Spec, and its brief shows `(no questions: round 1 failed)`. After a failed round 2, round 3's clone holds round 1's published Spec.
    - **Answer.** `answer` is accepted after a round with no questions. It is refused, with nothing written:
      - for words that are not a human `/investigate` command's arguments;
      - while a round is running;
      - when the repository's Spec was changed after publication;
      - when the ref was moved;
      - on a `status.json` without `round`.
    - **Brief.** `brief` is refused when `docs/specs/NAME.md` already exists.
    - **Removed command.** `write-spec` is not an accepted mode.
    - **Earlier investigations.** An investigation directory in the earlier `brief.md` and `owner-answers.md` shape still appears under `_dev/owner-words/` in a new snapshot.
    - **Tree checks.** On the repository itself, `python3 skills/herdr-ops/scripts/non_grill_inventory.py` and `python3 scripts/skillctl.py validate --all` exit 0, and neither `scripts/investigate.py` nor `skills/investigate/SKILL.md` contains `write-spec`, `_run-spec` or `SPEC_INSTRUCTIONS`.

This Spec supersedes the reader and writer split of d-ah-20261026-033829 and d-ah-20261026-044322, and the second-role hand-off of d-ah-20261026-042925. It keeps d-ah-20261020-133142, under which owner words are only a human `/investigate` command's verbatim arguments. It also keeps d-ah-20261021-161654, under which the investigation, not the main session, writes the Spec. This Spec itself is the exception stated above.

## Owned paths

- `README.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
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
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-150752.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-033905.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261028-222449.md`
- `docs/human-input.jsonl`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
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
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/global/reference/HARNESS.md`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks/pre-commit`
- `scripts/harnessctl.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/deadcode/scripts/deadcode.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_harness_guards.py`
- `tests/test_investigate_rounds.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_skillctl.py`

## Acceptance

`python3 -m pytest -q -p no:cacheprovider tests/test_investigate_rounds.py tests/test_failure_guards.py`

## Non-goals

- Converting investigations already on disk to the round layout, or continuing them. `herdr-ops-md1` and earlier investigations keep their files.
- Recovering a round left `running` by a dead process.
- Running two rounds of one investigation at the same time.
- Checking the Spec's digest at admission.
- Changing the five fixed questions, the claim schema, the source check, `check_owner_words` or the observation rules.
- Removing old `investigate/NAME` refs.

## Execution notes

Reconciliation 17d58365b41b3b7b92dc5e1e018e6a2cebbb63df t-ah-20261029-010701 DONE: Landed 010701-1 at 41a9dd05daf1591dbbb4e4f3eaf98f42fe526ab0

