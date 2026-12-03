# An investigation's review rounds end

## Scope

### The owner's words

Each entry quotes the owner and names what carries the decision.

- 2026-11-29, told that agent-harness has no property-based testing and no
  end-to-end tests:
  「ideaに入れておいて. 多分specに,やるperperty 検証、e2eという２つの見出しを作ることになりそうだ」
  (the third and tenth Follow-ups).
- 2026-11-30, the question this investigation started from:
  「barecheckで裏を探しているならそれこそ形式検証が相性良さそうだよね。spec自体を形式検証」.
  On 2026-12-03, after it had worked out a TLA+ model check in every
  investigation:
  「やっぱ形式検証はinvestigateごとにやるにしては重すぎるわ。なんだろうなぁ。本当に保守が必要になった時、みたいなオプションとして機能するのはありだが、普通はある程度のミスを許容するbarecheckだけ、の方が優れている気がする.」,
  then 「てことは形式検証に関しては完全dropしていいや。　で今回得たことを元に形式検証をいつか実装することをideaにしておいて」
  (`## Non-goals`, idea row t-ah-20261203-142429).
- 2026-12-02: 「最も本質的な課題といえば、bareの指摘が止まらないことでは、あるんだけどね。」
  (the aim); 「状態さえ十分かけたらいいというか。　証明し切ることが重要と言うわけではない」
  and, on 2026-12-03, 「残していいよ」 to the state transition tables (item 2);
  「質問リスト作るかぁみたいなのを以前考えたことがあった気がするんだよね」 (item 1, idea
  row t-ah-20261119-181401).
- 2026-12-02, on the other matters of this investigation's idea row:
  「全部対応していいと思う」 (item 7, the fourth and fifth Follow-ups).
- 2026-12-02: 「てかlaneからbare agentをなくす。 あとfix reviewerの前？か？に形式検証を導入する + propertybasedtestingもする.」,
  then 「そうだね」 to a property-based test stage, 「a」 to time limits on the
  tests it adds, and, as the lane's part drew most of the findings, 「OK」 to
  taking it out of this work (the third and fourth Follow-ups, [M4]);
  docs/specs/bare-scope.md has taken the bare agent out of the lane.
- 2026-12-02: 「できるだけ専門用語を使うべき、なんだよな。フォーマット側は」 and
  「調べてから」, then 「OK」 after [M2]; on 2026-12-03, 「OK」 to the questions'
  wording and to what counts as a finding (item 1).
- 2026-12-02: 「aiのダメなところは指摘された部分だけを直すところだと明確にわかる」,
  「なんで同じような文章が散財して記載されるのかな」 and
  「constraintsに同じ内容は１度しか書かない、必要な場合は引用する、と書こうか？」,
  then 「OK、全部おすすめで反映して」 (items 3 and 5).
- 2026-12-02: 「件数が云々とかじゃなくてだな　先にでないように全部考慮しておけよって話なんだよ」
  (item 5).
- 2026-12-02, told that d-ah-20261117-163326 removed a severity from every
  finding:
  「正直どっちでもいいだろ、みたいな部分もあるっちゃあるんだよな。　これ人間が判断していたらキリがないだろって.でも私はgrade付けは本質的解決ではないから避けた。それは過去に記録している。」
  (item 5, `## Non-goals`).
- 2026-12-03: 「docsをbare agentに見せない理由て過去の意思決定に引っ張られないため、なんだよね。逆にinvestigateは過去の意思決定を引っ張ってownerに判断してもらうみたいな」
  (items 3 and 5).
- 2026-12-03: 「そのスクリプト必要なくね?」 to a script that tells from where
  a finding shows whether it holds up adoption, then 「OK」 to dropping it
  (item 5, `## Non-goals`).
- 2026-12-03: 「作るスペックデカすぎる可能性ってあるの？」, then 「OK」 to leaving out
  every script that checks tables or answers, and the records of each review
  (`## Non-goals`, the second Follow-up).
- 2026-12-03, shown that almost every review had a finding worth a change
  and that the rule that only the text a review read is adopted turns each
  change into another review ([M3], [M6]), and shown d-ah-20261111-153313:
  「OK」 to adopting a Spec edited after its review and to repeating a review
  only on the owner's word; then 「できていい。」 to adopting after a later
  review failed, one having completed (the aim, items 4 and 5).

### Aim

An investigation's reviews no longer follow one another without end. One
review, by one fixed checklist, is required before adoption; the Spec may be
corrected after it and adopted without another, and a further review runs
only when the owner asks for it. What the agent and the review miss, and
what a correction gets wrong, is accepted.

