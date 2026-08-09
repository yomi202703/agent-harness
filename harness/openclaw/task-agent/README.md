# task-agent — the format contract

The nudge layer reads `@ivangdavila/task-list`'s files. This file records what
that format **actually is**, read off a live install on 2026-08-10, so the
parser in `due.py` is written against observation rather than assumption.

Re-check this file whenever `task-list` is updated. A format change upstream
must produce a loud parser failure, never a quiet omission — that is the whole
point of the strict parsing rule in the spec (§5.6).

- skill: `task-list@1.0.0`, installed from ClawHub
- installed to: `~/.openclaw/workspace/task-agent/skills/task-list/`
- store: `~/task-list/` — a **fixed home path**, not per-agent
- source of truth for the format: the skill's own `workspace-format.md`,
  confirmed against the files a real run produced

## Where dates live

Four places, in two syntaxes. The nudge reads the three that are tables.

| file | field | syntax | read? |
|---|---|---|---|
| `tasks.md` | `Due` | table column, ISO or `-` | **yes** |
| `recurring.md` | `Next show` | table column, ISO | **yes** |
| `waiting.md` | `Chase on` | table column, ISO | **yes** |
| `projects.md` | `Deadline:` | bullet line, not a table | no — see Scope |

### `tasks.md` — verbatim, from the live file

```markdown
# Tasks

| Task | Bucket | Project | Area | Due | Start | Priority | Next step |
|------|--------|---------|------|-----|-------|----------|-----------|
| Send invoice to Acme | Upcoming | - | - | 2026-08-14 | - | normal | Prepare invoice and send to Acme |
| Read OpenClaw plugin docs | Anytime | - | - | - | - | normal | Open the plugin docs and read through |
```

- `Due` and `Start` are separate columns. `-` means absent.
- `Bucket` is one of Inbox, Today, Upcoming, Anytime, Someday, Waiting, Done
  (`views-and-sorting.md`). **`Done` is how completion is expressed** — items
  are not removed.
- `Priority` observed as `normal`; the skill's own examples show `high` and
  `low`. The vocabulary is not closed, so nothing may branch on it.

### `recurring.md` — verbatim

```markdown
| Task | Rule | Recreate from | Last done | Next show |
|------|------|---------------|-----------|-----------|
| Review cash runway | every Friday | completion | 2026-03-06 | 2026-03-13 |
```

**`Rule` is natural language and is never parsed.** `Next show` is the same
rule already resolved to a date by the skill. The nudge reads `Next show` and
nothing else here, so no natural-language date parsing enters this build.

## Traps

Two shapes in these files will fool a parser that looks for "lines containing
a date".

1. **`log.md` is almost entirely date-shaped lines**, and none of them are
   tasks:

   ```markdown
   - 2026-08-10: Captured "Send invoice to Acme" into Upcoming, due 2026-08-14
   ```

   A nudge built by scanning the directory would recite the change log every
   morning. **The parser reads named files only** — never a directory scan.

2. **Prose lines carrying dates sit inside the data files**, written by the
   agent:

   ```markdown
   _Empty — both captures on 2026-08-10 were clear enough to clarify immediately._
   ```

   So "is a table row" must be decided structurally, not by whether the line
   contains something date-shaped.

Consequences for `due.py`:

- read `~/task-list/tasks.md` and `~/task-list/recurring.md` by name;
- a row is a data row only if it begins with `|` and is not the header or the
  `|---|` separator;
- **index columns by header name, never by position** — the column order is
  the skill's, not ours, and it may reorder without telling us;
- a cell that is neither `-` nor a valid ISO date raises `UnparseableLine`;
- a missing header column raises too. A `Due` column that vanished is not a
  file with nothing due.

## What was observed on capture

An undated item did **not** go to `inbox.md`. It went to `tasks.md` with
`Bucket = Anytime`:

```
| Read OpenClaw plugin docs | Anytime | - | - | - | - | normal | ... |
```

`inbox.md` was left holding `_Empty — both captures on 2026-08-10 were clear
enough to clarify immediately._`

The spec assumed undated capture lands in Inbox. It does not, when the item is
already clear. **The undated backlog is `Bucket` in (`Anytime`, `Someday`),
plus whatever is genuinely in `inbox.md`** — the weekly review must look at
both or it will miss most of it.

## Scope, decided by the owner on 2026-08-10

The nudge reads **three** files: `tasks.md#Due`, `recurring.md#Next show`,
`waiting.md#Chase on`. All three are tables, so one parser covers them.

`waiting.md#Chase on` is in scope because a chase date is the one kind of
deadline the owner cannot advance alone — missing it means the other party
stays silent and the time passes anyway.

`projects.md#Deadline` is **out of scope**. It is a `- Deadline: <date>`
bullet, not a table row, so including it means a second parser for one more
source. It can be added later; it is recorded here so that "not implemented"
never reads as "no deadlines live there".

## ClawHub install, as it actually happened

