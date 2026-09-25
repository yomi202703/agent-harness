# SECTION 7: SHELL, TERMINAL, AND TOOLCHAIN CONFIGURATION

Audience: Claude Code agent running natively on Windows 11 Home, driving the
Ubuntu LTS guest `agent-fleet` over SSH as user `agent`. Do not re-decide values
from sections 01-05. Section 06 owns `~/.claude` persona content; this section
owns shell rc files, `~/.config` triage, agent CLI state other than auth, npm
globals beyond 3.4.9, `~/.local/bin` gaps, and a reusable Linux package surface.

Shell legend:
- `guest-bash (agent)` = bash as `agent` on the guest (SSH or Herdr pane)
- `guest-bash (agent with sudo)` = same, with passwordless sudo from 3.1.2
- `MacBook (owner)` = run on the MacBook; Windows agent cannot do these
- `OWNER ACTION` = human must supply secrets, approve a browser step, or decide

Canonical values (from `00-README.md`):
- Guest hostname / VM: `agent-fleet`
- Guest user: `agent` (`$HOME` = `/home/agent`)
- MacBook SSH alias: `agent-fleet`

Measured source of truth for this section: MacBook state 2026-07-28 (dotfiles
repo, shell rc, `~/.config`, `~/.grok`, `~/.codex`, npm globals, `~/.local/bin`).

Ordering rule: complete section 03 (toolchain + interactive auth) and section 04
(repo layout) first. This section may run before or after section 06; it does not
touch `~/.claude` skills or CLAUDE.md.

Numbering starts at 7.1.

---

## 7.0 What this section deliberately does not do

- Does not reinstall claude / grok / herdr / treehouse / no-mistakes / gh /
  nvm / Node 24 (section 03).
- Does not re-auth those CLIs (section 03 OWNER ACTION).
- Does not copy `~/.no-mistakes` (section 04: machine-local).
- Does not rsync whole `$HOME` or whole `~/.config`.
- Does not copy plaintext secrets from Mac rc files into any plan file, chat log,
  or guest file via the Windows agent. Secrets are OWNER ACTION only.

---

## 7.1 Give `~/dotfiles` a remote (MacBook first)

### 7.1.1 Secret inspection (do this before any remote)

Measured fact: `~/dotfiles` is a git repo with no remote, on one disk only.

Tracked tree (2026-07-28): `bootstrap.sh`, `Brewfile`, `README.md`,
`starship.toml`, `.gitignore`, `docs/`, `herdr/config.toml`, `nvim/`, `shell/`,
`wezterm/`, `.superpowers/` (gitignored).

```bash
# SHELL: bash/zsh on MAC
cd "$HOME/dotfiles"
git remote -v
# expect empty

# Fail closed if any tracked file looks like a secret assignment
git ls-files -z | xargs -0 grep -nE \
  'export [A-Z0-9_]*(KEY|TOKEN|SECRET|PASSWORD)=|BEGIN (RSA |OPENSSH )?PRIVATE KEY' \
  && echo 'STOP: secrets in tracked tree' && exit 1 \
  || echo 'DOTFILES_SECRET_SCAN_CLEAN'
```

Expected: `DOTFILES_SECRET_SCAN_CLEAN`.

Repo's own claim (README): secret-free; secrets live only in untracked
`~/.zshrc` / `~/.zshenv`. Confirmed by scan: tracked files mention variable
names (`WORKER_LLM_API_KEY` as a name in comments/code) but contain no key
values and no private keys.

Decision (fixed for the executor):

| Question | Answer | Why |
| --- | --- | --- |
| Does tracked `dotfiles` contain secrets? | No | Scan clean; README policy matches |
| Remote type | GitHub private under owner account | Class A (section 04): non-PII, shareable, rebuildable |
| Bare-repo-over-Tailscale? | No for this repo | That path is for Class B PII working copies, not for a secret-free host baseline |

If the scan ever prints `STOP: secrets in tracked tree`: do not create a GitHub
remote. Switch to Class B (`~/git-bare/dotfiles.git` on the guest) and fix the
tree first.

### 7.1.2 Create remote and push (OWNER ACTION + Mac)

OWNER ACTION (browser, once):

1. On GitHub, signed in as the owner account that already owns
   `yomi202703/firstmate` etc., create an empty private repository
   `dotfiles` (no README, no `.gitignore`, no license).
2. Confirm the clone URL shape:
   - SSH: `git@github.com:yomi202703/dotfiles.git`
   - or HTTPS: `https://github.com/yomi202703/dotfiles.git`

MacBook:

```bash
# SHELL: bash/zsh on MAC
cd "$HOME/dotfiles"
git status -sb
# If dirty, either commit intended changes or stash; do not push garbage.

# Prefer SSH if Mac already has GitHub SSH keys; else HTTPS + gh auth
git remote add origin git@github.com:yomi202703/dotfiles.git
# HTTPS alternative:
# git remote add origin https://github.com/yomi202703/dotfiles.git

git push -u origin HEAD
git remote -v
git status -sb
```

VERIFY:
```bash
git ls-remote origin HEAD
git remote get-url origin
```
Expected: remote HEAD SHA matches local `git rev-parse HEAD`; URL points at the
private `dotfiles` repo.

STOP CONDITION: push rejected (repo not empty, wrong account). Do not force-push
unless the remote was just created by you and is empty. If auth fails, run
`gh auth status` on the Mac and fix GitHub auth first.

### 7.1.3 Clone onto the guest

Shell: `guest-bash (agent)` after `gh auth login` from section 03:

```bash
# Prefer HTTPS + gh credential helper once gh is authenticated
if [ -d "$HOME/dotfiles/.git" ]; then
  git -C "$HOME/dotfiles" remote -v
  git -C "$HOME/dotfiles" pull --ff-only
else
  git clone https://github.com/yomi202703/dotfiles.git "$HOME/dotfiles"
fi
test -f "$HOME/dotfiles/shell/tools.zsh"
test -f "$HOME/dotfiles/starship.toml"
test -f "$HOME/dotfiles/herdr/config.toml"
```

VERIFY:
```bash
git -C "$HOME/dotfiles" rev-parse --is-inside-work-tree
git -C "$HOME/dotfiles" remote get-url origin
test -r "$HOME/dotfiles/shell/tools.zsh" && echo DOTFILES_OK
```
Expected: `true`, GitHub URL, `DOTFILES_OK`.

---

## 7.2 Shell choice and finished rc files (Linux rewrite, not copy)

### 7.2.1 Keep zsh as the interactive shell (justified)

Recommendation: keep zsh. Do not switch the fleet user to bash as primary
interactive shell.

