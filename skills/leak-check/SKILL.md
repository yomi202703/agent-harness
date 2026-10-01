---
name: leak-check
description: Scan staged or tracked public content for PII, secrets, and business data before commit or push; reports fingerprints only and does not rewrite published history.
---

# leak-check

公開面に個人情報・秘密・実業務データが焼き込まれるのを、人の目でなく機構で止める。実装は同ディレクトリの `leak_scan.sh`。

## いつ走るか

- commit の直前: `sh leak_scan.sh --staged`
- 公開面の全数監査: `sh leak_scan.sh --tracked`
- 恒久化: `sh leak_scan.sh install` が `core.hooksPath` をこの skill の `hooks/` に張り(別 tool が hooksPath を持つ repo は `install --copy` で `.git/hooks/` へ写す)、global denylist を `.leak-denylist.example` から初期化して `doctor` を呼ぶ。`sh leak_scan.sh doctor` は読むだけ ── hook の在処と実行ビット、hook が解決する scanner、author email、宣言ファイル、opt-out、`.gitignore` の形を一行ずつ ok / warn / FAIL で並べ、FAIL があれば exit 1。この skill を手で回すのは「hook を入れていない repo でも効かせる」ための層。
- rika-chan の走行では checkpoint commit(C0)の直前と締め commit の直前に挟まる。

## 何を見るか(高信号・保守側に倒す)

- SECRET(fail): API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・`api_key=/token=/password=` 形の代入。値が placeholder を自称する形(`example` `dummy` `redacted` `${VAR}` 同字の連続…)は撃たない。末尾が `...` / `…` で切れている値も同じく省略であって秘密ではない ── 完全な資格情報は三点で終わらず、三点は「ここで切った」という人間向けの記法。点が値の内部にあるだけの形は依然として撃つ(2026-10-01、`--tracked` が `"Bearer eyJ..."` を撃っていた。撃たれていた行は leak gate の欠陥を記録する unit で、その欠陥が読み違えた shape を引用していた)。
- EMAIL(fail): 個人 email。除外は domain の suffix 一致(users.noreply.github.com・example.com/.org/.net)、RFC 2606 の予約 TLD(.invalid .test .example .localhost)、local part 先頭か token の noreply ── 部分一致ではない(`example.<会社>.jp` は撃つ)。`git@host:path` 形と `ssh://git@host/path`(port 付き `ssh://git@host:22/path` も)の SSH remote URL は post-match で shape 判定して除外する(local part が厳密に `git` かつ domain の直後が `:`、または直前が `://` で直後が `/`。local part が `git` でない URL userinfo は撃つ。host を EMAIL_OK に足す形は取っていない ── docs/decisions/units/d-ah-20260726-004)。
- HOMEPATH(fail): 絶対ホームパス `/Users/<名>`・`/home/<名>`・`C:\Users\<名>`。JSON で `\/Users\/<名>`・`\/home\/<名>` とエスケープされた絶対ホームも当たる。名前は Unicode の語構成文字(日本語名のホームも当たる)、placeholder 名(victim/you/user…)と ellipsis は除外。`~` / `$HOME` へ相対化する。判定は unanchored match のあと path shape を post-match で分類する(単一文字 lookbehind ではない)。名前の切り出しは path の境界になり得る文字(introducer と閉じ括弧)で必ず止める ── 止めないと名前がその1文字を飲んで charset から外れ、`/etc/passwd` の行が丸ごと clean と読まれる(d-ah-20260730-042)。当たるのは絶対パスの根に付いた segment と、行内の flag 直結(`gcc -I/home/<名>` のように diff marker の位置ではない `-` に直結した形)・字下げ diff marker・redirect 先・`\\?\C:\Users\<名>` 形の extended-length prefix。`"$case_dir/home/config"`・`./home/config`・`foo/home/bar`・`$(pwd)/home/x` のように相対/展開の途中に現れる `home/<x>` は当たらない。
- DENY(fail): ローカル denylist(実名・勤務先・顧客名など generic パターンで拾えない自分固有の語)。global(全 repo)と repo 直下の2スコープを合成する。
- 本文の復号: UTF-8 が既定。BOM 付き UTF-16(LE/BE)と、NUL が片側の parity にだけ並ぶ BOM 無し UTF-16 は UTF-16 として読む(strict、壊れていれば UTF-8 側へ)。未知拡張子の NUL 判定もこれを通るので、UTF-16 の本文が binary skip に落ちない。
- DATAFILE(warn): 追跡下の binary データ(xlsx/pdf/docx/zip/db 等)。zip 容器(PK 署名: xlsx/docx/pptx/zip)は member を展開し、text member を全検出器に通す(暗号化・binary・巨大 member は未走査として件数に出る)── xlsx の `docProps/core.xml` の作成者 email や sharedStrings の中身はここで当たる。pdf/xls/db は中身を読まない。warn は残る: 実データ・顧客データでないかは人が確認。空テンプレ・合成 fixture なら通す。
- DATAFILE_TEXT(warn): 追跡下の csv/tsv。実質テキストなので中身は全検出器に通した上で、ファイルそのものが実/顧客データでないかは人が確認する。確認済みの中身は `<repo root>/.leak-dataok` に `<path> <blob oid 先頭12桁以上>` の1行で宣言すると warn が消える(warn 行が現在の oid をそのまま提示する)。oid 固定なので中身が変われば warn が再点灯し、再確認して1行を書き直すのが再 ack。path だけの宣言・binary 側の宣言は受けない(GATE: error)── 前者は「いつの中身を確認したか」が消え、後者は走査しない class の変更を黙って通す穴になる。抑制は [DATAOK] の数で見え、何も抑制しない宣言は [STALE-DATAOK] で報告される。.leak-dataok は path と oid だけなので追跡してよい。

