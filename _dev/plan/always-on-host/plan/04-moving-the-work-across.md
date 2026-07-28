# SECTION 4: MOVING THE WORK ACROSS

Audience: Claude Code agent executing on Windows (PowerShell) against the Ubuntu LTS guest, plus Mac-side steps that must run on the MacBook. Every command block states its shell and host.

# Ordering rule (read first)

The MacBook remains the sole authoritative workstation until the final cutover in step 4.12. Until then:

- Never delete, rewrite, or `git push --force` anything on the Mac that would remove unique history.
- Never point the Mac's daily workflow at the guest as origin of truth until 4.12 VERIFY passes.
- The guest is always disposable: if migration fails, wipe guest state and keep working on the Mac.
- Cutover is a deliberate final switch of "where new work happens", not a one-way data move.

Prerequisites assumed from earlier sections (do not invent replacements):

- Guest Ubuntu LTS is up, reachable over Tailscale, SSH works as the guest login user.
- Herdr is installed on the guest (session layer).
- Guest has `git` >= 2.40, `rsync` >= 3.2, `ssh`, `sha256sum`.
- Mac has `git`, `rsync` (prefer Homebrew `rsync` 3.x; Apple's `/usr/bin/rsync` is older and lacks some flags).

# Values to discover once (no placeholders left open)

Run these once and reuse the printed values for the rest of this section.

```bash
# SHELL: bash on MAC
# Discover Mac Tailscale identity (install Tailscale.app if missing)
tailscale status
# Note the Mac's MagicDNS name (first column host name) and the guest's name.
# Expected: a table of online peers; both Mac and guest show "active" or similar.

# If MagicDNS name is unclear:
tailscale status --json | python3 -c "import sys,json; d=json.load(sys.stdin); print('self', d['Self']['DNSName']); [print(p.get('DNSName'), p.get('HostName'), p.get('Online')) for p in d.get('Peer',{}).values()]"
```

```bash
# SHELL: bash on GUEST (ssh in first)
whoami          # -> GUEST_USER  (expected: a normal login user, often ivymee)
echo "$HOME"    # -> GUEST_HOME  (expected: /home/<GUEST_USER>)
hostname -s     # short host name
tailscale status --json | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['Self']['DNSName'].rstrip('.'))"
# -> GUEST_TS  (MagicDNS name, e.g. ubuntu-vm.tailXXXX.ts.net or short name if MagicDNS short names work)
```

Canonical layout on the guest (create in 4.3; do not invent alternate roots):

| Role | Guest path |
|------|------------|
| firstmate main checkout | `$GUEST_HOME/harness/firstmate` |
| treehouse worktrees | `$GUEST_HOME/.treehouse/` (same relative layout as Mac) |
| owner working copies | `$GUEST_HOME/Projects/` |
| PII bare remotes | `$GUEST_HOME/git-bare/<name>.git` |
| migration manifests | `$GUEST_HOME/migration/manifests/` and on Mac `$HOME/migration/manifests/` |

For every command below that uses `$GUEST_TS`, `$GUEST_USER`, `$GUEST_HOME`: substitute the values discovered above. On the guest shell, prefer `$HOME` over hardcoding.

Gotcha: on some macOS + MagicDNS setups short names resolve for ping but fail for OpenSSH. Prefer the full `*.ts.net` DNSName from `tailscale status --json` for SSH and git remotes.

---

# 4.0 Preconditions on the guest (Windows executor drives SSH)

Shell: PowerShell on Windows host, then bash on guest via SSH. Or bash directly if the agent already has a guest shell.

```powershell
# SHELL: PowerShell on WINDOWS
# Confirm guest answers SSH over Tailscale. Replace GUEST_TS and GUEST_USER with discovered values.
ssh -o BatchMode=yes -o ConnectTimeout=10 GUEST_USER@GUEST_TS "uname -a; git --version; rsync --version | head -1; which herdr || which herdr-cli || echo HERDR_MISSING"
```

- VERIFY: stdout contains `Linux`, a `git version 2.` line, an `rsync` version line, and either a herdr path or a later section installs it. If herdr is missing, STOP and complete the Herdr install section before 4.10.
- STOP CONDITION: `Permission denied`, `Connection timed out`, or `Could not resolve hostname`. Fix Tailscale/SSH first; do not transfer data.

```bash
# SHELL: bash on GUEST
mkdir -p "$HOME/harness" "$HOME/Projects" "$HOME/git-bare" "$HOME/migration/manifests" "$HOME/.treehouse"
df -h "$HOME"
# Need free space: measured 2026-07-28 Mac sources are ~14 GB raw (Projects 5.9G + harness 2.3G + treehouse 5.7G). Reserve 40 GB free for safety (objects + temp + secondmate data).
```

- VERIFY: `df -h "$HOME"` shows at least 40G available on the filesystem that holds `$HOME`.
- STOP CONDITION: fewer than 40G free. Expand the VirtualBox disk (earlier section) before continuing.

---

# 4.1 Pre-flight on the MacBook (MAC ONLY - not Windows)

All steps in 4.1 run on the MacBook. The Windows agent cannot run them. Mark owner or a Mac-side agent.

## 4.1.1 Inventory remotes and dirty state

```bash
# SHELL: bash on MAC
MANIFEST_DIR="$HOME/migration/manifests"
mkdir -p "$MANIFEST_DIR"
STAMP=$(date +%Y%m%dT%H%M%S)
STATUS_FILE="$MANIFEST_DIR/preflight-status-$STAMP.txt"

{
  echo "# preflight $STAMP"
  echo "## firstmate worktrees"
  git -C "$HOME/harness/firstmate" worktree list
  echo "## firstmate remotes"
  git -C "$HOME/harness/firstmate" remote -v
  echo
  for repo in \
    "$HOME/harness/firstmate" \
    "$HOME/harness/agent-harness" \
    "$HOME/Projects/ivy" \
    "$HOME/Projects/lab_akatsuki_pipeline" \
    "$HOME/Projects/MSprimary" \
    "$HOME/Projects/TDF" \
    "$HOME/Projects/pdftomd" \
    "$HOME/Projects/personal-recommender" \
    "$HOME/Projects/recall" \
    "$HOME/Projects/trawl" \
    "$HOME/Projects/agent-swarm" \
    "$HOME/Projects/mcp_v2" \
    "$HOME/Projects/tabby-claude-status" \
    "$HOME/Projects/tabby-scroll-fix" \
    "$HOME/Projects/consult-cockpit" \
    "$HOME/Projects/ai-wiki-skill"
  do
    [ -e "$repo/.git" ] || { echo "MISSING $repo"; continue; }
    echo "### $repo"
    git -C "$repo" status -sb
    git -C "$repo" remote -v
    git -C "$repo" branch -vv
    echo
  done
} | tee "$STATUS_FILE"
```

- VERIFY: file exists and lists 14 firstmate worktree paths (main + 13 linked). Measured 2026-07-28 topology:

```
~/harness/firstmate                        [main]
~/.treehouse/firstmate-7bab20/{1..8}/firstmate
~/.treehouse/firstmate-b7e6f3/{1..5}/firstmate
```

Secondmate homes (persistent private state):

- `.../firstmate-7bab20/2/firstmate`  (supervision)
- `.../firstmate-7bab20/4/firstmate`  (consul)

- STOP CONDITION: `git worktree list` shows fewer than 14 entries or any path is missing on disk. Do not transfer; repair the Mac first.

## 4.1.2 Commit or stash outstanding work (keep history on Mac)

Policy: prefer commit on a clearly named migration branch or the existing feature branch. Use stash only for truly half-done edits the owner does not want committed yet.

```bash
# SHELL: bash on MAC

# --- ivy: measured main was ~122 ahead of origin with dirty files ---
cd "$HOME/Projects/ivy"
git status -sb
# If dirty:
git add -A
git commit -m "wip: pre-migration snapshot $(date +%Y-%m-%d)"
# If commit refused (nothing to commit), continue.
# Do NOT push yet if secrets may be in the tree; owner reviews first.

# --- agent-harness: measured search-methods ahead and behind origin with dirty files ---
cd "$HOME/harness/agent-harness"
git status -sb
git add -A
git commit -m "wip: pre-migration snapshot $(date +%Y-%m-%d)" || true
# Diverged branch: do NOT force-push. Create a local-only safety branch tip:
git branch "migration/search-methods-mac-$(date +%Y%m%d)" HEAD

# --- lab_akatsuki_pipeline ---
cd "$HOME/Projects/lab_akatsuki_pipeline"
git status -sb
# Untracked review artifacts may exist; commit only if owner wants them in git.
# Otherwise leave untracked; they still ride rsync of the working tree in 4.3.

# --- MSprimary: real work is feat/business-app-mock ONLY on this disk ---
cd "$HOME/Projects/MSprimary"
git status -sb
git branch --show-current   # expect: feat/business-app-mock
git add -A
git commit -m "wip: pre-migration snapshot $(date +%Y-%m-%d)" || true

# --- other PII / no-remote repos: commit dirt if any ---
for repo in TDF pdftomd personal-recommender recall trawl; do
  cd "$HOME/Projects/$repo"
  git status -sb
  if [ -n "$(git status --porcelain)" ]; then
    git add -A
    git commit -m "wip: pre-migration snapshot $(date +%Y-%m-%d)" || true
  fi
done

# --- firstmate main checkout and secondmate homes: commit dirt in tracked files only ---
# Private data/ state/ config/ projects/ are gitignored; they transfer via rsync, not commit.
cd "$HOME/harness/firstmate"
git status -sb
if [ -n "$(git status --porcelain)" ]; then
  git add -A
  git commit -m "wip: pre-migration snapshot $(date +%Y-%m-%d)" || true
fi
```

- VERIFY: for each repo that had dirt, `git status -sb` shows a clean worktree OR only intentional untracked leftovers listed in the status file.
- STOP CONDITION: `git commit` fails due to GPG/signing hooks the agent cannot satisfy. OWNER ACTION: owner runs the commit on the Mac, or agent uses `git commit --no-gpg-sign` only if that is already the repo's normal practice.

## 4.1.3 Push what has a remote (GitHub / Bitbucket) - never push PII repos

PII / personal-data repos (MUST NOT go to GitHub): MSprimary, TDF, pdftomd, recall, personal-recommender.

```bash
# SHELL: bash on MAC

# firstmate (has origin + upstream)
cd "$HOME/harness/firstmate"
git push -u origin HEAD || git push origin HEAD
# If rejected non-fast-forward: STOP. Do not force. Create migration/mac- tip and push that:
#   git branch migration/mac-$(date +%Y%m%d) HEAD
#   git push -u origin migration/mac-$(date +%Y%m%d)

# ivy
cd "$HOME/Projects/ivy"
git push -u origin HEAD

# agent-harness (diverged): push the safety branch, not a force of search-methods
cd "$HOME/harness/agent-harness"
SAFETY=$(git branch --list 'migration/search-methods-mac-*' | tail -1 | tr -d ' *')
git push -u origin "$SAFETY"
# Also try a normal push of search-methods; expect possible rejection:
git push origin search-methods || echo "EXPECTED_POSSIBLE_REJECT search-methods diverged; safety branch is authoritative for Mac tip"

# lab_akatsuki_pipeline (Bitbucket origin; may need OWNER ACTION for auth)
cd "$HOME/Projects/lab_akatsuki_pipeline"
git push origin HEAD || echo "PUSH_FAILED lab_akatsuki_pipeline - capture for owner auth"
```

- VERIFY:
  - `git -C "$HOME/Projects/ivy" status -sb` shows no "ahead" (or only if push failed and was recorded).
  - `git -C "$HOME/harness/agent-harness" ls-remote --heads origin 'migration/search-methods-mac-*'` returns at least one line.
- STOP CONDITION: authentication failure on GitHub. OWNER ACTION: `gh auth login` or fix SSH keys on the Mac, then re-run the push. Do not continue transfer of GitHub-backed repos until ivy and firstmate pushes succeed (agent-harness safety branch is the minimum for that repo).

## 4.1.4 Export unpushed / local-only history as git bundles (insurance)

Bundles are belt-and-suspenders next to rsync. Keep them on the Mac and copy with the payload.

```bash
# SHELL: bash on MAC
BUNDLE_DIR="$HOME/migration/manifests/bundles"
mkdir -p "$BUNDLE_DIR"

# agent-harness: full local search-methods tip + safety branch
cd "$HOME/harness/agent-harness"
git bundle create "$BUNDLE_DIR/agent-harness-all.bundle" --all

# ivy: everything local
cd "$HOME/Projects/ivy"
git bundle create "$BUNDLE_DIR/ivy-all.bundle" --all

# firstmate: object store insurance (includes detached worktree commits if present in this repo)
cd "$HOME/harness/firstmate"
git bundle create "$BUNDLE_DIR/firstmate-all.bundle" --all

# MSprimary and other no-remote repos: full bundle (also used if bare push later fails)
for repo in MSprimary TDF pdftomd personal-recommender recall trawl; do
  cd "$HOME/Projects/$repo"
  git bundle create "$BUNDLE_DIR/${repo}-all.bundle" --all
done

ls -lh "$BUNDLE_DIR"
```

- VERIFY: each `.bundle` file is non-zero size; `git bundle verify "$BUNDLE_DIR/MSprimary-all.bundle"` prints `The bundle contains this ref:` lines and ends without error.
- STOP CONDITION: `git bundle create` fails with "Refusing to create empty bundle". Means the repo has no refs; investigate that repo before transfer.

## 4.1.5 Produce the transfer manifest (paths, sizes, checksums)

```bash
# SHELL: bash on MAC
MANIFEST_DIR="$HOME/migration/manifests"
STAMP=$(date +%Y%m%dT%H%M%S)
LIST="$MANIFEST_DIR/transfer-list-$STAMP.txt"
SUMS="$MANIFEST_DIR/transfer-sha256-$STAMP.txt"
SIZES="$MANIFEST_DIR/transfer-sizes-$STAMP.txt"

# Exact payload. Do NOT include: ~/.no-mistakes, Chrome profiles, Keychain, launchd plists, .lavish
cat > "$LIST" <<'EOF'
~/harness/firstmate
~/harness/agent-harness
~/.treehouse/firstmate-7bab20
~/.treehouse/firstmate-b7e6f3
~/Projects/MSprimary
~/Projects/TDF
~/Projects/pdftomd
~/Projects/personal-recommender
~/Projects/recall
~/Projects/trawl
~/Projects/ivy
~/Projects/lab_akatsuki_pipeline
~/Projects/agent-swarm
~/Projects/mcp_v2
~/Projects/tabby-claude-status
~/Projects/tabby-scroll-fix
~/Projects/consult-cockpit
~/Projects/ai-wiki-skill
~/migration/manifests/bundles
EOF

# Sizes
: > "$SIZES"
while IFS= read -r p; do
  [ -e "$p" ] || { echo "MISSING $p" | tee -a "$SIZES"; continue; }
  du -sh "$p" | tee -a "$SIZES"
done < "$LIST"

# Directory-level checksums: sha256 of (find path type f | sort | xargs sha256 | sha256)
# This is a manifest fingerprint, not a full per-file list (that would be multi-GB of hashes).
: > "$SUMS"
while IFS= read -r p; do
  [ -e "$p" ] || continue
  echo "fingerprinting $p ..."
  (
    cd "$(dirname "$p")"
    base=$(basename "$p")
    # Portable: hash the sorted list of path|size|mtime|filehash for regular files under 50MB;
    # for large files hash size+mtime only to keep preflight under ~30 minutes.
    find "$base" -type f -print0 \
      | sort -z \
      | while IFS= read -r -d '' f; do
          sz=$(stat -f%z "$f" 2>/dev/null || stat -c%s "$f")
          mt=$(stat -f%m "$f" 2>/dev/null || stat -c%Y "$f")
          if [ "$sz" -le 52428800 ]; then
            h=$(shasum -a 256 "$f" | awk '{print $1}')
          else
            h="LARGE"
          fi
          printf '%s|%s|%s|%s\n' "$f" "$sz" "$mt" "$h"
        done \
      | shasum -a 256 \
      | awk -v p="$p" '{print $1"  "p}'
  ) | tee -a "$SUMS"
done < "$LIST"

echo "MANIFEST_DIR=$MANIFEST_DIR"
ls -lh "$LIST" "$SIZES" "$SUMS"
```

- VERIFY: `transfer-list-*.txt` has every path above; `transfer-sizes-*.txt` has no `MISSING` lines; `transfer-sha256-*.txt` has one line per path.
- STOP CONDITION: any `MISSING` path. Fix the path or remove it from the list deliberately (do not silently skip secondmate trees).

Measured order-of-magnitude sizes (2026-07-28, for sanity only; re-measure always):

- firstmate main tree ~551M (includes projects/ ~465M, data/ ~61M)
- .treehouse ~5.7G (secondmate 4 data alone ~5.0G)
- Projects total ~5.9G (MSprimary ~1.4G, recall ~1.0G, agent-swarm ~2.1G, lab_akatsuki_pipeline ~746M)

## 4.1.6 Record no-mistakes remote inventory (for 4.7)

```bash
# SHELL: bash on MAC
OUT="$HOME/migration/manifests/no-mistakes-remotes.txt"
: > "$OUT"
for d in \
  "$HOME/harness/firstmate" \
  "$HOME/harness/firstmate/projects"/* \
  "$HOME/harness/agent-harness"
do
  [ -e "$d/.git" ] || continue
  url=$(git -C "$d" remote get-url no-mistakes 2>/dev/null) || continue
  echo "$d -> $url" | tee -a "$OUT"
done
cat "$OUT"
```

Measured 2026-07-28: nine working copies under firstmate (or firstmate/projects) point `no-mistakes` at `~/.no-mistakes/repos/<hash>.git`. Only three have real pipeline history worth re-init on the guest: firstmate, agent-harness, fm-pilot. All nine absolute paths break on Linux until re-init.

- VERIFY: at least the three lines for firstmate, agent-harness (under projects or harness), and fm-pilot appear.
- STOP CONDITION: none (informational).

---

# 4.2 Decide the transfer mechanism (decision - execute as written)

## Decision

Use rsync over SSH through Tailscale as the primary mechanism for the bulk payload (working trees, gitignored private dirs, treehouse topology, uncommitted leftovers).

Use git bundle files (already built in 4.1.4) only as insurance for git object recovery, not as the main transport.

Do not use tar-over-ssh as the primary path for tens of gigabytes.

## Justification (do not re-open)

| Mechanism | Keeps data/state/config/worktrees | Resume after drop | Sparse / symlinks / perms | Good for unpushed git | Verdict |
|-----------|-----------------------------------|-------------------|---------------------------|----------------------|---------|
| rsync over SSH | Yes (full trees) | Yes (`--partial`) | Yes with correct flags | Yes (copies `.git`) | Primary |
| git bundle | History only; drops gitignored private dirs and dirty worktree files | Re-copy whole bundle | N/A | Yes for refs | Insurance only |
| tar \| ssh | Yes | Poor (restart whole archive) | Yes if flags right | Yes | Fallback only |

Gotchas researched and required in the flags:

- `-a` = archive = `-rlptgoD` (recursive, symlinks as symlinks, perms, times, group, owner, devices). Does NOT include hard links.
- Add `-H` to preserve hard links (git sometimes uses them; cheap insurance).
- Add `-S` / `--sparse` so sparse files stay sparse (VirtualBox VMDK is not in this payload, but git pack heuristics and some datasets benefit).
- Do NOT use `-L` (that would expand symlinks into file copies and destroy the firstmate CLAUDE.md -> AGENTS.md style links).
- Default rsync deletes partial files on interrupt. Use `--partial --partial-dir=.rsync-partial` so a retry continues.
- Cross-OS UIDs: Mac numeric UIDs do not match Linux. Run rsync so the remote side writes as `$GUEST_USER` (SSH login user). Prefer rsync daemon-less remote shell form `rsync ... "$src" "$GUEST_USER@$GUEST_TS:dest"` which creates files owned by the SSH user. Do not use `--numeric-ids` for this migration.
- macOS AppleDouble `._*` and `.DS_Store`: exclude them.
- Prefer Homebrew rsync 3.x on Mac: `brew install rsync` then `which rsync` should be `/opt/homebrew/bin/rsync` or `/usr/local/bin/rsync`, not only `/usr/bin/rsync`.

```bash
# SHELL: bash on MAC
# Prefer modern rsync
if [ -x /opt/homebrew/bin/rsync ]; then RSYNC=/opt/homebrew/bin/rsync
elif [ -x /usr/local/bin/rsync ]; then RSYNC=/usr/local/bin/rsync
else RSYNC=$(command -v rsync)
fi
"$RSYNC" --version | head -1
# VERIFY: version 3.x preferred. If 2.6.x Apple rsync, install Homebrew rsync before bulk transfer.
```

Resume rule: re-run the exact same rsync command. With `--partial --partial-dir=.rsync-partial`, completed files are skipped by size+mtime and partials continue.

---

# 4.3 Bulk transfer Mac -> guest over Tailscale

## 4.3.1 One-time SSH sanity from Mac

```bash
# SHELL: bash on MAC
# Replace GUEST_USER and GUEST_TS
ssh -o BatchMode=yes GUEST_USER@GUEST_TS 'echo OK; mkdir -p ~/harness ~/Projects ~/git-bare ~/migration/manifests ~/.treehouse ~/migration/rsync-logs'
```

- VERIFY: prints `OK`.
- STOP CONDITION: host key prompt in non-interactive mode, or auth failure. OWNER ACTION: from Mac run interactive `ssh GUEST_USER@GUEST_TS` once, accept host key, ensure key-based auth (`ssh-copy-id` if needed).

## 4.3.2 rsync firstmate main + treehouse + Projects + bundles

```bash
# SHELL: bash on MAC
# Set these from 4.0 discovery:
# GUEST_USER=...
# GUEST_TS=...
RSYNC=$(command -v rsync)
LOGDIR="$HOME/migration/manifests"
STAMP=$(date +%Y%m%dT%H%M%S)
REMOTE="${GUEST_USER}@${GUEST_TS}"

# Common flags (documented):
#   -aH  archive + hard links
#   -S   sparse
#   -v   verbose
#   --partial --partial-dir=.rsync-partial   resume
#   --info=progress2   overall progress (rsync 3.1+; drop if unsupported)
#   --exclude Apple junk
#   --exclude .no-mistakes at HOME level is automatic because we do not list it
#   --exclude firstmate's .lavish if present
RSYNC_FLAGS=(-aHSv --partial --partial-dir=.rsync-partial
  --exclude '.DS_Store' --exclude '._*' --exclude '.lavish/'
  --exclude '.rsync-partial/'
)

# Optional progress for modern rsync:
if "$RSYNC" --help 2>&1 | grep -q 'info=progress2'; then
  RSYNC_FLAGS+=(--info=progress2)
else
  RSYNC_FLAGS+=(--progress)
fi

# 1) firstmate main (includes gitignored data/ state/ config/ projects/ .no-mistakes/)
"$RSYNC" "${RSYNC_FLAGS[@]}" \
  "$HOME/harness/firstmate/" \
  "${REMOTE}:harness/firstmate/" \
  2>&1 | tee "$LOGDIR/rsync-firstmate-$STAMP.log"

# 2) agent-harness top-level working copy (unpushed search-methods lives here)
"$RSYNC" "${RSYNC_FLAGS[@]}" \
  "$HOME/harness/agent-harness/" \
  "${REMOTE}:harness/agent-harness/" \
  2>&1 | tee "$LOGDIR/rsync-agent-harness-$STAMP.log"

# 3) treehouse forests (all linked worktrees + secondmate private dirs)
"$RSYNC" "${RSYNC_FLAGS[@]}" \
  "$HOME/.treehouse/firstmate-7bab20/" \
  "${REMOTE}:.treehouse/firstmate-7bab20/" \
  2>&1 | tee "$LOGDIR/rsync-treehouse-7bab20-$STAMP.log"

"$RSYNC" "${RSYNC_FLAGS[@]}" \
  "$HOME/.treehouse/firstmate-b7e6f3/" \
  "${REMOTE}:.treehouse/firstmate-b7e6f3/" \
  2>&1 | tee "$LOGDIR/rsync-treehouse-b7e6f3-$STAMP.log"

# 4) Projects working copies
for name in MSprimary TDF pdftomd personal-recommender recall trawl ivy \
            lab_akatsuki_pipeline agent-swarm mcp_v2 tabby-claude-status \
            tabby-scroll-fix consult-cockpit ai-wiki-skill; do
  "$RSYNC" "${RSYNC_FLAGS[@]}" \
    "$HOME/Projects/$name/" \
    "${REMOTE}:Projects/$name/" \
    2>&1 | tee "$LOGDIR/rsync-Projects-$name-$STAMP.log"
done

# 5) manifests + bundles
"$RSYNC" "${RSYNC_FLAGS[@]}" \
  "$HOME/migration/manifests/" \
  "${REMOTE}:migration/manifests/" \
  2>&1 | tee "$LOGDIR/rsync-manifests-$STAMP.log"
```

If interrupted: re-run the same command(s). Do not delete the partial destination.

- VERIFY on guest:

```bash
# SHELL: bash on GUEST
du -sh ~/harness/firstmate ~/harness/agent-harness ~/.treehouse/firstmate-7bab20 ~/.treehouse/firstmate-b7e6f3 ~/Projects/MSprimary
test -f ~/harness/firstmate/config/backend && cat ~/harness/firstmate/config/backend
test -f ~/.treehouse/firstmate-7bab20/2/firstmate/.fm-secondmate-home && echo SM2_OK
test -f ~/.treehouse/firstmate-7bab20/4/firstmate/.fm-secondmate-home && echo SM4_OK
test -d ~/.treehouse/firstmate-7bab20/4/firstmate/data && du -sh ~/.treehouse/firstmate-7bab20/4/firstmate/data
ls ~/migration/manifests/bundles | head
```

Expected: `config/backend` prints `herdr`; `SM2_OK` and `SM4_OK`; consul data dir on the order of gigabytes (measured ~5.0G on Mac); bundles present.

- STOP CONDITION: rsync exits non-zero with `Permission denied` or disk full (`No space left on device`). Free space or fix SSH; resume rsync after fix. Do not run worktree repair on a partial treehouse.

## 4.3.3 Fingerprint spot-check after transfer

```bash
# SHELL: bash on GUEST
# Compare du -sh lines roughly to Mac transfer-sizes file
cat ~/migration/manifests/transfer-sizes-*.txt
du -sh ~/harness/firstmate ~/harness/agent-harness ~/.treehouse/firstmate-7bab20 ~/.treehouse/firstmate-b7e6f3 ~/Projects/*
```

Sizes may differ slightly (sparse, block size, excluded AppleDouble). Differences of tens of MB on multi-GB trees are normal; zero-byte destinations or missing secondmate data are not.

- STOP CONDITION: secondmate 4 `data/` is missing or near-empty while Mac had ~5G. Re-rsync that tree only:

```bash
# SHELL: bash on MAC
rsync -aHSv --partial --partial-dir=.rsync-partial \
  "$HOME/.treehouse/firstmate-7bab20/4/firstmate/" \
  "${GUEST_USER}@${GUEST_TS}:.treehouse/firstmate-7bab20/4/firstmate/"
```

---

# 4.4 Rebuild firstmate worktree topology on the guest

## Why this is delicate

Each linked worktree has:

1. A file `.../firstmate/.git` containing one line:  
   `gitdir: ~/harness/firstmate/.git/worktrees/<name>`
2. Under the main repo: `.git/worktrees/<name>/gitdir` containing the absolute path back to that worktree's `.git` file.

After rsync both sides still hold macOS absolute paths. Git commands inside any linked worktree fail until repaired.

## Is `git worktree repair` the right tool?

Yes. Official `git worktree repair` behavior (git 2.50 docs, also present since repair was introduced):

- If the main worktree moved: run `repair` in the main worktree to fix linked worktrees' pointers back to main.
- If linked worktrees moved: run `repair` with each new path.
- If both moved (this migration): run `repair` from the main worktree listing every new linked path. That rewrites both directions.

Do not hand-edit `gitdir` files unless `repair` fails.

## 4.4.1 Confirm broken state then repair

```bash
# SHELL: bash on GUEST
cd "$HOME/harness/firstmate"

# Before repair, list often still shows Mac paths or errors:
git worktree list || true

# Collect the 13 linked paths that actually exist on the guest:
LINKED=(
  "$HOME/.treehouse/firstmate-7bab20/1/firstmate"
  "$HOME/.treehouse/firstmate-7bab20/2/firstmate"
  "$HOME/.treehouse/firstmate-7bab20/3/firstmate"
  "$HOME/.treehouse/firstmate-7bab20/4/firstmate"
  "$HOME/.treehouse/firstmate-7bab20/5/firstmate"
  "$HOME/.treehouse/firstmate-7bab20/6/firstmate"
  "$HOME/.treehouse/firstmate-7bab20/7/firstmate"
  "$HOME/.treehouse/firstmate-7bab20/8/firstmate"
  "$HOME/.treehouse/firstmate-b7e6f3/1/firstmate"
  "$HOME/.treehouse/firstmate-b7e6f3/2/firstmate"
  "$HOME/.treehouse/firstmate-b7e6f3/3/firstmate"
  "$HOME/.treehouse/firstmate-b7e6f3/4/firstmate"
  "$HOME/.treehouse/firstmate-b7e6f3/5/firstmate"
)

for p in "${LINKED[@]}"; do
  test -e "$p/.git" || { echo "STOP missing $p"; exit 1; }
done

# THE repair (from main worktree, all linked paths as args):
git worktree repair "${LINKED[@]}"
```

- VERIFY:

```bash
# SHELL: bash on GUEST
cd "$HOME/harness/firstmate"
git worktree list
# Expect exactly 14 lines. Every path must be under $HOME (Linux), none under ~.

# Spot-check a secondmate home:
git -C "$HOME/.treehouse/firstmate-7bab20/2/firstmate" rev-parse --show-toplevel
git -C "$HOME/.treehouse/firstmate-7bab20/2/firstmate" status -sb
git -C "$HOME/.treehouse/firstmate-7bab20/4/firstmate" rev-parse --show-toplevel
git -C "$HOME/.treehouse/firstmate-7bab20/4/firstmate" status -sb

# Confirm admin files no longer point at macOS:
grep -R "~" .git/worktrees/*/gitdir && echo "STOP still has mac paths" || echo "gitdir OK"
grep -l "~" \
  "$HOME/.treehouse"/firstmate-*/**/firstmate/.git 2>/dev/null \
  && echo "STOP linked .git still mac" || echo "linked .git OK"
```

Expected: `git worktree list` shows 14 valid paths; both secondmate `status` commands work (may show dirty gitignored noise only); no `~` remains in worktree admin files.

- STOP CONDITION: `repair` errors with `not a valid path` or list still shows 14 entries but `git -C <linked> status` says `not a git repository`. Then fall back:

```bash
# SHELL: bash on GUEST
# Manual bidirectional fix for one worktree NAME (example: firstmate1 -> 7bab20/2)
# 1) Read current Mac path from admin dir to learn the worktree slot name:
ls "$HOME/harness/firstmate/.git/worktrees"
# 2) For each slot, rewrite gitdir and the worktree .git file:
# SLOT=firstmate1
# WT=$HOME/.treehouse/firstmate-7bab20/2/firstmate
# echo "$WT/.git" > "$HOME/harness/firstmate/.git/worktrees/$SLOT/gitdir"
# echo "gitdir: $HOME/harness/firstmate/.git/worktrees/$SLOT" > "$WT/.git"
# Prefer re-running repair after fixing only obviously wrong paths; do not prune.
```

Do not run `git worktree prune` during migration. Prune deletes admin entries for paths git thinks are gone; with half-fixed paths that can destroy topology.

## 4.4.2 Secondmate homes: keep private data intact

What rsync already brought (must still be present after repair; repair only rewrites git admin files):

| Home | Path on guest | Private payload |
|------|---------------|-----------------|
| supervision | `~/.treehouse/firstmate-7bab20/2/firstmate` | `data/`, `state/`, `config/`, `projects/`, `.no-mistakes/`, `.fm-secondmate-home` |
| consul | `~/.treehouse/firstmate-7bab20/4/firstmate` | same; `data/` is large (~5G) |

```bash
# SHELL: bash on GUEST
for home in \
  "$HOME/.treehouse/firstmate-7bab20/2/firstmate" \
  "$HOME/.treehouse/firstmate-7bab20/4/firstmate"
do
  echo "==== $home ===="
  test -f "$home/.fm-secondmate-home" && cat "$home/.fm-secondmate-home"
  du -sh "$home/data" "$home/state" "$home/config" "$home/projects" 2>/dev/null
  # Private dirs must NOT be empty for supervision/consul after a real Mac migration
done
```

- VERIFY: both homes still have non-empty `data/` and `state/`; `.fm-secondmate-home` exists.
- STOP CONDITION: private dirs empty. Re-rsync that home from Mac (4.3.3). Do not recreate secondmates with `git worktree add` (that would create empty private state and new detached HEADs).

## 4.4.3 Fix absolute paths inside firstmate data that still point at the Mac

```bash
# SHELL: bash on GUEST
cd "$HOME/harness/firstmate"
# secondmates.md embeds absolute Mac homes; rewrite to guest homes.
if [ -f data/secondmates.md ]; then
  cp -a data/secondmates.md "data/secondmates.md.bak-pre-migration"
  sed -i 's|~/|/home/'"$USER"'/|g' data/secondmates.md
fi
# Scan other captain-private text for Mac paths (do not rewrite binary blobs blindly):
grep -R "~" data state config 2>/dev/null | head -50 || echo "no mac paths in private text"
```

- VERIFY: `grep -n treehouse data/secondmates.md` shows `$HOME`-style Linux paths, not `~`.
- STOP CONDITION: none fatal; leftover Mac paths in free-form notes are owner cleanup, but secondmate home paths in `data/secondmates.md` must be correct for session start.

---

# 4.5 Re-establish repos on the guest

Three classes.

## Class A - GitHub (or Bitbucket) remotes: prefer verify rsync copy, re-point remotes, restore missing tips from bundles

The rsync already placed full working copies. Do not delete them to re-clone unless the `.git` directory is corrupt.

```bash
# SHELL: bash on GUEST

# firstmate remotes (keep origin + upstream; drop broken no-mistakes for now - 4.7)
cd "$HOME/harness/firstmate"
git remote -v
git remote remove no-mistakes 2>/dev/null || true
git remote set-url origin https://github.com/yomi202703/firstmate.git
git remote set-url upstream https://github.com/kunchenguid/firstmate.git
git fetch origin
git fetch upstream
git status -sb

# agent-harness
cd "$HOME/harness/agent-harness"
git remote remove no-mistakes 2>/dev/null || true
git remote set-url origin https://github.com/yomi202703/agent-harness.git
git fetch origin
# If search-methods is behind/ahead, ensure Mac safety branch is present:
git branch -a | grep migration/search-methods-mac || true
# Import bundle if safety branch missing:
if ! git rev-parse --verify search-methods >/dev/null 2>&1; then
  git bundle unbundle "$HOME/migration/manifests/bundles/agent-harness-all.bundle"
fi
git status -sb

# ivy
cd "$HOME/Projects/ivy"
git remote set-url origin https://github.com/yomi202703/ivy.git
git fetch origin
# If local is behind the pushed Mac tip:
git status -sb
# Bundle recovery if needed:
# git fetch "$HOME/migration/manifests/bundles/ivy-all.bundle" 'refs/heads/*:refs/heads/*'

# lab_akatsuki_pipeline - Bitbucket; leave remote URL as transferred; OWNER ACTION if auth breaks
cd "$HOME/Projects/lab_akatsuki_pipeline"
git remote -v
git status -sb
```

GitHub auth on the guest: use SSH deploy keys or `gh auth login`. That login is OWNER ACTION (browser OAuth). Until then, `git fetch` over HTTPS may fail; the rsynced objects are still complete for offline work.

- VERIFY: `git -C ~/Projects/ivy log -1 --oneline` matches Mac tip after push; `git -C ~/harness/agent-harness log -1 --oneline search-methods` exists; firstmate `git worktree list` still 14.
- STOP CONDITION: `.git` corrupt (`fatal: not a git repository`). Then:

```bash
# SHELL: bash on GUEST
cd "$HOME/Projects/ivy"
# Example recovery from bundle into a fresh clone structure:
mv .git .git.broken-$(date +%Y%m%d) || true
git clone https://github.com/yomi202703/ivy.git /tmp/ivy-fresh
# Or: git clone "$HOME/migration/manifests/bundles/ivy-all.bundle" /tmp/ivy-fresh
# Then rsync working tree files back carefully - prefer fixing with bundle unbundle into existing if possible.
```

## Class B - Five PII / personal-data repos: bare remotes on the guest, Mac pushes into them

Repos: MSprimary, TDF, pdftomd, recall, personal-recommender.

Canonical source of business data remains company Google Drive. These bare repos are the git working-copy hub for Mac + guest only. Never add a GitHub remote to them.

### 4.5.1 Create bare repos on the guest

```bash
# SHELL: bash on GUEST
BARE="$HOME/git-bare"
mkdir -p "$BARE"
chmod 700 "$BARE"

for name in MSprimary TDF pdftomd recall personal-recommender; do
  target="$BARE/${name}.git"
  if [ -d "$target" ]; then
    echo "exists $target"
  else
    git init --bare "$target"
    # Single-user bare repo: owner-only permissions
    chmod -R u=rwX,g=,o= "$target"
    # Deny non-fast-forward deletes by default; owner can override later
    git -C "$target" config receive.denyNonFastForwards true
    git -C "$target" config core.logAllRefUpdates true
  fi
  # Ownership must be GUEST_USER (the SSH user). If any step used sudo, fix:
  # chown -R "$USER:$USER" "$target"
  ls -ld "$target"
done
```

Layout:

```
$GUEST_HOME/git-bare/
  MSprimary.git/          # bare
  TDF.git/
  pdftomd.git/
  recall.git/
  personal-recommender.git/
```

Permissions: directory `git-bare` mode `700`, each `*.git` tree readable/writable only by `$GUEST_USER`. No shared group required (single human + agents on one account).

- VERIFY: `git --git-dir=$HOME/git-bare/MSprimary.git rev-parse --is-bare-repository` prints `true`.
- STOP CONDITION: `init` fails due to disk or permissions. Fix filesystem before any push.

### 4.5.2 Seed bare repos from the already-rsynced working copies (guest-local push)

```bash
# SHELL: bash on GUEST
for name in MSprimary TDF pdftomd recall personal-recommender; do
  cd "$HOME/Projects/$name"
  # Remove any accidental remote named origin pointing at GitHub (must not exist)
  if git remote get-url origin >/dev/null 2>&1; then
    echo "STOP $name has origin=$(git remote get-url origin) - refuse GitHub for PII"
    continue
  fi
  git remote remove bare 2>/dev/null || true
  git remote add bare "$HOME/git-bare/${name}.git"
  # Push all branches and tags
  git push --all bare
  git push --tags bare || true
  echo "seeded $name -> $(git -C $HOME/git-bare/${name}.git branch -a)"
done
```

Special case MSprimary: ensure `feat/business-app-mock` is on the bare remote.

```bash
# SHELL: bash on GUEST
git --git-dir="$HOME/git-bare/MSprimary.git" branch -a
# Must list feat/business-app-mock
git -C "$HOME/Projects/MSprimary" branch --show-current
# Prefer staying on feat/business-app-mock
```

- VERIFY: `git --git-dir=$HOME/git-bare/MSprimary.git log -1 --oneline feat/business-app-mock` shows the Mac tip commit.
- STOP CONDITION: branch missing. From Projects/MSprimary: `git push bare feat/business-app-mock`. If the working copy itself lacks the branch, restore from `$HOME/migration/manifests/bundles/MSprimary-all.bundle`.

### 4.5.3 Point the MacBook at the guest bare remotes (Mac stays able to push/pull; guest not yet authoritative for daily work)

```bash
# SHELL: bash on MAC
# GUEST_USER and GUEST_TS from discovery. Use ssh URL form:
#   ssh://GUEST_USER@GUEST_TS/home/GUEST_USER/git-bare/NAME.git
# Discover home on guest if unsure:
#   ssh GUEST_USER@GUEST_TS 'echo $HOME'

GUEST_HOME_PATH=$(ssh "${GUEST_USER}@${GUEST_TS}" 'echo $HOME')
for name in MSprimary TDF pdftomd recall personal-recommender; do
  cd "$HOME/Projects/$name"
  url="ssh://${GUEST_USER}@${GUEST_TS}${GUEST_HOME_PATH}/git-bare/${name}.git"
  git remote remove guest 2>/dev/null || true
  git remote add guest "$url"
  git remote -v
  git push --all guest
  git push --tags guest || true
done
```

Gotcha: the path after `ssh://user@host` must be absolute (`/home/...`), not `~/...`. Git does not expand `~` in this URL form.

- VERIFY (Mac):

```bash
# SHELL: bash on MAC
git -C "$HOME/Projects/MSprimary" ls-remote guest
# Expect refs/heads/feat/business-app-mock and refs/heads/main at minimum
```

- VERIFY (guest after Mac push):

```bash
# SHELL: bash on GUEST
git --git-dir="$HOME/git-bare/MSprimary.git" log -1 --oneline feat/business-app-mock
```

- STOP CONDITION: `Permission denied (publickey)` from Mac to guest. Fix SSH keys (OWNER ACTION if interactive). Do not open these repos to GitHub as a workaround.

### 4.5.4 Optional: make guest working copy track bare as `origin` (still not cutover)

```bash
# SHELL: bash on GUEST
for name in MSprimary TDF pdftomd recall personal-recommender; do
  cd "$HOME/Projects/$name"
  git remote remove origin 2>/dev/null || true
  git remote add origin "$HOME/git-bare/${name}.git"
  git remote remove bare 2>/dev/null || true
  git fetch origin
  git branch -u "origin/$(git branch --show-current)" || true
done
```

Mac continues to use remote name `guest`. Until 4.12, new commits the owner cares about should still be made on the Mac and pushed to `guest`, or made on guest and pulled back to Mac. Prefer Mac-first until cutover.

## Class C - trawl: PII check before any GitHub private remote

trawl is believed clean. Verify before creating any GitHub repo.

```bash
# SHELL: bash on GUEST (or MAC; same tree)
cd "$HOME/Projects/trawl"

# 1) Quick secret / PII heuristics on tracked + recent files
# Fail the check if any hit looks like real personal data (not docs mentioning the word "email").
rg -n --hidden --glob '!.git' \
  -e '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' \
  -e 'AKIA[0-9A-Z]{16}' \
  -e '-----BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----' \
  -e '\b\d{3}-\d{2}-\d{4}\b' \
  -e 'api[_-]?key\s*[:=]\s*['\''\"][^'\''\"]{8,}' \
  -e 'password\s*[:=]\s*['\''\"][^'\''\"]+' \
  . || true

# 2) List high-risk filenames
find . -type f \( -iname '*credential*' -o -iname '*.pem' -o -iname '*secret*' -o -iname '*.env' \) -not -path './.git/*'

# 3) Human summary for owner
git log --oneline -5
du -sh .
```

- If the check finds real PII or secrets: treat trawl like Class B (bare on guest only). Do not create a GitHub repo.
- If the check is clean (only false positives in docs, or no hits): OWNER ACTION creates a GitHub private repo under the owner's account (browser), then:

```bash
# SHELL: bash on GUEST after owner creates empty private repo yomi202703/trawl
cd "$HOME/Projects/trawl"
git remote add origin git@github.com:yomi202703/trawl.git
# or https://github.com/yomi202703/trawl.git
git push -u origin --all
git push --tags || true
```

Until OWNER ACTION finishes GitHub creation, keep trawl as rsynced local-only (still safe; Mac copy remains).

- VERIFY (clean GitHub path): `git ls-remote origin` returns heads.
- VERIFY (bare path if PII found): same as Class B with `~/git-bare/trawl.git`.

---

# 4.6 Restore firstmate `projects/` clones' remotes and MSprimary branch reality

firstmate's `projects/MSprimary` (inside the main checkout) was on `main` on the Mac and does not carry `feat/business-app-mock`. The real work is `$HOME/Projects/MSprimary`.

```bash
# SHELL: bash on GUEST
# Do not delete firstmate/projects/MSprimary without checking firstmate data/projects.md references.
# Add a clear remote from the firstmate clone to the bare hub if it is a full git clone:
if [ -e "$HOME/harness/firstmate/projects/MSprimary/.git" ]; then
  cd "$HOME/harness/firstmate/projects/MSprimary"
  git remote remove origin 2>/dev/null || true
  git remote add origin "$HOME/git-bare/MSprimary.git"
  git fetch origin
  git branch -a | grep feat/business-app-mock || git branch feat/business-app-mock origin/feat/business-app-mock
fi

# Prefer crewmates using Projects/MSprimary or a worktree from the bare repo for real work.
# Document in data if needed (owner-facing note, not required for VERIFY).
```

- VERIFY: `git -C $HOME/Projects/MSprimary branch --list 'feat/business-app-mock'` shows the branch; log tip matches bare.
- STOP CONDITION: firstmate projects clone overwrites Projects/MSprimary. Never rsync projects/MSprimary onto Projects/MSprimary.

---

# 4.7 no-mistakes on the guest

## Facts to state plainly

- `~/.no-mistakes` on the Mac (bare mirrors under `repos/`, sqlite DBs `no-mistakes.db` / `state.sqlite`, daemon sockets, logs) is machine-local.
- It is intentionally NOT transferred.
- Historical pipeline run stats, prior run IDs, and old bare mirror hashes on the Mac are not available on the guest.
- That does not matter for correctness of future gates: no-mistakes re-creates bare mirrors and DB rows on `no-mistakes init`. Lost history is telemetry/UX only, not source code.

Nine repos had a `no-mistakes` remote with a macOS absolute path. Re-init only the three that actually ran pipelines: firstmate, agent-harness, fm-pilot. For the other six, either ignore the broken remote or remove it until first real use.

## 4.7.1 Install no-mistakes on the guest if missing

```bash
# SHELL: bash on GUEST
command -v no-mistakes || echo "NO_MISTAKES_MISSING"
# Install path depends on how the owner ships it (cargo/npm/binary).
# If missing: follow the same install the Mac used (OWNER ACTION if private installer / browser).
no-mistakes doctor || true
```

- STOP CONDITION: binary missing and no install method in earlier plan sections. Park 4.7; source migration can continue.

## 4.7.2 Re-init the three active repos

```bash
# SHELL: bash on GUEST
# Remove stale remote URLs that point at ~/.no-mistakes/...
for repo in \
  "$HOME/harness/firstmate" \
  "$HOME/harness/agent-harness" \
  "$HOME/harness/firstmate/projects/fm-pilot" \
  "$HOME/harness/firstmate/projects/agent-harness"
do
  [ -e "$repo/.git" ] || continue
  git -C "$repo" remote remove no-mistakes 2>/dev/null || true
done

# Init (creates new ~/.no-mistakes/repos/<hash>.git and registers remote)
for repo in \
  "$HOME/harness/firstmate" \
  "$HOME/harness/agent-harness" \
  "$HOME/harness/firstmate/projects/fm-pilot"
do
  [ -e "$repo/.git" ] || { echo "skip missing $repo"; continue; }
  cd "$repo"
  no-mistakes init
  git remote get-url no-mistakes
  # Must be a path under $HOME/.no-mistakes/repos/ on Linux
done
```

If both `~/harness/agent-harness` and `firstmate/projects/agent-harness` exist, init the copy that firstmate actually uses for no-mistakes pipelines (primary working copy is `~/harness/agent-harness`; projects clone may be separate). Prefer init on:

1. `$HOME/harness/firstmate`
2. `$HOME/harness/agent-harness`
3. `$HOME/harness/firstmate/projects/fm-pilot`

- VERIFY:

```bash
# SHELL: bash on GUEST
for repo in "$HOME/harness/firstmate" "$HOME/harness/agent-harness" "$HOME/harness/firstmate/projects/fm-pilot"; do
  echo "==== $repo ===="
  git -C "$repo" remote get-url no-mistakes
  no-mistakes -C "$repo" doctor 2>/dev/null || (cd "$repo" && no-mistakes doctor)
done
# Each no-mistakes URL must start with $HOME/.no-mistakes/repos/ and end with .git
# doctor must not report "not initialized"
```

- STOP CONDITION: `no-mistakes init` wants a daemon or agent binary that is not installed. Install the pipeline agent (grok/claude CLI) per earlier tool-install section; historical stats are still not required.

---

# 4.8 firstmate configuration on the guest

```bash
# SHELL: bash on GUEST
cd "$HOME/harness/firstmate"
mkdir -p config

# backend MUST stay herdr (session multiplexer decision already made)
echo -n "herdr" > config/backend
# VERIFY no trailing newline issues beyond a single optional newline; firstmate reads adapter name tokens.
# Prefer exact:
printf 'herdr\n' > config/backend

# crew-harness: currently unset on Mac -> every worker silently uses claude and burns scarce Claude quota.
# Set to grok as decided.
printf 'grok\n' > config/crew-harness

# Optional: align secondmate-harness if you want secondmates launched with grok too
# (file is primary-only; not inherited into secondmate homes as their own launcher identity)
# printf 'grok\n' > config/secondmate-harness

chmod 644 config/backend config/crew-harness
cat config/backend
cat config/crew-harness
```

Also fix secondmate homes so their inherited copies are correct if they carry their own config files:

```bash
# SHELL: bash on GUEST
for home in \
  "$HOME/.treehouse/firstmate-7bab20/2/firstmate" \
  "$HOME/.treehouse/firstmate-7bab20/4/firstmate"
do
  mkdir -p "$home/config"
  # crew-harness is inherited as a literal file on secondmate homes for their crewmates
  printf 'grok\n' > "$home/config/crew-harness"
  # backend is NOT inherited into secondmate homes per AGENTS.md; secondmates use their own rules.
  # Still ensure primary backend is herdr only on the primary home.
done
```

- VERIFY:

```bash
# SHELL: bash on GUEST
test "$(cat $HOME/harness/firstmate/config/backend)" = "herdr"
test "$(cat $HOME/harness/firstmate/config/crew-harness)" = "grok"
# If firstmate has a harness resolver script:
if [ -x "$HOME/harness/firstmate/bin/fm-harness.sh" ]; then
  "$HOME/harness/firstmate/bin/fm-harness.sh" crew 2>/dev/null || true
fi
```

- STOP CONDITION: file content has Windows CRLF (`herdr\r`). Fix with `printf 'herdr\n' > config/backend` again from a Linux shell, not a Windows editor.

---

# 4.9 What NOT to bring

Do not rsync, scp, or recreate these on the guest:

| Item | Why |
|------|-----|
| `~/.no-mistakes/` from Mac | Machine-local mirrors + sqlite history; re-init instead (4.7) |
| `.lavish/` / lavish-axi artifacts | Mac-side experimental artifacts; gitignored; not required for fleet |
| Chrome / chrome-devtools profiles and CDP state | OS-specific paths; re-auth on guest if a skill needs Chrome |
| macOS `launchd` plists (`~/Library/LaunchAgents/...`) | Not valid on Linux; use systemd user units later if needed |
| macOS Keychain-backed credentials | Cannot export usefully; re-create SSH keys, `gh auth`, API tokens on guest (OWNER ACTION for browser OAuth) |
| `.DS_Store`, `._*` AppleDouble | Noise; excluded in rsync flags |
| Riot / Steam / Windows-only paths | Irrelevant inside guest |
| Full `~/Library` or whole `$HOME` | Will copy secrets, caches, and break paths |

If any of these already landed by mistake:

```bash
# SHELL: bash on GUEST
rm -rf "$HOME/harness/firstmate/.lavish"
find "$HOME/harness" "$HOME/Projects" "$HOME/.treehouse" -name .DS_Store -delete
# Do not delete guest's own ~/.no-mistakes if 4.7 already re-inited; only delete if it is a partial Mac copy:
# rm -rf "$HOME/.no-mistakes"   # only before re-init, if it was accidentally rsynced
```

---

# 4.10 Wire SSH/Tailscale access from guest tools (sanity)

```bash
# SHELL: bash on GUEST
tailscale status
# Must show Mac and phone as peers when they are online.
ssh -o BatchMode=yes -o ConnectTimeout=5 "${USER}@$(tailscale status --json | python3 -c "import sys,json;print(json.load(sys.stdin)['Self']['DNSName'].rstrip('.'))")" 'echo loopback-ok' 2>/dev/null || true
```

Git remotes using `ssh://GUEST...` from the Mac were set in 4.5.3. From abroad, Tailscale must be up on Mac, guest, and phone; no extra port forward.

- STOP CONDITION: guest cannot reach itself or Mac over Tailscale. Fix Tailscale before cutover; bare remotes depend on it for Mac sync.

---

# 4.11 Rollback: return to MacBook-only (guest half-migrated)

If anything in 4.3-4.10 fails or the guest is unusable:

1. Stop using the guest for new commits.
2. On the Mac, confirm local repos still work (they were never deleted):

```bash
# SHELL: bash on MAC
git -C "$HOME/harness/firstmate" worktree list
git -C "$HOME/Projects/MSprimary" status -sb
git -C "$HOME/Projects/ivy" status -sb
# firstmate session on Mac:
# cd "$HOME/harness/firstmate" && bin/fm-session-start.sh
```

3. If you had pushed unique commits only to guest bare repos, pull them back to Mac:

```bash
# SHELL: bash on MAC
for name in MSprimary TDF pdftomd recall personal-recommender; do
  cd "$HOME/Projects/$name"
  git remote get-url guest >/dev/null 2>&1 || continue
  git fetch guest
  git merge --ff-only "guest/$(git branch --show-current)" || git merge "guest/$(git branch --show-current)"
done
```

4. Optional: remove Mac `guest` remotes to avoid accidental pushes to a broken guest:

```bash
# SHELL: bash on MAC
for name in MSprimary TDF pdftomd recall personal-recommender; do
  git -C "$HOME/Projects/$name" remote remove guest 2>/dev/null || true
done
```

5. Guest may be wiped and re-created; Mac remains authoritative. Do not run destructive cleanups on the Mac as part of rollback.

Ordering reminder: Mac authoritative until 4.12 cutover VERIFY passes.

---

# 4.12 Cutover (only after VERIFICATION BLOCK passes)

Cutover means: new agent fleet work starts on the guest; Mac becomes the laptop frontend + fallback.

```bash
# SHELL: bash on MAC
# After verification: optional note file so humans remember
echo "cutover $(date -u +%Y-%m-%dT%H:%M:%SZ) guest=$(ssh ${GUEST_USER}@${GUEST_TS} hostname)" >> "$HOME/migration/manifests/cutover-log.txt"
```

Do not delete Mac checkouts. Do not remove Mac firstmate. Fallback stays complete.

---

# VERIFICATION BLOCK (gate for cutover)

Run all of the following on the guest unless labeled MAC. Every line must pass.

## V1 - Repo presence and critical branches

```bash
# SHELL: bash on GUEST
set -e
test -d "$HOME/harness/firstmate/.git"
test -d "$HOME/harness/agent-harness/.git"
for name in MSprimary TDF pdftomd recall personal-recommender trawl ivy lab_akatsuki_pipeline; do
  test -e "$HOME/Projects/$name/.git"
done

# MSprimary real work branch
git -C "$HOME/Projects/MSprimary" show-ref --verify refs/heads/feat/business-app-mock
git -C "$HOME/Projects/MSprimary" log -1 --oneline feat/business-app-mock

# ivy has the Mac tip (no longer only on laptop disk)
git -C "$HOME/Projects/ivy" log -1 --oneline main

# agent-harness has search-methods or migration safety tip
git -C "$HOME/harness/agent-harness" rev-parse --verify search-methods

echo V1_OK
```

Expected: prints `V1_OK`. Any `test` or `show-ref` failure is V1_FAIL - do not cut over.

## V2 - Fourteen worktrees, all valid

```bash
# SHELL: bash on GUEST
cd "$HOME/harness/firstmate"
LIST=$(git worktree list)
echo "$LIST"
COUNT=$(echo "$LIST" | wc -l | tr -d ' ')
test "$COUNT" -eq 14

# Every listed path must exist and answer git status
git worktree list --porcelain | awk '/^worktree /{print $2}' | while read -r wt; do
  test -d "$wt"
  git -C "$wt" rev-parse --is-inside-work-tree | grep -qx true
  case "$wt" in
    /Users/*) echo "FAIL mac path $wt"; exit 1 ;;
  esac
done

# No mac paths in admin
! grep -R "~" .git/worktrees/*/gitdir
echo V2_OK
```

Expected: `V2_OK`. STOP on count != 14 or any mac path.

## V3 - Secondmate private state intact

```bash
# SHELL: bash on GUEST
test -f "$HOME/.treehouse/firstmate-7bab20/2/firstmate/.fm-secondmate-home"
test -f "$HOME/.treehouse/firstmate-7bab20/4/firstmate/.fm-secondmate-home"
test -d "$HOME/.treehouse/firstmate-7bab20/2/firstmate/data"
test -d "$HOME/.treehouse/firstmate-7bab20/4/firstmate/data"
# consul data should be substantial
SIZE4=$(du -sm "$HOME/.treehouse/firstmate-7bab20/4/firstmate/data" | awk '{print $1}')
test "$SIZE4" -ge 100   # at least 100 MB; Mac measured ~5 GB
echo V3_OK
```

## V4 - Five PII repos round-trip Mac <-> guest

```bash
# SHELL: bash on MAC
# Create a unique probe ref, push to guest, delete locally, fetch back, then clean up.
PROBE="migration-probe-$(date +%Y%m%d%H%M%S)"
for name in MSprimary TDF pdftomd recall personal-recommender; do
  cd "$HOME/Projects/$name"
  git update-ref "refs/heads/$PROBE" HEAD
  git push guest "refs/heads/$PROBE:refs/heads/$PROBE"
  git update-ref -d "refs/heads/$PROBE"
  git fetch guest
  git show-ref --verify "refs/remotes/guest/$PROBE" || git ls-remote guest "refs/heads/$PROBE" | grep "$PROBE"
  # cleanup remote probe
  git push guest --delete "$PROBE"
  echo "roundtrip_ok $name"
done
```

```bash
# SHELL: bash on GUEST
# Also pull from bare into working copy
for name in MSprimary TDF pdftomd recall personal-recommender; do
  git --git-dir="$HOME/git-bare/${name}.git" rev-parse --is-bare-repository | grep -qx true
  git -C "$HOME/Projects/$name" fetch origin 2>/dev/null || git -C "$HOME/Projects/$name" fetch bare 2>/dev/null || true
  git -C "$HOME/Projects/$name" status -sb >/dev/null
  echo "guest_ok $name"
done
echo V4_OK
```

Expected: five `roundtrip_ok` lines on Mac and `V4_OK` on guest.

## V5 - firstmate config

```bash
# SHELL: bash on GUEST
grep -qx 'herdr' "$HOME/harness/firstmate/config/backend"
grep -qx 'grok' "$HOME/harness/firstmate/config/crew-harness"
echo V5_OK
```

## V6 - no-mistakes re-init (three repos)

```bash
# SHELL: bash on GUEST
for repo in "$HOME/harness/firstmate" "$HOME/harness/agent-harness" "$HOME/harness/firstmate/projects/fm-pilot"; do
  url=$(git -C "$repo" remote get-url no-mistakes)
  echo "$repo -> $url"
  case "$url" in
    "$HOME"/.no-mistakes/repos/*.git) ;;
    *) echo "FAIL bad no-mistakes url $url"; exit 1 ;;
  esac
  case "$url" in
    /Users/*) echo "FAIL still mac path"; exit 1 ;;
  esac
done
echo V6_OK
```

## V7 - `bin/fm-session-start.sh` completes on the guest

```bash
# SHELL: bash on GUEST inside a Herdr (or interactive) session as the guest user
cd "$HOME/harness/firstmate"
# Herdr must be the session backend already (config/backend=herdr).
# Run session start; it must exit 0 and print the lock/bootstrap/digest sequence.
bin/fm-session-start.sh 2>&1 | tee "$HOME/migration/manifests/fm-session-start-guest.log"
echo EXIT:${PIPESTATUS[0]}
```

- VERIFY:
  - Exit code 0 (`EXIT:0`).
  - Log contains evidence of lock acquisition and bootstrap (script is composed of `fm-lock.sh`, `fm-bootstrap.sh`, `fm-wake-drain.sh` - look for their normal success output, not a traceback).
  - No fatal error about missing worktrees or missing `data/secondmates.md` homes.
- STOP CONDITION: non-zero exit, or lock held by a dead Mac hostname path. Clear stale lock only with firstmate's documented lock recovery (`fm-lock.sh` help / AGENTS.md), never by deleting random state files blindly.

```bash
# SHELL: bash on GUEST
# Quick re-check after session start
git -C "$HOME/harness/firstmate" worktree list | wc -l   # 14
echo V7_OK
```

## V8 - Mac still intact (fallback)

```bash
# SHELL: bash on MAC
git -C "$HOME/harness/firstmate" worktree list | wc -l   # still 14
test -d "$HOME/Projects/MSprimary"
test -f "$HOME/harness/firstmate/config/backend"
echo V8_OK
```

---

# Pass criteria for SECTION 4

All of V1-V8 print their `V*_OK` (and V4 round-trips). Only then may step 4.12 cutover run.

If any V fails: execute 4.11 rollback posture (Mac authoritative), fix the failed step, re-run VERIFY from V1.

---

# OWNER ACTION checklist (human-only items in this section)

1. Mac: interactive SSH host-key accept to guest if BatchMode fails (4.3.1).
2. Mac: GitHub / Bitbucket auth if pushes fail (4.1.3).
3. Guest: `gh auth login` or deploy keys for GitHub fetch/push (browser OAuth) (4.5 Class A).
4. Guest: create GitHub private `trawl` only after clean PII check (4.5 Class C).
5. Guest: any API tokens previously in Mac Keychain must be re-created in guest secret storage (not transferred).
6. Optional: install Homebrew rsync 3.x on Mac if only Apple rsync 2.x is present (4.2).

---

# Step index (for merging into the full plan)

| Step | Host | Summary |
|------|------|---------|
| 4.0 | Guest / Windows via SSH | Preconditions, free space, path discovery |
| 4.1 | Mac | Preflight, commit/stash, push, bundles, manifest |
| 4.2 | Decision | rsync-over-SSH primary; bundles insurance |
| 4.3 | Mac -> Guest | Bulk rsync of firstmate, treehouse, Projects, manifests |
| 4.4 | Guest | `git worktree repair` for 14 worktrees; secondmate private data |
| 4.5 | Guest + Mac | Class A remotes; Class B bare PII hub; Class C trawl check |
| 4.6 | Guest | MSprimary branch reality vs firstmate projects clone |
| 4.7 | Guest | no-mistakes re-init for 3 repos; history not migrated |
| 4.8 | Guest | `config/backend=herdr`, `config/crew-harness=grok` |
| 4.9 | All | Explicit do-not-bring list |
| 4.10 | Guest | Tailscale sanity for remotes |
| 4.11 | Mac | Rollback to Mac-only |
| 4.12 | Mac note | Cutover only after VERIFY |
| V1-V8 | Both | Hard gate before cutover |
