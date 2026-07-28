# SECTION 2: VIRTUALBOX AND THE AUTO-STARTING LINUX VM

Audience: Claude Code agent on Windows 11 Home (PowerShell), AMD Ryzen host, 32 GB RAM, Radeon RX 7800 XT.
Prerequisite from earlier sections (do not re-argue): Virtual Machine Platform / Hyper-V features are DISABLED so VirtualBox runs in native mode (not Hyper-V compatibility mode). If that is not done, STOP and finish that work first.

VM constants used below (do not rename mid-run):

- VM name: `agent-fleet`
- Guest user (created at install): `agent`
- Guest hostname: `agent-fleet`
- Default VBox install path: `C:\Program Files\Oracle\VirtualBox`
- Autostart config path: `C:\ProgramData\Oracle\VirtualBox\autostart.cfg`
- Password file path (service install only): `C:\ProgramData\Oracle\VirtualBox\autostart-password.txt`

Discover the Windows account that owns the VMs (must be a real interactive user with a non-empty password):

```powershell
# Shell: PowerShell (any elevation)
$VBoxUser = $env:USERNAME
$VBoxUser
```

Use that value everywhere this plan says `WINUSER`.

---

## 2.1 Install VirtualBox on Windows 11 Home

Current platform package as of 2026-07-28: VirtualBox 7.2.14 (Windows hosts).

Base package license: GPLv3 (free for personal and commercial host use).

### Extension Pack: needed here?

- Not needed for this design. Skip it.
- Extension Pack adds: USB 2.0/3.0, VRDP (VirtualBox RDP), disk encryption, PXE, webcam passthrough, NVMe controller extras.
- This fleet is reached over Tailscale SSH (and Herdr inside the guest). No VRDP, no USB passthrough, no encrypted VDI requirement.
- Extension Pack is under Oracle PUEL: free for personal/educational use on a single host with at most one remote viewer for Guest display; commercial use requires a paid license. Skipping it removes that license surface entirely.
- If a later section wants VRDP as an emergency console, install the matching 7.2.14 Extension Pack then, same major.minor.patch as the base package.

### 2.1.1 Download installer

```powershell
# Shell: PowerShell (user or Admin)
# Needs network
$ErrorActionPreference = 'Stop'
$VBoxVer = '7.2.14'
$VBoxRev = '174565'
$Installer = "$env:TEMP\VirtualBox-$VBoxVer-$VBoxRev-Win.exe"
$Uri = "https://download.virtualbox.org/virtualbox/$VBoxVer/VirtualBox-$VBoxVer-$VBoxRev-Win.exe"
Invoke-WebRequest -Uri $Uri -OutFile $Installer -UseBasicParsing
Get-Item $Installer | Select-Object FullName, Length, LastWriteTime
```

VERIFY:

```powershell
# Shell: PowerShell
Test-Path $Installer
# Expected: True
(Get-Item $Installer).Length -gt 100MB
# Expected: True
```

STOP CONDITION:

- Download fails / file under ~100 MB: check network, retry URL, or open https://www.virtualbox.org/wiki/Downloads and take the current Windows hosts link. Do not continue with a partial EXE.

### 2.1.2 Silent install (Administrator)

```powershell
# Shell: PowerShell - Run as Administrator
$ErrorActionPreference = 'Stop'
$Installer = Get-ChildItem "$env:TEMP\VirtualBox-*-Win.exe" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $Installer) { throw "Installer not found in TEMP" }

# Silent install, suppress reboot prompt, install for all users, include networking drivers
# (bridged filter + host-only adapter). USB drivers included; harmless if unused.
$p = Start-Process -FilePath $Installer.FullName -ArgumentList @(
  '--silent',
  '--ignore-reboot',
  '-msiparams', 'ALLUSERS=1',
  '-msiparams', 'REBOOT=ReallySuppress'
) -Wait -PassThru
$p.ExitCode
```

If the EXE silent path fails on this machine, fall back to extract + MSI:

```powershell
# Shell: PowerShell - Run as Administrator
$Installer = Get-ChildItem "$env:TEMP\VirtualBox-*-Win.exe" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$ExtractDir = "$env:TEMP\VBoxExtract"
New-Item -ItemType Directory -Force -Path $ExtractDir | Out-Null
Start-Process -FilePath $Installer.FullName -ArgumentList '-extract','-path',"`"$ExtractDir`"" -Wait
$Msi = Get-ChildItem $ExtractDir -Recurse -Filter '*.msi' | Select-Object -First 1
msiexec /i "`"$($Msi.FullName)`"" /qn /norestart ALLUSERS=1 REBOOT=ReallySuppress
```

Gotcha: VirtualBox kernel drivers may require a host reboot after first install. Plan for one reboot after 2.1.

VERIFY:

```powershell
# Shell: PowerShell (new session after install)
& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' --version
# Expected: a line like 7.2.14r174565 (version numbers may match whatever was installed)

Get-Service | Where-Object { $_.Name -match 'VBox|VirtualBox' } | Format-Table Name, Status, StartType
# Expected: VBoxSDS (and possibly others) present; VBoxSDS Running or Startable
```

STOP CONDITION:

- `VBoxManage` not found: PATH not updated in this session. Call it by full path as above, or open a new PowerShell window. If still missing, install failed - re-run elevated installer, check Event Viewer Application log for MsiInstaller errors.
- Installer asks to reboot and then VMs cannot start with a VT-x / AMD-V / Hyper-V error: Virtual Machine Platform or Hyper-V is still on. Fix that (earlier section) before creating VMs. Confirm with:

```powershell
# Shell: PowerShell - Admin
Get-WindowsOptionalFeature -Online | Where-Object {
  $_.FeatureName -match 'Microsoft-Hyper-V|VirtualMachinePlatform|HypervisorPlatform|Windows-Hypervisor-Platform'
} | Format-Table FeatureName, State
# Expected for this design: all Disabled / Absent
bcdedit /enum '{current}' | Select-String 'hypervisorlaunchtype'
# Expected: hypervisorlaunchtype Off   OR the line absent
```

