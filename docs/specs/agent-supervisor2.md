# A resident Supervisor that watches agents through herdr and delivers each notice to its origin session

## Scope

This Spec refines `docs/specs/agent-supervisor.md` (row `t-ah-20261029-145740`,
adopted by d-ah-20261029-145740) against the code at the snapshot commit. It is
rebuilt on the draft `docs/specs/agent-supervisor2-chatgpt2.md`, which the
owner worked out with ChatGPT, except for how a session is woken and what a
hand-off says, which follow the owner's 2026-11-02 words below. It covers
controller lanes, herdr-ops workers, sessions opened with
`scripts/open_session.py` and other sessions found in herdr, for Claude Code
and Codex. It identifies the agent runtime (Claude Code, Codex), not the
model. herdr is the shared place where the Supervisor observes and reaches
sessions (owner: 「私は基本的に、herdrでしか作業をしない。」), but a herdr
state never stands for finished work or for a notice being understood.

### The owner's words (verbatim)

- 2026-10-28: 「私は個人的に,良いと思っているのは何かその返事を待つための共通基盤を作ることだと思っています。今はおそらく作る必要がある時にあなたが使い捨てで作っているという感じですよね？そうではなく、常時立ち上げられているdeamonのような共通基盤があり、そこに起動したagent、起動元、id、状態みたいなのが管理されており,起動した際はそのidの状態さえ変化すれば良いみたいな感じにすることができるのではないだろうかと考えている.これだと他sessionに届く可能性も低いし、agent側の労力も減らすことができる。加えてstatusも現状のファイルを書き込む、をtriggerにすればそこをスクリプトがみてstatus変更をすることで回避できる。」
- 2026-10-28: 「そもそもwaiter自体をずっと立てておいて、+sessionを立ち上げたagentを検知してこいつに送るべきだ、と理解させる方がbetterな気がする。waiter側から能動的に報告してくれる方が理にかなっているように見えるけど。」「ネット切れなども把握できるのであれば再開した時点でsessionに自動的に連絡することだってできる」
- 2026-10-28: 「ちなみにね。この思想はchatgptappにも使えると思っているんだよね。過去何度も起こっている読み込みできない問題やリクエスト数型はこれで解決できそうだ。todoにやると残しておいてほしい。」
- 2026-10-29: 「1やりましょう」
- 2026-10-29 (this investigation): 「見張り役の仕様 docs/specs/agent-supervisor.md を調べてほしい」
- 2026-10-29, answers to this investigation's questions:
  1. Should a LANDING request go only to the session that admitted its row?
     「その作業を登録した相手のみに対して。」
  2. Which agents does the Supervisor track: controller lane drivers,
     herdr-ops workers, sessions opened with `open_session.py`? 「全部。」
  3. Is Codex in the first version? 「対象にする」
  4. What happens to a notice whose origin session is closed for good?
     「これって結構agent側が前は気づいていたんだけどなんでだったんだろうな？多分別に何も設定していなくても解決されそうだが」
  5. Does chatgpt-app stay in this row? 「chatgpt appは別の部分としてやる.」
- 2026-10-29, answers to this investigation's second questions:
  1. Is the audit command enough for a notice whose origin session has
     closed for good? 「一覧に出すだけで足りるだろう.agentがそれを明示的にみる感じの方が良いかもしれない。もしくはsessionが閉じているのにlaneは開いているケースとかを状態で記録してそれがあればmainで開いているかつそのlaneを開いたmainと同じrepoのagent全部に知らせるとか.」
  2. Where is a notice unacknowledged for 5 minutes reported?
     「5分経ってるケースってなんだろう_私に知らせる必要ない気がするわ。これは考えなくていい」
  3. May records made before this change, which carry no session, still be
     shown to every session? 「良い。多分どんどん閉じていくので」
- 2026-10-29, answers to this investigation's third questions:
  1. When a lane's origin session has closed but the lane is open, is the
     audit listing enough, or should sessions on main in the same repository
     also be told? 「一覧だけで足りるでしょう.」
  2. Is the report of a notice unresolved after 15 minutes dropped too?
     「消す。」
- 2026-10-30, on the draft `docs/specs/agent-supervisor2-chatgpt.md`:
  「見張り役の仕様 agent-supervisor2 の続き。下書き docs/specs/agent-supervisor2-chatgpt.md を元に直してほしい。届いたと確かめられたときだけ届いたとし、確かめられなければ同じ会話にもう一度出す。二重はかまわない。眠っている会話を起こす方法はないと決めつけず、Claude で本当に起きるかを先に確かめる前提で書く。Codex にあるかも調べてほしい。」
- 2026-10-31, on confirming by the session's transcript:
  「agent-supervisor2 の続き。会話の記録ファイルを開く案には反対。記録を私が残す保証はなく、大事なことは decision に残る。私が打つことを主なきっかけにするのはやめ、知らせができたことをきっかけに元の会話を起こして渡す。私が打ったときのフックは予備にする。届いたかは、起こす仕組みの側で確かめる方法を考えて。」
- 2026-10-31, answers on confirmation, re-waking and Codex start:
  「agent-supervisor2 の続き。1 届いたかはagentに番号を繰り返させず、仕組みの側で確かめる。起こしたあと、同じ会話のフックの合図(道具の前後やStop)が来たら届いたとする。herdrの画面の状態(待っている/動いている)は補助に使う。 2 決まった間隔で起こし直さない。見張り役がフックの合図から各会話の状態(待っている/動いている/閉じた)を常に持ち、待っているならすぐ起こす、動いているなら応答が終わった時に渡す、閉じたなら一覧に出すだけ。待っているのに起こしても動かなければ仕組みの故障として記録し一覧に出す。 3 Codexの始め方をapp-server経由に変えてOK。」
- 2026-10-31, answers on the wake-fault time, hand-started Codex and a
  concurrent owner prompt:
  「agent-supervisor2 の続き。1 起こしたのに合図が来ないのは仕組みの失敗。60秒待って来なければ故障として記録し一覧に出す。 2 私が手でCodexの会話を始めることはない。 3 私が同じころに打った場合は予備のフックがその応答に知らせを差し込むので、届いたと数えてよい。まずはasyncRewakeと合図で確かめる形でいく。動かなかった時は、外から決まった会話で1回分の応答を走らせる方法(claude -p --resume や Agent SDK)を次の候補にする。」
- 2026-10-31, answers on the screen, the live Claude check and its limits:
  「agent-supervisor2 の続き。1 私の画面に見えなくてもかまわない。ただし開いている会話に外から 1 回分の応答を走らせると、その会話は自分の知らない応答があることになる。だから claude -p --resume や Agent SDK で走らせるのは、閉じた会話に限る。開いている会話は asyncRewake で起こす。 2 Claude の起こし方は実機で確かめた(docs/failures/f-ah-20261031-021030.md, -021031.md, -021032.md)。asyncRewake の待機フックが exit 2 で終わると、待機中の会話がすぐにターンを始めた。2 回続けて起き、指定した会話だけが起きた。これを受け入れ前の確認済みとしてよい。ただし次の 3 つを仕様に入れる。待機は 1 回起こすと終わるので、毎回の Stop で張り直し、会話ごとに 1 本だけにする。届いたことの確認に使う合図は agent_id の付いていないものに限る。ターンの後に子エージェントが同じ session_id で PreToolUse を出したからである。フォルダを移った後に起きるかは、cd しても Claude Code が作業フォルダを戻すので確かめられなかった。未確認として書いておく。」
- 2026-10-31, answers on closed sessions and the waiter's time limit:
  「agent-supervisor2 の続き。1 閉じた会話の知らせは一覧に出すだけ。asyncRewake が動いたので claude -p --resume と Agent SDK は使わない。 2 待機フックには長い制限時間を与える。それでも待機中なのに待機フックが動いていない会話は故障として記録し一覧に出す。」
- 2026-10-31, answers on the waiter's timeout and where judgement lives:
  「agent-supervisor2 の続き。1 時間では決めない。会話ごとに待機フックが動いているかどうかの状態で見て、動いていなければ故障として記録し一覧に出す。timeout は長めに書くだけでよい。 2 Supervisor は常駐する自前のスクリプトにし、判断と状態はすべてそこに持たせる。会話を起こす入口は相手ごとに小さな部品に分ける。herdr 上の worker には herdr の agent prompt を使い、Claude Code のフックは使わない。私が開いている会話には asyncRewake を使い、待機フックは自分宛てのファイルが来たら exit 2 で終わるだけにして判断を持たせない。Claude Code に依存する部分はこの部品に限り、Claude Code が変わって起こせなくなったら状態に出るようにする。起こせなくても知らせは残し、次の入力で届ける。hooks.toml と render_harness.py の変更は Spec に含めてよい。」
- 2026-10-31, answer on waking a Codex herdr worker:
  「agent-supervisor2 の続き。1 codex 0.166.0 では画面への打ち込みも codex queue も待機中の worker を起こした(docs/failures/f-ah-20261031-040358.md)。Codex の herdr worker は codex queue で起こす。app-server の turn/start は codex queue が動かなくなったときの次の候補とする。」
- 2026-10-31, narrowing the Spec, on the codex queue check, codex 0.166.0
  and Codex hook events:
  「zagent-supervisor2 の続き。話を絞る。中心は常駐する Supervisor が動くこと。受け入れの条件は Supervisor が知らせを見つけ、状態を持ち、一覧を出し、起こす部品を呼ぶこと。Claude の asyncRewake と Codex の codex queue は差し替えのきく部品で、部品ごとの事前の確認や版の受け入れは求めない。部品が動かなければ起こせない状態として一覧に出し、知らせは次の入力で届ける。1 と 2 はこれで不要。3 surfaces.toml は変えない。Codex は SessionStart、UserPromptSubmit、Stop で足りる。」
- 2026-10-31, answer on `queue_argv`'s version check in the wake part:
  「agent-supervisor2 の続き。1 起こす部品では queue_argv の版の確認を使わない。版で止めると動く版でも使えなくなる。起きたかどうかは呼んだあとの合図で判断し、起きなければ起こせない状態として一覧に出す。」
- 2026-10-31, answer on where the unchecked `codex queue` argv is built:
  「agent-supervisor2 の続き。1 client.py に版を確認しない queue の組み立て関数を足し、起こす部品はそれを呼ぶ。codex の呼び方は client.py の1か所にまとめる。今ある版を確認する関数は変えない。」
- In the owner's conversation with ChatGPT that produced
  `docs/specs/agent-supervisor2-chatgpt2.md`, as quoted there:
  「そもそもhookはclaude codeのものであって、他のllmを使う際は壊れてしまう。つまり避けるべき事象ではあるということだ。可能であればsupervisorのみにしたいのだが」
  「supervisiorが主体となって、その使っているagentのllmを特定し、そのagentのhookを使う、ということかな？」
  「でも動いているかいないかってそんなに判定することって難しいのかな？人間がパッと見ればすぐわかることをagentがわからないとは思えないんだよなぁ。。。」
  「私は基本的に、herdrでしか作業をしない。その前提を踏まえるとかなりherdr自体を有効活用できそうだが」
  「確かにバックグラウンド実行とかすることがあるから止まったことはsessionが完了したこととは同義ではないんだよな。」
  「大体良さそうだね。そろそろspecを再構築してください。」
- 2026-11-02, before testing the rebuilt draft
  (`docs/failures/f-ah-20261102-123436.md`): 「1,2は先に試すべきだ」
- 2026-11-02, on the rebuilt draft and how to wake:
  「agent-supervisor2 の続き。docs/specs/agent-supervisor2-chatgpt2.md(ChatGPT と議論して組み直した版)を元に直してほしい。ただし起こし方は次のとおりにする。1 私が開いている会話は asyncRewake で起こす。herdr の agent prompt を私の会話に送ると、入力欄の書きかけに知らせの文がつながってそのまま送られた。herdr の状態は書きかけがあっても idle のままで見分けられない。asyncRewake で起こしたときは書きかけが入力欄に残り、会話は 0.8 秒で始まった(2026-11-02 に Claude Code 2.1.316 で確かめた)。 2 herdr 上の worker の Claude は agent prompt で起こす。待機中からも done からも 1 秒以内に起きた。worker の入力欄には人が書かないので書きかけの問題は起きない。Codex は codex queue のまま。 3 asyncRewake で起こされた Claude は、知らせを「自分の入力ではないフックの通知」と受け取って何もしなかった。起こしたあとに動くような知らせの文にしてほしい。」
