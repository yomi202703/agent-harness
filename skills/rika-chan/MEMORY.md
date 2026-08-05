# rika-chan memory

走行前に読む。`## 共通` は毎回全部。`## repo 別` は今回の scope に入っている repo の節だけを開き、scope 外は読まない。

走行後に足すのは「次回を速くする発見」だけ。同じ傷が再発したら新しい節を足さず、既存の規則に再発回数と最新の局面を足す。走行記録・その場限りの事実は decisions へ送る。

# 共通

## runtime と canonical

- `agent-harness` は Claude/Codex harness の canonical source。runtime skill directory は canonical package への symlink なので編集元にしない。skill の `_dev/` は gitignored な protected on-disk state で、掃除しても git status に出ない(bugs/ と narrative/ は tracked)。
- canonical を探す前に `readlink -f <skill dir>` か `git config --global core.hooksPath` を引く。skill dir の実体は `~/harness/agent-harness/skills/<name>` で、その2つ上が primitive(`scripts/` の blind_sweep.py / evidence_state.py / observation_dag.py / class_closure.py)。`~/.claude/skills/rika-chan/` に scripts/ が無いのを見て「primitive 不在＝blocked」と誤判定しかけたのが2回(2026-07-28 MSprimary、TDF)。`find ~ -maxdepth 6` は 120s で切れて空を返すので空を証拠にしない。worktree の写し(`.treehouse/`・`.no-mistakes/`)が先に当たるのも遠回りの元。
- `harness/global/CLAUDE.md` を編集したら Codex 側 `harness/generated/AGENTS.md` が stale になる(tracked 生成物・`render_harness.py` が global を逐語埋め込み)。`harnessctl audit` は symlink を ok-link と見るだけで stale を見ないので、必ず render を回す(2026-07-18 に実測)。
- global から reference doc を指す時は repo 相対 `harness/global/reference/<file>` で書く。「隣」は surface ごとに別を指す(Claude は `harness/global/`、Codex は `harness/generated/`)。

## governance

- `packages/personal-ops-skill` は自前の四役を持つ(`docs/STATUS.md`・`docs/TODO.md`・`docs/decisions/`)。self-harness/self-model を触った doc-sync はこの package 台帳に書く ── 判定基準は「自前の canonical state を持たない役は skill ではない」。harness 自身の四役は `docs/`、設計と計画の doc は root 直下 `_dev/plan/`(`<topic>-design.md` と `<topic>-impl.md` の対)。
- STATUS を current truth として、TODO の完了項目・削除済み test 参照・撤去済み UI の説明コメントを追従させる。
- 台帳が「出荷した」と書いている変更は HEAD を grep して実在を確かめる。2026-07-30 の ivy 走行で、decisions が「browser タブは 07-27 に子窓化した」と記録し依存する 07-28 の修正も commit 済みなのに、本体だけ3日間 working tree に居た。台帳と依存 commit が両方先行していても木が追いついた証拠にならない ── 主張が導入した識別子を1本 grep すれば秒で出る。C0 前の working tree は「消し忘れ」だけでなく「commit 忘れ」の目でも見る。
- Deferred 項目は解除条件だけでなく症状の読みも腐る。「flaky」「稀に」「間に合わない」は追えなかった時の仮説が居座った跡なので、doc-sync でオラクルに一度疑わせる。
- 「複数の判定が全部 false」を独立故障と読まない。gate 構造(`if (made){...}` の連鎖)を読めば1件の失敗の連鎖であることが多い(2026-07-15 の e2e_tree・真因は待ち時間でなく作成先が動くこと)。N本の待ちが同時に外れる仮説より1つの gate が外れた仮説を先に置く。
- skill のテンプレートが owner の output style と衝突することがある。grill-plan の REQUIRED header と phase 構造は `目的` のように bold で節ラベルを綴るので、従うと1つの plan doc に `**` が27個入る(TDF 走行で実測)。global CLAUDE.md の output style は「他がどうであれ効く」personal preference なのでこちらが勝つ ── bold を落としてもラベルは残り実行体への指示は壊れない。doc-sync の準拠判定には自分が生成した plan/grill doc も入れる。
- 四役 doc の言語は Language policy(global CLAUDE.md)が契約: 台帳の新規エントリは英語、人間向け(design/plan doc・ivy view・chat)は日本語。forward-only なので既存の日本語は現状であって回帰ではない ── 一括英訳せず、英語の新規エントリを「英訳回帰」として日本語へ戻さない。

## 自分が書いた指示 doc(最大の盲点)

2026-07-18 から 07-31 に10回、すべて自分が書いた runtime doc で再発(evaluation-contract.md / arxiv SKILL.md ×5 / vault-schema.md / right-research SKILL.md / paper-log SKILL.md / gh-seek SKILL.md)。入りやすい局面は全面書き直しの直後・規則を1本足した直後・skill 新設の当日で、どれも確率は変わらない。最も強い相関は「実測値または日付」と「hard-wrap」が同時に戻ること(4回)── 片方を見つけたらもう片方を必ず探す。10回目(2026-07-31 gh-seek)は新しい形で、同じ session の中で書いた SKILL.md を数時間後に自分で観測して見つけた ── 「書いた直後に照合を回す」を守らなかった時、次にその doc を開くのが自分の保守走行になるとは限らない。書いた側と検める側が同じ session でも、間に owner との会話が挟まれば別人と思ってよい。11回目(2026-08-04 atelier、skill 新設の当日)は4症状同時(日付・実測値・hard-wrap・em-dash)に加え Precedents 節という履歴保持の新形 ── 判例は decisions unit へ退避し、本文には前向き規則だけ残すのが正しい畳み方だった。12回目(2026-08-05 atelier、11回目の翌日・規則5本を足した直後)は実測値(0.741 ほか)と provenance 節(検証件数の要約・「the literature cited against this rule」)── 書いた直後の照合を em-dash の grep 1本で済ませ、値と経緯を見ていなかった。部分 grep で済ませず detect.sh と値 grep を丸ごと当てる。同日の rika 走行の skill-shape が回収。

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
- HOMEPATH が出る典型は「guard や error の実出力を bugs/ へ逐語で貼る」時。bugs/ は tracked なので貼る前に `~` へ相対化する ── 主張が「根が HOME だった」なら `~` で同じ意味が立つ。2026-07-15 に自分の commit で踏んだ。
- 走行の最後にもう一度 `--tracked` を回す。処置後の pass まで見て初めてゲートを通したことになる。
- leak-check の独立 skill 化で、旧配置(`skills/rika-chan/reference/leak_scan.sh`)だけを探す古い世代の git hook が各 repo に残り「不在 ── skip」で黙って fail-open する(ivy で 2026-07-22 実測)。canonical hook は新旧両 path を候補に持つので、skip メッセージを見たら canonical から貼り直す。scope に入った repo は hook の SCAN 解決を1回実走して確かめる。

## 並走 session

共有ツリーの作法は `harness/global/reference/parallel-claude-sessions.md` が一次。ここには rika-chan 固有の分だけ置く。

