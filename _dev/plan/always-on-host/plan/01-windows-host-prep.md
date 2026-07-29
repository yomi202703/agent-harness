# SECTION 1: WINDOWS HOST PREPARATION

Goal: make this Windows 11 Home desktop stay powered, stay networked, come back after power loss, and host VirtualBox natively (no Hyper-V compatibility path). No interactive logon is required for the fleet design (VBoxAutostart + Tailscale unattended + sshd all run as services).

Audience: Claude Code agent on Windows, elevated PowerShell unless a step says otherwise.
Shell convention: every command block starts with a shell tag: `PowerShell (Admin)`, `PowerShell (user)`, or `OWNER ACTION`.

Prerequisites before step 1.1:
- You are logged in as a local account that is a member of Administrators.
- You have internet access on the host (for OpenSSH capability install and Tailscale download).
- You know the Windows account name you will use for SSH. Discover it with: `whoami` (example output: `DESKTOP-ABC\owner`).

---

## 1.1 Disable sleep, hibernation, hybrid sleep, and Fast Startup

Shell: PowerShell (Admin)

Why Fast Startup matters here: Fast Startup is a hybrid shutdown (kernel hibernation file). After an "unattended" reboot/shutdown, some services and hardware (NIC, VirtualBox, Wake-on-LAN style recovery) come up inconsistently or not at all until a full cold boot. For a machine that must recover without a human at the console, Fast Startup must be off. Disabling hibernation (`powercfg /hibernate off`) also removes the hiberfil.sys Fast Startup depends on; still set the registry bit so a later Windows Update does not silently re-check the GUI box.

```powershell
# Never sleep / hibernate / spin down disks on AC (desktop is always plugged in).
# 0 = Never.
powercfg /change standby-timeout-ac 0
powercfg /change standby-timeout-dc 0
powercfg /change hibernate-timeout-ac 0
powercfg /change hibernate-timeout-dc 0
powercfg /change disk-timeout-ac 0
powercfg /change disk-timeout-dc 0
# Monitor may blank; that does not stop services. Optional but recommended for a headless box:
powercfg /change monitor-timeout-ac 0
powercfg /change monitor-timeout-dc 0

# Hybrid sleep OFF on current plan (AC and DC).
powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_SLEEP HYBRIDSLEEP 0
powercfg /SETDCVALUEINDEX SCHEME_CURRENT SUB_SLEEP HYBRIDSLEEP 0
powercfg /SETACTIVE SCHEME_CURRENT

# Disable hibernation entirely (also disables Fast Startup dependency on hiberfil.sys).
powercfg /hibernate off

# Explicitly clear Fast Startup registry bit (survives some GUI re-enables better than GUI alone).
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' -Name HiberbootEnabled -Value 0 -Type DWord
```

VERIFY:
```powershell
powercfg /query SCHEME_CURRENT SUB_SLEEP
powercfg /a
Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' | Select-Object HiberbootEnabled
```
Expected:
- Under Sleep / Hibernate after: Setting Index shows `0x00000000` for AC (and DC).
- `powercfg /a` lists hibernation as unavailable (e.g. "Hibernation has not been enabled" / no Hibernate sleep state available).
- `HiberbootEnabled` equals `0`.

STOP CONDITION:
- `powercfg /hibernate off` errors with access denied: you are not elevated. Re-open PowerShell as Administrator and re-run 1.1.
- `HiberbootEnabled` is missing: create it:
  `New-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' -Name HiberbootEnabled -Value 0 -PropertyType DWord -Force`
  Then re-VERIFY. Do not continue if it still cannot be set to 0.

---

## 1.2 Disable USB selective suspend and NIC power-down

Shell: PowerShell (Admin)

Gotcha: Device Manager checkbox "Allow the computer to turn off this device to save power" is separate from the power-plan USB selective suspend setting. Both must be off. PCIe ASPM can also power-gate the NIC on some boards; disable it on AC.