Reasons:
- Mac `tools.zsh` and `ai-cmd.zsh` are zsh-only (ZLE widgets, `add-zsh-hook`,
  `bindkey`). Porting them to bash is real work with no upside on a single-user VM.
- Owner muscle memory is zsh; Herdr panes spawn the login shell of `agent`.
- Section 03 already patches `~/.bashrc` for nvm and PATH. That stays as a
  non-interactive / bash fallback. Interactive daily work (Herdr panes, SSH
  login) is zsh.

Do not copy Mac `~/.zshrc` / `~/.zshenv` / `~/.zprofile` with rsync. Rewrite as
below.

### 7.2.2 Line-by-line disposition of the Mac shell

| Mac line / block | Linux disposition |
| --- | --- |
| `eval "$(/opt/homebrew/bin/brew shellenv)"` in `.zshrc` | Delete. Ubuntu has no Homebrew Apple Silicon path. Optional Linuxbrew is not used by this fleet. |
| Duplicate `brew shellenv` twice in `.zprofile` | Delete both. Bug on Mac; wrong platform on guest. |
| `export PATH="$HOME/.local/bin:$PATH"` | Keep (both shells). |
| `WORKER_LLM_*` exports including `WORKER_LLM_API_KEY` | Non-secret three stay in rc; key moves to secrets file (7.3). |
| BridgeSpace OSC 133 / OSC 9;9 block | Delete on guest. Terminal is Herdr over SSH (sections 03/05), not BridgeSpace. Sequences would only pollute remote panes. |
| Absolute source of `~/dotfiles/shell/tools.zsh` | Replace with `$HOME/dotfiles/shell/tools.zsh` (or `$DOTFILES`). |
| `YOUTUBE_API_KEY=...` | Move value to secrets file; do not leave in rc. |
| Grok installer PATH + fpath + `compinit` | Keep, adapted: `$HOME/.grok/bin` and `$HOME/.grok/completions/zsh`. |
| `.zshenv`: source `~/.cargo/env` | Keep only if rustup is installed (7.7: optional). Gate with `[ -r ]`. |
| `.zshenv`: `S2_API_KEY`, `OPENALEX_API_KEY` | Move to secrets file. |
| `.zshrc.bak.1784962420` | Drop. Stale backup. |
| `.tmux.conf` (`extended-keys on`) | Optional carry: only if anyone still uses tmux. Herdr replaced Tabby; default is drop, install only if owner asks. |
| `.profile` / `.tcshrc` | Drop. macOS defaults / cargo echo. |
| `tools.zsh` uses `brew --prefix` for plugin paths | Rewrite for Ubuntu package paths (7.2.4). |

### 7.2.3 Install zsh + plugins + starship on the guest

Shell: `guest-bash (agent with sudo)`:

```bash
sudo apt-get update
sudo apt-get install -y zsh zsh-autosuggestions zsh-syntax-highlighting
```

VERIFY paths exist (Debian/Ubuntu layout):
```bash
test -r /usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh
test -r /usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
zsh --version
```
Expected: both files readable; zsh version printed.

Starship is not always current enough from Ubuntu universe. Use the official
installer, two-step (no pipe):

```bash
# SHELL: guest-bash (agent)
cd /tmp
curl -fsSL https://starship.rs/install.sh -o starship-install.sh
head -n 40 starship-install.sh
# Install to ~/.local/bin without prompting
sh starship-install.sh -y -b "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$PATH"
starship --version
```

VERIFY:
```bash
command -v starship
starship --version
```
Expected: path under `/home/agent/.local/bin/starship`; version line.

Make zsh the login shell for `agent`:

```bash
# SHELL: guest-bash (agent with sudo)
# Confirm zsh is listed
grep -E '^/usr/bin/zsh$|^/bin/zsh$' /etc/shells
chsh -s "$(command -v zsh)" agent
# If chsh asks for a password and password auth is disabled, use:
# sudo chsh -s "$(command -v zsh)" agent
getent passwd agent | cut -d: -f7
```
Expected: `/usr/bin/zsh` or `/bin/zsh`.

### 7.2.4 Linux-aware `tools.zsh` (edit the cloned repo on the guest)

Do not leave `brew --prefix` in the guest runtime path. Either:

A. Patch `shell/tools.zsh` in the guest clone to detect Linux package paths, or  
B. Add `shell/tools.linux.zsh` and source that from guest `.zshrc`.

Recommendation: A, committed back to the private GitHub remote so rebuilds stay
idempotent. Keep macOS `brew` branch for the MacBook.

Shell: `guest-bash (agent)` - write the dual-platform file:

```bash
cat > "$HOME/dotfiles/shell/tools.zsh" <<'EOF'
# dotfiles/shell/tools.zsh
# Sourced from ~/.zshrc. Secret-free. Safe under version control.
# macOS: Homebrew share paths via brew --prefix
# Linux: Debian/Ubuntu package paths under /usr/share

# --- zsh-autosuggestions ----------------------------------------------------
if [[ -z "${IVY_DISABLE_ZSH_AUTOSUGGEST:-}" && -z "${BRIDGESPACE_INTEGRATION_DIR:-}" ]]; then
  _zas=""
  if command -v brew >/dev/null 2>&1; then
    _zas="$(brew --prefix 2>/dev/null)/share/zsh-autosuggestions/zsh-autosuggestions.zsh"
  fi
  [[ -z "$_zas" || ! -r "$_zas" ]] && _zas="/usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh"
  [[ -r "$_zas" ]] && source "$_zas"
  bindkey '^F' autosuggest-accept 2>/dev/null
  unset _zas
fi

# --- Starship (before syntax-highlighting) ----------------------------------
if command -v starship >/dev/null 2>&1; then
  eval "$(starship init zsh)"
fi

# --- zsh-syntax-highlighting (must be last plugin source) -------------------
_zsh=""
if command -v brew >/dev/null 2>&1; then
  _zsh="$(brew --prefix 2>/dev/null)/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh"
fi
[[ -z "$_zsh" || ! -r "$_zsh" ]] && _zsh="/usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh"
[[ -r "$_zsh" ]] && source "$_zsh"
unset _zsh

# --- AI command generation on Ctrl-Z (uses WORKER_LLM_*) --------------------
[ -r "${0:A:h}/ai-cmd.zsh" ] && source "${0:A:h}/ai-cmd.zsh"
EOF
```

Also fix the system prompt inside `ai-cmd.zsh` so it does not claim macOS when
running on the guest. Replace the hard-coded OS string with a runtime check:

