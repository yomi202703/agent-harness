# A replacing row closes the row it replaces when it is done

## Scope

The owner said (round 1, verbatim):

> row-replacement Spec に「この行を置き換える」と書いた行が land したら、置き換えられた行は controller
>   が自動で閉じる。閉じた理由には、置き換えると言った私の言葉を残す。置き換える側が land するまで、古い行は lane に出さない。

The owner answered in round 2 (verbatim):

> row-replacement 1 置き換えられた行を閉じるのは、置き換える側の行が done になったときだけにする。CONTINUE
>   を残すかどうかは別の行（t-ah-20261106-185058）で決める。2 置き換える側の行が land しないまま drop
>   されたら、古い行を黙って止めたままにしない。controller が私に一度だけ、古い行も drop するか元に戻すかを質問する。3 今ある
>   2 本（cross-platform-mac-linux と agent-whoami）に ## Replaces を足す。agent-whoami
>   の「一本化」は置き換えと同じ意味に数える。書き足しはこの仕事の中でやる。4 この仕事が入った時点で、置き換える側がすでに
>   done になっている行も、同じ理由の書き方で閉じる。手で drop する道には頼らない。5
>   置き換えられた行に依存している行は、CONSOLIDATE と同じように置き換える側の行に付け替える。

The owner answered in round 3 (verbatim):

> row-replacement 1 条件で分ける。置き換える側の行が REMAINDER や CONSOLIDATE で drop
>   されたときは、置き換える役目を残りの行やまとめた先の行に引き継ぎ、その行が done
>   になったら古い行を閉じる。私への質問は出さない。質問を出すのは、置き換える側の行が land せずにただ drop
>   されたときだけにする。main session に送るものは最小にしたいから。2 私の答えは controller
>   が自分で実行する。答えの言葉は「drop」か「戻す」の 2 つに決め、controller はその言葉を見て古い行を drop
>   するか元に戻す。それ以外の言葉なら何もせず、一度だけ聞き直す。session は通さない。3
>   古い行の「次の仕事」として渡された行は、その欄を消して普通の行にし、依存先を置き換える側の行に付け替える（今の Spec
>   のとおり）。どこから来たかは Execution note に残す。

The owner answered in round 4 (verbatim):

> row-replacement 1 CONTINUE は消す予定なので、CONTINUE のあとの drop
>   は考えなくてよい。置き換えが完成しないまま終わったら聞く、で統一する。2 聞き直しにも drop
>   か戻す以外で答えたら、古い行は普通の行に戻す。3 置き換える行が古い行にまとめられたら、古い行は何も聞かずに普通の行に戻す。

Round 2 replaces round 1's "when it lands" with "when it is done". Whether
`CONTINUE` stays is decided by row `t-ah-20261106-185058`
(`docs/specs/continue-outcome.md`), not here. Round 3 passes the replacement
on through REMAINDER and CONSOLIDATE and has the controller act on the answer
words `drop` and `戻す` by itself. Round 4 asks the one question whenever the
replacement ends unfinished with no surviving row, whatever landed before.
It returns the old row to normal when the re-ask is also answered with
another word. It also returns the old row to normal, with no question, when
the replacement is consolidated into the old row.

### Now

- A Spec can say in prose that it replaces another row, but nothing reads
  that prose. `docs/specs/cross-platform-mac-linux.md` (row
  `t-ah-20261105-190743`, open, lane `190743-1` open) says "This Spec
  replaces row `t-ah-20261020-022512`", from the owner's round-2 words
  「4 t-ah-20261020-022512 を置き換える。」 (`_dev/owner-words/cross-platform-mac-linux.md`).
  `docs/specs/agent-whoami.md` (row `t-ah-20261104-211852`, open) says "Row
  `t-ah-20261021-142655` is consolidated into this Spec's row", from the
  owner's answer 「3 一本化」 (`_dev/owner-words/agent-whoami.md`). Both
  replaced rows are still `open` in `docs/TODO.jsonl`, with an empty reason
  and no hold.
