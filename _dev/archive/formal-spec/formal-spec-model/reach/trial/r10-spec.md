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
  to raise again (item 7); then 「aで、全部おすすめで反映して」, keeping that
  check to labels since an earlier finding's passage moves with each edit,
  and to that review's other changes (items 4, 5, 7, 9, 11, `## Non-goals`,
  the third and fourth Follow-ups).
- 2026-12-02: 「件数が云々とかじゃなくてだな　先にでないように全部考慮しておけよって話なんだよ」
  (item 10); 「決定はappendonlyって書いてなかったっけ？」, told that a
  decision is replaced by a new unit and a `supersedes` relation, then
  「OK」 to item 7's removals and item 12's relations.
- 2026-12-02: 「OK」 to keeping the Follow-ups that rest on no other words
  of the owner (the second and the seventh to tenth Follow-ups).

### Aim

An investigation's reviews converge: each judges the Spec against one fixed
checklist, knows what was done about every earlier finding, and grades its
findings, so that the investigation is adopted once no `major` finding is
left that the owner has not accepted. What a design does in each state is
settled before the review by a state transition table and, where state
machines or actors interact, by a TLA+ model.

### Terms

- the *checklist*: the one of item 1;
- the *investigation's directory*: `_dev/explore/NAME/` of the main
  checkout, which holds `status.json` and `bare-history.json` today;
- the *model directory*: `docs/specs/NAME/` of the checkout holding the
  Spec (item 4);
