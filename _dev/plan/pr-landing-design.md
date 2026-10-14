# PR landing: a ready lane becomes a pull request, and the owner merges it in a landing session

Status: draft spec v0.2, 2026-10-14. v0.1 was reviewed by ChatGPT (owner-shown run, 2026-10-14), which returned a
larger "PR-first Landing Train" spec; v0.2 keeps its phase 0 and 1 and moves the rest to later rows. Settled by
d-ah-20261014-163212 and d-ah-20261014-163159; rows t-ah-20261014-163314 (phase 0), 163338 (phase 1), 163350
(phase 2), 163402 (phase 3). §9 records the owner's answers.

## 1. Owner's words

- 「あと、今後はPRを必須workflowするようにしたいです. kunchenguidを参考にしてください。」
- 「今,私がこのsessionであなたにmerge判断をせかされているこの状況を仕組かしたいということです.」
- On deferring batch landing and team readiness: 「見送る、ではなくtodoの次の段階だな.」
- On GitHub enforcement (§3): 「B. OK」 — stay on the free plan; enforcement is local.

## 2. What happens now

1. A lane passes review and `integrate.sh --check-only`.
2. The session writes a summary in chat and asks 「landing してよいですか」.
3. The owner answers in chat; the session runs `integrate.sh` (acceptance on the merge, fast-forward of local main),
   then `close_lane.py` and the done-run.

The merge decision lives only in the conversation. The owner has to answer while the session waits, every lane is a
separate prompt, and nothing outside the transcript records what was approved, at which head, on what evidence.

## 3. Measured constraints (2026-10-14, n=1 each)

- `yomi202703/agent-harness` is private on a free plan. Branch protection, rulesets and branch rules all answer 403
  "Upgrade to GitHub Pro or make this repository public". GitHub therefore cannot require a PR, a check, or refuse a
  push to main. Owner's choice: stay free (option B); every gate in this spec is local and can be bypassed by anyone
  holding the credential.
- Commit statuses can be written (`repos/.../commits/<sha>/statuses` answers). A locally run check can be shown on a PR.
- Actions is enabled, but acceptance needs this machine (real apps, local state), so no required check runs in CI.
- The `gh` credential the session and workers use is the owner's own account with admin on the repository and
  scopes `repo, workflow, delete_repo, gist, read:org`. There is no technical separation between worker, session and
  owner.
- Local main is 1021 commits ahead of `origin/main` and not diverged (fast-forward possible).

## 4. Reference

- kunchenguid's firstmate: crew hands back finished PRs; "Never merge a PR without the captain's explicit word"; the
  first mate reports "PR ready" and moves on. no-mistakes: gates run before the branch is forwarded and the PR opened.
- ChatGPT's v1.0 review: PR is the unit of understanding; ready is not approval; approval binds to a head SHA;
  failed or inconclusive never becomes pass; no silent fallback; partial landing is reported as partial.

## 5. Phase 0: migration (before any PR)

1. Leak scan of everything `origin/main..main` would publish: every commit's diff and every blob reachable from
   those commits, including files deleted since. Not only staged files.
2. The owner reads the scan result and pushes main (fast-forward). Publishing is the owner's act.
3. From then on `origin/main` is the authoritative main; local main only fast-forwards from it (§6 L6).

## 6. Phase 1: single PR landing

- **L1 Ready means a PR.** A lane is ready when its reviewer verdict is ok, every acceptance passes and
  `integrate.sh --check-only` passes. The session then pushes `lane/<lane>` and opens a PR against main with `gh`,
  naming the repository explicitly. Ready is not approval; nothing asks for a merge.
- **L2 The PR body comes from records.** A script assembles it from the row, decision and contract, the owner's
  quoted words, the reviewer verdict and findings (`review_summary.py`), acceptance receipts (name, exit, tree), and
  the diffstat. Sections: Why, Change, Verification (what each check guarantees, at which head), Limitations, Depends
  on. A section with no source says so; nothing is invented. The read-only reviewer checks the body against the diff
  and records before the lane is ready.
- **L3 Local check as a status.** The session posts the farm result as a commit status (`farm/acceptance`) on the
  PR head: success only on pass at that exact head; failure, inconclusive or not run are never success.
- **L4 Landing session.** The owner starts it when they choose ("landing して"). The session lists every ready PR
  (title, why, what was verified, what was not, head, status) and the owner names which to merge, in which order.
  For each named PR, in order: re-read the PR from GitHub; refuse if it is not open, its head differs from the listed
  head, or its status is not success at that head; rerun the farm check against current `origin/main` when main moved;
  then `gh pr merge <n> --merge --match-head-commit <sha>`. Never `--auto`, `--admin` or a squash.
- **L5 After a merge.** Read the PR state back from GitHub (a timeout is re-read, never re-sent); fast-forward local
  main from `origin/main`; `close_lane.py`; the done-run. A PR closed without merging is not landed. If a later PR in
  the session fails a check, stop there and report the partial landing as partial.
- **L6 Only this path lands.** A local pre-push hook refuses a push to `main` on the remote, and local main is
  updated only by fast-forward from `origin/main`. Both are local (§3).
- **L7 Reporting.** The session reports "PR ready: <url>" once per lane and moves on. Owner questions that are not
  merge decisions stay in chat.

Phase 1 is done when one lane goes from writer to merged PR and closed lane without a merge question in chat.

## 7. Later rows (next stages, not dropped)

- **Phase 2, batch preflight.** Speculative cumulative candidates (main+A, main+A+B, ...) checked before the landing
  session; a failed prefix blocks the rest; the owner chooses an alternative set.
- **Phase 3, team readiness.** Separate credentials per actor, a narrower worker token, evidence reachable by others,
  more than one maintainer. Branch protection becomes possible only with a paid plan or a public repository.

## 8. Not changed

- Review rounds, contracts, acceptance and `integrate.sh --check-only`.
- Irreversible acts and `left_behind` recurrences stay the owner's.
- No automatic merge.

## 9. Settled points

Owner, 2026-10-14: 「P3通さない. P5して良い. p6変えましょう」. P3: governance stays direct on main, so the pre-push
check lets a fast-forward of main through only when every new commit is governance. P5: standing permission for lane
branch pushes after the leak gate. P6: a fine-grained token from `.env`.

- **P3** Do decision units, rows and specs also go through PRs, or stay direct commits on main? ChatGPT's spec makes
  them PRs; that also stops the other session's direct commits, which L6 otherwise conflicts with.
- **P5** Pushing a lane branch to the private remote publishes it outside this machine. Does the owner give a
  standing permission for lane branches (after the leak gate), or does each push wait for the owner?
- **P6** Keep using the owner's admin credential for `gh`, or issue a narrower fine-grained token for the session
  (contents and pull requests on this repository only, no `delete_repo`)? Without protection it cannot stop a push to
  main, but it limits other damage.
