# SECTION 8: UNTRACKED DATA, WHAT TO DISCARD, AND THE CUTOVER

Audience: Claude Code agent executing on Windows against the Ubuntu LTS guest
`agent-fleet` (user `agent`), plus Mac-side steps that must run on the MacBook.
Every command block states its shell and host.

This section owns three things nobody else owns:

- (a) large untracked working directories in `$HOME` that are not the git repositories
  section 04 already moves
- (b) an explicit discard list and a four-bucket classification of every remaining
  `$HOME` entry named in the brief
- (c) the cutover: ordered sequence from "MacBook is authoritative" to "guest is
  authoritative", with a rollback available after every step

Sections 01-05 must already have passed their gates. Section 06 owns `~/.claude`.
Section 07 owns shell/toolchain config and `~/dotfiles`. Section 04 owns
`~/Projects`, the 14 firstmate worktrees under `~/.treehouse/firstmate-*`,
`~/harness` (firstmate, agent-harness), `~/.no-mistakes`, and the five known PII
repos. Do not re-do their work; reconcile with their manifests.

Canonical values (from `00-README.md`):

| Thing | Value |
| --- | --- |
| Guest hostname / VM name | `agent-fleet` |
| Guest Linux user | `agent` |
| MacBook SSH alias | `agent-fleet` |
| PII bare remotes on guest | `$HOME/git-bare/<name>.git` |
| Migration manifests | Mac `$HOME/migration/manifests/`, guest `$HOME/migration/manifests/` |

Discover once if not already known:

```bash
# SHELL: bash on MAC
GUEST_USER=agent
GUEST_TS=$(tailscale status --json | python3 -c "import sys,json; d=json.load(sys.stdin); peers=d.get('Peer',{});
[print(p['DNSName'].rstrip('.')) for p in peers.values() if 'agent' in (p.get('HostName') or '').lower() or 'agent-fleet' in (p.get('DNSName') or '').lower()]")
# If multiple lines, pick the guest MagicDNS (*.ts.net). Prefer full DNSName over short name.
echo "GUEST_TS=$GUEST_TS"
REMOTE="${GUEST_USER}@${GUEST_TS}"
```

Measured Mac state (2026-07-28, treat as verified fact for this plan; re-measure if the
owner waited days):

| Path | Size | Notes |
| --- | --- | --- |
| `~/research` | 9.5 GB | NOT a git repository at top level |
| `~/Projects` | 5.9 GB | section 04 |
| `~/.treehouse` | 5.7 GB | 61 entries + `update-check.json` (brief said 64) |
| `~/.claude` | 3.1 GB | section 06 |
| `~/harness` | 2.3 GB | section 04 / 06 |
| `~/preprocessed` | 843 MB | 120 entries (brief said 123) |
| `~/.no-mistakes` | 82 MB | section 04: machine-local, re-init |
| `~/ai-wiki` | 45 MB | git, remote `https://github.com/yomi202703/ai-wiki.git` |
| `~/personal-ops` | 25 MB | git, NO remote, single disk |
| `~/colibri` | 4.2 MB | third-party, re-clonable |
| `~/handoff` | 24 KB | small skill dogfood |
| `~/ivy-worktrees` | 12 KB | empty stubs |
| `~/escape-test.md` | symlink | `-> /etc/hosts`; do not carry |

---

# 8.0 Preconditions and free-space check

```bash
# SHELL: bash on GUEST (via ssh agent@agent-fleet or Windows SSH)
whoami                          # expect: agent
df -h "$HOME"
# Need headroom beyond section 04's 40G: section 08 may add personal-ops (~25M),
# ai-wiki (~45M), selective research (default 0; worst case ~3.5G active projects
# without raw clones), handoff, AGENTS.md. Re-check after 8.1 decisions.
mkdir -p "$HOME/migration/manifests" "$HOME/git-bare" "$HOME/research"
```

- VERIFY: `df -h "$HOME"` still shows at least 30G free after sections 04-07 completed.
- STOP CONDITION: under 20G free. Expand the VirtualBox disk before any bulk rsync in this section.
- ROLLBACK POINT R0: nothing in this section has been transferred yet. Guest state from 04-07 remains. Mac unchanged.

Expected time: 2 minutes.

---

# 8.1 Triage procedure for `~/research` (9.5 GB, no top-level git)

This is the single biggest unknown in the migration. Do not rsync the whole tree by default.

## 8.1.1 Characterise first (Mac only)

```bash
# SHELL: bash on MAC
MANIFEST_DIR="$HOME/migration/manifests"
mkdir -p "$MANIFEST_DIR"
STAMP=$(date +%Y%m%dT%H%M%S)
REPORT="$MANIFEST_DIR/research-characterise-$STAMP.txt"

{
  echo "# research characterisation $STAMP"
  echo "## top-level sizes"
  du -sh "$HOME/research"/* 2>/dev/null | sort -hr
  echo
  echo "## mtimes of top-level entries"
  find "$HOME/research" -maxdepth 1 -mindepth 1 -exec stat -f '%Sm %N' -t '%Y-%m-%d' {} \;
  echo
  echo "## nested git roots (owner projects vs third-party clones)"
  find "$HOME/research" -name .git -type d 2>/dev/null
  echo
  echo "## largest second-level dirs"
  du -sh "$HOME/research"/*/* 2>/dev/null | sort -hr | head -40
  echo
  echo "## file counts by top-level"
  for d in "$HOME/research"/*; do
    [ -d "$d" ] || continue
    printf '%s\t files=%s\n' "$(basename "$d")" "$(find "$d" -type f 2>/dev/null | wc -l | tr -d ' ')"
  done
} | tee "$REPORT"

# Measured 2026-07-28 baseline (re-run still required; numbers drift):
# 6.0G  cleanup/          quarantine of home caches (miniforge3, Library tree)
# 1.6G  gh/               gh-seek style campaigns; screen/ and trees/ are third-party clones
# 869M  streaming-fast-output/  owner research project + raw/clones
# 576M  token-frugality/        owner research project + raw/clones
# 231M  realtime-generation/
#  99M  agent-experience/
#  63M  models/
# 4.9M  arxiv/
# 3.1M  mm-full-ft/
# small: gh-pulse, x-pulse, hn-pulse
```

## 8.1.2 Classify regenerable vs precious

```bash
# SHELL: bash on MAC
# For each nested git that is a third-party clone under raw/ or screen/ or trees/:
# regenerable = has a remote that is not the owner's, or is clearly a vendored screen clone.
# precious = owner-authored STATUS/TODO/methods/sources/report with no remote, or dirty local-only work.

find "$HOME/research" -name .git -type d 2>/dev/null | while read -r g; do
  root=$(dirname "$g")
  echo "==== $root ===="
  git -C "$root" remote -v 2>/dev/null || echo "(no remote command ok)"
  git -C "$root" status -sb 2>/dev/null | head -5
  # Heuristic tags:
  case "$root" in
    */raw/clones/*|*/screen/*|*/trees/*)
      echo "TAG: regenerable-third-party-clone"
      ;;
    *)
      echo "TAG: owner-project-candidate"
      ;;
  esac
done | tee "$MANIFEST_DIR/research-git-tags-$STAMP.txt"
```

Regenerable mass (do not cross the wire by default):

| Subtree | Why regenerable |
| --- | --- |
| `research/cleanup/quarantine-2026-07-23/` (~6.0G) | Home-cache quarantine from 2026-07-23 triage; not live research. Keep on Mac disk or external archive; never on the always-on guest. |
| `research/gh/*/screen/`, `research/gh/*/trees/` (~1.4G+) | Third-party clones harvested during gh-seek campaigns; re-fetchable from GitHub if a campaign resumes. |
| `research/*/raw/clones/` | Same: third-party sources for literature work. Re-clone from remotes when needed. |

Precious / working (decide per project in 8.1.4):

| Subtree | Notes |
| --- | --- |
| `agent-experience/`, `mm-full-ft/`, `streaming-fast-output/`, `token-frugality/`, `realtime-generation/` | Local git roots, mostly no remote. Contain STATUS, methods, sources, reports, verdicts. The bulk is often `raw/`. |
| `models/`, `arxiv/`, pulse dirs | Small; carry only if still referenced by an active TODO. |
| Top-level governance files if any | STATUS, TODOs inside project dirs. |

## 8.1.3 PII check for research (check, do not guess)

`~/research` is literature and tool-method work, not client delivery. Still run a concrete scan before any path is allowed near GitHub or an unencrypted offsite copy.

