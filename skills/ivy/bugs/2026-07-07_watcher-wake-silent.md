# 2026-07-07 watcher の exit が session に通知されず poll が沈黙

## 症状
- owner が dogfooding の木に13件刺して送信。strikes には 2425 bytes 届いた(送信経路は健全)のに agent が起きない。owner「poll が反応していない」。

## 原因
- 横断 strikes watcher を `nohup sh -c '...' &` で切り離して起動していた。ループは設計どおり非空検知で exit したが、切り離したプロセスの exit を session に届ける経路が存在しない ── 「exit=起床」の起こす側の配線が最初から無かった。監視は動き、通知だけが常に沈黙する構造。
- 起動直後の生存確認(ps)は通るため、焼き検証では検出できない。壊れるのは最初の送信時のみ。

## 修正
- watcher は harness 追跡の background task(Bash run_in_background)として起動する。追跡された task の exit は agent への通知になる。nohup 切り離しは禁止。
- CLAUDE.md の「セッション開始時に必ず(watcher 再起動)」の手順に起動方式の指定を追記。

## 再発ガード
- 恒久解は fold-worker 化(TODO P0): 起床先を session でなく使い捨て worker にすれば「session に通知する」という壊れやすい配線自体が消える。
- それまでの検証手順: watcher を立てたら、テスト用に strikes へ1バイト書いて通知が届くことを1回確認してから空に戻す(起動直後の ps 生存確認では不足)。