- 2026-11-02, answers on what counts as delivered and acted, herdr
  `working`, the hand-off text and the launchd test:
  「agent-supervisor2 の続き。1 届いたかは、送ったあとに同じ会話から agent_id の付いていない UserPromptSubmit が来て、その入力文に notice key が入っていたら届いたとする。そのターン(同じ prompt_id)が working になるか道具を使えば動いたとする。Stop だけで終わったターンは届いたが動いていない。2026-11-02 に Claude Code 2.1.316 で、asyncRewake でも agent prompt でも UserPromptSubmit の入力文に送った文が入り、prompt_id が UserPromptSubmit と Stop で同じだった。入力文から読むのは notice key だけにする。Codex の入力文は未確認なので、Codex は Stop で判断する。 2 1 の規則なら私の会話と worker を分けなくてよい。herdr の working だけでは届いたとしない。 3 OK。asyncRewake の知らせは Claude Code が「Stop hook blocking error」の枠で渡すので、その中で依頼だと分かる文にする。 4 OK。」
- 2026-11-02, answers on a turn that ends with only its Stop and on usage
  limits (items 2 and 3 were left as the bracketed choices, unanswered):
  「agent-supervisor2 の続き。1 Stop だけで終わるターンは、終わらせないように機械で止める。知らせを受けたターン(同じ prompt_id)で `supervisor.py show` が使われないまま止まろうとしたら、Stop フックで止まるのを 1 回拒み、このターンで依頼を処理するように返す。知らせの文には、このターンで `supervisor.py show` を使って中身を確かめ、宛先が私なら返事で伝え、会話宛てならそのまま処理するように書く。show が使われたことは Supervisor が自分で記録し、会話の文は読まない。それでも使われずに止まったら、届いたが動いていないとして一覧に出す。Codex は Stop で判断するまま。 2 【Codex のターンが 60 秒より長いとき、herdr の working の間は数えを止める/止めない】 3 【道具の合図に prompt_id がないとき、UserPromptSubmit と Stop の間の順番で結びつけてよい/よくない】 4 起こす前に使用量を見る。2026-11-02 に Claude Code 2.1.316 で `claude -p "/usage"` が週の使用率と戻る時刻を返し、モデルは動かなかった(num_turns 0、費用 0)。codex 0.166.0 で `codex app-server` の `account/rateLimits/read` が使用率、戻る時刻、上限に当たったかを返した。使用量を読む部品を Claude と Codex で分け、同じ形で返す。上限なら起こさず、上限で待っているとして一覧に出し、故障に数えない。戻る時刻に 1 回だけ試す。読めないときは起こす。ターンの途中で上限に当たって止まったら StopFailure で見分け、故障にも「動いていない」にも数えない。`claude -p` は `/usage` を読むことだけに使い、app-server は使用量を読むことだけに使う。」
- 2026-11-02, moving the weight from Claude Code hooks to herdr and the
  Supervisor:
  「agent-supervisor2 の続き。Claude Code のフックに頼りすぎている。herdr と Supervisor に重心を置く。Claude Code のフックは SessionStart での登録、asyncRewake の待機フック、予備のフックだけにする。1 届いたか、動いたかは、`supervisor.py show` が使われたかで判断する。Claude も Codex も同じ規則にする。UserPromptSubmit の入力文から notice key を読むのはやめる。2 ターンが終わったかは、herdr の状態が working から idle か done に変わったことで見る。Stop フックで止まるのを拒むのはやめる。show が使われないままターンが終わったら、Supervisor が 1 回だけもう一度渡す。それでも使われなければ、動いていないとして一覧に出す。3 show が使われないままターンが終わったら、使用量を読む。上限なら上限で止まったとし、故障にも「動いていない」にも数えず、戻る時刻にもう一度渡す。StopFailure は使わず、surfaces.toml は変えない。4 起こしてから 60 秒以内に show も herdr の working もなければ故障とする。working は起きた手がかりに使うだけで、届いたとはしない。」
- 2026-11-02, answers on Codex signal hooks, the reset-time hand-off, the
  backup for a notice not acted and a turn too short to see:
  「agent-supervisor2 の続き。1 Codex の UserPromptSubmit と Stop の signal フックもやめる。2 上限で止まって戻る時刻に渡したときは、1 回だけのやり直しを使い切らない。今の書き方でよい。3 「動いていない」と出た知らせを予備のフックが差し込み続けるかは、ivy で扱うので ivy の TODO に移した。この Spec では決めない。4 herdr を信用する。Supervisor は herdr の状態の知らせをずっと受け続ける。短いターンで working が見えなかったときは起こし故障として一覧に出てよい。」
- 2026-11-02, answers on a short turn's repeat and a herdr disconnect:
  「agent-supervisor2 の続き。1 短いターンで working が見えず show もなかったときも、show なしで終わったターンと同じく 1 回だけもう一度渡す。2 herdr が切れるのは PC が止まったときで、Supervisor も一緒に止まっている。別の扱いはいらない。スリープと同じく見ていない時間として数えず、戻ったら立て直しで herdr の状態を取り直す。」
- 2026-11-02, answer on a usage read after a wake fault and on when usage
  counts as the limit:
  「agent-supervisor2 の続き。1 起こし故障のあとに読んだ使用量が上限なら、show なしで終わったターンと同じく上限で止まったとし、起こし故障にせず、やり直しも使い切らず、戻る時刻にもう一度渡す。ただし上限と決めるのは、読んだ使用量で残りが 0%(使用率 100%)で、かつ戻る時刻が読めたときだけにする。どちらかが読めなければ上限とはしない。これは起こす前の確認でも同じにする。枠が複数あるときは 100% の枠の戻る時刻を使い、2 つ以上なら遅いほうにする。」
- 2026-11-02, answers on a read still at the limit at the reset time and on
  the length of a usage window:
  「agent-supervisor2 の続き。1 戻る時刻に読み直してもまだ上限なら、新しい戻る時刻まで待ってもう一度試す。2 5 時間の枠に引っかかることは滅多にないので、枠の長さに関係なく 100% の枠は上限と数えてよい。」
- 2026-11-03, withdrawing the earlier answer 「起こすべき」 to "At a reset
  time, the fresh read still shows a window at 100% but its reset time is
  no later than now. Should the Supervisor treat that read as not the limit
  and wake the session?":
  「agent-supervisor2 の続き。前回の「起こすべき」は取り消す。100% の枠の戻る時刻が今より後でない場面は実際には起きないので、考えなくてよい例外とする。この Spec ではこの場面に決まりを置かず、そのために足した文とテストを外す。他の読みに当てはめるかという質問も、同じ理由で決めない」
- 2026-11-03, after ChatGPT's review, on `blocked` or `unknown` after
  `working`, who called `show`, the repeat as part of A's hand-off, the
  hand-off text, the reset time as a trigger and `nothing_sent`:
  「agent-supervisor2 の続き。ChatGPT の検証を受けて決める。1 起こしたあと working が見えてから、idle か done を通らずに blocked か unknown になったときは、その受け渡しを終わらせずに待つ。そこから idle か done に変わったらターンが終わったとする。closed になったら受け渡しを終え、知らせは一覧に出す。2 show を呼んだのがそのセッションかは、show のプロセスの親をたどり、登録した runtime の pid と開始時刻に当たるかで確かめる。当たらなければ届いたと数えない。3 show なしで終わったターンや起こし故障のあとのやり直しは A の受け渡しの続きとし、A が決着するまで B は渡さない。4 知らせの文は、Stop hook blocking error の枠で届いた場合でも依頼だと分かる、条件つきの書き方にする。asyncRewake 以外の道でも事実と食い違わないようにする。5 登録したセッションのない古い記録の知らせでは、「この会話が登録した」と言い切らない。6 宛先が controller の知らせは、会話宛てと同じく、そのまま処理する。7 戻る時刻は試し直すきっかけにすぎない。渡すときは、セッションの状態による決まり(待っていれば渡す、動いていれば終わるのを待つ、blocked か unknown なら待つ、閉じていれば一覧に出すだけ)をもう一度使う。8 送れなかった(nothing_sent)ときは、その受け渡しをすぐ終えて順番待ちを空ける。もう一度試すかは、今ある試し直しのきっかけの決まりに従う。」
- 2026-11-03, answers on the slot of a notice stopped at the usage limit
  and on who walks the `show` process's parents:
  「agent-supervisor2 の続き。1 A が使用量の上限で止まったときも、戻る時刻での A の受け渡しが決着するまで A が順番待ちの席を持ち続ける。B はそのあとに渡す。2 show のプロセスの親をたどるのは Supervisor が自分で行う。show は呼ばれたことを伝えて返事を待つだけにし、show が報告する親のつながりは信じない。」
- 2026-11-06, on the chatgpt-app TODO row:
  「agent-supervisor2 15 の「chatgpt-app の要望を TODO の行として残す」項目は、この Spec から外す。」

Where an earlier answer above differs from a later one, the later one holds
and the Finished items below state only the current rule. In particular the
draft's choice to wake every Claude session in herdr with `herdr agent prompt`
and to drop the `asyncRewake` waiter is replaced by the 2026-11-02 words, and
the last 2026-11-02 words replace the earlier rules that read notice keys
from a UserPromptSubmit prompt, judged Codex by its Stop, refused one Stop,
told a usage-limit stop by `StopFailure` and added `StopFailure` to
`harness/config/surfaces.toml`. The answers on a short turn and a herdr
disconnect replace the earlier rule that a wake fault was only listed, and
the separate handling of a herdr status subscription that ends. The answer
on a usage read after a wake fault replaces the earlier rules that a wake
fault stayed a wake fault whatever its usage read showed, that a runtime's
own limit-reached report counted as the limit, and that a limit with no
reset time waited for another trigger. The answer on a read still at the
limit at the reset time replaces the earlier rule that the try at the reset
time was the only one (「戻る時刻に 1 回だけ試す。」 now means one try at
each reset time). The 2026-11-03 words withdraw the answer 「起こすべき」 and
the rule and test it led to; no rule is set for a window at 100% whose reset
time is not later than the read. The later 2026-11-03 words replace the
earlier rules that freed a session's hand-off slot when A's attempt failed or
ran out of time before its one repeat, that took a `show` caller's identity
only from what it reported, and that the hand-off text always said the
session admitted the row and arrived in a "Stop hook blocking error" frame.
The last 2026-11-03 words replace the earlier rules that a stop at the usage
limit settled A and freed the slot for B, and that `show` reported its own
pid, start time and parent chain for the Supervisor to match.
The 2026-11-06 words remove the earlier item that kept the 2026-10-28
chatgpt-app request as its own TODO row: this Spec neither adds nor
references that row.

Earlier owner answers this Spec keeps (`docs/specs/human-input-notify.md`,
2026-10-24): a session outside agent-harness reads the agent-harness queue
(「agent-harness」); only requests are notified, not bare results (「お願いだけ」);
each new request is named once (「新しいものを1回」), except that an
unconfirmed hand-off is repeated (items 8 and 9, 「二重はかまわない。」).

### Now

- `scripts/todo_v3.py admit` writes `session` into a new row only from
  `CLAUDE_CODE_SESSION_ID`, so a row admitted from Codex has none.
- `harness/farm/controller.py` has no resident loop. `escalate` appends an
  ESCALATION record to `docs/human-input.jsonl` and copies `session` from the
  row only when the row carries one. A record with no `session` matches every
  caller (`session_matches`), and the only session identity read anywhere is
  `CLAUDE_CODE_SESSION_ID`; a Codex session has none.
- `skills/herdr-ops/scripts/round.py` writes a LANDING request through
  `register_input` in `scripts/todo_v3.py`. The request has `recipient` owner
  and no `session`.
- `controller.py wait` records the matching pending ids, checks the queue
  every 30 seconds, prints the first new batch and exits. The session has to
  start it again after each exit, and only while the session is open.
- `harness/hooks/human_input_stale.py` runs on SessionStart and
  UserPromptSubmit for Claude and Codex with a 5-second timeout. It reads the
  agent-harness queue when the session's own directory has none, stays quiet
  off `main`, and does not filter by session. Its "already shown" ids live in
  one `human-input-shown.json` in the git common directory, shared by every
  session of the checkout, under a non-blocking lock: a second prompt that
  meets the lock is told nothing. Stale requests (non-ESCALATION records
  whose rows are all done or dropped, or that overlap another pending record)
  are listed on every prompt of every session.
- `human_input_stale.py` writes the new ids into `human-input-shown.json`
  before it prints them as `additionalContext`. A notice counts as shown once
  that file is written, whether or not any session received the text.
- Because "already shown" is shared, the first session of the checkout that
  gets a prompt sees a new notice, whoever started the work. On 2026-10-28
  escalation 532d5879ce1bba120a13 (about 12:47Z) was never named in its origin
  session cede492a, and escalation 6b2adea4a433ec505dcc was named at
  16:31:06Z in an unrelated session under `<HOME>/Projects/TDF`, which fell
  back to the agent-harness queue, and was then marked shown for the whole
  checkout (`docs/failures/f-ah-20261029-014104.md`).
- `scripts/open_session.py open` creates a herdr tab and starts a Claude
  session named by the owner. It records no session id and no opener.
