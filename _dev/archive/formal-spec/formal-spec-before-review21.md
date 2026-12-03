# An investigation's reviews converge

## Scope

### The owner's words

Each entry quotes the owner and names the items that carry what was
decided.

- 2026-11-29, told that agent-harness has no property-based testing and no
  end-to-end tests: 「あらないのか。 reviewerは何をreviewしているんだって感じだな..」,
  then 「ideaに入れておいて. 多分specに,やるperperty 検証、e2eという２つの見出しを作ることになりそうだ」
  (the fourth and eleventh Follow-ups).
- 2026-11-30, the question this investigation started from:
  「barecheckで裏を探しているならそれこそ形式検証が相性良さそうだよね。spec自体を形式検証」.
  On 2026-12-03, after it had worked out a TLA+ model check in every
  investigation:
  「やっぱ形式検証はinvestigateごとにやるにしては重すぎるわ。なんだろうなぁ。本当に保守が必要になった時、みたいなオプションとして機能するのはありだが、普通はある程度のミスを許容するbarecheckだけ、の方が優れている気がする.」,
  then 「てことは形式検証に関しては完全dropしていいや。　で今回得たことを元に形式検証をいつか実装することをideaにしておいて」
  (`## Non-goals`, items 10 and 11, idea row t-ah-20261203-142429).
- 2026-12-02: 「最も本質的な課題といえば、bareの指摘が止まらないことでは、あるんだけどね。」,
  「形式検証にこだわる必要はないんだよな。　状態さえ十分かけたらいいというか。　証明し切ることが重要と言うわけではない」
  and 「質問リスト作るかぁみたいなのを以前考えたことがあった気がするんだよね」
  (idea row t-ah-20261119-181401), then 「OK」 (the aim, items 1 to 7).
- 2026-12-02, on the other matters of this investigation's idea row:
  「全部対応していいと思う」 (items 8 and 11, the fifth and sixth Follow-ups).
- 2026-12-02: 「てかlaneからbare agentをなくす。 あとfix reviewerの前？か？に形式検証を導入する + propertybasedtestingもする.」,
  then 「そうだね」 to a property-based test stage, and 「a」 to time limits
  on the tests it adds (the third and fourth Follow-ups).
- 2026-12-02: 「一度全てのbare(ここ1週間くらい？)を分析で詳細に振り分ける必要がある」
  ([M1], item 11); 「知らない鍵があるときに拒むかとかって条件分岐を十分カバーできていないと言う意味じゃないの？」
  and 「investigate agent自身が書いても良いんじゃない？」 (items 3 and 9).
- 2026-12-02: 「できるだけ専門用語を使うべき、なんだよな。フォーマット側は」 and
  「調べてから」, then 「OK」 after [M3] (items 1 and 5 to 7).
- 2026-12-02: 「aiのダメなところは指摘された部分だけを直すところだと明確にわかる」,
  「passage必要なのかなぁ」, 「なんで同じような文章が散財して記載されるのかな」
  and 「constraintsに同じ内容は１度しか書かない、必要な場合は引用する、と書こうか？」,
  then 「OK、全部おすすめで反映して」 (items 5, 6 and 9, and the form of this
  Spec).
- 2026-12-02: 「てかここだけ指摘が多すぎない？」, then 「OK」 to taking the
  lane's part out of this work ([M5], `## Non-goals`, the third to sixth
  Follow-ups).
- 2026-12-02: 「件数が云々とかじゃなくてだな　先にでないように全部考慮しておけよって話なんだよ」
  (item 9); 「決定はappendonlyって書いてなかったっけ？」, told that a
  decision is replaced by a new unit and a `supersedes` relation, then
  「OK」 to item 6's removals and item 10's relations.
- 2026-12-02: 「OK」 to keeping the Follow-ups that rest on no other words
  of the owner (the second and the seventh to tenth Follow-ups).
- 2026-12-02, told that d-ah-20261117-163326 removed a severity from every
  finding: 「正直どっちでもいいだろ、みたいな部分もあるっちゃあるんだよな。　これ人間が判断していたらキリがないだろって.でも私はgrade付けは本質的解決ではないから避けた。それは過去に記録している。」,
  then 「aで、全部反映して」 to marking a finding blocking by where it shows
  instead of by a grade (the aim, Terms, items 4 to 9).
- 2026-12-02: 「OK」 to the agent recording `changed`, `excluded` or
  `deferred` for a finding that does not block when it changes the Spec
  for it (item 9).
- 2026-12-03: 「docsをbare agentに見せない理由て過去の意思決定に引っ張られないため、なんだよね。逆にinvestigateは過去の意思決定を引っ張ってownerに判断してもらうみたいな」
  (the aim, Terms, items 6, 9 and 10).
