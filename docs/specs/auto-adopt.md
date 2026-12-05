# auto-adopt

## Aim

An investigation whose review finds nothing is adopted by itself, and the state
`escalation` is the one thing that holds it back. It is reached when, in
investigations started after this work has landed, each lane opens without the
owner having been asked for the word to go ahead, and no lane opens while a
question to the owner is open or the owner has said in the tab that something is
still to be added. The repository's common check cannot show that a live
investigation goes from its review to its lane; the first one after the landing
shows it.

## Scope

An *investigation* is what `scripts/investigate.py start` or `spin-off` starts:
one Spec, one *agent* in its own tab, and a directory `_dev/explore/NAME/` in
the main checkout with its `status.json`. Its *state* is the one `current` of
`scripts/investigation_states.py` gives. A *state command* is `investigate.py
state --name NAME STATE`. A *kept message* is one that file records under
`messages` in `status.json` and the Supervisor sends once the agent is free. A
request to the Supervisor is *handed over* once `hand_over` of
`harness/supervisor/store.py` has written it, whether or not a Supervisor runs
then, and it *cannot be handed over* when that writing fails. *News* is a kept
message of a link, of the landing of a linked Spec, or of what the idea row has
gained. A Spec is *clean* when the last completed review read its text, as
`review_text` of that file gives it, and found nothing in it; it stays clean
when a review started now would be given something else to read beside it. News
is *untold* in two cases: the newest state of the idea row holds text or
failures beyond the state of it that the investigation records as known to its
agent, which is the one it was started from until news of the row is recorded;
or `standing` of `scripts/investigation_links.py` gives a linked Spec as landed,
and the investigation holds no record of a message of its landing. While the
links cannot be read, no landing is untold. A *cut-off row change* is a change
of idea rows whose run was killed and left a note, from which `complete_note` of
`scripts/todo_v3.py` completes it. A linked Spec is *waited for* when
`waited_for` of `scripts/investigation_links.py` names it; the wait for it
*ends* when it has landed, when it is given up, or when the order of the two is
taken back or turned round.

1. **What each state means.** The five states mean the following.

   | state | what it means | who acts | what ends it |
   | --- | --- | --- | --- |
   | `escalation` | The Spec is being worked on in the tab, and nothing is adopted. An investigation starts here, and it is here while a question to the owner is open, while the owner adds something, while the agent settles what a review found and while something else stands in the way of adopting a clean Spec, such as a linked one that lands first. | the agent and the owner | the agent sets `checking` once the Spec holds every change decided and no question to the owner is open, which starts a review or, for a clean Spec, the adoption, or prints what still stands in the way |
   | `checking` | A review reads the Spec. When it finds nothing in the Spec as it stands, the adoption starts by itself, unless something else stands in its way, such as a linked Spec that lands first; a message then tells the agent what it is. | the review | the review ends, a question or an addition of the owner comes up, or news comes for the agent |
   | `adopting` | The Supervisor admits the Spec and opens its lane. | the Supervisor | the lane opens, or the adoption is refused |
   | `adopted` | The lane is open. The Spec changes only through `amend`, and the agent is the lane's kept agent. | the lane | the lane closes |
   | `ended` | The lane has closed, or, in one of the states before `adopted`, the investigation was given up or its idea row dropped. | nobody | nothing; a new investigation starts with the owner's `/investigate` |

   - `scripts/investigation_states.py` holds this explanation in one place. The
     start brief holds it whole, right after the agent's role, and a state command
     that is not refused prints it for the state the investigation is then in.
   - `README.md` has the table under a heading of its own.
