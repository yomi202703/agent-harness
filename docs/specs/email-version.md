# Report an EMAIL match only when a label of its domain after the first is a delegated top-level domain or starts with one and a hyphen or digit, and in hosted repositories scan a Spec before admission

## Preconditions

- IANA's list of delegated top-level domains, "Version 2026112901, Last
  Updated Mon Nov 30 07:07:02 2026 UTC" (1435 domains, 151 of them
  `XN--`, after one `# Version` line; sha256
  `b2e827190e18927b659f22fb8086bd627685c735e5b066319cbe04c6004afff9`),
  fetched on 2026-11-30 from
  `https://data.iana.org/TLD/tlds-alpha-by-domain.txt`, is at
  `~/harness/agent-harness/_dev/explore/email-version/tlds-alpha-by-domain.txt`
  in the main checkout, outside every lane's tree (`_dev/explore/` is
  ignored by git).
- A lane worker can read that file through `python3` without anyone
  approving it, whereas Claude Code's file tools, such as Read, ask for
  approval in an interactive session the first time they read outside the
  working directories. `WRITER_PROTOCOL` limits where a worker works and
  commits, not what it reads. A Codex worker runs with the sandbox
  bypassed (`skills/codex-ops/scripts/client.py` `tui_args`), whose reads
  cover the whole disk (`codex_client.py`, measured 2026-10-06). A Claude
  Code worker is started by `harness/workers/scripts/spawn.py` as an
  interactive `claude` session in a herdr pane, without `-p`, and
  `flags.py` `claude_args` passes no `--permission-mode`, leaving the mode
  its comment records as the observed default, auto mode. In that mode
  Claude Code workers already run `python3` on files outside their
  worktree with no one approving it: every worker brief has the worker
  write its report in the round directory and run `publish_report.py` on
  it, both under `~/harness/agent-harness/`, and all 22 rounds of lane
  171211-1, whose writer and reviewer were both Claude Code workers and
  whose worktree was outside the main checkout, did so (46 briefs; round
  records under `_dev/farm/rounds/171211-1/`). No setting explains that
  otherwise or would stop such a read: no `permissions.allow` entry in
  `~/.claude/settings.json`, `~/.claude/settings.local.json` or
  agent-harness's `.claude/settings.local.json` names `publish_report.py`;
  none of them sets `disableAutoMode`,
  `permissions.blockReadsOutsideWorkingDirectories` (with which some shell
  commands that read outside the working directories prompt even in auto
  mode) or any `sandbox` setting; agent-harness tracks no
  `.claude/settings.json`; and this machine has neither a managed settings
  directory nor a `com.anthropic.claudecode` managed preference (checked
  on 2026-12-01).
- The owner chose to change the scanner's EMAIL detector rather than
  rewrite lane 171211-1's history or leave that lane stopped (owner,
  2026-11-30: 「1」); to judge an EMAIL match by IANA's list of top-level
  domains, kept as a copy that is not refreshed, on the ground that the
  real addresses that reach these repositories are Japanese people's
  (owner, 2026-11-30: 「流石に日本人以外いないからなぁ」, then 「1」); and
  to have admission refuse a Spec its leak scan fails (owner, 2026-11-30:
  「1入れる」; 2026-12-01: 「adoptの時のはこのspecに入れていいだろうが」).

## Scope

- `harness/leak-check/leak_scan.py`'s `EMAIL` pattern takes the last
  label of the domain whole: letters, digits and hyphens, starting and
  ending with a letter or digit, in place of today's `[A-Za-z]{2,}`, which
  stops at the first character that is not a letter. The rest of the
  pattern (the local part and the labels before the last dot) is
  unchanged.
