# Session surfaces

## Claude Code

Use `~/.claude/history.jsonl` as the first-pass inventory. It contains user prompt records keyed by session and project. Run `collect_claude_sessions.py` to bound, redact, and reference this layer.

Inspect `~/.claude/projects/**/<session-id>.jsonl` only after selecting a session and only when assistant behavior or exact turn order is material to a claim. Read the smallest sufficient slice.

## Claude Desktop

Use the `claude-desktop` capability when available to list or open visible sessions. Treat unavailable devices and sessions as missing coverage. Do not infer that Claude Code history includes Desktop history.

## ChatGPT and Codex

A `chatgpt-conversation://` link supplied in conversation can expose that linked conversation as user-provided context. Analyze only the supplied conversation. For Codex tasks, use task-reading capabilities when available rather than account or browser storage.

For continuous ChatGPT collection explicitly authorized by the user, use the bundled browser extension and loopback collector. Capture only DOM nodes marked as user-authored messages. Keep prompt text under `~/.local/share/personal-ops-self-model/raw/chatgpt/`; never sync it, capture assistant messages, inspect cookies, or read browser account databases. Deduplicate by conversation, message ID, and prompt hash. Treat missing or changed DOM attributes as missing coverage rather than broadening selectors to arbitrary page text.

## Multi-device coverage

Record device IDs or user labels with every context. Never silently merge clocks or duplicate synced events. A model may be updated with partial coverage, but the gap must remain visible.

## Privacy boundary

Never inspect cookies, tokens, login databases, password managers, private browsing stores, or unrelated app data. Exclude sensitive sessions unless their content is indispensable and the user has explicitly placed them in scope. Prefer paraphrase, category, and source location over verbatim quotation.
