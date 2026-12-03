# formal-spec

## Scope

### The owner's words

Each entry quotes the owner and names the items that carry what was
decided.

- 2026-11-29, told that agent-harness has no property-based testing and no
  end-to-end tests: 「あらないのか。 reviewerは何をreviewしているんだって感じだな..」,
  then 「ideaに入れておいて. 多分specに,やるperperty 検証、e2eという２つの見出しを作ることになりそうだ」
  (the fourth and eleventh Follow-ups).
- 2026-11-30: 「barecheckで裏を探しているならそれこそ形式検証が相性良さそうだよね。spec自体を形式検証」
  and 「新しく作ったbareってめっちゃ懸念を示すけど、それを検証できないのがネックなのかもね。」
- 2026-12-01: 「先に形式検証導入のinvestigateする必要があるかもな。」
- 2026-12-02: 「bareが指摘する必要がない、けどproperty basedであれば,必ず条件式を総当たりみるでしょ?てことはその分を,bareの指摘の前に全て考慮することができるはずだよな。で、specとは分けて書く。specには、形式検証で保証されているとかく。」;
  on reinstating the model check docs/specs/spec-bare-check.md removed:
  「コードの欠陥、ではなくspecだから問題なさそうだ。」 (items 4, 5).
- 2026-12-02, on the other matters of this investigation's idea row:
  「全部対応していいと思う」 (items 9, 13, the fifth and sixth Follow-ups).
- 2026-12-02: 「てかlaneからbare agentをなくす。 あとfix reviewerの前？か？に形式検証を導入する + propertybasedtestingもする.」,
  then 「そうだね」 to a property-based test stage, and 「a」 to time limits
  on the tests it adds (the third and fourth Follow-ups).
- 2026-12-02: 「このbarecheck自体も先に形式検証でできるだけ減らした状態にしておこうぜ」
  ([M4], [M7], [M9]); 「最初のcheckingでは確実にやるが、それ以降どうするかって感じなんだよね」
  (item 5).
- 2026-12-02: 「一度全てのbare(ここ1週間くらい？)を分析で詳細に振り分ける必要がある」
  ([M10], item 13); 「知らない鍵があるときに拒むかとかって条件分岐を十分カバーできていないと言う意味じゃないの？」
  and 「investigate agent自身が書いても良いんじゃない？」 (items 3, 10).
- 2026-12-02: 「形式検証にこだわる必要はないんだよな。　状態さえ十分かけたらいいというか。　証明し切ることが重要と言うわけではない」,
  「最も本質的な課題といえば、bareの指摘が止まらないことでは、あるんだけどね。」
  and 「質問リスト作るかぁみたいなのを以前考えたことがあった気がするんだよね」
  (idea row t-ah-20261119-181401), then 「OK」 (the aim, items 1 to 8).
- 2026-12-02: 「できるだけ専門用語を使うべき、なんだよな。フォーマット側は」 and
  「調べてから」, then 「OK」 after [M12] (items 1, 6 to 8).
- 2026-12-02: 「結局形式検証は使うべきなんでしたっけ？」, then 「OK」 after [M13]
  (items 1, 4, 7, 8).
- 2026-12-02: 「aiのダメなところは指摘された部分だけを直すところだと明確にわかる」,
  「passage必要なのかなぁ」, 「なんで同じような文章が散財して記載されるのかな」
  and 「constraintsに同じ内容は１度しか書かない、必要な場合は引用する、と書こうか？」,
  then 「OK、全部おすすめで反映して」 (items 6, 7, 10, and the form of this
  Spec).
- 2026-12-02: 「てかここだけ指摘が多すぎない？」, then 「OK」 to taking the
  lane's part out of this work ([M14], `## Non-goals`, the third to sixth
  Follow-ups) and to a script checking the earlier finding a finding claims
  to raise again, since dropped (the first entry of 2026-12-03); then
  「aで、全部おすすめで反映して」 to that review's other changes (items 4, 5,
  7, 9, 11, `## Non-goals`, the third and fourth Follow-ups).
- 2026-12-02: 「件数が云々とかじゃなくてだな　先にでないように全部考慮しておけよって話なんだよ」
  (item 10); 「決定はappendonlyって書いてなかったっけ？」, told that a
  decision is replaced by a new unit and a `supersedes` relation, then
  「OK」 to item 7's removals and item 12's relations.
- 2026-12-02: 「OK」 to keeping the Follow-ups that rest on no other words
  of the owner (the second and the seventh to tenth Follow-ups).
- 2026-12-02, told that d-ah-20261117-163326 removed a severity from every
  finding: 「正直どっちでもいいだろ、みたいな部分もあるっちゃあるんだよな。　これ人間が判断していたらキリがないだろって.でも私はgrade付けは本質的解決ではないから避けた。それは過去に記録している。」,
  then 「aで、全部反映して」 to marking a finding blocking by where it shows
  instead of by a grade, and to that review's other changes (the aim,
  Terms, items 4 to 12, the tables, the checklist answers, [M3], [M10],
  [M11], [M13] and the first and second Follow-ups).
- 2026-12-02: 「OK」 to the agent recording `changed`, `excluded` or
  `deferred` for a finding that does not block when it changes the Spec
  for it (item 10); then 「aで、全部おすすめで反映して」 to refusing a pass
  that reached no state or took an action no times, and to the eleventh
  review's other changes (Terms, items 1, 5, 6, 10 and 12, the table
  "TLC's process group", the checklist answers, [M3] and [M12]).
- 2026-12-03: 「docsをbare agentに見せない理由て過去の意思決定に引っ張られないため、なんだよね。逆にinvestigateは過去の意思決定を引っ張ってownerに判断してもらうみたいな」
  (the aim, Terms, items 7, 10 and 12).
- 2026-12-03, on a progress property whose condition is never reached:
  「pはどのくらい起きるんだい？そもそも起きさせないための制御スクリプトを用意する、みたいなのも考えられるけどね」
  (items 4 and 5, [M16]); then 「OK、全部おすすめで反映して」 to both
  entries' changes and to the twelfth review's others (items 4, 5 and 8).
- 2026-12-03: 「aで、全部おすすめで反映して」 to a script refusing a set of
  fewer than two actors, with no judgement of whether bounds are large
  enough otherwise (items 4, 5 and 7, `## Non-goals`, [M17]), and to the
  thirteenth review's other changes (Terms, items 4, 5 and 8).
- 2026-12-03: 「aで、全部おすすめで反映して」 to the agent asking about a
  finding that does not block only when its settlement changes what the
  owner gets (item 10), and to the fourteenth review's other changes (items
  2, 4 and 5, [M3], [M17] and [M18]).
- 2026-12-03: 「両方aで、全部おすすめで反映して」 to one turn for the first
  review, accepting what it misses (the checklist answers, [M22]), and to a
  limit for each configuration in place of one for the whole model check
  (item 5), and to the fifteenth review's other changes (items 4, 5, 10 and
  11, the table "TLC's process group").
- 2026-12-03: 「OK、全部おすすめで反映して」 to keeping d-ah-20261105-190431's
  safety properties besides progress (items 4, 5 and 7, [M20]), and to the
  sixteenth review's other change (the table "TLC's process group").
- 2026-12-03: 「OK」 to the wording of the checklist's questions, shown one by
  one for the characteristics, and to what counts as a finding (items 1 and
  7, [M21]).
- 2026-12-03: 「OK」 to the eighteenth review's changes: the difference by
  sentences, refusing a safety property whose condition never holds, the
  owner's `kept` as the way to end the rounds, and the others (the aim,
  Terms, items 4, 5 and 7, and [M22]).
- 2026-12-03: 「OK」 to the changes after the nineteenth review: those that
  follow main's model-choice and settled (items 8 to 10, [M11], the table
  "The review", the second Follow-up), `kept` after another disposition
  (table "Disposition of a finding"), and the others a trial of the new
  review led to (Terms, items 5 to 7 and 10, [M21]).

### Aim

