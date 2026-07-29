# plan: Kun Chen ADE の agent 管理層吸収(cmux 置換)

出自: superpowers:brainstorming セッション(2026-07-23)。対象は Kun Chen(ex-Meta L8)の動画「L8 Principal's Agentic Dev Environment From Scratch」(youtube 5N-okeDdIuI)と彼の公開 repo 群。字幕全文 + firstmate/herdr README を一次情報として確認済み。

## 目的(生まれる、目に見える変化)

cmux 運用の2痛みを機構で消す:

- 各 agent が何の作業をしているか見えない ── Herdr のサイドパネルが working / blocked / done を harness 非依存で常時表示し、全ペインを自分でポーリングする作業を消す。
- 複数体の agent を自分で同時管理し続ける認知負荷 ── firstmate の captain-and-crew で、話す相手を captain 1体に固定する。crewmate の起動・監視・回収は firstmate が bash watcher で行い、人間の仕事から外す。

owner の立場: 彼の環境設計(ADE 系譜)は top standard であり、自分の作業方法に合わせるのではなく自分が順応する。ただし着手は agent 管理層を先行し、Nix 土台は後段判断(owner 決定)。

## 決まったこと(brainstorming 決着)

- 吸収戦略 = agent 管理層を先行。Herdr + firstmate + treehouse + no-mistakes を今の環境に載せ cmux を置換。Nix 化は動いてから判断。
- firstmate の位置づけ = 開発作業の主入口。コードを書く/出荷する作業は captain 経由に全面移行。catchup・stream・zeitgeist 等の非開発 flow は既存 ~/.claude harness に残す。orchestrate skill は残置するが開発では firstmate 優先。
- 端末基盤 = WezTerm へ切替(導入済み・彼の公開 files repo の wezterm.lua を下敷きに最小構成)。owner の現用端末は cmux のみで Tabby 常用はなかった。
- cmux = 当面残置。firstmate 経由の実運用が2週間安定したら引退し decisions に記録。

## アーキテクチャ(5層・彼の構成そのまま)

- 端末: WezTerm。フレームレス・Lua 設定。
- 多重化: Herdr(brew install herdr・Rust 製 agent multiplexer)。各 agent に実ペイン、状態をサイドパネル表示、detach しても agent 生存、SSH reattach 可。cmux の直接置換。
- captain: firstmate(agent distro。git clone + gh auth login + そのディレクトリで Claude Code 起動、AGENTS.md が接収)。project mode は no-mistakes / direct-PR / local-only + 任意 +yolo。
- 隔離: treehouse。crewmate ごとに使い捨て git worktree。
- 品質ゲート: no-mistakes。merge/PR 前に別コンテキストの adversarial review + テスト実行。

名前付き代替と切替条件: firstmate の reference backend は tmux で herdr backend は experimental。まず herdr backend で組み、crew の起動/監視/回収のいずれかが再現性をもって壊れたら tmux backend に切替(Herdr 単体は他用途で残せる)。

## 触ってはいけない線

- leak-check の pre-commit / pre-push hook を無効化しない。no-mistakes も git 経路のゲートなので実行順と干渉を検証してから常用する。
- Agent model policy(subagent は opus/sonnet 固定・Fable NG)を crewmate にも適用する。firstmate の spawn 規約でモデル指定できるか確認し、できなければ settings 側で固定。
- 非開発 flow(catchup / stream / zeitgeist / personal-ops ほか)の動線を壊さない。~/.claude harness はそのまま。
- 彼の AGENTS.md 規則の CLAUDE.md への反映は提案ベース(owner 承認後に編集し decisions に記録)。
- cmux は検収完了まで消さない。

## 受け入れ基準(目に見える形)

1. 実タスク2本以上を captain 経由で並列実行し、owner は captain 以外と一切話さずに完了まで到達できる。
2. Herdr のサイドパネルだけで各 crew の状態(working / blocked / done)が把握でき、ペイン巡回が不要になっている。
3. no-mistakes ゲートが実際に1回以上「検知 → 修正」を通す。
4. detach / reattach 後も crew が生存している。
5. leak-check hooks が引き続き機能している(--staged / --tracked の走行確認)。
6. crewmate のモデルが opus/sonnet に固定されている。

## 段階(粗い骨子 ── 実装 plan は writing-plans で詳細化)

