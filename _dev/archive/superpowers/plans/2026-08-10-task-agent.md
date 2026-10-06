# Task agent implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** A deadline never passes unnoticed, by layering a deterministic
nudge onto `@ivangdavila/task-list` running on OpenClaw, delivered to Discord.

**Architecture:** `task-list` owns capture and the list. This build adds a
cron-driven nudge: a shell command computes what is due (strictly, no model),
hands the closed list to an agent turn for wording, and delivers to Discord.
Silence means nothing is due; every other outcome is a loud failure.

**Tech Stack:** OpenClaw `2026.7.2-beta.5`, Python 3 (stdlib only), the
OpenClaw CLI (`cron`, `agent`, `agents`, `config`, `skills`, `security`).

**Spec:** `_dev/archive/superpowers/specs/2026-08-10-task-agent-design.md`. Section
numbers below (§) refer to it.

## Global Constraints

- **`--best-effort-deliver` and `--no-deliver` are never passed** to any cron
  job in this build (§6). An undelivered nudge must never be a successful run.
- **`--timeout-seconds` is set on every cron job**, and a timed-out run is a
  failure, not a skipped day (§5.3).
- **The due computation never asks a model.** A model may word the nudge; it
  may not decide what is due (§5.1).
- **The strict parser fails the job on any line it cannot parse** (§5.6).
  Silence is reserved for "nothing is due" and must mean nothing else.
- **`--force-install` is never used**, and `--acknowledge-clawhub-risk` is not
  passed before the warning it suppresses has been read aloud (§11.2).
- **Skill install is scoped with `--agent <id>`.** The default target is the
  default agent, which `openclaw security audit` reports as a permissive
  tool-policy context (§11.2).
- `~/task-list/` holds personal data, lives outside this repository, and is
  never committed (§4.7).
- Model-facing documents, commit messages and code comments are English.
- Every commit passes `bash skills/leak-check/leak_scan.sh`.
- OpenClaw is **beta**. Any flag this plan names was read from `--help` on
  2026-08-10; if a command rejects a flag, stop and report rather than
  substituting one.

## File Structure

| path | responsibility |
|---|---|
| `harness/openclaw/task-agent/due.py` | pure: read task-list files, return the items due today. No I/O beyond reading the named files, no network, no OpenClaw calls. Testable alone. |
| `harness/openclaw/task-agent/nudge.sh` | the cron payload: run `due.py`, exit 0 silently when empty, otherwise invoke the agent turn and turn its JSON result into an exit code. |
| `harness/openclaw/task-agent/tests/test_due.py` | tests for `due.py`, including every malformed-input case that must fail loudly. |
| `harness/openclaw/task-agent/README.md` | what the format contract is, discovered in Task 1, and how to re-check it. |
| `docs/decisions/units/d-ah-20260810-014.md` | why OpenClaw assets live under `harness/openclaw/`. |

`due.py` and `nudge.sh` are split because one is deterministic logic worth
testing exhaustively and the other is process orchestration that needs a live
gateway. Keeping them in one file would make the logic untestable without
OpenClaw running.

---

### Task 1: Discovery — the format contract

Nothing downstream can be written correctly until the real file format is
known. The spec says so explicitly (§4.7): the date syntax is not public.

**Files:**
- Create: `docs/decisions/units/d-ah-20260810-014.md`
- Create: `harness/openclaw/task-agent/README.md`

**Interfaces:**
- Produces: the field syntax that `due.py` (Task 2) parses, written into
  `README.md` as a table of every observed field with a real example line.

- [ ] **Step 1: Record where OpenClaw assets live**

This repository is described as the canonical source for the Claude and Codex
harness. OpenClaw is a third runtime and this is the first asset for it, so
the location is a decision, not a detail.