An investigation's reviews converge: each judges the Spec against one fixed
checklist, and after the first review only a finding in what the Spec
changed since the previous review holds up adoption until the owner
decides on it. A script tells which findings do from where they show; no
agent grades them (d-ah-20261117-163326). The owner can end the rounds at
any time: once each blocking finding of the latest review is `kept`, the
Spec it read is adopted without another (item 8). The review is given no
past finding and no decision unit, so that none sways it; the investigate
agent brings past decisions to the owner instead. What a design does in
each state is settled before the review by a state transition table and,
where state machines or actors interact, by a TLA+ model.

### Terms

- the *checklist*: the one of item 1;
- the *investigation's directory*: `_dev/explore/NAME/` of the main
  checkout, which holds `status.json` and `bare-history.json` today;
- the *model directory*: `docs/specs/NAME/` of the checkout holding the
  Spec (item 4);
- the *current files*: the Spec as `scripts/investigate.py` renders it for
  review today (`render_spec`: the template's Constraints and the commit
  gate's path rewrite applied) and the files of the model directory with
  the same path rewrite (`relativize_own_home`) applied, as they are when a
  command reads them;
- a *snapshot*: a copy of the current files that `checking` takes (item 5)
  and keeps, for the review it starts, as `snapshots/RUN/` in the
  investigation's directory, RUN being the `run` number the review's entry
  will carry: one more than the number of entries of `bare-history.json`,
  read under the lock, as `bare` numbers runs today ([M3]), with one review
  running at a time (`running`, item 5); a review that appends no entry
  leaves its snapshot to be replaced by the next review's;
- a *completed review*: one that appended to `bare-history.json` an entry
  carrying the fields of item 9, which only entries written after this work
  lands carry; the latest completed review is the last such entry. A review
  that fails its three attempts, or whose `bare` choice is refused ([M11]),
  appends none; as today, it records `failed` as the state of the `bare`
  record in `status.json` and sets the investigation's `state` there to
  `idle`;
- a *delivered* finding: one of a completed review that item 7 does not
  drop;
- a *finding id*: `RUN.N`, where RUN is the entry's `run` number and N
  the finding's one-based position among the entry's delivered findings;
- a *disposition*: what was done about a delivered finding: `changed` (the
  Spec was changed for it), `excluded` (settled in `## Non-goals`),
  `deferred` (moved to `## Follow-ups`) or `kept` (the owner decided the
  Spec stays as it is);
- the *difference* of a review: what its snapshot changed since the snapshot
  of the last completed review before it, found by comparing the Spec's
  words, a word being a run of characters other than spaces and line breaks,
  so that re-wrapping changes nothing, and each model file's lines with
  their indentation, which has meaning in TLA+. It holds each sentence of
  the Spec with a word that is added, or a word next to a place where words
  are removed, and each line of a model file that is added or next to a
  place where lines are removed; a file only the later snapshot has is added
  whole. A sentence ends at a word other than a list number that ends with
  `.`, `:` or `;`, and at the end of a list item, table row, heading or
  paragraph. A review has no difference, and is a *first* review, when no
  completed review comes before it, either snapshot is missing, or the two
  differ in no word of the Spec, no line of a model file and no file, as
  when the Spec was changed for a finding and then changed back;
- a *blocking* finding: a delivered finding of a first review, or one with
  a passage inside its review's difference. Item 7 marks each.

### The investigation

1. **The checklist.** A new `harness/barecheck/reference/checklist.md`
   holds the opening paragraph and the two lists below, under
   `## Characteristics` and `## Content items`, word for word and in this
   order, each line `- **LABEL** (SOURCE): QUESTION`.
   `scripts/investigate.py` gives it to the investigate agent in its
   brief, `harness/barecheck/scripts/bare.py` gives it to the review, and
   `scripts/todo_v3.py` reads the content items' labels and order from it;
   each refuses the operation that reads it when it cannot read the file in
   that form. The labels are those of the sources ([M12]), the INCOSE
   guide's C7 being `Verifiable/Validatable` there; the questions are in
   the harness's own words, as [M12]'s sources do not give the standard's.

   The opening paragraph:

   > A finding answers a question under Characteristics with no, or shows
   > that the Spec's answer to a question under Content items disagrees with
   > the rest of the Spec or leaves out what the rest of the Spec names. It
   > names one concrete case and what goes wrong in it; for a broken writing
   > rule or a false statement, the case is the passage itself. A preference
   > for another design, a detail that changes no outcome, and what
   > `## Non-goals` or `## Follow-ups` holds are not findings.

   Characteristics, judged over the whole Spec:

   - **Necessary** (29148 5.2.5): Do the owner's words, the aim or another item
     need each item?
   - **Appropriate** (29148 5.2.5): Does each item say how to build something
     only where the outcome depends on it?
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
   - **Able to be validated** (29148 5.2.6): Does the Spec say what will show,
     once the work is in use, whether it reached the aim?
   - **Factual** (harness): Is each statement about an outside tool or service
     true by its current official documentation? Statements about the
     repository are not judged.
   - **Stated once** (harness): Is each fact stated in one place only, and
     referred to from the others?

   Content items, which each Spec answers (item 2):

   - **Assumptions and dependencies** (29148 9.6): What must already hold or
     be in place that the work does not itself bring about?
   - **External interfaces** (29148 9.6): Which tools, services, standards and
     files from outside does the work read, call or write, and what does it
     rely on in each?
   - **System modes and states** (29148 9.5.10): Which parts of the work have
     states, and which table or model gives each?
   - **Concurrency** (harness): Which actors can act on the same state at the
     same time, and what keeps their steps from harming one another?
   - **Robustness** (SRE Design Review Checklist): What happens when a step
     fails, is killed, or meets missing or malformed input?
   - **Stickiness** (SRE Design Review Checklist): What that exists or is
     running does the work change or leave as it is, and what of it is hard
     to undo?
   - **Alternatives considered** (SRE Design Review Checklist): Which other
     designs were considered, and why was each not taken?
   - **Quality characteristics** (ISO/IEC 25010:2023): Which items serve each
     of functional suitability, performance efficiency, compatibility,
     interaction capability, reliability, security, maintainability,
     flexibility and safety, or why does it not apply?
   - **Verification** (29148 9.6): What can the repository's common check not
     show, and which Follow-up shows it?

2. **`## Checklist`.** A Spec's `## Checklist` holds only one list item `-
   **LABEL**: ANSWER` for each content item, in the order of item 1; an
   answer may go on over lines indented by two spaces, with no nested list
   or blank line. The form check runs where it runs today, in `checking` for
   a Spec no row holds and in `scripts/todo_v3.py admit` of a Spec not yet
   admitted; the work adds no other place it runs. An answer states the
   matter where no other part of the Spec does, refers to the items that
   state it, or says `Not applicable` and why. `scripts/todo_v3.py` accepts
   `Checklist`, `State transition table` and `Model` among the headings a
   Spec holds (`AUTHORED_HEADINGS`); its Spec form check refuses a Spec
   without `## Checklist`, and one whose `## Checklist` leaves out, repeats,
   adds or reorders a label, leaves an answer empty, or holds anything else.
   `scripts/investigate.py start` writes into the new Spec, before its `##
   Constraints`, a `## Checklist` with every content item's label and empty
   answers.

3. **State transition tables.** A Spec whose work has states (a procedure,
   a life cycle, a lock, a queue, a retry, a record whose field moves
   through values) has a `## State transition table` section with one
   Markdown table for each state machine, each under its own `### NAME`
   heading, with exactly the columns `row`, `current state`, `event`,
   `condition`, `next state` and `action`. The rows of one current state
   and event either are one row with condition `—`, or end with a row
   whose condition is `otherwise`; the first row whose condition holds
   applies. The form check refuses a table where:
   - a column is missing, added or out of that order, or the table is not
     the only one under its `### NAME` heading;
   - a row id is not `T` and a number, or repeats one of the Spec;
   - a pair of a current state and an event, over the table's current
     states and the events its `event` column names other than `*` and
     `Other`, has no rows, or rows not of the form above; a row whose
     event is `*` covers every event with no rows of its own in that
     state;
   - a current state has neither an `Other` row, `Other` being the event
     that stands for everything the table does not name, nor a `*` row,
     or has both;
   - a next state is not a current state of the same table.
   A Spec whose work has no states says so under `System modes and
   states`.

4. **TLA+ models.** A Spec carries a TLA+ model when its `Concurrency`
   answer names actors that act on shared state with steps that can
   interleave, or when its work has two or more state machines where one's
   events or conditions depend on another's state ([M6], [M13]).
   - The investigate agent writes it in the model directory beside
     `docs/specs/NAME.md`: modules `X.tla` and TLC configurations `X.cfg`,
     one configuration for each protocol independent of the others. Module
     names are TLA+ identifiers ([M1]). Variants tried while writing it stay
     under the worktree's `_dev/explore/`, and so do the actions only they
     take, which the check would find taken no times (item 5).
   - The module states, as comments, each assumption it makes where the Spec
     is silent. A model of a design that ends has a step that leaves every
     variable unchanged once it has ended, since TLC reports a deadlock
     otherwise ([M3]). Each configuration checks at least one progress
     property, for a design that ends that it ends, and at least one safety
     property, an `INVARIANT` or a `PROPERTY` of the form `[][A]_v` below;
     the safety properties state what the Spec's text says must always or
     must never be (d-ah-20261105-190431, [M20]). Each configuration names
     the behaviour it checks by `SPECIFICATION`, with a formula whose
     fairness lets that progress happen, since TLC checks `INIT` and `NEXT`
     with no fairness, under which a progress property fails ([M3]).
   - A `SPECIFICATION` ID is defined in `X.tla` as
     `ID == Init /\ [][Next]_v`, v an identifier, followed by one or more
     `/\ WF_v(A)` or `/\ SF_v(A)`, with no comment inside
     the definition. A binder `\A x \in S :` may come before any of these
     `WF_v` and `SF_v` and covers all after it.
   - Actors of one kind, of which the design can have several at once, are
     the elements of a set S, an identifier that is a `CONSTANT` or is
     defined without any variable, as an `ASSUME` needs (item 5, [M19]).
     `Next`, defined in `X.tla`, binds their actions by `\E x \in S :` in
     its own definition, whether or not they have fairness; an `\E` there
     and a binder of the `SPECIFICATION` name no other sets, a choice of a
     value being bound inside an action. An actor of which the design has
     only one is written without a binder.
   - A `PROPERTY` ID is defined in `X.tla` as `ID == ` and one of the forms
     below, with no comment inside the definition, so that a script can
     read the condition its progress depends on:
     - `ID_When ~> ID_Then`, progress owed from each state where `ID_When`
       holds;
     - `<>ID_Then`, `[]<>ID_Then` or `<>[]ID_Then`, progress owed from the
       start;
     - `[][A]_v`, v an identifier, which states no progress but that every
       step is an A or leaves v as it is.

     `ID_When` and `ID_Then` are state predicates. The first two are the
     progress properties. Binders `\A x \in S :` may come before these
     two, and `ID_When` and `ID_Then` may then take arguments; what holds of
     each actor's steps is written `[][\A x \in S : A]_v`, as TLC refuses a
     binder before `[][A]_v` ([M22]).
   - An `INVARIANT` ID is defined in `X.tla` with no comment inside the
     definition. It holds `=>` only in the form `ID == ID_When => ID_Then`,
     which binders may come before as above, so that a script can read its
     condition.
   - The Spec's `## Model` names the model directory by its path and has
     one line `` - `X.ID`: MEANING `` for each `INVARIANT` and `PROPERTY`
     each configuration `X.cfg` checks, ID being the identifier it names
     and MEANING the property in plain words; the bounds TLC checks are the
     configurations' `CONSTANTS`, which `## Model` does not restate. The
     form check refuses `## Model` that names another path or has no model
     directory, a model directory without `## Model`, and a model
     directory holding anything but `*.tla` and `*.cfg` files, or no
     `*.cfg` file.

5. **`state --name NAME checking`.** `scripts/investigate.py`, holding the
   investigation's directory lock for the whole call as it does today, first
   removes `checking-copy/` of the investigation's directory, which an
   earlier call may have left, copies the current files into it, and runs
   every check below on that copy. It refuses, in this order, with reason
   `form`, `undisposed` (item 6), `running`, `model`, then `unchanged`,
   removing the copy; otherwise it moves the copy to the snapshot's place,
   replacing a directory left there (Terms), and starts the review of that
   snapshot, where today `bare` reads the Spec again when it starts ([M4]).
   The `form` refusal names the checklist's path, and `undisposed` the
   `dispose` command. Table "The review" gives the review's life cycle.
   - The model check runs on the copy's model directory; a Spec without one
     runs no TLC. A new `scripts/tlc.py` checks each configuration `X.cfg`
     with its module `X.tla`; a module without a configuration is not run,
     as one other modules extend. In this order, it refuses `model` for the
     configurations and `## Model` the refusals below name, running no TLC;
     reads the version of the `java` on `PATH`, the check ending without a
     verdict, naming the version, when there is no `java` or item 11 does
     not admit it; looks up each configuration's recorded verdict (below),
     so that an edit of the Spec's text alone runs no TLC ([M5]); and, for
     each configuration with none, obtains the jar (table "The jar") and
     runs TLC with one worker ([M2]) and the Java options `-Xss64m -Xmx2g
     -XX:+ExitOnOutOfMemoryError` (the stack size of [M3], the last of
     [M18]) and the TLC option `-coverage 1`. Each run has a temporary
     directory of its own, which holds a copy of the modules, the two files
     of the added checks, TLC's metadata directory ([M3]) and Java's
     temporary directory (`-Djava.io.tmpdir`), since runs that share the
     last can break each other's parsing ([M16]). Each run is a process
     group of its own, led by a watchdog that starts TLC's `java` in it,
     kills it at the limit of 5 minutes for each run, and removes the run's
     temporary directory once it has ended, whether or not the call that
     started the run still lives ([M19]); the run ends when its watchdog
     does, and a call that still lives then kills what is left of the group,
     which a watchdog that was itself killed leaves. The directory has a new
     name under `tlc-run/` of the investigation's directory, which a call
     that reaches the model check empties after it has killed a group a
     killed call left. The check runs the configurations one after another,
     every one of them whatever the others' ends. Table "TLC's process
     group" gives how the group is recorded and killed, and how a call that
     reaches the model check, with or without a model directory, kills a
     group a killed call left. TLC's output of every run is kept under
     `tlc/` in the investigation's directory.
   - The added checks refuse, in that same run, a pass the configuration's
     own checks would give for the wrong reason. `scripts/tlc.py` writes a
     module `X_Added` that extends `X`, `TLC` and `FiniteSets`, and a
     configuration that is `X.cfg` with that module's invariants added, and
     TLC runs on these two ([M16] to [M18], [M22]). The module holds:
     - for each progress property, an invariant that always holds and prints
       `OWED ID` at the first state, for any values of its binders, where
       its progress is still to be made, since a goal already met where it
       is owed shows no progress: for `ID_When ~> ID_Then`, where `ID_When`
       holds and `ID_Then` does not; for `<>ID_Then`, where `Init` holds and
       `ID_Then` does not; for `[]<>ID_Then` and `<>[]ID_Then`, where
       `ID_Then` does not hold;
     - for each `INVARIANT` of the form `ID_When => ID_Then`, an invariant
       that always holds and prints `MET ID` at the first state where
       `ID_When` holds, for any values of its binders;
     - for each `WF_v(A)` or `SF_v(A)` of the `SPECIFICATION`, under its
       binders, the invariant
       `ENABLED <<A>>_v => ENABLED <<(A) /\ Next>>_v`, since fairness of an
       action the design never takes can leave out behaviours that break a
       property;
     - for each set S an `\E` of the definition of `Next` or a binder of the
       `SPECIFICATION` names, `ASSUME Cardinality(S) >= 2`, since one actor
       alone interleaves with none of its kind.
   - A verdict is an end of TLC with exit status 0, 10 to 14 (a false
     assumption, a deadlock, or a violated invariant, property or
     assertion), 75 to 77 (an error evaluating the model) or 150 and 151 (a
     parse error in a module or a configuration) ([M3]). An end with exit
     status 0 is a pass only when its output reports at least one distinct
     state, its last coverage report takes every action it lists, each line
     `<NAME ...>: D:T` having T above 0, and the added checks printed `OWED`
     for every progress property and `MET` for every `INVARIANT` with a
     condition; otherwise it is a vacuous end, a verdict that is not a pass,
     as the model shows nothing of what it never reached ([M3], [M16],
     [M18]). An end with exit status 3, Java's own when it runs out of
     memory under the options above ([M18]), is no verdict and, like a run
     stopped at the limit, says the model is too large to check. A
     `StackOverflowError` ending with 75 to 77 is a verdict, the stack size
     being among the options it is recorded under ([M3]). A verdict is
     recorded once in `status.json`, with how long TLC took, under the
     SHA-256 of the model directory's file names and contents, the
     configuration's name, the SHA-256 of `scripts/tlc.py`, which writes the
     added checks and reads TLC's output, item 11's SHA-256 of the jar, the
     `java` version, and the Java and TLC options other than the paths in
     the run's temporary directory. Every other end (no `java`, a `java`
     item 11 does not admit, no jar that matches, a run stopped at the
     limit, a watchdog that ended before TLC did, and any other exit status)
     is not recorded, so the next call runs TLC again ([M13]).
   - Before TLC runs, the call is refused `model` when a configuration has
     no module of its name; when a module's name ends in `_Added`; when a
     `CONSTANT` or `CONSTANTS` entry names what no module declares a
     constant, or uses `<-`, since either can replace a property ([M3]);
     when a configuration uses a keyword other than `SPECIFICATION`,
     `CONSTANT`, `CONSTANTS`, `INVARIANT`, `INVARIANTS`, `PROPERTY`,
     `PROPERTIES` and `CHECK_DEADLOCK TRUE` ([M3]), since `INIT` and `NEXT`
     give no fairness (item 4) and others, such as `SYMMETRY`, `VIEW` and
     the constraints, can make TLC's result wrong; when a configuration
     names no `SPECIFICATION`, a `SPECIFICATION`, `PROPERTY` or `INVARIANT`
     that `X.tla` does not define exactly once in its form of item 4, no
     progress property or no safety property; when `X.tla` does not define
     `Next` exactly once, or an `\E` there or a binder of the
     `SPECIFICATION` names a set that is no identifier; and when the lines
     of `## Model` are not one for each `INVARIANT` and `PROPERTY` of each
     configuration (item 4), under the singular or the plural keyword. After
     the check, the call is refused `model` when a configuration's verdict
     is not a pass or its check ends without one, printing TLC's output with
     any counterexample, for a vacuous end naming the actions taken no times
     each progress property never owed and each `INVARIANT` whose condition
     never held, or saying no state was reached, for an added check that
     fails naming the action A or the set S, and, for a run stopped at the
     limit or out of memory, naming the configuration and saying its
     `CONSTANTS` are to be made smaller.
   - `unchanged`: the copy equals the latest completed review's snapshot,
     and no blocking finding of that review is other than `kept` ([M13]);
     it does not apply when that snapshot is missing.
   - `scripts/tlc.py DIR`, run on its own, checks the model directory DIR in
     the same way on a copy in a new temporary directory outside the tree,
     with the configuration refusals above and without the `## Model`
     comparison; it takes no lock, looks up and records no verdict and
     records no process group, and its runs' temporary directories are in
     the system's, their watchdogs stopping the runs and removing the
     directories even when it is killed; it prints TLC's output and the
     verdicts, removes its copy, and exits 0 only when every configuration
     passes.

