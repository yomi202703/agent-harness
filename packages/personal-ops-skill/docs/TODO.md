# Active

- P1: Forward-test the new `agent-harness` canonical links and scheduled automation paths.
- P1: Fix `self_model_automation.py daily`, which fails at its `claude` CLI call with an empty
  stderr, and load the three self-model LaunchAgents. Last written observation is 2026-07-20.
- P1: Forward-test daily self-harness delivery, immediate approval, validation rollback, and
  the monthly correction question with natural evidence.

# Deferred

- Rename the `personal-ops-skill` package now that it holds only self-model and self-harness.
  [after the retirement settles and no restore is wanted]
- Remove the dormant stream-routing measurement from `self_harness.py` (`route_stream`,
  `stream_invoked`, `stream_skill_path`, the `review`/proposal path). It is already gated off
  by `MEASURE_STREAM_AUTOROUTE`, but `stream_skill_path()` now points at a deleted file, so
  re-enabling it would fail. [when the retirement is confirmed permanent]
- Connect a second machine after a private remote is chosen.
- Integrate personal-recommender after its trace and evidence contract has a stable ownership
  boundary.
- Expand foreground-app, AFK, and CPU evidence after the time-observation policy and privacy
  boundary are accepted.
