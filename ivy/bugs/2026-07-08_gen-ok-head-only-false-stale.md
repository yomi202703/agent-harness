# 大きい view が常に「⚠旧世代」と誤判定される

- 症状: gen=4 に rebake 済みの decision-ivy-dogfooding.html(約40KB)が workbench の view セレクタで「⚠旧世代」と表示され続けた(実ブラウザ e2e のスクリーンショットで発見・2026-07-08)。gen_ok=False が返っていた。
- 原因: view_gen_ok が冒頭16KB しか読まないが、刺し層マーカー `<!-- ivy:strike-layer gen=N -->` は <script> と一緒にファイル末尾にある。40KB の grill 木ではマーカーが16KB 圏外で、re.search がヒットせず「マーカー無し=False」。small な logic view(数KB)では末尾も16KB 内に入るので露見しなかった。
- 含意: 一番育つ view(常設の grill 木)ほど大きくなり、一番誤判定されやすい。「gen が古い」と誤って人に見せると、正しく最新の view を不必要に焼き直させる。
- 修正: view_gen_ok を「48KB 以下は全読み・超なら頭16KB+末尾32KB」に(2026-07-08)。マーカーは末尾側なので末尾を必ず含める。
- 検出経路の教訓: この誤判定は curl の grep(マーカー実在の確認)では出ず、実ブラウザで view セレクタのラベルを目視して初めて見えた ── e2e をブラウザで通す価値の実例。