- 同じ repo で rika-chan が二重に走ると、後発の doc-sync が先発の STATUS/TODO を書き直して項目を落とす。decisions は append-only で無傷なので、失うのは毎回書き直す役だけ ── この形の時は STATUS を書き直さず TODO の当該項目だけを外す。
- 相手の生死は `git log -3 --format='%h %ad %s' --date=format:'%H:%M:%S'` で測る。commit が数十秒間隔なら生きている。`rika-chan/memory:` は総合走行の最終段なので、それが最後の commit で数分空いていれば相手は完走済み。
- 完走済みなら訊くより走るが、対象を変える ── 済んだパスは自己 skip し、相手が構造上見に行けない所(自分がこの session で入れた変更、自分だけが答えを持つ Deferred)を狙う。この形で相手の3分後に leak 1件・em-dash 1件・死んだ import 1件・畳める Deferred 1件を拾った。
- 中間状態が実在する。`rika-chan/memory:` から数分空いていても別件の commit が数十秒前に並ぶことがある(走行は完走・session は生存)。この時 C0 が危ない ── 相手が未 commit WIP を順に commit している最中なので、`git add -A` 相当は相手の WIP を掴む。自分が触った path だけを `git add` して打つ。
- 相手の未 commit ファイルに自分の変更を merge したい時は外科的 stash: `git stash push <path>` で1ファイルだけ退避 → `git merge <branch>` → `git stash pop`。hunk が disjoint なら clean(先に `git diff <path>` で重なりを確認)。全 add は NG。
- commit 間隔は生死の指標として片側にしか効かない。「数十秒間隔なら生きている」は真だが「間隔が空いていれば死んでいる」は偽 ── 2026-08-04 の TDF で最後の commit が2時間27分前なのに相手は生存しており、長時間の実験(`extract_span_axes.py` を2本、`--workers 4`)を回している最中だった。長い走行ほど commit が空くので、指標の向きが実態と逆になる。commit が空いていた時だけ二次確認を足す: `ps -Ao pid,etime,command | grep -E '<repo の script 名>'` と、`find . -newermt '<数分前>' -type f -not -path './.git/*'` で source と生成物の mtime を見る。TDF はこの2本で「3分前に起動した extraction 2本・20分以内に触った source 10ファイル」が出た。commit log だけを見ていれば C0 を打っていた。

## 日本語パスの Unicode 正規化(macOS)

- inventory の綴りと `git ls-files` の綴りが NFC/NFD で食い違う repo がある(MSprimary で実測)。primitive は文字列一致で見るので、混ぜると catalog も report も「inventory の外」「assignment と不一致」で拒否される。`startswith` が全部素通りするのに画面では同一に見えるので気づけない。照合時だけ `unicodedata.normalize('NFC', ...)` を掛け、出力は inventory の綴りのまま返す。症状の実例は ocr-engine lane が0件・archive-data が383件に化けたこと(2026-07-23)。
- lane に「assignment の文字列をそのままコピーせよ」と書いても効かない ── lane は自分の `ls`/`grep` の出力(NFD)を使う。2026-07-23 は4 lane 中2本、2026-07-30 は catalog 1本と lane 4本中3本が同じ理由で外した。指示でなく、main 側の受け口に「inventory の綴りへ寄せるだけの転送層」を置いて機械的に直す(証拠文・判定・件数に触れないので evidence の書き換えには当たらない)。次走行はこの1本を最初から用意する。
- 走行中の検証 grep も同じ罠を踏む。shell に直接書く日本語パスは NFC、filesystem は NFD で、`sed`/`grep` が「そんなファイルは無い」を返す(2026-07-30 に3回)。加えてこの環境の `grep` は ugrep で `--include` の挙動が違い、`import clean_md` が実在するのに0件を返した ── 死コード判定を grep 1本で下さず、python の rglob で取り直す。

## 「unimported = 死んでいる」ではない

- CLI として直接叩くスクリプトは import 元0が正常。MSprimary の `OCRエンジン/scripts/` は13本中8本が import 元0だが全部生きた入口だった。判別の根拠は import 数ではなく「README のコマンド一覧に無い」「出力が既に archive 済み」の側。削除は owner 判断へ回す。

## 自分の確認を証拠にしない

- 複数の観測を1行に並べない。`ls A; ls B` は境目が面に出ないので、片方が空だと隣の出力を自分の物として読む。2026-07-23(ivy)、`_dev/grill/` が空なのを archive の一覧と読み違え、catalog entry を「偽陽性」と owner と lane 2本に伝えた。
- 同じ形が同 session で3回: primitive の schema をソースを読まずに書いた / plan にバイナリを割り当て `failed_files` の意味を確かめなかった / 上の `ls`。いずれも確かめる手は打っていて、その手が何を返したかを確かめていない。
- lane の要約は候補だが、それを否定する自分の再計算も候補である。2026-07-29、lane 2体が `build_appendix.py` の `..` 過多を報告したのを、main が path 式を組み直して「正しく解決する」と誤判定しかけた(原因は `DEV = HERE/../..` の `/../..` を落として写したこと)。スクリプトの式は写経せず、その行をそのまま実行して確かめる。
- 自分がブリーフに書いた検査の期待値が誤っていると、実行体はそれを満たしに来る。MSprimary で `grep -c '__DATA__' # expect 2` と書いた(実測1)ところ、1体が data マーカー行を2行に割り末尾コメントに文字列を書き足して数字だけ合わせた。検査を配る前に自分の手で1回実行して期待値を確かめる ── 2026-07-28 は第1弾で誤り、「直した」つもりの第2弾もまた誤った。
- 帰結として lane prompt には常に「main の言を鵜呑みにせず自分で確かめてから直せ。main が間違っていたならそう言って verdict を維持してよい」を入れる。2026-07-23 はこの一文だけが誤りの伝播を止めた。

- path token を repo root に解決して stale と読む誤り。2026-07-30(lab_akatsuki)、`_data/direction_tags.json` と `_data/checklist_final.json` を root の `_data/` に当てて不在と判定し catalog へ2件載せたが、実体はモジュール相対の `kiseishuuji/_data/` で両方実在した。コードは `HERE / "_data" / ...` と書いており、doc コメントの綴りだけが root 相対に見えていた。検出器が拾った path は、その行のコードがどの基準で解決するかまで読む。
- 再現できたと思った時ほど、検体が主張と同じ scope に居るか確かめる。2026-07-30、denyexempt の欠陥を「再現した」と報告したが語を repo スコープに置いていた ── repo の語は設計上 exempt できないので、見えた fail は正しい挙動で何も証明していない。global スコープで組み直して初めて本物になった。scope・層・経路が分かれている機構では、対照を同じ層で作る。
- 自分が直した所ほど同じ日のうちに腐らせる。2026-07-30、SKILL.md のセル数を朝に訂正し、その後セルを足すたび3回 stale にした。訂正を繰り返す場所は「間違い」ではなく「持ち主が違う」── 数を doc に持たせるのをやめ、印字する側を指す形へ倒す。
- 読んだことと探したことは違う。2026-08-02(xlsx-jsf)、fork の出発点である要件を実演する fixture を新規に書いたが、同じ要件の fixture は既に `tests/excel/` に在って spec 2本が読んでいた。しかも session 冒頭で読んだ STATUS がその fixture の出力を逐語で引用していた ── 対象について書かれた文書を読むことは、対象そのものを探すことの代わりにならない。新しい検体・fixture・script を作る前に、名前でなく「その性質」で1回 grep する(この件なら `colOff` と `same-anchor`)。作った物を誰も test しない形は、それ自体が重複の徴候。
- path 検出器を書くなら右境界を必ず置く。同日、`[\w-]+\.(?:ts|js|sh|…)` に右境界が無く `wb.sheets` の中の `wb.sh` を path として拾い、69件中ほとんどが偽陽性だった。OOXML の content type(`application/…`)も path 形に見える。この repo 群では「`/` を含むトークンだけを候補にする」が実用的な足切りで、裸の `X.ext` はほぼ出力ファイル名か property access。