```bash
# SHELL: bash on MAC
STAMP=$(date +%Y%m%dT%H%M%S)
PII_OUT="$HOME/migration/manifests/research-pii-scan-$STAMP.txt"

# 1) Filename heuristics (company / person / credential shaped)
find "$HOME/research" -type f \( \
  -iname '*credential*' -o -iname '*secret*' -o -iname '*.pem' -o -iname '*.env' \
  -o -iname '*顧客*' -o -iname '*個人*' -o -iname '*client-data*' -o -iname '*PII*' \
\) -not -path '*/.git/*' 2>/dev/null | tee "$PII_OUT"

# 2) Content heuristics on owner-authored text only (skip raw clones / quarantine)
# Keep scope tight so third-party repos do not flood the report with false positives.
rg -n --hidden \
  --glob '!.git' \
  --glob '!**/raw/clones/**' \
  --glob '!**/screen/**' \
  --glob '!**/trees/**' \
  --glob '!**/quarantine-*/**' \
  -e '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' \
  -e 'AKIA[0-9A-Z]{16}' \
  -e '-----BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----' \
  -e '\b\d{3}-\d{2}-\d{4}\b' \
  -e 'api[_-]?key\s*[:=]\s*['\''"][^'\''"]{8,}' \
  "$HOME/research" 2>/dev/null | head -200 | tee -a "$PII_OUT" || true

# 3) Optional: if leak_scan.sh is on PATH (section 07 / leak-check skill)
if [ -x "$HOME/.claude/skills/leak-check/leak_scan.sh" ]; then
  # Scan only owner project roots, not the 6G quarantine
  for d in agent-experience mm-full-ft streaming-fast-output token-frugality realtime-generation; do
    [ -d "$HOME/research/$d" ] || continue
    echo "==== leak_scan $d ====" | tee -a "$PII_OUT"
    (cd "$HOME/research/$d" && bash "$HOME/.claude/skills/leak-check/leak_scan.sh" --tracked 2>/dev/null) | tee -a "$PII_OUT" || true
  done
fi

wc -l "$PII_OUT"
```

Decision rule after the scan:

- Hits that are real secrets or real personal data: that subtree is PRIVATE. Do not put it on GitHub. Prefer archive-on-Mac or Google Drive (company vault) over the guest if the guest does not need it for unattended runs.
- Hits that are only third-party code words (`customer-service` in a cloned tutorial): ignore after confirming path is under `screen/`, `trees/`, or `raw/clones/`.
- Clean owner projects: still not required on the guest unless an unattended job reads them.

Expected baseline (2026-07-28): no company-client document names under `research/` itself. Company manuals live under `~/preprocessed` (handled in 8.4), not under research.

## 8.1.4 Decision rule: move / archive-in-place-on-Mac / discard

For each top-level entry under `~/research`, apply exactly one:

```structure
┌ characterise (8.1.1-8.1.3)
│
├─ quarantine / third-party screen|trees|raw/clones
│     └─ DISCARD-from-transfer (leave on Mac disk; optional later external archive)
│
├─ owner project with active STATUS/TODO the guest must run unattended
│     └─ MOVE selective: rsync project minus raw/clones (or whole project if <100M)
│
├─ owner project still useful, guest does not need unattended
│     └─ ARCHIVE-IN-PLACE on Mac (default). Optional: tar.gz to Google Drive later
│
└─ known dead (empty pulse, abandoned experiment, confirmed by owner)
      └─ DISCARD (delete only with OWNER ACTION; agent never deletes research)
```

Default posture (recommended, justify):

- Default is ARCHIVE-IN-PLACE on the Mac, not MOVE to the guest.
- Justification:
  - An always-on agent host needs code, harness, PII working copies, and persona state. It does not need 9.5 GB of literature campaigns, third-party screen trees, and a 6 GB home-cache quarantine.
  - The company's canonical long-term store for business material is already Google Drive. Research literature is closer to "reference archive" than "fleet runtime".
  - Transferring 9.5 GB over Tailscale is slow, fills guest disk, and raises the cost of every backup and snapshot of the VM.
  - Regenerable clones can be re-fetched when a campaign resumes; the owner STATUS/methods/sources trees are small enough to move later in one afternoon if a real unattended job needs them.
- Selective MOVE exception (only if an unattended guest job will read them during travel): rsync the owner project without `raw/clones`, `screen`, `trees`:

```bash
# SHELL: bash on MAC
# EXAMPLE only after OWNER ACTION names the project list, e.g. streaming-fast-output
# Replace PROJECT with a real directory name under ~/research.
PROJECT=streaming-fast-output
rsync -aH --info=stats2 \
  --exclude '.git/objects/pack/*.tmp' \
  --exclude 'raw/clones/' \
  --exclude 'screen/' \
  --exclude 'trees/' \
  --exclude '.DS_Store' \
  "$HOME/research/${PROJECT}/" \
  "${REMOTE}:research/${PROJECT}/"
```

- DISCARD-from-transfer (agent leaves files on Mac; does not delete) is correct for:
  - `research/cleanup/` entire tree
  - all `screen/`, `trees/`, `raw/clones/` under `research/gh` and project `raw/`
- Hard delete of research is always OWNER ACTION. The agent never `rm -rf ~/research`.

## 8.1.5 Optional cold archive (not guest, not required for cutover)

If the owner wants research off the laptop disk later:

```bash
# SHELL: bash on MAC
# Safer two-step: create archive locally, verify, then OWNER ACTION uploads to Google Drive.
ARCHIVE="$HOME/migration/manifests/research-cold-$(date +%Y%m%d).tar.gz"
# Exclude the 6G quarantine unless the owner explicitly wants it
tar -czf "$ARCHIVE" \
  --exclude 'research/cleanup/quarantine-2026-07-23' \
  -C "$HOME" research
ls -lh "$ARCHIVE"
shasum -a 256 "$ARCHIVE" | tee "$HOME/migration/manifests/research-cold.sha256"
```

- OWNER ACTION: upload the tarball to the company Google Drive (or an external disk). Do not put company-adjacent material on a public bucket.
- The guest is not the right cold archive. VirtualBox VDI growth is a poor substitute for Drive.

## 8.1.6 Record the research decision

```bash
# SHELL: bash on MAC
DEC="$HOME/migration/manifests/research-decision.txt"
cat > "$DEC" <<'EOF'
# research transfer decision
# date: fill with date -u
# default_posture: ARCHIVE_IN_PLACE_ON_MAC
# move_list: (empty unless owner names projects)
# discard_from_transfer: cleanup/, **/raw/clones/, **/screen/, **/trees/
# hard_delete: none (owner only)
EOF
date -u +%Y-%m-%dT%H:%M:%SZ >> "$DEC"
# If owner names MOVE projects, append them:
# echo "move_list: streaming-fast-output token-frugality" >> "$DEC"
cat "$DEC"
```

- VERIFY: `research-decision.txt` exists and `move_list` is either empty or names real directories under `~/research`.
- ROLLBACK POINT R1: only characterisation files written under `~/migration/manifests/`. No guest payload yet for research.

Expected time: 15-40 minutes (scan + owner decision). Transfer of selective MOVE projects: 5-30 minutes depending on size.

---

# 8.2 `~/personal-ops` and `~/ai-wiki`

## 8.2.1 `~/personal-ops` (25 MB, no remote, single disk)

Facts:

- Git repo, no `origin`. Exists on exactly one disk today.
- Frozen 2026-07-23 for most paths (`FROZEN.md`). Live writers remain:
  - `30-reviews/self-model/` (`self-model` skill)
  - `90-system/harness/` (`self-harness` skill)
- Contains session telemetry cursors, daily reviews, self-model features, ideas. This is personal operational history, not client PII in the MSprimary sense, but it is personal data and must not go to a public GitHub repo.

### PII / personal-data check (required before choosing a remote)

```bash
# SHELL: bash on MAC
STAMP=$(date +%Y%m%dT%H%M%S)
OUT="$HOME/migration/manifests/personal-ops-pii-$STAMP.txt"
cd "$HOME/personal-ops"

{
  echo "# personal-ops PII scan $STAMP"
  git status -sb
  git remote -v || true
  echo "## high-risk names"
  find . -type f \( -iname '*credential*' -o -iname '*.pem' -o -iname '*secret*' -o -iname '*.env' \) -not -path './.git/*'
  echo "## content heuristics (first 200 hits)"
  rg -n --hidden --glob '!.git' \
    -e '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' \
    -e 'AKIA[0-9A-Z]{16}' \
    -e '-----BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----' \
    -e 'api[_-]?key\s*[:=]\s*['\''"][^'\''"]{8,}' \
    -e 'password\s*[:=]\s*['\''"][^'\''"]+' \
    . 2>/dev/null | head -200 || true
  if [ -x "$HOME/.claude/skills/leak-check/leak_scan.sh" ]; then
    bash "$HOME/.claude/skills/leak-check/leak_scan.sh" --tracked 2>/dev/null || true
  fi
} | tee "$OUT"
```

Routing rule:

- Default (recommended): treat as PRIVATE personal data. Same private bare-repo route section 04 uses for the five PII repos. Do NOT create a GitHub repository for personal-ops.
- Only if the scan is empty of real secrets AND the owner explicitly wants a private GitHub repo: OWNER ACTION creates `yomi202703/personal-ops` as private, then push. Still never public.
- Measured content includes self-model observations and session-derived reviews: private bare on guest is the correct default even when no client names appear.

