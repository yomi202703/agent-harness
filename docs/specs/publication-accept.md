# Phase 0 confirmation of a repository whose history the remote already holds

## Scope

### The owner's words (verbatim)

- Told that TDF could keep landing by local merge and Bitbucket export while
  other repositories land by pull request: 「例外を加えるのはあんまり納得がいかないんだよなぁ。」
- Asked, for MSprimary, to choose between (1) erasing a real 申込番号 from its
  history by a rewrite and a force-push and (2) accepting it this time, since
  the repository is private to the team, the owner answered 「2」. The same
  message said the repository's `.leak-denylist` rule is correct and must
  stay, and that no exemption may be added to the denylist.

### Now

- Setup step 5 of `docs/specs/farm-any-repo.md` (its Non-goals) runs
  `python3 HOME/scripts/repo_policy.py --root PATH confirm-publication
  refs/heads/main` and then `install`. `install` refuses until
  `confirm-publication` has set the git config
  `agent-harness.publicationBase`, and `harness/farm/integrate.py`
  `publication_ready` refuses every lane PR until it is set.
- `scripts/repo_policy.py` `publication_scan` reads, before confirmation,
  every commit reachable from the named refs, with their blobs (deleted files
  included), messages and identities other than the pusher's own. After
  confirmation it subtracts what the configured remote's refs already hold,
  identities included (d-ah-20261108-052025). The owner's home path is a
  finding in both cases. `confirm-publication` runs the scan, then requires
  each named ref's tip to equal the tip the remote advertises, and only then
  sets `publicationBase`. It has no option that accepts a known finding.
  `begin-publication` declares the replacement of history the remote already
  holds.
- MSprimary (`~/Projects/MSprimary`, Bitbucket
  `concierge_tarou/lab_primarylife`) holds `.agent-harness.json` on its main.
  On 2026-11-13 `confirm-publication refs/heads/main` failed (scanner exit 1):
  17 hits of one word of its repo-scoped denylist, a real 申込番号, in
  July–August versions of seven files; one personal email address in commit
  messages; 22 binary data files listed as a warning only. The current tree
  passes `leak_scan.sh --tracked`. All of that history was already on
  Bitbucket.
- TDF (`~/Projects/TDF`) lands by local merge and sends Bitbucket a separate
  export history (`scripts/export_bitbucket.py`): main's tree without history
  and without the files in `scripts/export_exclude.txt`. TDF's own history
  holds old deliverable workbooks and denylisted words, which Bitbucket does
  not hold. Landing by pull request needs Bitbucket main to be TDF's own
  history.

- Asked how that acceptance is made, the owner chose a common rule over a
  one-time owner command that accepts the current findings: the scan before
  confirmation also leaves out history the configured remote already holds,
  as every push after confirmation does. Asked whether TDF's switch to its
  own history on Bitbucket belongs here, the owner left it out.

### Finished behaviour

1. `scripts/repo_policy.py` `publication_scan` leaves out what the
   configured remote's refs already hold whether or not Phase 0 is
   confirmed: it scans only the commits reachable from the named refs and
   from no ref of the configured remote (`--remotes=REMOTE`), with their
   blobs (files deleted in those commits included) and messages, and drops
   the identities the remote's refs already hold, as it does after
   confirmation now. The owner's home path stays a finding. So
   `confirm-publication`, `scan-publication` and the pre-push scan judge by
   one rule. A checkout with no ref of the configured remote has nothing
   to leave out, and its scan still reads everything reachable. This
   narrows d-ah-20261108-052025, whose choice kept the full scan before
   confirmation.
2. `confirm-publication REF...` otherwise works as now: each named ref's tip
   must equal the tip the remote advertises, the refs must include
   configured main, and only then is `agent-harness.publicationBase` set. No
   option accepts a known finding, and no denylist or allow list gains an
   entry. A finding in history the remote does not hold still fails it.
3. So MSprimary, whose main the remote already holds, passes
   `confirm-publication refs/heads/main` with its `.leak-denylist` unchanged:
   its findings are all in history Bitbucket already holds.
4. The module docstring of `scripts/repo_policy.py` and the docstring of
   `publication_scan` state the rule of item 1.

## Non-goals

- TDF's switch from the export to its own history on Bitbucket. That
  history is not on Bitbucket, so item 1 still scans it in full.
- Running `confirm-publication` and `install` in MSprimary. The main session
  does it by hand after this lands, as setup step 5 of
  `docs/specs/farm-any-repo.md`.
