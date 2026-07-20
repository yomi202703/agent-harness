# Integration ownership

## Handoff chain

`stream` (seed) -> `grill` (shape) -> plan (phases) -> repo TODO (executable slice) -> repo STATUS (observed state) -> repo decisions (durable rule).

Each arrow is a handoff, not a copy. A seed that has been shaped no longer belongs to stream, and stream does not follow it downstream. When a captured idea is ready for grill, name the idea ID and switch skills rather than continuing in the capsule.

## grill and plan

Treat grill and plan as external artifacts. Store a reference containing repo, topic, artifact path, state, and optional revision. Do not copy or edit their contents.

stream owns rough ideas that have no home yet, and nothing after that. grill owns design questions and the implementation plan. The plan owns phases, dependencies, acceptance criteria, and failure alternatives. Repo TODO owns the currently executable slice. Repo STATUS owns observed execution state. Target-scoped decisions own durable current rules.

The adapter must tolerate either `grill/<topic>/PLAN.md` or `plan/<topic>.md` until the grill contract settles.

`grill-probe` checks, in order, `grill/<topic>/PLAN.md`, `plan/<topic>.md`, and `grill/<topic>.md`. It reports fingerprints without writing to the repo. An absent artifact resolves to the preferred capsule path but remains a reference only.

## Repo tasks

Every task has an owner:

- `personal`: personal-ops may change state.
- `repo`: personal-ops stores an external reference and observed mirror state only.

Refuse ordinary state mutation for repo-owned tasks. This prevents personal-ops and repo TODO from becoming competing writers.

## logic and Ivy

logic is a derived visualization of status, plan, and decisions. Ivy is a reading and annotation surface. Neither owns personal-ops state.

## Live integration gate

Develop and test outside `~/.claude`. Install the skill and hooks only after concurrent grill, global CLAUDE, Ivy, and rika-chan changes are committed and their final paths are re-read.