```powershell
# USB selective suspend OFF (power plan).
powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_USB USBSELECTIVESUSPEND 0
powercfg /SETDCVALUEINDEX SCHEME_CURRENT SUB_USB USBSELECTIVESUSPEND 0

# PCIe Link State Power Management OFF on AC (0 = Off).
powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_PCIEXPRESS ASPM 0
powercfg /SETDCVALUEINDEX SCHEME_CURRENT SUB_PCIEXPRESS ASPM 0
powercfg /SETACTIVE SCHEME_CURRENT

# Device Manager equivalent: disallow Windows turning off physical NICs to save power.
# InterfaceType 6 = Ethernet. Also cover Wi-Fi (71) if the box ever falls back to it.
$adapters = Get-NetAdapter -Physical | Where-Object { $_.Status -ne 'Not Present' }
foreach ($a in $adapters) {
    try {
        $pm = Get-NetAdapterPowerManagement -Name $a.Name -ErrorAction Stop
        if ($null -ne $pm.AllowComputerToTurnOffDevice) {
            $pm.AllowComputerToTurnOffDevice = 'Disabled'
            $pm | Set-NetAdapterPowerManagement
            Write-Host "Disabled AllowComputerToTurnOffDevice on $($a.Name)"
        } else {
            Write-Host "Adapter $($a.Name) has no AllowComputerToTurnOffDevice property (skip)"
        }
        if ($null -ne $pm.SelectiveSuspend) {
            $pm.SelectiveSuspend = 'Disabled'
            $pm | Set-NetAdapterPowerManagement
        }
    } catch {
        Write-Host "WARN: could not set power management on $($a.Name): $($_.Exception.Message)"
    }
}
```

VERIFY:
```powershell
powercfg /query SCHEME_CURRENT SUB_USB
Get-NetAdapter -Physical | ForEach-Object {
    $pm = Get-NetAdapterPowerManagement -Name $_.Name -ErrorAction SilentlyContinue
    [pscustomobject]@{
        Name = $_.Name
        Status = $_.Status
        AllowComputerToTurnOffDevice = $pm.AllowComputerToTurnOffDevice
        SelectiveSuspend = $pm.SelectiveSuspend
    }
}
```
Expected:
- USB selective suspend Setting Index `0x00000000` on AC.
- For the primary Ethernet adapter (Status `Up`): `AllowComputerToTurnOffDevice` is `Disabled` (or property absent on some virtual-only adapters - physical NIC must show Disabled).

STOP CONDITION:
- Primary wired NIC still shows `AllowComputerToTurnOffDevice = Enabled` after the loop: stop and fix via registry before continuing.

Registry fallback for that specific NIC (Admin PowerShell):
```powershell
# List physical NICs and their PnP class instance paths, then set PnPCapabilities=24
# 24 = disable "turn off this device to save power" while keeping wake options sane.
Get-NetAdapter -Physical | Format-Table Name, InterfaceDescription, MacAddress, Status
# Open Device Manager GUI only if the PowerShell path failed for your chipset:
# devmgmt.msc -> Network adapters -> <your Ethernet> -> Properties -> Power Management
# Uncheck "Allow the computer to turn off this device to save power" -> OK
```
If after registry/GUI the property is still Enabled, STOP and escalate to owner (chipset driver may ignore the setting until a driver update).

---

## 1.3 Windows Update controls on HOME (no Group Policy)

Shell: PowerShell (Admin) for registry; Settings app where noted.

FACT: Windows 11 Home does NOT include `gpedit.msc` / Group Policy. You cannot permanently "defer feature updates 365 days" or point at WSUS the way Pro/Enterprise can. Everything below is soft control only.

What Home can do:
1. Active hours (max span 18 hours) - delays forced restarts into a window you choose.
2. Pause updates - maximum 35 days (5 weeks) from the moment you pause; then pause expires and updates resume.
3. Metered connection - slows or blocks some update downloads; does not guarantee zero updates forever.

Residual risk when owner is abroad for weeks:
- Pause cannot cover multi-month trips without someone re-pausing before day 35.
- Feature updates and cumulative updates can still download after pause ends and may reboot the host outside your control.
- A forced reboot kills running VMs until VBoxAutostart (later section) brings them back; Tailscale/sshd should return as services, but in-guest work mid-reboot is interrupted.
- There is no supported way on Home to fully freeze Windows Update for an entire international trip without Pro + policy or offline network isolation (not chosen here).

### 1.3.1 Set active hours via registry (example: 08:00-02:00 next day is invalid; max 18h)

Pick a window that covers typical agent work and gaming evenings in Japan. Example below: 09:00 start, 01:00 end (16-hour span, legal).

