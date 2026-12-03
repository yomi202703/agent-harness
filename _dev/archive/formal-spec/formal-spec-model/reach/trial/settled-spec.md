# settled

## Scope

1. `scripts/investigate.py state --name NAME` takes a third state,
   `settled`, beside `escalation` and `checking`. `settled` declares that the
   agent has no question for the owner and that the Spec is the one the last
   completed review read. Inside `accepting_bare`, which holds the
   investigation's lock for the whole of reading, comparing and writing
   `status.json` as it does for the other two states, it refuses, exits
   non-zero and leaves `status.json` unchanged in each of these cases, checked
   in this order and refused for the first that holds, with a refusal message
   that names the case and the agent's next step. The refusal goes out as
   every refusal of `scripts/investigate.py` does: `ERROR investigation
   refused: MESSAGE` on stderr and exit status 1:
   - the `bare` record's state is `failed`: the message says the last review
     failed, gives each attempt's reason as the record's `failed` list holds
     it, and says that the agent reports the failure to the owner and waits
     for the owner's word to run the review again;
   - `status.json` holds no `bare` record: the message says no review of the
     Spec has completed and that `checking` starts one, or reports one
     already running;
   - `require_reviewed_spec`, called with `review_spec` of the current Spec
     and the `bare` record exactly as `adopt` calls it, refuses: the message
     says the Spec differs from the Spec the completed review read and that
     `checking` starts its review, or reports one already running.

   A `bare` record is written only when a review ends, and its state is
   `completed` or `failed`; `checking` writes none.

   Whether a review is running does not enter the decision: a running review
   leaves the `bare` record of the review before it in place until it
   records its own result, and its `[review] ` message, delivered after that,
   sets `escalation` as today.

   When none of these refuses, it records `agent_state` `settled` in
   `status.json`, starts nothing and prints `{"state": "settled"}`.
   `require_reviewed_spec` compares only the sha256 of the rendered Spec that
   `review_spec` returns with the review record's `spec_sha256`, which the
   review took of the same rendering; it does not read the review's
   findings, so a Spec whose completed review had findings the owner left as
   they are passes it. Nothing outside `scripts/investigate.py` reads `agent_state`, for a
   decision or for display; inside it, `state` and the delivery of a
   review's message (`notify`) only write it, and `settled` is a record of
   what the agent declared. Because it calls the same
   `review_spec` and `require_reviewed_spec` as `investigate.py adopt` and
   also requires a completed review, every Spec `settled` accepts passes
   `investigate.py adopt`'s own check. The Supervisor's later refusals of an
   adoption (`harness/farm/adopt.py`: an idea row depending on rows not done,
   a row already admitted, a refused admit) stay as they are and are not
   checked by `settled`.
