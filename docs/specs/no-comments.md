# no-comments

## Aim

The scripts of agent-harness hold no prose about their code: no `#`
comment, no docstring, and no argparse description or argument help. What a
script does is read from its code and its tests, and why it is as it is
from the commits, Specs and decisions that made it. A text a program prints
to its user stays. The removal is made by a script that takes the
repository it works on as an argument. In use this shows as a `--help` that
prints the usage line and the arguments and no description, and a tree in
which `scripts/remove_comments.py` changes nothing.

## Scope

The covered files of a repository root are the files git tracks there
outside `_dev/` whose name ends `.py` or `.sh`, or whose first line begins
`#!` and names `python`, `sh`, `bash` or `zsh`. A `.py` file and a file
whose first line names `python` are Python; the others are shell, read in
the dialect their first line names (`sh` as POSIX, `bash` as bash, `zsh`
as zsh) and a `.sh` file whose first line names none of them as bash.

1. `scripts/remove_comments.py --root ROOT [--skip PATH]...` rewrites, in
   place, each covered file of ROOT outside every PATH given with
   `--skip`, and removes from it:
   - every comment, as Python's `tokenize` reads a Python file and as
     `shfmt --to-json -ln DIALECT` gives the comments of a shell file with
     their byte offsets, the `#!` line on line 1 aside;
   - every docstring of a module, class or function of a Python file;
   - the keywords `description` and `help` of each call that builds an
     argparse parser (the calls `parser_sites` of
     `scripts/check_error_text.py` finds, the parser classes read with its
     `parser_names` over the covered files) and of each call to
     `add_argument`, `add_argument_group`, `add_mutually_exclusive_group`,
     `add_parser` or `add_subparsers` made on such a parser or on what
     these calls return, a `help` whose value is `argparse.SUPPRESS`
     aside. A file in which such a call passes a description as a
     positional argument is not changed, and the script names it with the
     line and exits 1.

   A line left holding nothing but white space by a removal goes, unless
   the line before it ends a backslash continuation or the removed comment
   stood inside an f-string replacement field, in which case it stays
   empty. A function or class body left empty holds `pass`, and so does a
   body whose first statement after the removal would be a string
   expression; a module left empty stays empty. The rest of each file's
   bytes, its mode bits among them, stay as they were. A Python file is read
   in the encoding `tokenize.detect_encoding` finds, a file whose encoding
   is not UTF-8 is not changed and the script names it and exits 1, and
   edits are placed by positions in one
   coordinate system, the byte offsets `ast` gives and the character
   columns `tokenize` gives converted to it. Each rewritten text is parsed
   again, Python with `compile` and shell with `shfmt` and with `-n` of the
   shell its dialect names, before it is written; a covered file that does not parse before or after the removal
   is not changed, and the script names it and exits 1. A covered file in
   which a comment that follows code on its line holds `leak-ok` as
   `harness/leak-check/leak_scan.py` reads a suppression mark (not wrapped
   in quotes or backticks) is not changed either, and the script names it
   with the line and exits 1. The script prints each path it changed, one
   per line.
2. The lane runs `python3 scripts/remove_comments.py --root . --skip
   skills/xlsx-router/converter` on agent-harness and commits what it
   changed; `scripts/remove_comments.py` is a covered file and holds no
   comment or docstring of its own.
3. `harness/design-guard/check_contrast.py`,
   `scripts/skill_shape/detector_rules.py` and
   `scripts/skill_shape/shape_gate.py`, which print their module docstring
   or a part of it on a wrong command line, print instead one line on
   stderr holding the program's name, with the exit code each returns
   today.
4. The comment on line 2 of `harness/git-guard/git` goes. The string
   `agent-harness:git-guard-script` stays within the file's first 256
   bytes, held by the assignment of `SELF_MARKER`, where
   `harness/leak-check/leak_scan.py` and
   `harness/leak-check/tests/no_writes.py` look for it.
