# Self-model contract

## Evidence levels

Use independent contexts as the unit of replication. A context is independent when the task, domain, or interaction goal differs enough that the same local explanation would not automatically recur.

| Tier | Minimum evidence | Meaning |
|---|---|---|
| `OBSERVED` | One directly supported event | No generalization |
| `CANDIDATE` | Repetition within one context, or one strong cross-context hint | Worth testing |
| `PROVISIONAL` | At least two independent contexts plus an explicit rival explanation | Recurring tendency is plausible |
| `SUPPORTED` | At least three independent contexts, a counterexample search, and a stated falsifier | Safe to use as a working model, not a permanent identity |
| `HOLD` | Evidence is confounded, contradictory, or too thin | Do not promote |

User confirmation can strengthen scope and interpretation, but cannot replace behavioral replication.

## Required feature record

Each feature must contain:

```yaml
id: semantic-closure-before-progress
status: PROVISIONAL
definition: observable if-then formulation
scope: contexts where the formulation is expected
utility: what this tendency enables
cost: what it can delay or distort
support:
  - independent context and source reference
counterevidence:
  - context where the tendency did not appear
alternatives:
  - tutor failure, knowledge gap, state, or environment explanation
falsifier: evidence that would materially weaken the feature
next_test: smallest observation that separates the leading explanations
updated_at: YYYY-MM-DD
```

## Confound audit

Before calling something user-derived, ask:

1. Did the model or tutor omit a prerequisite, purpose, or definition?
2. Was the user tired, rushed, interrupted, or under delivery pressure?
3. Was the task unusually ambiguous or technically unfamiliar?
4. Did an interface or output-format failure cause the behavior?
5. Would most users reasonably react the same way?
6. Is the supposed feature only a restatement of the user's instruction?

If yes, narrow the scope or mark `HOLD`.

## Distinctiveness test

A useful self-model feature is not merely common human behavior. It identifies a repeatable threshold, transition, or tradeoff, for example:

- the precise condition that stops progression;
- what representation triggers rapid revision;
- when a task turns into system redesign;
- which kinds of uncertainty are tolerated and which are not;
- how the same mechanism produces both advantage and cost.

Do not claim population-level uniqueness without comparison data. Say "recurs across this user's contexts" rather than "rare among people".
