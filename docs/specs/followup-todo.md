# A row that must be done after another stays its own row and is carried as the next step by the earlier row's lane

## Scope

On 2026-10-21 the session asked, in Japanese: 「行 admit-no-start を TODO に登録したあと、その行の id をこの行の「この行が終わってから始める」記録に入れるのは誰か。これは前に話したとおり、私が登録の直後に入れます。」 ("this row" is t-ah-20261020-160327.)

The owner answered: 「2あら？これって仕組みとして設計されていないんだっけね？mainでいっか。でもmainなら強制力がなくない?自動化は流石に厳しいのかな。選択するtodoと対象のtodoを紐づけるみたいな形で続けられそうだけど. あーでも独立ではない試行もまとめてやるという将来的な構想である場合そこの境界が難しいな。そもそもその場合分けるべきなのかも気になるし.とするとさ、あとでやらないといけないタイプのtodoをその前のtodoの作業役にやらせる（タスクの次ステップとしてまとめてやらせる）方が筋が良い気がするんだよね/」

The session said, in Japanese: 「はい、自動でつなぐ仕組みはありません。今できるのは、登録したあとに手で「この行が終わってから始める」記録を書き足すことだけです。」「「あとでやる TODO を、前の TODO の作業役に次の手順としてやらせる」という案は、今はまだどこにも設計されていません。この案を TODO にして、調べ役に仕様を書かせますか？」 Then: 「「あとでやる TODO を、前の TODO の作業役に次の手順としてやらせる」という考えそのものを、TODO にしますか？」

The owner answered: 「TODOにする」

On 2026-10-21, after the first draft of this Spec, the session asked, in Japanese:

1. 「前の TODO の作業役」は、前の行を実際に作る作業役ですか（今の案）？ それとも、前の行の仕様を書く調べ役ですか？
2. 今の案では、仕様と行は2つのままにして、1つのレーンで両方作ります。そうではなく、あとの仕様を前の仕様に入れて、行を1つにしますか？
3. TODO の決まりには「1つの行に1つのレーン」とあります。1つのレーンで2つの行を作れるように、この決まりを書き換えてよいですか？
4. 「この行が終わってから始める」記録は、決まりでは、作るのに前の行の中身が必要なときだけ使うことになっています。順番を決めるためだけに使ってよいですか？（admit-no-start の5回目にも同じ質問が出ています。）
5. 次の手順の、さらに次の手順は運びません。また、前の行が「残りを別の行にする」や「ほかの行にまとめる」で終わると、つながりは切れて、ふつうの順番待ちになります。これでよいですか？
6. 「次の手順」としてつなぐかどうかは、今の案では main が登録のときに決めます。そうではなく、あとの仕様を書く調べ役が、仕様を渡すときに書き添えますか？

The owner answered: 「1あら？writerとかreviewerとか実行途中のものでは？すでに実行されているはずだよね？されていないのであればそのspec作成役だが、私の想定だとそれは起こるケースとして稀だろう.
2　１つにしたい.
3それなら１つのtodoにまとめる、方が好きだ
4?
5それは困る
6はい」

On 2026-10-21, after the first draft of this Spec, the session asked question 4 again, in Japanese: 「TODO の各行には、「この行が終わるまで、こちらは始めない」と書く欄があります。決まりでは、この欄を使ってよいのは、作るのに前の行でできたものが必要なときだけです。たとえば、前の行で作るコマンドを、こちらの行が使う場合です。今回はそうではありません。前の行の中身が要るからではなく、あなたが「この順番でやる」と決めたから待つ、という場合です。たとえば admit-no-start は、行 t-ah-20261020-130217（調査役の道具）を待ちます。こういう「順番を決めただけ」の待ちにも、この欄を使ってよいですか？」

The owner answered: 「使ってOK」

After the second draft of this Spec, which merged the later Spec into the earlier row's Spec, the owner asked: 「もしかしてまとめない方が良いか？確かに複数のtodoを1laneで持った方が壊れなさそうだね.君はどう思う/」

The session answered, in Japanese: 「私は、まとめずに、行を別々のまま1つのレーンで作る形（1回目の案）のほうが壊れにくいと思います。まとめる形（今の案）の弱いところ: 前の行の仕様の中身を書き換えます。そのたびにあなたの言葉が要ります。書き換える作業が複雑です。見出しをずらす、作る範囲を出し直す、元の行を取りやめにする、その行を待っていた行を付け替える、などがあります。そのどこかで壊れるおそれがあります。「残りを別の行にする」で終わったとき、次の手順が引き継がれたかを確かめる仕組みがありません。別々のまま1つのレーンで作る形の良いところ: どちらの仕様も書き換えません。それぞれの行が、自分の受け入れの確認と、あなたの言葉を持ったままです。終わったかどうかも、行ごとに確かめられます。別々のまま作る形で、直すところ: TODO の決まりにある「1つの行に1つのレーン」を書き換える必要があります。1回目の案では、前の行が「残りを別の行にする」で終わると、つながりが切れました。あなたが「困る」と言った点です。つながりを自動で付け替えるように直す必要があります。どちらの形でも、すでに動いているレーンに途中から足せないことは同じです。」 It then asked whether admit-no-start and row t-ah-20261020-160327, already merged into one Spec, should be split again.

The owner answered: 「OKそうしましょう まとめてしまったものはまとめてOK」

On 2026-10-21 the session asked, in Japanese: 「あなたは、「あとから出てきた TODO は、いま前の行を作っている作業役にやらせる」と言いました。ところが、すでに動いているレーンに、あとから作る範囲を足すことは、前の決まり（d-ah-20261019-030409）で禁止されています。そのため今の案では、次のように進めます。動いているレーンは、自分の行の分だけを仕上げて、取り込みます。同じ行の続きのレーンを開いて、次の手順の行をそこでやります。この形でよいですか？ それとも、前の決まりを変えて、動いている作業役に途中から渡しますか？ 途中から渡す場合は、controller が作業役に知らせる仕組みも必要になります。」

