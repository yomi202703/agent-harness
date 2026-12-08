# inv-toolkit

## Aim

The investigate agent is given only its short role. Each further way of
working that is worth having now and then, but too long to give every agent
every time, is a tool of one skill, `inv`. The owner picks a tool in the
agent's tab while discussing by typing `/inv TOOL` there (`$inv TOOL` in
Codex). A tool costs the agent no context until the owner types it, only the
tool typed enters the agent's context, and the agent does not pick one by
itself, which the skill and the role state and no code checks. A review of the Spec starts only on the owner's word typed this way:
by default the agent does not run `discussed` by itself, and once the owner
has typed `/inv auto` the agent runs `discussed` by itself again after each
review's findings are dealt with, until the Spec is adopted or the owner
types `/inv manual`. The owner's word is waited for also where `discussed`
would start the adoption with no review, for a Spec the last completed
review found nothing in: the adoption without asking the owner of
docs/specs/auto-adopt.md holds while reviews are automatic, and otherwise
waits for the owner's `/inv discussed`. The tools of this work are `auto`,
`manual`, `discussed`, `split`, `merge`, `send` and `narrow`; with `narrow`
the `## Narrow path` section of docs/specs/narrow-path.md stops being part
of every Spec and is written only in the Spec of an investigation whose
owner has typed `/inv narrow`.

No hook takes part, no conversation record is read, Claude and Codex take
one path, and the Supervisor carries it: it tells which session asks,
answers only an investigate agent's, records what the tool allows, and does
the delivering and the merging.

In use this shows as an investigate agent that, asked nothing by the owner,
never starts a review, and as a `/inv` in its tab that lists the tools and
does what the one typed says.

What stands today:

- The agent's role is `ROLE` of `scripts/investigate.py`. Its last sentence
  has the agent run `discussed` by itself "when, rereading the whole Spec,
  you find nothing left to raise and no question to the owner is open".
  `skills/investigate/SKILL.md` lets a main session run `discussing` or
  `discussed` on the owner's word.
- Texts of `scripts/investigation_states.py` that tell the agent to run
  `discussed`: `review_message` (a failed review, and each case of a review
  that found nothing but did not start the adoption), the notes `state`
  prints when `discussed` does not start a review or the adoption, the
  message of an investigation recorded in `fixing`, and the refused-adoption
  message. The `[row]`, `[link]` and landing messages do not name it.
- `STATE_MEANINGS` of `scripts/investigation_states.py`, which the state
  command prints and `README.md` holds word for word, has `discussing` end
  when "`discussed` is run", the agent and the owner acting.
- `_dev/explore/narrow-path/bare-history.json` holds 10 completed reviews of
  one investigation, with 19, 16, 15, 14, 13, 10, 3, 4, 3 and 5 findings.
- `investigate.py bare` run by hand starts a review with no `discussed`; its
  end leaves the investigation in `discussing`.
- PR #864 removed from the role the lookup and recording of decision units,
  working out `## Verification` with the owner, saving the owner's
  references in `references/`, the states section, the linked-inputs rules
  and `SPEC_RULES`.
- The agent runs `claude` or `codex`. Claude Code loads skills from
  `~/.claude/skills`, Codex from `~/.agents/skills`; `registry.toml`
  installs each declared skill of `skills/` into both.
- Claude Code: a skill with `disable-model-invocation: true` has neither its
  name nor its description in the model's context, and the model does not
  run it on its own; the owner runs it by typing `/NAME` at the start of a
  message, and a message holding `/NAME` as a separate word elsewhere lets
  the model run it for that message. Its
  body then enters the conversation and stays there, and after a compaction
  the latest invocation is attached again (code.claude.com/docs/en/skills).
