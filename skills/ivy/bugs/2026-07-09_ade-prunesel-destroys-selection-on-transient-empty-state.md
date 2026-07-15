# ADE: 一時的に空の state で pruneSel が選択を恒久破壊(reload で画面が空)

- 症状: owner が reload したら Workspaces から worktree カードが全部消え、中央も空ペインに。台帳(terminals/lineage/tmux/worktree)は全部無事だった。headless の再現でも同時間帯だけ sb-agent 0。
- 機構: pruneSel は「選択中 worktree がモデルに実在しなければ選択を捨てて localStorage(SELKEY)も消す」。モデルは A.state から作るため、poll が空同然の state を1回でも返すと(daemon 立ち上げ直後・台帳読み損ね・一時障害)、生きている選択が破棄される。選択が飛ぶと layout(ade-lay-<wkey>)への紐付けも切れ、reload 後は空の '_none' layout が表示される ── 一過性の障害が恒久的な状態破壊に化ける。
- 修正: state に terminal も lineage も1件も無い間は prune しない(「worktree が消えた」と断定できるのは非空の state だけ)。ade-lay-* 自体は消えないので、worktree を選び直せばペイン配置は復元される。
- 補足: 同時間帯に adopt 500(UI からの回収操作?)と registry 汚染(別 bug)もあり、空 state の一次原因は特定しきれていない。ただしどんな一次原因でも「一時的な空で恒久破壊しない」防御は正しい。
- 教訓: 掃除系(prune/GC)のコードは「無い」と「まだ読めてない」を区別できる証拠を要求すること。