- `scripts/todo_v3.py` `ready_rows` offers a row to a lane when it is
  `open`, not held, not held by an open lane, and every dependency is `done`.
  Nothing about another row replacing it is checked. `harness/farm/controller.py`
  `plan` starts or escalates every row `ready_rows` returns that matches the
  session. Both replaced rows still carry the placeholder Acceptance
  `acceptance-missing`, so each controller pass hands them to `start_check`,
  which escalates them as `acceptance-missing` instead of opening a lane.
- `scripts/todo_v3.py` `reconcile`, which the owner-approved landing runs on
  main, changes only the landed row, its carried next steps (DONE) and, for
  REMAINDER and CONSOLIDATE, dependencies and `## Next step of` sections.
  It changes no other row's status.
- A row is set `dropped` with owner words only through `drop --row ROW
  --owner-words WORDS`. That command writes the reason
  `Owner approved dropping this row: WORDS`. `docs/specs/todo-v3.md` section
  3.7 already counts replacement (置換) as a reason for `dropped`.
- A DONE reconciliation writes the reason `Reconciliation <commit> <row>
  DONE: ...` on the row and on each carried next step it sets `done`
  (`reconcile`). Every `done` row in `docs/TODO.jsonl` therefore names the
  integration commit it was done in. REMAINDER and CONSOLIDATE set the
  landed row `dropped` after a landing, and both move other unfinished
  rows' `depends_on` from the dropped row to the surviving row,
  deduplicated, and move its direct next steps' `## Next step of`
  (`docs/specs/todo-v3.md` section 3.8). The dropped row's reason names that
  surviving row: `Reconciliation <commit> <row> REMAINDER: Partial landing;
  remainder <row> (<Spec>).` or `Reconciliation <commit> <row> CONSOLIDATE:
  Consolidated into <row>; ...`. A REMAINDER's surviving row is always a
  new row. A CONSOLIDATE accepts as its surviving row any other row that is
  not `done` or `dropped`, so it can name the row being replaced. A row
  dropped by `drop` has the reason `Owner approved dropping this row: ...`
  and no surviving row.
- A row whose dependency is `dropped` keeps waiting until the judge of
  admit-no-start exists (`docs/specs/todo-v3.md` section 3.6).