- Codex: a skill whose `agents/openai.yaml` sets
  `policy.allow_implicit_invocation: false` runs only when mentioned as
  `$NAME` (learn.chatgpt.com/docs/build-skills). Measured on 0.174.0: such a
  skill is not among the skills the model is told of, and is without that
  file. Codex's skills docs say to restart Codex when a newly installed
  skill does not appear; Claude Code picks one up live, with
  `/reload-skills` as the fallback.
- docs/specs/agent-supervisor2.md item 9: no transcript or other
  conversation record file is opened, and no prompt or reply text is read,
  by the Supervisor, a wake part or any hook, for any check (owner:
  「会話の記録ファイルを開く案には反対。」). docs/specs/discard-words.md: no
  tool reads a session transcript to establish that a slash command's
  arguments came from the owner; that only the owner starts something is
  stated by the skills, not checked by code.
- Claude Code: an invoked skill's body stays in the conversation; a
  compaction attaches skills again only within a budget, the first 5,000
  tokens of each and 25,000 in all from the most recently invoked, so an
  older one can be dropped, while a command's printed output is
  summarised; `/clear`, `/branch` and `/resume`
  move the running process to another session, and since v2.1.285
  `/resume` of a conversation running in the background moves the tab's
  own conversation to the background, where it goes on in another process
  (code.claude.com/docs/en/skills, code.claude.com/docs/en/sessions).
  Measured on 2.1.337: the typed arguments come to the model with the body,
  as `ARGUMENTS: ARGS` when the body names no placeholder. The skills page
  says a re-invocation whose rendered content equals the copy already in
  context gets only a short note that it is already loaded; measured on
  2.1.339 with one session resumed in print mode, the owner typing the
  same `/NAME ARGS` three times brought the body and `ARGUMENTS: ARGS` all
  three times, each after the typed line itself, which the model is given
  as the command's name and arguments.
- Measured on Claude Code 2.1.337: a `` !`COMMAND` `` line of a skill's body
  runs with the same environment variables as the agent's Bash tool, so the
  command cannot tell the owner's typed line from the agent's own run of
  it.
- The role, `ROLE` of `scripts/investigate.py`, names the agent's commands
  by the absolute path of agent-harness's `scripts/inv`, also when the
  investigated repository is another (docs/specs/farm-any-repo.md).
- The Supervisor answers a request on its socket (`rpc` of
  `harness/supervisor/supervisor.py`) and tells the session of the process
  that asks from its ancestry (`identify`). Measured: `supervisor.py whoami`
  run from this investigate agent's Bash names its session
  `claude:33e1a84d-ed01-44d1-8db4-0375564d35de`, which is
  `agent_session.value` of its entry in `_dev/explore/inv-toolkit/herdr/ledger.json`.
- `ALLOWED_FRONTMATTER_KEYS` of `scripts/skillctl.py` and `OPTIONAL_KEYS`
  of `scripts/skill_shape/shape_gate.py` do not hold
  `disable-model-invocation`, so both refuse it today. `SPEC_SKILLS` of
  `scripts/non_grill_inventory.py` is `chatgpt-app`, `investigate` and
  `xlsx-router` (docs/specs/ops-skills.md); the inventory refuses a skill
  directory with a `SKILL.md` not listed there, and one whose
  `scripts/script_ownership.json` is missing or whose `SKILL.md` differs
  from the SHA-256 that record holds as `reviewed_sha256`
  (`skills/investigate/scripts/script_ownership.json` is `reviewed-clear`).
- docs/specs/spec-link.md item 6 lets an adopted investigation's agent split
  off a part its Scope does not hold, with `spin-off`.
- `investigate.py tell` delivers a main session's text to an investigation's
  agent, prefixed `[main session] `, with `deliver.py` and the agent's
  ledger. The Supervisor's watcher sends an agent its kept messages, and a
  main session is told through the Supervisor (`notice` of
  `scripts/investigation_states.py`). No command sends from an investigate
  agent to another pane.
