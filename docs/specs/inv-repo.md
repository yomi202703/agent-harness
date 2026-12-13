# inv-repo

## Aim

On 2026-12-12 and 2026-12-13 `/main inv` failed in two ways. This work
makes `/main inv` with `summary: TEXT` start the investigation, and makes a
Spec name the repository whose files it changes, in a section whose form is
checked by rule. It does not change where an investigation starts or where
its lane opens, and it does not keep a Spec of one repository from being
adopted in another.

First, with `summary: TEXT` it recorded and landed the new idea row, then
refused with "Expecting value: line 1 column 1 (char 0)" and started nothing
(kotodane 2026-12-12; issue-board in SHAREBOARD and ui-tune in agent-harness
2026-12-13; f-ah-20261212-211941). Each time the main session started the
investigation again with `idea-row: ID`. The cause, as read on 2026-12-14:
`word_inv` in `scripts/main` runs `todo_v3.py idea` with its standard output
to a pipe and reads the first line of what it printed as the row's JSON
(`json.loads(done.stdout.splitlines()[0])["id"]`). `todo_v3.py idea` prints
that JSON with `print`, which a pipe buffers. It then lands the row
(`land_row`), and in a repository hosted on GitHub or Bitbucket
`repo_policy.publication_scan` and `repo_policy.scan_text` run
`harness/leak-check/leak_scan.sh` as a child process. That process writes its
lines (`[SCAN-SET]`, `[DENY-INSTRUMENT]`, `[DENY-SCOPE]`, `GATE: pass`)
straight to the same standard output, so they come before the buffered JSON.
In a terminal Python flushes each line, so a run by hand shows the right
order. `print_run` in `todo_v3.py`, which prints the rows of `merge`, `split`,
`reopen` and `rewrite`, already flushes each one.

Second, an investigation starts, and its lane later opens, in the repository
the main session was in when it ran `/main inv` (`Call.root()` in
`scripts/main`: the main checkout of the directory it ran in). Nothing at the
start, in the investigation's brief, in the bare review or at the adoption
says which repository that is, or checks that the Spec's change lies there.
ui-tune was started in kotodane, but its Spec changes agent-harness's chat
page (`harness/page/static/`, `harness/supervisor/page_view.py`). Its review
did not catch this, its lane 80f38550-1 opened on kotodane, and the writer
could implement nothing (f-ah-20261213-231606). window-focus was started in
agent-harness, but its fix lies in `~/dotfiles/aerospace/`, which stays
outside the harness and is not in `_dev/farm/repositories`
(d-ah-20261213-222247). Its review found that the lane would not open where
the fix is. The owner then chose a dotfiles PR outside a lane, and dropped
the row (owner: 「こっちも同じ問題が起きていた。」).

The repository a Spec changes can also change while it is discussed
(owner, 2026-12-14: 「ただ気になるのは、いじる対象自体が途中で変わるケースも
十分にある気がするという点です。」). In both cases the Spec's change was
found to lie elsewhere only during the discussion or the review, not when
the investigation started. This work makes the repository a section of the
Spec, which the template fills at the start and the form check checks by
rule (owner,
2026-12-14: 「ok」; 「あとパスかどうかは機械的に決めましょう。加えてhomepathが
あれば~にするというのも」). Of the repository, it changes the Spec template and
the form check with its error text, and nothing else (owner, 2026-12-14:
「そしてerror文も更新かな。ただ、それ以外（spec templeteとerror文)は一切変更を
行わない」, then 「ok」). The bare review of 2026-12-14 found that the Spec
template is also written by `harness/supervisor/hosted.py`, and that a
required section would end the full form check of amendments to every
adopted Spec. So the section is one a Spec may leave out, and both writers
of the template fill it (owner, 2026-12-14: 「ok」).

## Scope

1. `todo_v3.py idea` flushes its standard output after it prints the row's
   JSON and before it lands the row, so the first line that the command
   writes to its standard output is that JSON, whatever the landing prints
   after it. `/main inv NAME` with `summary: TEXT` then starts the
   investigation in a repository whose landing runs the leak scan, as it does
   in one whose landing does not.