- `harness/farm/controller.py` `escalate` records an `ESCALATION` item in
  `docs/human-input.jsonl` and commits it. It reuses an item for the same
  row, lane, condition and Spec blob only while that item is `pending`; once
  it is answered or withdrawn, the same condition raises a new item. Items
  addressed to `owner` already exist (a worker's question, exit 12). The
  owner answers one with `controller.py answer --id ID --owner-words WORDS`,
  which records the words and triggers a pass; for an item with no lane
  nothing else happens. A pass (`pass_once`) runs only under herdr.
- Counts at this snapshot: `docs/TODO.jsonl` has 106 rows. No row's
  `depends_on` names `t-ah-20261020-022512` or `t-ah-20261021-142655`.
  Neither replaced row has a `session`, so every session's pass offers it
  today. The replacing rows are `t-ah-20261105-190743` (open, own row) and
  `t-ah-20261104-211852` (open, a next step of `t-ah-20261103-150258`, so it
  becomes `done` as a carried row of that row's DONE, or by its own DONE).
  No row was ever reconciled with `CONTINUE`; the recorded outcomes are 77
  DONE and 5 CONSOLIDATE (`docs/specs/continue-outcome.md`).

### Finished

1. **The section.** A Spec may have an optional `## Replaces` section. Its
   first line is exactly one row id in backticks. The text after that line is
   the owner's words saying this row replaces that one. Those words are
   copied verbatim from the owner, and they must not be empty.
   `scripts/todo_v3.py validate` refuses a malformed id, empty words, an
   unknown row and a Spec naming its own row. It refuses these the same way
   it checks `## Next step of`. `admit` also refuses a `## Replaces` that
   names a `done` or `dropped` row, or a row that has an open lane or is
   carried by one. This copies how `admit` treats `## Next step of`, and how
   `after` refuses a row with an open lane. A replaced row that later
   becomes `dropped` through this work stays valid in `validate`.
2. **The current replacing row.** For each `## Replaces`, the current
   replacing row starts at the row whose Spec holds the section. While that
   row is `dropped` by a REMAINDER or CONSOLIDATE reconciliation, its
   surviving row, the one its reason names, takes over the replacement
   (round 3 answer 1), and this repeats along the chain. The chain ends at
   the first row that is not `dropped`, or at a row dropped with no
   surviving row, such as by `drop`. It also ends when a CONSOLIDATE's
   surviving row is the replaced row itself. Then the replacement is over:
   the replaced row is neither closed nor asked about, and it is an ordinary
   row again (round 4 answer 3). No Spec is rewritten to pass the
   replacement on; the replaced row's owner words stay in the original
   `## Replaces`.
3. **Not offered to a lane before the replacement is done.** `ready_rows`
   leaves out every row named in a `## Replaces` whose current replacing row
   is `open`, `waiting_owner` or `blocked`, other than the replaced row
   itself. So a controller pass neither starts nor escalates it. A landing
   that leaves the current replacing row unfinished, such as `CONTINUE`,
   keeps the replaced row left out. So does a REMAINDER, or a CONSOLIDATE
   into a row other than the replaced row, since its surviving row is
   unfinished.
4. **Closed when the current replacing row is done.** Every `reconcile`
   that publishes a queue change also sets `dropped`, in the same queue
   write, each `open`, `waiting_owner` or `blocked` row named in a
   `## Replaces` whose current replacing row is `done`. This covers a row
   this reconciliation sets `done`, as its own row or as a carried next
   step, a surviving row that took over the replacement, and a replacing row
   that was already `done` before this work landed (round 2 answer 4). In the
   last case the first reconciliation on main after this work lands closes
   it, with no hand `drop`. The replaced row's reason is `Replaced by <done
   row id> (<its Spec path>), done in <integration commit>: <owner's words
   from ## Replaces>`. When the replacement was passed on, `, taking over
   from <row whose Spec holds ## Replaces>` follows the commit. The commit is
   the one named in the done row's `Reconciliation <commit> <row> DONE:`
   reason. The owner's words keep their exact text. A replaced row already
   `done` or `dropped` is left unchanged. No other field of the replaced row
   changes. If reconciliation fails, the queue and Specs are restored as
   they are today.
5. **Dependants move to the done row.** When item 4 drops a replaced row,
   every other unfinished row's `depends_on` replaces the replaced row's id
   with the done row's id, deduplicated, as CONSOLIDATE does. The done row
   is `done`, so the moved dependency is satisfied. A direct next step of
   the replaced row (its `## Next step of` names it) has that section
   removed and becomes an ordinary row (round 3 answer 3), because `admit`
   refuses a hand-off naming a `done` or `dropped` row
   (`docs/specs/todo-v3.md` section 3.8). Its Spec gains an Execution note
   saying it was a next step of the replaced row and now depends on the done
   row. These Spec writes land with the queue write and are restored with
   it on failure.
6. **A question only when the replacement ends without a survivor.** When a
   pass finds a `## Replaces` whose current replacing row was dropped with
   no surviving row, and whose replaced row is `open`, `waiting_owner` or
   `blocked`, it records an `ESCALATION` through `escalate` with recipient
   `owner`, the replaced row as its row and no lane. This holds whatever
   landed before that drop (round 4 answer 1). A REMAINDER or CONSOLIDATE
   drop raises no question (round 3 answer 1), including a CONSOLIDATE into
   the replaced row (round 4 answer 3). The decision asks
   the owner to answer `drop` to drop the replaced row too, or `戻す` to
   return it to normal. Its evidence names the current replacing row, its
   Spec, its `dropped` reason, the row whose Spec holds `## Replaces` when
   that differs, and the owner's words from `## Replaces`. The question is
   identified by its replaced row and that `## Replaces` row, not by the
   item id, so a changed Spec blob does not make a new one.
7. **The controller acts on the answer itself.** The owner answers with
   `controller.py answer --id ID --owner-words WORDS`, which records the
   words and triggers a pass as today; the session takes no further step
   (round 3 answer 2). The answer is judged on the whole answer with
   surrounding whitespace removed:
   - `drop`: the pass sets the replaced row `dropped` through the same queue
     writer `scripts/todo_v3.py drop` uses, with the answer as its owner
     words. Until then the row stays left out of `ready_rows`.
   - `戻す`: that question no longer leaves the replaced row out, so
     `ready_rows` offers it as any other row. Nothing else changes.
   - Any other words: nothing is done, and the row stays left out. The pass
     records one more `ESCALATION` for the same pair, asking again for
     `drop` or `戻す`. Its evidence names the first item and its answer.
     That second item is answered the same way, except that if its answer
     is again neither word, the replaced row returns to normal as with
     `戻す`, and no further item is recorded (round 4 answer 2).
   No pass records more than these two items for one pair, whether they are
   pending, answered or withdrawn. While an item is `pending`, the replaced
   row stays left out.
8. **The two existing cases.** `docs/specs/cross-platform-mac-linux.md`
   gains `## Replaces` naming `t-ah-20261020-022512`, with the owner's words
   「4 t-ah-20261020-022512 を置き換える。」. `docs/specs/agent-whoami.md`
   gains `## Replaces` naming `t-ah-20261021-142655`, with the owner's words
   「3 一本化」, which round 2 counts as replacing. Their other text is
   unchanged. This lane makes both edits.
9. **Documentation.** `docs/specs/todo-v3.md` (sections 2.3, 3.5, 3.6, 3.7
   and 3.8) and `docs/specs/spec-writing.md` describe the `## Replaces`
   section and items 2 to 7.

Create `tests/test_row_replacement.py`, with one line per test in
`tests/EVIDENCE.jsonl`. On a temporary repository it checks the following:

- `validate` refuses each malformed case in item 1.
- `admit` refuses a `done`, `dropped` or lane-held replaced row.
- `ready_rows` leaves out a row replaced by an `open`, `waiting_owner` or
  `blocked` row, and offers it when no Spec names it.
- A controller `plan` neither starts nor escalates the replaced row.
- `reconcile` with `CONTINUE`, `REMAINDER`, and `CONSOLIDATE` into another
  row, of the replacing row leaves the replaced row unchanged and still left
  out.
- `reconcile` DONE of the replacing row, and DONE of a parent carrying it as
  a next step, set the replaced row `dropped` with the reason in item 4,
  keeping the owner's words exactly.
- After a REMAINDER, and after a CONSOLIDATE into another row, DONE of the
  surviving row sets the replaced row `dropped` with the reason in item 4,
  naming the surviving row and the row it took over from. A pass in
  between records no `ESCALATION`.
- A CONSOLIDATE of the replacing row into the replaced row leaves the
  replaced row `open`. `ready_rows` then offers it, and a pass records no
  `ESCALATION`.
- A replacing row that lands with `CONTINUE` and is later dropped by `drop`
  makes a pass record the owner-addressed `ESCALATION`.
- A replacing row already `done` before the reconciliation has its replaced
  row closed by the next reconciliation of an unrelated row, with that
  replacing row's own commit in the reason.
- A row depending on the replaced row then depends on the done row; a
  direct next step of the replaced row loses its `## Next step of`, depends
  on the done row and has the Execution note in item 5.
- A replaced row that is already terminal is left unchanged.
- A failed reconciliation leaves the replaced row, its dependants and their
  Specs as they were.
- A pass with a replacing row dropped by `drop` records exactly one
  owner-addressed `ESCALATION`, and none on a later pass while it is
  pending or after the replaced row's Spec changes.
- Answering `drop` makes the next pass drop the replaced row with that
  answer in its reason; answering `戻す` makes `ready_rows` offer it.
- Any other answer changes no row, keeps the replaced row left out and
  makes the next pass record exactly one more item; a second answer that is
  neither word makes `ready_rows` offer the replaced row and records no
  third item on any later pass.

## Owned paths

- `.agent-harness.json`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-012150.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-025721.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-031940.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261028-194516.md`
- `docs/failures/f-ah-20261028-205112.md`
- `docs/failures/f-ah-20261028-205649.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261103-225058.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-003132.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/failures/f-ah-20261105-124447.md`
- `docs/failures/f-ah-20261105-125945.md`
- `docs/failures/f-ah-20261105-133700.md`
- `docs/failures/f-ah-20261105-135020.md`
- `docs/failures/f-ah-20261105-135632.md`
- `docs/failures/f-ah-20261105-142423.md`
- `docs/failures/f-ah-20261107-023547.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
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
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/setup_repo.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_evidence_guards.py`
- `tests/test_failure_guards.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_row_replacement.py`

## Acceptance

`python3 -m pytest -q tests/test_row_replacement.py`

## Execution notes

Lane `042628-1` implements optional `## Replaces` validation and admission,
replacement dispatch holds, and survivor traversal from recorded REMAINDER and
CONSOLIDATE reasons. Reconciliation closes completed replacements, preserves
verbatim owner words and the done row's integration commit, and moves unfinished
dependencies and next-step Specs in the same rollback boundary. Next-step notes
carry the reconciliation marker so farm landing commits those Spec changes too.
The controller owns the pair-identified question, one re-ask and direct answer
execution; answered and withdrawn items count toward the two-item limit.

Added the two existing replacement sections and updated the queue and Spec-writing
contracts. Seventeen registered guards cover 22 cases, all failing against base
`6efb21fb586bddfa41518113db8f393888482ba9` and passing after implementation.
`python3 scripts/todo_v3.py acceptance --row t-ah-20261107-042628` passed
(22 cases); `python3 scripts/todo_v3.py validate` passed (110 rows).

Related regression run: 155 passed and three failed. Two incomplete Spec fixtures
in `tests/test_failure_guards.py` were updated and both passed on recheck. The
remaining `tests/test_todo_idea.py::test_an_idea_row_is_accepted_and_never_ready`
failure reproduces on the unchanged base: its cloned queue already contains an
idea row before the test adds one. That unrelated fixture remains unchanged.
No TODO or decision records were changed, and this lane does not land itself.

Round 3: a row named in `## Replaces` whose replacement is not done is no
longer carried as another row's next step (contract, brief, held rows and DONE
carry), and `validate --spec` now refuses unknown and self `## Replaces`
targets. `admit` keeps its structural lane-carry refusal. The herdr-ops
answer-resume guard stubs the new pass step, because its fixture has no queue.

Round 4: a replacement question closed without an answer (withdrawn or closed
by hand) leads to the one re-ask when it is the first item.

Round 8: an item closed without an answer no longer counts as an answer of
neither word, because Finished 7 restores the row only on owner words; two such
items keep the hold with no third item. A `drop` answer applied in a pass now
stops that pass from asking about the same replaced row for another pair.

Round 9: a re-ask answered with neither word restores the row only when the
first item was also answered with neither word; after an unanswered first item
it keeps the hold with no third item.

Round 10: once the re-ask is closed with neither `drop` nor `戻す`, whether
answered with other words or closed unanswered, the row returns to normal, so
no state holds it forever after the two-item limit (round-2 answer 2). This
replaces the round 8 and round 9 holds; their two exploration guards now assert
the release.

Round 11: only owner words release the hold, as Finished 7 says. A re-ask
answered with neither `drop` nor `戻す` returns the row to normal. A re-ask
closed without an answer changes no row and keeps the hold, with no third item.
This withdraws the round 10 release of unanswered closes.

Round 12: the owner answered 「元に戻す」 to whether a re-ask closed without an
answer keeps the hold, so it returns the row to normal as in round 10; the
round 11 hold guard is retired. `controller.py answer` refuses `--text` on a
replacement question, so only the owner's words act on it.

Round 13: the guard file now holds eighteen tests covering 23 cases. All
eighteen `tests/EVIDENCE.jsonl` records give GREEN as the committed guard and
source blobs at `5b957a42a`, where 23 cases passed.

Reconciliation a3e04fe0c7c4c86ea69802940f5061cc9fdbd3a3 t-ah-20261107-042628 DONE: Landed PR #4 for 042628-1 at 8bf2843816a334cc1e4a2467dad816250d935520