- A lane's herdr runs are listed in the repository's git directory under
  `herdr-ops/lane-runs/LANE.txt`, one ledger each
  (`harness/workers/scripts/scratch.py`). docs/specs/worker-alive.md item 5
  sends a text to a launched lane worker only while the round's wait for it
  has not ended, and first sends the key `esc` to one herdr shows `blocked`;
  after its brief a lane worker is sent only answers and the texts of that
  Spec's F12. herdr's agent docs say it shows `blocked` only for approval
  or question screens it knows, shows an unfamiliar prompt as `idle`, and
  warn that automation trusting `idle` can type into an approval dialog.
- docs/specs/row-queue.md: an idea row depends on no row, and `merge` gives
  the merged row an empty `depends_on`. A follow-up row's text begins
  `From docs/specs/NAME.md: `, the path saying where to read what the text
  leans on; a row's text is never rewritten, and `todo_v3.py merge --row ID
  --summary TEXT` adds a dated piece to it.
- docs/specs/keep-investigate.md item 11: the agent writes `## Follow-ups`
  only through `follow-up`, which records an idea row and writes the item
  `- ID: TEXT`; `status.json` lists the rows it recorded under `follow_ups`,
  and `hand_written_follow_ups` of `scripts/investigation_states.py` names
  any other item as a break of the form.
- docs/specs/idea-flex.md item 8: a row ended by `merge` has the reason
  `Merged into ID`, and `todo_v3.py ideas --row`, `merge`, `split`, `reopen`
  and the start of an investigation lead its id to the row that took its
  place; T45 refuses every event on such a row, `reopen` among them.
- A link of two investigations is a record in `_dev/explore/links.json`,
  changed today only by `link`, `spin-off` and a new start under an ended
  investigation's name (`scripts/investigation_links.py`).
- There is no command that merges two investigations. `todo_v3.py merge`
  refuses a row an investigation was started from, except one row with
  `--summary`, which adds to it. Dropping an idea row ends its
  investigation, and the Supervisor then removes its material, its draft
  Spec and tab included (`harness/farm/row_material.py`).
- docs/specs/narrow-path.md, landed on main by PR #937, makes
  `Narrow path` one of `SPEC_HEADINGS` of `scripts/todo_v3.py`, between
  `Preconditions` and `Constraints`, held empty by
  `scripts/investigation-spec.md`, so a Spec without it breaks the form
  unless `spec_form_breaks` is called with `narrow_path_required` false, as
  `amended_text` of `harness/farm/lane_agent.py` calls it for a Spec
  adopted before; the agent learns the item form from the message of that
  break. Investigation inv-toolkit is linked with narrow-path, which landed
  first.
- `harness/workers/scripts/deliver.py` types a text into a pane as a prompt;
  any session can run it.

## Scope

1. **The skill.** `skills/inv` is declared in `registry.toml`, enabled, and
   so installed for Claude and Codex from one source. Its `SKILL.md` has the
   frontmatter `name: inv`, a one-line description and
   `disable-model-invocation: true`, and its `agents/openai.yaml` sets
   `policy.allow_implicit_invocation: false`. Its body, the same for both,
   tells the agent, when the owner's message just before is a line that
   begins with `/inv` or `$inv`, to run `inv NAME tool WORDS` with the
   `scripts/inv` its role names, NAME being its investigation and WORDS the
   words the owner typed after `inv`, and to do what it prints; and to run
   it for no other message, so not when the body comes back after a
   compaction with no new line typed, and not for a text the harness types
   into its tab, which begins with a bracketed prefix (`[main session] `,
   `[review] `, `[link] `, `[row] `, `[investigation NAME] `) and so is no
   such line, even where it holds `/inv` or `$inv` elsewhere and the
   runtime therefore offers the skill. Every text the harness types into
   an investigate agent's tab begins with such a prefix, as `tell`,
   reviews, links and rows do today and `send` does by item 8.
   `skillctl.py validate` and `shape_gate.py` accept
   `disable-model-invocation` and the skill, and `SPEC_SKILLS` of
   `scripts/non_grill_inventory.py` holds `inv`. `skills/inv` has a
   `scripts/script_ownership.json` of the form investigate's has, status
   `reviewed-clear`, recording its `SKILL.md`'s SHA-256, and investigate's
   record holds the SHA-256 of its `SKILL.md` as item 6 changes it.
