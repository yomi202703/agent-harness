# Worker: skill-shape recommendation for a future `herdr` skill

Pinned to this machine: `herdr 0.7.5` / protocol 17. Upstream skill snapshot is 0.8.2 (`herdr --skill` exists there; 0.7.5 `--help` has no `--skill`). This file recommends shape. It does not author the skill.

## Conclusion

Ship an original house skill named `herdr` (not a vendor of `herdrdev/herdr`). SKILL.md is the hot path only: invariants, the four-script recipe, and pointers. Mechanical loops live in `scripts/`. The surviving manual chapters become `reference/`, opened on a named trigger, not at fire. Global `CLAUDE.md` shrinks to one read-trigger bullet that also names the standing safety (never run zero-arg / `server stop` / `update` leaves). Do not copy 0.8.2 wait or completion semantics onto 0.7.5. Pin the binary in `scripts/pin_check.py` and fail closed on drift. Report-file is the primary completion contract, not a fallback after `agent read`. Occupy the skill name `herdr` so `npx skills add herdrdev/herdr` collides instead of silently installing the upstream copy.

The class of problem is the same one grill already solved: "scripts are the contract." An unaided model waiting on `idle` or treating `--wait` as "the worker finished" is the default mistake. Prose loops in the current manual will be re-derived wrong; scripts will not.

---

## 1. Placement: hot path vs reference vs scripts vs CLAUDE.md

House rules used: rika-chan `reference/skill-shape.md` (forward instruction; SKILL.md is the only guaranteed-loaded file; a deterministic procedure is a script; every-session standing rules go to CLAUDE.md; on-demand operating knowledge is a skill). Grill: scripts hold the contract. Skill-design-principles: one home per fact; no sprawl. Doc-governance: a subject that outgrew its budget moves to a reference file, leaving a read-trigger line. Owner brief §H already guessed the CLAUDE.md remainder: one read-trigger line.

### 1.1 What fires when

| Surface | Loads when | Holds |
|---|---|---|
| `skills/herdr/SKILL.md` | Router matches intent: spawn/prompt/wait/read/clean up a herdr pane, wait on an agent state, drive another agent from inside herdr | Invariants + recipe + script names + "not seats / not tmux / not a background terminal" |
| `skills/herdr/scripts/*` | Executor runs them | Spawn retry, delivery, report-file wait, blocked branch, cleanup, pin, flags, budget |
| `skills/herdr/reference/*` | SKILL.md names the file and the trigger | Object model, detection, CLI/socket gap, persistence, triage, version pin |
| `harness/global/CLAUDE.md` | Every session | One bullet: read the skill before wiring herdr; never run `herdr server stop` / `herdr update` / a leaf with no arguments |
| `harness/global/reference/herdr-manual.md` | Today: via the current CLAUDE.md bullets | After the skill lands: stub or delete. Do not keep two homes |