2. The Spec template (`scripts/investigation-spec.md`) holds
   `## Repository` between `## Aim` and `## Scope`, holding one line: the
   path of the main checkout of the repository whose files the Spec
   changes. Each writer of a draft fills it at first with the main checkout
   of the repository the investigation is started in. A path
   under the home directory is written from `~`, as
   `harness/leak-check/relativize.py` writes the owner's home. The template
   names it by a placeholder that each writer of a draft from the template
   fills, as it fills `{name}`: `launch` in `scripts/investigate.py` and
   `record_investigator` in `harness/supervisor/hosted.py`.
   The agent changes the line when the discussion finds that the Spec's
   change lies in another repository.
3. `todo_v3.py`'s Spec form check (`spec_form_breaks`) takes `## Repository`
   as a heading a Spec may hold, between `## Aim` and `## Scope`, and may
   leave out, as it takes `## Narrow path`. A Spec without it passes as
   before, so every Spec adopted before this work, and the full form check
   of an amendment to one (`amended_text` in `harness/farm/lane_agent.py`),
   stand as they are. Where the section stands, the check decides by rule
   alone whether it holds a path. It does when it holds one line and nothing
   else but blank lines, and that line begins with `/` or `~/`, and,
   beginning with `/`, does not lie under the home directory. The callers of
   the check in use (the admission, the adoption and the amendment) rewrite
   the home directory to `~` (`relativize_own_home`) before it runs, so in
   use the last condition refuses nothing; it stands for a direct call. A
   `## Repository` that is empty or holds anything else breaks the form. The
   break's text names what is wrong with the section and, as its one next
   step, to write there the path of the main checkout of the repository
   whose files the Spec changes, written from `~` under the home directory,
   and holds nothing else, as docs/specs/error-text.md item 2 sets.
4. The tests that build a Spec from the template or check each heading of
   `SPEC_HEADINGS` (`tests/test_spec_headings.py`, `tests/test_row_rewrite.py`)
   are changed for the new section and its placeholder, and pass.

## Verification

- Test: (item 1) `todo_v3.py idea --summary` is run with its standard output
  to a pipe, on a repository whose landing runs a child process that writes
  lines to the standard output it inherits. The first line of what it
  printed parses as the JSON of the row it recorded, and the child's lines
  follow it.
- Test: (item 1) `scripts/main inv NAME` with `summary: TEXT` on standard
  input, run on such a repository, records the row and passes its id to
  `investigate.py start` as `--idea-row`.
- Test: (item 2) `investigate.py start`, and the agent host's
  `record_investigator`, run on a repository under the home directory, each
  write a draft whose `## Repository` is that repository's main checkout
  written from `~`, and the draft passes the form check.
- Test: (item 3) a property over reproducibly generated sections: the form
  check accepts `## Repository` exactly when it holds one line, beginning
  with `/` or `~/` and, beginning with `/`, not under the home directory.
  Every Spec it refuses for the section gets the break text of item 3, and
  a Spec without the section passes as it did before.
- Test: (item 3) an amendment to an adopted Spec that has no
  `## Repository` (`amended_text` in `harness/farm/lane_agent.py`) still
  gets the full form check: an amended text that breaks another part of
  the form is refused as it was before this work.
- Test: (item 3) a draft whose `## Repository` holds the main checkout of a
  repository other than the investigation's, written in the form of item 3,
  passes the form check: the check judges the form of the path, and the
  repository it names is not compared with any other.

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

The owner chose to change nothing of the repository but the template, its
two writers, and the form check with its error text, so this work holds none
of these:

- A Spec is not required to hold `## Repository`.

- `todo_v3.py admit` does not compare `## Repository` with the repository it
  admits into.
- The investigation's brief (`ROLE`) and the bare review's questions are
  unchanged.
- No draft of an investigation started before this work lands is filled in;
  it passes without the section.
- No tool moves an investigation to another repository, and the adoption
  does not admit a Spec into, or open a lane on, a repository other than the
  investigation's.
