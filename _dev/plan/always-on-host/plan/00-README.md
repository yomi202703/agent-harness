# Always-on agent host: execution plan

Generated 2026-07-28. Written to be handed to a Claude Code agent running natively on the
Windows 11 Home desktop. Read this file first; it resolves conflicts between the eight sections.

Background and evidence: `../always-on-host-findings.md`. Raw research output: `../research-raw/`.
Both stayed on the MacBook and are NOT part of the handed set. Nothing in sections 01-08 depends on
them; they are provenance, not input. Do not go looking for them on the Windows side.

## You are on Windows. Most of this plan is not.

The agent reading this file runs on the Windows 11 Home desktop. Almost every command in the later
sections runs somewhere else. Getting this wrong is the single easiest way to waste a day, so the
rule is stated once here and every code block in the sections carries a `SHELL:` marker.

```structure
┌ Section 01, 02          run HERE, in an elevated PowerShell on the Windows host
│
├ Section 03, 06, 07      run on the GUEST, reached with ssh agent@<tailnet-name>
│      └─ the Windows agent opens the SSH session and drives it; it does not run these locally
│
├ Section 04, 08          run on BOTH: a preflight half on the MacBook, a receiving half on the guest
│      └─ the MacBook half is an OWNER ACTION unless the owner has given the Windows agent a way in
│
└ Section 05              client setup: MacBook, Android phone, and a small PowerShell part HERE
```

Concretely: `brew`, `rsync` from `/opt/homebrew`, and every `~/...` path belong to the
MacBook. `apt`, `systemctl`, and `loginctl` belong to the guest. PowerShell, `powercfg`,
`VBoxManage`, and `Register-ScheduledTask` belong here. A command is never for you just because you
are the one who read it.

## What is being built

The owner's coding-agent fleet currently runs on a MacBook Air, so closing the lid stops the work.
This plan moves the fleet into a Linux VM on the always-on Windows desktop. The MacBook and an
Android phone become clients. The MacBook remains a complete fallback workstation and is not stripped.

```structure
┌ Windows 11 Home desktop  (stays Windows: Riot's Vanguard does not run on Linux)
│   ├─ gaming continues unchanged, 2-3 times a week
│   ├─ OpenSSH Server + Tailscale, running as services            ← recovery entrance
│   └─ VirtualBox, VBoxAutostart service
│        └─ Ubuntu LTS guest "agent-fleet"
│             ├─ Tailscale                                        ← normal entrance
│             ├─ Herdr server (agent multiplexer)
│             ├─ claude / grok / gh / treehouse / no-mistakes
│             └─ bare git repos for the PII line
│
├ MacBook Air  ── client, and full fallback workstation
└ Android      ── Claude app remote control + push
```

## Execution order

Sections are strictly ordered. Do not start a section until the previous one's verification block passes.

| # | Section | Gate that must pass before moving on |
| --- | --- | --- |
| 01 | Windows host prep | Reachable over Tailscale by SSH, no sleep, Fast Startup off, Hyper-V features off |
| 02 | VirtualBox + auto-starting VM | Reboot Windows, do NOT log in, and the guest is up and reachable |
| 03 | Linux guest toolchain + auth | All three CLIs authenticated; Herdr server survives a guest reboot |
| 04 | Moving the work across | 14 worktrees valid, PII repos round-trip, `bin/fm-session-start.sh` exits 0 |
| 05 | Clients, phone, absence drills | All five acceptance drills pass |
| 06 | Agent persona layer (`~/.claude` + agent-harness) | Skill library resolves through recreated symlinks; every configured hook runs without a dead Tabby or axi path; recall MCP registered; PII skill locals present on the guest and on no public remote |
| 07 | Shell, terminal, toolchain config | A fresh login shell starts clean; every intended tool on PATH; no API key readable outside a mode-600 file; git identity correct |
| 08 | Untracked data, discard list, cutover | s08 manifest checksums match; V8.1-V8.5 pass; the guest is authoritative and the MacBook is still a working fallback |

Sections 06-08 were added after 01-05 and were written against the measured Mac, so where they
contradict an earlier section on a fact, they are the later measurement and they win. Two known
cases: agent-harness is 69 ahead of origin, not the 59 section 04 states, and `~/.claude` is not
3.1 GB of skills (see below).

