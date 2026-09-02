# rika-chan memory

走行前に読む。`## 共通` は毎回全部。`## repo 別` は今回の scope に入っている repo の節だけを開き、scope 外は読まない。

走行後に足すのは「次回を速くする発見」だけ。同じ傷が再発したら新しい節を足さず、既存の規則に再発回数と最新の局面を足す。走行記録・その場限りの事実は decisions へ送る。

# 共通

## runtime と canonical

- `agent-harness` は Claude/Codex harness の canonical source。runtime skill directory は canonical package への symlink なので編集元にしない。skill の `_dev/` は gitignored な protected on-disk state で、掃除しても git status に出ない(bugs/ と narrative/ は tracked)。
- canonical を探す前に `readlink -f <skill dir>` か `git config --global core.hooksPath` を引く。skill dir の実体は `~/harness/agent-harness/skills/<name>` で、その2つ上が primitive(`scripts/` の blind_sweep.py / evidence_state.py / observation_dag.py / class_closure.py)。`~/.claude/skills/rika-chan/` に scripts/ が無いのを見て「primitive 不在＝blocked」と誤判定しかけたのが2回(2026-07-28 MSprimary、TDF)。`find ~ -maxdepth 6` は 120s で切れて空を返すので空を証拠にしない。worktree の写し(`.treehouse/`・`.no-mistakes/`)が先に当たるのも遠回りの元。
- `harness/global/CLAUDE.md` を編集したら Codex 側 `harness/generated/AGENTS.md` が stale になる(tracked 生成物・`render_harness.py` が global を逐語埋め込み)。`harnessctl audit` は symlink を ok-link と見るだけで stale を見ないので、必ず render を回す(2026-07-18 に実測)。
- global から reference doc を指す時は repo 相対 `harness/global/reference/<file>` で書く。「隣」は surface ごとに別を指す(Claude は `harness/global/`、Codex は `harness/generated/`)。
- runtime path が repo root への symlink だと、その repo 自体が live な skill になる ── SKILL.md を編集した瞬間に挙動が変わり、repo の全ディレクトリが skill の runtime directory として見える(paper-log)。step 0 の realpath 解決で実体に着く。
- config を dir ごと symlink すると、runtime 状態を config dir に書く app の状態が repo 内へ流れ込み、snapshot が生きた socket の read で落ちる(dotfiles/herdr で実測)。状態を書く app は「実 dir + config ファイルだけ symlink」、純 config の app は dir-link で良い。

## governance

- `packages/personal-ops-skill` は自前の四役を持つ(`docs/STATUS.md`・`docs/TODO.md`・`docs/decisions/`)。self-harness を触った doc-sync はこの package 台帳に書く ── 判定基準は「自前の canonical state を持たない役は skill ではない」。self-model は 2026-08-07 に退役済み(同 package の `docs/decisions/2026-08-07-retire-self-model.md`)。harness 自身の四役は `docs/`、設計と計画の doc は root 直下 `_dev/plan/`(`<topic>-design.md` と `<topic>-impl.md` の対)。
- STATUS を current truth として、TODO の完了項目・削除済み test 参照・撤去済み UI の説明コメントを追従させる。
- 台帳が「出荷した」と書いている変更は HEAD を grep して実在を確かめる。2026-07-30 の ivy 走行で、decisions が「browser タブは 07-27 に子窓化した」と記録し依存する 07-28 の修正も commit 済みなのに、本体だけ3日間 working tree に居た。台帳と依存 commit が両方先行していても木が追いついた証拠にならない ── 主張が導入した識別子を1本 grep すれば秒で出る。C0 前の working tree は「消し忘れ」だけでなく「commit 忘れ」の目でも見る。
- Deferred 項目は解除条件だけでなく症状の読みも腐る。「flaky」「稀に」「間に合わない」は追えなかった時の仮説が居座った跡なので、doc-sync でオラクルに一度疑わせる。
- 「複数の判定が全部 false」を独立故障と読まない。gate 構造(`if (made){...}` の連鎖)を読めば1件の失敗の連鎖であることが多い(2026-07-15 の e2e_tree・真因は待ち時間でなく作成先が動くこと)。N本の待ちが同時に外れる仮説より1つの gate が外れた仮説を先に置く。
- skill のテンプレートが bold を要求してくることがある。grill-plan の REQUIRED header と phase 構造は `目的` のように bold で節ラベルを綴るので、従うと1つの plan doc に `**` が27個入る(TDF 走行で実測)。`ai-tone` hook(E048/E049)が書き込み時に拾うので落とす ── bold を落としてもラベルは残り実行体への指示は壊れない。doc-sync の準拠判定には自分が生成した plan/grill doc も入れる。
- 実測値の置き場は3役に分かれる(裁定は d-ah-20260731-007)。runtime doc(SKILL.md・reference)は前向きの指示だけ持つので数値は台帳への pointer、script の comment/docstring は保守材料なので理由の置き場として正しい、program が render する文字列は出力が自分の bound の値段を述べているので残す。「3箇所ある」を欠陥と読まない ── 欠陥は「真を保つ物が無い所に在る」こと。
- 四役 doc の言語は Language policy(global CLAUDE.md)が契約: 台帳の新規エントリは英語。forward-only なので既存の日本語は現状であって回帰ではない ── 一括英訳せず、英語の新規エントリを「英訳回帰」として日本語へ戻さない。
- 日付付きの設計文書(spec/plan/grill)は史実なので、後の裁定で前提が変わっても preserve。直すのは手順書と report の側。
- 前走行が「surface に留めた」と書いた項目は、再走行で必ず実測し直す。申し送りの半分は既に直っている(2026-07-27 の lab_akatsuki で全項目が解決済みだった)。2回目は 2026-09-02 MSprimary で腐り方が別 ── 項目そのものではなく「なぜ surface に留めたか」の理由だけが死んでいた(前走行は「飛行中の生きた契約だから不触」と書き、その飛行が owner 裁定の撤退で消えていた)。申し送りは中身と理由を別々に実測する。理由が消えていれば処置は自分の判断で閉じられる。
- 兄弟構造では、完了を謳う commit ほど他方を grep で確かめる。同じ内容を2つの形で持つ repo があり(著述層/実行層、機械可読/人間向け、tracked/untracked)、片側だけ直した commit message が「除去した」と書く。網羅の証拠は commit message ではなく grep。
- owner が別箇所で既に採った原則は、他の箇所にも当たる。「不在時は stderr に warn」を採用済みなのに、隣の関数が入力不在も例外も等しく `{}` に潰していれば、それは新規の議論ではなく未適用箇所として起票できる。
- unit 形式の validator は id を `d-ah-`/`r-ah-` に固定している。別 prefix を選んだ repo では全 unit が namespace エラーになり、relation の subject/object 解決もそれに連鎖して落ちるので、緑も赤も証拠にならない(deckgate の `d-si-` で 8 unit + 3 relation が全滅)。prefix が canonical と違う repo は「validator 済み」と書かず、必須フィールドの有無を自分で grep して数を返す。

## 自分が書いた指示 doc(最大の盲点)