### Commit dirt, then transfer via bare hub

```bash
# SHELL: bash on MAC
cd "$HOME/personal-ops"
git status -sb
# Prefer an honest commit of migration snapshot; do not discard live self-model/self-harness dirt.
if [ -n "$(git status --porcelain)" ]; then
  git add -A
  git commit -m "wip: pre-migration snapshot $(date +%Y-%m-%d)" || true
fi
# Insurance bundle (single-disk repo)
mkdir -p "$HOME/migration/manifests/bundles"
git bundle create "$HOME/migration/manifests/bundles/personal-ops-all.bundle" --all
git bundle verify "$HOME/migration/manifests/bundles/personal-ops-all.bundle"
```

```bash
# SHELL: bash on GUEST
mkdir -p "$HOME/git-bare"
git init --bare "$HOME/git-bare/personal-ops.git"
# Ensure receive.denyCurrentBranch is irrelevant (bare has no worktree)
git --git-dir="$HOME/git-bare/personal-ops.git" config http.receivepack false
```

```bash
# SHELL: bash on MAC
cd "$HOME/personal-ops"
git remote remove guest 2>/dev/null || true
# Prefer SSH over Tailscale MagicDNS
git remote add guest "ssh://${GUEST_USER}@${GUEST_TS}/home/${GUEST_USER}/git-bare/personal-ops.git"
git push guest --all
git push guest --tags || true
```

```bash
# SHELL: bash on GUEST
# Working copy for skills that write here
if [ ! -d "$HOME/personal-ops/.git" ]; then
  git clone "$HOME/git-bare/personal-ops.git" "$HOME/personal-ops"
else
  git -C "$HOME/personal-ops" remote set-url origin "$HOME/git-bare/personal-ops.git"
  git -C "$HOME/personal-ops" fetch origin
  git -C "$HOME/personal-ops" checkout main 2>/dev/null || git -C "$HOME/personal-ops" checkout master
  git -C "$HOME/personal-ops" pull --ff-only origin HEAD || true
fi
# Working copy origin is the bare hub, not GitHub
git -C "$HOME/personal-ops" remote -v
```

- VERIFY:
  - Mac: `git ls-remote guest` shows `main` (or `master`).
  - Guest: `test -d ~/personal-ops/.git` and `git -C ~/personal-ops log -1 --oneline` matches Mac tip.
  - No `github.com` remote on either side for personal-ops unless OWNER ACTION overrode with private GitHub.
- STOP CONDITION: push fails on auth. Fix SSH to guest; do not open a public GitHub repo as a workaround.
- ROLLBACK POINT R2: Mac personal-ops still complete. Guest bare and clone can be removed with `rm -rf ~/git-bare/personal-ops.git ~/personal-ops` on the guest.

Expected time: 10-20 minutes.

## 8.2.2 `~/ai-wiki` (45 MB, has remote)

Facts:

- Remote: `https://github.com/yomi202703/ai-wiki.git`
- Measured: `main` ahead of origin by 2, with local dirt in exercises and `_dev/`
- Content: educational wiki (cards, exercises, narratives). Not client PII.

```bash
# SHELL: bash on MAC
cd "$HOME/ai-wiki"
git status -sb
git remote -v
# Light PII sanity (should be clean educational content)
rg -n --glob '!.git' -e 'AKIA[0-9A-Z]{16}' -e '-----BEGIN .*PRIVATE KEY-----' . || true

# Commit dirt on a migration snapshot if needed
if [ -n "$(git status --porcelain)" ]; then
  git add -A
  git commit -m "wip: pre-migration snapshot $(date +%Y-%m-%d)" || true
fi

# Push to existing GitHub remote (Class A public-or-private already owned by owner)
git push -u origin HEAD || {
  echo "PUSH_FAILED: create safety branch"
  git branch "migration/mac-$(date +%Y%m%d)" HEAD
  git push -u origin "migration/mac-$(date +%Y%m%d)"
}
```

```bash
# SHELL: bash on GUEST
# Clone from GitHub (preferred) so the guest is not a second unique history
if [ ! -d "$HOME/ai-wiki/.git" ]; then
  git clone https://github.com/yomi202703/ai-wiki.git "$HOME/ai-wiki"
fi
cd "$HOME/ai-wiki"
git fetch origin
git checkout main
git pull --ff-only origin main || git pull --ff-only origin "migration/mac-$(date +%Y%m%d)" || true
git log -1 --oneline
# If Mac still has unpushed commits only (push failed): rsync as fallback
```

Fallback if GitHub push is blocked (OWNER ACTION for auth):

```bash
# SHELL: bash on MAC
rsync -aH --delete --exclude '.DS_Store' \
  "$HOME/ai-wiki/" "${REMOTE}:ai-wiki/"
```

Then on the guest set origin back to GitHub once auth works:

```bash
# SHELL: bash on GUEST
git -C "$HOME/ai-wiki" remote set-url origin https://github.com/yomi202703/ai-wiki.git
```

- VERIFY: guest `git -C ~/ai-wiki rev-parse HEAD` equals Mac HEAD after push/clone.
- ROLLBACK POINT R3: Mac ai-wiki untouched as authoritative until cutover. Guest clone can be deleted.

Expected time: 5-15 minutes.

---

# 8.3 `~/.treehouse` rest-of-pool (not the 14 firstmate worktrees)

Section 04 already transfers and repairs:

- `~/.treehouse/firstmate-7bab20/` (measured 5.1G; slot 4 secondmate data ~5.0G - precious)
- `~/.treehouse/firstmate-b7e6f3/` (measured 42M)

This section covers everything else in the pool.

## 8.3.1 Inventory the rest

```bash
# SHELL: bash on MAC
STAMP=$(date +%Y%m%dT%H%M%S)
{
  echo "# treehouse rest inventory $STAMP"
  du -sh "$HOME/.treehouse"/* 2>/dev/null | sort -hr
  echo
  echo "## exclude firstmate forests (section 04)"
  du -sh "$HOME/.treehouse"/* 2>/dev/null | grep -v firstmate- | sort -hr
  echo
  echo "## entry count"
  ls -1 "$HOME/.treehouse" | wc -l
} | tee "$HOME/migration/manifests/treehouse-rest-$STAMP.txt"
```

Measured 2026-07-28 (non-firstmate):

| Entry | Size | Nature |
| --- | --- | --- |
| `agent-harness-dd5cf5` | 351M | pool of agent-harness worktrees |
| `lab_akatsuki_pipeline-63ed71` | 83M | pool |
| `agent-swarm-846798` | 59M | pool |
| `TDF-73f81b` | 4.1M | pool (PII parent exists) |
| `MSprimary-457681` | 2.8M | pool (PII parent exists) |
| `project-*`, `scratch-project-*`, `fm-pilot-bad6b8`, `requirements-agent-*` | mostly 12K-100K | empty or tiny slots |
| `update-check.json` | tiny | treehouse metadata |

## 8.3.2 Regenerable?

Yes for the non-firstmate pool, with one nuance:

- Treehouse worktrees are pre-warmed checkouts of a parent repository. They are recreated with `treehouse` against a local parent clone that already exists on the guest after section 04 (`~/harness/agent-harness`, `~/Projects/*`, etc.).
- They do not hold unique history the parent lacks, except:
  - uncommitted dirty files inside a leased worktree
  - firstmate secondmate private `data/` (already section 04; not regenerated)

```bash
# SHELL: bash on MAC
# Detect dirt inside non-firstmate treehouse worktrees before deciding to skip copy
for pool in "$HOME/.treehouse"/*; do
  base=$(basename "$pool")
  case "$base" in firstmate-*|update-check.json) continue ;; esac
  [ -d "$pool" ] || continue
  find "$pool" -maxdepth 3 -type d -name .git -prune -o -type d -print 2>/dev/null | head -1 >/dev/null
  # For each nested checkout that is a git worktree or clone:
  find "$pool" -name .git 2>/dev/null | while read -r g; do
    root=$(dirname "$g")
    # .git may be a file (worktree) or directory
    if [ -n "$(git -C "$root" status --porcelain 2>/dev/null)" ]; then
      echo "DIRTY $root"
      git -C "$root" status -sb | head -5
    fi
  done
done | tee "$HOME/migration/manifests/treehouse-rest-dirty.txt"
```

- If `treehouse-rest-dirty.txt` is empty: regenerate on the guest; do not rsync 0.5G+ of pool.
- If dirty paths appear: either commit in the parent repo on the Mac, or rsync only those dirty worktree directories, then regenerate the rest.

## 8.3.3 Recommended procedure: regenerate, do not copy

```bash
# SHELL: bash on GUEST
command -v treehouse
treehouse version || treehouse -v || true
# Parent checkouts must exist (section 04)
test -d "$HOME/harness/agent-harness/.git"
test -d "$HOME/Projects/lab_akatsuki_pipeline/.git" || test -d "$HOME/harness/firstmate/projects/lab_akatsuki_pipeline"
```

