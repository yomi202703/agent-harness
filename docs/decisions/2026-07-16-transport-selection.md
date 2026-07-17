# Transport selection for the second machine

## 2026-07-16

The remote topology is decided: agent-harness goes to a GitHub private
repository, and `~/personal-ops` derived state syncs through a bare git
repository on the always-on home desktop, reached over Tailscale SSH. The
desktop is a third machine, not the Windows second PC; the Mac must push and
pull from outside the house; personal-ops content may cross a third-party
server only encrypted; offsite recovery rides on GitHub. Those four
constraints came from the owner on 2026-07-16 and are inputs, not
conclusions.

Dropped branches, with reasons:

- Google Drive sharing of the working tree. The portable-reconcile ADR
  already commits this repository to git-as-transport and forbids two-way
  filesystem sync; Drive is exactly that sync, and partial replication of
  `.git` internals is a standard corruption path. A Drive-hosted bare repo
  fails the same way because the sync layer is not atomic against a push.
- The desktop as the harness repo's git server. GitHub covers the same need
  with zero operations and adds the offsite copy the owner wants, and the
  repository is secret-free by design, which is what makes external hosting
  acceptable at all.
- git-crypt on a GitHub private repo for personal-ops. git-crypt encrypts
  file contents only. personal-ops idea directories carry the idea text in
  the directory name, so paths alone leak the content the encryption line is
  meant to protect. Whole-repo encryption via git-remote-gcrypt would honor
  the line and survives as the fallback if Tailscale reachability cannot be
  provisioned, at the cost of GPG key duplication on every machine.

The plan with phases and per-phase fallbacks is
`_dev/plan/second-machine-transport.md`. Raw evidence under
`~/.local/share/personal-ops-*` remains machine-local and is not part of any
transport.

## 2026-07-16 (fleet scope)

The owner widened the scope from agent-harness alone to nearly every
repository under ~/Projects, default-shared. The routing rule that falls out:
GitHub private is the default destination, and only repositories carrying
personal data (personal-ops, personal-recommender, recall's document corpus)
route to the desktop bare-repo tier, because the encryption line applies to
them and plain GitHub would not honor it. The 2026-07-16 inventory found all
repositories lightweight in tracked content (agent-harness 3.4MB; the
apparent gigabytes are ignored build artifacts and virtualenvs), so payload
never drives routing — only the privacy line does. ai-wiki-skill was found
diverged (local ahead 16, origin ahead 19), which gets its own reconcile
step rather than a blind push. Plan updated in place:
`_dev/plan/second-machine-transport.md`.

## 2026-07-16 (phases 1-2 executed)

Phases 1 and 2 ran to completion and an independent read-only audit approved
the batch. Outcomes worth their own record:

- Four private repositories were created and pushed: agent-harness (sole
  branch migrate-agent-skills, which is therefore the GitHub default),
  tabby-claude-status, industrial-relations-problem-set (ASCII remote name
  for 産業関係論_試行問題集), and ai-wiki-skill. Every ~/Projects repo with a
  remote now stands at ahead 0 with other sessions' dirty files preserved.
- pdftomd was rerouted from GitHub to the desktop tier: its content is a
  third-party lecturer's slide decks and lecture transcripts, so the plan's
  re-routing branch applied. It joins personal-ops, personal-recommender,
  and recall in phase 4.
- The ai-wiki-skill "divergence" was a mistaken remote, not a divergence:
  local held the skill history, origin held the content vault whose live
  clone is ~/ai-wiki. The owner approved detaching origin and standing up a
  dedicated ai-wiki-skill repository; the vault was left untouched.
- The rika-chan pre-push leak-check false-positived on the exact commit that
  untracks a leaky file, because it scans the working-tree copy of every
  path in the push diff and deletions leave a surviving local file. Fixed by
  scoping the scan with --diff-filter=d in the canonical template and the
  lab_akatsuki installed copy (commit b7f1b71); the lab push then passed the
  gate legitimately. Scar lesson: a gate that reads the working tree must
  exclude paths the push removes, or it blocks precisely the cleanup commits
  the gate exists to encourage.
- Process note: the permission layer twice refused to let delegated workers
  act on relayed approval (hook bypass, then remote detach), because the
  owner's consent was visible only in the main session. The final
  authorization-bound steps ran in the main loop after explicit
  AskUserQuestion approval; the delegation exception is recorded in the run
  ledger.

## 2026-07-16 (machine identities)

The owner named the machines: the always-on desktop is a Windows PC, and the
other two machines are MacBooks. Consequences folded into the plan: phase 4's
OS branch collapses to the Windows path (OpenSSH Server plus Git for Windows,
bare repos under a fixed directory, Syncthing as the fallback if the SSH
round-trip fights Windows path conventions); phase 5's second-environment
verification targets the second MacBook with no Windows caveats; and W1, the
so-far-unverified Windows runtime check from WINDOWS.md, now has its real
machine in the desktop, gated on the owner deciding to run Claude Code or
Codex there at all. lab_akatsuki's customer data travels between machines
only as a deliberate rsync over the tailnet (or the existing handoff zip
while the tailnet is down), never through git or a third-party server.

## 2026-07-17 (phase 3-4 mac-side prep)

mac-main was carried as far as one Mac session can before the owner-gated
desktop work. It joined the tailnet on the Tailscale App Store build (device
ivymeemacbook-air, authenticated); the Homebrew cask was tried first but its
pkg installer needs an interactive sudo the session shell cannot supply, so
the sandboxed App Store build was used instead. The four personal-data-tier
repos were brought under local git ahead of the desktop: personal-ops, recall,
and pdftomd were git-initialized with an initial commit on main (recall's 1.0G
.venv and .rank_cache ignored, its corpus tracked as the desktop-only reason;
pdftomd's third-party lecture materials keep it off GitHub and desktop-only),
and personal-recommender was already a repo. All four passed a secret scan and
carry no remote yet. Remaining phase 4 is owner-gated on the Windows desktop:
OpenSSH Server, Git for Windows, bare repos under C:\git, then remotes and
push from mac-main. Phase 5 (second-MacBook verification) still awaits the
second machine.
