# narrow-now

## Aim

The owner's `/main narrow NAME` alone takes a small fix to main. Today such
an investigation's agent discusses the Spec with the owner and waits for the
owner's `/inv discussed` and `/inv adopt` (owner, 2026-12-16, on the first
`/main narrow`, investigation confirm-rule:
「mainnarrowっててっきりすぐ修正開始かと思ってたけど、なんか違うのか？」;
earlier the same day: 「細かいのはmainnarrowでゴリゴリ解決していきたいね」).
With this work, the agent of an investigation started by `/main narrow NAME`
writes the Spec and its narrow-path items at once from the understanding,
starts the bare check itself, settles each finding itself, and starts the
adoption itself, as the agent of a fullauto round after the first does
(owner, 2026-12-16, shown the review counts of earlier investigations:
「fullautoと同じでいいかもしれない。理由は一度でreviewが終わるわけがないから。あとadopt不要にはできないのかい？autoadoptみたいな感じ。fullautoはそうだよね？」).
The owner's `/main narrow NAME` is the owner's word for that adoption and
for the landing of its items. The adoption still opens a lane after the
items land (owner, 2026-12-16, asked whether a lane with nothing left of
Scope should open: chose 「今まで通り開く」). The agent may ask the owner
a question and go on with the answer. When the fix is not a small one, the
agent stops doing so and discusses the Spec with the owner as today. The
findings it left unchanged it tells the owner when it starts the adoption. In use this shows as an investigation started by `/main narrow NAME`
whose items reach main with no further line typed by the owner.

What stands today:

- `start --narrow` of `scripts/investigate.py` records `narrow` true in the
  `inv` record of `status.json`, and its brief's `# The narrow path` says
  the investigation was started by the owner's `/main narrow`; its role says
  the agent runs no command to start a check or an adoption itself.
- A fullauto round after the first (`inv.fullauto.auto` true) has its
  agent run `scripts/inv NAME fullauto-discussed`, `fullauto-left` and
  `fullauto-adopt` (`scripts/fullauto_round.py`); its bare check runs at
  most five times before the adoption and no further once a check finds
  nothing (`fullauto_refusal` of `scripts/investigation_bare.py`,
  `BARE_LIMIT` of `scripts/fullauto.py`); its `[review] ` messages tell the
  agent to settle each finding itself (`AUTO_*` of
  `scripts/investigation_bare.py`); and `adoption_basis` of
  `scripts/todo_v3.py` records it as adopted on its agent's
  `fullauto-adopt` with no person.
- `adopt` of `scripts/investigation_states.py` does not require a check
  that found nothing.
