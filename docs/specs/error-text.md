# error-text

## Aim

Every error text a Python command in this tree prints is one sentence on one
line that says what failed and what to do next, and nothing else. A check keeps it
so, so that an agent that writes a new error text cannot join a second
sentence or clause onto it. The Supervisor's notice reaches a session as one
such sentence.

## Scope

1. An error text is the text of a `raise`, of a `sys.exit` with a text, or of
   a `print` to `sys.stderr`, in a tracked Python file outside `tests/` and
   `_dev/`. On main at 1df1181b0 there are 1280 such texts in the literal
   parts the code writes.
2. An error text holds no line break, and outside backquotes no `.`, `!`,
   `?`, `;`, `──` or `—` followed by white space and more text. A `:` is
   allowed. The text
   holds what failed and the one next step, and may be as long as those two
   need. It holds no reason for the rule that refused, no step for another
   role, and no list of other ways forward. On main at 1df1181b0, 171 error
   texts in 47 files break this rule.
3. An error text that `todo_v3.py` `refuse_taken_up` builds from parts at run
   time is one sentence by item 2 as well: it names the investigation or
   lane that holds the row and one next step, chosen by the row's state. For
   an investigated row the step is `todo_v3.py merge --row ID --summary
   TEXT`; for a held row it is `todo_v3.py idea`. It says nothing of
   `investigate.py tell`, `investigate.py state --name NAME stopped`,
   dropping the row or `todo_v3.py reopen`. This replaces the two ways
   forward of row T43 of docs/specs/idea-flex.md item 9, and what the
   refusal of `merge` says beyond the row and the investigation or lane
   under docs/specs/row-queue.md item 3: `investigate.py tell`, dropping
   the row, and recording the matter again with `todo_v3.py idea` with the
   row's failures merged into it.
4. A check under `scripts/` fails, naming the file and line, on an error
   text that breaks item 2, and runs where the tree's other checks run. It
   is not a hook, and the work adds no hook.
5. The Supervisor's hand-off text (`handoff` in
   harness/supervisor/supervisor.py), which every route passes unchanged, is
   one sentence by item 2: it says that the agent-harness Supervisor has a
   request for this session that is not an error, and to run
   `python3 {ROOT}/harness/supervisor/supervisor.py show {key}` in this turn
   and do what it prints. `{...}` stands where the code puts a value today.
   It holds neither "no such file" nor "can't open" in any case: the Stop
   hook harness/hooks/supervisor_waiter.py, the one hook the tree registers
   on Stop, SubagentStop, TaskCompleted or TeammateIdle or as a plugin's
   UserPromptSubmit hook, prints it alone on
   stderr and exits 2 under `asyncRewake`, and Claude Code's hooks
   documentation takes a blocking Stop hook's exit 2 with blank stdout and
   such stderr as a missing script; it does not say whether this holds
   under `asyncRewake`, and the text avoids the two phrases either way.
   This replaces the hand-off text of docs/specs/agent-supervisor2.md item
   11, and moves which case of docs/specs/notice-route.md item 6 applies to
   a lane's item that reaches the main session from the hand-off text to the
   output of `show` (item 6).
6. `supervisor.py show` prints the notice's key, type, rows, recipient,
   origin session and request as today, and not the hand-off text again.
   When the recipient is the owner it adds one sentence: tell the owner the
   request in this turn's reply. When the notice is for a lane's kept agent,
   it adds what `agent_case` says today, which of the cases of
   docs/specs/notice-route.md item 6 applies among it, as one sentence by
   item 2.
7. When a command line is wrong, every script in the tree that parses it with
   argparse prints one line, holding the program's name and argparse's
   message as argparse words it, and prints no usage text. The line says
   nothing of `--help`, which the parsers of docs/specs/tool-simplify.md
   item 3 do not have. What argparse's own message holds, its guess and its
   lists of the valid choices or of the options an abbreviation could match
   among it, stays as argparse words it, and item 2 does not bind it.
   - Where the running Python's argparse knows `suggest_on_error` and
     `color` (3.14 on), every parser and subparser, those made from a
     subparsers action included, works as with `suggest_on_error` true and
     `color` false, so that a mistyped choice gets argparse's guess and no
     terminal colour codes reach the line. On an older Python the script
     starts as it does today. How each parser comes to hold the two is the
     worker's to choose.
   - A parser built on `ArgumentParser` of
     harness/workers/scripts/_common.py keeps, for a wrong command line, the
     error object on stdout and its one stderr line
     `ERROR: herdr-ops:VERB: CODE: MESSAGE` (docs/specs/tool-simplify.md
     item 6, docs/specs/controller.md item 4), and that stderr line is its
     one line.
   - On main at 1df1181b0, 63 tracked Python files outside `tests/` and
     `_dev/` build an `ArgumentParser`. The check of item 4 also fails,
     naming the file and line, on a parser or subparser that does not work
     as this item sets out, each subparser looked at by itself, and
     passes one that does, however it came to hold the two. Under
     CPython 3.14 argparse colours only the usage text, which this item
     removes, so there the check is what holds `color` false; from 3.15 it
     also colours the error line.