2. **From a review to the adoption.** `scripts/investigation_states.py` carries
   out this table. Each change of state is made under the investigation's lock.

   | row | current state | event | condition | next state | action |
   | --- | --- | --- | --- | --- | --- |
   | T1 | escalation | `checking` | a cut-off row change cannot be completed | escalation | refused, with the reason |
   | T2 | escalation | `checking` | the Spec breaks the form, as `form_breaks` finds it | escalation | prints the breaks |
   | T3 | escalation | `checking` | news has not ended, or news is untold | escalation | the untold news is recorded, and the sending of the news is asked for; prints that the agent is first given news and is to run `checking` after acting on it |
   | T4 | escalation | `checking` | a review runs that has not recorded its result | checking | prints that the review goes on |
   | T5 | escalation | `checking` | the Spec is clean, and a linked Spec is waited for or the links cannot be read | escalation | prints the Specs waited for, or the error |
   | T6 | escalation | `checking` | the Spec is clean, and the adoption request cannot be handed over | escalation | refused, with the reason |
   | T7 | escalation | `checking` | the Spec is clean | adopting | item 3 |
   | T8 | escalation | `checking` | the last completed review read this text, and a review started now would be given nothing else than it was, as `checking` judges that today | escalation | prints `unchanged` and the sentences of what that review found |
   | T9 | escalation | `checking` | the process of a review that has recorded its result has not ended | escalation | prints `running` and that `checking` is to be run again |
   | T10 | escalation | `checking` | the request for the watcher cannot be handed over | escalation | refused, with the reason |
   | T11 | escalation | `checking` | otherwise | checking | the review starts |
   | T12 | escalation | `stopped` | the request to remove the investigation cannot be handed over | escalation | refused, with the reason |
   | T13 | escalation | `stopped` | otherwise | ended | the investigation is removed, as today |
   | T14 | escalation | `escalation` | — | escalation | counted, as today |
   | T15 | escalation | a review completes or fails, or its process is gone without a result | — | escalation | item 4 |
   | T16 | escalation | the idea row is dropped | — | ended | the investigation is removed, with a review that runs, as today |
   | T17 | escalation | `*` | — | escalation | none |
   | T18 | checking | `escalation` | — | escalation | counted, as today; the review goes on |
   | T19 | checking | news is recorded | — | escalation | the review goes on |
   | T20 | checking | the review fails, or its process is gone without a result | — | escalation | item 4 |
   | T21 | checking | the review completes | the Spec is not clean, or it breaks the form | escalation | item 4 |
   | T22 | checking | the review completes | a cut-off row change cannot be completed | escalation | item 4 |
   | T23 | checking | the review completes | news is untold | escalation | it is recorded and its sending asked for, and item 4 |
   | T24 | checking | the review completes | a linked Spec is waited for, or the links cannot be read | escalation | item 4 |
   | T25 | checking | the review completes | the adoption request cannot be handed over | escalation | item 4 |
   | T26 | checking | the review completes | otherwise | adopting | item 3 |
   | T27 | checking | `checking` | — | checking | refused, saying that a review runs |
   | T28 | checking | `stopped` | the request to remove the investigation cannot be handed over | checking | refused, with the reason; the review goes on |
   | T29 | checking | `stopped` | otherwise | ended | the investigation is removed, its review with it, as today |
   | T30 | checking | the idea row is dropped | — | ended | the investigation is removed, its review with it, as today |
   | T31 | checking | `*` | — | checking | none |
   | T32 | adopting | the adoption is refused | — | escalation | item 5 |
   | T33 | adopting | the lane opens | — | adopted | the agent is told, as today |
   | T34 | adopting | `stopped` | no failed step of the adoption waits for an answer | adopting | refused, saying that the adoption is under way |
   | T35 | adopting | `stopped` | the request to remove the investigation cannot be handed over | adopting | refused, with the reason |
   | T36 | adopting | `stopped` | otherwise | ended | the investigation is removed, as today |
   | T37 | adopting | the idea row is dropped | — | ended | the adoption ends, and what it made is removed with the investigation, as today |
   | T38 | adopting | `*` | — | adopting | a state command is refused, saying that the adoption is under way |
   | T39 | adopted | the lane closes | — | ended | as today |
   | T40 | adopted | `escalation` | — | adopted | counted, as today |
   | T41 | adopted | `*` | — | adopted | a state command is refused, saying that changes now go through `amend` |
   | T42 | ended | `*` | — | ended | a state command is refused, saying that a new investigation starts with the owner's `/investigate` |

   - The watcher, `investigate.py watch`, waits for a review in `escalation` as
     it does in `checking`, also when a Supervisor starts.
   - `checking` in `escalation`, and a review that completes in `checking`,
     first complete a cut-off row change, before they take the investigation's
     lock.
   - Whether a landing is untold and whether a linked Spec is waited for are
     judged from one reading of where each linked Spec stands, so that one that
     lands meanwhile is either still waited for or untold.
   - From the drop of its idea row on, `current` gives `ended` for an
     investigation that was in `escalation`, `checking` or `adopting`, also
     while its material is still there.
   - When the request to send news cannot be handed over in T3 or T23, the news
     stays recorded and is sent at the next such request of the
     investigation or the next start of a Supervisor. T3 prints the reason as
     well, and that `checking` run again asks anew.
   - The state `approved` is removed and is no event of the table. Like
     `settled`, it is refused before the investigation's state is looked at, and
     the refusal says that `approved` is no state any more and that `checking`,
     run in `escalation`, adopts a clean Spec. The state command still takes the
     option `--words`, so that `approved --words TEXT` gets this refusal too, and
     does nothing else with it.
