# An investigation's messages follow its agent's Claude session to the pane it runs in

## Scope

An investigation's records name the herdr pane its agent was started in: the
entry of `_dev/explore/NAME/herdr/ledger.json` and `herdr` in
`_dev/explore/NAME/status.json`. `investigate.py` delivers a bare check's
findings (`notify`) and the main session's text (`tell`) through
`harness/workers/scripts/deliver.py --target NAME --created-file LEDGER`,
which sends to that entry's `pane_id`. When the agent's Claude session runs in
another pane, as when `adopt` has closed the agent's tab and the session is
resumed in a new tab, the delivery stops with `agent target PANE not found`
and nothing reaches the agent.

Completion condition: when an investigation's ledger entry records its
agent's `agent_session` and that agent runs in a herdr pane other than the one
its records name, with exactly one herdr agent holding that session, a
bare check's findings and an `investigate.py tell` message reach that agent's
session, instead of stopping with `agent target ... not found`.

Finished:

1. The investigation records its agent's Claude session. After `start`'s
   launch delivery, and before each `notify` or `tell` delivery, when the
   ledger entry records no `agent_session` and its recorded pane holds the
   agent that entry launched (`P.matches_agent` of
   `harness/workers/scripts/_reports.py`), the entry gets that agent's herdr
   session identity (`P.session_identity`) as `agent_session`, as
   `P.remember_session` writes it for `wait_any.py`.
2. Before a `notify` or `tell` delivery whose ledger entry records an
   `agent_session`, `investigate.py` checks that the entry's recorded pane
   holds an agent with that session. If it does not, and `herdr agent list`
   shows exactly one agent with that session identity, the
   entry is rebound to that agent's pane as
   `harness/workers/scripts/round.py` `recover_reboot` rebinds a restored
   session: the entry's `pane_id`, `tab_id`, `workspace_id` and `boot_id`
   become the found agent's and the current boot, `agent_session` and
   `restored_session` are the session, and the ledger's top-level
   `workspace` becomes the found agent's workspace. The delivery then goes
   through `deliver.py` as today and reaches that pane.
3. With no such agent, or more than one, nothing is rebound and the delivery
   stops as today.
4. A rebound entry is bound to its agent by the session for every later use of
   the ledger (`P.binding` with `restored_session`), so `deliver.py` sends to
   that pane only while it holds the session.

## Non-goals

- An investigation whose ledger recorded no `agent_session` before its pane
  went away, such as TDF's test-refactor, is not rebound; its delivery stops
  as today.
- `deliver.py` and other callers that deliver by a ledger pane (farm lane
  workers, the Supervisor) are unchanged.

Relevant files: `scripts/investigate.py`, `harness/workers/scripts/_reports.py`.
