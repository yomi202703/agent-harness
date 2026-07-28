# SECTION 6: MIGRATING THE AGENT PERSONA LAYER (~/.claude and agent-harness)

Audience: Claude Code agent on Windows 11, driving the Ubuntu LTS guest `agent-fleet` (user `agent`) over SSH. MacBook-only steps are marked; the Windows executor cannot run them without an owner or Mac-side agent.

Prerequisites (sections 01-05 verification blocks must pass):

- Guest reachable: `ssh agent@GUEST_TS` (use the MagicDNS name from section 04 discovery; prefer full `*.ts.net`).
- Guest has `git` >= 2.40, `rsync` >= 3.2, `python3`, `claude` authenticated (section 03 full `/login`), Herdr server up.
- Section 04 has transferred (or is about to transfer) `$HOME/harness/agent-harness` and `$HOME/Projects/recall` and `$HOME/Projects/ai-wiki-skill`. This section owns the persona wiring those trees make useful.
- Canonical guest values (from `00-README.md`): user `agent`, home `/home/agent`, layout `$HOME/harness/`, `$HOME/Projects/`, `$HOME/git-bare/`, `$HOME/migration/manifests/`.

Shell tags:

- `bash (MacBook)` - runs only on the Mac
- `bash (guest)` - runs as `agent` on the guest
- `OWNER ACTION` - human required; executor stops and waits

Numbering starts at 6.0 so this section merges into the larger plan.

---

# 6.0 Measured state (2026-07-28) - read before acting

Do not re-measure to "improve" these facts unless a STOP CONDITION forces it. Re-run the inventory commands in 6.4 if days have passed and dirt may have grown.

## What ~/.claude actually is

- Size: 3.1 GB total. Of that, `projects/` is 2.9 GB (session transcripts). Regenerable or machine-local noise fills most of the rest.
- It is a git repository: `origin` = `https://github.com/yomi202703/claude-skills.git`, branch `main`, measured `ahead 62` of `origin/main`.
- `.gitignore` is allow-list: ignore `/*`, then un-ignore only `.gitignore`, `.gitattributes`, `README.md`, `setup.sh`, `setup.ps1`, `CLAUDE.md`, `skills/`, `agents/`, `commands/`, `output-styles/`. Comment in `.gitignore`: `settings.json` is deliberate machine config and is not tracked.
- Tracked top-level entries: `.gitattributes`, `.gitignore`, `agents`, `CLAUDE.md`, `README.md`, `setup.ps1`, `setup.sh`, `skills`.

## The critical structural fact sections 01-05 never stated

Almost every skill and agent under `~/.claude` is an absolute-path symlink into `~/harness/agent-harness`. Measured working tree:

| Path under `~/.claude` | Target (absolute, macOS) |
| --- | --- |
| `CLAUDE.md` | `~/harness/agent-harness/harness/global/CLAUDE.md` |
| `agent-quota.py` | `.../harness/quota/agent-quota.py` |
| `governor.py` | `.../harness/quota/governor.py` |
| `statusline.py` | `.../harness/quota/statusline.py` |
| `skills/<name>` (24 of 26 entries) | `.../agent-harness/skills/<name>` or `.../packages/personal-ops-skill/skills/<name>` |
| `agents/*.md` (all 8) | `.../harness/agents/claude/*.md` |

Real (non-symlink) entries under `skills/`: `_dev/` (16K), `no-mistakes/` (SKILL.md only), `WINDOWS.md`. `commands/` and `output-styles/` do not exist on disk.

Consequence: moving or cloning `claude-skills` without a correct `agent-harness` checkout and relative (or recreated) symlinks yields a persona that looks present and is empty. Section 04 already rsyncs `agent-harness` as a working tree; this section makes that tree the skill library and rewires the guest.

## agent-harness measured git state

- Path: `~/harness/agent-harness`
- Remote: `https://github.com/yomi202703/agent-harness.git`
- Branch: `search-methods`, measured `ahead 69, behind 44` of `origin/search-methods` (section 04 text said 59 ahead; re-measure on execution day with `git rev-list --left-right --count origin/search-methods...HEAD`)
- Uncommitted dirt exists (docs, design, one script). Gitignored and therefore not pushed: every `skills/*/_dev/` (search-methods alone ~1.5G datasets), `skills/*/local_defaults.json`, `skills/*/reference/.leak-denylist`.
- Size on disk: ~1.7G (skills ~1.6G of which ~1.5G is `search-methods/_dev`).

## PII / personal paths (existence check 2026-07-28)

| Path | Exists? | Notes |
| --- | --- | --- |
| `~/.claude/skills/onsen/` | No | Listed in `.gitignore` as personal; skill is gone. Nothing to move. |
| `~/.claude/skills/ivy/` | No | Old skill tree deleted from working tree (still in git history as `D`). |
| `agent-harness/skills/work-report/local_defaults.json` | Yes (4K) | Real name and company. Gitignored. Reached via skill symlink. |
| `agent-harness/skills/rika-chan/reference/.leak-denylist` | No | Only `.example` exists. setup.sh can recreate a blank denylist. |
| `agent-harness/skills/xlsx-router/_dev/corpus-private/` | Yes (~3.5M) | Real client spreadsheets. Gitignored. |
| `~/.claude/settings.local.json` | Yes (939 B) | Deny-list for secrets reads. Must survive intact. |

## Uncommitted claude-skills dirt (shape)

- `T CLAUDE.md` and several `T agents/*.md`: typechange from regular file to symlink.
- Hundreds of `D skills/...`: old in-repo skill trees removed from the working tree.
- `?? skills/<name>`: new symlink entries (and a few real dirs) not yet staged.
- `D agents/catchup.md`, `D agents/zeitgeist.md`: intentional removals.
- `?? agents/fixer.md`, `researcher.md`, `reviewer.md`: new agent symlinks.

Pushing without fixing absolute symlink targets bakes macOS paths into git history. Do 6.2 before any clone on the guest.

---

# 6.1 Transfer strategy for ~/.claude

## Decision

Do not copy the 3.1 GB tree. Reconstruct a thin persona layer on the guest (~20-40 MB if including optional runtime state; under ~5 MB if only git-tracked plus settings and hooks). The skill bodies ride with `agent-harness` (section 04 rsync, ~1.7G, already budgeted).

## What is worth moving

| Payload | Approx size | Route | Why |
| --- | --- | --- | --- |
| `claude-skills` git history + allow-listed tree (after 6.2 commit) | ~30 MB `.git` + tiny worktree | `git push` then `git clone` on guest, or rsync of `~/.claude/.git` + checkout | Source of truth for allow-listed config, setup scripts, relative symlink farm once fixed |
| `~/harness/agent-harness` full working tree | ~1.7G | Section 04 rsync (already planned) | Real skill library, global CLAUDE.md, hooks, quota scripts, gitignored `_dev` and PII locals |
| `settings.local.json` | 1K | Private rsync sidecar (6.4) | Safety deny-list; untracked |
| `hooks/herdr-agent-state.sh` | 4K | Private rsync sidecar, or reinstall via Herdr | SessionStart integration; untracked; file header says Herdr overwrites it |
| `themes/` (`shiny.json` etc.) | 12K | Private rsync sidecar | `theme: custom:shiny` needs these files |
| `skills/no-mistakes/SKILL.md` | 20K | Private rsync or commit if owner wants it tracked | Real dir, not a harness symlink |
| `scar-dict/` | 616K | Optional private rsync | teardown scar accumulation; not regenerable from git |
| `veins-lib/`, `graft-lib/` | 12M + 36K | Optional private rsync | Skill runtime state; regenerable by re-running skills, but loses curation |

