# harness runtime

節: canonical と runtime / skill の設置と退役 / harness が宣言できない設定 / probe と plugin / scratchpad は保存先ではない / permission classifier  <!-- detect-ok: table of contents echoes a forward topic name -->

Open this when a pass touches the harness itself: skill installation, hook surfaces, the generated Codex render, or anything under `~/.claude` and `~/.agents`. It holds what the runtime does that the tree does not show.

## canonical と runtime
`agent-harness` is the canonical source for the Claude and Codex harnesses. A runtime skill directory is a symlink into the canonical package, so it is never the place to edit. Resolve with `readlink -f <skill dir>` or `git config --global core.hooksPath` before hunting for canonical: a skill's real location is `~/harness/agent-harness/skills/<name>`, and the primitives (`blind_sweep.py`, `evidence_state.py`, `observation_dag.py`, `class_closure.py`) sit two levels above it in `scripts/`. No `scripts/` under `~/.claude/skills/<name>/` is a property of the symlink, not evidence the primitives are absent. Worktree copies such as `.treehouse/` and `.no-mistakes/` answer a search first and lead away.

A skill's `_dev/` is gitignored protected on-disk state: clearing it leaves nothing in `git status`. Its `bugs/` and `narrative/` are tracked.

When a runtime path is a symlink to a repository root, that repository is itself a live skill. Editing its SKILL.md changes behaviour at once, and every directory in it reads as part of the skill's runtime directory. Step 0's realpath resolution is what lands on the real thing.

Point at a reference doc from global with the home-relative form `~/harness/agent-harness/harness/global/reference/<file>`, never the repo-relative one. "Beside this file" resolves differently per surface -- Claude reads `harness/global/`, Codex reads `harness/generated/` -- and the repo-relative form was chosen for that, but it answers the wrong question: a global file is read with whatever working directory the session has, which is usually another repository. Measured 2026-10-01, the one such pointer that existed resolved from neither `~/Projects` nor `~/Projects/TDF`. `scripts/check_doc_pointers.py` now refuses a relative one (d-ah-20261001-215356).

Editing `harness/global/CLAUDE.md` leaves `harness/generated/AGENTS.md` stale, because the render embeds the global file verbatim into a tracked generated file. `harnessctl audit` reads that symlink as an ok-link and never compares content, so it stays silent. The `render-guard` hook surfaces it at the write; `python3 scripts/render_harness.py --check` is the same check by hand, and `render_harness.py` is the fix.

Symlinking a whole config directory routes an app's runtime state into the repository, and a snapshot then dies reading a live socket. An app that writes state takes a real directory with only its config files symlinked; a pure-config app can take the directory link.

## skill の設置と退役  <!-- detect-ok: forward topic name, not a retirement record -->
Before creating or reviving a skill, grep `docs/decisions/` by name (and `units/` where the repo took unit form). In unit form, appending to the frozen prose ledger is refused: a reversal is a new unit carrying a `supersedes` relation. The forms are in `~/harness/agent-harness/harness/global/reference/doc-governance-detail.md`.

Register in `registry.toml` as `[skills.<name>]` and let `skillctl.py install` place the link. A hand-made `ln -s` is the thing the registry exists to prevent.

Angle brackets in a skill's `description` frontmatter stop the validator, and `->` is refused for the same reason: write `→`. Body and reference `<url>` are out of scope. One command settles it, `python3 scripts/skillctl.py validate --all`, which sweeps every registered skill and names the offender. Run it the moment a new SKILL.md is written, and again when doubting one already installed, since a violation can sit in a committed file and hold a suite red. Repair without killing the search term: `from:HANDLE` keeps what `from:<handle>` was for.

Renaming or retiring a skill orphans keys in `.claude/settings.local.json`'s `skillOverrides`, and whatever restriction the owner placed silently lifts. That file is gitignored, so take a copy before touching it. Retirement does this more often than renaming does. A key is an orphan when all three are absent: `skills/<name>`, `registry.toml`'s `[skills.<name>]`, and `~/.claude/skills/<name>`. `permissions.allow` rots the same way when a repository moves and an absolute path stays behind.

Removing a skill from the registry needs no manual deletion: the managed-set ledger at `~/.local/state/agent-harness/managed/surfaces.json` retires the symlinks whose fingerprint still matches at the next install. A version-0 group manifest carrying no status counts as committed during interrupted recovery.

Hunting residual references to a removed skill takes `rg --hidden`; plain `rg` skips a tracked `.ivy/`.

Runtime hook drift is re-placed from canonical with `harnessctl.py install --replace`, then confirmed with `audit` and `doctor` in that order. Read the diff before replacing: the ordinary case is a runtime holding an old absolute-path render plus `__pycache__` against a canonical tilde-portable form, and the transaction backup remains.

The other collision is device-identity mismatch, where `--replace` is the wrong tool because it forks device identity. Managed state installed with `--machine mac-main` and then re-rendered by a bare `install` gets `--device <hostname>`, and the telemetry command differs by that value alone. The fix is `--machine mac-main install`. On seeing a collision, check whether rendered and installed differ only in the device value before reaching for anything.

## harness が宣言できない設定
`harness/config/settings.toml` rejects `permissions`, `theme`, `model`, `effortLevel`, `skillOverrides` and `enabledPlugins` as forbidden keys: the Claude UI rewrites them at runtime, so a harness declaration fights every install. Permission invariants therefore live in the runtime's own `~/.claude/settings.local.json`, which the harness does not manage, and that is the only route. Note how far the layer reaches: `permissions.deny` closes Read, Glob and Write, and leaves a raw `Bash(cat secret)` open.

## probe と plugin
`missing_local_command_paths` checks existence only where a token carries `$HOME` or ends in `.py`, `.sh` or `.ps1`. An extension-less external script burned in as an absolute path becomes a hook nobody reports when it vanishes, which is why `hooks.toml`'s `external_script` keeps its `$HOME` form.

Plugin install is a snapshot copy under `~/.claude/plugins/cache/<mkt>/<plug>/<version>/`. Fixing the source does not reach an installed copy and there is no link mode. Symlinks are materialized at install, so relative ones survive. A marketplace source may be a relative subdirectory such as `./plugins/<name>`.

This repository is a set of independent skills with no root Python or Node manifest. Dead-code detectors supply candidates only; HTTP handlers, parser callbacks and unittest lifecycle methods are framework reachability and are kept.

## scratchpad は保存先ではない
`/private/tmp/claude-501/<repo>/<session>/scratchpad/` empties on resume and on compact re-entry inside the same session. Lane inputs and any generator left there die together.

Lane inputs survive elsewhere: run state's catalog node holds them verbatim, so they can be re-materialized, and a re-issued lane is told its files were confirmed present at dispatch (a researcher returns BLOCKED on an absent file rather than inventing one, which is the behaviour to rely on).

A generator for something shipped belongs in the repository, tracked. Without that, the wipe leaves an artifact with no way to reproduce it. Reconstruction from the transcript comes mixed with the failed edits the transcript also recorded, so equivalence has to be proven by a full cell-and-line diff against the shipped artifact before anyone writes that it was restored.

## permission classifier
Auto mode stops `git push origin --delete <branch>` and `skillctl.py validate --all` at times. Surface the first with the merged-confirmation sha attached. Return the second as a one-line request for the owner to run it. Neither is retried, and neither is routed around by shell.
