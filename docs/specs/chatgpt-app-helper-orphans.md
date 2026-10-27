# Stopping a managed ChatGPT instance leaves no helper process behind

## Scope

The owner said: 「この2つ（窓が AeroSpace の外に出る件と、補助プロセスがたまる件）を TODO にします」, after a read-only investigation (2026-10-20) found leftover ChatGPT helper processes.

Observed: `ps` showed 121, later 125, `ChatGPT.app/Contents/Resources/native/bare-modifier-monitor --key DoubleCommand --immediate` processes whose parent is pid 1, the oldest from 2026-10-18. A running instance's monitor is its child; once the app quits, the monitor stays. It looks like one per ChatGPT start, managed instances included. Managed instances are started and stopped by `skills/chatgpt-app/scripts/ask.py` (`start_managed`, `stop_instance`, `_quit_with_helpers`, the `down` command and the reaper `reap`).

Finished:
- When `ask.py` stops a managed instance, by `down` or by the reaper, no `bare-modifier-monitor` process that instance started remains.
- Processes of the owner's own app and of the viewer are never stopped.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261020-165211.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261026-014340.md`
- `docs/failures/f-ah-20261026-022907.md`
- `docs/human-input.jsonl`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-replace-held-draft.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `skills/chatgpt-app/SKILL.md`
- `skills/chatgpt-app/reference/owner-view.md`
- `skills/chatgpt-app/reference/ui-contract.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/scripts/outcomes.py`
- `skills/chatgpt-app/scripts/render_check.py`
- `skills/chatgpt-app/scripts/script_ownership.json`
- `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`
- `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`
- `skills/chatgpt-app/scripts/tests/test_send_guards.py`
- `skills/herdr-ops/scripts/outside_check.py`

## Acceptance

`python3 -c 'import subprocess as s,time;A=["python3","skills/chatgpt-app/scripts/ask.py"];O=lambda:sum(1 for l in s.run(["ps","-axo","ppid,command"],capture_output=True,text=True).stdout.splitlines() if "bare-modifier-monitor" in l and l.split()[0]=="1");assert "remote-debugging-port="+"9339" not in s.run(["ps","-axo","command"],capture_output=True,text=True).stdout,"port 9339 is in use; rerun later";n=O();s.run(A+["up","--port","9339"],check=True);time.sleep(5);s.run(A+["down","--port","9339"],check=True);time.sleep(5);assert O()<=n,(n,O())'`

## Non-goals

Stopping helper processes left by the owner's own app; removing the monitors that already exist.

## Execution notes

Owned paths re-derived on readmission: Owner lifted the 2026-10-24 stop on ChatGPT rows

Reconciliation 8bd83e9d9489031d9968a8e6b71908138178b232 t-ah-20261020-043109 CONTINUE: Owner 2026-10-27 「再開してOK」 lifts the hold 「chatgpt系のtodoは全部停止にしてほしい」 recorded in 8bd83e9d; the off file is gone

Acceptance adjusted on the owner's word 「書き換えてOK」 (2026-10-28): the process-list needle is written as two joined string literals, so the checker's own `python3 -c` argv no longer matches it; what the check measures is unchanged.

Implemented 2026-10-28: managed shutdown captures direct modifier-monitor children
before quitting and during the shutdown wait. Cleanup rechecks each captured
child's microsecond start identity and executable after reparenting; it does not
infer ownership from orphan status. Viewer and unmanaged instances are excluded
from modifier-monitor collection.

Validation: the Acceptance command passed (112 orphan monitors before and after).
A live `reap_once(idle_s=0)` check restricted to the newly started port 9339 also
removed its captured monitor; all 112 pre-existing app/monitor identities remained
unchanged across both runs. `agent.py verify --area other` passed (102 passed,
3 real-conversation tests skipped). Five disposable checks covered direct-child
ownership, parent/child PID reuse, executable changes, viewer/unmanaged exclusion,
and a monitor appearing during shutdown. No kept tests were added. The initial
Acceptance attempt met its port-in-use precondition; the successful retry ran
after the port cleared.

The contract command `python3 scripts/todo_v3.py acceptance --row
t-ah-20261020-043109` also passed. An intervening run failed its aggregate orphan
count check (113 to 115) while other managed instances were launching and
quitting. The successful contract run was observed by process identity: its new
port-9339 app (33965) and monitor (34050) exited; a monitor belonging to an
already-running port-9339 app was preserved. The aggregate count measures all
instances on this shared machine, so concurrent lifecycle activity can affect it.

Reconciliation 14065f59aa6fcc7e411be14ca01010c3c90a7403 t-ah-20261020-043109 DONE: Landed 043109-3 at 88e2f4780cb5522eb4d6d42a224973c981a14b8b

## Source text

「この2つ（窓が AeroSpace の外に出る件と、補助プロセスがたまる件）を TODO にします」