3. **The start of the adoption.** The adoption request is handed over, and the
   Supervisor adopts the Spec and opens its lane as today. While no Supervisor
   runs, the investigation stays in `adopting`, and the next one that starts
   serves the request.
   - The kept messages that a taken `approved` ends today end.
   - To every other actor the request and the state `adopting` are one step. When
     the process is killed within it, the investigation is `adopting` if the
     request was handed over; if not, it is in the state it was in, and a
     review that was being ended is one whose process is gone without a result.
   - The request holds no words of the owner. `--words` is removed from
     `todo_v3.py admit` with the refusal of a new row without it.
   - The decision unit an admission of a new Spec writes asks which
     implementation specification was adopted. Its `actor` is `agent-harness`,
     and its `basis` names the investigation and the number its
     `bare-history.json` gives the review that found nothing.
4. **What a review's message says.** A review that ends in one of the rows T15
   and T20 to T25 gives a kept message, and no other does, one run by hand that
   ends in `adopting`, `adopted` or `ended` included. The message begins with
   `[review] `, and `review_message` makes it for the Spec and the investigation
   as they are when it is sent. No text asks for the word to go ahead. For a
   failed review, one with findings and one that read an earlier text it says
   what it says today. For a clean Spec it says that the review found nothing in
   the Spec as it stands, and the first of these that holds:
   - the Spec breaks the form: the breaks, and to run `checking` once they are
     settled;
   - the links cannot be read: the error, to tell the owner, and to run
     `checking` once they can be;
   - a linked Spec is waited for: which one, to tell the owner, each way in which
     the wait ends, and to run `checking` when it has ended;
   - the review ended in T22 or T25: the reason, to tell the owner, and to run
     `checking` once the cause is gone;
   - otherwise: to act first on a message of news that comes with it, where one
     does, and to run `checking` once no question to the owner is open and the
     Spec holds every change decided, and that this adopts the Spec without
     another review when its text is unchanged.
5. **A refused adoption.** Its message says to change the Spec and run `checking`
   when the cause lies in the Spec, and otherwise to tell the owner and run
   `checking` when the cause is gone.
6. **The messages of links and of the idea row.** The message of a link, the
   message of a landing and the message of what the idea row has gained no
   longer speak of a go-ahead or of `approved`.
   - The message of a link says that a clean Spec is not adopted while a linked
     one is waited for, each way in which the wait ends, that `links` shows
     whether one is waited for, and to run `checking` when no wait is left and no
     question to the owner is open. `link` gives this message to the other agent
     and prints it for the one that ran it, also when it changes only the order.
   - The message of a landing says, for a Spec whose adoption has not begun, to
     correct it when it does not agree with the selected main, asking the owner
     first only where the answer changes what the owner gets, and in either case
     to run `checking` once no question to the owner is open.
   - An investigation gets one message of the landing of a Spec, whichever comes
     first: T3, T23 or the following of main that `tell_landed` of
     `scripts/investigation_links.py` is called from, which adds none when one is
     recorded. Each names the merge that brought the Spec to main.
   - The message of what the idea row has gained says to run `checking` once the
     Spec takes it into account where it bears on it, also when the Spec stays as
     it is.
7. **What the agent is told.** `ROLE` of `scripts/investigate.py` says, in place
   of what it says of `approved` and of when to run `checking`, that the agent
   neither offers the go-ahead nor asks for it, and that it runs `checking` by
   itself whenever the Spec holds every change decided and no question to the
   owner is open, also when the last completed review found nothing in this
   text, since that is what starts the adoption then. It does not run it when T8
   applies. It names the state command for `escalation` and says that the agent
   runs it before anything else when it has a question for the owner or the owner
   says in the tab, during a review, that something is to be added or to wait.
   - What `checking` prints in T4 and T11 says the same of the adoption and of
     `escalation`, so that an agent whose start brief is older can act on it.
8. **The view of the repository.** `scripts/status_view.py` lists an
   investigation in `checking` or `adopting` under `moving` and one in
   `escalation`, or without a recorded state, under `waiting_owner` with
   `escalation` in `waits_for`. The wait `go-ahead`, the wait `owner-questions`
   and the reading of `round` and `owner_questions` are removed.
9. **The documents.** `skills/investigate/SKILL.md` says in place of its text on
   `approved` that a Spec in which a review finds nothing is adopted by itself,
   that `escalation` holds it back, and that `README.md` explains the states,
   and it names that explanation among what the start brief holds; the copies of
   its text and its hash in `skills/investigate/scripts/script_ownership.json`
   follow it. `README.md` says in `Resident Supervisor` that a review whose end
   starts the adoption gives no message. The docstrings, comments and printed
   texts that speak of the owner's go-ahead in `scripts/investigate.py`,
   `scripts/investigation_states.py`, `scripts/investigation_links.py`,
   `scripts/todo_v3.py`, `scripts/land_records.py`,
   `scripts/non_grill_inventory.py`, `harness/farm/adopt.py` and
   `harness/farm/close_lane.py` say what then holds.
