# task ledger: second-machine-transport Phase 1-2 (2026-07-16)

main = 指揮のみ。worker 実行、fresh review 後に done。

- T1 done(main 検算済: PRIVATE / ahead 0 / fresh clone render exit 0。注意: branch 名が migrate-agent-skills のまま = default branch もそれ。rename は owner 判断待ち) [sonnet]
- T2 done(main 検算済: PRIVATE / ahead 0 / dirty 4 温存。URL: github.com/yomi202703/tabby-claude-status) tabby-claude-status: secret 走査 → gh private 新設 + push(dirty 4 は触らない) [sonnet]
- T3 rerouted: pdftomd は GitHub 行き中止 → desktop 行き(worker gate が第三者講師名義の講義スライド PDF + 受講文字起こしを検出。plan の再 routing 分岐を適用、main 判断 2026-07-16)。git init は Phase 4 で desktop 接続時に実施 [sonnet]
- T4 done(main 検算済: PRIVATE / ahead 0 / initial import 7e2499e。remote 名 industrial-relations-problem-set) [sonnet]
- T5 done: owner が AskUserQuestion で「hook を根治して通す」を承認 → canonical(rika-chan reference、commit b7f1b71)と installed copy 両方に --diff-filter=d、lab は gate を正規通過して push(GATE: pass、ahead 0、dirty 8 温存)。委譲原則の例外: 承認が main の transcript にしか無く worker からは権限層に見えないため、最終実行(1行編集 + commit + push)は main が直接行った [sonnet→main]
- T6 done: owner が「分離を承認」→ 旧 origin 切り離し + github.com/yomi202703/ai-wiki-skill(PRIVATE)新設、16 commit push 済み(ahead 0)。vault(~/ai-wiki、ahead 2)は無傷。T5 と同じ理由で最終実行は main [opus→main]
- T7 done: 最終独立 review APPROVED(2026-07-16)。安全線8項目すべて pass。指摘は記録衛生4件のみで、全件 Phase 6 として処理済み(STATUS の「no remote」記述修正、TODO の完了項目除去 + branch 名 P2 化、ADR に phase 1-2 成果を追記、commit a816d09 で push 済み)。

Phase 1-2 完了(2026-07-16)。残りは Phase 3-4(owner の desktop 作業が前提)と Phase 5。

## Phase 3-4 Mac 側先行準備(2026-07-17, main 自走)

owner の手が要る段(Tailscale 認証 / Windows desktop)の前に、この Mac 単独でできる下ごしらえを済ませた。commit は各 repo ローカルのみ、remote push なし(Phase 4 で desktop 接続時に実施)。

- Tailscale: `brew install --cask tailscale` で 1.98.9 を取得したが pkg install に sudo が要り未完(このセッションからは不可)。owner が `! brew install --cask tailscale` か App Store 版で完了 → `tailscale up` 認証。
- 個人データ線4 repo をローカル git 化(全て branch main / secret 走査 clean / remote 未設定):
  - personal-ops: `git init` + 初回 commit(205 files)。.gitignore 新設。
  - recall: `git init` + 初回 commit(125 files)。.gitignore に .venv/(1.0G)ほか追加、.rank_cache/ は既存。corpus は個人文書のため desktop 行きの根拠どおり追跡。
  - pdftomd: `git init` + 初回 commit(5 files: 講義 PDF 2 + 文字起こし 2 + .gitignore)。第三者講師名義のため GitHub 不可・desktop 限定。
  - personal-recommender: 既に repo(main、remote 未設定)。secret 走査 clean。
- 未完(owner/desktop 依存): Tailscale 認証(両機)、Windows の OpenSSH Server + Git for Windows、desktop の `git init --bare` 4本、remote 設定 + push、Phase 5 の2台目検証。
- 注: この ledger 更新は agent-harness 作業ツリー上のみ。commit は owner 指示待ち。

依存: なし(全 task 別 repo)。isolation: 不要(worktree 衝突なし)。
gate: 実 secret 検出 = push 中止で BLOCKED / 個人文書判定は main(owner 枠近傍の PII 判断)へ返す。