## What is not worth moving (discard on guest; keep on Mac as fallback)

| Payload | Approx size | Why discard |
| --- | --- | --- |
| `projects/` | 2.9G | Per-directory session transcripts with macOS paths. New sessions start on guest paths. |
| `file-history/` | 170M | Local edit undo history bound to Mac paths. |
| `history.jsonl` | 4.4M | Global prompt history; machine-local. |
| `telemetry/`, `cache/`, `paste-cache/`, `shell-snapshots/`, `session-env/`, `sessions/`, `backups/`, `tasks/`, `image-cache/`, `stats-cache.json` | small | Regenerable or useless on another OS. |
| `plugins/` | 11M | Reinstall from marketplaces (6.6). Copying freezes stale versions and wrong paths. |
| `~/.claude.json` project map (101 entries) | 198K file | All keys are macOS absolute paths. Start fresh (6.7). |
| Tabby hooks / Tabby package | n/a | Owner abandoned Tabby for WezTerm. Dead. |
| `chrome-devtools-axi` / `lavish-axi` SessionStart | n/a | Section 03 deliberately does not install them. |

## Size that actually crosses for this section

- Mandatory persona wire-up (clone + settings + hooks + themes + settings.local + symlink recreation): roughly 1-5 MB over the wire if `agent-harness` already arrived via section 04.
- Optional runtime state (`scar-dict` + `veins-lib` + `graft-lib`): ~13 MB.
- If section 04 has not yet moved `agent-harness`, that ~1.7G is a section 04 cost, not a surprise 3.1G persona cost. Do not re-rsync `projects/`.

## Justification

The allow-list was designed so that `claude-skills` never holds sessions or credentials. A bulk rsync of `~/.claude` would fight that design, copy 2.9G of dead transcripts, and still leave absolute symlinks broken. Thin git clone + harness tree + rebuilt settings matches how the machine is already structured.

---

# 6.2 BEFORE anything else: claude-skills unpushed commits and dirty tree

All of 6.2 is `bash (MacBook)`. The Windows executor cannot do this. Mark the whole subsection OWNER ACTION if no Mac-side agent is available.

## 6.2.1 Policy

- Prefer commit of the intentional symlink-farm migration on `main`, then `git push origin main`.
- Do not `git push --force`.
- Do not commit absolute `~/...` symlink targets.
- Do not add gitignored PII (`local_defaults.json`, `corpus-private/`, denylist, `*-private/`).
- Do not stage `settings.json` or `settings.local.json`.

## 6.2.2 Rewrite absolute symlinks to relative targets

Relative targets work on Mac and Linux when both layouts are:

- `$HOME/.claude/`
- `$HOME/harness/agent-harness/`

Computed relative paths (same on both OS):

| Link path | Relative target |
| --- | --- |
| `~/.claude/CLAUDE.md` | `../harness/agent-harness/harness/global/CLAUDE.md` |
| `~/.claude/agent-quota.py` | `../harness/agent-harness/harness/quota/agent-quota.py` |
| `~/.claude/governor.py` | `../harness/agent-harness/harness/quota/governor.py` |
| `~/.claude/statusline.py` | `../harness/agent-harness/harness/quota/statusline.py` |
| `~/.claude/skills/<name>` | `../../harness/agent-harness/skills/<name>` |
| `~/.claude/skills/self-harness` | `../../harness/agent-harness/packages/personal-ops-skill/skills/self-harness` |
| `~/.claude/skills/self-model` | `../../harness/agent-harness/packages/personal-ops-skill/skills/self-model` |
| `~/.claude/agents/<name>.md` | `../../harness/agent-harness/harness/agents/claude/<name>.md` |

### Why relative symlink, not something else

- Git stores a symlink as the target string. An absolute macOS path is wrong the moment the guest checks out.
- A relative symlink with a fixed `$HOME`-relative layout is portable and needs no post-clone rewrite if both trees land under the same home.
- `setup.sh` today does not create these links (it only sets hooksPath, noreply identity, and denylist template). Extending setup is optional insurance; relative links in the repo are the primary fix.
- Copying the global CLAUDE.md content back into `~/.claude/CLAUDE.md` as a regular file would fork the source of truth and fight the agent-harness design. Reject that.

```bash
# SHELL: bash (MacBook)
set -euo pipefail
CLAUDE_HOME="$HOME/.claude"
HARNESS="$HOME/harness/agent-harness"
test -d "$HARNESS/harness/global" || { echo "STOP: agent-harness missing at $HARNESS"; exit 1; }
cd "$CLAUDE_HOME"

# Top-level links
ln -sfn ../harness/agent-harness/harness/global/CLAUDE.md CLAUDE.md
ln -sfn ../harness/agent-harness/harness/quota/agent-quota.py agent-quota.py
ln -sfn ../harness/agent-harness/harness/quota/governor.py governor.py
ln -sfn ../harness/agent-harness/harness/quota/statusline.py statusline.py

# Skills that live under agent-harness/skills/
for name in ai-wiki chatgpt-web git-init grill grill-plan hallmark history-rewrite \
            leak-check logic matlab-editor orchestrate pdf-to-md recall right-research \
            rika-chan search-methods teardown veins windows-share work-report \
            xlsx-router yolo; do
  test -e "$HARNESS/skills/$name" || { echo "WARN missing harness skill: $name"; continue; }
  ln -sfn "../../harness/agent-harness/skills/$name" "skills/$name"
done

# Skills under packages/personal-ops-skill
ln -sfn ../../harness/agent-harness/packages/personal-ops-skill/skills/self-harness skills/self-harness
ln -sfn ../../harness/agent-harness/packages/personal-ops-skill/skills/self-model skills/self-model

# Agents
for name in fixer implementer pdf-to-md researcher reviewer teardown work-report xlsx-router; do
  test -f "$HARNESS/harness/agents/claude/${name}.md" || { echo "WARN missing agent: $name"; continue; }
  ln -sfn "../../harness/agent-harness/harness/agents/claude/${name}.md" "agents/${name}.md"
done

# Prove every link resolves on the Mac
python3 - <<'PY'
import os, sys
root = os.path.expanduser("~/.claude")
bad = []
for dirpath, dirnames, filenames in os.walk(root):
    # skip heavy / irrelevant trees
    base = os.path.relpath(dirpath, root)
    if base.split(os.sep)[0] in {"projects", "file-history", "plugins", ".git", "telemetry", "session-env", "sessions", "veins-lib", "cache", "paste-cache", "shell-snapshots", "backups", "tasks"}:
        dirnames.clear()
        continue
    for name in dirnames + filenames:
        p = os.path.join(dirpath, name)
        if os.path.islink(p) and not os.path.exists(p):
            bad.append((p, os.readlink(p)))
if bad:
    print("BROKEN LINKS:")
    for p, t in bad:
        print(f"  {p} -> {t}")
    sys.exit(1)
print("ALL_PERSONA_SYMLINKS_RESOLVE")
# show CLAUDE.md target string stored for git
print("CLAUDE.md ->", os.readlink(os.path.join(root, "CLAUDE.md")))
PY
```

- VERIFY: prints `ALL_PERSONA_SYMLINKS_RESOLVE` and `CLAUDE.md -> ../harness/agent-harness/harness/global/CLAUDE.md` (relative, no `/Users/`).
- STOP CONDITION: any broken link. Fix harness path or skill name before commit.

