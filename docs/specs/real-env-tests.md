# real-env-tests

## Aim

A fault that only the environment of an agent session brings out is met by the
tests before the work lands, and each Spec says how its work is checked. The
aim is reached when the git guard refuses no harness script in use whose call
of git a kept test or a lane test had made, and when each Spec adopted after
this work has landed says under `## Verification` what is checked, where, and
whether by a test or by the owner.

## Scope

The *mark* is the environment variable `AGENT_HARNESS_GIT_GUARD` with the value
`1`. The *guard* is the script `harness/git-guard/git`, which limits the git of
a call that carries the mark in a repository whose main worktree holds
`.agent-harness.json` at its top. The *kept tests* are the tests of every suite
that `scripts/check.py` runs. The *lane tests* are the tests that the agent of
an investigation, kept in its tab while its lane is open, makes for that lane,
and that `harness/workers/scripts/lane_tests.py` runs. An *earlier Spec* is
an admitted Spec without `## Verification` (item 6). A lane keeps the kind of
Spec it was opened with.

1. **The kept tests run as an agent session does.** While a kept test runs, its
   environment holds the mark, and the first `git` on `PATH` is the guard of the
   tree the test stands in. This holds whether `scripts/check.py` starts the
   suite or it is run by itself, and whether or not the process that starts it
   has the mark. A test that needs another `git` on `PATH` sets that itself.
   - The environment is defined once, in `tests/git_fixtures.py`, and every
     suite takes it from there. The removal of the mark in `tests/conftest.py`,
     and its comment, are removed.
   - The git by which a test or its helpers set up or read their repositories
     runs without the mark. The git of the script or function under test runs
     with it, save as item 3 says.
   - The separation of the tests from the `GIT_` variables and the personal git
     configuration of the machine stays.
2. **The repositories of the kept tests are configured.** A repository that a
   kept test makes for a harness script or function to run git in holds
   `.agent-harness.json` at the top of its main worktree. A test whose subject
   is a repository without that file, or a call without the mark, sets that
   itself.
3. **Functions reached without the mark.** A kept test that calls a function
   directly calls it with the mark. The exception is a test of a use in which
   the function is reached without the mark, because a script has removed it
   before or because the Supervisor, whose environment lacks it, has started the
   script: that test starts the script as it is started in use, or calls the
   function without the mark. A
   function that is reached both with and without the mark in use may be called
   in both ways.
4. **The kept tests that fail under items 1 to 3 are repaired.** They are
   repaired in what they set up or in how they reach the script, and what they
   check stays. When a failure shows that a harness script in use is refused by
   the guard, the script is repaired.
5. **The lane tests run as an agent session does.** `run_one` of
   `harness/workers/scripts/lane_tests.py` gives each lane test an environment
   that holds the mark, and in which the first `git` on `PATH` is the guard of
   the lane's worktree, or, when that worktree holds none, the guard of the
   checkout whose `lane_tests.py` runs. `GIT_DIR`, `GIT_WORK_TREE` and
   `GIT_INDEX_FILE` stay out of it. The lane tests of a lane with an earlier
   Spec run in the environment they have today. The git that `lane_tests.py`, `round.py` and
   `harness/farm/lane_agent.py` run themselves goes on without the mark.
6. **The heading `## Verification`.** In `SPEC_HEADINGS` of
   `scripts/todo_v3.py` and in the template `scripts/investigation-spec.md`,
   `## Verification` takes the place of `## Judged by the owner`, which is
   removed, at the same position.
   - The section holds one or more items and nothing else but blank lines, which
     may stand anywhere in it. An item begins, at the start of a line, with
     `- Test: ` or `- Owner: ` followed by text, and goes on over the indented
     lines after it, up to the next item or the end of the section.
   - `spec_form_breaks` of `scripts/todo_v3.py` reports a section without an
     item, and each line that is not blank and belongs to no item, with its
     line. The break says what the section holds, so that an agent whose start
     brief is older than this work can write it. A missing `## Verification` is
     reported with the same text.
   - Everything that calls `spec_form_breaks` goes on calling it. A draft of an
     investigation that is open when this work lands is therefore refused at
     its next check of the form until it has the new heading. An admitted Spec
     is not checked again.
   - `amended_text` of `harness/farm/lane_agent.py` refuses an amendment that
     gives an earlier Spec a `## Verification`, and says that this Spec keeps
     its headings. Otherwise it judges an amendment of an earlier Spec as it
     judges one of a Spec that breaks the form today.