- the *current files*: the Spec as `scripts/investigate.py` renders it for
  review today (`render_spec`: the template's Constraints and the commit
  gate's path rewrite applied) and the files of the model directory, as
  they are when a command reads them;
- a *snapshot*: a copy of the current files that `checking` takes (item 5)
  and keeps, for the review it starts, as `snapshots/RUN/` in the
  investigation's directory, RUN being the `run` number the review's entry
  will carry: one more than the number of entries of `bare-history.json`,
  read under the lock, as `bare` numbers runs today ([M11]), with one
  review running at a time (`running`, item 5); a review that fails leaves
  its snapshot to be replaced by the next review's;
- a *completed review*: one that appended to `bare-history.json` an entry
  carrying the fields of item 9, which only entries written after this
  work lands carry; the latest completed review is the last such entry. A
  review that fails its three attempts appends none and records `failed`
  in `status.json`, as today;
- a *delivered* finding: one of a completed review that item 7 does not
  drop;
- a *finding id*: `RUN.N`, where RUN is the review's `run` number in
  `bare-history.json` and N the finding's one-based position among its
  review's delivered findings, or, in an entry written before this work
  lands, among all its findings;
- a *disposition*: what was done about a delivered finding: `changed` (the
  Spec was changed for it), `excluded` (settled in `## Non-goals`),
  `deferred` (moved to `## Follow-ups`) or `kept` (the owner decided the
  Spec stays as it is);
- `major` and `minor`: a finding is `major` when, left as it is, the work
  built from the Spec would do what the Spec does not intend, could not be
  built as written, or would break a rule of `SPEC_RULES`, and `minor`
  otherwise; item 7 limits which findings stay `major`.

### The investigation

1. **The checklist.** A new `harness/barecheck/reference/checklist.md`
   holds two lists, under `## Characteristics` and `## Content items`, of
   lines `- **LABEL** (SOURCE): QUESTION`, in the order below ([M12]).
   `scripts/investigate.py` gives it to the investigate agent in its
   brief, `harness/barecheck/scripts/bare.py` gives it to the review, and
   `scripts/todo_v3.py` reads the content items' labels and order from it;
   each refuses the operation that reads it when it cannot read the file in
   that form.
   - Characteristics the review judges over the whole Spec, named as in
     ISO/IEC/IEEE 29148:2018 5.2.5 and 5.2.6, each with a question in the
     harness's own words written from the sources of [M12], which do not
     give the standard's text: `Necessary`, `Appropriate`,
     `Unambiguous`, `Complete`, `Singular`, `Feasible`, `Verifiable`,
     `Correct`, `Conforming` (to `SPEC_RULES`), `Consistent`,
     `Comprehensible` and `Able to be validated`; and the harness's own
     `Factual` (each statement of an outside tool or service is true; the
     review has no access to the tree, whose statements item 10 leaves to
     the agent) and `Stated once` (each fact is stated once, item 10).
   - Content items each Spec answers in `## Checklist` (item 2), in this
     order: `Assumptions and dependencies` and `External interfaces`
     (29148 9.6); `System modes and states` (29148 9.5.10); the harness's
     own `Concurrency` ([M10]); `Robustness`, `Stickiness` and
     `Alternatives considered` (the USENIX SRE Design Review Checklist);
     `Quality characteristics`, the nine of ISO/IEC 25010:2023 ([M12]);
     and `Verification` (29148 9.6): what the repository's common check
     cannot show, and the Follow-up that shows it.

2. **`## Checklist`.** A Spec's `## Checklist` holds only one list item
   `- **LABEL**: ANSWER` for each content item, in the order of item 1; an
   answer may go on over lines indented by two spaces, with no nested list
   or blank line. The form check runs where it runs today, in `checking`
   for a Spec no row holds and in `scripts/todo_v3.py admit` of a Spec not
   yet admitted; the work adds no other place it runs. An answer states the
   matter where
   no other part of the Spec does, refers to the items that state it, or
   says `Not applicable` and why. `scripts/todo_v3.py` accepts
   `Checklist`, `State transition table` and `Model` among the headings a
   Spec holds (`AUTHORED_HEADINGS`); its Spec form check refuses a Spec
   without `## Checklist`, and one whose `## Checklist` leaves out,
   repeats, adds or reorders a label, leaves an answer empty, or holds
   anything else. `scripts/investigate.py start` writes into the new Spec,
   before its `## Constraints`, a `## Checklist` with every label of the
   checklist and empty answers.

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
     names are TLA+ identifiers ([M1]). Variants tried while writing it
     stay under the worktree's `_dev/explore/`.
   - The module states, as comments, each assumption it makes where the
     Spec is silent. A model of a design that ends has a step that leaves
     every variable unchanged once it has ended, since TLC reports a
     deadlock otherwise ([M3]). Each configuration checks at least one
     `PROPERTY` that states progress, for a design that ends that it ends
     (d-ah-20261105-190431).
   - The Spec's `## Model` names the model directory by its path and has
     one line `` - `ID`: MEANING `` for each `INVARIANT` and `PROPERTY` the
     configurations check, ID being the identifier a configuration names
     and MEANING the property in plain words; the bounds TLC checks are the
     configurations' `CONSTANTS`, which `## Model` does not restate. The
     form check refuses `## Model` that names another path or has no model
     directory, a model directory without `## Model`, and a model
     directory holding anything but `*.tla` and `*.cfg` files, or no
     `*.cfg` file.

5. **`state --name NAME checking`.** `scripts/investigate.py`, holding the
   investigation's directory lock for the whole call as it does today,
   first copies the current files into a new directory in the
   investigation's directory and runs every check below on that copy. It
   refuses, in this order, with reason `form`, `undisposed` (item 6),
   `running`, `model`, then `unchanged`, removing the copy; otherwise it
   keeps the copy as the snapshot of the review it starts, where today
   `bare` reads the Spec again when it starts ([M4]). It first removes a
   copy an earlier call left. The `form` refusal names the checklist's
   path, and `undisposed` the `dispose` command.
   - The model check: a new `scripts/tlc.py` checks each configuration `X.cfg`
     of the copy's model directory with its module `X.tla`; a module without a
     configuration is not run, as one other modules extend. For each
     configuration whose verdict is not recorded (below), it fetches and
     verifies the jar of item 11, refuses a `java` item 11 does not admit,
     naming its version, and runs TLC with one worker ([M2]) and the Java
     options `-Xss64m -Xmx2g` (the stack size of [M3]), TLC's own files going
     to a temporary directory removed after the run ([M3]), in a process group
     of its own that is killed when the check ends. The group's id, its
     leader's start time and command line are recorded in `status.json` while
     it runs; before it starts TLC, a call kills a recorded group, as one a
     killed call left, only while a process of that group still has that start
     time and a command line naming `tla2tools.jar`. The whole model check,
     every run and everything each started, stops at 5 minutes in all. TLC's
     output of every run is kept under `tlc/` in the investigation's
     directory. A Spec without a model directory runs no TLC.
   - A verdict is an end of TLC with exit status 0 (a pass), 10 to 14 (a
     false assumption, a deadlock, or a violated invariant, property or
     assertion), 75 to 77 (an error evaluating the model) or 150 and 151
     (a parse error in a module or a configuration) ([M3]), except a 75 to
     77 whose output reports a Java `OutOfMemoryError`, which the machine
     decides. It is recorded in `status.json` with the time, under the
     SHA-256 of the model directory's file names and contents, the
     configuration's name, the jar's SHA-256, the `java` version, and the
     Java and TLC options other than TLC's metadata directory, and is
     looked up before anything
     else of the model check, so an edit of the Spec's text alone runs no
     TLC ([M5]). Every other end (a missing `java` or jar, a jar that does
     not match, a `java` item 11 does not admit, a check stopped at the
     limit, and any other exit status) is not recorded, so the next call
     runs TLC again ([M13]).
   - The call is refused `model` when a configuration's verdict is not a
     pass or the check ends without one, printing TLC's output with any
     counterexample, and, for a check stopped at the limit or out of
     memory, naming the configuration and saying its `CONSTANTS` are to be
     made smaller; when a configuration has no module of its name; when
     a `CONSTANT` or `CONSTANTS` entry names what no module declares a
     constant, or uses `<-`, since either can replace a property ([M3]);
     when a configuration uses a keyword other than `INIT`, `NEXT`,
     `SPECIFICATION`, `CONSTANT`, `CONSTANTS`, `INVARIANT`, `INVARIANTS`,
     `PROPERTY`, `PROPERTIES` and `CHECK_DEADLOCK TRUE` ([M3]), since
     others, such as `SYMMETRY`, `VIEW` and the constraints, can make
     TLC's result wrong, or checks no `PROPERTY` (item 4);
     and when `## Model` lacks a line for, or names beyond, an `INVARIANT`
     or `PROPERTY` identifier of the configurations, under the singular or
     the plural keyword.
   - `unchanged`: the copy equals the latest completed review's snapshot,
     and no delivered `major` finding of that review is other than `kept`
     ([M13]); it does not apply when that snapshot is missing.
   - `scripts/tlc.py DIR`, run on its own, checks the model directory DIR
     in the same way on a copy in a new temporary directory outside the
     tree, with the configuration refusals above and without the `## Model`
     comparison; it takes no lock, looks up and records no verdict, prints
     TLC's output and the verdicts, leaves nothing behind, and exits 0 only
     when every configuration passes.

6. **Dispositions.** A new `scripts/investigate.py dispose --name NAME
   --finding ID --as WORD [--note TEXT]` records a disposition, with any
   note, following the table "Disposition of a finding" below. It waits for
   the investigation's directory lock (`scripts/investigation_lock.py`) and
   writes `bare-history.json` under it; `bare` reads, drops, grades and
   appends to it within one hold of the lock, where today it appends
   without the lock. It refuses, naming it, a finding id the investigation
   has not delivered, and a finding of an entry written before this work
   lands. `checking` is refused `undisposed` while
   a delivered `major` finding of the latest completed review has no
   disposition, and names those findings. A `minor` finding
   needs none.

7. **The review.** The "Investigation review" part of
   `harness/barecheck/reference/check.md` is replaced, and the file's
   opening paragraph says what the review is now sent; the part's search
   of the web for how comparable work is designed, and its request for
   every material choice the Spec leaves open, are removed, and it keeps
   no other web search than for the outside tools a Spec names; it keeps
   treating `## Non-goals` as settled and `## Follow-ups` as later work.
   - It is one fresh turn ([M11]), whose prompt holds the checklist,
     `SPEC_RULES`, the snapshot's files, every earlier delivered finding
     of the investigation with its id, grade, disposition and note,
     grouped by run (those of entries written before this work as
     ungraded), and, from the second completed review on, the
     difference between the previous completed review's snapshot and this
     one. When either snapshot is missing, the review is taken as a first
     one: no difference and no downgrade.
   - It reports only what falls under an item of the checklist. Each
     finding in `harness/barecheck/scripts/bare.py`'s investigation answer
     form carries the item's label, its grade, the id of the earlier
     finding it raises again or none, and the passage it shows in: the
     path of the Spec or of a model file, the line it starts on, and its
     text, which may span lines. An answer with a label or grade the form
     does not name is unreadable, as a malformed answer is today. It does
     not raise again an earlier finding that is `kept`, or `minor` without
     a disposition, unless its passage has changed; nor one with another
     disposition that the current Spec settles. For a contradiction or a
     missing case that a change in the difference caused, it cites the
     changed place.
   - It takes the state transition tables and the model's listed
     properties as settled within the bounds the configurations set, and
     reports instead a row or property that disagrees with the Spec's
     text, a model assumption that contradicts it, and a state, event or
     actor the text describes that a table or the model leaves out, and
     a configuration whose properties state no progress (item 4). It
     checks the Spec's statements of outside tools and services against
     their current official documentation.
   - After the review, `scripts/investigate.py` drops a finding whose
     passage text is not text of the file it names in the snapshot, any
     run of spaces, line breaks and indentation matching any other
     ([M15]), keeping it in the entry, undelivered; and takes as none an
     earlier finding claimed to be raised again that the investigation has
     not delivered or that carries another label. It then grades `minor`,
     and marks downgraded, every `major` finding whose passage lies
     outside the difference and which raises again no `major` finding
     disposed `changed`, `excluded` or `deferred`. A passage lies inside
     the difference when one of its places in the file it names overlaps a
     line the difference adds, or the line just before or after a place
     where it removes lines.
   - The findings sent to the agent's tab carry their ids and grades, and
     the message `scripts/investigate.py` sends with them says that a
     passage is one place a concern shows, not the only place to change,
     replacing its present text that tells the agent to use the passages
     to locate the text.

8. **Adoption.** `scripts/investigate.py adopt`, and `scripts/todo_v3.py
   admit` of a Spec not yet admitted, which today already requires
   `--investigation NAME` and that investigation's `status.json` state
   `completed`, refuse while a review runs, when the latest completed review's
   snapshot is missing or differs from the current files, and when a delivered
   `major` finding of that review is not `kept`; these replace today's
   comparison with the latest review's `spec_sha256` and its refusal of a
   failed review. That snapshot's model passed, since a review starts only on
   one that passes (item 5). `scripts/investigate.py report` prints, besides
   the newest summary, every `major` finding of the latest completed review
   that is `kept`, with its note, and every downgraded and every dropped
   finding of every completed review, so the owner reads them before `/adopt`.
   `skills/adopt/SKILL.md` names these refusals among the cases where adoption
   admits nothing. The admission commit adds the model directory with the
   Spec, its files rewritten for the owner's home path and leak scanned as the
   Spec is (`relativize_own_home`, `scan_admission`). `scripts/todo_v3.py`
   refuses a lane's edit of its Spec's model directory, the files its
   admission commit added included, as it refuses a lane's edit of its Spec
   outside Execution notes. `scripts/check_repo_shape.py` admits a tracked
   model directory holding only `*.tla` and `*.cfg` files beside a Markdown
   Spec `docs/specs/NAME.md`, in every repository it checks.

9. **Each review is measured.** Each entry of `bare-history.json` records,
   beside its findings and their dispositions, the review's start and end
   times, the Spec's and the model's sizes in lines and bytes, the
   runtime, the names of the language models the review ran on (for
   Claude, every key of `modelUsage` in its answer; for Codex, the `MODEL`
   of `harness/workers/scripts/codex_client.py`; [M11]), the number of
   attempts, and the duration of the model check before it.

10. **The investigate agent's instructions.** In `scripts/investigate.py`,
    `SPEC_RULES` gains: "State each fact once, in the item, table row or
    measurement it belongs to. Elsewhere, refer to it by its item number,
    row id or measurement label instead of restating it." `SPEC_RULES`,
    given to the investigate agent and to the review, and the role and
    prohibitions, given to the agent, say what items 2 to 4 require of a
    Spec and permit editing the model directory besides the Spec. They
    tell the agent:
    - to answer every content item before its first `checking`, asking the
      owner those only the owner can answer;
    - to decide on the safe side (refuse what is not known, read nothing
      malformed, stop and report when unsure) a case that a table or model
      it writes shows the Spec leaves undecided, and to ask the owner only
      when the choice changes what the owner gets; a review's findings
      stay under the role's present rule that the owner decides first;
    - to check each statement the Spec makes of the tree against the tree;
    - to check the model with agent-harness's `scripts/tlc.py`, named by
      its path, while writing it, to read TLC's counterexamples, and to
      run `checking` and `dispose` where no shell timeout ends them (in the
      background, or with no timeout), since each may wait for the lock
      over another call's model check and then run its own, and a call
      killed every time before it records leaves the investigation unable
      to be adopted ([M4]);
    - to treat a finding as a concern, not a place: after the owner
      decides on one, to reread the whole Spec and change every passage
      the decision touches, and, before each `checking`, to check the
      whole Spec against every item of the checklist and settle what it
      finds;
    - after the owner decides on a delivered finding, to record its
      disposition, `kept` only on the owner's word with the owner's words
      quoted as its note.

11. **TLC is one pinned release, kept outside the tree.** `scripts/tlc.py`
    uses `tla2tools.jar` of TLA+ tools v1.7.4, the latest release that is not
    a prerelease (published 2024-08-05; v1.8.0 and `rolling` are prereleases,
    read through the GitHub API on 2026-12-02), downloaded from
    https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar
    and verified against SHA-256
    `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88` (sha1
    `bee4a54f3ee3d4afc347c3240ec2d9e93b075104`, as the release notes list). It
    is fetched on first use into a directory under
    `~/.local/share/agent-harness/` that holds only it, so no
    `CommunityModules.jar` its manifest names is loaded ([M3]); it is written
    to a temporary file there and renamed into place only once its checksum
    matches, so calls that fetch it at the same time never run a partial jar;
    it is never committed, and a jar in place that does not match is removed
    and fetched again. TLC runs on the `java` on `PATH`, which must be version
    11 or newer; on this Mac that is Corretto 11.0.30, which ran this jar on
    2026-12-02. The jar's classes target Java 8 at most, but no older `java`
    was tried.

### Records

12. **Decision units.** The work records decision units, their provenance
    stating the measurements in words, for: items 1, 2 and 6 to 8
    (provenance: the owner's words, idea row t-ah-20261119-181401,
    docs/specs/review-recheck.md, [M10], [M11] and [M13]); items 3 to 5
    (provenance: the owner's words, and docs/specs/spec-bare-check.md's
    removal of model checking, which the comparison of 2026-11-06
    grounded on cases where the Spec was correct and the code was wrong);
    and the `SPEC_RULES` sentence of item 10 (provenance: the owner's
    words and [M10]). Their relations, following
    `~/harness/agent-harness/harness/global/reference/governance-decisions.md`,
    include that item 7 supersedes d-ah-20261129-122617 (the review reads
    no earlier findings) and d-ah-20261129-122641 (the review keeps its
    web search for comparable designs and its request for open choices);
    that item 4 partly supersedes d-ah-20261105-190431 (a model for every
    Spec with steps or state) and item 5 partly supersedes
    d-ah-20261107-163346 (the adoption of docs/specs/spec-bare-check.md,
    under which no Spec carries a model); and that item 9 partly
    supersedes d-ah-20261129-122729 (nothing changes in how bare-check
    histories are kept).

13. **This investigation's evidence is kept.** The lane commits under
    `_dev/archive/formal-spec/` the classification of [M10]
    (`bare-findings/`, from `_dev/explore/bare-analysis/`: one record per
    finding with its kind, what could have settled it before the review,
    and the earlier finding it repeats, with a summary of each
    investigation) and the models of [M4], [M5], [M7], [M9] and [M13]
    with their configurations and TLC logs (`models/`, from
    `_dev/explore/formal-spec-model/`), the owner's home path in them
    rewritten as `relativize_own_home` rewrites a Spec. Both are in this
    investigation's worktree, which the lane uses (docs/specs/branch-lanes.md
    item 4).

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
| T13 | changed | * | — | changed | refuse: already disposed |
| T14 | excluded | * | — | excluded | refuse: already disposed |
| T15 | deferred | * | — | deferred | refuse: already disposed |
| T16 | kept | * | — | kept | refuse: already disposed |

