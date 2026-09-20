<!-- chatgpt-app ── the CDP targets and DOM hooks ask.py is coupled to, and where to repair them. Open from SKILL.md when an app update leaves a run returning empty or truncated text. -->

# ui-contract

Every coupling to the app lives in the constants at the top of `scripts/ask.py` and in `scripts/cdp.py`. Repair drift there and nowhere else, and probe the running app rather than chatgpt.com: the site's hooks are not the app's.

## Targets

The app answers the ordinary CDP HTTP endpoints on its debug port. A chat window is a page target whose URL is exactly `app://-/index.html`; the mascot overlay and the detached side panel carry a query and have no composer, so `cdp.chat_targets()` skips them. Target ids are stable while a window lives, which is what `--window` names.

`Target.createTarget` opens a window with no preload and no app inside it, so windows are opened through the app's own File menu instead. `/json/close` closes one, and `/json/activate` raises one.

## DOM hooks

- Composer: `.ProseMirror[role="textbox"]`. Text goes in with `Input.insertText` after the selection is placed in it.
- Send: a button whose aria-label is 送信 or Send, present only once the composer holds text. Enter is the fallback.
- Stop: a button whose aria-label matches 停止 or Stop, visible while a reply generates.
- Turns: user `[data-markdown-text-tone="user-message"]`, assistant `[data-markdown-text-style="assistant-message"]`. The reply is the last assistant turn's `innerText`.
- Streaming: a turn carries `data-markdown-animated` while it streams. A settled reply means no stop button, no streaming marker, and identical text on three consecutive reads.
- New chat: a sidebar link whose text is 新しいチャット or New chat.
- Temporary chat: a composer-bar button whose aria-label is 一時チャット or Temporary chat. Clicking it over CDP needs no Accessibility permission and works headless. The indicator that it took is a button labelled 一時チャットをオフ or Turn off temporary, and it disappears once the conversation has a turn, so read it before sending. The File menu item of the same name is the fallback for builds without the button.
- Workspace-policy modal: a retry button labelled Try again, 再試行 or もう一度試す over text naming the workspace policy. `dismiss_policy` presses it.
- Liveness: a window whose header renders no model name is a closed window's leftover page. `window_live` reads the model-picker button for this, and a claim skips such a page.

## System Events

Only two routes need the menu bar: opening a window, and the temporary-chat fallback. Both address the app by the pid holding the debug port rather than by the process name, because a second instance answers to the name as well, and both restore the previously frontmost process and the focused AeroSpace room afterwards. A headless instance has no menu bar at all, so on one of those it is CDP or nothing.

## Probing

Attach to a target and evaluate against it rather than reading the bundle:

```bash
python3 - <<'EOF'
import sys; sys.path.insert(0, "SCRIPTS_DIR")
import cdp, ask
ws = ask.connect(cdp.chat_targets()[0])
print(ask.read_state(ws))
print(ws.evaluate("document.body.innerText.slice(0, 400)"))
EOF
```