Warm only pools the owner actually uses. Do not pre-create dozens of scratch slots.

```bash
# SHELL: bash on GUEST
# Pattern: from the parent repo directory, let treehouse create its pool under ~/.treehouse
# Exact flags depend on the treehouse.toml the owner uses on the Mac. Copy config first if present:

# SHELL: bash on MAC - copy treehouse config only (tiny)
if [ -f "$HOME/.config/treehouse/treehouse.toml" ]; then
  rsync -a "$HOME/.config/treehouse/" "${REMOTE}:.config/treehouse/"
fi
# also check repo-local treehouse.toml
for f in \
  "$HOME/harness/agent-harness/treehouse.toml" \
  "$HOME/harness/firstmate/treehouse.toml"
do
  [ -f "$f" ] && echo "HAS $f"
done
```

```bash
# SHELL: bash on GUEST
# Acquire one worktree to prove the pool works; treehouse creates ~/.treehouse/<pool-id>/ as needed.
cd "$HOME/harness/agent-harness"
# Non-interactive acquire if supported; otherwise status after a manual get in Herdr.
treehouse status || true
# Warm a small pool (example; adjust to owner's treehouse.toml pool size)
# Prefer the same commands the Mac shell history / firstmate docs use.
# If treehouse get is interactive only, OWNER ACTION: run `treehouse get` once inside Herdr.
```

For PII parents (MSprimary, TDF): any new treehouse worktree must point at the guest working copy whose `origin` is `~/git-bare/<name>.git`, never a GitHub remote.

```bash
# SHELL: bash on GUEST
# Prove we did NOT copy the whole non-firstmate forest by accident
if [ -d "$HOME/.treehouse/agent-harness-dd5cf5" ]; then
  echo "pool exists (regenerated or copied)"
  du -sh "$HOME/.treehouse/agent-harness-dd5cf5"
else
  echo "pool absent until first treehouse get - OK"
fi
# firstmate forests from section 04 must still be present
test -d "$HOME/.treehouse/firstmate-7bab20/4/firstmate/data"
```

- Default: do not rsync non-firstmate `~/.treehouse/*`. Saves ~0.5G wire and avoids stale scratch slots.
- Exception: if `treehouse-rest-dirty.txt` lists unique uncommitted work, rsync those paths only, then `git worktree repair` / continue in the parent.
- ROLLBACK POINT R4: Mac treehouse untouched. Guest can `treehouse prune` / `treehouse destroy` regenerated pools without affecting Mac.

Expected time: 5 minutes if regenerating empty; 15-30 minutes if warming agent-harness pool.

---

# 8.4 Classify every remaining `$HOME` entry

Exactly one bucket per row. Section-owned rows are marked so the executor does not double-move.

Buckets:

- CARRY: must cross the wire (rsync or git) in this section or an earlier one
- RECREATE: reinstall or regenerate on the guest
- CLIENT-SIDE: belongs on MacBook or phone; never on the server
- DISCARD: leave behind (do not transfer); reason required
- UNKNOWN: only when confidence is low; includes the exact command the owner runs to resolve

| Path | Size (meas.) | Bucket | Reason / action |
| --- | --- | --- | --- |
| `~/research` | 9.5G | DISCARD (from transfer) by default; selective CARRY only if 8.1 names projects | Archive-in-place on Mac; guest is wrong home for cold literature + 6G quarantine |
| `~/Projects` | 5.9G | CARRY | Section 04 |
| `~/.treehouse/firstmate-*` | ~5.1G | CARRY | Section 04 (includes secondmate data) |
| `~/.treehouse` rest | ~0.5G | RECREATE | Regenerate via treehouse on guest (8.3) |
| `~/.claude` | 3.1G | CARRY (selective) | Section 06 |
| `~/harness` | 2.3G | CARRY | Section 04 / 06 (firstmate, agent-harness, maul-team-mirror) |
| `~/.no-mistakes` | 82M | RECREATE | Section 04: re-init, do not rsync Mac history |
| `~/ai-wiki` | 45M | CARRY | 8.2.2 clone from GitHub after push |
| `~/personal-ops` | 25M | CARRY | 8.2.1 private bare on guest |
| `~/dotfiles` | 728K | CARRY | Section 07 (remote + install) |
| `~/colibri` | 4.2M | RECREATE | Third-party: `git clone https://github.com/JustVugg/colibri.git` if ever needed |
| `~/ivy-worktrees` | 12K | DISCARD | Empty stub dirs; real ivy worktrees live under Projects/treehouse |
| `~/handoff` | 24K | CARRY | Small dogfood registry; rsync whole dir |
| `~/preprocessed` | 843M | DISCARD (from guest transfer) + PRIVATE | Regenerable outputs from pdf-to-md / MinerU style pipelines; names include company compliance manuals (顧客, コンプラ). Canonical source is company Google Drive / original PDFs. Do not put on GitHub. Do not park 843M on the guest unless an unattended job needs a specific subtree (then PRIVATE rsync of that subtree only, OWNER ACTION). |
| `~/AGENTS.md` | 11K | CARRY | Global agent preferences; copy to guest `$HOME/AGENTS.md` |
| `~/.claude/DESIGN-OPINIONS.md` | 10K | CARRY | Section 06 (lives under `~/.claude`) |
| `~/escape-test.md` | symlink | DISCARD | Symlink to `/etc/hosts`; security-test artifact; do not copy |
| `~/.agents` | 52K | RECREATE | Mostly symlinks into `harness/agent-harness/skills`; recreate links after harness lands |
| `~/.bridgespace` | 184K | DISCARD | Local bridge history DB; Mac-session local |
| `~/.cmux` | 24K | DISCARD | Mac terminal multiplexer hooks; guest uses Herdr |
| `~/.cmuxterm` | 86M | DISCARD | Agent turn-diff snapshots for Mac terminal; regenerable / machine-local |
| `~/.consult-cockpit` | 84K | DISCARD | Local session state for a Mac UI |
| `~/.terminal_garden` | 12K | DISCARD | Decorative terminal assets |
| `~/.tabby-claude-state` | 448K / 112 cwd entries | DISCARD | Per-cwd Tabby state on Mac terminals |
| `~/.chrome-devtools-axi` | 12K | DISCARD | Deliberate guest omission (`00-README`); reinstall on demand |
| `~/.lavish-axi` | 8K | DISCARD | Deliberate guest omission |
| `~/.gemini` | 1.7G | CLIENT-SIDE / DISCARD | Gemini/Antigravity IDE state; not fleet runtime. Do not transfer 1.7G |
| `~/.gemini-chrome` | 870M | CLIENT-SIDE | Chrome profile for Gemini; client-side |
| `~/.ivy-app-chrome` | 163M | CLIENT-SIDE | Chrome profile for Ivy app; client-side |
| `~/.copilot` | 8K | RECREATE | Re-auth Copilot on guest only if a tool needs it |
| `~/.cursor` | 518M | CLIENT-SIDE | Cursor IDE on Mac; extensions not for headless guest |
| `~/.factory` | 4K | DISCARD | Tiny settings stub |
| `~/.knode` | 4K | DISCARD | Tiny plans stub |
| `~/.pi` | 2.9M | UNKNOWN | Resolve with command below |
| `~/mineru-test` | 1.6G | DISCARD | Test corpus/output for MinerU; regenerable experiments |
| `~/pi-workspace` | 196K | UNKNOWN | Resolve with command below |
| `~/ivy-e2e-sandbox` | 180K | DISCARD | Sandbox leftovers; not fleet runtime |
| `~/transplant-bundle` | 3.1M | DISCARD | One-shot transplant tarball already consumed |
| `~/chrome-for-testing` | 501M | RECREATE / DISCARD | macOS Chrome for Testing build; wrong arch/OS for Linux guest. Install Linux Chrome for Testing only if a skill needs it |
| `~/Applications` | 302M | CLIENT-SIDE | macOS `.app` bundles (iTerm, Ivy, Sourcetree, Claude URL Handler) |
| `~/go` | 303M | RECREATE | Go module cache (`pkg/`); re-warm with `go build` on guest if Go projects need it |
| `~/harness/maul-team-mirror` | 20M | CARRY | Section 04 class A: has GitHub remote `yomi202703/maul-team-mirror` |
| `~/Library`, `~/Desktop`, `~/Documents`, `~/Downloads`, `~/Movies`, `~/Music`, `~/Pictures`, `~/Public` | various | CLIENT-SIDE | Standard macOS user dirs; never bulk-rsync to guest |

### UNKNOWN resolution commands (owner or Mac agent)