- `leak_scan.py` treats an EMAIL match as an address only when at least
  one label of its domain after the first, compared without regard to
  case, either is a top-level domain in the IANA list named in
  Preconditions (`XN--` entries included) or begins with such a top-level
  domain followed by a hyphen or a digit (`com-` or `com2024` and more,
  where today's pattern stops; an `XN--` entry followed by a hyphen or a
  digit counts the same way). A match that is an address is then judged
  exactly as today, by `_email_excluded` and `_email_is_ssh_remote`, both
  unchanged, given the match today's pattern makes from the same starting
  point (an address always has one, since every top-level domain begins
  with at least two letters), so that every match they exclude today they
  still exclude, and nothing else: an `EMAIL_OK` address, or a real
  address with `.invalid` appended, followed by a hyphen or a digit and
  more text is still excluded, and an SSH host alias (`git@` and a host
  such as a `github.com` with a hyphen and a word appended, then a colon)
  is still reported, as today. A match that is not an address is not
  reported, and never reaches `_email_excluded`. Each case below was
  checked on 2026-12-01 against the pattern widened as above (owner,
  2026-12-01: 「OK」 to the hyphen clause, and 「直して」 to extending it to a
  digit):
  - not reported, where today it is: the Homebrew formula file name the
    publication scan of lane 171211-1 reported (a local part, an at sign,
    then `3.14.rb`), a Retina image name ending in `@2x.png`, the same
    names with a hyphenated suffix such as `-old`, and a name ending in
    `.config.js` after a first label (`config` and `js` are not top-level
    domains, and `config` is not one followed by a hyphen or a digit);
  - still reported: an address at a domain such as `163.com`; an address
    under a punycode top-level domain such as `.xn--p1ai` (matched today
    only up to `.xn`), also with a hyphenated suffix such as `-old` after
    it; an address followed by a file extension, such as a `gmail.com`
    address with `.bak` after it, with a hyphen and a date after it (a
    label `com-` and the date), or with digits directly after it (a label
    `com2024`); an address whose match stops before a native-script label,
    judged by its ASCII labels (one ending in `.co` before a final kana
    label); and a name whose labels after the first include an extension
    that is also a top-level domain (`py`, `md`, `sh`, `rs`, `pl`, `zip`,
    `mov`, `app`, `dev`, among others);
  - not reported, as today but now by the rule above rather than by
    `_email_excluded` or by the pattern: a match whose labels after the
    first are only reserved top-level domains (`invalid`, `test`,
    `example`, `localhost`), and a domain of digits only, which the
    widened pattern now matches and today's does not;
  - still excluded by `_email_excluded`, as today: an address at an
    `EMAIL_OK` domain, a noreply address, and a real address with
    `.invalid` appended (its `com` label makes it an address, and
    `_email_excluded`'s reserved-TLD clause then excludes it, which is why
    that clause stays);
  - not matched, today or after this work: an address whose only label
    after the last dot is native-script.
- The list is held inside `leak_scan.py` itself, as a constant with a
  comment naming its source URL, its version line and its fetch date, so
  that the file stays free of any other file of `harness/leak-check/`
  (MSprimary copies only `leak_scan.sh`, `leak_scan.py` and
  `relativize.py`). The comment above `EMAIL_OK` adds the new rule beside
  the existing exclusions.
- `harness/leak-check/leak_scan.sh`'s header line for `[EMAIL]` (line 19)
  adds, beside the exclusions it already names, that a match is not
  reported unless a label of its domain after the first is a delegated
  top-level domain or begins with one followed by a hyphen or a digit. Its
  `doctor` identity check of `git config user.email` is unchanged. That
  header line and the comments in `leak_scan.py` are the only descriptions
  of the EMAIL exclusions: no tracked `.md` file outside
  `docs/decisions/`, `docs/specs/` and `_dev/` describes them
  (`harness/leak-check/README.md` and `reference/*.md` included; checked
  on 2026-11-30).
- `scripts/todo_v3.py` `admit`, on every admission and readmission in a
  repository whose `.agent-harness.json` names a `service` other than
  `local`, scans with the scanner `scripts/repo_policy.py` `scan_text`
  runs the Spec text it commits (for a new row the text `render_spec`
  prepares, and for a readmission that text with its readmission note, as
  `add_note` writes it) together with the free text of its own that it
  commits beside the Spec: the reason (`why`), which goes into the commit
  message, the readmission note and the decision unit, and the `/adopt`
  arguments (`basis`), which go into the decision unit. The `after` rows
  it writes hold the Spec's Follow-ups items, already part of the Spec
  text. None of this depends on the row id or on anything `admit`
  allocates, so the scan runs before `admit` closes a lane, allocates an
  id or writes anything. When the scan does not pass, or cannot run (no
  installed scanner, or the scanner exits with any status other than zero,
  as `scan_text` treats both today), `admit` refuses: it admits nothing,
  writes and commits nothing, and its error says that the leak scan of the
  Spec or of the adoption's text failed, with the scanner's report left on
  the output. `scan_text`'s refusal message, which today names only a PR
  title and body, names what it scanned so that the message fits both
  callers. Text already admitted passes this scanner: on 2026-12-01 it
  passed every Spec under `docs/specs/` and every decision unit under
  `docs/decisions/units/`, which hold the `why` and `basis` of earlier
  admissions, on the main checkouts of agent-harness (180 Specs, 1130
  units), MSprimary (2 and 368) and TDF (15 and 330).
- `skills/adopt/SKILL.md` says that, in a repository whose
  `.agent-harness.json` names a `service` other than `local`, adopt admits
  nothing when the leak scan of the Spec or of the `/adopt` text fails,
  so that the Spec or that text is rewritten before `/adopt` is typed
  again.