## 6.2.3 Stage and commit the migration snapshot

```bash
# SHELL: bash (MacBook)
cd "$HOME/.claude"
git status -sb

# Stage allow-listed paths only. Do NOT git add -A (would fight ignore rules less carefully).
git add -A .gitignore CLAUDE.md agents skills setup.sh setup.ps1 README.md .gitattributes

# Sanity: no absolute Mac paths about to be committed as symlink targets
git diff --cached --name-only -z | while IFS= read -r -d '' f; do
  if [ -L "$f" ]; then
    t=$(readlink "$f")
    case "$t" in
      /Users/*|/home/*)
        echo "STOP absolute symlink staged: $f -> $t"
        exit 1
        ;;
    esac
  fi
done

# Sanity: no PII filenames staged
git diff --cached --name-only | grep -E 'local_defaults|leak-denylist$|corpus-private|-private/' \
  && { echo "STOP PII path staged"; exit 1; } || true

git commit -m "migration: relative symlink farm into agent-harness; drop retired skill copies

- CLAUDE.md and agents/skills point at \$HOME/harness/agent-harness via relative links
- remove absolute ~ targets that would break on Linux
- keep settings.json untracked (machine config)"
```

If `git commit` fails on GPG signing:

- OWNER ACTION: owner signs, or use `git commit --no-gpg-sign` only if that is already normal for this repo.

If there is nothing left to commit after staging (unlikely given measured dirt): continue; the 62 unpushed commits may already include most of the history.

## 6.2.4 Push and insurance bundle

```bash
# SHELL: bash (MacBook)
cd "$HOME/.claude"
git push origin main

# Insurance even if push succeeds
mkdir -p "$HOME/migration/manifests/bundles"
git bundle create "$HOME/migration/manifests/bundles/claude-skills-all.bundle" --all
git bundle verify "$HOME/migration/manifests/bundles/claude-skills-all.bundle"
git status -sb
git rev-list --count origin/main..HEAD
```

- VERIFY: `git status -sb` shows `main` not ahead (or only new local commits after push failure); bundle verifies; `rev-list` count is `0` after successful push.
- STOP CONDITION: push rejected non-fast-forward. Do not force. Create `migration/claude-skills-mac-$(date +%Y%m%d)` from HEAD, push that branch, and on the guest clone and check out that branch tip.
- STOP CONDITION: auth failure. OWNER ACTION: `gh auth login` or fix credentials on the Mac, then re-push.

## 6.2.5 What if the owner skips 6.2

If cutover proceeds with absolute symlinks still in the working tree:

- Guest checkout of `claude-skills` has `CLAUDE.md` -> `~/...` which does not exist.
- Every skill and agent link is dead.
- Claude Code starts with no global instructions and no skill library.

Mitigation if that already happened: run 6.3.3 (recreate links on the guest) without relying on git's stored targets. Still fix and push on the Mac later so the public repo is not permanently wrong.

---

# 6.3 agent-harness: reconcile, place, symlink

Section 04 already rsyncs `~/harness/agent-harness` and builds a safety branch / bundle. This subsection is the persona-facing reconciliation and the guest link farm. Do not invent a second bulk transport.

## 6.3.1 Reconciliation on the Mac (before or as part of section 04 preflight)

```bash
# SHELL: bash (MacBook)
cd "$HOME/harness/agent-harness"
git status -sb
git branch --show-current   # expect: search-methods
git rev-list --left-right --count origin/search-methods...HEAD
# prints: <behind>\t<ahead>   measured 2026-07-28: 44 behind, 69 ahead

# 1) Commit local dirt so it is not only in the worktree
if [ -n "$(git status --porcelain)" ]; then
  git add -A
  git commit -m "wip: pre-migration snapshot $(date +%Y-%m-%d)" || true
fi

# 2) Local-only safety tip (never force-push diverged search-methods)
git branch "migration/search-methods-mac-$(date +%Y%m%d)" HEAD
SAFETY=$(git branch --list 'migration/search-methods-mac-*' | tail -1 | tr -d ' *')
git push -u origin "$SAFETY"

# 3) Full insurance bundle (section 04 also does this; re-running is fine)
mkdir -p "$HOME/migration/manifests/bundles"
git bundle create "$HOME/migration/manifests/bundles/agent-harness-all.bundle" --all
git bundle verify "$HOME/migration/manifests/bundles/agent-harness-all.bundle"

# 4) Optional attempt to push the live branch (may reject)
git push origin search-methods || echo "EXPECTED_POSSIBLE_REJECT diverged; safety branch + rsync + bundle are authoritative"
```

Diverged history options (pick one; do not mix casually):

| Option | When | Effect |
| --- | --- | --- |
| A. Live on rsync tip | Default for cutover | Guest worktree is the Mac tip including unpushed commits and gitignored files. GitHub remote stays diverged until a later human merge. |
| B. Merge origin into Mac then push | Owner has time and wants one branch | `git fetch origin` then `git merge origin/search-methods` (or rebase if owner prefers). Resolve conflicts. Push. Guest then can clone fresh. |
| C. Guest checks out safety branch from GitHub | Rsync failed but push of safety branch worked | `git clone` + `git checkout migration/search-methods-mac-...` then still rsync gitignored `_dev` and PII locals separately. |

Recommended for cutover day: Option A (rsync is source of truth on the guest). Schedule Option B as post-cutover OWNER ACTION so GitHub is not permanently forked.

## 6.3.2 What if the owner does not reconcile before cutover

Plain consequences:

- Guest still gets a usable tree if section 04 rsync completed, including the 69 local commits and all gitignored `_dev` / PII files that lived only on the Mac disk.
- `git pull` on the guest against `origin/search-methods` will conflict or rewind unique work. Do not pull until Option B is done.
- If neither rsync nor safety-branch push nor bundle ran, the guest only has whatever is on GitHub: missing ~69 commits, missing dirty files, missing every `skills/*/_dev` (including 1.5G search-methods datasets), missing `local_defaults.json` and `corpus-private/`. That is silent skill-history and PII loss.

STOP CONDITION: cutover day with no rsync of agent-harness and no safety branch on origin and no bundle. Stop persona migration; return to section 04.

## 6.3.3 Place agent-harness on the guest (if section 04 already did, verify only)

```bash
# SHELL: bash (guest)
test -d "$HOME/harness/agent-harness/.git"
git -C "$HOME/harness/agent-harness" rev-parse --short HEAD
git -C "$HOME/harness/agent-harness" status -sb
test -f "$HOME/harness/agent-harness/harness/global/CLAUDE.md"
test -f "$HOME/harness/agent-harness/harness/hooks/exec_guard.py"
test -f "$HOME/harness/agent-harness/harness/quota/statusline.py"
# gitignored PII / _dev should have arrived via rsync, not clone
test -f "$HOME/harness/agent-harness/skills/work-report/local_defaults.json" \
  && echo "PII local_defaults PRESENT" \
  || echo "WARN local_defaults missing - re-rsync agent-harness from Mac"
test -d "$HOME/harness/agent-harness/skills/xlsx-router/_dev/corpus-private" \
  && echo "corpus-private PRESENT" \
  || echo "WARN corpus-private missing"
```

If the tree is missing, run the section 04 agent-harness rsync from the Mac (do not re-implement a different path here).

## 6.3.4 Install or refresh ~/.claude on the guest (thin layer)

Prefer clone of the pushed repo, then link recreation (idempotent).

