# bare-specs

## Aim

The review of an investigation judges a Spec against what the system is already
said to do: the Specs adopted before it and the Specs of the investigations that
run beside it. It reads no code, and it also doubts the premises the Spec rests
on.

Of the reading of other Specs the aim is reached when no lane stops because its
Spec contradicts, without saying so, another Spec as its last review was given it,
of the lanes whose Spec had that review started after this work landed. A question of a
lane's worker or a failure record that names such a contradiction shows that it is
not. Of the doubts it is reached when some of them lead to a change of a Spec or to
an answer the owner had not yet given. When none of the doubts of the
investigations adopted after this work landed does, it is not. The repository's
common check cannot show that a live reviewer reads the Specs it is given; the
first finding that names another Spec, as item 3 has it, shows it.

## Scope

An *investigation* is what `scripts/investigate.py start` or `spin-off` starts,
and its *agent* is the one that writes its Spec. The *review* is the one
`investigate.py bare` runs; its instructions are `harness/barecheck/reference/check.md`
and its questions `harness/barecheck/reference/checklist.md`, the *checklist*. A
review *completes* when it returns an answer in its answer form. The *selected
main* is the commit `selected_main` of `scripts/investigate.py` gives. Where the
Spec of another investigation stands is what `standing` of
`scripts/investigation_links.py` says.

1. **What the review reads.** In every repository the reviewer's working
   directory holds Specs and nothing else, in two directories, and the reviewer
   goes on using the web.
   - `adopted` holds the *adopted Specs*. These are the `.md` files directly in
     `docs/specs/` of the selected main, without the dropped ones, and the Spec of
     each other investigation that stands *in a lane* and whose Spec the selected
     main does not hold. The *row records* are the `.json` files of `docs/rows/` on
     the selected main and those the main checkout keeps under
     `_dev/farm/records/docs/rows/`; a file of another ending is none. A row *has* a
     Spec when the field `spec` of one of its row records is the Spec's path; a row
     whose text mentions the path does not have it for that. A Spec is *dropped* when at least one row has it
     and the current state of every row that has it, by the row records, is
     `dropped`.
   - `drafts` holds the Spec of each other investigation that stands as a
     *draft* and has text under `## Scope`.
   - Each is a regular file named after its Spec, with the text the Spec has when
     the review starts. Every attempt of one review is given the same files and
     the same prompt.
   - Another investigation is left out when a file of its own cannot be read: its
     `status.json`, its Spec or, for one in a lane, a `.json` file of `docs/rows/`
     in its lane's worktree. When anything else that this item or item 2 reads
     cannot be read, as the selected main, a Spec on it, a row record or a lane
     record of the repository, the attempt fails as one whose reviewer gives no
     answer does, and its reason names what could not be read.
   - What the reviewer can do on each provider, and where its working directory
     stands, stay as they are.
   - The copy of the repository is removed: `copy_repository`, `_close_links`,
     `LEFT_OUT_DIRECTORIES` and `LEFT_OUT_FILES` of
     `harness/barecheck/scripts/bare.py`, and the test
     `test_the_reviewers_copy_leads_to_no_file_it_may_not_read` of
     `harness/barecheck/scripts/tests/test_go_ahead.py` with its line in
     `harness/barecheck/scripts/tests/EVIDENCE.jsonl`. No other test is removed.
   - A review started from an agent session, whose git commands
     `harness/git-guard/git` judges, gets its files as any other does. No skill,
     instruction, hook or setting of the checkout is loaded by the reviewer, as
     today.
2. **Which Spec holds.** The prompt lists the files of `adopted`, the one adopted
   last first, and those of `drafts`. The order of adoption is that of the file
   names of the row records, compared as text: for each Spec the first one whose
   field `spec` is the Spec's path. For a Spec in a lane, the `.json` files of
   `docs/rows/` in the worktree the Spec is read from are looked at too. The
   Specs without such a file count as adopted before all others, and among
   themselves in the order of their own file names.
