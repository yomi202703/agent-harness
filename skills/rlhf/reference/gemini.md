# Gemini.app path

What `scripts/gemini.py` relies on, measured on Gemini.app 1.156.8.1774 (2026-12-17 and
2026-12-18). Commands and exit codes are in [SKILL.md](../SKILL.md) and `scripts/outcomes.py`.

**How it is driven.** Gemini.app is a native SwiftUI app, so there is no DevTools endpoint.
`scripts/ax.py` reads and acts through the macOS Accessibility API with ctypes: it reads
attributes, sets the input's `AXValue`, and performs `AXPress` and `AXCancel`. No key or
pointer event is sent. A send takes the owner's one window, so one Gemini operation runs
at a time (`$TMPDIR/chatgpt-app-windows/gemini.lock`).

**Permission.** Every operation first checks `AXIsProcessTrusted`. When it is false the
operation stops before it touches the app and names the process macOS holds responsible
and the chain the agent runs under; the owner grants that process in System Settings,
Privacy & Security, Accessibility.

**The window.** `scripts/gemini_reader.py` reads a tree of nested dicts (`ax.tree`).
- Input: `AXTextArea` described `Gemini に相談`; `AXValue` is `''` when empty.
- Controls by identifier: `send_button` (only while the input holds text or files),
  `tab_stop_model_selector`, `chat-input-mode-ask` / `chat-input-mode-assign` (new chat
  only), `sidebar.conversation.c_<16 hex>`. The selected sidebar button is the open
  conversation; the new-chat button is selected on a new chat.
- Transcript: rows under the node that holds the `AXColumn` `content`. A user turn is an
  `AXHeading` whose `AXDescription` is the prompt. A reply row holds a reply element
  (`AXGroup` with Markdown, or `AXStaticText`) beside the action group whose `copy-button`
  is described `回答をコピー`; its text is the element's `AXDescription`, in which list
  lines read ` 1. `. A table inside a Markdown reply carries its own `copy-button`
  described `表をコピー`. The footer note row has no copy control. `chat.turnNavigationScrubber` says `N ターン` from two turns.
- Settled: the `回答を停止` button is absent and the last turn has its reply, in two reads
  that agree.
- Files: `open -g -a /Applications/Gemini.app FILE` attaches to the open chat. The input then
  shows a chip, a scroll area beside the input's own holding an `AXStaticText` whose value
  is the file name. The chip has no remove action; leaving the chat and returning drops it,
  which is how a held or failed attachment is cleared.
- Model: the selector's popover lists the models, and `思考レベル` opens a nested popover
  of levels; each option's `AXSelected` is read back. The topmost level listed is chosen.
  A popover closes with `AXCancel`.
- The mode toggle is not shown inside a conversation, so a reply cannot press Chat. It
  goes on the conversation's own mode, which the send that created it proved was Chat.

**Ids.** A new chat gets its id from the sidebar row selected after the send, and the
first user turn is proved to be exactly the prompt before the id is printed. The ledger
`issued.jsonl` holds the row with `"app": "gemini"`. A conversation that has left the loaded
sidebar is not read.

**Privacy.** Prompts and files go to the owner's consumer Gemini account. Google reads a
subset of chats with human reviewers and keeps reviewed chats up to three years; the owner
accepted this (2026-12-18).
