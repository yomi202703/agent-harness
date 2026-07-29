# SECTION 3: THE LINUX GUEST - BASE, TOOLCHAIN, AUTHENTICATION

Audience: Claude Code agent running natively on Windows 11 (PowerShell host side), driving the Ubuntu LTS guest over SSH / VirtualBox. All guest commands run as bash inside the guest unless marked otherwise. Host-side steps (if any) are marked PowerShell.

Assumptions from prior sections (do not re-decide):
- Ubuntu LTS guest exists, boots via VBoxAutostart, and you can reach a shell as a sudo-capable user (first boot may still use console or host-only NAT; by end of 3.2 access is Tailscale-only).
- Guest has outbound HTTPS (for installs).
- Username for the long-lived fleet account: use `agent` everywhere below. If a prior section already created a different non-root user, replace `agent` with that exact username in every command (do not invent a third name).

Shell legend:
- `guest-bash (root or sudo)` = bash as root, or bash as agent with sudo
- `guest-bash (agent)` = bash as the non-root fleet user `agent`
- `PowerShell (Windows host)` = only when noted
- `OWNER ACTION` = human with a browser / physical presence; agent must stop and wait

Numbering starts at 3.1 so this section merges into the larger plan.

---

## 3.1 Non-root user and SSH key-only auth

### 3.1.1 Create fleet user `agent` (if missing)

Shell: `guest-bash (root or sudo)`

```bash
id agent 2>/dev/null || sudo adduser --disabled-password --gecos "fleet agent" agent
sudo usermod -aG sudo agent
```

VERIFY:
```bash
id agent
groups agent
```
Expected: uid line for `agent`; groups include `agent` and `sudo`.

STOP CONDITION: `adduser` fails with "not found" or disk full. Fix disk (`df -h`) or package base (`sudo apt update && sudo apt install -y adduser`) then retry. Do not continue without a non-root fleet user.

### 3.1.2 Passwordless sudo for `agent` (required for unattended fleet ops)

Shell: `guest-bash (root or sudo)`

```bash
echo 'agent ALL=(ALL) NOPASSWD:ALL' | sudo tee /etc/sudoers.d/agent
sudo chmod 440 /etc/sudoers.d/agent
sudo visudo -cf /etc/sudoers.d/agent
```

VERIFY:
```bash
sudo -u agent sudo -n true && echo OK
```
Expected: `OK`

STOP CONDITION: `visudo -cf` reports syntax error. Do not leave a broken sudoers drop-in; delete it (`sudo rm /etc/sudoers.d/agent`) and fix before continuing.

### 3.1.3 Install OpenSSH server and harden to key-only

Shell: `guest-bash (root or sudo)`

```bash
sudo apt-get update
sudo apt-get install -y openssh-server
sudo systemctl enable --now ssh
```

Create SSH config drop-in (key-only, no root password login). Shell: `guest-bash (root or sudo)`:

```bash
sudo tee /etc/ssh/sshd_config.d/99-fleet-hardening.conf >/dev/null <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
ChallengeResponseAuthentication no
PermitRootLogin no
PubkeyAuthentication yes
X11Forwarding no
AllowUsers agent
EOF
sudo sshd -t
sudo systemctl reload ssh
```

VERIFY:
```bash
sudo sshd -t && echo CONFIG_OK
sudo systemctl is-active ssh
sshd -T 2>/dev/null | grep -E '^(passwordauthentication|permitrootlogin|pubkeyauthentication|allowusers) ' || sudo sshd -T | grep -E '^(passwordauthentication|permitrootlogin|pubkeyauthentication|allowusers) '
```
Expected: `CONFIG_OK`; `active`; `passwordauthentication no`; `permitrootlogin no`; `pubkeyauthentication yes`; `allowusers agent`.

STOP CONDITION: `sshd -t` fails. Fix the drop-in before reloading; a bad reload can lock you out of SSH.

### 3.1.4 Install the owner's public key for `agent`

OWNER ACTION (once): On the MacBook, print the public key that will be used to SSH into the guest:

```bash
# MacBook bash/zsh
cat ~/.ssh/id_ed25519.pub
```

Measured 2026-07-29: this MacBook has NO keypair at all. `~/.ssh/` holds only
`known_hosts` and the agent socket directory, because GitHub is reached over HTTPS
with a `gh` token and no key was ever needed. Expect this step to be a generation,
not a lookup.

Generate it WITH a passphrase. Do not use `-N ""`. This key opens the always-on
machine and everything on it, and it lives on a laptop that leaves the country; a
passphrase-less private key means whoever takes the laptop takes the fleet. The
passphrase costs nothing day to day because section 05 loads the key into the macOS
keychain, after which it is never typed again.

```bash
# MacBook - OWNER ACTION, prompts for a passphrase
ssh-keygen -t ed25519 -C "owner@macbook" -f ~/.ssh/id_ed25519
ssh-add --apple-use-keychain ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub
```

Copy the single line starting with `ssh-ed25519` (or `ssh-rsa`).

Shell: `guest-bash (root or sudo)` - paste the owner's real public key in place of the line marked GET-FROM-OWNER:

```bash
sudo install -d -m 700 -o agent -g agent /home/agent/.ssh
# GET-FROM-OWNER: replace the entire pubkey line below with the MacBook's id_ed25519.pub contents
echo 'ssh-ed25519 AAAA...replace-me owner@macbook' | sudo tee /home/agent/.ssh/authorized_keys >/dev/null
sudo chown agent:agent /home/agent/.ssh/authorized_keys
sudo chmod 600 /home/agent/.ssh/authorized_keys
```

VERIFY (from MacBook or any machine that has the matching private key, once network path exists - after 3.2 this is Tailscale):
```bash
ssh -o BatchMode=yes -o PreferredAuthentications=publickey agent@<guest-tailscale-or-temp-ip> 'echo SSH_OK'
```
Expected: `SSH_OK`

STOP CONDITION: permission denied. Re-check authorized_keys ownership `agent:agent`, mode `600`, and that the public key matches the private key used by the client. Do not re-enable PasswordAuthentication to "just get in" without owner approval.

Gotcha: VirtualBox Guest Additions clipboard can mangle long keys. Paste carefully; no line wraps inside the key.

---

## 3.2 Timezone, swap, journald, unattended-upgrades (no silent reboot)

### 3.2.1 Timezone Asia/Tokyo

Shell: `guest-bash (root or sudo)`

```bash
sudo timedatectl set-timezone Asia/Tokyo
```

VERIFY:
```bash
timedatectl | grep 'Time zone'
```
Expected: `Time zone: Asia/Tokyo (...)`

STOP CONDITION: package `tzdata` missing. Run `sudo apt-get install -y tzdata` and retry.

### 3.2.2 Swap sizing

Host has 32 GB RAM. Guest should get a dedicated swap file sized for agent work under memory pressure without thrashing the Windows host.

Rule used here: guest RAM from VirtualBox (whatever Section 2 set) + swap file of min(guest_RAM, 16G) with a floor of 8G. Default below: 16G swap file (safe for a 16G guest; if guest RAM is only 8G, use 8G instead).

Shell: `guest-bash (root or sudo)`

```bash
# Skip if swap already active and >= 8G
if ! swapon --show | grep -q .; then
  sudo fallocate -l 16G /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=16384 status=progress
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi
# Prefer reclaiming cache over swapping agent working sets too eagerly
echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-swappiness.conf
sudo sysctl --system >/dev/null
```

VERIFY:
```bash
swapon --show
free -h
sysctl vm.swappiness
```
Expected: `/swapfile` listed with size ~16G (or 8G if you chose that); `vm.swappiness = 10`.

STOP CONDITION: `fallocate` / `dd` fails with no space. Shrink swap to 8G or free disk; agent fleet needs free root disk more than huge swap.

Gotcha: On some filesystems `fallocate` makes a sparse file that does not reserve space; if `mkswap` warns, use the `dd` form.

### 3.2.3 journald size limits

Shell: `guest-bash (root or sudo)`

```bash
sudo mkdir -p /etc/systemd/journald.conf.d
sudo tee /etc/systemd/journald.conf.d/99-size.conf >/dev/null <<'EOF'
[Journal]
SystemMaxUse=200M
SystemMaxFileSize=50M
RuntimeMaxUse=100M
MaxRetentionSec=14day
EOF
sudo systemctl restart systemd-journald
```

VERIFY:
```bash
systemd-analyze cat-config systemd/journald.conf | grep -E 'SystemMaxUse|SystemMaxFileSize|RuntimeMaxUse|MaxRetentionSec'
journalctl --disk-usage
```
Expected: values match the file above; disk usage reports a finite size (not multi-GB growth).

STOP CONDITION: journald fails to restart. Check `systemctl status systemd-journald` and fix syntax.

### 3.2.4 unattended-upgrades: security updates ON, automatic reboot OFF

This machine must not reboot itself while the owner is abroad. Explicitly pin Automatic-Reboot to false (Ubuntu default is already false, but leave it explicit so a future image change cannot flip it).

Shell: `guest-bash (root or sudo)`

```bash
sudo apt-get install -y unattended-upgrades apt-listchanges
sudo tee /etc/apt/apt.conf.d/20auto-upgrades >/dev/null <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Download-Upgradeable-Packages "1";
APT::Periodic::AutocleanInterval "7";
APT::Periodic::Unattended-Upgrade "1";
EOF

sudo tee /etc/apt/apt.conf.d/99-no-auto-reboot >/dev/null <<'EOF'
// Fleet host: never reboot without a human. Owner may be abroad for weeks.
// Pending reboot is signalled by /var/run/reboot-required only.
Unattended-Upgrade::Automatic-Reboot "false";
Unattended-Upgrade::Automatic-Reboot-WithUsers "false";
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
EOF
```

Also ensure the main template does not override (commented defaults are fine; our 99- drop-in wins by filename order only for same keys if both set - keep the explicit 99- file as source of truth):

```bash
# Dry-run once to confirm the tool runs
sudo unattended-upgrade --dry-run --debug 2>&1 | tail -n 30
```

VERIFY:
```bash
grep -R "Automatic-Reboot" /etc/apt/apt.conf.d/
test ! -f /var/run/reboot-required && echo 'no reboot pending' || echo 'REBOOT_REQUIRED present - do not reboot until owner schedules it'
systemctl is-enabled unattended-upgrades
```
Expected: at least one active line `Unattended-Upgrade::Automatic-Reboot "false";`; service `enabled`.