6. **Dispositions.** A new `scripts/investigate.py dispose --name NAME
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

7. **The review.** The "Investigation review" part of
   `harness/barecheck/reference/check.md` is replaced, and the file's
   opening paragraph says what the review is now sent; the part's search
   of the web for how comparable work is designed, and its request for
   every material choice the Spec leaves open, are removed, and it keeps
   no other web search than for the outside tools a Spec names; it keeps
   treating `## Non-goals` as settled and `## Follow-ups` as later work.
   - It is one fresh turn, whose prompt holds that part, the checklist,
     `SPEC_RULES` (item 10) and the snapshot's files, and, as today, no
     earlier finding, disposition or decision unit (d-ah-20261129-122617);
     nor does it hold the review's difference, which only the script uses.
   - It reports only what the checklist's opening paragraph counts as a
     finding. Each finding in `harness/barecheck/scripts/bare.py`'s
     investigation answer form carries the item's label and one or more
     passages it shows in, each the path of the Spec or of a model file, the
     line it starts on, and its text, which may span lines: for a
     contradiction, every place that takes part in it, and for a missing
     case, every place that should cover it. The form has no grade or
     severity, as today (d-ah-20261117-163326). An answer with a label the
     form does not name, a finding without a passage or a passage without
     text is unreadable, as a malformed answer is today.
   - It takes the state transition tables and the model's listed properties
     as settled within the bounds the configurations set, does not report
     that a bound is too small, and reports instead a row or property that
     disagrees with the Spec's text, a model assumption that contradicts it,
     and a state, event or actor the text describes that a table or the
     model leaves out, actors of one kind that the model does not write as
     item 4 says, what the text says must always or must never be and no
     property states, a property that no design could break, such as `TRUE`,
     and a progress property that does not state the progress the design
     owes. It checks the Spec's statements of outside tools and services
     against their current official documentation.
   - After the review, `scripts/investigate.py` drops a passage whose text
     is not text of the file it names in the snapshot, any run of spaces,
     line breaks and indentation matching any other ([M15]), and a finding
     with no passage left, keeping both in the entry, undelivered; and marks
     whether each delivered finding blocks (Terms). A passage whose text the
     file holds in several places stands at the one nearest the line the
     answer gives, and lies inside the difference when it overlaps a
     sentence or line the difference holds.
   - The findings sent to the agent's tab carry their ids and whether each
     blocks, and the message `scripts/investigate.py` sends with them says
     that the passages are places a concern shows, not the only ones to
     change, and that a finding that does not block needs no disposition,
     replacing its present text that tells the agent to use the passages to
     locate the text.