The owner answered: 「Ok」

Before that, the owner said 「前の報告の「決まっていない点」の1〜3って私が前提変えたから無効では？」, and the session answered that try2's adoption-words and remainder-carry no longer apply and running-lane remains.

After the third draft of this Spec, the session asked, in Japanese:

1. すでに TODO に登録済みの行を、あとから「次の手順」としてつなぐとき、あなたの言葉を改めてもらわずにつないでよいですか？（行の中身は変わりません。）
2. TODO の決まりのうち「この行が終わってから」の欄の段落は、この仕様と admit-no-start の仕様の両方が書き換えます。同じ段落を2つのレーンが書き換えないように、この仕様だけが書き換えることにしてよいですか？
3. 前の行が、引き継ぎ先なしでただ取りやめになった場合、次の手順の行は、取りやめになった行を待ったままになります。これは、ほかの行と同じ扱いです。これでよいですか？
4. 前の行が、自分の次の手順の行に「まとめる」で終わった場合、まとめた先の行は「次の手順」ではなく、ふつうの行になります。これでよいですか？

The owner answered: 「1OK 2OK 3OK 4OK」

After the fourth draft of this Spec, the session asked, in Japanese:

10. 決まりの書き換え（「順番を決めただけの待ちにも『この行が終わってから』の欄を使ってよい」）は、この仕様だけが行います。一方で admit-no-start は、この書き換えを前提にしています。admit-no-start は、この「次の手順」の行が終わってから始めますか？
11. 続きのレーンが動いている最中に、また次の手順が出てきたとします。その場合、そのレーンもまた「続きあり」で取り込み、次のレーンが続きをやります。これが何度くり返されてもよいですか？ それとも、回数に上限を設けますか？

The owner answered: 「10この仕様だけ 11はよくわからんなんだこれ」

The session asked again: 「admit-no-start は、この書き換えを前提にしています。なので、admit-no-start は「次の手順」の行が終わってから始める、でよいですか？ 「はい」か「いいえ」で大丈夫です。」 and explained 11: 「行 A のレーンが動いています。そこに、A の次の手順 B が出てきました。動いているレーンには足せないので、A のレーンは自分の分だけ仕上げて取り込みます。そして「A の続き」のレーンを新しく開き、そこで B を作ります。その「A の続き」のレーンが動いている最中に、さらに次の手順 C が出てきました。このレーンにも足せないので、また自分の分だけ取り込みます。そして「A の続きの続き」のレーンを開いて、C を作ります。次の手順が出てくるたびに、これがくり返されます。質問は、このくり返しに回数の上限を決めるかどうかです。決めない場合は、何回でもくり返します。」

The owner answered: 「はい
11まあこれは仕方がないのでとりあえず続きの続きでいいと思う.むしろ私は仕事を止めない、ことを重視している」

On 2026-10-21, after the fifth draft of this Spec, the session asked, in Japanese:

「「続き」のレーンも、取り込むときは毎回あなたの許可を待ちます。次の手順があとから何度も出てくると、そのたびに許可待ちが1回増えます。
- **A**: 今までどおり、毎回あなたが許可する
- **B**: 「続き」の取り込みに限って、許可を待たずに進める

どちらにしますか？」

The owner answered: 「B」

On 2026-10-21, after the sixth draft of this Spec, the session asked, in Japanese, about the admit-no-start draft:

「7. TODO の決まりには、「取りやめになった待ち先は、controller が自分で外す」と書いてあります。これは、この仕様の判断役のやり方と違います。この決まりの段落を書き直すのは「次の手順」の仕様です。そのとき、判断役のことも書かせますか？」

The owner answered: 「7controllerが判断役に判断させる. にしようか.」

The session asked, about this draft:

「B の「許可を待たない」範囲を、今は一番せまく取っています。あとから出てきた次の手順のせいで、「続きあり」で取り込むときだけです。行を最後まで仕上げる取り込みには、今までどおり許可が要ります。この範囲でよいですか？」

The owner answered: 「B OK」

On 2026-10-21, after the seventh draft of this Spec, the session asked, in Japanese:

「1. この行が先に終わるので、admit-no-start ができるまでの間、決まりには「判断役が判断する」と書いてあるのに、判断役はまだいない状態になります。その間、待っている行は今までどおり待たせておく、と決まりに書き添えてよいですか？
2. 前に「前の行が取りやめになったら、次の手順の行は待ったままにする」と決めました（3OK）。判断役ができたあとは、次の手順の行も判断役に回しますか？ それとも、待ったままにしますか？」

The owner answered: 「1OK 2回す」

After the eighth draft of this Spec, the session asked, in Japanese:

「8. 依存先が取り消された行の「次の手順」に、判断役が「直す」と答える場合です。仕様に取り消された行の名前が残っていると、登録が拒否されます。どちらにしますか？
   - 判断役がその部分を消す
   - 登録のときに許す
   → おすすめ：判断役が消す
9. 「判断役ができるまで行は待つ」という文を、admit-no-start の仕様にも入れますか？ → おすすめ：はい
10. その文は、判断役ができた後は古くなります。admit-no-start が実装されるときに消しますか？ → おすすめ：はい」

The owner answered: 「8判断役が消す 9はい 10はい」

On 2026-10-22, after the ninth draft of this Spec, the session said, in Japanese: 「「全部おすすめで」でも大丈夫です。」 It then asked:

「**followup-todo**

8. 「判断役ができるまで行は待つ」の文について、次の分け方でよいですか？ → おすすめ：はい
   - ルールの説明（todo-v3.md）に書くのは、followup-todo だけです。
   - admit-no-start は、自分の仕様の中に書くだけにします。