```bash
# SHELL: bash on MAC
# Resolve ~/.pi
du -sh "$HOME/.pi"/* 2>/dev/null
find "$HOME/.pi" -type f | head -40
rg -n "\.pi\b|pi-workspace" "$HOME/.claude/settings.json" "$HOME/AGENTS.md" 2>/dev/null | head
# If nothing references it for fleet work: classify DISCARD.
# If a skill documents it as required state: classify CARRY and add to 8.5 manifest.

# Resolve ~/pi-workspace
find "$HOME/pi-workspace" -maxdepth 3 | head -50
git -C "$HOME/pi-workspace" rev-parse --is-inside-work-tree 2>/dev/null || echo not-git
# If empty experiment: DISCARD. If active agent workspace: CARRY via rsync.
```

Write the resolved bucket into the manifest decision file:

```bash
# SHELL: bash on MAC
echo "pi_bucket=DISCARD_or_CARRY  # fill after UNKNOWN commands" >> "$HOME/migration/manifests/section08-classifications.txt"
echo "pi_workspace_bucket=DISCARD_or_CARRY" >> "$HOME/migration/manifests/section08-classifications.txt"
```

### Explicit discard list (do not transfer)

Leave on Mac; agent must not rsync these to the guest:

1. `~/research/cleanup/` (entire)
2. `~/research/**/raw/clones/`, `**/screen/`, `**/trees/`
3. `~/preprocessed/` (default; company-derived regenerable outputs)
4. `~/.no-mistakes/` (section 04 recreate)
5. `~/.treehouse` non-firstmate pools (recreate)
6. `~/.cmux`, `~/.cmuxterm`, `~/.bridgespace`, `~/.consult-cockpit`, `~/.terminal_garden`, `~/.tabby-claude-state`
7. `~/.chrome-devtools-axi`, `~/.lavish-axi`
8. `~/.gemini`, `~/.gemini-chrome`, `~/.ivy-app-chrome`, `~/.cursor`
9. `~/Applications`, `~/chrome-for-testing`, `~/mineru-test`, `~/transplant-bundle`, `~/ivy-e2e-sandbox`, `~/ivy-worktrees`
10. `~/escape-test.md`
11. `~/colibri` (recreate by clone if needed)
12. Whole `~/Library` and other standard macOS home folders

- OWNER ACTION before hard-deleting anything on the Mac: this plan's DISCARD means "do not transfer", not "delete from the laptop". The Mac stays a full fallback.

---

# 8.5 Consolidated MANIFEST for non-repository material

Section 04 produces `transfer-list-*.txt`, `transfer-sizes-*.txt`, `transfer-sha256-*.txt` for repositories and firstmate treehouse forests. This section produces a sibling manifest that must be reconcilable with it: same directory, same stamp scheme, different filename prefix `s08-`.

## 8.5.1 Build the transfer list (Mac)

```bash
# SHELL: bash on MAC
MANIFEST_DIR="$HOME/migration/manifests"
mkdir -p "$MANIFEST_DIR"
STAMP=$(date +%Y%m%dT%H%M%S)
LIST="$MANIFEST_DIR/s08-transfer-list-$STAMP.txt"
SIZES="$MANIFEST_DIR/s08-transfer-sizes-$STAMP.txt"
HASHES="$MANIFEST_DIR/s08-transfer-sha256-$STAMP.txt"
REMOTE="${GUEST_USER}@${GUEST_TS}"

# Paths this section actually moves. Edit MOVE_RESEARCH to match research-decision.txt.
# Default: no research paths.
MOVE_RESEARCH=()  # e.g. MOVE_RESEARCH=(streaming-fast-output) after OWNER ACTION

{
  echo "# s08 transfer list $STAMP"
  echo "$HOME/personal-ops"
  echo "$HOME/ai-wiki"
  echo "$HOME/handoff"
  echo "$HOME/AGENTS.md"
  # personal-ops bundle insurance
  echo "$HOME/migration/manifests/bundles/personal-ops-all.bundle"
  for p in "${MOVE_RESEARCH[@]}"; do
    echo "$HOME/research/$p"
  done
} | tee "$LIST"

# Directory-level size + fingerprint (same style as section 04: not multi-GB per-file hashes)
: > "$SIZES"
: > "$HASHES"
while read -r path; do
  case "$path" in \#*|'') continue ;; esac
  if [ ! -e "$path" ]; then
    echo "MISSING $path" | tee -a "$SIZES"
    continue
  fi
  du -sh "$path" | tee -a "$SIZES"
  # Fingerprint: sha256 of sorted per-file sha256s (macOS shasum)
  if [ -d "$path" ]; then
    (
      cd "$path" || exit 1
      find . -type f -not -path './.git/objects/*' -not -name '.DS_Store' \
        | LC_ALL=C sort \
        | xargs -0 2>/dev/null
      # Portable loop without xargs -0 dependency issues:
      find . -type f -not -path './.git/objects/*' -not -name '.DS_Store' \
        | LC_ALL=C sort \
        | while IFS= read -r f; do
            shasum -a 256 "$f"
          done \
        | shasum -a 256 \
        | awk -v p="$path" '{print $1"  "p}'
    ) | tee -a "$HASHES"
  else
    shasum -a 256 "$path" | awk -v p="$path" '{print $1"  "p}' | tee -a "$HASHES"
  fi
done < "$LIST"

# Reconciliation note against section 04
{
  echo "# reconcile with section 04"
  echo "# section04_lists: $MANIFEST_DIR/transfer-list-*.txt"
  echo "# section08_lists: $LIST"
  echo "# overlap_rule: no path may appear as CARRY in both with different content fingerprints"
  echo "# section04_owns: Projects harness firstmate-treehouse no-mistakes bundles-for-PII"
  echo "# section08_owns: personal-ops ai-wiki handoff AGENTS.md optional-research"
  ls -1 "$MANIFEST_DIR"/transfer-list-*.txt "$MANIFEST_DIR"/s08-transfer-list-*.txt 2>/dev/null
} | tee "$MANIFEST_DIR/s08-reconcile-$STAMP.txt"
```

If fingerprint generation is too slow on a large selective research tree, fall back to section 04's lighter method:

```bash
# SHELL: bash on MAC
# Lighter fingerprint: size + file count + mtime of newest file
path="$HOME/ai-wiki"
echo "$(du -sk "$path" | awk '{print $1}') $(find "$path" -type f | wc -l | tr -d ' ') $(find "$path" -type f -exec stat -f '%m' {} \; | sort -n | tail -1) $path"
```

## 8.5.2 Execute the transfer

```bash
# SHELL: bash on MAC
STAMP=$(date +%Y%m%dT%H%M%S)
LOGDIR="$HOME/migration/manifests"
REMOTE="${GUEST_USER}@${GUEST_TS}"

# personal-ops: prefer git push to bare (8.2.1). Rsync working tree as belt-and-suspenders:
rsync -aH --info=stats2 --exclude '.DS_Store' \
  "$HOME/personal-ops/" "${REMOTE}:personal-ops/" \
  2>&1 | tee "$LOGDIR/rsync-s08-personal-ops-$STAMP.log"

# ai-wiki: only if not already cloned from GitHub on guest
rsync -aH --info=stats2 --exclude '.DS_Store' \
  "$HOME/ai-wiki/" "${REMOTE}:ai-wiki/" \
  2>&1 | tee "$LOGDIR/rsync-s08-ai-wiki-$STAMP.log"

rsync -aH --info=stats2 \
  "$HOME/handoff/" "${REMOTE}:handoff/" \
  2>&1 | tee "$LOGDIR/rsync-s08-handoff-$STAMP.log"

rsync -aH "$HOME/AGENTS.md" "${REMOTE}:AGENTS.md" \
  2>&1 | tee "$LOGDIR/rsync-s08-agents-md-$STAMP.log"

# Optional research projects from research-decision.txt
# for p in "${MOVE_RESEARCH[@]}"; do
#   rsync -aH --info=stats2 --exclude 'raw/clones/' --exclude 'screen/' --exclude 'trees/' \
#     "$HOME/research/$p/" "${REMOTE}:research/$p/"
# done

# Ship this section's manifests to the guest
rsync -aH "$HOME/migration/manifests/s08-"* "${REMOTE}:migration/manifests/" \
  2>&1 | tee "$LOGDIR/rsync-s08-manifests-$STAMP.log"
```

## 8.5.3 Post-transfer verify fingerprints on guest

```bash
# SHELL: bash on GUEST
MANIFEST_DIR="$HOME/migration/manifests"
# Use the latest s08 list
LIST=$(ls -1t "$MANIFEST_DIR"/s08-transfer-list-*.txt | head -1)
HASHES=$(ls -1t "$MANIFEST_DIR"/s08-transfer-sha256-*.txt | head -1)
echo "using LIST=$LIST"

# Map Mac paths to guest paths
# ~/X -> $HOME/X
while read -r macpath; do
  case "$macpath" in \#*|'') continue ;; esac
  guestpath="$HOME/${macpath#~/}"
  if [ ! -e "$guestpath" ]; then
    echo "MISSING_ON_GUEST $guestpath"
    continue
  fi
  echo "PRESENT $guestpath $(du -sh "$guestpath" | awk '{print $1}')"
done < "$LIST"
```

