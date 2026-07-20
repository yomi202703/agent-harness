# Investigation contract

An investigation is a time-bounded personal question. Storage shape is in [schema.md](schema.md); this file governs interpretation. Build the evidence pack with `scripts/prepare_evidence.py`.

## Evidence order

Read the smallest sufficient layer:

1. daily or weekly review;
2. bounded personal-ops pending and routed lifecycle events for uncovered days;
3. cited source slice when a material claim needs verification;
4. raw transcript only for an explicit audit.

Do not use generated operational counts as behavioral evidence unless the question is about the storage system itself. App names, window titles, CPU use, and silence are evidence, not intention. `UserPromptSubmit -> Stop` pairs are observational agent-turn intervals, not human attention. CPU and process histories explain builds and background work; they do not measure focus.

## Output contract

Coverage: name the window, devices, surfaces, missing data, and whether the pack used reductions or the pending-event fallback. State this before interpreting anything.

Observations: atomic claims a source directly supports, each with an evidence ID. Never fuse an event with its causal explanation.

Hypotheses: at most three. Each carries confidence (low, medium, high), supporting observations, the strongest alternative explanation, and the evidence that would falsify it. One session supports a candidate, not a stable pattern; raise confidence only on repetition across independent windows or explicit user confirmation.

Experiment: one by default, never more than three. State the behavior, duration, observable metric, expected cost, exception, stop condition, and which hypothesis it tests.

Evaluation: compare the predeclared metric with its baseline, include the user's subjective report, and mark the result `supported`, `mixed`, `not supported`, or `insufficient evidence`. Do not redefine success after seeing the outcome.

Keep fact, inference, recommendation, and user report visibly separate throughout.

## Experiment policy

Prefer changes to gates and environment over judgments about motivation. Good experiments are one behavior at a time, three sessions or seven days by default, reversible without cleanup, measurable from already-collected data, and allowed to fail without creating backlog. Useful classes: capture-only gates, work-in-progress limits, notification boundaries, explicit switch decisions, protected recovery time, shorter review cadence.

Do not prescribe a permanent routine from one observation, and do not fill all calendar-free time. Distinguish calendar-free, physically available, focus-capable, and allocatable time.

An accepted experiment lives in the investigation's `EXPERIMENT.md` with hypothesis, baseline, intervention, metric, start, planned end, exception, and stop condition. Move the investigation to `resolved/` only after recording the result and the user's report.

## Privacy boundary

Behavioral telemetry may expose credentials, private conversations, health information, client names, and browsing. Minimize collection before improving analysis.

- Prefer app name and browser domain over full window title and URL.
- Redact secrets before evidence enters the pack.
- Exclude password managers, private browsing, financial, health, and explicitly excluded apps by default.
- Apply a retention period to raw activity; retain reductions longer.
- Never upload or browse private telemetry to answer an analysis request.
- Do not quote sensitive text when a hash, category, or short paraphrase supports the claim.

## Claim example

Observation: "The session introduced four new subjects after implementation began. [event-3, event-8]"

Hypothesis: "New ideas may trigger same-session execution." It stays a hypothesis because the session was explicitly authorized as exploratory.

Experiment: "For the next three sessions, capture new ideas without implementing them unless they block the current commitment."
