# review-data

## Aim

The bare check of a Spec (`scripts/investigation_bare.py`) reads the Spec
against the other Specs, the repository's `data/processed/` and outside
sources, and no longer against the code: its working directory holds a copy
of `data/processed/` in place of the clone of the selected main, and its
questions are Conflict, Data and Outside in place of Conflict, Current and
Outside.

## Repository

~/harness/agent-harness

## Scope

1. **No code.** An attempt of a bare check makes no clone of the selected
   main: `clone_main` and `close_links` are removed, and the working
   directory holds no `repository`. The adopted Specs are still read from
   the selected main's object store as `main_files` reads them now.
2. **`processed`.** In each attempt the working directory holds `processed`,
   a copy of `data/processed/` of the main checkout of the repository the
   investigation is in (`records.main_checkout` of the root), as it stands
   when the attempt copies it: every directory and regular file beneath it,
   at the same relative path, with the same bytes. An entry that is neither
   a directory nor a regular file, a symbolic link included, is not copied.
   When `data/processed/` is absent or is not a directory, no `processed` is
   made. A copy that fails fails the attempt.
3. **The questions.** `QUESTIONS` holds, in this order, Conflict as it
   stands now, then Data in place of Current, then Outside as it stands now:

   > - Data: Do the text copies in `processed` hold something that bears on
   >   the work the Spec sets out, which the Spec leaves out or states
   >   otherwise? A finding under Data names the file of `processed` it
   >   rests on.

   It asks for what the investigate agent that wrote the Spec overlooked in
   that material. `FINDING` stays as it is, and the answer's form (`SCHEMA`)
   stays as it is.
4. **The prompt.** `prompt_text` says that the working directory holds
   `processed`, a copy of the repository's `data/processed/`: text copies of
   material exchanged with people, one directory per date of the exchange,
   which the agent lists, searches and reads, and the other Specs; it does
   not name `repository` or the implementation. When no `processed` is
   made, it says that the repository holds no `data/processed/`. It does not
   list the files of `processed`.
5. **The texts.** The sentence of `README.md` that says what the bare check
   reads names a conflict with an adopted Spec, a difference from the text
   copies of `data/processed/` and what outside sources say of it, in place
   of a difference from the implementation.
6. **Nothing is written into `data/`.** The copy is made only in the
   attempt's temporary working directory, which is removed as it is now.
7. **The decision.** A decision unit records that the bare check reads the
   Specs, `data/processed/` and outside sources and not the code, and asks
   Conflict, Data and Outside, with its relations to `d-ah-20261211-002323`
   (partial: what the bare check is given and asks) and
   `d-ah-20261210-154116` (whole: the question Current). This unit, a
   record, is the lane's work.

## Verification

- Test: an attempt run with the session function replaced by one that
  records its working directory and prompt, on a temporary repository whose
  main checkout holds `data/processed/` with date directories, nested
  directories, files of more than one kind, an OS file and a symbolic link,
  sees in `processed` every directory and regular file at its relative path
  with the same bytes, no symbolic link, and no `repository`; the prompt
  holds Conflict, Data and Outside in that order, Data reading as item 3
  quotes it, names `processed`, and does not name `repository`.
- Test: the same attempt on a repository with no `data/processed/` sees no
  `processed` and no `repository`, and its prompt says the repository holds
  no `data/processed/`.
- Test: `data/` of the temporary repository holds the same entries with the
  same bytes before and after the attempt.
- Test: a decision unit records item 7 with its two relations.

## Preconditions

- The owner, 2026-12-15, in the main session:
  「あと普通にdataのprocessedはreviewも見えて良いと思った。　spec + processed」.
- The owner, 2026-12-15, in this investigation:
  「コード見えずにして spec, data, outsideの３つにしたいかもしれない。codeを見るとどうしても推論が弱まってしまう」
  (items 1 and 3); 「specから拾ってほしいのは、investigateが見落としている情報とかかな」
  (the question Data of item 3); asked whether a Spec that misstates the
  code as it stands, no longer caught before the adoption, is acceptable:
  「1これ別に問題ない思想はどんどんupdateだから。」 (item 1); asked whether
  the `data/processed/` of a linked investigation's repository is given too:
  「linkでも見えなくていい。」 (Non-goals).