- `harness/config/infrastructure-monitor.plist` is a launchd job that runs
  `monitor.py once` at load and every 60 seconds. It is not a resident
  process. `harness/infrastructure/monitor.py` is the one network, sleep and
  reboot observer for the harness; other tools read its state instead of
  probing on their own (`docs/specs/agent-sleep-network.md`).
- `skills/herdr-ops/scripts/wait_any.py` already reports `stalled_suspect`
  and `infrastructure_hold` for herdr workers in a run ledger.
- The idle-wait guard (`harness/config/hooks.toml`) refuses foreground sleep
  loops; background condition loops pass, which is how sessions write their
  own throwaway waits.
- Claude Code (hooks documentation, code.claude.com/docs/en/hooks): output
  of a background hook reaches an idle session only on the next user
  interaction, except that an `asyncRewake` hook exiting with code 2 wakes
  Claude at once even when the session is idle, showing its stderr (or
  stdout) as a system reminder. Claude Code enforces `timeout` on an
  `asyncRewake` hook. `FileChanged` runs on a change by any process, including
  one outside Claude Code, to a watched file: a literal filename in the
  working directory named by its matcher, or an absolute path returned as
  `watchPaths` by a SessionStart, CwdChanged or FileChanged hook. A
  FileChanged hook's own `systemMessage` is only a terminal notification and
  does not reach Claude. A CwdChanged hook's `watchPaths` replaces the
  dynamic watch list. Every hook input carries `session_id`. A Stop hook runs
  when the main agent has finished responding, and its input carries
  `last_assistant_message`, the text of Claude's final response, so a hook
  can read it without the transcript. Tool events fired by a subagent run
  the same hooks as the main conversation and carry `agent_id` and
  `agent_type`. Until 2026-10-31 none of this had been tried on this
  machine (`docs/failures/f-ah-20261029-020106.md`).
- On this machine (2026-10-31, scratchpad rewake test at 72320eac1): an
  `asyncRewake` waiter hook
  that exits 2 made the waiting Claude session start a turn at once; it woke
  twice in a row and only the named session woke. A waiter armed only on
  SessionStart ends after its first exit 2, so a second notice did not wake
  the session; re-arming it from a Stop `asyncRewake` hook made the second
  and third wakes work (`docs/failures/f-ah-20261031-021030.md`). After a
  Stop, PreToolUse events with the same `session_id` came from a subagent
  (`agent_id` set) (`docs/failures/f-ah-20261031-021032.md`). A Bash `cd`
  did not move the session: later `pwd` and every hook `cwd` still showed
  the project directory, so a wake after a directory change was not tested
  (`docs/failures/f-ah-20261031-021031.md`).
- `hooks.toml` registers no Stop hook today; the earlier session-continuity Stop hook was removed
  because its marker reached unrelated sessions (d-ah-20260930-191617).
  `hooks.toml` registers PreToolUse and PostToolUse hooks for Claude only,
  each with a tool matcher; every one says Codex "was not verified to carry"
  them.
- `scripts/render_harness.py` renders every `hooks.toml` entry as a hook with
  only `type` `command`, `command` and `timeout` (and a Codex
  `statusMessage`), so no hook can be declared `asyncRewake` today. It refuses
  an event that `harness/config/surfaces.toml` does not list for the surface;
  that file lists SessionStart, UserPromptSubmit, Stop, SubagentStart and
  SubagentStop for Codex, and not PreToolUse, PostToolUse or SessionEnd.
- herdr-ops sends a later prompt to a Claude worker with `herdr agent prompt`
  and then `agent wait --until working` (`skills/herdr-ops/scripts/deliver.py`).
  `agent prompt` on a `blocked` pane exits 1 `agent_blocked` and sends
  nothing. A Codex worker gets its later prompts through `codex queue
  --thread` instead, because the Codex TUI leaves a typed line in its composer,
  while a command-line prompt and `codex queue` both start a turn (measured
  2026-10-09 on codex-cli 0.162.0, `skills/codex-ops/scripts/client.py`,
  d-ah-20261009-120938). `deliver.py` queues with `codex queue --thread
  <id> --message <text>` (`queue_argv`) to the thread recorded in the run
  ledger as `codex_thread`; with no thread recorded it sends nothing
  (`codex_thread_missing`), and a failed queue takes herdr's `agent get`
  verdict, gone or blocked. `queue_argv` first checks that the installed
  codex is `TESTED_VERSION` (0.163.0) or a build admitted by `remeasure.py
  --live --admit`, and refuses any other build: it calls `check_version`
  before it returns the argv, and the client's own description says a
  caller cannot override the version from a call and that every builder in
  it calls `check_version`. `client.py` describes itself as the one place a
  caller in another skill learns how to call codex; herdr-ops reaches it
  through `skills/herdr-ops/scripts/codex_client.py`, a symlink that
  `skills/herdr-ops/scripts/_start.py` imports. On codex-cli 0.166.0
  (2026-10-31, scratchpad cxwake2 test) an idle herdr Codex worker given
  `herdr agent prompt` ran the typed line and finished the turn within
  3 seconds, and `codex queue --thread` without `--resume` started a turn in
  the idle terminal UI within 12 seconds (`docs/failures/f-ah-20261031-040358.md`).
- Codex (hooks documentation, learn.chatgpt.com/docs/hooks): hooks are on by
  default and include SessionStart, SessionEnd, UserPromptSubmit,
  PreToolUse, PostToolUse and Stop; the common input carries `session_id`,
  and PreToolUse, PostToolUse and Stop also carry `turn_id`. Most local
  function tools, `apply_patch` and MCP tools among them, use the same hook
  path; hosted tools do not. A background hook finishing with no turn
  active waits for the next user turn and does not start a turn, so no
  documented hook wakes an idle Codex session. The Codex app-server
  (learn.chatgpt.com/docs/app-server) is started with `codex app-server`,
  on stdio by default or with `--listen unix://` or a WebSocket that the
  documentation calls experimental and unsupported. It adds a turn to a
  thread with `turn/start` and that thread's id, emits `turn/started`,
  `turn/completed` with the turn's final status, and `thread/status/changed`
  (`idle`, `active`, `notLoaded`, `systemError`). The terminal UI attaches to
  a running app-server with `codex --remote`; the documentation shows this
  only for a WebSocket address. Today herdr-ops starts Codex workers as that
  terminal UI in a herdr pane, with `tui_args` from
  `skills/codex-ops/scripts/client.py`, not through an app-server.
- herdr (`skills/herdr-ops/reference/contract-0.9.0.md`) shows each pane
  agent as `working`, `done`, `idle` or `blocked`; for Claude the state comes
  from the screen. `agent prompt` exiting 0 is not delivery (measured n=3;
  herdr-ops follows it with `agent wait --until working`), and `agent get` on an agent whose tab has closed returns
  `agent_not_found`, the same code as an unregistered name. A finished
  unfocused pane stays `done` until it is focused. `agent prompt --wait` has
  herdr's own 5000 ms working-or-blocked gate and is not completion;
  `deliver.py` does not use it and waits `--until working` up to 15000 ms. A
  Bash background `sleep` went `done` while the sleep still ran: a background
  shell does not keep a pane `working`. `scripts/open_session.py` describes
  each session it opens as an owner-operated Claude session and starts it
  through `herdr agent start --kind claude`.
- Controller lanes are driven by `harness/farm/controller.py` processes
  ("without a resident loop"), not by a conversation; the conversations a
  notice can reach are origin sessions and herdr-ops workers.
- `human_input_stale.py` names a new request as
  "Human Input Queue: N new pending input(s) in <path>" followed by
  "- <id> (<type>; recipient <recipient>; <rows>): <decision>". The text
  does not say what the session is to do with it.
- Measured by the owner on 2026-11-02 with Claude Code 2.1.316 (owner words
  above): `herdr agent prompt` sent to a session the owner was typing in
  joined the notice text to the half-typed input and submitted both; herdr
  showed that pane `idle` with or without a half-typed input. An
  `asyncRewake` wake left the half-typed input in the input box, and the
  session started a turn within 0.8 seconds. `herdr agent prompt` woke a
  herdr worker's Claude within 1 second from waiting and from `done`. A
  Claude woken by `asyncRewake` took the notice as a hook notification that
  was not its own input and did nothing; Claude Code passes an
  `asyncRewake` waiter's output inside a "Stop hook blocking error" frame.
  With both `asyncRewake` and `herdr agent prompt`, the UserPromptSubmit
  hook input of the woken turn carried the sent text in its prompt, and its
  `prompt_id` was the same as that of the turn's Stop. Whether a Codex
  UserPromptSubmit input carries the sent text was not checked. The same day the
  `deny_herdr_commands` hook refused `herdr agent send-keys`, which a session
  tried in order to type a draft into a test pane
  (`docs/failures/f-ah-20261102-123436.md`).
- Claude Code (hooks documentation, code.claude.com/docs/en/hooks): a Stop
  hook that returns `{"decision": "block", "reason": ...}` or exits 2 keeps
  Claude from stopping and the conversation goes on. `StopFailure` runs
  when a turn ends because of an API error; its matcher filters on the
  error type, which includes `rate_limit`, and its output and exit code are
  ignored. `prompt_id` is listed among the common input fields, absent
  until the first user input. `harness/config/surfaces.toml` lists no
  `StopFailure` for Claude Code, so `render_harness.py` refuses a hook on it
  today.
- Measured by the owner on 2026-11-02 (owner words above): `claude -p
  "/usage"` on Claude Code 2.1.316 returned the weekly usage rate and the
  time it resets, with no model turn (`num_turns` 0, cost 0); on codex
  0.166.0, `account/rateLimits/read` of `codex app-server` returned the
  usage rate, the reset time and whether the limit was reached.

### Finished

1. **One Supervisor.** Create `harness/supervisor/supervisor.py`, a
   resident program of this repository, deterministic and not an AI agent.
   One user state directory has one Supervisor: it holds a single-instance
   lock and records its pid, start time and start generation. Every
   judgement and all state live in it (owner:
   「判断と状態はすべてそこに持たせる。」, 「可能であればsupervisorのみにしたいのだが」):
   registration, each notice's destination, reading observations, picking
   the notice to hand over, reserving attempts, confirmation, whether to try
   again, faults, recovery and audit. The wake parts (item 11) and the hooks
   carry out one operation on a target they are given or report facts; none
   of them picks a notice, changes a destination, marks anything confirmed
   or resolved, or decides to try again. Only the Supervisor writes the
   registry; a hook or a client sends its report over local IPC and the
   Supervisor runs the transaction. Input that must not be lost while the
   Supervisor is down (registrations, hook signals) is kept in a durable
   inbox for the same user; the inbox is unprocessed input, not a second
   keeper of state. A hook that cannot reach the Supervisor does not stop its
   session, never counts as a delivery, and leaves its input for the
   Supervisor to take up after recovery. One wait on an outside call never
   stops the watching of other sessions. Create
   `harness/config/agent-supervisor.plist`, a launchd user agent that keeps it
   running: started at login and restarted after a crash. It never answers a
   question, reviews, approves, merges or lands. The controller keeps its role
   and the main session still takes part only for owner escalations and
   herdr-ops runs (d-ah-20261019-003909).
2. **Registry.** A SQLite database in the user's state directory; every
   test can point it at a temporary directory. It records:
   - sessions: the session key (runtime, native session id), repository,
     opener, wake kind (item 8), the last observation and where it came
     from, and the session's liveness and response state (item 4); for a
     session opened with `scripts/open_session.py` also its name and tab;
   - the session's current running instance: the herdr agent and pane, the
     runtime process as pid plus start time, a binding generation, the last
     observation that confirmed the binding, and for an owner-operated
     Claude Code session whether its waiter runs (item 11);
   - lanes, workers and registered background work: id, lane, repository,
     fixed origin session, process identity, status and report paths, last
     heartbeat and last progress kept apart;
   - notices: the notice key (queue repository, queue id), row and lane,
     recipient, origin session, queue state and any stale reason;
   - deliveries: per notice key and destination session key, the
     confirmation state and every attempt with its result and evidence;
   - operations: the inbox position, the migration ledger (item 6),
     monitoring and route faults, and the Supervisor's start history.
   The runtime is told apart from the model; an existing `provider` field is
   kept and read as the runtime. A session is never identified by
   repository, working directory, branch, agent display name, tab name or
   pid alone. The queue's repository is recorded apart from the origin
   session's repository, so the fallback to the agent-harness queue does not
   change a notice's destination. When a herdr agent or pane name is reused
   by another session, the binding does not carry over. A resumed session
   keeps its session key and gets a new binding generation; an observation,
   exit or delivery result of an older generation never changes a newer one.
   When one session key has several live instances and no single target can
   be fixed, the binding is held as ambiguous; a matching display name never
   picks one. An agent's origin session is fixed when it is registered; the
   session that opened another session is recorded apart and does not become
   the recipient of its notices. The audit command traces notice, row, lane
   and origin session without guessing from a directory. Registration,
   delivery claims and confirmations are SQLite transactions, so two hooks
   cannot both claim one attempt.
