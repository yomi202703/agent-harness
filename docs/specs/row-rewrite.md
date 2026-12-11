# row-rewrite

## Aim

An investigation's agent does now what can be done now, as the main session
would, and is given no way to set work aside as a follow-up row. Work that is
its own matter is started in parallel with `/inv split NEW`, and what waits on
an event or cannot be done from the investigation goes to the main session,
which judges it. An idea row's text can be rewritten, so a row whose premise
changed says what holds now.

The owner, 2026-12-11 and 2026-12-12: 「followupという選択肢を与える、こと自体が
間違いなのかもしれないね。この機能って、investigateがmainと同じ機能を持っていない
からこそ作ったものだが今は持っている。てことはmainでしかできなかったことをやって
いいはずなんだよ。 デプロイとかね。」, 「ちゃんとできることはできるだけやるべきだと
思うんだよね。　もちろんagentharnessのようにmain前提のideaはあれだが。」 and, on
row text, 「書いたものを変えることができない。途中で意思決定が変わることは頻繁に
ある」. Read on 2026-12-11: of the 98 follow-up rows agent-harness recorded from
2026-12-03 on, 25 were taken back during the discussion that made them, 15 are
idea rows no investigation or lane has taken, and the 49 merged into other rows
went to 10 rows, of which 3 are done; of TDF's 31, 19 are idea rows nothing
has taken.

## Scope

1. The investigate agent records no follow-up row. `follow-up` leaves
   `scripts/investigate.py` and `scripts/inv`, `## Follow-ups` leaves the
   Spec template `scripts/investigation-spec.md`, and the code that writes,
   checks or moves an investigation's follow-up rows goes with it
   (`hand_written_follow_ups` and `remove_item` in
   `scripts/investigation_states.py`). `README.md` no longer says the agent
   runs `follow-up`. Rows already recorded by `follow-up` stay as they are,
   and so does what handles them: `write_item` in
   `scripts/investigation_states.py` and `step_follow_ups` in
   `scripts/investigation_merge.py`, which on a merge
   of investigations moves such rows to the kept one and adds to each where
   what it leans on is read.
   `## Follow-ups` becomes a heading a Spec may leave out, as `## Narrow
   path` is (`SPEC_HEADINGS` and `spec_form_breaks` in `scripts/todo_v3.py`).
   Admission keeps making an idea row of each `## Follow-ups` item that
   does not begin with the id of a row `follow-up` recorded, which it reads
   through `recorded_follow_ups`, kept for it.
2. The role in the start brief (`ROLE` in `scripts/investigate.py`) says,
   in place of the line on `follow-up`: what can be done now the agent does
   now, an act that cannot be undone on the owner's word, while a change to
   a repository's code still goes through a lane; work that is its
   own matter is started with the owner's `/inv split NEW`; what waits on an
   event or cannot be done from the investigation, the agent sends to the
   main session, which judges it.
3. `send --to main` of `scripts/investigate.py` needs no `/inv send main`
   from the owner.
4. An investigate agent on Claude is held to the limits a Claude main
   session is held to and to no other. `harness/hooks/spec_guard.py` no longer refuses its
   writes outside `_dev/explore/NAME/` of the main checkout. It refuses the
   agent's write to `docs/specs/` of the main checkout the agent works in,
   whichever repository that is; for a repository other than agent-harness
   this refusal is new, as `outside_own` alone refuses it today. The limit
   on the size of its draft Spec stays. On Claude, the agent runs in the
   permission mode a Claude main session runs in (`start_of` in
   `harness/supervisor/roles.py`), `auto`, in place of `--permission-mode
   bypassPermissions` (`claude_worker_args` in
   `harness/workers/scripts/providers.py`). Using the main
   checkout's credentials for a deploy, a change to a production system or
   another act that cannot be undone is then the agent's, on the owner's
   word, as it is the main session's, under the same checks. This
   supersedes
   d-ah-20261201-141153, made when an investigation ran in a worktree of its
   own and was treated as a lane, the part of d-ah-20261203-224947 that
   spec_guard refuses the agent's writes elsewhere in the main checkout,
   and the rule of keep-investigate item 14 that the agent changes nothing
   in the main checkout outside `_dev/explore/NAME/`.