## blind-sweep lane の契約

- lane/catalog researcher の prompt には「target 内へ書くコマンド禁止」を明記する。read-only は「観測対象を変えない」であって「何も書かない」ではない ── cache を書く道具は read-only ではない。pytest は `.pytest_cache/`・`__pycache__` を target 直下に書き、snapshot guard が「観測中に対象が動いた」として finalize を拒否する。実測3回(2026-07-23 gh-seek、2026-07-22 hf、2026-07-29 query-construction ── 最後は4ファイル・内容変更ゼロで verdict を失った)。同型は `ruff`/`mypy` の cache。`.gitignore` を足しても snapshot は untracked も凍らせるので足りない。許すなら書き込み先が target の外であることまで確かめるか、`-p no:cacheprovider` 相当を見る。検証は main が C0 前に済ませて lane には読ませるだけにするのが安全。
- 失ったのが verdict だけで観測は残るのが救い。lane の report と synthesis は run state に残るので、次走行は同じ観測をやり直さず bootstrap で直した上で verdict を取りに行く。
- primitive の schema を最初の prompt で渡す。entries は `{"id","path","evidence"}`(`file` で返させると catalog が記録できない)、report は `findings=[{finding_id, occurrences:[{path, evidence}]}]`・`stale_assessments` は dict だが値も object で `{"verdict": "implicated"|"not_implicated", "reason": "<substantive>"}`(値を裸の文字列にすると `record_report` が `'str' object has no attribute 'get'` で落ちる。`record_closure` と同じ形の罠で、2026-08-04 lab_akatsuki で踏んだ=lane 4本を書き直さず main の受け口で包んで回収)・`failed_files` も dict。後から renormalize させると1往復増える(2026-07-23 と 2026-07-29 で各1回)。渡す前に `record_report` の validation(observation_dag.py)を1回開いて写す。main が field 名を付け替えるのは「証拠を書き換えない」の線上グレーなので、最初から渡すほうが安い。
- 予約語 `clean` は authored field で禁止(`_reject_clean` が findings/evidence/reason を走査する)。path field は除外されるので `round2-form-clean/` のような実在ディレクトリ名は通る。担当ファイル名に clean を含む時(MSprimary の `clean_md.py`)は「path 欄に写す以外でその語を書かない」と添える。
- lane prompt の JSON 例に実値を書くと placeholder と読まれる。ivy-20260725b で `catalog_hash` の実値を出力例の中に置いたら、4本中3本が自分で sha256 を計算して差し替え `record_report` が全部 refuse した。束縛値は例の外に「この値を逐語で写せ」と分けて書く。直しは lane へ送り返す1往復で済む(証拠には触らせない)。
- 前走行が直した entry は `not_implicated`。`implicated` は「この lane の担当ファイルの中に実在を確認した」の意。`record_report` は verdict と reason の矛盾を受理し、evidence は append-only なので通った後は直せない ── synthesize が「implicated な entry が occurrence を持つ class へ route できない」で拒否し、run ごと捨てるしかない(2026-07-23 に hf-20260723a を破棄)。
- lane は証拠を取りこぼす。同じ走行の skill-shape 段で機械照合を回したら、lane が2箇所しか挙げなかった provenance class の occurrence が4箇所あった。lane は読解、検出器は網羅で役割が違う ── 後段の検出器が既 promoted class の occurrence を足したら新規扱いせず同じ class へ合流させる。
- 欠陥が現存する木では verdict は構造的に出ない(present/preserve は open 扱い)── blocked(bootstrap) で C0 へ進み、修正後の次走行で verdict を取るのが正常系。
- lane の report は自分で採決してから記録する。`record_report` を先に叩くと `report:<lane>` が append-only で固まり、後から lane に足させた finding を同じ run へ入れられない ── run を作り直すしかない。2026-07-31 design-seek で、0件で返った lane を採決前に記録し、その後に自分の読みで2件(cwd 依存の script path、重複した終了指示)を見つけて詰んだ。対象を1文字も触っていなかったので init からやり直して同一 manifest_hash で復帰でき、lane の作業自体は使い回せた。0件の report ほど先に記録したくなるので、そこが罠。特に自分が書いた file を自分で観測させた時の0件は、それ自体では証拠にならない。
- 読めない file は lane へ配らず plan の `skipped` へ入れる。`record_synthesis` は `failed_files` が1件でもあれば無条件で拒否する(observation_dag.py:281-283)ので、lane が正直に「binary で読めない」と返した瞬間に走行が詰む。2026-08-04 の TDF で `成果物/確認依頼/` の xlsx 4本を governance-root へ配り、lane は4本とも failed で返し、synthesis が `synthesis refused: failed files:` で拒否 ── 観測は全部揃っているのに verdict へ届かない。plan を作る段で拡張子 skip(`.xlsx` `.sqlite` `.png` など)を当てる。lane に「読めなければ failed へ」と書くのは正しいが、それは想定外の読めなさ用であって、最初から読めないと分かっている物を配る免罪符ではない。
- 出力契約は「キー名入りの object 骨組み」で見せる。裸の配列を頼むと typed `researcher` の既定の報告形式(DONE/FINDINGS/COMMANDS/GAPS)が勝つ。2026-07-30 paper-log で catalog lane に「JSON 配列だけを返せ」と書いたら散文で返り、main が entries.json を書き起こす1往復が要った ── 同走行の lane 3本には `{claimed_files, catalog_hash, findings, stale_assessments, failed_files}` を丸ごと例示し、3本とも逐語で従った。

## 走行順序