3. **Registration without memory.** Everything that starts work registers
   it through its existing start path; no session has to remember to:
   - A SessionStart hook registers each Claude Code and Codex session with
     the `session_id` of its hook input. Create
     `harness/hooks/supervisor_signal.py`, registered in
     `harness/config/hooks.toml` on SessionStart only, for Claude Code and
     for Codex. The Claude Code hooks this Spec adds or uses are only this
     SessionStart registration, the `asyncRewake` waiter and the backup
     hook (item 11) (owner:
     「Claude Code のフックは SessionStart での登録、asyncRewake の待機フック、予備のフックだけにする。」):
     no signal hook is registered on UserPromptSubmit, PreToolUse,
     PostToolUse, Stop, StopFailure or SessionEnd (the waiter is armed on
     Stop only to wait, item 11, and reports nothing), and
     `harness/config/surfaces.toml` is not changed (owner:
     「StopFailure は使わず、surfaces.toml は変えない。」). Codex gets the
     same single registration hook and no signal hook on UserPromptSubmit
     or Stop (owner:
     「Codex の UserPromptSubmit と Stop の signal フックもやめる。」), since
     delivery and turn end no longer come from hook signals for either
     runtime (items 4 and 9). The backup hook `human_input_stale.py` keeps
     its existing SessionStart and UserPromptSubmit registration for both
     runtimes (item 11); it is not a signal hook.
     It only reports runtime, session id, the input's `source` and
     `agent_id` when present, and its order and time to the Supervisor. It
     reads no prompt or reply text and not the content of `transcript_path`
     (owner: 「UserPromptSubmit の入力文から notice key を読むのはやめる。」),
     prints nothing to the session, decides nothing and fails open. A hook
     is not the only way a session is found: the Supervisor also finds
     agents in herdr (item 4), and a hook that does not run never makes a
     session look stopped.
   - An environment variable may carry identity, but a value inherited by
     another agent never proves who the caller is: the Supervisor checks it
     against the current running instance. Until that holds, an agent may be
     recorded as `identity_pending`, and no destination is guessed for it.
   - `scripts/todo_v3.py admit` records the admitting session's runtime and
     session id in the row for Claude Code and for Codex. When it cannot
     establish the caller's session, it says why and fails instead of
     writing a row without an origin.
   - The controller registers each lane and its origin before starting its
     driver. If registration fails, the lane does not start and the
     controller reports the failure.
   - herdr-ops keeps, for each worker, the session key that started its run,
     the worker, its herdr target and the work id, so that they can be
     rebuilt from the run ledger that `skills/herdr-ops/scripts/wait_any.py`
     already reads. The worker's own session and the work's origin session
     are kept apart.
   - `scripts/open_session.py open` records the calling session as opener
     and passes a one-time token to the session it opens; that session's
     SessionStart registration joins its session id to the record by the
     token. A launch whose token never arrives stays incomplete and is not
     joined to any other session. When A opens B and B admits work, its
     notices go to B, never to A.
   - An agent opened straight from herdr while the Supervisor was down is
     found again later, but its origin is never guessed afterwards.
   A LANDING record carries the runtime and `session` of its row, like an
   ESCALATION, so every new request has an origin; `round.py` and
   `controller.py escalate` copy it from the row, not from the session that
   runs the later step. `controller.py` matches a Codex caller by its own
   runtime and session id as it matches a Claude Code caller.
4. **Three kinds of state, observed through herdr.** The Supervisor keeps
   apart, for each session:
   - liveness: `open`, `closed` or `unknown`, whether a running instance of
     that session exists;
   - response: `working`, `waiting`, `blocked` or `unknown`, whether it can
     take a notice now;
   - work: the running, waiting, done or stopped state of its lanes and
     background work from their existing status files and ledgers.
   No `waiting`, `done`, Stop or process exit alone marks work finished: an
   agent waiting for input may still have background work running (owner:
   「止まったことはsessionが完了したこととは同義ではないんだよな。」; herdr
   showed `done` while a background `sleep` ran). A closed session never
   marks its work done or stopped.
   The herdr agent state is the main source for the response state; a
   wake part or herdr reader returns herdr's structured agent, pane and
   process facts with how they were fetched, and the Supervisor reads them
   as: `working` → working, nothing is handed over; `idle` or `done` →
   waiting once the binding is confirmed, never work finished; `blocked` →
   blocked, and a notice never operates an approval or question prompt;
   unknown, a failed fetch or a generation mismatch → unknown, nothing is
   handed over and the reason is recorded; `agent_not_found` → the agent
   has gone, which alone does not make the session closed. A state whose
   readiness for input cannot be established, such as a pane back at a
   shell, is never treated as a waiting session that is safe to reach.
   herdr cannot tell a half-typed input apart from an empty one (`idle`
   either way), so `waiting` never means the input box is empty.
   A session is open while its runtime process and binding are confirmed;
   closed when that instance's end is confirmed and no other live binding of
   the same session exists; unknown when only herdr or the pid cannot be
   read. A reused pid is told apart by its start time.
   The response state comes from herdr, not from hook signals (owner:
   「herdr と Supervisor に重心を置く。」): a turn ends when herdr's state for
   that binding changes from `working` to `idle` or `done` (owner:
   「ターンが終わったかは、herdr の状態が working から idle か done に変わったことで見る。」),
   which ends one response, never all work. When, after a hand-off,
   herdr has shown `working` and the binding then becomes `blocked` or
   unknown without passing through `idle` or `done`, the turn has not
   ended: the hand-off is kept open and waits, and a later change from
   there to `idle` or `done` ends the turn; when the session becomes
   closed instead, the hand-off ends and its notice is listed by the audit
   command (owner:
   「idle か done を通らずに blocked か unknown になったときは、その受け渡しを終わらせずに待つ。そこから idle か done に変わったらターンが終わったとする。closed になったら受け渡しを終え、知らせは一覧に出す。」).
   The only hook signal is the
   SessionStart registration of item 3; one with `source` compact does not
   make a session waiting, and one carrying `agent_id` never changes the
   parent session. herdr's state is trusted as the response state (owner:
   「herdr を信用する。」). The Supervisor keeps receiving herdr's agent
   status changes for as long as it runs (owner:
   「Supervisor は herdr の状態の知らせをずっと受け続ける。」), through
   herdr's `pane.agent_status_changed` subscription, which does not replay
   history, so it subscribes at start and in every reconciliation of item
   12 and then fetches herdr's state afresh. herdr goes away only when the
   Mac stops, and the Supervisor stops with it, so a herdr disconnect gets
   no handling of its own: like sleep, that time is not counted as watched,
   and on return the reconciliation of item 12 fetches herdr's state again
   (owner:
   「herdr が切れるのは PC が止まったときで、Supervisor も一緒に止まっている。別の扱いはいらない。スリープと同じく見ていない時間として数えず、戻ったら立て直しで herdr の状態を取り直す。」).
   It also fetches herdr's state at a configurable
   interval, on start and around each hand-off; that is watching, never a
   repeated hand-off. A turn so short that no `working` was observed is not
   claimed as seen: with no `show` either, it becomes a wake fault by item
   10 and is listed, which is accepted (owner:
   「短いターンで working が見えなかったときは起こし故障として一覧に出てよい。」),
   and it gets the one repeat of item 9 like a turn that ended without
   `show` (owner:
   「短いターンで working が見えず show もなかったときも、show なしで終わったターンと同じく 1 回だけもう一度渡す。」).
5. **State from files.** The Supervisor watches the content of registered
   queues, status and report files and run ledgers, from change
   notifications and a reconciliation of every registered file at a
   configurable interval, at start and on wake from sleep, so a change
   written while it was down is still found. It does not infer state or
   progress from modification times. A partial write, invalid JSON, a
   missing file or a failed read keeps the last good state and is recorded
   as a monitoring fault; a broken read never counts as a notice withdrawn.
   A change seen twice has one effect. A heartbeat is a claim of being
   alive; progress is a change of meaning in an existing status or report
   (a step, a completed unit, a counter), with an extraction rule and a
   fixture for each format; rewriting the same content or a heartbeat alone
   is not progress. With configurable defaults:
   - a new readable notice is detected within 60 s while the Supervisor
     runs, the Mac is awake and the file can be read; a stretch when it
     cannot is recorded with its reason and followed by an immediate
     reconciliation;
   - a running lane with no progress for 15 min is recorded as a suspected
     stall; work that reports no progress is "progress not observable", not
     proof of a stop;
   - a vanished agent process and an unreadable status file are recorded.
   Waiting for the owner is not a fault, and an infrastructure hold read
   from existing state is kept apart from a stall. Nothing is killed on a
   suspected stall. One continuing fault of one target and kind is one
   active record, updated, recorded when it appears and when it clears, and
   never a new notice on each poll. For herdr-ops workers the Supervisor
   records the `stalled_suspect` and `infrastructure_hold` that
   `wait_any.py` already writes in the run ledger, and makes no second
   judgement of its own. Background work is watched only as far as an
   existing start path registered it; the Supervisor does not guess units of
   work from arbitrary shell child processes.
6. **Origin-only delivery.** A notice whose record carries a `session`,
   ESCALATION or LANDING, goes only to that session, the one that admitted
   the row. No other session receives or consumes it, whatever its
   repository, branch, directory or tab name, including sessions on main in
   the same repository; a change of the origin's directory or branch does
   not change it. While the origin is closed the notice is only listed by
   the audit command; while it is unknown the notice waits and its
   destination does not change.
   When the origin session is closed while a lane it started is still
   open, the registry records that state for the lane and its notices, and
   the audit command (item 13) lists them. That listing is the only report:
   no other session is told.
   `human_input_stale.py` drops the checkout-wide `human-input-shown.json`
   and its main-only rule for session-qualified delivery, and uses the
   Supervisor's delivery state (item 11). A session outside agent-harness
   still reads the agent-harness queue, and only requests are named.
   Migration: for each queue the set of records that existed when the change
   is installed is fixed once and kept; fixing it is serialized with the
   queue writer under the existing write lock, and a restart or reinstall
   never fixes it again. The migration ledger is keyed by queue repository
   and notice id. Within that set:
   - a record with no `session` is still shown to every session that reads
     that queue, its delivery tracked per session (owner:
     「良い。多分どんどん閉じていくので」); this is an exception for a session
     reading the queue, never a new broadcast that wakes every agent;
   - a record with a `session` and no runtime gets the runtime Claude Code
     only when the old writer's rule shows it came from
     `CLAUDE_CODE_SESSION_ID`, with that reason recorded; otherwise it is an
     invalid origin, listed by the audit command and not broadcast.
   A record written after the set was fixed without a valid origin is not
   broadcast and not added to the legacy set: it is listed by the audit
   command. A session-less record of a queue first watched later is not
   broadcast unless it was in that queue's fixed set.
7. **Detected, attempted, confirmed and resolved kept apart.** Detected:
   the request is in the queue. Attempted: the Supervisor recorded which
   notice key it tried to hand to which session key and binding by which
   route. Confirmed: the use of `show` by item 9 was observed after the
   hand-off, which shows both that the notice reached the session and that
   the session acted on it. Resolved: the queue record was answered or withdrawn. A notice may have
   several attempts; each has a unique id, route, destination and binding
   generation, the times it was made, dispatched and answered, the state
   before sending, the observation boundary, the send result, the evidence
   for confirmation and any fault. A send result is at least `nothing_sent`,
   `submitted` or `outcome_unknown`: an exit 0 can show `submitted`, never
   confirmed, and an error after which the text may have been entered is
   never recorded as `nothing_sent`. An attempt is stored before anything is
   sent; one cut short by a stop is recovered as `outcome_unknown`, never
   deleted as lost and never assumed sent. A confirmed notice is not
   presented again, even unresolved, because of a restart, another hook
   event or a fresh fetch of state. Resolution comes only from the queue
   record being answered or withdrawn; a done or dropped row or lane, a
   duplicate, an invalid or unreadable queue or a vanished file never
   resolves it, and neither does an attempt or a confirmation. A stale
   record keeps its reason and is presented by the origin-only rule only
   while it is unconfirmed; a confirmed stale record is not repeated on every
   input. A bare result may update work state but is never a notice; only
   requests are named.
