# Desktop UI contract

This document owns UI assumptions, selectors and proof-relevant observations. [SKILL.md](../SKILL.md) owns caller policy; `ask.py` owns configuration; `outcomes.py` owns classifications and recovery. Constants in `ask.py` and `cdp.py` are the repair points. Probe the desktop app rather than chatgpt.com: their DOMs differ.

## Targets and navigation

The measured app builds are Chromium shells. CDP `/json/list` exposes the chat page, mascot overlay and detached side panel. The chat target is `app://-/index.html`, optionally carrying the conversation initial route. Space/local-page, avatar-overlay and detached-window targets are excluded by `is_main_target`.

A DevTools target can outlive its native window. A composer alone therefore does not establish a live ChatGPT window: the mode and model picker matter. `Target.createTarget` creates a blank page without the app preload. The native File > New Window menu worked on build 26.924 launched with `--headless=new` but produced no page on 26.928. This flag does not suppress the app's windows; managed instances start inactive through `CODEX_ELECTRON_START_IN_BACKGROUND=1` instead (see [parallel.md](parallel.md)). Managed allocation never uses native New Window because it can take keyboard focus. The sidebar's New chat button was found but did not clear the conversation over CDP on those builds. Navigating the managed target to the bare index did produce a clean chat (composer around 6 seconds and picker around 7 seconds in the 2026-10-01 measurement).

A saved conversation opens by navigating to `app://-/index.html?initialRoute=%2Fc%2F<ID>`. Clicking its sidebar row can change the highlight while leaving old turns rendered. A route alone is therefore insufficient proof of the displayed conversation. A missing account conversation shows the load-failed text matched by `CONVERSATION_FAILED`.

The sidebar key is `data-sidebar-chatgpt-conversation-key="chatgpt:conversation:<ID>"`, with an `aria-current="page"` descendant on the selected row. Some viewer renders have no row keys, so saved id lookup can use the URL. In build 26.1007.30912 an unsaved conversation first carries `local-chatgpt:<uuid>` and later moves to a different server id. The graph service rejected that local form; it must never be issued. Temporary chats have no saved id.

Registration may appear as a current row before a user turn renders. `send_registered` observes a row, user/assistant turn or generation state in one snapshot. Absence of those signs within its observation interval cannot prove that a click failed. The send transition and recovery rule are defined in the skill and runtime state.

## Drafts, mode and reasoning picker

The app stores its new-chat draft in CODEX_HOME's `.codex-global-state.json`, shared across processes regardless of Chromium profile. Build 26.1007.30912 restored the same draft in separately started instances. Each managed home is isolated and its draft state is removed before a fresh start, except the two persisted atoms that carry the selected ChatGPT account (`ACCOUNT_ATOMS` in `ask.py`). Build 26.1021.31345 keeps that selection in the same file; without it a fresh start reports its account access as `missing-account` and offers only ChatGPT Work (measured 2026-10-26).

The app has ChatGPT and Codex modes. A Codex page can have a composer but no ChatGPT model picker. `[desktop] conversationDetailMode = "STEPS_PROSE"` selects ChatGPT mode at startup. A visible sidebar mode trigger matching `モード切り替え|Switch mode` opens the menu through `pointerdown`; the ChatGPT menu item switches it. Hidden copies of another mode's trigger are ignored. These interactions were measured on 2026-10-13, build 26.1007.30912.

The model picker button matches `モデルを選択|Select model|model`; the selected radio is `[role="menuitemradio"][aria-checked="true"]`. The button can display effort rather than model. The menu slider is `[role="menu"] [role="slider"]`, and the composer carries `data-selected-reasoning-effort`. Stops 0–3 select `none`, `medium`, `high`, `max`. Stop 4 is Pro, locked on the measured plan, and selecting it reset the attribute to `medium`. Setters never step past max and read the resulting attribute. The independent pre-click read protects against a change since selection.