Write `docs/decisions/units/d-ah-20260810-014.md` following the existing unit
format (read two neighbours in `docs/decisions/units/` first). The question:
where do OpenClaw-targeted assets live, given that `skills/` packages are
declared with `targets` for the Claude and Codex surfaces and a skill package
declared there would be mis-installed. The choice: `harness/openclaw/<name>/`,
because `harness/` already holds surface and machine configuration rather than
installable skill packages.

Run: `python3 scripts/check_decision_records.py`
Expected: no errors.

- [ ] **Step 2: Create the agent, unbound**

Discord is not configured yet (§4.4, §11.1), and binding a channel that does
not exist would fail. Create the agent without a binding; Task 5 binds it.

```bash
openclaw agents add task \
  --workspace ~/.openclaw/workspace/task-agent \
  --non-interactive --json
```

Expected: JSON naming the created agent. Record its id — every later command
uses it. If the id is not `task`, use the id the command reports, not this
one.

Verify: `openclaw agents list` shows it.

- [ ] **Step 3: Read the ClawHub risk warning, then install scoped**

```bash
openclaw skills install @ivangdavila/task-list --agent task
```

Do **not** pass `--acknowledge-clawhub-risk` on this first run. Let it print
the trust warning, read it, and put it verbatim into `README.md` under
"ClawHub trust warning, as shown on 2026-08-10". Only then answer the prompt.

If the install refuses because a scan is pending, wait and retry. Do not pass
`--force-install` (Global Constraints).

Verify: `openclaw skills info task-list --agent task` reports it ready.

- [ ] **Step 4: Run the skill's own setup and capture two real items**

The skill states that `~/task-list/` is created by its `setup.md` when
missing. Use the agent to do it the way a user would:

```bash
openclaw agent --agent task --local --json \
  -m "Set up the task list. Then add: send invoice to Acme, due 2026-08-14. And add: read the OpenClaw plugin docs, no deadline."
```

Two items on purpose: one dated, one not. The undated one is what proves
capture is not blocked on a missing field (§5.2) and gives Task 2 a real
example of an item with no date.

- [ ] **Step 5: Write down the format that actually exists**

```bash
ls -la ~/task-list/
```

Then read `~/task-list/tasks.md`, `~/task-list/inbox.md` and
`~/task-list/recurring.md`, plus the skill's own `recurrence-and-waiting.md`
under its install directory.

Write `harness/openclaw/task-agent/README.md` containing:

1. every date-bearing field, with a **verbatim example line** copied from the
   real file — not a paraphrase;
2. where a dated item lives versus an undated one;
3. how recurrence is expressed;
4. how a completed item is represented (does it move to `log.md`, or gain a
   marker in place?);
5. anything ambiguous, listed explicitly as ambiguous.

Point 5 matters more than the rest. An ambiguity recorded here becomes a
parser that refuses; an ambiguity smoothed over here becomes a nudge that
silently skips an item.

- [ ] **Step 6: Commit**

```bash
git add docs/decisions/units/d-ah-20260810-014.md harness/openclaw/task-agent/README.md
git commit -m "task-agent: the format contract, read off the installed skill"
```

---

### Task 2: `due.py` — the deterministic selection

**Files:**
- Create: `harness/openclaw/task-agent/due.py`
- Test: `harness/openclaw/task-agent/tests/test_due.py`

**Interfaces:**
- Consumes: the format contract from Task 1 (`README.md`).
- Produces:
  - `select(text_by_file: dict[str, str], today: datetime.date, offsets: list[int]) -> list[Item]`
  - `Item` is a dataclass with `title: str`, `due: datetime.date`, `days_left: int`, `source_line: str`.
  - `class UnparseableLine(Exception)` carrying the file name, 1-based line
    number and the offending text.
  - CLI: `python3 due.py --root ~/task-list --today YYYY-MM-DD --offsets 3,1,0`
    printing one item per line to stdout; exit `0` with output, `0` with no
    output when nothing is due, `2` on `UnparseableLine`.

`select` takes file **contents**, not paths, so every test is a string
literal and no test touches `$HOME`.