8. **Routes and one hand-off at a time per session.** A new notice is
   itself the trigger: when the Supervisor records it, it decides the
   destination and state at once and, if the session can be reached, calls
   the wake part without waiting for the owner to type or for a later tick
   (owner:
   「知らせができたことをきっかけに元の会話を起こして渡す。私が打ったときのフックは予備にする。」).
   The SessionStart and UserPromptSubmit path of item 11 is the backup.
   The Supervisor picks the route from the session's runtime and how it was
   registered:

   | Session | Route |
   | --- | --- |
   | Claude Code session the owner operates in herdr: the main session, a session opened with `scripts/open_session.py`, or any Claude Code session not registered as a herdr-ops worker | `asyncRewake` waiter (item 11) |
   | Claude Code session registered as a herdr-ops worker | `herdr agent prompt` through `harness/supervisor/wake_herdr.py` |
   | Codex session registered as a herdr-ops worker with a recorded thread | `codex queue` through `harness/supervisor/wake_codex.py` |
   | closed | not woken; listed by the audit command |
   | outside herdr, another runtime, or a binding it cannot fix | recorded with the reason; reached only by the backup path |

   A session the owner operates is never sent `herdr agent prompt`, `herdr
   agent send-keys` or any typed text, because herdr cannot tell a
   half-typed input from an empty one and the notice would be joined to the
   owner's draft and submitted (owner:
   「herdr の agent prompt を私の会話に送ると、入力欄の書きかけに知らせの文がつながってそのまま送られた。」).
   A worker's input box is not typed in by a person, so `agent prompt` is
   used there (owner:
   「worker の入力欄には人が書かないので書きかけの問題は起きない。」).
   One session never has two routes running at once, and a failed send
   never switches to another route, the app-server or another session on
   its own.
   What the Supervisor does with a notice not yet confirmed follows the
   origin session's state of item 4 (owner:
   「待っているならすぐ起こす、動いているなら応答が終わった時に渡す、閉じたなら一覧に出すだけ。」):
   - waiting, with the binding confirmed: it hands the notice over at once;
     a worker is waiting only when herdr also shows it ready for input;
   - working: it waits for the end of that response, herdr's change from
     `working` to `idle` or `done`, and then hands it over;
   - blocked or unknown: it waits; it never sends Enter, Escape or an
     approval to make a session reachable;
   - closed: it does not wake it; the notice is listed by the audit command.
   A session has at most one routine hand-off awaiting its reaction. The
   notices allowed by a trigger are handed over in the order they were
   detected, ties broken by notice key; notice B is not handed over before
   the attempt for notice A is settled. When A is confirmed but the session
   is still working, B waits until it is waiting again. The one repeat of
   item 9, after A's turn ended without `show` or after A's wake fault, is
   the continuation of A's hand-off, not a new one: the slot stays with A
   and B is not handed over until A is settled (owner:
   「show なしで終わったターンや起こし故障のあとのやり直しは A の受け渡しの続きとし、A が決着するまで B は渡さない。」).
   A is settled when it is confirmed, recorded as not acted, a repeat
   wake fault with no further repeat, ended by the session closing, or
   `nothing_sent`. A stop at the usage limit (item 10) does not settle A:
   A keeps the slot while it waits for its reset time, and B is handed over
   only after A's hand-off at that reset time is settled; a read at that
   reset time still at the limit keeps the slot with A until the new reset
   time (owner:
   「A が使用量の上限で止まったときも、戻る時刻での A の受け渡しが決着するまで A が順番待ちの席を持ち続ける。B はそのあとに渡す。」).
   When a send is `nothing_sent`,
   that hand-off ends at once and the slot is freed; whether A is tried
   again follows the existing triggers of item 10 (owner:
   「送れなかった(nothing_sent)ときは、その受け渡しをすぐ終えて順番待ちを空ける。もう一度試すかは、今ある試し直しのきっかけの決まりに従う。」).
   A new notice B is never a reason to send A again. The
   backup path of item 11 is a separate attempt and may put the same
   unconfirmed A into the current input even while a routine claim is held;
   one input's backup carries one notice, chosen and reserved by the
   Supervisor in a transaction. A duplicate of one event never makes a
   second reservation, and one attempt is never carried out by two
   executors; that is apart from a notice being named twice, which is
   accepted (owner: 「二重はかまわない。」). Watching and delivery for
   different sessions go on independently.
9. **Delivered and acted.** `confirmed` means the notice was delivered to
   that session by the rules below, which are the same for a session the
   owner operates and for a herdr-ops worker (owner:
   「1 の規則なら私の会話と worker を分けなくてよい。」). It does not prove
   the text was read or understood, that the notice alone caused the
   response, or that work finished. The session is not asked to repeat the
   notice id, and nothing it writes in a reply is read (owner:
   「届いたかはagentに番号を繰り返させず、仕組みの側で確かめる。」).
   - **Delivered and acted, one rule:** a notice is delivered to a session,
     and that session acted on it, when `supervisor.py show` (item 11) is
     used for the notice key by that session and binding after the
     hand-off (owner:
     「届いたか、動いたかは、`supervisor.py show` が使われたかで判断する。Claude も Codex も同じ規則にする。」).
     The same rule holds for Claude Code and Codex, for a session the owner
     operates and a herdr-ops worker, and for a routine and a backup
     attempt. The Supervisor records each use of `show` itself, with the
     caller's session key, binding and time, and reads no conversation text
     for this (owner:
     「show が使われたことは Supervisor が自分で記録し、会話の文は読まない。」);
     the caller is tied to the session by walking up the parent processes
     of the `show` process until one matches the pid and start time of the
     runtime process registered for that session's binding (item 2); a
     `show` with no such match does not count as delivered (owner:
     「show のプロセスの親をたどり、登録した runtime の pid と開始時刻に当たるかで確かめる。当たらなければ届いたと数えない。」),
     whatever identity it reports, and neither does a `show` from before the send.
     The Supervisor walks that chain itself, reading the process table
     while `show` is still running and waiting for its reply; a parent
     chain, pid or start time that `show` reports is never trusted (owner:
     「show のプロセスの親をたどるのは Supervisor が自分で行う。show は呼ばれたことを伝えて返事を待つだけにし、show が報告する親のつながりは信じない。」).
     A use of `show` whose chain the Supervisor could not walk while
     `show` ran, such as one left in the durable inbox while the
     Supervisor was down, has no such match and does not count as
     delivered.
     With an `outcome_unknown` send, a later `show` of that key confirms it.
   - **A turn that ends without `show`:** the turn of an attempt ends at
     the first change to `idle` or `done` that herdr shows for that binding
     after `working` was seen following the hand-off, including one that
     comes after a stretch of `blocked` or unknown (item 4). When it ends and no `show` of
     the notice key is recorded, the Supervisor first reads usage (item 10).
     If that read is not the limit by item 10's rule, the Supervisor
     hands the same notice to the same session once more by the same route,
     with a usage read before it as before every wake (owner:
     「show が使われないままターンが終わったら、Supervisor が 1 回だけもう一度渡す。」).
     An attempt that becomes a wake fault by item 10, with neither `show`
     nor herdr `working` observed, is treated the same way: the Supervisor
     reads usage; when that read is the limit by item 10's rule, the
     attempt is stopped at the usage limit and not a wake fault (item 10);
     otherwise it hands the notice over once more; the Supervisor cannot tell a
     turn too short for `working` to be seen from a wake that did not
     happen (owner:
     「短いターンで working が見えず show もなかったときも、show なしで終わったターンと同じく 1 回だけもう一度渡す。」).
     Both cases share the one repeat. A repeat that becomes a wake fault,
     its usage read not the limit, is listed as a wake fault and gets no
     further repeat. When the turn
     of the repeat ends without `show`, the notice is
     recorded as not acted and listed by the audit command (owner:
     「それでも使われなければ、動いていないとして一覧に出す。」); the
     Supervisor gives it no further routine hand-off for that session on
     that account. Whether the backup path keeps putting a notice recorded
     as not acted into later inputs is not decided by this Spec; it is
     carried in the ivy TODO (owner:
     「「動いていない」と出た知らせを予備のフックが差し込み続けるかは、ivy で扱うので ivy の TODO に移した。この Spec では決めない。」). The one repeat is counted per notice and session. No
     stop is refused and no hook is asked to keep a turn going (owner:
     「Stop フックで止まるのを拒むのはやめる。」).
   These are never a delivery: herdr `working` alone, for any session (owner:
   「herdr の working だけでは届いたとしない。」, 「working は起きた手がかりに使うだけで、届いたとはしない。」);
   a CLI exit 0, a herdr `--wait` success, a hook's output or exit (0 or
   2), or a file written; a turn ending; a `show` of another notice key,
   another session, an older binding or from before the send; waiting or
   `done` continuing, a change to `blocked` alone, or progress in a work
   file. One `show` confirms only the notice whose key it names. When a
   routine attempt and a backup attempt are for the same notice, one
   confirmed confirms that notice for that session. No transcript or other
   conversation record file is opened, and no prompt or reply text is read,
   by the Supervisor, a wake part or any hook, for this or any other check
   (owner: 「会話の記録ファイルを開く案には反対。」). A notice not confirmed
   stays unconfirmed; it may then be named again, which is accepted
   (owner: 「二重はかまわない。」).
10. **Faults and when to try again.** When, within 60 seconds of the
    hand-off, neither a `show` of item 9 nor herdr `working` for that
    binding is observed, counting only time the Supervisor watched while
    the Mac was awake, the attempt is a wake fault, a failure of the
    mechanism, and is listed by the audit command (owner:
    「起こしてから 60 秒以内に show も herdr の working もなければ故障とする。」,
    「起こしたのに合図が来ないのは仕組みの失敗。60秒待って来なければ故障として記録し一覧に出す。」).
    herdr `working` after the hand-off is a sign the session woke and
    stops this count, but it is not a delivery (item 9). A stretch with a
    watching gap, sleep or a stopped Mac, during which herdr and the
    Supervisor were down together, suspends the count until the
    reconciliation of item 12 has fetched herdr's state again (item 4).
    The Supervisor then reads usage before anything else. When that read is
    the limit by the rule below, the attempt is recorded as stopped at the
    usage limit, as for a turn that ended without `show`: it is not a wake
    fault, it does not use up the one repeat of item 9, and the notice is
    handed over again at the reset time (owner:
    「起こし故障のあとに読んだ使用量が上限なら、show なしで終わったターンと同じく上限で止まったとし、起こし故障にせず、やり直しも使い切らず、戻る時刻にもう一度渡す。」).
    Otherwise the wake fault stands and gets the one repeat of item 9. A wake fault means the wake was not seen, not that the work did not
    finish in 60 seconds: a long turn is never a wake fault, for Claude Code
    or Codex, once `working` or `show` was seen. A `show` or `working` of
    that binding observed later, while it can still be tied to the attempt,
    clears the fault. `nothing_sent` is recorded at once and ends that
    hand-off (item 8). An `agent_blocked` answer is `deferred_blocked`, waiting for an
    approval or question, and not a fault of the mechanism.
    **Usage limit.** Before every wake, the Supervisor reads the usage of the
    session's runtime through the usage part of item 11 (owner:
    「起こす前に使用量を見る。」). A read is the limit only when it shows a
    usage window with 0% left (usage rate 100%) and that window's reset
    time was read. A window of any length counts, a 5-hour one as well as a
    weekly one (owner:
    「枠の長さに関係なく 100% の枠は上限と数えてよい。」). When either the
    rate or the reset time cannot be read it is not the limit (owner:
    「上限と決めるのは、読んだ使用量で残りが 0%(使用率 100%)で、かつ戻る時刻が読めたときだけにする。どちらかが読めなければ上限とはしない。」).
    The same rule holds for the read before a wake, after a turn that ends
    without `show` and after a wake fault (owner:
    「これは起こす前の確認でも同じにする。」); a runtime's own
    limit-reached report alone does not make a read the limit. When a read
    has several windows, the reset time used is that of the window at 100%,
    and of two or more at 100% the latest (owner:
    「枠が複数あるときは 100% の枠の戻る時刻を使い、2 つ以上なら遅いほうにする。」).
    When the read before a wake is the limit, nothing is sent: the session
    is recorded and listed as waiting at the usage limit with the reset
    time, and that is not a wake fault or any other fault (owner:
    「上限なら起こさず、上限で待っているとして一覧に出し、故障に数えない。」).
    At that reset time the Supervisor tries once more, reading the usage
    again first (owner: 「戻る時刻に 1 回だけ試す。」). When that read is
    still the limit, nothing is sent: the session stays listed as waiting at
    the usage limit with the new reset time this read gives, and at that new
    reset time the Supervisor tries again the same way, as often as a read
    at a reset time is still the limit (owner:
    「戻る時刻に読み直してもまだ上限なら、新しい戻る時刻まで待ってもう一度試す。」).
    When the read is not the limit, including when the usage cannot be read, the wake goes ahead
    and an unreadable read is recorded (owner:
    「読めないときは起こす。」). A reset time is only a trigger to try
    again: when it comes and its read is not the limit, the notice is
    handed over by item 8's rules for the session's state at that moment,
    applied again: waiting, it is handed over; working, it waits for that
    response to end; `blocked` or unknown, it waits; closed, it is only
    listed (owner:
    「戻る時刻は試し直すきっかけにすぎない。渡すときは、セッションの状態による決まり(待っていれば渡す、動いていれば終わるのを待つ、blocked か unknown なら待つ、閉じていれば一覧に出すだけ)をもう一度使う。」). When the turn of an attempt ends without
    `show` (item 9), the Supervisor reads the usage of that runtime again
    before anything else (owner:
    「show が使われないままターンが終わったら、使用量を読む。」). When that
    read is the limit, the attempt is recorded as stopped at
    the usage limit with the reset time: it is not a wake fault, not "not
    acted" and does not use up the one repeat of item 9 (owner:
    「上限で止まって戻る時刻に渡したときは、1 回だけのやり直しを使い切らない。」), and at the
    reported reset time the Supervisor hands the notice over again, reading
    usage first as before every wake (owner:
    「上限なら上限で止まったとし、故障にも「動いていない」にも数えず、戻る時刻にもう一度渡す。」).
    A wake fault whose following read is the limit is handled the same way
    (above). When the read is not the limit, item 9's repeat rule applies. `StopFailure` is not used for this or anything else (owner:
    「StopFailure は使わず」).
    `agent_not_found`, a missing thread, an unavailable command, an
    unexpected answer format and `outcome_unknown` each keep their own
    reason; a gone target, a broken route and a normal wait are told apart,
    and none is taken for a confirmation. An unresolved, unconfirmed notice
    is tried again only on a new trigger:
    - the same waiting fetched again or time passing: not tried again
      (owner: 「決まった間隔で起こし直さない。」);
    - the reset time of a session held at the usage limit, before a wake,
      after a turn that stopped at the limit or after a wake fault whose
      read was the limit: once at that reset time, under item 8's state
      rules for that moment; a read then still at the limit gives a new
      reset time, which is the next such trigger;
    - the end of an attempt's own turn without `show`, or its 60 watched
      seconds running out as a wake fault: the one repeat of item 9, shared
      by both, and nothing more;
    - the session returns to waiting after a response or `blocked` while a
      notice was held for it unsent: once, after the session and binding
      are checked; this never hands over again a notice recorded as not
      acted;
    - the owner's next input: the backup path;
    - the owner resumes the same native session: once, after the new binding
      is checked;
    - herdr, a route or the network is seen to return: once, after its link
      to the fault is checked;
    - a Supervisor restart or wake from sleep finishes its reconciliation:
      once per recovery generation;
    - a new notice: handles the new notice, never resends a failed one.
    Each trigger carries an id or generation, so handling it twice adds no
    second try, and a fault or route-unavailable the Supervisor itself
    recorded is never a new trigger, apart from the one repeat a wake fault
    gets by item 9. A wake part that reports nothing sent,
    a wake fault and a waiter fault each put that session in the registry as
    one the Supervisor cannot wake, with the reason, and the audit command
    lists it so (owner:
    「部品が動かなければ起こせない状態として一覧に出し」); that is a state,
    not a ban on later tries, and a later allowed wake after which `show` or
    herdr `working` is observed clears it. A notice reaching the session by the backup path is confirmed
    but does not make the failed route healthy. Whether or not a wake works,
    the notice stays in the registry and reaches the session on its next
    input by the backup path, a notice recorded as not acted aside (item 9
    leaves that case open) (owner:
    「起こせなくても知らせは残し、次の入力で届ける。」, 「知らせは次の入力で届ける。」).
    A late reaction is used only while it can still be tied to the same
    attempt; an older failure is never rewritten as success when the link is
    unclear. A closed session is never woken and the Supervisor never
    resumes a session itself; when the owner resumes the same session key it
    is managed as open again, and a new, different conversation never gets
    the older notices.
