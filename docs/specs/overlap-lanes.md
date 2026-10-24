# Lanes whose Owned paths overlap run at the same time

## Scope

The owner asked, after seeing eight ready rows wait on one running lane because their owned paths overlapped: 「でもそもそも独立である必要ってあるの？重複していても作業するためにtree分けているんじゃないのか？統合の時にチョイっと修正すればいいだけでしょ？というかそういう方法とか全然存在していそうなんだけどな. github actionのCIとかは違うのか。」 After reading the two reports, the owner said: 「２つの報告から、現状の独立走行しか許可しないものを解決するためのspecを書かせて欲しい」 On a first draft of this Spec the owner answered two questions. Asked whether a landing should re-run the acceptance of other rows that changed the same files earlier, the owner answered 「走らせる.」 Asked what to do when a lane's merge with current main conflicts, the owner first chose option A: close the lane and work the same row again from current main. That premise broke (failure record `docs/failures/f-ah-20261021-150809.md`): a conflicting lane always holds commits outside main, so its close needs `close_lane.py --abandon` on the owner's word for that lane (`harness/farm/close_lane.py:13-17`, `:334-345`, `:710-712`). The owner then asked 「①についてはなんで私が必要なんだい?commitには基本的に不要なはずだが」 and 「そもそもPRを仕組みとして設けていないのが根本的原因なのか？なんだろうなすごく違和感があるな. そそもそ捨てるって何だ？本当に捨てる、が正しい選択なのか?」 The session withdrew option A and offered the route quoted under Source text: the lane's worker is asked to take in the latest main and fix the conflict, the result passes the usual checks, and only then is the owner asked to land it; nothing is discarded. The owner answered 「OK.」 On the next draft the owner answered two more questions. Asked what follows when an earlier row's acceptance fails on a clean merge with current main, the owner answered 「それって１が解決したら考えるの不要なんじゃないの?」. The session replied, and the owner did not object, that the same send-back route as for a conflict is used: when combining the lane with current main fails, whether by a merge conflict or by an earlier row's acceptance failing on the merged result, the lane's worker is sent back to fix it. Asked how far back the earlier-row acceptance reaches, between all rows and 「B が作業を始めた後に入ったものだけ」 (only rows that landed after lane B started), the owner answered 「後者」. This Spec builds that route and that bound.

Current rule. A row whose Owned paths overlap an open lane's is not ready to start, and it gets no escalation either (`docs/specs/controller.md:39`, `:78`). Four places in the code enforce this:

- `scripts/todo_v3.py:1170-1180`: `ready_rows` drops any row where `conflicts(...)` finds an active lane whose Owned paths intersect the row's. `contract_for` (`scripts/todo_v3.py:1188-1189`) and `check_open` in `harness/farm/spec.py:56-57` accept only rows that `ready_rows` returns.
- `harness/farm/collision_check.py:194-213`: check (a) halts on any declared intersection with an open lane. Check (c) (`:256-272`) halts when a live sibling has touched, or declares, a path the new lane owns. `harness/farm/open_lane.py:336-362` refuses the open on any halt.
- `scripts/todo_v3.py:1249-1251`: `validate_lane` raises `ownership overlaps` when the lane's contract intersects any other active lane. It runs before every worker round (`skills/herdr-ops/scripts/round.py:227`) and at landing through `check_lane` (`harness/farm/spec.py:66-68`, called from `harness/farm/integrate.py:217-220`).
- The two gates disagree about a lane's own Spec. `ready_rows` and `active_contracts` leave the Spec path out of contended ownership (`scripts/todo_v3.py:1153-1156`, `:1178-1180`). `open_lane.py` reads the contract's `owned_paths` raw (`harness/farm/open_lane.py:160`). Pending escalation `30a7bd55fc493954bc07` in `docs/human-input.jsonl:63` is this case: lane 032005-1 was refused by (a) on `docs/specs/t-ah-20261014-163314.md`, which open lane 163314-1 owns.

