# review-rethink

## Aim

An investigation's Spec is no longer reviewed by a separate session before
its adoption, and the investigation's lifecycle is rebuilt for that. On the
owner's `/inv discussed` the investigate agent itself reads its whole Spec and
asks of it the questions the review asked, tells the owner what it found and
stops; the Spec is adopted on the owner's `/inv adopt`, whatever was found.
The Spec stays at the depth the owner and the agent gave it, and what is left
open in it is found and settled in the lane, where the investigate agent stays
as the lane's kept agent.

It is reached when no investigation started after this work lands runs a
review session, and each is adopted on the owner's `/inv adopt` with no
review in between.

## Scope

1. **The states.** An investigation is in `discussing` from its start
   until its adoption starts; `adopting` while the Supervisor lands its
   narrow-path items, admits its Spec and opens its lane; `adopted` while
   its lane is open and its agent is the lane's kept agent; and `ended`.
   No state stands for a review, and the agent runs no command to change
   state. `scripts/investigation_states.py` holds these four states; the
   transition table of `docs/specs/auto-adopt.md` no longer holds.
2. **`/inv discussed`** prints a check to the agent and changes no state.
   The check is the old review's text (the section "Investigation review"
   of `harness/barecheck/reference/check.md` and `checklist.md`), cut:
   - first, the agent reads the whole of its own Spec, named by its path,
     from its first line to its last, in as many reads as that takes,
     before anything else;
   - cut: of the paragraph that began "Review the current Spec supplied at
     the end of this prompt.", all but its last sentence, and the paragraph
     that began "A Spec exists to be updated.";
   - kept as they stood: "List, search and read them.", its "them" being
     the adopted Specs under `docs/specs/` and the Specs of the
     investigations `scripts/inv NAME links` names, of this repository or
     another; the paragraph that begins "Use the web to find"; the
     paragraph that begins "A finding answers a question under Questions
     with yes."; and the questions Conflict and Outside;
   - last, the agent tells the owner what it found, also when it found
     nothing, and stops.
3. **`/inv adopt`** is the one event that starts an adoption, in
   `discussing`, whether or not `/inv discussed` was typed. What held an
   adoption back, other than a review, holds it back still, and what was
   done first before an adoption is still done first; a held `/inv adopt`
   leaves the investigation in `discussing`, tells the agent why, and is
   not kept. The landing of a linked Spec that lands first gives no
   `discussed` allowance (`docs/specs/precondition-gate.md` item 5) and
   starts no review: the agent acts on the landing and tells the owner.
4. **Admission** no longer requires a completed review that found nothing
   (`require_completed_review` in `scripts/todo_v3.py`,
   `docs/specs/spec-form.md` item 11); its decision unit names as its basis
   the investigation and the owner's `/inv adopt`.
5. **The review is gone**, with its tests: `investigate.py bare`,
   `scripts/investigation_review.py`, `harness/barecheck/`, the `bare` role,
   the review's processes, scratch and locks, `bare-history.json`, the
   messages of a review's result, the judgement of a clean Spec, and the
   tools `auto` and `manual`. `investigate.py state` is gone, `stopped`
   with it, but for one use: in `adopted` the kept agent still marks a turn
   that ends with a question to the owner about a lane item (`discussing`
   in `harness/farm/kept.py`, counted as `escalations` by
   `harness/farm/lane_agent.py`), so that the item waits as `asked`. An
   investigation is given up by dropping its idea row. A test of
   `harness/barecheck/` that guarded other behaviour lives under `tests/`.
   `CLAUDE_ISOLATING` of `harness/workers/scripts/providers.py` stays, and
   when a row ends `harness/farm/row_material.py` still removes what the
   `bare-clones.txt` and `bare-codex-scratch.txt` of its investigation list.
6. **The texts** given to the agent and the owner tell of the four states
   and of items 2 and 3, and of no review: the role and docstrings of
   `scripts/investigate.py`, `scripts/investigation_tools.py`, the state
   meanings and their copy in `README.md`, `skills/investigate/SKILL.md`,
   `skills/inv/SKILL.md`, `scripts/status_view.py`, and the kept messages of
   a link, a landing and the idea row's gain. The kept message of a refused
   adoption begins with `[adoption] `, which `skills/inv/SKILL.md` names
   with the other prefixes, and says that once its cause is gone the
   owner's `/inv adopt` starts the adoption again.
