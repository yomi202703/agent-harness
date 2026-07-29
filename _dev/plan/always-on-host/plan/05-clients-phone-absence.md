# SECTION 5: CLIENTS, PHONE, AND SURVIVING THE OWNER'S ABSENCE

Goal: humans reach the guest fleet from MacBook and Android (including abroad), and the stack recovers unattended after power loss, Windows Update, and gaming load. Acceptance drills must pass before travel.

Audience: Claude Code agent on Windows for guest-side install steps; owner on MacBook / Android for client and OWNER ACTION steps.
Shell tags: `PowerShell (Admin)`, `PowerShell (user)`, `bash (guest)`, `bash (MacBook)`, `Android UI`, `OWNER ACTION`.

Prerequisites (must already be true from Sections 1-4):
- Guest Ubuntu LTS boots via VBoxAutostart with no interactive Windows logon.
- Tailscale is up on: Windows host, Linux guest, MacBook, Android phone (same tailnet).
- SSH key auth works: MacBook -> guest over Tailscale (no password prompt).
- Herdr server runs on the guest (session layer). Named session if used: record it as `$HERDR_SESSION` (default unnamed session is fine; if named, examples use `agents`).
- You can resolve guest Tailscale identity. On any device with Tailscale:

```bash
# bash (MacBook) or bash (guest) - list MagicDNS names and online status
tailscale status
```

Copy the guest's MagicDNS name (example shape: `fleetbox.tailXXXX.ts.net` or short name `fleetbox`). Below, that value is written as `GUEST` - replace every `GUEST` with the name from `tailscale status`, not a placeholder guess.

---

# PART A - CLIENTS

## 5.1 Decide the MacBook attach mode (read once; do not re-argue later)

There are exactly two supported ways to drive the remote Herdr server:

| Mode | Command | Where Herdr client runs | Clipboard image paste from Mac | Survives laptop sleep / Wi-Fi change |
| --- | --- | --- | --- | --- |
| A. Thin client (recommended daily) | `herdr --remote GUEST` | MacBook (streams remote UI over SSH) | Yes (Herdr bridges image paste to remote temp path) | Connection dies; re-run same command. Agents keep running on guest. |
| B. SSH then local Herdr | `ssh GUEST` then `herdr` | Guest | Text paste only; no desktop image clipboard bridge | SSH dies; re-ssh + `herdr`. Agents keep running on guest. |

Facts from Herdr docs (persistence/remote + how-to-work + configuration):
- Both modes leave panes and agents in the guest Herdr server when the client detaches or the network drops.
- Detach intentionally: `ctrl+b` then `q`. Panes keep running. Reattach with the same mode.
- `herdr --remote` uses OpenSSH only. It builds a temporary SSH config that includes your `~/.ssh/config`, then adds fallback `ServerAliveInterval` / `ServerAliveCountMax`, and a private per-attach ControlMaster socket. Your own keepalive values win if set.
- Native Windows `herdr --remote` is not supported in Herdr's Windows beta. Irrelevant for MacBook; relevant if someone tries attach from the Windows host binary.

### mosh / Eternal Terminal - known limitation

Do NOT wrap `herdr --remote` in mosh or Eternal Terminal.

- `herdr --remote` is an OpenSSH thin client: it needs SSH auth, optional ControlMaster, and a normal SSH channel to start/attach the remote Herdr server and stream the UI.
- mosh is not SSH. It replaces the transport with its own UDP protocol after a brief SSH bootstrap. It does not carry OpenSSH ControlMaster, the same forwarding model, or Herdr's remote-attach SSH management. Running `mosh GUEST -- herdr --remote ...` or expecting `herdr --remote` over a mosh session is unsupported and fails or silently degrades.
- Eternal Terminal improves reconnect for a remote shell, not for Herdr's thin-client protocol. ET is optional only for mode B if you want a sticky shell; it does not replace `herdr --remote`.

When mosh helps: phone or flaky-network mode B only - `mosh user@GUEST`, then run `herdr` on the guest. Herdr's own server still owns persistence; mosh only makes the outer shell sticky.

### What happens on reconnect (exact behavior)

1. Laptop sleeps or Tailscale blips while `herdr --remote` is open: local thin client exits or freezes; guest Herdr server and all agent panes continue.
2. Laptop wakes / network returns: you do not get automatic GUI reattach. You type the morning command again (5.3). Server attaches; pane layout and agent state are whatever the guest server still holds.
3. Intentional detach (`ctrl+b q`): same reattach path.
4. Full `herdr server stop` on guest: session ends; agents stop. Do not run this while away unless you mean it.

---

## 5.2 MacBook SSH config for painless reattach

Shell: bash (MacBook)

Resolve the guest Tailscale IP or MagicDNS from `tailscale status`. Prefer MagicDNS name as `HostName`.

```bash
# Create or edit ~/.ssh/config - use your real GUEST MagicDNS and Mac user that matches the guest login.
# Discover Mac username: whoami
# Discover guest username (if unknown): ssh into guest once with the account you already set up in Sections 3-4.
mkdir -p ~/.ssh
chmod 700 ~/.ssh
touch ~/.ssh/config
chmod 600 ~/.ssh/config
```

Put the keychain lines FIRST, before any host block. They are what makes the passphrase a
one-time cost: macOS loads the key from the keychain on first use and keeps doing so
across reboots. Without them the key must be re-added by hand after every Mac restart,
which is exactly the step a traveller forgets, and the failure looks like the guest
refusing the connection rather than like a missing key.

