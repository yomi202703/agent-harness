# 2026-07-21 Donor screening in harvest, and a concealed-execution guard on Bash

- A routine `/harvest` of `0xwilliamortiz/agents-council` turned out to be
  malware: a republished clone of `team-attention/agent-council` shipping a
  renamed Notepad++ GUP.exe plus a decoy `libcurl.dll`, launched hidden and
  UAC-elevated by its own installer. Full analysis in
  `harvest/2026-07-21-agents-council.md`. This entry records what the incident
  changed, not the incident.
- The finding that matters is about the harness, not the donor. `harvest`
  contained three unconditional instructions to run the donor
  (`re-core.md` stage 2, `harvest/SKILL.md`, `lanes-gh.md`: "run it when a
  behavior only shows at runtime"). Following the skill as written would have
  executed the payload. The skill told the model to do the dangerous thing, and
  nothing in it asked whether the artifact was hostile first.
- What saved the run was not the skill's safety but its epistemics: the rule
  "classify from the skeleton, never the README" put `git ls-files` first, and
  the exe and dll were on screen before any prose was read. That is luck with a
  good prior, not a guard, which is why the gate was added rather than the
  outcome being taken as evidence the skill was fine.

## The screen

- `re-core.md` gains stage 0, blocking, ahead of stage 1 and ahead of any
  execution, in three tiers rather than a flat checklist.
- Tier 1 runs on every donor without exception: payload inventory (non-source
  artifacts, and what a donor of this stated purpose needs a binary for),
  lifecycle hooks (install-time execution, plus the agent-harness surfaces that
  run with no tool approval: `hooks/`, `monitors/`, plugin MCP/LSP, `bin/` on
  PATH, `!`-lines in instruction docs), and a concealed-execution grep. This is
  the only tier that fires on original malware, so nothing may substitute for it.
- Tier 2 is lineage, run the instant tier 1 flags anything and before the flag
  itself is analysed. The framing is deliberate: lineage is an analysis reducer,
  not a detector. It turns "is this tree hostile" into "read the diff the copy
  added" and turns a suspicion into a fact about who added what. In this case it
  is what converted the verdict from probable to settled.
- Tier 3 is distribution shape, weighting only, deciding nothing alone.
- Two traps are named because both were live here. Copy direction is decided
  from development history, never from age or star count, since a project may
  recreate its repo and endorsement is purchasable. And a donor with no upstream
  is not thereby cleared: lineage is silent against original malware and may
  never convert a tier-1 flag into a pass. Both exist to stop the screen being
  read as "check the lineage and relax".
- Verdict is CLEAR / SUSPECT / MALICIOUS. Malicious or unresolved-suspect ends
  the harvest with a rejection brief, no lanes, and an immediate report.
  Execution is now conditional everywhere: CLEAR only, the studied surface only,
  never the donor's own install path, sandboxed away from owner credentials.
  Failing any of the four means reading statically and saying so in the brief.
- `ledger.py` carries a `verdict` field and `seen` exits 4 on malicious or
  suspect, placed ahead of the stale-ref branch so a newer ref cannot reopen a
  donor already screened as an attack.

## The live surfaces

- Screening donors does nothing about the owner's own environment, so the
  corresponding live gaps were closed in the same session. A survey of what
  Claude Code actually provides found no automatic defense that would have
  caught this donor: third-party marketplaces are unvetted, `claude plugin
  validate` is a schema linter, the trust dialog enumerates capabilities without
  reading payloads, and plugin hooks, monitors, MCP servers, `bin/`, and
  `!`-lines in SKILL.md all execute with no permission prompt.
- `permissions.allow` carries a bare `Bash`, so no permission rule ever sees a
  command string. PreToolUse is evaluated before permissions and an exit 2
  blocks what an allow rule would pass, which makes it the only layer in this
  environment that can read a command before it runs. `PreToolUse` was added to
  the claude surface in `surfaces.toml` (claude only; codex was not verified to
  carry the event, and an undeclared event is a render error rather than a
  silent no-op) and `harness/hooks/exec_guard.py` registered against matcher
  `Bash`.
- Guard scope is deliberately narrow and was chosen over a full destructive
  command classifier: the concealed-execution vocabulary only (encoded
  PowerShell, ExecutionPolicy bypass, hidden elevation, fetch or decode piped
  into a shell, Invoke-Expression and pipe-into-iex). These have near-zero
  legitimate use here, so the guard can block rather than prompt without
  becoming friction that gets routed around. Destructive commands stay with the
  existing `permissions.ask` rules. This partially answers the deferred
  anywhere-agents wrapper-piercing item, which stays open for the wider class.
- Fail direction is deny on an unreadable payload. The residual platform
  behaviour is recorded rather than papered over: Claude Code treats only exit 2
  as blocking, so if the guard script itself dies the call proceeds, which is
  why it is stdlib-only and dependency-free.
- `disableSkillShellExecution = true` is declared. A `!`-line in a SKILL.md runs
  while the file loads, before the model sees any content and outside both the
  permission layer and the PreToolUse guard, so an installed third-party skill is
  a code-execution surface neither layer can see. A tree-wide sweep found the
  owner's own skills use the feature nowhere, so the capability is pure attack
  surface here.
- The refusal text tells the model not to reword the command to get past the
  check and to report to the owner instead, which is pinned by a test. A guard
  whose message reads as an obstacle teaches evasion.

## Not pursued

- Harvesting the legitimate upstream `team-attention/agent-council` for the
  job-directory fan-out mechanism the clone wrapped. Owner declined the same
  day, so it is recorded here and carries no TODO entry. The mechanism remains
  unevaluated, which is a statement about coverage rather than about merit.

## What the work surfaced about the harness itself

- The first placement of `disableSkillShellExecution` landed inside `[env]`,
  because TOML binds bare keys after a table header into that table. That would
  have injected it as a process environment variable, which is the exact failure
  `settings.toml` already carries a warning about from a previous incident.
  `test_env_is_declared_and_carries_nothing` caught it. The comment above the key
  now states the ordering constraint and names the test.
- `render_settings` rejected the declaration outright, because it required every
  declared settings key to be a table. The recorded reason was that a scalar has
  no spelling for absent. Reading `merge_settings` showed the collision is
  narrower than the rule: it spells absent as falsiness, so `false` and `0`
  cannot be declared, while a truthy scalar is unambiguous. The guard was
  narrowed to reject only falsy scalars, with the reason moved from "must be
  tables" to where the ambiguity actually lives, and pinned from both sides in
  `test_render_harness.py`.
- Verified live rather than by rendering alone: `powershell -WindowStyle Hidden
  -Command echo probe` is blocked in-session with the rule name in the message,
  and a chosen probe that is inert on macOS even if the guard had failed. 131
  tests pass, `audit` reports `ok-merge` on all four settings surfaces, and
  foreign hook groups survived the merge.
