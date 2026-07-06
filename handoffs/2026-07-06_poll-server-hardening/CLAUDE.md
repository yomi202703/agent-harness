# CLAUDE.md — task scope (poll/server 機構の堅牢化)

このディレクトリは1つの作業ストリームのスコープ。四役 governance を task scope で回す。

ピックアップ: このディレクトリへのパスが渡されたら cold で拾う ── `foundation.md`(会話にしか無かった branch-point 文脈)→ `TODO.md`(do / output path / Active)を読み、実行し、`STATUS.md` に現在地、判断は `decisions.md`(親の `throughline/_dev/decisions.md` へ集約してよい)。

四役:
- TODO = 次の実行キュー(Active / Deferred の2状態・Deferred は unblock トリガを明記)。
- STATUS = 現在地スナップショット(毎セッション書き直し・無ければ作る)。
- decisions = なぜその選択をしたかの追記台帳。
- archive = 凍結参照。

スコープ厳守: これは P0(server/poll 堅牢化)のみ。readonly廃止=b / anchor-bias緩和 / reviewserver廃止 / 新app / IDEレイアウト などは P1/P2 で、このストリームでは実装しない(foundation.md「スコープは狭い」)。