11. **Wake parts, the hand-off text and the backup.** The Supervisor wakes a
    session only through a small wake part for that kind of target (owner:
    「会話を起こす入口は相手ごとに小さな部品に分ける。」). Every part takes
    the target, runtime, session key, binding and attempt id, carries out
    the operation, and returns in one shared structure whether it was
    accepted, that nothing was sent, the hand-off result, any state it
    observed and the reason for a failure; the Supervisor judges those
    facts and holds no success rule tied to a part's name. Each part can be
    replaced without changing the Supervisor (owner:
    「Claude の asyncRewake と Codex の codex queue は差し替えのきく部品で」).
    No part needs a check on this machine or an admitted runtime version
    before it is used, and no part refuses to run because of a version
    number (owner: 「部品ごとの事前の確認や版の受け入れは求めない。」);
    every part is on from the start. A part that is missing, misconfigured,
    has no executable or meets an unexpected answer format returns
    `unknown` or `unsupported`, and registration, queue watching, holding
    notices and audit go on.
    - **The hand-off text.** The Supervisor writes one text for a notice
      and every part and the backup path pass it unchanged. Because a
      Claude woken by `asyncRewake` took a notice as a hook notification
      that was not its own input and did nothing (owner:
      「起こしたあとに動くような知らせの文にしてほしい。」), the text is
      addressed to the session as work to do in this turn, not as status
      information. It says that the agent-harness Supervisor sends it to
      this session; when the notice's record carries this session as its
      origin it adds that this session admitted the row, and for a legacy
      record with no `session` (item 6) it does not say so (owner:
      「登録したセッションのない古い記録の知らせでは、「この会話が登録した」と言い切らない。」);
      it names the notice key, type and recipient; and states the action
      for this turn: run
      `python3 <absolute path>/harness/supervisor/supervisor.py show
      <notice key>` in this turn to read the request, then, when its
      recipient is the owner, tell the owner in this turn's reply, and when
      its recipient is this session or the controller, handle it as it is
      (owner:
      「知らせの文には、このターンで `supervisor.py show` を使って中身を確かめ、宛先が私なら返事で伝え、会話宛てならそのまま処理するように書く。」,
      「宛先が controller の知らせは、会話宛てと同じく、そのまま処理する。」).
      It says that it is neither a message to ignore
      nor the owner's own prompt, and it asks the session neither to repeat
      the notice id nor to answer the Supervisor. Claude Code shows an
      `asyncRewake` waiter's output inside a "Stop hook blocking error"
      frame, so the text says, as a condition, that if it arrives inside
      such a frame it is not an error to report or a hook failure but a
      request for this turn (owner:
      「asyncRewake の知らせは Claude Code が「Stop hook blocking error」の枠で渡すので、その中で依頼だと分かる文にする。」,
      「Stop hook blocking error の枠で届いた場合でも依頼だと分かる、条件つきの書き方にする。」).
      The one text passed unchanged by every route stays true where it
      arrives some other way, through `herdr agent prompt`, `codex queue`
      or the backup path: it never states that it came in that frame, from
      a hook or as an error (owner:
      「asyncRewake 以外の道でも事実と食い違わないようにする。」).
      The repeat of item 9 passes the same text. No hook reads the text back
      from a prompt. Whether a real session then acts is not a condition of
      acceptance.
    - **`show`.** `python3 harness/supervisor/supervisor.py show <notice
      key>` prints that notice's key, type, rows, recipient, origin session
      and the queue record's request, and the action of the hand-off text.
      It only tells the Supervisor over local IPC that it was called for
      that key and waits for the Supervisor's reply before it ends; it
      reports no parent chain to be trusted. The Supervisor identifies the
      calling process from that local connection, walks its parent
      processes itself in the process table while `show` waits, matches
      them against the runtime pid and start time registered for the
      session's binding, as item 9 says, records the result and then
      replies; that record is the one evidence of delivery and acting
      (item 9). `show` writes nothing itself and
      changes no notice's destination, confirmation or resolution. When the
      Supervisor cannot be reached, it prints the notice from the last
      stored state, says so, and leaves its use in the durable inbox; that
      use is kept for audit but, with no chain walked, never confirms
      (item 9).
    - **Usage parts.** Before a wake the Supervisor reads usage through a
      small part for each runtime, which returns in one shared structure the
      runtime, each usage window it read with its usage rate and reset time
      (either may be unreadable), the runtime's own limit-reached report
      when it gives one, how it was read, and the reason when it could not
      be read (owner: 「使用量を読む部品を Claude と Codex で分け、同じ形で返す。」);
      the Supervisor alone decides from those facts whether a read is the
      limit and which reset time holds (item 10). Create
      `harness/supervisor/usage_claude.py`, which runs `claude -p "/usage"`
      and reads the rate and reset time from its output, and
      `harness/supervisor/usage_codex.py`, which starts `codex app-server`
      on stdio, calls `account/rateLimits/read`, reads the rate, reset time
      and limit-reached result and ends the app-server. `claude -p` is used
      for nothing but `/usage`, and the app-server for nothing but reading
      usage (owner:
      「`claude -p` は `/usage` を読むことだけに使い、app-server は使用量を読むことだけに使う。」):
      no prompt other than `/usage` is passed, no `--resume`, session or
      thread is named, and no thread or turn method is called. A usage read
      that reports a model turn ran or a cost is recorded as a usage-part
      fault. The codex command line comes from a builder added to
      `skills/codex-ops/scripts/client.py` (owner:
      「codex の呼び方は client.py の1か所にまとめる。」) that, like
      `queue_argv_unchecked`, does not call `check_version`; a usage part
      that is missing, fails, times out or meets an unexpected format
      reports the usage as unreadable.
    - **Claude Code session the owner operates** (`asyncRewake`): an open
      session the owner operates is woken only by `asyncRewake` (owner:
      「私が開いている会話は asyncRewake で起こす。」, 「開いている会話は asyncRewake で起こす。」),
      which leaves a half-typed input in place (owner:
      「asyncRewake で起こしたときは書きかけが入力欄に残り、会話は 0.8 秒で始まった」).
      Create `harness/hooks/supervisor_waiter.py`, registered in
      `harness/config/hooks.toml` for Claude Code as an `asyncRewake`
      command hook on SessionStart and on Stop. The Supervisor hands a
      notice over by writing a file addressed to that session's runtime
      and session id with the hand-off text. The waiter only waits for a
      file addressed to its own session and, when one comes, exits 2 with
      its content as output, which starts a turn in the waiting session; it
      reads no registry, notice state or session state and decides nothing
      (owner:
      「待機フックは自分宛てのファイルが来たら exit 2 で終わるだけにして判断を持たせない。」).
      A waiter ends after one wake, so it is armed again on every Stop, and
      each session has at most one waiter at a time (owner:
      「待機は 1 回起こすと終わるので、毎回の Stop で張り直し、会話ごとに 1 本だけにする。」):
      a running waiter holds a lock named for its session, and a waiter
      that finds that lock already held exits 0 at once. The waiter is
      registered with a long timeout; no other time limit is set (owner:
      「timeout は長めに書くだけでよい。」). The Supervisor reads from that
      lock whether each session's waiter is running, and never decides it
      from elapsed time (owner:
      「時間では決めない。会話ごとに待機フックが動いているかどうかの状態で見て」).
      A session the Supervisor holds as waiting whose waiter is not running
      is recorded as a waiter fault and listed by the audit command (owner:
      「動いていなければ故障として記録し一覧に出す。」); no file is written
      for it and nothing else is typed into it, and its notices wait for a
      waiter to run again or for the backup path on its next SessionStart
      or UserPromptSubmit. The addressed file
      is a hand-off, never the record of the notice: the registry keeps the
      notice whatever happens to the file. `supervisor_waiter.py` and its
      `hooks.toml` entry, armed on SessionStart and Stop, are the only part
      of the wake routes that depends on Claude Code (owner:
      「Claude Code に依存する部分はこの部品に限り」). If a Claude Code
      change stops `asyncRewake` from waking a session, the registry and
      the audit command show it as wake faults, or as waiter faults when
      the waiter no longer runs (owner:
      「Claude Code が変わって起こせなくなったら状態に出るようにする。」).
      `hooks.toml` gains a field that declares a hook `asyncRewake`, and
      `scripts/render_harness.py` renders it as `asyncRewake` on the Claude
      Code hook and refuses it for a Codex event (owner:
      「hooks.toml と render_harness.py の変更は Spec に含めてよい。」).
      On this machine the route woke an idle session twice in a row, and
      only the named session (`docs/failures/f-ah-20261031-021030.md`).
      Whether a session still wakes after its working directory changes is
      unconfirmed: a `cd` did not move the session
      (`docs/failures/f-ah-20261031-021031.md`); this Spec claims nothing
      about that case (owner: 「未確認として書いておく。」).
    - **Claude Code herdr-ops worker** (`herdr agent prompt`): create
      `harness/supervisor/wake_herdr.py`. It sends the hand-off text with
      `herdr agent prompt` to the worker's recorded herdr agent, and no
      Claude Code hook is used to wake a worker (owner:
      「herdr 上の worker には herdr の agent prompt を使い、Claude Code のフックは使わない。」,
      「herdr 上の worker の Claude は agent prompt で起こす。」). Before
      sending it checks that the agent name still resolves to the recorded
      pane and running instance, and sends nothing when the target was
      replaced. It may use a herdr operation that ties the send to a
      following state observation, so a short response is not missed, but
      a `--wait` success or a following `working` is only a state
      observation, never taken as delivered (item 9). An `agent_blocked` answer is `nothing_sent`; any
      other error is not taken as nothing entered from its name alone. It
      is never used on a session the owner operates.
    - **Codex herdr-ops worker** (`codex queue`): create
      `harness/supervisor/wake_codex.py`. A Codex worker is woken with
      `codex queue` on the thread recorded for it, the `codex_thread` of its
      run ledger entry or a registered thread whose binding was confirmed,
      always a unique id and never a display name (owner:
      「Codex の herdr worker は codex queue で起こす。」, 「Codex は codex queue のまま。」).
      `skills/codex-ops/scripts/client.py` gains a second queue builder
      with a name that says it does not check, for example
      `queue_argv_unchecked`, that returns the same argv as `queue_argv`,
      `codex queue --thread <id> --message <text>`, refuses an empty thread
      id as `queue_argv` does, and does not call `check_version` (owner:
      「client.py に版を確認しない queue の組み立て関数を足し、起こす部品はそれを呼ぶ。」).
      The wake part gets its argv only from that builder and assembles no
      codex command line itself, so how codex is called stays in
      `client.py` (owner: 「codex の呼び方は client.py の1か所にまとめる。」).
      It never refuses a codex build because of its version (owner:
      「起こす部品では queue_argv の版の確認を使わない。版で止めると動く版でも使えなくなる。」).
      `client.py`'s description names this builder and the usage builder
      and says they are the only builders that do not check the version. Whether the worker woke
      is judged only from a `show` or herdr `working` after the call (items 9
      and 10); with neither it is a wake fault and the worker is listed as one the Supervisor
      cannot wake (owner:
      「起きたかどうかは呼んだあとの合図で判断し、起きなければ起こせない状態として一覧に出す。」).
      `queue_argv`, `check_version` and the other existing builders are not
      changed (owner: 「今ある版を確認する関数は変えない。」), and herdr-ops
      (`deliver.py`, `_start.py`) keeps calling them with their version
      check. A worker with no recorded thread is `nothing_sent`. herdr-ops
      keeps starting each Codex worker as the terminal UI in its herdr pane
      with `tui_args`; no Codex session is started through the app-server
      and `turn/start` is not called. The app-server `turn/start` is the
      next candidate if `codex queue` stops waking an idle worker, and is not
      built by this Spec (owner:
      「app-server の turn/start は codex queue が動かなくなったときの次の候補とする。」);
      a stopped `codex queue` shows as wake faults. The owner
      never starts a Codex session by hand (owner:
      「私が手でCodexの会話を始めることはない。」), so a Codex session outside
      herdr-ops is registered by its hooks and gets notices by the backup
      path only.
    - **Closed session:** no turn is run from outside, with
      `claude -p --resume`, the Agent SDK or anything else, for any session,
      open or closed; the usage part's `claude -p "/usage"` runs no model
      turn and names no session (owner:
      「asyncRewake が動いたので claude -p --resume と Agent SDK は使わない。」).
      A closed session's notices are only listed by the audit command
      (owner: 「閉じた会話の知らせは一覧に出すだけ。」).
    - **Backup path:** `human_input_stale.py`, on SessionStart and
      UserPromptSubmit, asks the Supervisor for the notice to present to
      this session now, prints only the attempt and the hand-off text the
      Supervisor reserved, and reports what it printed; it does not read the
      registry or choose by itself. `controller.py wait` uses the same
      delivery state, never counts its own stdout as a confirmation, and
      consumes nothing when it cannot identify its session. When the
      Supervisor or the hook cannot be used, nothing is taken as delivered
      on the next input: the notice stays unconfirmed with the backup
      recorded as unavailable, and reaches the session on its next input
      after recovery, never through another session. The hook never adds a
      setting that gets around a runtime's hook trust or approval.
    A part that cannot wake a session does not stop registration, file
    observation, origin-only delivery, recovery or audit.