2. **The tool.** `scripts/inv NAME tool WORDS`, a new mode of
   `investigate.py` listed in `MODES` of `scripts/inv`, asks the Supervisor
   on its socket and prints its answer. The Supervisor:
   - tells the asking session by its ancestry, and refuses unless it is the
     session of NAME's agent, `agent_session.value` of its ledger entry, in
     whatever process now holds it, as after `/resume` has moved it to the
     background, or a session its registry shows the process that held the
     agent's session moved to within that process (`/clear`, `/branch` and
     `/resume` within the process do). Any other session, as one of another
     process that `/resume` attached the tab to, is refused, the refusal
     saying that it is not the agent's session;
   - takes the first of WORDS as the tool and the rest as its arguments, refuses a tool it does not know or one typed in a state
     it is refused in, and otherwise, under the investigation's lock,
     records what item 4 says and answers with the tool's text.

   Every answer, a refusal included, says whether reviews are automatic now
   and, when they are, gives the `auto` text again, so an agent that lost
   it in a compaction is given it back.
   `send` and `split` are taken until the investigation ends, `split` thus
   also after the adoption as docs/specs/spec-link.md item 6 lets a part be
   split off then; the other tools only in `discussing` and `discussed`.
   Each refusal says why and, where the owner can act, which line the owner
   types. The tools are:
   - no tool: the list of the tools, one line each, and whether reviews are
     automatic now;
   - `auto`: reviews are automatic. The text tells the agent to run
     `discussed` by itself when, rereading the whole Spec, it finds nothing
     left to raise and no question to the owner is open, also after it has
     dealt with each review's findings;
   - `manual`: reviews are no longer automatic. The text tells the agent
     that a review starts only on the owner's next `/inv discussed` or
     `/inv auto`;
   - `discussed`: one review, or the adoption, is allowed. The text tells
     the agent to run `discussed` now;
   - `split NEW`: one `spin-off` with `--new NEW` is allowed. The text tells
     the agent to write its understanding of the part split off, holding the
     owner's words on it and the facts they lean on, and to run `spin-off`
     with it, NEW and the owner's words;
   - `merge OTHER`: one merge of OTHER is allowed. The text tells the agent
     to run `merge --with OTHER` and then, with the owner, bring into its
     Spec what of the copied draft belongs there;
   - `send TARGET`: one message to TARGET is allowed. TARGET is `main`, the
     investigation's main session; `lane LANE`, the workers of open lane
     LANE; or the name of another investigation of the repository that has
     not ended, its agent. An investigation named `main` or `lane` is not
     reached this way. The text tells the agent to write, from what the
     owner said, the message and send it with `send` (item 8);
   - `narrow`: the Spec may hold `## Narrow path` (item 10). The text gives
     the agent the item form and fields of docs/specs/narrow-path.md item 1,
     what may reach main through an item, and that its script lies in the
     investigation's directory.
3. **No record is read.** Nothing of this work opens a transcript, a
   rollout or any other conversation record, or reads a prompt's text; that
   WORDS are what the owner typed is stated by the skill and the role, as
   docs/specs/discard-words.md has it, and not checked.
