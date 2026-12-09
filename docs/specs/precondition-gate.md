# precondition-gate

## Aim

The links of `docs/specs/spec-link.md` are the one way an investigation waits
for another Spec to land, also when that Spec is of another repository. An
investigation linked with one that lands first is not adopted, and its lane
does not open, before that Spec is on main of its own repository; once it is,
the agent of the waiting investigation, having acted on the landing, starts one
review of its Spec without the owner's word, which leads to the adoption when
it finds nothing. In use, a link to an investigation of another repository
holds the adoption back until that Spec lands, and the owner types nothing more
for the adoption to follow.

## Scope

An *investigation*, its *agent*, a *kept message*, a *link*, *which of the two
lands first* and where a Spec *stands* are as `docs/specs/spec-link.md` has
them. A *served repository* is one whose root is a line of
`_dev/farm/repositories` in the main checkout of this repository.

1. **Linking across repositories.** `investigate.py link --name NAME --with
   OTHER --repository ROOT` links NAME of the repository the command runs in
   with OTHER of the served repository ROOT, on the owner's word in the tab of
   NAME's agent, as a link in one repository is made. `--first` takes NAME,
   OTHER or `none`, as it does today. Without `--repository` the command is
   today's.
   - The link is written in the record `_dev/explore/links.json` of the main
     checkout of both repositories. In each record the investigation of the
     other repository is named by that repository's root and its name; one of
     the same repository is named by its name, as today. A record that holds
     only links within its repository reads as it does today.
   - A run reads each root it compares, ROOT, the root it runs in and each
     line of `_dev/farm/repositories`, once with `os.stat`, and two roots are
     one repository when `os.path.samestat` says so of those two readings.
     A record names the root of another repository as the line of
     `_dev/farm/repositories` that is one repository with it. A line whose
     path `os.stat` cannot read is one repository with no root.
   - The two records are changed each under its own lock, taken in the order
     of the device and inode numbers of those readings of the two roots, so
     that two runs from either side take them in the same order. A run killed between the two writes is made good by
     running it again.
   - Beside the refusals of today, the run refuses, and changes nothing, when
     `os.stat` cannot read ROOT, naming ROOT and the error, when ROOT is not a
     served repository, and when it is the repository the command runs in.
   - The kept message of the link goes to OTHER's agent in ROOT, as it goes to
     the other agent of a link in one repository.
   - The row `Linked investigations` of `skills/investigate/SKILL.md` says that
     `--repository ROOT` links an investigation of another served repository,
     and that `links` names it with its repository.
   - When `start` or `spin-off` starts an investigation under the name of one
     that has ended (row T7 of `docs/specs/spec-link.md`), the links that name
     the ended one are taken out of the records of both repositories.
   - When `merge` moves each link of OTHER with a third investigation to NAME
     (item 7 of `docs/specs/inv-toolkit.md`), a link with an investigation of
     another repository is moved in the records of both repositories, keeping
     which lands first.
2. **Where a Spec of another repository stands.** `standing` of
   `scripts/investigation_links.py` judges a linked investigation of another
   repository against that repository's main checkout and records, as it
   judges one of its own repository. `investigate.py links --name NAME` prints
   such an investigation with the root of its repository beside its name.
3. **Waiting.** A linked investigation of another repository that lands first
   and whose Spec stands as *draft* or *in a lane* is waited for, as one of the
   same repository is: `discussed` (rows T5 to T7 of `state`) and the end of a
   review that found nothing (T24 to T26) do not adopt the Spec, and the agent
   is told which linked Specs it waits for.
4. **Told of a landing.** When the farm's follow of a repository's main sees a
   Spec land (`tell_linked` of `harness/farm/integrate.py`), every
   investigation linked with the landed one is told of it as today
   (`tell_landed` and `tell_landing`), the investigations of other
   repositories each in its own repository.
   - A linked investigation of a repository that is no longer a served
     repository, or whose root `os.stat` cannot read, is not told. The follow
     reports it, naming the link and the root, as it reports its other
     problems, and it is not one of the problems that keep `follow_remote`
     from writing the followed commit (item 5 of
     `docs/specs/landing-guard.md`): the next follow does not start again
     from the earlier followed commit for it.
   - The record of a landing message of a Spec of another repository holds
     the root of that repository beside the Spec's path, and
     `landing_recorded` and `tell_landing` of `scripts/investigation_links.py`
     match a record by both, so that the landings of two Specs of one file
     name in two repositories are two landings, each told once.