When the owner later decides otherwise, the decision is made in the Spec's
text.

### Checklist answers

This Spec's tables and answers sit inside Scope, and it has no `## Model`,
because the form check and the tree of today admit neither the headings
nor a model directory this work adds.

- **Assumptions and dependencies**: the tree at main `00ce5bf81`; the
  `java` on `PATH` and access to GitHub for the jar's first download (item
  11); the lane using this investigation's worktree, which holds the
  material of item 13 (docs/specs/branch-lanes.md item 4).
- **External interfaces**: TLA+ tools (item 11, [M1] to [M3]); the
  standards and checklist of [M12]; the Claude and Codex calls of
  `harness/barecheck/scripts/bare.py` ([M11]).
- **System modes and states**: the table above; items 5, 6 and 8 together,
  modelled in [M13]. `checking`'s refusals are checks made in order within
  one call, not states. The jar (item 11) and a recorded verdict (item 5)
  are each written once and never change. A review's attempts keep
  today's behaviour (Terms).
- **Concurrency**: items 5, 6 and 8 ([M13]); calls that fetch the jar at
  the same time (item 11); `scripts/tlc.py DIR` shares only the jar with
  other calls (item 5).
- **Robustness**: item 5 (the copy, the limit, the process group, a
  leftover copy or group), items 5, 7 and 8 and the table (a missing
  snapshot), item 10 (shell timeouts), item 11 (a jar that does not match), and a failed
  review (Terms).
