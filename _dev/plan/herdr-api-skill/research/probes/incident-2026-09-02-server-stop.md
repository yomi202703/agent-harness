# Incident 2026-09-02 01:04 local: the CLI inventory walk executed `herdr server stop`

The first orchestrator run walked every CLI leaf "bare" to harvest usage text, on the assumption
(from the manual, §0) that a leaf run with no arguments prints its usage and exits 2. That holds only
for leaves with required positional arguments. Leaves that take no arguments EXECUTE when run bare.
Observed in `~/.config/herdr/herdr-server.log` (UTC):

- 20:04:05 `pane.zoom` ok  (bare `herdr pane zoom` on the current pane)
- 20:04:06 `tab.create` ok  → stray tab w8T:t3 / pane 139
- 20:04:07 `workspace.create` ok → stray workspace w8V / pane 140
- 20:04:07 `worktree.list` / `worktree.create` error (not_git_worktree)
- 20:04:08 `server shutdown initiated` → `headless server exiting` → every pane child exited
  (SIGHUP / SIGKILL): the orchestrator's own grok, the launching Claude session, and three other
  sessions' Claude panes.
- 20:04:15 the client relaunched, the server came back, `session.json` (5 workspaces) was restored;
  Claude panes resumed through the herdr integration's session identity; the grok pane came back as a
  bare zsh (no resume for grok).

The stray tab and workspace were closed by the launcher at 01:06. Consequences for the skill:

1. Never run a leaf bare to read its contract. `--help` is the only safe contract lookup. A script
   that enumerates the CLI must classify zero-arg leaves as *executing* commands.
2. Zero-arg or side-effecting leaves observed on 0.7.5: `server stop`, `server live-handoff`,
   `server reload-config`, `server update-agent-manifests`, `update`, `tab create`,
   `workspace create`, `pane zoom`, `worktree create`, `session stop <name>` (needs an arg, exit 2).
   Enumerate the full set from `--help` output, not from this list.
3. The server does restart and restore layout, and Claude sessions resume; grok does not. An
   orchestrator wave that includes grok workers loses them all on a server bounce. This is a real
   weakness row for §C and a completion-failure row for §D ("died: server bounce").
4. The blast radius of one worker's shell is the whole herdr instance, including panes it did not
   create. Containment for a herdr-driving worker must deny `herdr server *` and `herdr update*`
   at the dispatch site (grok: `--deny 'Bash(herdr server *)'` etc.), and the brief must say the
   same in words, because a pattern deny blocks a shape, not an intent.
