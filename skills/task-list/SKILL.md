---
name: task-list
description: >-
  Operate the owner's task store at `~/task-list/` from a Claude session — capture a task, say
  what is due, mark one done, run the weekly review. Use when the owner talks about their tasks,
  deadlines, backlog, or what they should be doing next. The same files are written by an OpenClaw
  agent and parsed by a scheduled nudge, so the layout is a contract with another program, not a
  formatting preference. Do not use this to design a task system; the store already exists. Do not
  use it for this repository's own TODO or decisions ledger.
---

# task-list

The store is `~/task-list/`. The path is fixed — it is hardcoded in the OpenClaw
skill that also writes there, so it is not configurable and not per-project.

**You are not the only writer.** Two other programs touch these files:

| who | what it does |
|---|---|
| the OpenClaw `task` agent | same store, same files, via `@ivangdavila/task-list` |
| the 08:00 cron nudge (`due.py`) | reads three tables and names what is due |

That is why the rules below are absolute. A column you rename, a date you write
in a different shape, a row you delete instead of closing — each one either
corrupts the other writer's view or makes the nudge fail. The nudge failing is
loud by design, but a morning it does not fire is a deadline the owner does not
hear about.

## If the store is missing

Say so and stop. Do not create it.

An absent `~/task-list/` means either the wrong machine or a store that moved.
Creating a fresh one there produces a second, empty task list that looks
healthy and holds nothing — and the owner would find out by missing something.
Ask before creating anything.

## The files

Read by name. **Never scan the directory** — see Traps.

| file | shape | what you use it for |
|---|---|---|
| `tasks.md` | table | everything with or without a date |
| `recurring.md` | table | repeating items, already resolved to a date |
| `waiting.md` | table | blocked on someone else |
| `inbox.md` | `- [ ]` bullets | raw capture not yet clarified |
| `projects.md` | headings + bullets | outcomes, with a `- Deadline:` line |
| `areas.md` | bullets | ongoing responsibilities, no end date |
| `log.md` | bullets | append-only record of state changes |

### `tasks.md`

```markdown
| Task | Bucket | Project | Area | Due | Start | Priority | Next step |
|------|--------|---------|------|-----|-------|----------|-----------|
| Send invoice to Acme | Upcoming | - | - | 2026-08-14 | - | normal | Prepare invoice and send |
```

- `Bucket` is one of Inbox, Today, Upcoming, Anytime, Someday, Waiting, Done.
- `Due` and `Start` are separate columns and independent.
- `-` means the cell is empty. An empty cell is not blank, it is `-`.
- `Priority` has been observed as `normal`, `high`, `low`. The vocabulary is not
  closed, so never branch on a value you have not seen in the file.

### `recurring.md`

```markdown
| Task | Rule | Recreate from | Last done | Next show |
|------|------|---------------|-----------|-----------|
| Review cash runway | every Friday | completion | 2026-03-06 | 2026-03-13 |
```

`Rule` is natural language. `Next show` is that rule already resolved to a date.
When you close a recurring item, update `Last done` and compute the new
`Next show` yourself — the date column is what everything downstream reads, and
nothing else parses `Rule`.

### `waiting.md`

```markdown
| Task | Waiting for | Since | Chase on | Next visible step |
|------|-------------|-------|----------|-------------------|
| Legal review of contract | Marta | 2026-03-04 | 2026-03-10 | Follow up if silent |
```

A chase date is the one kind of deadline the owner cannot advance alone. Treat
it as seriously as a due date.

## Rules that are not yours to change

1. **Find a column by its header name, never by position.** The header is the
   other writer's, and it may reorder without telling you.
2. **Never add, remove, or rename a column.** If you need something the schema
   does not hold, put it in `Next step` or say you cannot.
3. **Dates are `YYYY-MM-DD` or `-`. Nothing else, ever.** No `2026/08/14`, no
   "Friday", no empty cell. The nudge raises on anything else and goes quiet
   until someone repairs the file.
4. **Completion is `Bucket` → `Done`. Never delete a row.** The history is the
   point; a deleted row is a task the owner cannot prove they finished.
5. **Preserve every cell you did not mean to change**, including ones you do not
   understand. Rewrite the row, not the table.
6. **Do not reformat.** No realigning pipes, no sorting rows, no tidying. A
   whole-file rewrite hides the one line you actually changed and collides with
   the other writer.

## Operations

### Capture

The owner says a thing they need to do. Get it into the store in one turn — the
cost of capture must stay near zero or they stop capturing.

- With a date → a row in `tasks.md`, `Due` set, `Bucket` = `Today` or
  `Upcoming`.
- Without a date, but clear → a row in `tasks.md`, `Due` = `-`, `Bucket` =
  `Anytime` (or `Someday` if they signal it is not soon).
- Vague, or you would have to invent details → a `- [ ]` bullet in `inbox.md`
  in their own words. Do not clarify by guessing.
- Blocked on another person → `waiting.md`, with a `Chase on` date. If they did
  not give one, ask for it; a waiting item with no chase date is invisible.

Ask at most one question. If you would need two, capture it to `inbox.md` and
move on.

### Show what is due

Read `tasks.md`, `recurring.md`, `waiting.md`. Order by urgency: overdue first,
then today, then soonest. Name the file each item came from when it is not
`tasks.md` — "waiting on Marta" and "due" are different asks of the owner.

Skip `Bucket` = `Done`.

The 08:00 nudge answers this same question deterministically with `due.py`,
which is the authority for the scheduled run. In conversation you read the files
directly; if your answer and the nudge's ever disagree, the nudge is right and
the disagreement is a bug worth reporting.

### The undated backlog

`Bucket` in (`Anytime`, `Someday`) **plus** whatever is in `inbox.md`. Both.

The spec for this store originally assumed undated capture lands in `inbox.md`.
It does not — a capture clear enough to file goes straight to `tasks.md` with
`Bucket` = `Anytime`, and `inbox.md` stays nearly empty. Reviewing only
`inbox.md` misses most of the backlog.

### Weekly review

Walk the backlog above and ask, per item: still real? If yes, does it need a
date now, or a next step? If no, `Bucket` → `Done` or drop it from the list with
the owner's say-so. Then check `waiting.md` for chase dates that have passed and
`projects.md` for an active project with no visible next action.

Do not do this unprompted. It is the owner's Sunday, not yours.

### Logging

Append one line to `log.md` per meaningful state change:

```markdown
- 2026-08-10: Captured "Send invoice to Acme" into Upcoming, due 2026-08-14
```

Meaningful means the store changed. Not every mention, not every question asked.

## Traps

**`log.md` is almost entirely date-shaped lines and none of them are tasks.**
Anything that finds items by looking for dates will recite the changelog. Read
files by name; decide "is this a task" structurally, by the table it sits in.

**Prose inside the data files carries dates too**, written by the other agent:

```markdown
_Empty — both captures on 2026-08-10 were clear enough to clarify immediately._
```

So a line is a data row only if it starts with `|` and is neither the header nor
the `|---|` separator.

## Not in scope

- **The 08:00 push.** That is an OpenClaw cron job, and it exists because the
  days the owner does not look are the days something is missed. Nothing here
  replaces it.
- **`projects.md` deadlines.** The `- Deadline:` bullet is not a table row and
  the nudge does not read it. You may read it in conversation; do not imply it
  is being watched.
