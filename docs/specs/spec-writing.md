# How a spec is written

## Scope

Decide how a spec under docs/specs/ is written, and how the controller asks for one, and record it as a spec the owner can adopt. The owner wrote 「やっぱspecの書き方自体を変える必要がある。specの書き方を考えるtodoを残して」.

Observed on 2026-10-18, as material for the decision:

- The chatgpt-app redesign spec (`_dev/plan/chatgpt-app-redesign-spec.md`, adopted 2026-10-17) told the implementation to keep the reply history proof (lines 30, 132) and listed "Replacing the current history-proof model with a less strict one" as a non-goal (line 1401). That proof had come in on 2026-10-10 (6be527ae, c9c7a377) with no decision unit found for it. The controller's request to ChatGPT had listed it among existing guards by risk, without asking whether it was needed. The owner later wrote 「私がchatgptでmessageを編集することなど、ない.」, which leaves the proof nothing to guard.
- The same spec added an owner hold and an owner resolution action for uncertain sends (lines 414-426, 538-554). The owner later wrote 「送信がそもそもとまることを想定すること自体がおかしい」 and 「chatgptapp自体に承認なんてどうでもいい。あとから画面はいくらでも開けるから」.
- The implementation added a typed confirmation to the resolution action that no spec line asks for (ask.py `resolve_attempt`, commit 7e66752d), and no reviewer or outside check flagged it.
- In lane quotes-whole-tree the spec's "free text stays refused" was read two opposite ways by the outside check and by a fixing reviewer.

Done when docs/specs/spec-writing.md states the rules for writing a spec and for requesting one, ready for the owner to adopt.

## Owned paths

- `docs/specs/spec-writing.md`

## Acceptance

`python3 scripts/todo_v3.py validate --spec docs/specs/spec-writing.md`

## Non-goals

No change to docs/specs/todo-v3.md or any other adopted spec until the owner adopts the result. No new validator or gate.

## Agent discretion

Apply docs/specs/todo-v3.md: decide the content and report choices.

## Execution notes

Reconciliation eea54b378540b16777e79ef95e6098549bebb365 t-ah-20261018-020732 CONSOLIDATE: Carried into t-ah-20261018-042227 per d-ah-20261018-042132 Target: t-ah-20261018-042227.

