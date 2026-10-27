# Managed ChatGPT windows are managed by AeroSpace

## Scope

The owner said: 「この2つ（窓が AeroSpace の外に出る件と、補助プロセスがたまる件）を TODO にします」, after a read-only investigation (2026-10-20) found why a background ChatGPT window seemed to follow the owner's window.

Observed: windows of managed instances started by `skills/chatgpt-app/scripts/ask.py` (`launch_command`, `start_managed`) are not listed by `aerospace list-windows --all`. AeroSpace parks windows of inactive workspaces off screen, but leaves these where they are, so they show over every workspace. At 04:40 all four running managed processes were outside AeroSpace. Those processes reported `ApplicationType="BackgroundOnly"`; that this is the cause is not proven. `skills/chatgpt-app/reference/parallel.md` says managed instances have "an AeroSpace room", and the `raise_window` docstring in `ask.py` assumes the same.

Finished:
- Every window of a running managed instance (ports 9336-9339) is listed by `aerospace list-windows --all`, as `skills/chatgpt-app/reference/parallel.md` already states.
- Managed instances still do not take keyboard focus when they start (`docs/specs/chatgpt-app-no-focus.md`).
- `skills/chatgpt-app/reference/parallel.md` and the `raise_window` docstring describe what was found and the behaviour after the change.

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
- `skills/chatgpt-app/reference/parallel.md`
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

`python3 -c 'import subprocess as s,time;A=["python3","skills/chatgpt-app/scripts/ask.py"];P=lambda:[l.split()[0] for l in s.run(["ps","-axo","pid,command"],capture_output=True,text=True).stdout.splitlines() if "MacOS/"+"ChatGPT --user-data-dir=" in l and "remote-debugging-port=933" in l];up=not P();up and s.run(A+["up","--port","9339"],check=True);time.sleep(5);w=set(s.run(["aerospace","list-windows","--all","--format","%{app-pid}"],capture_output=True,text=True).stdout.split());p=P();ok=bool(p) and all(x in w for x in p);up and s.run(A+["down","--port","9339"]);assert ok,(p,sorted(w))'`

## Non-goals

Choosing which AeroSpace workspace managed windows go to; changing the owner's AeroSpace or switcher configuration.

## Execution notes

Owned paths re-derived on readmission: Owner lifted the 2026-10-24 stop on ChatGPT rows

Reconciliation 8bd83e9d9489031d9968a8e6b71908138178b232 t-ah-20261020-043104 CONTINUE: Owner 2026-10-27 「再開してOK」 lifts the hold 「chatgpt系のtodoは全部停止にしてほしい」 recorded in 8bd83e9d; the off file is gone

Acceptance adjusted on the owner's word 「書き換えてOK」 (2026-10-28): the process-list needle is written as two joined string literals, so the checker's own `python3 -c` argv no longer matches it; what the check measures is unchanged.

2026-10-28 execution (build 26.1021.31345):
- The default startup already passed Acceptance after d7e6010f removed its headless flag. A same-profile comparison on 9339 reproduced the remaining optional path: `start_managed(headless=True)` reported `BackgroundOnly` with no AeroSpace windows; without the flag it reported `Foreground` with one AeroSpace window. Both preserved sampled keyboard focus and workspace. The comparison does not establish that the application type itself causes exclusion.
- `launch_command` now omits `--headless=new` for ports 9336–9339 even when requested. It retains `CODEX_ELECTRON_START_IN_BACKGROUND=1` and background `open -g`. Updated `parallel.md` and the startup/raise docstrings to distinguish visible inactive windows from headless process registration.
- After the change, the explicit headless request on 9339 produced a `Foreground` process and one AeroSpace window; all 91 focus samples matched the original frontmost application and workspace stayed 1.
- Acceptance passed with all four ports running: pids 32026/32387/32768/33144 had AeroSpace windows 42240/42249/42258/42267 respectively, one chat target each. All 387 startup/check focus samples matched the original frontmost application; workspace stayed 1. The probe closed its own four instances. An earlier fleet probe was interrupted when an independently started instance exited; it closed only its own instances before retrying.
- `agent.py verify --area other`: 102 passed, 3 opt-in conversation tests skipped. Disposable checks covered 16 managed launch combinations and the existing no-focus source assertions; `git diff --check` passed. No kept tests added, no conversations sent, and no AeroSpace/switcher configuration changed.

Reconciliation da7f9f4eb24be54f88af3e058b0142a4a6cc18cd t-ah-20261020-043104 DONE: Landed 043104-2 at 79d03eb2b7b74b8168f8a6e6e2192b0cd07eee3e

## Source text

「この2つ（窓が AeroSpace の外に出る件と、補助プロセスがたまる件）を TODO にします」
