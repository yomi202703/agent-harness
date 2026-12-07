# received-by-date

## Aim

A repository keeps what it exchanged with people and the text copies made of
it in the layout Scope item 1 draws, beside a gitignored `outputs/`, and the
main session keeps that layout as that item states. A new repository
set up by `scripts/setup_repo.py` passes the check of Scope item 4 with
`--data` as soon as setup ends; an existing one
passes once setup has been run on it again and what the check then names
has been put right. agent-harness, its main checkout being as Preconditions
state, passes it once this work lands.

## Scope

1. The repository shape in `harness/global/CLAUDE.md` draws, in place of its
   present `data/` lines:
   - `data/`: gitignored; holds `README.md`, `received/` and `processed/`
     only.
   - `data/README.md`: the line of item 3.
   - `data/received/` with `<YYYYMMDD>/` beneath it: one directory per day of
     an exchange with people, the day counted in the local time of the
     machine where the material is placed. A day's directory holds:
     - the files and folders handed to or from people that day outside an
       exchange a service holds, as they were handed over; a file made in
       the repository is kept as a byte-identical copy of what was handed
       over, and the made file stays where it was made;
     - the notes or transcript of a meeting or call held that day;
     - a copy of each exchange a service holds, such as a mail, a mail
       thread, a chat, a shared document edited in place or a file in a
       folder shared with people, whose latest writing or change by either
       side was that day, taken when it is placed and as it stands then, with every
       file attached to the exchange beside it, whatever day that file was
       attached. Placing such an exchange again after a later change adds a
       new copy under that later day and leaves the earlier one.

     An original whose day of exchange is not known goes under the day it
     is placed.
   - `data/processed/` with `<YYYYMMDD>/` beneath it: text copies of the
     originals in the `received/` directory of the same date; no original
     requires one, and names and layout inside a date directory are free.
   - `outputs/` at the root: the untracked results that the repository's
     code and agents make, other than what the main session places in
     `data/` and what another drawn entry holds; gitignored.

   The `data/raw/` line is removed. The tree also states that an OS file,
   `.DS_Store` or a name beginning `._`, may stand in `data/`, `received/`
   and `processed/` beside what they hold; that `data/`, text copies
   included, is the main checkout's own: only the main session writes
   files into it, and any other session or lane may read it, directly or
   through a worktree it is linked into, but writes no file into it, a
   repository a test makes for itself aside; and that the main session runs
   `~/harness/agent-harness/scripts/check_repo_shape.py --data --root`,
   naming the repository, right after writing into its `data/`; moves each
   entry the check names that it has itself just placed to where item 1
   draws it, and nothing else; runs the check again; and tells the owner of
   each entry that second run names, or that the check could not run or
   ended in an error.
   `harness/generated/AGENTS.md` is rendered from it.
2. `harness/global/gitignore.common` holds `/outputs/` beside `/data/`, and
   agent-harness's own `.gitignore` begins with the block so changed. The
   publication scan of `scripts/repo_policy.py`, the one guard that refuses
   a commit by this block, then refuses to publish a commit that adds a path
   under `outputs/`, in every repository, whether or not it already tracks
   files there; it does not refuse, by this block, a commit that
   changes or removes a file already tracked there.
3. `data/README.md` holds exactly this line and a newline:
   `Originals exchanged with people, received or sent, kept by the day of the exchange in received/YYYYMMDD/.`
4. `scripts/check_repo_shape.py --root` (and `--roots`) applies these rules,
   in addition to its other rules, to every repository:
   - `data/`, `data/README.md`, `data/received/`, `data/processed/` and
     `outputs/` are required entries, each of the kind item 1 draws (a
     directory, or a file for `data/README.md`), judged as the check judges
     every required entry now, which this work leaves unchanged: in a
     linked worktree an absent one passes when git
     ignores it, a directory being ignored when a path placed inside it
     would be, and a present one is judged as in a main checkout.
     `data/raw/` no longer is one.
   - In a main checkout, not in a linked worktree:
     - each entry in `data/` that item 1 does not draw there, other than an
       OS file, is reported;
     - a `data/README.md` whose bytes are other than item 3 states is
       reported;
     - each entry in `received/` or `processed/` whose name is neither an
       OS file's nor eight ASCII digits 0-9 is reported; what an entry so
       named holds is judged by no rule of this item other than the one on
       tracked files.
   - A tracked file under `data/` other than `data/README.md` is reported.

   An OS file is as item 1 states. Apart from the passing of an absent entry
   above, no rule of this item turns on whether git ignores `data/` or
   `outputs/`. The check's rule that a repository's
   `.gitignore` begins with item 2's block is not a rule of this item and
   stays as it is.

   With `--data`, the check applies the rules of this item and no other, and
   prints and exits as it does without the option.

   The `--client` flag is removed with the rule it applied: with the flag,
   the check reported a repository holding neither `data/` nor `_data/`, a
   `data/` or `_data/` git did not ignore, and a tracked file under either
   other than its `README.md`. The rules of this item apply without a flag,
   `_data/` stands in for nothing, `--client` is refused as an unknown
   argument from whatever caller, and no code in agent-harness runs the
   check with it. The module docstring's account of the client rule is
   replaced by an account of this item's rules.
