# 2026-07-21 Leak gate rewiring, and structural seams for the skill tree

- Both repo-level git hooks delegated leak-check to
  `skills/rika-chan/reference/hooks/`, which the skill migration had already
  moved to `skills/leak-check/hooks/`. Each delegation was wrapped in an
  `if [ -f <hook> ]` test with a fallthrough to `exit 0`, so the moved path did
  not raise an error: it silently disabled the step. `core.hooksPath` was set,
  the hooks ran, and the leak scan inside them did not.
- Scope, stated precisely: the rename landed in `a552e1c`, which is HEAD, and the
  same commit did not update the two callers. Zero commits were made through the
  open window, so nothing actually went unscanned. The window was one commit wide
  and was closed before it mattered. The prior session's own record of a
  "leak-gate gap" in `2026-07-21-hallmark-wholesale-adoption.md` is a different
  finding (no path-level exclusion for vendored content, a false-positive
  problem); this is the wiring, and the two are unrelated.
- The failure mode is what makes it worth a ledger entry rather than a commit
  message. A migration updated the hooks' own internals and left the callers
  pointing at the old location, and because both call sites were fail-open the
  break produced no output at all. Nothing in a working session would have
  surfaced it; it was found only by running the hook directly and noticing it
  said nothing.
- The push-side gate is the one that exists because client data actually reached
  a remote through that path.
- Both hooks now resolve the leak hook from a candidate list and FAIL CLOSED: a
  missing scanner blocks the commit or push instead of passing quietly. A gate
  that cannot run is not a clean result. The rationale is recorded at both call
  sites so the next relocation produces a loud failure rather than a silent skip.
- Verified from the rejection side, not the success side: hook present, hook
  absent (blocked, exit 1), and an armed payload through the exact `--files-from`
  call the push hook makes (blocked, exit 1, fingerprints only). `leak_scan.sh`
  itself was never broken; only the wiring was.
- A first probe used `AKIAIOSFODNN7EXAMPLE` and an unquoted short password, which
  the scanner excludes by design via `PLACEHOLDER_VAL` and its quoted-and-12-plus
  rule. It returned pass and briefly looked like a scanner defect. A negative
  fixture has to be armed with something the guard should genuinely catch, or the
  test proves nothing about the guard.
- `scripts/seams.py` adds the missing direction to skill-tree validation.
  `skillctl validate` iterates `registry.toml` and asks whether each entry
  resolves, so a directory present on disk and absent from the registry is
  invisible to it by construction. The new checks enumerate the filesystem and
  compare back: no unregistered skill directory carrying tracked content, no
  parked backup variant under a skill source, and a one-line floor that every
  registry source has a SKILL.md. Scan roots are derived from the registry rather
  than hardcoded to `skills/`, so `packages/*/skills/` is covered.
- Exit is three-valued (pass / fail / unevaluated). An unreadable registry or a
  non-git tree reports unevaluated, never pass.
- `tests/test_seams.py` exercises every check from its failing side, on the
  reasoning that a check which silently became a no-op would leave a suite that
  only tests clean trees fully green. Untracked empty directories are
  deliberately not flagged: git cannot commit them, so flagging is noise.
- `seams.py` reports clean against the current tree. It is a regression gate, not
  a fix for a live defect, and is recorded as such.
- Adopted from the cursor/minisqlite harvest (`crates/minisqlite/tests/seams.rs`,
  its three-state bench reporting, and its fail-closed-by-default trait
  convention). The harvest brief also proposed a citation-resolvability gate over
  SKILL.md; that was measured against this corpus and dropped. It produced 77
  false positives and zero true positives, because SKILL.md legitimately names
  paths inside other systems and runtime-generated files. The defect class it was
  meant to catch was real and did exist here, but in a shell script rather than
  in model-facing prose.
