# Active

- P1: Forward-test the new `agent-harness` canonical links and scheduled automation paths.
- P1: Fix `self_model_automation.py daily`, which fails at its `claude` CLI call with an empty
  stderr, and load the three self-model LaunchAgents. Last written observation is 2026-07-20.
  The two halves have different causes and the second is now measured: all three plists
  (`com.ivymee.personal-ops-self-model.chatgpt`, `.daily`, `.weekly`) name a script under
  `Projects/agent-harness`, which has not existed since the checkout moved to
  `harness/agent-harness`, and `launchctl` reports nothing about a plist whose program is
  absent. Re-running `install_automation.py install` rewrites all three with the current
  absolute path; do that before diagnosing the `claude` CLI failure, because a run that never
  starts cannot be the same failure as one that starts and dies.
- P1: Forward-test daily self-harness delivery, immediate approval, validation rollback, and
  the monthly correction question with natural evidence.

# Deferred

- Rename the `personal-ops-skill` package now that it holds only self-model and self-harness.
  The rename is not a `git mv`: `registry.toml` names the source path, the installed symlinks
  under `~/.agents/skills` and `~/.claude/skills` resolve through it, and both LaunchAgent
  installers write the absolute script path into their plists, so all three have to be
  reissued together. [after the retirement settles and no restore is wanted]
- Remove the dormant stream-routing measurement from `self_harness.py` (`route_stream`,
  `stream_invoked`, `stream_skill_path`, the `review`/proposal path). It is already gated off
  by `MEASURE_STREAM_AUTOROUTE`, but `stream_skill_path()` now points at a deleted file, so
  re-enabling it would fail. The doc half of the retirement was swept on 2026-08-03 and this
  half was deliberately left, because it is 16 call sites threaded through `evaluate_turns`,
  the proposal path and missed-trigger collection, with roughly a dozen test methods over it
  in `tests/test_self_harness.py`, and `skills/self-harness/SKILL.md` already tells a reader
  that `review` and `verify` return a disabled marker and why. So it is dead weight rather
  than a false statement. [when the retirement is confirmed permanent]
- Connect a second machine after a private remote is chosen.
- Integrate personal-recommender after its trace and evidence contract has a stable ownership
  boundary.
- Expand foreground-app, AFK, and CPU evidence after the time-observation policy and privacy
  boundary are accepted.