9. admit-no-start ができたときに消すのは、その1文だけにします。まわりの文は変えません。これでよいですか？ → おすすめ：はい」

In the same list, for the admit-no-start draft: 「4. followup-todo で決めた「判断役が、取り消された行の名前を仕様から消す」も、admit-no-start で作りますか？ → おすすめ：はい」

The owner answered: 「OK. 全部おすすめで」

So:

1. A TODO that has to be done after another TODO is given to the worker of that earlier TODO, as the next step of its task (「あとでやらないといけないタイプのtodoをその前のtodoの作業役にやらせる（タスクの次ステップとしてまとめてやらせる）」). That worker is the lane implementing the earlier row (「writerとかreviewerとか実行途中のもの」). When the earlier TODO is not yet a row, the later work goes to the writer of its Spec (「されていないのであればそのspec作成役だが、私の想定だとそれは起こるケースとして稀だろう」); this Spec only refuses that case and says so.
2. The later TODO stays its own row with its own Spec, Acceptance and adoption, and is not merged into the earlier Spec. One lane builds both rows (「OKそうしましょう」 to 「まとめずに、行を別々のまま1つのレーンで作る形（1回目の案）」). This replaces 「１つにしたい」 and 「１つのtodoにまとめる、方が好きだ」, which the second draft followed. The rule of one lane per row in `docs/specs/todo-v3.md` section 3.8 is rewritten so that a lane implements a row and its next steps (「「1つの行に1つのレーン」を書き換える必要があります」).
3. The link is recorded in the later row's `depends_on`, for an order the owner chose and not for a built result (「使ってOK」). `docs/specs/todo-v3.md` section 3.6 is amended to allow such an order.
4. A next step's own next step, and a next step of a row that ends in REMAINDER or CONSOLIDATE, are not lost (「それは困る」); the link moves to the surviving row automatically (「つながりを自動で付け替えるように直す必要があります」).
5. The writer of the later Spec says it is a next step when handing the Spec over (「はい」 to question 6). The link is then made by a mechanism, in the command that records it, not by a separate hand edit afterwards (「でもmainなら強制力がなくない?」, 「選択するtodoと対象のtodoを紐づけるみたいな形」).
6. The controller does not discover or make links by itself (「自動化は流石に厳しいのかな」).
7. Nothing is added to a lane already running (「すでに動いているレーンに途中から足せないことは同じです」). A lane already running for the earlier row finishes only its own row and lands; a continuing lane of the same row then opens and does the next step (「Ok」 to 「動いているレーンは、自分の行の分だけを仕上げて、取り込みます。同じ行の続きのレーンを開いて、次の手順の行をそこでやります。」). The controller is not taught to notify a running worker.
8. admit-no-start and row t-ah-20261020-160327 stay one Spec (「まとめてしまったものはまとめてOK」); this Spec does not split them.
9. A row already in the queue is linked as a next step without new `/adopt` arguments; its Spec's requirements do not change (「1OK」).
10. This Spec alone rewrites the `depends_on` paragraph of `docs/specs/todo-v3.md` section 3.6; admit-no-start does not (「2OK」), except that its implementation removes the one sentence of point 18 (point 22).
11. When the earlier row is dropped with no surviving row, its next steps keep waiting on it, like any other row (「3OK」), until the judge exists; point 19 says what happens after.
12. When the earlier row ends by CONSOLIDATE into one of its own next steps, that row becomes an ordinary row, not a next step (「4OK」).
13. admit-no-start starts after this row is done (「10この仕様だけ」, then 「はい」). How that order is recorded belongs to the admit-no-start Spec; this Spec does not change that Spec or its row.
14. There is no limit on how many times this repeats. A next step admitted while a continuing lane of R is running makes that lane land CONTINUE too, and R's following lane carries it (「まあこれは仕方がないのでとりあえず続きの続きでいいと思う」). Work is not stopped for a late next step (「むしろ私は仕事を止めない、ことを重視している」).
15. The CONTINUE landing that a late next step forces does not wait for the owner's permission (「B」 to 「「続き」の取り込みに限って、許可を待たずに進める」), so a late next step adds no owner wait (「そのたびに許可待ちが1回増えます」). Only that landing is exempt (「「続き」の取り込みに限って」): any other landing, including the DONE landing that finishes R and its chain, still needs the owner's answered LANDING request as today.
16. That narrowest reading of 「B」 is the owner's (「B OK」 to 「あとから出てきた次の手順のせいで、「続きあり」で取り込むときだけです。行を最後まで仕上げる取り込みには、今までどおり許可が要ります。」).
17. When this Spec rewrites the `depends_on` paragraph of `docs/specs/todo-v3.md` section 3.6 (point 10 above), that paragraph no longer says the Controller re-evaluates a `dropped` dependency and removes it by itself; it says the Controller has the judge decide (「7controllerが判断役に判断させる. にしようか.」). The judge, a waiting row's investigation worker that answers cancel or update, is defined and built by the admit-no-start Spec; this Spec only words section 3.6 and builds no judge.
18. Until the judge exists, section 3.6 also says, a waiting row whose dependency is `dropped` keeps waiting, as it does today (「1OK」 to 「その間、待っている行は今までどおり待たせておく、と決まりに書き添えてよいですか？」).
19. Once the judge exists, a next step of a row dropped with no surviving row is given to the judge like any other waiting row, and does not keep waiting (「2回す」 to 「判断役ができたあとは、次の手順の行も判断役に回しますか？ それとも、待ったままにしますか？」). Sections 3.6 and 3.8 say so; this Spec builds nothing for it, and gives a next step no different treatment from the judge.
20. When the judge answers update (「直す」) for a next step whose earlier row is dropped, the judge removes the `## Next step of` section from the revised Spec (「8判断役が消す」 to 「判断役がその部分を消す」). `admit` is not made to accept a hand-off naming a dropped row (not 「登録のときに許す」): it keeps refusing it (item 2), and the revised Spec, without the section, is admitted as an ordinary row. Section 3.8 says so; the judge is built by the admit-no-start Spec, and this Spec builds nothing for it.
21. The admit-no-start Spec also states that a waiting row keeps waiting until the judge exists (「9はい」 to 「「判断役ができるまで行は待つ」という文を、admit-no-start の仕様にも入れますか？」). That is the admit-no-start Spec's own text; this Spec does not change that Spec. Point 23 says where each Spec writes it.
22. The sentence of point 18 is stale once the judge exists, and is removed when admit-no-start is implemented (「10はい」 to 「その文は、判断役ができた後は古くなります。admit-no-start が実装されるときに消しますか？」). So `docs/specs/todo-v3.md` says it in that one sentence of section 3.6 only, and section 3.8 refers to section 3.6 instead of repeating it, so that removing that sentence leaves nothing stale. Removing it is admit-no-start's work; this Spec writes it and does not remove it.
23. In the rule text, `docs/specs/todo-v3.md`, only this Spec writes the sentence that a row waits until the judge exists; admit-no-start writes it only in its own Spec, and does not write it into `docs/specs/todo-v3.md` (「OK. 全部おすすめで」 to 8: 「ルールの説明（todo-v3.md）に書くのは、followup-todo だけです。」「admit-no-start は、自分の仕様の中に書くだけにします。」).
24. When admit-no-start is built, it removes that one sentence only and changes no sentence around it (「OK. 全部おすすめで」 to 9: 「admit-no-start ができたときに消すのは、その1文だけにします。まわりの文は変えません。」). This Spec therefore writes it as a whole sentence that starts its own clause of section 3.6, which no other sentence of `docs/specs/todo-v3.md` refers to, so that removing it alone leaves no text there on the time before the judge exists.
25. The judge removing the dropped row's name from the Spec (point 20) is built by admit-no-start (「OK. 全部おすすめで」 to admit-no-start's 4: 「followup-todo で決めた「判断役が、取り消された行の名前を仕様から消す」も、admit-no-start で作りますか？」). This Spec builds nothing for it.