7. **The narrow path rests on `/inv adopt`.** The Authority section of
   `harness/global/CLAUDE.md` says that narrow-path items reach main at an
   adoption on the owner's `/inv adopt`, and `harness/generated/AGENTS.md`
   is rendered from it. A decision unit records the change with its
   relations to `d-ah-20261108-070047` and to `d-ah-20261208-041615`; this
   unit, a record, is the lane's work.
8. **Investigations not yet adopted** when this work lands are in
   `discussing`, go on, and are adopted on `/inv adopt`; what they recorded
   of reviews, `auto` and allowances holds nothing back and starts nothing.
   An adoption begun before it lands goes on to its admission.
9. **The review records are kept**: `_dev/archive/review-rethink/` holds
   the `bare-history.json` of the investigations agent-host, leave-herdr,
   precondition-gate and tool-approval as they stood on 2026-12-09.
10. **A Spec draft has a size limit.** A write of an investigate agent onto
    its draft `_dev/explore/NAME/NAME.md` that leaves it over 20,480 bytes
    of UTF-8 and larger than it is now is refused before it is made, by
    `harness/hooks/spec_guard.py`; a write that leaves the draft smaller passes,
    so a draft over the limit can be cut but not grown. The refusal is one
    error text by `docs/specs/error-text.md` item 2: "`{path}` would be
    {after} bytes, over the limit of 20,480 (it is {now} now): delete other
    parts of the Spec first, cutting the files, functions and steps the
    worker finds in the code and the cases a rule lists, and move nothing
    you cut into another file", `{...}` standing where the guard puts the
    draft's path and sizes. A write whose result the guard cannot know
    before it is made, as through a shell redirection or an interpreter,
    is not stopped, as with the guard's other known gaps. A write onto the
    draft whose size after it the guard cannot judge is stopped, with
    "spec-guard: blocked, as the size of `{path}` after this write cannot
    be judged, since {why}, so read the draft again and write against it as
    it is now". An adopted Spec and its amendment are not judged.

## Verification

- Test: `/inv discussed` prints the text of item 2, naming the Spec's path
  in its first sentence, and leaves the investigation's state and records
  as they were.
- Test: `/inv adopt` in `discussing`, for a Spec no review has read and for
  which `/inv discussed` was never typed, starts the adoption, the Spec is
  admitted, and the admission's decision unit names the investigation and the owner's
  `/inv adopt` as its basis.
- Test: `/inv adopt` for a Spec that breaks the form, with untold news,
  while a linked Spec that lands first is waited for, and when the adoption
  request cannot be handed over, is held back each time with the reason
  told to the agent, and the investigation stays in `discussing`.
- Test: `harness/global/CLAUDE.md` says that narrow-path items reach main at
  an adoption on the owner's `/inv adopt`, and
  `scripts/render_harness.py --check` passes.
- Test: `/inv auto` and `/inv manual` are refused as unknown tools;
  `scripts/inv NAME` with `discussed` or `stopped` is refused, and with
  `discussing` it is refused in `discussing` and, in `adopted`, a lane item
  asked about in that turn waits as `asked`.
- Test: when a linked Spec that lands first lands after a `/inv adopt`
  was held back for it, no adoption and no review starts, the landing
  gives no `discussed` allowance, and the next `/inv adopt` starts the
  adoption.
- Test: an investigation whose adoption is refused in `adopting` is in
  `discussing` again, is told so by a message that begins with
  `[adoption] ` and names `/inv adopt`, and is adopted on a later
  `/inv adopt`, and one whose
  idea row is dropped in `discussing` is `ended`.
- Test: an investigation whose `status.json` records a review running,
  `auto` and a `discussed` allowance, as one started before this work does,
  is in `discussing`, prints the check of item 2 on `/inv discussed` and is
  adopted on `/inv adopt`.
- Test: a write that takes a draft of 20,000 bytes to 21,000 is refused with the text of item 10, its sizes
  and the limit, and the draft is unchanged; one that takes a draft of
  30,000 bytes to 25,000 passes; a write onto an adopted Spec in a lane
  worktree is not judged by size.