4. **What is recorded.** The investigation's `status.json` holds whether
   reviews are automatic (not, when it does not say), and the allowances not
   yet used, each `discussed`, `split` with its NEW, `merge` with its OTHER
   or `send` with its TARGET, and whether `narrow` was typed, which stays.
   `auto` and `manual` set the first; `discussed`, `split`, `merge` and
   `send` add their allowance, and one of a kind and target already there is
   not added again. An investigation starts with reviews not automatic, a
   split-off one included, and its `status.json` records that it was
   started under this work. An investigation started before this work
   lands records nothing of it, and items 5, 6 and 10 do not apply to it:
   its agent, which may not see the skill until its runtime restarts, as
   Codex needs when a newly installed skill does not appear, goes on as
   today.
5. **The gates.** `state discussed`, whoever runs it, is refused in
   `discussing` unless reviews are automatic or a `discussed` allowance is
   there, which it uses up only when it starts a review or the adoption;
   `bare` run by hand is refused the same way and uses the same allowance.
   `spin-off` is refused unless a `split` allowance with that NEW is there,
   and uses it up. `merge` (item 7) and `send` (item 8) are refused unless an
   allowance of theirs with that OTHER or TARGET is there, and use it up.
   Each refusal names the `/inv` line the owner types for it. `discussing`
   stays free.
6. **Texts.** The last sentence of `ROLE` becomes one saying that a review
   starts only on the owner's `/inv discussed` or `/inv auto` in this tab,
   and that `inv NAME tool` is run only for the owner's `/inv` line, so the
   rule holds when a compaction has dropped the skill's body.
   Each text of `scripts/investigation_states.py` that tells the agent to
   run `discussed` is kept as it is while reviews are automatic; otherwise
   it keeps what it says is to be dealt with first and says that, once it
   is, the agent tells the owner, whose `/inv discussed` starts the review
   or the adoption. In `STATE_MEANINGS`, and so in `README.md`, `discussing`
   ends when `discussed` is run after the owner's `/inv discussed`, or by
   the agent while reviews are automatic, and the actor of `discussing`
   says the same. `skills/investigate/SKILL.md` says that `discussed` and
   `spin-off` run only after the owner's `/inv` line in the agent's tab, and
   no longer that a main session runs `discussed` on the owner's word.
7. **Merge.** `scripts/inv NAME merge --with OTHER`, a new mode of
   `investigate.py` listed in `MODES` of `scripts/inv`, hands the merge of
   investigation OTHER into NAME to the Supervisor, which carries it out as
   a step of its own and reports it to the agent as a kept message. It is
   refused when OTHER is NAME, when either is not in `discussing` or
   `discussed`, when the two share an idea row, and when a third
   investigation that has not ended holds either's idea row. Otherwise the
   step:
   - copies OTHER's draft Spec, `brief.md` and `references/`, those that
     exist, into `_dev/explore/NAME/merged/OTHER/`;
   - merges NAME's idea row and OTHER's into one new idea row as `todo_v3.py
     merge` merges two rows (docs/specs/idea-merge.md,
     docs/specs/row-queue.md): the new row holds both texts and failures,
     `merged_from` the two rows and an empty `depends_on`; each of the two
     ends with the reason `Merged into ID` of the new row. NAME's
     `status.json` names the new row as its `idea_row`, and in the same
     write its `row_state` (docs/specs/idea-flex.md item 2) as the new
     row's state the merge made, before the two rows end, so nothing of
     NAME is ended or removed and what its agent knows of its row is read
     against the new row; the merge text holds what the new row holds
     beyond the state of NAME's old row that `row_state` named before, the
     text and failures of OTHER's row included, so that the agent knows it; docs/specs/idea-flex.md item 8 then leads
     either old id to the new row. While NAME holds the new row, T36 of
     docs/specs/idea-flex.md refuses every event on it but adding, `split
     --merged` among them, as for any row under investigation; once no
     investigation holds it, `split --merged` gives the two rows back as it
     does for any merged row. `todo_v3.py` gains this merge of
     two rows the two investigations hold, which `merge` refuses today, for
     this step only;
   - moves the rows `follow-up` recorded for OTHER to NAME: each entry of
     OTHER's `follow_ups` is added to NAME's, and its item `- ID: TEXT` is
     written into NAME's `## Follow-ups` as `follow-up` writes one, so no row
     is recorded again and the form holds. Each such row, whose text names
     `docs/specs/OTHER.md`, which will not land, gains a dated piece saying
     that investigation OTHER was merged into NAME, so that what its text
     leans on is to be read in `docs/specs/NAME.md`, where item 9 of
     docs/specs/idea-flex.md accepts an addition to it; a row it refuses one
     to (held, merged, split, dropped or landed with a Spec) is left as it
     is, which is not a failure of the step, and the report names each such
     row with its state. The merge text tells the agent to bring into its
     Spec what those rows lean on;
   - moves each link of OTHER with a third investigation to NAME, keeping
     which lands first, with OTHER's place taken by NAME; where NAME and the
     third are linked already, that link stays as it is, and the report
     says so. The link of NAME and OTHER goes. The agent of each such third
     investigation is told that OTHER was merged into NAME;
   - has OTHER end and its material removed, as for a dropped row, once its
     row has ended so;
   - tells OTHER's main session that OTHER was merged into NAME.

   A step that fails stops the merge, and the report says what was done and
   what was not; no later step runs.
