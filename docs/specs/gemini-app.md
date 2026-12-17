# gemini-app

## Aim

An agent asks the signed-in Gemini desktop app (`/Applications/Gemini.app`)
a question and captures its reply, the way `skills/chatgpt-app` does for the
ChatGPT desktop app, so that the agent can choose either app for a question.
The owner uses the apps rather than CLIs because the apps' models are tuned
with a different reward design and give a view a CLI does not (the owner,
2026-12-17).

## Repository

~/harness/agent-harness

## Scope

- One skill drives both apps, with a switch choosing ChatGPT.app or
  Gemini.app (the owner, 2026-12-17: the Gemini version is a switch of
  chatgpt-app). `send` takes `--app chatgpt|gemini`, default `chatgpt`, so
  present callers are unchanged; `reply`, `fetch`, `read`, `look` and `show`
  take the app from the issued id (a ChatGPT id is a UUID, a Gemini id is the
  `c_` form of its sidebar row).
- The skill `chatgpt-app` is renamed `rlhf` (the owner, 2026-12-17):
  `skills/chatgpt-app` moves to `skills/rlhf`, `registry.toml` and
  `scripts/non_grill_inventory.py` name `rlhf`, the links
  `~/.claude/skills/rlhf` and `~/.agents/skills/rlhf` replace the
  `chatgpt-app` ones, and SKILL.md's name, description and command paths
  say `rlhf` and cover both apps.
- Gemini.app is driven in the owner's own window through the macOS
  Accessibility API (the owner, 2026-12-17: Gemini.app is simpler to run than
  gemini.google.com), one send at a time.
- A new conversation with a prompt and files, a follow-up to an issued
  conversation, and a read of a settled conversation, with the same prompt form
  (the seven headings) that `skills/chatgpt-app` enforces.
- The model and its level are chosen through the model selector
  (`tab_stop_model_selector`). The default is 4 Neon with the highest
  思考レベル the selector offers (the owner, 2026-12-17), which on 1.156.8.1774
  is 高 of 低, 標準 and 高. Neon has a fourth level above High (Extra High,
  `xhigh`) in the API and in Antigravity, which the app did not offer; when
  the app offers more, the topmost is chosen. The choice is read back from
  the option's `AXSelected` before the send.
- Before a Gemini send sets the prompt, it presses `chat-input-mode-ask`
  (Chat) and reads back that Chat is the selected mode; if it cannot, it
  refuses before anything is typed. In Task mode (`chat-input-mode-assign`)
  Gemini acts on the Mac and connected apps, which this skill never asks for.
  The toggle is shown on a new chat only, so a Gemini reply goes on in the
  conversation's own mode, which the send that issued its id proved was Chat,
  and its attempt records mode `conversation` (the owner, 2026-12-18).
- A Gemini send presses no key: it sets the input's `AXValue`, reads it back
  exactly, presses `send_button` by `AXPress`, takes the id from the sidebar
  row selected after the send, and proves that the conversation's user turn
  holds exactly the prompt, as the ChatGPT side proves its send. A reply is
  settled when the control 回答を停止, once seen, is gone and the reply's
  回答をコピー control is present; its text is the reply element's
  `AXDescription`.
- Files are attached by `open -g -a /Applications/Gemini.app FILE`, once per
  file, before the prompt is set; the 添付 > Files route opens an open panel
  that needs typing, so it is not used.
- A held draft in Gemini's input is handled as the ChatGPT side handles one
  (`docs/specs/chatgpt-app-replace-held-draft.md`): saved whole to a private
  file beside the attempt record, then replaced by the prompt (the owner,
  2026-12-17).
- Every Gemini send and reply checks `AXIsProcessTrusted` before it touches
  the app. When trust is missing it refuses before anything is typed, and
  names the responsible process that needs the Accessibility permission.
- Prompts and files go to the owner's consumer Gemini account without a
  restriction on their content. Google's Gemini privacy hub says a subset of
  chats is read by human reviewers, outside service providers among them, and
  that reviewed chats are kept for up to three years. The owner accepted this
  (2026-12-18).
- Runtime state keeps its present paths under the name `chatgpt-app`
  (`~/.local/state/chatgpt-app/`, `~/Library/Caches/chatgpt-app`,
  `$TMPDIR/chatgpt-app-windows`), so sign-ins and issued ids survive the rename
  (the owner, 2026-12-17).