STOP CONDITION: dry-run errors about missing origins. On Ubuntu LTS defaults are correct; if dry-run aborts, run `sudo dpkg-reconfigure -plow unattended-upgrades` and re-apply the 99- file.

Gotcha: kernel updates still write `/var/run/reboot-required`. That is intentional. The fleet keeps running the old kernel until a human reboots. Do not set `Automatic-Reboot "true"`.

---

## 3.3 Tailscale in the guest + SSH only on the tailnet

### 3.3.1 Install Tailscale (safer two-step; vendor also publishes curl|sh)

Official one-liner (do not use piped-to-shell on this executor):  
`curl -fsSL https://tailscale.com/install.sh | sh`

Safer two-step + Ubuntu package path (preferred). Shell: `guest-bash (root or sudo)`:

```bash
sudo apt-get install -y curl ca-certificates gnupg lsb-release
. /etc/os-release
curl -fsSL "https://pkgs.tailscale.com/stable/ubuntu/${VERSION_CODENAME}.noarmor.gpg" \
  -o /tmp/tailscale-archive-keyring.gpg
# Inspect keyring file exists and is non-empty
test -s /tmp/tailscale-archive-keyring.gpg
sudo install -d -m 755 /usr/share/keyrings
sudo cp /tmp/tailscale-archive-keyring.gpg /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL "https://pkgs.tailscale.com/stable/ubuntu/${VERSION_CODENAME}.tailscale-keyring.list" \
  -o /tmp/tailscale.list
cat /tmp/tailscale.list
sudo cp /tmp/tailscale.list /etc/apt/sources.list.d/tailscale.list
sudo apt-get update
sudo apt-get install -y tailscale
```

VERIFY:
```bash
tailscale version
systemctl is-enabled tailscaled
```
Expected: version string; `enabled`.

STOP CONDITION: codename not on pkgs.tailscale.com (rare on non-LTS). Fall back to downloading `https://tailscale.com/install.sh` to a file, inspect, then `sudo bash install.sh`.

### 3.3.2 Bring the node up

Shell: `guest-bash (root or sudo)`

```bash
sudo tailscale up --hostname=fleet-ubuntu --accept-dns=true
```

This prints a login URL of the form `https://login.tailscale.com/a/........`.

### 3.3.3 OWNER ACTION - Tailscale interactive auth

1. On MacBook or phone browser (already signed into the same Tailscale account as the Windows host and MacBook), open the exact URL printed by `tailscale up`.
2. Approve the device named `fleet-ubuntu` (or the hostname you set).
3. Back in the guest, wait until:

```bash
tailscale status
```

Expected: guest appears as online; its 100.x.y.z Tailscale IP is listed. Also:

```bash
tailscale ip -4
```

Record this IPv4 (example shape: `100.64.0.12`). Call it `GUEST_TS_IP` for the rest of this section. Get it only from `tailscale ip -4` on the guest.

STOP CONDITION: status stuck at "Logged out" or "NeedsLogin". Re-run `sudo tailscale up` and complete the URL again. Do not proceed to firewall lockdown until `tailscale ip -4` returns a 100.x address.

### 3.3.4 SSH reachable ONLY over the tailnet (not LAN, not internet)

Goal: OpenSSH listens on the Tailscale IP only; UFW denies 22 on all other interfaces.

Shell: `guest-bash (root or sudo)` - set `GUEST_TS_IP` from the live node:

```bash
GUEST_TS_IP="$(tailscale ip -4)"
echo "GUEST_TS_IP=$GUEST_TS_IP"
test -n "$GUEST_TS_IP"

sudo tee /etc/ssh/sshd_config.d/98-tailnet-only.conf >/dev/null <<EOF
# Bind OpenSSH only to the Tailscale IPv4 address.
# After a Tailscale IP change (rare), update this file and reload ssh.
ListenAddress ${GUEST_TS_IP}
EOF

sudo sshd -t
sudo systemctl reload ssh
```

UFW: allow OpenSSH only from the Tailscale CGNAT range (100.64.0.0/10), deny other 22, enable firewall carefully.

```bash
sudo apt-get install -y ufw
# Default deny inbound, allow outbound
sudo ufw default deny incoming
sudo ufw default allow outgoing
# Allow SSH only from tailnet range
sudo ufw allow from 100.64.0.0/10 to any port 22 proto tcp comment 'ssh-tailnet-only'
# Allow Tailscale itself (UDP 41641) and established - ufw app may not know tailscale0;
# allow anything on the tailscale0 interface:
sudo ufw allow in on tailscale0 comment 'all-tailscale0'
# If you still need temporary host-only VBox access during bootstrap, do NOT enable ufw yet.
# When bootstrap SSH path is already via Tailscale, enable:
sudo ufw --force enable
sudo ufw status verbose
```

VERIFY from MacBook on the tailnet (replace 100.x.y.z with the value of `tailscale ip -4` on the guest):
```bash
# MacBook bash/zsh
ssh agent@100.x.y.z 'echo TAILNET_SSH_OK; hostname; ip -4 addr show tailscale0'
```
Expected: `TAILNET_SSH_OK` and the guest hostname.

