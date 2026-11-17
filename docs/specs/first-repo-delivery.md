# A later delivery to a worker whose launch was left submitted sends its own text

## Scope

Completion condition: when a repository newly created and set up on this
machine has its first investigation, the findings of that investigation's
first bare check arrive in the investigate agent's tab without anyone
resending them.

In a folder Claude Code has not yet trusted, the investigate agent launched by
`scripts/investigate.py start` stops at Claude Code's trust question. The
launch's `harness/workers/scripts/deliver.py` run then observes the worker
`blocked`, refuses, and leaves the ledger entry in
`_dev/explore/NAME/herdr/ledger.json` at `spawn_state: "submitted"`; the owner
answers the question and the agent works. That launch behaviour is unchanged.

Finished:

1. A `deliver.py` run whose ledger entry is `submitted` and whose text is the
   launch's brief (the content of the entry's `brief_file`) is a rerun of the
   launch: it observes the launch and never submits it again, as today
   (d-ah-20261009-190153).
2. A `deliver.py` run whose ledger entry is `submitted` and whose text is not
   the launch's brief, such as `notify`'s `[bare check] ` findings or `tell`'s
   `[main session] ` text, observes the launch as today. When the launch is
   confirmed, the run records the entry `running` as today and then delivers
   its own text as it delivers a text to an entry already `running`: it reads
   the agent's prior status, sends the text through `send_prompt`, and
   confirms or refuses that prompt as for any later prompt. When the launch is
   not confirmed (blocked, gone, launched but unregistered, or unconfirmed),
   the run refuses as today and sends nothing.
3. A `deliver.py` run whose text is not the launch's brief never exits 0
   without that text having been sent: the success the launch path emits for
   an observed launch (`delivered(seen["confirmed_by"], ...)` in `_launch`, and
   `existing_dispatch` in `launch` when the entry has become `running` under
   the launch lock) is emitted only for a run whose text is the launch's brief;
   for any other text, that success is removed and the run goes on to item 2's
   prompt.
4. `investigate.py` `notify` and `tell` are unchanged: they call `deliver.py`
   as today, and a nonzero exit is still raised as their refusal.

Relevant files: `harness/workers/scripts/deliver.py` (its `launch`, `_launch`
and `deliver`, and the comment in `deliver` that says a submitted entry is
only observed again). No `.md` file outside `docs/decisions/` and `_dev/` describes the
removed success.

## Non-goals

- The Claude Code trust question is not answered or avoided: no folder is
  trusted in advance in `~/.claude.json`, and no key is pressed for it.
- `start`'s handling of a launch observed `blocked` is unchanged: it still
  refuses and writes `"failed"` into `status.json`, and the launch is not
  waited on or re-sent.
- A run whose text is the launch's brief still sends nothing to a submitted
  entry.
