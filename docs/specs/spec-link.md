# spec-link

## Aim

When the owner and an investigate agent notice, in the middle of one
investigation, that its Spec belongs together with another one, they link the
two there, and when they notice that a part of it can be made in parallel, they
split the part off into an investigation of its own. From then on each agent,
and each worker that implements one of the Specs, knows which Specs belong to
its own and where each stands at the moment.

The aim is reached when parts of one system are worked in linked
investigations and no lane of theirs stops because two of their Specs
contradict each other. A question of a lane's worker or a failure record that
names such a contradiction shows that it is not. The repository's common check
cannot show that a live agent gets a message of item 1 or 8, that a split opens a
tab, or that the landing of a split investigation's lane reaches the main
session; the first link, the first landing of a linked Spec and the first split
after this work lands show them.

## Scope

An *investigation* is what `scripts/investigate.py start`, or `spin-off` of
item 3, starts: one Spec, one *agent* in its own tab, and a directory
`_dev/explore/NAME/` in the main checkout with its `status.json`. Its state is
the one `current` of `scripts/investigation_states.py` gives. It *has ended* when
`over` of that file says so, as for one given up, one whose idea row is dropped
and one whose lane has closed, or when its directory is gone. The *main session*
of an investigation is the session `origin` of that file gives for it. A *kept
message* is one that file records under `messages` in `status.json` and the
Supervisor sends once the agent is free.

1. **Linking two investigations.** `investigate.py link --name NAME --with
   OTHER` links two investigations of one repository. The agent of NAME runs it
   when the owner has said so in its tab.
   - The links of a repository are kept in one record, `_dev/explore/links.json`
     of its main checkout. Each link holds the two names and, when the owner has
     said so, which of the two lands first. A repository without the file has no
     links.
   - Each change of the record is made under a lock of its own, from reading it to
     replacing the file as a whole. A record that cannot be read is named as the
     error: the commands of items 1 to 3 and `start` then change nothing, and the
     text of item 5 says that the links could not be read.
   - `--first` is given the name of the one of the two that lands first, or
     `none`, which takes the order back. A run without it leaves the order as it
     is.
   - The run refuses, and changes nothing, when one of the two does not exist or
     has ended, when both names are the same, when `--first` is given anything
     else, and when the Supervisor does not take the request to send the message.
     In every other state the two can be linked, with a lane open too, and so can
     the investigations that run when this work lands.
   - The *message of a link* says that the two are linked, gives the `links`
     command of item 2 for the one who reads it, and says what item 6 has an
     agent do with a linked Spec, so that an agent whose start brief is older can
     act on it. A run that does not refuse prints it for the agent of NAME and
     records it for the agent of OTHER as a kept message that begins with
     `[link] `.
   - That kept message is sent in every state in which the investigation has not
     ended, and an `approved` does not end it. When it does not arrive, OTHER's
     main session is told so as of any kept message, and the notice says that it
     is the message of a link and with which investigation.
   - The link is written before the kept message is recorded. A run killed
     between the two is made good by running it again.
   - The table gives the states of the link of two names. It is *linked* while
     the record holds it and *none* otherwise.

   | row | current state | event | condition | next state | action |
   | --- | --- | --- | --- | --- | --- |
   | T1 | none | `link` of the two, from either side | it refuses | none | it prints the reason |
   | T2 | none | `link` of the two, from either side | otherwise | linked | the link is written, with the order when one is given, and the message goes to both |
   | T3 | none | `spin-off` has written the `status.json` of the new one | — | linked | the link is written, without an order |
   | T4 | none | `*` | — | none | none |
   | T5 | linked | `link` of the two, from either side | it refuses | linked | it prints the reason |
   | T6 | linked | `link` of the two, from either side | otherwise | linked | the order is written when `--first` gives one or takes it back, and the message goes to both |
   | T7 | linked | `start` or `spin-off` starts an investigation under the name of one that has ended | — | none | the link is taken out of the record before the new `status.json` is written |
   | T8 | linked | `*` | — | linked | none |

2. **Finding the linked Specs.** `investigate.py links --name NAME` prints each
   linked investigation with its name, which of the two lands first when that
   is settled, and where its Spec stands when the command runs, as the first of
   these that holds. Each path is absolute.
   - *landed*, with the path of `docs/specs/OTHER.md` in the main checkout, when
     that file is there;
   - *in a lane*, with the path of `docs/specs/OTHER.md` in the lane's worktree,
     when the investigation is `adopted`;
   - *draft*, with the path `spec_file` of `scripts/investigation_states.py` gives,
     when the investigation has not ended;
   - *given up*, without a path.

   After them it prints, as not linked, each other investigation of the
   repository that has not ended, with where its Spec stands in the same words.