```powershell
$ux = 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings'
if (-not (Test-Path $ux)) { New-Item -Path $ux -Force | Out-Null }
# Active hours use 0-23 integers. End must be within 18 hours of start (wrapping midnight is allowed).
Set-ItemProperty -Path $ux -Name IsActiveHoursEnabled -Value 1 -Type DWord
Set-ItemProperty -Path $ux -Name ActiveHoursStart -Value 9 -Type DWord
Set-ItemProperty -Path $ux -Name ActiveHoursEnd -Value 1 -Type DWord
```

VERIFY:
```powershell
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings' |
  Select-Object IsActiveHoursEnabled, ActiveHoursStart, ActiveHoursEnd
```
Expected: `IsActiveHoursEnabled=1`, `ActiveHoursStart=9`, `ActiveHoursEnd=1`.

STOP CONDITION: values do not stick after re-read - STOP; open Settings > Windows Update > Advanced options > Active hours and set manually to the same window, then re-VERIFY via registry.

### 1.3.2 Pause updates for the maximum period (do this immediately before a long trip)

Shell: OWNER ACTION is required for the durable "click Pause" path if API blocks; agent tries Settings deep-link first.

```powershell
# Open the Windows Update page so pause can be applied.
Start-Process 'ms-settings:windowsupdate'
```

OWNER ACTION (human at console, or remote desktop if already available):
1. Settings > Windows Update.
2. Click "Pause for 5 weeks" / extend pause until the UI shows the maximum (typically 5 weeks / 35 days).
3. Note the "Updates resume on YYYY-MM-DD" date. That date is the hard limit; calendar a re-pause before then if still abroad.

VERIFY:
```powershell
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings' |
  Select-Object PauseUpdatesExpiryTime, PauseFeatureUpdatesEndTime, PauseQualityUpdatesEndTime, FlightSettingsMaxPauseDays
```
Expected: at least one pause end timestamp is populated and is ~35 days ahead of today. (Property names vary slightly by build; any non-empty Pause*EndTime / PauseUpdatesExpiryTime is success.)

STOP CONDITION: pause will not engage (button greyed / expires immediately): continue the rest of host prep, but record in the handoff that the host has NO update freeze and residual reboot risk is elevated. Do not invent a GPO workaround on Home.

### 1.3.3 Mark the primary Ethernet connection as metered

Shell: PowerShell (Admin)

```powershell
# Prefer the NetAdapter + Settings bridge. Metered flag per connection is under the network profile.
# Open the Ethernet properties page for the Up adapter:
$eth = Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' -and $_.InterfaceType -eq 6 } | Select-Object -First 1
if (-not $eth) { throw "No Up Ethernet adapter found. Fix physical link before continuing." }
Write-Host "Primary Ethernet: $($eth.Name) / $($eth.InterfaceDescription)"
Start-Process 'ms-settings:network-ethernet'
```

OWNER ACTION (or agent if UI automation is available): Settings > Network & internet > Ethernet > select the connected adapter > Metered connection = On.

VERIFY:
```powershell
# Visual confirm in Settings is authoritative on Home.
# Also confirm the adapter is still Up after the change:
Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | Format-Table Name, Status, LinkSpeed
```
Expected: primary Ethernet still `Up`.

STOP CONDITION: adapter drops or has no link after changes in 1.2/1.3 - undo NIC power settings and restore cable/driver before any remote-only work.

---

## 1.4 Resume after power failure (BIOS + Windows)

Two independent layers:

| Layer | What it does | Who does it |
| --- | --- | --- |
| BIOS/UEFI | When AC returns after outage, power the PSU/motherboard back on | OWNER ACTION (physical console) |
| Windows | After boot, auto-start services (sshd, Tailscale, later VBoxAutostart). Also auto-reboot after BSOD | Agent (this section) |

Windows alone cannot power the ATX rail back on after a blackout. Without the BIOS setting, the machine stays off until someone presses the power button.

### 1.4.1 OWNER ACTION - BIOS "Restore on AC Power Loss"

OWNER ACTION - exact human script:

