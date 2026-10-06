# 計画: 全 repo 共有の transport(fleet git remote + personal データの sync)

問い木: `_dev/archive/grill/second-machine-transport.md`(2026-07-16 決着)。判断の記録: `_dev/archive/decisions/2026-07-16-transport-selection.md`。2026-07-16 に owner の指示でスコープを agent-harness 単体から ~/Projects のほぼ全 repo へ拡大。

## 目的

~/Projects の全 repo を「基本的に共有する前提」に置く。既定の行き先は GitHub private。個人データを含む repo だけは常時稼働 desktop 上の bare git repo(Tailscale 経由 SSH)に置き、第三者サーバーを経由させない。どの repo も正本が Mac 1台のディスクに閉じない状態にする。

## routing(2026-07-16 棚卸し)

既定 = GitHub private。個人データ線に触れる repo だけ desktop 行き。tracked 実体は全 repo 軽量(agent-harness ですら 3.4MB。見かけの巨大さは ignore 済み build 生成物と .venv)。

マシン構成(owner 確定 2026-07-16): 常時稼働 desktop = Windows(server 役)。残り2台は MacBook(mac-main = この Mac と、もう1台)。WINDOWS.md の W1(Windows 実機検証)の実機は desktop がそれに当たる。

- GitHub private(新規作成): agent-harness / tabby-claude-status / 産業関係論_試行問題集(git init から)
- GitHub/Bitbucket 済み(衛生のみ): consult-cockpit(同期済み) / mcp_v2(同期済み) / lab_akatsuki_pipeline(ahead 2 → push) / ai-wiki-skill(ahead 16, behind 19 の分岐 → 独立ステップで reconcile)
- desktop 行き(個人データ線): ~/personal-ops(行動データの蒸留) / personal-recommender(owner の行動モデルの設計 doc) / recall(個人文書 corpus) / pdftomd(2026-07-16 再 routing: gate が第三者講師名義の講義スライドと受講文字起こしを検出。除去すると repo が空になるため plan の再 routing 分岐を適用)
- 除外: なし(参照 clone は処分済み)

## 触ってはいけない線

- credential・secret・token を repo に入れない。初回 push 前に必ず走査し、検出したら push を止める。
- raw evidence(`~/.local/share/personal-ops-*`)は sync しない。machine-local 固定。
- pull は fast-forward-only。working tree の双方向ファイル同期を持ち込まない(ADR portable-reconcile)。
- mac-main の live install(~/.claude)を壊さない。
- 個人データ線の repo の平文内容(ファイル名含む)を第三者サーバーに置かない。
- 他セッションの未 commit 変更(dirty files)を勝手に commit しない。push するのは commit 済み履歴だけ。

## 受け入れ基準(目に見える形で)

- ~/Projects の全 repo が remote を持ち、`git status -sb` で ahead 0(dirty は owner の WIP として残ってよい)。
- 宅外ネットワークから desktop の bare repo へ push/pull が通る。
- fresh clone で agent-harness の `render_harness.py` が通る。
- どの初回 push も secret 走査を通過している。

## 段階

### Phase 1: GitHub private への一括新設(今すぐ・Mac だけで完結)

- すること: 対象4 repo(agent-harness / tabby-claude-status / pdftomd / 産業関係論_試行問題集。後2者は `git init` + 初回 commit から)。各 repo で secret/PII 走査 → `gh repo create <name> --private --source . --push`。
- 確かめ方: 各 repo `git status -sb` で ahead 0。agent-harness は fresh clone で render 確認。
- うまくいかない時の代替: gh 作成失敗 → web で空 repo + remote add + push。名前衝突 → `<name>-canonical`。走査で secret/個人文書が出た → その repo は push を止めて desktop 行きに再 routing(条件: 履歴からの除去が一手で済まない時)。

### Phase 2: 既 remote repo の衛生

- すること: lab_akatsuki_pipeline の ahead 2 を push。ai-wiki-skill の分岐(local 16 / origin 19)は履歴を読み、両側の由来が分かる形で reconcile(origin 側の 19 がどの環境からの push か確認 → rebase か merge を選ぶ)。
- 確かめ方: 4 repo とも ahead 0 / behind 0。
- うまくいかない時の代替: ai-wiki の reconcile で内容の取捨に owner の判断が要る衝突が出た(条件: 同一ファイルの実質衝突が1件でも出た時)→ そこで止めて衝突一覧を owner に出す(関門)。それ以外は自分で reconcile してよい(git 履歴は戻せる)。