- **Stickiness**: an investigation open when the work lands is refused `form`
  until its Spec has `## Checklist` (item 5). Its entries written before this
  work are no completed review, so its next review is a first one and adoption
  waits for a graded review. An admitted Spec is neither changed nor refused,
  as the form check does not run at a readmission or a lane's start (item
  2).
- **Alternatives considered**: a TLA+ model for every Spec with steps,
  with Hypothesis stateful tests translated from it, which this
  investigation first wrote and replaced after the owner's words; a model
  only for concurrent actors, widened after [M13]; a second,
  reconsidering turn of the review (docs/specs/review-recheck.md), in
  place of item 7's one turn; findings without a passage, which an agent
  locates by searching anyway and which item 7's grading and text check
  need; this work and the third to sixth Follow-ups as one work, split
  after [M14].
- **Quality characteristics**: functional suitability: items 1 to 8;
  performance efficiency: the limit of item 5, and a prompt that grows
  with the earlier findings ([M11]); compatibility: the Stickiness
  answer; interaction capability: the refusals of items 5, 6 and 8, each
  naming its reason; reliability: items 5, 7 and 10; security: item 11's
  checksum; maintainability: one checklist file read by every script
  (item 1); flexibility and safety: not applicable, as the work adds no
  platform or setting and acts on no person or equipment.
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
  module. With it, a violated invariant ended with exit status 12 and
  wrote no file beside the module, no trace spec included; a false
  `ASSUME` ended with 10, an error evaluating the next-state relation with
  75, and a model that stops after three steps, with no step once it has
  stopped, with 11 (deadlock). The jar's `tlc2.output.EC$ExitStatus` lists
  0, 10 to 14, 75 to 77, 150 and 151 (parse errors), 152
  (`ERROR_STATESPACE_TOO_LARGE`), 153 (`ERROR_SYSTEM`) and 255 (`ERROR`).
  Its configuration reader `tlc2.tool.impl.ModelConfig` names the keywords
  `INIT`, `NEXT`, `SPECIFICATION`, `CONSTANT`, `CONSTANTS`, `INVARIANT`,
  `INVARIANTS`, `PROPERTY`, `PROPERTIES`, `CHECK_DEADLOCK`, `SYMMETRY`,
  `VIEW`, `CONSTRAINT`, `CONSTRAINTS`, `ACTION_CONSTRAINT`,
  `ACTION_CONSTRAINTS`, `TYPE` and `TYPE_CONSTRAINT`. Its manifest's
  `Class-Path` names `CommunityModules.jar`. A `CONSTANT` line naming a
  defined operator, `Inv <- Yes` or `Inv = TRUE`, turned a model whose
  invariant `Inv` fails (12) into a pass (0). A recursive model ended with
  75, a Java `StackOverflowError`, under `-Xss256k` and with 0 under
  `-Xss64m`. `bare` numbers a run one more than the entries already in
  `bare-history.json` (`scripts/investigate.py` line 658).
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
  formal-spec (1 and 2), each read and classified: 108 repeat an earlier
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
- [M11] `harness/barecheck/scripts/bare.py::check_investigation` runs one
  fresh turn with no earlier findings, and `bare-history.json`, which
  `scripts/investigate.py::bare` appends to, is read by no script of the tree
  but `bare`, which reads it only to append. Of the 11 histories kept, the
  largest are model-choice's (26 runs, 223 findings) and main-guard's (24
  runs, 159), whose findings with their passages take 185,786 and 114,616
  bytes as compact JSON. `scripts/investigate.py start` records the
  investigation's runtime, `claude` or `codex`, in `status.json`, and every
  review of the investigation runs on it. `bare.py` calls Claude with `--model
  opus`, an alias; a `claude -p --output-format json --model opus` call
  returned the resolved model, `claude-opus-5-5`, as the one key of
  `modelUsage`, with a `contextWindow` of 1,000,000 tokens. `codex debug
  models` of codex-cli 0.171.0 gives `gpt-6.2-sol` a `context_window` of
  500,000 tokens. `harness/workers/scripts/codex_client.py` pins Codex's model
  as `MODEL` (`gpt-6.2-sol`), and its comment says nothing in Codex's stream
  names the model.