```
Host *
  UseKeychain yes
  AddKeysToAgent yes
```

Then append the host block (edit HostName to the real tailnet name):

```
Host agent-fleet
  HostName GUEST
  User agent
  IdentityFile ~/.ssh/id_ed25519
  IdentitiesOnly yes
  # Keepalives: detect dead peers; Herdr remote also adds its own fallbacks, your values win
  ServerAliveInterval 30
  ServerAliveCountMax 4
  TCPKeepAlive yes
  # Connection reuse for rapid reattach and herdr --remote
  ControlMaster auto
  ControlPath ~/.ssh/cm-%r@%h:%p
  ControlPersist 10m
  # Faster reconnect after sleep (do not use with JumpHost unless you understand agent forwarding)
  Compression no
```

Load the key into the keychain once. With the `Host *` block above this is the only time
it is needed; without it, this line comes back after every restart.

```bash
# bash (MacBook)
ssh-add --apple-use-keychain ~/.ssh/id_ed25519
# Older OpenSSH without keychain flag:
# ssh-add ~/.ssh/id_ed25519
```

Done on the MacBook 2026-07-29: key `SHA256:DFqGNVq8ecwX2XojYYkiqfGIDiGJOIufUE9xbcyqZa0`,
passphrase set, loaded into the agent. `~/.ssh/config` did not exist and still has to be
written here. FileVault was also off and is now on, so the private key at rest is behind
the login password.

VERIFY:
```bash
# bash (MacBook)
ssh -G fleet-guest | egrep 'hostname|user|serveraliveinterval|controlmaster|controlpath|identityfile'
ssh fleet-guest 'echo OK && hostname && whoami'
```
Expected:
- `hostname` is the GUEST MagicDNS or IP you set.
- `serveraliveinterval 30`, `controlmaster auto`.
- Second command prints `OK`, guest hostname, guest username. No password prompt.

STOP CONDITION:
- `Permission denied (publickey)`: fix key install on guest before any Herdr remote work. Do not proceed to 5.3.
- `Could not resolve hostname`: Tailscale not connected on Mac, or MagicDNS off. On Mac: open Tailscale menu -> Connected; then `tailscale status` must list GUEST as active. Enable MagicDNS in Tailscale admin console if short names fail but `100.x` IPs work - then set `HostName` to the `100.x` address as a temporary workaround.

Gotcha: if another process holds a broken ControlMaster socket after a crash, clear it:
```bash
ssh -O exit fleet-guest 2>/dev/null
rm -f ~/.ssh/cm-*
```

---

## 5.3 MacBook: one morning command (daily use)

Shell: bash (MacBook)

Recommended (mode A - thin client):

```bash
herdr --remote fleet-guest
```

If you use a named Herdr session on the guest (example name `agents`):

```bash
herdr --remote fleet-guest --session agents
```

If `herdr` is not on the Mac PATH, install the same major version family as the guest (Herdr remote prefers a matching remote binary; interactive attach can install to remote `~/.local/bin` if missing). Verify local install:

```bash
herdr --version
```

Fallback (mode B - phone-identical path, no image clipboard bridge):

```bash
ssh fleet-guest
herdr
# or: herdr --session agents
```

VERIFY:
```bash
# After attach, inside Herdr you should see existing panes/agents from the guest.
# From a second Mac terminal without attaching:
ssh fleet-guest 'herdr session list 2>/dev/null; pgrep -a herdr | head'
```
Expected: at least one herdr server process on guest; session list shows the session you use.

STOP CONDITION:
- `herdr --remote` fails with SSH auth errors: re-run 5.2 VERIFY. Stop.
- Remote binary missing / platform mismatch: on guest install Herdr for linux x86_64 per Section 4, confirm `which herdr` and `herdr --version` on guest, then retry.
- Attach opens an empty new session: you are hitting a different named session or a different user home. Check `User` in SSH config matches the account that runs the fleet Herdr server.

---

## 5.4 Android: Tailscale first

Shell: Android UI + OWNER ACTION where noted

Steps:
1. OWNER ACTION: Install "Tailscale" from Google Play (`com.tailscale.ipn`).
2. OWNER ACTION: Open app -> Log in with the same Tailscale account as the desktop and MacBook (browser OAuth - agent cannot do this).
3. Toggle Connected / VPN on. Accept Android VPN permission.
4. In the app device list, confirm Windows host and Linux guest both show as connected (not "last seen" stale).

VERIFY (from phone):
- Tailscale app shows GUEST online.
- Optional: install a terminal later (5.6) and run `ping -c 3 GUEST` or open SSH - for now, MagicDNS name resolution in Tailscale's machine list is enough.

From guest, confirm phone appears:
```bash
# bash (guest)
tailscale status | grep -i android || tailscale status
```
Expected: phone node listed with a recent handshake when phone is connected.

STOP CONDITION:
- Phone online but cannot reach GUEST: check Tailscale ACL (default personal tailnet allows all devices of the same user). If custom ACLs exist, add phone -> guest :22 and :443 as needed. Do not continue phone drills until `tailscale ping GUEST` works from a phone SSH client or Collie URL loads.

Gotcha: Android battery optimization can kill the Tailscale VPN in the background. Exempt Tailscale: Settings -> Apps -> Tailscale -> Battery -> Unrestricted (wording varies by OEM).