12. **Recovery.** At start and after a wake from sleep or a network return
    the Supervisor reconciles in this order: it takes the single-instance
    lock and loads the registry, the unprocessed inbox and the migration
    ledger; it reads queue answers and withdrawals first and drops resolved
    notices from delivery; it subscribes to herdr's status changes again,
    fetches herdr's state afresh and matches herdr's current agents,
    processes and bindings with the registered ones; it reads status and report files, run
    ledgers and `harness/infrastructure/monitor.py` state; then it settles
    attempts with an unknown outcome, vanished executors, unregistered
    agents and closed origins, and looks again at unconfirmed notices by
    item 10. A stored working or waiting is never restored as the current
    state: with herdr unreachable the current state is unknown and the last
    observation is shown as history. An agent in herdr and not in the
    registry is found again and registered with the identity it gives; an
    unknown origin stays unknown and is never guessed from a nearby
    repository or a session on main. A late process exit of an old binding
    never closes a resumed session's new binding. A crash during a send is
    never counted as a success because a reaction is seen later; with no
    evidence it stays unconfirmed. It learns of sleep and network return
    from `monitor.py` state and does not probe the network itself; time
    spent asleep or with the Mac stopped is never taken for an agent not
    reacting. It never starts
    a new AI session (a usage read of item 11 is not one) and never picks
    another session for an orphaned notice.
13. **Audit command.** `python3 harness/supervisor/supervisor.py audit`
    runs whether or not the Supervisor runs and shows at least:
    - whether the Supervisor runs, answers, its pid, start time, start
      generation, its last 10 starts and the settings in effect;
    - each session's key, binding, wake kind, herdr's raw observation, the
      liveness and response state the Supervisor judged with source and
      time, whether its waiter runs, and any reason its identity is unknown
      or ambiguous;
    - lanes, workers and registered background work with fixed origin,
      status, heartbeat and progress, suspected stalls and infrastructure
      holds;
    - unresolved notices with destination, stale reason, each attempt,
      whether it is confirmed with the recorded `show` use, whether herdr
      showed `working` and the turn's end, whether it was handed over once
      more, is not acted or stopped at the usage limit, and why one waits,
      failed or has an unknown outcome;
    - each session waiting at the usage limit with its reset time, and each
      runtime's last usage read with how it was read or why it could not be;
    - apart, each closed origin session's unconfirmed notices, and each open
      lane whose origin session is closed, with that lane's notices;
    - each wake and usage part with what it last reported, each session the
      Supervisor cannot wake with the reason, wake faults, waiter faults,
      an unusable hook or backup, and read, watch, registration and
      migration faults;
    - new records with no valid origin, `identity_pending` agents, the
      unprocessed inbox and incomplete launches.
    Whether the Supervisor runs is not taken from the registry's own claim:
    the single-instance lock, the recorded process identity and a local
    reply tell stopped apart from running but not answering; launchd's job
    state is an aid. When it is down, the command reads the last good state
    in SQLite and says it is the state as last stored. Listing a fault never
    resolves or confirms anything. No other session is told about an
    orphaned notice.
14. **Safety.** Local only: no network listener; IPC, SQLite, the inbox and
    locks are limited to the user. No record content is run as a shell
    command; every CLI is called with a fixed executable and an argv list. A
    request for approval or merge inside a notice never becomes the
    Supervisor's own permission: notifying is not approving. No runtime
    permission or trust setting is weakened. The Supervisor, wake parts and
    hooks may read herdr's structured observations but never parse
    conversation text, prompts included, to judge state or confirmation.
    Review, owner approval
    and landing are unchanged, and no new result notices are added.

The work is finished when the resident Supervisor runs and finds notices,
holds their and the sessions' state, lists them in the audit command and
calls the wake parts (owner: 「中心は常駐する Supervisor が動くこと。受け入れの条件は Supervisor が知らせを見つけ、状態を持ち、一覧を出し、起こす部品を呼ぶこと。」).
Whether a real idle session wakes, or a real woken session acts on the
hand-off text, is not a condition of acceptance.

Create `tests/test_supervisor.py`. It uses temporary state directories, a
fake queue, a controlled clock, hook-input fixtures and stand-in wake parts,
never the real queue, registry or runtimes. The start-path checks (admit,
controller, herdr-ops, `open_session.py`, `round.py` and `controller.py
escalate`) go through the existing command or start function, with only the
outside runtime start replaced by a fake. It checks:
- a second Supervisor on the same state directory is refused, and hooks and
  wake parts never write the registry themselves;
- runtime-qualified identities, the same queue id in two queue
  repositories, and origin kept apart from opener;
- `admit` storing the caller's identity and failing without writing a row
  when it cannot; the controller starting a driver only after registration
  succeeds; herdr-ops storing worker, run and origin; an `open_session.py`
  token joined only to its own new session, and a missing, reused or foreign
  token left incomplete or refused; LANDING and ESCALATION inheriting the
  row's origin;
- running background work never marked done or stopped because its agent
  became waiting or closed;
- herdr `working`, `idle`, `done`, `blocked`, unknown and a failed fetch read
  as item 4 says, with nothing handed over on a state whose readiness is
  unknown; a turn's end taken only from herdr's change from `working` to
  `idle` or `done` of that binding; after `working`, a change to `blocked`
  or unknown without `idle` or `done` keeping the hand-off open, a later
  `idle` or `done` from there ending the turn, and a change to closed
  ending the hand-off with its notice listed; a compact SessionStart not making a
  session waiting; a SessionStart with `agent_id`, an older binding or a
  late event never changing a parent or newer session; the signal hook
  registered on SessionStart only for both runtimes, reading no prompt
  text and printing nothing, and no signal hook rendered on
  UserPromptSubmit, PreToolUse, PostToolUse, Stop, StopFailure or
  SessionEnd, the waiter being the only Supervisor hook on Stop, with
  `harness/config/surfaces.toml` unchanged; a reused pane name and a
  reused pid each told apart, with closed and unknown never confused;
- origin-only delivery with several repositories and sessions, the fallback
  queue and a changed directory or branch, with no main-only rule left; the
  legacy set fixed once and kept across restarts, a new record without
  origin never broadcast even under a migration race, and a session-only
  legacy record given a runtime only when its origin is shown;
- detected, attempted, confirmed and resolved kept apart, with resolution
  only from a queue answer or withdrawal; stale reasons kept and only
  unconfirmed stale records presented; bare results never named;
- notices A and B of one session handled one at a time, one reaction never
  confirming an unsent B, and other sessions never held up; B not handed
  over while A waits for or runs its one repeat after a turn without `show`
  or a wake fault; B not handed over while A, stopped at the usage limit,
  waits for its reset time, including a reset-time read still at the limit,
  and handed over only after A's reset-time hand-off is settled; a
  `nothing_sent` for A freeing the slot at once, with A
  tried again only on an item 10 trigger; a backup attempt
  allowed during a routine one, and a duplicate hook or one attempt never
  carried out twice;
- a send result alone never confirmed; for Claude Code and Codex, in an
  owner-operated session and in a worker alike, and for routine and backup
  attempts alike, a notice confirmed only by a `show` of its key tied to
  the same session and binding after the send, the tie made by a `show`
  whose parent-process chain reaches the registered runtime pid with its
  start time, and a `show` whose chain does not, or matches the pid with
  another start time, never confirming, whatever identity it reports;
  the chain walked by the Supervisor from the process table while `show`
  waits for its reply, a parent chain, pid or start time reported by
  `show` never used, and a `show` use left in the inbox while the
  Supervisor was down never confirming; `show` printing the request
  and reporting its use without writing the registry; herdr `working`
  alone, a turn ending, a `show` of another key, from another session, an
  older binding or from before the send never confirming it; a turn that
  ends without `show`, or a wake fault, with usage not at the limit or
  unreadable followed by exactly one repeat hand-off with the same text, and
  the repeat's turn again ending without `show` recording the notice as not acted, listed, and not handed over
  again by the routine route; no stop ever refused and no `block` output
  from any hook;
- a wake fault when neither `show` nor herdr `working` comes within 60
  watched seconds, none when `working` was seen even if the turn runs long,
  for Claude Code and Codex alike, a turn too short for any `working` to be
  observed and with no `show` recorded as a wake fault and listed, a wake
  fault whose usage read is not the limit followed by the one repeat it
  shares with a turn that ended without `show`, a wake fault whose usage
  read is the limit recorded as stopped at the usage limit instead, with no
  wake fault, the repeat not used up and one hand-off at the reset time, a
  repeat that is again a wake fault given no
  further repeat, time while the Supervisor and herdr were stopped not
  counted toward the 60 seconds, the herdr status subscription and a fresh
  herdr fetch taken up in the reconciliation after a restart, and a later
  tied `show` or `working` clearing a fault; no retry from time passing, the
  same idle or a fault being recorded beyond that one repeat, and each
  allowed trigger handled once; a
  new notice B never resending a failed A, while A is kept;