8. **Adoption.** `scripts/investigate.py adopt`, and `scripts/todo_v3.py
   admit` of a Spec not yet admitted, which today already requires
   `--investigation NAME`, refuse while a review runs (table "The review"),
   when the investigation has no completed review or the latest one's
   snapshot is missing or differs from the current files, and when a
   blocking finding of that review is not `kept`. These replace, in `admit`,
   today's requirement that the investigation's `state` in `status.json` be
   `completed`, the refusal of a `failed` review and the comparison with the
   latest review's `spec_sha256` (`require_completed_review`), and, in
   `adopt`, that comparison alone (`require_reviewed_spec`). That snapshot's
   model passed, since a review starts only on one that passes (item 5).
   `state --name NAME settled` (docs/specs/settled.md) compares today as
   `adopt` does, so it changes with it: after its refusal of a failed
   review, which stays, it refuses while `checking` would be refused
   `undisposed` (item 6), naming the findings, the owner's decision on each
   and `dispose` as the next step, and then in each case above in which
   `adopt` refuses other than a running review, naming `checking`.
   `scripts/investigate.py report` prints, besides the newest summary, every
   blocking finding of the latest completed review with its note, and every
   finding of every completed review that did not block or was dropped, with
   any disposition, so the owner reads them before `/adopt`. `admit` reads
   the current files once, compares what it read with the snapshot, and
   commits what it compared, so an edit made meanwhile is never admitted
   unreviewed. `skills/adopt/SKILL.md` names these refusals among the cases
   where adoption admits nothing. The admission commit adds the model
   directory with the Spec, its files leak scanned as the Spec is
   (`scan_admission`). `scripts/todo_v3.py` refuses a lane's edit of its
   Spec's model directory, the files its admission commit added included, as
   it refuses a lane's edit of its Spec outside Execution notes.
   `scripts/check_repo_shape.py` admits a tracked model directory holding
   only `*.tla` and `*.cfg` files beside a Markdown Spec
   `docs/specs/NAME.md`, in every repository it checks.