### Phase 3: Tailscale で Mac と desktop を同じ tailnet に(owner の手が要る)

- すること: Mac に Tailscale 導入(`brew install --cask tailscale` か App Store 版)、desktop にも導入し同一アカウントでログイン(対話認証は owner。このセッションなら `! tailscale up` 方式)。
- 確かめ方: Mac から `tailscale ping <desktop>`、宅外からも同様。
- うまくいかない時の代替: Tailscale 不可(アカウント方針・ネットワーク制約が見えた時)→ 個人データ線の repo も GitHub private + git-remote-gcrypt(パスまで全暗号化。GPG 鍵運用が増える)。それも不可 → 宅内 SSH のみ + 宅外は commit を貯める(宅外要件を owner が明示的に取り下げた時のみ)。

### Phase 4: Windows desktop に bare repo 置き場を作り、個人データ線の4 repo を接続

- すること: desktop(Windows)で OpenSSH Server を有効化(設定 > オプション機能。Git for Windows も導入)し、置き場(例 `C:\git\`)に `git init --bare <name>.git` を personal-ops / personal-recommender / recall / pdftomd の4本分。Mac 側は personal-ops / recall / pdftomd を `git init` + 初回 commit(recall は .venv / .rank_cache を ignore してから)、personal-recommender は既 repo。各 remote を `ssh://<desktop-tailnet-name>/C:/git/<name>.git` 形式に設定して push。
- 確かめ方: 各 repo round-trip(Mac で編集→push、desktop 側 clone で pull して一致)。宅外ネットワークからも push が通る。
- うまくいかない時の代替: Windows の OpenSSH + bare repo の経路が立たない(パス形式や shell の相性で round-trip が通らない時)→ Syncthing p2p に切替(Windows client は成熟しており、自宅機材のみの線は維持される)。merge 衝突が常態化(手動解決が週1超)→ その repo だけ Syncthing 化。

### Phase 5: transport としての2台目検証

- すること: 2台目 MacBook で agent-harness を clone し `render_harness.py` → `doctor --source-only` → `install --dry-run`(macOS どうしなので W1 の注意は不要)。desktop が Windows と確定したことで W1(Windows 実機検証)の実機は desktop になった ── desktop に Claude Code/Codex を入れると owner が決めた時に、WINDOWS.md の手順(py 読み替え、machine overlay 追加)で実施する。
- lab_akatsuki を2台目で使う場合の3点セット(2026-07-16 追記): (1) Bitbucket から clone、(2) `_data/`(顧客 PII、40MB)は git に乗せず Tailscale 経由 rsync で直接注入(平文 zip の handoff は tailnet 不通時の代替)、(3) pre-push leak-check hook は clone に付いてこないので rika-chan canonical(--diff-filter=d 修正済み)から入れ直す。
- うまくいかない時の代替(3点セット): tailnet 不通 → `scripts/make_handoff_zip.sh` の zip 手渡し(平文 PII 入りのため媒体の扱いに注意、と script 自身が警告する)。
- 確かめ方: doctor pass、`sync pull` が ff-only で動く。
- うまくいかない時の代替: desktop に dev 環境が無い → Mac 上の isolated-HOME で fresh-clone 検証に置換、実機検証は W1 と一緒に deferred。

### Phase 6: 記録と TODO の切り出し

- すること: STATUS を「全 repo remote あり」に書き直し、TODO の P1 を未消化 phase に差し替え。routing 表の確定を decisions へ追記。personal-ops package 側 Deferred のトリガー成立を反映。
- 確かめ方: STATUS/TODO/decisions が矛盾なく現状を指す。

## Deferred(トリガー付き)

- 個人データ線 repo の offsite 複製(暗号化 bundle を GitHub private へ定期 push)[owner が「家一軒消失で desktop 系 repo も失う」リスクを潰すと決めた時。持ち歩く Mac の clone が当面の複製]
- GitHub 側 repo の desktop mirror(fleet 全体の二重化)[owner が GitHub 依存を減らすと決めた時]