Section 02's gate is the one that decides the design. If the guest will not come up after a reboot
with nobody logged in, stop. Do not work around it. The fallback is either the Windows 11 Pro
upgrade (about 13,800 yen; Hyper-V has a supported `AutomaticStartAction`) or a used enterprise
micro PC (55,000-75,000 yen, 32 GB, measured 11-12 W idle) running Linux directly.

## Canonical values - the sections disagreed, these win

The five sections were written independently and used different names. Use these everywhere.

| Thing | Value | Note |
| --- | --- | --- |
| VirtualBox VM name | `agent-fleet` | section 02's choice |
| Guest hostname | `agent-fleet` | |
| Guest Linux user | `agent` | |
| MacBook SSH alias | `agent-fleet` | section 05 wrote `fleet-guest`; rename it to match |
| Guest network mode | NAT + host port-forward 2222 -> 22 | see below |
| Guest memory | see below before accepting section 02's value | |

### Network mode

Section 02 configures NAT with a temporary host port-forward on 2222. That is correct and
deliberate. Tailscale runs inside the guest and only needs outbound connectivity, so NAT does not
prevent the guest from getting a tailnet address.

The consequence worth understanding, because it is what saves you from abroad:

```structure
┌ normal path
│   phone / MacBook ── Tailscale ──> guest directly
│
└ recovery path when the guest's Tailscale is down
    phone / MacBook ── Tailscale ──> Windows host ── ssh 127.0.0.1:2222 ──> guest
```

Both entrances must be proven working before travelling. Section 01 builds the second one.

### Guest memory

Section 02 sets 12288 MB (12 GB) and 4 CPUs. The host has 32 GB and is also used for gaming.
12 GB may be tight for five concurrent agents plus builds and tests.

Do not accept that number blindly. Measure it: run the real workload for a few days and watch
memory pressure in the guest. Raise toward 16 GB if it is short. Leave enough for Windows and
whatever the games need. The setting is changed with `VBoxManage modifyvm agent-fleet --memory <MB>`
while the VM is powered off.

## What the executing agent cannot do

Every section marks these `OWNER ACTION`. Count them with `grep -n "OWNER ACTION" *.md` before
a run; the set grows as sections are added. The four categories:

- BIOS/UEFI. Enabling "Restore on AC Power Loss" is section 01 and cannot be automated.
- Browser logins. Claude Code, Grok, GitHub, and Tailscale all need a browser somewhere. The
  server has none. Each is a paste-the-URL / paste-the-code flow.
- Physical acts. Pulling the power cord for the drill in section 05. Plugging in a smart plug.
- Buying things. The smart plug, and the wattmeter if you want the real electricity figure.

Read all OWNER ACTIONs before starting so the human is not blocked mid-run:

```
grep -n "OWNER ACTION" *.md
```

## Deliberate omissions

Not installed on the guest, on purpose:

- `lavish-axi`. One artifact in one repo in the whole history. Reinstall with one npm command and
  an SSH tunnel if it is ever wanted.
- `chrome-devtools-axi`. Needs a real Google Chrome on the guest. Add it only when a task needs a browser.
- WSL2. Rejected: it cannot start from session 0, so unattended boot requires auto-login with a
  plaintext password in the registry.

Section 06 removes the SessionStart hooks that called the two axi tools, and removes Tabby status
hooks (owner moved to WezTerm). Do not re-add them to satisfy a copied Mac `settings.json`.

## The SSH key does not exist yet

Sections 01, 03 and 05 all install "the MacBook's public key". Measured 2026-07-29 there
is no key to install: `~/.ssh/` on the MacBook holds only `known_hosts` and the agent
socket directory. GitHub is reached over HTTPS with a `gh` token, so a keypair was never
needed. The first section that asks for the key is really asking you to create one.

```bash
ssh-keygen -t ed25519 -C "owner@macbook" -f ~/.ssh/id_ed25519
ssh-add --apple-use-keychain ~/.ssh/id_ed25519
```