```bash
# SHELL: guest-bash (agent)
# One-line surgical edit: change "zsh on macOS" to a neutral OS string
python3 - <<'PY'
from pathlib import Path
p = Path.home() / "dotfiles/shell/ai-cmd.zsh"
t = p.read_text()
old = 'for zsh on macOS'
new = 'for zsh on Linux (Ubuntu) or macOS'
if old not in t:
    raise SystemExit("ai-cmd.zsh: expected macOS prompt string missing; inspect file")
p.write_text(t.replace(old, new, 1))
print("ai-cmd.zsh: OS prompt updated")
PY
```

Commit and push from the guest only if the Mac is not mid-edit on the same
files; otherwise commit on Mac after pulling the dual-path tools.zsh.

```bash
cd "$HOME/dotfiles"
git add shell/tools.zsh shell/ai-cmd.zsh
git status
# OWNER or agent: commit message in English
git commit -m "shell: dual-path autosuggest/highlight for Linux apt packages"
git push
```

### 7.2.5 Finished guest `~/.zshenv`

Write exact content (no secret values):

```bash
# SHELL: guest-bash (agent)
cat > "$HOME/.zshenv" <<'EOF'
# /home/agent/.zshenv - always-on guest (agent-fleet)
# Secrets: never put API keys here. See ~/.config/secrets.env (mode 600).

# Optional cargo/rustup (only if installed; see section 7.7)
[ -r "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"

# Load secrets early so non-interactive zsh -c also sees them
if [ -r "$HOME/.config/secrets.env" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$HOME/.config/secrets.env"
  set +a
fi
EOF
chmod 644 "$HOME/.zshenv"
```

### 7.2.6 Finished guest `~/.zprofile`

Login-shell only. No brew. Load nvm once for login shells.

```bash
cat > "$HOME/.zprofile" <<'EOF'
# /home/agent/.zprofile - login shell (Herdr panes, ssh -l)

export PATH="$HOME/.local/bin:$HOME/.grok/bin:$PATH"

# nvm (section 03 installed into ~/.nvm)
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
[ -s "$NVM_DIR/bash_completion" ] && . "$NVM_DIR/bash_completion"
EOF
chmod 644 "$HOME/.zprofile"
```

### 7.2.7 Finished guest `~/.zshrc`

```bash
cat > "$HOME/.zshrc" <<'EOF'
# /home/agent/.zshrc - interactive zsh on agent-fleet
# Do NOT paste Mac ~/.zshrc. Do NOT put API keys here.

export PATH="$HOME/.local/bin:$HOME/.grok/bin:$PATH"

# nvm for interactive non-login shells (ssh command, some Herdr edge cases)
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"

# Worker LLM endpoint (non-secret). Key lives in ~/.config/secrets.env
export WORKER_LLM_BASE_URL="${WORKER_LLM_BASE_URL:-https://us-01.bytecompute.ai/v1}"
export WORKER_LLM_MODEL="${WORKER_LLM_MODEL:-gemma-4-31B-it}"
export WORKER_LLM_PROVIDER="${WORKER_LLM_PROVIDER:-gemma}"
# WORKER_LLM_API_KEY is sourced from secrets.env via .zshenv

# BridgeSpace OSC integration: intentionally omitted on this guest.
# Terminal surface is Herdr over SSH (sections 03/05), not BridgeSpace.

# dotfiles shell tools (starship / autosuggestions / syntax-highlighting / ai-cmd)
DOTFILES="${DOTFILES:-$HOME/dotfiles}"
[ -r "$DOTFILES/shell/tools.zsh" ] && source "$DOTFILES/shell/tools.zsh"

# grok CLI completions
fpath=("$HOME/.grok/completions/zsh" $fpath)
autoload -Uz compinit && compinit -C
EOF
chmod 644 "$HOME/.zshrc"
```

### 7.2.8 Keep section 03's bashrc PATH/nvm; do not fight it

Section 03 appends nvm and `~/.local/bin` to `~/.bashrc`. Leave that in place so
`bash -lc` and scripts still work. Optionally source the same secrets file from
bash for tools that run under bash:

```bash
# SHELL: guest-bash (agent)
if ! grep -q 'secrets.env' "$HOME/.bashrc" 2>/dev/null; then
  cat >> "$HOME/.bashrc" <<'EOF'

# secrets (mode 600 file; section 07)
if [ -r "$HOME/.config/secrets.env" ]; then
  set -a
  . "$HOME/.config/secrets.env"
  set +a
fi
export PATH="$HOME/.local/bin:$HOME/.grok/bin:$PATH"
EOF
fi
```

### 7.2.9 Symlink starship + nvim + herdr config from dotfiles

Mirror Mac `bootstrap.sh` link policy (wezterm excluded - see 7.4):

```bash
# SHELL: guest-bash (agent)
mkdir -p "$HOME/.config" "$HOME/.config/herdr"
ln -sfn "$HOME/dotfiles/starship.toml" "$HOME/.config/starship.toml"
ln -sfn "$HOME/dotfiles/nvim" "$HOME/.config/nvim"
# herdr: real dir for runtime; only config.toml is linked (same as Mac bootstrap)
ln -sfn "$HOME/dotfiles/herdr/config.toml" "$HOME/.config/herdr/config.toml"
# Explicitly do NOT link wezterm on the guest
test ! -e "$HOME/.config/wezterm" || {
  echo "NOTE: ~/.config/wezterm present; remove if it was copied by mistake"
}
ls -la "$HOME/.config/starship.toml" "$HOME/.config/nvim" "$HOME/.config/herdr/config.toml"
```

### 7.2.10 git identity and global excludes (rewrite, do not copy Mac paths)

Mac `~/.gitconfig` embeds absolute Mac paths for `excludesfile`, `hooksPath`,
Sourcetree, and `gh` credential helper. Rewrite on the guest.

```bash
# SHELL: guest-bash (agent)

# Global ignore (same rules as Mac, Linux-safe)
cat > "$HOME/.gitignore_global" <<'EOF'
*~
.DS_Store

**/.claude/settings.local.json
EOF
chmod 644 "$HOME/.gitignore_global"

# Identity matches Mac measured values (noreply GitHub)
git config --global user.name "yomi202703"
git config --global user.email "265460338+yomi202703@users.noreply.github.com"
git config --global core.excludesfile "$HOME/.gitignore_global"

# hooksPath only if agent-harness already landed (section 04)
if [ -d "$HOME/harness/agent-harness/scripts/git-hooks-global" ]; then
  git config --global core.hooksPath "$HOME/harness/agent-harness/scripts/git-hooks-global"
fi

# gh as credential helper (apt gh from 3.4.3)
git config --global credential.https://github.com.helper ""
git config --global --add credential.https://github.com.helper "!$(command -v gh) auth git-credential"
git config --global credential.https://gist.github.com.helper ""
git config --global --add credential.https://gist.github.com.helper "!$(command -v gh) auth git-credential"

# Drop Mac-only mergetool / sourcetree / commit template if somehow present
git config --global --unset-all difftool.sourcetree.cmd 2>/dev/null || true
git config --global --unset-all mergetool.sourcetree.cmd 2>/dev/null || true
git config --global --unset commit.template 2>/dev/null || true

git config --global --list
```