5. **One review after the landing.** A Spec whose linked Spec that lands
   first has landed after the last completed review of it started is not clean,
   whatever that review found: `discussed` does not adopt it without a review
   (T7), and starts one (T11), also when a review started now would be given
   nothing else than that review was, as when the linked Spec was given to it
   from its lane and has landed unchanged (T8 does not apply). This changes, for that case only, the Non-goal of
   `docs/specs/bare-specs.md` that a Spec in which the last completed review
   found nothing is not reviewed again because another Spec has been adopted
   since, and the meaning of a clean Spec in `docs/specs/auto-adopt.md`.
   - When an investigation is told of the landing of a linked Spec that lands
     first, of a link within its repository or across repositories, and after
     that landing no linked Spec is waited for, the same write that records the message of the landing
     gives the investigation one `discussed` allowance, as the owner's
     `/inv discussed` gives one (`docs/specs/inv-toolkit.md`), unless it holds
     one already or its reviews are automatic.
   - The message of the landing then says, beside what it says today, that this
     allowance lets the agent itself run `discussed` once, after it has acted on
     the landing as that message says and once no question to the owner is open
     and the owner has said nothing is still to be added.
   - `discussed` then goes as it goes today but for the first sentence of this
     item: news not yet ended holds it back (T3), the review starts (T11), and a
     review that finds nothing leads to the adoption (T26). No review starts by
     itself.
   - Each text that says a review or the adoption starts only on the owner's
     `/inv discussed` or `/inv auto`, or that `discussing` ends only so, also
     says that a `discussed` allowance a landing gave lets the agent run
     `discussed` once by itself, as this item says. These are, in
     `scripts/investigate.py`, the last sentence of `ROLE`; in
     `scripts/investigation_tools.py`, `MANUAL_NOW` and the text of `manual`
     in `WHAT`; in `scripts/investigation_states.py`, the
     row `discussing` of `STATE_MEANINGS`; in `README.md`, the paragraph before
     the table of states and the table's row `discussing`, which copies
     `STATE_MEANINGS`; and in `skills/investigate/SKILL.md`, the agent's role
     in the row `When to use` and the row `Owner authority`.
     `discussed_refusal` stays as it is, since `gate_discussed` prints it
     only for an investigation that holds no `discussed` allowance.
   - In `skills/investigate/scripts/script_ownership.json`, the copies in
     `caller_choices` of the rows `When to use`, `Owner authority` and
     `Linked investigations` of `skills/investigate/SKILL.md`, and its
     `reviewed_sha256`, follow that file as items 1 and 5 change it.
   - `next_step` of `scripts/investigation_tools.py`, for an investigation
     that holds a `discussed` allowance, tells the agent to run `discussed`
     itself once the condition it names holds, as it does while reviews are
     automatic.
6. **What the review reads.** `specs` of `scripts/investigation_review.py`
   gives the review a third directory, `linked`, beside `adopted` and
   `drafts`. It holds the Spec of each investigation of another repository
   linked with the reviewed one: when it stands as *landed*, read from the
   selected main of its repository; as *in a lane*, from its lane's worktree;
   as *draft*, when its `## Scope` holds text. Its file name is the last
   component of its repository's root as `os.path.realpath` resolves it,
   `--`, and its own file name.
   `harness/barecheck/reference/check.md` says that these are Specs of other
   repositories, each saying what its own repository does, landed, in a lane or
   draft as the prompt lists it; that none of them is ordered with the Specs of
   `adopted`; and that it is a finding when the Spec under review rests on what
   one of them does not say or contradicts it without saying that what it holds
   changes.

## Verification

- Test: in two repositories a test makes for itself, both served, `link
  --repository` from one links an investigation of each with the other's
  landing first; both records then hold the link, the other agent holds the
  kept message of the link, and `links` of each names the other with its
  repository. Run again with a root that is not served, or with the root of
  its own repository, it refuses and both records are as they were (item 1,
  item 2). Checked in `tests/`.
- Test: in the same two repositories, the waiting investigation, whose last
  completed review found nothing in its Spec, is not adopted by `discussed`
  nor at the end of a review that found nothing while the other's Spec stands
  as draft or in a lane, and its agent is told the Spec it waits for (item 3).
  Checked in `tests/`.