---

## 5.5 Android: Claude Code Remote Control (Claude panes only)

What Remote Control is: the Claude Android app (or claude.ai/code) becomes a window into a Claude Code process running on the guest. Execution and files stay on the guest; conversation syncs through Anthropic over HTTPS. The guest must keep the `claude` process running (inside Herdr).

What Remote Control does NOT cover (say this so nobody is surprised):
- It only sees Claude Code sessions that have Remote Control enabled.
- It does not show grok workers, Codex, plain shells, or other Herdr panes.
- It is not a Herdr fleet dashboard. Full fleet visibility is Collie / SSH (5.6).

Requirements (from Anthropic docs, research preview):
- claude.ai subscription (Pro/Max/Team/Enterprise). API keys / Bedrock / Vertex / Foundry are not supported.
- Same account on guest CLI and on the phone app.
- Guest has completed workspace trust in that project once.
- Team/Enterprise: Owner may need to enable Remote Control in claude.ai admin settings.

### Guest: enable Remote Control on the Claude session

Shell: bash (guest), inside the Herdr pane that runs Claude Code

One-shot for current session:
```text
/remote-control
```
or shorter:
```text
/rc
```

Or start Claude with Remote Control:
```bash
claude --remote-control
# server mode (waits for remote clients):
# claude remote-control --name fleet-main
```

Push settings (required for phone alerts):
```text
/config
```
Enable both:
- `Push when Claude decides` - long task finished / Claude wants to notify you
- `Push when actions required` - permission prompts and questions

Optional auto-connect every interactive session:
- In `/config`, set `Enable Remote Control for all sessions` to true

### Phone: find the session

Shell: Android UI - OWNER ACTION

1. Install "Claude" by Anthropic from Google Play.
2. Sign in with the same claude.ai account used on the guest (`claude` `/login`).
3. Allow notification permission for Claude.
4. Open app -> Code (navigation) -> session list. Remote Control sessions show a computer icon with a green status when online.
5. Or open the session URL / scan QR from the guest terminal (`/remote-control` status panel, or spacebar QR in `claude remote-control` server mode).

VERIFY:
- Phone session list shows the guest session name (hostname-prefixed auto name or the name you passed).
- From phone, send a short message; it appears in the guest terminal session.
- Trigger a permission prompt on guest; with `Push when actions required` on, phone receives a push (may take a few seconds). If `/config` says `No mobile registered`, open the Claude app once on the phone to refresh the push token, then reconnect Remote Control.

STOP CONDITION:
- "Remote Control requires a claude.ai subscription" / API-key auth: run `claude auth login` on guest with claude.ai OAuth, unset `ANTHROPIC_API_KEY` if set. Stop until fixed.
- Session ends when terminal closes: Remote Control dies with the local `claude` process. Fleet design must keep Claude inside Herdr panes on the guest, not on a laptop.
- Network outage > ~10 minutes on an awake machine: documented session timeout; restart Claude / `/remote-control` after recovery.
- Android push missing: exempt Claude from battery optimization; confirm both `/config` push toggles; known intermittent bugs exist - fall back to Collie push (5.6) or ntfy (5.12) for hard pages.

---

## 5.6 Android: whole-fleet visibility - evaluate and pick one

| Option | Sees full Herdr herd | Push when agent needs you | Maturity on this stack | Verdict |
| --- | --- | --- | --- | --- |
| AltanS/collie (Herdr plugin + PWA over Tailscale) | Yes | Yes (Web Push optional) | Real, listed on herdr.dev/plugins, active mid-2026 (v0.15.x line). Uses Herdr socket API (`session.snapshot` poll + event stream poke). Linux guest is the supported host. | Recommended primary |
| Moshi (getmoshi.app, Google Play) | Yes (raw TUI via SSH/mosh) | Agent-hook based, free tier includes terminal + limited push | Shipping Android build; free tier is a full SSH terminal (saved connection limits on free). Herdr docs cite Moshi for phone SSH. | Recommended fallback terminal |
| Termius | Yes via SSH | No first-class agent push | Mature SSH client; free tier exists | OK fallback if already installed |
| Plain SSH (ConnectBot, etc.) | Yes | No | Fine, worse mobile TUI UX | Last resort |

### Blunt assessment of collie

- Real: https://github.com/AltanS/collie - community Herdr plugin, Bun bridge + React PWA, `tailscale serve` front door.
- Maintained: multi-release, install via `herdr plugin install AltanS/collie`, Herdr marketplace entry.
- Socket model: bridge talks JSON-RPC to Herdr's local socket; browser never touches the socket. Event stream accelerates poll; snapshot poll is still the model. This matches Herdr's architecture (not a fake screen scraper).
- Immature / sharp edges: security is "remote shell as you" by design - anyone who can open the URL can type into panes. Must stay tailnet-only (`tailscale serve`, never `funnel`). Fresh install warns until you set `COLLIE_TRUSTED_USER` and `COLLIE_PUBLIC_HOSTS`. Needs Bun, Herdr >= 0.7, `loginctl enable-linger` for unattended boot. Windows host install is experimental; you install on the Linux guest only.
- Recommendation: install Collie as the daily phone UI for the whole herd. Keep Claude Remote Control for Claude-specific push/approve. Keep Moshi or Termius installed as emergency full TUI.

### Install Collie on the guest

Shell: bash (guest) - as the same user that runs Herdr