Why the rule exists, and what was left unknown. `d-ah-20260805-012` added check (a). Its stated reason, in `harness/farm/collision_check.py:13-17`, is that refusing a declared overlap "costs nothing that a later merge conflict would not cost more". The same unit records the false-halt rate of (a) as unmeasured, and names as its retrigger "When a lane open is refused for a collision that turns out not to have been real". `d-ah-20261016-144856` removed the lane-count ceiling and kept the owned-path collision check. `d-ah-20261006-162028` rejected "releasing a ready lane's path ownership so it blocks nothing". `d-ah-20261006-162028` also fixes what a landing re-runs: "the contract's acceptance commands on that candidate". This Spec reverses the rejection, widens what a landing re-runs, and adds a round that a lane is sent back to after its review finished. So a decision unit that supersedes those parts of the three units, and states the send-back route, must exist before the row is dispatched. The session writes that unit on the owner's word. The lane does not.

What already guards a landing. Landing never trusts the lane tree:

- Under one integration lock, `integrate.py` builds the merge of current main and the lane head with `git merge-tree --write-tree` (`harness/farm/integrate.py:307-324`).
- A merge that is not clean is refused with exit 5, and main is left unchanged (`:789-793`).
- The landing lane's own contract acceptance is re-run on that merge (`:802-820`), and the candidate receipt is checked against exactly those entries (`:824-828`). No other row's acceptance runs.
- Main is fast-forwarded only to that exact candidate commit (`:833-837`).
- The lane's own commits are never rebased (`:42`).
- A lane that merged main into itself is judged from where it last joined main (`scripts/todo_v3.py:1257-1263`, `harness/farm/integrate.py:203-210`).

This is the gate both reports describe: test the combined result, then fast-forward to it (opus-report.md §1 table, bors and the GitHub merge queue rows; §2 last bullet; chatgpt-report.md §2 "What a merge queue adds"; §5.2 stages 3, 5 and 6). Both reports found that no existing tool blocks overlap up front. They found tools that let work overlap and catch the problem at integration (opus-report.md §3 "Not found"; chatgpt-report.md §3.5, quoting `naw103/foremerge` `docs/protocol.md`: "Overlap never means ownership was acquired exclusively").

What landing does not yet catch:

- `integrate.py --check-only` returns 3 (stale-ready) for every lane cut from an older main and never tries the merge (`harness/farm/integrate.py:895-901`). The controller's landing preparation passes on 0 or 3 (`harness/farm/controller.py:410-419`). So a lane whose merge with current main conflicts reaches the owner as a LANDING item, and is refused only when the owner's landing runs.
- A lane already in state `landing` is not looked at again until the owner lands it (`harness/farm/controller.py:276-283`, `:290-301`). When another lane lands first and its change conflicts with the waiting lane, the owner's landing is refused with exit 5, and "A refused landing changes nothing; the lane stays `landing`" (`docs/specs/controller.md:121`).
- Row B can land on a file row A changed earlier and break A's guarantee, as long as B's own acceptance still passes on the merge. chatgpt-report.md §5.2 stage 5 asks for both rows' acceptance on the combined tree; opus-report.md ("Applying" item 2) treats the current landing re-check as enough. The owner chose the first (「走らせる.」), limited to rows that landed after the lane started (「後者」).

What sending a lane back can use today:

- After a round exits 0, `round.py` has already queued a LANDING item and set the row `waiting_owner` (`skills/herdr-ops/scripts/_spec.py:63`, `docs/specs/controller.md:32`). When the landing preparation fails, the controller withdraws that item (`harness/farm/controller.py:421-424`), and `withdraw_input` puts a row waiting only on it back to `open` (`scripts/todo_v3.py:1625-1633`).
- A new round in the same round directory after a round that exited 0 is allocated like any other: it spawns a fixing reviewer in the lane worktree, handed the previous round's open items, and no writer (`skills/herdr-ops/scripts/round.py:1058-1086`, `d-ah-20261013-124703`). No flag today starts such a round with a task of its own: `--approach-brief` is accepted only after a left_behind (`:1000-1007`), and takes only quotations (`d-ah-20261017-022706`).
- The driver runs `round.py` with the flags saved in the lane's controller file (`harness/farm/controller.py:434`, `:459`, `:505-511`), which is how `--approach-brief` reaches a round today.
- `exec_guard.py` lets a merge into a lane branch in its linked worktree pass (`harness/hooks/exec_guard.py:166-182`, `d-ah-20261016-151232`).
- A lane that merged main into itself is judged from where it last joined main, so main's changes do not count as the lane's (`scripts/todo_v3.py:1257-1263`, `harness/farm/integrate.py:203-210`). A merge conflicts only in a file the lane itself changed, and that change already passed the lane's path gate.