### Facts this Spec relies on (main at b205ff1d)

- `scripts/todo_v3.py` `admit` adds one row per new Spec through `new_row`, with `depends_on` `[]`, and has no way to set it; on a Spec that already has a row it only re-derives Owned paths, and refuses that while the row has an open lane. `reconcile` with REMAINDER or CONSOLIDATE rewrites other unfinished rows' `depends_on` from the reconciled row to the surviving row and writes a note only into the reconciled row's Spec.
- `ready_rows` lists an `open` row only when every row in its `depends_on` is `done`. `contract_for`, `worker_brief`, the `acceptance` mode, `run_acceptance` and `validate_lane` each read one row's Spec only. The contract's acceptance entry is `python3 scripts/todo_v3.py acceptance --row R`, which the controller's landing preparation runs in the lane worktree.
- `harness/farm/spec.py` `preflight` runs before the landing merge, refuses every landing, whatever its outcome, without `--owner-approved` and an `--owner-input` naming the owner's answered, approving LANDING request for the row and lane head, and refuses DONE on unfinished dependencies. `finish` reconciles after the merge, withdraws the row's pending LANDING requests, and commits only the queue, the lane's own row's Spec, `docs/human-input.jsonl` and a derived Spec.
- The herdr-ops round script files a pending owner LANDING request for each round that exits 0, and the controller Spec has the owner land a lane by passing `--owner-approved` and `--owner-input` to the landing command.
- `docs/specs/todo-v3.md` section 3.6 allows `depends_on` only for real implementation dependencies, and section 3.8 says 1 Spec = 1 Row and that one row has at most one lane at a time. Section 5.4 and d-ah-20261019-030409: no path is added to an open lane. Section 3.6 also says that when a dependency is `dropped` the Controller re-evaluates it and removes it when another implementation is possible, with no owner approval.
- The admit-no-start draft (`_dev/explore/admit-no-start/spec.md`, not on main) gives a waiting row whose dependency is `dropped` to a judge, which answers cancel or update; it does not edit section 3.6.
- On main no code acts on a `dropped` dependency: `ready_rows` never lists a row with one, so the row waits; neither the queue script nor the controller re-evaluates or removes it.

### Finished behaviour

1. A hand-off Spec F may hold an optional level-two section `## Next step of` whose body is exactly one row id in backticks, R. Its writer adds it when handing F over. `validate` refuses any other body, or one that names a row not in the queue or F's own row.
2. `python3 scripts/todo_v3.py admit --spec F ...` on such an F admits F as a new row, with the owner's `/adopt` arguments as today, or readmits F's existing row, without them as today. In the same commit as the row, the queue lists R in F's `depends_on`; a readmission that adds it also writes an Execution note naming R and the given `--why`. It refuses, changing nothing, when R is not a row (the message says an earlier TODO not yet admitted takes the later work from the writer of its Spec), when R is `done` or `dropped`, when R is F's own row, when F's existing row is `done` or `dropped`, and when F's row has an open lane or is carried by one. Linking an existing row by readmission needs no `/adopt` arguments. The Python function stays `todo_v3.admit(root, F, basis=..., why=...)`; the command has no new option.
3. Row F is a next step of R while F is `open`, F's `depends_on` lists R and F's `## Next step of` names R. `todo_v3.direct_next_steps(rows, specs, R)` lists those rows by id, and `todo_v3.next_steps(rows, specs, R)` lists them followed by their own next steps, the whole chain.
4. F is not dispatched on its own while R is unfinished, because it depends on R. A lane for R carries the whole chain:
   - `contract_for(R)` lists, in `owned_paths`, R's and every carried Spec and their Owned paths, and refuses unless each of those Specs is committed. Its acceptance entry stays `python3 scripts/todo_v3.py acceptance --row R`.
   - `ready_rows` checks R against other open lanes with the carried Owned paths included.
   - `worker_brief(R)` reproduces R's Spec and then, for each carried row, a paragraph naming the row and its Spec followed by that Spec's text, telling the worker to implement it in the same lane.
   - `run_acceptance(R)`, and so `todo_v3.py acceptance --row R`, runs R's Acceptance and then each carried row's in order, and fails with the first failure, naming the failing row. The `acceptance` mode applies its notes-only check to each carried Spec too.
   - `validate_lane` treats each carried Spec as notes-only, like R's, and accepts a changed path within R's or a carried row's Owned paths and within the contract.