```bash
# SHELL: bash (guest)
set -euo pipefail

# If a partial ~/.claude exists from Claude Code first login (credentials only), keep credentials.
if [ -d "$HOME/.claude/.git" ]; then
  git -C "$HOME/.claude" remote -v
  git -C "$HOME/.claude" fetch origin
  git -C "$HOME/.claude" checkout main
  git -C "$HOME/.claude" pull --ff-only origin main || {
    echo "STOP: cannot ff-only pull claude-skills; inspect and fix before overwriting"
    exit 1
  }
else
  # Preserve credentials if section 03 already logged in
  if [ -f "$HOME/.claude/.credentials.json" ]; then
    mv "$HOME/.claude/.credentials.json" /tmp/claude-credentials.json.preserve
  fi
  # Move any existing dir aside (Claude may have created projects/ etc.)
  if [ -e "$HOME/.claude" ]; then
    mv "$HOME/.claude" "$HOME/.claude.bak-$(date +%Y%m%dT%H%M%S)"
  fi
  git clone https://github.com/yomi202703/claude-skills.git "$HOME/.claude"
  if [ -f /tmp/claude-credentials.json.preserve ]; then
    mv /tmp/claude-credentials.json.preserve "$HOME/.claude/.credentials.json"
    chmod 600 "$HOME/.claude/.credentials.json"
  fi
fi

cd "$HOME/.claude"
sh setup.sh
```

If GitHub clone cannot see the Mac tip (push never happened), use the bundle from manifests:

```bash
# SHELL: bash (guest)
# After section 04 copied migration/manifests
BUNDLE="$HOME/migration/manifests/bundles/claude-skills-all.bundle"
test -f "$BUNDLE"
mkdir -p "$HOME/.claude"
git -C "$HOME/.claude" init
git -C "$HOME/.claude" bundle verify "$BUNDLE"
git -C "$HOME/.claude" pull "$BUNDLE" main
# then setup.sh and 6.3.5
```

## 6.3.5 Recreate the four top-level links and the full skill/agent farm on the guest

Run even after a good clone. Absolute targets from any bad commit are rewritten; relative targets are reinforced.

```bash
# SHELL: bash (guest)
set -euo pipefail
CLAUDE_HOME="$HOME/.claude"
HARNESS="$HOME/harness/agent-harness"
test -f "$HARNESS/harness/global/CLAUDE.md"
cd "$CLAUDE_HOME"

ln -sfn ../harness/agent-harness/harness/global/CLAUDE.md CLAUDE.md
ln -sfn ../harness/agent-harness/harness/quota/agent-quota.py agent-quota.py
ln -sfn ../harness/agent-harness/harness/quota/governor.py governor.py
ln -sfn ../harness/agent-harness/harness/quota/statusline.py statusline.py

mkdir -p skills agents
for name in ai-wiki chatgpt-web git-init grill grill-plan hallmark history-rewrite \
            leak-check logic matlab-editor orchestrate pdf-to-md recall right-research \
            rika-chan search-methods teardown veins windows-share work-report \
            xlsx-router yolo; do
  ln -sfn "../../harness/agent-harness/skills/$name" "skills/$name"
done
ln -sfn ../../harness/agent-harness/packages/personal-ops-skill/skills/self-harness skills/self-harness
ln -sfn ../../harness/agent-harness/packages/personal-ops-skill/skills/self-model skills/self-model

for name in fixer implementer pdf-to-md researcher reviewer teardown work-report xlsx-router; do
  ln -sfn "../../harness/agent-harness/harness/agents/claude/${name}.md" "agents/${name}.md"
done

# Resolve check
test -f "$CLAUDE_HOME/CLAUDE.md"
test -f "$(readlink -f "$CLAUDE_HOME/CLAUDE.md")"
head -n 3 "$CLAUDE_HOME/CLAUDE.md"
test -f "$CLAUDE_HOME/skills/grill/SKILL.md"
test -f "$CLAUDE_HOME/agents/reviewer.md"
python3 -c "import os; print(os.readlink(os.path.expanduser('~/.claude/CLAUDE.md')))"
# expect: ../harness/agent-harness/harness/global/CLAUDE.md
```

- VERIFY: `head` shows global working preferences text; skill and agent paths exist; readlink is relative.
- STOP CONDITION: `CLAUDE.md` missing or empty after follow. agent-harness path wrong; fix 6.3.3.

---

# 6.4 Untracked and gitignored payload (the silent-loss layer)

## 6.4.1 Inventory command on the Mac

Run this and keep the output under `$HOME/migration/manifests/`. It lists untracked and ignored paths under `~/.claude` and under `agent-harness` skill PII locations that a pure `git push` of claude-skills will never save.

```bash
# SHELL: bash (MacBook)
set -euo pipefail
MANIFEST_DIR="$HOME/migration/manifests"
mkdir -p "$MANIFEST_DIR"
STAMP=$(date +%Y%m%dT%H%M%S)
OUT="$MANIFEST_DIR/persona-private-inventory-$STAMP.txt"

{
  echo "# persona private inventory $STAMP"
  echo "## ~/.claude untracked (git status)"
  git -C "$HOME/.claude" status --porcelain=v1 | sed -n 's/^?? //p'
  echo
  echo "## ~/.claude ignored paths that are NOT regenerable caches"
  # git check-ignore -v on candidates; classify by hand from the list below
  cd "$HOME/.claude"
  # Explicit candidates (do not rely on walking 2.9G projects/)
  for p in \
    settings.json settings.local.json \
    hooks hooks/herdr-agent-state.sh \
    statusline.py agent-quota.py governor.py \
    themes scar-dict veins-lib graft-lib harvest-lib \
    plugins \
    skills/no-mistakes skills/_dev skills/WINDOWS.md \
    history.jsonl \
    DESIGN-OPINIONS.md
  do
    if [ -e "$p" ]; then
      du -sh "$p" 2>/dev/null | awk -v p="$p" '{print $1"\t"p}'
      git check-ignore -v "$p" 2>/dev/null || echo "tracked-or-other $p"
    else
      echo "MISSING $p"
    fi
  done
  echo
  echo "## agent-harness gitignored skill payload (real bodies of symlink farm)"
  for p in \
    "$HOME/harness/agent-harness/skills/work-report/local_defaults.json" \
    "$HOME/harness/agent-harness/skills/rika-chan/reference/.leak-denylist" \
    "$HOME/harness/agent-harness/skills/xlsx-router/_dev/corpus-private" \
    "$HOME/harness/agent-harness/skills/xlsx-router/_dev/hook_check.sh" \
    "$HOME/Projects/ai-wiki-skill/_dev/hook_check.sh"
  do
    if [ -e "$p" ]; then du -sh "$p"; else echo "MISSING $p"; fi
  done
  echo
  echo "## all skills/*/_dev sizes under agent-harness"
  du -sh "$HOME/harness/agent-harness/skills/"*/_dev 2>/dev/null | sort -hr
  echo
  echo "## onsen / ivy skill under ~/.claude (expect MISSING)"
  for p in skills/onsen skills/ivy; do
    if [ -e "$HOME/.claude/$p" ]; then du -sh "$HOME/.claude/$p"; else echo "MISSING $p"; fi
  done
} | tee "$OUT"

echo "WROTE $OUT"
```

- VERIFY: file non-empty; `local_defaults.json` and `corpus-private` not MISSING unless owner deleted them; `onsen` MISSING is expected.
- STOP CONDITION: inventory failed because `~/.claude` is not a git repo. Repair before cutover.

## 6.4.2 Routing decision table