## 何を走査したか(走査集合の可視化)

hit の一覧だけでは「検査して 0 件」と「そもそも検査していない」が同じ pass に見える。この gate の最大の故障は検出器が緩いことではなく、検査対象が黙って消えることなので、走査集合の大きさを毎回出す。

- `[SCAN-SET] 列挙 N 件 / 本文走査 S (読んだ中身: object x, 作業ツリー y)` を fail・warn・pass のどの結末でも必ず印字する。対象 0 件でも印字する ── 無言の結末を作らない。
- 未走査は理由別に別勘定で出す: `binary データ`(拡張子で判定・中身は読まず DATAFILE で報告)/ `binary skip`(未知拡張子で NUL 混じり)/ `submodule`(gitlink のうち checkout されていない・記録された commit が手元に無いもの。checkout 済みなら記録された commit の tree を submodule 自身の repo で再帰走査し、結末を `[SUBMODULE] <path> ── GATE: …` で出す。submodule の fail は親の fail)/ `内容取得不能` / `対象ずれ`(公開される blob を読めず作業ツリーで代替した)。csv/tsv は走査済みなので未走査には入らない(DATAFILE_TEXT は名指しのみ)。.leak-dataok による抑制件数も SCAN-SET の下に出る。
- 見出しの `未走査/対象ずれ N 件(record 実数)` は record を重複なく数えた実数で、列挙件数を超えない。続く `理由別:` の内訳は1 record が2つの理由に該当しうる(blob を読めず作業ツリーへ落ちた binary など)ので、内訳の合計が実数と一致しないことがある。判定に使うのは実数のほう。
- 中身を1バイトも読めなかった path と見られなかった submodule は `[UNSCANNED]` / `[UNSCANNED submodule]`、対象ずれは `[SUBJECT-MISMATCH]` として名指しする(件数だけではどれか分からない)。
- 未走査/対象ずれが1件でもあれば結末は `GATE: warn` であって `pass` ではない。走査集合が縮んだまま clean と読まれないため。別の中身を読んだ走行も「対象を見ていない」に数える。
- 列挙があるのに本文を1件も読めず、しかも `内容取得不能` が1件以上ある時は `GATE: error`(exit 2)。全盲の走行を通さない ── 全 path が disk に存在しない形は、列挙が壊れている時にそのまま起きる。方針上のスキップ(binary データ・binary skip・submodule)だけで走査 0 件になった時は error ではなく `warn`。
- 列挙コマンド自体が失敗した時(repo 外での実行・手元に無い object を指す push 差分など)も `GATE: error`(exit 2)。失敗した列挙は空を返すので、status を見ないと「対象が本当に 0 件」と同じ pass に潰れる。pre-push hook 側も同じで、列挙が非 0 なら空 flist を渡さず push を止める。
- 走査ループのどの skip 経路も必ずカウンタを上げてから抜ける。無計上の `continue` を作らないことがこの計器の不変条件で、次の同型故障を可視にするのはここ。

