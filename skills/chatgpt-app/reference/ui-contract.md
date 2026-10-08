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
- Send is visible on an empty composer too since 26.924; clicking it with no text does nothing.
- Turns (26.924): one `[data-turn-key]` element per exchange holds the user bubble `[data-user-message-bubble]` and every assistant block `[data-markdown-text-style="assistant-message"]`. Assistant turns are counted as turn containers holding an assistant block, never as blocks.
- Reply blocks: while a turn generates it holds interim commentary (`data-markdown-text-tone="primary"`) and reasoning or tool step labels (tone `tertiary`, e.g. 検証を仕上げた); once it finishes they collapse to the answer block alone, which has no tone. The reply is the last turn's blocks minus `tertiary`, joined, so a timeout prints commentary rather than a step label.
- Streaming: a block carries `data-markdown-animated` while it streams. A settled reply means no stop button, no streaming marker, and identical text on three consecutive reads.
- New chat: a sidebar button whose text is 新しいチャット or New chat, which does not clear the conversation when clicked over CDP (measured on 26.924 and 26.928). The route that works is `Page.navigate` to `app://-/index.html` on the window itself: the same target comes back as a clean chat, composer at about 6s and picker label at 7s, and the socket stays attached. `reset_chat` does this for managed windows only. File > New Window reaches a headless instance on 26.924 and not on 26.928, where the menu item is clicked and no page target appears.
- Conversation id: a sidebar row may carry `data-sidebar-chatgpt-conversation-key="chatgpt:conversation:<id>"`, and the open conversation's row holds an `[aria-current="page"]` element; a temporary chat has no row. Not every render keys its rows: the visible viewer, reloaded, drew them with no key (26.928, 2026-10-03), so `conversation_id` falls back to the URL. Clicking a row is not a route: from inside another conversation it moves the highlight and leaves the old turns on the page. `Page.navigate` to `app://-/index.html?initialRoute=%2Fc%2F<id>` is: any conversation the account holds renders in about 10s, an unknown id renders 「この ChatGPT の会話を読み込めませんでした」, and the window keeps that URL, which `cdp.is_main_target` accepts as the chat window. `open_conversation`, `show` and `read` depend on this.
- Temporary chat: a composer-bar button whose aria-label is 一時チャット or Temporary chat. Clicking it over CDP needs no Accessibility permission and works headless. The indicator that it took is a button labelled 一時チャットをオフ or Turn off temporary, and it disappears once the conversation has a turn, so read it before sending. The File menu item of the same name is the fallback for builds without the button.
- Workspace-policy modal: a retry button labelled Try again, 再試行 or もう一度試す over text naming the workspace policy. `dismiss_policy` presses it.
- Model picker: the button labelled `ChatGPT モデルを選択` shows the reasoning effort (極高), not the model, since 26.924. Its menu holds the effort slider `[role="slider"]` (stops 0-4: Instant, 中程度, 高, 極高, Pro; arrow keys on the focused slider move one stop) and the models as `menuitemradio`, the checked one carrying `aria-checked="true"` (最新, GPT-5.6 Sol, GPT-5.5). Pro is locked on the owner's plan and landing on it flips the effort to `medium`, so `ensure_effort` stops at 極高. The current effort is also on the composer as `data-selected-reasoning-effort` (`none`, `medium`, `high`, `max`), which is what a run verifies against. Re-probed on 26.928 (2026-10-05, headless instance): the same button label, the same three radios with 最新 checked, slider aria-valuemin 0 / aria-valuemax 4 with 極高 at 3, stops 0-3 landing none, medium, high, max on the composer attribute; the menu also reads 10月14日 に提供終了予定 under the model list, so the radios are expected to change on 2026-10-14 and the picker is to be re-probed then.
- Liveness: a window whose picker button shows no label is a closed window's leftover page, or one still booting: a fresh instance shows its page target at about 2s and the label at about 10s. `window_live` reads the button for this, a claim skips such a page, and `launch` waits for it before returning so a claim never grows a second instance past a booting one.

`open_conversation` reloads even an already matching route before a settled read. A JavaScript marker on the previous document must disappear before its turns are accepted, and the rendered conversation id must match the requested id. Reads require that id and reject an id change during text capture; show and read operations take the viewer's window lock. These checks are covered with fakes; document replacement and DOM attribution still need confirmation after an app update.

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