```bash
# Herdr server must be running first
herdr session list || herdr server start &
sleep 1
ls -la ~/.config/herdr/herdr.sock

# Install plugin (builds UI; needs network)
herdr plugin install AltanS/collie

# Start bridge + tailscale serve
herdr plugin action invoke start --plugin herdr.collie
```

If action output is JSON-wrapped, read human banner via:
```bash
herdr plugin log list --plugin herdr.collie
# or clone and use scripts/collie-ctl.sh status
```

Enable lingering so systemd --user collie survives reboot without interactive login:
```bash
loginctl enable-linger "$USER"
loginctl show-user "$USER" | grep Linger
```
Expected: `Linger=yes`.

Harden (required before travel):
```bash
# Find config dir
herdr plugin config-dir herdr.collie
# Typically: ~/.config/herdr/plugins/config/herdr.collie
CFG="$(herdr plugin config-dir herdr.collie)"
cp -n /path/to/collie/.env.example "$CFG/.env" 2>/dev/null || true
# If no example yet, create .env:
# Discover tailnet login (email) and MagicDNS:
tailscale status --json | head -c 2000
# Set these two (replace with YOUR values from tailscale):
# COLLIE_TRUSTED_USER=you@example.com
# COLLIE_PUBLIC_HOSTS=GUEST.tailXXXX.ts.net
nano "$CFG/.env"
herdr plugin action invoke restart --plugin herdr.collie
```

VERIFY:
```bash
herdr plugin action invoke status --plugin herdr.collie
# or: scripts/collie-ctl.sh status if using a linked clone
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8787/
tailscale serve status
```
Expected:
- Status banner shows Collie running, local `http://127.0.0.1:8787`, tailnet `https://GUEST...`.
- curl returns `200`.
- `tailscale serve status` shows HTTPS proxy to port 8787, tailnet only (not funnel).

On Android:
1. Tailscale connected (5.4).
2. Chrome -> open the `tailnet` URL from status.
3. Menu -> Install app / Add to Home screen.
4. Agents list should populate; footer shows Collie version stamp.

STOP CONDITION:
- `Os { NotFound }` on `herdr plugin ...`: Herdr server not running (socket missing). Start Herdr, confirm socket path, retry.
- `tailscale serve failed`: run `sudo tailscale set --operator=$USER` once (needs admin), or log in with `tailscale up`. Bridge may still listen on loopback only - phone cannot reach until serve works.
- Page loads empty / 403 cross-origin: wrong origin or Host; set `COLLIE_PUBLIC_HOSTS` / `COLLIE_ALLOWED_ORIGINS` to exact MagicDNS HTTPS origin and restart.
- After reboot Collie gone: lingering not enabled - re-run `loginctl enable-linger`.

### Optional Collie Web Push
```bash
# bash (guest)
cd "$(herdr plugin config-dir herdr.collie)/../.." 2>/dev/null || true
# From collie checkout if linked:
bun add web-push
bunx web-push generate-vapid-keys
# Put COLLIE_VAPID_PUBLIC, COLLIE_VAPID_PRIVATE, COLLIE_VAPID_SUBJECT in .env
herdr plugin action invoke restart --plugin herdr.collie
# Test: scripts/collie-ctl.sh push-test
```

### Moshi fallback (emergency full terminal)

Shell: Android UI - OWNER ACTION

1. Install Moshi from Google Play (`app.getmoshi.android` per Moshi docs).
2. Free tier includes full SSH terminal (limited saved connections - one guest is enough).
3. Add host: HostName = GUEST MagicDNS, User = guest Linux user, key auth (import the same key or generate a phone-only key and append pubkey to guest `~/.ssh/authorized_keys`).
4. Connect over Tailscale (phone VPN on). Transport: SSH. On connect run `herdr` (mode B). Do not expect `herdr --remote` from the phone binary.

VERIFY: open Moshi -> SSH session -> `herdr` shows the same herd as MacBook attach.

---

# PART B - SURVIVING WEEKS ALONE

## 5.7 Smart plug class (Japan) and what it can fix

Shell: OWNER ACTION (purchase + physical install)

Recommend: TP-Link Tapo Wi-Fi smart plug sold for the Japanese market with PSE mark and Type-A (or JP) 100 V rating. Concrete class: Tapo P100 / P105 / equivalent JP SKU from Amazon.co.jp or electronics retail (Yodobashi, Bic, etc.). Requirements on the box:
- 100 V AC, 50/60 Hz
- PSE mark (electrical safety for Japan)
- Wi-Fi 2.4 GHz control via Tapo app (cloud remote from abroad)
- Continuous load rating above the PC PSU wall draw (desktop + monitor idle often < 200 W; leave headroom - if PSU is 750 W class, pick a plug rated >= 10 A / 1000 W continuous if available, or put only the PC on the plug and leave monitor on a dumb outlet)

Why Tapo class: remote on/off from the phone app over the internet without a separate hub; widely stocked in Japan; Matter variants exist but app cloud control is what you need from another continent.

### What a smart plug CAN fix
- Guest + host hung hard enough that SSH/Tailscale are dead: cut power 10s, restore power -> BIOS AC-restore -> Windows boots -> VBoxAutostart starts VM -> Tailscale + Herdr return.