1. Save all work. Restart the PC.
2. Enter BIOS/UEFI setup. On modern AMD boards this is usually one of: Delete, F2, F10, or Esc during the vendor splash. If Windows boots too fast: hold Shift while clicking Restart in Windows, then Troubleshoot > Advanced options > UEFI Firmware Settings.
3. In the menus, find the power-loss policy. Names vary by vendor:
   - ASUS: Advanced > AMD CBS / APM Configuration, or Advanced > Onboard Devices, look for "Restore AC Power Loss" or "AC Back".
   - MSI: Settings > Advanced > Power Management Setup > "Restore after AC Power Loss" or "After Power Failure".
   - Gigabyte: Power Management / Soft-Off by PWR-BTTN area: "AC BACK" or "Restore on AC Power Loss".
   - ASRock: Advanced > ACPI Configuration > "Restore on AC/Power Loss".
4. Set the option to Power On (sometimes labeled "Always On", "Last State" is second-best; "Power Off" is wrong for this design).
   - Prefer Power On over Last State so a clean shutdown during a later maintenance window does not leave the box dark after a subsequent outage while you are abroad.
5. Enable these if present and not already on: ERP/EuP Ready = Disabled (EuP can block wake-from-power-loss on some boards), PCI-E / onboard LAN power for wake = Enabled only if you rely on WOL (optional; Tailscale does not need WOL once the host is up).
6. Save & Exit (usually F10).
7. After Windows boots, pull the power cord for 10 seconds, plug back in, and confirm the PC powers on by itself without pressing the case button. If it does not, re-enter BIOS and re-check the setting name above.

VERIFY (agent, after owner completes the plug-pull test):
```powershell
# Agent cannot prove BIOS from software. Record owner's verbal/written confirmation.
# Soft check only: last boot time should be recent after the test.
Get-CimInstance Win32_OperatingSystem | Select-Object LastBootUpTime, LocalDateTime
```
Expected: owner reports cold power-on succeeded; LastBootUpTime is after the test.

STOP CONDITION: owner reports PC stays off after AC restore - do NOT leave the country until this is fixed. No software step can compensate.

### 1.4.2 Windows: restart after system failure (BSOD)

Shell: PowerShell (Admin)

```powershell
# AutoReboot=1 after bugcheck. Does not replace BIOS AC-loss behavior.
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl' -Name AutoReboot -Value 1 -Type DWord
```

VERIFY:
```powershell
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl' | Select-Object AutoReboot
```
Expected: `AutoReboot = 1`.

STOP CONDITION: none critical; if write fails, re-run elevated.

---

## 1.5 Install and enable OpenSSH Server (Windows 11 Home)

Shell: PowerShell (Admin)

```powershell
# Capability inventory
Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH*'

# Install server (and client if missing - client is useful for loopback tests).
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0

# Service: start now, start at boot with no logon.
Start-Service sshd
Set-Service -Name sshd -StartupType Automatic

# Firewall rule is usually created by the capability install; ensure it exists.
if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server (sshd)' `
        -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22
} else {
    Enable-NetFirewallRule -Name 'OpenSSH-Server-In-TCP'
}
```

VERIFY:
```powershell
Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH.Server*'
Get-Service sshd | Format-List Name, Status, StartType
Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' | Format-List Name, Enabled, Direction, Action
```
Expected:
- Server capability `State : Installed`
- `Status : Running`, `StartType : Automatic`
- Firewall rule `Enabled : True`, `Action : Allow`

STOP CONDITION:
- `Add-WindowsCapability` fails with 0x800f0954 or network errors: fix Windows Update components / internet, then retry. Do not continue remote access work without sshd.
- Service stuck at Stopped: `Get-WinEvent -LogName OpenSSH/Operational -MaxEvents 20` (or Application log) and fix the reported config error before continuing.

### 1.5.1 Key-based auth for an Administrator account (the administrators_authorized_keys gotcha)

Default `C:\ProgramData\ssh\sshd_config` on modern Windows contains:

```
Match Group administrators
       AuthorizedKeysFile __PROGRAMDATA__/ssh/administrators_authorized_keys
