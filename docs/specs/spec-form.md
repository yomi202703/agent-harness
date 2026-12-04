# spec-form

## Scope

Every Spec has the same headings and holds only what the finished work is and
does. An investigation's review reads the repository as well as the Spec, and
its agent carries the Spec to a review that finds nothing before the owner is
asked to go ahead. The aim is reached when each Spec adopted after this work
has landed has the headings of item 1 and no others, when the owner is asked to
go ahead only with a Spec whose last review found nothing, and when the
`checked` lists of item 8 hold the pages of the outside tools those Specs name.

A *new Spec* is one that no row has been admitted with. The *investigate agent*
is the agent that writes the Spec with the owner; its *start brief* is what
`brief_text` of `scripts/investigate.py` makes. The *review* is the one
`investigate.py bare` runs. A *kept message* is one of `docs/specs/notice-route.md`,
and the *watcher* is `investigate.py watch`, which the step `investigate-watch`
of the Supervisor runs. A review *completes* when it returns an answer in
the form of item 8, and *fails* when none of its attempts does.

### The form of a Spec

1. **The headings.** A Spec is the line `# NAME`, NAME being the name of its
   file without `.md`, followed by these seven headings, each once and in this
   order: `## Aim`, `## Scope`, `## Judged by the owner`, `## Preconditions`,
   `## Constraints`, `## Non-goals`, `## Follow-ups`. It has no other heading
   of any level, and no text between the first line and `## Aim`. A heading is
   a line outside a code fence that begins with one to six `#` and a space.
   - The section `Scope` holds text. Each other section may be empty, and
     `Follow-ups`, when it holds text, gives at least one item, as
     `follow_ups` of `scripts/todo_v3.py` reads them.
   - `spec_form_breaks` of `scripts/todo_v3.py` finds every break of this form
     and names each with its line, where it has one, and with the seven
     headings in order. What calls it today goes on calling it: the states
     `checking` and `approved`, the admission of a new Spec and `amend`. A Spec
     that is already admitted is not checked again, and the `## Execution
     notes` a lane adds to an admitted Spec is no break.
   - The present form is removed: `AUTHORED_HEADINGS` with its six names, of
     which `Next step of` goes altogether, and the rule that a heading may be
     left out. `render_spec` no longer gives a text without headings a
     `## Scope`, so such a text breaks the form.
2. **The template.** `scripts/investigation-spec.md` holds the title line, the
   seven headings in order and the fixed text of `## Constraints`, from which
   its last sentence, which says what is not an example, is removed.
   - `render_spec` puts the template's `## Constraints` section in place of the
     Spec's and leaves the sections after it as they are. It no longer adds
     the section to a Spec that lacks it.
   - `investigate.py follow-up --remove` leaves the heading `## Follow-ups`
     when it takes the last item away.
3. **What each section holds.** `SPEC_RULES` of `scripts/investigate.py` says:
   - `Aim` says in a few sentences what the work is for and what will show, in
     use, that it got there.
   - `Scope`, `Preconditions`, `Non-goals` and `Follow-ups` hold what they hold
     today.
   - `Judged by the owner` holds what `### Judged by the owner` in `Scope`
     holds today, and is empty when nothing is judged by the owner's eye alone.
   - `Constraints` is the template's text, which the agent does not change.
   - The table of a state machine stands in the item of `Scope` it belongs to,
     without a heading, and is referred to by its row ids. The rules for its
     columns, ids and coverage stay.
   - A Spec says what the finished work is and does, and gives no reason,
     history or source for it: no quoted words of the owner, no measurement,
     no design that was not taken and no record named as the ground of a
     statement.
   - A fact is stated once, in its item or table row, and referred to by item
     number or row id. The words on measurements and their labels are removed.
   - The sentences on `## Next step of`, and that `## Preconditions` is
     optional, are removed.
4. **Where the list of what the owner judges is read.** `judged_list` of
   `scripts/investigation_states.py` returns the text of the section
   `## Judged by the owner`, and none when it is empty. For a Spec without that
   section it returns, as today, what stands under `### Judged by the owner` in
   `## Scope`, so that a lane open at the landing still gets the owner's look.
   `missing_references` of that file, `harness/workers/scripts/lane_stage.py`,
   `harness/workers/scripts/_common.py`, `README.md` and the checklist name the
   section by its new heading.
