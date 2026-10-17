# How a spec is written

## Scope

A spec under `docs/specs/` states the behaviour the finished work must have:
what is added, changed or removed, and the observable result that shows it is
complete. Scope is concrete enough to check. For a changed behaviour, it names
the relevant condition and the resulting behaviour so implementation and review
can judge the same outcome.

Steps and their order are the agent's plan unless an order is itself a contract
of the finished work. A spec has no Phase, Forbidden changes, Verification or
Authority section.

A spec has three required headings: Scope, Owned paths and Acceptance. Owned
paths lists the files or directory globs that may change. Acceptance supplies
one executable command that checks the outcome. Non-goals is included only
when a particular exclusion needs stating. New specs omit Agent discretion;
existing specs containing either optional section remain valid.

The harness-wide behaviour rule in `docs/specs/todo-v3.md` applies to every
spec. Implementation choices stay within the behaviour led to by the spec or
an existing contract.

A request for a spec describes the desired behaviour and supplies the relevant
existing contracts and context. It asks for the finished outcome, concrete
Scope, Owned paths and Acceptance. Existing implementation details are context;
they become requirements only when the adopted spec or an existing contract
leads to them. The request leaves implementation steps to the agent unless
their order is itself a required behaviour.

When an owner decision changes, the current spec reflects that decision so
agents do not have to reconcile old and new decisions. These writing rules
carry out d-ah-20261018-042132.

## Owned paths

- `docs/specs/spec-writing.md`

## Acceptance

`python3 scripts/todo_v3.py validate --spec docs/specs/spec-writing.md`

## Execution notes

Reconciliation eea54b378540b16777e79ef95e6098549bebb365 t-ah-20261018-020732 CONSOLIDATE: Carried into t-ah-20261018-042227 per d-ah-20261018-042132 Target: t-ah-20261018-042227.