VERIFY (also in final block):
```bash
git config --global user.name
git config --global user.email
git config --global core.excludesfile
```
Expected: `yomi202703`, the noreply email, `/home/agent/.gitignore_global`.

Do not carry `~/.ivyignore` (Ivy UI-only on Mac).

---

## 7.3 THE SECRETS (plaintext keys off rc files)

### 7.3.1 Inventory (names only; never print values)

| Variable | Mac location (2026-07-28) | Used by |
| --- | --- | --- |
| `WORKER_LLM_API_KEY` | `~/.zshrc` | `shell/ai-cmd.zsh` (Ctrl-Z command gen) |
| `YOUTUBE_API_KEY` | `~/.zshrc` | YouTube-related tooling (projects) |
| `S2_API_KEY` | `~/.zshenv` | Semantic Scholar API |
| `OPENALEX_API_KEY` | `~/.zshenv` | OpenAlex API |
| (audit later) | any other `export *KEY=` in home rc | - |

Also non-secret but related: `WORKER_LLM_BASE_URL`, `WORKER_LLM_MODEL`,
`WORKER_LLM_PROVIDER` may live in rc; only the key is secret.

Do not rsync Mac `~/.zshrc` or `~/.zshenv` onto the guest. That would copy five
plaintext keys onto an always-on, tailnet-reachable disk without a conscious
decision.

### 7.3.2 Options evaluated

| Option | Fit for this stack | Verdict |
| --- | --- | --- |
| mode-600 `~/.config/secrets.env` sourced by shell | Simple; works for interactive Herdr panes and `zsh -c`; can also be a systemd `EnvironmentFile` | Recommend |
| `pass` + gpg | Needs interactive unlock or a long-lived gpg agent; bad for unattended fleet after reboot | Reject for primary |
| systemd `EnvironmentFile` only | Good for daemons; misses interactive shells unless duplicated | Secondary only |
| Per-agent credential stores (`~/.grok/auth.json`, Claude credentials) | Correct for OAuth CLIs; wrong place for arbitrary API keys | Keep for CLI auth; not for these five |
| macOS Keychain / 1Password SSH agent | Not available the same way on headless Ubuntu without extra daemons | Out of scope |

### 7.3.3 Recommendation: `~/.config/secrets.env` mode 600

Exact setup:

```bash
# SHELL: guest-bash (agent)
mkdir -p "$HOME/.config"
touch "$HOME/.config/secrets.env"
chmod 600 "$HOME/.config/secrets.env"
# ownership must stay agent:agent
chown agent:agent "$HOME/.config/secrets.env"
```

Template (agent creates the empty file; owner fills values):

```bash
cat > "$HOME/.config/secrets.env" <<'EOF'
# /home/agent/.config/secrets.env
# mode 600 only. Never commit. Never world-readable.
# OWNER fills values on the guest over an interactive SSH session.
# Do not put quotes unless the value itself needs them.

# WORKER_LLM_API_KEY=
# YOUTUBE_API_KEY=
# S2_API_KEY=
# OPENALEX_API_KEY=
EOF
chmod 600 "$HOME/.config/secrets.env"
```

OWNER ACTION (on an interactive SSH session as `agent`, never through a plan
file or chat paste into the Windows agent context if avoidable):

1. On the MacBook, open `~/.zshrc` and `~/.zshenv` locally and copy each value
   by hand into the guest file (or use a one-shot owner-only channel).
2. On the guest:
   ```bash
   # SHELL: guest interactive zsh/bash as agent
   chmod 600 ~/.config/secrets.env
   ${EDITOR:-nano} ~/.config/secrets.env
   # Uncomment and set each KEY=value line. No spaces around =.
   ```
3. Confirm modes:
   ```bash
   stat -c '%a %U:%G %n' ~/.config/secrets.env
   # expect: 600 agent:agent /home/agent/.config/secrets.env
   ```
4. On the MacBook after guest works: remove the five assignments from Mac
   `~/.zshrc` / `~/.zshenv` and point Mac at the same pattern
   (`~/.config/secrets.env` mode 600) so the plaintext regress does not remain
   only on the laptop. That Mac cleanup is OWNER ACTION and can wait until
   after guest VERIFY passes.

Optional: if a systemd user unit must see these vars without a shell (rare;
Herdr itself does not need them), add to the unit:

```
EnvironmentFile=-%h/.config/secrets.env
```

The leading `-` means "missing file is OK".

### 7.3.4 Threat model (plain language)

This design does defend against:
- Accidental commit of keys if someone later versions shell rc files.
- Casual multi-user read if another Unix account is added later (mode 600).
- Accidental world-readable copies of `.zshrc` into tickets, screen shares, or
  support bundles.
- Blind `rsync` of Mac home rc onto the guest by a future agent that "just
  copies shell config".

This design does not defend against:
- Compromise of the `agent` user (SSH key theft, malicious skill, RCE as agent).
  That account can read `secrets.env`.
- Root on the guest, disk image theft of the VM VDI, or host Windows admin
  reading VirtualBox disks.
- Keys appearing in process listings / core dumps of tools that export them.
- Network attackers who already have Tailscale + agent SSH access.

It is secret hygiene for a single-tenant always-on box, not a HSM.

### 7.3.5 Post-move audit (agent runs; no values printed)

```bash
# SHELL: guest-bash (agent)
# Fail if any KEY-like assignment remains in shell rc (values must not appear)
for f in "$HOME/.zshrc" "$HOME/.zshenv" "$HOME/.zprofile" "$HOME/.bashrc" "$HOME/.profile"; do
  [ -f "$f" ] || continue
  if grep -nE 'export [A-Z0-9_]*(API_KEY|TOKEN|SECRET)=' "$f"; then
    echo "FAIL: secret-shaped export still in $f"
    exit 1
  fi
done
echo 'RC_SECRET_EXPORTS_CLEAN'

# secrets file must exist and be mode 600
stat -c '%a' "$HOME/.config/secrets.env" | grep -qx 600
echo 'SECRETS_MODE_OK'

# No world- or group-readable files under home that look like env dumps
find "$HOME" -type f \( -name '*.env' -o -name '*secret*' -o -name '.zshrc*' \) \
  ! -path "$HOME/dotfiles/*" \
  -perm /0077 2>/dev/null | tee /tmp/perm-hits.txt
test ! -s /tmp/perm-hits.txt && echo 'HOME_SECRET_PERMS_OK'
```