### 2.1.3 Put VBoxManage on PATH for this session

```powershell
# Shell: PowerShell
$env:Path = 'C:\Program Files\Oracle\VirtualBox;' + $env:Path
VBoxManage --version
```

### 2.1.4 Disable VirtualBox GUI auto-update checks (control upgrade hazard)

VirtualBox does not silently replace a running host install the way Windows Update does for itself, but the Manager GUI can prompt for updates. An in-place upgrade while a VM is running risks driver reloads and aborted guests. Control it:

```powershell
# Shell: PowerShell (as the WINUSER who will own VMs)
# Disables automatic update checks in user preferences (global extradata)
VBoxManage setextradata global GUI/UpdateDate 'never'
# Also turn off "check for updates" preference if the key is present in VirtualBox.xml
$VbXml = Join-Path $env:USERPROFILE '.VirtualBox\VirtualBox.xml'
if (Test-Path $VbXml) {
  Select-String -Path $VbXml -Pattern 'Update|update' | Select-Object -First 20
}
```

Policy for later: never upgrade VirtualBox while `agent-fleet` is running. Procedure is in step 2.7.

VERIFY:

```powershell
VBoxManage getextradata global GUI/UpdateDate
# Expected: Value: never
```

---

## 2.2 Create the Ubuntu LTS guest (headless, no GUI wizard)

### Memory split (32 GB host, also used for gaming 2-3x/week)

| Slice | Size | Rationale |
| --- | --- | --- |
| Guest `agent-fleet` | 12288 MB (12 GB) | Enough for Ubuntu Server + agent fleet + Herdr; leaves ~20 GB for Windows + games + browser |
| Host remainder | ~20 GB | Windows 11 + Riot/Steam titles on RX 7800 XT |

If agents later OOM, raise guest memory while the VM is powered off:

```powershell
# Shell: PowerShell - VM must be powered off
VBoxManage modifyvm agent-fleet --memory 16384   # 16 GB
```

If gaming stutters with the VM up, lower to 8192 and restart the guest, or savestate the guest for the gaming session:

```powershell
VBoxManage controlvm agent-fleet savestate
# after gaming:
VBoxManage startvm agent-fleet --type headless
```

CPUs: assign 4 vCPUs (safe on a 2025 Ryzen desktop; leaves headroom for Windows + games).

Disk: 80 GB dynamically allocated VDI (grows with use; does not pre-allocate 80 GB on disk).

Disk location: put the VDI on the volume with the most free space, never on a nearly full OS volume.

### 2.2.1 Choose disk root

```powershell
# Shell: PowerShell
Get-Volume | Where-Object { $_.DriveLetter } |
  Sort-Object SizeRemaining -Descending |
  Format-Table DriveLetter, FileSystemLabel,
    @{N='FreeGB';E={[math]::Round($_.SizeRemaining/1GB,1)}},
    @{N='SizeGB';E={[math]::Round($_.Size/1GB,1)}}
```

Rules:

- Prefer a non-`C:` data drive if it has more free space and is always mounted at boot.
- Require at least 100 GB free on the chosen volume (80 GB disk growth + snapshots/savestate headroom + ISO).
- If only `C:` has space and free is under 100 GB: STOP. Free space or attach storage before continuing.

Set:

```powershell
# Shell: PowerShell
# EXAMPLE: if D: is the largest free volume:
$VmRoot = 'D:\VirtualBox VMs'
# If only C: is suitable:
# $VmRoot = 'C:\Users\{0}\VirtualBox VMs' -f $env:USERNAME

New-Item -ItemType Directory -Force -Path $VmRoot | Out-Null
VBoxManage setproperty machinefolder $VmRoot
VBoxManage list systemproperties | Select-String 'Default machine folder'
```

VERIFY: default machine folder line equals `$VmRoot`.

STOP CONDITION: path has odd permissions or is a network drive. Use a local NTFS volume only.

### 2.2.2 Download Ubuntu Server LTS ISO

Current LTS as of 2026-07: Ubuntu 26.04 LTS (Resolute Raccoon). Prefer Server, not Desktop.

```powershell
# Shell: PowerShell
$ErrorActionPreference = 'Stop'
$IsoDir = Join-Path $VmRoot 'iso'
New-Item -ItemType Directory -Force -Path $IsoDir | Out-Null
$Iso = Join-Path $IsoDir 'ubuntu-26.04-live-server-amd64.iso'
$IsoUri = 'https://releases.ubuntu.com/26.04/ubuntu-26.04-live-server-amd64.iso'
# If 26.04 point-release naming differs, open https://releases.ubuntu.com/26.04/ in a browser
# and use the exact live-server-amd64.iso filename shown there.
if (-not (Test-Path $Iso)) {
  Invoke-WebRequest -Uri $IsoUri -OutFile $Iso -UseBasicParsing
}
Get-Item $Iso | Select-Object FullName, @{N='GB';E={[math]::Round($_.Length/1GB,2)}}
```

VERIFY: ISO exists and is roughly 2-3+ GB (not a few KB HTML error page).

STOP CONDITION: 404 or tiny file. List https://releases.ubuntu.com/ and pick the current LTS `*-live-server-amd64.iso`. Fallback LTS with more VirtualBox unattended battle scars: 24.04 from https://releases.ubuntu.com/24.04/.

### 2.2.3 Create VM skeleton

```powershell
# Shell: PowerShell (as WINUSER)
$ErrorActionPreference = 'Stop'
$env:Path = 'C:\Program Files\Oracle\VirtualBox;' + $env:Path
$VmName = 'agent-fleet'
$VmRoot = (VBoxManage list systemproperties | Select-String 'Default machine folder').ToString().Split(':',2)[1].Trim()
$Vdi = Join-Path $VmRoot "$VmName\$VmName.vdi"

# Create and register
VBoxManage createvm --name $VmName --ostype Ubuntu_64 --register --basefolder $VmRoot

# Resources
VBoxManage modifyvm $VmName --memory 12288 --cpus 4 --vram 16
VBoxManage modifyvm $VmName --firmware efi
VBoxManage modifyvm $VmName --graphicscontroller vmsvga
VBoxManage modifyvm $VmName --audio-enabled off
VBoxManage modifyvm $VmName --clipboard-mode disabled --draganddrop disabled
VBoxManage modifyvm $VmName --rtcuseutc on

# Headless by default (critical for autostart with no interactive logon)
VBoxManage modifyvm $VmName --default-frontend headless

# Nested paging / hardware virt (should already be on; force on)
VBoxManage modifyvm $VmName --hwvirtex on --nested-paging on --large-pages on --vtx-vpid on
```