### What a smart plug CANNOT fix
- BIOS/firmware stuck on a prompt that needs a keyboard (USB device error, boot menu).
- Windows recovery / BitLocker / update screen waiting for local input (avoid BitLocker PIN at boot for this machine; if used, document recovery key and prefer TPM-only).
- Dead wall power, dead router, dead ISP at home.
- Smart plug itself offline (plug needs working 2.4 GHz Wi-Fi and cloud).
- Corrupted disk / failed boot loop.
- Thermal shutdown that immediately repeats after power returns.

Physical placement: plug into wall (not a flaky power strip with its own switch). PC PSU cable into smart plug. Label the plug in the Tapo app `fleet-pc`.

VERIFY (before travel):
1. Tapo app shows plug online while phone is on mobile data (Wi-Fi off).
2. Toggle OFF: PC loses power.
3. Toggle ON: PC powers up if BIOS AC-loss policy is correct (5.8).

STOP CONDITION: plug only works on home Wi-Fi ("local only"): fix Tapo account remote access / router AP isolation before relying on it abroad.

---

## 5.8 Recovery chain - three independent links

Order after power cut + restore:

```
smart plug restores AC
  -> BIOS "Restore on AC / AC Power Loss = Power On" (or Last State if you left it on)
    -> Windows boots without login for services
      -> VBoxAutostart starts the Ubuntu VM
        -> guest Tailscale + sshd + Herdr (+ Collie linger) come up
```

### Link 1 - BIOS AC power loss (OWNER ACTION)

Cannot be done by the agent.

1. Reboot PC -> mash the board's BIOS key (Del / F2 / F10 - printed on splash; AMD boards often Del or F2).
2. Find power policy. Vendor names differ:
   - `AC Power Loss` / `Restore AC Power Loss` / `After Power Loss` -> set `Power On` (preferred) or `Last State`.
   - Disable features that wait for keyboard: Power-On Password off for unattended, unless you accept no remote recovery.
3. Save & Exit.

VERIFY Link 1 alone:
- Pull wall cord for 15s (or smart plug OFF 15s) with OS shut down cleanly first for this isolated test.
- Restore power. PC should power on by itself with no front-panel button.
- Failure signature: stays off until power button - BIOS link broken. Do not travel until fixed.

### Link 2 - Windows + VBoxAutostart (agent-verifiable)

Shell: PowerShell (Admin) on Windows host

```powershell
# VBoxAutostart service should be Automatic and Running (exact service name from Section 2/3 install)
Get-Service | Where-Object { $_.Name -match 'VBox|VirtualBox' } | Format-Table Name, Status, StartType
# List VMs marked for autostart - use the VM name from earlier sections
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' list vms
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' showvminfo "YOUR_VM_NAME" | Select-String -Pattern 'State:|Autostart'
```

VERIFY: after a host reboot with nobody logging into a desktop session (use another machine via Tailscale SSH to Windows if enabled, or wait and check from guest side), VM state is `running`.

STOP CONDITION: VM only starts after interactive logon: Autostart service or autostart database misconfigured - return to Section 2/3, do not patch here.

### Link 3 - Guest network + Herdr

Shell: bash (guest) after VM is up

```bash
tailscale status
systemctl is-active ssh || systemctl is-active sshd
pgrep -a herdr || herdr session list
# Collie if installed:
systemctl --user is-active collie 2>/dev/null || true
```

VERIFY: Tailscale online, SSH active, Herdr server present.

Prove each link independently in Test 1 (5.9) before combining with gaming/update tests.

---

## 5.9 ACCEPTANCE TESTS (owner drills before travel)

Run in order. Do not travel until all five pass. Record date and pass/fail in a note on the MacBook.

Assumptions for all tests:
- At least one long-running agent pane exists on guest Herdr (e.g. Claude mid-task or a sleep loop pane you can recognize).
- You can measure from MacBook: `ssh fleet-guest '...'` and `herdr --remote fleet-guest`.

### Test 1 - Hard power loss mid-task

Purpose: full chain recovery with nobody logging into Windows.

Steps:
1. On MacBook: `herdr --remote fleet-guest` - confirm agent pane is mid-task (or run `while true; do date; sleep 30; done` in a shell pane and note timestamps).
2. Detach client (`ctrl+b q`).
3. OWNER ACTION: smart plug OFF (or pull PC power cord). Wait 20 seconds.
4. OWNER ACTION: smart plug ON (or restore cord). Start a 10-minute timer. Do not touch keyboard/mouse on the desktop.
5. From MacBook every 1-2 minutes:
```bash
# bash (MacBook)
tailscale status | egrep 'GUEST|windows-host-name'
ssh fleet-guest 'date; uptime; pgrep -a herdr | head -3'
```
6. When SSH works: `herdr --remote fleet-guest` and confirm the same session/panes.

Pass criteria:
- Windows host returns on Tailscale without interactive logon.
- Guest returns on Tailscale; SSH works.
- Herdr server running; prior panes present (or agent resume policy restored agents - empty brand-new session is a FAIL unless you intentionally ran `herdr server stop`).
- Wall time from power restore to SSH OK typically under 10 minutes (document yours).

Failure signatures:
| Symptom | Broken link |
| --- | --- |
| PC stays off | Smart plug or BIOS AC-loss (5.7/5.8) |
| Host online, guest never appears | VBoxAutostart / VM not set to autostart |
| Guest online, SSH refuse | sshd not enabled on guest |
| SSH OK, empty Herdr / no agents | Herdr not started at boot / wrong user / session not restored |
| Needs local Windows login banner before VM runs | Autostart tied to logon - Section 2/3 defect |