- Measured on Gemini.app 1.156.8.1774 (2026-12-17), what the work relies on:
  - Gemini.app is a native Swift/SwiftUI app linking AppKit and WebKit, not a
    Chromium shell. No CDP endpoint exists, so the CDP driver of
    `skills/chatgpt-app` (`cdp.py`, the CDP parts of `ask.py`) does not carry over.
  - The transcript is rendered in a `WKWebView` subclass
    (`ReactTranscriptWKWebView`). The binary holds no `setInspectable:` string,
    so Web Inspector access is not expected.
  - App Intents (`Metadata.appintents`) offer `AskGeminiIntent` (no parameters),
    `ConversationsNeedingAttentionIntent` and `OpenConversationIntent(target)`, all
    opening the app; none takes a prompt or returns a reply.
  - URL scheme `googlegemini://` has `conversation/`, `?target=…` routes; no
    prompt route was found in the binary strings.
  - No local transcript store: `~/Library/Application Support/com.google.GeminiMacOS/Data`
    holds settings, auth and small stores (1.9M), no conversations.
  - The Accessibility tree is readable from this terminal (`AXIsProcessTrusted`
    true) and carries identifiers:
    - input `AXTextArea` "Gemini に相談"; buttons 添付, 画面を共有,
      `tab_stop_model_selector` (it read "Neon" on a new chat and "Neon 高" on an
      existing one), `mic_button`, `chat-input-mode-ask` / `chat-input-mode-assign`,
      `tempChat_button`, 新しいチャット;
    - sidebar rows `sidebar.conversation.c_<16 hex>`, which give a conversation id;
    - in a conversation: each user turn is an `AXHeading` with the prompt text,
      each reply an `AXGroup` whose `AXDescription` holds the whole reply as
      Markdown (headings, lists, tables, `**`), followed by `copy-button`,
      `thumb-up-unselected`, `thumb-down-unselected`; `chat.turnNavigationScrubber`
      gives the turn count; an `AXBusyIndicator` appears inside a reply.
      A short plain reply came as an `AXStaticText` instead of the Markdown
      `AXGroup`, so the reply's element kind varies with its content.
    - The selector's popover offers 自動モード, 4 Hydrogen, 4 Neon, 4 Carbon and
      思考レベル; 思考レベル opens a second popover with 低 (高速かつ効率的),
      標準 (バランスを取って詳しく) and 高 (徹底的に詳しく). The selector button
      reads "Neon" on a new chat and "Neon 高" in a conversation. A popover closes
      with the `AXCancel` action; an Escape key event goes to the frontmost app,
      not to Gemini, so the driver sends no key events.
    - `AXPress` on a sidebar row opened that conversation, and on 新しいチャット
      returned to a new chat, without a keystroke.
  - Gemini.app's File menu has new chat, new temporary chat, mini chat and open
    app, and no new window; the app runs as one process. Whether a second window
    or instance can be had is not measured.
  - PoC, 2026-12-17, in the owner's window, Accessibility only, no key events
    (`_dev/explore/gemini-app/poc-results.md`):
    - Model: the selector's popover options carry `AXSelected`. A new chat had
      思考レベル 低 selected; after 高 was chosen it stayed chosen in later new
      chats, so the choice is a persistent preference of the owner's app.
    - Send: `AXValue` on the input is settable and read back exactly, including
      multi-line Markdown; `send_button` (送信) appears once the input holds
      text. During generation a button 回答を停止 is present. Short replies took
      9 to 28 s.
    - Id: right after the send the selected sidebar row's identifier is
      `sidebar.conversation.c_<16 hex>`, and the window title becomes the
      conversation's title.
    - Read: the user turn's `AXHeading` description equalled the sent prompt; a
      follow-up in the same conversation added a turn (the scrubber read 2
      ターン); reopening by `AXPress` on the sidebar row (it returns -25205 yet
      opens the conversation) gave the same turns.
      `googlegemini://conversation/ID`, with or without `c_`, also opened it.
    - Files: `open -g -a` with a text file and with a 16 kHz WAV put each on the
      input; the replies gave the file's first line and the audio's words.
      Leaving a new chat for another conversation dropped a pending attachment.
    - Long text: a 48,752-character prompt was set in 0.16 s and stored exactly;
      replies of 5,802 characters (175 s) and 33,712 characters (230 s) were
      read whole, and the first turn still read exactly afterwards. Long replies
      came as `AXStaticText`, with list lines rendered as ` 1. ` rather than raw
      Markdown.
    - Not done by Accessibility: deleting a conversation (the row's
      `AXShowMenu` showed no menu; `more_button` returned -25204).
    - Focus: whether any step brings Gemini to the front is not established;
      every front-app reading during the PoC followed the owner's own use of
      another window (the owner, 2026-12-17).
    - Process: this investigation's agent runs under herdr, whose parent is
      launchd, not under a terminal app, and its Accessibility calls worked.
  - `Contents/Helpers/agy` is the Antigravity CLI bundled with the app
    (`-p/--print`, `--output-format json|stream-json`, `--model`, `--effort`,
    `--conversation`). It is a tool-using agent, not the Gemini chat.
