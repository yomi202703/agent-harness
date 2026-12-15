---
name: main
description: What the owner has the main session do (new repository, idea row, sorting, what is ready, investigation, message to one, starting a fix by the narrow path, bringing back ended investigate agents, files into data/, install, restart); use it when the owner asks for one of these, in plain words or as /main WORD ARGS or $main WORD ARGS.
---

# main

The owner asks for one of the commands below in plain words, or types
`/main WORD ARGS` (`$main WORD ARGS` in Codex). Either way you run it yourself,
in your own turn, so that you know what it did and what it printed. When the
owner types `/main` with no WORD, tell them what you can do, from the table
under Commands.

## Running a command

WORD and the fields its usage names are arguments:

    ~/harness/agent-harness/scripts/main WORD ARGS

A text the command records (an idea row's summary, a message, an
understanding) goes on standard input through a quoted here-document, so that
the shell changes nothing in it:

    ~/harness/agent-harness/scripts/main WORD ARGS <<'EOF'
    the text
    EOF

In a typed line, the first word after `/main` or `$main` is WORD: it is the
command's first argument and never part of the text. The text is what follows
WORD and its fields, and it goes in as the owner typed or gave it. When they
left it out, write it from the conversation. Run the command once for what was
asked.

In Claude Code, give that Bash run the tool's longest timeout, 600000 ms, and
act on the result only once the command has ended: when the tool has moved it
to the background, wait for its end before you tell the owner anything of it.

For `inv`, `narrow`, `sort` and `ready`, then follow their sections below. For any other
WORD, tell the owner what the command printed.

In Codex, when the sandbox or the approval policy refuses a command you run for
a WORD, tell the owner which command was refused and what it printed, and run
nothing else in its place.

## Only when the owner asks

Start an investigation (`inv`, or `narrow`, which is started as `inv` is), drop a row, discard failures, merge rows, split a row
or reopen a dropped one only when the owner has asked for that in the
conversation, and never on your own judgment. The follow-main step installs the
harness after each landing on agent-harness's main, and the Supervisor restarts
itself onto landed code, so you ask the owner about neither; `install` and
`restart` below remain for running them by hand.

## Commands

| WORD and ARGS | what it does | the command it runs |
| --- | --- | --- |
| `new PATH --hosting local\|github\|bitbucket [--bitbucket WORKSPACE/REPO_SLUG]` | make a new repository, or one set up only in part, ready; `--bitbucket` names an existing Bitbucket repository PATH has no remote for | `scripts/setup_repo.py --root PATH` |
| `idea TEXT` | record an idea row | `todo_v3.py idea` |
| `sort` | propose what to merge and drop among the idea rows and what to make of the candidates, and carry out what the owner answers | yours: `todo_v3.py merge`, `land`, `drop`, `promote` |
| `ready` | tell the owner what is ready for work | yours to tell, from what `todo_v3.py ready` lists |
| `inv NAME [WORDS]` | start an investigation | `investigate.py start` |
| `narrow NAME [WORDS]` | start an investigation to make a fix by the narrow path, whose Spec may hold `## Narrow path` with no `/inv narrow`; its agent writes the fix and starts its check and adoption itself, so its items reach main with no further word of the owner unless the agent stops and asks | `investigate.py start --narrow` |
| `resume [NAME...]` | bring back investigate agents whose process ended, in their own panes: those NAMEd in this repository, or with no NAME every one of every listed repository | `investigate.py resume` |
| `receive [--day YYYYMMDD] PATH...` | copy originals exchanged with people into `data/received/DAY/`, DAY being today unless `--day` names the day of the exchange | `check_repo_shape.py --data`, after the copy |
| `install` | install the harness by hand; the follow-main step already installs it after each landing | `scripts/harnessctl.py install` |
| `restart` | restart the Supervisor by hand; it already restarts itself onto landed code | `supervisor.py stop`, then `start` |

A command on a repository acts on the main checkout of the repository the
session is in.

## Sorting

`sort` prints a note that names a file and the commands that change something.
The file holds every idea row with its paragraphs whole and, for a row with an
investigation or a lane, `held_lines`: what that row holds. It also holds
`candidate_rows`: the rows of status `candidate`, which agents record in place
of asking the owner whether to record an idea row, and which are no idea row
until the owner says so.

