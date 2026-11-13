# chatgpt-app: managed instances do not take the owner's keyboard focus

## Scope

The owner said: 「流石にこんなchatgpt起動されるのはうざいんだけど何をやっているんだ。」, then 「窓が出なくなる方法があるのか別途調査させて」, and chose 「案1」: windows may stay visible, but managed instances do not take keyboard focus.

On 2026-10-19 managed instances started with `--headless=new` showed windows and the owner's keystrokes landed in their composers. An investigation (read-only) found:

- ChatGPT.app (bundle `com.openai.codex`, Electron 42.3.0) ignores `--headless=new`. At startup its main process calls `show()` then `focus()` on the primary window unless the environment variable `CODEX_ELECTRON_START_IN_BACKGROUND` is `1`, in which case it calls `showInactive()`. This variable is internal to the app and undocumented.
- `skills/chatgpt-app/scripts/ask.py` `menu_click` (reached from `open_window` when every window is in use) makes the instance frontmost with AppleScript `set frontmost of p to true` for at least 0.5 s to click File > New Window.
- `skills/chatgpt-app/reference/parallel.md` says "Headless instances have no menu bar or AeroSpace room", which the app's behaviour contradicts.

Finished behaviour:

- Every managed instance is launched with `CODEX_ELECTRON_START_IN_BACKGROUND=1` in its environment.
- No send, reply, fetch or allocation path makes a managed instance frontmost or gives it keyboard focus. `signin` and `show`, which open a window for the owner on purpose, keep their behaviour.
- `reference/parallel.md` and any other skill document that says headless instances have no window or menu bar describe what the app actually does.

## Owned paths

- `skills/chatgpt-app/**`

## Acceptance

`bash -c 'env -u CHATGPT_APP_E2E python3 -m pytest -q skills/chatgpt-app/scripts/tests && grep -q CODEX_ELECTRON_START_IN_BACKGROUND=1 skills/chatgpt-app/scripts/ask.py && ! grep -q "set frontmost of p to true" skills/chatgpt-app/scripts/ask.py && ! grep -q "Headless instances have no menu bar" skills/chatgpt-app/reference/parallel.md'`

## Non-goals

No send, reply, sign-in, show or attempt resolution as part of the work or its checks. No change to the owner's own ChatGPT app, to `~/.codex`, or to AeroSpace configuration. No separate macOS user.

## Execution notes

Reconciliation 8302024368f5391c0216e16c3155a2a4d4495cbe t-ah-20261019-034051 DONE: Landed no-focus-1; round 6 ok