| Category | Example paths | Route | Rationale |
| --- | --- | --- | --- |
| Public allow-listed persona git | skills/agents symlinks after 6.2, setup.sh, README | GitHub `claude-skills` push + clone | Designed public surface; no PII if ignore rules hold |
| agent-harness tracked source | skills/*/SKILL.md, harness/global, hooks/exec_guard.py | GitHub when reconciled; always rsync worktree for cutover | Section 04 Class A style working tree |
| Skill PII and private corpora | `local_defaults.json`, `corpus-private/`, any `*-private/`, `.leak-denylist` if present | Private only: rides agent-harness rsync over Tailscale; never `git push` to GitHub | Same confidentiality rule as section 04 Class B (no GitHub). Bare repo optional for ongoing sync; one-shot rsync is enough for cutover |
| Skill `_dev/` history | `skills/*/_dev` especially search-methods ~1.5G | Private rsync via agent-harness tree | Gitignored; not PII by definition but contains research datasets and scaffolding that push will not save |
| Machine settings safety | `settings.local.json` | Private rsync sidecar into `~/.claude/` | Deny-list must survive; not for GitHub |
| Machine settings hooks map | `settings.json` | Do not copy; rebuild in 6.5 | Absolute paths and dead Tabby/axi hooks |
| Herdr hook script | `hooks/herdr-agent-state.sh` | Private rsync, or reinstall with Herdr | Untracked; Herdr may overwrite |
| Themes | `themes/shiny*.json` | Private rsync | Required for `custom:shiny` |
| scar-dict | `~/.claude/scar-dict` | Optional private rsync | Unique teardown memory; small |
| veins-lib / graft-lib | those dirs | Optional private rsync | Runtime state; re-run skills to rebuild |
| Session / telemetry / plugins / projects | `projects/`, `file-history/`, `plugins/`, etc. | Discard on guest | Regenerable or Mac-path-bound |
| onsen, ivy under ~/.claude | - | Nothing to move (missing) | Confirmed absent 2026-07-28 |
| Dead Tabby integration | `tabby-claude-hook`, tabby packages | Discard | Owner moved to WezTerm |

Private route for this section means: Tailscale SSH/rsync host-to-guest only, never GitHub, mode `600`/`700` on the guest for PII files. That matches section 04's transport for personal data. Creating `~/git-bare/claude-persona-private.git` is optional post-cutover if the owner wants ongoing Mac-guest commits of PII skill state; it is not required for day-one.

## 6.4.3 Exact rsync commands

Discover `GUEST_USER` and `GUEST_TS` as in section 04 (`agent` and MagicDNS name). Prefer Homebrew rsync 3.x on the Mac.

### A) Private sidecar for ~/.claude non-git essentials (mandatory)

```bash
# SHELL: bash (MacBook)
set -euo pipefail
# GUEST_USER=agent
# GUEST_TS=...   # full MagicDNS if short names break SSH
RSYNC=$(command -v rsync)
if [ -x /opt/homebrew/bin/rsync ]; then RSYNC=/opt/homebrew/bin/rsync; fi
STAMP=$(date +%Y%m%dT%H%M%S)
LOGDIR="$HOME/migration/manifests"
REMOTE="${GUEST_USER}@${GUEST_TS}"

ssh -o BatchMode=yes "$REMOTE" 'mkdir -p "$HOME/.claude/hooks" "$HOME/.claude/themes" "$HOME/migration/persona-sidecar"'

# File list rsync: only the mandatory untracked machine bits
"$RSYNC" -aHSv --partial --partial-dir=.rsync-partial \
  --exclude '.DS_Store' --exclude '._*' \
  "$HOME/.claude/settings.local.json" \
  "$REMOTE:.claude/settings.local.json"

"$RSYNC" -aHSv --partial --partial-dir=.rsync-partial \
  --exclude '.DS_Store' \
  "$HOME/.claude/hooks/" \
  "$REMOTE:.claude/hooks/"

"$RSYNC" -aHSv --partial --partial-dir=.rsync-partial \
  --exclude '.DS_Store' \
  "$HOME/.claude/themes/" \
  "$REMOTE:.claude/themes/"

# no-mistakes skill body if still a real directory
if [ -d "$HOME/.claude/skills/no-mistakes" ] && [ ! -L "$HOME/.claude/skills/no-mistakes" ]; then
  "$RSYNC" -aHSv --partial --partial-dir=.rsync-partial \
    "$HOME/.claude/skills/no-mistakes/" \
    "$REMOTE:.claude/skills/no-mistakes/"
fi

# Optional: scar-dict + skill runtime state
"$RSYNC" -aHSv --partial --partial-dir=.rsync-partial \
  --exclude '.DS_Store' \
  "$HOME/.claude/scar-dict/" \
  "$REMOTE:.claude/scar-dict/"

"$RSYNC" -aHSv --partial --partial-dir=.rsync-partial \
  --exclude '.DS_Store' \
  "$HOME/.claude/veins-lib/" \
  "$REMOTE:.claude/veins-lib/" 2>/dev/null || true

"$RSYNC" -aHSv --partial --partial-dir=.rsync-partial \
  --exclude '.DS_Store' \
  "$HOME/.claude/graft-lib/" \
  "$REMOTE:.claude/graft-lib/" 2>/dev/null || true

# Explicitly DO NOT rsync these
# projects/ file-history/ plugins/ telemetry/ cache/ paste-cache/
# shell-snapshots/ session-env/ sessions/ backups/ history.jsonl settings.json
```

### B) agent-harness private payload

If section 04 already rsynced the full tree with `-aHS`, gitignored PII and `_dev` are already on the guest. If the guest was populated by `git clone` only, re-run the section 04 agent-harness rsync, or the narrow include below:

```bash
# SHELL: bash (MacBook)
# Only if full harness rsync was skipped and guest has a clone without gitignored files
"$RSYNC" -aHSv --partial --partial-dir=.rsync-partial \
  --exclude '.DS_Store' --exclude '._*' \
  --include 'skills/' \
  --include 'skills/*/' \
  --include 'skills/*/local_defaults.json' \
  --include 'skills/*/_dev/***' \
  --include 'skills/*/reference/' \
  --include 'skills/*/reference/.leak-denylist' \
  --include 'skills/*/reference/.leak-denylist.*' \
  --exclude 'skills/*/*' \
  --exclude '*' \
  "$HOME/harness/agent-harness/" \
  "${GUEST_USER}@${GUEST_TS}:harness/agent-harness/"