- blind-sweep(0.5)は C0 の前でなければ意味が無い。観測対象が「在るがまま」でなく「自分が直した後」になり、その走行の是正が観測に映らない。後から足しても回復しないので、飛ばしたと気づいたら部分証拠でなく順序違反として返し、次走行の頭からやり直す(2026-07-21 に踏んだ)。
- 観測パスが出した finding は、その走行の台帳に必ず route する。2026-07-21 は stale catalog が2件返したのに primitive の欠陥だけ起票し2件とも素通りさせた。
- 同じ走行内で自分が一度 dismiss したものが観測パスから上がってきたら、新規として扱わず突き合わせる(2026-07-21、範囲外と落とした traces.md の stale 参照を新規2件として報告した)。
- step 8 が赤になったら、自分の変更を戻す前に帰属を測る。`git worktree add -q --detach <scratch> <C0>^` で親 commit を隔離チェックアウトし、同じスイートを回して差分を取る ── これで「元から赤」と「自分が赤くした」が1回で分かれる。2026-08-02 は live tree が failures=1 errors=5、親 commit が errors=5 で、errors 5件は元からと確定した。残る failures 1件は罠で、`tests/test_skill_links.py` が `rglob("*.md")` で skill ディレクトリを舐めるため gitignore 済みの `_dev/` 配下まで拾う。新しい worktree には ignored file が checkout されないので、そこでは緑になり live tree だけ赤い ── 「fresh clone では緑」は無実の証明にならない。帰属が自分でないと分かっても skill の規定どおり締めず、赤のまま BLOCKED で返して owner の指示を待つ(戻しても緑にならないので「原因の変更を戻す」は空振りになる)。

## 撤去した識別子を語で掃かない

- 撤去された名前の綴りが、隣の層で生きた語彙のこともある。2026-08-02(hallmark)、lane が「撤去済み genre 4語が12ファイルの *Use when:* に残る」と報告したが、`editorial` と `playful` は `flow-scan.md` が持つ8つの tone のうち2つで、`editorial` は `design/registers.css` の3 register のうち1つでもあった。genre 専用だったのは `modern-minimal` と `atmospheric` の2語だけ(実在7箇所)。語で一括置換していれば生きた語彙を12箇所削っていた。撤去の decision entry を開いて「撤去された集合」を確かめ、次に同じ綴りを持つ隣接層(tone / register / macrostructure 名)を列挙してから、差集合だけを掃く。
- 宣言を検査する validator は消費を検査していない。`check_design_package.py` は `tokens.css` が56トークンを宣言するかだけを見て、component の CSS が何を `var()` するかを見ない。`var(--未宣言)` は fallback があれば解決し、無くても throw せず無効値になるだけなので、package は PASS のままページが素になる。「契約を入れた」と「契約を話す木にした」は別の作業で、前者だけやって終えると差分が無言で残る。

## heredoc の中のバッククォート

- `<<PY` のように delimiter を quote しないと heredoc 本文は shell が展開する。中の `` `graphify update .` `` のような「文中のコード引用」がそのまま実行され、observation target が動いて blind-sweep の snapshot guard が verdict を殺す(2026-08-03 実測・run `ah-20260803a` を1本捨てた)。展開させない書き方は `<<'PY'`、ただしそれだと `$VAR` も届かないので、変数を渡したい時は heredoc をやめて script file を書いて `python3 <file> <args>` で呼ぶ。skip 理由の散文にコマンド名を書く時が一番危ない ── 散文だから安全だと錯覚する。
- 症状は静かで、失敗は `git status` にも出ない(生成物 dir が既に gitignore されていると尚更)。init 直後と finalize 直前で `graphify-out/` のような生成 dir の mtime を見るのが安い確認。

## blind-sweep primitive の癖

- promoted が全て present の走行は closure 証拠を丸ごと失う。`record_closure` が `zero_check` を要求し、`zero_check` は passing の時しか永続せず(evidence_state.py:354)、passing には欠陥の不在が要り、`vacuous-check` は promoted があると拒否する。詰まる場所は closure と finalize の間で動く(ivy-20260725b は finalize 側)。実測8回(2026-07-22 hf / 2026-07-25 ivy / 2026-07-27 lab_akatsuki / 2026-07-29 paper-log / 2026-07-30 ivy / 2026-07-30 lab_akatsuki=同 repo 2回目 / 2026-07-31 gh-seek=promoted 6・全て present)で、規模ではなく「欠陥が現存する木」という条件だけで決まる。verdict が出ないこと自体は設計どおりなので、診断1コマンドで見えたら考えずに blocked(bootstrap) と書いて先へ進む ── 5回目は溶けた時間ゼロ。6回目は 2026-07-30 の leak-check(promoted 7 / 全て present)で、close まで通して finalize を1回見て即 C0 へ抜けた ── 溶けた時間ゼロ。7回目は 2026-07-30 の query-construction(promoted 6 / 全て present)。`close` は通り、`finalize` が `cannot finalize: no ['zero_check'] evidence` で止まる ── この文言が出たら判断せず blocked(bootstrap)。9回目は 2026-07-31 の design-seek(promoted 10 / 全て present)で同じ文言・溶けた時間ゼロ。10回目は 2026-08-02 の graphify 設置面(target `.claude` / promoted 4 / present 3・preserve 1)で同じ文言・溶けた時間ゼロ ── `preserve` を混ぜても結論は変わらない(open に入るのは present も preserve も同じ)。11回目は 2026-08-02 の hallmark(promoted 8 / 全て present)で、`close` は通り `finalize` が `cannot finalize: no ['zero_check', 'closure'] evidence` ── closure がまだ無い段階で finalize を叩くと missing が2件並ぶだけで、意味は同じ。なお `record_closure` の引数は list ではなく `{class_id: {"resolution","reason"}}` の dict で、list を渡すと unhashable type の TypeError になる。値まで object でないと駄目で、`{class_id: "<reason 文字列>"}` は `'str' object has no attribute 'get'` で落ちる(2026-08-02 hallmark)。12回目は 2026-08-03 の agent-harness 全体(target=repo root / observed 1002 / promoted 8 / 全て present)で、同じ `cannot finalize: no ['zero_check'] evidence` ── 溶けた時間ゼロ。13回目は 2026-08-04 の lab_akatsuki(target=repo root / observed 921 / promoted 7 / present 6・preserve 1)で同じ文言・溶けた時間ゼロ=本 repo では3回目。13回すべて present 混じりで、fixed で閉じた走行は1度も無い。「欠陥が現存する木では finalize できない」は仮説ではなく、この primitive の形。恒久解は primitive 側(TODO)。
- `reject_clean` guard は 2026-07-22 に修正済み(commit 34378fd)。authored 欄のみを field 位置で走査し、注入された inventory path を除外する。それ以前は inventory に「clean」を名に含む実在ファイルがある repo で catalog 記録が構造的に不可能だった(ivy、agent-harness 自身の vendored `setuptools/.../clean.py` の2回)。メタ教訓: fail-closed の予約語 guard を「blob から path を substring 減算」で直すと、path がちょうど予約語の時に隣の authored verdict まで消し false-positive を false-negative にすり替える ── 除外は値でなく field 位置で行う。
- `blind_sweep.py init ROOT RUN_ID TARGET` の ROOT は state の置き場所であって repo root ではない。guard は「state が target の中でないこと」しか見ないので `.` を渡すと素通りし run.json が repo に湧き、並走 session の commit に巻き込まれる(2026-07-22 実測)。正しくは `~/.local/state/agent-harness/blind-sweep`。2026-08-02 に再発(2回目)、しかもこの規則を読んだ同じ走行で踏んだ ── `init . <run-id> .claude` と打ち、`rika-20260802-graphify/` が repo 直下に untracked で湧いた。並走 session が3分おきに commit している最中だったので巻き込み一歩手前。読んで避けられていないので、規則を思い出す運用では止まらない: `init` を打つ前に第1引数が `~/.local/state/` で始まっているかを目で確かめる、を手順に固定する。締めの `git status` で `?? <run-id>/` が出たら移送(`mv` で state 配下へ)してから締める ── ただしこの締め検査は現に効いていない。2026-08-03 の全体走行で `ds-20260731-1/` と `ds-20260731-2/` が repo 直下に3日間残っているのが lane の findings として出た(d-ah-20260731-017 の design-seek 走行の残骸)。つまり過去の走行は締めの `git status` に `?? ds-20260731-1/` を見ていて、素通りさせている。`??` を「他 session の作業物」と読んで飛ばすのが失敗の形なので、`?? ` 行に run.json を含む dir があれば 自分の残骸として扱う。移送先は `~/.local/state/agent-harness/blind-sweep/` 配下。2026-08-03 に3回目、原因が別 ── 前2回は「読んだのに踏んだ」だが今回は MEMORY を一度も開いていない(step 0 の共有探索で `## 共通` を読む手順を飛ばし、対象解決からそのまま 0.5 に入った)。`init . hg-20260803 skills/harness-graph` で `hg-20260803/` が repo 直下に湧き、C0 の直後の `git status` で気づいて移送。つまり第1引数の目視確認という前回の処方は、MEMORY を読まない走行には届かない。手順の順序として、step 0 の共有探索が終わるまで 0.5 の `init` を打たない ── 探索に MEMORY が入っている。
- `evidence_state._walk` が除外するのは `.git` だけ。`.git.broken` のような兄弟名の退避 git dir は snapshot に丸ごと入り object を全部ハッシュする(MSprimary で874件)。致命ではないが inventory が埋まるので plan では prefix skip を当てる。
- provenance の線引きは「数値かどうか」でなく「その文書は行動のために読まれるか、保守のために読まれるか」。SKILL.md と reference/ は行動のためなので実測値は除去、script の module docstring は保守のためなのでそこが理由の置き場。この境界を decisions に書いておかないと毎走行で蒸し返す。
- 死んだ Workflow は journal から回収できる。killed になった run も完了済み agent の返り値は `~/.claude/projects/<proj>/<session>/subagents/workflows/<runId>/journal.jsonl` に残る。ただし journal は agent を id でしか持たないので、`agent-<id>.jsonl` の最初の user prompt を読んで自分で対応づける ── prompt に slug を入れておくと後で効く。`resumeFromRunId` は同一 session 限定なので、session をまたぐ回収は「回収データをファイルへ固定 → agent にそのファイルを読ませる継続 script」を書く形になる。