8. **Send.** `scripts/inv NAME send --to TARGET --text TEXT`, a new mode of
   `investigate.py` listed in `MODES` of `scripts/inv`, hands TEXT,
   prefixed `[investigation NAME] `, to the Supervisor, which delivers it:
   to another investigation's agent as a kept message of that
   investigation, to the main session as a notice, and with `deliver.py` to
   each worker of lane LANE, in a run listed for that lane, whose round is
   still waiting for it and that herdr shows `working` right before the
   sending, so that no text goes to a screen herdr shows `idle`, which may
   be a dialog it does not know; no key is sent. A lane with no such worker
   is refused, saying so, and its allowance stays. This adds to
   what docs/specs/worker-alive.md lets reach a lane worker after its
   brief: besides answers and the texts of its F12, a text an investigate
   agent sends on the owner's `/inv send lane LANE`. The main session's
   `investigate.py tell --name NAME --text TEXT` is unchanged and needs no
   allowance.
9. **Narrow path, optional.** `Narrow path` stays where
   docs/specs/narrow-path.md puts it among the headings, once and in that
   place, but a Spec without it no longer breaks the form, as
   `narrow_path_required` false has it today, and
   `scripts/investigation-spec.md` no longer holds it. Where the work of
   narrow-path judges a Spec or an amendment by the section, a Spec without
   it is judged as one whose section is empty.
10. **Narrow path, on the owner's word.** `form_breaks` of
   `scripts/investigation_states.py` names as a break a draft Spec holding
   `## Narrow path` while its investigation's `status.json` does not record
   `narrow`, saying that the owner types `/inv narrow` for it.
11. Tests in `tests/`, recorded in `tests/EVIDENCE.jsonl`, check items 1 to
   10 on investigations made in a temporary repository: the Supervisor's
   answer, record and refusal for each tool, its refusal of a session that
   is not the agent's, its acceptance of the agent's session held by another
   process, each gate refusing and then accepting once, no gate on an
   investigation whose `status.json` lacks the record of item 4, a merge's
   copies, rows, `row_state`, moved links and refusals, each kind of `send`
   target, a lane's with a fake herdr that shows one worker `working`, one
   `idle` and one `blocked` and the text sent to the first only, every text
   the harness types into an investigate agent's tab beginning with its
   bracketed prefix, and a Spec with and without `## Narrow path`, with and
   without `narrow` recorded.

Done when items 1 to 11 hold and the Verification items pass.

## Verification