- 2026-12-03: 「aで、全部おすすめで反映して」 to the agent asking about a
  finding that does not block only when its settlement changes what the
  owner gets (item 9).
- 2026-12-03: 「両方aで、全部おすすめで反映して」 to one turn for the first
  review, accepting what it misses (the checklist answers, [M8]).
- 2026-12-03: 「OK」 to the wording of the checklist's questions, shown one by
  one for the characteristics, and to what counts as a finding (items 1 and
  6, [M7]).
- 2026-12-03: 「OK」 to the difference by sentences and to the owner's `kept`
  as the way to end the rounds (the aim, Terms, items 6 and 7, [M8]).
- 2026-12-03: 「OK」 to following main's model-choice and settled (items 7 to
  9, [M2], the table "The review", the second Follow-up) and to `kept` after
  another disposition (table "Disposition of a finding", [M4]).

### Aim

An investigation's reviews converge: each judges the Spec against one fixed
checklist, and after the first review only a finding in what the Spec
changed since the previous review holds up adoption until the owner
decides on it. A script tells which findings do from where they show; no
agent grades them (d-ah-20261117-163326). The owner can end the rounds at
any time: once each blocking finding of the latest review is `kept`, the
Spec it read is adopted without another (item 7). The review is given no
past finding and no decision unit, so that none sways it; the investigate
agent brings past decisions to the owner instead. What a design does in
each state is written in state transition tables, whose gaps a script
refuses before the review. What both miss is accepted.

### Terms

- the *checklist*: the one of item 1;
- the *investigation's directory*: `_dev/explore/NAME/` of the main
  checkout, which holds `status.json` and `bare-history.json` today;