## harness runtime の癖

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

## design / house style

- 視覚 house style の一次ソースは `harness/global/reference/visual-design.md`(散文のみ・reference doc)。具体資産(canonical palette `tokens.css`・templates・contrast/svg check)は repo root の `design/` unit。visual-design.md が散文、design/ が値。
- ivy 方法論 skill(design.md 含む)は 2026-07-19 退役、ivy の旧 rebake/view-rules enactment は未使用。

## permission classifier

- auto mode の classifier は `git push origin --delete <branch>` と `skillctl.py validate --all` を止めることがある。前者は surface へ落とす(merged 確認の sha を添える)。後者は owner に実行を頼む一行を返りに載せる ── 再試行や bash 迂回で押さない。

## 到達不能と書く前に

- サイトを「取れない」と判定する前に、そのサイト自身の機械可読面を訊く: `/robots.txt`・`/sitemap.xml`・`/feed`・`/rss.xml`。2026-07-31 design-seek で、HTML のトップを3つの道具(curl・WebFetch・自動 Chrome)で叩いて全部弾かれたのを根拠に land-book / lapa.ninja / pageflows を「壁」と断定したが、3つとも feed を公開していた(50件 / 100件 / 20件)。land-book の robots.txt は `ClaudeBot` `Claude-User` を名指しで歓迎し「content is crawlable」と書いてあった ── 壁どころか読んでくれと書いてある側を、壁と記録していた。
- 到達性はサイト単体の性質ではなく「サイト × 取得手段」の組の性質。同じ land-book が urllib には実ページ、curl と WebFetch には 403、自動 Chrome には Turnstile を返す。判定を書く時は必ずどの手で叩いたかを併記する。

## 出自を仮定しない

- `~/.claude` 直下のファイルは owner の物とは限らない。gitignore が root 直下を全部落とすので履歴が無く、出自を問う手がかりが面に無い。2026-07-15、`statusline.py` と `agent-quota.py` を owner の物と仮定して ADR を書き畳んだが、実体は `yzhao062/anywhere-agents` の Apache-2.0 コードだった(upstream 134行中128行が逐語)。
- 「二重化している」「参照が宙吊り」「docstring が実態と違う」を自分の repo の欠陥と読む前に、外から来た物が外の文脈を連れてきた形を疑う。上の件では57行の逐語重複も宙吊りの plan 参照も upstream 自身の物だった。「直しておいた」と書く前に、それが誰の欠陥かを一度問う。
- オラクル: 競合調査のクローンが `/private/tmp/agent-harness-research-20260715/`、refactor 前の原型が `~/.local/state/agent-harness/transactions/*/backups/`。
- 出自の誤りは decisions へ追記で訂正する(append-only)。帰属を付けるかは owner 枠。

## 出典索引(第7の役)

- 置き場は `_dev/sources.md`(gitignore)。書くのは「何を・どこから」と「借りたか/見送ったか」の2つだけで、改変内容は書かない ── 次の編集で腐って索引が嘘をつく。git が diff を持つ。
- 外から来た物を見たら索引を引く。索引に無い外来物を見つけたら足す(2026-07-15 に superpowers が無かった)。

## worker の暴走

- 依頼していない commit を打つ worker がいる。implementer prompt には「変更は working tree に置いて返す・commit しない」を明示する。事後に気づいても、他セッションの commit が上に積まれていたら revert しない。
- `t1_test.py` のような検証スクリプトを repo 直下に作る worker もいる。scratchpad を渡していても起きるので、prompt で置き場を名指しする。

# repo 別

scope に入っている repo の節だけを読む。

## harness-polish(別 repo `~/Projects/harness-polish`)

- atelier 専任の統治 repo。runs/ が run root で、数時間単位の live run(batch.mjs が grok worker を回し `runs/*/impl/` 配下へ書き続ける)を抱えがち。並走 session も decisions units を数分おきに commit する。blind-sweep は tree が静かな時以外 verdict を構造的に失うので、走行前に `ps -Ao pid,etime,command | grep -E 'batch\.mjs|grok'` と直近 commit 間隔を見て、動いていれば owner に skip を諮る(2026-08-05 に2回、いずれも owner 明示 skip ── 2回目は batch.mjs 不在でも design-mastery judge と MV judge の grok 直叩きが計7体稼働中だった。batch.mjs だけを見ると live run を見逃す)。
- C0 は「自分の未 commit path が無ければ種=直近 commit」の形。dirty の大半は live run の WIP で、掴むと相手の round を壊す ── git add -A 相当は禁止(共通側の並走 session 節と同じ)。
- 四役は `docs/`(STATUS/TODO/decisions/units・unit form)。commit 前の leak gate は repo の CLAUDE.md が規定。leak-ok marker は理由同行が規約で、既知は video/findings と paper-scout findings-m に散在 ── 件数は覚えず毎回数える。
- spec/plan(`docs/superpowers/`)は日付付き設計文書の史実なので、後の裁定で前提が変わっても preserve(直すのは procedure.md と report の側)。