VERIFY OpenSSH is not on the LAN/NAT address:
```bash
# guest-bash
ss -lntp | grep ':22'
```
Expected: listen address is the 100.x IP only (not 0.0.0.0, not the VirtualBox 10.0.x / 192.168.x address).

STOP CONDITION: you lock yourself out before Tailscale works. Recovery path: VirtualBox console login as agent/root, `sudo ufw disable`, fix `ListenAddress`, `sudo systemctl reload ssh`. That requires owner physical/console access - mark as OWNER ACTION if needed.

### 3.3.5 Tailscale SSH option - decision for this fleet

Tailscale SSH (`tailscale up --ssh`) replaces OpenSSH auth on the tailnet with Tailscale identity and can claim port 22 for tailnet traffic. It is documented and works on Linux.

Do not enable Tailscale SSH on this guest for the initial fleet.

Reasons (fixed for the executor, not to re-argue later):
- Agents, `gh`, deploy scripts, and phone SSH clients already expect classic OpenSSH + authorized_keys.
- Key-only OpenSSH bound to the Tailscale IP already removes LAN/internet exposure.
- Mixing Tailscale SSH with OpenSSH during bootstrap is a common lockout footgun.

If the owner later wants Tailscale SSH: run `sudo tailscale up --ssh` only after classic SSH-over-tailnet is proven, and keep a console recovery plan.

VERIFY Tailscale SSH is off:
```bash
tailscale status --json | grep -i 'RunningSSH\|ssh' || true
# No need for a specific JSON field across versions; ensure you did NOT pass --ssh to tailscale up.
```

---

## 3.4 Install base packages and agent toolchain

All installs as `agent` unless root is required. Prefer two-step download for any vendor `curl|sh` script.

### 3.4.1 apt base: git, curl, build-essential, jq, python3

Shell: `guest-bash (agent with sudo)`

```bash
sudo apt-get update
sudo apt-get install -y \
  git curl ca-certificates build-essential jq python3 python3-pip python3-venv \
  unzip xz-utils gnupg lsb-release rsync
```

VERIFY:
```bash
git --version
curl --version | head -n1
gcc --version | head -n1
jq --version
python3 --version
```
Expected: each prints a version; no "command not found".

STOP CONDITION: apt mirror failure. Retry `sudo apt-get update` once; if still failing, check guest DNS (`resolvectl status` or `cat /etc/resolv.conf`).

### 3.4.2 Node.js via nvm (Node 24 LTS)

Why not Ubuntu's `nodejs` package: Ubuntu LTS packages lag and are often too old for agent tooling.  
Why not NodeSource only: nvm is the method nodejs.org currently documents for Linux version installs and lets us pin LTS without fighting apt.  
Why Node 24: current LTS line on nodejs.org as of 2026-07; also satisfies `quota-axi` requirement of Node.js >= 22.19.

Official shape (nodejs.org download page uses nvm). Safer two-step:

Shell: `guest-bash (agent)` - not root

```bash
cd /tmp
curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.6/install.sh -o nvm-install.sh
# Inspect: should be a shell script that clones nvm into ~/.nvm
head -n 20 nvm-install.sh
bash nvm-install.sh
# Load nvm in this shell
export NVM_DIR="$HOME/.nvm"
# shellcheck disable=SC1091
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
nvm install 24
nvm alias default 24
node -v
npm -v
```

Ensure login shells load nvm (add once if missing):

```bash
grep -q 'NVM_DIR' "$HOME/.bashrc" || cat >> "$HOME/.bashrc" <<'EOF'
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
[ -s "$NVM_DIR/bash_completion" ] && . "$NVM_DIR/bash_completion"
EOF
```

VERIFY (new login shell):
```bash
bash -lc 'node -v; npm -v; which node'
```
Expected: `v24.x.x`, an npm version, path under `~/.nvm/...`.

STOP CONDITION: nvm install fails SSL. Fix CA certs (`sudo apt-get install -y ca-certificates`) and retry. Do not `sudo npm` ever.

### 3.4.3 GitHub CLI `gh` (official apt repo)

Official Debian/Ubuntu method from https://github.com/cli/cli/blob/trunk/docs/install_linux.md

Shell: `guest-bash (agent with sudo)`

```bash
(type -p wget >/dev/null || (sudo apt-get update && sudo apt-get install -y wget))
sudo mkdir -p -m 755 /etc/apt/keyrings
out=$(mktemp)
wget -nv -O"$out" https://cli.github.com/packages/githubcli-archive-keyring.gpg
sudo tee /etc/apt/keyrings/githubcli-archive-keyring.gpg <"$out" >/dev/null
sudo chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg
sudo mkdir -p -m 755 /etc/apt/sources.list.d
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
  | sudo tee /etc/apt/sources.list.d/github-cli.list >/dev/null
sudo apt-get update
sudo apt-get install -y gh
```

VERIFY:
```bash
gh --version
```
Expected: `gh version X.Y.Z (https://github.com/cli/cli)`.

STOP CONDITION: keyring fetch fails. Retry; do not install an ancient Ubuntu `gh` from universe if the official repo is the goal (Ubuntu community packages have lagged and broken against GitHub APIs).

### 3.4.4 Claude Code - native installer (recommended by Anthropic)

Justification: Anthropic documents the native installer as recommended (auto-updates, no Node required for the `claude` binary). apt repo also exists; npm `@anthropic-ai/claude-code` works but needs Node 22+ and is secondary. Use native.