- `harness/leak-check/reference/operating-notes.md` (line 28) and
  `harness/leak-check/reference/new-repository.md` (item 5), which say
  where the scanner runs today (by hand, and `repo_policy.publication_scan`
  before a push), also name the scan of a Spec at admission, in a hosted
  repository only. No other tracked `.md` file outside `docs/decisions/`,
  `docs/specs/` and `_dev/` describes admission's steps, `scan_text`'s
  refusal message or where the scanner runs: `harness/leak-check/README.md`
  says only how to call it, and the root `README.md` only links
  `new-repository.md` (checked on 2026-11-30 and 2026-12-01).

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Follow-ups

- Copy `leak_scan.sh`, `leak_scan.py` and `relativize.py` from
  agent-harness's main after this work lands into MSprimary's
  `scripts/leak-check/` again, naming the new origin commit in that
  directory's README, so that MSprimary's `tests/test_leak_check_copy.py`
  passes again: from this work's landing until the copy, that test fails
  in MSprimary wherever the agent-harness checkout holds this work
  (owner, 2026-11-30: 「はい」; 2026-12-01: 「3はfollowup」).

## Non-goals

- The copy of IANA's list is not refreshed, by this work or later, and
  nothing reports it as old; an address at a top-level domain delegated
  after version 2026112901 goes unreported (owner, 2026-11-30: 「1」 to
  leaving the copy as it is).
- No EMAIL hit is acknowledged by a record that lets it pass: no
  allow file, approval step or per-hit declaration is added (owner,
  2026-11-30: 「非常にめんどくさいなぁ」 to such a scheme).
- Lane 171211-1's history is not rewritten, and the lane is not resumed
  by this work. Its publication scan runs the main checkout's scanner
  (`harness/workers/scripts/_spec.py` `landing_input` loads the main
  checkout's `harness/farm/integrate.py`, whose `repo_policy` is that
  checkout's), so once the main checkout holds this work, that scan
  judges the lane by the new rule.
- No scan runs before a lane worker's commit, neither a git hook nor an
  instruction to the worker: agent-harness ships no git hook and checks
  what leaves in the push scripts (`docs/specs/git-hooks.md` item 1,
  adopted in d-ah-20261128-201833), and a hit that reaches a worker's
  commit is found by the publication scan, as today (owner, 2026-12-01:
  「precommitってあえて消さなかったっけ？」).
- A Spec admitted before this work lands, or while its repository's
  `.agent-harness.json` named `local` as its `service`, is not scanned
  until it is readmitted, and a hit that a later, stricter rule or a newly
  added denylist word finds in an admitted Spec that is not readmitted is
  not handled (owner, 2026-11-30: 「以前から？ないとしていいんじゃない？」).
- A local repository's admissions do not scan the Spec (owner,
  2026-11-30: 「外す」).
- The commit author email is not checked by anything new; `leak_scan.sh
  doctor`'s identity check stays as it is.

## Execution notes

Lane 160409-1, 2026-12-01.

- `leak_scan.py` holds IANA's list as `TLDS`, equal as a set to the 1435
  domains of the Preconditions file (sha256 matched). `EMAIL` is widened;
  today's pattern stays as `EMAIL_LETTERS`, whose matches `email_hits` walks,
  reading the `EMAIL` match from the same start to judge the address. Walking
  `EMAIL`'s matches instead would let a longer one swallow the local part of
  an address that follows it. The report prints the same match as before.
- The exclusions judge today's match, so a continuation that holds a further
  letters-only label (`.invalid2.more`) is reported, as today
  (f-ah-20261201-153420).
- `todo_v3.py` `scan_admission` scans the Spec text and `why`, plus `basis`
  for a new row (a readmission commits no `basis`), each as given and joined
  onto one line, since a decision unit holds the joined form. A new row's scan
  also takes each Follow-ups item joined onto one line, as its `after` row
  commits it (round 9: a denylist term wrapped in an item passed). A readmission
  that writes nothing is scanned too. A non-git rehearsal commits nothing and
  is not scanned. `scan_text` takes the name of what it scans.
- `investigate.py` `adopt` relayed the last 500 characters of a failed admit,
  which left out the scanner's hit lines (f-ah-20261201-153422); the
  reviewing round made it relay admit's whole output.
- Verified with disposable scripts, no kept test: 46 line cases on the base
  and new scanners, 400000 random lines against a separate statement of the
  address rule, and 50 admission checks in temporary github, bitbucket and
  local repositories.
- `skills/adopt/scripts/script_ownership.json` is refreshed for the new
  SKILL.md sentence, which `scan_admission` enforces.
- Common check: 33 of 34. `check_superseded_citations.py` fails here and on
  base dfbd27c55, on citations in `_worktree.py` and `check_repo_shape.py` of
  units that d-ah-20261201-140445 supersedes in part. Lane 132402-1 edits
  those files; this lane leaves them unchanged.
