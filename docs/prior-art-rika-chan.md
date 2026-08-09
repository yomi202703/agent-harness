# Prior art — rika-chan

Salvaged from rika-chan-adk when that repo was retired (d-ah-20260809-001). It was
written there and says "this repo" throughout, meaning rika-chan-adk: the sections on
`herdr_backend.py` and on confinement describe a runner that no longer exists, and are
kept because the survey of *other people's* work is what has value. The one piece of
that runner still standing here is `harness/hooks/scope_guard.py`.

A survey, not a governance doc. `rika-chan` has no upstream — it was written from
scratch — but each of its functions could have one, and this records what was found
when that was actually checked.

_Surveyed 2026-08-09. Star counts and last-push dates are from `gh repo view` on that
date, re-derived independently of the search that surfaced each repo._

## How this was gathered, and how far it can be trusted

Ten single-question searches, each run as a separate `grok` CLI process with write and
shell tools removed, so no lane could see another's result. Five asked X (`x_keyword_search`
/ `x_semantic_search` / `x_user_search` / `x_thread_fetch` — grok CLI reaches these
natively); five asked GitHub. The axes were split so that the same claim would be reached,
if at all, by two routes that could not talk to each other.

Every repository named below was re-verified with `gh repo view`. Across more than thirty
checks the star counts matched the search's report exactly; two last-push dates did not
(`trailofbits/claude-code-config`, `kenryu42/cc-safety-net`), so dates here are the `gh`
ones.