5. An idea row's text is rewritten by one run of `scripts/todo_v3.py`, given
   the row and the new text. The row keeps its id; the earlier text stays in
   the row's earlier state record. This supersedes the part of
   d-ah-20261205-002521 that no text an idea row holds is rewritten, and the
   row "what is next" of `harness/global/CLAUDE.md` says so. When the row is
   the idea row of an investigation that has not ended, its agent is told
   the whole new text, where today it is told only the paragraphs added
   (`gain_between` in `scripts/investigation_states.py`).

## Verification

- Test: `scripts/inv NAME follow-up --text TEXT` on an investigation that is
  discussing stops with an error naming no such mode and records no row;
  a Spec made from `scripts/investigation-spec.md` has no `## Follow-ups`,
  and `/inv adopt` of it is not held for a missing heading; admitting a
  Spec whose `## Follow-ups` holds items that name no recorded row still
  records one idea row for each.
- Test: the start brief `brief_text` writes holds the role of Scope 2 and
  no line naming `follow-up`.
- Test: on an investigation whose status names a main session, `scripts/inv
  NAME send --to main --text TEXT` with no `/inv send main` typed hands a
  `notice` to the Supervisor holding TEXT.
- Test: in an investigate agent's session, `harness/hooks/spec_guard.py`
  lets a write to a path of the main checkout outside `_dev/explore/NAME/`
  through, and still refuses a write under `docs/specs/` of that checkout,
  both when it is agent-harness and when it is another repository, and a
  draft Spec over its size limit.
- Test: the start `roles.py` gives a Claude investigate agent carries
  `auto`, the permission mode it gives a Claude main session, and no
  `bypassPermissions`.
- Test: rewriting an idea row through `todo_v3.py` leaves its id, prints the
  new text from `todo_v3.py ideas --row ID`, and leaves the earlier state
  record of the row byte for byte as it was; a row that is not an idea row
  is refused with its status named.
- Test: a property over many reproducibly generated pairs of an idea row's
  text and a new text: after the rewrite, the row's current text is the new
  text, and the state records written before it are unchanged.
- Test: rewriting the idea row of an investigation that is discussing gives
  its agent a message that holds the whole new text.
- Test: `python3 scripts/new_decision.py show` of d-ah-20261201-141153,
  d-ah-20261203-224947 and d-ah-20261205-002521 each print a newer unit
  that supersedes it,
  and `harness/global/CLAUDE.md` no longer says that idea row text is never
  rewritten.

## Preconditions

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

- The permission settings of an investigate agent on Codex: it keeps the
  bypass flag. Without it Codex's default sandbox keeps `.git` read-only
  and the network off, so the agent's own `spin-off` fails, and every
  hosted Codex agent runs with approval `never` (agent-host item 6).

- Rewriting the follow-up rows already recorded, or the row that keeps an
  investigate agent from a deploy (t-ah-863af8b919ecd600a646cff00876be42 and
  the rows merged into it): the main session handles them with the commands
  this work leaves.

## Follow-ups

## Execution notes

- Scope 4 is applied to Claude only, as its subject is an investigate agent on
  Claude. `spec_guard.py` run with `--codex` still refuses a Codex investigate
  agent's writes in the main checkout outside `_dev/explore/NAME/`, while the
  role of Scope 2 reaches both runtimes. Whether Codex is to lose that refusal
  too is not settled by this Spec.
- The rewrite is `todo_v3.py rewrite --row ID --summary TEXT`. It dates the row
  the day of the rewrite and marks its state record with the note `Rewritten`,
  by which the investigation's agent is sent the whole text, also when the
  rewrite only appended.
- `/inv send main` is still taken; its answer now says it asks for a message
  rather than allows one.
- The superseding units are d-ah-20261212-013312 (d-ah-20261201-141153 whole,
  d-ah-20261203-224947 partial) and d-ah-20261212-013315
  (d-ah-20261205-002521 partial).
- Not measured: no investigate agent was started for real, so what `auto` mode
  stops of such an agent's commands has not been observed. `claude --help` lists
  `auto` among the choices of `--permission-mode`.