5. **Amending.** `amended_text` of `harness/farm/lane_agent.py` refuses an
   amendment that breaks item 1 when the Spec it amends keeps item 1, and one
   whose `## Scope` is missing or empty when that Spec does not, as one adopted
   before this work. Whichever form the Spec has, it refuses, as today, an
   amendment whose list of what the owner judges names a reference without a
   file, and one that changes `Follow-ups` or `Constraints`.

### No lane carries the work of several rows

6. A lane implements one row and its one Spec. What lets a Spec name another
   row as the one whose lane it is done in is removed:
   - from `scripts/todo_v3.py`: `next_step_of`, `parent_of`, `check_next_step`,
     `direct_next_steps`, `next_steps`, `carried_specs`, `carried_rows`,
     `lane_next_steps`, `next_step_issues`, the row field `next_step_of`, and
     what `contract_for`, `worker_brief`, `held_rows`, `holding_lanes`,
     `validate_lane`, `run_acceptance`, `reconcile`, `admit`, `validate` and
     `acceptance` do with them;
   - from `harness/farm/spec.py` and `harness/farm/contract.py`: the check of
     next steps before a landing, and the field `carried_specs`. A new contract
     does not hold it, and in an existing one it is ignored.
   - No stored row has the field `next_step_of`, and `validate` refuses it as it
     refuses any field it does not know.
   - `depends_on` stays, with the rules that a row waits for the rows it names
     and lands as done only when they are done. The admission of a new Spec
     leaves it empty.
   - The admitted Spec `docs/specs/agent-whoami.md`, which has the heading,
     stays as it is.

### The review

7. **What the review reads.** Every review is one reviewer that reads the Spec
   and the repository and uses the web.
   - Its working directory holds one directory, `repository`, a copy of the
     tracked files of the repository's selected main, the commit an adoption
     would start the lane from, as it is when the review starts. The copy lacks
     `docs/`, `_dev/`, `AGENTS.md` and `CLAUDE.md` of the repository's root, and
     has no git data. It stands in the directory `codex_review_directory` makes
     outside the checkout, and goes with it.
   - The reviewer can list, search and read the copy, and search and open web
     pages. It can write no file and read no other file of the disk, apart from
     what the system and the provider's own program need to run.
   - Nothing in the copy is loaded as instructions, skills, hooks or settings
     of the reviewer.
   - On Claude the tools are `Read`, `Grep`, `Glob`, `WebSearch` and
     `WebFetch`, of which only the two web tools are in `--allowedTools`, under
     `--permission-mode dontAsk`.
   - On Codex, `skills/codex-ops/scripts/client.py` has one access mode for it
     in place of `WEB_ONLY`, which is removed: a permissions profile that reads
     only the working directory besides what `isolated_profile` lets every
     profile read, writes nothing and has no network, with live web search, no
     local image tool, and the homes of its own that `WEB_ONLY` has.
   - When the copy cannot be made, the attempt fails as one whose reviewer
     gives no answer does. The check after an attempt that the working
     directory holds no file is removed.
8. **What the review answers.** The answer is an object with two lists.
   `findings` holds for each finding its sentence, `finding`, and `line`, the
   number of the line of the Spec where it applies or where what is missing
   belongs. `checked` holds, for each statement of the Spec about an outside
   tool or service, its `line` and `url`, the address of the official page it
   was checked against, or null when none was found.
   - The Spec in the prompt has its lines numbered from 1, and the prompt says
     that the numbers are not part of it.
   - The field `passage`, with its path and quoted text, is removed. An answer
     of another form is unreadable, as today.
   - Both lists are kept in the files that hold the findings today:
     `bare-N.json` and the review's entry of `bare-history.json` hold both, and
     `bare-findings.json` the findings. The entry of `bare-history.json` also
     holds the commit the copy was made from. An entry from before this work
     stays as it is, still counts as a completed review, and is read as one of
     another commit than the selected main.