5. R may already have an open lane when F is admitted. That lane's contract is not extended (section 5.4). `todo_v3.late_next_steps(root, R, owned_paths)` lists, by id, each next step in R's chain whose Spec is not in the given lane ownership. `todo_v3.next_step_issues(root, R, owned_paths)` lists each of those, and each next step that waits on an unfinished row outside the chain. `harness/farm/spec.py` `preflight` refuses a DONE landing of R while that list is not empty, before the merge, naming CONTINUE. The running lane so finishes R's own work and lands CONTINUE, and R's next lane, whose contract is made afresh, carries the chain. This repeats with no limit: a next step admitted while that continuing lane runs makes it land CONTINUE in the same way, and the lane after it carries the whole chain, including both late next steps.
6. A CONTINUE landing of R whose lane ownership leaves `late_next_steps` not empty needs no owner approval: `preflight` accepts it without `--owner-approved` and `--owner-input`, before and after the merge, and still requires the outcome, the note, main and the other landing checks. So the session lands it by passing only `--outcome CONTINUE` and `--note` to the landing command, without waiting for the owner. The LANDING request the round filed is withdrawn by `finish`, as after any landing. Every other landing still needs `--owner-approved` and an answered approving LANDING request, unchanged: DONE, REMAINDER and CONSOLIDATE of any lane, and CONTINUE of a lane that carries every next step in R's chain.
7. `reconcile R DONE` refuses while R or a carried row waits on an unfinished row outside the chain. On success it sets R `done` as today and every carried row `done` with the reason `Reconciliation <commit> <F> DONE: Next step of <R>; <note>`, in the same queue write. CONTINUE leaves the chain as it is.
8. `reconcile R REMAINDER` and `reconcile R CONSOLIDATE` move R's direct next steps to the surviving row S: besides rewriting their `depends_on` as today, each next step's `## Next step of` is rewritten to name S, and an Execution note records the move. A next step that is itself S loses its `## Next step of` and its dependency on R, and is an ordinary row. These Spec writes and the queue write succeed or are restored together, and `harness/farm/spec.py` `finish` commits those Specs with the queue.
9. `docs/specs/todo-v3.md` section 2.3 lists `## Next step of` as an optional hand-off section. Section 3.6 says `depends_on` also records an order the owner chose, where the later row needs nothing the earlier row builds, and a next step's link. This Spec is the only one that rewrites that paragraph of section 3.6. In it, the sentences saying the Controller re-evaluates a `dropped` dependency and removes it are replaced by one saying the Controller does not re-evaluate or remove it by itself but has the judge decide what happens to the waiting row, the judge and its answers being defined by the Spec that adds it (admit-no-start), and that a next step of the dropped row goes to the judge too; one more sentence, the only text in `docs/specs/todo-v3.md` on the time before the judge exists and the one admit-no-start's implementation removes, alone and without changing the sentences around it, says that until that judge exists such a waiting row keeps waiting, as it does today. That sentence starts with "Until that judge exists" and no other sentence refers to it. Section 3.8 says a lane implements one row and that row's next steps, describes items 2 to 8, says readmission to link needs no new owner words, says the CONTINUE landing of item 6 needs no owner approval, and says a next step of a row dropped with no surviving row is, like any other dependant of a dropped row, given to the judge (section 3.6), without repeating section 3.6's sentence on the time before the judge exists, and that a judge answering update for such a next step removes its `## Next step of` from the revised Spec, because `admit` refuses a hand-off naming a dropped row. The paragraph on v3 landing that requires `--owner-approved` names that one exception. `docs/specs/spec-writing.md` tells the writer of a spec to add `## Next step of` at hand-off when the work must be done by an existing row's lane.

With this built, a later TODO is linked by its Spec's writer and one `admit`, and a late one costs no owner wait. admit-no-start and row t-ah-20261020-160327 are not relinked: they stay one Spec.

Files that change: `scripts/todo_v3.py`, `harness/farm/spec.py`, `docs/specs/todo-v3.md` and `docs/specs/spec-writing.md`.

### Non-goals

- The controller does not find or make next-step links, does not land anything by itself, and does not change.
- No message is sent to a worker already running in R's open lane, and an open lane's contract is not extended.
- No new row field and no new command-line option or mode; the link lives in `depends_on` and the Spec section.
- No change to how an ordinary `depends_on` dependency or CONTINUE behaves, or to rows whose dependency is dropped; a next step whose earlier row is dropped with no surviving row is not released or relinked by this Spec, and once the judge exists it is given to the judge exactly as any other waiting row is.
- The controller does not notify a running worker of a next step, and d-ah-20261019-030409 is not changed.
- admit-no-start and row t-ah-20261020-160327 are not split again.
- No limit on the number of continuing lanes of R, and no owner question when a late next step makes a lane land CONTINUE again.
- This Spec does not record or change the order between admit-no-start and this row; that belongs to the admit-no-start Spec.
- The herdr-ops round script still files a LANDING request for every round that exits 0, and the controller Spec is not changed.
- No landing other than the CONTINUE of item 6 loses its owner approval.
- No judge is built and no code changes for a `dropped` dependency; section 3.6 only says the Controller has the judge decide, and the admit-no-start Spec builds the judge.
- `admit` is not made to accept a hand-off whose `## Next step of` names a dropped row; the judge removes that section.
- The admit-no-start Spec is not changed. This Spec does not remove the sentence on the time before the judge exists; admit-no-start's implementation does, and removes nothing else.