列挙は計器が自分で照合する。`--tracked` / `--staged` / `--auto` は同じ git を別の出力形式(`ls-files -z` / `diff --cached --name-only -z`)でもう一度数え、構造レコードを parse した `列挙 N` と突き合わせて `照合: 第二経路 … も N 件 ── 列挙は一致` を出す。合わなければ `GATE: error`(exit 2)── 列挙側の故障で、hit が 0 でも clean ではない。

## 何の中身を読むか(公開される blob であって作業ツリーではない)

漏れるのは remote に届く blob であって、手元の disk の今の中身ではない。作業ツリーだけを読む gate は、commit したあとに手で消した secret を pass と報告する。

- `--staged` / pre-commit: index の blob を読む。commit されるのは作業ツリーではなく index の中身。
- `--records-from`(pre-push): push される commit の blob を読む。hook は path だけでなく mode と blob oid を渡す。
- `--tracked`: 作業ツリーを読み、disk から読めない時(sparse checkout・削除済み・権限なし)だけ object へ落ちる。落ちた件数と path は出力に出る。
- 引数なし(`--auto`): staged があれば `--staged` と同じ index の blob、無ければ `--tracked` へ落ちる。
- 明示ファイル群と `--files-from`(path 一覧を渡す互換入口): 作業ツリーだけを読む。列挙が path しか持たず oid が無いので object へは落ちず、読めなければ `内容取得不能` として `[UNSCANNED]` に計上される。hook からは使わない。

`--staged` は rename(`R`)と type change(`T`)も対象に含める。`ACM` だけだと rename だけの commit が空集合になり、無検査のまま pass する。

## 列挙(config に依存させない)

列挙は `core.quotePath=false` と `-z` の両方を強制する(repo 側の git config には依存しない)。git の既定 `core.quotePath=true` は非 ASCII を含む path を `"\346\227\245…"` と octal escape した文字列で返し、その名前は disk に存在しないので対象が黙って走査集合から落ちる。非 ASCII の path を多く持つ repo では対象の大半がこれで落ちる。`quotePath=false` だけでは足りない ── tab は git 2.50 でも C-quote されるので `-z` が要る。`-z` は path 中の改行でレコードが割れるのも同時に塞ぐ。

repo に `core.quotePath=false` を設定して回避してはいけない。設定の無い machine で計器が無言で死ぬ。tracked・staged・push 差分の3経路すべてに効かせる。

## 出力の形(fingerprint のみ)

hit 行は file:line + 種別 + fingerprint(len / head の先頭数文字 / 伏せ字)で示し、マッチした生の値(secret 本文・email 全体・実ユーザ名・denylist 語)は印字しない。scan 出力は scrollback や session transcript に落ちるので、印字自体が再漏洩になる。処置は file:line から対象を開いて行う。

印と言及の別: 抑制するのは引用符や backtick に直接包まれていない `leak-ok` だけ。包まれた形は印ではなく言及として扱い、何も抑制せず全検出器に通す([SCAN-SET] に件数を出す)。以前は「その文字列を含む行」が全てだったので、規則そのものを書いた文 ──「hit は直す、`leak-ok` で抑制しない」── がその行の検出器を全部黙らせていた。印を名指しする文書、つまり統治文書ほど確実に gate が外れる形で、しかも下の stale 監査が引用符内を除外していたせいで「何も抑制していない抑制」としても報告されなかった。実測 2026-10-01、4 repo の印 208 行のうち 55 行が言及だけで、ivy では数えられた抑制 4 件中 3 件がそれだった(1 行は planted secret を実際に素通りさせる形で A/B 済み: `tests/ab_detectors.sh` の「backtick 内の言及は抑制しない」)。誤る向きは意図的に逆へ倒してある ── 包まれた印は抑制されずに走査されるので、ここの誤りは直すべき誤検出になり、素通りにはならない。

stale 監査: 抑制印の行を suppress 無効で再検査し、どの検出器にも当たらない行を [STALE-SUPPRESSION] として情報表示だけで報告する(fail にしない・自動除去しない)。言及はそもそも抑制されないので除外規則を持たない。候補は grep と読みで判断し、不要な marker は手で外す。