- VERIFY: no `MISSING` / `MISSING_ON_GUEST` lines for required paths (`personal-ops`, `ai-wiki`, `handoff`, `AGENTS.md`).
- ROLLBACK POINT R5: non-repo payload on guest. Remove with:

```bash
# SHELL: bash on GUEST
# Only if rolling back this section's transfers
rm -rf "$HOME/personal-ops" "$HOME/ai-wiki" "$HOME/handoff" "$HOME/git-bare/personal-ops.git"
rm -f "$HOME/AGENTS.md"
# Do not touch Projects/ harness/ .claude/ from sections 04-07
```

Expected time: 10-40 minutes depending on selective research.

---

# 8.6 THE CUTOVER

Section 04's step 4.12 is a stub that only logs a note after VERIFY. This section owns the real ordered cutover.

Meaning of "authoritative" after cutover:

| Concern | Before cutover | After cutover |
| --- | --- | --- |
| Where the owner starts a coding-agent session | MacBook local Herdr / local claude | Guest via `herdr --remote agent-fleet` (section 05 mode A) |
| Where new commits are made for fleet work | Mac working copies | Guest working copies |
| Where PII repos push | Mac only (or Mac -> guest bare after 4.5) | Guest working copy -> `~/git-bare/*.git`; Mac pulls from `guest` remote when used as fallback |
| MacBook role | Sole workstation | Thin client + complete fallback (not stripped) |
| Phone role | Optional | Remote control / push to guest agents (section 05) |

Parallel-running period: both machines work; neither is exclusively authoritative for new work until the cutover signal. During parallel run, prefer making new commits on one side only per repo per day (see 8.7).

## Ordered sequence

### Step C0 - Confirm prerequisites (all gates green)

Hosts: Mac + guest + Windows as needed.

Checklist (every line must already be true):

- Sections 01-03: Windows always-on, VM autostart, guest toolchain auth
- Section 04: V1-V8 pass (14 worktrees, PII bare round-trip, fm-session-start, Mac intact)
- Section 05: five acceptance drills pass (or the subset required before travel)
- Section 06: persona layer VERIFY pass
- Section 07: shell/toolchain VERIFY pass
- Section 08: 8.1 decision recorded; 8.2 personal-ops + ai-wiki on guest; 8.5 manifest clean

```bash
# SHELL: bash on MAC
test -f "$HOME/migration/manifests/research-decision.txt"
test -d "$HOME/personal-ops/.git"
ssh -o BatchMode=yes agent@${GUEST_TS} 'test -d $HOME/personal-ops/.git && test -d $HOME/ai-wiki/.git && test -f $HOME/AGENTS.md && echo S08_PAYLOAD_OK'
ssh -o BatchMode=yes agent@${GUEST_TS} 'test -d $HOME/harness/firstmate && test -d $HOME/git-bare/MSprimary.git && echo S04_OK'
```

- Expected time: 10 minutes.
- Rollback: R0-R5 as above; stay on Mac.

### Step C1 - Dry-run / parallel-running period (both work, neither exclusive)

Duration: minimum 48 hours of real use, ideally 3-7 days before international travel.

Rules during C1:

1. Start most new agent sessions on the guest (`herdr --remote agent-fleet`).
2. Keep Mac copies intact. Do not delete Mac firstmate or Projects.
3. For GitHub-backed repos: commit on the guest, push to origin; Mac `git pull` before any Mac-side edit.
4. For PII repos: commit on the guest, push to `origin` (bare on guest); Mac only `git fetch guest && git merge` if the owner must work offline on the laptop.
5. Do not treat the Mac as dead. If Tailscale fails, fall back to Mac local work and push to guest bare when connectivity returns.

```bash
# SHELL: bash on MAC - morning attach
herdr --remote agent-fleet
# or: ssh agent-fleet  then herdr
```

Signal that parallel run is healthy (all must pass on each of two separate days):

```bash
# SHELL: bash on GUEST
cd "$HOME/harness/firstmate"
bin/fm-session-start.sh; echo EXIT:$?
git worktree list | wc -l   # 14
# PII bare alive
git --git-dir="$HOME/git-bare/MSprimary.git" rev-parse --is-bare-repository
```

```bash
# SHELL: bash on MAC
# Fallback still boots
test -d "$HOME/harness/firstmate"
test -d "$HOME/Projects/MSprimary"
# Optional: do one small commit on Mac in a throwaway branch and push to guest bare, then delete branch
```

- Expected time: 48 hours to 7 days wall-clock (owner calendar).
- Rollback after C1: stop using guest for new work; Mac already has full trees. Fetch any guest-only commits (8.6 step CR). Do not delete guest yet if you might resume parallel run.

### Step C2 - Guest readiness signal (the exact go/no-go)

The guest becomes eligible to be authoritative only when this file exists and all checks inside print OK:

```bash
# SHELL: bash on GUEST
READY="$HOME/migration/manifests/GUEST_READY_FOR_AUTHORITY.txt"
{
  echo "# guest readiness $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  set -e
  test -d "$HOME/harness/firstmate/.git" && echo "firstmate_ok"
  test "$(git -C "$HOME/harness/firstmate" worktree list | wc -l | tr -d ' ')" -eq 14 && echo "worktrees_14_ok"
  test -f "$HOME/harness/firstmate/config/backend" && grep -qx herdr "$HOME/harness/firstmate/config/backend" && echo "backend_herdr_ok"
  test -d "$HOME/git-bare/MSprimary.git" && echo "pii_bare_ok"
  test -d "$HOME/personal-ops/.git" && echo "personal_ops_ok"
  test -d "$HOME/ai-wiki/.git" && echo "ai_wiki_ok"
  test -f "$HOME/AGENTS.md" && echo "agents_md_ok"
  command -v herdr && echo "herdr_ok"
  command -v claude && echo "claude_ok"
  command -v grok && echo "grok_ok"
  tailscale status >/dev/null && echo "tailscale_ok"
  df -h "$HOME" | tail -1
  echo READY_OK
} | tee "$READY"
```

```bash
# SHELL: bash on MAC - also require section 05 drills already green
test -f "$HOME/migration/manifests/section05-drills-pass.txt" 2>/dev/null \
  || echo "OWNER ACTION: confirm section 05 drills passed; write section05-drills-pass.txt with date"
```

- Go signal: `GUEST_READY_FOR_AUTHORITY.txt` contains `READY_OK` and section 05 drills are recorded pass.
- No-go: any missing test. Stay in C1. Do not flip C3.
- Expected time: 15 minutes.
- Rollback: delete the ready file; continue parallel run. No authority change yet.

### Step C3 - Flip authority (Mac stays complete fallback)

OWNER ACTION: owner consciously accepts guest as primary.

```bash
# SHELL: bash on MAC
STAMP=$(date -u +%Y-%m-%dT%H:%M:%SZ)
echo "cutover $STAMP guest_authoritative=yes" | tee -a "$HOME/migration/manifests/cutover-log.txt"
ssh agent@${GUEST_TS} "echo 'cutover $STAMP guest_authoritative=yes' >> \$HOME/migration/manifests/cutover-log.txt"

# Marker files both sides
echo "guest" > "$HOME/migration/manifests/AUTHORITATIVE_HOST.txt"
ssh agent@${GUEST_TS} 'echo guest > $HOME/migration/manifests/AUTHORITATIVE_HOST.txt'

# Mac shell reminder (non-destructive)
NOTE="$HOME/migration/manifests/READ_ME_AFTER_CUTOVER.txt"
cat > "$NOTE" <<'EOF'
After cutover:
- Start sessions with: herdr --remote agent-fleet
- Do not commit fleet work on the Mac unless Tailscale is down or you are in explicit fallback.
- Before any Mac edit of a repo that also lives on the guest: git fetch && status (see section 8.7).
- Mac copies are fallback, not a second primary.
EOF
cat "$NOTE"
```

What changes in practice:

1. Morning command is `herdr --remote agent-fleet` (not local-only fleet).
2. Commits for firstmate, Projects, personal-ops, ai-wiki happen on the guest.
3. MacBook keeps full trees for offline emergency work and section 05 fallback drills.
4. Phone continues to talk to the guest, not to the sleeping MacBook.

What does not change:

- Mac is not wiped.
- Gaming on Windows is unaffected.
- Google Drive remains canonical for company source documents.

- Expected time: 10 minutes.
- Rollback after C3: see step CR (full written rollback). Authority marker reverts to `mac`.

### Step C4 - Post-cutover soak (24 hours)

Run one real end-to-end task on the guest (named in VERIFICATION BLOCK). Leave Mac closed or asleep for several hours while agents run. Confirm phone can observe.

- Expected time: 24 hours wall-clock.
- Rollback: CR.

### Step CR - Written rollback to MacBook-only (any step)