```

Gotcha (exact behavior):
- If the Windows account is in the local Administrators group, sshd IGNORES `C:\Users\<User>\.ssh\authorized_keys`.
- It only reads `C:\ProgramData\ssh\administrators_authorized_keys`.
- That file must have a tight ACL: inheritance disabled; only `SYSTEM` and `Administrators` with Full control. Any other ACE (your user, Authenticated Users, Users) causes sshd to silently reject the key ("Bad permissions").

Shell: PowerShell (Admin) on the Windows host.

Source of the public key: the MacBook (or other client) public key file, usually `~/.ssh/id_ed25519.pub` or `~/.ssh/id_ecdsa.pub` on the Mac. If no key exists on the Mac yet, generate one there first (`ssh-keygen -t ed25519`) - that is an OWNER ACTION on the Mac, not on this host.

Paste the single-line public key into the `$pub` variable below (entire line, starts with `ssh-ed25519` or `ecdsa-sha2-nistp256` or `ssh-rsa`).

```powershell
# === SET THIS to the one-line contents of the client's .pub file ===
$pub = 'ssh-ed25519 AAAA...replace-with-real-key... comment'

if ($pub -notmatch '^(ssh-ed25519|ecdsa-sha2-nistp256|ssh-rsa)\s+') {
    throw 'STOP: $pub does not look like an OpenSSH public key line. Get the real .pub contents from the MacBook.'
}

$ak = Join-Path $env:ProgramData 'ssh\administrators_authorized_keys'
# Create/replace file with the key (UTF8 no BOM preferred).
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText($ak, ($pub.Trim() + "`r`n"), $utf8NoBom)

# ACL: disable inheritance, grant ONLY Administrators + SYSTEM Full control.
# Use SIDs so this works on non-English Windows SKUs.
# S-1-5-32-544 = BUILTIN\Administrators
icacls $ak /inheritance:r
icacls $ak /grant '*S-1-5-32-544:F'
icacls $ak /grant 'SYSTEM:F'

# Confirm no other principals remain
icacls $ak

Restart-Service sshd
```

VERIFY:
```powershell
icacls "$env:ProgramData\ssh\administrators_authorized_keys"
Get-Content "$env:ProgramData\ssh\administrators_authorized_keys"
# From this same machine (loopback), passwordless auth will only work if this host also has the matching private key.
# Real test is from the MacBook:
#   ssh -i ~/.ssh/id_ed25519 WINDOWS_USERNAME@WINDOWS_LAN_OR_TAILSCALE_IP
# Expected: login with no password prompt, PowerShell or cmd prompt of that user.
```
Expected `icacls` output shape:
```
...administrators_authorized_keys BUILTIN\Administrators:(F)
                                  NT AUTHORITY\SYSTEM:(F)
Successfully processed 1 files; Failed processing 0 files
```
Only those two principals. No `(I)` inherited lines for other groups.

STOP CONDITION:
- ssh still asks for password: re-check (1) account is Administrators, (2) key line exact match, (3) ACL only SYSTEM+Administrators, (4) `sshd_config` Match block still points at `administrators_authorized_keys`. Inspect `C:\ProgramData\ssh\logs\sshd.log` if present.
- Do NOT run `Repair-AuthorizedKeyPermission` on the administrators file in a way that adds the sshd service account as a writer; that is a known footgun for the per-user authorized_keys path and can confuse ACLs.

Optional alternative (only if you deliberately want per-user `~\.ssh\authorized_keys` for an admin): edit `C:\ProgramData\ssh\sshd_config`, comment out the two `Match Group administrators` lines, restart sshd. Prefer the Microsoft default path above for this plan.

---

## 1.6 Install Tailscale on Windows (service + unattended)

Shell: PowerShell (Admin) for install; OWNER ACTION for browser login.

```powershell
# Prefer winget (ships with Windows 11).
winget install -e --id Tailscale.Tailscale --accept-package-agreements --accept-source-agreements