3. **What the review judges.** `check.md` says what the two directories hold and
   the following, and no longer that the reviewer sees the repository as it stands
   before the work.
   - The adopted Specs together say what the system does. Where two of them
     differ, the one listed first holds, and the Spec under review is later than
     all of them.
   - A draft can still change.
   - It is a finding when the Spec under review breaks what an adopted Spec still
     says without saying that this changes, and when it and a draft contradict each
     other and neither says that what the other holds changes. To say that a
     behaviour is replaced or removed is enough; the Spec that says so need not name
     the Spec that holds it. Such a finding names the other
     Spec. The sentence of `check.md` that has the reviewer report only what the
     checklist's opening paragraph counts as a finding names these two, and in a
     doubting review the doubts of item 4, as findings besides.
   - The text on what the agent does about findings, which `findings_steps` of
     `scripts/investigation_states.py` makes, also says what to do about a
     contradiction with a draft. Unless the owner has already said which of the two
     Specs changes, the agent tells the owner of it, asks which, and changes
     nothing for it before the answer. When its own Spec is to change, it changes
     that. When the draft is to change, the owner takes that to the other
     investigation's tab, and the agent runs `checking` once the draft has changed.
     When the two investigations are not linked and the owner has not already said
     whether to link them, the agent also asks that and, if so, which lands first.
     The text gives the command `link` of `scripts/investigate.py` with its
     arguments for this, and says that the agent runs it only on the owner's word.
   - The question *Factual* of the checklist asks only whether each statement
     about an outside tool or service is true by its current official
     documentation. Its part on the repository and its last sentence are removed,
     and no question is added.
4. **Doubting the premises.** A *doubting review* is also asked to doubt what the
   Spec rests on: whether the problem it solves is the right one, whether its aim
   needs this work or a much smaller one, and whether something it takes for
   granted may not hold.
   - A review is a doubting one when no doubting review of the investigation has
     completed, and when the text under `## Aim` differs from the one the last
     completed doubting review read. No other review is asked for doubts.
   - It gives at most three doubts, the weightiest first. Each says what is taken
     for granted and what follows if it is wrong. A doubt is a finding, in the
     list `findings` with the `line` of the passage that rests on the premise.
   - The prompt of a doubting review holds the sentences of all findings of the
     investigation's completed doubting reviews, where there are any, and says to
     raise no doubt that is among them, in other words or not, and that this
     limits no other finding.
   - The instruction stands in a part of its own in `check.md`, which only the
     prompt of a doubting review holds.
   - The text of `findings_steps` also says that a doubt about a premise is
     settled when the owner has said, before or after the review, that the premise
     holds, that the Spec then needs no change for it, and that the agent asks the
     owner about a doubt that nothing the owner has said settles. Where the text
     now has the agent run `checking` after a question to the owner once it is
     answered and the Spec changed, it says: once it is answered and the Spec holds
     every change the answer asks for, which can be none.
5. **When a review runs again.** `checking` answers `unchanged`, and starts no
   review, when the last completed review read the Spec's present text and either
   found nothing or was given the same prompt and the same files as a review
   started now would be. When it cannot be told what a review started now would
   be given, the review starts. The rest of what `checking` does, and when
   `approved` is taken, stay as they are.
   - The entry of a completed review in `bare-history.json` holds what this and
     item 4 compare: a hash over the prompt and the files, and, for a doubting
     review, the text under `## Aim`. Both replace the entry's `commit`, which is
     removed there and from the review's record in `status.json`, as is
     `main_moved` of `scripts/investigation_states.py`.
   - An entry from before this work still counts as a completed review. It is
     read as one that was given something else and as no doubting review.
6. **The documents.** `check.md`, its opening paragraph included, and the
   checklist are the only `.md` files outside `docs/specs/` and `_dev/` that
   describe the copy of the repository; no text of theirs does so any more. The
   docstrings and comments of `bare.py`, `scripts/investigate.py` and
   `scripts/investigation_states.py` say what the review then reads.

## Judged by the owner

## Preconditions

- The work of `docs/specs/spec-link.md` has landed on main.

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

- No Spec is marked with whether it still holds, and no admitted Spec is changed.
- No script judges whether two Specs contradict each other.
- What the workers of a lane read and judge stays as it is.
- The review reads no decision unit, no failure record and no row.
- A Spec in which the last completed review found nothing is not reviewed again because
  another Spec has been adopted or changed since, also when the two then
  contradict each other.

## Follow-ups

## Execution notes

2026-12-05, lane 005940-1 round 1.

- What a review is given is gathered by the new
  `scripts/investigation_review.py`; `bare` and `state checking` both call it.
  A `bare-history.json` entry holds `given_sha256` and, for a doubting review
  only, `aim`. A doubt's sentence begins with `Doubt:`, and a finding names
  another Spec as `adopted/NAME.md` or `drafts/NAME.md`.
- Besides the removed test, two kept tests read the removed `repository/`
  directory and were rewritten to read the new ones, with new RED and GREEN
  evidence: the git-guard review test and the Codex checkout-skill test.
- A review or watcher process already running at the landing keeps the old
  code until it ends.
- One live review (Claude, the committed `bare` choice, a scratch repository)
  named a contradicted Spec under `adopted/` and one under `drafts/` and gave
  two doubts. No live Codex review was run.
- On this repository, with the fetch left out: 0.7 s to gather, 173 adopted
  Specs (201 on main, 30 dropped, 2 from lanes), one draft, 2.7 MB of Specs and
  a prompt of 28,000 characters.