### The investigation

1. **The checklist.** A new `harness/barecheck/reference/checklist.md` holds
   the opening paragraph and the two lists below, word for word, the lists
   under `## Characteristics` and `## Content items`.
   `scripts/investigate.py` puts the file's text into the investigate
   agent's brief, and `harness/barecheck/scripts/bare.py` into the prompt of
   an investigation's review. The labels are those of the sources ([M2]),
   except where the source is `harness`; the questions are in the harness's
   own words.

   The opening paragraph:

   > A finding answers a question under Characteristics with no. The
   > questions under Content items say what a Spec settles where the work has
   > it: one the work has and the Spec leaves open is a finding under
   > Complete, and a Spec need not say that one does not apply. A finding
   > names one concrete case and what goes wrong in it; for a broken writing
   > rule or a false statement, the case is the passage itself. A preference
   > for another design, the lack of a detail that changes no outcome, and
   > the absence of what `## Non-goals` excludes or `## Follow-ups` leaves for
   > later are not findings; a Scope that contradicts either section is one.

   Characteristics, judged over the whole Spec:

   - **Necessary** (29148 5.2.5): Do the owner's words, the aim or another
     item need each item?
   - **Appropriate** (29148 5.2.5): Does each item say how to build
     something only where the outcome depends on it?
   - **Unambiguous** (29148 5.2.5): Does each statement have one reading? A
     finding gives two readings and a case in which they differ.
   - **Complete** (29148 5.2.5, 5.2.6): Is the outcome settled for each
     state, event, input and failure the work can meet?
   - **Singular** (29148 5.2.5): Can each statement be told to be met or not
     as a whole, with no part met while another is not?
   - **Feasible** (29148 5.2.5, 5.2.6): Can each item be built with the
     tools and access the Spec names?
   - **Verifiable** (29148 5.2.5): Can something be observed that shows
     whether each item is met?
   - **Correct** (29148 5.2.5): Does the work, built as written, do what the
     aim and the owner's words say?
   - **Conforming** (29148 5.2.5): Does the Spec follow each of the Spec
     writing rules?
   - **Consistent** (29148 5.2.6): Can every two statements be met together?
   - **Comprehensible** (29148 5.2.6): Can a reader who knows nothing of the
     investigation tell from the Spec what each term and reference means?
   - **Able to be validated** (29148 5.2.6): Does the Spec say what will
     show, once the work is in use, whether it reached the aim?
   - **Factual** (harness): Is each statement about an outside tool or
     service true by its current official documentation? Statements about
     the repository are not judged.
   - **Stated once** (harness): Is each fact stated in one place only, and
     referred to from the others?

   Content items:

   - **Assumptions and dependencies** (29148 9.6): What must already hold or
     be in place that the work does not itself bring about?
   - **External interfaces** (29148 9.6): Which tools, services, standards
     and files from outside does the work read, call or write, and what does
     it rely on in each?
   - **System modes and states** (29148 9.5.10): Which parts of the work
     have states, and which table gives each?
   - **Concurrency** (harness): Which actors can act on the same state at
     the same time, and what keeps their steps from harming one another?
   - **Robustness** (SRE Design Review Checklist): What happens when a step
     fails, is killed, or meets missing or malformed input?
   - **Migration and rollback** (harness): What that exists or is running
     does the work change or leave as it is, and what of it is hard to undo?
   - **Alternatives considered** (SRE Design Review Checklist): Which other
     designs were considered, and why was each not taken?
   - **Quality characteristics** (ISO/IEC 25010:2023): Which of functional
     suitability, performance efficiency, compatibility, interaction
     capability, reliability, security, maintainability, flexibility and
     safety does the work affect, and how?
   - **Verification** (29148 9.6): What can the repository's common check
     not show, and which Follow-up shows it?

2. **State transition tables.** `SPEC_RULES` of `scripts/investigate.py`,
   the Spec writing rules given to the investigate agent and to the review,
   gains:

   > A Spec whose work keeps a state that a later step or another actor acts
   > on (a life cycle, a lock, a queue, a retry, a record whose field moves
   > through values) gives each state machine one Markdown table in Scope,
   > under its own `###` heading, with the columns `row`, `current state`,
   > `event`, `condition`, `next state` and `action`. Row ids are `T1`, `T2`
   > and on, each used once in the Spec, and the first row's current state
   > is the initial one. In every state, each event the table names, and any
   > other event, is covered by a row of its own or by a row whose event is
   > `*`, which stands for every event the state has no row of its own for.
   > Of the rows of one state and event, the first whose condition holds
   > applies, and the last one's condition is `otherwise`, or `—` when it is
   > the only one.