# If winget cannot find the package, OWNER ACTION: download the Windows installer from
# https://tailscale.com/download/windows and run it. Then return to this step.
```

VERIFY install:
```powershell
Get-Command tailscale | Format-List Source
Get-Service Tailscale -ErrorAction SilentlyContinue | Format-List Name, Status, StartType
```
Expected: `tailscale.exe` on PATH (may need a new PowerShell window after install), service `Tailscale` exists.

STOP CONDITION: neither winget nor manual install produces `tailscale.exe` - STOP network remote work; fix install first.

### 1.6.1 OWNER ACTION - interactive Tailscale login (OAuth / browser)

OWNER ACTION:
1. Open an interactive desktop session on the Windows host (local console).
2. Start Tailscale from the Start menu if the tray icon is missing.
3. Sign in with the same Tailscale account used on the MacBook and Android phone (browser OAuth). Complete the browser flow until the tray icon shows Connected.
4. Confirm the machine appears in the Tailscale admin console (https://login.tailscale.com/admin/machines) with a 100.x.y.z address.

Agent cannot complete browser OAuth. Do not skip this; unattended mode only works after a successful first login.

### 1.6.2 Run unattended (before/without interactive logon)

Shell: PowerShell (Admin)

Official mechanism (Tailscale docs, validated 2026-01): "Run unattended" makes the Windows client run as the system, not the logged-in user, so the node stays up at the login screen and after reboot with nobody logged in.

```powershell
# Ensure service is Automatic and running
Set-Service -Name Tailscale -StartupType Automatic
Start-Service Tailscale

# Enable unattended mode (requires prior successful login from 1.6.1)
tailscale up --unattended=true
```

VERIFY:
```powershell
Get-Service Tailscale | Format-List Name, Status, StartType
tailscale status
tailscale ip -4
```
Expected:
- Service `Running`, `StartType Automatic`.
- `tailscale status` lists this host as online (Self) with a peer list or at least self entry.
- `tailscale ip -4` prints a `100.x.y.z` address.

STOP CONDITION:
- `tailscale status` says Logged out / NeedsLogin: return to OWNER ACTION 1.6.1; unattended cannot attach an unauthenticated node.
- Service Running but no 100.x address: `Restart-Service Tailscale`, wait 30s, re-check. If still dead, check tray preferences "Run unattended" is checked, then reboot once and re-VERIFY before continuing.

Reboot soak test (required before relying on this while abroad):
```powershell
# After a full reboot, WITHOUT logging into a Windows desktop session, from the MacBook:
#   ping 100.x.y.z
#   ssh WINDOWS_USERNAME@100.x.y.z
# Expected: ICMP and SSH both succeed at the Windows logon screen.
```
Document the 100.x.y.z address in the plan handoff file the later sections will use.

---

## 1.7 Disable Virtual Machine Platform / Hyper-V stack (native VirtualBox)

Shell: PowerShell (Admin)

Why: If the Windows hypervisor is active, VirtualBox falls back to NEM (Hyper-V compatibility / "snail" mode). Logs show `HMR3Init: Attempting fall back to NEM` and performance collapses. Decision already made: VMP off, WSL2 rejected.

Also disable Memory Integrity (Hypervisor-enforced Code Integrity). On Windows 11 it often keeps the hypervisor loaded even when optional features look off.

```powershell
# Disable optional features if present. Home may not list full Hyper-V; that is OK.
$features = @(
    'VirtualMachinePlatform',
    'Microsoft-Hyper-V-All',
    'Microsoft-Hyper-V',
    'HypervisorPlatform',          # Windows Hypervisor Platform
    'Containers-DisposableClientVM' # Windows Sandbox, if present
)
foreach ($f in $features) {
    $state = Get-WindowsOptionalFeature -Online -FeatureName $f -ErrorAction SilentlyContinue
    if ($null -eq $state) {
        Write-Host "Feature not present (OK on Home): $f"
        continue
    }
    if ($state.State -eq 'Enabled') {
        Write-Host "Disabling $f ..."
        Disable-WindowsOptionalFeature -Online -FeatureName $f -NoRestart
    } else {
        Write-Host "Already disabled: $f ($($state.State))"
    }
}

# Do not launch the Windows hypervisor at boot.
bcdedit /set hypervisorlaunchtype off

# Memory Integrity / HVCI off (requires reboot to take effect).
$hvci = 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity'
if (-not (Test-Path $hvci)) { New-Item -Path $hvci -Force | Out-Null }
Set-ItemProperty -Path $hvci -Name Enabled -Value 0 -Type DWord

# Broader VBS off where the key exists.
$dg = 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard'
if (Test-Path $dg) {
    Set-ItemProperty -Path $dg -Name EnableVirtualizationBasedSecurity -Value 0 -Type DWord -ErrorAction SilentlyContinue
}