- Phase 1: 土台 ── WezTerm 設定(彼の files repo を下敷き)+ Herdr 導入 + tmux 互換キーバインド。cmux と並走。
- Phase 2: firstmate ── clone + gh auth 確認 + Claude Code で captain 起動。herdr backend 設定。treehouse 導入。model 固定の確認。
- Phase 3: 品質ゲート ── no-mistakes 導入。leak-check hooks との実行順検証。パイロット repo で「検知 → 修正」を1周。
- Phase 4: 検収と引退 ── 受け入れ基準の全数確認。2週間安定後に cmux 引退を decisions に記録。

## repo 作成後のドキュメントへ記載する内容(plan の作業項目ではない)

- 異種 harness crewmate の可能性: firstmate は Grok / Pi / Codex / OpenCode も crewmate にできる(Grok は co-primary 推奨)。定額 plan の CLI を crewmate に混ぜれば quota をそちらへ逃がして頭数を増やせる。経路は tmux/Herdr のペイン操縦(send-keys / capture-pane / Herdr socket API)・非対話モード(-p / exec 相当)・ACP(acpx)。owner は現時点で Grok 定額 plan 未加入のため未検証、加入時に試す。認証は事前の手動 login が前提。

## 後段バックログ(今回やらない・順応の続き ── 上の段階番号とは別物)

- Nix / nix-darwin / home-manager 化(彼の files repo 準拠)。cleanup = zap が Nix 管理外 brew を消す点は transplant 運用との衝突として要設計。
- Neovim(diff レビュー動線: oil / neogit / gitsigns / snacks)。
- gnhf(overnight オーケストレータ)、lavish-axi(HTML 計画書)、axi 系 CLI(MCP 代替の低トークン interface)、音声入力(OpenSuperWhisper)、Claude Code statusline。
- 2026-07-23 消化: Neovim(Kun 設定採用)・OpenSuperWhisper・gnhf を導入済み。statusline は現行の方が高機能につき不採用。残りは Nix(要 grill)と lavish(要ブレスト)。axi 系は firstmate の toolchain として導入済み。
- ブレスト予約(owner 発議 2026-07-23): lavish の HTML 計画書思想より、md/ascii 形式の方が owner の認知機能に合う可能性。前歴あり: 過去に ivy として同種の HTML 計画面を導入し「結局だるい」で廃止済み。つまり反証データが既にあり、後段バックログの lavish-axi は導入前提でなく「md/ascii との比較ブレスト」から入る。plan 完了後に brainstorming で扱う。

## 受け入れ結果(2026-07-23 深夜走行、証跡は dotfiles `.superpowers/sdd/progress.md` と decisions/2026-07-23-ade-firstmate-adoption)

1. 合格 ── 3タスク(README ship / 構成監査 scout / wordcount ship)を captain 経由のみで完了。crew ペインへの人間入力ゼロ。PR #1・#2 は指示どおり未 merge、scout report は data/pilot-audit/report.md(171行・一次情報接地)
2. 合格(機械側) ── herdr API が両 agent を working 状態 + タスク名付き tab で把握。サイドパネルの目視確認のみ owner に残置
3. 合格 ── wordcount ship で review が実所見2件を検知 → 修正適用 → 再 review 通過(checks-passed、PR #2)
4. 合格 ── crew 走行は全区間 client 非接続(detach 状態)で完走。herdr server 存続
5. 合格 ── leak_scan --tracked 通過(既知 template の warn 1件のみ)、agent-harness の hooks(core.hooksPath=scripts/git-hooks)無傷
6. 合格 ── 全 crew の meta に harness=claude / model=sonnet 記録、実セッション statusline でも Sonnet 確認。dispatch 設定は BOOTSTRAP_INFO で active 確認

運用知見: controller が captain の権限プロンプトを代理承認することは classifier が禁止(人間の承認が必要)。tmux から Claude TUI への Enter 単独送信は無効なことがあり、クリア+本文+Enter の一括送信が確実。

## 一次情報

- 動画字幕全文(scratchpad 取得・約7,000語)
- https://github.com/kunchenguid/firstmate (README: agent distro・captain-and-crew・backend 対応表)
- https://github.com/ogulcancelik/herdr (README: brew install・状態表示・socket API)
- https://github.com/kunchenguid/treehouse / no-mistakes / dotfiles(files repo)