- What the rename touches (read 2026-12-17):
  - Live references outside the skill: `registry.toml` (`[skills.chatgpt-app]`),
    `scripts/non_grill_inventory.py:14`, and the links
    `~/.claude/skills/chatgpt-app` and `~/.agents/skills/chatgpt-app`. Inside the
    skill, 6 files name it.
  - Runtime state carries the name: `~/.local/state/chatgpt-app/` (`issued.jsonl`,
    `homes/` holding the managed instances' signed-in profiles, `off`),
    `~/Library/Caches/chatgpt-app`, and the lock directory
    `$TMPDIR/chatgpt-app-windows`. Renaming these without moving them loses the
    sign-ins and the issued-id record.
  - The other references (docs/specs, failures, lanes, contracts, archives) are
    history and keep the old name.

## Verification

- Test: From the lane's worktree, `python3 skills/rlhf/scripts/agent.py --help`
  exits 0 and names `--app` with `chatgpt` and `gemini`.
- Test: `registry.toml` holds `[skills.rlhf]` with `source = "skills/rlhf"`
  and no `[skills.chatgpt-app]`; `scripts/non_grill_inventory.py` names
  `rlhf` and not `chatgpt-app`; no file under `skills/rlhf` names
  `skills/chatgpt-app` or `~/.claude/skills/chatgpt-app`.
- Test: The Gemini reader, given an Accessibility tree saved from Gemini.app
  by the worker, returns each user turn and reply in the order shown, each
  reply equal to its element's text, for a Markdown reply element and a plain
  text one.
- Test: The repository's common check, `.agent-harness-check`, passes.
- Test: Before the driver is built, a process started the way the Supervisor
  starts an agent reads `AXIsProcessTrusted` true and reads Gemini.app's
  window title.
- Test: With `AXIsProcessTrusted` made to read false, a Gemini send exits
  without touching the app and its message names the responsible process.
- Owner: After landing, with the owner's go, because it writes into the owner's
  Gemini window and history: a `send --app gemini` issues a `c_` id, its
  conversation's selector reads Neon with the highest level offered, and `fetch` returns the prompt
  exactly and a settled reply; a `reply` to that id adds one turn; a send
  started with text held in the input saves that text byte for byte beside
  the attempt record before replacing it; a `send` with no `--app` still
  issues a ChatGPT conversation.

## Preconditions

- Gemini.app is installed, running and signed in.
- Gemini History (Settings > Gemini History) is on: with it off, or in a
  temporary chat, a chat gets no sidebar row and so no id. It is on now.
- The process macOS holds responsible for the agent's process holds the
  Accessibility permission. macOS traces that responsible code up the process
  chain, so it is not always the process that starts the agent, and a grant
  held by an ad-hoc-signed binary can be lost when the binary is updated. It
  worked for an agent under herdr on 2026-12-17; whether it does for an agent
  started by the Supervisor's per-agent host is measured first, before the
  Gemini driver is built.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- The bundled `agy` CLI, or any CLI, as a route to Gemini (the owner,
  2026-12-17: not adopted at all).
- Tool-using agents.
- gemini.google.com in a browser.
- Reading old Gemini conversations, ones that have left the loaded sidebar
  or been deleted by Gemini History's retention (the owner, 2026-12-18: old
  conversations are not read).

## Execution notes

Built in lane 1e5f2460-1. Offline checks and read-only live checks passed; the Owner item (a real send, reply, held-draft save and the `send` default) is not run, because it writes into the owner's Gemini window and history.