5. A text a program prints to its user is not prose about the code and
   stays: the `epilog` of `harness/workers/scripts/send_back.py` built by
   `guide`, `help_text` of `skills/chatgpt-app/scripts/agent.py` but its
   line item 6 changes,
   `cli_help_text` of `skills/chatgpt-app/scripts/ask.py`, the `--help`
   text of `skills/xlsx-router/scripts/xlsx_artifact.sh`, and every error
   text.
6. `skills/chatgpt-app/SKILL.md`, `harness/config/hooks.toml` and the
   `help_text` of `skills/chatgpt-app/scripts/agent.py` point to no
   docstring.
7. Before the run of item 2, `tests/test_pr_landing.py` builds each e-mail
   address its lines now mark with `# leak-ok` at run time from parts, no
   line of it holds a whole address, and the marks go; the addresses the
   tests use stay the same strings.
8. `harness/config/Brewfile` lists `shfmt`, and the script names it and
   exits 1 when the `shfmt` on PATH is missing or older than 3.15.0.

## Verification

- Test: on a copy of the selected main's tree with item 7's change made,
  `scripts/remove_comments.py --root COPY --skip skills/xlsx-router/converter`
  leaves no comment but a line-1 `#!` line and no docstring in a covered
  file, and no `description` or `help` keyword in a call item 1 names but
  a `help=argparse.SUPPRESS`; run a second time, it changes nothing and
  prints nothing.
- Test: for each covered file that run changed, every byte of the file
  before the run lies, in order, in the file after it, but the bytes of
  the removed comments, docstrings and keywords, the separators and line
  breaks their removal leaves dangling, and the white space at the end of
  a line a removal shortened; and every byte the file after the run holds
  that the file before it did not belongs to an inserted `pass` line.
- Test: for each covered Python file that run changed, the tree
  `ast.parse` reads after the run, without line and column numbers and
  without type comments, equals the tree read before it with the removed
  docstrings and keywords taken out and each inserted `pass` put in; the
  `description` keywords of the `dict` calls of
  `harness/farm/integrate.py`, `tests/test_farm_lane_pr.py`,
  `tests/test_landing_guard.py` and `tests/test_open_pr.py` stay.
- Test: for each covered shell file that run changed, the tree
  `shfmt --to-json -ln DIALECT` gives after the run, without its comments
  and with the value of each position field replaced by one constant and
  its presence kept, equals the one it gives before the run, and the file
  passes `-n` of the shell its dialect names; a change to the text of a
  heredoc, and the removal of `in` from a `for` loop with no words after
  it, make the two trees differ. Measured 2026-12-10 with shfmt
  3.15.0 on the seven `.sh` files of the selected main: removing each
  comment `shfmt` names by its byte offsets left the trees equal and
  `bash -n` passing.
- Test: a covered file holding `#` inside a string, a heredoc, `$#` or
  `${#name}` keeps that text, and a covered file that does not parse is
  named, left unchanged and makes the run exit 1.
- Test: the script, given files holding a comment line after a backslash
  continuation, a comment inside an f-string replacement field, a
  docstring followed by a second string expression, a one-line body whose
  only statement is a docstring, a docstring or removed keyword preceded on
  its line by non-ASCII text, a `help=argparse.SUPPRESS`, and an
  `add_subparsers` call with `description` and `help`, leaves each file
  parsing with no comment and no docstring, keeps the
  `help=argparse.SUPPRESS` and keeps each file's mode bits; given a file in
  a non-UTF-8 encoding or one whose parser call passes a description
  positionally, it leaves the file unchanged, names it and exits 1.
- Test: a covered file holding a `# leak-ok` mark after code on a line is
  named with that line, left unchanged and makes the run exit 1, and one
  holding the mark only on a line that is a comment alone is rewritten.
- Test: `sh harness/leak-check/leak_scan.sh --tracked` over the lane's tree
  ends with a `GATE:` line that is not `GATE: fail` (on the selected main
  of 2026-12-10 it is `GATE: warn`, for binary data and unscanned files),
  and
  `tests/test_pr_landing.py` holds no `leak-ok` and no line holding a whole
  e-mail address.
- Test: the test identities pytest collects from the selected main's tree
  and from the lane's tree are the same, the tests the lane adds aside.