Section 03 previously suggested `-N ""`, which contradicted section 05's keychain step.
Resolved in favour of a passphrase. This one key opens the always-on machine and
everything on it, from a laptop that leaves the country, so a passphrase-less private
file means whoever takes the laptop takes the fleet. The keychain makes the passphrase a
one-time cost rather than a daily one.

## Two configuration changes that are not migration

Both are in section 04 but are worth doing regardless of this project.

- `config/crew-harness` is currently unset, which silently makes every worker run on claude. The
  owner's own notes say grok is effectively unlimited and the Claude weekly window is the scarce
  resource. Set it to grok.
- `no-mistakes` is wired into nine repositories but has only ever run in three. Re-initialise the
  three that matter, not all nine.

## Do this today, before anything else: two skills exist on one disk

Measured 2026-07-28 on the MacBook. `~/.claude` last pushed at 2026-07-14 17:46 and is 62 commits
ahead of `origin/main`. Inside those 62 commits, two skills were created and then removed from the
working tree:

- `graft` - created 2026-07-14, eight commits. Zero files under `skills/graft` on `origin/main`.
  Not present anywhere under `~/harness` or `~/Projects`.
- `webcheck` - created 2026-07-15, two commits. Same: nothing on origin, nothing on disk.

They survive only in local, unpushed history. A disk failure erases them outright. Six other
skills that also left the working tree (`zeitgeist`, `transplant`, `catchup`, `cn-search`,
`claude-desktop`, `antigravity`) still have their bodies on `origin/main` and are recoverable.

Section 06.2 bundles two acts into one step. Separate them:

1. Push the existing 62 commits. This needs no symlink change and no decision. It is the only thing
   that gets `graft` and `webcheck` off this disk. Do it before the migration starts, not during it.
2. Decide the symlink question below, then commit the working-tree restructure on migration day.

The 335 pending working-tree changes are not accumulated debris. 300 are deletions and 28 are new
untracked entries from a single event: on 2026-07-20 13:52 the skill bodies moved into
`agent-harness` and were replaced by symlinks, and `claude-skills` was never told. Treat that set
as one unrecorded structural change, not as noise to be cleaned up piecemeal.

## Unresolved decision: committing the skill symlinks breaks the Windows sharing route

Section 06 converts `~/.claude`'s absolute symlinks to relative ones and commits them to
`claude-skills`. Measured today, that repository's committed HEAD contains REAL FILES, not links:
`git ls-files -s` returns 291 entries at mode 100644 and 17 at 100755, and ZERO at 120000. The
symlink farm exists only in the working tree, which is why six entries currently show as type
changes (`T`).

So section 06's commit is not a cleanup. It changes what the repository IS.

The consequence is outside this migration. `skills/WINDOWS.md` in that same repository documents
`git clone` / `pull` as the way the owner ships the skill library to a Claude Code on Windows. Git
for Windows leaves `core.symlinks` off by default, so a clone writes each symlink as a small text
file containing its target path. Every skill would arrive as a one-line file. The clone succeeds,
the listing looks complete, and nothing works. That repository's own `.gitattributes` and
`WINDOWS.md` were written to prevent exactly this class of silent failure.

Two ways out. Neither is chosen here because the choice is the owner's:

- Commit the relative symlinks, accept that `claude-skills` is now a Mac-and-Linux artifact, and
  rewrite `WINDOWS.md` to say the Windows route is no longer a clone.
- Do not commit them. Leave HEAD as real files, and let the guest get its library from section 04's
  agent-harness rsync plus section 06's link recreation, which is what actually makes the guest work.

The second costs nothing on the guest, because the links are recreated there either way. Read
section 06.2 before deciding, and decide before running it.

## What this plan does not solve

State these plainly rather than discovering them later.

- Uncommitted work on the guest is unreachable if the host dies. Only frequent commits help.
- If Windows itself will not boot, nothing recovers until the owner is home.
- Herdr is four months old and at 0.x. A version upgrade can require stopping the server, which
  kills the panes. There is no multi-week uptime guarantee from the vendor.
- `no-mistakes` can only drive claude or codex, not grok, so its review step consumes the scarce
  Claude quota. Consider pinning it to codex.
- Windows 11 Home cannot defer update restarts beyond a 35-day pause. A forced restart while the
  owner is abroad will interrupt running agents; the machine recovers, the in-flight work does not.
