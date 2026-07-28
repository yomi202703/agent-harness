# 問い木: Tabby から cmux への移行

状態: 決着。計画は `_dev/plan/cmux-migration.md`。

## 読み合わせ(訂正だけください・答え不要)

私はこの要望をこう受け取りました。違っていたら直してください。

- 欲しいのは「Tabby でやっていたことを cmux でも失わないこと」であって、Tabby の実装を移植することではない。同じ結果が別の手段で出るなら、自作プラグインは捨ててよい。
- 今日いきなり Tabby をアンインストールしたいわけではない。しばらく並行で使って、良ければ寄せる。
- 2日前に Tabby 統合を repo に入れたばかりですが、それは「もう引き返せない」理由には数えません。入れた分は git 履歴に残るので、退役は書き戻せます。

## 関門: そもそもやるべきか

やるべき、と見ています(これは私の見立てです)。

生む変化: 注意インジケータと日本語 IME 修正が、自作コードゼロで手に入る。

根拠(コードで確かめた事実):
- 自作プラグインは合計 1119 行。うち 847 行がインジケータ本体1つ。
- その1つのために `docs/bugs/` に不具合記録が19本ある(グロー全ペイン誤点灯、ペイン識別、フックのパストラバーサル、Electron の window.prompt、Cmd-D 誤動作など)。
- 3つのうち2つ(ime-fix / scroll-fix)は、機能追加ではなく Electron + xterm.js の不具合への当て木。ネイティブ実装に移れば存在理由が消える。
- cmux は注意通知(`cmux notify` と OSC 99/777)を標準機能として持ち、「そのワークスペースを見たら既読になる」まで込みで実装済み。

つまり自作分の大半は「Tabby だからやる必要があった仕事」で、資産というより負債寄りです。移行は機能追加ではなく、負債の返済になります。

やらない/小さくする代替も置いておきます: cmux は macOS 専用で、公開されて日が浅い。Tabby はいま安定して動いている。急ぐ理由は無いので、「試して駄目なら戻る」枝を計画に必ず残します。

## 決着した問い

### Q1: Windows デスクトップで Tabby を使うか

答え: 使う予定は無い / 決めていない(案B, 2026-07-19)。よって cmux が mac で通ったら Tabby 資産は repo から退役できる。復元は git 履歴と凍結済みの元 repo から可能。

## 決まったこと(自分で決めた・小さく戻せるもの)

- 3プラグインの行き先
  - tabby-ime-fix: 廃止。xterm.js の IME 不具合への当て木で、ネイティブ IME には存在しない問題。
  - tabby-scroll-fix: 廃止。そもそも他人の upstream clone で自作資産ではない。TODO の「upstream するか捨てるか」項目もこれで閉じる。
  - tabby-ivymee-claude-status: cmux の標準通知で置き換え。847 行と `~/.tabby-claude-state` のペイン pid 方式は丸ごと不要になる(cmux は通知の帰属とクリアを自前で持つ)。

- フックは残す。中身だけ差し替える。
  `harness/config/hooks.toml` の登録レーンはそのまま使い、`$HOME/.local/bin/tabby-claude-hook` の中身を `cmux notify` を叩くだけの数行に書き換えます。状態ディレクトリは廃止。
  重要: cmux の公式手順は `~/.claude/settings.json` を直接編集させますが、これに従ってはいけません。settings.json は harness が hooks.toml から生成するので、手書きは次の render で黙って消えます(hooks.toml の冒頭コメントに、まさにそれで過去に消えた記録があります)。

- フックのファイル名は当面変えない。
  `tabby-claude-hook` という名前は実態と合わなくなりますが、このパスは settings.json・harnessctl の entry・transplant・README の4箇所に焼かれています。改名は Phase 3(退役)でまとめてやる方が安全なので、Phase 1-2 では触りません。

- イベント対応の縮小。
  今は Notification/Stop で点灯、UserPromptSubmit で消灯の3イベント。cmux は「ワークスペースを見たら既読」なので消灯イベントは不要になり、点灯2つだけになる見込みです。実機で確かめて確定します。

- ターミナル設定の持ち運びは現状と同じ扱い。
  Tabby の `config.yaml` は transplant が拾って harnessctl は管理していません。cmux も同格に扱い、`~/.config/cmux/cmux.json` と `~/.config/ghostty/config` を transplant の capture 対象に足すだけにします(harnessctl の管理下には入れない)。

- Tabby はアンインストールしない。
  cmux が定着するまで並行で残します。戻せる状態を保つのが安いので。
