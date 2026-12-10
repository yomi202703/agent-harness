# bare-discussed

## Aim

On the owner's `/inv discussed`, the Spec of an investigation is checked by
a fresh agent that has not seen the discussion, in place of the
investigate agent's own check. That fresh agent is called the bare check
here. It runs only when the owner asks for it. Its findings go to the owner
through the investigate agent. Nothing it finds holds back the adoption, and
nothing it finds is fixed without the owner's word.

It is reached when no `/inv discussed` typed after this work lands prints
the check to the investigate agent, and each one that is not refused ends
with the bare check's findings shown to the owner.

## Scope

1. **`/inv discussed` starts the bare check.** The Supervisor starts one
   bare check of the investigation's Spec as it stands, and
   `/inv discussed` returns at once, telling the agent the check has
   started. `check_text` is no longer printed to the agent. A
   `/inv discussed` typed while a bare check of the same investigation runs
   is refused with that reason. No bare check starts in any other way.
2. **What the bare check is given.** Its prompt holds the questions
   Conflict, Current and Outside, and the sentence that nothing else is a
   finding, as `check_text` holds them now, and the whole Spec, every line
   numbered. It holds nothing of the discussion: none of the owner's words
   given outside the Spec, no report of the agent, and no earlier finding.
   Its working directory holds a clone of the selected main, so the code
   can be read for Current, and the adopted Specs, the drafts and the linked
   Specs as `docs/specs/bare-specs.md` and `docs/specs/precondition-gate.md`
   item 6 gave them to the review. It can read, list and search these and
   use the web, and it writes nothing.
3. **How it runs.** One turn in a fresh session on the provider, model and
   effort of the role `bare` in `harness/config/models.toml`, which is a
   role again. It is isolated as the review's session was, and its answer
   has the review's form: a list of findings, each a sentence and a line,
   and a list of the lines of the Spec about an outside tool, each with
   the page it was checked against. A session that does not complete, or
   whose answer is not in that form, is a failed attempt; as before, a
   check makes up to three attempts of up to 1,800 seconds each, and fails
   when all three fail. A failed check starts again only on the owner's
   next `/inv discussed`.
4. **The findings reach the owner** as they did before
   `docs/specs/review-rethink.md`: a kept message that begins with
   `[review] `, as `review_message` of `scripts/investigation_states.py`
   wrote it then for a review that found something, found nothing or
   failed, the last naming its reasons; one that found something lists
   each finding's sentence. The agent shows the findings to the owner and changes
   the Spec only on the owner's word. `skills/inv/SKILL.md` names
   `[review] ` with the other prefixes.
5. **The adoption is not held back.** `/inv adopt` starts the adoption
   whether or not a bare check was run, what it found, and whether one is
   running. A bare check still running when the adoption starts is
   stopped, and its answer is not delivered.
6. **A changed Spec stops the check.** Once the Spec differs from the text
   the running bare check was given, the check is stopped and its answer
   is not delivered; a kept message that begins with `[review] ` tells the
   agent that it was stopped because the Spec changed, and that the
   owner's `/inv discussed` starts it again on the Spec as it then stands.
7. **The texts** given to the agent and the owner say that
   `/inv discussed` starts a bare check whose findings come back as a
   `[review] ` message: `WHAT` and the docstrings of
   `scripts/investigation_tools.py`, the role in `scripts/investigate.py`,
   `skills/investigate/SKILL.md` and `README.md`.
8. **The decision.** A decision unit records that the check on
   `/inv discussed` is made by a bare agent, with its relations to the
   decisions of `docs/specs/review-rethink.md` items 2 and 5 (in part: the
   role `bare` and the `[review] ` messages) and `docs/specs/impl-gap.md`
   item 4. This unit, a record, is the lane's work.

## Verification

- Test: `/inv discussed` starts one bare check, returns before it ends,
  and prints no `check_text`; a second `/inv discussed` while it runs is
  refused.