Where earlier landings can be found. A landing commits the candidate with the subject `Merge lane <lane>` (`build_candidate`, `harness/farm/integrate.py:322-323`). On 2026-10-21 main's first-parent history holds 205 merge commits with that subject, the oldest from 2026-09-06. Each names a lane with a row in `contracts/lanes.jsonl` and a contract under `contracts/` that loads and has at least one acceptance entry, none of them `live`. The diff of such a commit against its first parent is the files that landing changed. The most touched files appear in 26 of them (`skills/chatgpt-app/scripts/ask.py`, `skills/herdr-ops/scripts/_common.py`); `scripts/todo_v3.py` appears in 6 and `harness/farm/integrate.py` in 7.

Where the owner's answers meet the code and the records. These are written down, not resolved:

- Owner word 3 names 「その作業場所の作業者」. Under `d-ah-20261013-124703` a writer works only loop round 1, and its pane is closed after that round. Every later round spawns a fixing reviewer, of the other model family, as a writer in the lane worktree. This Spec sends the lane back as one such round. So the worker who merges main is that round's fixing reviewer, in the same worktree and on the same branch, not the first writer. Whether this is the worker the owner meant is not settled. Restarting the first writer would conflict with `d-ah-20261013-124703`.
- Owner word 3 says 「頼み直す仕組みを新しく作る必要があります」. `docs/specs/controller.md:163` lists "No change to `round.py` exit codes or flags." as a Non-goal of the controller, and `:29` says `--approach-brief` is accepted only after exit 14. This Spec adds a `round.py` flag, `--rejoin-main`. It does not widen `--approach-brief`.
- `d-ah-20261017-022706` lets the session hand a reviewer only verbatim quotations. The rejoin task is text that `round.py` writes itself from git and the landed contracts: the main commit to merge, the conflicting paths, and the names of the earlier rows' acceptance entries to make pass. The session writes no free text into it. Whether the superseding unit has to name this as a third kind of brief is not settled.
- `docs/specs/controller.md:121` says a refused landing leaves the lane in `landing`. Under this Spec, a lane in `landing` whose merge with current main conflicts is sent back, its LANDING item is withdrawn, and it leaves `landing`.
- Each send-back is one more round in the lane's round directory, and counts toward the round budget like any other round. A lane that keeps conflicting because other overlapping lanes keep landing ends `exhausted`, continues once in `L-c1`, and then escalates to the session (`docs/specs/controller.md:87-90`). This Spec sets no other limit on how often a lane is sent back.
- 「B が作業を始めた後に入ったもの」 is read here as: the `Merge lane <lane>` commits on main's first-parent history after the lane's `base_commit` in `contracts/lanes.jsonl`, the main commit the lane was cut from. A send-back that merges main into the lane does not move that point. The owner was not asked to choose between this and the lane's `opened_at` time.
- The send-back route for a failing earlier acceptance needs the controller to see the failure before the owner is asked. Today `--check-only` does not run earlier rows' acceptance, so it would first appear when the owner's landing runs. This Spec makes `--check-only` run them on a temporary candidate checkout, the way a landing does. The controller's landing preparation and every re-check of a lane in `landing` therefore run commands of other rows. How long that takes on this repository is not measured.
- An earlier row's acceptance can rest on a fact that a later decision deliberately changes, or on live state (this Spec's own Acceptance needs at least one ready row). Answer 2 narrows this to rows that landed while the lane was open, but does not remove it. Such a command fails on every merge, the lane cannot change another row's contract, and merging main does not make it pass. The lane is then sent back until its round budget is spent, and escalates to the session as in the bullet above. This Spec gives no other way to retire an earlier row's acceptance.