Expected: `RC_SECRET_EXPORTS_CLEAN`, `SECRETS_MODE_OK`, `HOME_SECRET_PERMS_OK`.

STOP CONDITION: any secret-shaped export still in rc. Edit rc; do not chmod the
problem away.

---

## 7.4 `~/.config` triage

Do not rsync `~/.config` wholesale. Create only what the guest needs.

| Directory / file | Decision | Reason |
| --- | --- | --- |
| `cmux` | drop | macOS cmux / Ghostty-based agent terminal trial; guest uses Herdr |
| `fish` | drop | fish not the shell; irrelevant |
| `gh` | recreate | Let `gh auth login` (3.5.3) create host config; do not copy Mac hosts.yml |
| `ghostty` | drop | macOS terminal emulator; client-side only |
| `git` | drop / ignore | global git config lives in `~/.gitconfig` (7.2.10) |
| `herdr` | recreate, selective | Section 03 starts Herdr fresh. Carry only `config.toml` via symlink from `~/dotfiles/herdr/config.toml`. Do not copy `herdr.sock`, `herdr-client.sock`, `*.log`, `session.json`, `sessions/` (live runtime). After first guest run, sockets and logs reappear locally and stay machine-local |
| `iterm2` | drop | macOS terminal; client-side |
| `mpv` | drop | media player; irrelevant on headless guest |
| `nvim` | carry via symlink | `ln -sfn ~/dotfiles/nvim ~/.config/nvim` (7.2.9). Install neovim package in 7.8 |
| `opencode` | drop unless owner uses it on guest | not part of the fleet CLIs in 03 |
| `personal-ops-self-model` | drop | Mac-local personal-ops state |
| `rstudio` | drop | RStudio desktop; client/irrelevant |
| `starship.toml` | carry via symlink | `ln -sfn ~/dotfiles/starship.toml ~/.config/starship.toml` |
| `uv` | recreate empty | uv will write its own config on first use; no Mac path migration |
| `wezterm` | drop on guest | CLIENT concern. Owner uses WezTerm on the MacBook today. Config stays on Mac at `~/dotfiles/wezterm` / `~/.config/wezterm`. Does not belong on the headless guest at all |

Herdr `config.toml` worth carrying (from measured Mac / dotfiles):
- `onboarding = false`
- keybindings under `[keys]` (prefix `ctrl+b`, vim-style pane focus, etc.)
- `[ui]`, `[ui.sound]`, `[theme]` (gruvbox)

Do not invent a second herdr config path. Section 03's systemd unit expects the
default `~/.config/herdr/` layout.

After linking config, if the Herdr server was already started with defaults:

```bash
export PATH="$HOME/.local/bin:$PATH"
herdr server reload-config 2>/dev/null || true
# or restart the user unit
systemctl --user restart herdr-server.service
```

---

## 7.5 Agent CLI state: `~/.grok` and `~/.codex`

Section 03 already performs interactive login. Auth files must not be copied
from the Mac onto the guest. Copying OAuth sessions onto a second always-on
machine expands the theft surface and can invalidate refresh tokens unpredictably.

### 7.5.1 `~/.grok` per-entry decision

| Path | Decision | Reason / risk |
| --- | --- | --- |
| `auth.json`, `auth.json.lock` | do not copy | OAuth session. Section 03 `grok login --device-auth` recreates. Risk of copy: second machine holds same refresh token; theft of guest disk steals Mac session too |
| `agent_id` | do not copy | Machine identity; let installer mint a new one |
| `config.toml` | recreate by hand (small) | Measured: marketplace + UI prefs (`permission_mode`, `fork_secondary_model`). Prefer writing the same content after login rather than rsync |
| `trusted_folders.toml` | do not copy raw | Absolute Mac paths (`~/...`). Rebuild with guest paths after first use, or accept re-trust prompts once per project |
| `hooks/` | do not copy blindly | Measured `fm-turn-end.*` embeds Mac absolute paths and firstmate turn-end wiring. Recreate from firstmate/agent-harness on the guest when that harness is live (section 04) |
| `bin/`, `completions/`, `bundled/`, `vendor/` | do not copy | Platform binaries (Mach-O on Mac). Section 03 installer places Linux builds |
| `sessions/`, `logs/`, `memtrace/`, `relocations/`, `worktrees.db`, `models_cache.json`, `marketplace-cache/`, `downloads/` | machine-local | Runtime/cache. Large and host-specific |
| `CHANGELOG*`, `README.md`, `version.json` | ignore | Installer provides |

After 3.5.2 login, optionally write guest `config.toml` (no secrets):

```bash
# SHELL: guest-bash (agent) - only after ~/.grok exists from installer/login
mkdir -p "$HOME/.grok"
cat > "$HOME/.grok/config.toml" <<'EOF'
[cli]
installer = "internal"

[marketplace]
default_skills_installs_purged = true
official_marketplace_auto_installed = true

[[marketplace.sources]]
name = "xAI Official"
git = "https://github.com/xai-org/plugin-marketplace.git"

[ui]
max_thoughts_width = 120
fork_secondary_model = "grok-4.7"
yolo = false
compact_mode = false
permission_mode = "always-approve"
EOF
chmod 644 "$HOME/.grok/config.toml"
```

Trusted folders: after projects land under `/home/agent/Projects` and
`/home/agent/harness`, open each once in grok and accept trust, or write a
guest-path `trusted_folders.toml` only with paths that exist on the guest.

### 7.5.2 `~/.codex` per-entry decision

| Path | Decision | Reason / risk |
| --- | --- | --- |
| `auth.json` | do not copy | Credentials mode 600. Risk same as grok: doubles token exposure |
| `config.toml` | do not copy raw | Filled with Mac absolute project paths and macOS-only MCP command (`/Applications/ChatGPT.app/...`). Rebuild minimal prefs after login if codex is used on guest |
| `hooks.json` | do not copy | Symlink into Mac agent-harness render path; broken on guest |
| `AGENTS.md` | do not copy | Symlink into Mac harness path; section 06 / harness move owns the real content |
| `history.jsonl`, `sessions/`, `logs_*.sqlite*`, `state_*.sqlite*`, `goals_*.sqlite*`, `memories*`, `cache/`, `.tmp/`, `shell_snapshots/`, `generated_images/`, `ipc/` | machine-local | Large runtime DBs and logs; Mac-only telemetry |
| `installation_id` | do not copy | New install gets its own |
| `agents/`, `skills/`, `plugins/`, `rules/`, `scar-dict/` | selective later | Only if codex is an active fleet runner on the guest; prefer reinstall/marketplace over rsync of Mac trees |
| `herdr-agent-state.sh` | drop | Mac helper script; not required for section 03 Herdr unit |