## hit が出たときの処置

SECRET fail が既に commit / push 済みの内容に当たった時は、下の処置に入る前に止めて owner へ上げる。この skill は追跡下と staged しか扱わない ── HEAD から消しても過去 commit は clone で読めるので、履歴からの根絶は別作業(owner が手で `git-filter-repo` をかけて force-push する)。ただし先に provider 側で rotate すること。private 化も履歴書き換えも、その間ずっと secret は生きている ── 攻撃側から不可逆なのは rotation だけで、これは agent が待たずに owner へ即上げる。

1. redact / placeholder 化: email→noreply、絶対パス→`~`、実名/会社→placeholder(実値は追跡しないローカル config へ)。
2. gitignore: 実データ・秘密は「ローカル退避先」を作って gitignore する(例 `_dev/corpus-private/`・`local_defaults.json`)。ファイルは disk に残し追跡だけ外す(`git rm --cached`)。
3. denylist に追加: 自分固有の語(実名・顧客名)は `.leak-denylist` に足し、以後 DENY で自動検出させる。その repo だけの語・ID の形は repo 直下の `.leak-denylist` へ(global に入れると他 repo を巻き込む)。
4. 既知 FP は明示抑制: どうしても残す行(テスト用の "SECRET" 定数など)は行末に leak-ok を書く。引用符や backtick で囲んではいけない ── 囲んだ形は言及として扱われ抑制しない。安易に使わない ── 抑制した理由が自明な時だけ。

## denylist(自分固有語の登録)

2スコープを合成する。どちらも1行1語・`#` コメント可・語そのものが PII なので gitignore 必須(テンプレ = `.leak-denylist.example`)。

- global = この skill 直下の `.leak-denylist`。マシン上の全 repo に効く。初期化は `cp .leak-denylist.example .leak-denylist`。
- repo = `$(git rev-parse --git-common-dir)/leak-denylist`。その repo でだけ効き、その repo の全 worktree に効く。旧位置 `<repo root>/.leak-denylist` も読み続けるが、そちらは linked worktree から見えない。
- 作業ツリー根に置いた宣言は `git worktree add` した先に存在せず、DENY 検出器が語を黙って狭めたまま `GATE: pass` を返し、語入りの blob が着地する。common dir は通常配置でも `--separate-git-dir` でも両 worktree から同一値を返す唯一のアンカーで、作業ツリーの外なので tracked になり得ない。`dirname(--git-common-dir)` と `git worktree list` の先頭 entry はどちらも separate-git-dir で本体 worktree を指さないので採らない(d-ah-20260730-039)。
- linked worktree に居て common dir 側に宣言が無い時は `[DENY-SCOPE]` を出す。そこは「宣言が無い repo」と「本体 worktree の旧位置にある宣言が届いていない」を局所には区別できない位置で、前者が大多数の正常な状態なので error にはしない ── repo denylist を持たない全 repo の linked worktree が毎回止まると `--no-verify` を教える側になる。
- `.leak-allowhome` は移さない。あれは「この repo は他機のホームを書く」という公開可能な宣言で意図的に tracked、つまり checkout で linked worktree にも付いてくる。
- 語の形: 既定は平文部分一致。`re:<正規表現>` と書くと pattern を張れる(例 `re:\b[0-9]{13}\b` = 申込番号13桁)。壊れた pattern は GATE: error で止まる ── 張ったつもりの網が黙って無効になるのが最悪。
- 照合は Unicode NFC へ寄せ、case を畳んだ側で行う。宣言ファイルの綴りは触らない ── 直すのは比較であって owner が書いた語ではない。NFC で宣言した日本語名は NFD の本文に当たらない(macOS の filesystem は NFD を返し、他ツール由来のテキストは NFC で来るので同じ名前が両方の形で repo に入る)。`Tanaka` と宣言した語は `tanaka` に当たらない。部分一致なので case を畳んでも網の形は変わらない。denyexempt の語も同じ正規形で突き合わせる ── 片方が NFC・片方が NFD だと宣言した例外が黙って効かない。
- `re:` の pattern には IGNORECASE を足さない。書いた人の pattern の意味を黙って変える方が危ないため、case を畳みたい pattern は `(?i)` を自分で付ける。pattern 自身は NFC へ寄せる。
- repo 側 `.leak-denylist` が tracked だと GATE: error。denylist は固有語の平文列挙なので、追跡されること自体が漏洩。