- [ ] **Step 1: Write the failing tests**

**Resolved on 2026-08-10.** The date-shaped literals below were written before
the format was known, because it is not published and only an install reveals
it. Task 1 has since read it off a live install, so the real syntax now lives
in `harness/openclaw/task-agent/README.md` and the concrete case list in
`.superpowers/sdd/task-2-brief.md`. **Those two are the requirements; the
placeholders below are history.**

Two corrections they carry that this task was originally written without:

- three sources, not two — `waiting.md#Chase on` joins `tasks.md#Due` and
  `recurring.md#Next show`, all three being tables;
- recurrence never needs a natural-language date parser, because
  `recurring.md` stores the rule *and* the already-resolved `Next show` date.

Use the real example lines from `README.md`. Do not invent syntax.

```python
import datetime
import pytest
from due import select, UnparseableLine

TODAY = datetime.date(2026, 8, 10)
OFFSETS = [3, 1, 0]


def test_item_at_an_offset_is_selected():
    files = {"tasks.md": "<verbatim dated line from README, due 2026-08-13>"}
    assert [i.title for i in select(files, TODAY, OFFSETS)] == ["send invoice to Acme"]


def test_item_between_offsets_is_not_selected():
    """Due in 2 days: not 3, not 1, not 0. The whole point of offsets over a
    window is that the quiet days stay quiet."""
    files = {"tasks.md": "<same line, due 2026-08-12>"}
    assert select(files, TODAY, OFFSETS) == []


def test_item_far_out_is_not_selected():
    files = {"tasks.md": "<same line, due 2026-09-30>"}
    assert select(files, TODAY, OFFSETS) == []


def test_overdue_item_is_selected():
    """An item past its date is the failure this build exists to prevent. It
    must not fall off the end of the offset list."""
    files = {"tasks.md": "<same line, due 2026-08-01>"}
    assert len(select(files, TODAY, OFFSETS)) == 1


def test_undated_item_is_never_selected():
    files = {"inbox.md": "<verbatim undated line from README>"}
    assert select(files, TODAY, OFFSETS) == []


def test_completed_item_is_not_selected():
    files = {"tasks.md": "<verbatim completed-item line from README, due 2026-08-10>"}
    assert select(files, TODAY, OFFSETS) == []


def test_a_line_that_looks_dated_but_does_not_parse_raises():
    """The silent-miss failure mode, made loud. A line carrying something
    date-shaped that the parser cannot read is never skipped."""
    files = {"tasks.md": "- [ ] pay the tax bill (due: next tuesday)"}
    with pytest.raises(UnparseableLine) as excinfo:
        select(files, TODAY, OFFSETS)
    assert "tasks.md" in str(excinfo.value)
    assert "1" in str(excinfo.value)


def test_an_impossible_date_raises_rather_than_being_dropped():
    files = {"tasks.md": "<dated line with 2026-02-30>"}
    with pytest.raises(UnparseableLine):
        select(files, TODAY, OFFSETS)


def test_prose_without_any_date_shape_is_ignored_quietly():
    """Not every line is a task. Only date-shaped lines that fail to parse are
    an error; a heading is not."""
    files = {"tasks.md": "# Today\n\nSome note the user typed.\n"}
    assert select(files, TODAY, OFFSETS) == []
```

- [ ] **Step 2: Run them and watch them fail**

Run: `cd harness/openclaw/task-agent && python3 -m pytest tests/ -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'due'`.

- [ ] **Step 3: Implement `due.py`**

Write the minimum that passes. Required behaviours, all covered above:

- a line is a *candidate* if it matches the date-bearing shape from Task 1;
- a candidate that does not yield a valid `datetime.date` raises
  `UnparseableLine` — never `continue`;
- selection is `days_left in offsets or days_left < 0`, where
  `days_left = (due - today).days`;
- completed items are excluded;
- files absent from the dict are simply absent — no crash, no default.