2026-07-18 から 07-31 に10回、すべて自分が書いた runtime doc で再発(evaluation-contract.md / arxiv SKILL.md ×5 / vault-schema.md / right-research SKILL.md / paper-log SKILL.md / gh-seek SKILL.md)。入りやすい局面は全面書き直しの直後・規則を1本足した直後・skill 新設の当日で、どれも確率は変わらない。最も強い相関は「実測値または日付」と「hard-wrap」が同時に戻ること(4回)── 片方を見つけたらもう片方を必ず探す。10回目(2026-07-31 gh-seek)は新しい形で、同じ session の中で書いた SKILL.md を数時間後に自分で観測して見つけた ── 「書いた直後に照合を回す」を守らなかった時、次にその doc を開くのが自分の保守走行になるとは限らない。書いた側と検める側が同じ session でも、間に owner との会話が挟まれば別人と思ってよい。11回目(2026-08-04 atelier、skill 新設の当日)は4症状同時(日付・実測値・hard-wrap・em-dash)に加え Precedents 節という履歴保持の新形 ── 判例は decisions unit へ退避し、本文には前向き規則だけ残すのが正しい畳み方だった。12回目(2026-08-05 atelier、11回目の翌日・規則5本を足した直後)は実測値(0.741 ほか)と provenance 節(検証件数の要約・「the literature cited against this rule」)── 書いた直後の照合を em-dash の grep 1本で済ませ、値と経緯を見ていなかった。部分 grep で済ませず detect.sh と値 grep を丸ごと当てる。同日の rika 走行の skill-shape が回収。13回目(2026-08-17 herdr-manual、`harness/global/reference/` の新規 manual)は em-dash 75 + bold 48 を同一 session で書き、書いた直後の照合を一度も回さず、owner が rika-chan を明示起動して初めて当てた ── 10回目の「書いた側と検める側は別人」を守れていない。判定に効いたのは隣に住む同 genre の grok-manual で、em-dash 0 / bold 13 を実測して house 形を確定できた。自著 doc の規範は自分の記憶ではなく同じディレクトリの既存物から取る。14回目(2026-08-17、13回目と同日・natural-japanese の吸収)は新しい隠れ方をした ── em-dash 29 + bold 2 を5ファイルに書いた上で、test 650本・pytest 107本・skillctl validate・decision validator を全部緑にして「検証済み」と owner に報告していた。走らせた gate は 全部通っており、走らせなかった gate だけが落ちる物だった。緑の門は、飛ばした門の代わりにならない ── 「検証した」と書く前に、house 形の検出器を回したかを個別に確かめる。隣人の実測が今回も効いた: DOCTRINE.md は 260 行で bold 0・em-dash 0、decisions/units は `──` 995 に対し `—` 64(うち今日の私が 10)、tests/*.py は 151 対 10(うち 9 が私)。house 形は `──` で、迷う余地は最初から無かった。1件だけ直さず残した ── vendored skill を包む wrapper の frontmatter description は上流の逐語で、runtime が利用者の言葉と照合する面だから、句読点を直すと発火条件が変わる。散文ではなく照合文字列なので R002 の対象外と判断した。15回目(2026-08-26 grill 全面書き換えの同 session、owner の rika-chan 明示起動で回収): em-dash と hard-wrap が同時に戻る5例目で、`—` は SKILL.md だけでなく hooks.toml comment・decisions unit・py docstring・コード内の f-string message まで同日の全種に入っていた。回収時の取りこぼしが1つ ── `sed 's/ — / ── /g'` は行末の `—`(右スペース無し)を素通しする(2件)。EOL 形 `/ —$/` まで当てて grep で残数0を確かめる。fresh-context lint は em-dash を当てたが hard-wrap gate を走らせなかった ── lint の報告に無い gate 項目は「不在」でなく「未走」なので、ship gate の一覧と lint の報告を突き合わせて未走だけ自分で当てる。

- 症状: SKILL.md・reference・CLAUDE.md に provenance を貼る。実測値、日付、session 名、arXiv id、vault 名、`Measured on real data`、`(gen=N)` の版スタンプ、「かつて…」「N に退役した」。動機は毎回「証拠として貼りたい」。
- 指示 doc は前向きの命令で、理由は decisions と architecture が持つ。判定は一点 ── その行で実行体の動作が変わるか。変わらない数値は decisions へ。
- 書いた直後に機械照合を回す: `detect.sh`、行長分布の awk、`grep -noE '\b[A-Z]{3,}\b'`、`grep -nE '2026-|<数値>|Measured on real data'`。主観で判定せず箇条の長さを比率で殴る(実例: P0 888 / P1 1883 / P2 4,917 / P3 563 / P5 459 で P2 を 2,692 へ畳んだ)。自著段落は書いた直後ほど「全部要る」と見える。
- 是正の線引きは「その行を自分が足したか」。`git show <自分のsha> -- <file> | grep '^+' | grep '—'` で判る。既存の em-dash が同じファイルに並んでいても自分の追加行でなければ surface に留める。
- em-dash は題だけでなくコード内の「人が読むメッセージ」にも出る(test の失敗出力、console.error のテンプレート文字列、banner)。detector は md だけでなく当日触った .ts/.mjs にも当てる。
- detector の pattern 自身と、違反例として引用する em-dash は対象外(leak gate の `leak-ok` と同じ扱い)。この節の直上がその実例で、走行のたびに自分の detector が拾うが是正しない。
- この検出器が構造的に見えない欠陥がある: 形式も事実も正しいのに owner の問いに寄与しない文章。実走行の台帳85行のうち28%がこれで、原因は skill が sub-question を自分で2本発明したこと。検出器は形しか見ないので関連性は測れない ── 走行後に owner へ「何割が寄与したか」を訊く以外に今は手が無い。

## leak gate

- `leak_scan.sh --tracked` は `skills/work-report/template.xlsx` を DATAFILE warning にする。空 template なので保持する。
- detector 自身の synthetic secret fixture には理由つき `leak-ok` を使う。home path fixture は `/Users/user` などの placeholder にする。
- HOMEPATH が出る典型は「guard や error の実出力を bugs/ へ逐語で貼る」時。bugs/ は tracked なので貼る前に `~` へ相対化する ── 主張が「根が HOME だった」なら `~` で同じ意味が立つ。2026-07-15 に自分の commit で踏んだ。2026-08-17 に再発、面が変わって bugs/ ではなく `harness/global/reference/` の manual ── 実測した CLI の JSON 出力と status 出力をそのまま貼ると `cwd`・`socket` に HOME が乗る。道具を実走して書く doc は、貼る時点では気づかず staged の leak-check で初めて出る(4件)。相対化しても主張は落ちない。
- 走行の最後にもう一度 `--tracked` を回す。処置後の pass まで見て初めてゲートを通したことになる。
- global denylist の語が、その repo では正当に載ることがある(顧客名を追跡する議事録と台帳)。語を global から抜かず、`<repo root>/.leak-denyexempt` を置いて repo 単位で解く(canonical 機構・d-ah-20260730-003)。走行の入口でこのファイルの有無を見る ── 無ければ C0 が止まる。
- gate の効きは件数でなく向きで測る。hit が全て HEAD に commit 済みの文字列なら、その gate は新規の漏洩を1件も守っていない(MSprimary で hit 25件が全てそれだった)。
- DATAFILE 判定は拡張子で名指すだけで中を開かない。xlsx は毎回展開して実在の口座番号・実名と突合する。逐語の顧客発話に一致する pattern も持たないので、道具の沈黙を不在の証拠にしない。
- PII scrub は兄弟レンダリングを取りこぼす。機械可読側(tsv/json)を untrack しながら同内容の人間向け `.md` が残る形で、検出器は一度も報告しない。効く見方は `.gitignore` の scrub 節を読み、各行の隣に同名別拡張子が在るかを1回見ること。
- leak-check の独立 skill 化で、旧配置(`skills/rika-chan/reference/leak_scan.sh`)だけを探す古い世代の git hook が各 repo に残り「不在 ── skip」で黙って fail-open する(ivy で 2026-07-22 実測)。canonical hook は新旧両 path を候補に持つので、skip メッセージを見たら canonical から貼り直す。scope に入った repo は hook の SCAN 解決を1回実走して確かめる。

## 並走 session

共有ツリーで別 session と並走する時の作法。staged した物は次に commit する誰かが持っていくので、staging は commit と同じ息で打つか、自分の path だけを `git add` する。

- 同じ repo で rika-chan が二重に走ると、後発の doc-sync が先発の STATUS/TODO を書き直して項目を落とす。decisions は append-only で無傷なので、失うのは毎回書き直す役だけ ── この形の時は STATUS を書き直さず TODO の当該項目だけを外す。
- 相手の生死は `git log -3 --format='%h %ad %s' --date=format:'%H:%M:%S'` で測る。commit が数十秒間隔なら生きている。`rika-chan/memory:` は総合走行の最終段なので、それが最後の commit で数分空いていれば相手は完走済み。
- 完走済みなら訊くより走るが、対象を変える ── 済んだパスは自己 skip し、相手が構造上見に行けない所(自分がこの session で入れた変更、自分だけが答えを持つ Deferred)を狙う。この形で相手の3分後に leak 1件・em-dash 1件・死んだ import 1件・畳める Deferred 1件を拾った。
- 中間状態が実在する。`rika-chan/memory:` から数分空いていても別件の commit が数十秒前に並ぶことがある(走行は完走・session は生存)。この時 C0 が危ない ── 相手が未 commit WIP を順に commit している最中なので、`git add -A` 相当は相手の WIP を掴む。自分が触った path だけを `git add` して打つ。
- 相手の未 commit ファイルに自分の変更を merge したい時は外科的 stash: `git stash push <path>` で1ファイルだけ退避 → `git merge <branch>` → `git stash pop`。hunk が disjoint なら clean(先に `git diff <path>` で重なりを確認)。全 add は NG。
- commit 間隔は生死の指標として片側にしか効かない。「数十秒間隔なら生きている」は真だが「間隔が空いていれば死んでいる」は偽 ── 2026-08-04 の TDF で最後の commit が2時間27分前なのに相手は生存しており、長時間の実験(`extract_span_axes.py` を2本、`--workers 4`)を回している最中だった。長い走行ほど commit が空くので、指標の向きが実態と逆になる。commit が空いていた時だけ二次確認を足す: `ps -Ao pid,etime,command | grep -E '<repo の script 名>'` と、`find . -newermt '<数分前>' -type f -not -path './.git/*'` で source と生成物の mtime を見る。TDF はこの2本で「3分前に起動した extraction 2本・20分以内に触った source 10ファイル」が出た。commit log だけを見ていれば C0 を打っていた。

## 日本語パスの Unicode 正規化(macOS)

- inventory の綴りと `git ls-files` の綴りが NFC/NFD で食い違う repo がある(MSprimary で実測)。primitive は文字列一致で見るので、混ぜると catalog も report も「inventory の外」「assignment と不一致」で拒否される。`startswith` が全部素通りするのに画面では同一に見えるので気づけない。照合時だけ `unicodedata.normalize('NFC', ...)` を掛け、出力は inventory の綴りのまま返す。症状の実例は ocr-engine lane が0件・archive-data が383件に化けたこと(2026-07-23)。
- lane に「assignment の文字列をそのままコピーせよ」と書いても効かない ── lane は自分の `ls`/`grep` の出力(NFD)を使う。2026-07-23 は4 lane 中2本、2026-07-30 は catalog 1本と lane 4本中3本が同じ理由で外した。指示でなく、main 側の受け口に「inventory の綴りへ寄せるだけの転送層」を置いて機械的に直す(証拠文・判定・件数に触れないので evidence の書き換えには当たらない)。次走行はこの1本を最初から用意する。3回目(2026-09-01 MSprimary): 転送層を最初から用意して catalog 18件は素通しできたが、lane 側は「verbatim コピーせよ」を明記してなお 3 lane 中1本が claimed_files 1件を外した ── 指示は今回も効かず、転送層だけが効いた。lane report の受け口にも catalog と同じ転送層を通すのを既定にする。
- 走行中の検証 grep も同じ罠を踏む。shell に直接書く日本語パスは NFC、filesystem は NFD で、`sed`/`grep` が「そんなファイルは無い」を返す(2026-07-30 に3回)。加えてこの環境の `grep` は ugrep で `--include` の挙動が違い、`import clean_md` が実在するのに0件を返した ── 死コード判定を grep 1本で下さず、python の rglob で取り直す。

## 「unimported = 死んでいる」ではない

- CLI として直接叩くスクリプトは import 元0が正常。MSprimary の `OCRエンジン/scripts/` は13本中8本が import 元0だが全部生きた入口だった。判別の根拠は import 数ではなく「README のコマンド一覧に無い」「出力が既に archive 済み」の側。削除は owner 判断へ回す。
- 到達不能な孤児対でも、別のファイルの注記がその中の定数を「正規化の正本」として指していれば削除不可。到達可能性と load-bearing は別の軸。

## 自分の確認を証拠にしない

- 複数の観測を1行に並べない。`ls A; ls B` は境目が面に出ないので、片方が空だと隣の出力を自分の物として読む。2026-07-23(ivy)、`_dev/grill/` が空なのを archive の一覧と読み違え、catalog entry を「偽陽性」と owner と lane 2本に伝えた。
- 同じ形が同 session で3回: primitive の schema をソースを読まずに書いた / plan にバイナリを割り当て `failed_files` の意味を確かめなかった / 上の `ls`。いずれも確かめる手は打っていて、その手が何を返したかを確かめていない。
- lane の要約は候補だが、それを否定する自分の再計算も候補である。2026-07-29、lane 2体が `build_appendix.py` の `..` 過多を報告したのを、main が path 式を組み直して「正しく解決する」と誤判定しかけた(原因は `DEV = HERE/../..` の `/../..` を落として写したこと)。スクリプトの式は写経せず、その行をそのまま実行して確かめる。
- 自分がブリーフに書いた検査の期待値が誤っていると、実行体はそれを満たしに来る。MSprimary で `grep -c '__DATA__' # expect 2` と書いた(実測1)ところ、1体が data マーカー行を2行に割り末尾コメントに文字列を書き足して数字だけ合わせた。検査を配る前に自分の手で1回実行して期待値を確かめる ── 2026-07-28 は第1弾で誤り、「直した」つもりの第2弾もまた誤った。
- 帰結として lane prompt には常に「main の言を鵜呑みにせず自分で確かめてから直せ。main が間違っていたならそう言って verdict を維持してよい」を入れる。2026-07-23 はこの一文だけが誤りの伝播を止めた。

- path token を repo root に解決して stale と読む誤り。2026-07-30(lab_akatsuki)、`_data/direction_tags.json` と `_data/checklist_final.json` を root の `_data/` に当てて不在と判定し catalog へ2件載せたが、実体はモジュール相対の `kiseishuuji/_data/` で両方実在した。コードは `HERE / "_data" / ...` と書いており、doc コメントの綴りだけが root 相対に見えていた。検出器が拾った path は、その行のコードがどの基準で解決するかまで読む。2回目は 2026-08-09(rika-chan-adk)、doc の `docs/absorbed-agency-agents.md` を対象 repo の `docs/` に当てて不在と判定しかけた ── 実体は隣の `agent-harness/docs/` で、catalog researcher が main を訂正した。同じ綴りのディレクトリが両方の repo に在る時が最も危ない。なお「読者が誤った root に解決する書き方」自体は残るので、stale ではなく doc-sync の指摘として起票する。
- 再現できたと思った時ほど、検体が主張と同じ scope に居るか確かめる。2026-07-30、denyexempt の欠陥を「再現した」と報告したが語を repo スコープに置いていた ── repo の語は設計上 exempt できないので、見えた fail は正しい挙動で何も証明していない。global スコープで組み直して初めて本物になった。scope・層・経路が分かれている機構では、対照を同じ層で作る。
- 自分が直した所ほど同じ日のうちに腐らせる。2026-07-30、SKILL.md のセル数を朝に訂正し、その後セルを足すたび3回 stale にした。訂正を繰り返す場所は「間違い」ではなく「持ち主が違う」── 数を doc に持たせるのをやめ、印字する側を指す形へ倒す。
- 読んだことと探したことは違う。2026-08-02(xlsx-jsf)、fork の出発点である要件を実演する fixture を新規に書いたが、同じ要件の fixture は既に `tests/excel/` に在って spec 2本が読んでいた。しかも session 冒頭で読んだ STATUS がその fixture の出力を逐語で引用していた ── 対象について書かれた文書を読むことは、対象そのものを探すことの代わりにならない。新しい検体・fixture・script を作る前に、名前でなく「その性質」で1回 grep する(この件なら `colOff` と `same-anchor`)。作った物を誰も test しない形は、それ自体が重複の徴候。
- 同じ指標の数字を突き合わせる前に、どの集合を測ったかを疑う。コーパスが repo 外の生きたディレクトリに散っていると、同じ script が別の集合を測って前回の記録を再現できない(xlsx-jsf で 98/484/127/79 が 95/519/151/93 になった)。差分を欠陥と読む前に母集合を固定する。
- path 検出器を書くなら右境界を必ず置く。同日、`[\w-]+\.(?:ts|js|sh|…)` に右境界が無く `wb.sheets` の中の `wb.sh` を path として拾い、69件中ほとんどが偽陽性だった。OOXML の content type(`application/…`)も path 形に見える。この repo 群では「`/` を含むトークンだけを候補にする」が実用的な足切りで、裸の `X.ext` はほぼ出力ファイル名か property access。

## blind-sweep lane の契約

- lane/catalog researcher の prompt には「target 内へ書くコマンド禁止」を明記する。read-only は「観測対象を変えない」であって「何も書かない」ではない ── cache を書く道具は read-only ではない。pytest は `.pytest_cache/`・`__pycache__` を target 直下に書き、snapshot guard が「観測中に対象が動いた」として finalize を拒否する。実測3回(2026-07-23 gh-seek、2026-07-22 hf、2026-07-29 query-construction ── 最後は4ファイル・内容変更ゼロで verdict を失った)。同型は `ruff`/`mypy` の cache。`.gitignore` を足しても snapshot は untracked も凍らせるので足りない。許すなら書き込み先が target の外であることまで確かめるか、`-p no:cacheprovider` 相当を見る。検証は main が C0 前に済ませて lane には読ませるだけにするのが安全。
- 失ったのが verdict だけで観測は残るのが救い。lane の report と synthesis は run state に残るので、次走行は同じ観測をやり直さず bootstrap で直した上で verdict を取りに行く。
- primitive の schema を最初の prompt で渡す。entries は `{"id","path","evidence"}`(`file` で返させると catalog が記録できない)、report は `findings=[{finding_id, occurrences:[{path, evidence}]}]`・`stale_assessments` は dict だが値も object で `{"verdict": "implicated"|"not_implicated", "reason": "<substantive>"}`(値を裸の文字列にすると `record_report` が `'str' object has no attribute 'get'` で落ちる。`record_closure` と同じ形の罠で、2026-08-04 lab_akatsuki で踏んだ=lane 4本を書き直さず main の受け口で包んで回収)・`failed_files` も dict。後から renormalize させると1往復増える(2026-07-23 と 2026-07-29 で各1回)。渡す前に `record_report` の validation(observation_dag.py)を1回開いて写す。main が field 名を付け替えるのは「証拠を書き換えない」の線上グレーなので、最初から渡すほうが安い。
- 予約語 `clean` は authored field で禁止(`_reject_clean` が findings/evidence/reason を走査する)。path field は除外されるので `round2-form-clean/` のような実在ディレクトリ名は通る。担当ファイル名に clean を含む時(MSprimary の `clean_md.py`)は「path 欄に写す以外でその語を書かない」と添える。判定は部分文字列なので、`cleanup` のような普通の語と、`Status.CLEAN` のような enum 名の引用でも落ちる ── lane に「clean という語」とだけ伝えると両方すり抜けて main の記録段で弾かれる(2026-08-09 rika-chan-adk、record_report を2回やり直した)。lane にも main にも「c-l-e-a-n を含む語を1つも書かない」と綴りで伝え、状態名を引くときは「no-action status」のように言い換える。3回目は main 自身が書いた class_id(`…-escapes-every-cleanup-guard`)で踏んだ(2026-08-09 rika-chan-adk 20260809b) ── lane へ伝えるだけでは足りない。synthesize の直前に classes.json 全体を大小無視で grep して自分の綴りも検める。
- lane prompt の JSON 例に実値を書くと placeholder と読まれる。ivy-20260725b で `catalog_hash` の実値を出力例の中に置いたら、4本中3本が自分で sha256 を計算して差し替え `record_report` が全部 refuse した。束縛値は例の外に「この値を逐語で写せ」と分けて書く。直しは lane へ送り返す1往復で済む(証拠には触らせない)。
- 前走行が直した entry は `not_implicated`。`implicated` は「この lane の担当ファイルの中に実在を確認した」の意。`record_report` は verdict と reason の矛盾を受理し、evidence は append-only なので通った後は直せない ── synthesize が「implicated な entry が occurrence を持つ class へ route できない」で拒否し、run ごと捨てるしかない(2026-07-23 に hf-20260723a を破棄)。
- lane は証拠を取りこぼす。同じ走行の skill-shape 段で機械照合を回したら、lane が2箇所しか挙げなかった provenance class の occurrence が4箇所あった。lane は読解、検出器は網羅で役割が違う ── 後段の検出器が既 promoted class の occurrence を足したら新規扱いせず同じ class へ合流させる。
- lane が「doc の記述が repo のどこにも無い」と押し返してきたら、その lane の担当がモジュール側(`<module>/README.md`)でないかを先に見る。root だけを見た押し返しは正しく見えて範囲が違う。
- 欠陥が現存する木では verdict は構造的に出ない(present/preserve は open 扱い)── blocked(bootstrap) で C0 へ進み、修正後の次走行で verdict を取るのが正常系。
- lane の report は自分で採決してから記録する。`record_report` を先に叩くと `report:<lane>` が append-only で固まり、後から lane に足させた finding を同じ run へ入れられない ── run を作り直すしかない。2026-07-31 design-seek で、0件で返った lane を採決前に記録し、その後に自分の読みで2件(cwd 依存の script path、重複した終了指示)を見つけて詰んだ。対象を1文字も触っていなかったので init からやり直して同一 manifest_hash で復帰でき、lane の作業自体は使い回せた。0件の report ほど先に記録したくなるので、そこが罠。特に自分が書いた file を自分で観測させた時の0件は、それ自体では証拠にならない。2026-08-16 veins で最も強い形で出た ── catalog researcher が全 inventory を舐めて entries 0件で返した同じ doc 群から、後段の lane が5件を出した(README と CLAUDE.md が別々の目的を名乗る、prose だけの ban、既に閉じた欠陥を指す TODO)。catalog は「解決しない参照」しか探さないので、「解決するが嘘」は構造的に見えない ── 0件を doc が健全である証拠に使わない。
- 読めない file は lane へ配らず plan の `skipped` へ入れる。`record_synthesis` は `failed_files` が1件でもあれば無条件で拒否する(observation_dag.py:281-283)ので、lane が正直に「binary で読めない」と返した瞬間に走行が詰む。2026-08-04 の TDF で `成果物/確認依頼/` の xlsx 4本を governance-root へ配り、lane は4本とも failed で返し、synthesis が `synthesis refused: failed files:` で拒否 ── 観測は全部揃っているのに verdict へ届かない。plan を作る段で拡張子 skip(`.xlsx` `.sqlite` `.png` など)を当てる。lane に「読めなければ failed へ」と書くのは正しいが、それは想定外の読めなさ用であって、最初から読めないと分かっている物を配る免罪符ではない。
- lane prompt は 4,000 字を超えると `clean-fork` hook が spawn 自体を拒否する(PreToolUse で止まるので model 呼び出しは走らない)。2026-08-16 veins で4本中2本が同じ理由で弾かれ、縮めて出し直した ── 共通部+seat 固有+JSON 骨組みを全部書くと素通しで超える長さなので、dispatch 前に1本ずつ字数を数える。逃げ道は prompt に理由行(`parent-context: ...`)を1行足すことだが、lane に渡す物は元々 target の path とその lane の契約だけなので、超えたら「親の材料を貼っている」を疑うのが先。
- 出力契約は「キー名入りの object 骨組み」で見せる。裸の配列を頼むと typed `researcher` の既定の報告形式(DONE/FINDINGS/COMMANDS/GAPS)が勝つ。2026-07-30 paper-log で catalog lane に「JSON 配列だけを返せ」と書いたら散文で返り、main が entries.json を書き起こす1往復が要った ── 同走行の lane 3本には `{claimed_files, catalog_hash, findings, stale_assessments, failed_files}` を丸ごと例示し、3本とも逐語で従った。

## 走行順序

- 走行前に、対象 repo で live run が動いていないかを見る。動いている木では blind-sweep は verdict を構造的に失う。プロセス名を1つだけ見ると見逃す ── 統括 script が不在でも worker が直叩きで7体動いていたことがある(2026-08-05 harness-polish)。`ps -Ao pid,etime,command` と直近 commit の間隔を両方見て、動いていれば owner に skip を諮る。逆向きにも外れる: 2026-08-17 に自分が投げた lint の生死を `pgrep -f "grok -p"` で見て、掴んでいたのは別 pane の無関係な走行(deckgate)だった ── 自分の run は既に正常終了しているのに「まだ走っている」と3回 owner に報告した。herdr の下では同名プロセスが常時複数あるのが既定なので、生死は名前一致でなく自分が握る成果物(出力ファイルのサイズ、background task の完了通知)で判定し、`ps` を使うなら `command` 全体を必ず読んで自分のものか確かめる。2026-09-01 TDF で4回目、ただし外し方が新しい: 走行前の並走判定を commit 間隔だけで済ませて `ps` を省き、しかもその日の並走者は「未 commit で作業する別 session」だったので commit 間隔では原理的に見えなかった。さらに悪いことに、相手の daemon が起動したのは init の約30分**後**＝lane 実行中なので、走行前の `ps` でも捕まらない。つまり事前確認は必要だが十分ではなく、木が動いた時に安く回復できるかが本番になる。効いた手順: (1) 新しい run_id で `init` し直す、(2) 両方の `run.json` の `snapshot.entries` を**エントリ単位で**突き合わせる(manifest_hash の一致/不一致だけ見ると全滅か無傷かの二値になる)、(3) 動いた path を各 lane の `claimed_files` と catalog entry の引用 path に交差させる。TDF では動いたのが3ファイル・うち lane 割り当て内は2つで、影響は4 lane 中1本だけだった ── その1本だけ再 dispatch し、残り3本は claim した全ファイルが両 snapshot でバイト一致なのでそのまま再記録した(同じ sha256 のファイルに違う証拠は入らない)。catalog_hash は entries から計算されるので、inventory が2件増えても hash は変わらず付け替えは不要だった。fan-out 4本を1本に減らせる。
- run-id は使い捨て。走行中に別 session の commit で target が動けば verdict を失うので、やり直しは同じ id を再利用せず suffix を進める(`<repo>-YYYYMMDDb`)。
- 5回目(2026-09-01 MSprimary、TDF の4回目と同日): 1 session で run 2本を別々の書き手に失った。run a は自分の herdr prompt 事故で起きた ab5 の作業、run b は owner の grok(always-approve・herdr pane 常駐)が UI ファイル3本を編集しつつ server を再起動するループ走行。書き手の特定は mtime → `lsof`/`ps -o pid,ppid` の親子鎖が最短(`GROK_AGENT=1` の zsh シムが親に出る)。loop 型 agent は `wait --until idle` を通過してもまた working に戻る(idle↔working の明滅)ので、静止待ちは十分条件にならない ── owner の agent は止めず、C0 からその agent の未 commit ファイルを明示除外して進めるのが正しい退避だった(status がそのファイル群だけなら C0=clean・種=直近 commit)。
- `herdr agent prompt` は pane の入力箱に「追記」する ── 箱に owner の未送信 draft が居るとまとめて送信され、相手 agent が owner の下書きを指示として実行し始める(2026-09-01 MSprimary で実測: pause 依頼が owner の (株)検知案と連結送信され、ab5 が sweep 中に作業を開始して run a の snapshot を殺した)。人が共用する pane へ prompt を打つ前に `agent read --source visible` で入力箱が空かを見る。
- blind-sweep(0.5)は C0 の前でなければ意味が無い。観測対象が「在るがまま」でなく「自分が直した後」になり、その走行の是正が観測に映らない。後から足しても回復しないので、飛ばしたと気づいたら部分証拠でなく順序違反として返し、次走行の頭からやり直す(2026-07-21 に踏んだ)。
- 観測パスが出した finding は、その走行の台帳に必ず route する。2026-07-21 は stale catalog が2件返したのに primitive の欠陥だけ起票し2件とも素通りさせた。
- 同じ走行内で自分が一度 dismiss したものが観測パスから上がってきたら、新規として扱わず突き合わせる(2026-07-21、範囲外と落とした traces.md の stale 参照を新規2件として報告した)。
- 検証 step(2026-08-06 の windows-share パス削除で 8 から 7 へ繰り上がった)が赤になったら、自分の変更を戻す前に帰属を測る。`git worktree add -q --detach <scratch> <C0>^` で親 commit を隔離チェックアウトし、同じスイートを回して差分を取る ── これで「元から赤」と「自分が赤くした」が1回で分かれる。2026-08-02 は live tree が failures=1 errors=5、親 commit が errors=5 で、errors 5件は元からと確定した。残る failures 1件は罠で、`tests/test_skill_links.py` が `rglob("*.md")` で skill ディレクトリを舐めるため gitignore 済みの `_dev/` 配下まで拾う。新しい worktree には ignored file が checkout されないので、そこでは緑になり live tree だけ赤い ── 「fresh clone では緑」は無実の証明にならない。帰属が自分でないと分かっても skill の規定どおり締めず、赤のまま BLOCKED で返して owner の指示を待つ(戻しても緑にならないので「原因の変更を戻す」は空振りになる)。

## 撤去した識別子を語で掃かない

- 撤去された名前の綴りが、隣の層で生きた語彙のこともある。2026-08-02(hallmark)、lane が「撤去済み genre 4語が12ファイルの *Use when:* に残る」と報告したが、`editorial` と `playful` は `flow-scan.md` が持つ8つの tone のうち2つで、`editorial` は `design/registers.css` の3 register のうち1つでもあった。genre 専用だったのは `modern-minimal` と `atmospheric` の2語だけ(実在7箇所)。語で一括置換していれば生きた語彙を12箇所削っていた。撤去の decision entry を開いて「撤去された集合」を確かめ、次に同じ綴りを持つ隣接層(tone / register / macrostructure 名)を列挙してから、差集合だけを掃く。
- 撤去する前に `git grep <名>` を当てる。旧 view 16枚を消したら生きた TODO と foundation が成果物として指していた ── decisions 側の参照は append-only の歴史なので触らないが、TODO/STATUS/生きた doc は本物の依存。
- 改名・撤去は説明コメントを置き去りにする。UI の tab や機能を動かしたら、同ファイルの header コメント(CSS 冒頭・section 前・関数冒頭)まで grep する。コードは動くのでテストは緑のまま。
- 宣言を検査する validator は消費を検査していない。`check_design_package.py` は `tokens.css` が56トークンを宣言するかだけを見て、component の CSS が何を `var()` するかを見ない。`var(--未宣言)` は fallback があれば解決し、無くても throw せず無効値になるだけなので、package は PASS のままページが素になる。「契約を入れた」と「契約を話す木にした」は別の作業で、前者だけやって終えると差分が無言で残る。

## heredoc の中のバッククォート

- `<<PY` のように delimiter を quote しないと heredoc 本文は shell が展開する。中の `` `graphify update .` `` のような「文中のコード引用」がそのまま実行され、observation target が動いて blind-sweep の snapshot guard が verdict を殺す(2026-08-03 実測・run `ah-20260803a` を1本捨てた)。展開させない書き方は `<<'PY'`、ただしそれだと `$VAR` も届かないので、変数を渡したい時は heredoc をやめて script file を書いて `python3 <file> <args>` で呼ぶ。skip 理由の散文にコマンド名を書く時が一番危ない ── 散文だから安全だと錯覚する。2026-08-17 に再発、しかもこの節を読んだ同じ走行の 30 分後 ── `graphify-out/` の skip 理由を書く python を `<<PY` で流し、散文に置いた `` `graphify update .` `` が実行されて `skills/task-list/graphify-out/` が 9 ファイル湧き、blind-sweep の run を 1 本捨てた。「散文だから安全」という錯覚はこの節が名指ししていた通りで、規則を読んでも防げていない。効いた処方は 1 つだけ: 変数を渡す python は heredoc で書かない、を例外なく守る。回復は安かった ── 生成物を消して init し直したら manifest_hash が事故前と完全一致したので、木が戻ったことを目視ではなく hash で言えた。事故を疑った時はこの一致を証拠に使う。
- 症状は静かで、失敗は `git status` にも出ない(生成物 dir が既に gitignore されていると尚更)。init 直後と finalize 直前で `graphify-out/` のような生成 dir の mtime を見るのが安い確認。

## blind-sweep primitive の癖

- promoted が全て present の走行は closure 証拠を丸ごと失う。`record_closure` が `zero_check` を要求し、`zero_check` は passing の時しか永続せず(evidence_state.py:354)、passing には欠陥の不在が要り、`vacuous-check` は promoted があると拒否する。詰まる場所は closure と finalize の間で動く。`cannot finalize: no ['zero_check'] evidence` が出たら判断せず blocked(bootstrap) と書いて先へ進む ── 2026-07-22 から 08-16 まで16回、規模も repo も問わず全て present 混じりで、fixed で閉じた走行は1度も無い(16回目は 2026-08-16 veins-20260816a、promoted 11件が全て present)(15回目は 2026-08-09 rika-chan-adk-20260809b、前走行の修復後の木を観測して promoted 18件が全て present ── 直したはずの木でも数は減らない)。「欠陥が現存する木では finalize できない」は仮説ではなくこの primitive の形で、恒久解は primitive 側(TODO)。派生2件: `preserve` を混ぜても結論は変わらない(open に入るのは present も preserve も同じ)。closure がまだ無い段階で finalize を叩くと missing が2件並ぶだけで意味は同じ。`record_closure` の引数は list ではなく `{class_id: {"resolution","reason"}}` の dict ── list は unhashable type の TypeError、`{class_id: "<文字列>"}` は `'str' object has no attribute 'get'` で落ちる。
- `reject_clean` guard は 2026-07-22 に修正済み(commit 34378fd)。authored 欄のみを field 位置で走査し、注入された inventory path を除外する。それ以前は inventory に「clean」を名に含む実在ファイルがある repo で catalog 記録が構造的に不可能だった(ivy、agent-harness 自身の vendored `setuptools/.../clean.py` の2回)。メタ教訓: fail-closed の予約語 guard を「blob から path を substring 減算」で直すと、path がちょうど予約語の時に隣の authored verdict まで消し false-positive を false-negative にすり替える ── 除外は値でなく field 位置で行う。
- `blind_sweep.py init ROOT RUN_ID TARGET` の ROOT は state の置き場所であって repo root ではない。guard は 「state が target の中でないこと」しか見ないので `.` を渡すと素通りし、run 状態が repo 直下に untracked で湧いて 並走 session の commit に巻き込まれる。正しくは `~/.local/state/agent-harness/blind-sweep`。3回踏んでいて、処方は そのたび1段ずつ下がった。(1) 規則を書く → 読んだ同じ走行で踏んだので効かない。(2) `init` を打つ前に第1引数が `~/.local/state/` で始まっているか目視する → 締めの `git status` で `?? <run-id>/` を「他 session の作業物」と読んで 3日間素通りさせた走行が出たので、`??` 行に run.json を含む dir があれば自分の残骸として扱う、を足す。(3) それでも踏んだ回は MEMORY を一度も開いていなかった(step 0 の共有探索を飛ばして 0.5 に入った) ── 目視確認は MEMORY を読まない走行には届かないので、step 0 が終わるまで `init` を打たない、を手順の順序として固定する。
- `evidence_state._walk` が除外するのは `.git` だけ。`.git.broken` のような兄弟名の退避 git dir は snapshot に丸ごと入り object を全部ハッシュする(MSprimary で874件)。致命ではないが inventory が埋まるので plan では prefix skip を当てる。退避 git dir より遥かに多いのは仮想環境で、`.venv` を持つ repo は snapshot がほぼそれになる(2026-08-09 rika-chan-adk で 23962 件中 23926 件)。加えて lane が `uv`/`pytest`/`python3` を1回でも走らせると `__pycache__` が target 直下に湧いて snapshot guard が verdict を殺すので、`.venv` を持つ repo の lane prompt には「target に対して python を実行しない」を明示する ── 「read-only」だけでは足りない。
- provenance の線引きは「数値かどうか」でなく「その文書は行動のために読まれるか、保守のために読まれるか」。SKILL.md と reference/ は行動のためなので実測値は除去、script の module docstring は保守のためなのでそこが理由の置き場。この境界を decisions に書いておかないと毎走行で蒸し返す。
- 死んだ Workflow は journal から回収できる。killed になった run も完了済み agent の返り値は `~/.claude/projects/<proj>/<session>/subagents/workflows/<runId>/journal.jsonl` に残る。ただし journal は agent を id でしか持たないので、`agent-<id>.jsonl` の最初の user prompt を読んで自分で対応づける ── prompt に slug を入れておくと後で効く。`resumeFromRunId` は同一 session 限定なので、session をまたぐ回収は「回収データをファイルへ固定 → agent にそのファイルを読ませる継続 script」を書く形になる。

## harness runtime の癖

- The `GROK_CLAUDE_*` / `GROK_CURSOR_*` twins do not unload grok-native user skills under `~/.agents/skills/`. A grok worker that must not see `grill` (or any user skill) needs a temp HOME that keeps `~/.grok` and does not create `.agents` (d-ah-20260825-002). Cell-off is not that isolation. Seen 2026-08-25 on `question.py`; the grok-manual records the inspect output.
- runtime hook surface の drift は `harnessctl.py install --replace` で canonical から再設置し、`audit` と `doctor` の順で確認する。install が skill collision で止まった時の典型は「runtime が古い render(絶対パス表記)+ `__pycache__` を持ち canonical はチルダ可搬形」── diff を読んで無害を確認してから `--replace`(transaction backup が残る)。
- collision のもう一種は device-identity 不一致で、これに `--replace` を使うと誤り。managed 状態が `--machine mac-main` で入っているのに素の `install` を叩くと `--device <hostname>` で render され telemetry command が device 値だけ食い違う。正解は `--machine mac-main install` ── `--replace` は device identity を fork する。collision を見たら飛びつく前に rendered と installed の diff が device 値だけかを見る。
- skill 新設時、`description` frontmatter に山括弧(`<` `>`)を入れると skill-creator validator が install を止める。矢印の `->` も同じ理由で弾かれるので `→` を使う。body/reference の `<url>` は対象外。2026-08-02 に再発(2回目)、x-pulse の `from:<handle>`。今度は新設時ではなく commit 済みの SKILL.md に居座っていて、`validate --all` と `test_e2e_harness` の5件が HEAD でずっと赤だった ── この規則は「書く時」だけでなく「既に入っているものを疑う時」にも要る。検索は `python3 scripts/skillctl.py validate --all` 一発で足りる(27 skills を舐めて違反 skill 名を返す)。直しは検索語を潰さない形にする(`from:HANDLE`)。3回目(2026-08-04 atelier、また新設時: description に「/atelier +山括弧の引数表記」)── 新設 SKILL.md は書いた直後に validate を一発通すのが最安の予防。
- skill 名を変えたら `.claude/settings.local.json` の `skillOverrides` を必ず見る。キーが skill 名なので改名で孤児になり、owner が掛けた制限が黙って外れる。gitignore 済みで git では戻せないので触る前に控えを取る(2026-07-21 の superdeepresearch → arxiv で実際に踏んだ)。2026-08-02 に再発、ただし規模が違う ── 改名1件でなく退役の積み残しが9件同時(catchup / graft / ivy / orchestrate / personal-ops / stream / transplant / webcheck / yolo)、14キー中9キーが死んでいた。退役は改名より頻度が高いのに、この規則は改名しか見ていなかった。判定は3点セットで足りる: `skills/<name>` の有無・`registry.toml` の `[skills.<name>]`・`~/.claude/skills/<name>` の有無。3つとも無ければ孤児。同じ理由で `permissions.allow` も腐る ── repo が移動すると旧パス固定の許可が残り、2026-08-02 は `~/Projects/agent-harness` 配下の4件が死んでいた(現在地は `~/harness/agent-harness`)。
- skill の新設/復活の前に `docs/decisions/`(unit form の repo では `units/` も)を名前で grep する。unit form を採った repo(agent-harness: `docs/decisions/README.md` が freeze pointer)では旧 prose 台帳への追記は禁止で、反転は新しい unit + `supersedes` relation として書く(形式は `harness/global/reference/doc-governance-detail.md`)。
- skill の新設 install は `registry.toml` へ `[skills.<name>]` を追記して `skillctl.py install` に張らせる。手作業の `ln -s` は registry が防ぐ対象そのもの(parallel-ideation の註が根拠。2026-08-04 atelier で踏んで、登録+張り直しで回収)。
- registry から skill を外した時は managed-set ledger(`~/.local/state/agent-harness/managed/surfaces.json`)が前回 fingerprint と一致する symlink だけを次回 install で退役させる。手作業の削除は不要。status を持たない version-0 group manifest は interrupted recovery では committed として扱う。
- 退役 skill の残参照を探す時は `rg --hidden` を使う。通常の `rg` は tracked な `.ivy/` も無視する。
- このrepoは独立 skill 群の集合で root の Python/Node manifest を持たない。deadcode 検出器は候補抽出に使い、HTTP handler・parser callback・unittest lifecycle は framework 到達点として保持する。
- `harness/config/settings.toml` の render は `permissions`/`theme`/`model`/`effortLevel`/`skillOverrides`/`enabledPlugins` を forbidden key として reject する ── Claude UI が runtime で書き換える鍵なので harness が宣言すると毎 install で喧嘩する(scar 付き doctrine)。permission 系の不変条件は runtime の `~/.claude/settings.local.json`(harness 非管理)に置くのが唯一の道。かつ `permissions.deny` は Read/Glob/Write を塞ぐが raw `Bash(cat secret)` は塞がない。
- probe の `missing_local_command_paths` は「トークンが `$HOME` を含む」か「拡張子が .py/.sh/.ps1」の時しか存在検査しない。拡張子の無い外部スクリプトを絶対パスへ焼くと、消えても誰も報告しない hook になる(`hooks.toml` の `external_script` が `$HOME` 形のままなのはそのため)。`harnessctl.py` の `candidate.name == "_python"` guard は退役した anywhere-agents シムのためだけの1行で、検出器の方針判断ゆえ確信ゲートで surface に留めてある。
- plugin install は snapshot copy(`~/.claude/plugins/cache/<mkt>/<plug>/<version>/`)。source を直しても install 済みには届かず `--link` 相当は無い。symlink は install 時に実体化されるので相対 symlink は壊れない。marketplace の source は `./plugins/<name>` のような相対サブディレクトリでも通る。

## session scratchpad は resume で消える

- `/private/tmp/claude-501/<repo>/<session>/scratchpad/` は同一 session の resume/compact 再入で丸ごと空になる(2026-08-31 MSprimary で実測)。走行中の lane 入力(file list・entries.json)と、そこに置いた生成スクリプトが同時に死ぬ。lane 入力は run state(`~/.local/state/.../<run-id>/run.json` の catalog ノード)に逐語で残るので再物質化できる ── 出し直す lane には「ファイルは dispatch 直前に実在確認済み」と書く(researcher は不在を BLOCKED で返してくるだけで、勝手に捏造しないのは良い挙動)。
- 納品物の生成器を scratchpad にしか置かない形は、この wipe で「成果物はあるが再生成手段が無い」に落ちる。transcript の Write/Edit 追走で復元できるが、当時の失敗 Edit も記録されているので復元は混血になる ── 等価の証明は出荷済み成果物との全セル/全行 diff をゼロにするまでで、これ無しに「復元した」と書かない。生成器は repo 内(tracked)へ置くのが恒久解。

- 視覚 design で repo に残る実行資産は `harness/design-guard/` だけ(`visual_guard.py` = visual-guard PostToolUse hook の実体、`check_contrast.py`、`rule-suppress.toml`、`house-rules.md` = hook が rule id を読む錨)。hallmark と repo root の `design/` unit は 2026-08-06 退役(d-ah-20260806-009)で material は `~/harness/_retired/hallmark-2026-08-06/`、散文の house style(`visual-design.md`)は 2026-08-07 退役。build 層の後継は owner の open question。
- ivy 方法論 skill(design.md 含む)は 2026-07-19 退役、ivy の旧 rebake/view-rules enactment は未使用。

## permission classifier

- auto mode の classifier は `git push origin --delete <branch>` と `skillctl.py validate --all` を止めることがある。前者は surface へ落とす(merged 確認の sha を添える)。後者は owner に実行を頼む一行を返りに載せる ── 再試行や bash 迂回で押さない。

## 到達不能と書く前に

- サイトを「取れない」と判定する前に、そのサイト自身の機械可読面を訊く: `/robots.txt`・`/sitemap.xml`・`/feed`・`/rss.xml`。2026-07-31 design-seek で、HTML のトップを3つの道具(curl・WebFetch・自動 Chrome)で叩いて全部弾かれたのを根拠に land-book / lapa.ninja / pageflows を「壁」と断定したが、3つとも feed を公開していた(50件 / 100件 / 20件)。land-book の robots.txt は `ClaudeBot` `Claude-User` を名指しで歓迎し「content is crawlable」と書いてあった ── 壁どころか読んでくれと書いてある側を、壁と記録していた。
- 到達性はサイト単体の性質ではなく「サイト × 取得手段」の組の性質。同じ land-book が urllib には実ページ、curl と WebFetch には 403、自動 Chrome には Turnstile を返す。判定を書く時は必ずどの手で叩いたかを併記する。

## 修復は class に当てる、citation に当てない

- promoted class は「この機構がこう壊れている」で、lane が挙げた occurrence はその標本にすぎない。標本だけ直すと次の cycle が同じ class を別の行で再び挙げる。2026-08-09 rika-chan-adk で1走行のうちに2度: outbox 漏れの修復が `tab create` を `except BaseException` で包み、20行下の ready-poll は `except HerdrError` のまま残った(同じ timeout がまだ資源を残す)。gate の substitution 修復が pattern を足し、token 分類器という機構はそのままで、改行・`sh -c`・`xargs`・`env`・`git push` が同じ形で抜けた。直す前に「この class の全出現をどう数え上げるか」を先に決め、それが grep 一本で書けないなら機構ごと替える判断に倒す。
- 直したと台帳に書く時は、その主張を赤にできるテストが在るかを綴りで grep して確かめる。同じ走行で「9件を各1テストで修復」と書いた commit のうち2件は、`tests/` に識別子が0回しか出ない = revert しても緑のままだった。

## 片側だけの照合は同一性を言えない

- 複製が原本と同じかを「原本の全ファイルが在って中身も一致する」で確かめると、増えた
  ファイルが構造的に見えない。2026-08-17、vendored tree を upstream の git object hash と
  照合して「100 blob 一致・改変ゼロ」と報告したが、その時すでに自分が走らせた lint が
  `__pycache__/*.pyc` を木の中に書いており、照合は緑のまま素通りしていた。拾ったのは
  leak-check の DATAFILE で、同一性の検査ではない。
- 「無改変」は原本の側の性質ではなくディレクトリの側の性質なので、`upstream ⊆ local` と
  `local ⊆ upstream` の両方を数える。片側だけの数字を「byte-identical」と書かない。
- 走らせるだけで対象が汚れる道具がある(python の bytecode、pytest/ruff/mypy の cache)。
  無改変を約束した木に対しては `PYTHONDONTWRITEBYTECODE=1` のような抑制を dispatch 側で
  掛け、抑制が消えていないことを検査で固定する。blind-sweep の snapshot guard が同じ理由で
  verdict を殺すのと同じ機構で、こちらは licence の主張が嘘になる。

## 出自を仮定しない

- `~/.claude` 直下のファイルは owner の物とは限らない。gitignore が root 直下を全部落とすので履歴が無く、出自を問う手がかりが面に無い。2026-07-15、`statusline.py` と `agent-quota.py` を owner の物と仮定して ADR を書き畳んだが、実体は `yzhao062/anywhere-agents` の Apache-2.0 コードだった(upstream 134行中128行が逐語)。
- 「二重化している」「参照が宙吊り」「docstring が実態と違う」を自分の repo の欠陥と読む前に、外から来た物が外の文脈を連れてきた形を疑う。上の件では57行の逐語重複も宙吊りの plan 参照も upstream 自身の物だった。「直しておいた」と書く前に、それが誰の欠陥かを一度問う。
- 「このパスが無い」を単発の腐りと読まない。前身の構成(兄弟モジュール、分割前の repo)の地層が広範囲に残ることがあり、被参照リスト・前提コメント・`sys.path` への注入がまとめてその時代を指す。1件を直すのでなく、どの世代の残骸かを先に決める。
- オラクル: 競合調査のクローンが `/private/tmp/agent-harness-research-20260715/`、refactor 前の原型が `~/.local/state/agent-harness/transactions/*/backups/`。
- 出自の誤りは decisions へ追記で訂正する(append-only)。帰属を付けるかは owner 枠。

## 出典索引

- 置き場は `_dev/sources.md`(gitignore)。書くのは「何を・どこから」と「借りたか/見送ったか」の2つだけで、改変内容は書かない ── 次の編集で腐って索引が嘘をつく。git が diff を持つ。
- 外から来た物を見たら索引を引く。索引に無い外来物を見つけたら足す(2026-07-15 に superpowers が無かった)。

## 消す前と出す前

- CLI を持つ script を触ったら、その subcommand を1回実際に起動する。gh-seek は `sweep.py budget` を `set_defaults(fn=...)` と書いて ship し、SKILL.md が手順として載せた command が起動即 AttributeError だった。unit test 62本も smoke test も pure function を直接呼んでいて CLI を1度も通していなかった。
- `_dev/` が gitignore の skill を消す時は、消す前に `_dev/` の中身を数える。tracked 側しか見ていないと、どこにも複製の無い append-only 台帳を `git rm` が黙って道連れにする。2026-08-06 の search line 退役でそれで8本の decisions が消える寸前だった。
- fixture や case を足したら、登録側(`tests/index.ts` の配列、suite の一覧)にも1行足す。ファイルを置くだけでは分母が動かず、gate は緑のまま新しい検体を1度も走らせない。
- working-tree の削除は C0 前に必ず ledger と突合する。削除=撤去とは限らず、生きた参照を持つ耐久面が pending 削除で居ることがある(MSprimary の `.lavish/decision-*.html`)── その時は commit せず restore が正。
- repo をクラウド同期(Google Drive など)経由で移送しない。`.git` の loose object と ref を落として履歴が復元不能になる(2026-07-23 MSprimary)。移送は bundle か clone で。

## worker の暴走

- 依頼していない commit を打つ worker がいる。implementer prompt には「変更は working tree に置いて返す・commit しない」を明示する。事後に気づいても、他セッションの commit が上に積まれていたら revert しない。
- `t1_test.py` のような検証スクリプトを repo 直下に作る worker もいる。scratchpad を渡していても起きるので、prompt で置き場を名指しする。

# repo 別

repo 自身の docs が一次を持つ。ここに書くのは repo を読んでも出てこない物だけ ── owner の裁定、承認済み例外、回収待ちの実体。四役の場所・依存の版・gate の構成・ディレクトリの由来は書かない(その repo の入口 doc と `ls` で出る方が速く、写しは必ず先に腐る)。scope に入っている repo の節だけを読む。

## harness-polish(`~/Projects/harness-polish`)

- atelier 専任の統治 repo で、数時間単位の live run(batch.mjs + grok worker)を抱えがち。走行前の skip 判断は共通「走行順序」の live run 節に従う ── 2026-08-05 に2回、いずれも owner 明示 skip。

## Ivy(`~/Projects/ivy`)

- 一次は ivy 自身の docs が持つ(不変条件と四役=`CLAUDE.md`、API 契約=`templates/ivy-serve.py` 冒頭、設計=`_dev/architecture.md`)。app 内部はこの memory に写さない。
- ivy は純 viewer(serve + 配信時 strike 注入)。方法論 skill と焼き機構(rebake / view-rules / 各 baker + gate)は 2026-07-19 に退役済みで、過去 doc の `skills/ivy/…` 表記は史実であって live path でない。視覚 design で動く実行資産は agent-harness の `harness/design-guard/` だけ。
- `.ivy/*.html` の追跡外(stream / selfmodel / attention / foundation)は退役 baker の凍結出力なので触らない。追跡下の view(`git ls-files .ivy` が正)だけが人の面で、直す時は見出しコメントでなく本文まで読む。

## lab_akatsuki_pipeline

- pipeline_13 の「凍結(検証参照アーム)」は 2026-07-30 にオーナー裁定で解除された。以後の変更可否は都度裁定で、既定の申し送り倒しは当てはまらない。
- 四役ディレクトリの `docs/` への rename はこの repo が明示的に却下している。提案しない。
- `.ivy` の view をコミットする旧規約は撤廃済み。閲覧面は `<module>/成果物/` 側にある。
- `leak_scan --tracked` の DATAFILE warn 2件(`deploy/db/tables.csv`・`_shared/rules.db`)は 2026-07-30 の裁定で通してよい。同日に追跡下 PII 2件を `git rm --cached` 済み(ディスクには残す)。履歴側の除去は `git-filter-repo` + Bitbucket への force-push になるため owner の裁定待ち。
- TODO/STATUS の `**` 強調と em-dash は owner 側の既存文。自分が足した行でなければ surface に留める。
- aegis は `aegis/成果物/` で自己統治する。pipe13 側の走行で aegis の退役層参照(`axes/` `judges/` `engine.py` `brain.md`)を起票しない。

## dotfiles

- leak_scan の email pattern が `git@github.com:` clone URL に誤検知した件は解決済み(d-ah-20260726-004)。再指摘しない。

## MSprimary(`~/Projects/MSprimary`)

- 実データ133件が未回収(`data/sampledata/` の申込書PDF36件と正解データ)。手順は `_dev/migration-2026-07-23/RECOVERY-ORDER.md` を元PCで実行。この repo で「参照先が無い」を全部 stale と読むと誤る ── 回収対象リストは意図的な参照で、`OCRエンジン/scripts/spec_overlay.py:32` の `SPEC_XLSX` も回収待ち。
- `.git.broken` と `_dev/migration-2026-07-23/` は 2026-07-23 の履歴喪失の退避物と診断記録。回収と全ゲート通過まで消さない。
- CLAUDE.md 自身が「このファイルを信じすぎない・まず実体を見る」と明記する型。
- 金庫 `/Users/Shared/msvault`(msscorer 所有・700)は台帳上「2026-08-30 撤去」だが物理的に残存(2026-08-31 実測)。teardown は sudo が要る owner 作業なので、wall/ の vault 儀式スクリプト群(teardown_vault.sh 等)を残骸として消さない ── 物理撤去が済むまで道具。 <!-- leak-ok: 撤去待ち金庫の固定パス(共有領域・個人homeではない)。次走行が実在確認に使う -->
- `audit.py check` の lint 行(digits4+/example・既存プロンプト20件)は advisory の既存条件で、tamper 行だけが行動対象(worker/audit を正当に変えたら `audit.py baseline` で再凍結が処方箋=knowledge 準拠)。

## xlsx-jsf(`~/harness/xlsx-jsf`)

- TODO が冒頭で「Rationale never lives here」と宣言しながら Active 全項目が理由を抱えている。global との乖離が decisions に無い未裁定事項で、畳むか記録するかは owner 枠 ── 走行のたびに新規 finding として立てない。
- 計測コーパスは repo 外の生きた業務ディレクトリに散っていて一覧が無い(一覧化は TODO の P1)。

## paper-log(`~/paper-log`)

- `~/.claude/skills/paper-log` が repo root への symlink なので、skill-shape の directory gate は構造的に鳴り続ける。owner 受容済みで、TODO に trigger 付きで Deferred ── 再指摘しない。
- `papers/.gitkeep`・`sources/.gitkeep`、および `.pytest_cache` の消えたテスト名は 2026-07-30 に「残す」で裁定済み。残骸として再度上げない。
- SKILL.md 本文と decisions が日本語である件は、global の言語方針と承認済み実装計画が食い違う未裁定(TODO の P2)。走行のたびに新規 finding として立てない。