- Investigation confirm-rule, the first started by `/main narrow`
  (2026-12-16, times in JST): started 01:03, its Spec copied for the bare
  check 01:20, the check's six findings 01:24, N1 merged on main 01:29
  (PR #1210), lane opened 01:31, lane landed 01:42 (PR #1211). After the
  check the owner changed the text of its fix (docs/specs/confirm-rule.md,
  Scope item 1, 「ok」).
- In investigation forum-fix of 2026-12-16, item N2 rests on a choice the
  owner made in discussion (docs/specs/forum-fix.md, Aim:
  「candidate行にする」).
- Of the 48 investigations whose `bare.log` lies under `outputs/removed/`
  on 2026-12-16, the bare check ran once for 10, twice for 15, three times
  for 8, four times for 8, five times for 3 and seven times for 4; the last
  check found nothing for 5. Of the 7 among them that record `narrow` true,
  every first check found something.

## Repository

~/harness/agent-harness

## Scope

1. **The record.** `start --narrow` records `narrow_auto` true in the
   `inv` record of the new investigation's `status.json`, beside `narrow`
   true. `/inv narrow`, `spin-off` and `start` without `--narrow` record no
   `narrow_auto`. An investigation is *auto* while its `inv` record holds
   `narrow_auto` true; an `auto` key of that record, which `/inv auto` of
   docs/specs/inv-toolkit.md recorded, makes no investigation auto.
2. **The agent's words.** `scripts/inv` and `scripts/investigate.py` take
   `narrow-discussed`, `narrow-left --finding TEXT --why TEXT`,
   `narrow-adopt` and `narrow-stop`. Each refuses, naming why, an
   investigation that is not auto.
   - `narrow-discussed` starts the bare check as `fullauto-discussed` does.
     While the investigation is auto, the bare check started by
     `narrow-discussed` runs at most five times before the adoption and no
     further once a check finds nothing, as `fullauto_refusal` holds for a
     fullauto investigation; the owner's `/inv discussed` is not refused by
     that limit, and a check it starts counts toward it.
   - `narrow-left` writes the finding and why it was left to
     `_dev/explore/NAME/narrow/left-findings.md`, as `fullauto-left` writes
     to `fullauto/left-findings.md`.
   - `narrow-adopt` starts the adoption as `fullauto-adopt` does, and
     refuses a Spec whose `## Narrow path` holds no item. When the
     adoption starts, its output holds every finding and why it was left
     as `narrow/left-findings.md` holds them, or says that none was left,
     and tells the agent to tell the owner them in its tab; the adoption
     does not wait for the owner.
   - `narrow-stop` records `narrow_auto` false, after which the investigation is
     as one started by `/main narrow` before this work: the owner's
     `/inv discussed` and `/inv adopt`, and the owner's word on each
     finding. Its output tells the agent to tell the owner why it stopped.
3. **The `[review] ` messages.** For an investigation that is auto when
   its check settles, the message is that of a fullauto round after the
   first, naming `narrow-discussed`, `narrow-left` and `narrow-adopt` in
   place of the `fullauto-` words. For any other investigation it is as
   today.
4. **The brief.** For a start with `--narrow`, the role's sentence that
   the agent runs no command to start a check or an adoption itself names
   the exception of the narrow path, and `# The narrow path` says, besides
   what it says today:
   - the agent writes the Spec and the scripts of its items at once from
     the understanding, without first discussing them with the owner, with
     Scope made whole by the items, so that the lane holds only the
     Verification;
   - what stands in for the owner's words, as `round_section` of
     `scripts/fullauto_round.py` says it for a fullauto round:
     `narrow-discussed` for `/inv discussed`, each finding settled by the
     agent, a finding it leaves written with `narrow-left`, at most five
     checks, and `narrow-adopt` for `/inv adopt` once a check finds nothing
     or the five checks are spent;
   - when a finding or a question bears on the owner's words or what the
     owner meant, the agent asks the owner in its tab, waits for the
     answer, and goes on with it as above;
   - the agent runs `narrow-stop` and tells the owner why, then discusses
     the Spec with the owner, when Scope needs work its items do not make
     or when the fix cannot be made by a script;
   - when it runs `narrow-adopt`, the agent tells the owner in its tab the
     findings it left and why, as the output of `narrow-adopt` holds them.
5. **The adoption.** `adoption_basis` of `scripts/todo_v3.py` records an
   investigation that is auto as started by the owner's `/main narrow` and
   adopted on its agent's `narrow-adopt`. When `narrow-adopt` is held, the
   text tells the agent the cause and that it runs `narrow-adopt` again
   once the cause is gone. The landing of the items and the lane after it
   are as today.
6. **The texts.** `skills/main/SKILL.md` says, in its Commands table and
   its "Starting an investigation" section, that the agent of `narrow`
   writes the fix and starts its check and adoption itself, so that its
   items reach main with no further word of the owner unless the agent
   stops and asks; `skills/main/scripts/script_ownership.json` holds the
   hash of the changed `skills/main/SKILL.md` as `reviewed_sha256`, its
   status staying `reviewed-clear`. The explanation of `discussing` in
   `scripts/investigation_states.py` and the investigations section of
   `README.md` say that in an investigation started by `/main narrow` the
   agent starts the bare check and the adoption itself until it runs
   `narrow-stop`.

## Verification

- Test: From the lane's worktree, `start` of `scripts/investigate.py` run
  in a scratch repository with `herdr_call` and the lookup of the main
  session replaced by stand-ins records `narrow_auto` true with `--narrow`
  and no `narrow_auto` without it, and the brief of the former holds what
  Scope item 4 says; `/inv narrow` and `spin-off` record no `narrow_auto`;
  an investigation whose `inv` record holds `auto` true and no
  `narrow_auto` is not auto.
- Test: From the lane's worktree, in such a repository, `narrow-discussed`,
  `narrow-left`, `narrow-adopt` and `narrow-stop` each refuse an
  investigation that is not auto, and one that ran `narrow-stop`;
  `narrow-discussed` is refused for a sixth check and after a check that
  found nothing, while the owner's `/inv discussed` then still starts one;
  `narrow-left` writes to `narrow/left-findings.md`.
- Test: From the lane's worktree, the `[review] ` message of a settled
  check in an auto investigation names `narrow-discussed`, `narrow-left`
  and `narrow-adopt` and tells the agent to settle each finding itself,
  for a check that found nothing, one that found something, one that failed
  and one stopped by a change to the Spec; after `narrow-stop` it is the
  message of today.
- Test: From the lane's worktree, in a scratch configured repository on the
  local service, an investigation started with `--narrow` whose Spec holds
  one narrow-path item is adopted on `narrow-adopt` with no `/inv` line,
  its item lands on main and its lane opens, and the decision unit of the
  adoption records it as started by `/main narrow` and adopted on its
  agent's `narrow-adopt`; `narrow-adopt` of a Spec whose `## Narrow path`
  holds no item is refused and the investigation stays in `discussing`;
  the output of `narrow-adopt` holds each finding and why it was left as
  `narrow/left-findings.md` holds them, and says that none was left when
  that file is absent.
- Test: From the lane's worktree, `python3 scripts/non_grill_inventory.py`
  exits 0 with the changed `skills/main/SKILL.md`, and that file,
  `scripts/investigation_states.py` and `README.md` say what Scope item 6
  says.
- Test: The repository's common check, `.agent-harness-check`, passes.

## Preconditions

- `/main narrow NAME` (docs/specs/main-narrow.md), the landing of
  narrow-path items at the adoption (docs/specs/narrow-path.md) and the
  agent's own check and adoption of a fullauto round
  (docs/specs/score-loop.md) are on main.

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

- An adoption that opens no lane (d-ah-20261207-202043 stands).
- A nudge that keeps the agent of an auto investigation going while it is
  idle, as fullauto's.
- Any change to `/inv narrow`, `/inv split NEW`, fullauto, or how
  narrow-path items land at the adoption.
- Giving the bare check the items' scripts.
- A mechanical judgment of whether a fix is small; the agent judges it
  as Scope item 4 says.
- A change to investigations started before this work lands.

## Execution notes

Built (lane cc740f63-1):

- Items 1 and 2: `investigation_tools.fresh(narrow_auto=)` and `narrow_auto(status)` (true only for `narrow_auto` true; an `auto` key counts for nothing). `launch` records it from the `narrow` argument that only `start --narrow` gives, so `spin-off`, `/inv narrow` and a start without `--narrow` record none. `scripts/narrow_round.py` holds `narrow-discussed`, `narrow-left`, `narrow-adopt` and `narrow-stop`, wired in `investigate.py` and the mode list of `scripts/inv`. The limit is `investigation_bare.fullauto_refusal(status, narrow_limit)`, passed only by `narrow-discussed`, so the owner's `/inv discussed` is not refused by it and its check counts in `bare_runs`. `narrow-adopt` refuses a Spec whose `## Narrow path` parses to no item; a Spec whose section breaks the form is left to `states.adopt`, which holds it with the form breaks and the narrow text.
- Item 3: `investigation_bare.auto_word(status)` gives `fullauto`, `narrow` or none, and the `AUTO_*` messages take `{do} {word}-…`; the message of an auto narrow investigation equals that of a fullauto round with the word swapped (checked for found, nothing, failed and stopped), and after `narrow-stop` it is today's.
- Item 4: `brief_text(narrow=True)` states the exception in the role's sentence and adds the bullets to `# The narrow path` (`narrow_auto_text`).
- Item 5: `todo_v3.adoption_basis` records "started by the owner's `/main narrow` and adopted on its agent's `narrow-adopt`" while `narrow_auto` is true; the held text names the cause and tells the agent to run `narrow-adopt` again.
- Item 6: `skills/main/SKILL.md`, its `reviewed_sha256`, `STATE_MEANINGS` of `investigation_states.py` and `README.md`.

Measured from the lane's worktree (disposable tests, none kept, as no finding is in them): start with and without `--narrow` and the brief; `spin-off` and `/inv narrow` record no `narrow_auto` by the code path only; refusals for an investigation never started by `/main narrow`, one with only `auto` true, and one that ran `narrow-stop`; the sixth check and a check after a clean one refused for `narrow-discussed` and not for the owner's; the four `[review] ` messages; `narrow-left` into `narrow/left-findings.md`; `narrow-adopt` with an empty and a one-item Narrow path, with and without left findings, held on a form break, up to the request handed to the Supervisor and the decision basis text. `.agent-harness-check` passes.

Not measured: the Verification test that adopts in a scratch repository on the local service and sees the item land on main, the lane open and the decision unit written. That needs a Supervisor that lands the PR and opens a lane, which starts a farm worker agent; a lane worker is no place to start one. The landing of the items and the lane are unchanged code; what this work adds to that path is the request `narrow-adopt` hands over (the same `states.adopt` as the owner's `/inv adopt`) and the basis text, both measured above.

Premise that stood differently: the `AUTO_FOUND` message that Scope item 3 takes over says "No person takes part in this round", which is not true of an auto narrow investigation whose agent may ask the owner (item 4). It is kept as item 3 words it; the brief says when to ask.
