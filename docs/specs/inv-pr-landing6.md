# PR landing: lanes land through a pull request the owner's word merges; main takes direct commits only within a set scope

## Scope

The owner said, as the `/investigate` command: 「agentharnessで今mergeまで持っていっている仕組みを、PR前提にしたい。今、私がこのsessionであなたにmerge判断をせかされているこの状況を仕組み化したい(10/14)。kunchenguidを参考にしてください(10/14)。共同で誰かと作業できるようにするためには、その私だけ、という環境を剥ぎ取る必要がある(10/19)。今後は誰もが使える状態のものを作るphaseです。agentharnessはGitHubにあげて良い。ただ、まずは非公開で磨きたい。ベースはまずはこのagentharnessのみに限定したい。将来的にはbitbucketなど別のものにも、repoごとに対象を選べるようにする仕組みが必要。なので最初からそれ前提で作り、専用の設定ファイルをrepoごとに設ける。検証を開発・PR・リリースの工程に組み込み、問題のある変更を通さないようにしたい。既定はPR。ただしmain sessionだけは、引数を付ければPRなしでも修正できる形にしたい。」

Answering the earlier investigation: 「1 mainは基本的に作業しない。ただし私の言葉がある時だけ、mainはどんな変更でもPRなしで行い、本体を更新してよい。2 P5と取り込みの場の設計はまだ有効。P6は取り消し、専用の鍵は作らず私自身のGitHubのログインを使う。3 第0段階はやり直す。GitHubに送る履歴の全部を漏れの検査にかけ、見つかったもの(家のフォルダの場所を含む2つの記録など)は履歴ごと書き換えてから私が送る。4 リリースは関係ない。私の言葉の間違いで、検証は開発とPRの工程にだけ組み込む。5 mergeは今と同じ形にする。作業場所ができあがると、main sessionが2つのコマンドを私に示し、私が自分で打つ。1つ目で私の「取り込み」の答えがdocs/human-input.jsonlに記録され、2つ目で道具(integrate.sh)が確認をやり直してからmainにmergeする。PRになっても、私の一言を受けて道具がPRをmergeする形にし、取り込みの依頼と答えの記録は残す。GitHubの画面でボタンは押さない。6 設定ファイルの名前と書き方は任せる。ただしcommit時に必ずその設定を守ることが、repoごとに保証されている状態にしたい。7 040111と160258は、PRの仕組みより先に今までのやり方で取り込む。」