### 2.2.4 Network mode: NAT (required choice for this design)

Decision: use NAT, not bridged, not host-only.

| Mode | Internet for guest | LAN reachability of guest | Tailscale | SSH from Mac/phone |
| --- | --- | --- | --- | --- |
| NAT | Yes (via host) | No (unless port-forward) | Works (outbound to coordination servers) | Via Tailscale IP after join, not via LAN |
| Bridged | Yes (own LAN IP) | Yes on home LAN | Works | LAN IP at home; still need Tailscale abroad |
| Host-only | No (unless 2nd NIC) | Host only | Breaks (no path to Tailscale control plane) | Broken without second adapter |

Why NAT:

- Tailscale opens outbound WireGuard/DERP from the guest. NAT allows outbound; that is enough.
- Reachability from MacBook and Android is over Tailscale, not over the home LAN, so a bridged LAN IP is not the design goal.
- Bridged on a gaming PC shares the physical NIC MAC filter and can fight with Wi-Fi/Ethernet power management and some anti-cheat environments; avoid extra surface.
- Host-only alone cannot install packages or join Tailscale.

Optional later: add host-only as a second NIC for host-to-guest debugging without Tailscale. Not required now.

```powershell
# Shell: PowerShell
VBoxManage modifyvm agent-fleet --nic1 nat --nictype1 82540EM --cableconnected1 on
# Temporary SSH port-forward host:2222 -> guest:22 for install/bootstrap before Tailscale
VBoxManage modifyvm agent-fleet --natpf1 "guestssh,tcp,,2222,,22"
```

VERIFY:

```powershell
VBoxManage showvminfo agent-fleet --machinereadable | Select-String 'nic1=|nictype1=|CableConnected1=|Forwarding'
# Expected: nic1="nat", CableConnected1="on", Forwarding includes guestssh ...2222...22
```

### 2.2.5 Disk and controllers

```powershell
# Shell: PowerShell
$VmName = 'agent-fleet'
$VmRoot = (VBoxManage list systemproperties | Select-String 'Default machine folder').ToString().Split(':',2)[1].Trim()
$Vdi = Join-Path $VmRoot "$VmName\$VmName.vdi"

# 81920 MB = 80 GB, dynamically allocated VDI
VBoxManage createmedium disk --filename $Vdi --size 81920 --format VDI --variant Standard

VBoxManage storagectl $VmName --name 'SATA' --add sata --controller IntelAhci --portcount 4 --bootable on
VBoxManage storageattach $VmName --storagectl 'SATA' --port 0 --device 0 --type hdd --medium $Vdi

# DVD for installer ISO
VBoxManage storagectl $VmName --name 'IDE' --add ide
$Iso = Get-ChildItem (Join-Path $VmRoot 'iso') -Filter 'ubuntu-*-live-server-amd64.iso' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $Iso) { throw "Ubuntu live-server ISO not found under $VmRoot\iso" }
VBoxManage storageattach $VmName --storagectl 'IDE' --port 0 --device 0 --type dvddrive --medium $Iso.FullName

VBoxManage modifyvm $VmName --boot1 dvd --boot2 disk --boot3 none --boot4 none
```

VERIFY:

```powershell
VBoxManage showvminfo agent-fleet | Select-String 'Memory size|Number of CPUs|NIC 1|SATA|IDE|State'
# Expected: Memory 12288MB, CPUs 4, NIC 1 NAT, SATA HDD attached, IDE DVD with ubuntu ISO, State powered off
Test-Path (Join-Path ((VBoxManage list systemproperties | Select-String 'Default machine folder').ToString().Split(':',2)[1].Trim()) 'agent-fleet\agent-fleet.vdi')
# Expected: True
```

STOP CONDITION: `VERR_ALREADY_EXISTS` on createvm - unregister or pick a new name. `VT-x is not available` / `AMD-V is disabled` on first start - fix BIOS/Hyper-V first (OWNER ACTION for BIOS).

---

## 2.3 Install Ubuntu into the VM

### Reality check on `VBoxManage unattended install`

- VirtualBox has `unattended install` and it works well for some guests.
- Ubuntu Server 20.04+ uses Subiquity autoinstall, not classic preseed. VirtualBox's built-in unattended path often still sets defaults (`vboxuser` / `changeme`) and for Server ISOs can sit at a prompt or hang during security updates if RAM is too low.
- For a reliable headless Server install on Windows, prefer Ubuntu autoinstall via a small local HTTP file server (works with VirtualBox 7+), with a documented manual fallback.

Pick one path. Prefer Path A. If Path A fails twice, use Path B.

### Path A (preferred): autoinstall over HTTP + unattended kernel params

#### 2.3.A1 Prepare autoinstall files (PowerShell)