2. The investigate agent's brief (`ROLE` in `scripts/investigate.py`) tells
   the agent which of the three states to set:
   - `escalation` when it has a question for the owner;
   - `settled` first whenever it has none, whether or not it has edited the
     Spec, except while it waits for a running review's `[review] ` message
     and after a failed review, both below, so that the comparison in
     `settled`, not the agent's memory of its edits and `[review] `
     messages, decides whether a review is needed. When
     `settled` refuses, the agent does the next step the refusal message
     names: it reports a failed review to the owner and sets `escalation`,
     and otherwise runs `checking`;
   - `checking` when a refused `settled` names it, or when the owner says to
     run a review again after a failed one. When `checking` prints
     `{"state": "running"}`, it has started no second review, as today.
     After `checking` starts a review or reports one running, the agent sets
     no state until that review's `[review] ` message arrives, except
     `escalation` when it has a question for the owner. When `checking`
     prints `{"state": "form"}`, the agent fixes the breaks it names and
     tries `settled` again, or runs `checking` again when it ran `checking`
     directly to run a failed review again on the owner's word; it asks the
     owner and sets `escalation` only when a fix needs the owner's decision.

   Starting a review is not a question for the owner: once the Spec holds
   every change the owner has decided, the agent tries `settled` as above
   without asking the owner anything, and a Spec changed since the last
   completed review reaches `checking` through the refusal. While a review
   runs, the agent waits for its message as above, and after a failed review
   it waits for the owner's word, below.

   In a turn where the agent sets a state, it decides the state from what it
   tells the owner in that turn and sets it at the end of the turn. When `settled` is refused and the agent
   runs `checking`, the only text after that last state command is one line
   telling the owner that the Spec had changed or had no completed review and
   what `checking` printed: that a review has started or that one is already
   running. A message that asks the owner anything, a request to confirm, an
   offer to change something if the owner wants it otherwise and a question
   whether to start a review included, is a question: the agent sets
   `escalation` for that turn. The agent does not write into the Spec,
   as settled, a choice it is asking the owner about until the owner has
   answered.

   A `[review] ` message that says the review failed arrives after the
   review's own attempts (`BARE_ATTEMPTS`) have all failed. The agent does
   not ask whether to run the review again: it reports the failure to the
   owner with each attempt's reason, tells the owner to say when the cause is
   dealt with and the review should run, and sets `escalation`. When the
   owner says to run it, the agent runs `checking` directly, without
   `settled`. Until then the agent sets neither `settled` nor `checking`,
   the rule to try `settled` first included, whatever else the owner and it
   do meanwhile, Spec edits the owner asks for included, and the
   investigation stays in `escalation`.

   When the owner answers a review's finding without asking for the Spec's
   text to change now, excluding the behaviour the finding raises included,
   the agent does not change the Spec for that answer at that time,
   `## Non-goals` included. When the agent next edits the Spec for another
   reason, it records in `## Non-goals`, in that edit, every exclusion of
   behaviour the owner has settled that way that `## Non-goals` does not yet
   hold, so the review that edit leads to reads them. An answer that leaves a
   finding as it is without excluding any behaviour, such as one on a
   conflict between passages or a writing rule, is recorded nowhere. A
   question other than a review's finding that the owner settles by leaving
   the matter out of the work is recorded in `## Non-goals` when the owner
   settles it, as today.
   Removed from `ROLE`: the two-state instruction ("When you have a question
   for the owner, run ... escalation; when you have none, run ...
   checking.") and the unrestricted wording of the Non-goals rule ("When the
   owner settles a question by leaving the matter out of the work, record the
   exclusion in `## Non-goals`.").
3. The module docstring of `scripts/investigate.py` describes the three
   states, replacing its two-state sentence ("The agent's part is to set a
   state: `state --name NAME escalation` when it has a question for the
   owner, ... and `state --name NAME checking` when it has none, ..."),
   which is removed. The `state` subcommand's choices `("escalation",
   "checking")` are replaced by `("escalation", "checking", "settled")`.
   No `.md` file outside `docs/specs/` and `_dev/` describes the agent's
   states or the brief's Non-goals rule, so none is rewritten.

## Non-goals

- `adopt` does not read `agent_state`: what it refuses stays what
  `require_reviewed_spec` refuses, whatever state the agent last set.
- Nothing clears or rewrites a recorded `settled` when the Spec is edited
  after it, and `settled` records no sha256 or other mark of the Spec it was
  set for.
- Nothing checks mechanically whether the agent's message asks the owner
  something while it sets `checking` or `settled`, such as a Stop hook
  reading the agent's last message; the brief alone tells the agent.
- `checking` is not refused by whether the owner has typed anything since
  the last `[review] ` message, and nothing reads the agent's session
  transcript.
- An exclusion the owner settles by leaving a review's finding as it is is
  not made to reach the Spec that `adopt` admits. When the agent makes no
  later edit to the Spec before adoption, that exclusion stays outside the
  Spec: the reviewer's finding stays in `bare-history.json` and the owner's
  answer only in the agent's conversation.
- Nothing keeps the answers waiting for the agent's next edit to the Spec
  outside the agent's conversation, or recovers one lost there, as when the
  conversation is summarized or the session resumed; nothing keeps a later
  review from raising again a finding the owner left as it is.
- No limit on the number of reviews of one investigation and no state for a
  failed review are added; a failure stays recorded in the `bare` record of
  `status.json` as today.
- No way to review again a Spec unchanged since its completed review is
  added: a review stands for the sha256 of the rendered Spec alone, and a
  change to the writing rules or to the review's own text does not void it.
- `settled` starts no review and records nothing besides `agent_state`: no
  finding, answer or decision; a review's findings stay in
  `bare-history.json` as today.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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

## Follow-ups

- In the investigations run after this work lands, check that an owner's
  answer leaving a review's finding as it is leads the agent to set
  `settled` without editing the Spec, so that `/adopt` is not refused for a
  Spec that differs from the reviewed one; file each contradiction as a
  failure.
- In the investigations run after this work lands, check that the agent
  tries `settled`, and reaches `checking` through its refusal, without asking
  the owner whether to start a review once the Spec holds every change the
  owner decided; file each contradiction as a failure.