- Test: the bare check's prompt holds the three questions and every line
  of the Spec numbered, and none of the owner's words given outside the
  Spec, the agent's report or an earlier finding; its working directory
  holds the clone of the selected main and the Spec directories.
- Test: an answer with findings, one with none, a session that fails and
  one whose answer is not in the form each reach the agent as one kept
  message beginning with `[review] `, the findings or the reasons listed
  in it.
- Test: `/inv adopt` starts the adoption with no bare check run, after one
  that found something, and while one runs, which is stopped and delivers
  nothing.
- Test: a change to the Spec while a bare check runs stops it, delivers no
  findings, and the agent gets the `[review] ` message of item 6.

## Preconditions

- The owner, 2026-12-10, in the main session:
  「もしかしてさ、invdiscussedはやっぱbareの方が良いかな？」; to the main
  session's outline (a fresh agent, only on `/inv discussed`, given the
  whole Spec and the repository and not the discussion, the questions of
  today, findings shown to the owner, nothing fixed without the owner's
  word): 「0件条件を廃止し、それ以外を採用するという意味です間違えた」 (item 5:
  no condition that the bare check find nothing); and
  「いや。毎回指摘が出てたのは,正直悪いことではなかったんだよね。本当の穴も見つけていたし.ていうかやっぱagent自身のreviewは弱すぎるわ」
  (the aim: the agent's own check is replaced).
- The owner, 2026-12-10, in this investigation, asked which model runs
  the check: 「基本的に以前のbareと同じ」 (item 3); asked how the findings
  reach the owner: 「reviewで伝える。ってのが以前の最新のものだった気がするけど」
  (item 4); asked whether the agent's own check stays beside it: 「a」, it
  does not (item 1); asked whether `/inv discussed` returns at once and a
  second one is refused while the check runs: 「a」 (item 1); asked what a
  `/inv adopt` does to a running check:
  「a, あと途中でspecが更新されてもbareが止まるようにしたい。」 (items 5
  and 6); after the agent's check told of the relation to review-rethink
  item 5: 「ok」, then 「a」, to naming it and to leaving out the kept tests
  and the clone's removal, which the worker finds (item 8).
- `docs/specs/review-rethink.md` removed the review for its cost, when it ran
  after every round the agent asked nothing in, and held the adoption back
  until a review found nothing. Here it runs only on the owner's word and
  holds nothing back.
- The review's session got the Spec under review whole in its prompt, its
  lines numbered; it searched the other Specs with Grep. The adopted Specs
  under `docs/specs/` are 219 files of 3.5 MB, which no session reads whole.
- The review read no code (`docs/specs/bare-specs.md`); the question Current
  (`docs/specs/impl-gap.md`) needs it.
- Claude Code 2.1.341 holds the flags the review's session ran with
  (`--safe-mode`, `--setting-sources`, `--strict-mcp-config`,
  `--disable-slash-commands`, `--json-schema`, `--permission-mode dontAsk`).
  The tool-approval work leaves such confined checks out of its scope.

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

- The bare check holds nothing back and starts nothing by itself.
- No agent judges whether a finding overturns a premise or may be left.

## Follow-ups

## Execution notes

- The check is `scripts/investigation_bare.py`. The Supervisor starts
  `investigate.py bare` as a process of its own, which holds a lock while it
  lives; the investigation's watcher reports one that died without a result.
- A result still unsent when the Spec changes after the check ended is sent
  with a line saying that it read an earlier version.
- The running Supervisor answers `/inv` with the modules it has imported, and
  nothing restarts it. After the landing, the new `/inv discussed` is in force
  once the Supervisor is stopped and started again.
- Measured 2026-12-11 with Claude Code 2.1.341: a session with the check's
  flags was offered Read, Grep, Glob, WebFetch and WebSearch, and its Read and
  Grep outside the working directory were denied. One whole check on
  `claude-opus-5-5` at `high`, of a short Spec naming a command that main does
  not have, over a clone of main: it ended after 50 seconds with two findings,
  both about that command, and its scratch directory was removed. The calls to
  the Supervisor were stubbed in that run.