10. **The tests of the old rules.** Two tests are removed, each with its line in
    the `EVIDENCE.jsonl` beside it:
    `test_approved_is_taken_only_for_a_text_whose_last_review_found_nothing` of
    `harness/barecheck/scripts/tests/test_go_ahead.py`, and
    `test_null_investigation_counts_are_unreadable_not_fatal` of
    `tests/test_status_view.py`. A `status.json` that cannot be read is still
    listed as unreadable, with the rest shown.
11. **What is open when this work lands.** The rules above hold for every open
    investigation from the landing on.
    - A start brief and a message from before the landing, and a message of a
      review or watcher that runs at the landing and so keeps the code it
      started with, can still have the agent ask for the go-ahead. The `approved`
      that follows is refused as item 2 says, and `checking` then adopts the
      Spec.
    - A Supervisor that runs at the landing keeps the code it has loaded until it
      is stopped and started, which this work does not do. Until then an adoption
      it refuses still gives the message that asks for `approved`, with the same
      way on as above, and the words it passes on to `harness/farm/adopt.py` are
      not used. Everything else of this work holds without its restart.
    - An adoption under way goes on. `harness/farm/adopt.py` still takes
      `--words`, from such a Supervisor or a step held from before, and does
      nothing with it.

## Judged by the owner

## Preconditions

- The main that this work's lane opens from holds the work of
  `docs/specs/idea-flex.md`, of `docs/specs/stay-in-main.md` and of
  `docs/specs/bare-specs.md`. The lane does not open before all three have
  landed, while this Spec can be read and reviewed on a main that does not yet
  hold all of them. What this Spec says of the repository as it stands, and what
  it calls today's, is said of a main that holds all three.
- Of the work of `docs/specs/idea-flex.md` this work uses that an idea row can
  gain text and failures while an investigation runs, that its agent is told by a
  kept message, that the investigation records which state of the row its agent
  knows, and `complete_note`.
- Of the work of `docs/specs/stay-in-main.md` this work uses the short `ROLE`
  and the `[review] ` messages that do not tell the agent to run the state
  command for `escalation`.
- Of the work of `docs/specs/bare-specs.md` this work uses how `checking` tells
  whether a review started now would be given nothing else than the last
  completed one was.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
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
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.

## Non-goals

- An adoption that has begun is not taken back for what the owner says after it
  has begun, or in the moments before the agent has run the state command for
  `escalation`. Such a change goes through `amend` or a Spec of its own.
- What a review reads and judges, and the message after every tenth review with
  findings, do not change.
- The landing of a lane does not change.

## Follow-ups

## Execution notes

- The text of item 1 is `STATE_MEANINGS` in `scripts/investigation_states.py`.
  `states_explanation()` gives the start brief's section `# The states of an
  investigation`, which follows the role; `README.md` holds the same text as a
  table under `## States of an investigation`; `state_meaning()` is
  what a state command that is not refused prints as `meaning`, for the state it
  leaves the investigation in.
- `state()` carries out the rows of item 2 in this order for `checking` in
  `escalation`: `check_in_escalation` (T2, T3, T4, then, for a clean Spec, T5 to
  T7, then T8 to T11). `after_review` carries out T15 and T20 to T26. News
  recorded while a review runs (`add_message` of a link, a landing or a row)
  puts the investigation in escalation (T19).
- The adoption request is handed over before `agent_state` is written, both
  under the investigation's lock, so a process killed between them leaves the
  investigation adopting (`current` reads the held request) and one killed
  before the hand-over leaves it as it was. A review's completion that starts
  the adoption writes its result and the state in that one write.
- `status.json` keeps its `approvals` counter and a kept message its
  `approvals_at_send`; they now count the adoptions that started, and
  `ended_by` of a message ended by an adoption is `adopting`.
- An untold landing is recorded by `record_news` with the merge
  `investigation_links.landing_merge` finds: the first-parent commit of the main
  checkout that added the Spec. `tell_landing` keeps one message per landed Spec
  (it was one per lane). `links` shows `waited_for` for each linked Spec.
- `review_message` takes the investigation's `status` as a last, optional
  argument; a kept review message holds `news` (a message of news was waiting
  when it was kept) and `blocked` (the reason of T22 or T25).
- The two tests of item 10 and their lines in the two `EVIDENCE.jsonl` files
  are removed; `harness/barecheck/scripts/tests/test_go_ahead.py` held only the
  first and is removed with them. `tests/DELETED.jsonl` is not written: its
  `decision` field names a decision unit and none was recorded here.
  `test_bare_orphan_cleanup.py` held two assertions of the old `running` that T4
  changes, now `checking` for a review that has recorded no result (f-ah-20261205-140643).
- `todo_v3.admit` no longer has `basis`; `review_basis` makes it from
  `bare-history.json`: `investigation NAME, review N found nothing`.