8. Where an adopted Spec sets out what an error text of item 1 says, the text
   says it in one sentence by item 2, and this Spec changes only its form:
   - the texts `scripts/new_decision.py` prints on stderr while a record
     lands and when it is written and not committed
     (docs/specs/stay-in-main.md item 4) each say, in one sentence, the
     record's id, the files it wrote where it wrote them without committing,
     and that unless the run ends with a result that says
     `"landed": true` the agent runs the command neither again for this
     record nor for a newer one in its place, tells the owner the reason and
     what the run left, and waits for what the owner says;
   - each refusal of harness/workers/scripts/send_back.py
     (docs/specs/lane-review-text.md item 2) says, in one sentence, what in
     the report or the command line the round cannot take and the one thing
     to change, and what the briefs used to say about the report path, the
     `.tmp` file, publication, the status lines and their keys, the scratch
     directory and the reviewer's report shape is said in its `--help`.

## Verification

- Test: the check of item 4 passes on the lane's tree, and fails, naming
  the file and line, on a copy of it holding an error text that breaks item
  2 and on one holding a parser that breaks item 7.
- Test: a wrong command line given to each script of item 7 prints one line
  as item 7 sets out and no usage text, under the Python that runs the
  tests.
- Test: where the Python that runs the tests knows `suggest_on_error` and
  `color`, each parser and subparser of the scripts of item 7, read as
  built, has `suggest_on_error` true and `color` false.
- Test: the texts of item 8 are one sentence by item 2 and say what item 8
  sets out.
- Test: the hand-off text and the output of `supervisor.py show` are as
  items 5 and 6 set out, for a notice to the owner, to this session and to a
  lane's kept agent, and the hand-off text holds neither phrase of item 5.

## Preconditions

## Narrow path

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

- A check or rule aimed at particular words in an error text: one sentence
  per error text leaves no room for them.
- A measurement of whether a real session acts on the shorter hand-off
  text: a turn that ends without `supervisor.py show` gets the same text
  once more and the notice is then recorded `not_acted`
  (docs/specs/agent-supervisor2.md item 9), which `supervisor.py audit`
  lists.
- What a command prints on stdout, the answers of `scripts/inv NAME tool`
  (docs/specs/inv-toolkit.md item 2) among them, refusals included: they
  are not error texts of item 1.
- Which Python the tree's scripts run under: on 2026-12-08, 26 of the 59
  scripts that build an `ArgumentParser` do not start under
  `/usr/bin/python3` (Python 3.9.6, past its end of life).
- Whether argparse takes an abbreviated long option (`allow_abbrev`): it
  stays as it is.
- How the Stop hook hands the text over, its exit code and which of stdout
  and stderr it writes: this Spec changes texts, not the one route by which
  an idle session is woken, and the owner decided on 2026-12-08 that this
  work changes no hook's workings. The values the hand-off text holds are the
  notice key and the path of the agent-harness checkout, neither of which
  holds either phrase of item 5.
- The value the code puts into an error text at run time, such as a
  subprocess's output: the check reads the literal parts only.

## Follow-ups

## Execution notes

- Built: `scripts/check_error_text.py`, on the route in `scripts/check.py`
  after `check_repo_shape.py`. It reads error texts from their literal parts
  by `ast` (f-string values, `+`, `%`, `.format`, `SEP.join` and `x if c else
  y` followed), and reads a parser's class through the file's imports and
  builds it, with a subparser made from it where the file makes subparsers,
  in a separate process, given the constant `suggest_on_error` and `color`
  the call passes and the file then assigns to the name bound to it. A class
  counts as a parser's when its name ends in `Parser` or it derives from
  one, however far down; every parser in the tree gets the two from its
  class.
- Parsers: `OneLineParser` of `scripts/one_line_parser.py`; files outside
  `scripts/` append that directory to `sys.path`. `ArgumentParser` of
  `harness/workers/scripts/_common.py` and `RoundParser` (now built on it)
  keep the stdout object and the one `ERROR: herdr-ops:VERB: CODE: MESSAGE`
  line. `skills/xlsx-router` holds its own copy of `one_line_parser.py`, and
  `VerificationParser` of `skills/chatgpt-app/scripts/agent.py` does the same
  in place, so a skill reaches nothing outside its directory. Which scripts
  start under `/usr/bin/python3` (3.9.6) is unchanged: 41 of the 62 parser
  scripts, before and after.
- Measured at 1df1181b0 with the check: 1052 error texts, 184 breaking item 2
  in 50 files, not the 1280, 171 and 47 of item 1 and 2; how the
  investigation counted is not known here. `tests/` is read as any directory
  named `tests`, which gives the 63 parser files of item 7. On the lane:
  1072 error texts and 64 parser sites hold.
- The check reads each `print` as one text. Where one site printed an
  `ERROR:` and a `NEXT:` line, in `skills/xlsx-router`, `skills/chatgpt-app`
  and elsewhere, they became one line. `skills/chatgpt-app/scripts/ask.py`
  still prints a `NEXT:` line of its own after an `ERROR:` line that
  `report_error` printed, or a `TIMEOUT` line, earlier in the run.
- Texts that error texts take in at run time and that other Specs set out
  were made one sentence too, their content kept: `NARROW_PATH_HOLDS`,
  `VERIFICATION_HOLDS` and the breaks of the Spec form in
  `scripts/todo_v3.py`, `AGENT_CASES` in `harness/supervisor/supervisor.py`.
- The hand-off text no longer says that this session admitted the row, which
  was part of the text item 5 replaces; `test_routes_waiter_lock_and_handoff_text`
  of `tests/test_supervisor.py` now asserts the item 5 text.
- `review_summary.py` said "the report holds no `X:` line" where it refuses a
  report that holds one; its text now says it holds one.
- Guards: `tests/test_error_text.py`, six tests, one per Verification item and
  one for `send_back.py`, with their lines in `tests/EVIDENCE.jsonl`.