- Test: when the other's Spec is put on main and `tell_linked` runs for it, the
  waiting investigation, not automatic and whose last completed review found
  nothing, holds the kept message of the landing and one `discussed` allowance,
  and no review has started. Its agent's `discussed`, run while the message
  has not ended, is held back (T3) with a
  text that tells the agent to run `discussed` itself, not to wait for the
  owner. Once the message has ended, its agent's
  `discussed` starts a review and does not adopt the Spec, also for two
  investigations of one repository whose linked Spec was given to the last
  review from its lane and lands with the same text. When another linked
  Spec is still waited for, or the landed Spec is of a link with no order or
  of one the waiting investigation lands first in, it holds the message and
  no allowance (items 4 and 5). An investigation linked with a Spec of its
  own repository and one of the other of the same file name is told of each
  landing once (item 4). With the waiting investigation's repository taken out of
  `_dev/farm/repositories`, the follow of the other repository, run when the
  other's Spec lands, reports the link and writes the followed commit
  (item 4).
  Checked in `tests/`.
- Test: with one of the two repositories named in `_dev/farm/repositories`
  through a symbolic link, `link --repository` given another spelling of that
  root, from either side, writes one link that both records name by that line,
  and given the root it runs in by a symbolic link, it refuses (item 1).
  Given a root that does not exist it refuses, naming that root, and a line of
  `_dev/farm/repositories` whose path does not exist does not stop it: the
  link with the other repository is written as it is without that line.
  Checked in `tests/`.
- Test: `merge` of an investigation linked with one of the other repository
  leaves both records naming the merged-into investigation in its place, with
  which lands first kept (item 1). Checked in `tests/`.
- Test: the review of the waiting investigation is given the other's Spec in
  `linked`, under the name its repository's last root component, `--` and its
  file name make, once it has landed and while it is a draft with text in
  `## Scope`, and the files of `adopted` and their order are those it is given
  without the link; the prompt says what item 6 has `check.md` say (item 6).
  Checked in `tests/`.

## Preconditions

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

- No command reads `## Preconditions`, and the Spec's form is unchanged: a
  wait is a link, not a line of the Spec.
- An investigation does not wait for an idea row that no investigation holds:
  the link is made once that row's investigation has started.
- A lane that is already open is not held or parked by anything this work
  adds.

## Follow-ups

## Execution notes

- Where it is: the record, the roots and the locks, the standing, the waiting and the landing messages are in
  `scripts/investigation_links.py` (`Foreign`, `across`, `changing_many`, `tell_landed`); the allowance and the
  review after a landing in `scripts/investigation_states.py` (`add_landing`, `not_clean`, T8 of `check_in_escalation`);
  `tell_linked` and `follow_remote` in `harness/farm/integrate.py`; `linked` in `scripts/investigation_review.py`,
  `harness/barecheck/scripts/bare.py` and `harness/barecheck/reference/check.md`; the merge step in
  `scripts/investigation_merge.py`. Tests: `tests/test_precondition_gate.py`, 13 guards with RED/GREEN lines.
- A record names an investigation of another repository as `{"root": LINE, "name": NAME}`; one of the same repository
  stays a name. `first` is one of the two names, in that form.
- A review's history entry now records `started_at`, taken when `bare` starts. "Landed after the last completed
  review started" is read as: the investigation holds a landing message for the linked Spec that lands first whose `at`
  is later than that. A completed review that records no `started_at` is taken to have started before.
- `--first NAME` is refused when both investigations carry one name in their two repositories (it could name either);
  `--first none` is taken. `link --repository` also refuses when the repository it runs in is not a line of
  `_dev/farm/repositories`, since the other record could not name it.
- A review of an investigation with no linked Spec of another repository is given what it was before: `linked`
  is a key of `specs()` only when it holds a Spec, and the prompt lists it only then. The prompt lists each linked
  file with where its Spec stands.
- `tell_landed` and `tell_linked` take a list that receives the unserved-link reports; `follow_remote`
  returns them among its problems and does not count them against the followed commit.
- Common check: all of it passes, including the 13 new guards. Not measured: a live agent receiving the messages, and
  the first real link across two repositories of the farm; the owner's first such link and first landing show them.