Sign-in is observed with `LOGIN_TEXT` and absence of a ready composer. A fresh home was measured on the sign-in screen on 2026-10-13; workspace-policy acknowledgment can overlay a newly booted or navigated page. Its text and retry button are `POLICY_TEXT` and `RETRY_LABEL`. The separate workspace-settings load error is not the same modal.

## Composer and guarded interaction

The composer is `.ProseMirror[role="textbox"]` inside a form. Its plain text is paragraph text joined with newlines; a final `<br>` holds an empty paragraph open and `.ProseMirror-widget` decorations contribute no text. `innerText` is not the exact prompt reader.

`[desktop] composerPlainTextMode = true` makes the app store literal document text. Without it the Markdown serializer can escape backquotes, asterisks, parentheses and leading spaces, and turn bare URLs into links. This was observed in real sends on 2026-10-13. Managed readiness checks require the setting.

In plain-text mode a `ClipboardEvent('paste')` with `text/plain` splits text into literal paragraphs, preserving spaces and blank lines. A paste of at least 5000 UTF-16 units may become a Pasted text attachment. Insertion therefore uses pieces of at most `PASTE_CHUNK` (4000) units without splitting surrogate pairs, then compares exact composer text. The former whole-prompt native insert route was slow on large multiline documents and could store U+00A0 in place of spaces. Insertion retry is allowed only before a possible click.

Focus and selection may run handlers that navigate the page or move the selection. Before each write or deletion, the same JavaScript evaluation proves the document token, snapshot, composer identity and exact expected text, then verifies one live selection range wholly in that composer. Deletion additionally requires the exact full-content range. A held draft is read without focus or selection and saved whole as private UTF-8 beside the attempt record (mode 0600); its path, character count and SHA-256 are recorded before replacement. The runtime selects the whole saved draft and pastes the prompt over it only after re-proving that the composer still holds exactly the saved text. An unreadable draft, a failed save, a draft too large to carry with the prompt in one step message, or a draft changed before the paste refuses without touching the composer; a send then keeps the instance rather than restarting it. Inspection exposes the saved copy's path and metadata, never its text. Cleanup after a refused insertion still deletes only this attempt's exact prompt. After mutation, the composer is read again. A handler inside paste or `execCommand` itself cannot be proved in advance; exact readback is the observed boundary, not a claim to undo such handlers.

The send button matches `^(送信|Send)$` and appears only after text is inserted on build 26.1007.30912. The script may observe an absent/disabled button repeatedly; a positively executed or uncertain click ends that phase. There is no Enter fallback. A lost click result triggers observation only, without composer cleanup or guard rollback.

The document guard binds a random token to one serialized route/sidebar/state snapshot and expires after a minute. Arming, parsing and disarming share one protocol. A new-chat guard requires a clean conversation state with explicit fields, no id, turns, temporary chat or generation. Missing/unreadable fields never mean empty. A reply guard additionally binds the issued route and current last user message id from the app. It is freshly armed immediately before clicking.

## Rendered turns and completion

Each exchange is `[data-turn-key]`, containing `[data-user-message-bubble]` and assistant blocks `[data-markdown-text-style="assistant-message"]`. The user turn key is its graph user-message id (seen live 2026-10-16). Markdown syntax and long-message collapse make rendered user text unsuitable for exact prompt proof. The reply guard matches message identity instead; cleanup may locate that current turn anywhere if later turns appeared during insertion.

While generating, a turn contains commentary and reasoning/tool labels. `data-markdown-text-tone="tertiary"` blocks are progress labels, excluded from the returned answer. A streaming block has `data-markdown-animated`; Stop matches `停止|Stop`. UI stability requires no stop button or streaming marker and three identical text reads, followed by graph completion proof. Long conversations virtualize turns (last four in one measurement), so neither DOM counts nor the last block alone establish the full reply.

## Request service and graph proof