- Test: in a temporary repository other than agent-harness, holding an
  investigation whose agent is an interactive Claude Code session in a herdr
  tab, whose every model call, and every one of the review it starts, goes
  to a stand-in model endpoint on the machine, while Claude Code, herdr, the
  Supervisor and `scripts/inv` run for real. The stand-in serves both the
  Anthropic Messages API, for Claude Code, and the OpenAI Responses API,
  for Codex, whose model providers use `wire_api = "responses"`, and
  answers each in its own form, a tool call included; it records each
  request and answers by a fixed rule, so the item gives the same result
  each time: to a request whose last typed user message begins with
  `/inv WORDS` or `$inv WORDS`, one call of the runtime's shell tool running the role's
  `scripts/inv` as `inv NAME tool WORDS`; to anything else, a fixed short
  text. Typing `/inv auto` there brings the stand-in a request holding the
  skill's body and `ARGUMENTS: auto`, the session runs `inv NAME tool auto`
  and is given the `auto` text, and reviews are recorded as automatic;
  typing `/inv manual` and then `/inv discussed` records one allowance,
  which a following `discussed` uses up while a second is refused; once the
  review has ended, typing the same `/inv discussed` again brings the body
  and `ARGUMENTS: discussed` again, runs `inv NAME tool discussed` again and
  records a new allowance. Whether a live model runs the tool on the
  owner's line is not decided here.
- Test: the same with an interactive Codex session in a herdr tab, its
  calls sent to the same stand-in's Responses API by a model provider of
  an id of its own, not one of the ids Codex reserves (`openai`,
  `ollama`, `lmstudio`, `amazon-bedrock`, `amazon-bedrock-runtime`, `gcp`),
  with `wire_api = "responses"` set in the `config.toml` of a temporary
  `CODEX_HOME` or passed with `-c`, since Codex ignores `model_provider`
  and `model_providers` in a project's `.codex/config.toml`, the
  shell-tool call answered as a Responses API function call,
  and `$inv auto` and `$inv discussed`.
- Test: in the same repository, with a second investigation whose agent is
  in a herdr tab and answered by the same stand-in, which answers the
  result of `inv NAME tool send OTHER` with one call running `inv NAME send
  --to OTHER --text TEXT` of a fixed TEXT, the result of that call with
  a second such call, and any later request with a fixed short text:
  after `/inv send OTHER`, TEXT arrives in OTHER's tab prefixed `[investigation NAME] `, and the second `send` is refused.
- Test: the first request carrying the session's tools that the same
  stand-in receives from a Claude session and from a Codex session started
  in that repository, a request for a session title not counted, names a
  skill
  installed beside `inv` among the skills it lists to the model, and does
  not name `inv`.
- Test: `python3 scripts/skillctl.py validate --all`, `shape_gate.py` on
  `skills/inv` and `python3 scripts/non_grill_inventory.py` exit 0 on the
  tree.

## Preconditions

- The work of docs/specs/narrow-path.md is on main.

## Narrow path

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

- A hook of any kind, the reading of a conversation record, and any path
  that differs between Claude and Codex.
- The tools `decisions` (looking up and recording decision units) and
  `verify` (working out `## Verification` with the owner), proposed and not
  chosen.
- Turning single tools on or off: `inv` is one skill.
- A main session's `/inv`: the Supervisor answers only an investigate
  agent's session.
- Telling by code the owner's typed line from the agent's own run of
  `tool`: the skill and the role state it, docs/specs/discard-words.md and
  docs/specs/agent-supervisor2.md item 9 stand, and the gates fence the
  agent's habit, not an agent set on getting round them.

## Follow-ups

## Execution notes