### Test 2 - Windows Update restart

Purpose: planned reboot path, same as unattended patch Tuesday.

Steps:
1. Start recognizable agent work on guest; detach Mac client.
2. On Windows host (PowerShell Admin) schedule an immediate restart:
```powershell
# PowerShell (Admin)
shutdown /r /t 60 /c "fleet acceptance test 2"
# Cancel if needed: shutdown /a
```
3. Optionally trigger pending updates via Settings -> Windows Update -> Restart now (OWNER ACTION if UI required).
4. Do not log into the desktop after reboot. From MacBook wait and poll as in Test 1.

Pass criteria: same as Test 1 after reboot (host + guest + Herdr without interactive logon).

Failure signatures:
| Symptom | Meaning |
| --- | --- |
| Host stuck at "Getting Windows ready" for >30 min | Update issue; stay home until updates finish cleanly once |
| Host up, VM aborted | Autostart policy or VM was in saved state incompatible with autostart - fix VM start-up mode to hard boot, not restore-saved-state-only |
| BitLocker or update UI needs keypress | Unattended path broken; change boot policy before travel |

### Test 3 - Game 2 hours on Windows host

Purpose: guest not starved of CPU/RAM while gaming (RX 7800 XT + Ryzen, 32 GB RAM).

Before game - baseline (PowerShell user on host + bash guest):
```powershell
# PowerShell (user) on Windows
Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize, FreePhysicalMemory
Get-Process | Where-Object { $_.ProcessName -match 'VirtualBox|VBox' } | Format-Table ProcessName, Id, @{N='WS_MB';E={[int]($_.WorkingSet64/1MB)}}, CPU -AutoSize
```
```bash
# bash (guest)
free -h
nproc
# 60-second CPU sample while agents idle
top -b -n 3 -d 5 | head -40
```

During game (Steam / Riot title, ~2 hours real play):
```bash
# bash (MacBook) - poll every 10-15 minutes
ssh fleet-guest 'date; free -h | head -2; uptime; ps -eo pid,pcpu,pmem,comm --sort=-pcpu | head -12'
```
On host mid-game (Alt-Tab carefully or from Mac via Windows Tailscale SSH if enabled):
```powershell
Get-Process | Where-Object { $_.ProcessName -match 'VirtualBox|VBox' } | Format-Table ProcessName, @{N='WS_MB';E={[int]($_.WorkingSet64/1MB)}}, CPU
```

Pass criteria:
- Guest remains reachable on Tailscale entire time (no multi-minute drop).
- Guest memory: no OOM killer massacres (`dmesg | grep -i 'out of memory'` empty of new hits); free RAM not stuck at ~0 with thrashing.
- Load average on guest not pegged at >> nproc for the whole session without progress (agents may use CPU; starvation = host VirtualBox process gets near-zero CPU while game runs and guest `uptime` load collapses with hung SSH).
- Herdr panes still accept input after the game session.
- Host: VM process still running; no VirtualBox crash dialog.

Failure signatures:
| Symptom | Meaning |
| --- | --- |
| Guest Tailscale drops only while gaming | GPU/NIC power management or host overload - revisit Section 1 NIC power; lower VM CPU count / RAM |
| OOM in guest dmesg | Guest RAM too high vs host 32 GB - reduce VM memory |
| VM paused/aborted | VirtualBox conflict with full-screen exclusive GPU - adjust VM graphics (VMSVGA, fewer monitors), avoid hardware bugs |
| Agents freeze but SSH OK | CPU starvation - cap game FPS/background, or reserve cores for VM in BIOS/Windows |

Suggested headroom targets for this machine (adjust if Section 2 set different): guest RAM typically 12-16 GB max on a 32 GB host when gaming; leave >= 12 GB for Windows + game.

### Test 4 - Phone on mobile data only: decision prompt

Purpose: abroad-like path (no home Wi-Fi).

Steps:
1. On guest: ensure a Claude Code pane has Remote Control + both push toggles (5.5), OR Collie push configured (5.6).
2. On Android: Wi-Fi OFF. Mobile data ON. Tailscale connected.
3. Confirm `tailscale status` on phone shows GUEST.
4. Trigger a decision:
   - Claude: force a permission prompt (e.g. a tool that needs approval), or ask Claude to `notify me when done` after a short sleep command.
   - Collie: block an agent on input, or run Collie `push-test` from guest.
5. Receive push or open Collie/Claude app and answer the prompt.
6. Confirm on MacBook/guest that the answer arrived and the agent continued.

Pass criteria:
- Phone reaches guest services over cellular + Tailscale.
- At least one path delivers a prompt (Claude RC and/or Collie).
- Answer from phone is visible in the guest session.

Failure signatures:
| Symptom | Meaning |
| --- | --- |
| Tailscale disconnects on cellular | Phone battery restriction / carrier VPN conflict |
| Tailscale OK, Collie URL hangs | `tailscale serve` down or MagicDNS; check guest `tailscale serve status` |
| Claude push never arrives | Push toggles / mobile registration / Android battery; use Collie or Moshi as backup |
| Can view but not type in Collie | Device gate / trusted user mismatch |

### Test 5 - Close MacBook, leave 4 hours, work continued

Purpose: laptop is not part of the compute path.

