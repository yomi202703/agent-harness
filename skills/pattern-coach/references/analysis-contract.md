# Analysis contract

## Evidence order

Read the smallest sufficient layer:

1. daily or weekly review;
2. bounded personal-ops pending and routed lifecycle events for uncovered days;
3. cited source slice when a material claim needs verification;
4. raw transcript only for an explicit audit.

Do not use generated operational counts as behavioral evidence unless the question is about the storage system itself.

## Output contract

### Coverage

Name the time window, devices and surfaces represented, missing data, and whether the pack used reductions or pending-event fallback.

### Observations

Write atomic claims that a source can directly support. Attach evidence IDs. Do not combine an event with a causal explanation.

### Hypotheses

For each hypothesis include:

- confidence: low, medium, or high;
- supporting observations;
- strongest alternative explanation;
- evidence that would falsify or materially weaken it.

One session normally supports a candidate hypothesis, not a stable personal pattern. Raise confidence only with repetition across independent windows or explicit user confirmation.

### Intervention

Propose one experiment by default. State the behavior to try, duration, observable metric, expected cost, exception, and stop condition. Explain which hypothesis it tests.

### Evaluation

Compare the predeclared metric with its baseline. Include the user's subjective report. Mark the result `supported`, `mixed`, `not supported`, or `insufficient evidence`. Do not redefine success after seeing the outcome.

## Claim example

Observation: "The session introduced four new subjects after implementation began. [event-3, event-8]"

Hypothesis: "New ideas may trigger same-session execution." This remains a hypothesis because the session was explicitly authorized as exploratory.

Intervention: "For the next three sessions, capture new ideas without implementing them unless they block the current commitment."