Default for this fleet: codex is optional on the guest. Section 00 notes
no-mistakes can drive codex; if owner enables that later, install and login
fresh on the guest. Do not rsync `~/.codex`.

### 7.5.3 Risk summary for credential copies

Copying `auth.json` (grok or codex) or Claude `~/.claude/.credentials.json` from
Mac to guest:
- Gives the always-on VM the same bearer/refresh material as the laptop.
- If the guest is compromised, both machines' agent access are burned.
- Some providers revoke or confuse multi-host reuse of the same refresh token.

Rule: interactive login on each machine (section 03). Never scp auth files.

---

## 7.6 Reconcile npm globals

Section 03 already installs: `gh-axi`, `tasks-axi`, `quota-axi`.  
Section 00 / 03 deliberately exclude: `chrome-devtools-axi`, `lavish-axi`.

Packaging note: on the Mac these live under `/opt/homebrew/lib` (Homebrew node).
On the guest they live under the nvm prefix
(`~/.nvm/versions/node/v24.*/lib/node_modules`) after `npm i -g` as `agent`.
Never `sudo npm`.

| Package | What it is | Recommendation | Install line if needed |
| --- | --- | --- | --- |
| `gnhf` | Owner-adjacent CLI ("good night have fun"); GitHub `kunchenguid/gnhf`; end-of-day agent farewell helper | install-now | `npm install -g gnhf` |
| `knip` | Finds unused deps/exports/files in JS/TS projects | install-on-demand | when a repo needs it: `npm install -g knip` (or prefer project devDependency) |
| `ts-prune` | Finds unused TypeScript exports | skip (prefer knip or project-local) | - |
| `docx` | JS library to generate `.docx` | install-on-demand | library, not a daily CLI; use project dependency or `npm install -g docx` only when a skill needs the global |
| `pptxgenjs` | JS library to generate PowerPoint | install-on-demand | same as docx |
| `@google/gemini-cli` | Google Gemini terminal CLI | skip for fleet default | not in section 03 auth set; reinstall only if owner uses Gemini as a worker: `npm install -g @google/gemini-cli` |

Exact install-now for what survives (in addition to 3.4.9):

```bash
# SHELL: guest-bash (agent)
export NVM_DIR="$HOME/.nvm"
. "$NVM_DIR/nvm.sh"
npm install -g gnhf
npm list -g --depth=0
```

VERIFY:
```bash
command -v gnhf || npm root -g | xargs -I{} ls {}/gnhf
npm list -g --depth=0 | grep -E 'gnhf|gh-axi|tasks-axi|quota-axi'
```
Expected: four packages present; no `lavish-axi`, no `chrome-devtools-axi`.

---

## 7.7 `~/.local/bin` and language toolchains

### 7.7.1 Per-entry decision for the 24 Mac entries

| Entry | Kind on Mac | Guest decision |
| --- | --- | --- |
| `claude` | symlink to Claude native binary | Section 03 install. Do not copy Mach-O |
| `claude.pre-reinstall-20260726-214858` | leftover debris | leave behind |
| `grok` / `agent` | grok installer / symlink into `~/.grok/bin` | Section 03 install. Do not copy |
| `gh` | Mach-O binary in `~/.local/bin` (Mac also has brew gh) | Section 03 apt `gh`. Prefer `/usr/bin/gh` on PATH |
| `treehouse` | Mach-O | Section 03 install script |
| `no-mistakes` | symlink into `~/.no-mistakes` | Section 03 install; machine-local state |
| `uv` / `uvx` | Mach-O | reinstall on Linux (7.7.2) - gap vs section 03 |
| `ruff` | uv tool shim | reinstall via `uv tool install ruff` |
| `pyright` (+ langserver shims) | uv tool | reinstall via `uv tool install pyright` |
| `pytest` / `py.test` | uv tool | reinstall via uv (with extras if needed) |
| `deadcode` / `vulture` | uv tools | reinstall via uv (bootstrap parity) |
| `python3.12` | uv-managed cpython (macos aarch64) | do not copy; use guest `python3` or `uv python install 3.12` if a project pins it |
| `tabby-claude-hook` | Tabby integration | leave behind (owner left Tabby for WezTerm) |
| `tabby-ws-add` | Tabby helper script | leave behind |
| `cat-gif` / `cpu-runner` / `garden-watch` | zsh toys for Ghostty/kitty graphics | leave behind (client eye candy, not fleet) |
| herdr | not in the 24-list as name but section 03 installs to `~/.local/bin` | section 03 |

### 7.7.2 Gaps to install on the guest (not duplicated from 03)

Section 03 does not install uv/ruff/pyright/pytest. Install them here.

uv (official installer, two-step):

```bash
# SHELL: guest-bash (agent)
cd /tmp
curl -fsSL https://astral.sh/uv/install.sh -o uv-install.sh
head -n 40 uv-install.sh
sh uv-install.sh
export PATH="$HOME/.local/bin:$PATH"
uv --version
uvx --version
```

uv tools (parity with Mac `bootstrap.sh`):

```bash
export PATH="$HOME/.local/bin:$PATH"
uv tool install ruff
uv tool install pyright
uv tool install deadcode
uv tool install vulture
uv tool install pytest --with coverage --with hypothesis --with openpyxl --with pytest-regressions
uv tool list
command -v ruff; ruff --version
command -v pyright; pyright --version
command -v pytest; pytest --version
```

### 7.7.3 Language toolchains: what the guest actually needs

| Tree | Mac size (approx) | Guest need |
| --- | --- | --- |
| `~/.cargo` + `~/.rustup` | ~1.1G combined | install-on-demand only. No fleet CLI requires rustc daily. If a project needs it: install rustup via two-step `https://sh.rustup.rs` |
| `~/.bun` | ~2.5G | skip by default. No section 03 consumer. Install later with bun's official script if a repo requires bun |
| `~/go` | ~303M | install-on-demand. Section 03 treehouse fallback can use Go; prefer treehouse install script first. If needed: `sudo apt-get install -y golang-go` or official tarball |
| `~/.npm` | ~1.6G cache | do not copy. nvm + fresh npm cache on guest |
| system `python3` | apt | already in 3.4.1; enough for most agents. Use uv for isolated tools |

Default guest: no rustup, no bun, no full Go tree, no copied npm cache.

Optional rustup (only if OWNER asks or a build fails for lack of cargo):

```bash
cd /tmp
curl -fsSL https://sh.rustup.rs -o rustup-init.sh
head -n 40 rustup-init.sh
sh rustup-init.sh -y
# .zshenv already sources ~/.cargo/env when present
```

### 7.7.4 neovim (for nvim config from dotfiles)

```bash
sudo apt-get install -y neovim
nvim --version | head -n 1
```