9. **Each review is measured.** Each entry of `bare-history.json` records,
   beside its findings, which of them and of their passages were dropped,
   which block, and their dispositions, the review's start and end times,
   the Spec's and the model's sizes in lines and bytes, the `bare` choice
   the review ran on (provider, model and effort; [M11]), the number of
   attempts, and the duration of the model check before it.

10. **The investigate agent's instructions.** In `scripts/investigate.py`,
    `SPEC_RULES` gains: "State each fact once, in the item, table row or
    measurement it belongs to. Elsewhere, refer to it by its item number,
    row id or measurement label instead of restating it." `SPEC_RULES`,
    given to the investigate agent and to the review, and the role and
    prohibitions, given to the agent, say what items 2 to 4 require of a
    Spec no row holds yet, which the review of a Spec a row holds is not
    given, as the form check does not judge it (item 2), and permit editing
    the model directory besides the Spec. They tell the agent:
    - to answer every content item before its first `checking`, asking the
      owner those only the owner can answer;
    - before it offers the owner a choice, to look up the decision units of
      the repository that bear on it (`docs/decisions/units/`, read with
      agent-harness's `scripts/new_decision.py show`), to show the owner
      each with its reason, and to ask whether to keep or change it;
    - to decide on the safe side (refuse what is not known, read nothing
      malformed, stop and report when unsure) a case that a table or model
      it writes shows the Spec leaves undecided, and to ask the owner only
      when the choice changes what the owner gets; a blocking finding stays
      under the role's present rule that the owner decides first;
    - to put a finding that does not block to the owner only when settling
      it changes what the owner gets, and otherwise to decide itself whether
      to change the Spec for it, recording `changed`, `excluded` or
      `deferred` when it changes the Spec for it and no disposition when it
      does not;
    - to check each statement the Spec makes of the tree against the tree;
    - to check the model with agent-harness's `scripts/tlc.py`, named by its
      path, while writing it, to read TLC's counterexamples, and to run
      `checking`, `dispose` and `scripts/tlc.py DIR` where no shell timeout
      ends them (in the background, or with no timeout): `scripts/tlc.py
      DIR` runs for up to item 5's limit for each configuration, and
      `checking` and `dispose` may wait for the lock over another call's
      model check and then run their own, while a call killed every time
      before it records leaves the investigation unable to be adopted
      ([M4]);
    - to treat a finding as a concern, not a place: after the owner
      decides on one, to reread the whole Spec and change every passage
      the decision touches, and, before each `checking`, to check the
      whole Spec against every item of the checklist and settle what it
      finds;
    - after the owner decides on a finding, to record its disposition,
      `kept` only on the owner's word with the owner's words quoted as its
      note. So the owner's answer that leaves a blocking finding as it is,
      which the role records nowhere today, is recorded as `kept`, and the
      Spec is not changed for it;
    - when `checking` refuses `undisposed` or `model`, to settle what it
      names and go on as the role says for `form`, asking the owner where
      the rules above say so.

11. **TLC is one pinned release, kept outside the tree.** `scripts/tlc.py`
    uses `tla2tools.jar` of TLA+ tools v1.7.4, the latest release that is
    not a prerelease (published 2024-08-05; v1.8.0 and `rolling` are
    prereleases, read through the GitHub API on 2026-12-02), downloaded from
    https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar
    and verified against SHA-256
    `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88` (sha1
    `bee4a54f3ee3d4afc347c3240ec2d9e93b075104`, as the release notes list).
    It is kept, never committed, in a directory under
    `~/.local/share/agent-harness/` that holds only it and the temporary
    files of its downloads, so no `CommunityModules.jar` its manifest names
    is loaded ([M3]). Table "The jar" gives how a call obtains it; a
    download goes to a temporary file of its own and is renamed into place
    only once it matches, so calls that fetch the jar at the same time never
    run a partial one. A download is stopped at 5 minutes, and a call that
    downloads first removes the temporary files there older than an hour,
    which killed calls left. TLC runs on the `java` on `PATH`, which must be
    version 11 or newer; on this Mac that is Corretto 11.0.30, which ran
    this jar on 2026-12-02. The jar's classes target Java 8 at most, but no
    older `java` was tried.

### Records

12. **Decision units.** The work records decision units, their provenance
    stating the measurements in words, for: items 1, 2 and 6 to 9
    (provenance: the owner's words, idea row t-ah-20261119-181401,
    docs/specs/review-recheck.md, [M10], [M11] and [M13]); items 3 to 5
    (provenance: the owner's words, and docs/specs/spec-bare-check.md's
    removal of model checking, which the comparison of 2026-11-06 grounded
    on cases where the Spec was correct and the code was wrong); the
    `SPEC_RULES` sentence of item 10 (provenance: the owner's words and
    [M10]); and item 10's look-up of decision units (provenance: the owner's
    words). Their relations, following
    `~/harness/agent-harness/harness/global/reference/governance-decisions.md`,
    include that item 7 supersedes d-ah-20261129-122641 (the review keeps
    its web search for comparable designs and its request for open choices)
    and is constrained by d-ah-20261129-122617 (the review reads no earlier
    findings or rulings); that item 4 partly supersedes d-ah-20261105-190431
    (a model for every Spec with steps or state); that items 8 and 10 partly
    supersede d-ah-20261202-180344 (the adoption of docs/specs/settled.md:
    what `settled` compares, and an answer that leaves a finding as it is
    recorded nowhere); that item 5 partly supersedes d-ah-20261107-163346
    (the adoption of docs/specs/spec-bare-check.md, under which no Spec
    carries a model); that item 9 partly supersedes d-ah-20261129-122729
    (nothing changes in how bare-check histories are kept) and is
    constrained by d-ah-20261203-003916 (a review runs the `bare` choice);
    and that items 6 to 8 are constrained by d-ah-20261117-163326 (findings
    carry no severity).

13. **This investigation's evidence is kept.** The lane commits under
    `_dev/archive/formal-spec/` the classification of [M10]
    (`bare-findings/`, from `_dev/explore/bare-analysis/`: one record per
    finding with its kind, what could have settled it before the review, and
    the earlier finding it repeats, with a summary of each investigation)
    and the models of [M4], [M5], [M7], [M9] and [M13] with their
    configurations and TLC logs, and the scripts and models of [M16] to
    [M22] (`models/`, from `_dev/explore/formal-spec-model/`), the owner's
    home path in them rewritten as `relativize_own_home` rewrites a Spec.
    Both are in this investigation's worktree, which the lane uses
    (docs/specs/branch-lanes.md item 4).

### Disposition of a finding

Item 6's table, in item 3's form; "the review's snapshot" is the snapshot
the finding's review read.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T1 | open | `dispose --as changed` | the review's snapshot is missing | open | refuse: the review's snapshot is missing |
| T2 | open | `dispose --as changed` | the current files differ from the review's snapshot | changed | record the disposition and any note |
| T3 | open | `dispose --as changed` | otherwise | open | refuse: nothing was changed ([M13]) |
| T4 | open | `dispose --as excluded` | the review's snapshot is missing | open | refuse: the review's snapshot is missing |
| T5 | open | `dispose --as excluded` | the current files differ from the review's snapshot | excluded | record the disposition and any note |
| T6 | open | `dispose --as excluded` | otherwise | open | refuse: nothing was changed |
| T7 | open | `dispose --as deferred` | the review's snapshot is missing | open | refuse: the review's snapshot is missing |
| T8 | open | `dispose --as deferred` | the current files differ from the review's snapshot | deferred | record the disposition and any note |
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