- [M12] Read on 2026-12-02: the table of contents and clause 3 of the
  ISO/IEC/IEEE 29148:2018 sample
  (https://cdn.standards.iteh.ai/samples/72089/62bb2ea1ef8b4f33a80d984f826267c1/ISO-IEC-IEEE-29148-2018.pdf),
  which give 5.2.5 "Characteristics of individual requirements", 5.2.6
  "Characteristics of a set of requirements", 9.5.10 "System modes and
  states" and 9.6's sections, among them "Assumptions and dependencies",
  "External interfaces" and "Verification"; the characteristics' names,
  which the sample leaves out, from a secondary source
  (https://www.modernrequirements.com/?p=32595); the nine characteristics
  of ISO/IEC 25010 from https://iso25000.com/en/iso-25000-standards/iso-25010,
  which does not name its edition, nine being the count of the 2023
  edition (the 2011 edition has eight); and the USENIX SRE Design Review
  Checklist (https://usenix.org/sites/default/files/fall19_sre_checklist.pdf),
  whose sections include "Alternatives considered", "Stickiness" and
  "Robustness" and none named for concurrency. `major` and `minor` follow
  the defect classes of software inspection, in no standard's text read
  here.
- [M13] A TLC model of items 5, 6 and 8 (two Spec texts, two models of
  which one passes, two edits, one environment failure, only a `major`
  finding blocking the next review; 916 states, about a second) kept every
  adopted snapshot reviewed, its model passed and its `major` finding
  `kept`, and adopted the investigation once the edits stopped on a
  passing model. Three variants each left the investigation never
  adopted: with `unchanged` applying while a `major` finding is not
  `kept`, after such a finding is disposed `changed` and the Spec is
  reverted to the review's snapshot; with an environment failure recorded
  and reused as the model's verdict; and with `dispose` accepting
  `changed` on the review's snapshot, the owner disposing `changed` each
  time.
- [M14] The bare checks of this investigation, while its Scope also held
  the lane's part of the third to sixth Follow-ups, raised 13, 9, 22, 18,
  13 and 18 findings in its six runs, on a Spec of up to 5,310 words.
  After their first run, main-guard's raised 4 to 10 a run on a Spec of
  4,030 words, multi-spec's 0 to 10 on 4,020 and settled's 1 to 7 on
  1,938, each Spec's size being its latest.
- [M15] The passages of formal-spec's runs 6 to 8, 38 findings, were each
  found verbatim, within one line, on the line given, in the Spec that run
  read; the other investigations kept no copy of what each run read.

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
- No script judges whether a change settles the finding it is disposed
  for.
- The work uses neither Quint nor Alloy nor any model checker other than
  TLC.
- The work adds no checklist answers, table or model to a Spec already
  admitted.

## Follow-ups

- Measure, over the first investigations reviewed after this work lands,
  the new and repeated findings of each run, their grades, the downgraded
  and dropped ones, and the runs until adoption, against [M10] and [M14].
- Confirm on the first investigation after this work lands the jar's
  download, a graded review on each runtime with its `modelUsage` keys,
  and TLC's time for each configuration.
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
