# Brief: exhaustive investigation of the herdr API, to ground a future `herdr` skill

You are the orchestrator for this investigation. You run inside a herdr pane (read `HERDR_PANE_ID`, `HERDR_WORKSPACE_ID`, `HERDR_SOCKET_PATH` from your environment). Your job is to produce one report that a later planning session will use to design a skill for driving herdr from an agent session. The owner's intent: the herdr operating knowledge currently living in a global instruction file should become a proper skill (SKILL.md + reference + scripts). The report must be complete enough that the skill can be planned from it without re-doing the exploration.

## Completion signal (read this first)

- Report path: `~/harness/agent-harness/_dev/plan/herdr-api-skill/REPORT.md`
- Write it atomically as your LAST act: write full bytes to `~/harness/agent-harness/_dev/plan/herdr-api-skill/REPORT.md.tmp`, then rename it onto the final path (`os.replace` / `mv` within the same directory). Never append to or partially write the final path. The existence of `REPORT.md` is the completion signal; nothing on your screen is.
- Every worker you dispatch gets the same rule: it names an absolute file under `~/harness/agent-harness/_dev/plan/herdr-api-skill/research/workers/<worker-name>.md`, writes it tmp-then-rename, and its file existing is its completion. Never treat a pane read, a subagent's chat reply alone, or an idle/done status as "the worker finished" — read the file.
- Budget: aim to finish within about 90 minutes of wall clock. If you are running out, write the report with what you have and mark the gaps explicitly as gaps.

## Inputs already on disk

- `~/harness/agent-harness/_dev/plan/herdr-api-skill/research/herdr-schema.json` — `herdr api schema` output for this binary (herdr 0.7.5, protocol 17). Authoritative but known to omit at least one live method.
- `~/harness/agent-harness/harness/global/reference/herdr-manual.md` — the existing operating manual (645 lines, written 2026-08-17 and 2026-09-01). It is an INPUT TO VERIFY, not the truth. Each claim in it is either confirmed, refuted, or left unmeasured by you, and your report says which.
- `~/harness/agent-harness/harness/global/CLAUDE.md` — the global instruction file; its "Herdr manual" section is what the owner wants to move into a skill.
- The binary itself: `herdr --help` and every leaf command's `--help` (NEVER run a leaf with no arguments to read its usage — see Hard rules), `herdr api schema`, the socket at `$HERDR_SOCKET_PATH` (newline-delimited JSON; `params` is required on every request, including `ping`; an unknown method returns the full method list).
- Detection manifests under `~/.local/state/herdr/agent-detection/` (read named files, do not glob dot-directories that may hold credentials; `~/.grok/` in particular holds `auth.json` — never list or print it).
- Integrations: `~/.claude/hooks/herdr-agent-state.sh` and whatever `herdr integration list` reports.
- Homebrew metadata: `brew info herdr`, the formula, and any docs/README/CHANGELOG shipped in the Cellar. If the project has public docs or a source repository, read them too (web tools are allowed) and cite exact URLs.

## Method

1. Enumerate first, assume nothing. Get the full method list from the server (bad-method probe) and diff it against the schema. Get every CLI leaf's flags. Build the CLI-vs-socket gap table yourself.
2. Fan out. Use your subagents heavily — one bounded question per worker, each writing its own file under `research/workers/`. Also start REAL agents in herdr panes when a question is about live behaviour: `herdr tab create --workspace <your workspace id> --cwd ~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes --no-focus`, then `herdr agent start <name> --kind grok|claude|codex --pane <pane_id> -- ...` (grok workers: `-m grok-4.7 --effort high`). Expect `agent_pane_busy` right after a split/create; retry ~8 times at 100–250 ms. Measure with n ≥ 3 where the claim is a timing or a race. Record herdr version, protocol, agent version and manifest version with every measurement.
3. Save every raw probe output (JSON responses, timings, pane reads) under `research/probes/` so a claim in the report points at a file.
4. Compare. For every mechanism, ask: what does the same thing look like with plain subprocess dispatch (`grok -p`, `claude -p`, `codex exec`), with an in-session subagent, and with tmux? Where is herdr actually better, and where is it just a different shape?

