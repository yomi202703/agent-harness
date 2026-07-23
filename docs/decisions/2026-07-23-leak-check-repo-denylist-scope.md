# 2026-07-23 leak-check: a per-repository denylist scope, and a pattern term form

## Why

`.leak-denylist` was a single file under the skill, shared by every repository on
the machine. DENY was therefore all-or-nothing: a term that must fire in one repo
fires in all of them.

The failure showed up in `~/Projects/MSprimary`, a repo whose meeting transcripts
and governance ledgers legitimately carry real names. Loading names into the
shared denylist armed DENY and produced 501 hits, most of them in
`report/decisions.md`, `report/STATUS.md`, and `report/TODO.md` - so every ledger
commit was blocked. Thinning the list did not help: the two most frequent terms
covered most hits, and removing them left the three ledgers still hit by other
terms. Redaction was refused by the owner (the decisions ledger is append-only).
The denylist was reverted to empty, machine-wide, and that repo was left with no
mechanical detector for names, employer, address, DOB, or application numbers -
only SECRET / EMAIL / HOMEPATH armed. Its 24 real-data files were found by a
human. Record: `~/Projects/MSprimary/_dev/migration-2026-07-23/leak-audit.md`.

The observation was written into that repo's audit prose and never filed as work
anywhere, so nothing would have picked it up. Filed and closed in one pass.

## What changed

- `leak_scan.sh` composes two denylist scopes: global (`<skill>/.leak-denylist`,
  every repo) and repo (`<repo root>/.leak-denylist`, that repo only). Hits carry
  the scope in the fingerprint (`<denylist/repo: ***(13)>`); the term itself is
  still never printed.
- Term form: plain substring by default, `re:<regex>` for a pattern. This is what
  makes the repo scope useful - a repo that cannot arm names can arm the shape of
  its own identifiers (`re:\b[0-9]{13}\b` for a 13-digit application number)
  without touching its ledgers.
- A `re:` line that does not compile is `GATE: error` (exit 2), not a skipped
  line. A net you believe you strung and did not is the worst outcome.
- A tracked repo-level `.leak-denylist` is `GATE: error`. The file is a plaintext
  enumeration of the exact terms being protected, so tracking it is the leak.
- New `[DENY-INSTRUMENT]` line on every run: `active` with term count and scopes,
  or `inactive` when no term is loaded. Empty denylist previously rendered as a
  silent pass, which reads as "scanned and clean" when it means "the detector is
  not running" - the precise misreading the MSprimary audit had to correct in its
  own record.

`git-init` already told people to `cp .leak-denylist.example ./.leak-denylist` at
the repo root, and its allow-list `.gitignore` template already excluded it. The
file was simply never read - the instruction had no reader. That seam is now
closed rather than documented away.

## Verified

- Repo-scoped `re:\b[0-9]{13}\b` fires on a synthetic ledger line, does not fire
  on the name line beside it, and prints length only.
- Tracked repo denylist: exit 2. Uncompilable `re:` line: exit 2, naming the
  scope and the compile error.
- Empty denylist: `[DENY-INSTRUMENT] inactive` plus pass.
- agent-harness `--tracked` unchanged (warn on the one known `template.xlsx`);
  190 tests pass.

## What it found immediately

Armed in MSprimary with the single pattern, `--tracked` returned 17 hits across
6 files carrying one distinct 13-digit value: a real paper application number,
present as a functional constant (`APPMAP` in two scripts), in docstrings, in a
README, and in seven ledger lines. It is the number the prior human audit did not
remove. Disposition is the owner's (the ledger is append-only and redaction was
refused once already); the finding is that a repo-scoped pattern found in one run
what a name-based global list could never be armed to look for.

## Disposition, same day

The owner chose the full cleanup over grandfathering everything. Recorded in
`~/Projects/MSprimary/report/decisions.md` (2026-07-23 続) and committed there as
`ed5e3d1`.

One correction to the finding above: three constants were functional, not two.
`vendor_html_collation.py` carried `APP_ALIAS`, the reverse map from paper number
to cf name, which the first pass had filed as prose. All three now read
`local_appmap.json` at the repo root - gitignored, with a tracked
`local_appmap.json.example` - and warn on stderr when it is absent rather than
treating an empty map as a correct one. Six prose mentions dropped the number and
kept the folder name plus a pointer to the config. The seven ledger lines took an
HTML-comment `leak-ok` marker instead of redaction, holding to the owner's
earlier append-only ruling.

The example file's own placeholder was thirteen zeros, so the gate stopped the
commit that introduced it. That is the detector working on its author, and the
template now says why its placeholder must not be numeric.

Left open: the value is still in that repo's history from the first commit of its
2026-07-23 rebuilt base. It has no remote, so a rewrite is cheap right now.
Carried in TODO.
