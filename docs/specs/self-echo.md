# self-echo

## Aim

A text the board writes for what an agent did, an answer or a correction it
gave with `supervisor.py answer` or an item it raised with `board up`, is
written under that agent and is not for it, as a post on the board is
already not for its writer; so an agent is not told it has unread texts when
the only new text is what it just did itself.

## Repository

~/harness/agent-harness

## Scope

What was, read 2026-12-15 on main e4a9ef323:

- `board_record_answer` in `harness/supervisor/board_farm.py` wrote the
  first answer with author `system`, for every participant of the thread
  but those `board_first_reached` names; `board_correct` wrote a correction
  with author `system` for every participant and every recipient of the
  first answer. `answer` in `harness/supervisor/supervisor.py` handed over
  a request of kind `answer` with the repository, the item id and the words
  alone, so who ran it was recorded nowhere. In the thread of ask-scope,
  text 3 (item be7ebfbf460df14eb0a5) was answered by the ask-scope agent
  and written for it, under "answer by the Supervisor".
- `board_record_item` wrote an item's text with author `system` for the
  work's agent whenever the item is not kept, also when that agent raised
  the item with `board up`. In the thread of self-wait, text 6 (item
  3b19960a3260fe9e6f1e, raised by the self-wait agent for the main session)
  was written for the self-wait agent.
- A post already carries its writer: `post` in `scripts/board_service.py`
  writes the caller's key as author and removes it from the recipients, as
  `up` with `--item` does for an addition.

What is, with item N1 of `## Narrow path` landed:

1. `supervisor.py answer` asks the Supervisor, through the `board`
   operation with the command `author`, who its caller is: the participant
   key of an investigate agent or a worker, as `board_caller` and
   `caller_key` give it, or `main` for any other session it identifies. It
   hands that over as the request's `author`; when the Supervisor does not
   answer or cannot tell the caller, the request has no `author`.
2. When the Supervisor serves the first answer to a pending item, it writes
   the request's `author`, when there is one, to
   `_dev/farm/controller/answers/ID.author` before it records the answer,
   so it holds across a restart of the Supervisor. The file is written
   whole and then renamed into place (`replace_whole` of
   `scripts/records.py`), so a write cut short leaves no part of it. The
   lane's material holds that file beside `ID.txt`, and the end of the
   lane removes it.
3. The answer's text in the thread has as author the content of that file,
   or `system` when there is none, and is for the recipients of before
   less that author. A correction is written under its request's `author`,
   or `system`, for the recipients of before less that author.
4. The text of an item that `board up` raised has as author the agent who
   raised it, and is for the work's agent only when that agent is not the
   one who raised it. The answer to that item is for the one who raised it,
   as before.
5. The board paragraph of `README.md` says that a text is written under the
   one who gave it and is not for that one, and that an answer whose caller
   the Supervisor cannot tell is written under the Supervisor.
6. Nothing else changes: the answer resumes the lane, the worker the first
   answer reached stays out of the recipients, `supervisor.py answer` exits,
   and an item raised by a worker or a round is written for the work's
   agent, as before.

## Verification

- Test: An investigate agent started as `investigate.py start` starts it,
  kept on a lane, answers an ESCALATION item of that lane with
  `supervisor.py answer`; the thread's answer text has that agent's key as
  author, `board read --unread` by that agent gives no text and no notice
  names the thread for it, and another participant reads it as "answer by
  investigation" and the agent's name. The same holds for a correction that
  agent gives.
- Test: An investigate agent's `board up` with no `--item` makes an item
  whose text in its thread is under that agent and for no one; `board read
  --unread` by that agent gives no text until the main session answers the
  item, and then gives the answer.
- Test: An answer by the main session is written with author `main` for
  every participant it was for before; an answer handed over while the
  Supervisor is not running is written with author `system` for the
  recipients of before.
- Test: Restarting the Supervisor between recording an answer to its item
  and writing its text to the thread leaves the text written under the
  caller who answered.
