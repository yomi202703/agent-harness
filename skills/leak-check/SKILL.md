---
name: leak-check
description: >-
  commit や push に PII・secret・実業務データを巻き込まないための決定論ゲート。`leak_scan.sh` で staged 差分(--staged)または追跡下の全公開面(--tracked)を平文照合し、hit を fingerprint だけで報告する。commit 直前・公開直前・公開 repo の全数監査で使い、恒久化には pre-commit と pre-push の2枚の git hook を入れる。rika-chan の走行からも呼ばれるが、単独で走らせてよい。履歴に既に入った漏洩の除去は history-rewrite の担当。
---

# leak-check

公開面に個人情報・秘密・実業務データが焼き込まれる事故を、人の目でなく機構で止める。実装は同ディレクトリの `leak_scan.sh`。

## いつ走るか

- commit の直前: `sh leak_scan.sh --staged`
- 公開面の全数監査: `sh leak_scan.sh --tracked`
- 恒久化: `hooks/pre-commit` と `hooks/pre-push` を入れると全 commit / 全 push で自動発火する(git-init 参照)。この skill を手で回すのは「hook を入れていない repo でも効かせる」ための層。
- rika-chan の走行では checkpoint commit(C0)の直前と締め commit の直前に挟まる。

## 何を見るか(高信号・保守側に倒す)

- SECRET(fail): API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・`api_key=/token=/password=` 形の代入。
- EMAIL(fail): 個人 email。noreply / example.com / .invalid は除外。
- HOMEPATH(fail): 絶対ホームパス `/Users/<名>`・`/home/<名>`・`C:\Users\<名>`。placeholder 名(victim/you/user…)と ellipsis は除外。`~` / `$HOME` へ相対化する。当たるのは絶対パスの根に付いた segment だけ ── `"$case_dir/home/config"`・`./home/config`・`foo/home/bar` のように相対パスの途中に現れる `home/<x>` は home path ではないので当たらない(temp dir に偽 home を作る test fixture を丸ごと落とさないため)。
- DENY(fail): ローカル denylist(実名・勤務先・顧客名など generic パターンで拾えない自分固有の語)。global(全 repo)と repo 直下の2スコープを合成する。
- DATAFILE(warn): 追跡下の binary データ(xlsx/pdf/docx/csv 等)。実データ・顧客データでないか人が確認。空テンプレ・合成 fixture なら通す。

## 何を走査したか(走査集合の可視化)

hit の一覧だけでは「検査して 0 件」と「そもそも検査していない」が同じ pass に見える。この gate の最大の故障は検出器が緩いことではなく、検査対象が黙って消えることなので、走査集合の大きさを毎回出す。

- `[SCAN-SET] 列挙 N 件 / 本文走査 S (読んだ中身: object x, 作業ツリー y)` を fail・warn・pass のどの結末でも必ず印字する。対象 0 件でも印字する ── 無言の結末を作らない。
- 未走査は理由別に別勘定で出す: `binary データ`(拡張子で判定・中身は読まず DATAFILE で報告)/ `binary skip`(未知拡張子で NUL 混じり)/ `submodule`(gitlink・親からは中身が見えない)/ `内容取得不能` / `対象ずれ`(公開される blob を読めず作業ツリーで代替した)。
- 見出しの `未走査/対象ずれ N 件(record 実数)` は record を重複なく数えた実数で、列挙件数を超えない。続く `理由別:` の内訳は1 record が2つの理由に該当しうる(blob を読めず作業ツリーへ落ちた binary など)ので、内訳の合計が実数と一致しないことがある。判定に使うのは実数のほう。
- 中身を1バイトも読めなかった path と submodule は `[UNSCANNED]` / `[UNSCANNED submodule]`、対象ずれは `[SUBJECT-MISMATCH]` として名指しする(件数だけではどれか分からない)。
- 未走査/対象ずれが1件でもあれば結末は `GATE: warn` であって `pass` ではない。走査集合が縮んだまま clean と読まれないため。別の中身を読んだ走行も「対象を見ていない」に数える。
- 列挙があるのに本文を1件も読めず、しかも `内容取得不能` が1件以上ある時は `GATE: error`(exit 2)。全盲の走行を通さない ── 元の quotePath 欠陥はまさにこの形(全 path が disk に存在しない)で pass を出していた。方針上のスキップ(binary データ・binary skip・submodule)だけで走査 0 件になった時は error ではなく `warn`。
- 列挙コマンド自体が失敗した時(repo 外での実行・手元に無い object を指す push 差分など)も `GATE: error`(exit 2)。失敗した列挙は空を返すので、status を見ないと「対象が本当に 0 件」と同じ pass に潰れる。pre-push hook 側も同じで、列挙が非 0 なら空 flist を渡さず push を止める。
- 走査ループのどの skip 経路も必ずカウンタを上げてから抜ける。無計上の `continue` を作らないことがこの計器の不変条件で、次の同型故障を可視にするのはここ。

