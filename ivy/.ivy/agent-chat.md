
## you
できるだけ、普段通りの動きをして欲しいんですよね。　つまり私（user）がまるでプロンプトを入力し、出力を出す普段の感じ。というか出力が終わったとこをtriggerにできないのかな？質問というのをプロンプトに入れているとどうしても普段の動きができないじゃん？

## agent
刺し4つ受けて畳んだ。核は自由記述の一点だと受け取った ── 「worker を普段の Claude のように動かしたい。プロンプトに『質問(ask)』という protocol を入れると普段の動きが壊れる。出力が終わった所を trigger にできないか」。

答え: できる。土台は既にある。ADE は worker の状態を claude agents --json(working/idle)で見ている ── worker のターンが終わって idle に落ちた瞬間 = 『出力が終わった所』を main は検知できる。今はそれを使わず、preamble で worker に『終わったら worker_done を送れ・詰まったら ask を呼べ』と protocol 動作を明示させている。これが『普段の動きが壊れる』の正体。

提案する再設計:
- trigger を idle に寄せる: worker は普通の Claude として task を受け、出力してターンを終えるだけ。main が idle を検知し、その worktree の diff と最後の出力を読んで判断する(adopt / 追加指示 / 出力中の質問に答える)。doctrine の『回収=diff 現物読み』と地続き。
- 刺した『質問(ask/escalate)』clause は撤去に賛成。worker は詰まりを普通の文で出力の最後に書くだけ、main が idle+その出力を読んで捌く。専用の ask 動詞は要らなくなる。
- 残す最小 preamble: 『隔離 worktree に居る』『生きている localhost サービスを kill しない(安全線)』── これは普通の Claude が知りようがない文脈と安全線で、protocol ではないので残す。
- 迷う2つ(commit・検証): 普段の Claude は必要なら commit も検証もする、が君の筋。ただし成果を main が adopt する都合上『意味単位で commit しておいてくれると拾いやすい』実利はある。preamble から外して task 個別の指示へ回すか、1行の軽い添えにするか ── どちらでも回る。ここだけ君の決めが欲しい。

機構の変更点: worker_done の明示送信 → main が transcript+diff を読む / ask+gate(watch_gates.sh)→ worker idle を見張る idle-watcher に置換。preamble は『文脈+安全線』だけに痩せる。

worker-preamble.md 本体はまだ書き換えていない ── ADE の完了/質問機構の設計変更で、直近 commit で入れたばかりの所でもあるから、方向(idle-trigger + protocol 撤去)を君が是とするかを先に確認したい。是なら preamble を痩せさせ、idle-watcher を足す所まで一気にやる。

## you
OK.やってください。

## agent
やった(commit cb6ffd5)。worker から完了/質問の protocol を全撤去し、ターンの終わりそのものを完了信号にした。

変えたもの:
- worker-preamble.md を4行に痩せた。残したのは worker が知りようがない文脈と安全線だけ ── 隔離 worktree に居て commit もそこ・元 repo には書かない・CLAUDE.md を読んで自分で計画、と、生きたサービスを kill しない/外部依存を持ち込まない/vendor は読取のみ。撤去 = worker_done 送信・ask 呼び出し・10分 yolo・commit/検証 nagging・{TASK_ID}。
- 完了検知は新 hook 無しで済んだ。Claude Code の Stop hook が worker を 'waiting' にする ── これが『出力が終わった所』。watch_idle.sh(watch_gates と入れ替え)が state を poll して、新たに waiting へ落ちた worker で main を起こす。
- 起きた main は worker の transcript(会話)と worktree 差分を読んで三択で捌く: 採る(adopt)/ 追加で頼む(steer)/ 出力の最後に書かれた詰まり・質問に答える。

doc も同 commit で全部揃えた(SKILL.md・CLAUDE.md・STATUS.md・decisions・この preamble の logic view の散文)。view も rebake 済みで、逐語ブロックは新しい4行の preamble を映してる。

君の刺した commit・検証の2つは preamble の nagging としては外した(普段の Claude は必要ならやる)。commit の在り処=worktree だけは文脈として1文に残してある。もし『意味単位で commit してくれ』の軽い1行は欲しい、と思ったら言って ── 足す。

実射(実際に worker を配って、ターンを終える→watch_idle が起きる→main が拾う、の1周)は次に仕事を配る時に通す。今は e2e green・view 200・watcher 2本生存まで。