Keep the date-shape regex in one module-level constant with a comment naming
the `README.md` line it was derived from.

- [ ] **Step 4: Run the tests**

Run: `python3 -m pytest tests/ -q`
Expected: all pass.

- [ ] **Step 5: Mutation-check the loud failures**

The two tests that matter most are the ones asserting a raise. Confirm they
are real: temporarily change the `raise UnparseableLine(...)` to `continue`,
re-run, and confirm **exactly those tests fail**. Restore.

Report the result in the task report. A check that does not fail when reverted
is not a check.

- [ ] **Step 6: Commit**

```bash
git add harness/openclaw/task-agent/due.py harness/openclaw/task-agent/tests/test_due.py
git commit -m "task-agent: what is due is a clock question, so a clock answers it"
```

---

### Task 3: `nudge.sh` — the cron payload

**Files:**
- Create: `harness/openclaw/task-agent/nudge.sh`

**Interfaces:**
- Consumes: `due.py`'s CLI contract (Task 2).
- Produces: the exact command string Task 4 registers with `cron add`.

Exit codes are the whole point of this file: `0` = delivered, or nothing was
due; `2` = the store could not be parsed; `3` = there was something to say and
saying it failed.

- [ ] **Step 1: Write it**

```sh
#!/bin/sh
# The cron payload. Computes first, speaks second, and never confuses
# "nothing to say" with "could not say it".
set -eu

ROOT="${TASK_LIST_ROOT:-$HOME/task-list}"
AGENT="${TASK_AGENT_ID:-task}"
OFFSETS="${TASK_OFFSETS:-3,1,0}"
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

DUE=$(mktemp)
trap 'rm -f "$DUE"' EXIT

# Exit 2 from due.py means a line could not be parsed. Propagate it: a store
# we cannot read is not a store with nothing due.
if ! python3 "$HERE/due.py" --root "$ROOT" --offsets "$OFFSETS" > "$DUE"; then
  echo "due.py could not parse the store" >&2
  exit 2
fi

# Nothing due. Deliver nothing at all -- not an all-clear, not an empty
# message. Silence is the designed output (spec 5.3).
if [ ! -s "$DUE" ]; then
  exit 0
fi

RESULT=$(openclaw agent --agent "$AGENT" --json \
  --deliver --channel discord \
  --session-key "agent:$AGENT:nudge" \
  --message-file "$DUE") || {
  echo "agent turn failed" >&2
  exit 3
}

# A turn that ran but did not deliver is the failure this build exists to
# prevent, so it must not exit 0.
printf '%s' "$RESULT" | python3 -c '
import json, sys
r = json.load(sys.stdin)
sys.exit(0 if r.get("delivered") else 3)
' || exit 3
```

- [ ] **Step 2: Verify the empty case delivers nothing**

```bash
chmod +x harness/openclaw/task-agent/nudge.sh
TASK_LIST_ROOT=$(mktemp -d) harness/openclaw/task-agent/nudge.sh; echo "exit: $?"
```
Expected: `exit: 0`, no output, and **no Discord message**. An empty temp
directory has nothing due.

- [ ] **Step 3: Verify the unparseable case fails**

```bash
D=$(mktemp -d); printf -- '- [ ] pay the tax bill (due: next tuesday)\n' > "$D/tasks.md"
TASK_LIST_ROOT="$D" harness/openclaw/task-agent/nudge.sh; echo "exit: $?"
```
Expected: `exit: 2` and a message on stderr.

- [ ] **Step 4: Confirm the delivered-key name against reality**

The `delivered` key in Step 1 is an assumption about `openclaw agent --json`
output. Verify it:

```bash
openclaw agent --agent task --json -m "reply with the single word ok" | head -20
```

Read the actual keys. If the success signal is named differently, fix
`nudge.sh` to read the real key and say so in the task report. **Do not leave
a guessed key in place** — a wrong key here makes every run look successful.

