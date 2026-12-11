---
name: main
description: What the owner has the main session do, typed by the owner as /main WORD ARGS or $main WORD ARGS; never run on the agent's own judgment.
disable-model-invocation: true
---

# main

A hook carries out the owner's `/main WORD ARGS` (`$main WORD ARGS` in Codex)
and shows the owner what it printed; you take no turn for it. The line reaches
you only when it needs a text you write: `investigate`, or a WORD whose text the
owner left out. The hook's note names the text and the command. Write the text
from the conversation and run, once and nothing else for it:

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
| `drop ROW-ID REASON` | drop a row, after printing the work it holds, which its removal saves into `outputs/removed/ROW-ID/` | `todo_v3.py drop` |
| `reopen ROW-ID REASON` | reopen a dropped row | `todo_v3.py reopen` |
| `merge ROW-ID... [FAILURE-ID...] [TEXT]` | merge rows and failures; with one row, add to it | `todo_v3.py merge` |
| `split ROW-ID (--merged \| --parts FILE) [--rest] [--leave]` | split a row | `todo_v3.py split` |
| `discard FAILURE-ID... REASON` | discard failures; REASON is the owner's words | `todo_v3.py discard` |
| `ideas [ROW-ID...]` | list the idea rows | `todo_v3.py ideas` |
| `ready` | list the adopted rows ready for work | `todo_v3.py ready` |
| `failures` | list the failures no row has taken up | `todo_v3.py failures` |
| `investigate NAME [WORDS]` | start an investigation | `investigate.py start` |
| `tell NAME[,NAME...] TEXT` | send TEXT to the agent of each investigation named | `investigate.py tell` |
| `receive [--day YYYYMMDD] PATH...` | copy originals exchanged with people into `data/received/DAY/`, DAY being today unless `--day` names the day of the exchange | `check_repo_shape.py --data`, after the copy |
| `install` | install the harness after a landing | `scripts/harnessctl.py install` |
| `restart` | restart the Supervisor | `supervisor.py stop`, then `start` |

A command on a repository acts on the main checkout of the repository the
session is in.

## Starting an investigation

Only the owner starts an investigation: never run `investigate`, `spin-off` or
`link` on your own judgment. NAME is the first word of the owner's
`/main investigate NAME`. NAME is new: a start refuses one whose Spec,
`_dev/explore/NAME/`, branch `investigate/NAME` or worktree path already exists,
and a change to landed work takes a Spec of its own under a new name. The
repository is prepared first (`new`).

On standard input, give one first line naming the idea row that holds your
summary of this topic, which the adoption admits into, and then your
understanding:

    ~/harness/agent-harness/scripts/main investigate NAME <<'EOF'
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