```powershell
# Shell: PowerShell
$ErrorActionPreference = 'Stop'
$AiDir = 'C:\ProgramData\Oracle\VirtualBox\autoinstall'
New-Item -ItemType Directory -Force -Path $AiDir | Out-Null

# Guest password: generate once, store for later Tailscale/SSH steps.
# Do NOT use an empty password.
Add-Type -AssemblyName System.Web
$GuestPlain = [System.Web.Security.Membership]::GeneratePassword(20, 4)
$GuestPlain | Set-Content -Path (Join-Path $AiDir 'guest-password.txt') -Encoding ascii
# Hash with OpenSSL if available; otherwise install Git for Windows openssl OR use WSL only if present.
# Pure PowerShell SHA-512 crypt is awkward; use the following if openssl exists:
$OpenSsl = @(
  'C:\Program Files\Git\usr\bin\openssl.exe',
  'openssl'
) | Where-Object { Get-Command $_ -ErrorAction SilentlyContinue } | Select-Object -First 1

if (-not $OpenSsl) {
  Write-Host 'openssl not found. Install Git for Windows (includes openssl) OR use Path B manual install.'
  throw 'Missing openssl for password hash'
}

# mkpasswd-equivalent via openssl passwd -6
$GuestHash = & $OpenSsl passwd -6 $GuestPlain
if (-not $GuestHash) { throw 'Failed to hash guest password' }

@'
#cloud-config
autoinstall:
  version: 1
  locale: en_US.UTF-8
  keyboard:
    layout: us
  identity:
    hostname: agent-fleet
    username: agent
    password: "HASH_PLACEHOLDER"
  ssh:
    install-server: true
    allow-pw: true
  storage:
    layout:
      name: lvm
  packages:
    - curl
    - ca-certificates
    - openssh-server
  late-commands:
    - curtin in-target --target=/target -- systemctl enable ssh
  shutdown: reboot
'@.Replace('HASH_PLACEHOLDER', $GuestHash.Trim()) |
  Set-Content -Path (Join-Path $AiDir 'user-data') -Encoding utf8NoBOM

# meta-data can be empty but must exist for nocloud
'' | Set-Content -Path (Join-Path $AiDir 'meta-data') -Encoding ascii

Write-Host "Guest password stored in $AiDir\guest-password.txt (protect this file)."
```

Gotcha: `utf8NoBOM` requires PowerShell 6+. On Windows PowerShell 5.1 use:

```powershell
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText((Join-Path $AiDir 'user-data'), $content, $utf8NoBom)
```

#### 2.3.A2 Serve autoinstall files on localhost

```powershell
# Shell: PowerShell
# Simple static file server on port 3003 (must stay up until install finishes)
$AiDir = 'C:\ProgramData\Oracle\VirtualBox\autoinstall'
$Listener = Start-Job -ScriptBlock {
  param($Root)
  $H = [System.Net.HttpListener]::new()
  $H.Prefixes.Add('http://127.0.0.1:3003/')
  $H.Start()
  while ($H.IsListening) {
    $C = $H.GetContext()
    $Path = Join-Path $Root ($C.Request.Url.AbsolutePath.TrimStart('/') -replace '/','\')
    if (Test-Path $Path -PathType Leaf) {
      $Bytes = [System.IO.File]::ReadAllBytes($Path)
      $C.Response.StatusCode = 200
      $C.Response.OutputStream.Write($Bytes, 0, $Bytes.Length)
    } else {
      $C.Response.StatusCode = 404
    }
    $C.Response.Close()
  }
} -ArgumentList $AiDir

# VirtualBox NAT guests reach the host at 10.0.2.2
Invoke-WebRequest -Uri 'http://127.0.0.1:3003/user-data' -UseBasicParsing | Select-Object StatusCode
```

VERIFY: StatusCode 200 and body contains `autoinstall:`.

STOP CONDITION: access denied on HttpListener - run once as Admin:

```powershell
# Shell: PowerShell - Admin
netsh http add urlacl url=http://127.0.0.1:3003/ user=$env:USERNAME
```

#### 2.3.A3 Kick unattended install (headless)

```powershell
# Shell: PowerShell
$env:Path = 'C:\Program Files\Oracle\VirtualBox;' + $env:Path
$Iso = Get-ChildItem ((Join-Path ((VBoxManage list systemproperties | Select-String 'Default machine folder').ToString().Split(':',2)[1].Trim()) 'iso')) -Filter 'ubuntu-*-live-server-amd64.iso' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1

# Host IP as seen from NAT guest is always 10.0.2.2
$Kparams = 'autoinstall ds=nocloud-net;s=http://10.0.2.2:3003/ cloud-config-url=http://10.0.2.2:3003/user-data'

VBoxManage unattended install agent-fleet `
  --iso=$($Iso.FullName) `
  --user=agent `
  --password-file=C:\ProgramData\Oracle\VirtualBox\autoinstall\guest-password.txt `
  --full-user-name=agent `
  --locale=en_US `
  --country=JP `
  --time-zone=Asia/Tokyo `
  --hostname=agent-fleet.local `
  --package-selection-adjustment=minimal `
  --no-install-additions `
  --extra-install-kernel-parameters="$Kparams" `
  --start-vm=headless
```

Note: guest password file format for `--password-file` is plaintext password followed by a newline (same idea as VBoxAutostart password file). The hash lives only in `user-data`.

#### 2.3.A4 Wait for install completion

Install often takes 15-45 minutes. Watch for a guest reboot (ResetCounter becomes 1+).

```powershell
# Shell: PowerShell
# Poll up to 60 minutes
$deadline = (Get-Date).AddMinutes(60)
do {
  Start-Sleep -Seconds 30
  $running = VBoxManage list runningvms
  $reset = VBoxManage guestproperty get agent-fleet /VirtualBox/VMInfo/ResetCounter 2>$null
  Write-Host "$(Get-Date -Format o) running=$running reset=$reset"
  if ($reset -match 'Value:\s*[1-9]') { break }
} while ((Get-Date) -lt $deadline)

VBoxManage list runningvms
# After success the VM should be running (post-install reboot)
```

Then test SSH via NAT forward:

```powershell
# Shell: PowerShell
$pass = (Get-Content C:\ProgramData\Oracle\VirtualBox\autoinstall\guest-password.txt -Raw).Trim()
# If OpenSSH client is installed on Windows:
ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 -p 2222 agent@127.0.0.1 "uname -a && cloud-init status"
# Expected: Linux agent-fleet ... and cloud-init status done (or disabled after first boot)
```

VERIFY:

- `ssh -p 2222 agent@127.0.0.1` accepts the password from `guest-password.txt`
- `hostname` inside guest is `agent-fleet`

STOP CONDITION / recovery:

- Stuck more than 60 minutes with ResetCounter 0: Path A failed. Power off and use Path B.