Use when the guest is wrong, broken, or the owner is abroad and the desktop dies.

1. Stop new work on the guest (if reachable).
2. On the Mac, mark authority:

```bash
# SHELL: bash on MAC
echo "mac" > "$HOME/migration/manifests/AUTHORITATIVE_HOST.txt"
echo "rollback $(date -u +%Y-%m-%dT%H:%M:%SZ) reason=..." >> "$HOME/migration/manifests/cutover-log.txt"
```

3. Pull unique commits from guest bare repos if the guest is reachable:

```bash
# SHELL: bash on MAC
for name in MSprimary TDF pdftomd recall personal-recommender personal-ops; do
  repo="$HOME/Projects/$name"
  [ -d "$repo" ] || repo="$HOME/$name"
  [ -d "$repo/.git" ] || continue
  git -C "$repo" remote get-url guest >/dev/null 2>&1 || continue
  git -C "$repo" fetch guest
  branch=$(git -C "$repo" branch --show-current)
  git -C "$repo" merge --ff-only "guest/$branch" \
    || git -C "$repo" merge "guest/$branch" \
    || echo "MANUAL_MERGE_NEEDED $repo"
done
# GitHub-backed
for repo in "$HOME/Projects/ivy" "$HOME/harness/firstmate" "$HOME/harness/agent-harness" "$HOME/ai-wiki"; do
  [ -d "$repo/.git" ] || continue
  git -C "$repo" fetch origin
  git -C "$repo" status -sb
done
```

4. Start local Mac fleet:

```bash
# SHELL: bash on MAC
cd "$HOME/harness/firstmate"
# Ensure backend still works locally (herdr local or prior Mac backend)
bin/fm-session-start.sh
```

5. Optional: remove `guest` remotes if the guest will be wiped (section 04.11).

6. Do not delete Mac data as part of rollback. Guest may be wiped and re-built from this plan later.

Rollback matrix:

| After step | How to get back to Mac-only |
| --- | --- |
| C0 | Do nothing; Mac already primary |
| C1 | Stop guest sessions; continue on Mac; fetch guest commits if any |
| C2 | Delete ready file; stay on Mac primary |
| C3-C4 | Step CR fully; set AUTHORITATIVE_HOST=mac; fetch guest tips |

---

# 8.7 Drift policy after cutover

Two complete copies now exist. Synchronisation systems (syncthing, continuous rsync daemons, bidirectional git autosync) are rejected: they create silent conflict and PII-exfiltration risk.

Rule (simplest that works):

1. Exactly one authoritative host at a time, recorded in:
   - Mac: `$HOME/migration/manifests/AUTHORITATIVE_HOST.txt`
   - Guest: `$HOME/migration/manifests/AUTHORITATIVE_HOST.txt`
   - Values: `guest` or `mac` only.
2. Edit and commit only on the authoritative host.
3. Before editing on the non-authoritative host (fallback day):
   - Read the marker.
   - `git fetch` from the normal remote (origin or guest bare).
   - `git status -sb` must be clean or only intentional local WIP.
   - Fast-forward merge remote tip before new edits.
4. After fallback work on the Mac, push back to guest bare / GitHub before flipping the marker to `guest` again.

Check (run on Mac at the start of any session that might edit code locally):

```bash
# SHELL: bash on MAC
# Install as a tiny function in section 07 shell config if desired
auth=$(cat "$HOME/migration/manifests/AUTHORITATIVE_HOST.txt" 2>/dev/null || echo mac)
echo "AUTHORITATIVE_HOST=$auth"
if [ "$auth" = "guest" ]; then
  echo "WARN: guest is authoritative. Prefer herdr --remote agent-fleet."
  echo "If you must edit on Mac, fetch first:"
  echo "  for r in Projects/* harness/* personal-ops ai-wiki; do git -C \$HOME/\$r fetch --all 2>/dev/null; done"
fi
```

Weekly drift check (OWNER ACTION or scheduled on Mac when home):

```bash
# SHELL: bash on MAC
# Compare HEADs for key repos; non-zero diff means someone worked on the wrong side without push
ssh agent@${GUEST_TS} 'git -C $HOME/Projects/MSprimary rev-parse HEAD; git -C $HOME/harness/firstmate rev-parse HEAD; git -C $HOME/personal-ops rev-parse HEAD' \
  > /tmp/guest-heads.txt
{
  git -C "$HOME/Projects/MSprimary" rev-parse HEAD
  git -C "$HOME/harness/firstmate" rev-parse HEAD
  git -C "$HOME/personal-ops" rev-parse HEAD
} > /tmp/mac-heads.txt
diff -u /tmp/mac-heads.txt /tmp/guest-heads.txt || echo "DRIFT_DETECTED: fetch/merge before new work"
```

- Never use force-push to "win" a drift fight on PII repos. Merge or cherry-pick deliberately.

---

# 8.8 What this section does NOT solve (residual risk)

State these plainly:

1. Uncommitted work on the guest dies with the Windows host or a VDI corruption. Only frequent commits to bare/GitHub help. This section does not add a second geographic replica of the bare repos.
2. `~/research` default archive-on-Mac means unattended agents cannot read that corpus unless a selective MOVE was done. That is intentional.
3. `~/preprocessed` company manuals are not migrated. If a guest job needs them, the owner must place specific inputs via the private route or Drive download on the guest; this section does not bulk-copy 843M of compliance material onto a VM.
4. `personal-ops` history is single-disk until the bare hub exists; after cutover the guest bare is the hub, but if both Mac and guest diverge without fetch, self-model events can split. The drift check mitigates; it does not eliminate.
5. Regenerated treehouse pools do not restore uncommitted dirt that was never committed on the Mac. 8.3.2 must be run before discarding the idea of a copy.
6. Section 08 does not install Linux Chrome, Cursor, Gemini, or macOS apps. Client-side tools stay client-side.
7. Windows Update forced reboot risk while abroad remains (see `00-README` / section 05). Cutover does not fix Windows.
8. Google Drive is named as the company canonical store; this section does not automate Drive sync.
9. Hard deletion of DISCARD items on the Mac is never performed by the agent. Disk space recovery is OWNER ACTION.
10. If `~/.pi` / `~/pi-workspace` stay UNKNOWN and are later found critical, a second small rsync pass is required; cutover does not wait on them if fleet work does not reference them.

---

# VERIFICATION BLOCK

Run after C3 (or as the gate immediately before declaring cutover complete). Every check prints a clear OK line. Stop and execute step CR if any fail.

## V8.1 - Manifest paths present on guest with matching fingerprints

```bash
# SHELL: bash on GUEST
set -e
LIST=$(ls -1t "$HOME/migration/manifests"/s08-transfer-list-*.txt | head -1)
test -n "$LIST"
while read -r macpath; do
  case "$macpath" in \#*|'') continue ;; esac
  guestpath="$HOME/${macpath#~/}"
  # bundles path maps under migration/
  case "$macpath" in
    */migration/manifests/*) guestpath="$HOME/migration/manifests/$(basename "$macpath")" ;;
  esac
  test -e "$guestpath" || { echo "FAIL missing $guestpath"; exit 1; }
  echo "present $guestpath"
done < "$LIST"
echo V8_1_OK
```

```bash
# SHELL: bash on MAC
# Recompute one fingerprint and compare to stored (example: AGENTS.md exact file hash)
MAC_HASH=$(shasum -a 256 "$HOME/AGENTS.md" | awk '{print $1}')
GUEST_HASH=$(ssh agent@${GUEST_TS} 'sha256sum $HOME/AGENTS.md' | awk '{print $1}')
test "$MAC_HASH" = "$GUEST_HASH"
echo "AGENTS.md match $MAC_HASH"
# personal-ops tips
MAC_TIP=$(git -C "$HOME/personal-ops" rev-parse HEAD)
GUEST_TIP=$(ssh agent@${GUEST_TS} 'git -C $HOME/personal-ops rev-parse HEAD')
test "$MAC_TIP" = "$GUEST_TIP"
echo "personal-ops tip match $MAC_TIP"
echo V8_1B_OK
```

## V8.2 - No PII path was routed to GitHub

```bash
# SHELL: bash on MAC
set -e
# personal-ops must not have a github.com remote unless OWNER overrode in writing
if git -C "$HOME/personal-ops" remote -v | grep -qi github.com; then
  echo "FAIL personal-ops has GitHub remote; expected bare-only unless owner override file exists"
  test -f "$HOME/migration/manifests/OWNER-OVERRIDE-personal-ops-github.txt"
fi
# Five known PII repos + personal-ops: no accidental origin github
for name in MSprimary TDF pdftomd recall personal-recommender; do
  url=$(git -C "$HOME/Projects/$name" remote get-url origin 2>/dev/null || true)
  case "$url" in
    *github.com*) echo "FAIL $name origin is GitHub: $url"; exit 1 ;;
  esac
  echo "pii_origin_ok $name ${url:-none}"
done
```