5. `scripts/setup_repo.py` creates the entries item 4 requires and no longer
   creates `data/raw/`. Its rule that it writes no file under `data/` is
   removed: it writes `data/README.md` with item 3's line when the file is
   absent, never rewrites an existing one, and writes no other file there.
   An existing `data/raw/` is left as it is. Setup ends, as now, by running
   the full check, item 4's rules included, printing what it reports and
   exiting 1 when it reports anything.
6. `README.md`'s example of a path under a wholly ignored `data/` names
   `data/received/` in place of `data/raw/`.

## Verification

- Test: Run from the lane's worktree with the real scripts on a temporary
  local git repository made by `scripts/setup_repo.py --root PATH --hosting
  local`, with the home directory set to a temporary one, under which setup
  then writes its farm registration, and writing
  nothing outside temporary directories (this is the temporary run the items
  below refer to): the new repository holds every entry Scope item 4
  requires, `data/README.md` holding item 3's line, no `data/raw/`, and a
  `.gitignore` beginning with item 2's block; `scripts/check_repo_shape.py
  --root PATH` on it, with and without `--data`, prints `REPO-SHAPE-OK 1`
  and exits 0.
- Test: In the temporary run, in the repository's main checkout, the check,
  with and without `--data`, exits 1 and names the entry for each of these,
  made one at a time: a missing `data/`, `data/README.md`,
  `data/received/`, `data/processed/` or `outputs/`; a `data`, a
  `data/received`, a `data/processed` or an `outputs` that is a file, and a `data/README.md`
  that is a directory; a `data/raw/`; another file or directory in
  `data/`; a `data/README.md` with other text, and one holding item 3's
  line with no newline after it; in `received/` or `processed/`, a file and
  a directory, each named other than eight ASCII digits; a tracked file under `data/`
  other than `data/README.md`.
- Test: In the temporary run, in the repository's main checkout, the check,
  with and without `--data`, passes with each of these placed: `.DS_Store` and a `._`-prefixed file in
  `data/`, in `received/` and in `processed/`; files and nested directories
  of any name inside a directory named eight ASCII digits in `received/`
  and in `processed/`; any entry inside `outputs/`; a tracked
  `data/README.md` holding item 3's line.
- Test: In the temporary run, in the repository's main checkout, with a
  `.gitignore` that does not begin with item 2's block and does not ignore
  `outputs/`, the check with `--data` passes and the check without it exits
  1 naming the `.gitignore`.
- Test: In the temporary run, with `data/` laid out as Scope item 1 draws and
  a required entry outside `data/` and `outputs/` removed, the check with
  `--data` passes and the check without it exits 1 naming that entry.
- Test: In the temporary run, a linked worktree of the repository made with
  `git worktree add` that holds neither `data/` nor `outputs/` passes the
  check with `--data`.
- Test: In the temporary run, a linked worktree of the repository made with
  `git worktree add`, whose own `data/` is laid out as Scope item 1 draws and
  also holds an entry outside that layout, passes the check with
  `--data`; in such a worktree, the check with `--data` still names a
  `data/received` that is a file and a tracked file under `data/` other
  than `data/README.md`.
- Test: In the temporary run, `scripts/setup_repo.py --hosting local` run
  again on the repository with a `data/README.md` of other text and a
  `data/raw/` holding a file leaves both as they were, names both and exits
  1.
- Test: In the temporary run with a second such repository, the check, with
  and without `--data`, given `--roots` naming both, one of them holding an entry the layout does not
  allow in `data/`, exits 1 and names that entry, and passes once the entry
  is removed.
- Test: In the temporary run, the check given `--root` naming the
  repository and `--client` is refused as an unknown argument.
- Test: Run from the lane's worktree with the real `scripts/repo_policy.py
  scan-publication`, writing nothing outside temporary directories, on a
  temporary git repository whose committed settings name a hosted service
  and a remote, that remote being a temporary bare repository whose refs,
  fetched into the repository, hold a commit that tracks a file under
  `outputs/`: run on a commit that adds another file under `outputs/`, the
  scan refuses it, naming the path; run on a commit that changes the
  tracked file and on one that removes it, each made on the fetched commit,
  it refuses neither for that path.
- Test: Run in the lane's own worktree of agent-harness, holding the
  `data/` the farm links into it from the main checkout Preconditions
  describe: the lane's `scripts/check_repo_shape.py --root` naming that
  worktree, with and without `--data`, prints `REPO-SHAPE-OK 1` and exits
  0.
- Test: Read in the lane's worktree: the shape tree of
  `harness/global/CLAUDE.md` draws the entries of Scope item 1 and no
  `data/raw/`, and states the rules item 1 names; `harness/generated/AGENTS.md`
  is the rendering of it as it now stands; agent-harness's `.gitignore`
  begins with item 2's block; `README.md`'s example of a path under a
  wholly ignored `data/` names `data/received/`, and `README.md` names no
  `data/raw/`; the module
  docstring of `scripts/check_repo_shape.py` states item 4's rules and
  describes no `--client` flag, client rule or `_data/`; no code in
  agent-harness runs `scripts/check_repo_shape.py` with `--client`.

## Preconditions

- The owner has laid out agent-harness's main checkout by hand: its `data/`
  holds `README.md` holding what Scope item 3 states, an empty `received/`
  and
  an empty `processed/` and nothing else, its `data/raw/` was deleted, git
  tracks nothing under `data/` or `outputs/`, and an empty `outputs/` is
  present.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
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

## Non-goals

- The lane edits files in agent-harness only and runs `setup_repo.py` on no
  repository other than the temporary ones its tests make; it lays out no
  repository's existing `data/`.
- The lane writes into no `data/` other than those of its tests' temporary
  repositories.
- The rules of Scope item 4 report no entry at a repository's root other
  than `data/` and `outputs/`, and nothing inside `outputs/`; they judge
  neither whether eight digits form a date nor the kind of an entry in
  `received/` or `processed/`.
- It removes no kept test and changes no entry of `tests/EVIDENCE.jsonl`
  or `tests/DELETED.jsonl`.
- It sets no rule for two files of one name exchanged on one day.
- It moves no file a repository already tracks under `outputs/`.
- It handles no repository whose `.gitignore` lets git see a path under
  `data/`.
- It changes nothing in `skills/explainer/` while that skill remains.
- It settles nothing for one exchange that concerns several repositories.
- It keeps no copy in step with the shared document, mail thread or chat it
  was taken from.
- It changes no code that writes what it makes outside `outputs/` to write
  it there.
- It links no `outputs/` into a worktree and gathers no worktree's
  `outputs/` into the main checkout; the default list of linked names, the
  linking code and the writer protocol are unchanged.
- It draws no place for an input that was not exchanged with people.
- It keeps no two main sessions placing material in one `data/` at the same
  time from naming each other's entries.
- It adds no guard against changing or deleting what `data/` holds.
- It adds the check to no `.agent-harness-check`, adds nothing that
  watches `data/`, and adds no run of the check other than the main
  session's after placing material and setup's own.

## Follow-ups

- t-ah-7de7c7676167b7182348610a7fa1acf1: After received-by-date lands, the next time the main session places material in some repository's data/, see whether each original went into the received/ date directory of its day of exchange, as the shape tree states, and each text copy into the processed/ date directory of the same date; if not, file that as a failure.
- t-ah-8ccd26115d0985329924ad1929c17437: After received-by-date lands, run ~/harness/agent-harness/scripts/check_repo_shape.py --data --root on agent-harness's main checkout and see that it prints REPO-SHAPE-OK 1 and exits 0; if it does not, file that as a failure.
- t-ah-94e91dce82eb73ab8207696fa0c4fba9: After received-by-date lands, the next time material is placed in the data/ of a repository whose ~/harness/agent-harness/scripts/check_repo_shape.py --data --root run passed before the placement, see whether the main session then did what the shape tree states it does after writing into data/; if it did not, file that as a failure.