Item 5's review life cycle, in item 3's form. A review runs while the
process `checking` started for it, or its process group, lives, as
`checking` tells today (`bare_running`).

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T23 | none running | `checking` | every check of item 5 passes | running | keep the copy as the snapshot; start the review, which reads its `bare` choice and starts its first attempt |
| T24 | none running | `checking` | otherwise | none running | refuse with the first reason of item 5 that applies |
| T25 | none running | * | — | none running | nothing |
| T26 | running | `checking` | — | running | refuse with the first reason of item 5 that applies, `running` unless `form` or `undisposed` does |
| T27 | running | an attempt returns a readable answer | — | running | under the lock, drop and mark its findings and append its entry (items 6, 7), and set the state of the `bare` record and the investigation's `state` in `status.json` to `completed`, as today; then send the findings to the agent's tab |
| T28 | running | the review's `bare` choice is refused before its first attempt ([M11]) | — | running | as T30 |
| T29 | running | an attempt ends without a readable answer | fewer than three attempts have ended | running | start the next attempt |
| T30 | running | an attempt ends without a readable answer | otherwise | running | record the review `failed` (Terms) and append no entry; then send the failure to the agent's tab, as today |
| T31 | running | the review's processes end | — | none running | nothing |
| T32 | running | Other | — | running | nothing |

### The jar

Item 11's jar, in item 3's form; a call needs the jar when it is to run
TLC (item 5).

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T33 | absent | a call needs the jar | a download into a temporary file completes and its SHA-256 is item 11's | in place | rename the download into place and use it |
| T34 | absent | a call needs the jar | otherwise | absent | remove the temporary file; the call's model check ends without a verdict |
| T35 | absent | Other | — | absent | nothing |
| T36 | in place | a call needs the jar | its SHA-256 is item 11's | in place | use it |
| T37 | in place | a call needs the jar | a download as in T33 completes and its SHA-256 is item 11's | in place | rename the download over the jar and use it |
| T38 | in place | a call needs the jar | otherwise | in place | remove the temporary file, leaving the jar for the next call to check; the call's model check ends without a verdict |
| T39 | in place | Other | — | in place | nothing |

### TLC's process group

Item 5's record in `status.json` of the process group of a TLC run, in
item 3's form. A call reaches the model check once it has passed the
`form`, `undisposed` and `running` checks, before anything else of the
model check.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T40 | none recorded | a call starts a TLC run | — | recorded | record the run's group id and its `java` process's id, start time and command line |
| T41 | none recorded | * | — | none recorded | nothing |
| T42 | recorded | a call reaches the model check | the recorded `java` process still has the recorded start time and a command line naming `tla2tools.jar` | none recorded | kill that group, which a killed call left; remove the record |
| T43 | recorded | a call reaches the model check | otherwise | none recorded | remove the record |
| T44 | recorded | a call starts a TLC run | — | recorded | record the run's group in place of the old |
| T45 | recorded | the run ends | the call that started it still lives | none recorded | kill what is left of the group; remove the run's directory, if it is left, and the record |
| T46 | recorded | the run ends | otherwise | recorded | nothing; the next call that reaches the model check removes the record (T43) |
| T47 | recorded | Other | — | recorded | nothing |

### Checklist answers

This Spec's tables and answers sit inside Scope, and it has no `## Model`,
because the form check and the tree of today admit neither the headings
nor a model directory this work adds.

- **Assumptions and dependencies**: the tree at main `943536490`; the `java`
  on `PATH` and access to GitHub for the jar's first download (item 11); the
  lane using this investigation's worktree, which holds the material of item
  13 (docs/specs/branch-lanes.md item 4).
- **External interfaces**: TLA+ tools (item 11, [M1] to [M3]); the
  standards and checklist of [M12]; the Claude and Codex calls of
  `harness/barecheck/scripts/bare.py` ([M11]).
- **System modes and states**: the tables "Disposition of a finding",
  "The review", "The jar" and "TLC's process group"; items 5, 6 and 8
  together, modelled in [M13]. `checking`'s refusals are checks made in
  order within one call, not states. A recorded verdict (item 5) is
  written once under its key and never changes.
- **Concurrency**: items 5, 6 and 8 ([M13]); calls that fetch the jar at the
  same time (item 11); TLC runs of different calls at the same time, which
  share only the jar (item 5); an edit during adoption (item 8).
- **Robustness**: item 5 and table "TLC's process group" (the copy, the
  limit, its watchdog and a watchdog that is killed, running out of memory,
  a vacuous end, a leftover `checking-copy/`, group or temporary directory),
  items 5 to 8 and table "Disposition of a finding" (a missing snapshot),
  item 6 (a cut or malformed `bare-history.json`), item 10 (shell timeouts),
  item 11 and table "The jar" (a jar that does not match or a partial
  download), and table "The review" (a failed or killed review, and a
  refused `bare` choice).
- **Stickiness**: an investigation open when the work lands is refused
  `form` until its Spec has `## Checklist` (item 5). Its entries written
  before this work are no completed review, so its next review is a first
  one, every finding of which blocks, and adoption waits for a completed
  review. Its agent, briefed before, is not given item 10's instructions;
  the review, given `SPEC_RULES`, reports what its Spec lacks of items 2 to
  4. An admitted Spec is neither changed nor refused, as the form check does
  not run at a readmission or a lane's start (item 2).
- **Alternatives considered**: a TLA+ model for every Spec with steps, with
  Hypothesis stateful tests translated from it, which this investigation
  first wrote and replaced after the owner's words; a model only for
  concurrent actors, widened after [M13]; a second, reconsidering turn of
  the review (docs/specs/review-recheck.md), in place of item 7's one turn;
  a review that reads the earlier findings, their dispositions and the
  difference, and so does not raise a settled finding again, which this
  investigation wrote and dropped after the owner's words, at the cost that
  a settled finding can come back and that an incomplete change does not
  block when it shows only at places the Spec did not change; a reason in
  the Spec for each bound of a model, judged by the review, in place of
  which item 5's script checks only the number of actors, at the cost that a
  fault that needs three actors or a larger bound than the configuration's
  goes unseen; settling only the rule of item 1's opening paragraph and
  leaving the questions to the lane, whose wording would then decide what
  the review raises without the owner having seen it; several independent
  turns for the first review, their findings merged, which would cost as
  many times more, leave the owner more to decide, and miss less by an
  amount not measured, in place of which the Spec accepts that a fault the
  first review misses in text that does not change later does not hold up
  adoption ([M22]), its finding still going to the agent (item 10) and into
  `report` (item 8); one limit for the whole model check, which can stop a
  run for the time another took; findings without a passage, which an agent
  locates by searching anyway and which item 7's marking and text check
  need; grades `major` and `minor` given by the review, only `major`
  findings blocking and those outside the difference downgraded, which this
  investigation first wrote and replaced after the owner's words, as
  d-ah-20261117-163326 had removed a severity from findings for depending on
  the agent's judgement; this work and the third to sixth Follow-ups as one
  work, split after [M14].
- **Quality characteristics**: functional suitability: items 1 to 8;
  performance efficiency: the limit and the recorded verdicts of item 5;
  compatibility: the Stickiness answer; interaction capability: the refusals
  of items 5, 6 and 8, each naming its reason; reliability: items 5, 7 and
  10; security: item 11's checksum; maintainability: one checklist file read
  by every script (item 1); flexibility and safety: not applicable, as the
  work adds no platform or setting and acts on no person or equipment.
- **Verification**: whether reviews converge shows only over later
  investigations (the first Follow-up); a live download, review and TLC
  run, which the common check does not make, show in the second.

### Measurements

All measured on this Mac on 2026-12-02, with the jar of item 11, unless
said otherwise.