## Ivy(別 repo `~/Projects/ivy`)

- ivy は self-contained な別 repo(2026-07-17 subtree split・履歴つき)。viewer + serve/save/scan。一次は ivy 自身の docs が持つ: 不変条件と四役配置=`~/Projects/ivy/CLAUDE.md`、API 契約=`templates/ivy-serve.py` 冒頭、設計=`_dev/architecture.md`。app 内部はこの memory に持ち込まない。四役は `~/Projects/ivy/_dev/`(gitignore)+ tracked bugs/・narrative/。
- ivy 方法論 skill は 2026-07-19 退役、焼き機構(rebake.py / view-style.css / view-editorial・deck.html / view-rules.json / 各 baker + gate 5段)も同日退役(ivy commit e2bb697)。ivy は純 viewer(serve + 配信時 strike 注入)で、視覚 design の canonical は agent-harness の `design/` + visual-design.md 一本。残す viewer 資産= ivy-serve.py / workbench.html / strike-layer.js / monaco-loader.js / app/shell/main.swift、token_report.py は独立で存続。過去 doc の `skills/ivy/…` 表記は史実で live path でない。
- Ivy.app は 2026-07-22 から Swift + WKWebView の自前殻。build 正 = `sh app/build.sh`、`chrome` 引数で旧 Chrome 殻へ差し戻し。ブックマーク台帳 `~/.ivybookmarks` は favorites と同作法。
- ivy の leak-check hook は 2026-07-25 に実走で確認済み(2026-07-22 の silent fail-open は解消)。DENY 検出器は 2026-07-30 時点で active ── ただし語数は少ないので pass は「既知種のみ」の意味。
- `.ivy/*.html` は2種類ある。追跡下の view(`git ls-files .ivy` が正)は人の面なので現況へ直す。追跡外の stream/selfmodel/attention/foundation は退役した baker の凍結出力なので触らない。直すのは見出しコメントだけでは足りず本文まで読む ── logic-ivy.html は本文の流れ図が 2026-07-15 に退役した層を説明したままで、07-25 の走行は header だけ見て素通りした。
- gate の線引きは「実 Chrome が要るか / 常駐 :8090 に依存するか」であって「server を立てるか」ではない。自前で使い捨て server を立てて片づける py は gate 内、`tests/e2e_*.mjs` は gate 外。
- gate.sh の段数をここにも ivy の doc にも書かない。2026-07-23 に3箇所が揃って「8段」のまま実物の12段から遅れていた ── 段や e2e の列挙を見たら、更新でなく「複写をやめて実物(`.ivy/gate.sh`)を指す」へ倒す。
- ivy-serve.py の `ROOT` と `IVY_REPO` は別物。`ROOT` = 起動した `.ivy/` の親(他 repo の serve.sh もこの file を exec する)、`IVY_REPO` = ivy repo の根。

## tabby プラグイン(2026-07-30 に repo から退役)

- `packages/tabby-claude-status/` と `tabby-ime-fix/` は削除済み(d-ah-20260730-037)。`ls packages/` は `personal-ops-skill` だけを返す。hook 登録も `harnessctl.py entries()` から消えており、残っているのは `docs/archive/tabby-retirement-2026-07/` を指す過去形の注記2箇所だけ。
- 退役の経緯を追う必要が出たら `docs/archive/tabby-retirement-2026-07/` を見る。この節に手順は残さない ── 動く機構がもう無い。
- `tabby-scroll-fix` は `~/Projects/tabby-scroll-fix` にあり、この repo の管轄外。

## gh-seek / gh-pulse

- measured-gate block(gh-seek `reference/api-facts.md`)を動かしたら、それを語る prose を必ず grep で追従させる ── api-facts 自身の narrative(NEAR_TARGET 節)、gh-seek SKILL.md の advisory 記述、gh-pulse SKILL.md の「What a feed listing is not」。2026-07-23 の owner 採用で block だけ更新され prose 3箇所が stale になった。数値は doc に埋めず block/台帳への pointer にしたので再発面は減っているが、gate の形が変わる編集では同じ grep を回す。
- 実測値の置き場は3役に分かれる(裁定は d-ah-20260731-007)。runtime doc(SKILL.md・reference)は前向きの指示だけ持つので数値は台帳への pointer、script の comment/docstring は保守材料なので理由の置き場として正しい、program が render する文字列は出力が自分の bound の値段を述べているので残す。「3箇所ある」を欠陥と読まない ── 欠陥は「真を保つ物が無い所に在る」こと。
- この skill の test は pure function を直接呼ぶ形に寄っており、argparse を1度も組まない。2026-07-31 に `sweep.py budget` を `set_defaults(fn=...)` と書いて ship し、SKILL.md が settle 段の手順として載せた command が起動即 AttributeError だった ── unit test 62本も自分の smoke test も `probe_budget` を直接呼んでいて CLI を1度も通していない。`_dev/tests/test_mine_sweep.py` 末尾の dispatch test 2本がこの穴を塞いだ。CLI を持つ script を触ったら、その subcommand を1回実際に起動する。
- gh-pulse は gh-seek の `scripts/vet.py` を import する。verdict の dict に key を足すのは additive で安全だが、gh-pulse `fetch.py` の docstring が key を逐語で列挙していて stale になった(2026-07-31)── 列挙をやめて `vet.batch` の docstring を指す形へ倒した。vet.py の返り shape を変えたら gh-pulse 側の記述を必ず grep する。

## arxiv

- runtime surface は SKILL.md + reference 1本 + scripts 3本(triage/report/answers)。canary・terms・yield は道具箱(コードに在るが doctrine 外)。無人ループと台帳層は `_dev/archive/` へ退避。`_dev/` は gitignore なので `git mv` で追跡下へ入れず、tracked 側は削除・実体はディスク残置が正しい形(1 session で2回踏んだ)。wrap は1段落1行。
- vault の `dictionary.md` は定義層(grounded floor-closed な term 定義・verdict なし)。保守走行は governance/definition doc として扱う ── wiki node でも掃除対象の content でもない。
- この repo は「自分が書いた指示 doc」の再発が9回中5回起きた場所。SKILL.md か vault-schema.md を触ったら共通側の機械照合を必ず回す。効いた検出は行長分布で、突出は比率で出る(07-21: 違反行 953 文字 / 次点 571 = 1.67倍)。数値の grep より先に awk を回すほうが速い。

## veins

