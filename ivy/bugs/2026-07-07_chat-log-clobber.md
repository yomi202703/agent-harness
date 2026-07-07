# チャットログが乱れる/取りこぼす ── read-modify-write と agent の丸ごと書き換え

症状: agent-chat.md のメッセージ順が崩れ、同じ発話が重複。並行(人の送信 + agent の追記)で発話が消えることも。

原因: 2つ。
1. 送信が read-modify-write ── ブラウザが現内容を読み『## you\n<msg>』を足して /save で全体を上書き。base_sha 楽観ロックが競合を 409 で弾くが、その時メッセージは黙って消える。また古い版に足すと順序が崩れる。
2. agent(私)がログを Write で丸ごと書き直した ── 「順序を整える」ためにやったが、これがまさに append-only 違反。過去を書き換えると並行書き込みと衝突し履歴が壊れる。

修正: チャットログを追記のみに。POST /api/chatappend が ROOT の .md を "a" モードで開き『\n## <role>\n<text>\n』を足す(read-modify-write なし・楽観ロックなし・取りこぼしなし)。ブラウザ送信をこれに変更。agent も末尾追記のみ(Write で全体書き換えしない)。SKILL.md に明記。

ガード/教訓: 追記される会話ログ・イベントログは append-only にする。read-modify-write で全体を上書きすると並行書き込みで発話が消える。「整えるため」に過去を書き換えたくなっても、append-only の面ではやらない ── 順序は追記の順で決まる。decisions.md が append-only なのと同じ理由。