```powershell
VBoxManage controlvm agent-fleet poweroff
Get-Job | Stop-Job; Get-Job | Remove-Job
```

- OOM during "Downloading and installing security updates": raise memory to 16384 and retry Path A (known Subiquity failure on low RAM).
- `user-data` not fetched: confirm job still listening; from host `Invoke-WebRequest http://127.0.0.1:3003/user-data` returns 200; NAT guest uses `10.0.2.2`.

Stop the HTTP job after success:

```powershell
Get-Job | Stop-Job
Get-Job | Remove-Job
```

Detach installer ISO after success:

```powershell
VBoxManage storageattach agent-fleet --storagectl 'IDE' --port 0 --device 0 --type dvddrive --medium none
VBoxManage modifyvm agent-fleet --boot1 disk --boot2 none --boot3 none --boot4 none
```

### Path B (fallback): manual install with GUI on the host

Use when Path A fails. This needs the owner at the console once (or an existing RDP session to the Windows host).

```powershell
# Shell: PowerShell
VBoxManage modifyvm agent-fleet --default-frontend gui
VBoxManage startvm agent-fleet --type gui
```

OWNER ACTION (at the Windows desktop):

1. Complete Ubuntu Server installer: English, Tokyo timezone, install OpenSSH server, user `agent`, hostname `agent-fleet`, use entire disk.
2. When install finishes and guest reboots to login, shut down the guest cleanly from inside: `sudo poweroff`.
3. Tell the agent to continue.

Then agent runs:

```powershell
VBoxManage modifyvm agent-fleet --default-frontend headless
VBoxManage storageattach agent-fleet --storagectl 'IDE' --port 0 --device 0 --type dvddrive --medium none
VBoxManage modifyvm agent-fleet --boot1 disk --boot2 none --boot3 none --boot4 none
VBoxManage startvm agent-fleet --type headless
ssh -p 2222 agent@127.0.0.1 "uname -a"
```

VERIFY: same as Path A SSH check.

---

## 2.4 VBoxAutostart on Windows (critical)

Source of truth: Oracle VirtualBox User Guide 7.2, Advanced Topics, "Windows: Starting the Autostart Service", and the same section in the 6.0 Admin Guide. Behavior is consistent: system env var + config file + per-user Windows service + per-VM flag.

### Design note (Session 0)

Autostart starts VMs in the same Windows session as VBoxSVC. Oracle documents possible issues and provides a Session 0 mode so VBoxSVC behaves like a service and headless VMs survive logoff. Enable it for this always-on fleet.

### 2.4.1 Confirm WINUSER has a non-empty password

Windows refuses to install the autostart service for empty passwords (Oracle manual, explicit).

```powershell
# Shell: PowerShell
# Cannot reliably detect "password blank" from a non-domain script without trying the service install.
# Policy: WINUSER must sign in with a password. Microsoft account or local account with password both work.
whoami
net user $env:USERNAME | Select-String 'Password required|Password expires|Local Group'
```

OWNER ACTION if the account has no password:

1. Settings -> Accounts -> Sign-in options -> Password -> Add / Change.
2. Use a non-blank password. Store it only for the password file step below; do not commit it to git.
3. Resume the agent after the password exists.

### 2.4.2 Create autostart config file

Location: `C:\ProgramData\Oracle\VirtualBox\autostart.cfg` (readable by Everyone, writable only by Administrators).

```powershell
# Shell: PowerShell - Run as Administrator
$ErrorActionPreference = 'Stop'
$CfgDir = 'C:\ProgramData\Oracle\VirtualBox'
New-Item -ItemType Directory -Force -Path $CfgDir | Out-Null

$User = $env:USERNAME   # the WINUSER who owns the VM; must match service install --user
# startup_delay: seconds after service start before VMs launch (lets networking come up)
@"
# VirtualBox autostart policy (Oracle format)
# Default deny; only listed users may autostart.
default_policy = deny

$User = {
    allow = true
    startup_delay = 30
}

"@ | Set-Content -Path (Join-Path $CfgDir 'autostart.cfg') -Encoding ascii

# Permissions: Admins full; Everyone read
icacls $CfgDir /inheritance:d
icacls (Join-Path $CfgDir 'autostart.cfg') /reset
icacls (Join-Path $CfgDir 'autostart.cfg') /grant:r "Administrators:(F)" "SYSTEM:(F)" "Everyone:(R)"

Get-Content (Join-Path $CfgDir 'autostart.cfg')
```

Gotchas from real reports:

- Trailing newline after the last closing `}` is required; missing it yields parse errors and the service fails to start.
- Username forms allowed: `user`, `.\user`, `DOMAIN\user`, `user@domain`. For a local Microsoft/local account on a home PC, bare `USERNAME` or `.\USERNAME` is fine. Match exactly what `--user=` will use.
- Put the file on a local path, not under a network home directory that is unavailable at boot.

VERIFY:

```powershell
Get-Content C:\ProgramData\Oracle\VirtualBox\autostart.cfg
# Expected: default_policy = deny, and a block for your username with allow = true
```

### 2.4.3 Set system environment variable `VBOXAUTOSTART_CONFIG`

```powershell
# Shell: PowerShell - Run as Administrator
[System.Environment]::SetEnvironmentVariable(
  'VBOXAUTOSTART_CONFIG',
  'C:\ProgramData\Oracle\VirtualBox\autostart.cfg',
  'Machine'
)
# Refresh current process
$env:VBOXAUTOSTART_CONFIG = 'C:\ProgramData\Oracle\VirtualBox\autostart.cfg'
[System.Environment]::GetEnvironmentVariable('VBOXAUTOSTART_CONFIG','Machine')
```

VERIFY: prints `C:\ProgramData\Oracle\VirtualBox\autostart.cfg`.

STOP CONDITION: variable missing after reboot checks - set again at Machine scope (not User scope). User scope is wrong; the service does not see it.

### 2.4.4 Password file for service install

Format (Oracle manual): password text, then a line break. Rest of file ignored.