- Test: on the lane's tree, `scripts/remove_comments.py --root . --skip
  skills/xlsx-router/converter` changes nothing, and `python3
  scripts/check.py` passes.
- Test: each of the three scripts of item 3, given a wrong command line,
  prints one line on stderr holding its name and exits as on the selected
  main.
- Test: `agent-harness:git-guard-script` lies within the first 256 bytes of
  `harness/git-guard/git`.
- Test: `send_back.py --report REPORT --attempt-id ID --help` prints the
  text `guide` builds, `skills/chatgpt-app/scripts/agent.py --help` and
  `skills/chatgpt-app/scripts/ask.py --help` print `help_text` and
  `cli_help_text`, and `skills/xlsx-router/scripts/xlsx_artifact.sh
  --help` prints its text, each as on the selected main, but that the
  line of `agent.py`'s `help_text` that named `client.py`'s docstrings
  names no docstring.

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

- The files under `_dev/archive/` and under `skills/xlsx-router/converter/`
  keep their comments.
- No checker refuses a comment written later, and no rule text about
  comments is added to the global layer.
- The other repositories' comments are not removed here.

## Follow-ups

- t-ah-af825339081dc9d53087717d612b47fd: Make a checker that refuses comments written from now on in every repository listed in _dev/farm/repositories (owner, 2026-12-10: 「すくりぷと作成をfollowupにして」, after 「流石に全repo適用かなぁ。だってもっとも大きなfailureは業務案件とかで出ているから」 and 「書く必要はない、禁止だけでいいと思う」). Settled in investigation no-comments (docs/specs/no-comments.md): what is refused is prose about the code, namely a # comment other than the line-1 shebang, a docstring of a module, class or function, and the description and help of an argparse parser, subparser or argument, in Python and shell files; a text a program prints to its user stays (the owner, 2026-12-10, kept send_back.py's epilog guide and the hand-written help of chatgpt-app and xlsx-router); no rule text is added to the global layer, the checker alone enforces it; the agent of no-comments recommended judging only what a change adds (a comment or docstring the file did not hold before the change), so the checker can run in every repository before each one's comments are removed.
- t-ah-f85973e461759e4ed465eb0605826aa8: Run the removal script that investigation no-comments adds to agent-harness (docs/specs/no-comments.md; it removes the # comments, docstrings and argparse description and help of the repository named by --root) in each of MSprimary, TDF, sonylife/demo, ivy and lab_msad_damage, each through that repository's own change (owner, 2026-12-10: 「このrepoで全部対応するでもいいけどね」, then choosing that the script is built here and run in the other repositories as follow-ups). Measured 2026-12-10 on tracked .py outside _dev/: MSprimary 112 files, 2072 comments, 733 docstrings; TDF 193, 1795, 853; demo 74, 1206, 355; ivy 68, 1985, 169; lab_msad_damage 2, 7, 7.

## Execution notes

- The run of item 2 changed 210 files. Items 3, 6, 7 and 8 are in the
  commit before it. `shfmt --to-json` leaves `Text` out of a comment that is
  a lone `#`, which the script first passed over; once it took those too, a
  second run removed twelve such lines from five shell files.
- Removing `description=__doc__` left
  `formatter_class=argparse.RawDescriptionHelpFormatter` on seventeen parsers
  with no description or epilog to format; it was removed by hand with each
  `import argparse` nothing else read, and every one of those scripts' `--help`
  prints the same bytes as before.
- `scripts/remove_comments.py` finds the calls of item 1 by following each
  argparse parser statically through names, containers, parameters and
  return values, across covered files. A parser that code outside the
  covered files hands to a function with no parser annotation is not
  followed, so the text on its calls stays.
- A comment inside a self-documenting f-string field (`{x=`) is part of the
  text the field prints, so a comment line emptied there can change that
  text. agent-harness holds no such comment.
- Beyond the Scope: `check_error_text.py` gained `parser_calls`, which
  `parser_sites` shares its match with; the help strings `send_back.py` held
  in a loop variable only a removed `help` read were deleted by hand; and
  item 6's edit of `skills/chatgpt-app/SKILL.md` needed its
  `reviewed_sha256` in `script_ownership.json` renewed.
