# forum-fix

## Aim

Two leftovers of agent-forum are fixed on main: the board sweep no longer
raises a TypeError when it asks whether an investigate agent's conversation
was moved, and an investigate agent's start brief names how it hands the main
session other work that is its own matter. The owner, 2026-12-16, asked that
the small leftovers be fixed by the main session's narrow path
(「細かいのはmainnarrowでゴリゴリ解決していきたいね」), and of the brief chose
that such work be recorded as a candidate row (「candidate行にする」).

What stands today, read on main f4ba29196:

- `board_moved` of `harness/supervisor/board_farm.py` is defined as
  `board_moved(self, herdr, status)`, and its body does not use `status`.
  `board_tell_agent` calls it with `herdr` and `status`; `board_gone` calls it
  with `herdr` alone, so for a recipient of kind `inv` whose agent is alive,
  `board_gone` raises `TypeError: BoardWork.board_moved() missing 1 required
  positional argument: 'status'`. `sweep` of `scripts/board_store.py` calls
  `board_gone` for each recipient with texts unread; the Supervisor's
  `piece` catches the error and writes it under `farm: board sweep:` in
  `~/.local/state/agent-harness/supervisor/serve.err`, where it stands once,
  so that sweep pass ends there. Calling `BoardWork.board_gone` on main for
  such a recipient, with the agent alive and its `herdr` holding
  `host_agent`, raises that error.
- `ROLE` of `scripts/investigate.py`, the role part of an investigate
  agent's start brief, no longer names `scripts/inv NAME send`; agent-forum
  replaced it with `scripts/board up` for what waits on an event or cannot
  be done from the investigation. `git grep` outside `docs/` and `tests/`
  finds no `send --to`, `inv NAME send`, `investigation_send` or
  `lane-send`. The same brief still says that other work that is its own
  matter the agent sends to the main session with its understanding of it,
  for the owner to start with `/main inv`, and names no means to send it;
  `board post --to main` is refused because the main session is no
  participant of an investigation's thread. The investigation paragraph of
  `README.md` says the same. `harness/global/CLAUDE.md` has every agent
  record what it would offer as an idea row as a row of status `candidate`
  with `todo_v3.py candidate`, and the main session takes candidates in
  with `/main sort`.

## Repository

~/harness/agent-harness

## Scope

What is, with items N1 and N2 of `## Narrow path` landed:

1. `board_moved` of `harness/supervisor/board_farm.py` takes `herdr` alone,
   and `board_tell_agent` and `board_gone` both call it so. For a recipient of
   kind `inv`, `board_gone` returns whether the agent is not alive or its
   conversation was moved, as `board_moved` judges it, without raising.
2. `ROLE` of `scripts/investigate.py` says that other work that is its own
   matter the agent records, with its understanding of it, as a candidate
   row with `python3 TODO candidate --summary TEXT` run in its working
   directory, the main checkout, for the owner to take up with `/main sort`
   and start with `/main inv`, TODO being the absolute path of
   `scripts/todo_v3.py` of agent-harness, which `brief_text` puts in place
   of `{todo}`. The investigation paragraph of `README.md` says that such
   work the agent records, with its understanding of it, as a candidate row
   with `scripts/todo_v3.py candidate`, for the owner to take up with
   `/main sort` and start with `/main inv`.
3. Nothing else changes.

## Verification

- Test: `BoardWork.board_gone` for a recipient of kind `inv` whose agent is
  alive returns a boolean and raises nothing, both when its `herdr` holds
  `host_agent` and when `board_moved` finds a parked session for it, and
  then returns true; `board_tell_agent` for such a recipient whose
  conversation was moved tells the move once, as before.
- Test: `brief_text` gives a brief whose role names
  `python3 ROOT/scripts/todo_v3.py candidate --summary TEXT`, ROOT being the
  top of the agent-harness checkout the brief is made from, holds no
  `{todo}`, and names no `send --to`.
- Test: The repository's common check, `.agent-harness-check`, passes.

## Preconditions

## Narrow path

### N1

- change: `board_moved` of `harness/supervisor/board_farm.py` takes `herdr`
  alone, and `board_tell_inv`'s call of it drops `status`, so `board_gone`'s
  call with `herdr` alone no longer raises a TypeError. Two lines.
- reason: `status` is a parameter the body of `board_moved` never reads, so
  removing it changes nothing for the call that already worked and makes
  the other call work. The investigate agent ran the script on a copy of
  main f4ba29196 on 2026-12-16: `board_gone` for a live `inv` recipient
  raised the TypeError on main and returned false on the copy, and the
  board tests passed on it.
- script: _dev/explore/forum-fix/n1_board_moved.py

### N2

- change: `ROLE` of `scripts/investigate.py` says that other work that is
  its own matter the agent records as a candidate row with
  `python3 {todo} candidate --summary TEXT`, for `/main sort` and
  `/main inv`, and `brief_text` puts the path of `scripts/todo_v3.py` in
  place of `{todo}`; the investigation paragraph of `README.md` says the
  same. Two lines of `scripts/investigate.py` and three of `README.md`.
- reason: It changes the text of the brief and the README alone, naming the
  means the owner chose on 2026-12-16 for what the brief already has the
  agent do, a means `harness/global/CLAUDE.md` already gives every agent.
  No behaviour of a command changes.
- script: _dev/explore/forum-fix/n2_candidate_row.py

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- It does not change what `board_moved` judges, nor what the board sweep
  does with a recipient it finds gone.
- It does not change the brief of an investigation already started, nor the
  way `board up` reaches the main session.
- It does not change `todo_v3.py candidate` or `/main sort`.

## Execution notes

- N1 and N2 had already landed on main through PR #1212 (commits b85fd56f6, 30f7514d5) before this lane opened; the lane's tree holds `board_moved(self, herdr)`, the `{todo}` role text in `scripts/investigate.py`, and the matching `README.md` paragraph. No code change was needed here.
- Measured on the lane's tree: `BoardWork.board_gone` for an alive `inv` recipient returns `False` without raising when `herdr` holds `host_agent`, and returns `True` when `board_moved` finds a parked session; `brief_text` names `python3 ROOT/scripts/todo_v3.py candidate --summary TEXT`, holds no `{todo}` and no `send --to`; `.agent-harness-check` passes (49 tests).
- No permanent test was added: no defect was found beyond what the Spec describes, and a Spec item is no ground for one.