3. **The review.** The "Investigation review" part of
   `harness/barecheck/reference/check.md` is replaced, and the file's
   opening paragraph, which tells a reader of the file what the review is
   sent, names the checklist too. The review stays one fresh turn that reads
   the current Spec, `SPEC_RULES` and, now, the checklist, and no earlier
   finding or decision unit; its answer form does not change.
   - It reports only what the checklist's opening paragraph counts as a
     finding.
   - The part no longer asks for a search of the web for how comparable work
     is designed, or for every material choice the Spec leaves open. The web
     is used to check the Spec's statements of outside tools and services
     against their current official documentation.
   - It keeps treating `## Non-goals` as settled and `## Follow-ups` as
     later work.
   - The message `scripts/investigate.py` sends with the findings says that
     a passage is one place where the concern shows and not the only one to
     change, in place of its sentence that tells the agent to use the
     passages to locate the text.

4. **One completed review is enough.** `settled`, `adopt` and `admit` of a
   new Spec ask the same two things of an investigation's reviews: that one
   has completed, which is so when the investigation's `bare-history.json`
   holds an entry, as only a completed review appends one; and that none is
   running, as `bare_running` of `scripts/investigate.py` tells today. They
   no longer ask that the latest review completed, or that the Spec is the
   one it read: `require_reviewed_spec` of `scripts/todo_v3.py` is removed,
   with the comparison it makes for `settled_refusal` and `adopt` of
   `scripts/investigate.py` and for `require_completed_review` of
   `scripts/todo_v3.py`, and so are the refusals of the last and of
   `settled_refusal` by the investigation's `state` and by a failed `bare`
   record. The Spec admitted is the one in the investigation's worktree when
   `admit` reads it, and `admit` refuses one that breaks the Spec form, as
   today.
   - Each refuses when either is not so, `adopt` before it hands anything to
     the Supervisor. `settled` names the next step: while a review runs, to
     wait for its message; with none completed, to report a failed one to the
     owner, as today, and otherwise to run `checking`.
   - `checking` starts a review as today, also for a Spec edited after one,
     and still answers `unchanged` for the text the last completed review
     read.
   - `skills/adopt/SKILL.md`, and the copy of its text in
     `skills/adopt/scripts/script_ownership.json`, call the Spec admitted
     the investigation's Spec as it stands after a completed review, in
     place of its bare-checked Spec; so do the docstrings of
     `scripts/investigate.py` and `harness/farm/adopt.py`.
   - All this holds for an investigation already open when the work lands; its
     next review judges by the checklist, and its agent keeps the brief it was
     started with.