For investigation `inv-pr-landing4`: 「inv-pr-landing3の仕様に1点だけ直しを入れたい。直接入れてよい範囲に、失敗の記録(docs/failures/*)も入れる。言葉の真偽は確かめず、言葉の欄があることだけを見るのは許容する。それ以外はinv-pr-landing3の答えのまま。」 Its answers specified that the words field is the `Owner-words:` trailer line in a direct commit message on main; failure records need no such trailer and keep their existing format; `docs/failures/collected.jsonl` is included; new failure records may be added, but committed ones may not be modified or deleted, and the collection log may only be appended to.

For this investigation: 「inv-pr-landing4の仕様に1点直しを入れたい。直接入れてよい範囲に、docs/human-input.jsonlとdocs/TODO.done.jsonlも入れる。どちらも道具が取り込みの依頼と答えや完了した行を書くため。それ以外はinv-pr-landing4のまま。」 The owner's answers were: 「1 Allow rewriting existing lines. 2 Append only.」 and 「Removing a line or deleting the file stays refused.」 Thus `docs/human-input.jsonl` permits in-place rewrites and appends while preserving every existing record; `docs/TODO.done.jsonl` permits appends only. Neither permits removing an existing line or deleting the file, including when an `Owner-words:` trailer is present. This narrows the *effect* of the trailer to direct-main path authorization; the trailer does not waive record-integrity restrictions.

This is `docs/specs/inv-pr-landing6.md`, derived from `docs/specs/inv-pr-landing4.md` with only the requested two-file scope amendment and the clarifications required to make the inherited rules enforceable and mutually consistent. It does **not** derive from `docs/specs/inv-pr-landing5.md`: its writer could not see `inv-pr-landing4` and dropped much of its scope (`docs/failures/f-ah-20261028-033905.md`). The design base is `_dev/plan/pr-landing-design.md` v0.2.

The previous decision `d-ah-20261014-163159` gave the harness's `gh` calls a fine-grained token from `.env` and forbade using the owner's admin login (P6). The owner revoked P6: `gh` uses the owner's own existing GitHub login, with no new token. That decision also defined the direct-main scope as decision units, relations, rows, contracts, specs and `harness/farm/lanes.jsonl`. The scope now additionally covers the failure records, `docs/human-input.jsonl`, and `docs/TODO.done.jsonl` subject to their own integrity rules; an out-of-scope direct-main commit is authorized by the owner's words. Since the ledger is append-only (`docs/decisions/README.md`), record these changes in a new decision unit that `supersedes` `d-ah-20261014-163159`, committed directly by the main session as governance. P3 (governance stays direct on main), P5 (standing permission to push lane branches after the leak gate), and the landing session of `d-ah-20261014-163212` remain in force.

The existing local landing route is `harness/farm/integrate.sh` (a thin wrapper around `harness/farm/integrate.py`). The owner answer is an answered `LANDING` item in `docs/human-input.jsonl` passed as `--owner-input`. The old route builds a candidate from current main and lane head, reruns acceptance, and advances local main using an attestation checked by `harness/farm/hookcheck.py`. It does not push. The existing `scripts/git-hooks/pre-push` runs only the leak scan; the global `scripts/git-hooks-global/pre-commit` runs `scripts/governance_gate.py` only in repositories with a decisions ledger and checks decision records. `scripts/check_failure_records.py` already rejects staged rewrites/deletions of committed failure records and non-byte-prefix appends to `docs/failures/collected.jsonl`. These existing checks must be connected to the new commit/landing paths; their mere existence is not proof that every path invokes them.

The existing tools commit the two added files directly on local main, without an `Owner-words:` trailer:

- `harness/farm/controller.py` records an escalation by rewriting `docs/human-input.jsonl` and committing it alone. `scripts/todo_v3.py resolve_input` answers an `ESCALATION` item the same way. If a commit fails, the tool restores the file.
- `scripts/todo_v3.py withdraw_input` rewrites a pending `LANDING` line in place and commits `docs/human-input.jsonl`, together with `docs/TODO.jsonl` when a row reopens.
- A sweep (`scripts/run_todo_done.py` through `scripts/new_todo.py move`) appends swept lines byte for byte to `docs/TODO.done.jsonl` and rewrites `docs/TODO.jsonl` without them in a single commit. It writes only on a v2 queue.

Every human-input record is retained. Answered, withdrawn, and closed states update the existing line rather than remove the record. These actual tool paths must continue to pass the rules below.

**Migration order:** lanes `040111-1`, `040111-2`, and `160258-1` land using the current local `integrate.sh` route *before* this work changes landing behavior.

Finished:

1. **Per-repository settings.** Create `.agent-harness.json` at the root of agent-harness. It declares:
   - hosting service (`github` is the only supported value now);
   - remote repository (`yomi202703/agent-harness`);
   - main branch;
   - landing mode (`pr` by default);
   - the direct-commit scope as path patterns.

   Create `scripts/repo_policy.py` to read and validate the file and make one interpretation of the rules available to both hook sets, the development checks, and integration. Its fields retain their meaning if another service is implemented later, but an unknown service is refused now. A missing, invalid, or unreadable config in an enabled repository is **not** treated as an opt-out. Identify an enabled checkout independently of successful parsing of the working-tree config: at minimum examine the index and committed config (`HEAD`/known main), as well as the active repository hook installation. Deleting the config, including in the commit being checked, fails closed. For an already enabled repository, disappearance of the working-tree file does not disable policy enforcement. This uses existing repository/Git metadata; no second policy file is introduced.

   The designated GitHub repository, main branch and remote are read from this setting. No GitHub-specific call is used for an unconfigured or unsupported service.

2. **The direct-commit scope and permanent record restrictions.** The ordinary direct-main scope is:
   - `docs/decisions/units/**` and `docs/decisions/relations/**`;
   - `docs/TODO.jsonl`;
   - `contracts/**`;
   - `docs/specs/**`;
   - `harness/farm/lanes.jsonl`;
   - `docs/failures/*.md`: **creation only**, never modify or delete a committed failure record;
   - `docs/failures/collected.jsonl`: **append only**, existing bytes must be an exact prefix;
   - `docs/human-input.jsonl`: **append or rewrite existing lines in place**, never remove an existing record or delete the file;
   - `docs/TODO.done.jsonl`: **append only**, existing bytes must be an exact prefix and the file must not be deleted.

   Failure-record format remains the existing six fields (`id`, `premise`, `source`, `broke`, `decision`, `provenance`), without an `Owner-words:` requirement. Preserve the already enforced rules of `scripts/check_failure_records.py` for existing records and `collected.jsonl`.

   **`docs/human-input.jsonl` preservation test:** compare the staged (or candidate-merge) file with the committed baseline as JSONL, using the existing record identity from the current format (do not add a new field). If the baseline has *N* records, the proposed file must exist, have at least *N* records, and retain the same record identity in each of positions 1 through *N*. Those *N* records may have their other fields rewritten; records after position *N* must be newly appended records. A removal, replacement of an old identity, permutation of existing records, missing/invalid record, or file deletion is refused. A line-count comparison alone is insufficient. When there is no committed file, initial creation with valid existing-format records is permitted. If preservation cannot be established against the existing record format, refuse rather than guessing.

   **`docs/TODO.done.jsonl` append test:** compare the staged (or candidate-merge) blob with the committed blob byte for byte. The old blob must be an exact prefix of the new blob. The file cannot be deleted, even if it was empty. Added content must form valid complete records in the existing JSONL format. When there is no committed file, initial creation is permitted. Rewriting any existing byte, truncation, removing a line, or deleting the file is refused.

   These four integrity restrictions (committed failure records, `collected.jsonl`, `human-input.jsonl`, and `TODO.done.jsonl`) apply **on main and on every lane/worktree, to direct commits and merge candidates, with or without `Owner-words:`**. They are checked independently of direct-main path authorization. On direct commits the comparison baseline is the committed parent versus the index; on a candidate merge it is the current main tree versus the candidate tree. If a candidate or staged change violates the restrictions, reject it even if its individual branch commits were previously accepted.

3. **Direct commits on main are checked at commit time.** In an enabled repository, every direct commit made on the configured main branch is accepted only when **both** are true:
   - All unconditional record-integrity rules in item 2 pass.
   - **Either** every changed path matches the configured direct-commit scope and satisfies its path rule, **or** the commit message contains a nonempty `Owner-words:` line in the trailing Git trailer block.

   `Owner-words:` authorizes *where* an otherwise out-of-scope direct-main change may occur; it **never** authorizes violating item 2 or deleting the config. A string in the body that is not a trailer, or an empty `Owner-words:` value, does not count. The hook checks only the existence and nonempty value of the trailer, **not** the truth or provenance of the words. The main session passes the owner's words to its commit command, which puts the trailer in the final commit message.

   Commits on other branches are unrestricted by the *main-specific path scope*; nevertheless item 2's integrity rules apply in all worktrees. A properly attested merge made by the former `integrate.py` route is not a direct-main commit and retains its existing exception for the legacy migration in the specified order. After PR rollout, PR merges use the GitHub route in item 6, not ordinary local direct commits.

4. **Hook execution, push checks, and the precise enforcement boundary.** Both `scripts/git-hooks-global/` and `scripts/git-hooks/` invoke the same `repo_policy.py` evaluation, including the existing decision and failure-record guards. The active `pre-commit` (staged-content checks) and `commit-msg` (final staged-content checks plus trailer check) paths must invoke all applicable checks; a hook must reject on a missing checker, an unreadable setting, or any checker error. Both hook sets supply a `commit-msg` hook and a `pre-push` path which preserves the leak scan. Create `scripts/git-hooks/pre-commit`, `scripts/git-hooks/commit-msg` and `scripts/git-hooks-global/commit-msg`. Do not assume that putting files in both directories activates both: install/dispatch through the effective `core.hooksPath`, and verify the resolved executable hook path for main and **each linked lane worktree**, including a lane whose checkout does not itself contain the newest hooks. The configured paths must not silently resolve to a missing worktree-relative hook. A lane need not have an independent hooks installation if its shared Git configuration resolves to the working common hook implementation.

   `pre-push` evaluates the proposed ref update from Git's supplied old/new object IDs and target ref. For the configured remote main it:
   - rejects deletion or a non-fast-forward update, including a history rewind; if the supplied remote old object is unavailable for the ancestry check, refuse rather than guessing;
   - evaluates newly introduced **direct-main** first-parent transitions for the rule 3 path/trailer requirement and the unconditional item 2 restrictions;
   - preserves the already attested integrate route as a distinguishable exception during its allowed legacy migration; unknown/unauthenticated local merge history must not be treated as an attested integration;
   - retains the leak gate for any outgoing history, including lane branches.

   A Git `pre-push` hook is not given the literal `--force` flag; therefore the enforceable ban is on **non-fast-forward/deleting remote main**, not merely on use of that option. Nor can an arbitrary commit be identified as a former lane commit merely from the commit object. PR merges performed remotely by `gh` do not pass through a local `pre-push` hook: they are authenticated by the PR and landing checks in items 5–6, and must not be misclassified as unauthorized local direct commits on a subsequent fast-forward fetch. When the hook cannot distinguish an otherwise out-of-scope local update from an authorized attested route, it refuses that local push rather than assuming permission.

   **Boundary of the guarantee:** these controls are mandatory for normal `git commit`/`git push` operations using the installed hooks in this repository and its worktrees, plus the checks within `integrate.sh`. Client-side Git hooks can still be deliberately bypassed (e.g. `--no-verify` or overriding `core.hooksPath`), and they cannot police direct changes to GitHub made elsewhere. Without the explicitly excluded server-side branch protection/required checks, do not claim a tamper-proof repository-wide guarantee. State and test the normal-workflow guarantee rather than an unenforceable stronger claim.

5. **Ready means a PR (L1, L2, L3).** When a lane's reviewer verdict is `ok`, every acceptance test passes, and `integrate.sh --check-only` succeeds against current main, the session pushes `lane/<lane>` after the leak gate and opens a PR into the configured main branch in the configured repository, using the owner's existing `gh` login. Its body is assembled from existing records. A PR is associated with the specific lane, head repository/branch, and head SHA. The farm result is posted on that exact head SHA as the commit status named **`farm/acceptance`**; it is success only for a pass at that SHA. A generic combined green status or a success on another commit does not satisfy this requirement. No new token or GitHub UI merge action is introduced.

6. **Landing stays two owner-typed commands.** In the landing session, the main session presents **two commands per ready PR**, and the owner types both:
   - The first records the owner's affirmative 「取り込み」 answer as an answered `LANDING` item in `docs/human-input.jsonl`, naming the PR and exact head SHA as in the existing record format. It commits the update on local main without an `Owner-words:` trailer (item 2 permits the rewrite). Do not add record fields merely to repeat the configured repository or lane.
   - The second calls `integrate.sh` for that PR with the recorded item as `--owner-input`. It performs the following checks/actions; no GitHub merge button is used.

   **Authorize the exact subject.** Re-read `--owner-input` from the current committed file; require an answered, affirmative and not withdrawn `LANDING` decision naming the intended PR and head SHA. Resolve the repository from `.agent-harness.json` and the lane from existing ready-lane records, not by adding fields to `human-input.jsonl`. For a **new merge**, require an **open** PR in that repository, with the intended lane's head repository/branch and the configured main as base, and verify the recorded head SHA. Check that the `farm/acceptance` context is `success` **at that head SHA**. An arbitrary green combined status, a closed-unmerged PR, or a stale head is insufficient. If this is a recovery and the PR is already merged, do not reissue a merge; inspect its recorded merge state and require the same identity/verification properties before reporting success. No new proof of the owner's words is required.

   **Publish the recorded answer before merging.** The first command has advanced **local** main; GitHub's remote main does not yet contain that commit. Before merging the PR, fetch the configured remote main, ensure local main is clean and its unpublished direct commits comply with rules 2–4, and push the pending direct-main record commit(s) by an ordinary **fast-forward** update after the leak gate. The second, owner-invoked command performs this push as part of the two-command workflow. If remote main is already a descendant of local main and contains the answer commit, fast-forward local main and continue without re-pushing it (idempotent retry). If local and remote main have diverged, the answer commit is not included in the remote, or a push loses a race, do **not** attempt a force push or silently rewrite/drop the recorded answer; refuse the merge, report the partial state, and require a normal explicit reconciliation before retrying. Do not claim local main can fast-forward if it contains an unpushed divergent commit.

   **Re-check against the actual remote base.** After that fast-forward push, fetch/re-read remote main and the PR. Build the candidate merge from that **exact remote-main SHA** and the approved head, rerun the complete existing acceptance checks and the item 2 record guards against this candidate, and confirm the required `farm/acceptance` head status. If the remote base or head has changed, discard the stale candidate and re-check from the new base (or stop without merging if a safe re-check cannot be completed). Immediately before requesting the merge, confirm remote main still equals the tested base and the PR is still open with the approved head. A stale status at the right head cannot substitute for rechecking a changed base.

   **Merge once and inspect the result.** Use `gh pr merge <n> --repo yomi202703/agent-harness --merge --match-head-commit <sha>` (equivalently with the repository read from settings), without `--auto`, `--admin`, squash or rebase. Do not re-send a merge request after a timeout or ambiguous response: query the PR and remote main first. If GitHub reports the PR merged, read back its merge commit, parents and tree; verify that the merged PR has the authorized head, the tested remote-main SHA was its first parent, and the resulting tree matches the accepted merge candidate. If it was already merged on retry, inspect that result rather than issuing another merge. A PR closed without merge is **not landed**.

   **Finish and report state.** Once the merged result is verified, fetch remote main; fast-forward local main only when it is an ancestor, and close the lane through the existing lane mechanism. Do not discard local records to force a fast-forward. If a merge completed but the actual base/tree differs from the accepted candidate, report **merged but not verified**, including the observed SHA values, and do not falsely mark the lane as safely landed or retry the merge. If a stop occurs at any intermediate stage, report the exact partial stage and preserve the answer record.

   **Concurrency limitation:** `--match-head-commit` guards the PR head, **not** the remote-main base SHA. A new main commit can land between the final pre-merge comparison and GitHub's merge. Rechecking and verifying the returned merge commit detect that race but, without a server-side base-SHA precondition or required check, cannot atomically prevent every unchecked combination from landing. This is an explicit limit of the chosen approach, not a claim that Git conflicts or a green PR-head status resolve the problem. Do not invent CI-required checks, branch protection or a new credential system to disguise this limit.

7. **Verification belongs to development and PR, not release.** Development uses the installed commit-time guards on main and lanes, reviewer rounds, and acceptance. PR uses `farm/acceptance`, the configured PR checks, and `integrate.sh`'s fresh candidate recheck before merge, followed by checking the actual merged result. No release-stage gate or mandatory CI requirement is introduced.

8. **Redo Phase 0 before the first PR.** After the three named legacy lanes have landed and before publishing new PR branches:
   - Scan **all commits and blobs reachable from every ref to be published** on the initial push, including blobs for files now deleted. The owner's home-directory path counts as a finding. The later standing leak gate also scans each outgoing lane branch's reachable publication history, not just main.
   - Rewrite the affected history to remove every finding, including the two records containing the home-directory path. Scan the rewritten publication history again and report the result to the owner.
   - The owner performs the initial publish/history replacement personally. If the remote already holds the original history, this initial rewrite may require a non-fast-forward replacement; finish that exceptional owner-controlled migration **before enabling the routine main `pre-push` non-fast-forward restriction**. There is no ongoing force-push exception once normal PR operation begins.

   The history rewrite changes commit IDs. Therefore the migrated Phase 0 row's condition that `f8481bbe` be an ancestor of `origin/main` no longer describes completion; report that mismatch rather than editing the row.

Create `tests/test_pr_landing.py`. It uses scratch Git repositories and worktrees with a fake `gh` on `PATH`, and covers at least:

- main path authorization with/without a real nonempty trailing `Owner-words:` trailer; a missing, empty or body-only marker does not authorize an out-of-scope change; in-scope commits need no trailer;
- `docs/failures/*.md` creation allowed; rewriting or deleting an existing failure record rejected **with and without a trailer**; `docs/failures/collected.jsonl` byte-prefix append allowed and rewrite/truncation rejected **with and without a trailer**;
- `docs/human-input.jsonl` adding a line and rewriting an existing line in place allowed without a trailer, alone and together with `docs/TODO.jsonl`; removing a line, deleting the file, changing an existing record's identity, reordering records, or replacing one existing identity while retaining the line count rejected **with and without a trailer**;
- `docs/TODO.done.jsonl` an actual byte-prefix append allowed without a trailer, alone and together with `docs/TODO.jsonl`; editing existing bytes, removing a line, truncating, or deleting the file rejected **with and without a trailer**;
- both hook sets execute the required checkers on main and a separate lane worktree, including an older lane checkout; missing checker, missing/invalid config in an enabled repo and attempted config deletion fail closed; the existing controller/`resolve_input`/`withdraw_input`/sweep commit shapes remain permitted;
- `pre-push` rejecting deletion/non-fast-forward remote-main updates and unauthorized direct-main commits while permitting attested legacy integration and correctly not treating fetched remote PR history as an ordinary local direct commit; the literal `--force` flag cannot be inferred from standard hook input;
- settings refusals for missing/unreadable config in an enabled repository and unknown service;
- readiness status attached to exactly the checked head; item 6 rejects a non-affirmative/withdrawn `LANDING` answer, wrong PR/repository/lane/base, moved head and incorrect/missing `farm/acceptance` at that SHA;
- the successful two-command flow first propagates the committed `LANDING` record to remote main, then tests the candidate based on that remote head, merges using exactly the approved `gh pr merge` arguments, verifies the merge commit and fast-forwards local main; divergence, moved base, changed tree, closed-unmerged PR, timeout and already-merged readback are not reported as an unqualified success;
- an unchanged PR head with a changed main base invalidates the previous acceptance candidate, including when Git reports no text conflict; the test asserts the documented detection/reporting boundary rather than an impossible atomicity guarantee.

These local tests verify the configured workflow and fake-GitHub command behavior; they do not by themselves prove live GitHub privileges, owner publication, or the absence of a race that the remote API cannot preclude.

## Owned paths

- `.agent-harness.json`
- `.gitignore`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-015947.md`
- `docs/failures/f-ah-20261005-112323.md`
- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261010-113020.md`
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
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261021-184124.md`
- `docs/failures/f-ah-20261021-184453.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-150249.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193839.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-033534.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-125736.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-200529.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-031836.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-020241.md`
- `docs/failures/f-ah-20261028-025721.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-031544.md`
- `docs/failures/f-ah-20261028-031622.md`
- `docs/failures/f-ah-20261028-031940.md`
- `docs/failures/f-ah-20261028-033905.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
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
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/attest.py`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/hookcheck.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/faults.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/global/reference/governance-todo.md`
- `harness/hooks/exec_guard.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_failure_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks-global/commit-msg`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks-global/pre-push`
- `scripts/git-hooks-global/reference-transaction`
- `scripts/git-hooks/commit-msg`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/pre-push`
- `scripts/git-hooks/reference-transaction`
- `scripts/governance_gate.py`
- `scripts/hook_probe.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`
- `tests/test_pr_landing.py`

Generated by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -c 'import subprocess as s,sys;sys.exit(any(s.run(c.split()).returncode for c in ["python3 -m pytest -q tests/test_pr_landing.py tests/test_failure_guards.py","python3 scripts/check_failure_records.py","python3 scripts/todo_v3.py validate --spec docs/specs/inv-pr-landing6.md"]))'`

## Non-goals

- Implementing Bitbucket or another hosting service. Only the setting's format must allow one later.
- A fine-grained/dedicated token; the owner revoked P6.
- Batch preflight (phase 2) or separate credentials per actor (phase 3); these remain later rows.
- Release-stage checks, CI-required checks, or GitHub branch protection (free-plan responses returned 403).
- New fields in failure records or human-input records, or a new approval/authentication scheme for `Owner-words:`.
- Claiming that client-side hooks cannot be deliberately bypassed, or that GitHub's head-only merge precondition atomically freezes the base branch.

## Execution notes

Owned paths re-derived on readmission: Owner approved adding .agent-harness.json, scripts/repo_policy.py, tests/test_pr_landing.py (入れてOK/) and scripts/git-hooks/pre-commit, scripts/git-hooks/commit-msg, scripts/git-hooks-global/commit-msg (OK) to Owned paths; the Finished list moves into Scope and Scope names the three hook files.


Implementation in lane 172119-2: `.agent-harness.json` and `scripts/repo_policy.py`
share committed settings, staged/candidate record checks and direct-main path
checks across both hook sets. The reference transaction also checks the final
commit parent/message, including amendments, and judges every first-parent
commit a ref update introduces. Committed decision records stay append-only
under the existing ledger guard rather than a separate rule. The installer uses an absolute
common hook path and verifies every worktree; copied global dispatchers resolve
shared sources instead of depending on a lane's files. Existing development
checks and the leak gate remain in the route.

Readiness assembles the PR body from records and has the read-only outside
check's machinery, run by `round.py --pr-body-check` with the body task in place
of the commit task, check it against the diff and records before anything is
pushed (design L2); findings leave the lane unpublished. `outside_check.py`
itself is unchanged, since it is outside Owned paths.
It then posts `farm/acceptance` at the reviewed head and opens the lane PR,
or updates an earlier head's PR body.
Round reports present the two owner commands. `resolve-input` commits LANDING
answers; integration publishes that answer, checks the exact remote-base
candidate, requests one head-matched merge, then checks its actual parents/tree.
A durable local journal supports readback after ambiguous responses. The base
race remains detectable rather than atomically preventable. A readiness that
opens no PR registers no LANDING request. Fast-forwarding main to a tip the
configured remote main already holds needs no attestation, so an ordinary
`git merge --ff-only` after a GitHub merge passes the hooks. Scope matching
does not depend on Python 3.13. The existing decision and failure guards,
including the numeric-claim gate, judge the proposed ledger blobs staged in a
private repository over the baseline, not working-tree bytes. The committed
setting is read only from HEAD and known main (`main`, or the branch `install`
records), so an unlanded lane's setting governs nothing. `pre-commit` and
`commit-msg` take HEAD's parent as the baseline only when the invoking
`git commit` carries `--amend`, read from its exact argument vector so a message
word is never taken for the flag. A legacy integration record becomes durable
only when its reference transaction commits. Configured `--check-only` runs only the trial merge and earlier rows'
acceptance, as for the controller's recheck; the landing reruns the lane's own. Merged recovery leaves local main behind until
the merge verifies; a candidate build first fast-forwards local main to its
remote base, so a send-back names the base that failed. Before confirmation, a
local non-fast-forward rewrite of main in a checkout still before Phase 0 is
deferred like its push; ordinary commits are judged as before. A proposal deleting the
committed decision ledger is judged with its directory kept, so the record
check refuses the loss instead of skipping an absent ledger. On main, only the
configured remote main and the old tip hold existing history, so a fast-forward to
a pushed lane branch is still judged as direct commits. Hook verification requires every
hook, reference-transaction included, to call the policy, and skips a
prunable worktree; an unconfigured repository runs the decision guard once,
at pre-commit, only where a ledger exists. Hooks that delegate the leak gate to
the policy keep the leak mark `git_gate.py` and the leak-check doctor read. A
copy of `todo_v3.py` without `repo_policy.py` reads plain `main` unless the
repository holds the setting, which it then refuses.

Rollout is not completed by this lane. The HEAD publication-history scan found
25 findings in 15,762 scan records (including deleted test files and commit
metadata); its scanner also reported 42 binary skips. No shared history, remote,
or other worktree was changed. The two historical home-path records still need
the exceptional history rewrite. Several finding paths are outside this lane's
Owned paths. The current installed machine hooks do not yet resolve the new
policy or provide commit-msg. Before confirmation, only a checkout that
tracks no remote ref (a single-branch clone tracks one) may create or replace it; since GitHub already holds the
original history, the owner first runs `scripts/repo_policy.py
begin-publication` in the checkout performing the rewritten publication. A
fresh clone of the published repository has the routine restrictions at once.
After the publication, run
`scripts/repo_policy.py confirm-publication` with every published ref, which
ends that exception, then `scripts/repo_policy.py install` from main.
Installation refuses to enable routine push restrictions before that
confirmation.

The literal migration prerequisite also needs controller attention: 040111-1
was closed with an abandoned-commit record, while 040111-2 and 160258-1 have
legacy merge commits. PR publication gates only on the owner's confirmed Phase 0
publication, which follows the migration; it names no repository's lanes
and needs no ancestry from the lane, whose reachable history is scanned
before its push.
The controller owns the superseding decision unit and shared-hook rollout. The
old Phase 0 row's f8481bbe ancestry condition will no longer identify completion
after rewriting history; this lane leaves that row unchanged.

Validation: after rejoining main at 1e9acbbf, the specified Acceptance
passed (145 tests; FAILURES-OK 211; SPEC-OK), as did the earlier
acceptance of t-ah-20261029-010701. The related harness/farm/herdr guard suites passed 104 tests;
skill validation passed all 9 skills; the tests evidence ledger and diff
whitespace check passed. These local checks do not certify live GitHub
privileges, initial publication, or completion of the rollout steps above.

Reconciliation 73912bc13b7722a966ecd839bb603e4e62b9de9f t-ah-20261028-172119 DONE: Landed 172119-2 at d8aba5e944f6d7fe3da60736d99f4ea902d6aa2a