```

Prefer the full section 04 rsync over this narrow include. The include form is a recovery tool.

### C) Permissions on the guest after PII lands

```bash
# SHELL: bash (guest)
chmod 700 "$HOME/harness/agent-harness/skills/xlsx-router/_dev/corpus-private" 2>/dev/null || true
chmod 600 "$HOME/harness/agent-harness/skills/work-report/local_defaults.json" 2>/dev/null || true
chmod 600 "$HOME/.claude/settings.local.json"
chmod 700 "$HOME/.claude/hooks" 2>/dev/null || true
```

- VERIFY: `ssh ... 'test -f ~/.claude/settings.local.json && test -f ~/.claude/hooks/herdr-agent-state.sh && test -f ~/.claude/themes/shiny.json && echo OK'`
- STOP CONDITION: rsync auth failure. Fix Tailscale/SSH; resume same command.

---

# 6.5 Rebuild settings.json on the guest (do not copy verbatim)

## 6.5.1 Hook decision table

| Hook | Current command (Mac) | Decision | Justification |
| --- | --- | --- | --- |
| PreToolUse `Bash` | `python3 ~/harness/agent-harness/harness/hooks/exec_guard.py` | Re-point | Hard-coded macOS path. Guest: `$HOME/harness/agent-harness/harness/hooks/exec_guard.py`. Keep; it is the concealed-execution guard while `permissions.allow` includes bare `Bash`. |
| PostToolUse `Edit\|Write` | `$HOME/.claude/skills/xlsx-router/_dev/hook_check.sh` | Re-point (same `$HOME` form) | Path form is portable. Requires `_dev` present via harness rsync (gitignored). Keep. |
| PostToolUse `Edit\|Write` | `$HOME/Projects/ai-wiki-skill/_dev/hook_check.sh` | Re-point | Section 04 rsyncs `ai-wiki-skill` into `~/Projects/`. Keep if that tree exists on guest; otherwise delete until the project is present. |
| Notification `permission_prompt` | `tabby-claude-hook attention` | Delete | Owner abandoned Tabby for WezTerm. Dead tooling. |
| Stop | `tabby-claude-hook attention` | Delete | Same. |
| UserPromptSubmit | `tabby-claude-hook clear` | Delete | Same. |
| SessionStart | `chrome-devtools-axi` | Delete | Direct conflict with section 03 deliberate omission (no Chrome/axi on guest). Do not install axi to satisfy a leftover hook. |
| SessionStart | `lavish-axi` | Delete | Same conflict with section 03. One-artifact history; not fleet-critical. |
| SessionStart `*` | `bash '~/.claude/hooks/herdr-agent-state.sh' session` | Re-point | Herdr integration is required (section 03 installs Herdr). Use `$HOME/.claude/hooks/herdr-agent-state.sh`. Prefer Herdr reinstall of the integration if a vendor command exists; otherwise rsynced script. |
| statusLine | `python3 "$HOME/.claude/statusline.py"` | Keep form; ensure symlink | Portable `$HOME` form. Requires 6.3.5 symlink to harness quota statusline. |

## 6.5.2 Non-hook fields

Keep (same values as Mac):

- `model`: `opus[1m]`
- `effortLevel`: `high`
- `theme`: `custom:shiny` (needs themes rsync)
- `voice` / `voiceEnabled`: enabled, mode `hold` (guest may lack a mic; harmless if unused)
- `disableSkillShellExecution`: `true`
- `autoMemoryEnabled`: `false`
- `skillOverrides` map (all entries)
- `enabledPlugins` / `extraKnownMarketplaces` (plugins reinstalled in 6.6)
- `permissions.allow` with `Bash` and `PowerShell(*)` - keep Bash; PowerShell is unused on Linux but harmless
- `permissions.ask` destructive patterns - keep; rewrite any `~` path to `/home/agent` if present (Mac settings has `~` in ask rules)

Rewrite in ask rules:

- `Bash(rm -rf ~)` and `Bash(rm -rf ~/)` become `Bash(rm -rf /home/agent)` and `Bash(rm -rf /home/agent/)`.

Copy `settings.local.json` as-is from the sidecar (deny-list unchanged). Do not merge it into `settings.json`.

## 6.5.3 Finished settings.json for the guest

Write this file with the exact content below (adjust only if plugin marketplace names change after 6.6).

```bash
# SHELL: bash (guest)
cat > "$HOME/.claude/settings.json" <<'EOF'
{
  "permissions": {
    "allow": [
      "Bash",
      "PowerShell(*)"
    ],
    "ask": [
      "Bash(rm -rf /)",
      "Bash(rm -fr /)",
      "Bash(rm -rf ~)",
      "Bash(rm -rf ~/)",
      "Bash(rm -fr ~)",
      "Bash(rm -rf $HOME)",
      "Bash(rm -fr $HOME)",
      "Bash(rm -rf /home/agent)",
      "Bash(rm -rf /home/agent/)",
      "Bash(rm -rf .)",
      "Bash(rm -fr .)",
      "Bash(rm -rf ..)",
      "Bash(rm -rf .git*)",
      "Bash(rm -fr .git*)",
      "Bash(rm -rf *_data*)",
      "Bash(rm -fr *_data*)"
    ]
  },
  "model": "opus[1m]",
  "skillOverrides": {
    "ai-wiki": "name-only",
    "chatgpt-web": "name-only",
    "claude-api": "off",
    "consolidate-memory": "off",
    "deep-research": "off",
    "docx": "off",
    "fewer-permission-prompts": "off",
    "init": "off",
    "keybindings-help": "off",
    "pdf": "off",
    "pdf-to-md": "name-only",
    "pptx": "off",
    "recall": "name-only",
    "redeploy": "off",
    "review": "off",
    "schedule": "off",
    "security-review": "off",
    "setup-cowork": "off",
    "simplify": "off",
    "skill-creator": "off",
    "update-config": "off",
    "update-customer": "off",
    "work-report": "name-only",
    "xlsx": "off",
    "xlsx-router": "name-only"
  },
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "$HOME/.claude/skills/xlsx-router/_dev/hook_check.sh"
          },
          {
            "type": "command",
            "command": "$HOME/Projects/ai-wiki-skill/_dev/hook_check.sh"
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "AGENT_HARNESS_HOOK=exec-guard python3 $HOME/harness/agent-harness/harness/hooks/exec_guard.py",
            "timeout": 5
          }
        ]
      }
    ],
    "SessionStart": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "bash \"$HOME/.claude/hooks/herdr-agent-state.sh\" session",
            "timeout": 10
          }
        ]
      }
    ]
  },
  "disableSkillShellExecution": true,
  "statusLine": {
    "type": "command",
    "command": "python3 \"$HOME/.claude/statusline.py\""
  },
  "enabledPlugins": {
    "anthropic-skills": false,
    "pyright-lsp@claude-plugins-official": true,
    "superpowers@superpowers-dev": true
  },
  "extraKnownMarketplaces": {
    "superpowers-dev": {
      "source": {
        "source": "github",
        "repo": "obra/superpowers"
      }
    }
  },
  "spinnerTipsEnabled": false,
  "effortLevel": "high",
  "awaySummaryEnabled": false,
  "voice": {
    "enabled": true,
    "mode": "hold"
  },
  "autoMemoryEnabled": false,
  "showThinkingSummaries": false,
  "skipDangerousModePermissionPrompt": true,
  "skipWorkflowUsageWarning": true,
  "theme": "custom:shiny",
  "showTurnDuration": false,
  "skipAutoPermissionPrompt": true,
  "voiceEnabled": true
}
EOF
python3 -m json.tool "$HOME/.claude/settings.json" >/dev/null && echo SETTINGS_JSON_OK
```

If `ai-wiki-skill` was not transferred, remove that one PostToolUse entry so SessionStart does not accumulate errors. Check:

```bash
# SHELL: bash (guest)
test -x "$HOME/Projects/ai-wiki-skill/_dev/hook_check.sh" \
  || test -f "$HOME/Projects/ai-wiki-skill/_dev/hook_check.sh" \
  || echo "REMOVE ai-wiki PostToolUse entry from settings.json"