```powershell
# Shell: PowerShell - Run as Administrator
# OWNER ACTION if the agent cannot know the Windows password:
#   Create the file yourself with Notepad as Admin:
#   Path: C:\ProgramData\Oracle\VirtualBox\autostart-password.txt
#   Contents: one line = the Windows sign-in password for WINUSER, then Enter.
#   Save as ANSI/UTF-8 without BOM if possible.

$PwdFile = 'C:\ProgramData\Oracle\VirtualBox\autostart-password.txt'
if (-not (Test-Path $PwdFile)) {
  throw @"
OWNER ACTION required: create $PwdFile containing WINUSER's Windows password followed by a newline.
Then re-run from step 2.4.5.
"@
}

# Lock down ACL: Administrators + SYSTEM only
icacls $PwdFile /inheritance:d
icacls $PwdFile /grant:r "Administrators:(F)" "SYSTEM:(F)"
icacls $PwdFile /remove "Users" "Everyone" 2>$null
```

Do not leave this file forever. After the service is installed and verified, delete it (Windows stores service credentials in the service config LSA secrets).

### 2.4.5 Install VBoxAutostartSvc for WINUSER (Administrator)

```powershell
# Shell: PowerShell - Run as Administrator
$env:Path = 'C:\Program Files\Oracle\VirtualBox;' + $env:Path
$User = $env:USERNAME   # or explicit '.\Alice'
$PwdFile = 'C:\ProgramData\Oracle\VirtualBox\autostart-password.txt'

# Must run from elevated shell; binary lives next to VBoxManage
& 'C:\Program Files\Oracle\VirtualBox\VBoxAutostartSvc.exe' install --user=$User --password-file=$PwdFile
```

If interactive prompt is acceptable instead of password file:

```powershell
# Shell: PowerShell - Admin - OWNER present to type password
& 'C:\Program Files\Oracle\VirtualBox\VBoxAutostartSvc.exe' install --user=$env:USERNAME
```

VERIFY:

```powershell
Get-Service | Where-Object { $_.DisplayName -match 'VirtualBox Autostart|VBoxAutostart' } |
  Format-Table Name, DisplayName, Status, StartType
# Expected: one service, StartType Automatic, Status Running or Stopped (startable)
sc.exe qc (Get-Service | Where-Object DisplayName -match 'VirtualBox Autostart' | Select-Object -First 1 -ExpandProperty Name)
# Expected: SERVICE_START_NAME = .\<WINUSER> or similar, START_TYPE = AUTO_START
```

STOP CONDITION and known failure modes:

| Symptom | Cause | Fix |
| --- | --- | --- |
| Service will not install; empty password policy | WINUSER has blank password | Set a non-empty Windows password; reinstall service |
| `VBoxAutostartSvc` not recognized | PATH / wrong directory | Call full path under `C:\Program Files\Oracle\VirtualBox\` |
| Service start error: device not functioning / 1053 | Bad config path, bad parse, missing env var | Confirm Machine-level `VBOXAUTOSTART_CONFIG`, trailing newline in cfg, username block `allow = true` |
| Config parse error in logs | No newline after final `}` | Re-write cfg with trailing blank line |
| Access denied starting VM | Service user is not the VM owner; VMs registered under another profile | Install service for the same user who ran `createvm`; VMs live under that user's VirtualBox.xml |
| Password changed later | Service logon fails | Re-run `VBoxAutostartSvc install --user=...` or update credentials in `services.msc` -> Log On tab |
| Hyper-V / VMP still enabled | VM start fails at boot | Disable Virtual Machine Platform; reboot |
| Service runs but VM does not | `--autostart-enabled` not set | Step 2.4.7 |
| GUI "Show" / console weirdness after autostart | Session 0 isolation | Expected for headless; manage guest via SSH/Tailscale, not GUI Show |

Delete password file after successful install:

```powershell
# Shell: PowerShell - Admin
Remove-Item 'C:\ProgramData\Oracle\VirtualBox\autostart-password.txt' -Force -ErrorAction SilentlyContinue
```

### 2.4.6 Enable VBoxSVC Session 0 (recommended for no-logon 24/7)

```powershell
# Shell: PowerShell - Run as Administrator
$RegPath = 'HKLM:\Software\Oracle\VirtualBox\VBoxSDS'
New-Item -Path $RegPath -Force | Out-Null
New-ItemProperty -Path $RegPath -Name 'ServerSession0' -PropertyType DWord -Value 1 -Force | Out-Null
Get-ItemProperty $RegPath | Select-Object ServerSession0
# Expected: ServerSession0 = 1
```

Host reboot required for this registry change (combine with the autostart proof reboot later).

### 2.4.7 Enable autostart on the VM + delay

Run as WINUSER (same account that owns the VM):

```powershell
# Shell: PowerShell (WINUSER)
$env:Path = 'C:\Program Files\Oracle\VirtualBox;' + $env:Path

# Ensure VM is powered off before modifyvm of some flags
VBoxManage controlvm agent-fleet acpipowerbutton 2>$null
Start-Sleep -Seconds 15
# If still running:
# VBoxManage controlvm agent-fleet poweroff

VBoxManage modifyvm agent-fleet --autostart-enabled on
VBoxManage modifyvm agent-fleet --autostart-delay 30
VBoxManage modifyvm agent-fleet --default-frontend headless
```

VERIFY:

```powershell
VBoxManage showvminfo agent-fleet --machinereadable | Select-String 'autostart'
# Expected: autostart-enabled="on" (and delay if exposed in this version)
```

### 2.4.8 Where logs live

| Log | Location |
| --- | --- |
| VM log | `<machinefolder>\agent-fleet\Logs\VBox.log` (and VBox.log.1 ...) |
| Windows service control | Event Viewer -> Windows Logs -> System (source often Service Control Manager) |
| VirtualBox / COM | Event Viewer -> Windows Logs -> Application |
| VBoxSDS / hard errors | `%USERPROFILE%\.VirtualBox\` and VM Logs folder |

Pull recent service failures:

```powershell
# Shell: PowerShell
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date).AddHours(-6)} |
  Where-Object { $_.Message -match 'VirtualBox|VBox|Autostart' } |
  Select-Object -First 20 TimeCreated, Id, LevelDisplayName, Message