3. **Splitting a part off.** `investigate.py spin-off --name NAME --new NEW
   --understanding FILE --words TEXT` starts investigation NEW from the tab of
   NAME's agent, on the owner's word there. TEXT is the owner's words, and NEW's
   `status.json` keeps them.
   - The run starts NEW as `start` does, with the refusals of `start`. It also
     refuses when NAME does not exist or has ended, and when NAME has no main
     session.
   - It links NEW with NAME before NEW's agent gets its start brief. That brief
     holds the message of the link, and the run prints it for NAME's agent.
   - FILE is written by NAME's agent and takes the place of the main session's
     understanding: the owner's words on the part and the facts they lean on,
     out of the conversation in its tab. The brief says that it comes from
     NAME's agent.
   - NEW's idea row is either an existing one, given with `--idea-row ID`, or a
     new one recorded with the text given with `--summary`, as `todo_v3.py idea`
     records one. Exactly one of the two options is given. The run refuses a row
     that is the idea row of an investigation that has not ended, NAME's own
     included, and says that a part of such a row is given with `--summary`.
   - What is refused is refused before a row is recorded. When the run fails after
     a row was recorded, it prints the row's id and the reason. When NEW's
     directory is not made by then, as when the row did not land or local main did
     not follow, NEW is not started, and the run says to give the same command with
     `--idea-row` and that id in place of `--summary` once the main checkout holds
     the row. When it is made, NEW stands as an investigation whose `start` failed
     does today.
4. **The main session stays the one that is told.** An investigation started
   with `spin-off` has the main session of NAME as its own: in the `session` and
   `runtime` of its `status.json`, and as the `origin` in the ledger entry
   `harness/workers/scripts/spawn.py` writes for its tab. So the landing of its
   lane and everything else that is told to the session that started an
   investigation reaches that main session, also when NAME was itself started
   with `spin-off` and when NAME's tab has closed.
5. **The workers of a lane.** The task text of a round (`task_text` of
   `harness/workers/scripts/round.py`), which its writer and its reviewer get,
   names the Specs linked with the lane's investigation, with what item 2 prints
   of each when the text is made. It gives the `links` command, with the words
   that a Spec may have moved on since and that the command prints where it
   stands. It says that the linked Specs are there to be read, above all for what
   the worker's own Spec needs of another part, that only the worker's own Spec is
   implemented, and that a draft can still change. A lane without a linked Spec
   has no such text.
6. **What the agent does.** `ROLE` of `scripts/investigate.py` says the
   following.
   - When the owner says that the Spec belongs together with another
     investigation's, the agent links the two. When the owner says to make a
     part in an investigation of its own, the agent splits it off with item 3 and
     takes the part out of its own Spec. A part that has an item in `## Follow-ups`
     is started from the idea row the item names.
   - From the start of its Spec's adoption on, the agent takes nothing out of the
     Spec for this, an item in `## Follow-ups` included. It splits off only what
     the Spec's Scope does not hold, and tells the owner so when the owner names a
     part that the Scope holds.
   - Once, before it first runs `checking`, the agent reads the Specs that
     `links` prints as not linked. Where one changes what its own Spec changes or
     relies on, or contradicts it, the agent tells the owner what it found and
     asks whether to link the two. It links none without the owner's word.
   - It reads the linked Specs before it settles something they share with its
     own, and tells the owner where they contradict it. It changes only its own
     Spec; what is to change in a linked one the owner takes to that one's tab.
   - While a linked Spec that lands first is neither landed nor given up, the
     agent neither offers the go-ahead nor asks for it. When the owner goes ahead
     all the same, it says that the other has not landed and sets `approved` once
     the owner confirms.
   - A linked Spec is no longer waited for once the owner says that it has been
     given up, or once the order is taken back or turned round, which the message
     of the link shows through `links`. When the agent waits for no other, and the
     last completed review found nothing in its Spec as it stands, it then asks
     for the go-ahead.
   - Before it sets `stopped`, the agent names to the owner each linked
     investigation that has not ended and for which its own Spec lands first, and
     says that the owner has to say in that one's tab that this Spec is given up.
7. **A review that found nothing while another lands first.** The `[review] `
   message of a review that found nothing in the Spec as it stands, which
   `review_message` of `scripts/investigation_states.py` makes, says to ask for
   the word to go ahead. While a linked Spec that lands first is neither landed
   nor given up when the message is sent, it names that Spec instead and says to
   tell the owner that nothing was found and that the go-ahead waits until that
   Spec has landed, which item 8 tells the agent, or the owner says that it has
   been given up, and to set `escalation`. When the links cannot be read, it names
   the error instead, and says to tell the owner that nothing was found and that
   the links cannot be read, not to ask for the go-ahead until they can be, and to
   set `escalation`.
