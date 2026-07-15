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