- [ ] **Step 5: Commit**

```bash
git add harness/openclaw/task-agent/nudge.sh
git commit -m "task-agent: silence and failure must not share an exit code"
```

---

### Task 4: Narrow the agent's tools

**Files:**
- Modify: OpenClaw config via `openclaw config` (not a repo file)
- Modify: `harness/openclaw/task-agent/README.md` (record the applied values)

- [ ] **Step 1: Read what the agent has now**

```bash
openclaw config get agents.entries.task.tools
openclaw security audit | head -40
```

Record whether `agents.entries.task` appears as a permissive context.

- [ ] **Step 2: Apply the narrow policy**

Set `profile` to `messaging` and add an explicit allowlist covering only the
store read/write and Discord send the design permits (§6.1). Use the real
tool ids observed in Step 1 — **do not guess ids**; if they cannot be
enumerated, stop and report rather than inventing a list.

```bash
openclaw config set agents.entries.task.tools.profile messaging
```

- [ ] **Step 3: Prove the narrowing took effect**

```bash
openclaw security audit | grep -A3 permissive
```
Expected: `agents.entries.task` is **not** listed among permissive tool-policy
contexts. This is success criterion 5 (§8).

A `tools` list that resolves to zero refuses to start, which is loud and fine.
A list that resolves to fewer tools than intended is the dangerous case, and
Task 6's criterion 3 is what catches it.

- [ ] **Step 4: Commit the record**

```bash
git add harness/openclaw/task-agent/README.md
git commit -m "task-agent: the agent that reads untrusted input gets the narrow list"
```

---

### Task 5: Register the cron jobs

**Blocked on the owner:** Discord must be configured (§11.1). Confirm before
starting:

```bash
openclaw channels list
```
If it still says "no configured chat channels", **stop and report BLOCKED**.
Do not register jobs that cannot deliver, and do not work around it with
`--best-effort-deliver`.

- [ ] **Step 1: Bind the agent to Discord**

```bash
openclaw agents bind task discord
openclaw agents bindings
```

- [ ] **Step 2: Deploy the scripts somewhere that outlives the branch**

The cron job stores the command path it is given and runs it months later. A
path inside a git worktree is not a place to point it: this plan is being
implemented in `.worktrees/task-agent`, and finishing the branch **deletes
that directory**. The job would then fail every morning — or, worse, be
edited into `--best-effort-deliver` by whoever debugs it.

```bash
DEPLOY=~/.openclaw/workspace/task-agent/bin
mkdir -p "$DEPLOY"
cp harness/openclaw/task-agent/due.py harness/openclaw/task-agent/nudge.sh "$DEPLOY/"
chmod +x "$DEPLOY/nudge.sh"
```

The repository stays the source; `$DEPLOY` is an install surface, the same
relationship `CLAUDE.md` describes for the Claude and Codex skill surfaces.
Record in `README.md` that **changing either script means re-running this copy**
— nothing here detects a stale deployment, and that is a known gap rather than
an oversight.

- [ ] **Step 3: Register the daily nudge**

```bash
openclaw cron add "Task nudge (daily)" \
  --cron "0 8 * * *" \
  --agent task \
  --command "$HOME/.openclaw/workspace/task-agent/bin/nudge.sh" \
  --command-cwd "$HOME/.openclaw/workspace/task-agent/bin" \
  --timeout-seconds 120 \
  --session-key "agent:task:nudge" \
  --declaration-key task-agent:daily
```

No `--best-effort-deliver`. No `--no-deliver`. No `--announce`: delivery is
`nudge.sh`'s job through `openclaw agent --deliver`, and adding a second
delivery path would make a failed nudge look like a delivered one.

- [ ] **Step 4: Register the weekly review**

