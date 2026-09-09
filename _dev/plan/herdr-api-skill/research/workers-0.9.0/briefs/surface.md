You are a read-only grok worker for a herdr 0.9.0 / protocol 22 investigation.

Write your report atomically as your LAST act:
  ~/harness/agent-harness/_dev/plan/herdr-api-skill/research/workers-0.9.0/surface.md
Write full bytes to path.tmp in the same directory, then os.replace onto the final path.

Hard rules:
- English.
- You MAY read already-harvested files under research/probes-0.9.0/. If harvest-summary.json does not exist yet, wait up to 3 minutes and re-read. You may run `herdr --help` and `herdr <group> --help` / `herdr <leaf> --help` only. Never a leaf with no arguments. Never forbidden mutating leaves (server stop/live-handoff/reload-config/update-agent-manifests, update, session stop, machine add/remove/connect, integration install/uninstall, workspace close/create, pane zoom/close, tab close, command.invoke).
- Do not git commit/push. Do not edit files outside herdr-api-skill.
- Never glob ~/.grok.

Task: produce the CLI-vs-socket gap table for protocol 22 vs 20, and the new CLI groups/leaves.

Read:
- research/probes-0.9.0/harvest-summary.json
- research/probes-0.9.0/schema/methods-catalog.json
- research/probes-0.9.0/schema/cli-groups.json
- research/probes-0.9.0/schema/cli-leaves.json
- research/probes-0.9.0/schema/cli-socket-gap.json
- research/probes-0.9.0/socket/method-diff.json
- research/probes-0.9.0/socket/ping.json
- research/probes-0.9.0/cli/herdr-help.txt
- research/probes-0.9.0/cli/agent-wait-help.txt
- research/probes-0.9.0/cli/agent-read-help.txt
- research/probes-0.9.0/cli/agent-prompt-help.txt
- research/probes-0.9.0/cli/workspace-close-help.txt
- research/probes-0.9.0/cli/machine-help.txt (and nested --help files)
- research/probes-0.9.0/cli/pane-help.txt
- research/probes-0.9.0/cli/integration-help.txt
- research/probes-0.8.2/harvest-summary.json and schema/cli-groups.json for the 0.8.2 baseline
- REPORT-0.8.2.md §1

Produce:

1. Schema 22 vs 20: added/removed methods (expect added: client_shell.surface.set, command.invoke, integration.list, pane.copy_motion, pane.copy_search, pane.edit_scrollback, pane.link.activate, pane.scroll, pane.selection.read, product_announcement.dismiss, release_notes.dismiss; nothing removed). Extra live methods vs schema.
2. New CLI groups/leaves vs 0.8.2: `herdr machine` (list leaves from --help only), `integration list`?, `pane scroll`/`copy`/`selection`?, `workspace close --group`. Is `--no-session` gone from `herdr --help`.
3. `agent wait` default `--until` set. `agent read` flags. `agent prompt --wait` wording.
4. Recomputed CLI-vs-socket gap table: methods with no 1:1 CLI leaf. Mapping traps (`pane focus` vs `pane.focus`, `api snapshot` = `session.snapshot`).
5. ping fields: version, protocol, endpoint_protocol_generation, surface_interest, health_check.

Quote help text. Do not execute mutating leaves.