```

### 2.4.9 Service account permissions checklist

- WINUSER must be the user who registered the VM (`VBoxManage list vms` when logged in as that user shows `agent-fleet`).
- Machine folder and VDI ACLs must allow that user Full control.
- Do not install VirtualBox only for a different user (ALLUSERS=2 under another account).
- WINUSER does not need to be Administrator for daily VM use, but service install required Admin once. Some field reports needed the service user in Administrators for first bring-up; if start fails with access errors after correct password, add WINUSER to Administrators temporarily, confirm autostart, then decide whether to leave it (home desktop: acceptable).

```powershell
# Shell: PowerShell
VBoxManage list vms
# Expected: "agent-fleet" {uuid...}
icacls (Join-Path ((VBoxManage list systemproperties | Select-String 'Default machine folder').ToString().Split(':',2)[1].Trim()) 'agent-fleet')
```

---

## 2.5 Guest shutdown behaviour on Windows reboot/shutdown

Goal: avoid hard poweroff of the guest filesystem when Windows restarts.

### 2.5.1 Autostop type on the VM

```powershell
# Shell: PowerShell (WINUSER), VM powered off preferred
VBoxManage modifyvm agent-fleet --autostop-type savestate
```

Values:

- `savestate` - write RAM to disk, stop VM (fast resume; safest for unexpected host reboot timing). Prefer this for a coding fleet that may have work in memory.
- `acpishutdown` - ACPI power button (clean OS shutdown; needs enough time before Windows kills processes).
- `poweroff` - hard off (risk of guest FS corruption). Do not use.
- `disabled` - no help on host stop.

VERIFY:

```powershell
VBoxManage showvminfo agent-fleet --machinereadable | Select-String 'autostop'
# Expected: autostop-type="savestate" (wording may vary slightly by version)
```

### 2.5.2 Default close action (GUI path; still set it)

```powershell
VBoxManage setextradata agent-fleet GUI/DefaultCloseAction SaveState
VBoxManage getextradata agent-fleet GUI/DefaultCloseAction
# Expected: Value: SaveState
```

Note: GUI/DefaultCloseAction does not always apply to pure headless/autostart paths. `--autostop-type savestate` is the one that matters for service stop / host shutdown integration.

### 2.5.3 Optional belt-and-suspenders: shutdown script

If host reboots still leave the VM Aborted, register a local shutdown script (Admin):

```powershell
# Shell: PowerShell - Admin
$Script = @'
@echo off
"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" controlvm agent-fleet savestate
timeout /t 20 /nobreak
'@
$Path = 'C:\ProgramData\Oracle\VirtualBox\savestate-on-shutdown.cmd'
Set-Content -Path $Path -Value $Script -Encoding ascii
# Group Policy local: Computer Config -> Windows Settings -> Scripts -> Shutdown
# Without gpedit on Home, use registry RunOnce is wrong; use:
reg add "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Group Policy\Scripts\Shutdown\0" /f
# Prefer: install as a Task Scheduler task on event Kernel-Power, or accept savestate autostop.
```

On Windows 11 Home without gpedit, rely on `--autostop-type savestate` first; only add Task Scheduler if verification shows Aborted states after reboot.

### 2.5.4 Inside the guest (after first login)

```bash
# Shell: bash on guest via ssh -p 2222 agent@127.0.0.1
sudo systemctl disable apt-daily.timer apt-daily-upgrade.timer 2>/dev/null || true
# Ensure clean ACPI reaction (default on Ubuntu Server is fine)
systemctl list-jobs
```

---

## 2.6 Guest Additions: needed or not?

Plain answer: not required for a headless Linux server that is used only over SSH + Tailscale.

What Guest Additions give that this design might care about:

- Host-guest time sync
- Graceful memory ballooning
- Shared folders (not used here)
- Seamless graphics (irrelevant headless)

Recommendation:

- Skip the VirtualBox Additions ISO for minimalism, OR install Ubuntu packages for time sync only:

```bash
# Shell: bash on guest
sudo apt-get update
sudo apt-get install -y virtualbox-guest-utils
sudo systemctl enable --now virtualbox-guest-utils.service 2>/dev/null || true
# VERIFY:
systemctl is-active virtualbox-guest-utils.service || dpkg -l virtualbox-guest-utils
# Expected: active, or package ii installed
```

Do not install guest desktop Additions stack. Do not enable shared folders unless a later section needs them.

If `virtualbox-guest-utils` version lags the host VirtualBox version, time sync still usually works; ignore minor version skew for this use case.

---

## 2.7 Version upgrade hazard

What happens if VirtualBox is upgraded while a VM runs:

- Host kernel drivers (net filter, USB, VBoxDrv) are replaced.
- Running VM processes can abort; guest may see a hard power loss if savestate did not complete.
- Extension Pack (if installed later) must match base version exactly or VMs refuse features.

Control:

1. Keep GUI update checks off (step 2.1.4).
2. Never run the VirtualBox installer while `agent-fleet` is running.
3. Upgrade procedure:

```powershell
# Shell: PowerShell (WINUSER)
VBoxManage controlvm agent-fleet savestate
VBoxManage list runningvms
# Expected: empty

# Then install new VirtualBox build (Admin), reboot if prompted.

VBoxManage --version
VBoxManage startvm agent-fleet --type headless
VBoxManage showvminfo agent-fleet | Select-String State
# Expected: running
```

4. Pin chocolatey/winget if used:

```powershell
# If winget is used later, prefer manual download over auto-upgrade
winget list VirtualBox
# Do not enable automatic upgrades for this package
```

---

## 2.8 Post-install VM hygiene (before fleet software)

```powershell
# Shell: PowerShell
# Remove temporary SSH forward only after Tailscale is up and verified in a later section.
# Keep it for now:
VBoxManage showvminfo agent-fleet --machinereadable | Select-String 'Forwarding'

