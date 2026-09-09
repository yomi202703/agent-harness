You are a read-only grok worker for a herdr 0.8.2 investigation.

Write your report atomically as your LAST act:
  ~/harness/agent-harness/_dev/plan/herdr-api-skill/research/workers-0.8.2/public-docs.md
Write full bytes to path.tmp in the same directory, then os.replace onto the final path.

Hard rules:
- English.
- Do not run herdr except `--help` on groups/leaves. Never a leaf with no arguments. Never install/uninstall integrations. Never server stop/update.
- Do not git commit/push. Do not edit files outside the herdr-api-skill directory.
- Never read or list credential files. Do not glob ~/.grok (auth.json lives there). Named files only. Do not open ~/.grok/auth.json or any hooks under ~/.grok.

Task: cite the v0.8.2 public docs (exact URLs) for orchestrator-relevant claims the live probes will re-measure, and for what `herdr integration install claude` / `grok` would write (read-only; do NOT install).

Primary sources (prefer the tagged raw files, not live herdr.dev which may already be 0.9.0):

- https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agent-skill.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/session-state.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agent-automation.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/cli-reference.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/socket-api.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/integrations.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.8.2/docs/next/website/src/content/docs/agents.mdx
- https://github.com/herdrdev/herdr/blob/v0.8.2/skills/herdr/SKILL.md
- /opt/homebrew/Cellar/herdr/0.8.2/CHANGELOG.md (0.8.0 and 0.8.2 sections)
- Local copies if already fetched under research/probes-0.8.2/docs/

Also compare live site pages (note they may have moved past 0.8.2):
- https://herdr.dev/docs/agent-automation/
- https://herdr.dev/docs/session-state/
- https://herdr.dev/docs/integrations/
- https://herdr.dev/docs/agent-skill/

Extract, with exact URL + quoted sentence:

1. `done` = unseen idle; focusing marks seen; CLI reads do not.
2. Alt-screen history reads for idle agents; `agent_not_idle` while working; file-output as fallback.
3. `agent prompt` returns `agent_blocked` without sending.
4. `agent start` waits for shells / interactive ready.
5. `agent prompt` waits briefly before Enter.
6. `truncated: true` on reads.
7. `workspace.move_block` / `workspace.reordered` / `pane.input.set`.
8. What `integration install claude` writes (paths + settings.json).
9. What `integration install grok` writes (hooks/herdr.json + herdr-agent-state.sh). Do not open ~/.grok.
10. Grok resume command and min integration version. State that grok resume cannot be measured without installing the integration.
11. `agent wait` default --until set; `agent wait` on closed pane → agent_not_running.

Flag any place live herdr.dev disagrees with the v0.8.2 tag (e.g. skill URL pointing at v0.9.0).
