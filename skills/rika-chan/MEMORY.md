# rika-chan memory

main が走行前に読み、走行後にrepo固有の発見を書き足す。

## runtime と canonical

- `agent-harness` はClaude/Codex harnessのcanonical source。runtime skill directoriesはcanonical packageへのsymlinkで、編集元にしない。
- skillの `_dev/` はgitignoredなprotected on-disk state。STATUS/TODO/decisions/architecture/grill/planを掃除してもgit statusには出ない。bugs/とnarrative/はtracked。
- `~/.claude` は固定runtimeなのでworktreeを使わず、共有tree上の並走sessionと協調する。
- 並走sessionがindexや同じfileを触っている時は、そのsessionのcommitを待つか、自分のhunkだけをstageする。相手のWIPをclosing commitへ混ぜない。

## governance

- Ivyの四役は `skills/ivy/_dev/` 配下。問い木は `_dev/grill/`、settled planは `_dev/plan/`。
- root直下のgrill pathを現行pathと誤認しない。
- STATUSをcurrent truthとして、TODOの完了項目、削除済みtest参照、撤去済みUIの説明commentを追従させる。

## leak gate

- `leak_scan.sh --tracked` は `skills/work-report/template.xlsx` をDATAFILE warningにする。空templateなので保持する。
- detector自身のsynthetic secret fixtureには理由つき `leak-ok` を使う。home path fixtureは `/Users/user` などのplaceholderにする。

## 並走rika-chan

- 同じrepoでrika-chanが二重に走ると、後発のdoc-syncが先発のSTATUS/TODOを書き直して項目を落とす。decisionsはappend-onlyが効いて無傷なので、失うのは毎回書き直す役(STATUS/TODO)だけ。
- 走行前に `git log -3 --format='%h %ad %s' --date=format:'%H:%M:%S'` で相手の生死を測る。commitが数十秒間隔で並ぶなら生きている。その時は二重走行の可否をownerに訊く。
- 四役docの言語は日本語。ownerが日本語で読み、decisionsも日本語で積まれている。英訳は回帰として戻す。

## Ivy touchpoints

- API契約は `skills/ivy/templates/ivy-serve.py` 冒頭、clientは `skills/ivy/templates/workbench.html`、不変条件と四役配置は `skills/ivy/CLAUDE.md` を一次にする。
- 端末は素のlogin shellだけを起こしclaudeはownerが打つ。完了glowはclientの `onBell`。server側の配線は持たない。
- 左サイドバーの検索はファイル名検索(scope=今のフォルダ)。全文grepへ戻すとscope既定HOMEで8s timeoutしゼロ件になる。
- ツリーと検索の「人の目で隠す」台帳は `<treeRoot>/.ivyignore`。UIは自分が書いた "/rel" 行だけを足し引きし、人が書いたパターンには触らない。
- `skills/ivy` 直下の `_proto-canvas.html` を入口とする `_canvas-*` / `_flow-edit` / `_moveable.min` / `_proto-reconcile.py` は、workbench/serveからの生きた配線を持たない閉じた島。到達性では孤児だが置換先を名指せないため、確信ゲートで保持する。
- file watcherは `/api/treeevents` と `watchTreeDir` のSSE 1本で最深directoryを追う。
- 実server依存のE2Eはgate外でChrome CDPを使う。server/templateを変えたら `:8090` と開いているbrowser tabをreloadする。
- 刺し送信は自originのbase、刺しcard生成は `__ivyOpenStrikeCard` を辿る。

## maintenance gates

- runtime hook surfaceのdriftは `python3 scripts/harnessctl.py install --replace` でcanonicalから再設置し、`audit` と `doctor` の順で確認する。
- このrepoは独立skill群の集合でrootのPython/Node manifestを持たない。deadcode検出器は候補抽出に使い、HTTP handler、parser callback、unittest lifecycleはframework到達点として保持する。
- Yolo helperは一時git repoから `sdd-workspace`、`task-brief`、`review-package` を順に実行すると副作用をrepo外へ隔離して検証できる。

## plan 台帳(Ivy)

- `_dev/plan/` に決着印の規律が無い。plan は durable な役なので消さず、冒頭かphase 見出しに現況(完了/棄却/実行不能)を書く。判定は必ずオラクルで裏を取る ── 実装の有無を grep し、decisions が退役を確認しているかを見る。
- 決着印が無いまま残っている plan(オラクル未取得): bottom-terminal-panel / files-tree-vscode / tauri-migration。
- plan → TODO の切り出しが落ちると、決まっている物が実行されないまま凍る。conversation-1screen Phase 0(起床層の退役)が数時間そうなっていた。plan に書いてあるのに TODO に無い phase は doc-sync で拾う。

## 自分が書いた指示 doc(最大の盲点)

- 退役や撤去を記録した直後の session は、その頭のまま SKILL.md / CLAUDE.md / reference へ履歴を書く。`(gen=N)` の版スタンプ、「かつて…」「時代の…」「N に退役した」が出る。指示 doc は前向きの命令で、理由は decisions と architecture が持つ。
- 走行のたびに自分の当日編集へ detector を当てる: `grep -n 'gen=[0-9]\|20[0-9][0-9]-[0-9][0-9]\|かつて\|時代\|退役' <触った SKILL.md と reference/*.md>`。
- em-dash も自分が新規に書いた題で出る。既存の H1 に在る em-dash は書き換えず surface へ。

## Ivy の残骸の形

- 撤去した機構は、コメントより先に「人に見える面」に残る。空中央のヒント(CENTER_EMPTY)・バナー文言・view に焼き込まれた文字列。残骸は黙って腐るのでなく、人へ退役済みの操作を教える。
- 焼き込み済み view は `python3 scripts/rebake.py <view>` で刺し層を焼き直さないと古い文言が残る。narrative/ は凍結なので触らない。