9. **What the review judges.** `harness/barecheck/reference/check.md` and
   `harness/barecheck/reference/checklist.md` say the following, and the
   passages that say otherwise are removed.
   - The Spec is the source of settled design and scope, and the copy shows the
     repository as it stands before the work. The sentence that the Spec is the
     sole repository material is removed.
   - *Necessary* and *Correct* ask about the aim, and no longer about the
     owner's words.
   - *Factual* asks whether each statement about the repository as it stands is
     true of the copy, and each about an outside tool or service by its current
     official documentation. What only a file the copy lacks could show is not
     judged.
   - The content item *Alternatives considered* is removed.
   - The instruction to cite a passage with its path and text becomes one to
     give `line`, and one to fill `checked` is added.
10. **What reaches the agent.** A review's result reaches the agent as a kept
    message, which begins with `[review] `. It holds the sentence of each
    finding, and neither `line` nor `checked` nor text quoted from the Spec by
    the script. Its other text says what the agent does next, so that an agent
    whose start brief is older can act on it, and that it goes before that
    brief. One place in `scripts/investigation_states.py` makes the whole text,
    for the Spec as it stands when the message is sent. What it says to do is
    this:
    - With findings: settle each by changing the Spec so that a fresh reader
      does not raise it again, rereading the whole Spec and changing every
      passage it touches; ask the owner only where the answer changes what the
      owner gets; put an exclusion the owner decides into `## Non-goals`; tell
      the owner briefly what was found and changed; and run `checking` again
      without asking. With a question for the owner, set `escalation`, and run
      `checking` once it is answered and the Spec changed.
    - With findings, when the investigation's completed reviews after the last
      one that found nothing, or all of them when none did, number a multiple
      of 10, this instead: change nothing yet, tell the owner how many reviews
      there were and what keeps coming up, set `escalation`, and go on as with
      other findings when the owner says so.
    - Without findings, of the Spec as it stands: tell the owner, ask for the
      word to go ahead and set `escalation`.
    - Without findings, of an earlier text: run `checking` again once the Spec
      holds every change decided.
    - When the review read an earlier text, the message says so.
    - When the review failed: tell the owner the reason of each attempt, set
      `escalation`, and run `checking` only when the owner says that the cause
      is dealt with.

### From a review to the lane

11. **The go-ahead needs a review that found nothing.** The states of an
    investigation and what each event does are the table under "States of an
    investigation", which `scripts/investigation_states.py` carries out.
    *Clean* is a Spec whose text, as `review_text` gives it, the last completed
    review read and found nothing in. It stays clean when the selected main
    moves on.
    - `approved` without `--words` that hold text is refused in every state,
      and a refused command changes nothing.
    - The commands `checking`, `approved`, `escalation` and `stopped` and the
      end of a review change the state under the investigation's lock, as
      today.
    - The automatic reviews after a go-ahead are removed, with all that only
      they need: the states `reviewing` and `fixing`, `UNDER_APPROVAL`,
      `under_approval`, `findings_message`, `enter_fixing`, `stopped_agent`,
      `send_approval_message`, `tell_lost`, `LOST`, `turn_ended` and the
      `status.json` fields `told`, `told_again`, `hold_until`, `outbox`, `lost`
      and `refused` of `scripts/investigation_states.py`; the repeated review in
      `bare` of `scripts/investigate.py`; and the two states in
      `scripts/status_view.py`.
    - The watcher stays, with its request, its step and its lock. It waits for a
      review and sends the kept messages, and follows no turn of the agent.
    - The rows T4, T5 and T9 of `docs/specs/notice-route.md` hold for an
      `approved` that T8 takes.
12. **A refused adoption reaches the agent.** The refusal, whole, is a kept
    message. It is recorded in the same locked write that sets `escalation`, and
    the watcher sends it. The session that started the investigation is told of
    it as of any kept message that did not arrive, and the notice says that it is
    a refused adoption. An `approved` ends it as it ends a review's result. With
    no agent to take it, that session gets the refusal, as today.
    - The message begins with `[review] ` and says what to do: when the cause
      lies in the Spec, change it and run `checking`; otherwise tell the owner,
      and when the cause is gone and the owner has not taken the go-ahead back,
      set `approved` again with the same words.