Herdr operating knowledge is on-demand (rika-chan's skill-vs-ambient test). Grok dispatch policy stays in CLAUDE.md because every delegation fires it. Herdr wiring does not. The one exception that *is* every-session: any agent already inside a herdr pane can kill the instance with `herdr server stop` without ever matching the skill's description. The 2026-09-02 incident was exactly that (CLI inventory, skill not loaded). So the CLAUDE.md remainder is a trigger *plus* that one standing safety clause, not a second herdr section.

Proposed CLAUDE.md replacement for the current four-bullet "Herdr manual" block:

```
## Herdr
- To drive herdr (spawn, prompt, wait, read, clean up a pane; or to wait on an agent state), read the `herdr` skill. Never run `herdr server stop`, `herdr update`, or a herdr leaf with no arguments unless the owner named that command. Take every other operating rule from the skill, never from herdr's name and never from this file.
```

Drop the other three current bullets. The second ("what herdr is") is a definition the skill description already has to carry. The third ("Never wait on `done`. It validates and nothing emits it") is false as of 2026-09-01 and must not migrate. The fourth ("enumerate the contract, pin 0.7.5") moves into `pin_check.py` and SKILL.md.

### 1.2 SKILL.md hot path (only this)

Frontmatter: `name: herdr` plus a discriminative description. Triggers: user names herdr; the session must spawn/prompt/wait on another pane; the session must wait on an agent state. Explicit not-for: seats (subprocess grok/codex/opus with a JSON findings file), tmux, "a task that could use a background terminal," installing or teaching herdr (upstream's agent-guide job).

Body, in this order:

1. **Invariants** (one block, never restated): `HERDR_ENV=1` or stop; pin 0.7.5/protocol 17 via `pin_check.py` or stop; completion is the named report file existing on disk, not `idle`/`done`/`--wait`/`agent read`; `--help` is the only contract lookup; never close a pane/tab/workspace this run did not create; `blocked` is human, not an error and not auto-answered; containment is `--deny` at `agent start`, not a hope the worker reads this file.
2. **Recipe**: `pin_check` → `spawn` → `deliver` → `wait_report` → `cleanup`. One path. No menu of socket-vs-CLI, no copy-paste bash.
3. **When to open reference**: stuck wait → `reference/triage.md`; disbelieve a state → `reference/detection.md`; need a socket-only method → `reference/surface.md`; resume/server-bounce → `reference/persistence.md`; addressing/IDs → `reference/object-model.md`. Name what each file holds so the executor can skip it.
4. **Versus seats**: seats = one-shot contained workers, JSON findings, no PTY. herdr = live interactive agent in a pane the human can see, with resume and layout. Do not drive seats through herdr panes, and do not reimplement seats' panel inside herdr.

Do not put measurement tables, method counts, manifest ladders, session IDs, or bash loops in SKILL.md. A WRONG→CORRECT pair is allowed once, at the default mistake:

- WRONG: `herdr agent wait $T --until idle` or `herdr agent prompt $T "$P" --wait`, then `herdr agent read $T`
- CORRECT: `python3 scripts/wait_report.py --target $T --report $REPORT`

### 1.3 `reference/` (on-demand, rewritten not bulk-copied)

Keep each file one level deep, with a short TOC if it passes ~100 lines. Forward voice, current-state, no dates-as-structure. Provenance WHY stays in the investigation `REPORT.md` / decisions, not here.

| File | Takes from manual | Open when |
|---|---|---|
| `operator-card.md` | §0 minus the bash loops (those are scripts) and minus the bare-leaf contract-lookup line | SKILL.md already has the recipe; this is the CLI-shaped restatement if a script is the wrong layer (human at a prompt) |
| `object-model.md` | §1 | addressing by kind failed; need ID grammar / env vars / rename |
| `detection.md` | §2 | `agent explain` disagrees with the pane; manifest/agent-version drift |
| `surface.md` | §3 | need `events.*`, `layout.*`, `plugin.*`, or the socket wire format |
| `traps.md` | §4 residual judgment (queue-vs-interrupt, send-text vs prompt, worktree cwd, schema-vs-server extra method) | a script returned an error the recipe does not name |
| `persistence.md` | §5 | server bounce, resume, named session, remote |
| `triage.md` | §6 rewritten against script exit codes, not against raw `wait` flags | the run looks stuck |
| `version-pin.md` | the pin itself, how to re-derive after upgrade, what 0.8.2 changed that we have not measured | `pin_check.py` failed |

Do not add `vendor/` holding the 0.8.2 SKILL.md. A vendored body must stay byte-identical (AGENTS.md); this skill must diverge on completion and wait. Cite the upstream URL in a `NOTICE.md` as a source that was read and not vendored, with the reason.

After the skill is installed, `harness/global/reference/herdr-manual.md` is a second home of the same facts. Stub it to a pointer at `skills/herdr/`, or delete it. The CLAUDE.md trigger then points at the skill, matching the grok pattern (manual lives next to the thing that uses it, one read-trigger in CLAUDE.md). Grok still needs a global manual because grok dispatch is ambient. Herdr does not.

### 1.4 Registry / surfaces

```
[skills.herdr]
source = "skills/herdr"
targets = ["claude", "codex"]
```

Both surfaces: a grok orchestrator inside herdr must see it, and grok reads `~/.agents/skills` plus claude skills unless a dispatch stripped them. Not claude-only (that is seats' reason: claude opens grok seats; grok opening grok seats was not a designed shape). Occupying the name `herdr` on both install roots makes `npx skills add herdrdev/herdr` an unmanaged collision, which `harnessctl` refuses unless replacement is explicit.

---

## 2. Exact script set

One family, JSON on stdout in herdr's own shape (`{"id":"herdr-skill:<verb>","result":{...}}` or `{"id":"...","error":{"code":"...","message":"..."}}`). Never pipe a herdr CLI to `head` (manual §4.3: that eats exit codes). Parse JSON from stdout; on `agent start` / `agent prompt` also read stderr, because `agent_pane_busy` was observed on stderr with empty stdout.

Shared exits:

| Exit | Meaning |
|---|---|
| 0 | `result` present |
| 1 | `error` present (branch on `error.code`) |
| 2 | usage (argparse / missing required) |

Shared `error.code` values the orchestrator must branch on:

| code | Who emits | What the executor does |
|---|---|---|
| `timeout` | deliver, wait_report, spawn | fail the worker; do not treat as complete |
| `blocked` | deliver, wait_report | stop; `agent explain` + `agent read`; ask the owner; never send keys / never auto-approve |
| `died` | wait_report, cleanup | process gone, no report file; fail |
| `protocol_violation` | wait_report | idle/done held ~3s, file absent; fail (worker finished the turn and wrote nothing) |
| `occupied` | spawn | pane already has an agent; do not retry |
| `pin_mismatch` | pin_check | stop the whole run; do not apply 0.7.5 recipes to another binary |
| `budget_exceeded` | spawn / budget | do not create another pane |
| `agent_not_ready` | deliver | start has not reached `interactive_ready`; spawn should have waited; fail rather than busy-loop prompt |
| `agent_prompt_stalled` | deliver | no lifecycle change in 5s; re-prompt once, then fail |
| `not_created_here` | cleanup | target is not in this run's created set; refuse |
| `self` | cleanup | target is `HERDR_PANE_ID`; refuse |
| `agent_pane_busy` | spawn (internal, retried) | never returned to the executor; converted to `timeout` or `occupied` |

A code the executor retries: none, except the spawn script's internal `agent_pane_busy` loop. A dead worker is a hole (seats rule); do not retry `wait_report` failures.

### 2.1 `scripts/pin_check.py`

**Inputs:** none required. Optional `--expect-version 0.7.5 --expect-protocol 17` (those are the defaults, pinned in the script, not in SKILL.md).

**Does:** `herdr --version` and a socket `ping` (params required). Compares client version, server version, protocol, `compatible`.

**Guarantees:** exit 0 only when client *and* server match the pin and `compatible` is true. Does not talk to any pane. Does not call `herdr --skill` (absent on 0.7.5; on 0.8.2 it would print the *upstream* skill, which this house skill contradicts).

**Fail closed:** any other version is `pin_mismatch`, not a warning. Re-measure, then change the pin in this script. That is the upgrade gate.

### 2.2 `scripts/spawn.py`

**Inputs:**

| Flag | Required | Default |
|---|---|---|
| `--kind` | yes | — (`grok`/`claude`/`codex`/…) |
| `--name` | yes | — (`[a-z][a-z0-9_-]{0,31}`, unique among live agents) |
| `--cwd` | no | caller `$PWD` |
| `--workspace` | no | `$HERDR_WORKSPACE_ID` |
| `--from-pane` | no | `$HERDR_PANE_ID` (sibling split) |
| `--direction` | no | `right` if the from-pane is wide, else `down` (caller may pass it; script may inspect `pane layout`) |
| `--tab` | no | if set, `tab create --workspace … --cwd … --no-focus` instead of split |
| `--timeout-ms` | no | `120000` (CLI `agent start` default is 30000, max 300000; give grok more than 30s) |
| `--created-file` | yes | run-scoped JSON ledger this process appends to |
| `--` + agent args | no | kind-specific; grok always `-- -m grok-4.7 --effort high` plus `flags.py` denials |

Always `--no-focus`. Never `--focus`. Never creates a workspace. Never creates a worktree.

**Retry (internal):** on `agent_pane_busy` after split/tab-create, retry `agent start` up to 8 times, 100–250 ms apart (manual §4.9: 0 ms 0/6, 100 ms 3/6, 250 ms 4/4). Between attempts, `pane process-info`: if the foreground is already `grok`/`claude`/`codex`/the requested kind, stop and return `occupied` (same error code as "not an available shell"; process-info is the discriminator). If still `path_helper`/`bash`/`zsh`, sleep and retry.

**Guarantees:** exit 0 means CLI `agent start` returned (interactive_ready on the CLI path). Prints `{pane_id, name, kind, tab_id}`. Appends that record to `--created-file` *before* returning, so a later crash still has something to clean. Does not prompt. Does not wait for work. Socket `agent.start` is not this script (socket returns with `launch_pending: true`; stay on CLI so the 3 s ready-wait is herdr's).

### 2.3 `scripts/deliver.py`

**Inputs:** `--target` (pane id or assigned name), `--text` or `--text-file`, `--timeout-ms` default `15000`.

**Does:** `herdr agent prompt <target> <text>` (no `--wait`). Then `herdr agent wait <target> --until working --timeout <ms>`. Does not pass `--until idle/done/blocked` on this wait.

**Guarantees:** exit 0 means a `working` state was observed after the prompt. That is delivery, not completion. Prompt exit 0 alone is not enough (18/18 delivered grok prompts still returned `agent_info` with `agent_status=idle`). On `agent_blocked` the prompt was not sent; return `blocked` without retry. On `agent_not_ready`, return that code (spawn should have blocked until ready). On no lifecycle change inside herdr's 5 s stall window, return `agent_prompt_stalled`; the executor may call deliver once more, then fail.

### 2.4 `scripts/wait_report.py` — primary completion

**Inputs:** `--target`, `--report` (absolute path), `--timeout-ms` default `900000` (900 s; seats uses 1800 s for a grok worker — 900 s is the herdr-manual copy-paste; make the default 900000 and let the caller raise it). `--hold-ms` default `3000`. `--poll-ms` default `500`.

**Does not:** treat `idle`/`done` as success. Open the `.tmp`. Parse `~/.grok/sessions/**` or `~/.claude/projects/**` (named-path transcripts are a last-ditch human recovery, never this script; never glob `~/.grok`). Use `agent prompt --wait`.

**Does:**

1. Poll until `os.path.isfile(report)` (the final path, not `report + ".tmp"`).
2. Meanwhile `agent get`: if `blocked`, exit `blocked` immediately (do not eat a permission prompt).
3. `pane process-info`: if the agent process is gone and the file is absent, exit `died`.
4. If status is `idle` or `done`, hold `--hold-ms` in 0.5 s steps. If it returns to `working`, continue waiting on the file (trap B: background command / subagents). If it stays `idle`/`done` for the hold *and* the file is still absent, exit `protocol_violation`.
5. Deadline → `timeout`.

**Guarantees:** exit 0 means the named file exists on disk. The bytes were written by the worker's atomic tmp-then-rename; this script never writes the file. `agent read` is diagnostic-only and is not consulted for the success path. A grok alt-screen (`max_offset_from_bottom: 0`) cannot defeat this. A fan-out worker that goes `done` with `7 subagents still running` cannot defeat this: the file has not appeared yet, so the script keeps waiting.

**Taxonomy** (same table as manual §4.11, now an exit code):

| File | Process | Held status | code |
|---|---|---|---|
| present | anything | anything | (exit 0) |
| absent | alive | `working` | keep polling |
| absent | alive | `idle`/`done` held | `protocol_violation` |
| absent | gone | n/a | `died` |
| absent | alive | `blocked` | `blocked` |
| absent | alive past deadline | anything | `timeout` |

Do **not** ship a public `wait_settled.py`. A script named after idle/done will be used as completion. The 3 s hold is an internal helper of `wait_report.py` for the protocol-violation row only.

### 2.5 Blocked escalation (not a separate entry point)

`wait_report.py` and `deliver.py` already return `blocked`. SKILL.md: on that code, run `herdr agent explain <target>` and `herdr agent read <target> --source recent --lines 40`, show the owner, stop. Do not `send-keys` Enter, do not answer the dialog, do not re-prompt. A fifth script that "handles" blocked would become an auto-approver.

Optional `scripts/explain.py` as a thin JSON wrapper if the executor cannot be trusted to pass `--json` and not to send keys. Not required for v1.

### 2.6 `scripts/cleanup.py`

**Inputs:** `--created-file` (the ledger spawn.py wrote), optional `--timeout-ms`.

**Does:** close panes (and tabs, if `tab create` was used) whose ids are in the ledger, in reverse creation order. Skip any id equal to `$HERDR_PANE_ID` / `$HERDR_TAB_ID` (`self`). Skip any id not in the ledger (`not_created_here`). Never `workspace close`, never `session stop`, never `server stop`.

**Guarantees:** the blast radius is the created set of this run, not "panes I can see." A worker that forgets the ledger cannot close anything (empty set → exit 0, closed nothing). Best-effort: a pane already gone is not an error. Remaining created panes after errors → exit 1 with the list.

`herdr pane close` takes a pane_id and executes; it is not a zero-arg leaf, but it is mutating. Only this script calls it, and only with ids it created.

### 2.7 `scripts/flags.py`

Not run by the executor as a recipe step. `spawn.py` imports it to build the argv after `--`.

**Grok** (measured vocabulary is Claude's permission prefixes, not grok tool names; grok-manual / seats `grok.py`):

```
--deny 'Bash(herdr server *)'
--deny 'Bash(herdr update*)'
--deny 'Bash(herdr session stop*)'
--deny 'Bash(herdr workspace close*)'
--deny 'Bash(herdr workspace create*)'
--deny 'Bash(herdr pane zoom*)'
```

Plus seats' always-denies if the worker is a report-only orchestrator child (`Bash(rm *)`, `Bash(git push *)`, `Bash(git commit *)`, `Bash(mv *)`) — only when that child should not mutate the tree. Depth 0 for a herdr *worker* (the spawned agent doing a bounded task): `--disallowed-tools Agent`. Depth 0 is **not** for the orchestrator that is running this skill.

A pattern deny blocks a shape, not an intent (incident file; seats limit 3: a worker denied `Bash(rm *)` used `unlink`). SKILL.md must also say in words: do not run `herdr server stop` / `herdr update` / zero-arg leaves. The deny is the naive-path kill; the sentence is the rest.

**Claude:** pass the same command-shape denials through whatever the claude CLI takes at `agent start -- …` (permission deny / `disallowedTools`). Not measured in this investigation — treat as a planning gap, do not invent a flag. The 40 Claude permission rules already load on this machine and cannot be switched off from grok; do not assume they include `herdr server *`.

**Codex:** no per-tool allow list (seats already records this). Sandbox is the containment; it is over-granted relative to grok. Say so in SKILL.md; do not pretend `--deny` exists.

`flags.py` also refuses to emit `--permission-mode` for grok (silently cancels, exit 0) and refuses a `--tools` list for a herdr-driving grok that needs the shell to run `herdr` itself.

### 2.8 `scripts/budget.py`

**Inputs:** `--created-file`, `--max-panes` default `6` (seats' default parallel; herdr panes are visible layout, so keep this tight), `--max-wall-s` default `900`, `--started-at` (unix s, written by the orchestrator at run start).

**Does:** spawn.py calls this before split. If `len(created) >= max-panes` or `now - started-at >= max-wall-s` → `budget_exceeded`.

**Grok token cliff:** not observable from herdr. SKILL.md: keep a grok worker's request under 200K; that is the grok-manual rule, not a herdr script. Do not duplicate grok-manual cost tables here.

**Guarantees:** no ninth pane, no silent run-on past the wall. Does not kill running workers (herdr has no `agent.stop`; killing is `pane close`, which is cleanup's job on the created set).

### 2.9 Recipe the executor actually runs

```
python3 $S/pin_check.py
python3 $S/spawn.py --kind grok --name <n> --cwd <cwd> --created-file $RUN/created.json -- -m grok-4.7 --effort high
python3 $S/deliver.py --target <n> --text-file $RUN/prompt.txt
python3 $S/wait_report.py --target <n> --report $RUN/worker.md --timeout-ms 900000
python3 $S/cleanup.py --created-file $RUN/created.json
```

`flags.py` and `budget.py` are called from `spawn.py`, not by the model. The worker's brief names `$RUN/worker.md` as the atomic report path and says existence is completion.

---

## 3. What in the existing manual is stale and should be dropped, not moved

Drop means: do not copy into SKILL.md, do not copy into `reference/`, do not copy into CLAUDE.md. The investigation `REPORT.md` may still cite them as withdrawn.

| Item | Where it lives today | Why drop |
|---|---|---|
| "Running a leaf with no arguments prints its usage and exits 2" / "`herdr pane split` alone prints every flag" | Manual §0 (line 52), still in the operator card | Refuted 2026-09-02. Zero-arg leaves *execute*. `herdr server stop` has no arguments; running it killed every pane on the machine. Replace with `--help` only, in SKILL.md invariants and in `pin_check` never calling a leaf bare. |
| "Never wait on `done`. It validates and nothing emits it, so the mistake is silent and blocks until timeout. Wait on `idle`, or `--until idle --until blocked`" | Global CLAUDE.md Herdr bullet 3 | Withdrawn by the 2026-09-01 measurements the *manual already incorporated*. `get` reports `done` at turn end; `wait` matches `get`; `--until idle` alone times out after successful `--no-focus` work. This CLAUDE.md bullet is the most load-bearing stale line on the machine: it teaches the hang the operator card exists to prevent. Do not move it. Delete it with the rest of the herdr section. |
| 2026-08-17 "`done` is inert" | Already withdrawn in manual §4.1 / §8 | Keep it withdrawn. Do not resurrect in the skill. |
| §7 Corrections to the conceptual model | Manual | History of a previous brief being wrong. rika-chan: no history in a runtime doc. The load-bearing corrections (§2.3 identity-not-state, no `agent.stop`, address-by-kind trap, `blocked` is a rule not a heuristic) already live in §0/§1/§2/§4; keep those as current-state in reference, drop the "the brief said X" frame. |
| §8 What the measurements rest on | Manual | Provenance WHY. Lives in REPORT.md evidence index / decisions, not in a skill the executor reads every fire. |
| §9 Open items as a research backlog | Manual | Not executor instruction. Upgrade → `pin_check` fail-closed. Unmeasured socket groups (`plugin.*`, `graphics.*`, `layout.export/apply`, `pane.send_input`) stay out of the hot path until measured; do not list them as homework in SKILL.md. Fan-out unprompted-resume (n=1) stays a gap, not a rule. |
| Copy-paste bash in §4.1 (3 s hold loop) and §4.11 (file-wait python) | Manual operator card / traps | Become `wait_report.py`. Duplicating them as prose is how the executor "improves" them into `--wait`. |
| Live pane ids (`w7G`, `w8P`, `w8S:p3`, `w8J:p7`) | Manual examples | Session-specific evidence. REPORT.md / probes keep them. Skill uses `$T` / `$HERDR_PANE_ID`. |
| Frozen method counts in the operator card ("89 methods, 31 without CLI") | Manual §0 | True of this schema dump, already off by one (`pane.graphics.stream`). SKILL.md: enumerate from `herdr api schema` and a bad-method probe. Put the gap table in `reference/surface.md` as current-state of 0.7.5, not as a constant in the hot path. |
| "An installed integration does not mean event-driven state … This is the brief's biggest error" | Manual §0 last detection bullet | The fact stays (Claude/Codex integrations report identity only). The "brief's biggest error" clause is history. Drop the clause. |
| Bare-leaf-as-discovery anywhere a future skill might copy from upstream | Upstream 0.8.2 already forbids omitting args on mutating nested commands and forbids bare `herdr` (attaches TUI). House must go further: classify *zero-arg* leaves as executing, from `--help` not from memory. | |

Keep (current-state, move into skill/reference/scripts):

- Wait `--until idle --until blocked --until done` as the *settled-state* vocabulary, and the statement that none of those is task completion.
- Delivery = `wait --until working`.
- Spawn `agent_pane_busy` retry + process-info discriminator.
- Report-file protocol (atomic tmp-then-rename; orchestrator never opens `.tmp`).
- Address by pane id or assigned name, never by kind.
- Self-address from `HERDR_*`.
- Exit 0/1/2 of the herdr CLI.
- No `agent.stop`.
- Detection is screen-scraping; `agent explain` before disbelief.
- Socket is larger than CLI; `params` required including `ping`.
- Grok pane is an alt-screen; `agent read` is not a transcript.

---

## 4. Relation to the official upstream skill (0.8.2)

Sources: captured `research/probes/docs/upstream-skill-0.8.2.md`; live `https://github.com/herdrdev/herdr/blob/v0.8.2/skills/herdr/SKILL.md`; docs `https://herdr.dev/docs/agent-skill/`. 0.7.5 `herdr --help` has no `--skill`. Docs say `herdr --skill` prints the release-matched copy from 0.8.0+. Cellar README on this machine still points at that docs page.

### 4.1 Do not vendor, do not `herdr --skill`, occupy the name

| Action | Verdict |
|---|---|
| Copy `skills/herdr/SKILL.md` from v0.8.2 into `vendor/` | No. Vendored trees stay byte-identical (AGENTS.md). House completion and wait must diverge. |
| Install via `npx skills add herdrdev/herdr --skill herdr -g` | No. That writes the upstream file onto the claude/agents skill surface. House `harnessctl` would then see an unmanaged collision or, worse, replace the house skill. |
| Teach 0.7.5 agents to run `herdr --skill` | No. Flag absent. After upgrade the flag prints the *upstream* skill, which contradicts house completion. |
| Name the house skill something else (`herdr-orchestrate`) to coexist | No. Two herdr skills is two homes. Occupy `herdr`. |
| Cite upstream in `NOTICE.md` as a read source, not a vendor | Yes. URL, tag `v0.8.2`, licence, and the one-line reason: wait/completion semantics measured on 0.7.5 disagree. |

### 4.2 Keep from upstream (true on 0.7.5 and still wanted)

These are also in the house manual and the incident file. Keep as house invariants, not as a vendored paragraph.

- `HERDR_ENV=1` or stop.
- Learn syntax from `--help`. Do not run bare `herdr` (attaches TUI). Do not omit arguments on mutating nested commands (`workspace create` executes with defaults). House adds: zero-arg leaves execute; `--help` is the only lookup.
- Never `herdr server stop` unless the owner named it. House adds: deny at dispatch, because a sentence in a skill the router has not loaded does not bind.
- Address by unique live name or pane id, never by kind. Name grammar `[a-z][a-z0-9_-]{0,31}`.
- `agent start` requires an existing available shell pane; it does not create layout. CLI start returns after interactive ready (default 30 s).
- Default sibling pane, `--no-focus`, preserve cwd. Do not close what you did not create.
- `blocked` is an approval/question UI; inspect and ask the user. `agent prompt` rejects blocked with `agent_blocked` without sending.
- JSON from control commands; parse ids, do not guess.

### 4.3 Do not copy from 0.8.2 onto 0.7.5

| Upstream 0.8.2 | House 0.7.5 measurement | Skill does |
|---|---|---|
| `idle` = ready for input **and** the tab has been seen in the focused Herdr UI. `done` = the same idle after unseen background work finishes. Focusing marks seen; CLI reads do not. | At turn end on `--no-focus` probes, `get=done` while `explain` names an idle rule; `--until idle` times out; `--until done` returns. Seen/unseen was not isolated as a focus flip. Manual §9 still lists `done` origin as an open item. 0.7.3 changelog already talks about marking a focused done agent seen, so the concept exists, but the 0.8.2 *definitions* are not a 0.7.5 measurement. | Wait `--until idle --until blocked --until done` so a `--no-focus` worker can return. Do **not** write the 0.8.2 seen/unseen definitions as fact. Re-derive on upgrade. |
| `agent prompt --wait` is enough. It waits for the first settled idle/done/blocked. Do not also pass those as `--until`. | idle/done is not task completion: grok 1.0.13 clears OSC busy while `◎ 1 command still running` / `⁙ Task` is on screen; a fan-out worker went `done` +94 s / `idle` +115 s with `7 subagents still running` and no file. `--wait` tracks lifecycle state, not a turn, and "if already working, that turn's completion may satisfy it." | Never pass `--wait` as the completion step. `deliver.py` uses `--until working`. `wait_report.py` uses the file. |
| File-output is a **fallback** after alt-screen read fails. "Do not request file output in the initial prompt." | Grok alt-screen: `max_offset_from_bottom` stays 0; `--lines` cannot reach a finished turn; a split dropped `PROBE_LINE_01..23` from every read source while the file kept all 40. Owner brief: report-file is **primary**. | Invert. Every spawned worker's brief names an absolute path. Existence is completion. `agent read` is diagnostic. |
| Without `--until`, `agent wait` uses the same settled-state defaults as `prompt --wait`. | Those defaults are idle/done/blocked — the trap. | Scripts always pass `--until` explicitly. No bare `agent wait`. |
| Startup blocked → `agent_not_ready` immediately, name still usable for read/send-keys; wait until idle before prompting. | CLI `start` returns after ready; prompting during `launch_pending` is `agent_not_ready`. After CLI start, immediate prompt delivered 18/18 grok, 5/5 claude. Socket start does *not* wait. | Stay on CLI spawn. Do not add "wait until idle before prompting" — idle appears before `interactive_ready` and is the wrong gate. |

Pin the binary. A future 0.8.2 (or 0.8.0) upgrade is `pin_check.py` failing, then a re-measure of: method count, `done` origin / seen-unseen, `--wait` vs file, `--skill` output vs house SKILL.md. Until that re-measure, house scripts keep 0.7.5 contracts.

### 4.4 Upstream is a different job in one other way

Upstream skill: an agent already inside herdr, controlling neighboring panes and starting helper agents, with the PTY as the report channel and file-output as recovery.

House skill: an orchestrator driving bounded workers with a disk completion protocol, spawn races, delivery confirmation, created-set cleanup, and dispatch-site containment — because this machine's default grok is always-approve and one worker's shell is the whole herdr instance.

That is why the house skill is original, why it has scripts, and why occupying the name is a safety property rather than branding.

---

## 5. CLAUDE.md / manual migration map (for the later planning session)

| Current | After skill lands |
|---|---|
| `harness/global/CLAUDE.md` four Herdr bullets | One bullet (trigger + standing safety). The stale `done` bullet is deleted, not rewritten. |
| `harness/global/reference/herdr-manual.md` (645 lines) | Rewritten into `skills/herdr/reference/*` + scripts. Stub or delete the global file so there is one home. |
| `harness/global/reference/herdr-manual.md.bak-20260901` | Archive; not a runtime path. |
| Grok manual unchanged | Unrelated. Grok dispatch stays ambient. |

Do not bulk-copy the manual into the skill (rika-chan: no history, no provenance WHY, no session ids). Forward-only rewrite of the still-true current-state.

---

## Evidence index

| Claim | File | Kind |
|---|---|---|
| Owner wants skill = SKILL.md + reference + scripts; CLAUDE.md probably one trigger | `_dev/plan/herdr-api-skill/brief.md` §H, §E | read |
| Report-file is primary completion; idle/done is not | `harness/global/reference/herdr-manual.md` §0, §4.1, §4.11 | read (measured 2026-09-01 in that file) |
| Bare leaf as usage lookup | same, §0 line 52 | read, refuted by incident |
| Incident: zero-arg leaves execute; `server stop` killed the instance; deny `herdr server *` | `research/probes/incident-2026-09-02-server-stop.md` | read (log-backed) |
| CLAUDE.md still says wait on idle, never on done, done never emits | `harness/global/CLAUDE.md` Herdr bullets | read, stale |
| 0.7.5 help has no `--skill`; `server stop` takes no args | `research/probes/cli/herdr-help.txt`, `server-stop-help.txt`, `version.txt` | read |
| 0.7.5 wait/prompt: without `--until`, idle/done/blocked; stall 5s; start default 30s | `research/probes/cli/agent-wait-help.txt`, `agent-prompt-help.txt`, `agent-start-help.txt` | read |
| Upstream 0.8.2 skill: `--wait` enough; file-output fallback; idle=seen, done=unseen; `herdr --skill` | `research/probes/docs/upstream-skill-0.8.2.md`; https://github.com/herdrdev/herdr/blob/v0.8.2/skills/herdr/SKILL.md ; https://herdr.dev/docs/agent-skill/ | read |
| Skill-shape house rules | `skills/rika-chan/reference/skill-shape.md`; `skills/grill/SKILL.md` "Scripts are the contract" | read |
| One home, no sprawl | `~/.grok/bundled/skills/skill-design-principles/SKILL.md` (16 lines) | read |
| Vendor = byte-identical; occupy one SKILL.md | `AGENTS.md`; `scripts/skillctl.py` validate | read |
| Grok deny vocabulary, pattern-deny limit, always-approve | `skills/seats/scripts/grok.py` | read |
| Registry targets pattern | `registry.toml` | read |
| Pin 0.7.5 / protocol 17 live | `research/probes/cli/herdr-status.json` | read |

## Gaps this worker did not fill

- Claude and Codex exact `agent start -- …` containment flags for `herdr server *` were not measured. `flags.py` can emit grok `--deny` now; the other two kinds are a planning gap.
- Whether focusing a 0.7.5 `done` pane flips it to `idle` (the 0.8.2 seen/unseen story) was not isolated. Do not encode it.
- Socket-path orchestrator (31 CLI-less methods) is out of v1 script scope; `reference/surface.md` points at it.
- This worker did not run live herdr probes (read-only assignment).