どちらに置くかは「その語が全 repo で漏洩か」で決める。実名・勤務先は global。顧客名・案件固有の ID 形は repo。

global に何でも入れると壊れる repo がある: 議事録や決定台帳に実名が正当に載る repo では、名前を global に入れた瞬間に台帳を更新するたび commit が止まり、語を間引いても hit し続ける。そういう repo は名前ではなく repo 側の pattern(ID の形など)で網を張る。

## denyexempt(global の語を1つの repo だけ外す)

`<repo root>/.leak-denyexempt`。1行1語・`#` コメント可・語そのものが PII なので gitignore 必須(tracked なら GATE: error)。

顧客名を global に置くと全 repo を予防的に守れるが、その顧客の仕事そのものを持つ repo では台帳の見出し行にまで正当に載るので commit が構造的に不可能になる。語を global から抜けば全 repo で守りが消え、必要な repo 全部に repo denylist を配れば平文の PII が repo の数だけ増えて、後から作る repo は守られない。だから既定は守りのままにして、例外を「その例外が実在する repo の側」で1語ずつ宣言する(decisions unit `d-ah-20260730-003`)。

- 外せるのは global スコープの語だけ。repo 側 denylist はその repo のために足した語なので、同じ repo が自分で無効化するのは宣言として意味を成さない。
- `re:` 行は受けない(GATE: error)。広い pattern 一発で検出器が丸ごと死ぬため、外すのは逐語の1語ずつ。
- 抑制は必ず数で見える(`[DENY-EXEMPT]` に件数と長さの fingerprint)。global に該当語が無い宣言は `[STALE-DENYEXEMPT]` として報告する(情報のみ・fail にしない)。

DENY は denylist が空だと「検査して0件」ではなく「検出器が動いていない」。出力の `[DENY-INSTRUMENT]` 行がどちらかを毎回明示する ── 不活性な gate の pass を clean と読み違えないため。`[SCAN-SET]` は同じことを検出器ではなく検査対象の側でやる: 網が張ってあっても、その下に対象が来ていなければ pass は何も意味しない。

## 実データ隔離(検出より上流の予防)

漏洩の根本は「実案件のデータを tracked な test corpus に置いた」こと。検出は最後の網であって、そもそも実データを追跡パスに入れないのが上流の防御。

- 実/機密の入力(顧客ファイル・実案件データ・個人データ)は tracked パスに置かない。gitignore 下の `*-private/`(例 `_dev/corpus-private/`)に置く。
- tracked な test corpus / fixtures は「合成 or 生成物だけ」。生成スクリプトで作れる物だけを追跡する。実ファイルを corpus に cp して回帰 golden を焼くと、その golden にも中身が転写されて二重に漏れる。
- 新しい実データで skill を試す時は `*-private/` に置いて回す。golden を残すなら合成版で。
- `.gitignore` に恒久パターン `**/*-private/` を allow-list 内で落とす。`reference/gitignore-allowlist.md` のテンプレに含む。

DATAFILE(warn)はこの規約の網 ── tracked に binary データが出たら「これは `*-private/` に移すべきでは」を毎回問う。

## 二段の hook(commit と push)