**What this does not establish.** The searching agent read READMEs; only two sources were
opened as primary text here (`github/gh-aw`'s workflow file and
`kornysietsma/claude-code-permissions-hook`'s README). Every "stronger than" and "weaker
than" below is a README-level judgement about a claim, not a reading of an implementation.
And a search returning nothing is absence of evidence: X shows only what someone chose to
post, and GitHub search matches only what a README says about itself.

## blind-sweep — the shape exists, the invariants do not

| repo | ★ | last push | what overlaps |
|---|---|---|---|
| `metauto-ai/agent-as-a-judge` | 806 | — | a tool-using judge agent separate from the implementer |
| `danpeg/bug-hunt` | 144 | 2026-03-05 | Hunter / Skeptic / Referee in isolated contexts, unable to see each other's reasoning |
| `eforge-build/eforge` | 69 | 2026-07-13 | blind reviewer run without builder context |
| `wan-huiyan/agent-review-panel` | 30 | 2026-08-05 | 4–6 blind reviewers → debate → separate judge |
| `liatrio-labs/claude-code-gauntlet` | 12 | 2026-08-08 | nonce+SHA verification receipts; a blind challenge drops unverifiable claims |
| `MSizzle/audit-swarm` | 0 | 2026-07-14 | refute-by-default skeptics, reproduction in a worktree, a cross-run ledger |
| `Safkatul-Islam/proofgate` | 0 | 2026-07-21 | base/PR/patched tribunal; the model reasons, the harness decides |
| `openai/codex-plugin-cc` | official | — | Codex as an independent reviewer; a Stop hook forbids finishing while issues stand |

The X lane and the GitHub lane, which never saw each other's output, independently
reported the same five things as not found:

1. machine-enforced conservation of every occurrence into exactly one class,
2. a coverage check that every catalog entry was assessed by some lane,
3. an unassigned or failed file hard-blocking synthesis,
4. a zero-check query executed by the controller rather than believed from the agent,
5. a snapshot guard that voids the verdict if the target moved mid-run.

Two blind lanes agreeing on a negative is the strongest form this survey can produce. It
is still a negative.

**What is genuinely ahead of us.** `audit-swarm` calibrates recall by seeding known bugs
and checking whether the lanes find them. That measures the thing this repo cannot
currently distinguish: a lane that is blind from a lane that is merely quiet.

## The three cleanup passes — 3b and 3c are long solved; 3a is not

Static upstream, all actively maintained: `webpro-nl/knip` (11 915, 2026-08-06),
`peripheryapp/periphery` (6 183, Swift), `jendrikseipp/vulture` (4 754, Python),
`fallow-rs/fallow` (4 285, TS/JS with optional runtime evidence for deletion safety),
`lycheeverse/lychee` (3 820, stale links). `nadeesha/ts-prune` (2 069) and `line/tsr`
(1 286) are archived and both point at knip.

As an agent rather than a linter:

- **`github/gh-aw`** (4 891) ships `.github/workflows/dead-code-remover.md`, read here as
  primary text: a daily scheduled agentic workflow that runs Go `deadcode`, safety-checks
  each candidate, removes at most five unreachable functions plus their exclusive tests,
  verifies with build/vet/fmt/test, and opens a PR — or does nothing. It declares
  `max-tool-denials: 3` and an explicit `tools:` block, so it confines its own agent too.
- **`Kappaemme-git/codex-code-rot-cleaner`** (21) classifies SAFE / REVIEW / KEEP, proves
  each deletion in a disposable copy, and requires consent per candidate.

**3a (ripple-check) had no hit on either route.** Following every dependent of a renamed
or re-contracted symbol to the new contract is, on this evidence, the one cleanup pass
with no competitor.

## Confinement — this repo is behind, and specifically behind

Segment-by-segment shell allowlisting, added here on 2026-08-09, already existed three
times over:

| repo | ★ | last push | how it splits |
|---|---|---|---|
| `sugiyama34/cc_harness` | 19 | 2026-04-23 | splits compound commands and validates each segment; bats tests fail if `settings.json` and the allowlist drift apart |
| `liberzon/claude-hooks` | 17 | 2026-03-21 | normalizes env prefixes, redirections, heredocs, nested subshells before matching |
| `insidewhy/lord-kali` | 12 | 2026-03-08 | **parses with tree-sitter-bash** — a real AST, not an operator split — plus worktree-aware path denial |

`lord-kali` is strictly ahead of `hooks/scope_guard.py` on this point: our splitter works
on separator strings, so quoting and command substitution can hide a segment from it.

OS-level enforcement, which no hook can match, is a crowded and much larger field:
`anthropic-experimental/sandbox-runtime` (4 893, first-party, Seatbelt/bubblewrap/WFP),
`nolabs-ai/nono` (3 555, per-command child sandboxes and a credential proxy),
`trailofbits/claude-code-config` (2 058), `eugene1g/agent-safehouse` (1 948, deny-first
seatbelt profiles), `kenryu42/cc-safety-net` (1 475, fail-closed across many agent CLIs),
`nikvdp/cco` (423). `kornysietsma/claude-code-permissions-hook` (38) is TOML allow/deny
with regex, path-traversal excludes, and an audit log.

**What was not found on either route**, and is therefore what remains ours: tier 1 — a
launcher that starts a researcher holding literally no write tool — and the per-agent
outbox, exactly one writable directory per concurrent agent and nowhere else.

## Driving a CLI harness as the backend — convergent, and others got there first

`Yeachan-Heo/oh-my-claudecode` (38 442), `smtg-ai/claude-squad` (8 258),
`Dicklesworthstone/claude_code_agent_farm` (882), `Enderfga/claw-orchestrator` (543),
`Dicklesworthstone/ntm` (417), `mixpeek/amux` (335), `epilande/ccmux` (118). Three are
worth reading before this repo's `herdr_backend.py` is extended:

- **`mariovallereyes/the-bridge`** (69, 2026-05-21) — task JSON into an inbox, keystroke
  injection into a persistent tmux worker, result JSON out of an outbox. The outbox pattern
  arrived at here on 2026-08-09 is this, published earlier.
- **`Vinix24/vnx-orchestration`** (55, 2026-08-08) — drives `claude`/`codex`/`gemini` as
  subprocesses and never imports a provider SDK; the interactive subscription lane is the
  default and headless `claude -p` is blocked unless opted into. The same billing argument,
  made explicitly.
- **`sipyourdrink-ltd/bernstein`** (811, 2026-08-08) — "scheduling is plain Python, no LLM
  in the coordination loop", which is this repo's "main is the only controller" under
  another name, plus signed lineage and offline verification.

`awslabs/cli-agent-orchestrator` (1 013) is the same idea with a vendor behind it.

Nothing here is novel to us. What no repo was found to combine is the whole shape at once:
one fresh pane per conversation group, results by file *because* a renderer wraps and
corrupts scraped JSON, automatic teardown, and pre/post worktree fingerprints.

## Documentation governance — every part exists separately

- **`agent-sh/agnix`** (375, 2026-08-08) — a linter, LSP, and Action with hundreds of rules
  over `CLAUDE.md`, `AGENTS.md`, `SKILL.md`, hooks, and MCP config, with autofix. The
  mechanical half of the `claude-md` and `skill-shape` passes is asked for by prompt here
  and machine-checked there.
- **`me2resh/agent-decision-record`** (42, 2026-08-07) — decision records with a JSON
  Schema and a validator that blocks every PR.
- **`fiberplane/drift`** (129, 2026-06-22) — binds docs to AST symbols; `drift check` exits
  non-zero when the bound code moved.
- **`zhu-kai/whodecided`** (22, 2026-07-16) — distills agent session transcripts into an
  append-only ledger with human ratification, and a merge gate that stops unreviewed
  decisions becoming precedent.
- **`cortex-tms/cortex-tms`** (181) and **`nantobv/pituitary`** (21) — governance-doc
  scaffolding and whole-corpus contradiction/staleness detection.
- `npryce/adr-tools` (5 607, last pushed 2020) and `thomvaill/log4brains` (1 525, 2024)
  remain the classic ADR tooling.

Not found on either route: a fixed role taxonomy with exclusive membership, where a doc is
exactly one of TODO / STATUS / decisions / archive and rationale appearing in TODO is a
violation.

## What this survey argues for

1. Read `insidewhy/lord-kali`. `scope_guard.py` splits on separator strings; tree-sitter-bash
   is the same job done properly, and the gap between them is a real hole, not a style
   preference.
2. Run `agent-sh/agnix` against the canonical rika-chan skill files and see how much of the
   `skill-shape` pass it subsumes.
3. Borrow `MSizzle/audit-swarm`'s seeded-bug calibration. It answers the open question of
   whether a lane that reports nothing was blind or merely silent — which no run so far can
   distinguish.
4. Read `the-bridge` and `vnx-orchestration` before extending `herdr_backend.py`. Both
   solved the result channel first.