Observed load: the question sent to both reports (`_dev/explore/overlap-lanes/question.txt`, "Observed facts") gives eight ready rows blocked by one lane, and 609 owned-path entries across 23 open items, of which 556 are referrers rather than named files. On 2026-10-21, with lanes 034625-2 and 163314-1 open, `python3 scripts/todo_v3.py ready` printed 2 rows. With no active contracts, `ready_rows` returns 23.

Files this change touches:

- `scripts/todo_v3.py`
- `harness/farm/collision_check.py`
- `harness/farm/open_lane.py` (docstring only)
- `harness/farm/integrate.py` (earlier-row list with the `base_commit` bound, `--check-only` runs it, refusal route text)
- `harness/farm/integrate.sh` (exit-code comment only)
- `harness/farm/controller.py` (send-back and re-check of `landing` lanes)
- `skills/herdr-ops/scripts/round.py` (`--rejoin-main`, its record, brief, acceptance step and `judge` item)
- `skills/herdr-ops/SKILL.md` (names `--rejoin-main` beside `--approach-brief`)
- `harness/farm/sim/model.py` (`check_only` exit 5 for either failure; earlier rows bounded by the lane's base)
- `harness/farm/sim/differential.py` (docstring only)
- `docs/specs/controller.md` (lines 29, 38, 39, 78, 96-100, 121, 163)

No other file is touched. In particular `harness/farm/receipts.py`, `harness/farm/registry.py`, `harness/farm/close_lane.py`, `contracts/` and the decision units are not.

Finished:

- `ready_rows` no longer drops a row because its Owned paths overlap an active lane. It still drops rows that are not open, rows whose dependencies are not done, and rows that already have an active lane. `contract_for` and `spec.check_open` then accept an overlapping row unchanged.
- In `collision_check.check`, a declared intersection in (a), and a live sibling's touched or declared overlap in (c), become `warn` findings. `open_lane.py` prints them as it prints every warning (`harness/farm/open_lane.py:351-352`) and opens the lane. These still halt: (b), a dirty file of the main tree inside the new lane's Owned paths; an unreadable contract in (a) or (c); and `--independent-of` naming every open lane. (d) is unchanged.
- `validate_lane` no longer raises on an Owned-path overlap with another active lane. It still raises when one row has more than one active lane, and on every scope check.
- Earlier rows' acceptance (owner answers 1 and 2). For a lane L, the earlier rows are every lane whose `Merge lane <lane>` commit is on main's first-parent history after L's `base_commit` (`git log --first-parent --merges <base_commit>..<main>`), other than L, that has a row in `contracts/lanes.jsonl`, and whose merge changed, against its first parent, a file that the merge of current main and L changes against current main. A lane that landed at or before L's `base_commit` is not run, and neither is a landed lane that changed none of those files. One function in `integrate.py` computes this list, and `round.py` uses the same function.
- At landing, after building the candidate, the acceptance entries of each earlier row's contract run in the same candidate checkout, after the landing lane's own and under the same before-and-after tree checks. They are recorded in the candidate receipt, each named `<lane>/<entry name>` with its own argv, and the receipt check expects them as it expects the lane's own. If any of them fails, the landing is refused with exit 5 and main is unchanged.
- `integrate.py --check-only`, for a lane not yet landed, first tries the merge of current main and the lane head the way `build_candidate` does. If that merge is not clean, it prints the conflict and exits 5. If it is clean and the lane has earlier rows, it runs their acceptance entries on a temporary candidate checkout, as a landing does, and removes the checkout. If one fails it prints which and exits 5; if the checkout cannot be shown to be the candidate it refuses with exit 1. Otherwise a stale lane still exits 3 and a current one 0. It moves no ref and changes no lane or main worktree. In `--check-only`, exit 5 means that combining the lane with current main fails, by a conflict or by an earlier row's acceptance, and nothing else.
- Whenever `integrate.py` refuses a lane because combining it with current main fails, in `--check-only` or in a landing, the refusal names the route. For a conflict: the lane's worker merges current main into the lane and resolves the conflict. For an earlier row's acceptance: the lane's worker merges current main into the lane and makes the named entries pass. The words "merges current main" appear in that line. A landing refused for either reason also triggers `controller.py run`, as a successful landing does. A landing refused only because the lane's own acceptance fails is unchanged. Nothing is closed, abandoned or discarded, and nothing moves main.
- Send-back (owner word 3, and the session's reply to answer 1). In `controller.landing`, when the row's acceptance receipt passes and `--check-only` exits 5, the controller withdraws the pending LANDING item as today. It does not escalate. It sets the lane `running` with the saved flags `--rejoin-main <current main commit>`, and the driver runs the next round with them. Any other failure of the landing preparation is escalated as today. A conflict and a failing earlier acceptance take this same route.
- On every pass, the controller also runs `--check-only` for each lane in state `landing` whose driver lock is free. On exit 5 it withdraws the lane's pending LANDING item and sends the lane back the same way, then starts its driver. Since every landing, and every landing refused for either reason, triggers a pass, a landing that makes a waiting lane fail to combine sends that lane back before the owner's landing word on it is used.
- `round.py --rejoin-main COMMIT` is accepted only when the last round in the directory exited 0, and not with `--resume`, `--retry` or `--approach-brief`. It allocates the next round as a fixing-reviewer round. The record holds `rejoin: {"main": <commit>, "conflicts": [<paths>], "acceptance": [{"name": "<lane>/<entry>", "argv": [...]}]}`. The paths are those `git merge-tree --write-tree --name-only` reports for COMMIT and the lane head. The acceptance entries are the lane's earlier rows for COMMIT, with the files the lane changes taken as `git diff --name-only COMMIT...HEAD` in the worktree. While COMMIT is not an ancestor of the lane head, the reviewer's brief names COMMIT, the conflicting paths if any, and the earlier entries, and asks the reviewer to merge COMMIT into the lane in the worktree, resolve any conflict and make those entries pass within the row's requirements, and commit. In `judge`, while the latest `rejoin` commit of the directory is not an ancestor of the judged commit, the round has one open item with `source: "rejoin"`. In the round's acceptance step, each `rejoin.acceptance` entry runs in the worktree at the judged commit, and a failing one is added to `acceptance.failed` under its name and makes `acceptance.passed` false, so `judge` opens an `acceptance` item for it. So the round cannot exit 0, and so queue a LANDING item, until main is merged and those entries pass. Then the round goes through the usual review and outside check. On exit 0 the controller's landing preparation runs again, so the owner is asked to land only a lane that combines with current main and whose checks passed.
- `harness/farm/sim/model.py` follows the integrate changes: `model.check_only` returns 5 for a lane whose `candidate` conflicts or on which an earlier row's acceptance entry is red, and a modelled landing is red when an acceptance entry of a lane landed after the landing lane's base, whose touched paths intersect the landing lane's, is red on the candidate. The differential replay and the real `integrate.py` still agree. The docstrings and comments in `collision_check.py`, `open_lane.py`, `integrate.py`, `integrate.sh`, `round.py` and `sim/differential.py`, `skills/herdr-ops/SKILL.md`, and `docs/specs/controller.md` state the new rule. In `docs/specs/controller.md` that means lines 29, 38, 39, 78, the landing steps (lines 96-100), line 121 and the Non-goal at line 163, and the send-back route for a lane that does not combine with current main.
- Landing on main, irreversible acts and publishing stay the owner's. This Spec does not change the integration lock, owner-approved landing, the fast-forward to the tested candidate, or `close_lane.py`.
- No kept tests are added: the owner said 「テストを作らせない」.

## Owned paths

- `.gitignore`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage4-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/README.md`
- `_dev/measure/2026-08-12-seats-first-real-panel/briefs.json`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/f-ah-20261005-153842.md`
- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-145435.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-153702.md`
- `docs/failures/f-ah-20261020-165211.md`
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132722.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-150809.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-replace-held-draft.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261014-163314.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/farm/attest.py`
- `harness/farm/close_lane.py`
- `harness/farm/collision_check.py`
- `harness/farm/controller.py`
- `harness/farm/hookcheck.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/receipts.py`
- `harness/farm/registry.py`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/faults.py`
- `harness/farm/sim/invariants.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/hooks/clean_fork.py`
- `harness/hooks/exec_guard.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/obs_budget.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/chatgpt-app/SKILL.md`
- `skills/chatgpt-app/reference/owner-view.md`
- `skills/chatgpt-app/reference/ui-contract.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/scripts/outcomes.py`
- `skills/chatgpt-app/scripts/render_check.py`
- `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`
- `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`
- `skills/chatgpt-app/scripts/tests/test_send_guards.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_run_state.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/measure.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/pin_check.py`
- `skills/herdr-ops/scripts/review_summary.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`

## Acceptance

`python3 -c 'import sys,io,json,atexit,shutil,tempfile,subprocess as s,pathlib as p;from importlib import util as u;from concurrent import futures as cf;r=p.Path.cwd();sys.path[:0]=[str(r/"scripts"),str(r/"harness/farm")];import todo_v3 as V,collision_check as C;L=C.Lane;o="scripts/todo_v3.py";f=C.check(L("n",[o]),[L("m",[o])],[],[]);assert not C.halts(f),f;assert [z.severity for z in f if z.check=="a"]==["warn"],f;f=C.check(L("n",[o]),[L("m",[o],worktree="/w",touched=[o])],[],["/w"]);assert not C.halts(f),f;assert C.halts(C.check(L("n",[o]),[],[o],[]));A=lambda c:setattr(V,"active_contracts",lambda root:c);k=lambda n,w:dict(lane=n,row_id=w,owned_paths=["**"],base_commit=None,contract={});A([]);b=V.ready_rows(r);A([k("zz-1",None)]);assert b and V.ready_rows(r)==b,"ready_rows still drops overlapping rows";rows,specs=V.load(r);w=next(z["id"] for z in rows if z.get("spec") in specs);A([k("zz-1",w),k("zz-2",None)]);V.lane_records=lambda root,issues=None:[dict(lane="zz-1")];e=str(cf.ThreadPoolExecutor().submit(V.validate_lane,r,"zz-1",rows,specs).exception());assert "overlaps" not in e,e;m=u.spec_from_file_location("zz_integrate",r.joinpath("harness/farm/integrate.py"));I=u.module_from_spec(m);m.loader.exec_module(I);t=tempfile.mkdtemp();T=p.Path(t);w=t+"w";w2=t+"v";t2=tempfile.mkdtemp();[atexit.register(shutil.rmtree,z,True) for z in (w,w2,t2,t)];g=lambda *a:s.run(["git","-C",t,"-c","user.name=z","-c","user.email=z@z",*a],check=True,capture_output=True,text=True).stdout.strip();c=lambda n,v:(T.joinpath(n).write_text(v),g("add",n),g("commit","-qm",n));d=lambda n,v,q:(g("checkout","-qb","l"+n,"main"),c(v,q),g("checkout","-q","main"),g("merge","-q","--no-ff","l"+n,"-m","Merge lane "+n));n9=lambda x,y,z:"".join(i+"\n" for i in [x,"2","3",y,"5","6","7","8",z]);g("init","-q","-b","main");g("config","core."+"hooksPath","/dev/null");c("f","a\n");c("g",n9("1","4","9"));d("e","g",n9("E","4","9"));g("checkout","-qb","b","main");c("g",n9("E","4","bad"));g("checkout","-q","main");d("a","g",n9("E","ok","9"));d("c","h","h\n");g("checkout","-qb","x");c("f","b\n");g("checkout","-qb","y","main");c("k","k\n");g("checkout","-q","main");c("f","c\n");T.joinpath("contracts").mkdir();P=lambda n:p.PurePosixPath("contracts",n);K=lambda n,a:T.joinpath(P(n)).write_text("lane=\"%s\"\nowned_paths=[\"**\"]\nforbidden_paths=[]\non_deviation=\"stop_and_report\"\n[[acceptance]]\nname=\"t\"\ncommand=%s\n"%(n,json.dumps(a)));[K(n,a) for n,a in (("a",["grep","-qx","9","g"]),("c",["false","c"]),("e",["false","e"]),("b",["true"]))];br=dict(a="la",c="lc",e="le",b="b",x="x",y="y");T.joinpath("contracts","lanes.jsonl").write_text("".join(json.dumps(dict(lane=n,worktree=t,contract=str(P(n)),contract_sha256="0",base_commit=g("merge-base",br[n],"main"),opened_at="0",row_id="t-"+n))+"\n" for n in br));H={q:g("rev-parse",q) for q in "xyb"};M=g("rev-parse","main");I.gather_issues=lambda repo,lane:([],H[lane]);I.finish_landing=lambda *a,**q:0;I.report_stale=lambda *a:None;I._trigger_controller=lambda *a:None;at="/".join("at");E=io.StringIO();S=sys.stderr;sys.stderr=E;X=I.main(["x","--repo",t,"--check-only"]);Xe=E.getvalue();Bc=I.main(["b","--repo",t,"--check-only"]);Be=E.getvalue()[len(Xe):];B=I.land(T,"b");sys.stderr=S;Y=I.main(["y","--repo",t,"--check-only"]);R=json.loads(I.candidate_receipt_path(T,"b").read_text())["acceptance"] if B==5 else [];N=g("rev-parse","main");sys.path.insert(0,str(r/"skills/herdr-ops/scripts"));import round as O,controller as Q;g("worktree","add","-q",w,"x");g("worktree","add","-q",w2,"b");v=lambda q,*a:s.run(["git","-C",q,"-c","user.name=z","-c","user.email=z@z",*a],capture_output=True,text=True).stdout.strip();F=O.rejoin_conflicts(w,M);Ab=O.rejoin_acceptance("b",w2,M);Ax=O.rejoin_acceptance("x",w,M);D=lambda h,a=[]:dict(findings=[],review_verdict="ok",outside=dict(findings=[],complete=True,commit=h),acceptance=dict(failed=a,passed=not a,commit=h),clean=True,judged_commit=h,rejoin=dict(main=M,conflicts=F,acceptance=Ax),round=2,loop_round=2);Ns=type("a",(),dict(worktree=w));J=D(H["x"]);O.judge(Ns,[],J);v(w,"merge","-q",M);p.Path(w,"f").write_text("b\nc\n");v(w,"commit","-qam","f");H["x"]=v(w,"rev-parse","HEAD");G=D(H["x"]);O.judge(Ns,[],G);Z2=I.main(["x","--repo",t,"--check-only"]);O.row_of=lambda a:{};Nb=type("a",(),dict(worktree=w2,row="t-b",acceptance_timeout_ms=60000));W=lambda:dict(judged_commit=v(w2,"rev-parse","HEAD"),paths=dict(directory=t2),clean_before_check=True,rejoin=dict(main=M,conflicts=[],acceptance=Ab));v(w2,"merge","-q","--no-edit",M);W1=W();O.acceptance(Nb,W1,lambda:0,[]);p.Path(w2,"g").write_text(n9("E","ok","9\nbad"));v(w2,"commit","-qam","g");W2=W();O.acceptance(Nb,W2,lambda:0,[]);H["b"]=v(w2,"rev-parse","HEAD");Bk=I.main(["b","--repo",t,"--check-only"]);Z=Q.Controller(T);Z.call=lambda a,cwd=None:s.CompletedProcess(a,5 if "integrate.sh" in str(a) else 0,"","");U=[];Z.waiting=lambda *a:U.append(a);q=dict(row="t-x",state="running");Z.landing("x",q,dict(judged_commit=H["x"]),dict(worktree=t));z=dict(row="t-x",state="landing");Y2=Z.recheck("x",z);assert (X,Y)==(5,3),(X,Y);assert "merges current main" in Xe,Xe;assert Bc==5 and "merges current main" in Be and at in Be,(Bc,Be);assert (B,N)==(5,M),(B,N==M);assert [z["exit"]!=0 for z in R if z["argv"]==["grep","-qx","9","g"]]==[True],R;assert not [z for z in R if z["argv"]==["false","c"]],"c ran: no file filter";assert not [z for z in R if z["argv"]==["false","e"]],"e ran: it landed before b started";assert [a["name"] for a in Ab]==[at] and Ax==[],(Ab,Ax);assert W1["acceptance"]["failed"]==[at] and not W1["acceptance"]["passed"] and W2["acceptance"]["passed"],(W1["acceptance"],W2["acceptance"]);assert Bk==0,Bk;assert F==["f"],F;assert [i["source"] for i in J["open_items"]]==["rejoin"] and not J["done"] and G["done"] and not G["open_items"],(J,G);assert Z2==0,Z2;assert q.get("flags")==["--rejoin-main",M] and q["state"]=="running" and not U,(q,U);assert Y2 and z.get("flags")==["--rejoin-main",M],z;print("overlap-lanes: ok")'`

## Non-goals

- Resolving a conflict without a worker: no script picks a side or edits a conflicted file. Rebasing the lane's commits, and closing, abandoning or reopening a lane to get past a conflict.
- Sending a lane back for its own acceptance failing on the merge, or for any refusal other than a conflict or a failing earlier row's acceptance.
- A limit on send-backs other than the existing round budget.
- Running the acceptance of rows that landed at or before the lane's `base_commit`. Retiring an earlier row's acceptance when a later decision makes it obsolete, other than by that bound.
- Narrowing the derived Owned paths, for example blocking only on files a lane writes. Keeping a hard block for a short list of hot shared files is also out (opus-report.md, "Applying this to your setup" items 1 and 4).
- Detecting semantic conflicts beyond the landing lane's acceptance and the acceptance of earlier rows that changed the same files, all run on the candidate. Resource collisions outside paths are also out (`d-ah-20261006-162028` unknown-then).
- Changing check (b), the halts on an unreadable contract, `--independent-of`, the rule of one active lane per row, the integration lock, `close_lane.py`, `--approach-brief`, the rule that only round 1 has a writer, or who decides a landing.
- Editing the decision units named in Scope. The superseding decision unit is the session's, on the owner's word.
- Adopting GitHub merge queue, Mergify, Jujutsu, GitButler or any other outside tool, or adding pull requests as a mechanism.

## Execution notes

Reconciliation a673e071878b3292cf5e3949a651860c846a6a47 t-ah-20261021-154916 DONE: Overlap lanes landed on owner word 取り込み

## Source text

「でもそもそも独立である必要ってあるの？重複していても作業するためにtree分けているんじゃないのか？統合の時にチョイっと修正すればいいだけでしょ？というかそういう方法とか全然存在していそうなんだけどな. github actionのCIとかは違うのか。」

「２つの報告から、現状の独立走行しか許可しないものを解決するためのspecを書かせて欲しい」

「テストを作らせない」

「走らせる.」

「①についてはなんで私が必要なんだい?commitには基本的に不要なはずだが」

「そもそもPRを仕組みとして設けていないのが根本的原因なのか？なんだろうなすごく違和感があるな. そそもそ捨てるって何だ？本当に捨てる、が正しい選択なのか?」

「A をやめて、衝突したら**その作業場所の作業者に「最新の main を取り込んで、衝突を直して」と頼み直す**ことにします。直したあとは、いつもの確かめを通してから、あなたに取り込みを聞きます。何も捨てません。これは前に「自動で直させるか」と聞いた 2 番の「直させる」側で、頼み直す仕組みを新しく作る必要があります。」 (the route as shown to the owner, replacing option A)

「OK.」

「それって１が解決したら考えるの不要なんじゃないの?」 (to: what follows when an earlier row's acceptance fails on a clean merge with current main). The session replied, and the owner did not object: when combining the lane with current main fails, by a merge conflict or by an earlier row's acceptance failing on the merged result, the lane's worker is sent back to fix it, by the same route as for a conflict. This reply is given here as the brief stated it, not in the words shown to the owner.

「後者」 (to: how far back the earlier-row acceptance reaches, "all rows" or 「B が作業を始めた後に入ったものだけ」)