- Test: a draft write whose size after it the guard cannot judge is
  stopped with the second text of item 10.
- Test: an adoption begun before this work, its `status.json` of the old
  shape with a review's records and a waiting review message, goes on to
  its admission with no review, and its decision unit names the owner's
  `/inv adopt` as its basis.
- Test: `_dev/archive/review-rethink/` holds the four records of item 9.

## Preconditions

- The separate review is stopped because what it finds does not repay its
  cost. That a reviewer who has not seen the author's reasoning finds more,
  and that a model checking its own output without outside feedback seldom
  improves it, were weighed against that cost, and do not change it.
  The owner, 2026-12-09: 「費用対効果に合わないからやめる、とprecisionに書いてください」.
- The owner's words, 2026-12-09, each with the item that carries it:
  - In the main session, after an analysis of 67 reviews of four
    investigations:
    「やっぱreviewという機能について再考しようと考えています。コストperformanceに見合っていない、ってのが最大の課題である。もちろん他specをのぞいたりするのは悪くはないかもしれないが,それはinvestigateがやっておけよって感じるんですよね。websearchも.全部本来対応できるはずのものを第三者に確認させているみたいな感じの印象を受ける。」
    and 「ただweb系はもうchatgptappで全カバーできそうだね。」 (the aim).
  - Told that the findings of later reviews were mostly details the lane
    could fix:
    「いや、レビューの中身ではないでしょうか？なぜならその私的たちは、必ず穴なんですよ。本当の穴。でも、別に穴でいい穴と,前提を覆すような穴の２種類があると思っているんです。後者の方さえ拾えればいいんですよね。」
  - Offered a review that judges which kind a hole is:
    「いや、それをagentが判断すること自体間違っています。そこに意味はないし、穴が出てくるのはagentのspecの書き方に問題がある点が多いから.」
    (`## Non-goals`).
  - Shown that the Specs of the three longest investigations grew five- to
    six-fold over their reviews:
    「それはなぜ起きたと思う？reviewがいたからだよ。reviewが指摘しなければそこまで深くはならなかった。」
    (the aim).
  - Shown that the agent of one of them looked nothing up outside before its
    first review:
    「それだと、investigate自身が自分で調べることがない気がするが。」, then
    「いやinvdiscussedをinvestigate自身にわたるプロンプトにしましょう」 (item 2).
  - On what that prompt holds:
    「かく、というより削る、が正確では？chatgptapp自体は私がskillとして呼ぶものだ.　specの前提として説明しているプロンプトの部分を削る.　追記などは今回不要だと思うが.」,
    「2b」 (after the check the agent tells the owner what it found and
    stops, and the adoption starts on the owner's word) and 「1OK」 to the
    passages item 2 keeps and cuts.
  - On the agent reading adopted Specs itself:
    「それ自体は別に問題ないと思うが。あと、bareはspec全てを読んでいない。あれはgrepだぞ」.
  - 「採用を始める言葉？ adoptskillをうつでいいんじゃないの？　あとdiscussedに関しては、強制的にspec全文をreadさせるようにしたい。grepではなく。　autoは泣くようかな」
    (items 2 and 5); told that no adopt skill exists:
    「いや今はautoadoptだからね。 inv adoptでいいよ」 (item 3); asked whose
    Spec is read whole: 「specというのはinvestigate自身が持つspecのこと」
    (item 2).
  - 「1a 2はい」, to removing the review rather than keeping it as a tool
    (item 5) and to the investigations not yet adopted going on under this
    work (item 8).
  - After an outside review of this Spec through `chatgpt-app`:
    「A残す B任意 C並べ替え Dは残す」 (items 2, 3 and 9).
  - After a review found that admission rests on `bare-history.json` and that
    the `bare` role stays in the provider table:
    「大幅にリファクタした方が良くない？」, then 「OK」 to rebuilding the
    lifecycle on four states and leaving the parts named in `## Non-goals`
    as they are (items 1 and 4 to 6).
  - After a review found that the Authority section lets narrow-path items
    reach main at an adoption that follows a review that found nothing:
    「2a」, the narrow path resting on the owner's `/inv adopt` (item 7), and
    「1・3・4は推奨で」 (items 2, 3 and 5).
  - Told that a review found `stopped` would go with the state commands:
    「stoppedって前から消したはずなんだけどな」, then 「ok」 to removing the
    whole `state` command (item 5); after a review found that `stopped`
    keeps the idea row as an idea with a summary and a check of this Spec
    by the agent itself found the admission's own review gate: 「OK」 to
    removing the gate and to leaving out a guard against compaction during
    the check (item 4); told that `/inv stop` would not reach a main
    session: 「invstopなんて必要ない気がするが。」, so that `stopped` goes and
    its keeping of the idea row with it (item 5).
  - After a review found that `docs/specs/precondition-gate.md`, in a lane,
    lets an adoption follow a linked Spec's landing with no word of the
    owner: 「2・3・5は推奨で」 (items 2 and 5 and the Preconditions); after
    a later review found that a `/inv adopt` kept through that wait would
    start the adoption before the agent had acted on the landing: 「1am
    2OK」, a held `/inv adopt` not being kept (item 3); after the same
    finding came again: 「b」, item 2 saying the Spec is read to its last
    line in as many reads as that takes; after a review found that a
    failed guard lets a write through: 「はい」, 「ok」, 「a」 and 「a」 (item 10
    and `## Non-goals`).
  - Shown that adopted Specs reach tens of kilobytes:
    「そもそも数万くらいのspecを書くのが間違いな」,
    「バイト数上限を設けるべきだと思うわ。spec自体に」, then
    「いや20kdにして余裕を持たせよう。あとそもそもspec自体を今後作られるものがそれを超えたら別の場所を削除してとエラー検知するようにしたい. adoptの時とかではなく」
    (item 10); on whether the refusal also tells how a Spec is written:
    「書き方の規則とかもエラー文に書いた方が良いか。具体を書くな、例外を多く書いているということはspecの書き方を間違えている　みたいな？」,
    then 「ok. 20480で良さそう」 to the text of item 10, the limit of
    20,480 bytes, drafts alone being judged and a draft over the limit
    being cut but not grown; after a review found that text breaks
    `docs/specs/error-text.md` item 2: 「OK」 to the one sentence item 10
    now gives; after a review found that past reviews' temporary
    directories would no longer be removed: 「足してOK」 (item 5).
  - After a review found the refused adoption's message and a review
    running at the landing: 「というかreviewするのはinvestigate自身で、採用するもしないも自分じゃないの？何の話をしているんだ？」
    (item 2 keeps the question Outside as it stands), then 「OK」 (items 6,
    8 and 10 and the Preconditions).
- After a review that found again what it had found before:
  「ここまでくるとnarrative pathをやった方が良いかもしれないな」,
  「narrowpathでした。」, 「いや違います。 narrowpathでもう作り切る、という意味です。」,
  then `/inv narrow` and 「a」 to building the whole work as `## Narrow path`
  items; after a review found two next steps in the second text of item
  10: 「ok」 to keeping one; then 「a」, and 「ok」 to leaving the guard's failure to tool-approval
  (`## Non-goals`), and 「ok」 to naming no tool in a Test.
- The work but the decision unit of item 7 is on main: built as two
  narrow-path items, it was landed by the owner's decision in PR #973
  (merge 54b5e7f9), and the Supervisor was restarted on it
  (f-ah-20261210-002516); the lane writes that unit.
- The investigate agent stays after adoption as its lane's kept agent: it
  answers the lane's reviews and questions, makes its lane tests and amends
  the adopted Spec (`docs/specs/keep-investigate.md`).
- The owner asks the ChatGPT desktop app through the skill `chatgpt-app`
  when they want an outside view.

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

- No agent judges whether a hole overturns a premise or may be left.
- The check of item 2 does not name `chatgpt-app`.
- The work leaves as they are the lane's part of the kept agent
  (`harness/farm/lane_agent.py`), linked investigations
  (`scripts/investigation_links.py`), `merge`, `send`, `split`, the narrow
  path apart from item 7, `follow-up`, `amend`, `accept` and `lane-tests`.
- Which tool an agent runs on, and its settings, stay as they are.
- How the guard is run, and what its own failure lets through, is left to
  investigation tool-approval, which makes its judgment the Supervisor's
  (its items 1 and 2).

## Follow-ups
