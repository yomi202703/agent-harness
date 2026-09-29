---
name: codex-ops
description: Read immediately before calling codex; covers `codex exec`, the model/effort pin, sandbox levels, strict `--output-schema`, depth 0, and the shared client, not the full manual.
---

# codex-ops

Another LLM reads this file immediately before calling codex. The hot path is the operator card below. If a run failed or did something unexpected, open `reference/faq.md`. Open `reference/codex-manual.md` only when a number or its warrant is required.

Checked 2026-09-30 against codex-cli 0.159.0 (Homebrew cask), `codex debug models`, and the docs at learn.chatgpt.com. The CLI is signed in with the owner's ChatGPT plan, not an API key. Trust `codex exec --help` for flags.

## Hot path

From code in this repo, do not write the argv by hand. Link the client and build it there:

```python
import codex_client as cx   # scripts/codex_client.py -> ../../codex-ops/scripts/client.py
cat = cx.depth0_catalog()                                   # refuses if the route is unverified
cmd = cx.exec_command(prompt, sandbox=cx.READ_ONLY, catalog=cat, cwd=repo,
                      schema_path=schema, last_message_path=out)
proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1800)
reason = cx.hole(proc.returncode, proc.stdout, proc.stderr)  # None on success
payload = cx.read_last_message(out)
```

The same run by hand:

```bash
codex exec --sandbox read-only --skip-git-repo-check --json \
  --output-schema schema.json -o out.json \
  -m gpt-6.1-sol -c model_reasoning_effort=medium \
  -c model_post_turn_compact_threshold_percent=90 \
  -c 'model_catalog_json="<depth-0 catalogue>"' --disable multi_agent \
  -C /path/to/repo '<prompt>' </dev/null
```

- Pin `-m gpt-6.1-sol -c model_reasoning_effort=medium` at every dispatch (d-ah-20260930-041326). A bare run inherits `~/.codex/config.toml`, and nothing in `--json` names the model, so the transcript cannot show the difference. The rollout under `~/.codex/sessions/` does record it.
- Effort levels are `low, medium, high, xhigh, max`, plus `ultra` on some models. `minimal` and `none` do not exist. `ultra` runs subagents.
- Depth 0 is the catalogue route, not a flag. `--disable multi_agent`, `--disable multi_agent_v2` and `-c agents.max_depth=0` all still spawned or listed `spawn_agent`, because each model's catalogue entry sets `multi_agent_version`. `depth0_catalog()` writes a copy without it and `-c model_catalog_json=` loads it (d-ah-20260930-042117). A spawn never shows in `--json`: only a `wait` item does. The rollout's `thread_source: subagent` is the evidence.
- Read the catalogue with `codex debug models`, never `~/.codex/models_cache.json`. Every codex on the machine shares that file, and an older client rewrites it without the newer models.
- Sandbox is one of three levels. `read-only` is the exec default. `workspace-write` makes `.git`, `.agents`, `.codex` and `.aws` read-only and turns network off, so commit and push fail there. `bypass` is `--dangerously-bypass-approvals-and-sandbox` and removes both.
- `exec` has no `-a` and no `--full-auto`. Its approval policy is always `never`, so a sandboxed command that needs escalation just fails.
- Codex has no per-tool allow or deny list. `prefix_rule(... decision="forbidden")` files exist and hold even under `bypass` (measured), but this repo installs none. Containment is the brief, the phase check and the review.
- `--output-schema` is strict. Every object needs `additionalProperties: false` and `required` naming every property, or the run exits 1 with `invalid_json_schema` on stdout. Pass it through `strict_schema()`. The payload is the `-o` file, not the stream.
- `exec resume <id>` takes neither `--sandbox`, `-C`, `-p` nor `--add-dir`. The client pins the sandbox through `-c sandbox_mode=`, and the cwd is the one the session opened in.
- Close stdin. "Reading additional input from stdin..." is printed to stderr even when it is closed. That line is not an error.
- An isolated HOME hides `~/.codex/auth.json`, and codex then answers "Not logged in". Use `auth_env(env)`, which pins `CODEX_HOME` to the real directory. The owner's `config.toml`, `AGENTS.md`, hooks, rules and MCP servers load with it.
- Usage comes out of the owner's ChatGPT plan allowance, the same pool as interactive use. When exhausted, the run stops with "You've hit your usage limit". Nothing falls back to an API key. `hole()` names it `usage-limit:`.
- A skill that calls codex states only its own choices (which sandbox level, which runtime) and points here. `test_callers_do_not_restate_codex_facts` fails on a codex fact written into any skill that requires codex-ops, directly or through another skill.
- herdr workers run the TUI, not `exec`. Use `tui_args(catalog, model)`: the pin plus depth 0 plus `bypass` (d-ah-20260930-034248).

## Read next

- `reference/faq.md`: symptom → cause → move, for a run that exited non-zero, stalled, or did work it should not have.
- `reference/codex-manual.md`: the measurement ledger. The stream, the payload, the strict schema, the catalogue, rules, the sandbox, and plan limits, each with its date and version.