## Owned paths

- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261001-233739.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261014-163314.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-122804.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/t-ah-20261017-032330.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/test_failure_guards.py`

## Acceptance

`python3 -c 'import os,re,sys,json,atexit,shutil,tempfile,inspect,tomllib,types,subprocess as s,pathlib as p;d=tempfile.mkdtemp();atexit.register(shutil.rmtree,d,True);t=p.Path(d)/"r";s.run(["git","clone","-q",".",str(t)],check=True);s.run(["git","-C",str(t),"checkout","-q","-B","main"],check=True);C=[];P=s.Popen;s.Popen=type("G",(P,),{"__init__":lambda self,a,*k,**w:(C.append(a),(_ for _ in ()).throw(OSError("controller start blocked"))) if "controller.py" in " ".join(map(str,a if isinstance(a,(list,tuple)) else [a])) else P.__init__(self,a,*k,**w)});q=chr(96);N={"a":"README.md","b":".gitignore","c":".env.example","g":"AGENTS.md","e":"docs/sources.md","f":"docs/TODO.policy.json","x":"harness/verify/receipt_run.py","m":"scripts/render_harness.py","n":"scripts/check_repo_doc_pair.py","k":"scripts/new_todo.py"};S=lambda k:"docs/specs/zz-next-"+k+".md";H=lambda k,c,r=None:(t/S(k)).write_text("# z\n\n## Scope\n\nThe owner said: x. Edit "+q+N[k]+q+".\n\n"+("## Next step of\n\n"+q+r+q+"\n\n" if r else "")+"## Acceptance\n\n"+q+c+q+"\n");v="python3 scripts/todo_v3.py validate";sys.path[:0]=[str(t/"scripts"),str(t/"harness/farm")];import todo_v3 as V;import spec as F;X={"investigation":"zz-inv"} if "investigation" in inspect.signature(V.admit).parameters else {};g=t/"_dev/explore/zz-inv";g.mkdir(parents=True);(g/"status.json").write_text(json.dumps({"state":"completed"}));(g/"report.md").write_text("x\n");A=lambda k,w="x":V.admit(t,S(k),owner_words=w,why="y",**X)["id"];[H(k,v) for k in "acexm"];a,c,e,x,m=[A(k) for k in "acexm"];H("b","test -f zz-b-done",a);b=A("b");H("g",v,b);G=A("g");(t/S("c")).write_text((t/S("c")).read_text().replace("## Owned paths","## Next step of\n\n"+q+a+q+"\n\n## Owned paths",1));V.admit(t,S("c"),owner_words="",why="z");H("f",v,e);f=A("f");H("n",v,m);n=A("n");rows,specs=V.load(t);R={x["id"]:x for x in rows};assert (R[b]["depends_on"],R[c]["depends_on"],R[G]["depends_on"],R[f]["depends_on"])==([a],[a],[b],[e]),("admission did not link a hand-off to the row it names",R[b],R[c],R[G]);assert not s.run(["git","status","--porcelain","--",V.QUEUE,*map(S,"bcgf")],cwd=t,capture_output=True,text=True).stdout,"admission left the queue or a Spec uncommitted";assert [x["id"] for x in V.next_steps(rows,specs,a)]==sorted([b,c])+[G],"next_steps does not list the chain";Y=[x["id"] for x in V.ready_rows(t)];assert a in Y and not {b,c,G}&set(Y),("ready rows wrong",Y);Z={};exec("def z(i):\n H(\"z\",v,i)\n try:V.admit(t,S(\"z\"),owner_words=\"x\",why=\"z\",**X)\n except V.V3Error:return 1\n return 0",{"V":V,"t":t,"S":S,"H":H,"v":v,"X":X,"N":N},Z);N["z"]="README.md";assert Z["z"]("t-ah-00000000-000000"),"admit accepted a hand-off naming an unknown row";(t/S("z")).unlink();T=tomllib.loads(V.contract_for(t,a,"zz-lane"));O=T["owned_paths"];assert all(x in O for k in "bcg" for x in [S(k),*specs[S(k)].owned_paths]),("contract does not own the chain",O);assert T["acceptance"][0]["command"]==["python3","scripts/todo_v3.py","acceptance","--row",a],"contract acceptance changed";W=V.worker_brief(t,a);assert all(specs[S(k)].text in W for k in "bcg"),"worker brief does not carry the chain";os.chdir(t);assert V.main(["acceptance","--row",a,"--root",str(t)])!=0,"acceptance of the earlier row ignored a failing next step";(t/"zz-b-done").write_text("x");assert V.main(["acceptance","--row",a,"--root",str(t)])==0,"acceptance of the earlier row failed after its next steps passed";h=s.run(["git","rev-parse","HEAD"],cwd=t,capture_output=True,text=True).stdout.strip();K=lambda r,o:types.SimpleNamespace(row_id=r,spec=R[r]["spec"],lane="zz-lane",owned_paths=o,forbidden_paths=[],acceptance=[]);I={"id":"zz-in","type":"LANDING","recipient":"owner","status":"answered","answer":"OK","rows":[a],"evidence":[h]};U=V.input_records;V.input_records=lambda r,read=None:[I];Q=types.SimpleNamespace(owner_approved=True,owner_input="zz-in",outcome="DONE",note="n",remainder_spec=None,target=None);L=[o for o in O if o!=S("g")];exec("def y():\n try:F.preflight(t,K(a,L),None,h,Q)\n except ValueError as e:return str(e)\n return \"\"",{"F":F,"t":t,"K":K,"a":a,"L":L,"h":h,"Q":Q},Z);assert G in Z["y"]() and "CONTINUE" in Z["y"](),"a DONE landing whose lane does not carry a next step was not refused before the merge, naming CONTINUE";assert F.preflight(t,K(a,O),None,h,Q)==R[a],"a DONE landing that carries its next steps was refused";V.input_records=U;P0=types.SimpleNamespace(owner_approved=False,owner_input=None,outcome="CONTINUE",note="n",remainder_spec=None,target=None);exec("def u(o,P):\n try:F.preflight(t,K(a,o),None,h,P)\n except ValueError as e:return str(e)\n return \"\"",{"F":F,"t":t,"K":K,"a":a,"h":h},Z);assert Z["u"](L,P0)=="","a CONTINUE landing whose lane does not carry a next step admitted after it opened waited for owner approval";assert "owner" in Z["u"](O,P0),"a CONTINUE landing whose lane carries every next step landed without owner approval";assert "owner" in Z["u"](L,types.SimpleNamespace(**{**vars(P0),"outcome":"DONE"})),"a DONE landing landed without owner approval";F.finish(t,K(a,L),None,h,types.SimpleNamespace(outcome="CONTINUE",note="n",target=None,remainder_spec=None));assert V.load(t)[0] and {x["id"]:x for x in V.load(t)[0]}[a]["status"]=="open" and S("g") in tomllib.loads(V.contract_for(t,a,"zz-lane2"))["owned_paths"],"after CONTINUE the next lane of the earlier row does not carry the late next step";T2=tomllib.loads(V.contract_for(t,a,"zz-lane2"))["owned_paths"];H("k",v,a);k=A("k");V.input_records=lambda r,read=None:[I];exec("def w(o):\n try:F.preflight(t,K(a,o),None,h,Q)\n except ValueError as e:return str(e)\n return \"\"",{"F":F,"t":t,"K":K,"a":a,"h":h,"Q":Q},Z);assert k in Z["w"](T2) and "CONTINUE" in Z["w"](T2),"a DONE landing of the continuing lane, which does not carry a next step admitted while it ran, was not refused naming CONTINUE";V.input_records=U;assert Z["u"](T2,P0)=="","a CONTINUE landing of the continuing lane, which does not carry a next step admitted while it ran, waited for owner approval";F.finish(t,K(a,T2),None,h,types.SimpleNamespace(outcome="CONTINUE",note="n",target=None,remainder_spec=None));assert {x["id"]:x for x in V.load(t)[0]}[a]["status"]=="open" and {S("g"),S("k")}<=set(tomllib.loads(V.contract_for(t,a,"zz-lane3"))["owned_paths"]),"after a second CONTINUE the next lane of the earlier row does not carry both late next steps";V.reconcile(t,a,"DONE",h,note="n");R={x["id"]:x for x in V.load(t)[0]};assert [R[i]["status"] for i in (a,b,c,G,k)]==["done"]*5,("reconcile DONE did not finish the chain",R[b],R[G],R[k]);F.finish(t,K(e,[]),None,h,types.SimpleNamespace(outcome="CONSOLIDATE",note="n",target=x,remainder_spec=None));R={x["id"]:x for x in V.load(t)[0]};assert R[f]["depends_on"]==[x] and V.sections((t/S("f")).read_text()).get("Next step of")==q+x+q,("CONSOLIDATE did not move the next step to the survivor",R[f]);assert [r["id"] for r in V.next_steps(*V.load(t),x)]==[f],"the survivor does not carry the moved next step";assert not s.run(["git","status","--porcelain","--",V.QUEUE,S("e"),S("f")],cwd=t,capture_output=True,text=True).stdout,"landing left a relinked Spec or the queue uncommitted";assert Z["z"](e),"admit accepted a hand-off naming a dropped row";H("z",v);z=A("z");assert {x["id"]:x for x in V.load(t)[0]}[z]["depends_on"]==[],"a hand-off whose Next step of naming a dropped row was removed was not admitted as an ordinary row";F.finish(t,K(m,[]),None,h,types.SimpleNamespace(outcome="CONSOLIDATE",note="n",target=n,remainder_spec=None));R={x["id"]:x for x in V.load(t)[0]};assert R[n]["depends_on"]==[] and "Next step of" not in V.sections((t/S("n")).read_text()) and n in [x["id"] for x in V.ready_rows(t)] and not V.next_steps(*V.load(t),n),("CONSOLIDATE into its own next step did not leave an ordinary row",R[n]);assert not s.run(["git","status","--porcelain","--",V.QUEUE,S("m"),S("n")],cwd=t,capture_output=True,text=True).stdout,"landing into its own next step left a Spec or the queue uncommitted";assert not C,("the controller was started",C);assert all(q+"## Next step of"+q in (t/k).read_text() for k in ("docs/specs/todo-v3.md","docs/specs/spec-writing.md")) and all(w in (t/"docs/specs/todo-v3.md").read_text() for w in ("an order the owner chose","needs no owner")),"todo-v3.md or spec-writing.md does not describe the next step or its CONTINUE landing without owner approval";J=(t/"docs/specs/todo-v3.md").read_text().split("#### 3.6",1)[1].split("#### 3.7",1)[0];assert "judge" in J and "Controller が依存関係を再評価する" not in J,"todo-v3.md section 3.6 does not say the Controller has the judge decide on a dropped dependency";J=" ".join(J.split());assert "Until that judge exists" in J and "a next step of the dropped row" in J,"todo-v3.md section 3.6 does not say a row keeps waiting until the judge exists, or that a next step goes to the judge too";M=" ".join((t/"docs/specs/todo-v3.md").read_text().split("#### 3.8",1)[1].split("#### 3.9",1)[0].split());assert "given to the judge" in M and "keeps waiting on R, like any other dependant" not in M,"todo-v3.md section 3.8 does not give a next step of a dropped row to the judge";D=" ".join((t/"docs/specs/todo-v3.md").read_text().split()).lower();assert D.count("until that judge exists")==1 and "until the judge exists" not in D,"todo-v3.md does not say the time before the judge exists in exactly one sentence";E=" ".join((t/"docs/specs/todo-v3.md").read_text().split());B=re.findall(r"[^.]*\bUntil that judge exists[^.]*\.",E);assert len(B)==1 and B[0].strip().startswith("Until that judge exists") and "judge exists" not in E.replace(B[0],"",1).lower(),"the sentence on the time before the judge exists is not one whole sentence that can be removed alone";assert "removes its "+q+"## Next step of"+q in M,"todo-v3.md section 3.8 does not say the judge removes Next step of when it answers update for a next step of a dropped row";print("next-step: ok")'`

The command clones HEAD into a temporary directory and works only there. In the clone it admits throwaway Specs a, c, e, x and m as rows by calling todo_v3.admit in-process; then hand-off b naming a, whose Acceptance passes only once a marker file exists; hand-off g naming b; c again, readmitted without owner words after Next step of naming a is added to its Spec; hand-off f naming e; hand-off n naming m; and, after the first CONTINUE, hand-off k naming a, standing for a next step admitted while a continuing lane runs. Any process start whose argv names controller.py is recorded and refused, so no controller starts and no agent is spawned. When the clone's admit takes an investigation argument, it passes a completed throwaway investigation. It fails when b, c, g or f does not depend on the row it names, or the queue or a Spec is left uncommitted; when next_steps of a is not b and c and then g; when a is not ready or b, c or g is; when admit accepts a hand-off naming an unknown row; when the contract for a does not own b's, c's and g's Specs and Owned paths, or its acceptance entry changed; when the worker brief for a does not carry those Specs; when acceptance of a passes while b's fails, or fails once b's passes; when harness/farm/spec.py preflight, given an answered LANDING record in-process, does not refuse a DONE landing of a whose lane ownership lacks g's Spec, naming g and CONTINUE, or refuses one that has it; when preflight, with no owner approval and no LANDING record, refuses a CONTINUE landing of a whose lane ownership lacks g's Spec, or does not refuse, naming the owner, a CONTINUE landing whose ownership has every next step or a DONE landing whose ownership lacks g's; when harness/farm/spec.py finish with CONTINUE of that lane does not leave a open with a fresh contract that owns g's Spec; when, after hand-off k naming a is admitted, preflight does not refuse a DONE landing of that continuing lane, whose ownership lacks k's Spec, naming k and CONTINUE, or, with no owner approval, refuses a CONTINUE landing of it; when finish with CONTINUE of the continuing lane does not leave a open with a third fresh contract that owns both g's and k's Specs; when reconcile DONE of a does not set a, b, c, g and k done; when finish with CONSOLIDATE of e into x does not leave f depending on x with Next step of naming x, f as x's next step, and the queue and both Specs committed; when admit accepts hand-off z naming the now dropped e, or, once z's Next step of is removed, does not admit z as a row with no dependency; when finish with CONSOLIDATE of m into its own next step n does not leave n with no dependency, no Next step of, ready and with no next steps, and the queue and both Specs committed; when anything tried to start the controller; or when docs/specs/todo-v3.md and docs/specs/spec-writing.md do not name the section, or todo-v3.md does not allow an order the owner chose or does not say the CONTINUE landing needs no owner approval; or when section 3.6 of todo-v3.md does not name the judge, still says the Controller re-evaluates a dropped dependency, does not say a waiting row keeps waiting until the judge exists, or does not say a next step of the dropped row goes to the judge too; or when section 3.8 does not say a next step of a dropped row is given to the judge, still says it keeps waiting like any other dependant, or does not say the judge removes its Next step of when it answers update; or when todo-v3.md, whitespace collapsed and case ignored, does not say "until that judge exists" exactly once or says "until the judge exists" anywhere; or when, whitespace collapsed, that text is not one whole sentence starting "Until that judge exists" whose removal alone leaves no "judge exists" in todo-v3.md.

## Execution notes

On 2026-10-26 the owner said 「受け入れテスト書き換えて」. The controller adjusted Acceptance (docs/specs/todo-v3.md section 2.6): the clone now checks out its HEAD as `main`, because landing preflight refuses any other branch and the earlier clone inherited the lane branch. The owner abandoned lane 134605-1; its implementation is kept on branch `keep/134605-1` (e788c650) and can be merged into the next lane instead of being rebuilt.

Owned paths re-derived on readmission: Acceptance adjusted after lane 134605-1 was abandoned; re-derive ownership before a new lane opens.

Lane 134605-2 reused the four implementation files from `keep/134605-1`
without merging that branch or changing this Spec's requirements. Commit
`7df05d5f` carries next-step admission, contracts, worker briefs, lane checks,
Acceptance, reconciliation and the narrow late-next-step CONTINUE approval
exception. Existing overlapping-lane behavior remains allowed.

Validation on 2026-10-26: `python3 scripts/todo_v3.py acceptance --row
t-ah-20261022-134605` exited 0 with `next-step: ok`; the nested failing
next-step Acceptance is intentional in that check. Queue validation passed
for 79 rows, and all 32 existing `tests/test_failure_guards.py` tests passed.
Disposable clone checks also passed for lane-carried Acceptance, refusing
readmission of a carried row, restoring queue and Specs on publication
failure, REMAINDER chain transfer and refusing unfinished external
dependencies. Scratch stayed in the assigned attempt directory; no permanent
tests, queue entries or decisions were added.

Reconciliation 09b2fe504e42473d9b5f36d35f5992f61c4dc676 t-ah-20261022-134605 DONE: Landed 134605-2 at 763b5be5ba7fd2cd9ec34692672836788f61aee1