## Questions the report must answer

A. What herdr is: object model (workspace/tab/pane/agent, IDs, addressing, sessions, remote, persistence), what runs it, what state it keeps, what it cannot see.
B. How to use it as an orchestrator: the minimal correct recipe for spawn → prompt → confirm delivery → wait → read result → clean up, with every exit code and error code an orchestrator must branch on. Include the socket path (`events.subscribe`/`events.wait`, `layout.*`, `plugin.*`, `pane.send_input`, `pane.graphics.*`, `agent.view.*`) — the 31 methods with no CLI — and say what each is good for, measured.
C. Strengths and weaknesses, pros and cons — versus subprocess dispatch, in-session subagents, tmux, and the existing `seats` skill on this machine. Be concrete: latency, observability, cost, failure modes, human-in-the-loop, session resume, multi-agent layouts, remote.
D. Completion conditions: every signal that exists (status enum incl. `done`, events, process-info, files, vendor transcripts), what each actually means, which are false-positive-prone, and a recommended completion contract for a skill (e.g. the report-file protocol) with its failure taxonomy (timeout, blocked, died, wrote nothing, background work still running, subagents still running).
E. What a script can enforce mechanically vs what needs judgment: spawn retry, delivery confirmation, wait vocabulary, hold-and-recheck, report-file wait, blocked escalation, timeouts, pane cleanup, containment flags per agent kind (`--deny` for grok, equivalents for claude/codex), budget limits. Propose the exact script set the skill should ship, each with its contract (inputs, exit codes, what it guarantees).
F. State detection: how it works, how brittle it is (manifest versions, agent point releases), and how a skill should defend against drift (e.g. an `explain`-based self-check, a canary probe).
G. Open items: everything the manual's §9 lists, plus anything you found unmeasured. For each: what it would take to measure.
H. Skill shape recommendation: what belongs in SKILL.md (hot path only), what in reference files, what in scripts, what should stay in the global instruction file (probably one read-trigger line), and what in the manual is stale and should be dropped rather than moved.

## Hard rules (added after the first run took the server down)

- Read `~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes/incident-2026-09-02-server-stop.md` first. Your previous incarnation ran every CLI leaf bare; `herdr server stop` takes no arguments, so it executed, killed every pane on this machine including you, and the launcher had to restart you. This is also a finding for the report (sections C, D, E).
- Contract lookup is `--help` only. Never invoke a leaf without arguments. Never run, in any form: `herdr server stop`, `herdr server live-handoff`, `herdr server reload-config`, `herdr server update-agent-manifests`, `herdr update`, `herdr session stop`, `herdr workspace close`/`workspace create` (except closing a workspace you created), `herdr pane zoom`/`pane close`/`tab close` on anything you did not create.
- Live probes run in panes/tabs YOU create inside workspace `w8T`, and you close exactly those at the end.
- Resume, do not redo: `research/probes/cli/` (about 150 `--help` captures), `research/probes/socket/` (ping, bad-method method list, schema-vs-server diff: 90 vs 89, extra `pane.graphics.stream`), and the brew/cellar/detection listings already exist from the first run. Read them and continue from the worker wave.

## Constraints

- Do not touch pane `w8T:p1` (the session that launched you) or any agent pane you did not create. `herdr agent list` shows existing ones; leave them alone.
- Close the panes/tabs you created before you finish. Do not close anything else.
- No `git commit`, no `git push`, no edits to repository files outside `~/harness/agent-harness/_dev/plan/herdr-api-skill/`. Do not edit the manual or the global instruction file — the report recommends, the owner decides.
- Never read or print credential files; read config directories by named file only.
- Prompts to your workers and their files are in English.

## Report format (`REPORT.md`)

Markdown, in English. Sections A–H above in that order, then `## Evidence index` (a table: claim → file under `research/` → measured|read|inferred), then `## Manual claims verdicts` (each numbered claim of the existing manual: confirmed / refuted / unmeasured, with pointer), then `## Gaps` (what you did not get to). Lead each section with the conclusion in one paragraph, then the detail. Prefer tables for contracts and enumerations. No filler.