期待値は自分で照合する。`--tracked` なら `git ls-files -z | tr -cd '\0' | wc -c` と `列挙 N` が一致するはず ── ずれていたら列挙側の故障で、hit が 0 でも clean ではない。

## 何の中身を読むか(公開される blob であって作業ツリーではない)

漏れるのは remote に届く blob であって、手元の disk の今の中身ではない。作業ツリーだけを読む gate は、commit したあとに手で消した secret を pass と報告する。

- `--staged` / pre-commit: index の blob を読む。commit されるのは作業ツリーではなく index の中身。
- `--records-from`(pre-push): push される commit の blob を読む。hook は path だけでなく mode と blob oid を渡す。
- `--tracked`: 作業ツリーを読み、disk から読めない時(sparse checkout・削除済み・権限なし)だけ object へ落ちる。落ちた件数と path は出力に出る。
- 引数なし(`--auto`): staged があれば `--staged` と同じ index の blob、無ければ `--tracked` へ落ちる。
- 明示ファイル群と `--files-from`(旧 hook 互換の path 一覧): 作業ツリーだけを読む。列挙が path しか持たず oid が無いので object へは落ちず、読めなければ `内容取得不能` として `[UNSCANNED]` に計上される。新しい hook は `--files-from` を使わない。

`--staged` は rename(`R`)と type change(`T`)も対象に含める。`ACM` だけだと rename だけの commit が空集合になり、無検査のまま pass していた。

## 列挙(config に依存させない)

列挙は `core.quotePath=false` と `-z` の両方を強制する(repo 側の git config には依存しない)。git の既定 `core.quotePath=true` は非 ASCII を含む path を `"\346\227\245…"` と octal escape した文字列で返し、その名前は disk に存在しないので対象が黙って走査集合から落ちる。実測で 842 中 664 件(79%)が escape され、無検査のまま GATE: pass になった repo がある。`quotePath=false` だけでは足りない ── tab は git 2.50 でも C-quote されるので `-z` が要る。`-z` は path 中の改行でレコードが割れるのも同時に塞ぐ。

repo に `core.quotePath=false` を設定して回避してはいけない。設定の無い machine で計器が無言で死ぬ、というのが元の欠陥そのもの。tracked・staged・push 差分の3経路すべてに効かせる。

## 出力の形(fingerprint のみ)

hit 行は file:line + 種別 + fingerprint(len / head の先頭数文字 / 伏せ字)で示し、マッチした生の値(secret 本文・email 全体・実ユーザ名・denylist 語)は印字しない。scan 出力は scrollback や session transcript に落ちるので、印字自体が再漏洩になる。処置は file:line から対象を開いて行う。

stale 監査: `leak-ok` を含む行を suppress 無効で再検査し、どの検出器にも当たらない行を [STALE-SUPPRESSION] として情報表示だけで報告する(fail にしない・自動除去しない)。引用符/backtick 内の `leak-ok`(定義や doc の言及)は対象外。候補は grep と読みで判断し、不要な marker は手で外す。

## hit が出たときの処置

SECRET fail が既に commit / push 済みの内容に当たった時は、下の処置の前に history-rewrite skill へ。provider で rotate してから履歴を scrub する ── 攻撃側から不可逆なのは rotation だけ。

1. redact / placeholder 化: email→noreply、絶対パス→`~`、実名/会社→placeholder(実値は追跡しないローカル config へ)。
2. gitignore: 実データ・秘密は「ローカル退避先」を作って gitignore する(例 `_dev/corpus-private/`・`local_defaults.json`)。ファイルは disk に残し追跡だけ外す(`git rm --cached`)。
3. denylist に追加: 自分固有の語(実名・顧客名)は `.leak-denylist` に足し、以後 DENY で自動検出させる。その repo だけの語・ID の形は repo 直下の `.leak-denylist` へ(global に入れると他 repo を巻き込む)。
4. 既知 FP は明示抑制: どうしても残す行(テスト用の "SECRET" 定数など)は行末に `leak-ok` を書く。安易に使わない ── 抑制した理由が自明な時だけ。