- [M1] TLC 2.19 refused to parse a module named `farm-rebuild`.
- [M2] Read on 2026-12-02: TLA+ tools v1.7.4 fixed an unsound liveness
  result that multiple workers could give
  (https://github.com/tlaplus/tlaplus/issues/971); one worker also gives
  the same counterexample on every run.
- [M3] Without `-metadir`, TLC writes a `states/` directory beside the
  module. With it, a violated invariant ended with exit status 12 and wrote
  no file beside the module, no trace spec included; a false `ASSUME` ended
  with 10, an error evaluating the next-state relation with 75, and a model
  that stops after three steps, with no step once it has stopped, with 11
  (deadlock). A progress `PROPERTY` ended with 13 under `INIT` and `NEXT`,
  and with 0 under a `SPECIFICATION` conjoining weak fairness of the
  next-state relation. The jar's `tlc2.output.EC$ExitStatus` lists 0, 10 to
  14, 75 to 77, 150 and 151 (parse errors), 152
  (`ERROR_STATESPACE_TOO_LARGE`), 153 (`ERROR_SYSTEM`) and 255 (`ERROR`),
  and no 3. Its configuration reader `tlc2.tool.impl.ModelConfig` names the
  keywords `INIT`, `NEXT`, `SPECIFICATION`, `CONSTANT`, `CONSTANTS`,
  `INVARIANT`, `INVARIANTS`, `PROPERTY`, `PROPERTIES`, `CHECK_DEADLOCK`,
  `SYMMETRY`, `VIEW`, `CONSTRAINT`, `CONSTRAINTS`, `ACTION_CONSTRAINT`,
  `ACTION_CONSTRAINTS`, `TYPE` and `TYPE_CONSTRAINT`. Its manifest's
  `Class-Path` names `CommunityModules.jar`. A `CONSTANT` line naming a
  defined operator, `Inv <- Yes` or `Inv = TRUE`, turned a model whose
  invariant `Inv` fails (12) into a pass (0). A recursive model ended with
  75, a Java `StackOverflowError`, under `-Xss256k` and with 0 under
  `-Xss64m`. A model whose initial predicate no state satisfies ended with 0
  after 0 distinct states, an invariant and a progress property checked over
  nothing. Under `-coverage 1`, TLC printed for each action a line `<NAME
  line …>: D:T`, D the distinct states it found and T the states it
  generated, and `0:0` for an action never enabled; every action of [M13]'s
  model was taken.  `bare` numbers a run one more than the entries already
  in `bare-history.json` (`scripts/investigate.py::bare`).
- [M4] A TLC model of an earlier design of `checking` (two snapshots, one
  whose model fails; 154 states, under a second): when the review reads
  the Spec again instead of the snapshot TLC checked, it reviews a Spec
  whose model fails; when the model check's record names what is on disk
  at the end of the run, a Spec whose model fails is adopted in six steps;
  when every call is killed before it records, the investigation is never
  adopted.
- [M5] A TLC model of a still earlier design, which refused `unchanged`
  before the model check: an agent that edits a Spec whose model passed
  into one whose model fails, runs `checking`, and reverts, is refused
  `unchanged` from then on while the latest model check stays failed, so
  the investigation is never adopted.
- [M6] A modeler given only docs/specs/work-placement.md as adopted wrote
  one model in about 15 minutes, whose TLC runs took 1 to 63 seconds and
  showed two design faults: removal stops the lock holder without holding
  the lock, so a driver that already chose the lane starts again; and
  removal fires once, so a crash before it finishes loses it. They share
  their causes with 9 of the 24 failures recorded against that Spec on
  2026-11-20 in the bare-check-authority lane, and partly with 4 more.
- [M7] A TLC model of the lane's rounds with a test stage between writer
  and reviewer (163 states, under a second): an author that keeps failing
  its check keeps the lane running forever; a reviewer's edit of a stage
  test that no one takes back never reaches done; a test that does not
  stand for the code it names, missed by the reviewer, lets the lane end
  done with code that breaks the design. With the lane review modelled as
  a limit of 4 rounds, every lane ends.
- [M8] `scripts/check.py` took 31 seconds.
- [M9] A TLC model of keeping a row's material when
  `harness/farm/row_material.py` removes it (59 states, under a second):
  when `closed-lanes` removes round directories without keeping them
  first, they are lost; when a copy is written in place and a run treats
  an existing copy as done, a crash leaves a partial copy and the rest is
  removed.
- [M10] The 462 findings of the bare checks of main-guard (runs 1 to 16),
  model-choice (1 to 26), multi-spec (1 to 11), settled (1 to 7) and
  formal-spec (1 and 2), all each had when the histories were copied for
  reading at 15:28 JST, each read and classified: 108 repeat an earlier
  finding of the same investigation, leaving 354. By kind, of the 354: an
  undecided design case 94, an outside tool's behaviour 80, ordering,
  crash or progress 48, a Spec writing rule 44, two places of the Spec
  contradicting each other 41, a fact of the tree 25, a passage read two
  ways 14, scope 8. Of the 94 undecided cases, about 34 lack the
  behaviour in some state or on some event and about 25 lack a branch for
  an input the rules do not name. New findings per run fell and never
  stayed at 0: model-choice's runs 19 to 26 raised 1 to 7 new findings and
  1 to 5 repeats each, and main-guard's run 14 raised none new and 5
  repeats. Over the four investigations other than formal-spec, the later
  half of each one's runs raised, of its new findings, contradictions 13%
  (11% in the earlier half), ordering 21% (11%) and rule breaks 16% (11%),
  and outside-tool facts 14% (26%). Most contradictions came from one fact
  stated in two sections that later drifted apart.
- [M11] At main `943536490`, `scripts/investigate.py::bare_check` reads the
  provider, model and effort of the `bare` role of
  `harness/config/models.toml`, as committed on the local main, when a
  review starts, whatever runtime the investigation's agent runs on, and
  records them as `choice` of the `bare` record (docs/specs/model-choice.md);
  a choice that is not offered is refused before any attempt and the review
  recorded `failed`. `harness/barecheck/scripts/bare.py::check_investigation`
  runs one fresh turn with no earlier findings, on Claude or on Codex.
  `bare-history.json`, which `scripts/investigate.py::bare` appends to, is
  read by no script of the tree but `bare`, which reads it only to append.
- [M12] Read on 2026-12-02: the table of contents and clause 3 of the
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
  Requirements of 2023's characteristics, C1 `Necessary` to C9
  `Conforming` and C10 `Complete` to C15 `Correct`, C14 being `Able to be
  Validated`, the guide's own summary refusing an automated fetch (403);
  the nine characteristics
  of ISO/IEC 25010 from https://iso25000.com/en/iso-25000-standards/iso-25010,
  which does not name its edition, nine being the count of the 2023
  edition (the 2011 edition has eight); and the USENIX SRE Design Review
  Checklist (https://usenix.org/sites/default/files/fall19_sre_checklist.pdf),
  whose sections include "Alternatives considered", "Stickiness" and
  "Robustness" and none named for concurrency.
- [M13] A TLC model of items 5, 6 and 8 (two Spec texts, two models of which
  one passes, two edits, one environment failure, a review's findings
  abstracted to whether one blocks, which the model leaves open; 916 states,
  about a second) kept every adopted snapshot reviewed, its model passed and
  its blocking finding `kept`, and adopted the investigation once the edits
  stopped on a passing model. Three variants each left the investigation
  never adopted: with `unchanged` applying while a blocking finding is not
  `kept`, after such a finding is disposed `changed` and the Spec is
  reverted to the review's snapshot; with an environment failure recorded
  and reused as the model's verdict; and with `dispose` accepting `changed`
  on the review's snapshot, the owner disposing `changed` each time. On
  2026-12-03 the model with `kept` also accepted after another disposition
  (1,094 states) kept all of these, and a finding disposed `changed` could,
  once the Spec was reverted, be `kept` and the reviewed snapshot adopted
  without another review, which no behaviour reached while a disposition was
  final.
- [M14] The bare checks of this investigation, while its Scope also held
  the lane's part of the third to sixth Follow-ups, raised 13, 9, 22, 18,
  13 and 18 findings in its six runs, on a Spec of up to 5,310 words.
  After their first run, main-guard's raised 4 to 10 a run on a Spec of
  4,030 words, multi-spec's 0 to 10 on 4,020 and settled's 1 to 7 on
  1,938, each Spec's size being its latest.
- [M15] The passages of formal-spec's runs 6 to 8, 38 findings, were each
  found verbatim, within one line, on the line given, in the Spec that run
  read; the other investigations kept no copy of what each run read.
- [M16] Measured on 2026-12-03. `P ~> Q` with P never reached ended with 0
  though every action was taken. Of the 13 progress properties with a
  condition in the models written for this investigation and in two earlier
  models of 2026-11, over the 44 pairs of a property and a configuration
  that checks it, the condition was reached in 42; the other 2 are one
  property in two configurations that fail for other reasons (11 and 13). A
  prototype of item 5's added check of `ID_When` read the forms of item 4,
  refused `[](P => <>Q)` and a definition that goes on after a form, and, of
  two conditions, named the one no state reaches; on [M13]'s model, its
  property rewritten as `ID_When ~> ID_Then`, TLC passed. A progress
  property bound over an empty set ended with 77 (a tautology). Of 90 TLC
  runs of a sound model, 6 at a time, sharing Java's temporary directory, 1
  ended with 150, a Java `NullPointerException` while TLC parsed its
  standard module `Sequences`; of 90 with a temporary directory each, none
  did.
- [M17] Measured on 2026-12-03. A model whose only fairness was of an action
  that is no step of its `Next` passed (0) a property that it ends, though
  its steps can go round for ever; with item 5's `ENABLED` invariant it
  ended with 12. A lock whose taker ignores that another holds it passed (0)
  with one process and ended with 12 with two and with three; with item 5's
  `ASSUME` the one process ended with 10. With both added, five sound models
  (the latest of [M4], [M7], [M9] and [M13], and the lock unbroken, with two
  and with three processes) still passed; the largest, of 32,835 states,
  took 9.4 seconds in place of 8.7 in one run and 12.9 in place of 8.8 in
  another.
- [M18] Measured on 2026-12-03. Under `-Xmx48m` a model that ran out of
  memory while checking progress ended with 1 and printed `Java ran out of
  memory during liveness checking` without `OutOfMemoryError`, and one that
  did while evaluating a step ended with 75; under
  `-XX:+ExitOnOutOfMemoryError` both ended with 3. The unlocked lock of
  [M17] with one process, its only fairness `WF_v(Next)`, passed (0), and
  ended with 10 with the `ASSUME` for the set `Next` binds. Of the 22
  progress properties, with and without a condition, of the models of
  [M16], over 82 pairs of a property and a configuration, 80 were owed in
  some state as item 5 reads it, the other 2 being those of [M16]. With
  all of item 5's added checks in one run, a prototype passed the models of
  [M4], [M7] and [M13], and that of [M9] once the step only its variant
  takes was removed, which the coverage check had refused; and refused a
  `~>` whose goal holds wherever its condition does, a `<>` whose goal holds
  at the start and not later, one actor, fairness of no step and a
  `SPECIFICATION` without fairness. In an invariant, `TLCGet("level")` is 0
  in an initial state, so item 5 tells one by `Init`.
- [M19] Measured on 2026-12-03. An `ASSUME` naming a set held in a variable
  ended with 150, a level error. A prototype of item 5's watchdog, its limit
  12 seconds, whose caller was killed with SIGKILL removed the run's
  directory both when it stopped TLC at its limit and when TLC ended by
  itself, and left no `java`.
- [M20] Measured on 2026-12-03. The unlocked lock of [M17] with two
  processes passed (0), every action taken, when its configuration checked
  only that each call is served in the end, and ended with 12 when it also
  checked the invariant that one process at a time holds the lock.
- [M21] On 2026-12-03 this investigation's agent read the 64 findings of its
  runs 7 to 17 against item 1's opening paragraph and questions: 61 would
  still be findings, so they keep what earlier reviews rightly raised and
  are not what makes findings fewer. The 3 that name no case in which
  something goes wrong are that nothing calibrates the grades then in the
  Spec, that [M10] stops at main-guard's run 16, and that the questions were
  not written out. Then five trial reviews ran with item 1's opening
  paragraph and questions, a review text this agent wrote from item 7, and
  the answer form with a label and passages: four on `claude-opus-5-5` (1 to
  6 minutes), of this Spec as its reviews 10, 18 and 19 read it and of the
  admitted docs/specs/settled.md, and one on Codex's `gpt-6.2-sol` (4
  minutes) of the latter. Both accepted the form, and every one of the 90
  passages was literal text. They gave 12, 5, 6, 2 and 9 findings, where
  today's review had given 11, 5 and 2 on the first three; by Terms, taking
  each as the review after the one before it, 4, 0 and 3 of those on this
  Spec block. Of the 11 on the texts of reviews 18 and 19, none repeats one
  today's review raised there, 10 led to changes of this Spec or were
  answered by the tree, and 1 asked for what Terms settles on purpose (a
  review after a mere re-wrapping is a first one). One of Codex's, under
  `Singular`, named no fault of the Spec. So the new review finds no fewer
  concerns, and it is the difference that makes fewer hold up adoption.
- [M22] Measured on 2026-12-03. `\A p \in P : [][A(p)]_x` ended with 255
  (`Temporal formulas containing actions must be of forms <>[]A or []<>A`);
  `[][\A p \in P : A(p)]_x` ended with 0, and with 13 for an A that steps
  break. Of the 28 invariants of the models of [M16] and one other of
  2026-11 that have a condition, over 97 pairs of an invariant and a
  configuration, 90 had their condition met; the other 7 are in four
  configurations that fail for other reasons (11 and 13). Of the 49 findings
  of this investigation's runs 8 to 10 and 13 to 18 (run 11's text was not
  kept, so runs 11 and 12 could not be compared), 17 had their passage
  inside the review's difference (Terms), and 32 outside it: 1, 6, 3, 2, 2,
  2, 1, 0 and 0 by run, of 10, 8, 11, 3, 5, 4, 2, 1 and 5 findings. Holding
  only the changed words the difference would have had 10 of them inside. It
  is one investigation, whose reviews ran as they do today.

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

