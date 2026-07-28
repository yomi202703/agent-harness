# 2台目接続の transport 選定(git remote + personal-ops sync) ── 決着済み

2026-07-16 に全問決着。計画は `_dev/plan/second-machine-transport.md`、判断の記録は `docs/decisions/2026-07-16-transport-selection.md`。

## 関門: そもそも要るか

決着: やる。正本 repo がこの Mac 1台のディスクにしか無く(remote 無し)、障害1回で Claude/Codex 環境の正本と吸収済みの全履歴を失う。docs/TODO.md の P1 であり、personal-ops 側の「2台目 dogfood」の名指しのブロッカーでもある。生まれる目に見える変化: 2台目で clone→render→install→probe が通り、正本が2箇所以上に存在する状態。

## 決まったこと

- 運ぶ物は2つで、別物として選んでよい: (1) agent-harness の git repo(secret-free 設計、テキスト中心)、(2) `~/personal-ops` の bounded derived state(1.6MB のテキスト群、まだ git 管理ではない)。raw evidence(`~/.local/share/personal-ops-*`)は設計上 machine-local 固定で sync 対象外。
- Google Drive 全共有は消えた枝: 既存 ADR(portable-reconcile 2026-07-15)が双方向ファイル同期を禁止、`.git` 内部の部分同期破損も定番の故障。bare repo を Drive に置く変種も同期の非 atomic 性で同罪。
- owner の回答(2026-07-16): 自宅 desktop は接続予定の2台目とは別の常時稼働3台目 / Mac は宅外でも push/pull したい / personal-ops は暗号化すれば第三者サーバー可 / offsite は GitHub に兼ねさせる。
- 追加の事実発見: personal-ops のアイデアディレクトリ名はアイデア本文そのもの(スラッグにアイデアの文が入る)。git-crypt はファイル内容のみ暗号化しパス名は平文のため、「git-crypt + GitHub」は owner の暗号化線を満たさない。パスまで暗号化するには git-remote-gcrypt(GPG 鍵運用が全マシンに増える)が要る。
- 結論の構図(B+C 併用):
  - agent-harness → GitHub private(gh は yomi202703 で認証済み)。zero-ops、宅外到達、offsite を自動で兼ねる。
  - personal-ops → 常時稼働 desktop の bare git repo + Tailscale 経由 SSH。第三者サーバーを経由せず、暗号化ツールの鍵運用も増やさない。Mac の clone が持ち歩かれる事実上の複製になる。gcrypt 案は「VPN 到達が用意できない場合」の代替として計画に残す。