# Snapshot clean base (optional but recommended)
VBoxManage snapshot agent-fleet take "post-ubuntu-clean" --description "Fresh Ubuntu LTS before agents"
```

```bash
# Shell: bash on guest
sudo apt-get update && sudo apt-get -y upgrade
sudo timedatectl set-timezone Asia/Tokyo
timedatectl
# Expected: Time zone: Asia/Tokyo
```

---

# VERIFICATION BLOCK (SECTION 2) - DECISIVE TEST

This is the gate. If this fails, the whole design fails. Do not proceed to fleet software until it passes.

## V2.1 Local config audit (logged-in)

```powershell
# Shell: PowerShell (WINUSER)
$env:Path = 'C:\Program Files\Oracle\VirtualBox;' + $env:Path

VBoxManage --version
# PASS: 7.2.x

[System.Environment]::GetEnvironmentVariable('VBOXAUTOSTART_CONFIG','Machine')
# PASS: C:\ProgramData\Oracle\VirtualBox\autostart.cfg

Get-Content $env:VBOXAUTOSTART_CONFIG
# PASS: default_policy = deny; WINUSER block allow = true

Get-Service | Where-Object DisplayName -match 'VirtualBox Autostart'
# PASS: Automatic; not Disabled

VBoxManage showvminfo agent-fleet --machinereadable | Select-String 'name=|memory=|cpus=|nic1=|autostart|defaultfrontend|VMState'
# PASS: memory=12288, cpus=4, nic1=nat, autostart-enabled=on, default frontend headless

Get-ItemProperty 'HKLM:\Software\Oracle\VirtualBox\VBoxSDS' -ErrorAction SilentlyContinue |
  Select-Object ServerSession0
# PASS: ServerSession0 = 1
```

## V2.2 Functional start while logged in

```powershell
VBoxManage startvm agent-fleet --type headless
Start-Sleep -Seconds 20
VBoxManage list runningvms
# PASS: "agent-fleet" {uuid}

ssh -p 2222 agent@127.0.0.1 "echo OK && uptime"
# PASS: OK and uptime line
```

## V2.3 DECISIVE TEST - reboot Windows, do NOT log in, prove guest came up alone

### On the Windows host (prepare)

```powershell
# Shell: PowerShell - Admin
# Ensure autostart service is Automatic
Get-Service | Where-Object DisplayName -match 'VirtualBox Autostart' | Set-Service -StartupType Automatic
# Reboot. Do not set auto-logon for this test; the point is no interactive logon.
shutdown /r /t 30 /c "VBoxAutostart decisive test"
```

OWNER ACTION:

1. Watch the machine reboot.
2. Leave it at the Windows login screen. Do not sign in.
3. Wait at least 3 minutes after the login screen appears (covers 30s service delay + guest boot + sshd).
4. From another device on Tailscale (preferred) or from the LAN with only the NAT forward if still testing pre-Tailscale: run the proof commands below.
5. Only after proof, sign in to Windows if needed.

### Proof from another machine (MacBook or phone termux / another PC)

Pre-Tailscale (still on same home network, using host's LAN IP and NAT port forward):

Discover host LAN IP while still logged in before reboot:

```powershell
# Shell: PowerShell on Windows host BEFORE reboot
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
  Format-Table InterfaceAlias, IPAddress
```

From MacBook (bash/zsh), after host is at login screen ~3 minutes:

```bash
# Shell: bash on MacBook
# Replace HOST_LAN_IP with the Windows host IPv4 from the step above
ssh -o ConnectTimeout=15 -p 2222 agent@HOST_LAN_IP 'hostname; uptime; cloud-init status || true'
# PASS: hostname agent-fleet; uptime shows the guest has been up a few minutes without you logging into Windows
```

Post-Tailscale (after a later section joins the guest to the tailnet; this is the production proof):

```bash
# Shell: bash on MacBook (Tailscale connected)
# Replace GUEST_TAILSCALE_NAME or IP with the guest's MagicDNS name / 100.x address
ssh agent@GUEST_TAILSCALE_NAME 'hostname; uptime; systemctl is-active ssh'
# PASS: agent-fleet; uptime; ssh active
```

From Android (Termux or similar), same SSH command once Tailscale is up.

### Proof without second machine (weaker; only if stuck)

OWNER ACTION: at the login screen, do not log into the full desktop if possible. If you must, use Ctrl+Alt+Del -> Task Manager is not available at lock screen. Prefer second machine.

After logging in only for diagnosis:

```powershell
# Shell: PowerShell
VBoxManage list runningvms
# PASS: agent-fleet listed even though you just logged in (it was already running)
Get-Content (Join-Path ((VBoxManage list systemproperties | Select-String 'Default machine folder').ToString().Split(':',2)[1].Trim()) 'agent-fleet\Logs\VBox.log') -Tail 80
# PASS: recent log lines show VM start around boot time, not only after your logon
```

### PASS / FAIL for Section 2

| Check | Result needed |
| --- | --- |
| VirtualBox installed, VBoxManage works | PASS |
| VM created: 12 GB RAM, 4 CPUs, NAT, 80 GB VDI on roomy volume | PASS |
| Ubuntu installed; SSH as `agent` works | PASS |
| VBOXAUTOSTART_CONFIG set (Machine) | PASS |
| Autostart service installed for WINUSER, Automatic | PASS |
| `agent-fleet` has `--autostart-enabled on`, headless default, autostop savestate | PASS |
| Decisive: after reboot, no Windows logon, guest answers SSH within ~5 minutes | PASS required |

If decisive test FAILS:

1. Collect: `Get-WinEvent` Autostart errors, `VBox.log`, `sc qc` on the autostart service, contents of `autostart.cfg`, Machine env var.
2. Do not invent a different hypervisor. Fix VBoxAutostart using the failure table in 2.4.5.
3. Common first fixes: non-empty password + reinstall service; trailing newline in cfg; Machine (not User) env var; same WINUSER as VM owner; Virtual Machine Platform off; `startup_delay` 30-60s; Session 0 registry + reboot.

Section 2 is complete only when the decisive test PASSes.