- the route table of item 8: an owner-operated Claude Code session (main
  and `open_session.py`) woken only through the waiter file and never sent
  `herdr agent prompt`, `send-keys` or typed text; a herdr-ops Claude
  worker woken only with `herdr agent prompt` to its checked agent, a
  replaced target sent nothing and `agent_blocked` recorded as
  `nothing_sent`; a Codex worker woken with `codex queue --thread` on its
  recorded thread, never through the app-server, with the argv returned by
  `client.py`'s new builder, called with a codex build that is neither
  `TESTED_VERSION` nor admitted, the builder never calling `check_version`
  and refusing an empty thread id, `queue_argv` still refusing an untested,
  unadmitted build, and a worker with no thread recorded as
  `nothing_sent`; a failed route never switching to another;
- a usage read before every wake through stand-in usage parts of both
  runtimes returning the shared structure: a read taken as the limit only
  with a window at 100% whose reset time was read, and a window at 100%
  with no reset time, a reset time with an unreadable rate, a rate below
  100% or a runtime's limit-reached report alone not taken as the limit,
  the same rule before a wake, after a turn without `show` and after a
  wake fault; a 5-hour window and a weekly window at 100% each taken as the
  limit; with several windows the reset time of the one at 100% used,
  and with two or more at 100% the latest; at the limit nothing sent, the
  session listed as waiting at the usage limit and no fault recorded, one
  try at that reset time after a fresh read and none before it, a read at
  that reset time still at the limit sending nothing and waiting for the
  new reset time it gives, then trying once more there, a reset time whose
  read is not the limit handing over at once to a waiting session, waiting
  for a working session's response to end, waiting on `blocked` or unknown
  and only listing for a closed one, an
  unreadable usage or one not at the limit letting the wake go ahead; `usage_claude.py` building
  only `claude -p "/usage"` with no `--resume` or session, `usage_codex.py`
  calling only `account/rateLimits/read` with its argv from `client.py`'s
  builder, which never calls `check_version`, and a read reporting a model
  turn or cost recorded as a usage-part fault; a turn that ends without
  `show` whose usage read is the limit recorded as stopped at the usage
  limit, neither a wake fault nor not acted nor using up the one repeat,
  and handed over again once at that reset time after a fresh read; no `StopFailure` hook used;
- the hand-off text naming the Supervisor, this session as the admitting
  session only when the record carries it as origin and never for a
  legacy record with no `session`, the notice key, type and recipient, the
  `show` command for that key to run in this turn, and the action after it
  for an owner recipient and for a session or controller recipient,
  saying it is neither a message to ignore nor the owner's prompt, saying
  as a condition that if it arrives inside a "Stop hook blocking error"
  frame it is a request and not an error, never stating that it came in
  that frame, from a hook or as an error, and the same text passed by
  every part, the repeat and the backup;
- the waiter armed on SessionStart and on every Stop, exiting 0 at once when
  its session's waiter lock is held, exiting 2 with the file's content only
  when a file addressed to its own session comes, reading no registry, and
  rendered by `scripts/render_harness.py` as an `asyncRewake` Claude Code
  hook with a long timeout, while `asyncRewake` on a Codex event is
  refused; a waiting owner-operated session whose waiter lock is not held
  recorded and listed as a waiter fault and given no file, and no waiter
  fault coming from elapsed time alone;
- a part reporting nothing sent, a wake fault and a waiter fault each
  listing the session as one the Supervisor cannot wake, while its notice is
  still presented on its next input, and a later wake followed by `show` or
  herdr `working` clearing it;
- a hook that does not run still leaving herdr watching, a missing identity
  or backup listed, and the inbox written while the Supervisor was down taken
  up on recovery; after a restart, stored working never trusted without a
  fresh herdr and file read, and a new agent found again;
- crashes injected before, during and after a dispatch and before a
  confirmation is stored, with no notice lost, no false confirmation and no
  changed destination;
- a closed origin listed only, managed again only when the owner resumes the
  same session, and never forwarded to another session;
- a queue found within 60 s with change notifications dropped, and recovery
  from a duplicate observation, a partial write and an unreadable file;
  heartbeat apart from progress, the 15-minute suspicion, owner waits,
  infrastructure holds and herdr-ops' own verdicts not judged twice;
- audit output for running, stopped and not answering, orphaned lanes,
  invalid origins and wake, waiter and observation faults;
- no transcript path opened and no prompt or reply read; no new AI session, outside
  `claude -p --resume` or Agent SDK turn, `claude -p` with any prompt but
  `/usage`, app-server call other than `account/rateLimits/read`,
  app-server `turn/start`, approval, kill or network probe.
Create `tests/test_supervisor_integration.py`. It starts the real Supervisor
as a subprocess with a local stand-in for herdr and the wake parts and real
files, and checks that it starts, keeps running, finds a queue change both
by an immediate event and by reconciliation after a dropped notification,
calls a wake part, answers audit, survives an abnormal exit and recovers
from the same state directory with an attempt in progress kept, and that a
send left waiting does not stop queue detection or audit for other
sessions. It starts no real AI session.
Create `tests/test_supervisor_launchd.py`. On macOS, with a unique test
label, a temporary state directory and stand-in wake parts, it loads the
generated plist as an isolated job in the user's launchd domain, never
touching the real label, queue or registry; checks the launch agent's
placement, `RunAtLoad`, `KeepAlive` on abnormal exit, program path and state
directory; that bootstrap starts the process, that killing it brings a
restart with a new start time and that audit follows; and always removes
the job. Login start is checked through placement, settings and the start
on load; a real logout and login is not claimed unless it was done. Off
macOS it says it cannot run, and a skip is never counted as the resident
behaviour checked.
These tests use stand-in wake parts and do not show that a real idle
session wakes.

## Owned paths

- `.agent-harness.json`
- `AGENTS.md`
- `README.md`
- `WINDOWS.md`
- `_dev/demo/stage3-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/README.md`
- `_dev/measure/2026-08-12-seats-first-real-panel/briefs.json`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `_dev/skill-policy-handoff.md`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-012844.md`
- `docs/failures/f-ah-20261005-013018.md`
- `docs/failures/f-ah-20261005-013019.md`
- `docs/failures/f-ah-20261005-013020.md`
- `docs/failures/f-ah-20261005-153841.md`
- `docs/failures/f-ah-20261005-153842.md`
- `docs/failures/f-ah-20261006-212551.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261009-161132.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-135301.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-160118.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261021-172152.md`
- `docs/failures/f-ah-20261021-194815.md`
- `docs/failures/f-ah-20261021-201356.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-133059.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261024-143010.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-182101.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-021734.md`
- `docs/failures/f-ah-20261026-030330.md`
- `docs/failures/f-ah-20261026-030544.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-130034.md`
- `docs/failures/f-ah-20261026-130149.md`
- `docs/failures/f-ah-20261026-132650.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-200529.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-030049.md`
- `docs/failures/f-ah-20261027-180736.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-025721.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-031940.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261028-194516.md`
- `docs/failures/f-ah-20261028-205112.md`
- `docs/failures/f-ah-20261028-205649.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261029-014104.md`
- `docs/failures/f-ah-20261029-020106.md`
- `docs/failures/f-ah-20261029-150830.md`
- `docs/failures/f-ah-20261031-021030.md`
- `docs/failures/f-ah-20261031-021031.md`
- `docs/failures/f-ah-20261031-021032.md`
- `docs/failures/f-ah-20261031-040358.md`
- `docs/failures/f-ah-20261102-123436.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261103-225058.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/failures/f-ah-20261105-124447.md`
- `docs/failures/f-ah-20261105-125945.md`
- `docs/failures/f-ah-20261105-135020.md`
- `docs/failures/f-ah-20261105-135632.md`
- `docs/failures/f-ah-20261105-142423.md`
- `docs/failures/f-ah-20261105-151406.md`
- `docs/failures/f-ah-20261106-021836.md`
- `docs/failures/f-ah-20261107-023547.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/agent-supervisor.plist`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/config/infrastructure-monitor.plist`
- `harness/config/settings.toml`
- `harness/config/surfaces.toml`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/render_guard.py`
- `harness/hooks/spec_guard.py`
- `harness/hooks/supervisor_signal.py`
- `harness/hooks/supervisor_waiter.py`
- `harness/infrastructure/monitor.py`
- `harness/supervisor/supervisor.py`
- `harness/supervisor/usage_claude.py`
- `harness/supervisor/wake_codex.py`
- `harness/supervisor/wake_herdr.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks/pre-commit`
- `scripts/harnessctl.py`
- `scripts/hook_probe.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/open_session.py`
- `scripts/render_harness.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/deadcode/scripts/deadcode.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/contract-0.9.0.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/operations.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/mid-task-restart.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/read-next-full.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_delegation.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/scripts/collect.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_supervisor.py`
- `tests/test_supervisor_integration.py`
- `tests/test_supervisor_launchd.py`
- `tests/test_todo_idea.py`

Derived by `scripts/todo_v3.py admit`.

## Acceptance

`RUN_SUPERVISOR_LAUNCHD_TEST=1 python3 -m pytest -q tests/test_supervisor.py tests/test_supervisor_integration.py tests/test_supervisor_launchd.py`

## Non-goals

- Restarting a lost agent automatically.
- An AI agent or a model reading the screen or conversation text to judge
  state; a new adapter for every runtime or a branch per model.
- Rebuilding the meaning of unregistered background processes.
- Proving a notice was read or understood.
- Sending `herdr agent prompt`, `send-keys` or typed text to a session the
  owner operates (owner: 「私が開いている会話は asyncRewake で起こす。」).
- Switching to another route on its own after a route fails.
- Watching while the Mac sleeps or no user is logged in.
- Changing review, landing or owner approval.
- Waking a session again at a fixed interval (owner: 「決まった間隔で起こし直さない。」).
- Running a turn in any session from outside with `claude -p --resume` or
  the Agent SDK (owner: 「claude -p --resume と Agent SDK は使わない。」), or
  using `claude -p` for anything but reading `/usage`.
- Starting Codex sessions through the app-server or waking them with its
  `turn/start`; that is the next candidate only if `codex queue` stops
  waking (owner: 「app-server の turn/start は codex queue が動かなくなったときの次の候補とする。」).
  The app-server is used only to read usage.
- Refusing any stop, Claude Code or Codex (owner:
  「Stop フックで止まるのを拒むのはやめる。」), reading notice keys or any
  other text from a prompt (owner:
  「UserPromptSubmit の入力文から notice key を読むのはやめる。」), and a
  `StopFailure` hook (owner: 「StopFailure は使わず、surfaces.toml は変えない。」).
- Supervisor hooks on Claude Code events other than the SessionStart
  registration, the `asyncRewake` waiter and the backup hook (owner:
  「Claude Code のフックは SessionStart での登録、asyncRewake の待機フック、予備のフックだけにする。」).
- A live check of a wake part, or admitting a Claude Code or codex build,
  before acceptance (owner: 「部品ごとの事前の確認や版の受け入れは求めない。」).
- Changing `harness/config/surfaces.toml` for either surface (owner:
  「surfaces.toml は変えない。」).
- Telling any session other than the origin, including sessions on main in
  the same repository, about an orphaned lane or notice.
- A rule for a usage read whose window at 100% has a reset time not later
  than the read, at a reset time or at any other read; the owner treats
  that case as one that does not occur (owner:
  「考えなくてよい例外とする。この Spec ではこの場面に決まりを置かず」).
- A five-minute unacknowledged-notice report or a fifteen-minute
  unresolved-notice report (owner: 「これは考えなくていい」「消す。」).
- chatgpt-app, done apart (owner, 2026-10-29: 「chatgpt appは別の部分としてやる.」),
  and keeping, adding or referencing a TODO row for the 2026-10-28 request
  to use the same idea there (「todoにやると残しておいてほしい」) (owner,
  2026-11-06: 「15 の「chatgpt-app の要望を TODO の行として残す」項目は、この Spec から外す。」).

## Execution notes

Owned paths re-derived on readmission: A resident Supervisor that watches agents through herdr and delivers each notice to its origin session

- 2026-11-07: Implemented the resident SQLite registry, durable fact inbox, herdr observation and recovery, origin-only delivery, serialized handoffs and usage holds, runtime wake and usage parts, registration and backup hooks, start-path registration, launchd template and audit/show commands. Acceptance: 46 passed with the isolated launchd bootstrap/crash/restart check enabled; final unit rerun: 38 passed. Real idle runtime wakes and logout/login were not tested. The production job is not installed by this lane. Focused failure records: f-ah-20261107-153626, -153627, -153628, -153854 and -153855. New guards have RED/GREEN evidence in tests/EVIDENCE.jsonl.
- 2026-11-10: The 2026-11-07 counts predate later guards. Acceptance on this tree, with the isolated launchd check enabled: 69 passed (tests/test_supervisor.py, tests/test_supervisor_integration.py, tests/test_supervisor_launchd.py). Registered work processes are now followed (a vanished one is recorded, never taken as done), and audit-only histories and old dedup ids are bounded.
