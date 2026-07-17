# Tabby plugin integration

## 2026-07-17

The owner's hand-written Tabby plugins had lived in a remote-less private repo
carried between machines as raw files. That is the same unowned-artifact shape
that lost the attention hook once already (see
`2026-07-15-tabby-hook-adoption.md`): a surface nothing installs, audits or
probes. This integration folds the owner's own plugins into agent-harness so a
clone-and-install carries them, and leaves the third-party pieces out.

### Four questions settled

- Q1 visibility: both plugins are published into this private GitHub remote
  (tier c). They are the owner's own work and carry no secrets.
- Q2 scope: only the two owner-authored plugins are vendored, the root
  attention indicator (`tabby-ivymee-claude-status`) and `tabby-ime-fix`. The
  three others that ran on the source machine are not.
- Q3 harness posture: the harness stays node-free. It does not build or place
  plugins; the build and Tabby placement are documented manual steps instead
  (README "Tabby plugins"). Bringing npm into harnessctl was rejected: the
  harness renders and links config, and a build toolchain is a different job
  with a different failure surface.
- Q4 import form: a flat tracked-file copy under
  `packages/tabby-claude-status/`, recorded in `_dev/sources.md`. The source
  repo's own history (decisions, bugs ledger, design spikes) stays frozen at
  `~/Projects/tabby-claude-status`, not replayed into this repo's git log.

### Scope discovery during the run

The source directory held five plugins, not two. Three (`tabby-scroll-fix`,
`tabby-ai-assistant`, `tabby-ssh-button-bar`) are clones of external upstream
projects that ran there by live symlink but were `.gitignore`-excluded as
independent, non-vendored repos. Only the two owner-authored plugins are ours
to carry; the other three are recorded as out of scope in the README and are
not managed here.

### Hook ownership moved to the harness

The attention indicator's completion hook `tabby-claude-hook` is now owned by
the harness. `harnessctl.py` gained a `SurfaceEntry` that symlinks it to
`$HOME/.local/bin/tabby-claude-hook`, so every install places it and an
existing hand-written copy is adopted with `install --replace`. This is
distinct from the hook's `settings.json` registration, which was already owned
through the `external_script` path in `harness/config/hooks.toml` (unchanged
here). The registration says which events fire the hook; the new SurfaceEntry
owns the script file the registration points at, closing the last unowned
piece.

### ime-fix .npmrc

`tabby-ime-fix` fails a plain `npm install`: its upstream
`tabby-terminal`/`tabby-settings` deps pull an `@angular/animations` ^9 vs ^15
peer conflict (ERESOLVE). A committed `.npmrc` with `legacy-peer-deps=true`
lets the documented `npm install` step succeed without a flag the reader has to
remember. The root plugin builds clean and gets no `.npmrc`.

### Invariant: integration commits must include the packages tree

The plugin source under `packages/tabby-claude-status/` is real tracked files,
not symlinks into an external repo. Any commit that touches this integration
must include that tree. If the source were left untracked, a fresh clone would
carry the harness config that references the plugins but not the plugins
themselves, and the attention hook symlink would dangle. The packages tree and
the config that depends on it move together.

### Live cutover and scroll-fix follow-up (same day)

After the commit, the running Tabby was repointed off the old repo. Its plugins
directory now symlinks the two owner plugins to `packages/tabby-claude-status/`
and its `file:` deps were updated to match, so the glow and the IME fix load
from the harness. `tabby-scroll-fix`, the one third-party clone that was
actually wired into Tabby, was moved with its own git checkout to
`~/Projects/tabby-scroll-fix`; a plain re-clone of the a-rank upstream would
miss one local fix (split-chunk escape and double-patch) that is not on that
remote, so the checkout was moved rather than re-cloned. README gained an
optional clone-and-build step for it. With that, the old `tabby-claude-status`
repo has no live dependency left: the two owner plugins live in the harness and
scroll-fix stands alone. It is kept as the frozen history archive, not deleted;
its history is also on its private remote.
