# ADE: タブ切替のたびに全ペインのスクロールが先頭に戻る

- 症状: 中央ペインで別タブを選択すると、chat transcript を含む全ペインのスクロール位置が一番上(chat は描画直後の位置)に飛ぶ。複数 agent 並置(sidebar DnD)導入直後に owner が発見。
- 機構: renderCenter が毎回 pane 群を DocumentFragment に退避 → ペイン木を作り直して再マウントする。要素を DOM から外した瞬間にブラウザが scrollTop/scrollLeft を 0 に戻すため、切替のたび全ペインが頭出しされる。pollChat の atBottom/keep ロジックはポーリング中の更新しか守っていなかった。
- 修正: renderCenter の退避前に、接続中の各 pane の scrollable 子孫の位置を要素プロパティ(_scpos)に記録し、再マウント後に復元。底に張り付いていた scroller(chat)は復元も底へ(幅変化で scrollHeight がずれるため)。detach 中の pane は 0 しか読めないので記録を上書きしない。
- 検証: headless Chrome CDP で owner と同じ経路(sidebar から drag → 同一グループ chat 2枚 → タブ A→B→A)を合成イベントで再現し、scrollTop=150 が維持されることを実測。sidebar 再クリック(dedup 経路)も維持。
- 教訓: 「作り直して再マウント」する描画は、スクロール・フォーカス・選択などの ephemeral DOM 状態を必ず殺す。cache で DOM を保っても detach を挟めば同じ。