Lazy.nvim plugins will fetch on first `nvim` launch (network required). First
launch is OWNER or agent interactive once if nvim is used for diff review.

---

## 7.8 Linux counterpart to the Brewfile

Artifact path on the guest (and commit into private `dotfiles` when stable):

`~/dotfiles/bootstrap-linux.sh`

Purpose: idempotent bring-up of the shell/tool surface that section 03 does not
own, plus a single apt package list that mirrors the useful non-cask part of the
Mac Brewfile.

Do not attempt to reimplement Homebrew casks (wezterm, ghostty, rstudio, tabby,
chromium, fonts) on the guest. Those stay client-side.

```bash
# SHELL: guest-bash (agent) - write the artifact
cat > "$HOME/dotfiles/bootstrap-linux.sh" <<'EOF'
#!/usr/bin/env bash
# bootstrap-linux.sh - idempotent Ubuntu guest tool surface for agent-fleet
# Counterpart to macOS Brewfile + bootstrap.sh (packages only; no secrets).
# Safe to re-run. Does not install claude/grok/herdr/treehouse/no-mistakes/gh/nvm
# (section 03). Does not write API keys.

set -euo pipefail

DOTFILES="${DOTFILES:-$HOME/dotfiles}"
export PATH="$HOME/.local/bin:$HOME/.grok/bin:${PATH:-/usr/bin}"

echo "== apt packages =="
sudo apt-get update
sudo apt-get install -y \
  zsh zsh-autosuggestions zsh-syntax-highlighting \
  git curl ca-certificates build-essential jq \
  python3 python3-pip python3-venv \
  unzip xz-utils gnupg lsb-release rsync \
  neovim tmux \
  pandoc poppler-utils ffmpeg \
  golang-go \
  fonts-hack-ttf

echo "== starship =="
if ! command -v starship >/dev/null 2>&1; then
  cd /tmp
  curl -fsSL https://starship.rs/install.sh -o starship-install.sh
  sh starship-install.sh -y -b "$HOME/.local/bin"
fi

echo "== uv =="
if ! command -v uv >/dev/null 2>&1; then
  cd /tmp
  curl -fsSL https://astral.sh/uv/install.sh -o uv-install.sh
  sh uv-install.sh
fi
export PATH="$HOME/.local/bin:$PATH"

echo "== uv tools =="
for t in ruff pyright deadcode vulture; do
  uv tool install "$t" >/dev/null 2>&1 || true
done
uv tool install pytest --with coverage --with hypothesis --with openpyxl --with pytest-regressions >/dev/null 2>&1 || true

echo "== npm globals (requires nvm/node from section 03) =="
if [ -s "$HOME/.nvm/nvm.sh" ]; then
  # shellcheck disable=SC1091
  . "$HOME/.nvm/nvm.sh"
  for p in gh-axi tasks-axi quota-axi gnhf; do
    npm ls -g "$p" >/dev/null 2>&1 || npm install -g "$p" >/dev/null 2>&1 || true
  done
else
  echo "WARN: nvm missing; skip npm globals (run section 03 first)"
fi

echo "== config symlinks =="
mkdir -p "$HOME/.config" "$HOME/.config/herdr"
ln -sfn "$DOTFILES/starship.toml" "$HOME/.config/starship.toml"
ln -sfn "$DOTFILES/nvim" "$HOME/.config/nvim"
ln -sfn "$DOTFILES/herdr/config.toml" "$HOME/.config/herdr/config.toml"

echo "== default shell =="
if [ "$(getent passwd "$USER" | cut -d: -f7)" != "$(command -v zsh)" ]; then
  echo "NOTE: run: sudo chsh -s $(command -v zsh) $USER"
fi

echo "done. open a new login shell (or: exec zsh -l)."
EOF
chmod +x "$HOME/dotfiles/bootstrap-linux.sh"
```

Run once after section 03:

```bash
bash "$HOME/dotfiles/bootstrap-linux.sh"
```

Commit into private `dotfiles` when verified:

```bash
cd "$HOME/dotfiles"
git add bootstrap-linux.sh shell/tools.zsh shell/ai-cmd.zsh
git status
git commit -m "Add Ubuntu bootstrap-linux and dual-path shell tools"
git push
```

### 7.8.1 Brewfile row map (for humans)

| Brewfile item | Linux disposition |
| --- | --- |
| starship, zsh-autosuggestions, zsh-syntax-highlighting | apt + starship install.sh |
| curl, git, go, pandoc, ffmpeg, poppler, tmux, neovim | apt |
| herdr | section 03 install script |
| pipx | skip; uv replaces the tool-isolation role |
| ast-grep, glow, marp-cli, timg, ttyd, pipes-sh, nyancat, cbonsai, libcaca, tty-clock | skip by default (toys / rare); install-on-demand |
| macmon | Apple Silicon only; drop |
| casks: wezterm, tabby, ghostty, cmux, chromium, rstudio, r-app, quarto, codex, opensuperwhisper, fonts | client or section 03 native installers; not in bootstrap-linux |

---

## 7.9 Optional: thin gitconfig and secrets scaffolding on rebuild

After a guest wipe, order is:

1. Section 03 (user, ssh, packages, CLIs, auth, herdr unit)
2. `git clone` private `dotfiles`
3. `bash ~/dotfiles/bootstrap-linux.sh`
4. Write finished `~/.zshenv` / `~/.zprofile` / `~/.zshrc` (7.2.5-7.2.7) if not yet
   templated into the repo
5. OWNER ACTION: fill `~/.config/secrets.env`
6. Section 04 repos + section 06 claude persona

Future improvement (not required to pass VERIFY): check finished rc files into
`dotfiles/guest/` and have `bootstrap-linux.sh` install them with `install -m 644`.

---

## VERIFICATION BLOCK

Run all of the following on the guest after 7.1-7.8. Prefer a fresh SSH login
or `herdr` shell pane so login zsh is exercised (not a leftover bash session).

### V1 - Fresh login shell starts clean

```bash
# From Windows agent or MacBook:
ssh -t agent@agent-fleet 'zsh -lic "echo LOGIN_SHELL_OK; echo SHELL=\$SHELL; echo ZSH_VERSION=\$ZSH_VERSION"'
```

Expected: `LOGIN_SHELL_OK`; `SHELL` ends with `zsh`; `ZSH_VERSION` non-empty;
no brew errors; no "no such file" for tools.zsh; no BridgeSpace noise required.

Also:

```bash
ssh agent@agent-fleet 'zsh -lic "true"' 2>/tmp/zsh-login.err
# empty or only expected nvm chatter
wc -c /tmp/zsh-login.err
```

Expected: no hard errors (file empty or only harmless nvm notes).