7. **What the items say.** `SPEC_RULES` of `scripts/investigate.py` says:
   - Each item says what is checked, as behaviour seen in use, and where it is
     checked: from where the work is started, and what of it runs for real.
   - A `Test:` item is something a test can decide before the work lands, what
     the work must not do included, with the same result each time and without
     an act that cannot be undone. What only use after the landing can show is
     a Follow-up.
   - An `Owner:` item is something only the owner's eye can decide, and only
     that. It names a reference by the path `_dev/explore/references/` followed
     by the file's name and says in words what of it is wanted. The lane stops
     for the owner's look when the Spec has such an item.
   - A Spec holds no test case for the work, in `## Verification` or elsewhere:
     no test code, and no test runner, test file, test name or command line that
     runs a test, which the work adds or is judged by. The commands of the work
     itself may be named, as what the work builds in `## Scope` and as where an
     item of `## Verification` starts it. A test the work removes is named as a
     removal. A lane is judged by the repository's common check, by the lane
     tests made from the `Test:` items, and by the owner's acceptance where
     there are `Owner:` items. This takes the place of the whole passage that
     begins "A Spec holds no test case for the work" and ends "judged by the
     repository's common check."
   - A section other than `## Scope` and `## Verification` may be empty. This
     takes the place of the sentence that excepts `## Scope` alone.
   - The passage on `## Judged by the owner` is removed.
8. **The investigate agent works the items out with the owner.** In the start
   brief (`ROLE` of `scripts/investigate.py`), the sentence on showing the owner
   what only the owner's eye can judge says instead that the agent works out
   the items of `## Verification` with the owner and writes them after the owner
   agrees. What the brief says of saving references stays.
9. **The lane tests are made from the `Test:` items.** For a lane with an
   earlier Spec, every text this item names says what it says today. For any
   other lane:
   - The request for lane tests says that every `Test:` item of the Spec is
     checked by at least one lane test, where the item says, and that each lane
     test has such an item as its ground. A Spec with no `Test:` item gets an
     empty list with that as its reason. It also says that a lane test runs in
     the environment of item 5, that a repository it makes for a harness script
     to work in holds `.agent-harness.json`, and that the git by which it sets
     that repository up is run with the mark removed.
   - The request says this both in the text `what_to_do` of
     `harness/farm/kept.py` gives the agent and in the text `stop` of
     `harness/workers/scripts/lane_stage.py` gives a main session that has the
     item in the agent's place. Both take it from one definition.
   - A main session in the agent's place goes on asking the owner, as today,
     whether to make the tests or to open the PR without them. It tells the
     owner which `Test:` items would then be checked by no lane test, and when
     the owner chooses to go without, it leaves the empty list with the owner's
     choice as its reason. The agent has no such choice.
   - Each text of these two files that says to bring the lane tests into line
     with an amendment says how. When the lane has a `tests.json`, one with an
     empty list included, or the item is the request for lane tests, every
     `Test:` item the amendment adds or changes is checked by a lane test before
     the item is answered, and a lane test is corrected when the amendment
     changes its `Test:` item and removed when the amendment removes that item.
     In every other case no lane test is made before the request for lane tests
     comes.
   - The text `what_to_do` gives the agent for the owner's look says that what
     the owner finds missing and a test can decide becomes a lane test where a
     `Test:` item already asks for it, and that otherwise an amendment adds the
     `Test:` item first. The text `stop` gives for the owner's look stays.