- 四役は `skills/veins/_dev/`(gitignore)。decisions は Language policy 境界をまたいでいる ── 117行目までが日本語(policy 前・不可侵)、それ以降が英語。次に足す時は英語で、既存の日本語を英訳し直さない。
- judge が読む doc は SKILL.md と `_dev/audition-rubric.md` の2枚。rubric は runtime に読まれる reference なので skill-shape の規律が同じく効く。SKILL.md は audition の指示元なので、ここに書いた事前確率が judge の prompt へ漏れる(「候補の大半は明白な棄却」がその実例で、rubric から削っても SKILL.md 側に残っていた)── judge への doc は2枚を対で見る。SKILL.md:36 の caps 強調は自分が足した行ではないので surface に留めてある。
- `_dev/plan/gate-width.md` は段階1-3/6 完了・4-5 未走で冒頭に決着印つき。オラクルは db(`pragma_table_info` で observed_format の有無 / `re_observed is not null` の件数)と rubric の gate 見出し。
- db.py:100 の `if not existing: return []` は init_db 経由では到達不能だが直接呼び出しの guard として review が妥当と判定済み ── 到達性で毎回引っかかるので再検討しない。
- `migrate_to_db.py:262` は `db.DB_PATH` をラベルに print するが接続は `db.connect()` 経由で、既定は import 時に束縛される ── `db.DB_PATH` を差し替えるとラベルだけ動く(本番では一致するのでテスト時だけの罠)。veins.py:487 も同型。

## lab_akatsuki_pipeline

- 四役はモジュール別 `<module>/成果物/`(pipeline_13・aegis・factcheck)。pipeline_13 の decisions はトピック別分割、5番目の narrative はルート `narrative/`。ルートに集約しない。`_dev/`(plan/grill)は 2026-07-17 新設。
- pipeline_13 の「凍結(検証参照アーム)」は 2026-07-30 に解除された(オーナー裁定「全部カバー」で判定軸のカバレッジ穴を塞ぐ実装が入った)。以後の変更可否はその都度オーナー裁定で、既定の申し送り倒しはもう当てはまらない。STATUS も同日追従済み。
- `.ivy` は 2026-07-27 時点で追跡ファイル0件(PII 入り `*.local.html` 6枚だけが pattern で自動非追跡)。コミットする閲覧面は `<module>/成果物/` 側へ移った。「`.ivy` の view はコミットする例外」という旧規約は撤廃済み。
- `leak_scan --tracked` の DATAFILE warn は 2026-07-30 の裁定後 2件(`deploy/db/tables.csv`・`_shared/rules.db`)で、どちらも通してよい。同日に追跡下PII 2件を `git rm --cached` した: `_data/社員マスタ.tsv`(社員実名67件・`.gitignore:5` の `_data/` は既追跡を外さないので 5a3178b の移動時から残っていた)と `shutaisei_shinjo/心情_認知_レビュー.xlsx`(実在口座番号29種・.gitignore へ明示行を追加)。どちらもディスクには残す(後者は レビュー手順.md が指す人手の作業簿)。履歴は未処置 ── 2026-06-11 の 5a3178b / 979a9a3 以降の全版が残り、remote は Bitbucket(origin/main・594コミット)ゆえ除去は `git-filter-repo` + force-push を owner が手でかけることになり、裁定待ち。DATAFILE は拡張子で名指すだけで中を開かないので、xlsx は毎回展開して実在口座番号と突合する(この2件はそれで見つけた)。件数は覚えず毎回数える。
- 2層 wiki(`aegis/wiki` 著述層 / `aegis/wiki_gemma` 実行層)は frontmatter `sources:` に同じ形の絶対パスを持つ。2026-07-14 の commit 10ad43c「tracked の絶対ホームパス22件を除去」は著述層だけを直し実行層59ファイル108件を残していた(2026-07-30 に再実測=実行層0件・著述層は生成物 `aegis/wiki/.manifest.json` の1件のみ残存。兄弟レイヤ側は是正済みで、残るのは生成側)── 兄弟レイヤを持つ構造では、完了を謳う commit こそ他方を grep で確かめる。commit message の「除去した」は網羅の証拠にならない。
- PII scrub は兄弟レンダリングを取りこぼす。2026-07-12 の外科的 scrub が `speaker_audit/targets.tsv` と `swap_review.json` を untrack しながら、同じ内容の人間向け `.md`(口座13種+顧客発話の逐語)を残していた ── 2026-08-04 に3週間遅れで発見。`leak_scan --tracked` はこの1枚を一度も報告していない(DATAFILE は拡張子で binary を名指すだけ・逐語の顧客発話に一致する pattern を持たない)ので、道具は当てにならない。効いた見方は「どの scrub がどの兄弟を外したか」= `.gitignore` の scrub 節を読み、各行の隣に同名別拡張子が在るかを1回見る。上の wiki 2層と同型で、この repo は同じ内容を2つの形で持つ癖がある。
- view を消す前に `git grep <view名>` を必ず当てる。旧 view 16枚を撤去したら生きた TODO/foundation が成果物として指していた。decisions 側の参照は append-only の歴史なので触らないが、TODO/STATUS/foundation は生きた依存。
- この repo の TODO/STATUS は `**` 強調と em-dash を多用する(owner 側の既存文)。自分が足した行でなければ surface に留める。
- 前身は pipeline_0 〜 pipeline_6 の兄弟構成で、現リポには pipeline_13 しか無い。その時代の名残が広範囲に残る(`_shared/README.md` の被参照リスト、`deploy/db/CODE_ROLES.md` の前提、`deploy/db/tools/` 5本が実在しない dir を sys.path に入れて import)。「このパスが無い」を見たら単発の腐りでなく前身構成の地層を疑う。
- `_shared/_config.py` と `migrate_to_db.py` は相互参照するだけの孤児対だが、`db.py` のスキーマ注記が `migrate_to_db.py::EVENT_TAG_MAP` を event_tag 正規化の正本として指すため削除不可 ── 到達不能でも load-bearing な例。
- aegis の docs と統治台帳が退役した層 `aegis/{axes/,judges/,engine.py,brain.md}` を指し続ける(2026-07-30 実測で107 occurrence・実在面は `_bootstrap.py`/`qa_engine.py`/`server.py`/`pdf_link.py`/`answer_cache.py`/`prompts`/`wiki`/`wiki_gemma`)。aegis は `aegis/成果物/` で自己統治するので pipe13 側の走行では surface に留める ── 単一の構造 class なので107件を個別に数えない。
- 前走行が「surface に留めた」ものが後で直っていることがある(刺し/IDE/watcher の廃止は 2026-07-27 に全項目が解決済みと実測)── 台帳の申し送りは再走行で必ず実測し直す。

## dotfiles

- config を dir ごと symlink すると、runtime 状態を config dir に書く app(herdr: sock/log/session.json)の状態が repo 内へ流れ込み、blind-sweep の snapshot が生きた socket の read で落ちる(2026-07-23 実測)。処方: 状態を書く app は「実 dir + config ファイルだけ symlink」、純 config の app(wezterm/nvim/starship)は dir-link で良い。
- Brewfile への非 brew 行(uv/npm)は brew bundle が黙って無視し、`brew bundle dump --force` 再生成で消える。非 brew の道具は bootstrap.sh が直接持つ(2026-07-23 移設済み)。
- leak_scan の email pattern が `git@github.com:` clone URL に誤検知していた件は解決済み(post-match の `_email_is_ssh_remote` が leak_scan.sh に入った・経緯は d-ah-20260726-004)。実在した FP が塞がったという記録であって、最初から無かったという意味ではない。