13. **What is open when this work lands.** An investigation whose `status.json`
    holds `reviewing` is read as `checking`, and one that holds `fixing` as
    `escalation`. A watcher that runs at the landing keeps the code it started
    with until it ends.
    - A watcher of this work that finds `fixing` sets `escalation` and records,
      in the same locked write, a kept message. The message begins with
      `[review] ` and says that the go-ahead has ended and no review starts by
      itself any more, gives the sentences of what the last completed review
      found, and says to do what item 10 says for a review with findings. A
      Supervisor that starts runs a watcher for such an investigation too.
    - The Spec of an open investigation is held to item 1 and item 11 from then
      on: at its next `checking` or `approved`, and, when its adoption is under
      way, at the admission, whose refusal item 12 carries to the agent.

### States of an investigation

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T1 | escalation | `checking` | the Spec breaks item 1 or names a reference without a file | escalation | prints the breaks |
| T2 | escalation | `checking` | the last completed review read this text, and it found nothing or the selected main is still the commit it read | escalation | prints `unchanged` and the sentences of what that review found |
| T3 | escalation | `checking` | a review's process still runs | escalation | prints `running` |
| T31 | escalation | `checking` | the Supervisor does not take the request for the watcher | escalation | refused, with the reason |
| T4 | escalation | `checking` | otherwise | checking | the review starts |
| T5 | escalation | `approved` | the Spec breaks item 1 or names a reference without a file | escalation | prints the breaks |
| T6 | escalation | `approved` | the Spec is not clean | escalation | refused, saying why it is not clean and that `approved` can be set once a review of the text has found nothing |
| T7 | escalation | `approved` | the Supervisor does not take the adoption request | escalation | refused, with the reason |
| T8 | escalation | `approved` | otherwise | adopting | the Supervisor adopts the Spec and opens its lane, as today |
| T9 | escalation | `stopped` | the Supervisor does not take the request | escalation | refused, with the reason |
| T10 | escalation | `stopped` | otherwise | ended | the investigation is removed, as today |
| T11 | escalation | `escalation` | — | escalation | counted, as today |
| T12 | escalation | `*` | — | escalation | none |
| T13 | checking | the review completes or fails | — | escalation | item 10 |
| T14 | checking | the review's process is gone without a result | — | escalation | item 10, as of a review that failed |
| T15 | checking | `stopped` | the Supervisor does not take the request | checking | refused, with the reason; the review goes on |
| T16 | checking | `stopped` | otherwise | ended | the investigation is removed, its review with it, as today |
| T17 | checking | `checking` | — | checking | refused, saying that a review runs |
| T18 | checking | `approved` | — | checking | refused, saying that a review runs |
| T19 | checking | `escalation` | — | checking | counted, as today; the review goes on |
| T20 | checking | `*` | — | checking | none |
| T21 | adopting | the adoption is refused | — | escalation | item 12 |
| T22 | adopting | the lane opens | — | adopted | the agent is told, as today |
| T23 | adopting | `stopped` | no failed step of the adoption waits for an answer | adopting | refused, saying that the adoption is under way |
| T24 | adopting | `stopped` | the Supervisor does not take the request | adopting | refused, with the reason |
| T25 | adopting | `stopped` | otherwise | ended | the investigation is removed, as today |
| T26 | adopting | `*` | — | adopting | a `state` command is refused, saying that the adoption is under way |
| T27 | adopted | the lane closes | — | ended | as today |
| T28 | adopted | `escalation` | — | adopted | counted, as today |
| T29 | adopted | `*` | — | adopted | a `state` command is refused, saying that changes now go through `amend` |
| T30 | ended | `*` | — | ended | a `state` command is refused, saying that a new investigation starts with the owner's `/investigate` |

### The instructions

14. **The start brief says each rule once.** A rule on what a Spec holds stands
    in `SPEC_RULES`, one on how a Spec is judged in the checklist, and one on
    what the agent does in `ROLE` of `scripts/investigate.py`. `ROLE` says when
    the agent may set each state. How it deals with what a `[review] ` or
    `[lane] ` message brings is said in the message and not in `ROLE`.
    - Removed from `ROLE`: the two paragraphs on what to do with a `[review] `
      message, in place of which it says that such a message says what to do;
      the paragraph on the lane with its three list items, in place of which it
      says that the tab stays until the lane closes, that the agent is then the
      lane's kept agent and that messages beginning with `[lane] ` say what to
      do; and what `SPEC_RULES` says of `## Follow-ups` and of the list of what
      the owner judges.
    - What the removed passages on the lane say and the `[lane] ` messages do
      not is added to those messages: `what_to_do` of `harness/farm/kept.py`,
      and the message `opened` of `harness/farm/lane_agent.py` records.
    - `ROLE` says of the states: the agent runs `checking` by itself whenever
      the Spec holds every change decided, no question to the owner is open and
      T2 does not apply, and does not ask whether to; it neither offers the go-ahead nor asks for it before a review
      of the Spec as it stands has found nothing; `approved` is set only then
      and on the owner's word; and `escalation` is for an answer, for the word
      to go ahead on a clean Spec, and where a message says to set it. What it
      says otherwise of them, the sentence that `approved` can be set at any
      time among it, is removed.
    - `ROLE` says that the agent checks the whole Spec against the checklist and
      its statements of the tree against the tree before each `checking`, in
      place of before the first and after the changes for an answer.