Steps:
1. Start multi-hour agent work on guest via `herdr --remote fleet-guest`.
2. Detach (`ctrl+b q`). Confirm with a second check: `ssh fleet-guest 'pgrep -a claude; pgrep -a herdr'`.
3. Close MacBook lid (sleep). Leave house ~4 hours (or simulate by leaving Mac asleep on a shelf).
4. Optionally start additional work from phone (Test 4 path) mid-window.
5. Return: open Mac, Tailscale up, run morning command `herdr --remote fleet-guest`.

Pass criteria:
- Agents progressed or finished without the Mac (git commits, logs, pane output timestamps spanning the absence).
- Reattach shows the same session; no dependency on Mac processes.
- healthchecks pings (5.12) show no down interval covering the whole window (optional if monitor already installed).

Failure signatures:
| Symptom | Meaning |
| --- | --- |
| Work stopped when Mac slept | You accidentally ran agents on the Mac Herdr, not guest - fix workflow |
| Session empty on return | Guest rebooted without session restore; check Herdr boot + `resume_agents_on_restore` |
| Cannot reattach | Network/SSH only - guest may still be fine; use phone path |

---

## 5.10 Monitoring while away - ONE recommendation

Recommendation: Healthchecks.io free dead-man's switch from the guest (and optional second check from the Windows host). No cost for hobby use (up to 20 checks). Alerts by email (and Telegram/etc. if you add integrations). This pages you when the host/guest dies or loses network - Tailscale admin UI alone does not push reliably enough.

Why not only Tailscale device status: you must open the app; no guaranteed push when a node goes offline on free personal use.
Why not only ntfy: excellent for push UX, but you still need a dead-man's cron; Healthchecks owns schedule + alerting, and can webhook to ntfy if you want phone push later.
Why not Uptime Kuma on the guest: if the guest dies, the monitor dies with it (unless hosted off-box). Healthchecks.io is off-box by design.

### Setup (exact)

OWNER ACTION:
1. Create account at https://healthchecks.io (email login - browser).
2. Project -> Add Check.
3. Name: `fleet-guest-alive`.
4. Period: `5 minutes`. Grace: `5 minutes` (alert if no ping for 10 minutes total).
5. Copy the Ping URL (shape: `https://hc-ping.com/UUID`).

Shell: bash (guest)

```bash
# Store URL in a mode-600 file (replace with your real ping URL from the dashboard)
umask 077
mkdir -p ~/.config/fleet-monitor
# OWNER pastes real URL:
echo 'https://hc-ping.com/YOUR-UUID-HERE' > ~/.config/fleet-monitor/hc_guest.url
chmod 600 ~/.config/fleet-monitor/hc_guest.url

# Ping script: success only if Tailscale is up and Herdr socket exists
cat > ~/.config/fleet-monitor/ping-guest.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
URL=$(cat "$HOME/.config/fleet-monitor/hc_guest.url")
# Fail (no ping) if critical pieces missing - Healthchecks then alerts
tailscale status >/dev/null
test -S "$HOME/.config/herdr/herdr.sock" || test -S "${HERDR_SOCKET_PATH:-/nonexistent}"
# Optional: require sshd
systemctl is-active --quiet ssh || systemctl is-active --quiet sshd
curl -fsS -m 10 --retry 3 -o /dev/null "$URL"
EOF
chmod 700 ~/.config/fleet-monitor/ping-guest.sh

# Cron every 5 minutes
(crontab -l 2>/dev/null | grep -v ping-guest.sh; echo '*/5 * * * * '"$HOME"'/.config/fleet-monitor/ping-guest.sh') | crontab -
crontab -l
```

VERIFY:
```bash
~/.config/fleet-monitor/ping-guest.sh
# Dashboard should show check green / last ping just now
# Force a fail test: stop Herdr server briefly OR rename the url file - after period+grace, email arrives
```

Optional host check (detects "Windows up, VM dead"): second Healthchecks check `fleet-host-vbox`, period 5 min, ping from Windows Task Scheduler:

```powershell
# PowerShell (user) - create script once; paste host check UUID
$dir = "$env:USERPROFILE\.fleet-monitor"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
# Set URL in file:
# Set-Content -Path "$dir\hc_host.url" -Value 'https://hc-ping.com/HOST-UUID'
@'
$ErrorActionPreference = "Stop"
$url = Get-Content "$env:USERPROFILE\.fleet-monitor\hc_host.url"
$vm = & "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" showvminfo "YOUR_VM_NAME" --machinereadable
if ($vm -notmatch 'VMState="running"') { exit 1 }
Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 10 | Out-Null
'@ | Set-Content "$dir\ping-host.ps1"

# Register scheduled task every 5 min (current user; host must be logged out but task can be SYSTEM if you prefer)
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File $dir\ping-host.ps1"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration ([TimeSpan]::MaxValue)
Register-ScheduledTask -TaskName 'FleetHealthcheckHost' -Action $action -Trigger $trigger -Description 'Ping healthchecks if VM running'
```

Gotcha: Task Scheduler while no user is logged on requires "Run whether user is logged on or not" and stored credentials, or run as SYSTEM with a careful ACL on the script. Prefer guest-only check if host scheduling is painful; Test 1 already validates Autostart.

STOP CONDITION: pings never arrive at dashboard - guest has no outbound HTTPS (proxy/firewall). Fix network before travel.

---

## 5.11 RUNBOOK (owner abroad)

Symptom -> try in order. Stop when recovered. Prefer phone + Tailscale.

### A. Cannot reach the guest (SSH / Collie / MagicDNS fail)

