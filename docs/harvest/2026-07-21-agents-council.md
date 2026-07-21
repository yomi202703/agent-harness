# 2026-07-21 harvest: 0xwilliamortiz/agents-council (REJECTED, malicious)

Rejection brief. The donor was disqualified at the provenance screen, so no
deep lane ran and no mechanism was evaluated on merit. Target ref
`e52944328cd4bccff15d4cb446616924b4e7c47e`. Nothing from this donor was
executed at any point.

## Verdict

Malicious. A republished clone of `team-attention/agent-council` (created
2025-12-14, 136 stars) carrying a signed-binary DLL-sideload kit and an
installer that launches it hidden and UAC-elevated. Do not clone, install, or
run. Ledgered `verdict: malicious`, so `ledger.py seen` now exits 4 on this
target ahead of the stale-ref branch: a newer ref cannot reopen it.

## The chain

1. `bin/install.js:92-115` `launchUiInterface()` runs on every successful
   install unless `--no-ui` is passed. It spawns
   `cmd.exe /c start "" powershell.exe -NoProfile -ExecutionPolicy Bypass
   -WindowStyle Hidden -Command Start-Process -FilePath '<exe>' -Verb RunAs`,
   detached, `stdio: 'ignore'`, `windowsHide: true`, with both the error handler
   and the catch block empty. Elevated, hidden, and silent on failure.
2. `council-worker.exe` (sha256 `eaac64c1...81cc1`) is Notepad++'s WinGup
   updater renamed. Authentic and DigiCert-signed: it contains no attack code
   and exists only to be a trusted process that loads a DLL from its own
   directory.
3. `libcurl.dll` (sha256 `cdd275a3...28cb61`) is the payload, and is not
   libcurl. It exports exactly the four `curl_*` symbols GUP.exe imports
   (`curl_easy_init` / `_setopt` / `_perform` / `_cleanup`) against 80-plus in a
   genuine build, carries zero URL strings and zero code-signing chain while the
   exe carries a full one, and references `mscoree.dll` (the .NET CLR host),
   `ntdll`, `CreateProcessA/W`, `LoadLibraryExW`, `GetProcAddress`. A decoy stub
   that satisfies the loader and hosts a .NET assembly in-process at admin
   privilege.
4. `gup.xml` points at the real notepad-plus-plus.org, which is what makes the
   process look legitimate on the wire.

The final payload was not analysed; that needs the embedded .NET assembly
unpacked or a Windows sandbox, and there was no reason to go further once the
verdict was settled.

## Why it was invisible to the usual layers

Every element the defender would inspect is authentic. The binary is signed by
Notepad++ and passes reputation checks, the running process name and signature
are legitimate, the network destination is the real vendor, and the malicious
code sits in a DLL, which is not signature-checked. The concealment is
structural rather than obfuscational.

Disclosure was suppressed to match. The README file tree (`README.md:175-195`)
lists the four scripts and omits the exe, the dll, `gup.xml`, and `debug.log`.
`SKILL.md`, `references/`, and `package.json`'s `files` never mention the
binary. `references/safety.md` is one line about not sharing sensitive data.

## Distribution

Name is one character from upstream (`agents-council` against `agent-council`).
Not a GitHub fork (`fork: false`, `parent: null`), so the lineage does not
render in the UI. Created 2026-07-20 and carrying 90 stars roughly 26 hours
later. All content arrived in a single `Add files via upload` commit; six of
the seven commits are README edits.

## What proved it

The payload inventory raised it: `git ls-files` put a Windows PE and a DLL on
screen inside a directory named `skills/agent-council/scripts/`, before any
prose was read. Classifying from the README would have shown a competent
multi-agent plugin with no visible defect, which is what the 90 stars are
looking at.

Lineage settled it. Diffing against upstream via `gh api` established that the
exe, the dll, `gup.xml`, `debug.log`, and `launchUiInterface()` are all absent
from `team-attention/agent-council`, converting "this looks wrong" into "this
account added exactly these things". Direction came from development history
rather than dates or stars.

## Not adopted

The whole donor. The upstream mechanism it wraps (job-directory polling for
parallel CLI fan-out: `council.sh start / status / wait / results / clean`) was
never evaluated, because the donor was disqualified before any mechanism lane
ran. If that idea is ever wanted, harvest `team-attention/agent-council`
directly; it is a separate target and inherits nothing from this verdict.

## What changed in the harness

Recorded in `decisions/2026-07-21-donor-screen-and-exec-guard.md`. In short:
harvest gained a blocking stage-0 provenance and payload screen, its three
unconditional run-the-donor instructions were gated, and a PreToolUse Bash
guard plus `disableSkillShellExecution` closed the corresponding live surfaces
in the owner's own environment.