Write-Host "REBOOT REQUIRED before VirtualBox native mode is real."
```

REBOOT now:
```powershell
Restart-Computer -Force
```

After reboot, same Admin PowerShell:

VERIFY (pre-VirtualBox install checks - still valid later after VirtualBox is installed):
```powershell
# 1) Features
foreach ($f in @('VirtualMachinePlatform','Microsoft-Hyper-V-All','Microsoft-Hyper-V','HypervisorPlatform')) {
    Get-WindowsOptionalFeature -Online -FeatureName $f -ErrorAction SilentlyContinue |
      Select-Object FeatureName, State
}

# 2) Boot config
bcdedit /enum {current} | Select-String -Pattern 'hypervisorlaunchtype'

# 3) systeminfo hypervisor line (this is the classic check)
systeminfo.exe | Select-String -Pattern 'Hyper-V|hypervisor'

# 4) Device Guard / VBS
Get-CimInstance -ClassName Win32_DeviceGuard -Namespace root\Microsoft\Windows\DeviceGuard |
  Select-Object VirtualizationBasedSecurityStatus, SecurityServicesRunning, SecurityServicesConfigured

# 5) Memory Integrity registry
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity' |
  Select-Object Enabled
```

Expected:
- Optional features: `Disabled` or not present (not `Enabled`).
- `hypervisorlaunchtype` is `Off`.
- `systeminfo` does NOT contain: `A hypervisor has been detected. Features required for Hyper-V will not be displayed.`
- `VirtualizationBasedSecurityStatus` is `0` (VBS not enabled) or equivalent non-running state; `SecurityServicesRunning` should not list hypervisor-backed services as running.
- HVCI `Enabled = 0`.

How to confirm VirtualBox is NOT in Hyper-V compatibility mode (after VirtualBox + a VM exist in a later section):
1. Start any VM once.
2. Open the VM log: `%USERPROFILE%\.VirtualBox\Machines\<VMName>\Logs\VBox.log` (or under the machine folder configured later).
3. FAIL (NEM/compatibility): lines containing `Attempting fall back to NEM` or `Snail execution mode is active` or `AMD-V is not available` while NEM is used.
4. PASS (native): hardware virtualization active without NEM fallback, e.g. HM/NEM section shows raw AMD-V / HM enabled without "fall back to NEM".

Until a VM exists, treat the `systeminfo` + `hypervisorlaunchtype Off` + HVCI=0 triad as the gate for Section 1.

STOP CONDITION:
- After reboot, `systeminfo` still says a hypervisor was detected:
  1. Confirm Memory Integrity is Off in Windows Security > Device security > Core isolation details.
  2. Re-run `bcdedit /set hypervisorlaunchtype off`.
  3. Disable any leftover Windows features that re-enabled (WSL, Sandbox, Device Guard).
  4. Full power cycle (Shutdown, not Restart; with Fast Startup already off this is a real cold boot).
  5. If still detected, STOP VirtualBox install; residual hypervisor will force NEM. Escalate to owner (third-party antivirus VBS, Core isolation policy).

---

## 1.8 Auto-login: SKIP

Decision for this design: do NOT enable Windows auto-login (`netplwiz` / `HKLM\...\Winlogon` AutoAdminLogon).

Why skip:
- VBoxAutostart is installed as a Windows service (later section) and starts VMs at boot with no interactive user session.
- Tailscale unattended mode runs as SYSTEM and is up at the logon screen (step 1.6).
- OpenSSH `sshd` is a service with StartType Automatic (step 1.5).
- Auto-login would leave an unlocked interactive desktop after every reboot (physical security risk) and is unnecessary for the service graph above.

If a later step discovers a component that truly requires an interactive session 0 user logon, fix that component (run it as a service / SYSTEM) rather than enabling auto-login. Do not set AutoAdminLogon in this section.

VERIFY (that auto-login is not enabled):
```powershell
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' |
  Select-Object AutoAdminLogon, DefaultUserName