- Test: A property-based test: for sequences of posts, `up`, answers and
  corrections by callers drawn from the participants, the main session and
  a caller the Supervisor cannot tell, checked over many reproducibly
  generated sequences with a result that depends neither on chance nor on
  how fast the test runs, driving the board's functions and the serving of
  answer requests in one process with no running Supervisor (with
  Hypothesis: derandomized, its example database off and no deadline), no
  text is for its author, and every other recipient is the one the rules
  before N1 give.

## Preconditions

## Narrow path

### N1

- change: `supervisor.py answer` hands over who ran it, asked of the
  Supervisor through a new `board` command `author`; the farm keeps it in
  `_dev/farm/controller/answers/ID.author`; the answer, a correction and
  the text of an item raised with `board up` are written under the one who
  gave them and not for that one; the lane's material holds and removes the
  `.author` file; `README.md` says so. Thirty-five lines over
  `harness/supervisor/supervisor.py`, `harness/supervisor/farm.py`,
  `harness/supervisor/board_farm.py`, `harness/farm/row_material.py` and
  `README.md`.
- reason: The owner asked on 2026-12-15 that it go by the narrow path, the
  change being small. It changes only the author and recipients of board
  texts and adds one field to a request; when the caller cannot be told,
  every text is written as before. The investigate agent ran the script on
  copies of main e4a9ef323 on 2026-12-15: the board tests passed on both;
  the common check passed whole on the copy before the `README.md` edit was
  added to the script, and on the copy of the final script failed only
  `test_the_codex_forms_check_does_not_pass_on_the_shell_before_it_execs_the_command`
  of `tests/test_codex_forms_check.py`, which failed once and passed twice
  in three runs on main without the change. The lane adds the tests of
  Verification.
- script: _dev/explore/self-echo/narrow_answer_author.py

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

- Changing who a text is for, beyond leaving out its author.
- Changing the notice, its interval, or `board read`.

## Execution notes

- Main already held N1 (merge bb667eb38) when the lane opened, so the lane changed no code. Its work was the Verification, run as disposable checks, not committed as permanent tests: the brief says a Spec's item is no ground for a permanent test, and no defect turned up to ground one. N1's note "The lane adds the tests of Verification" and that rule disagree; the rule was followed.
- Checked in one process with the real `Supervisor.board` (caller identification), `supervisor.py answer`, the real registry store, `Farm.serve_answer`, `Farm.serve_board_up`, `board_sync`, `board_service` and `board_store`, in a temporary repository and state directory. Not checked: a live Supervisor, or an agent started by `investigate.py start`; the session binding was stubbed (`identify`, `holds_session`, `agent_session`).
- Results on the landed code: each of the first four Tests passes, and the property test (Hypothesis, derandomized, no example database, no deadline, 60 sequences of up to 14 steps over posts, items raised by the system, the investigate agent and a worker, and answers or corrections by the investigate agent, a worker, the main session and an unidentified caller) passes. All seven checks fail on the five files as of be8d60418, before N1.
- `ID.author` is written before the answer is recorded, so an answer whose recording raised (blank words, which `resolve_input` refuses) left the file naming its caller, and a later answer with no author, as one handed over while the Supervisor does not run, was written under that caller and not for it. The fixing review of round 1 reproduced this in `tests/test_board_answer_author.py` (RED/GREEN in `tests/EVIDENCE.jsonl`) and made `Farm.serve_answer` remove a held `ID.author` when the request carries no author.
- Round 2's fixing review: the lane tests `board_up_self` and `author_property` failed on 6e2bba43f because the farm writes an item's evidence through `shared()`, with the home folder as `~`, while board keys hold the absolute repository path; so `board_record_item` wrote the text of an item an agent raised with `board up` for that agent (Scope 4), and `board_first_reached` named a worker the first answer reached by a key no participant matches, so the answer was written for that worker too (Scope 6). Both now read the author with the home folder expanded (105598ee8). The five lane tests and the common check pass on that commit.