What was built:
- `skills/chatgpt-app` moved to `skills/rlhf`; `registry.toml`, `scripts/non_grill_inventory.py`, `scripts/script_ownership.json` and `SKILL.md` name `rlhf`. Runtime state keeps its `chatgpt-app` paths. `~/.claude/skills/rlhf` and `~/.agents/skills/rlhf` are not made here: they are outside the tree and their target exists only after landing, so `harnessctl.py install` after the merge replaces the old links. A dry run from the lane reports a block unrelated to this work (`xlsx-router/_dev` exists only in runtime).
- `agent.py send --app chatgpt|gemini` (default `chatgpt`); the other commands take the app from the id, and `look` from the invocation record. A Gemini operation refuses `--effort`, `--wait`, `--max-instances`, `--no-grow` and `--meta` with exit 2.
- `scripts/ax.py` (Accessibility through ctypes; pyobjc is not installed), `scripts/gemini_reader.py` (pure reader over a saved or live tree), `scripts/gemini.py` (driver, run by the supervisor worker as `ask.py` is), `reference/gemini.md`. Attempts, the issued ledger (`"app": "gemini"` rows), exit codes and the invocation record are the ChatGPT side's own.
- Permanent tests reproduce defects found in the lane: `tests/test_gemini_routing.py` (a fetch with an option after the id went to ask.py) and `tests/test_gemini_reader.py` (a reply holding a table was unreadable), with RED/GREEN lines in `EVIDENCE.jsonl`.
- `scripts/tests/gemini_trees/automation-poc-check.json` is an Accessibility tree saved from Gemini.app 1.156.8.1774 on 2026-12-18 from the lane's PoC conversation (a plain `AXStaticText` reply and a Markdown `AXGroup` reply holding a table), cut to the transcript list and the turn scrubber so that no other conversation's sidebar title is held.

Premises that turned out wrong or incomplete, measured on 1.156.8.1774:
- The Chat/Task toggle (`chat-input-mode-ask`) is shown on a new chat only. Inside a conversation it is absent even with text in the input, so a reply cannot press Chat and read it back. A reply goes on the conversation's own mode, which the send that created it proved was Chat, and the attempt records mode `conversation`. A send always presses and reads back Chat.
- A new chat's selector already read `Neon 高`; the level word is absent from the label when the level is the lowest, and a model without levels (Hydrogen) still lists 思考レベル. Read-back is from each option's `AXSelected`, and the label is checked again just before the press.
- After a model is chosen, the next `AXPress` on the selector sometimes shows no popover; `open_selector` presses again, up to three times, and verifies the popover each time. A model choice left the owner's setting changed in one interrupted run; it was set back to Neon 高 by the driver, and a final check of the owner's setting is in the report.
- A pending file shows as a chip, a scroll area beside the input's whose `AXStaticText` value is the file name. It has no remove action; leaving the chat and returning drops it (measured), which is how a pending or failed attachment is cleared, so a send with a pending file drops it first.
- Focus: tree reads, `AXPress` on sidebar rows, new chat and the selector, `AXValue` set and clear, and `open -g -a FILE` left the front app unchanged while another app was in front. Not measured: the send press itself, `AXPress` on `send_button`, which writes history.
- A Markdown reply holding a table carries the table's own `copy-button`, described 表をコピー, inside the reply element. The reader first took any `copy-button` as the reply's action bar and so found no reply element in such a row; it now keys the action bar on the `copy-button` described 回答をコピー.
- The window's tree is empty while the screen is locked (title `Gemini`, no selector), so every operation then exits 3 naming that.
- The Supervisor-started worker (herdr, zsh, claude, zsh, python) read `AXIsProcessTrusted` true and the window title. `responsibility_get_pid_responsible_for_pid` returned the process itself there, so the trust message also lists the chain the agent runs under.
- Gemini.app's main process had quit during the lane (only its login helper ran); it was started with `open -g -a`, and `Window.connect` does the same when the app is not running.

Disposable checks run (scratchpad, not committed): reader on two saved trees (a Markdown `AXGroup` reply and `AXStaticText` replies of 5,802 and 33,712 characters, user turn of 48,752) returns turns in order with each reply equal to its element's text; real `fetch` and `read --all` on two PoC conversations returned them settled; a simulator shaped like the tree ran new chat with a held draft and a file, a reply, fetch, busy lock, contradicted landing, a press without effect, a pending chip, an unsettled reply and a timeout after issue; with `AXIsProcessTrusted` false a send, reply, fetch and show exit without any Accessibility call or `open`.