```bash
openclaw cron add "Task review (weekly)" \
  --cron "0 10 * * 0" \
  --agent task \
  --message "Run the task-list weekly reset. List everything with no date and ask, for each, whether to give it a date or drop it. If there is nothing undated, say nothing." \
  --timeout-seconds 300 \
  --session-key "agent:task:review" \
  --declaration-key task-agent:weekly
```

This one is a message payload, not a command: the weekly review is judgement
about undated work, and there is no clock question inside it to protect.

- [ ] **Step 5: Verify the registration, flag by flag**

```bash
openclaw cron get <daily-job-id>
openclaw cron get <weekly-job-id>
```

Confirm in the JSON: the schedule, the agent id, the timeout, **and the
absence of any best-effort or no-deliver flag**. Paste both JSON blobs into
the task report.

- [ ] **Step 6: Fire the daily job on demand**

```bash
openclaw cron run <daily-job-id>
openclaw cron runs | head -5
```
With nothing due, expect a successful run and **no Discord message**.

- [ ] **Step 7: Commit the registration commands**

Add the exact commands used to `README.md` so the jobs can be rebuilt, then:

```bash
git add harness/openclaw/task-agent/README.md
git commit -m "task-agent: register the two jobs, and record what they were given"
```

---

### Task 6: End-to-end verification

**Blocked on:** Tasks 1-5, and Discord configured.

This task produces evidence, not code. Every check below is observed from
outside the agent — none of them reads its body or believes its report.

- [ ] **Step 1: Criterion 1 — a due item is named**

Add an item due in exactly 3 days through Discord, then:

```bash
openclaw cron run <daily-job-id>
```
Expected: a Discord message naming that item. Record the message text.

- [ ] **Step 2: Criterion 1b — an item outside the offsets is not named**

Add an item due in 5 days. Fire the job. Expected: the 5-day item is **absent**
from the message.

- [ ] **Step 3: Criterion 2 — silence**

Mark or remove every due item so nothing is within an offset. Fire the job.
Expected: **zero messages**. Confirm by reading the channel, not by reading
the job's exit code.

- [ ] **Step 4: Criterion 3 — the reply reaches the store**

Reply `done` to a nudged item in Discord. Then:

```bash
grep -n "<the item title>" ~/task-list/*.md
```
Expected: the item is completed in the files. **Read the files; do not accept
the agent's statement that it did it.**

- [ ] **Step 5: Criterion 4 — failed delivery fails the job**

Temporarily point the job at an unreachable delivery target (or disable the
Discord account), fire it with something due, then:

```bash
openclaw cron runs | head -5
```
Expected: the run is recorded **failed**. Restore the configuration
afterwards and note in the report exactly what was changed and restored.

- [ ] **Step 6: Criterion 5 — the audit stays clean**

```bash
openclaw security audit
```
Expected: `agents.entries.task` is not a permissive context.

- [ ] **Step 7: Repeat until it has worked more than once**

Run Steps 1-4 on three separate days, or with the system date advanced across
three separate scheduled firings. Record each observation with its date and
the delivered text.

Three is a **stopping condition for this step, not the completion condition**
(§8). If a run fails, the count restarts — the point is consecutive
observations, not three successes among any number of attempts.

- [ ] **Step 8: Write the evidence up**

Record every observation in `harness/openclaw/task-agent/README.md` under
"Verification, <date>", including the criteria that failed first and what was
changed. A verification record that lists only successes is not a record.

```bash
git add harness/openclaw/task-agent/README.md
git commit -m "task-agent: what was observed, including what failed first"
```

---

## Held out from these tasks

Criteria 6 and 7 in §8 are deliberately **not** in Task 6 and must not be
added to it. They are checked once by the controller after this plan
completes, so that no implementer and no repair loop can tune to them.

## After the plan

Per the skill: file back at most two dictionary entries, once, after
verification (§10) — `runtimes/openclaw.md`, plus one pattern instance if this
build hit and fixed something worth carrying. Then update the `completion`
column of this build's row in `skills/agent-forge/reference/builds.md`, which
currently reads `pending`.
