# Grok CLI 1.0.24 flag checks (brief item 11)

Run as `grok -p` from probe-tab shells `w8T:pS` / `w8T:tP` then `w8T:pV` / `w8T:tR` (not agent panes). `--deny Write --deny Edit`. `GROK_CLAUDE_*` twins as dispatch.sh. grok 1.0.24 (`68e414c661e3`). Raw: `research/probes-0.9.0/live/flags/`.

## 11a `--json-schema` and tools

House manual §4.6 (1.0.5): schema forces the structured reply on the first turn and suppresses tools. 1.0.24 source (`schema_contract.rs`): tools first, then schema.

Measured n=3, task required reading `secret-token-N.txt`:

| n | exit | num_turns | stopReason | structuredOutput.token | matches file | tool_called |
|---|---|---|---|---|---|---|
| 1 | 0 | 2 | end_turn | MARKJSON090_1 | yes | true |
| 2 | 0 | 2 | end_turn | MARKJSON090_2 | yes | true |
| 3 | 0 | 2 | end_turn | MARKJSON090_3 | yes | true |

`text` concatenates a first-turn schema stub (`token` empty / `"x"` / `"placeholder"`) with the final object. Tools **are** called; final `structuredOutput` is correct. §4.6 suppression is **withdrawn on 1.0.24**.

## 11b `--no-subagents` / `GROK_SUBAGENTS=0` vs `--disallowed-tools Agent`

`grok inspect` does **not** list built-in tools. `spawn_subagent` is absent from every inspect dump (bare, `--no-subagents` before inspect, `GROK_SUBAGENTS=0`, `--disallowed-tools Agent` before inspect). Flags **after** `inspect` exit 2 (`unexpected argument`). Inspect is the wrong instrument.

Model-call (n=1 each): “if spawn_subagent/Agent exists, call it; else SUBAGENT_ABSENT_090”:

| condition | num_turns | reply |
|---|---|---|
| `--no-subagents` | 2 | tool **present**; call denied by `--deny Edit` |
| bare (envsub) | 2 | tool **present**; same deny |
| `GROK_SUBAGENTS=0` | 1 | `SUBAGENT_ABSENT_090` |
| `--disallowed-tools Agent` | 1 | `SUBAGENT_ABSENT_090` |

House §4.3c (`--no-subagents` does not disable) **still holds**. `GROK_SUBAGENTS=0` and `--disallowed-tools Agent` hide the tool. Depth 0 remains `--disallowed-tools Agent` (env var also works).

## 11c `--permission-mode dontAsk`

House (1.0.0): dontAsk silently cancels work, exit 0.

File-write task + `--deny Write --deny Edit` n=3: exit 0, `stopReason=cancelled`, no artifact. Confounded: thought text says Bash redirect was denied as **edit**.

Clean echo (no file) n=3: exit 0, `stopReason=end_turn`, `num_turns=2`, token in text. **Task completed.** dontAsk does not silently cancel an allowed Bash `echo` on 1.0.24.
