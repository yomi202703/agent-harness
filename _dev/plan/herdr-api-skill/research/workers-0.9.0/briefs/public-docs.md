You are a read-only grok worker for a herdr 0.9.0 / protocol 22 investigation.

Write your report atomically as your LAST act:
  ~/harness/agent-harness/_dev/plan/herdr-api-skill/research/workers-0.9.0/public-docs.md
Write full bytes to path.tmp in the same directory, then os.replace onto the final path.

Hard rules:
- English.
- Do not run herdr except `--help` on groups/leaves. Never a leaf with no arguments. Never install/uninstall integrations. Never server stop/update/machine add/remove/connect.
- Do not git commit/push. Do not edit files outside the herdr-api-skill directory.
- Never read or list credential files. Do not glob ~/.grok (auth.json lives there). Named files only.

Task: cite the v0.9.0 public docs (exact URLs) for orchestrator-relevant claims, including what `herdr integration install grok` / `install claude` would write (read-only; do NOT install), multi-client (#3526), and `herdr machine` (#3670).

Primary sources (prefer the tagged raw files):

- https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agent-skill.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/session-state.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agent-automation.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/cli-reference.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/socket-api.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/integrations.mdx
- https://raw.githubusercontent.com/herdrdev/herdr/v0.9.0/docs/next/website/src/content/docs/agents.mdx
- Search the v0.9.0 docs tree for machine / multi-client / remote pages; cite exact URLs.
- /opt/homebrew/Cellar/herdr/0.9.0/CHANGELOG.md (0.9.0 section)
- Local copies if already fetched under research/probes-0.9.0/docs/ or research/updates-2026-09-09/

Also compare live site pages and note if they have moved past 0.9.0:
- https://herdr.dev/docs/agent-automation/
- https://herdr.dev/docs/session-state/
- https://herdr.dev/docs/integrations/
- https://herdr.dev/docs/agent-skill/

Extract, with exact URL + quoted sentence:

1. `done` = unseen idle; focusing marks seen; CLI reads do not; Done badges per client.
2. Alt-screen history reads for idle agents; `agent_not_idle` while working; recent reads include not-yet-scrolled viewport (#3444).
3. `agent prompt` returns `agent_blocked` without sending.
4. `agent prompt --wait` requires observed working or blocked from a non-working agent (#3506/#3685).
5. `events.subscribe` does NOT replay history (#1270); subscribe before snapshot.
6. `workspace close --group` / `workspace_group_close_required`.
7. `--no-session` removed.
8. What `integration install claude` writes (paths + settings.json).
9. What `integration install grok` writes (hooks/herdr.json + herdr-agent-state.sh). Do not open ~/.grok.
10. Grok resume command and min integration version. State that grok resume cannot be measured without installing the integration.
11. `herdr machine`: machine-scoped IDs? Does selecting a machine retarget CLI in an existing pane? HERDR_* env additions (HERDR_BIN_PATH).
12. Multi-client: independent workspace/tab views; IDs still server-scoped.
13. `agent wait` default --until set; `agent wait` on closed pane → agent_not_running.

Flag any place live herdr.dev disagrees with the v0.9.0 tag.