### V2 - Intended tools on PATH with versions

```bash
ssh agent@agent-fleet 'zsh -lic "
set -e
export PATH=\"\$HOME/.local/bin:\$HOME/.grok/bin:\$PATH\"
command -v zsh; zsh --version
command -v starship; starship --version
command -v git; git --version
command -v gh; gh --version | head -n1
command -v node; node -v
command -v npm; npm -v
command -v claude; claude --version
command -v grok; (grok --version || grok -V || command -v grok)
command -v herdr; herdr --version
command -v treehouse; (treehouse --version || true)
command -v no-mistakes; (no-mistakes version || no-mistakes --version || true)
command -v uv; uv --version
command -v ruff; ruff --version
command -v pyright; pyright --version
command -v pytest; pytest --version | head -n1
command -v gnhf || npm list -g --depth=0 | grep gnhf
command -v nvim; nvim --version | head -n1
echo TOOLS_OK
"'
```

Expected: every command prints a path or version; ends with `TOOLS_OK`.

### V3 - No API keys readable in world- or group-readable files

```bash
ssh agent@agent-fleet 'bash -s' <<'EOS'
set -euo pipefail
# 1) rc files must not assign secret-shaped exports
for f in "$HOME/.zshrc" "$HOME/.zshenv" "$HOME/.zprofile" "$HOME/.bashrc"; do
  [ -f "$f" ] || continue
  if grep -E 'export [A-Z0-9_]*(API_KEY|TOKEN|SECRET)=' "$f"; then
    echo "FAIL secret export in $f"; exit 1
  fi
done
echo RC_CLEAN

# 2) secrets.env mode 600, owner agent
stat -c '%a %U' "$HOME/.config/secrets.env" | grep -E '^600 agent$'
echo SECRETS_MODE_OK

# 3) no group/other-readable *.env under home (except nothing should be)
find "$HOME" -type f -name '*.env' -perm /0077 -print | tee /tmp/env-perm.txt
test ! -s /tmp/env-perm.txt
echo ENV_PERMS_OK

# 4) do not print secret values; only check names are set after login shell
zsh -lic 'for v in WORKER_LLM_API_KEY YOUTUBE_API_KEY S2_API_KEY OPENALEX_API_KEY; do
  if [ -z "${(P)v}" ]; then echo "MISSING $v"; exit 1; fi
  echo "SET $v (value hidden)"
done'
echo KEYS_PRESENT
EOS
```

Expected: `RC_CLEAN`, `SECRETS_MODE_OK`, `ENV_PERMS_OK`, four `SET ...` lines,
`KEYS_PRESENT`. If a key is intentionally unused on the guest, OWNER may leave
it unset and document that; default is all four present.

### V4 - Starship and completions work inside a Herdr pane

```bash
# Attach (MacBook or SSH then herdr):
#   herdr --remote agent-fleet
# In a shell pane on the guest:
echo "STARSHIP_SHELL=${STARSHIP_SHELL:-}"
# Prompt should show starship character (❯) after a command, not raw % or $
whence -w starship
# Completions / compinit
print -l $fpath | grep -F '.grok/completions/zsh' || true
# Autosuggestions loaded?
typeset -f _zsh_autosuggest_start >/dev/null && echo AUTOSUGGEST_OK || echo AUTOSUGGEST_MISSING
```

Expected: `STARSHIP_SHELL` is `zsh` (or starship still active); autosuggest
function present unless disabled; typing a prior command shows ghost text;
Ctrl-F accepts (when not in BridgeSpace - N/A on guest).

### V5 - git identity matches intended

```bash
ssh agent@agent-fleet 'git config --global --list'
ssh agent@agent-fleet 'git config --global user.name; git config --global user.email; git config --global core.excludesfile'
```

Expected:
- `user.name=yomi202703`
- `user.email=265460338+yomi202703@users.noreply.github.com`
- `core.excludesfile=/home/agent/.gitignore_global`
- credential helper invokes `gh` (path under `/usr/bin/gh` or similar)
- no `~/` paths anywhere in `git config --global --list`
- no Sourcetree / opendiff entries

### V6 - Negative checks

```bash
ssh agent@agent-fleet 'bash -s' <<'EOS'
set -e
# Mac debris must not exist
test ! -e "$HOME/.local/bin/claude.pre-reinstall-20260726-214858"
test ! -e "$HOME/.local/bin/tabby-claude-hook"
test ! -e "$HOME/.local/bin/tabby-ws-add"
# wezterm / ghostty / iterm2 configs must not be required on guest
test ! -d "$HOME/.config/ghostty"
test ! -d "$HOME/.config/iterm2"
# herdr runtime artifacts may exist but must not have been the migration source of truth
# config.toml should be a symlink into dotfiles
readlink -f "$HOME/.config/herdr/config.toml" | grep -q '/dotfiles/herdr/config.toml'
# auth files exist only if section 03 login was done - and must be mode 600
if [ -f "$HOME/.grok/auth.json" ]; then stat -c '%a' "$HOME/.grok/auth.json" | grep -qx 600; fi
if [ -f "$HOME/.claude/.credentials.json" ]; then stat -c '%a' "$HOME/.claude/.credentials.json" | grep -qx 600; fi
echo NEGATIVE_OK
EOS
```

Expected: `NEGATIVE_OK`.

---

## OWNER ACTION checklist (this section only)

1. Create private GitHub repo `yomi202703/dotfiles` (empty).
2. Push Mac `~/dotfiles` to that remote (after secret scan clean).
3. Fill `/home/agent/.config/secrets.env` with the four named keys (values never
   placed in this plan). Mode 600.
4. Optionally clean Mac `~/.zshrc` / `~/.zshenv` to the same secrets.env pattern
   so plaintext keys do not remain only on the laptop.
5. `chsh` password prompt if passwordless sudo path not used.
6. First interactive nvim launch if Lazy plugins must download (optional).
7. Re-trust grok project folders on guest paths (or accept prompts once).

---

## Gate to mark section 07 done

All of V1-V6 pass. Then:

- Shell on the guest is Linux zsh with starship + plugins, no Homebrew, no
  BridgeSpace block, no absolute Mac paths.
- Secrets are only in mode-600 `~/.config/secrets.env`, not in rc files.
- `~/dotfiles` has a private GitHub remote and a Linux bootstrap script.
- `~/.config` carries only herdr config.toml + starship + nvim links.
- No Mac auth.json / credential files were copied.
- npm gap `gnhf` installed; excluded axi packages still excluded.
- uv + ruff + pyright + pytest present; Tabby/claude pre-reinstall debris absent.

Proceed to any remaining sections (06 persona if not done) or to day-to-day fleet
use per section 05 morning commands.