- `hooks/pre-commit`: staged(index の blob)を検査。日々の commit の一次ゲート。
- `hooks/pre-push`: push される commit の blob を検査。feature branch に commit 済みで pre-commit をすり抜けた分を、公開の直前で止める最後の砦。漏洩の本質は「remote に何が届くか」なので pre-push が本命。両方入れる。差分が空でも scanner を呼ぶ ── 呼ばずに exit 0 すると GATE 行が1行も出ず、走ったかどうかが読めない。 両 hook とも `GATE: pass` の時は scanner の出力を捨てて黙り、warn / fail / error の時だけ全文を出す。pass でも全文を見るには `LEAK_CHECK_VERBOSE=1`。
- pre-push は scanner が `--records-from` を持つかを確かめ、持たなければ push を止める。作業ツリーを読む経路に落とすと、通ったように見えて中身を見ていない。
- remote の tip が手元にある push(通常の差分経路)の走査集合は、`rev-list --objects <old>..<new>` ではなく到達集合同士の差 ── new から到達する object のうち old から到達しないもの ── で取る。`A..B` の object 列挙は A 側の境界 commit(B 側の commit の親)の tree しか既知と印さないので、A と B が commit を1つも共有しない履歴書き換え後の force-push では境界が無く、B から到達する blob のほぼ全部が「新しい」と数えられる(2026-09-20 実測: tip 同士で共有する blob が 1539 あるのに除外 0、7860 中 6958 が対象になり、既に remote 上にある古い版の中身で push が止まった)。blob の同一性は oid で決まるので、差集合なら書き換え後の push で走査されるのは書き換えで生まれた blob だけになり、通常の fast-forward でも集合は変わらない(中間 commit にだけ在る blob は new 側にしか無いので残る)。message と author/committer 行も同じ理屈で差分にする: `<old>..<new>` の log を取ったうえで、本文が `<old>` 側の既存 commit と一字一句同じ message と、`<old>` 側に既にある identity 行は落とす(2026-09-20 実測: 書き換え後の force-push は oid が全部変わるので main の 1919 commit 全部の message が走査対象になり、公開済みの古い message 内の example email で止まった。本文で比べると 57 に減り、通常の push では新しい文面が必ず残る)。書き換え前の tip を手元に持っておく(`git fetch <remote>` してから push)のが、この経路に乗る条件。
- remote の tip が手元に無い push は、止めるのではなく全数へ落とす。差分の基準が取れないので、push される ref から到達する全 blob と、全 commit の message と author/committer 行を対象にする。起きるのは fetch していない machine と、履歴書き換えの force-push。後者では remote の tip はもうどこにも存在せず fetch では解決しない ── 履歴からの漏洩除去は必ず force-push で終わるので、ここを止めたままにすると、最も検査が要る場面で毎回衝突し、`--no-verify` が常用になって検査そのものが消える。全数走査は遅いが、force-push の頻度なら払える。
- remote がまだ持たない ref(新規 branch)の基準は、push 先 remote の tracking namespace で取る: `git rev-list <tip> --not --glob=<namespace>/*`。namespace は `remote.<name>.fetch` の dst 側から解き(remote 名と namespace が一致しない repo が実在する)、config の無い名前(URL 直指定)は慣習の `refs/remotes/<name>/*`。公開済みと分かっている別 remote は repo ごとに `git config --add leak-check.publicRemote <name>` で宣言すると和に足される。既定を push 先だけにしたのは、全 tracking ref の和(d-ah-20260802-008)が private な origin にしか無い commit を公開済みと読み、public な別 remote への初回 push で秘密を素通しにしたため(d-ah-20260919-017)。和にすると公開済みの履歴で新規 branch の push が止まる形(2026-08-02 に実測)は宣言で救う。基準の ref を1本選ぶ形(`for-each-ref refs/remotes | head -1`)は採らない ── refname 順の先頭は push 先とも upstream とも無関係な古い tip を引き当てる。該当 ref が1本も無い時(新しい remote への初回 push)と、namespace の壊れた ref で `rev-list` が落ちた時は全数へ落とす ── 失敗時に広く引くことは絶対にしない。落ちた時は stderr で告げる。基準に使った namespace も毎回 stderr に出す。
- commit message と author/committer 行も読む。blob だけを見る検査ではこの種は原理的に見つからない。message は blob ではないので oid では渡せず(scanner は `cat-file blob` で型を固定して読む)、hook が一度 disk へ書いて path として渡す。

導入は `sh leak_scan.sh install`(= `git config core.hooksPath <この skill>/hooks`)。`--copy` は `.git/hooks/` へ cp + chmod +x する形で、更新が届かなくなるので hooksPath を既定にする。どちらも既にある別 tool の hook は上書きしない(その hook から leak-check の hook を呼ぶ)。git hook は git の仕組みなので、どの容器に置いても自動では入らず、`doctor` が入っているかを読む。

## 対照試験(gate が生きているかを確かめる)