8. **The landing of a linked Spec.** When a merge that closes a lane has come to
   local main and main then holds the Spec of the lane's investigation, the agent
   of each investigation that is linked with it and has not ended is told, one
   whose lane is open included. The close of a lane whose Spec is not on main, as
   of a dropped row, is told to none of them. An investigation that is not linked
   is not told.
   - `follow_remote` of `harness/farm/integrate.py` records it as a kept message
     for each of them where it writes the lane's `LANDED` item, which stays as it
     is. The message begins with `[link] `, is sent in every state in which the
     investigation has not ended, and an `approved` does not end it. A notice that
     it did not arrive says that it is the message of a landing, and of which Spec.
   - An investigation gets one such message for a landed lane, also when
     `follow_remote` runs again for the same merge.
   - When the links cannot be read, a message cannot be recorded or the Supervisor
     does not take the request to send one, the rest of `follow_remote` goes on,
     and the problems it returns name the landed Spec and, where they are known,
     the investigations that were not told. A message that was recorded stays and
     is sent once the Supervisor next runs a watcher for that investigation, as it
     does when it starts.
   - The message names the landed Spec by its path in the main checkout, and the
     merge. It says to check whether the agent's own Spec still agrees with the
     selected main as it is then, to tell the owner the result briefly, and to do
     the following.
   - Before the adoption of its Spec has begun: when the Spec does not agree,
     correct it and have it reviewed again, asking the owner first only where the
     answer changes what the owner gets. When it agrees, the last completed
     review found nothing in the Spec as it stands and no other linked Spec that
     lands first is still to land, ask for the word to go ahead and set
     `escalation`. When it agrees otherwise, go on as before.
   - From the start of the adoption on: when the Spec does not agree, tell the
     owner what does not and what the agent would change, and run `amend` only on
     the owner's words; when `amend` says that the change takes a Spec of its own,
     tell the owner so. When it agrees, go on as before. The message stops no
     lane.
9. **A Spec holds its own part.** `SPEC_RULES` of `scripts/investigate.py` says
   that a Spec worked in parallel with others describes its own part only. What
   several parts share is defined in the Spec whose work provides it. Another
   Spec that relies on it states only what its own work needs of it, so that it
   can be built and reviewed without the other Spec.
10. **The documents.** `skills/investigate/SKILL.md` says that an investigation
    is started by the owner's `/investigate NAME` or, with `spin-off`, on the
    owner's word in an agent's tab; that the main session is told of both alike;
    and what `link` and `links` do. Its text that only `start` begins one is
    removed, and its rule that the understanding names no other row or topic
    holds for both. The copies of its text and its hash in
    `skills/investigate/scripts/script_ownership.json` follow it. `README.md`
    says under "Resident Supervisor" that for an investigation started with
    `spin-off` the session that started it is the main session of the one it came
    from, and names the messages of items 1 and 8 among the kept messages. The
    docstrings of `scripts/investigate.py` and `scripts/investigation_states.py`
    say the same, and the former no longer says that `start` alone begins an
    investigation.

## Judged by the owner

## Preconditions

- The work of `docs/specs/spec-form.md` has landed on main. Items 6, 7
  and 9 change `ROLE`, `review_message` and `SPEC_RULES` as that work leaves them.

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
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.

## Non-goals

- No agent is told when a linked Spec changes before it lands.
- No script tells an agent that a linked Spec has been given up. No agent reminds
  the owner of the investigations that wait for it when it is given up from a main
  session or its row is dropped.
- The review of an investigation reads no linked Spec.
- No part that the Scope of an adopted Spec holds is made in an investigation of
  its own.
- No script holds back an adoption or a lane until a linked Spec has landed, and
  none starts one when it has.

## Follow-ups

## Execution notes

- The record, where each Spec stands, the texts and the landing messages are in
  `scripts/investigation_links.py`; `spin-off` shares `start`'s launch in
  `scripts/investigate.py`, and `spawn.py` takes `--origin`.
- Common check: 35/35. Disposable runs on a throwaway repository, with herdr
  stubbed, covered link, links, spin-off, the review message, the task text and
  the landing messages.
- `harness/barecheck/scripts/tests/test_link_while_starting.py` guards a defect
  the review found: `start` overwrote a message kept while its agent started.