The app reads through native `Request.safeGet` in its loaded `chatgpt-request-<hash>.js` module. Discovery first checks Resource Timing entries and script/link URLs. If none matches, it collects loaded script URLs from CDP `Debugger.scriptParsed` events emitted by `Debugger.enable`, then disables the debugger on that connection. Build 20770 (26.1013.40934, measured 2026-10-19) loads this module dynamically without a Resource Timing entry or modulepreload link; CDP's parsed-script inventory includes it. The combined URL set must contain exactly one matching module, which is imported in the page and checked for `Request.safeGet`. This shared reader serves graph and stream-status reads for send, reply and fetch. No bundle hash is pinned.

Page `fetch` and CDP Network do not supply conversation bodies. `GRAPH_ROUTE` and `STREAM_ROUTE` are the app's own route templates; the request uses the app's session. Diagnostic errors retain names/statuses rather than credentials or headers. Transient request failures honor backoff and Retry-After within the original deadline.

A snapshot reads graph/stream brackets before and after the full graph. Both brackets must be equal, name the requested conversation, agree with graph update_time/current_node, and show a complete stream. A graph must be one whole tree: exactly one root, consistent parent/child identities, no missing nodes, cycles or disconnected components. The selected path walks parents from current_node to the root deterministically. Settled snapshots require current_node to be a leaf; registration permits a non-leaf while generation continues.

Every selected message must have the expected identity, author, status, content, recipient, channel, end_turn and numeric update time. User messages are finished text. An answer must end its exchange, address everyone, have final/no channel and not be visually hidden. Prompt and answer share `metadata.turn_exchange_id`; a later prompt must not reuse the send's exchange. A measured `local.handoff` produced another exchange id; the existing proof rejects that shape rather than assuming it is equivalent.

A send proves the first stored user message equals the already trimmed prompt exactly. No stored normalization or fuzzy comparison is permitted. Its own turn ends before the next user message: later owner turns cannot invalidate a completed original response. A fetch validates the whole selected branch and returns the source Markdown with user/assistant ids, exchange id and server update time.

## Reply confirmation

A reply reads the current last user message id to bind the document guard, without comparing earlier content, the preceding assistant turn or the branch against a saved conversation. After the single possible click, its new last user message must differ in identity from the prior last user message and store exactly the typed prompt. An unreadable graph remains unknown; a different stored last prompt is a contradiction. If a later owner prompt arrives before confirmation, the typed reply is no longer last and confirmation fails.

Once registered, completion checks only that sent exchange in a stable graph/stream snapshot. Private conversation snapshots retain the existing fetch representation. Attempt records describe the click and composer state; earlier records are not consulted when starting a new operation. Guarded cleanup is restricted to a positively proven pre-click refusal.

## Rendering comparison and native menus

`render-check` verifies the rendered answer's graph message identity before comparing structured text, code, lists and links with the Markdown source. Candidate markers from the build's bundle include `data-chatgpt-selection-message-id` and `data-chatgpt-search-message-ids`; those answer markers were not yet verified live in the earlier investigation. A mismatch can be an app difference or an unsupported reader feature and must not be described as established app corruption without inspection.

Only direct `new-window` maintenance uses native menu interaction, through System Events against the identified app process without explicitly raising it, and puts the previous frontmost process/AeroSpace room back afterwards. Managed allocation uses CDP, growth and waiting instead. Only deliberate `signin` and `show` raise a window and take keyboard focus. The AppleScript Chromium dictionary was not wired in the measured app. Cleanup of crash helpers rechecks process start identity, full command and profile before signaling; the unavoidable macOS interval between identity read and signal remains an accepted limit, not a promise of pidfd-style identity signaling.

Managed shutdown also captures direct `bare-modifier-monitor` children before
quitting and during its wait for process exit. These helpers have no profile
argument and become launchd's children after the app exits, so cleanup uses their
captured pid and microsecond start time and rechecks the executable before
signaling. Existing orphans and other instances' monitors are never selected;
the viewer is excluded from this collection. The same macOS read-to-signal
interval applies.