- the *current Spec*: the Spec as `scripts/investigate.py` renders it for
  review today (`review_spec`: the template's Constraints and the commit
  gate's path rewrite applied), as it is when a command reads it;
- a *snapshot*: the text of the current Spec that `checking` read (item 4)
  and keeps, for the review it starts, as `snapshots/RUN.md` in the
  investigation's directory, RUN being the `run` number the review's entry
  will carry: one more than the number of entries of `bare-history.json`,
  read under the lock, as `bare` numbers runs today ([M2]), with one review
  running at a time (`running`, item 4); a review that appends no entry
  leaves its snapshot to be replaced by the next review's;
- a *completed review*: one that appended to `bare-history.json` an entry
  carrying the fields of item 8, which only entries written after this work
  lands carry; the latest completed review is the last such entry. A review
  that fails its three attempts, or whose `bare` choice is refused ([M2]),
  appends none; as today, it records `failed` as the state of the `bare`
  record in `status.json` and sets the investigation's `state` there to
  `idle`;
- a *delivered* finding: one of a completed review that item 6 does not
  drop;
- a *finding id*: `RUN.N`, where RUN is the entry's `run` number and N
  the finding's one-based position among the entry's delivered findings;
- a *disposition*: what was done about a delivered finding: `changed` (the
  Spec was changed for it), `excluded` (settled in `## Non-goals`),
  `deferred` (moved to `## Follow-ups`) or `kept` (the owner decided the
  Spec stays as it is);
- the *difference* of a review: what its snapshot changed since the snapshot
  of the last completed review before it, found by comparing their words, a
  word being a run of characters other than spaces and line breaks, so that
  re-wrapping changes nothing. It holds each sentence with a word that is
  added, or a word next to a place where words are removed. A sentence ends
  at a word other than a list number that ends with `.`, `:` or `;`, and at
  the end of a list item, table row, heading or paragraph. A review has no
  difference, and is a *first* review, when no completed review comes before
  it, either snapshot is missing, or the two differ in no word, as when the
  Spec was changed for a finding and then changed back;
- a *blocking* finding: a delivered finding of a first review, or one with
  a passage inside its review's difference. Item 6 marks each.

### The investigation

1. **The checklist.** A new `harness/barecheck/reference/checklist.md` holds
   the opening paragraph and the two lists below, under `## Characteristics`
   and `## Content items`, word for word and in this order, each line `-
   **LABEL** (SOURCE): QUESTION`. `scripts/investigate.py` gives it to the
   investigate agent in its brief, `harness/barecheck/scripts/bare.py` gives
   it to the review, and `scripts/todo_v3.py` reads the content items'
   labels and order from it; each refuses the operation that reads it when
   it cannot read the file in that form. The labels are those of the sources
   ([M3]), the INCOSE guide's C7 being `Verifiable/Validatable` there; the
   questions are in the harness's own words, as [M3]'s sources do not give
   the standard's.

   The opening paragraph:

   > A finding answers a question under Characteristics with no, or shows
   > that the Spec's answer to a question under Content items disagrees with
   > the rest of the Spec or leaves out what the rest of the Spec names. It
   > names one concrete case and what goes wrong in it; for a broken writing
   > rule or a false statement, the case is the passage itself. A preference
   > for another design, a detail that changes no outcome, and what
   > `## Non-goals` or `## Follow-ups` holds are not findings.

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

   Content items, which each Spec answers (item 2):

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
   - **Stickiness** (SRE Design Review Checklist): What that exists or is
     running does the work change or leave as it is, and what of it is hard
     to undo?
   - **Alternatives considered** (SRE Design Review Checklist): Which other
     designs were considered, and why was each not taken?
   - **Quality characteristics** (ISO/IEC 25010:2023): Which items serve
     each of functional suitability, performance efficiency, compatibility,
     interaction capability, reliability, security, maintainability,
     flexibility and safety, or why does it not apply?
   - **Verification** (29148 9.6): What can the repository's common check
     not show, and which Follow-up shows it?

2. **`## Checklist`.** A Spec's `## Checklist` holds only one list item `-
   **LABEL**: ANSWER` for each content item, in the order of item 1; an
   answer may go on over lines indented by two spaces, with no nested list
   or blank line. The form check runs where it runs today, in `checking` for
   a Spec no row holds and in `scripts/todo_v3.py admit` of a Spec not yet
   admitted; the work adds no other place it runs. An answer states the
   matter where no other part of the Spec does, refers to the items that
   state it, or says `Not applicable` and why. `scripts/todo_v3.py` accepts
   `Checklist` and `State transition table` among the headings a Spec holds
   (`AUTHORED_HEADINGS`); its Spec form check refuses a Spec without `##
   Checklist`, and one whose `## Checklist` leaves out, repeats, adds or
   reorders a label, leaves an answer empty, or holds anything else.
   `scripts/investigate.py start` writes into the new Spec, before its `##
   Constraints`, a `## Checklist` with every content item's label and empty
   answers.

3. **State transition tables.** A Spec whose work has states (a procedure, a
   life cycle, a lock, a queue, a retry, a record whose field moves through
   values) has a `## State transition table` section with one Markdown table
   for each state machine, each under its own `### NAME` heading, with
   exactly the columns `row`, `current state`, `event`, `condition`, `next
   state` and `action`. The rows of one current state and event either are
   one row with condition `—`, or end with a row whose condition is
   `otherwise`; the first row whose condition holds applies. The form check
   refuses a table where:
   - a column is missing, added or out of that order, or the table is not
     the only one under its `### NAME` heading;
   - a row id is not `T` and a number, or repeats one of the Spec;
   - a pair of a current state and an event, over the table's current states
     and the events its `event` column names other than `*` and `Other`, has
     no rows, or rows not of the form above; a row whose event is `*` covers
     every event with no rows of its own in that state;
   - a current state has neither an `Other` row, `Other` being the event
     that stands for everything the table does not name, nor a `*` row, or
     has both;
   - a next state is not a current state of the same table.
   A Spec whose work has no states says so under `System modes and states`.

4. **`state --name NAME checking`.** `scripts/investigate.py`, holding the
   investigation's directory lock for the whole call as it does today, reads
   the current Spec once and runs every check below on that text. It
   refuses, in this order, with reason `form`, `undisposed` (item 5),
   `running` or `unchanged`; otherwise it writes the text as the snapshot,
   replacing one left there (Terms), and starts the review of that snapshot,
   where today `bare` reads the Spec again when it starts. The `form`
   refusal names the checklist's path, and `undisposed` the `dispose`
   command. Table "The review" gives the review's life cycle. `unchanged`:
   the text equals the latest completed review's snapshot, and no blocking
   finding of that review is other than `kept` ([M4]); it does not apply
   when that snapshot is missing.

5. **Dispositions.** A new `scripts/investigate.py dispose --name NAME
   --finding ID --as WORD [--note TEXT]` records a disposition, with any
   note, following the table "Disposition of a finding" below. It waits for
   the investigation's directory lock (`scripts/investigation_lock.py`) and
   writes `bare-history.json` under it; `bare` reads, drops, marks and
   appends to it within one hold of the lock, where today it appends without
   the lock. Each writes the file whole to a temporary file and renames it
   into place, as `write_json` does today, and a command that finds the file
   malformed stops, naming it, and changes nothing. `dispose` refuses,
   naming it, a finding id the investigation has not delivered. `checking`
   is refused `undisposed` while a blocking finding of the latest completed
   review has no disposition, and names those findings; the refusal does not
   apply when that review's snapshot is missing, the next review then being
   a first one (Terms). A finding that does not block needs no disposition
   and may be given one.

6. **The review.** The "Investigation review" part of
   `harness/barecheck/reference/check.md` is replaced, and the file's
   opening paragraph says what the review is now sent; the part's search of
   the web for how comparable work is designed, and its request for every
   material choice the Spec leaves open, are removed, and it keeps no other
   web search than for the outside tools a Spec names; it keeps treating `##
   Non-goals` as settled and `## Follow-ups` as later work.
   - It is one fresh turn, whose prompt holds that part, the checklist,
     `SPEC_RULES` (item 9) and the snapshot, and, as today, no earlier
     finding, disposition or decision unit (d-ah-20261129-122617); nor does
     it hold the review's difference, which only the script uses.
   - It reports only what the checklist's opening paragraph counts as a
     finding. Each finding in `harness/barecheck/scripts/bare.py`'s
     investigation answer form carries the item's label and one or more
     passages it shows in, each the Spec's path, the line it starts on, and
     its text, which may span lines: for a contradiction, every place that
     takes part in it, and for a missing case, every place that should cover
     it. The form has no grade or severity, as today (d-ah-20261117-163326).
     An answer with a label the form does not name, a finding without a
     passage or a passage without text is unreadable, as a malformed answer
     is today.
   - It takes the state transition tables as settled, and reports instead a
     row that disagrees with the Spec's text and a state or event the text
     describes that a table leaves out. It checks the Spec's statements of
     outside tools and services against their current official
     documentation.
   - After the review, `scripts/investigate.py` drops a passage whose text
     is not text of the snapshot, any run of spaces, line breaks and
     indentation matching any other ([M6]), and a finding with no passage
     left, keeping both in the entry, undelivered; and marks whether each
     delivered finding blocks (Terms). A passage whose text the snapshot
     holds in several places stands at the one nearest the line the answer
     gives, and lies inside the difference when it overlaps a sentence the
     difference holds.
   - The findings sent to the agent's tab carry their ids and whether each
     blocks, and the message `scripts/investigate.py` sends with them says
     that the passages are places a concern shows, not the only ones to
     change, and that a finding that does not block needs no disposition,
     replacing its present text that tells the agent to use the passages to
     locate the text.

7. **Adoption.** `scripts/investigate.py adopt`, and `scripts/todo_v3.py
   admit` of a Spec not yet admitted, which today already requires
   `--investigation NAME`, refuse while a review runs (table "The review"),
   when the investigation has no completed review or the latest one's
   snapshot is missing or differs from the current Spec, and when a blocking
   finding of that review is not `kept`. These replace, in `admit`, today's
   requirement that the investigation's `state` in `status.json` be
   `completed`, the refusal of a `failed` review and the comparison with the
   latest review's `spec_sha256` (`require_completed_review`), and, in
   `adopt`, that comparison alone (`require_reviewed_spec`). `admit` commits
   the text it compared, so an edit made meanwhile is never admitted
   unreviewed. `skills/adopt/SKILL.md` names these refusals among the cases
   where adoption admits nothing.
   - `state --name NAME settled` (docs/specs/settled.md) compares today as
     `adopt` does, so it changes with it: it accepts whenever `adopt` would
     accept, a running review aside, also when the latest review failed, as
     after an edit whose review failed is taken back. Otherwise it refuses
     and names the agent's next step, the first that applies: after a failed
     review, reporting it, as today; while `checking` would be refused
     `undisposed`, the owner's decision on each finding it names, and
     `dispose`; else `checking`.
   - `scripts/investigate.py report` prints, besides the newest summary,
     every blocking finding of the latest completed review with its note,
     and every finding of every completed review that did not block or was
     dropped, with any disposition, so the owner reads them before `/adopt`.

8. **Each review is measured.** Each entry of `bare-history.json` records,
   beside its findings, which of them and of their passages were dropped,
   which block, and their dispositions, the review's start and end times,
   the Spec's size in lines and bytes, the `bare` choice the review ran on
   (provider, model and effort; [M2]) and the number of attempts.

9. **The investigate agent's instructions.** In `scripts/investigate.py`,
   `SPEC_RULES` gains: "State each fact once, in the item, table row or
   measurement it belongs to. Elsewhere, refer to it by its item number, row
   id or measurement label instead of restating it." `SPEC_RULES`, given to
   the investigate agent and to the review, also says what items 2 and 3
   require of a Spec no row holds yet, a part the review of a Spec a row
   holds is not given, as the form check does not judge it (item 2). The
   role tells the agent:
   - to answer every content item before its first `checking`, asking the
     owner those only the owner can answer;
   - before it offers the owner a choice, to look up the decision units of
     the repository that bear on it (`docs/decisions/units/`, read with
     agent-harness's `scripts/new_decision.py show`), to show the owner each
     with its reason, and to ask whether to keep or change it;
   - to decide on the safe side (refuse what is not known, read nothing
     malformed, stop and report when unsure) a case that a table it writes
     shows the Spec leaves undecided, and to ask the owner only when the
     choice changes what the owner gets; a blocking finding stays under the
     role's present rule that the owner decides first;
   - to put a finding that does not block to the owner only when settling it
     changes what the owner gets, and otherwise to decide itself whether to
     change the Spec for it, recording `changed`, `excluded` or `deferred`
     when it changes the Spec for it and no disposition when it does not;
   - to check each statement the Spec makes of the tree against the tree;
   - to treat a finding as a concern, not a place: after the owner decides
     on one, to reread the whole Spec and change every passage the decision
     touches, and, before each `checking`, to check the whole Spec against
     every item of the checklist and settle what it finds;
   - after the owner decides on a finding, to record its disposition, `kept`
     only on the owner's word with the owner's words quoted as its note. So
     the owner's answer that leaves a blocking finding as it is, which the
     role records nowhere today, is recorded as `kept`, and the Spec is not
     changed for it;
   - when `checking` refuses `undisposed`, to settle the findings it names
     and go on as the role says for `form`.

### Records

10. **Decision units.** The work records decision units, their provenance
    stating the measurements in words, for: items 1, 2 and 4 to 8
    (provenance: the owner's words, idea row t-ah-20261119-181401,
    docs/specs/review-recheck.md, [M1], [M2] and [M4]); item 3 (provenance:
    the owner's words and [M1]); that no Spec carries a formal model and
    nothing runs a model checker (provenance: the owner's words of
    2026-12-03, [M1] and idea row t-ah-20261203-142429); the `SPEC_RULES`
    sentence of item 9 (provenance: the owner's words and [M1]); and item
    9's look-up of decision units (provenance: the owner's words). Their
    relations, following
    `~/harness/agent-harness/harness/global/reference/governance-decisions.md`,
    include that item 6 supersedes d-ah-20261129-122641 (the review keeps
    its web search for comparable designs and its request for open choices)
    and is constrained by d-ah-20261129-122617 (the review reads no earlier
    findings or rulings); that the unit on formal models supersedes
    d-ah-20261105-190431 (a model for every Spec with steps or state), which
    no unit supersedes although docs/specs/spec-bare-check.md ended it; that
    items 7 and 9 partly supersede d-ah-20261202-180344 (the adoption of
    docs/specs/settled.md: what `settled` compares, and an answer that
    leaves a finding as it is recorded nowhere); that item 8 partly
    supersedes d-ah-20261129-122729 (nothing changes in how bare-check
    histories are kept) and is constrained by d-ah-20261203-003916 (a review
    runs the `bare` choice); and that items 5 to 7 are constrained by
    d-ah-20261117-163326 (findings carry no severity).

11. **This investigation's evidence is kept.** The lane commits under
    `_dev/archive/formal-spec/`, the owner's home path in them rewritten as
    `relativize_own_home` rewrites a Spec, from this investigation's
    worktree, which the lane uses (docs/specs/branch-lanes.md item 4):
    - `bare-findings/`, from `_dev/explore/bare-analysis/`: the
      classification of [M1], one record per finding with its kind, what
      could have settled it before the review, and the earlier finding it
      repeats, with a summary of each investigation;
    - `models/`, from `_dev/explore/formal-spec-model/`, TLC's metadata
      directories left out: the models of [M4], [M9] and [M11], and the
      other models, prototypes and logs idea row t-ah-20261203-142429 rests
      on, and the scripts and answers of [M7] (`reach/trial/`) and [M8]
      (`reach/difference/`);
    - `formal-spec-with-models.md`, from `_dev/explore/`: this Spec's text
      before formal verification was dropped, whose own labels the files of
      `models/` use.

### Disposition of a finding

Item 5's table, in item 3's form; "the review's snapshot" is the snapshot
the finding's review read.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T1 | open | `dispose --as changed` | the review's snapshot is missing | open | refuse: the review's snapshot is missing |
| T2 | open | `dispose --as changed` | the current Spec differs from the review's snapshot | changed | record the disposition and any note |
| T3 | open | `dispose --as changed` | otherwise | open | refuse: nothing was changed ([M4]) |
| T4 | open | `dispose --as excluded` | the review's snapshot is missing | open | refuse: the review's snapshot is missing |
| T5 | open | `dispose --as excluded` | the current Spec differs from the review's snapshot | excluded | record the disposition and any note |
| T6 | open | `dispose --as excluded` | otherwise | open | refuse: nothing was changed |
| T7 | open | `dispose --as deferred` | the review's snapshot is missing | open | refuse: the review's snapshot is missing |
| T8 | open | `dispose --as deferred` | the current Spec differs from the review's snapshot | deferred | record the disposition and any note |
| T9 | open | `dispose --as deferred` | otherwise | open | refuse: nothing was changed |
| T10 | open | `dispose --as kept` | a note that is not empty is given | kept | record the disposition and the note |
| T11 | open | `dispose --as kept` | otherwise | open | refuse: `kept` needs the owner's words |
| T12 | open | Other | — | open | refuse, naming the unknown word |
| T13 | changed | `dispose --as kept` | a note that is not empty is given | kept | record the disposition and the note in place of the earlier ones |
| T14 | changed | `dispose --as kept` | otherwise | changed | refuse: `kept` needs the owner's words |
| T15 | changed | * | — | changed | refuse: already disposed |
| T16 | excluded | `dispose --as kept` | a note that is not empty is given | kept | record the disposition and the note in place of the earlier ones |
| T17 | excluded | `dispose --as kept` | otherwise | excluded | refuse: `kept` needs the owner's words |
| T18 | excluded | * | — | excluded | refuse: already disposed |
| T19 | deferred | `dispose --as kept` | a note that is not empty is given | kept | record the disposition and the note in place of the earlier ones |
| T20 | deferred | `dispose --as kept` | otherwise | deferred | refuse: `kept` needs the owner's words |
| T21 | deferred | * | — | deferred | refuse: already disposed |
| T22 | kept | * | — | kept | refuse: already disposed |

When the owner later decides otherwise on a `kept` finding, the decision is
made in the Spec's text.

### The review

Item 4's review life cycle, in item 3's form. A review runs while the
process `checking` started for it, or its process group, lives, as
`checking` tells today (`bare_running`).

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T23 | none running | `checking` | every check of item 4 passes | running | write the text as the snapshot; start the review, which reads its `bare` choice and starts its first attempt |
| T24 | none running | `checking` | otherwise | none running | refuse with the first reason of item 4 that applies |
| T25 | none running | * | — | none running | nothing |
| T26 | running | `checking` | — | running | refuse with the first reason of item 4 that applies, `running` unless `form` or `undisposed` does |
| T27 | running | an attempt returns a readable answer | — | running | under the lock, drop and mark its findings and append its entry (items 5 and 6), and set the state of the `bare` record and the investigation's `state` in `status.json` to `completed`, as today; then send the findings to the agent's tab |
| T28 | running | the review's `bare` choice is refused before its first attempt ([M2]) | — | running | as T30 |
| T29 | running | an attempt ends without a readable answer | fewer than three attempts have ended | running | start the next attempt |
| T30 | running | an attempt ends without a readable answer | otherwise | running | record the review `failed` (Terms) and append no entry; then send the failure to the agent's tab, as today |
| T31 | running | the review's processes end | — | none running | nothing |
| T32 | running | Other | — | running | nothing |

### Checklist answers

This Spec's tables and answers sit inside Scope, because the form check of
today admits neither heading this work adds.

- **Assumptions and dependencies**: the tree at main `943536490`; the lane
  using this investigation's worktree (item 11).
- **External interfaces**: the standards and checklist of [M3]; the Claude
  and Codex calls of `harness/barecheck/scripts/bare.py` ([M2]).
- **System modes and states**: the tables "Disposition of a finding" and
  "The review"; items 4, 5 and 7 together, tried in [M4]. `checking`'s
  refusals are checks made in order within one call, not states.
- **Concurrency**: the agent's edits, `checking`, `dispose`, a running
  review and adoption act on the Spec, `status.json` and
  `bare-history.json`: the directory lock (items 4 and 5), the snapshot
  (item 4) and the one text `admit` reads (item 7).
- **Robustness**: items 4 to 7 and table "Disposition of a finding" (a
  missing snapshot), item 5 (a cut or malformed `bare-history.json`), item 6
  (an answer that is malformed or quotes what the Spec does not hold), item
  7 (a failed review whose edit is taken back), and table "The review" (a
  failed or killed review, and a refused `bare` choice).
- **Stickiness**: an investigation open when the work lands is refused
  `form` until its Spec has `## Checklist` (item 4). Its entries written
  before this work are no completed review, so its next review is a first
  one, every finding of which blocks, and adoption waits for a completed
  review. Its agent, briefed before, is not given item 9's instructions; the
  review, given `SPEC_RULES`, reports what its Spec lacks of items 2 and 3.
  An admitted Spec is neither changed nor refused, as the form check does
  not run at a readmission or a lane's start (item 2).
- **Alternatives considered**: formal verification, a TLA+ model of each
  Spec with interleaving actors that TLC passes before a review starts,
  which this investigation worked out and dropped on the owner's word for
  its weight, at the cost that a fault of order, crash or progress that the
  tables and the review miss reaches the lane (idea row
  t-ah-20261203-142429); a second, reconsidering turn of the review
  (docs/specs/review-recheck.md), in place of item 6's one turn; a review
  that reads the earlier findings, their dispositions and the difference,
  and so does not raise a settled finding again, dropped after the owner's
  words, at the cost that a settled finding can come back and that an
  incomplete change does not block when it shows only at places the Spec did
  not change; settling only the rule of item 1's opening paragraph and
  leaving the questions to the lane, whose wording would then decide what
  the review raises without the owner having seen it; several independent
  turns for the first review, their findings merged, which would cost as
  many times more, leave the owner more to decide, and miss less by an
  amount not measured, in place of which the Spec accepts that a fault the
  first review misses in text that does not change later does not hold up
  adoption ([M8]), its finding still going to the agent (item 9) and into
  `report` (item 7); findings without a passage, which an agent locates by
  searching anyway and which item 6's marking and text check need; grades
  `major` and `minor` given by the review, dropped after the owner's words,
  as d-ah-20261117-163326 had removed a severity from findings for depending
  on the agent's judgement; this work and the third to sixth Follow-ups as
  one work, split after [M5].
- **Quality characteristics**: functional suitability: items 1 to 7;
  performance efficiency: not applicable, as the work adds no step longer
  than reading a file before or after the review; compatibility: the
  Stickiness answer; interaction capability: the refusals of items 4, 5 and
  7, each naming its reason; reliability: items 4 to 6; maintainability: one
  checklist file read by every script (item 1); security, flexibility and
  safety: not applicable, as the work opens no access, adds no platform or
  setting and acts on no person or equipment.
- **Verification**: whether reviews converge shows only over later
  investigations (the first Follow-up); a live review, which the common
  check does not make, shows in the second.

### Measurements

All measured on this Mac on 2026-12-02 unless said otherwise; TLC is that of
TLA+ tools v1.7.4.

- [M1] The 462 findings of the bare checks of main-guard (runs 1 to 16),
  model-choice (1 to 26), multi-spec (1 to 11), settled (1 to 7) and
  formal-spec (1 and 2), all each had when the histories were copied for
  reading at 15:28 JST, each read and classified: 108 repeat an earlier
  finding of the same investigation, leaving 354. By kind, of the 354: an
  undecided design case 94, an outside tool's behaviour 80, ordering, crash
  or progress 48, a Spec writing rule 44, two places of the Spec
  contradicting each other 41, a fact of the tree 25, a passage read two
  ways 14, scope 8. Of the 94 undecided cases, about 34 lack the behaviour
  in some state or on some event and about 25 lack a branch for an input the
  rules do not name. New findings per run fell and never stayed at 0:
  model-choice's runs 19 to 26 raised 1 to 7 new findings and 1 to 5 repeats
  each, and main-guard's run 14 raised none new and 5 repeats. Over the four
  investigations other than formal-spec, the later half of each one's runs
  raised, of its new findings, contradictions 13% (11% in the earlier half),
  ordering 21% (11%) and rule breaks 16% (11%), and outside-tool facts 14%
  (26%). Most contradictions came from one fact stated in two sections that
  later drifted apart.
- [M2] At main `943536490`, `scripts/investigate.py::bare_check` reads the
  provider, model and effort of the `bare` role of
  `harness/config/models.toml`, as committed on the local main, when a
  review starts, whatever runtime the investigation's agent runs on, and
  records them as `choice` of the `bare` record
  (docs/specs/model-choice.md); a choice that is not offered is refused
  before any attempt and the review recorded `failed`.
  `harness/barecheck/scripts/bare.py::check_investigation` runs one fresh
  turn with no earlier findings, on Claude or on Codex. `bare-history.json`,
  which `scripts/investigate.py::bare` appends to, is read by no script of
  the tree but `bare`, which reads it only to append. `bare` numbers a run
  one more than the entries already there.
- [M3] Read on 2026-12-02: the table of contents and clause 3 of the
  ISO/IEC/IEEE 29148:2018 sample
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
  sections include "Alternatives considered", "Stickiness" and "Robustness"
  and none named for concurrency.
- [M4] A TLC model of items 4, 5 and 7 (three Spec texts, three edits, a
  review's findings abstracted to whether one blocks, which the model leaves
  open; 1,026 states, about a second), run on 2026-12-03 without `settled`
  and without a failed review, kept every adopted text reviewed and its
  blocking finding `kept`, and adopted the investigation once the edits
  stopped. Two variants each left it never adopted: with `unchanged`
  applying while a blocking finding is not `kept`, after such a finding is
  disposed `changed` and the Spec is reverted to the review's snapshot; and
  with `dispose` accepting `changed` on the review's snapshot, the owner
  disposing `changed` each time. A finding disposed `changed` could, once
  the Spec was reverted, be `kept` and the reviewed snapshot adopted without
  another review.
- [M5] The bare checks of this investigation, while its Scope also held the
  lane's part of the third to sixth Follow-ups, raised 13, 9, 22, 18, 13 and
  18 findings in its six runs, on a Spec of up to 5,310 words. After their
  first run, main-guard's raised 4 to 10 a run on a Spec of 4,030 words,
  multi-spec's 0 to 10 on 4,020 and settled's 1 to 7 on 1,938, each Spec's
  size being its latest.
- [M6] The passages of formal-spec's runs 6 to 8, 38 findings, were each
  found verbatim, within one line, on the line given, in the Spec that run
  read; the other investigations kept no copy of what each run read.
- [M7] On 2026-12-03 this investigation's agent read the 64 findings of its
  runs 7 to 17 against item 1's opening paragraph and questions: 61 would
  still be findings, so they keep what earlier reviews rightly raised and
  are not what makes findings fewer. The 3 that name no case in which
  something goes wrong are that nothing calibrates the grades then in the
  Spec, that [M1] stops at main-guard's run 16, and that the questions were
  not written out. Then five trial reviews ran with item 1's opening
  paragraph and questions, a review text this agent wrote from item 6, and
  the answer form with a label and passages: four on `claude-opus-5-5` (1 to
  6 minutes), of this Spec as its reviews 10, 18 and 19 read it, formal
  verification still in it, and of the admitted docs/specs/settled.md, and
  one on Codex's `gpt-6.2-sol` (4 minutes) of the latter. Both accepted the
  form, and every one of the 90 passages was literal text. They gave 12, 5,
  6, 2 and 9 findings, where today's review had given 11, 5 and 2 on the
  first three; by Terms, taking each as the review after the one before it,
  4, 0 and 3 of those on this Spec block. Of the 11 on the texts of reviews
  18 and 19, none repeats one today's review raised there, 10 led to changes
  of this Spec or were answered by the tree, and 1 asked for what Terms
  settles on purpose (a review after a mere re-wrapping is a first one). One
  of Codex's, under `Singular`, named no fault of the Spec. The question
  `System modes and states` then also named a model. So the new review finds
  no fewer concerns, and it is the difference that makes fewer hold up
  adoption.
- [M8] Measured on 2026-12-03. Of the 49 findings of this investigation's
  runs 8 to 10 and 13 to 18 (run 11's text was not kept, so runs 11 and 12
  could not be compared), 17 had their passage inside the review's
  difference (Terms), and 32 outside it: 1, 6, 3, 2, 2, 2, 1, 0 and 0 by
  run, of 10, 8, 11, 3, 5, 4, 2, 1 and 5 findings. Holding only the changed
  words the difference would have had 10 of them inside. It is one
  investigation, whose reviews ran as they do today.
- [M9] A TLC model of the lane's rounds with a test stage between writer and
  reviewer (163 states, under a second): an author that keeps failing its
  check keeps the lane running forever; a reviewer's edit of a stage test
  that no one takes back never reaches done; a test that does not stand for
  the code it names, missed by the reviewer, lets the lane end done with
  code that breaks the design. With the lane review modelled as a limit of 4
  rounds, every lane ends.
- [M10] `scripts/check.py` took 31 seconds.
- [M11] A TLC model of keeping a row's material when
  `harness/farm/row_material.py` removes it (59 states, under a second):
  when `closed-lanes` removes round directories without keeping them first,
  they are lost; when a copy is written in place and a run treats an
  existing copy as done, a crash leaves a partial copy and the rest is
  removed.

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
- The work does not change lanes: their rounds, outside check and tests,
  and what `harness/farm/row_material.py` keeps when it removes a row's
  material, stay as they are.
- No script judges whether a change settles the finding it is disposed
  for.
- The work adds no checklist answers or table to a Spec already admitted.

## Follow-ups

- Measure, over the first investigations reviewed after this work lands,
  the new and repeated findings of each run, the blocking and the dropped
  ones, and the runs until adoption, against [M1] and [M5].
- Confirm on the first investigation after this work lands a review and what
  its entry records (item 8).
- Take the bare agent out of the lane ([M9]).
- Have a stage before the lane's first fixing reviewer write property-based
  tests of the Spec's state transition tables, under time limits on those
  tests ([M9], [M10]).
- Keep what each lane round handed its workers and what they returned when
  `harness/farm/row_material.py` removes it ([M11]).
- Keep an investigation's `bare-history.json` and snapshots when
  `harness/farm/row_material.py` removes its directory, so the first
  Follow-up can read them ([M11]).
- Check by a script, before a review runs, each fact a Spec states about
  the tree: a path, a field, or what a script does, cited with its file
  and line.
- Check by a script, before a review runs, whether each lane a Spec's
  Preconditions rely on has landed.
- Check by a script, before a review runs, whether a Spec overrides a
  decision unit it does not name.
- Mark each Scope item with whether what it names exists, is new or is
  removed, in a form the Spec form check can check.
- Give the Spec form a heading for the end-to-end runs a lane makes of
  what it builds, and have lanes make them.
