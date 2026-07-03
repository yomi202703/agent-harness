---
name: chatgpt-web
description: Drive chatgpt.com from Claude over Chrome's DevTools Protocol — send a prompt, capture the reply — reusing a dedicated, signed-in Chrome profile with no API cost. Triggers — "ask ChatGPT via Chrome", "/chatgpt-web".
---

Drives chatgpt.com in a dedicated Chrome instance: one signed-in browser, debug port 9333, profile `~/.gemini-chrome` (the name is a relic of the retired gemini-web skill; the profile is kept because it holds the sign-in). Inference runs on the user's signed-in ChatGPT account.

## Language

Phrase every prompt to ChatGPT in English — both `ask.py` and `nav.py consult` — whatever the conversation's language, since ChatGPT reasons more reliably in English. Translate a non-English question into English before sending, and translate the reply back for the user.

## Fallback

If Chrome starts hitting Cloudflare human-checks, solve the check by hand once in the tab — the dedicated profile persists it — then retry.

## Use it

```
python3 scripts/ask.py up                   # explicit trigger: launch the shared Chrome
python3 scripts/ask.py "prompt"            # ask in the current conversation, print reply
python3 scripts/ask.py --new "prompt"       # start a fresh chat first
python3 scripts/ask.py --timeout 400 "..."  # long jobs
```

Autolaunch is OFF by default. Asking never spawns Chrome as a side effect — a killed Chrome stays dead. Start the shared browser only on an explicit trigger: `ask.py up`, or set `CHATGPT_WEB_AUTOLAUNCH=1` to restore the old auto-on-demand behavior. When Chrome is down, `ask.py`/`nav.py` fail with the exact command to bring it up (they still open a ChatGPT tab once attached). Prefer file handoff for long/important output: ask ChatGPT to write its answer into a fenced block you then read, rather than trusting the DOM capture.

## Repo-aware consult (nav.py)

`ask.py` sends a blind question. `nav.py consult` gives ChatGPT pseudo directory-exploration over a repo: it briefs ChatGPT with the file tree + a `fetch` protocol, then auto-serves (read-only) every file/grep ChatGPT requests, and prints ChatGPT's final answer. Use it to get a reasoning-strong second opinion that has actually read the relevant files (e.g. a local Gemma agent stuck on a cross-file bug consulting ChatGPT).

```
python3 scripts/nav.py consult /abs/path/to/repo "what's wrong and give a unified diff"
```

- Autonomous and blocking: returns once ChatGPT stops fetching (or after a few rounds). Slow per round — a faster ChatGPT model helps a lot.
- Read-only by design: it never edits. Apply ChatGPT's diff yourself and run the tests to verify.
- Human-driven variant: `nav.py seed <repo> "task"` to brief the tab, then `nav.py serve <repo>` in the background to auto-answer fetches while you chat with ChatGPT normally.

## One-time setup: sign in

The dedicated profile is fresh per surface, so on first use `ask.py` exits 3 (NOT_SIGNED_IN or BLOCKED). Once done it persists:

1. A Chrome window with a chatgpt.com tab is open (dedicated profile, port 9333). If not, run `python3 scripts/ask.py ping` to spawn it.
2. In that tab, log in to ChatGPT normally. If a Cloudflare "verify you are human" check appears, clear it once by hand there.
3. Re-run `ask.py` — it now works and stays signed in.

## How it works (for debugging)

- `scripts/cdp.py` — dependency-free CDP client. Targets the `chatgpt.com` page on port 9333 (override `AI_CDP_PORT`); `new_tab()` opens tabs via the browser-level `Target.createTarget` (modern Chrome disables GET `/json/new`).
- `scripts/ask.py` — ensures the shared Chrome + a ChatGPT tab, checks sign-in / Cloudflare, inserts the prompt into the ProseMirror `#prompt-textarea` via `execCommand('insertText')`, clicks `[data-testid="send-button"]` (falls back to Enter), then polls `[data-message-author-role="assistant"]` turns until a new reply appears and stabilizes.
- Robustness:
  - Send verification: confirms a new user turn / active generation appeared and retries insert+send once if not (guards against a silently-dropped long send). Editor-empty is not used as proof, to avoid a double-send.
  - Completion gate: settle only once generation has finished (stop-button gone) and text is stable. While still generating, a stable bubble is a preamble/thinking pause, not the answer — never settle on it; reload to re-read the server-side reply instead (stops returning ChatGPT's preamble before the real reply on reasoning-heavy tasks).
  - Stall recovery: if generation stalls empty (~24s), reloads the tab once (`Page.reload` + WS reconnect) to re-read the server-side reply, then resumes.
  - On timeout, reloads once and reads the last assistant turn directly instead of returning empty.

## Limits

- Shared dedicated Chrome must be reachable on the debug port; `ask.py` launches it. This is a separate instance from everyday Chrome (a normally-running Chrome cannot have a debug port attached after the fact).
- OpenAI's automation detection is stricter than Google's; a CDP-driven session may occasionally face Cloudflare challenges. Solve once by hand.
- Completion is a DOM-stability heuristic with stall recovery (see above) — still pass a larger `--timeout` for long jobs, or use file handoff.
- Selectors (`#prompt-textarea`, `data-testid=send-button`/`stop-button`, `data-message-author-role=assistant`) track ChatGPT's web UI; re-probe with cdp.py and update `ask.py` if they drift.
