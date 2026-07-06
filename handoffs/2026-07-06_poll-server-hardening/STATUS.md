# STATUS — poll/server 機構の堅牢化(2026-07-06)

- P0 完了。done 定義を E2E で検証済み: 3失敗条件(file:// / serve 不達・cwd ずれ / strikes 欠落)すべてで無音でなく赤バナーの明示警告、serve.sh 標準起動で送信ボタンが確実に出現、焼き手順に焼き前検証(strikes 実在 + /file 200 + button.send DOM)を織り込み済み。
- 変更: throughline/templates/{logic.html, serve.sh(新規)}, throughline/.lavish/{serve.sh(新規), logic-throughline.html(splice+rebake)}, teardown/.lavish/serve.sh(新規), grill-me/templates/briefing.html, throughline/scripts/rebake.py, throughline/SKILL.md, grill-me/SKILL.md。
- E2E 実績: 手起動 :8079 を kill → serve.sh 起動 → /file 200 → headless Chrome 3状態確認 → /save 送信 → 固定 watcher 起床 → strikes 空戻し。
- 判断の記録: throughline/_dev/decisions.md「2026-07-06(続4)」(共通化見送り、file:// バナーと出荷物不汚染の衝突の裁定、watcher コマンド固定)。
- 次: P1(thin-slice app)。着手/join の判断はこの stream の外(親 stream)で。
- 集約先: この stream は Ivy skill に集約 → ~/.claude/skills/ivy/(作業ホーム)。P0 は done として ivy/_dev/decisions.md founding + ivy/TODO.md に反映済み。