```bash
# SHELL: bash on GUEST
set -e
git -C "$HOME/personal-ops" remote -v | grep -qi github.com \
  && { test -f "$HOME/migration/manifests/OWNER-OVERRIDE-personal-ops-github.txt" || exit 1; } \
  || echo "personal-ops_no_github_ok"
for name in MSprimary TDF pdftomd recall personal-recommender; do
  url=$(git -C "$HOME/Projects/$name" remote get-url origin 2>/dev/null || true)
  case "$url" in
    *github.com*) echo "FAIL guest $name origin GitHub"; exit 1 ;;
    *git-bare*) echo "pii_bare_ok $name" ;;
    *) echo "check_manual $name url=$url" ;;
  esac
done
# preprocessed must not exist on guest as a bulk tree (default policy)
if [ -d "$HOME/preprocessed" ]; then
  echo "WARN preprocessed exists on guest; confirm OWNER ACTION intentional"
  test -f "$HOME/migration/manifests/OWNER-OVERRIDE-preprocessed-carry.txt"
fi
echo V8_2_OK
```

## V8.3 - MacBook is still a fully working fallback

```bash
# SHELL: bash on MAC
set -e
test -d "$HOME/harness/firstmate/.git"
test "$(git -C "$HOME/harness/firstmate" worktree list | wc -l | tr -d ' ')" -eq 14
test -d "$HOME/Projects/MSprimary"
test -d "$HOME/personal-ops/.git"
test -d "$HOME/ai-wiki/.git"
test -d "$HOME/research"   # still on Mac even if not transferred
# Local session can still start (may use local herdr)
cd "$HOME/harness/firstmate"
test -x bin/fm-session-start.sh
echo V8_3_OK
```

## V8.4 - Discard list contains nothing the owner still needs

```bash
# SHELL: bash on MAC
# Owner reviews the discard list once. Agent prepares the checklist; human answers.
STAMP=$(date +%Y%m%dT%H%M%S)
CHECKLIST="$HOME/migration/manifests/discard-review-$STAMP.txt"
{
  echo "# Discard-from-transfer review. Answer YES/NO: still needed on GUEST for unattended work?"
  echo "research/cleanup (6G quarantine)?"
  echo "research gh screen/trees clones?"
  echo "preprocessed (843M company manuals / course OCR)?"
  echo ".gemini / .cursor / Applications / chrome-for-testing?"
  echo "mineru-test / transplant-bundle / ivy-e2e-sandbox?"
  echo "cmuxterm / tabby-claude-state / bridgespace?"
} | tee "$CHECKLIST"
echo "OWNER ACTION: edit $CHECKLIST and write final line: OWNER_ACK_DISCARD_OK"
```

```bash
# SHELL: bash on MAC
# Gate: owner acknowledgement file
test -f "$HOME/migration/manifests/OWNER_ACK_DISCARD_OK" \
  || { echo "FAIL need OWNER_ACK_DISCARD_OK after human review"; exit 1; }
echo V8_4_OK
```

OWNER ACTION: create the ack file only after reading the checklist:

```bash
# SHELL: bash on MAC
date -u +%Y-%m-%dT%H:%M:%SZ > "$HOME/migration/manifests/OWNER_ACK_DISCARD_OK"
```

## V8.5 - Named end-to-end task on guest, visible from phone, completed

Named task: `cutover-e2e-probe`

```bash
# SHELL: bash on GUEST (inside Herdr session preferred)
set -e
PROBE_DIR="$HOME/migration/manifests"
PROBE_BRANCH="cutover-e2e-probe-$(date +%Y%m%d%H%M%S)"
# Use a non-PII, GitHub-backed repo if available; else personal-ops bare
cd "$HOME/ai-wiki"
git checkout -b "$PROBE_BRANCH"
echo "cutover e2e probe $(date -u +%Y-%m-%dT%H:%M:%SZ) host=$(hostname)" >> "$PROBE_DIR/e2e-probe-note.txt"
cp "$PROBE_DIR/e2e-probe-note.txt" "./CUTOVER_E2E_PROBE.txt"
git add CUTOVER_E2E_PROBE.txt
git commit -m "chore: cutover e2e probe $PROBE_BRANCH"
# Push to origin if network allows; otherwise push is optional for local proof
git push -u origin "$PROBE_BRANCH" || echo "PUSH_OPTIONAL_FAILED"
# Record
git rev-parse HEAD | tee "$PROBE_DIR/e2e-probe-head.txt"
echo V8_5_GUEST_COMMIT_OK
```

Phone visibility (section 05 remote control path):

- OWNER ACTION on Android: open Claude app remote control (or the phone SSH/Tailscale path section 05 documents) to the guest session.
- Confirm the Herdr/agent pane shows the probe branch commit or the running session.
- Mark phone check:

```bash
# SHELL: bash on MAC or GUEST after owner confirms phone view
echo "phone_visible $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$HOME/migration/manifests/e2e-probe-phone.txt"
# Copy to guest if written on Mac:
# scp ... agent@guest:migration/manifests/e2e-probe-phone.txt
```

Complete the task (cleanup probe branch so it does not linger as real work):

```bash
# SHELL: bash on GUEST
cd "$HOME/ai-wiki"
git checkout main
# Leave probe branch for 24h then delete, or delete now after phone confirm:
# git push origin --delete "$PROBE_BRANCH" || true
# git branch -D "$PROBE_BRANCH"
test -f "$HOME/migration/manifests/e2e-probe-head.txt"
test -f "$HOME/migration/manifests/e2e-probe-phone.txt"
echo V8_5_OK
```

## Pass criteria for SECTION 8

| Check | Required output |
| --- | --- |
| V8.1 / V8.1B | `V8_1_OK`, `V8_1B_OK` |
| V8.2 | `V8_2_OK` |
| V8.3 | `V8_3_OK` |
| V8.4 | `V8_4_OK` + `OWNER_ACK_DISCARD_OK` file |
| V8.5 | `V8_5_OK` + phone visibility line |
| Authority marker | both sides read `guest` after C3 |
| Research decision | `research-decision.txt` exists |

If any fail: execute step CR (Mac authoritative), fix, re-run from the failed check.

---

# OWNER ACTION checklist (this section only)

1. Decide `~/research` move_list (default empty) and sign `research-decision.txt` (8.1).
2. Confirm personal-ops stays off GitHub (default) or write `OWNER-OVERRIDE-personal-ops-github.txt` (8.2).
3. GitHub auth on Mac if `ai-wiki` push fails (8.2.2).
4. Resolve UNKNOWN `~/.pi` and `~/pi-workspace` with the commands in 8.4.
5. Review discard checklist and create `OWNER_ACK_DISCARD_OK` (V8.4).
6. Conscious accept of C3 cutover (write cutover log).
7. Phone visibility confirm for V8.5.
8. Optional: upload research cold archive to Google Drive (8.1.5).
9. Optional: if a guest job needs a specific `preprocessed` subtree, write `OWNER-OVERRIDE-preprocessed-carry.txt` and rsync only that subtree over the private path.

---

# Step index

| Step | Host | Summary | Rollback | Expected time |
| --- | --- | --- | --- | --- |
| 8.0 | Guest | Free space, dirs | R0 | 2 min |
| 8.1 | Mac | Research characterise + decision | R1 | 15-40 min |
| 8.2.1 | Mac+Guest | personal-ops PII check + bare hub | R2 | 10-20 min |
| 8.2.2 | Mac+Guest | ai-wiki push + clone | R3 | 5-15 min |
| 8.3 | Mac+Guest | treehouse rest regenerate | R4 | 5-30 min |
| 8.4 | Mac | Classification table + UNKNOWN resolve | - | 15-30 min |
| 8.5 | Mac+Guest | s08 manifest + rsync | R5 | 10-40 min |
| C0 | Both | Prerequisite gates | stay Mac | 10 min |
| C1 | Both | Parallel run 48h-7d | stop guest use | 2-7 days |
| C2 | Guest | `GUEST_READY_FOR_AUTHORITY.txt` | delete ready file | 15 min |
| C3 | Both | Flip AUTHORITATIVE_HOST=guest | CR | 10 min |
| C4 | Both | 24h soak + e2e | CR | 24 h |
| CR | Mac | Full rollback to Mac-only | - | 15-60 min |
| V8.1-V8.5 | Both | Hard gate | CR | 30-60 min |

---

# Safer two-step form for any piped installer (reference)

If during recreate steps a vendor documents `curl ... | sh`, use:

```bash
# SHELL: bash on GUEST
cd /tmp
curl -fsSL -o install-tool.sh "https://example.example/install.sh"
# Inspect
less install-tool.sh
sha256sum install-tool.sh
# Only then
bash install-tool.sh
```

Do not pipe network content directly to a shell. Section 03/07 install paths should already follow this; restate here because recreate buckets sometimes tempt a one-liner.

---

End of SECTION 8.