chmod +x "$HOME/.claude/skills/xlsx-router/_dev/hook_check.sh" 2>/dev/null || true
chmod +x "$HOME/Projects/ai-wiki-skill/_dev/hook_check.sh" 2>/dev/null || true
chmod +x "$HOME/.claude/hooks/herdr-agent-state.sh"
```

Confirm `settings.local.json` deny-list survived:

```bash
# SHELL: bash (guest)
python3 - <<'PY'
import json, os
p = json.load(open(os.path.expanduser('~/.claude/settings.local.json')))
deny = p['permissions']['deny']
need = ['Read(**/.env)', 'Read(**/.ssh/**)', 'Read(**/*secrets*/**)']
missing = [x for x in need if x not in deny]
assert not missing, missing
print('DENY_LIST_OK', len(deny), 'rules')
PY
```

---

# 6.6 Plugins and marketplaces

## Decision

Do not rsync `~/.claude/plugins/` (11 MB). Reinstall from marketplaces on the guest so paths and git checkouts are Linux-native.

## Commands

```bash
# SHELL: bash (guest)
# Ensure claude is on PATH (section 03 install)
command -v claude
claude --version

# Official marketplace is normally auto-registered on first run; if missing:
claude plugin marketplace list
# If claude-plugins-official is absent, first interactive `claude` start usually registers it.
# Superpowers marketplace (matches settings extraKnownMarketplaces):
claude plugin marketplace add obra/superpowers
# If the CLI wants owner/repo or URL form and the above fails, try:
#   claude plugin marketplace add https://github.com/obra/superpowers
claude plugin marketplace update

claude plugin install superpowers@superpowers-dev
claude plugin install pyright-lsp@claude-plugins-official

claude plugin list
```

`anthropic-skills` stays disabled in settings (`"anthropic-skills": false`); do not install it.

## What is lost either way

| Approach | Lost | Gained |
| --- | --- | --- |
| Reinstall (chosen) | Any plugin-local data under `plugins/data/*` (eval caches, inline state); exact frozen marketplace commit that was on the Mac until update is pulled | Clean Linux checkouts; known marketplace provenance; updates work |
| Copy plugins/ | Marketplace git remotes may still work, but absolute paths inside caches and `installed_plugins.json` can break; you still need `enabledPlugins` in settings | Bit-identical skill files for a day; then drift |

There is no PII in the measured plugins tree that warrants a private route.

---

# 6.7 ~/.claude.json (machine-local state)

## Decision: start fresh

Do not copy Mac `~/.claude.json` and rewrite 101 project paths.

Justification:

- Every `projects` key is a macOS absolute path (`~/...`). Trust flags, allowed tools, and per-project MCP overrides do not apply to `/home/agent/Projects/...` without a rewrite map that will go stale.
- The file also holds onboarding flags, caches, and a `userID` that Claude Code re-creates on first login.
- Section 03 already performed full `/login` on the guest; credentials live in `~/.claude/.credentials.json`, not in this JSON's project map.
- Cost of starting fresh: re-accept workspace trust on first open of each repo (one prompt per directory). Acceptable once.

If a copy already happened, remove the projects map:

```bash
# SHELL: bash (guest)
# Only if a Mac file was accidentally copied:
if [ -f "$HOME/.claude.json" ]; then
  python3 - <<'PY'
import json, os
p=os.path.expanduser('~/.claude.json')
d=json.load(open(p))
if any(k.startswith('/Users/') for k in d.get('projects',{})):
    d['projects']={}
    json.dump(d, open(p,'w'), indent=2)
    print('STRIPPED_MAC_PROJECTS')
else:
    print('NO_MAC_PROJECT_KEYS')
PY
  chmod 600 "$HOME/.claude.json"
fi
```

## Re-register the recall MCP server

Measured Mac registration (stdio, local Python via uv):

```json
"recall": {
  "type": "stdio",
  "command": "uv",
  "args": [
    "run",
    "--directory",
    "~/Projects/recall",
    "python",
    "-m",
    "recall_spike.mcp_server"
  ],
  "env": {}
}
```

On the guest, after section 04 placed `~/Projects/recall` and section 03 installed `uv`:

```bash
# SHELL: bash (guest)
command -v uv
test -d "$HOME/Projects/recall"
# Remove any stale registration
claude mcp remove recall 2>/dev/null || true
# Register with Linux path (-- separates claude flags from the server command)
claude mcp add recall -- uv run --directory "$HOME/Projects/recall" python -m recall_spike.mcp_server
claude mcp list
claude mcp get recall
```

- VERIFY: `claude mcp list` shows `recall` without a pending-approval stall for user-scoped servers; `get` shows the `/home/agent/Projects/recall` directory.
- STOP CONDITION: `uv` or project missing. Install uv (section 03 style two-step, not pipe-to-shell) and ensure recall rsync completed.
- OWNER ACTION: if any MCP server later uses claude.ai OAuth connectors (this recall server does not), run `claude mcp login <name>` interactively. Local stdio recall needs no OAuth; Claude account auth is already section 03.

Safer uv install reminder if uv is missing (two-step, no pipe-to-shell):

```bash
# SHELL: bash (guest)
curl -fsSL https://astral.sh/uv/install.sh -o /tmp/uv-install.sh
head -n 40 /tmp/uv-install.sh
bash /tmp/uv-install.sh
# then re-run mcp add
```

---

# 6.8 What the owner loses (explicit)

| Asset | Worth carrying? | Decision | Why |
| --- | --- | --- | --- |
| Session transcripts `projects/` (2.9G) | No | Discard on guest; remain on Mac | Bound to Mac paths and old workspaces; search history is not fleet-critical. Mac stays fallback workstation (00-README). |
| `file-history/` (170M) | No | Discard | Local undo for Mac files. |
| `history.jsonl` | No | Discard | Global prompt log; privacy-sensitive and non-essential. |
| `telemetry/` | No | Discard | Regenerable noise. |
| `scar-dict/` accumulation | Yes, cheap | Optional rsync (6.4) | teardown's failure-pattern fuel; 616K. Losing it resets scar memory. |
| Per-project trust / allowed tools in `~/.claude.json` | No | Fresh | 101 macOS paths; re-trust once per repo on guest. |
| Plugin data caches | No | Reinstall | Prefer clean marketplace installs. |
| Tabby status hooks | No | Deleted | Tooling abandoned (WezTerm). |
| chrome-devtools-axi / lavish-axi auto-start | No | Deleted | Section 03 omissions; avoid boot errors and scope creep. |
| Unpushed claude-skills commits if 6.2 skipped | Catastrophic for persona history | Must not skip | Skills history and symlink farm stay only on Mac disk. |
| agent-harness 69 local commits + `_dev` if neither rsync nor bundle | Catastrophic | Must not skip | GitHub is behind and lacks gitignored datasets/PII. |
| `work-report` local_defaults / xlsx corpus-private if only `git clone` harness | High | Must rsync | Never on GitHub by design. |
| `onsen` skill | N/A | Nothing to lose | Already absent. |

The MacBook is not wiped. Discard on guest means "not copied", not "deleted from Mac".

---

# 6.9 Guest checklist order (executor)

Run after section 04 gate for harness/Projects, or interleave only where noted.

1. Mac 6.2 relative symlinks, commit, push claude-skills (OWNER ACTION / Mac agent).
2. Mac 6.3.1 agent-harness safety branch + bundle (may already be section 04).
3. Guest 6.3.3 verify harness tree including gitignored PII.
4. Guest 6.3.4 clone/refresh `~/.claude`; run `setup.sh`.
5. Guest 6.3.5 recreate relative symlink farm.
6. Mac 6.4 inventory + sidecar rsync (settings.local, hooks, themes, optional scar-dict).
7. Guest 6.5 write new settings.json; confirm settings.local deny-list.
8. Guest 6.6 plugin marketplaces and installs.
9. Guest 6.7 fresh mcp registration for recall.
10. Verification block 6.10. Do not claim complete without it.

---

# 6.10 VERIFICATION BLOCK

Run every command on the guest unless marked Mac. All must pass.

```bash
# SHELL: bash (guest)
set -euo pipefail
echo "=== V6.1 skill library present and complete ==="
# Expected symlink skills (24) + real no-mistakes if shipped
for name in ai-wiki chatgpt-web git-init grill grill-plan hallmark history-rewrite \
            leak-check logic matlab-editor orchestrate pdf-to-md recall right-research \
            rika-chan search-methods self-harness self-model teardown veins \
            windows-share work-report xlsx-router yolo; do
  test -e "$HOME/.claude/skills/$name/SKILL.md" \
    || test -e "$HOME/.claude/skills/$name/skill.md" \
    || { echo "MISSING_SKILL $name"; exit 1; }
done
for name in fixer implementer pdf-to-md researcher reviewer teardown work-report xlsx-router; do
  test -f "$HOME/.claude/agents/${name}.md" || { echo "MISSING_AGENT $name"; exit 1; }
done
echo "SKILLS_AND_AGENTS_OK"

echo "=== V6.2 global CLAUDE.md resolves through symlink to a real file ==="
test -L "$HOME/.claude/CLAUDE.md"
readlink "$HOME/.claude/CLAUDE.md" | grep -q 'harness/agent-harness/harness/global/CLAUDE.md'
test -f "$HOME/.claude/CLAUDE.md"
# must not be a macOS absolute path
readlink "$HOME/.claude/CLAUDE.md" | grep -qv '^/Users/'
# content check: global prefs header
grep -q 'Global working preferences\|Output style\|Documentation governance' "$HOME/.claude/CLAUDE.md"
# reference dir reachable from that file's perspective
test -d "$HOME/harness/agent-harness/harness/global/reference"
echo "CLAUDE_MD_OK"

echo "=== V6.3 every configured hook executes without error ==="
# exec_guard: feed empty/minimal stdin JSON if it reads stdin; exit 0 or 2 are both "ran"
python3 "$HOME/harness/agent-harness/harness/hooks/exec_guard.py" </dev/null; echo "exec_guard_exit=$?"
# xlsx-router hook
test -f "$HOME/.claude/skills/xlsx-router/_dev/hook_check.sh"
bash -n "$HOME/.claude/skills/xlsx-router/_dev/hook_check.sh"
# ai-wiki hook if present
if [ -f "$HOME/Projects/ai-wiki-skill/_dev/hook_check.sh" ]; then
  bash -n "$HOME/Projects/ai-wiki-skill/_dev/hook_check.sh"
  echo "ai-wiki_hook_syntax_OK"
else
  echo "ai-wiki_hook_ABSENT (settings entry must be removed if so)"
fi
# herdr session hook: should no-op without HERDR_ENV
bash "$HOME/.claude/hooks/herdr-agent-state.sh" session; echo "herdr_hook_exit=$?"
# prove dead hooks are absent from settings
python3 - <<'PY'
import json
s=json.load(open(__import__('os').path.expanduser('~/.claude/settings.json')))
blob=json.dumps(s)
for bad in ['tabby-claude-hook','chrome-devtools-axi','lavish-axi','~']:
    assert bad not in blob, bad
print('DEAD_HOOKS_ABSENT')
PY

echo "=== V6.4 statusline renders ==="
test -e "$HOME/.claude/statusline.py"
python3 "$HOME/.claude/statusline.py" </dev/null | head -c 500; echo
echo "STATUSLINE_OK"

echo "=== V6.5 recall MCP connects ==="
claude mcp list
claude mcp get recall
# Optional deeper check if uv project installs cleanly:
# (cd "$HOME/Projects/recall" && uv run python -c "import recall_spike.mcp_server")
echo "RECALL_MCP_REGISTERED"

echo "=== V6.6 settings.local deny-list intact ==="
python3 - <<'PY'
import json,os
d=json.load(open(os.path.expanduser('~/.claude/settings.local.json')))
deny=set(d['permissions']['deny'])
for rule in [
  'Read(**/.env)','Read(**/.ssh/**)','Read(**/.aws/credentials)',
  'Read(**/id_ed25519)','Read(**/.npmrc)','Read(**/*secrets*/**)'
]:
    assert rule in deny, rule