Vendor one-liner: `curl -fsSL https://claude.ai/install.sh | bash`  
Do not use sudo (installer refuses sudo and would land in root's home).

Safer two-step. Shell: `guest-bash (agent)`:

```bash
cd /tmp
curl -fsSL https://claude.ai/install.sh -o claude-install.sh
# Inspect header: must look like Anthropic's bash installer (refuses sudo, uses ~/.local)
head -n 40 claude-install.sh
bash claude-install.sh
# Ensure ~/.local/bin on PATH
grep -q '.local/bin' "$HOME/.bashrc" || echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
export PATH="$HOME/.local/bin:$PATH"
```

VERIFY:
```bash
claude --version
# often looks like: 2.x.x (Claude Code)
command -v claude
```
Expected: version line; path `.../.local/bin/claude`.

STOP CONDITION: `command not found` after install. Check `ls -la ~/.local/bin/claude` and PATH. If install failed with HTML error page, network blocked Anthropic; fix DNS/firewall and retry.

### 3.4.5 Grok CLI (xAI Grok Build)

Vendor one-liner: `curl -fsSL https://x.ai/cli/install.sh | bash`  
Alt documented for locked-down nets: `npm install -g @xai-official/grok`

Safer two-step (preferred). Shell: `guest-bash (agent)`:

```bash
cd /tmp
curl -fsSL https://x.ai/cli/install.sh -o grok-install.sh
head -n 40 grok-install.sh
bash grok-install.sh
# Installer places binary under ~/.local or ~/.grok - ensure PATH
export PATH="$HOME/.local/bin:$PATH"
hash -r
```

If `x.ai` is blocked (Cloudflare in some environments), use npm path instead:

```bash
npm install -g @xai-official/grok
```

VERIFY:
```bash
grok --version || grok -V || command -v grok
```
Expected: version or a path to `grok`.

STOP CONDITION: both install paths fail. Report network error; owner may need to allow `x.ai` / `storage.googleapis.com` (documented by xAI for the curl installer).

### 3.4.6 Herdr

Vendor one-liner: `curl -fsSL https://herdr.dev/install.sh | sh`  
Also: Homebrew / mise / Nix (not used here - bare Ubuntu).

Safer two-step. Shell: `guest-bash (agent)`:

```bash
cd /tmp
curl -fsSL https://herdr.dev/install.sh -o herdr-install.sh
head -n 40 herdr-install.sh
bash herdr-install.sh
export PATH="$HOME/.local/bin:$PATH"
```

VERIFY:
```bash
herdr --version
command -v herdr
```
Expected: version; path under `~/.local/bin/herdr`.

STOP CONDITION: unsupported arch. Guest must be x86_64 for this Windows desktop VM (`uname -m` -> `x86_64`).

### 3.4.7 treehouse

Vendor (GitHub README): `curl -fsSL https://kunchenguid.github.io/treehouse/install.sh | sh`

Safer two-step. Shell: `guest-bash (agent)`:

```bash
cd /tmp
curl -fsSL https://kunchenguid.github.io/treehouse/install.sh -o treehouse-install.sh
head -n 40 treehouse-install.sh
bash treehouse-install.sh
export PATH="$HOME/.local/bin:$PATH"
```

VERIFY:
```bash
treehouse --version || treehouse -h | head -n 5
command -v treehouse
```
Expected: version or help; binary on PATH.

STOP CONDITION: install script 404. Fall back to Go install if `go` is present: `go install github.com/kunchenguid/treehouse@latest` (requires Go toolchain - only if the script path fails).

### 3.4.8 no-mistakes

Vendor docs: `curl -fsSL https://raw.githubusercontent.com/kunchenguid/no-mistakes/main/docs/install.sh | sh`  
Installs binary under `~/.no-mistakes/bin`, symlink in `~/.local/bin`, and starts a systemd user daemon via `no-mistakes daemon restart`.

Safer two-step. Shell: `guest-bash (agent)`:

```bash
cd /tmp
curl -fsSL https://raw.githubusercontent.com/kunchenguid/no-mistakes/main/docs/install.sh -o no-mistakes-install.sh
head -n 40 no-mistakes-install.sh
bash no-mistakes-install.sh
export PATH="$HOME/.local/bin:$PATH"
```

VERIFY:
```bash
no-mistakes version || no-mistakes --version
no-mistakes doctor
```
Expected: version; doctor runs (may warn until agents are authenticated - OK).

STOP CONDITION: daemon restart fails because linger is off. Complete 3.6 then re-run `no-mistakes daemon restart`.

### 3.4.9 npm globals: gh-axi, tasks-axi, quota-axi

Do not install `lavish-axi` or `chrome-devtools-axi` (explicitly excluded).

Shell: `guest-bash (agent)` with nvm loaded:

```bash
export NVM_DIR="$HOME/.nvm"
. "$NVM_DIR/nvm.sh"
npm install -g gh-axi tasks-axi quota-axi
```

Needs: Node 24 from 3.4.2; `gh` for gh-axi real GitHub calls; quota-axi needs Node >= 22.19 (satisfied).

VERIFY:
```bash
npm list -g --depth=0
command -v gh-axi
command -v tasks-axi
command -v quota-axi
gh-axi --help 2>&1 | head -n 5 || npx -y gh-axi --help 2>&1 | head -n 5
```
Expected: three packages listed; binaries resolve (or npx works).

STOP CONDITION: EACCES on global npm. You used sudo or root-owned nvm - fix ownership of `~/.nvm` and never use `sudo npm`.

---

## 3.5 AUTHENTICATION (all OWNER ACTION - browser required)

These cannot be completed by the Windows Claude agent alone. For each: agent starts the CLI over SSH, owner completes browser steps on MacBook/phone, agent verifies files/commands.

Do full interactive logins. Order below is intentional (Claude first because Remote Control needs full-scope OAuth).

### 3.5.1 Claude Code - FULL `/login` (NOT `claude setup-token`)

Why not `claude setup-token`: Anthropic docs state that long-lived tokens from `claude setup-token` / `CLAUDE_CODE_OAUTH_TOKEN` can only make model requests and cannot establish Remote Control sessions. Error text: "Remote Control requires a full-scope login token". This fleet needs Remote Control for the Android phone. Always use interactive `/login` (or `claude auth login`) for a full-scope session.

Credentials on Linux land at: `~/.claude/.credentials.json` mode `0600` (official auth docs). Do not copy setup-token output into env vars for the interactive fleet user.

Shell: `guest-bash (agent)` over SSH:

```bash
export PATH="$HOME/.local/bin:$PATH"
# Ensure no inference-only env overrides are set
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN
claude
```

Inside Claude Code TUI:

1. Run `/login` (or follow first-run login if prompted).
2. Choose the claude.ai subscription path (Pro/Max/Team), not Console API key, not third-party Bedrock/Vertex - Remote Control requires claude.ai OAuth.
3. When the browser does not open (normal over SSH): press `c` to copy the login URL, or select/copy the URL from the terminal.
4. OWNER ACTION on MacBook/phone browser:
   - Paste the URL into a browser signed into the correct Claude account.
   - Complete Anthropic login / approve access.
   - If the browser shows a one-time code (or fails to redirect to `localhost` - expected on SSH because the callback server is on the guest): copy that code.
5. Back in the guest terminal: at `Paste code here if prompted`, paste the code and press Enter.
6. Expect `Login successful`. Press Enter to continue.
7. Accept workspace trust when you first enter a real project directory (required before Remote Control).

Gotchas:
- Do not use `claude setup-token` for this machine.
- If `ANTHROPIC_API_KEY` is set in the environment, it can take precedence and break subscription/Remote Control - keep it unset for the fleet user.
- Line-wrapped URLs from the terminal break auth - paste as a single line.

VERIFY:
```bash
export PATH="$HOME/.local/bin:$PATH"
# Non-interactive auth check if available:
claude auth status 2>/dev/null || true
ls -la ~/.claude/.credentials.json
stat -c '%a %n' ~/.claude/.credentials.json
# Must be full login, not setup-token-only. Starting remote-control is the real proof (3.8).
```
Expected: `~/.claude/.credentials.json` exists, mode `600`.

STOP CONDITION: login loops or "Login expired". Run `/logout` then `/login` again. If stuck with a setup-token env, `unset CLAUDE_CODE_OAUTH_TOKEN` and re-login.

### 3.5.2 Grok - device authorisation

Shell: `guest-bash (agent)`:

```bash
export PATH="$HOME/.local/bin:$PATH"
grok login --device-auth
```

What the human sees (OWNER ACTION):
1. Terminal prints a URL (xAI / grok.com device login) and a short user code.
2. On MacBook/phone browser, open the URL, sign into the SuperGrok / X Premium+ account that has Grok Build access, enter the user code, approve.
3. Terminal transitions to success; session lands in `~/.grok/auth.json` (OAuth session; refreshable).

VERIFY:
```bash
test -f ~/.grok/auth.json && echo GROK_AUTH_OK
# Optional smoke (uses quota):
# grok --no-auto-update -p "Reply with exactly: ok" 
```
Expected: `GROK_AUTH_OK`.

STOP CONDITION: "not entitled" / subscription errors. Owner must use an account with Grok Build access. API-key-only (`XAI_API_KEY`) is a fallback for CI, not the preferred interactive fleet auth.

### 3.5.3 gh - device code flow

Shell: `guest-bash (agent)`:

```bash
gh auth login --hostname github.com --git-protocol https --web
```

If `--web` tries a local browser, use device flow explicitly:

```bash
gh auth login --hostname github.com --git-protocol https
# Choose: GitHub.com -> HTTPS -> Authenticate Git with GitHub credentials -> Login with a web browser
```

OWNER ACTION:
1. Terminal shows a one-time code and `https://github.com/login/device`.
2. On MacBook browser, open that URL, enter the code, approve the GitHub CLI scopes.
3. Terminal prints success.

VERIFY:
```bash
gh auth status
gh api user --jq .login
```
Expected: `Logged in to github.com as <username>`; login name printed.

STOP CONDITION: SSO org requires extra authorize step - complete "Configure SSO" on GitHub for the token if private org repos fail later.

Note: PII repos stay as bare remotes on this machine and are never pushed to GitHub (global decision). `gh` is for non-PII private GitHub repos only.

---

## 3.6 `loginctl enable-linger` for user `agent`

Why: `no-mistakes` installs a systemd user service (`~/.config/systemd/user/no-mistakes-daemon-*.service`). Without linger, systemd tears down the user manager at logout/SSH disconnect, killing the daemon. Linger starts the user manager at boot and keeps it after logout - required for unattended fleet operation and for the Herdr user unit in 3.7.

Shell: `guest-bash (agent with sudo)`:

```bash
sudo loginctl enable-linger agent
```

VERIFY:
```bash
loginctl show-user agent --property=Linger
ls -la /var/lib/systemd/linger/
```
Expected: `Linger=yes`; file `/var/lib/systemd/linger/agent` exists.

STOP CONDITION: `Linger=no` after command. Re-run with sudo; check polkit is not blocking. Do not continue to reboot tests until Linger=yes.

After linger, restart no-mistakes daemon if install happened earlier:

```bash
export PATH="$HOME/.local/bin:$PATH"
no-mistakes daemon restart
systemctl --user status 'no-mistakes-daemon-*' --no-pager || true
```

---

## 3.7 Herdr survives guest reboot (systemd user unit)

Research summary (as of 2026-07-28):
- Herdr is a background session server + TUI client. Documented lifecycle: `herdr` starts/attaches; `ctrl+b q` detaches; `herdr server stop` stops; `herdr status` / `herdr status server` inspect; `herdr server reload-config` reloads config.
- There is no first-class vendor systemd unit, launchd plist, or documented `herdr daemon install` / `herdr server start` in official install or agent-guide docs.
- Correct approach: a systemd user unit (under linger) that ensures the default session server is running at boot.

### 3.7.1 Discover exact CLI on the installed binary

Shell: `guest-bash (agent)`:

```bash
export PATH="$HOME/.local/bin:$PATH"
herdr --help
herdr server --help 2>/dev/null || true
herdr status --help 2>/dev/null || true
herdr session --help 2>/dev/null || true
```

If `herdr server start` (or `herdr server ensure`) exists on this version, use it in ExecStart below instead of the wrapper. Prefer the vendor subcommand when present.

### 3.7.2 Wrapper script (starts server headlessly)

Herdr's interactive `herdr` needs a TTY to attach the client. For boot we only need the server side up so later `ssh ... herdr` reattaches. Use `script` to allocate a PTY, start herdr briefly so it creates the background server, then leave the server running (client may stay under systemd as a long-lived attach, which is fine - extra clients can still attach).

Shell: `guest-bash (agent)`:

```bash
mkdir -p "$HOME/.local/bin" "$HOME/.config/systemd/user" "$HOME/fleet"
cat > "$HOME/.local/bin/herdr-boot-server.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"

# If server already healthy, exit success (oneshot) or sleep forever (simple service).
if herdr status server >/dev/null 2>&1; then
  # Stay alive so systemd Type=simple has a main process; re-check periodically.
  while true; do
    if ! herdr status server >/dev/null 2>&1; then
      break
    fi
    sleep 30
  done
fi

# Start server by launching client with a pseudo-TTY. Detach path is imperfect
# without a first-class daemon flag; keep a supervised attach as the unit main process.
cd "$HOME/fleet"
exec script -q -c "herdr" /dev/null
EOF
chmod +x "$HOME/.local/bin/herdr-boot-server.sh"
```

### 3.7.3 systemd user unit

Shell: `guest-bash (agent)`:

```bash
cat > "$HOME/.config/systemd/user/herdr-server.service" <<'EOF'
[Unit]
Description=Herdr default session server (fleet)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=%h/.local/bin/herdr-boot-server.sh
Restart=on-failure
RestartSec=5
# Give agents a stable cwd home for first workspace
WorkingDirectory=%h/fleet
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
Environment=HOME=%h

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now herdr-server.service
```

VERIFY:
```bash
systemctl --user is-enabled herdr-server.service
systemctl --user status herdr-server.service --no-pager
export PATH="$HOME/.local/bin:$PATH"
herdr status server
herdr status
```
Expected: unit `enabled` and `active (running)`; `herdr status server` reports a live server (exact text varies by version; must not be "not running" / connection refused).

STOP CONDITION: unit in failed state. Run `journalctl --user -u herdr-server.service -n 50 --no-pager` and fix PATH / binary permissions. If Herdr refuses nested or non-TTY start, run an interactive `herdr` once over SSH to complete first-run onboarding, then restart the unit.

### 3.7.4 Reboot survival test

Shell: `guest-bash (agent with sudo)`:

```bash
sudo reboot
```

After guest is back (VBoxAutostart + Tailscale): from MacBook:

```bash
ssh agent@$GUEST_TS_IP 'export PATH=$HOME/.local/bin:$PATH; systemctl --user is-active herdr-server.service; herdr status server'
```

Expected: `active`; server status healthy without needing a manual `herdr` first.

STOP CONDITION: unit inactive after boot. Confirm linger (`loginctl show-user agent -p Linger`), then `systemctl --user enable --now herdr-server.service` again.

---

## 3.8 Claude Code Remote Control (server mode for Android)

Prerequisites already done: full `/login` (3.5.1), project directory trusted at least once.

### 3.8.1 Start Remote Control server mode

Remote Control is outbound HTTPS only (no inbound port). Session runs on this guest; phone attaches via Claude app / claude.ai/code.

Shell: `guest-bash (agent)` - ideally inside a Herdr pane so the process survives detach:

```bash
export PATH="$HOME/.local/bin:$PATH"
mkdir -p "$HOME/fleet/workspaces"
cd "$HOME/fleet/workspaces"
# First time in a directory, run interactive claude once to accept workspace trust, then:
claude remote-control --name "fleet-ubuntu"
```

Useful flags (from Anthropic Remote Control docs):
- `--name "fleet-ubuntu"` - visible title in session list
- `--spawn same-dir` (default) or `worktree` for isolated on-demand sessions
- `--capacity 32` default max concurrent sessions in server mode
- `--continue` / `--session-id` to resume (v2.1.200+)
- Press spacebar in the UI to show QR for the phone

Do not use `claude setup-token` auth for this process.

### 3.8.2 Push notification `/config` settings

Inside an interactive `claude` session (or after connecting Remote Control):

1. Run `/config`
2. Set:
   - Enable Remote Control for all sessions = `true` (optional but useful on a dedicated fleet box)
   - Push when Claude decides = on (proactive: long task finished)
   - Push when actions required = on (permission prompts / questions)
3. On Android: install Claude app, sign in with the same account, allow notifications; exempt Claude from aggressive battery optimization if pushes delay.

If `/config` shows No mobile registered: open the Claude Android app once so it refreshes its push token, then reconnect Remote Control.

### 3.8.3 Network outage timeout (documented)

If the guest is awake but cannot reach the network for more than roughly 10 minutes, the Remote Control session times out and the process exits. After recovery, start again:

```bash
claude remote-control --name "fleet-ubuntu"
```

Keep this process under Herdr so you can see it die and restart it; consider a simple restart loop later if needed (not required for initial bring-up).

### 3.8.4 OWNER ACTION - phone attach

1. On Android Claude app: open Code tab / session list.
2. Select the session named `fleet-ubuntu` (green computer icon when online), or scan the QR / open the session URL from the guest terminal.
3. Send a short prompt ("ping from phone") and confirm the guest session receives it.

VERIFY:
```bash
# guest: remote-control process still running
pgrep -af 'claude remote-control' || pgrep -af 'claude.*remote'
```
Expected: at least one claude remote-control process while testing.

STOP CONDITION: "Remote Control requires a full-scope login token" - re-do 3.5.1 with `/login`, unset setup-token env vars.  
STOP CONDITION: "not enabled for your account" - plan/entitlement; owner fixes on claude.ai admin/account, then `/logout` + `/login`.

---

## 3.9 SECTION VERIFICATION BLOCK

Run all of the following as `agent` over Tailscale SSH after a guest reboot. Every line must pass before Section 3 is done.

Shell: `guest-bash (agent)` (and phone OWNER ACTION where noted)

```bash
export PATH="$HOME/.local/bin:$PATH"
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"

echo "=== identity / network ==="
whoami                    # agent
timedatectl | grep Tokyo  # Asia/Tokyo
tailscale ip -4           # 100.x.y.z
ss -lntp | grep ':22'     # listen on 100.x only

echo "=== base tools ==="
git --version && jq --version && python3 --version && node -v && npm -v && gh --version

echo "=== agent CLIs present ==="
claude --version
grok --version 2>/dev/null || command -v grok
herdr --version
treehouse --version 2>/dev/null || command -v treehouse
no-mistakes version 2>/dev/null || no-mistakes --version
command -v gh-axi && command -v tasks-axi && command -v quota-axi

echo "=== authentication ==="
test -f "$HOME/.claude/.credentials.json" && stat -c '%a' "$HOME/.claude/.credentials.json"  # 600
test -f "$HOME/.grok/auth.json" && echo GROK_AUTH_OK
gh auth status
# Claude full-scope proof: remote-control must not error on token scope
# (start briefly if not already running under Herdr)
pgrep -af claude || true

echo "=== linger + user services ==="
loginctl show-user agent --property=Linger   # Linger=yes
systemctl --user is-active herdr-server.service
herdr status server
systemctl --user list-units 'no-mistakes*' --no-pager || no-mistakes daemon status 2>/dev/null || true

echo "=== unattended reboot guard ==="
grep -R 'Automatic-Reboot' /etc/apt/apt.conf.d/ | grep -v '^Binary'
# must include Automatic-Reboot "false"
```

Reboot survival (mandatory):

```bash
sudo reboot
# wait for VBoxAutostart + tailscale; then from MacBook:
ssh agent@$(tailscale ip -4 2>/dev/null || echo GUEST_TS_IP) \
  'export PATH=$HOME/.local/bin:$PATH; systemctl --user is-active herdr-server.service; herdr status server'
```

Expected after reboot without re-login: `herdr-server.service` is `active`; `herdr status server` healthy.

Remote Control from phone (OWNER ACTION):
- Session `fleet-ubuntu` visible and online in Claude Android app.
- Send "ping"; guest pane shows the message.
- Push toggles set under `/config` (Push when Claude decides + Push when actions required).

Section 3 complete only when:
1. `claude` / `grok` / `gh` authenticated as above  
2. Herdr server comes back after guest reboot without manual attach  
3. Remote Control reachable from the Android phone  

Hand off to the next section (repo layout, bare remotes for PII, agent fleet workflows) only after this block is green.