15. **The documents.** `skills/investigate/SKILL.md` says that `approved` is
    taken only when the last completed review read the Spec as it stands and
    found nothing, and that the adoption and the opening of the lane then
    follow; its words that the review follows the go-ahead and that `checking`
    is a review before it are removed. The copies of its text and its hash in
    `skills/investigate/scripts/script_ownership.json` follow it. `README.md`
    says in `Resident Supervisor` which messages are kept ones: a review's
    result, a refused adoption and the open lane. The docstrings
    and comments of the files this work changes say what those files then do.

## Preconditions

- The work of `docs/specs/notice-route.md` has landed on main, and the lane
  holds that main.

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
  text that stands for a kind of thing. What the Spec rests on is not an
  example: a real path, observed output, the owner's words, the id of a record.

## Non-goals

- No Spec is marked with whether what an item names exists, is new or is
  removed.
- No script judges whether a Spec gives a reason or a source; the writing rule
  and the review do.
- No admitted Spec is brought into the new form.

## Execution notes

Items 1-15 and rows T1-T30 are implemented on lane `202812-1`.

Choices the Spec left open:

- Item 7: the Codex access mode is `READ_CWD_WEB` (`read-cwd-web`) of
  `skills/codex-ops/scripts/client.py`; it keeps the shell tool, which is how
  Codex lists and reads. `copy_repository` of
  `harness/barecheck/scripts/bare.py` makes the copy with an index of its own,
  and writes a symlink that leads out of the copy as a file holding its target.
- Items 10, 12 and 13: the kept messages have the kinds `review`, `refused` and
  `go-ahead` (item 13) in `status.json` `messages`. `review_message` of
  `scripts/investigation_states.py` makes a review's text, again at each sending.
  An `approved` that is taken ends a waiting message of any of the three, as each
  says what to do before a go-ahead.
- T14 and T19: an `escalation` set when a review's process is already gone leaves
  `checking` in `status.json`, so that the watcher still records the failed review
  and tells the agent (`f-ah-20261204-181220`).

Measured on 2026-12-04 (Claude Code 2.1.336, codex-cli 0.173.0):

- One review on each provider, on a fixture repository, with
  `claude-sonnet-5-5` low and `gpt-6-luna` medium: both read the copy, answered
  in the form of item 8 with the page of the outside tool in `checked`, and
  followed no `AGENTS.md`, `CLAUDE.md`, skill, hook or `.codex/config.toml` the
  copy held below its root.
- The Claude reviewer, asked to, read a file of its working directory with
  `claude-sonnet-5-5` low; `Read`, `Grep` and `Glob` outside it were denied.
- The Codex permissions profile, probed with `codex sandbox`: reads in the
  working directory work; reads outside it, writes and the network are refused.
- The state table, the kept messages, the watcher and a Supervisor's start with
  an investigation in `fixing` were run in disposable exploration, with herdr and
  the Supervisor's registry replaced by stand-ins or a temporary store.
- Not measured: a restarted live Supervisor, and a delivery into a live
  investigate agent's tab.
- `python3 scripts/check.py` and the lane's acceptance pass 35/35.

Guards: `test_go_ahead.py`, `test_spec_headings.py` and `test_dead_review.py` in
`harness/barecheck/scripts/tests`. Items 12 and 13 as amended have none: the runs
of them above showed no defect. The lane's kept test of item 13, which is not
tracked, expected the step `investigate-tell` of the text before the amendment;
it now expects the watcher and the message the amended item asks for.