## denylist(自分固有語の登録)

2スコープを合成する。どちらも1行1語・`#` コメント可・語そのものが PII なので gitignore 必須(テンプレ = `.leak-denylist.example`)。

- global = この skill 直下の `.leak-denylist`。マシン上の全 repo に効く。初期化は `cp .leak-denylist.example .leak-denylist`。
- repo = `<repo root>/.leak-denylist`。その repo でだけ効く。git-init はこれを作る手順を最初から踏む。
- 語の形: 既定は平文部分一致。`re:<正規表現>` と書くと pattern を張れる(例 `re:\b[0-9]{13}\b` = 申込番号13桁)。壊れた pattern は GATE: error で止まる ── 張ったつもりの網が黙って無効になるのが最悪。
- repo 側 `.leak-denylist` が tracked だと GATE: error。denylist は固有語の平文列挙なので、追跡されること自体が漏洩。

どちらに置くかは「その語が全 repo で漏洩か」で決める。実名・勤務先は global。顧客名・案件固有の ID 形は repo。

global に何でも入れると壊れる repo がある: 議事録や決定台帳に実名が正当に載る repo では、名前を global に入れた瞬間に台帳を更新するたび commit が止まる(実例は `~/Projects/MSprimary/_dev/migration-2026-07-23/leak-audit.md`。501件 hit し、語を間引いても3台帳が残る語で hit し続けた)。そういう repo は名前ではなく repo 側の pattern(ID の形など)で網を張る。

DENY は denylist が空だと「検査して0件」ではなく「検出器が動いていない」。出力の `[DENY-INSTRUMENT]` 行がどちらかを毎回明示する ── 不活性な gate の pass を clean と読み違えないため。`[SCAN-SET]` は同じことを検出器ではなく検査対象の側でやる: 網が張ってあっても、その下に対象が来ていなければ pass は何も意味しない。

## 実データ隔離(検出より上流の予防)

漏洩の根本は「実案件のデータを tracked な test corpus に置いた」こと。検出は最後の網であって、そもそも実データを追跡パスに入れないのが上流の防御。

- 実/機密の入力(顧客ファイル・実案件データ・個人データ)は tracked パスに置かない。gitignore 下の `*-private/`(例 `_dev/corpus-private/`)に置く。
- tracked な test corpus / fixtures は「合成 or 生成物だけ」。生成スクリプトで作れる物だけを追跡する。実ファイルを corpus に cp して回帰 golden を焼くと、その golden にも中身が転写されて二重に漏れる。
- 新しい実データで skill を試す時は `*-private/` に置いて回す。golden を残すなら合成版で。
- `.gitignore` に恒久パターン `**/*-private/` を allow-list 内で落とす。git-init のテンプレにも含める。

DATAFILE(warn)はこの規約の網 ── tracked に binary データが出たら「これは `*-private/` に移すべきでは」を毎回問う。

## 二段の hook(commit と push)

- `hooks/pre-commit`: staged(index の blob)を検査。日々の commit の一次ゲート。
- `hooks/pre-push`: push される commit の blob を検査。feature branch に commit 済みで pre-commit をすり抜けた分を、公開の直前で止める最後の砦。漏洩の本質は「remote に何が届くか」なので pre-push が本命。両方入れる。差分が空でも scanner を呼ぶ ── 以前は空だと hook が黙って exit 0 し、GATE 行が1行も出なかった。
- pre-push は scanner が `--records-from` を持つ世代かを確かめ、持たなければ push を止める。古い scanner に落として作業ツリーを読ませるのは、通ったように見えて中身を見ていない経路になる。

導入は `.git/hooks/` へ cp + chmod +x するか、`git config core.hooksPath <この skill>/hooks` で丸ごと有効化する。git hook は git の仕組みなので、どの容器に置いても自動では入らない。

## 既知の穴(実証済み・未修正)

pass はこれらを検査した証明ではない。3本の独立した監査(2026-07-25)と、その後の HOMEPATH pass(decisions/2026-07-25-leak-homepath-absolute-root)が実証し、いずれも取っていない範囲。出所は各項に付す。優先順に:

- DATAFILE の中身は読まない。csv は実質テキストなので、`.csv` に入った secret / email は名前 warn だけで素通りする。
- submodule の中身は走査しない。`[UNSCANNED submodule]` として名指しはするが、親の pass は submodule について何も言っていない。
- UTF-16 等の非 UTF-8 本文は検出器に当たらない(NUL 混じりで binary skip、または UTF-8 replace で pattern が崩れる)。
- `SECRET 代入` は引用符付きの値しか見ない。`.env` 形の `PASSWORD=...`(引用符なし)は当たらない。`sk-proj-` のようなハイフン入り key も `sk-[A-Za-z0-9]{16,}` から外れる。
- `HOMEPATH` の user 名は ASCII のみ。`/Users/<日本語名>` は当たらない。
- (HOMEPATH pass)`HOMEPATH` の `_ROOTED` は、行頭であっても word 文字・`.` `~` `}` `]` `)` `%` `$` `\` を path の続きとみなす。`.../home/<名>`(切り詰めた log)や `%/home/<名>` のようにその1文字で始まる行の絶対 home path は落ちる。`*` は行頭1文字なら撃つが、glob の `**/home/<名>` は落ちる。行頭の `./home/config` を撃たないための意図的な取引で、緩めると元の FP が戻る。
- (HOMEPATH pass・本 pass が狭めた)単文字 flag に直結した絶対 home path は落ちる。`-I/home/<名>`・`-i/home/<名>`・`-C/home/<名>`・`-e/home/<名>` は base(40cbd37)では撃っていたが、直前が word 文字なので 496c2e6 以降は落ちる。空白区切りの `-I /home/<名>` と `=` 連結の `-I=/home/<名>`・`--prefix=/home/<名>` は撃つ。Makefile・build script・貼り付けた build log に出る形。
- (HOMEPATH pass・本 pass が狭めた)diff の marker は行頭1文字目のときだけ撃つ。字下げされた diff(4 空白・tab・`> ` 引用)の `-/home/<名>`・`+/home/<名>` は、幅2の lookbehind が「空白+marker」を見て落ちる。base(40cbd37)では撃っていた。行頭の `-` `+` は現行 head で撃つ。
- (HOMEPATH pass)`HOMEPATH` の Windows 枝 `[A-Za-z]:\Users\` は左に anchor を持たない。colon で終わる文字列の直後に `\Users\` が続くと、その最後の1文字を drive letter と読む。どの corpus でも実例は出ていない。
- `EMAIL` の除外は部分一致。`noreply` や `example.com` を含む実アドレスが除外側に落ちる。
- `leak-ok` は行全体・全検出器を抑制する。同じ行に本物の secret があっても黙る。stale 監査は「何も抑制していない marker」しか報告しない。
- hook が走らない経路(`--no-verify`・repo ローカルの `core.hooksPath` 上書き・clone 直後で未導入)は gate の外。clone には hook が付いてこない。

## 既知の誤検出(実証済み・未修正)

上の穴とは向きが逆 ── 撃つべきでない所で撃つと分かっている形。pass が隠すものではなく fail の側に出るので、穴の一覧には混ぜない。放置すると worker に `--no-verify` を教える側の負債なので、増えたらここで数える:

- `HOMEPATH` は `<...>` の placeholder の直後に絶対パス風の tail が続く行でも撃つ。`>` は path 構成文字の blocklist に無いので、`<world>` の直後に `/home/<名>` の tail が続く doc の placeholder が根付きと読まれる。`>/home/<名>` は本物の redirect 先でもあるため、保守側(fail)に倒したまま残している。firstmate corpus に残る唯一の hit で、`tests/fm-secondmate-harness.test.sh:275` の1件(HOMEPATH pass・decisions/2026-07-25-leak-homepath-absolute-root)。

## 反肥大 gate

判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わない ── 「実際に漏れた種別(email・home path・secret・実データ・固有名)」を確実に殺すことに絞る。誤検出は保守側(fail)に倒し、既知 FP は `leak-ok` か denylist 調整で個別に解く。個別抑制で解くのは「その行だけ」の FP に限る ── 同じ形が大量に出る時は fixture の注釈不足ではなく pattern の欠陥なので pattern 側で直す(実例と判定基準は decisions/2026-07-25-leak-homepath-absolute-root)。モデルが賢くなっても「現実の公開面を平文で照合する」価値は消えない。