### The proposal

Read the file to its last line before you propose anything: in Claude Code by
one Read with `allow_large: true`, in Codex in as many reads as your tools need.
A proposal made from part of it misses what the rest holds.

Then show the owner one numbered proposal, in the language the owner writes in.
The owner reads no ids, so name each row by what it is about, with no row id
anywhere, keeping the names its own text gives, such as
the name of a machine, a page, a file or a command: they are how the owner
tells it from another about the same thing. Each numbered item is one act, of
three kinds:

- merge: rows into one row. Give the gist of the row that results.
- drop: a row. Give why.
- candidate: one candidate, to be made an idea row or dropped. Give what it is
  about and which you recommend.

For a drop of a row that has an investigation or a lane, also say, from its
`held_lines`, what it holds, that this material leaves the main checkout, and
that it is saved into `outputs/removed/`, in a folder of that row's own.
`merge` refuses to join a row that has an investigation or a lane into one with
another row, so propose no such merge.

Count the rows the proposal leaves alone, without listing them.
Propose no split and no reopening. Then wait: change nothing before the owner
answers.

### The answer

The owner's next message answers the proposal: all of it, some of its numbers,
or changes. Carry out what the answer names and nothing else, with the note's
commands, each as the note gives it, with its `--root` and `--batch`:

1. `merge`, for each merge named: a `--row` for each row. A row's own text
   carries over by itself, so `--summary` holds only text to add.
2. `land`, once, when the answer named a merge: it lands all of them on main as
   one records PR. One that its command refused is not in it; run the others and
   `land` all the same.
3. `drop`, for each drop named, a candidate dropped included. A drop is no part
   of that PR.
4. `promote`, for each candidate the answer names to be made an idea row. A
   candidate the answer does not name stays as it is.

The `--reason` of a drop holds the item's why and the owner's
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
`todo_v3.py reopen`, when the owner asks for it in plain words. MAIN is the
main checkout of the repository:

    python3 ~/harness/agent-harness/scripts/todo_v3.py split --root MAIN --row ID (--merged | --parts FILE) [--rest] [--leave]
    python3 ~/harness/agent-harness/scripts/todo_v3.py reopen --root MAIN --row ID --reason TEXT

## What is ready

`ready` prints a note that names a file holding each adopted row ready for work, with
its Spec's title. Read it to its last line, then tell the owner what is ready,
in their language and with no row id. When it holds none, say so.

## Starting an investigation

Never run `inv`, `narrow` or `spin-off` unless the owner asked for it. `narrow` is
started as `inv` is, only on the owner's word, with the same standard input, `--model`
and `--effort`. NAME is the one the owner gave, as in `/main inv NAME` or
`/main narrow NAME`; when they gave none, ask them for
one. The agent of `narrow` writes the fix and starts its bare check and its adoption itself
(`scripts/inv NAME narrow-discussed` and `narrow-adopt`), so that its items reach main with
no further word of the owner unless the agent stops (`narrow-stop`) and asks; the owner's
`/main narrow NAME` is the owner's word for the adoption. The words after NAME in a typed line follow it as arguments. NAME is new: a start refuses one whose Spec, `_dev/explore/NAME/`, branch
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

`inv` runs the investigate agent on the model in `harness/config/models.toml`.
Add `--model MODEL` after NAME only when the owner named a model for this
investigation in the conversation, and `--effort EFFORT` only when they named an
effort; never on your own judgment. Write the model's id as
`python3 ~/harness/agent-harness/harness/workers/scripts/providers.py` prints it
from the Supervisor's lists. When the owner's words match no id or more than
one, ask them which. Each is given once; a model or effort the lists do not
offer is refused before anything is made.

The understanding holds the owner's words on this topic and the facts they lean
on, and names no other row or topic and no proposal of yours. It is all the
investigate agent is given: the owner moves to that agent's tab and talks to it
directly, and you relay no question or finding. A word of yours to it goes through
`scripts/board post --thread NAME --text TEXT`. `README.md` says what the investigation does from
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