10. **The owner's look rests on the `Owner:` items.** `judged_list` of
    `scripts/investigation_states.py` returns the text of the `Owner:` items of
    `## Verification`, and none when there is none. For an earlier Spec it
    returns what it returns today. When a look is due, how the owner accepts,
    and the check that each named reference has a file stay as they are.
11. **What else names the old heading.**
    - The text for the fixing reviewer in `harness/workers/scripts/_common.py`
      names both the `Owner:` items of `## Verification` and, for an earlier
      Spec, the list under `## Judged by the owner`, and asks of either what it
      asks of the list today.
    - The messages of `scripts/investigation_states.py` and
      `harness/workers/scripts/lane_stage.py` that name the heading say instead
      what the Spec leaves to the owner's eye, which fits both.
    - The paragraph of `README.md` on a lane whose investigation agent is open
      names the `Owner:` items of `## Verification`.
    - `harness/barecheck/reference/checklist.md` names the `Owner:` items where
      it names the heading today. Its question **Verification** asks which
      behaviour of the Scope no item of `## Verification` checks, and which
      Follow-up shows what only use after the landing can.

## Judged by the owner

## Preconditions

- `scripts/investigate.py` on main removes the mark as it starts.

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

- Admitted Specs are not brought into the new form.
- Beyond items 1, 2 and 5 of the Scope, no rule for all work says what is run
  for real in a test and what is replaced; the items of a Spec say it for its
  work.
- No script judges whether an item is of the right kind or whether a lane test
  checks the item it names as its ground.
- The common check of other repositories does not change.
- The lists of git subcommands the guard allows do not change.

## Follow-ups

## Execution notes

- Items 1-4: `tests/git_fixtures.py` holds the one definition (`isolate_git` sets the mark and puts `harness/git-guard` first on PATH; `unmarked()` for setup/read git; `configure()` writes `.agent-harness.json`; `reached_without_mark()` for uses reached without the mark). `tests/conftest.py` no longer removes the mark; the barecheck and codex-ops suites gained a `conftest.py` taking it too (workers already did). The mark is removed explicitly, per test or file with a reason, only where a test's direct calls run git and real use reaches that code without the mark (scripts that pop it in `__main__`, the Supervisor's engine). Measured by logging every in-process git call and, guard-side, every call into an unconfigured repo: marked in-process git now comes only from tools that keep the mark in use, and no marked call runs in a repository without `.agent-harness.json`. No harness script in use was refused by the guard, so no script was repaired under item 4. Existing kept tests whose Spec headings changed were adjusted for item 6.
- Item 5: `lane_tests.run_one` takes the environment; `session_environment` sets the mark and puts the guard of the lane's worktree (else of this checkout) first on PATH. A lane whose Spec has no `## Verification` runs in `environment()` as before; the git `lane_tests.py`, `round.py` and `lane_agent.py` run is unchanged.
- Items 6, 7, 8, 10, 11: `## Verification` replaces `## Judged by the owner` in `SPEC_HEADINGS` and the template; `verification_items` in `scripts/todo_v3.py` is the one reader of its items, used by `spec_form_breaks` and `judged_list`. The break text says what the section holds. `amended_text` refuses an earlier Spec gaining `## Verification`. `SPEC_RULES`, `ROLE`, README, the checklist, fixing-reviewer text and messages updated as the items say.
- Item 9: the shared texts are `kept.TESTS_ASK` and `kept.INTO_LINE`, used by `kept.what_to_do` and `lane_stage.stop`; whether a lane has an earlier Spec is read from its worktree Spec (`kept.is_earlier`), an unreadable Spec counting as earlier so texts stay as they were.
- No permanent guard test with an EVIDENCE line was added: no accepted real defect or owner-approved guarantee beyond the Spec was named for one. The new behaviour of items 5, 6 (refusal), 9 was checked by running the functions by hand; `scripts/check.py` passes 35/35.
- No premise was found contradicted, so no failure record was filed.