```
openclaw skills install @ivangdavila/task-list --agent task
Downloading task-list@1.0.0 from ClawHub…
Installing to ~/.openclaw/workspace/task-agent/skills/task-list…
Installed task-list@1.0.0 -> ~/.openclaw/workspace/task-agent/skills/task-list
```

(Home paths above are relativized to `~`; the command printed them absolute.
The leak gate refuses an absolute home path in a commit, which is why the
quote is not byte-verbatim.)

**No trust warning and no prompt appeared.** The plan expected one and
instructed that it be read aloud before answering. It never fired, so
`--acknowledge-clawhub-risk` was never needed. Recorded because "the warning
was read" and "no warning exists" are different states, and only one of them
was true.

## Interim delivery, 2026-08-10

Discord is the intended channel and its plugin does not load (see below). The
owner chose to wait for a matching plugin rather than move the core, and to
work on the CLI meanwhile.

A CLI is a pull surface, and this agent's purpose dies if it only speaks when
asked — the days you do not look are the days you miss something. So the
interim path keeps the push:

- `TASK_DELIVER=notify` (the default) writes the full nudge to
  `~/.openclaw/workspace/task-agent/nudge/latest.md` and fires a macOS
  notification through `osascript`.
- The banner is only the knock. macOS truncates a long notification body, so
  the items live in the file and the banner carries a count and the path.
- `TASK_DELIVER=discord` is already written and unused. When a matching plugin
  ships, flip the variable; nothing above the seam changes.

The agent's reply text is read from `result.meta.finalAssistantVisibleText`
and success from the top-level `status`, both read off a live run. An earlier
draft assumed a `delivered` key. **There is no such key** — and a wrong key
here would have made every morning look successful.

## Environment blocker, 2026-08-10

The `discord` plugin is **disabled**, by the owner's decision, and must be
re-enabled before any delivery work (spec §11.1, plan Task 5).

Cause: the plugin is built for `2026.7.1`
(`builtWithOpenClawVersion: 2026.7.1`) and the core here is
`2026.7.2-beta.5`. It fails to load with

```
SyntaxError: The requested module 'openclaw/plugin-sdk/security-runtime'
does not provide an export named 'privateFileStore'
```

and the failure is not contained: mutating CLI commands abort entirely
(`openclaw agents add` refused, reproducibly, until the plugin was disabled).
`openclaw plugins inspect discord --runtime --json` reported
`status: "error"` and `toolNames: []`, so the plugin was already contributing
nothing when it was disabled.

ClawHub publishes `@openclaw/discord` at `v2026.7.1` — the same broken
version — and `@openclaw/slack` is also `v2026.7.1`, so switching channels
does not avoid it. The mismatch is that the core is a beta ahead of the
official plugin line.

**Re-enable with `openclaw plugins enable discord` once a build matching the
core is published.** Until then Tasks 5 and 6 cannot run, and no workaround
that makes an undelivered nudge look successful is acceptable.

## Registered jobs, 2026-08-10

| declaration | schedule | payload | timeout |
|---|---|---|---|
| `task-agent:daily` | `0 8 * * *` | command → `bin/nudge.sh` | 180s |
| `task-agent:weekly` | `0 10 * * 0` | message → weekly reset over Anytime/Someday/inbox | 300s |

Registered with `--agent task --session-key agent:task:<name>`. No
`--best-effort-deliver` and no `--no-deliver` on either.

Scripts are **copied** to `~/.openclaw/workspace/task-agent/bin/`, not linked:
the job stores an absolute command path and runs it months later, and this
repository is worked on in git worktrees that get deleted. **Editing a script
here does not update the deployed copy** — re-run the copy. Nothing detects a
stale deployment; that is a known gap.

### Two things the first scheduled run taught

**The interpreter is not the one you tested with.** The first run failed with
`command exited with code 2`. `sh -lc` — how cron invokes the command —
resolves `/usr/bin/python3`, macOS's bundled **3.9.6**, while an interactive
shell here finds a newer one. `due.py` died on a PEP 604 annotation
(`Sequence[str] | None`) evaluated at import. Fixed with
`from __future__ import annotations`, and guarded by a test that runs the
module under `/usr/bin/python3` itself rather than under whatever the
developer's shell offers.

This is also the clearest possible argument for the missing-source fix made
earlier the same day: **before it, this failure would have exited 0 with no
output every morning** and been indistinguishable from a quiet week.

**OpenClaw's own delivery failure does not fail the job.** The jobs carry a
default `announce -> last`, which cannot route because no channel is
configured. The run records `delivered: false` with a clear error and the job
status is still `ok`. So delivery must stay inside the command, where its
failure becomes an exit code we control — delegating it to `--announce` would
reproduce exactly the success-looking failure this build exists to prevent.

### Observed working, 2026-08-10

Captured through the agent ("file the quarterly tax return, due 2026-08-10"),
written to `tasks.md`, then the real cron job fired: `status: ok`,
`exitCode: 0`, and the nudge named that item and only that item. The Acme
invoice four days out and the undated docs item were both correctly absent.