5. **The investigate agent's instructions.** `SPEC_RULES` also gains: "State
   each fact once, in the item, table row or measurement it belongs to.
   Elsewhere, refer to it by its item number, row id or measurement label
   instead of restating it." The role in `scripts/investigate.py` (`ROLE`)
   tells the agent:
   - before the first `checking`, and once after the changes it makes together
     for an answer of the owner, to check the whole Spec against every
     question of the checklist, and its statements of the tree against the
     tree, and to settle what it finds, asking the owner only what changes
     what the owner gets; what it changes in that check calls for no further
     one;
   - before it offers the owner a choice, to look up the decision units of
     the repository that bear on it (`docs/decisions/units/`, read with
     agent-harness's `scripts/new_decision.py show`), to show the owner each
     with its reason, and to ask whether to keep or change it;
   - to run `checking` by itself only for the investigation's first review,
     or when `settled` names it; for any other, only when the owner asks;
   - after a review, to change nothing until it has told the owner of every
     finding, asking for a decision on each whose settlement changes what
     the owner gets, among them each that would have the lane build
     something wrong or leave it unable to finish, and saying briefly of
     each other one whether it is right and what it will change for it;
   - then, once the owner has answered what was asked, or at once when
     nothing was, to make the changes decided and those for the other
     findings that are right, rereading the whole Spec and changing every
     passage a finding touches and not only the one it quotes, to tell the
     owner what it changed, and to set `settled`;
   - to recommend another review when the changes add an item or redesign
     one;
   - when a review fails after an earlier one completed, to tell the owner, with
     the failure, that the Spec can be adopted without it, and to set `settled`
     when the owner wants it not run again.

   Of the role's present text these go: that the comparison in `settled`
   decides whether a review is needed, and that a Spec changed since the
   last completed review reaches `checking`; that for a `[review] ` message
   the agent puts every point to the owner with the change it proposes; and
   that an exclusion the owner settles by answering a finding waits for the
   next edit, since an edit no longer costs a review: it is recorded in `##
   Non-goals` with the other changes.

### Records

6. **Decision units.** The work records one decision unit for each of the
   following, its provenance naming the owner's words and stating the
   measurements in words, and its relations following
   `~/harness/agent-harness/harness/global/reference/governance-decisions.md`:
   - the review judges by the checklist and looks for no comparable designs
     (items 1 and 3; [M1], [M5]): supersedes d-ah-20261129-122641, and is
     constrained by d-ah-20261129-122617 (the review reads no earlier
     findings or rulings) and d-ah-20261117-163326 (findings carry no
     severity);
   - state transition tables are a writing rule that no script checks (item
     2; [M1]);
   - one completed review is enough for adoption, a further one runs on the
     owner's word, and no script or record decides which findings hold up
     adoption (items 4 and 5; [M3], [M6]): partly supersedes
     d-ah-20261111-153313 (`/adopt` adopts only the Spec the latest bare
     check read; only the owner starts a check, which the first review no
     longer waits for), d-ah-20261129-163427 (the adoption of
     docs/specs/bare-redundancy.md: the agent starts a review whenever the
     Spec has changed) and d-ah-20261202-180344 (the adoption of
     docs/specs/settled.md: what `settled` asks of a review, and when an
     exclusion is recorded), and is constrained by d-ah-20261117-163326;
   - the agent shows the owner the decision units that bear on a choice
     (item 5);
   - a Spec states each fact once (item 5; [M1]);
   - no Spec carries a formal model and nothing runs a model checker ([M1],
     idea row t-ah-20261203-142429): supersedes d-ah-20261105-190431 (a
     model for every Spec with steps or state), which no unit supersedes
     although docs/specs/spec-bare-check.md ended it.

7. **This investigation's evidence is kept.** The lane, which uses this
   investigation's worktree (docs/specs/branch-lanes.md item 4), commits
   these of its `_dev/explore/` under `_dev/archive/formal-spec/`, the
   owner's home path in them rewritten as `relativize_own_home` rewrites a
   Spec:
   - `bare-analysis/`, the classification of [M1];
   - `formal-spec-model/`, TLC's metadata directories left out: the models,
     prototypes and logs of [M5] to [M7], [M9] and idea row
     t-ah-20261203-142429;
   - `formal-spec-with-models.md` and `formal-spec-before-review21.md`, the
     earlier texts of this Spec whose labels those files use.

### Alternatives considered

- Formal verification, a TLA+ model of each Spec with interleaving actors
  that TLC passes before a review starts: worked out, then dropped for its
  weight, at the cost that a fault of order, crash or progress that the
  tables and the review miss reaches the lane.
- Only the text a review read is adopted, as today, with the agent asking
  the owner only about the findings that matter: worked out, then dropped,
  as it would have ended the rounds at one of 24 reviews ([M6]). The cost of
  item 4 is that a fault a correction brings in reaches the lane, where,
  since docs/specs/bare-scope.md, only the writer and the fixing reviewer
  read.
- A script that lets only a finding in what the Spec changed since the
  previous review hold up adoption: worked out, then dropped, as where a
  finding shows does not tell whether it matters.
- A `## Checklist` in each Spec with an answer to every content item, and
  scripts that refuse a missing answer or a gap in a table: left out until
  use shows they are needed, at the cost that a gap the agent and the review
  miss stays.
- The review's search for comparable designs and its request for every
  choice the Spec leaves open: removed, as the second drew most findings and
  the first few ([M1]), at the cost that a design nobody in the
  investigation thought of is not raised.
- A review that reads the earlier findings and the owner's answers, a second
  turn that reconsiders the first, or several turns whose findings are
  merged: the first two go against d-ah-20261129-122617, at the cost that a
  settled finding can come back; the third costs as many times more and
  leaves the owner more to decide.

### Measurements

Made on this Mac on 2026-12-02 unless said otherwise.

- [M1] The 462 findings of the bare checks of main-guard (runs 1 to 16),
  model-choice (1 to 26), multi-spec (1 to 11), settled (1 to 7) and
  formal-spec (1 and 2), each read and classified: 108 repeat an earlier
  finding of the same investigation, leaving 354. By kind, of the 354: an
  undecided design case 94, an outside tool's behaviour 80, ordering, crash
  or progress 48, a Spec writing rule 44, two places of the Spec
  contradicting each other 41, a fact of the tree 25, a passage read two
  ways 14, scope 8. Of the 94 undecided cases, about 34 lack the behaviour
  in some state or on some event and about 25 lack a branch for an input the
  rules do not name. New findings per run fell and never stayed at 0. Most
  contradictions came from one fact stated in two sections that later
  drifted apart. By a keyword count on 2026-12-03, 263 of the 462 ask to
  settle a choice or premise the Spec leaves open, and 15 rest on how
  comparable work is designed.
- [M2] Read: the table of contents and clause 3 of the ISO/IEC/IEEE
  29148:2018 sample
  (https://cdn.standards.iteh.ai/samples/72089/62bb2ea1ef8b4f33a80d984f826267c1/ISO-IEC-IEEE-29148-2018.pdf),
  which give 5.2.5 "Characteristics of individual requirements", 5.2.6
  "Characteristics of a set of requirements", 9.5.10 "System modes and
  states" and 9.6's sections, among them "Assumptions and dependencies",
  "External interfaces" and "Verification"; the characteristics' names,
  which the sample leaves out, from secondary sources: a page
  (https://www.modernrequirements.com/?p=32595) naming eight of 5.2.5's
  nine, not `Conforming`, and 5.2.6's five, and a paper
  (https://arxiv.org/pdf/2401.16330) listing the INCOSE Guide to Writing
  Requirements of 2023's characteristics, C1 `Necessary` to C9 `Conforming`
  and C10 `Complete` to C15 `Correct`, C14 being `Able to be Validated`, the
  guide's own summary refusing an automated fetch (403); the nine
  characteristics of ISO/IEC 25010 from
  https://iso25000.com/en/iso-25000-standards/iso-25010, which does not name
  its edition, nine being the count of the 2023 edition (the 2011 edition
  has eight); and the USENIX SRE Design Review Checklist
  (https://usenix.org/sites/default/files/fall19_sre_checklist.pdf), whose
  sections include "Alternatives considered" and "Robustness" and none named
  for concurrency.
- [M3] At main `e671b0e30`, `settled_refusal` and `adopt` of
  `scripts/investigate.py`, and `require_completed_review` of
  `scripts/todo_v3.py`, compare the Spec's hash with that of the text the
  last completed review read (`require_reviewed_spec`) and read no finding.
  So any edit after a review, a correction for one of its findings included,
  needs another review before adoption.
- [M4] The bare checks of this investigation, while its Scope also held
  changes to the lane (the third and fourth Follow-ups and what
  docs/specs/bare-scope.md has since done), raised 13, 9, 22, 18, 13 and 18
  findings in its six runs, on a Spec of up to 5,310 words. After their
  first run, main-guard's raised 4 to 10 a run on a Spec of 4,030 words,
  multi-spec's 0 to 10 on 4,020 and settled's 1 to 7 on 1,938, each Spec's
  size being its latest.
- [M5] On 2026-12-03 this investigation's agent read the 64 findings of its
  runs 7 to 17 against item 1's questions and what then counted as a
  finding: 61 would still be findings. Then five trial reviews ran with them
  and a review text like item 3's: four on `claude-opus-5-5`, of this Spec
  as its reviews 10, 18 and 19 read it and of the admitted
  docs/specs/settled.md, and one on Codex's `gpt-6.2-sol` of the latter.
  They took 1 to 6 minutes and gave 12, 5, 6, 2 and 9 findings, where the
  review of today had given 11, 5 and 2 on the first three. So the checklist
  alone makes findings no fewer. The questions then were those of item 1 but
  for the wording of `System modes and states` and `Quality characteristics`
  and the label of `Migration and rollback`, and the opening paragraph then
  expected an answer to each content item in the Spec.
- [M6] On 2026-12-03 this investigation's agent read the findings of its
  runs 7 to 23 and of settled's runs 1 to 7, looking for runs none of whose
  findings changed what the owner gets or would have had the lane build
  something wrong: one of the 17 (run 19) and none of the 7. Of the 53
  findings of this investigation's runs 8 to 10 and 13 to 20, 18 had their
  passage in a sentence changed since the previous run.
- [M7] A model in TLA+, run with TLC v1.7.4, of the lane's rounds with a
  test stage between writer and reviewer (163 states, under a second): an
  author that keeps failing its check keeps the lane running forever; a
  reviewer's edit of a stage test that no one takes back never reaches done;
  a test that does not stand for the code it names, missed by the reviewer,
  lets the lane end done with code that breaks the design. With the lane
  review modelled as a limit of 4 rounds, every lane ends.
- [M8] `scripts/check.py` took 31 seconds.
- [M9] A model in TLA+, run with TLC v1.7.4, of keeping a row's material
  when `harness/farm/row_material.py` removes it (59 states, under a
  second): when `closed-lanes` removes round directories without keeping
  them first, they are lost; when a copy is written in place and a run
  treats an existing copy as done, a crash leaves a partial copy and the
  rest is removed.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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

- The work adds no formal verification: no Spec carries a TLA+, Quint or
  Alloy model, and no command runs a model checker (idea row
  t-ah-20261203-142429).
- The work adds no script that checks a Spec's tables or its answers to the
  checklist, and no heading to the Spec form.
- The work adds no grade, mark, label or disposition of a finding, and
  records nothing more of a review than today.
- Nothing tells the owner's `/adopt` that the agent is still editing the
  Spec.
- The work adds nothing that notices a review whose processes are killed.
- The work does not change lanes: their rounds and tests, and what
  `harness/farm/row_material.py` keeps when it removes a row's material,
  stay as they are.

## Follow-ups

- Measure, for the first investigations adopted after this work lands, the
  reviews until adoption and their findings against [M1] and [M4], before
  each one's row ends and its directory is removed, and the faults of its
  Spec its lane meets, so that the owner decides whether one review is
  enough.
- When those investigations keep showing gaps in state transition tables,
  have a script refuse such gaps before a review starts.
- Have a stage before the lane's first fixing reviewer write property-based
  tests of the Spec's state transition tables, under time limits on those
  tests ([M7], [M8]).
- Keep what each lane round handed its workers and what they returned when
  `harness/farm/row_material.py` removes it ([M9]).
- Keep an investigation's `bare-history.json` when
  `harness/farm/row_material.py` removes its directory, so that what its
  reviews found can still be read ([M9]).
- Check by a script, before a review runs, each fact a Spec states about the
  tree: a path, a field, or what a script does, cited with its file and
  line.
- Check by a script, before a review runs, whether each lane a Spec's
  Preconditions rely on has landed.
- Check by a script, before a review runs, whether a Spec overrides a
  decision unit it does not name.
- Mark each Scope item with whether what it names exists, is new or is
  removed, in a form the Spec form check can check.
- Give the Spec form a heading for the end-to-end runs a lane makes of what
  it builds, and have lanes make them.

## Execution notes

- Items 1 to 5 are in `harness/barecheck/reference/checklist.md` (new) and
  `check.md`, `harness/barecheck/scripts/bare.py`, `scripts/investigate.py`
  (`SPEC_RULES`, `ROLE`, `review_state`, `settled`, `adopt`),
  `scripts/todo_v3.py` (`require_completed_review`; `require_reviewed_spec`
  is removed), `harness/farm/adopt.py` and `skills/adopt/`. The checklist
  file holds the opening paragraph and the two lists only.
- Item 6: units d-ah-20261203-190206 (checklist review), -190207 (state
  tables), -190208 (one completed review), -190209 (past decisions shown),
  -190210 (stated once) and -190211 (no formal model), with relations
  r-ah-20261203-190209 to -190216.
- Item 7: 216 files under `_dev/archive/formal-spec/`. The 60 files left out
  are TLC's metadata, in the directories named `meta`, `meta-*`, `st`,
  `st<N>` and `st-*`.
- A review's process outlives the delivery of its message for a moment, so
  `settled` or `adopt` right after the message can be refused as a running
  review; the refusal of `settled` says to run it again.
- After a later review fails, `status.json` holds only the failed record, so
  `checking` starts a review even for the text the last completed one read, as
  before this work; keeping that hash would record more of a review.
- Verified by a disposable exercise of `settled`, `checking`, `adopt` and a
  real `admit` in a throwaway repository (no review run, running, failed,
  completed then failed, edited after the review, malformed or empty history).
  No test was added. No live review ran with the new text.
- Superseding d-ah-20261105-190431 turned the citation check red on idea row
  t-ah-20261203-142429. On the controller's answer, `docs/rows/20261203-190521.json`
  is a new state record of that row whose only change names the successor
  beside the citation (f-ah-20261203-190354).