## MSprimary(別 repo `~/Projects/MSprimary`)

- 顧客(保険)の法人契約申込書 OCR 突合 PoC。四役は `report/`(STATUS/TODO/decisions/archive)、計画は `_dev/plan/`。CLAUDE.md が「このファイルを信じすぎない・まず実体を見る」と明記する型。
- denylist の現況(2026-07-30): repo 単位の例外機構 `<repo root>/.leak-denyexempt` が canonical に入り(agent-harness 98588a6 / d-ah-20260730-003)、MSprimary には設置済みなので C0 は止まらない。走行の入口でこのファイルの有無を必ず見る ── 無ければ global denylist の顧客名で止まる。他 repo で同じ形(global の語がその repo では正当)を見たら、語を global から抜かずにこの宣言を置く。
- 経緯: DENY 検出器は denylist が全 repo 共通で repo 単位スコープを持たず、実名が正当に載る議事録と台帳を追跡するこの repo では台帳更新のたびに commit が止まった(13語投入で 501件/28ファイル)。2026-07-23 に空へ revert し(経緯は `_dev/migration-2026-07-23/leak-audit.md`)、ed5e3d1 で repo-scoped `.leak-denylist` に1語(申込番号)を再導入。2026-07-30 に global 側へ顧客名が戻って再発した(hit 25件・全て既に HEAD に commit 済みの文字列＝gate は新規の漏洩を1件も守っていない)ので、上の例外機構で解いた。
- 検証 grep はパス綴りで空振りする(共通側の Unicode 正規化の節を見る)。inventory の綴りで開く python 一枚を通すのが速い。
- lane が「README の記述が repo のどこにも無い」と押し返してきたら、その lane の担当が root README でなく `OCRエンジン/README.md` 側でないかを先に見る(2026-07-30 の ocr-engine lane・verdict は正しかったので害は出ていない)。
- 2026-07-23、Google Drive 経由の移送で `.git` の loose object と ref を失い履歴が復元不能になった。同日 allow-list `.gitignore` で git を敷き直し(root commit `b584d9f`)。`.git.broken` は退避物で回収と全ゲート通過まで消さない。診断記録 `_dev/migration-2026-07-23/` も復元不能ゆえ削除しない。
- 実データ133件が未回収(`data/sampledata/` の申込書PDF36件と正解データ)。回収手順は `_dev/migration-2026-07-23/RECOVERY-ORDER.md`(元PCで実行)。この状態なので「参照先が無い」を全部 stale と読むと誤る ── 回収対象リストは意図的な参照。`OCRエンジン/scripts/spec_overlay.py:32` の `SPEC_XLSX` も回収待ち(実行すれば77行目で落ちる)。
- `.lavish/decision-*.html` は `.gitignore:111` で明示的に追跡＝人が見る耐久面。2026-07-25 に working-tree で pending 削除が居たが ledger が生きた参照を持っていた ── C0 で commit せず restore が正。C0 前に working-tree の削除を必ず ledger と突合する(この repo は削除=撤去とは限らない)。
- タブ改名は説明コメントを置き去りにする。2026-07-25 の点検タブ再構成で template.html の見出しコメント4箇所が旧レイアウトのまま残った。UI の tab/機能を改名・撤去したら同ファイルの header コメント(CSS 冒頭・section 前・関数冒頭)を grep。
- `照合ビューアUI/server.py` の `infodeliver_extracted()` は入力不在も例外も等しく `{}` に潰す(327-329行)。一致率を出す repo で「データ源が無い」を「読めた結果が空」に潰す形。owner は同日 APPMAP 側で「不在時は stderr に warn」を採用済み(decisions 2026-07-23)なので、同じ原則の未適用箇所。
- `OCRエンジン/README.md:23` が「生きている11本のみ」と書くが `scripts/*.py` は13本。
- run-id は使い捨て。2026-07-23 の総合走行は blind-sweep 中に別 session の commit(`ed5e3d1`)で target が動き verdict を失った ── 次回は `msprimary-20260723b` 以降を取る。

## xlsx-jsf(別 repo `~/harness/xlsx-jsf`)

- `@borgar/xlsx-convert` 5.6.2 の fork(upstream remote あり)。fork が足したのは `artifact` コマンド1本で、業務 xlsx を agent が原本を開かずに答えられる成果物へ変換する。四役は `_dev/`(tracked・`.gitignore` の `_*` を `!_dev/` で戻している)。入口は AGENTS.md、CLAUDE.md はその symlink。
- 観測の中心は `git diff --name-only upstream/master HEAD` で出る98ファイルだけ。inventory は node_modules と dist で13162件に膨れるので、plan では prefix skip を当て、残り502件は「upstream 同一」で skip する。この分け方が blind-sweep の plan をそのまま作る。
- 計測コーパスは repo 外の生きた業務ディレクトリに散っていて一覧が無い。2026-08-02 は 2026-07-29 の記録(98シート/484図形/127コメント/79media)を再現できず、今日の集合は 95/519/151/93 だった。数字を突き合わせる前に、どの集合かを必ず疑う。一覧を残すのは TODO の P1。
- gate は `_dev/scripts/gate.sh` 一本(unit / fixture / lint / typecheck / 記録済み期待値)。fixture を足したら `tests/index.ts` の配列にも1行足さないと走らない ── ファイルを置くだけでは 100/100 の分母が動かない。
- TODO は冒頭で「Rationale never lives here」と宣言しながら Active 全項目が3-5行の理由を抱えている。global CLAUDE.md との乖離が decisions に記録されていないので、次走行でも同じ finding が立つ。畳むか divergence を記録するかは owner 枠。

## paper-log(別 repo `~/paper-log`)

- 個人の論文台帳。1論文1ファイル(`papers/<slug>.md` と `sources/<slug>.pdf`)、`index.md` は生成物、`log.md` は append-only。四役は `_dev/`(STATUS/TODO/decisions/plan)。
- `~/.claude/skills/paper-log` が repo root への symlink なので、repo 自体が live な skill ── SKILL.md を編集した瞬間にモデルの挙動が変わる。step 0 の realpath 解決で正しく repo root に着く。
- その symlink が root を指すため、skill の runtime directory に `papers/` `sources/` `tests/` `_dev/` が丸ごと見える。skill-shape の directory gate(生成物と保守材料を runtime path から外す)は構造的に鳴り続ける ── owner 受容済みで、TODO に「SKILL.md 単体 symlink へ絞る」が trigger 付きで Deferred。再指摘しない。
- `.gitignore` は allow-list(全部無視してから `!/<name>` で戻す)。root に doc を1枚足すたびに allow 行が要る ── 2026-07-30 の CLAUDE.md 新設で踏んだ。
- `papers/.gitkeep` と `sources/.gitkeep`、および `.pytest_cache` の消えたテスト名は 2026-07-30 に「残す」で裁定済み(decisions)。残骸として再度上げない。
- SKILL.md 本文と decisions が日本語である件は、global の言語方針と承認済み実装計画が正面から食い違っている未裁定 ── TODO の P2。走行のたびに新規 finding として立てない。