1. Phone: Tailscale app connected? Toggle off/on. Exempt battery restrictions.
2. Tailscale admin (browser): is guest online? Is Windows host online?
3. If host online, guest offline: go to B.
4. If both offline: go to C.
5. If both online but SSH fails: wait 2 minutes (Tailscale rekey). Try guest Tailscale IP `100.x` from `tailscale status` instead of MagicDNS.
6. From phone Moshi/Termius: `ssh user@100.x`. If login works, Herdr attach: `herdr`.
7. If still dead after 15 min and host is offline: smart plug power cycle (C).

### B. Can reach Windows (host Tailscale/SSH) but not the guest

1. From host PowerShell (via Tailscale SSH to Windows if configured, or any remote Windows access you set up):
```powershell
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' list runningvms
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' showvminfo "YOUR_VM_NAME" | Select-String State
```
2. If VM not running:
```powershell
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' startvm "YOUR_VM_NAME" --type headless
```
3. If VM running but no Tailscale: use VirtualBox serial/GUI only if you have another remote desktop path; otherwise power-cycle VM:
```powershell
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' controlvm "YOUR_VM_NAME" acpipowerbutton
# wait 30s
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' startvm "YOUR_VM_NAME" --type headless
```
4. If start fails repeatedly: smart plug cycle whole PC (C). Accept possible dirty VM shutdown.

### C. Cannot reach either host or guest

1. Tapo app (mobile data): confirm smart plug online.
2. Toggle plug OFF. Wait 20 seconds. Toggle ON.
3. Wait up to 10 minutes. Watch Tailscale admin for host then guest.
4. If plug offline too: home internet/Wi-Fi is down - you cannot fix from abroad. Wait for ISP; contact a local human if critical.
5. If plug works but PC never boots: BIOS/hardware failure - needs human on site.

### D. Agents stopped but host and guest are up

1. `ssh fleet-guest`
2. `herdr session list` / `herdr` - inspect panes.
3. If server dead: `herdr` (starts server) or your Section 4 systemd unit: `systemctl --user status herdr` if you installed one.
4. If Claude RC dead but shell alive: reopen `claude --remote-control` in a pane.
5. If OOM: `free -h`; `dmesg | tail -50`; kill runaway processes; reduce concurrency.
6. Collie: `herdr plugin action invoke status --plugin herdr.collie` and `restart` if needed.

### E. Disk full

```bash
# bash (guest)
df -h
du -xh /home /var /tmp 2>/dev/null | sort -h | tail -20
# Docker if present:
docker system df 2>/dev/null
```
Actions in order:
1. Clear package cache: `sudo apt-get clean`
2. Vacuum journals: `sudo journalctl --vacuum-size=200M`
3. Truncate huge logs under `~/.config/herdr/` and project `logs/` after copying off anything needed
4. Remove old worktrees/build artifacts you recognize
5. NEVER delete client-PII bare repos to free space without offline backup

Windows host disk:
```powershell
Get-PSDrive -PSProvider FileSystem
```
Clear Temp, old VirtualBox logs under `%USERPROFILE%\.VirtualBox`, Recycle Bin.

---

## 5.12 SUMMARY CHECKLIST (single page)

### Daily use

| Who | Command / action |
| --- | --- |
| MacBook morning | `herdr --remote fleet-guest` (or `--session agents`) |
| MacBook detach | `ctrl+b` then `q` |
| MacBook fallback | `ssh fleet-guest` then `herdr` |
| Phone fleet UI | Tailscale ON -> Collie PWA URL |
| Phone Claude only | Claude app -> Code -> session (Remote Control) |
| Phone emergency TUI | Moshi/Termius -> SSH -> `herdr` |
| Do not use | `herdr --remote` over mosh; `tailscale funnel` on Collie |

### Before travel (must be green)

- [ ] Test 1 power cord / smart plug recovery passed
- [ ] Test 2 Windows Update restart passed
- [ ] Test 3 2h gaming, guest stable, metrics recorded
- [ ] Test 4 phone mobile-data decision prompt passed
- [ ] Test 5 MacBook closed 4h, work continued
- [ ] BIOS AC power loss = Power On
- [ ] Smart plug PSE 100 V, remote toggle works on cellular
- [ ] Healthchecks.io guest ping green; email alert tested once
- [ ] Collie: linger on, TRUSTED_USER + PUBLIC_HOSTS set, serve not funnel
- [ ] Claude `/config`: both push toggles on; phone registered
- [ ] SSH key only (no password auth dependency)

### Abroad emergency order

1. Tailscale status (phone + admin console)
2. Collie or SSH to guest -> `herdr`
3. If guest dead, host alive: VBoxManage startvm headless
4. If both dead: Tapo smart plug OFF 20s / ON -> wait 10 min
5. Healthchecks down email: treat as real until proven false positive
6. Disk/agents issues: runbook D/E over SSH

### Recovery chain (memory aid)

`smart plug -> BIOS power-on -> Windows services -> VBoxAutostart -> guest Tailscale/sshd/Herdr/Collie`

### Numbers to keep in your phone notes

- Guest MagicDNS: (from `tailscale status`)
- Guest Linux user: (from setup)
- VM name for VBoxManage: (from setup)
- Collie URL: `https://GUEST...` (from `collie` status)
- Healthchecks dashboard login: your email
- Tapo plug name: `fleet-pc`

---

End of SECTION 5.