- Built (lane 0211b0e0-1): skill `skills/inv` (registry, frontmatter key
  admitted by `skillctl.py` and `shape_gate.py`, `SPEC_SKILLS`, ownership
  record); `scripts/investigation_tools.py` (record, texts, the
  Supervisor's answer, gates); `inv_tool` in `harness/supervisor/supervisor.py`;
  modes `tool`, `merge`, `send` (and the Supervisor's steps `merge-step`,
  `lane-send`) in `scripts/investigate.py`; `scripts/investigation_merge.py`;
  `scripts/investigation_send.py`; `todo_v3.merge_investigated`; farm steps
  `investigate-merge` and `investigate-send`; `deliver.py --only-working`.
- Item 2: the agent's session is accepted along the `ended_instance.by`
  chain from the session the ledger names, so a session that moved to
  another within the same process (`/clear`) is answered; a resumed one in
  another process is answered by its own key, and the session the old tab
  holds afterwards is no longer reached.
- Item 7: once the merged rows land and main is followed, the following
  already removes OTHER's material as a dropped row's (row_material
  `remove`). The end step therefore marks OTHER ended and runs
  `row_material.py remove --row`, which finds nothing left when the follow
  went first. `stop-investigation` was not used: it keeps the row as an idea.
- Item 8: a send to another investigation or to main is kept and handed to
  the Supervisor directly; a send to a lane is refused at once when herdr
  shows no worker working, and otherwise delivered by the Supervisor step
  `investigate-send`, which types only into a worker herdr shows working
  right before, with no key, and gives the allowance back when none is
  reached.
- Premise found wrong: the start brief of an agent is its launch line, not
  a text typed into the tab later, so it carries no bracketed prefix; every
  later typed text does (test of item 1).
- Measured live, with a stand-in endpoint serving the Messages and
  Responses APIs, the worktree's Supervisor engine behind an isolated
  `control.sock` (its `handle`, peer pid as the resident passes it; not the
  resident loop, whose herdr, farm and launch-agent passes would act on this
  machine), a temporary HOME and CODEX_HOME, real `claude` 2.1.339 and
  `codex` 0.174.0 in print/exec mode with `--resume`/`resume`:
  - Claude: `/inv auto` brought the skill body with `ARGUMENTS: auto`, the
    session ran `inv alpha tool auto` and auto was recorded; `/inv manual`,
    `/inv discussed` recorded one allowance; `inv alpha discussed` used it;
    after the review ended `discussed` was refused; `/inv discussed` again
    brought `ARGUMENTS: discussed` and a new allowance.
  - Codex (provider `standin`, `wire_api = "responses"`, the shell tool
    answered as an `exec_command` function call): `$inv auto`, `$inv
    manual`, `$inv discussed` likewise. `$inv send alpha`: the stand-in's
    first `send` kept `[investigation cx] Read my Scope item 1.` for alpha,
    the second was refused.
  - Item 4: the first tools request of each runtime lists `investigate` and
    not `inv`.
  - Item 5: `skillctl.py validate --all`, `shape_gate.py skills/inv` and
    `non_grill_inventory.py` exit 0.
- Measured by the fixing reviewer with interactive sessions in herdr tabs
  (same stand-in and isolated engine, temporary HOME and CODEX_HOME):
  - Claude 2.1.339 in a tab: `/inv auto` brought the body with `ARGUMENTS:
    auto`, ran `inv alpha tool auto`, recorded auto; `/inv manual`, `/inv
    discussed` recorded one allowance; `inv alpha discussed` used it; after
    the review ended a second was refused; the same `/inv discussed` typed
    again brought the body and `ARGUMENTS: discussed` again, ran the tool
    and recorded a new allowance.
  - Codex 0.174.0 in a tab: `$inv auto`, `$inv manual`, `$inv discussed`,
    the use, the refusal and the retyped `$inv discussed` likewise.
  - `$inv send alpha` in the Codex tab: the first `send` was kept for alpha,
    the second refused; the Supervisor's `watch` step, run by hand for alpha
    in isolation, typed `[investigation cx] Read my Scope item 1.` into the
    Claude tab.
  - The skill list of each runtime's first tools request names
    `investigate` and not `inv`.
- Not measured: the review's own model calls, which the isolated engine
  refused for want of the providers' model lists (the review ended failed,
  which ended it).