```
Expected: `AutoAdminLogon` is missing, empty, or `0`.

STOP CONDITION: if someone previously set `AutoAdminLogon=1`, disable it:
```powershell
Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' -Name AutoAdminLogon -Value '0'
# Do not leave DefaultPassword in the registry; remove if present:
Remove-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' -Name DefaultPassword -ErrorAction SilentlyContinue
```

---

## SECTION 1 VERIFICATION BLOCK

Run all of the following in PowerShell (Admin) after steps 1.1-1.8 and at least one reboot that included 1.7. Every line must match. If any check fails, fix that step before starting VirtualBox install (Section 2+).

1. Hibernation / Fast Startup off  
   Command: `powercfg /a` ; `Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' | Select-Object HiberbootEnabled`  
   Expected: hibernation not available; `HiberbootEnabled = 0`.

2. No sleep / no disk spin-down on AC  
   Command: `powercfg /query SCHEME_CURRENT SUB_SLEEP` and `powercfg /query SCHEME_CURRENT SUB_DISK`  
   Expected: Sleep after / Hibernate after / Disk idle AC values `0x00000000`.

3. Hybrid sleep off  
   Command: `powercfg /query SCHEME_CURRENT SUB_SLEEP` (HYBRIDSLEEP / Allow hybrid sleep)  
   Expected: AC index `0x00000000` (Off).

4. USB selective suspend off  
   Command: `powercfg /query SCHEME_CURRENT SUB_USB`  
   Expected: USB selective suspend AC `0x00000000`.

5. NIC not power-managed off  
   Command: `Get-NetAdapter -Physical | % { $p=Get-NetAdapterPowerManagement $_.Name -EA SilentlyContinue; [pscustomobject]@{Name=$_.Name; Status=$_.Status; AllowOff=$p.AllowComputerToTurnOffDevice} }`  
   Expected: primary Ethernet `Status=Up`, `AllowOff=Disabled` (or property unsupported only on non-physical adapters).

6. Active hours set  
   Command: `Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings' | Select IsActiveHoursEnabled, ActiveHoursStart, ActiveHoursEnd`  
   Expected: enabled with a span <= 18 hours.

7. Update pause status recorded  
   Command: `Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings' | Select Pause*`  
   Expected: pause end timestamps present if a trip is imminent; if empty, handoff must state residual reboot risk.

8. Crash auto-reboot on  
   Command: `Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl' | Select AutoReboot`  
   Expected: `AutoReboot = 1`.

9. BIOS AC power-loss  
   Command: owner plug-pull test + `Get-CimInstance Win32_OperatingSystem | Select LastBootUpTime`  
   Expected: owner confirmed Power On after AC restore; boot time matches the test.

10. sshd installed, automatic, listening  
    Command: `Get-Service sshd | Format-List Status,StartType` ; `Get-NetTCPConnection -LocalPort 22 -State Listen -EA SilentlyContinue`  
    Expected: Running/Automatic; listener on port 22.

11. administrators_authorized_keys ACL  
    Command: `icacls "$env:ProgramData\ssh\administrators_authorized_keys"`  
    Expected: only `SYSTEM:(F)` and `Administrators:(F)` (or SID S-1-5-32-544).

12. SSH key login from MacBook  
    Command (on Mac): `ssh WINDOWS_USERNAME@HOST_LAN_OR_TAILSCALE_IP`  
    Expected: shell without password prompt.

13. Tailscale service + unattended identity  
    Command: `Get-Service Tailscale | Format-List Status,StartType` ; `tailscale status` ; `tailscale ip -4`  
    Expected: Running/Automatic; online; prints `100.x.y.z`.

14. Tailscale up without Windows logon  
    Command: reboot host; from Mac at Windows logon screen: `ping 100.x.y.z` and SSH  
    Expected: both succeed with no one logged into Windows interactively.

15. No Windows hypervisor for VirtualBox NEM  
    Command: `bcdedit /enum {current} | findstr /i hypervisorlaunchtype` ; `systeminfo | findstr /i hypervisor` ; `Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity' | Select Enabled`  
    Expected: `hypervisorlaunchtype    Off`; systeminfo has NO "A hypervisor has been detected" line; HVCI Enabled `0`.

16. Virtual Machine Platform disabled  
    Command: `Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform | Select FeatureName,State`  
    Expected: `Disabled` or feature not present (not `Enabled`).

17. Auto-login remains off  
    Command: `Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' | Select AutoAdminLogon`  
    Expected: missing or `0`.

Section 1 complete when checks 1-6, 8-17 pass and check 7 is either pass or explicitly documented residual risk. Proceed to VirtualBox install only after check 15 and 16 pass.