- The work does not change lanes beyond item 8's refusal of a lane's edit
  of its Spec's model directory: their rounds, outside check and tests,
  and what `harness/farm/row_material.py` keeps when it removes a row's
  material, stay as they are.
- The work does not validate code traces against a TLA+ model, generate
  tests from a model or from TLC's traces, or translate a model into
  tests.
- `scripts/check.py` does not run TLC.
- Nothing judges whether a model's bounds are large enough beyond the two
  actors of item 5, or shows that a design holds beyond them.
- No script judges whether a change settles the finding it is disposed
  for.
- The work uses neither Quint nor Alloy nor any model checker other than
  TLC.
- The work adds no checklist answers, table or model to a Spec already
  admitted.

## Follow-ups

- Measure, over the first investigations reviewed after this work lands,
  the new and repeated findings of each run, the blocking and the dropped
  ones, and the runs until adoption, against [M10] and [M14].
- Confirm on the first investigation after this work lands the jar's
  download, a review and what its entry records (item 9), and TLC's time for
  each configuration.
- Take the bare agent out of the lane ([M7]).
- Have a stage before the lane's first fixing reviewer write property-based
  tests of the Spec's state transition tables, under time limits on those
  tests ([M7], [M8]).
- Keep what each lane round handed its workers and what they returned when
  `harness/farm/row_material.py` removes it ([M9]).
- Keep an investigation's `bare-history.json`, snapshots and model check
  records when `harness/farm/row_material.py` removes its directory, so the
  first Follow-up can read them ([M9]).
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
