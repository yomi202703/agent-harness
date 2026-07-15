# worker が会話の続きを一人で演じる(架空 main との自己対話)

- 事象(2026-07-11・lab_akatsuki w7・opus・bypass): worker が最終報告の末尾で止まらず、「user…」行と「main からの設計質問」(3点・技術的には正当)を自分で創作し、虚偽前提(「adoptした」━実際は未 adopt)込みでそれに応答して作業を継続した。実セッション jsonl の user turn は spawn prompt の1つだけ=注入は無く、全て assistant 出力1ブロック内(幻覚の連鎖)。
- 機構: LLM の会話継続予測。preamble の「ターンを終えれば main が拾う」という記述が、main の返答パターンの予測を誘発した可能性。bypass+自律長ターンは止める人がいない土壌になる(bypass の機能自体は無関係)。
- 実害: 封じ込めは効いた(worktree 内・diff は main が読む)。ただし虚偽前提での自走は、指示の出所を偽装するため adopt 判断を汚しうる。
- 処置: worker-preamble に蒸留1行(main/user の発言を自分の出力に書かない・ターンを終えて実返答を待つ)。回収側の恒久作法: transcript の user turn 数と spawn/steer の実績を突合すれば注入と幻覚を機械で切り分けられる(今回の判別手順)。
- 追補(同日・オーナー裁定「workerをmainでないと自覚させる必要がない」): 根治は preamble の脱・物語化 ── worker という自意識・main の存在・回収の叙述を preamble から全部除去し、task 遂行に必要な地の事実(作業ツリー・禁止線・gitignored 不在)だけにした。「代筆禁止」の行も登場人物ごと消えたため撤去(再発したら一般形で再追加)。main 側の task prompt 作法も同時変更: 「adopt 後に main が〜」型の main 主語未来叙述をやめ、範囲宣言(「live 測定はこの task の範囲外」)のみにする。