`sh tests/run_all.sh` が 6 本(`ab_prepush.sh`・`ab_scan.sh`・`ab_detectors.sh`・`ab_dataok.sh`・`ab_dumpgrep.sh`・`ab_doctor.sh`)を走らせ、suite ごとの最終行を並べる。detectors と prepush の最終行は `OK n / MISS m / GAP g`。セル数はここに書かない ── 数が要るときは走らせて読む(d-ah-20260730-057)。hook か scanner を触ったら run_all を走らせる。root の pytest からも同じ 6 本が走る(`tests/test_leak_check_suites.py`)。6 本は見ている層が違う ── prepush は経路(差分/全数/message/author/新規 branch)、scan は走査集合(第二経路の照合を含む)と宣言ファイルの不変条件、detectors は検出器そのもの、dataok は `.leak-dataok` の ack、dumpgrep は object dump を grep する手順、doctor は配線(`install` が張った hook が commit を実際に止めるか・別 tool の hook を上書きしないか)。どれか 1 本の pass を他の層の証明に読まない(d-ah-20260730-033)。

対照の作り方は1つだけ: 語が入っている検体 A と、語を抜いただけで他は同じ検体 B を並べ、A で fail・B で pass することを見る。片側しか見ない試験は、検出できたのか何も見ていないのかを区別しない ── `[SCAN-SET]` も同じ理由で在る。検体そのものが成立しているかも機械で確かめる(ab_prepush.sh は各検体の全 object を dump し、語の有無が意図どおりかを見てから hook に渡す)。

覆う形: 差分経路と全数経路の両方について、履歴の中間 commit にだけ在る blob・commit message・author 行(d-ah-20260730-056)、削除済み file の blob、新規 branch(語が公開済み側にだけ在る形・自分の commit に在る形・tracking ref が1本も無い形・壊れた tracking ref で `rev-list` が落ちる形。基準の取り方そのものを列挙件数で固定し、最後の形は全数へ落ちることと stderr の通知も見る。d-ah-20260802-008)、index と作業ツリーの食い違い、非 ASCII path、denylist を追跡してしまった場合。検体を作る側では `core.hooksPath` を切る ── 語を含む commit が global の pre-commit に止められ、検体が組み上がらないまま試験を回すことになる。

## 既知の穴と境界(suite が数える)

pass はこれらを検査した証明ではない。何が開いていて何が裁定済みかは、文章ではなく cell が持つ。

- 穴(実証済み・未修正)は `tests/ab_detectors.sh` と `tests/ab_prepush.sh` の GAP cell。理想の結末と今の結末を並べて走り、最終行の `GAP g` が開いている数、顔ぶれは `sh tests/run_all.sh` の GAP 行。穴が閉じると cell は CLOSED で赤くなり、その commit で通常の cell へ昇格する ── 一覧をここに写さない(写した一覧は閉じても残る)。
- 境界(撃たない / 撃つと裁定で決めた片側の形)は同 suite の「境界」cell。HOMEPATH の path-shape 5 形は honest residual FN で knob ではない(decisions/2026-07-26-leak-homepath-path-shape.md)。`<placeholder>` 直後の tail・根に直結した記号・分類の知らない記号は fail 側に倒す ── 局所の判別子が無く、静かな見逃しより騒がしい誤爆を取る。式への代入は secret ではない(d-ah-20260730-044)。抑制印の leak-ok は行全体・全検出器を抑制し、引用符や backtick に包まれた `leak-ok` は言及として抑制しない(d-ah-20261001-*、上「印と言及の別」)。境界を動かすのは修正ではなく裁定なので、cell を変えるなら unit を書く。
- 機構の外(cell にならない): hook が走らない経路 ── `--no-verify`・repo ローカルの `core.hooksPath` 上書き・clone 直後で未導入。clone には hook が付いてこない。zip 容器でない binary(pdf/xls/db)の中身と、checkout されていない submodule の中身は読めず、名指し(`[DATAFILE]`・`[UNSCANNED submodule]`)で残る。

## 反肥大 gate

判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わない ── 「実際に漏れた種別(email・home path・secret・実データ・固有名)」を確実に殺すことに絞る。誤検出は保守側(fail)に倒し、既知 FP は `leak-ok` か denylist 調整で個別に解く。個別抑制で解くのは「その行だけ」の FP に限る ── 同じ形が大量に出る時は fixture の注釈不足ではなく pattern の欠陥なので pattern 側で直す(実例と判定基準は docs/decisions/2026-07-25-leak-homepath-absolute-root.md)。モデルが賢くなっても「現実の公開面を平文で照合する」価値は消えない。