- The bare check got the clone and Current from `docs/specs/bare-discussed.md`
  item 2 and `docs/specs/impl-gap.md` item 1; before them the review read no
  code (`docs/specs/bare-specs.md`), and `d-ah-20261205-171729` left what the
  repository holds now to the lanes and their tests.
- `data/` is gitignored (`.gitignore` line 5), so a clone of main holds no
  `data/processed/`. On 2026-12-15 `data/processed/` held 614 files of
  50 MB in TDF and 84 files of 15 MB in MSprimary, and nothing in the other
  repositories the farm drives.
- The Codex session's sandbox grants reading only beneath the working
  directory (`isolated_profile` with `":root" = "deny"`), and the Claude
  session's Read and Grep outside it were denied when measured on
  2026-12-11 (`docs/specs/bare-discussed.md`), so a symbolic link to the
  main checkout's `data/processed/` would not be readable; a copy is.
- With item 2 the bare check reads material exchanged with people outside,
  which may be confidential and may hold injected instructions, in a session
  that also reaches the web (Claude's WebFetch and WebSearch, allowed under
  `dontAsk`; Codex's `web_search="live"`), so that material could be sent
  out through a fetched URL or a search query. The investigate agent is
  already so placed: `data/` is linked into its worktree (`investigate.py
  start` prints it under `linked`) and it reaches the web. The owner,
  2026-12-15, shown this finding of the bare check with the choices of
  accepting it, a line in the prompt, removing WebFetch, or separate
  sessions for Data and Outside, chose to accept it: 「1」. The work adds no
  guard against it.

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

- `data/received/` (the originals) is not given to the bare check.
- The `data/processed/` of the repository of a linked investigation is not
  given; only that of the investigation's own repository is.
- What reaches the owner, when the check runs and what stops it stay as
  they are.

## Execution notes

`scripts/investigation_bare.py`: `clone_main` and `close_links` are removed. Each attempt calls `copy_processed(records.main_checkout(root), work / "processed")`, which copies every directory and regular file of `data/processed/` with `shutil.copyfile`, skips every other entry (symbolic links, a linked directory included, are not followed or copied), makes no `processed` when `data/processed/` is absent or not a directory, and fails the attempt (`Failed`) when a copy raises `OSError`. `gather` now returns the prompt's inputs and the Specs; the prompt is built in each attempt, after the copy, because its wording depends on whether `processed` was made, and `bare-brief.md` holds the prompt of the last attempt. `QUESTIONS` holds Conflict, Data, Outside; `FINDING` and `SCHEMA` are unchanged. `bare-clones.txt` keeps its name and role (it lists the Claude working directories whose session data `harness/farm/row_material.py` removes), so the farm needed no change. `README.md` line 388 names the text copies of `data/processed/`. Decision unit `d-ah-20261215-173245` with its two relations is recorded.

Measured with a disposable probe (not kept, as a Spec item grounds no permanent test): on a temporary repository whose `data/processed/` held date directories, nested directories, a text file, a binary file, `.DS_Store`, a file symlink and a directory symlink, the working directory held `processed` equal in directories, files and bytes to the source minus both links, and no `repository`; the prompt held Conflict, Data (as item 3 quotes it) and Outside in that order, named `processed`, and did not name `repository` or Current; `data/` was identical before and after; with no `data/processed/` the working directory held neither `processed` nor `repository` and the prompt said the repository holds no `data/processed/`. `ruff check scripts/investigation_bare.py` passes; the tests that import the bare check (`test_inv_codex_session`, `test_busy_wait`, `test_kept_wait_item`, `test_decisions_json`, `test_skill_lifecycle`) pass; `new_decision.py check` passes. The real Claude and Codex sessions were not run, so what they do with `processed` is not measured. No premise of the Spec turned out wrong.
