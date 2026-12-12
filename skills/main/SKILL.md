---
name: main
description: What the owner has the main session do, typed by the owner as /main WORD ARGS or $main WORD ARGS; never run on the agent's own judgment.
disable-model-invocation: true
---

# main

A hook carries out the owner's `/main WORD ARGS` (`$main WORD ARGS` in Codex)
and shows the owner what it printed; you take no turn for it. The line reaches
you in three cases, and the hook's note says which: `sort` (Sorting), `ready`
(What is ready), and a line that needs a text you write, which is `inv` or a
WORD whose text the owner left out. For such a text the note names it and the
command. Write the text from the conversation and run, once and nothing else
for it:

    ~/harness/agent-harness/scripts/main WORD ARGS <<'EOF'
    the text
    EOF

WORD and ARGS are those the owner typed. Quote the delimiter, as above, so the
shell changes nothing in the text.

## Commands

| WORD and ARGS | what it does | the command it runs |
| --- | --- | --- |
| `new PATH --hosting local\|github\|bitbucket [--bitbucket WORKSPACE/REPO_SLUG]` | make a new repository, or one set up only in part, ready; `--bitbucket` names an existing Bitbucket repository PATH has no remote for | `scripts/setup_repo.py --root PATH` |
| `idea TEXT` | record an idea row | `todo_v3.py idea` |
| `sort` | propose what to merge, discard and drop, and carry out what the owner answers | yours: `todo_v3.py merge`, `discard`, `land`, `drop` |
| `ready` | tell the owner what is ready for work | yours to tell, from what `todo_v3.py ready` lists |
| `inv NAME [WORDS]` | start an investigation | `investigate.py start` |
| `tell NAME[,NAME...] TEXT` | send TEXT to the agent of each investigation named | `investigate.py tell` |
| `receive [--day YYYYMMDD] PATH...` | copy originals exchanged with people into `data/received/DAY/`, DAY being today unless `--day` names the day of the exchange | `check_repo_shape.py --data`, after the copy |
| `install` | install the harness after a landing | `scripts/harnessctl.py install` |
| `restart` | restart the Supervisor | `supervisor.py stop`, then `start` |

A command on a repository acts on the main checkout of the repository the
session is in.

## Sorting

The note of `sort` names a file and the commands that change something. The
file holds every idea row with its paragraphs whole, every failure no row has
taken up, and, for a row with an investigation or a lane, `held_lines`: what
that row holds.

### The proposal

Read the file to its last line before you propose anything: in Claude Code by
one Read with `allow_large: true`, in Codex in as many reads as your tools need.
A proposal made from part of it misses what the rest holds.

Then show the owner one numbered proposal, in the language the owner writes in.
The owner reads no ids, so name each row and failure by what it is about, with
no row or failure id anywhere, keeping the names its own text gives, such as
the name of a machine, a page, a file or a command: they are how the owner
tells it from another about the same thing. Each numbered item is one act, of
three kinds:

- merge: rows, with failures or not, into one row, or failures added to one
  row. Give the gist of the row that results.
- discard: failures. Give why.
- drop: a row. Give why.

For a drop of a row that has an investigation or a lane, also say, from its
`held_lines`, what it holds, that this material leaves the main checkout, and
that it is saved into `outputs/removed/`, in a folder of that row's own.
`merge` refuses to join a row that has an investigation or a lane into one with
another row, so propose no such merge.

Count the rows and failures the proposal leaves alone, without listing them.
Propose no split and no reopening. Then wait: change nothing before the owner
answers.

### The answer

The owner's next message answers the proposal: all of it, some of its numbers,
or changes. Carry out what the answer names and nothing else, with the note's
commands, each as the note gives it, with its `--root` and `--batch`:

1. `merge`, for each merge named: a `--row` for each row and a `--failure` for
   each failure. A row's own text carries over by itself, so `--summary` holds
   only text to add.
2. `discard`, for each discard named.
3. `land`, once, when the answer named a merge or a discard: it lands all of
   them on main as one records PR. One that its command refused is not in it;
   run the others and `land` all the same.
4. `drop`, for each drop named. A drop is no part of that PR.

The `--reason` of a discard or a drop holds the item's why and the owner's
answer as written. Pass it so that the shell changes nothing in it:

    --reason="$(cat <<'EOF'
    the item's why
    The owner's answer: their words
    EOF
    )"

Then tell the owner, in their language and with no id, what each numbered item
did, and which failed with what the command printed, saying what an id in that
text refers to in its place. When `land` prints `"landed": false`, say that too,
with its reason and what it printed about reaching main. Give each item the
number it had in the proposal, written `(3)` rather than `3.`: the screen
renumbers a `3.` list that skips a number.

`drop` writes the row's state and moves nothing. The material of a row with an
investigation or a lane is removed after it, and saved into `outputs/removed/`
as it is removed, so report that as what happens next, not as done.

## Splitting and reopening

Split a row with `todo_v3.py split`, or reopen a dropped one with
`todo_v3.py reopen`, when the owner asks for it in plain words, and on no
judgment of your own. MAIN is the main checkout of the repository:

    python3 ~/harness/agent-harness/scripts/todo_v3.py split --root MAIN --row ID (--merged | --parts FILE) [--rest] [--leave]
    python3 ~/harness/agent-harness/scripts/todo_v3.py reopen --root MAIN --row ID --reason TEXT

## What is ready

The note of `ready` names a file holding each adopted row ready for work, with
its Spec's title. Read it to its last line, then tell the owner what is ready,
in their language and with no row id. When it holds none, say so.

## Starting an investigation

Only the owner starts an investigation: never run `inv`, `spin-off` or `link`
on your own judgment. NAME is the first word of the owner's `/main inv NAME`.
NAME is new: a start refuses one whose Spec, `_dev/explore/NAME/`, branch
`investigate/NAME` or worktree path already exists, and a change to landed work
takes a Spec of its own under a new name. The repository is prepared first
(`new`).

On standard input, give one first line naming the idea row that holds your
summary of this topic, which the adoption admits into, and then your
understanding:

    ~/harness/agent-harness/scripts/main inv NAME <<'EOF'
    idea-row: ID
    the understanding
    EOF

When no row holds it, the first line is `summary: ` and your summary in one
line, which is recorded as a new idea row.

The understanding holds the owner's words on this topic and the facts they lean
on, and names no other row or topic and no proposal of yours. It is all the
investigate agent is given: the owner moves to that agent's tab and talks to it
directly, and you relay no question or finding. `tell` sends it a message,
prefixed `[main session] `. `README.md` says what the investigation does from
there.

## data/

- An OS file, `.DS_Store` or a name beginning `._`, may stand in `data/`,
  `received/` and `processed/` beside what they hold.
- `data/`, text copies included, is the main checkout's own: only the main
  session writes files into it. Any other session or lane may read it, directly
  or through a worktree it is linked into, but writes no file into it, a
  repository a test makes for itself aside.
- Place originals with `receive`, which runs the data check, moves each entry
  the check names that it has itself just placed, and nothing else, and prints
  what the check still names. After writing into `data/` any other way, run
  `~/harness/agent-harness/scripts/check_repo_shape.py --data --root`, naming
  the repository, and do the same. Tell the owner what it names, or that it
  could not run.