print('DENY_LIST_OK')
PY

echo "=== V6.7 plugins ==="
claude plugin list | tee /tmp/plugin-list.txt
grep -qi superpowers /tmp/plugin-list.txt
grep -qi pyright /tmp/plugin-list.txt
echo "PLUGINS_OK"

echo "=== V6.8 PII accounted (present on guest, not left only on Mac untracked) ==="
test -f "$HOME/harness/agent-harness/skills/work-report/local_defaults.json"
test -d "$HOME/harness/agent-harness/skills/xlsx-router/_dev/corpus-private"
# denylist may be absent; if so, setup.sh can create from example
if [ ! -f "$HOME/harness/agent-harness/skills/rika-chan/reference/.leak-denylist" ]; then
  echo "WARN denylist absent on guest (was absent on Mac too unless recreated)"
fi
echo "PII_ON_GUEST_OK"
```

```bash
# SHELL: bash (MacBook) - prove Mac still holds the private bits (fallback intact)
# and that inventory was written
ls -1 "$HOME/migration/manifests"/persona-private-inventory-*.txt | tail -1
test -f "$HOME/harness/agent-harness/skills/work-report/local_defaults.json"
test -d "$HOME/harness/agent-harness/skills/xlsx-router/_dev/corpus-private"
# claude-skills should not be ahead after 6.2 push
git -C "$HOME/.claude" rev-list --count origin/main..HEAD
# expect 0
# no absolute symlink targets remaining in the Mac worktree for persona links
python3 - <<'PY'
import os,sys
root=os.path.expanduser('~/.claude')
bad=[]
for rel in ['CLAUDE.md','agent-quota.py','governor.py','statusline.py']:
    p=os.path.join(root,rel)
    if os.path.islink(p) and os.readlink(p).startswith('/Users/'):
        bad.append(rel)
for dir in ['skills','agents']:
    d=os.path.join(root,dir)
    if not os.path.isdir(d):
        continue
    for name in os.listdir(d):
        p=os.path.join(d,name)
        if os.path.islink(p) and os.readlink(p).startswith('/Users/'):
            bad.append(p)
assert not bad, bad
print('MAC_RELATIVE_LINKS_OK')
PY
```

Gate for section 06: every `*_OK` line above prints, `DEAD_HOOKS_ABSENT` prints, `rev-list` count is 0 (or a documented safety branch is on origin), and PII files exist on both Mac (fallback) and guest (live). If any hook exits with an unexpected error (not the intentional exit-2 block from exec_guard on a bad command), fix paths before declaring the persona layer migrated.

---

# 6.11 OWNER ACTION index (this section only)

| ID | Action |
| --- | --- |
| 6.2 | Mac: rewrite symlinks, commit, push claude-skills (or approve Mac agent to do so) |
| 6.3.1 | Mac: commit agent-harness dirt, push safety branch; later merge diverged `search-methods` when ready |
| 6.3.1-B | Post-cutover: human merge of origin/search-methods with Mac tip |
| 6.7 | Interactive `claude mcp login` only if a future OAuth MCP is added (recall stdio: not required) |
| 6.8 | Accept one-time re-trust prompts per project directory on first guest open |

---

# End of section 06
