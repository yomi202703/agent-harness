---
name: leak-check
description: >-
  commit や push に PII・secret・実業務データを巻き込まないための決定論ゲート。`leak_scan.sh` で staged 差分(--staged)または追跡下の全公開面(--tracked)を平文照合し、hit を fingerprint だけで報告する。commit 直前・公開直前・公開 repo の全数監査で使い、恒久化には pre-commit と pre-push の2枚の git hook を入れる。rika-chan の走行からも呼ばれるが、単独で走らせてよい。履歴に既に入った漏洩の除去はこの skill の担当外で、owner が手で処置する。
---

# leak-check

公開面に個人情報・秘密・実業務データが焼き込まれるのを、人の目でなく機構で止める。実装は同ディレクトリの `leak_scan.sh`。

## いつ走るか

- commit の直前: `sh leak_scan.sh --staged`
- 公開面の全数監査: `sh leak_scan.sh --tracked`
- 恒久化: `hooks/pre-commit` と `hooks/pre-push` を入れると全 commit / 全 push で自動発火する(git-init 参照)。この skill を手で回すのは「hook を入れていない repo でも効かせる」ための層。
- rika-chan の走行では checkpoint commit(C0)の直前と締め commit の直前に挟まる。

## 何を見るか(高信号・保守側に倒す)

- SECRET(fail): API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・`api_key=/token=/password=` 形の代入。
- EMAIL(fail): 個人 email。noreply / example.com / .invalid は除外。`git@host:path` 形の SSH remote URL は post-match で shape 判定して除外する(local part が厳密に `git` かつ一致した domain の直後が `:`。host を EMAIL_OK に足す形は取っていない ── docs/decisions/units/d-ah-20260726-004)。
- HOMEPATH(fail): 絶対ホームパス `/Users/<名>`・`/home/<名>`・`C:\Users\<名>`。placeholder 名(victim/you/user…)と ellipsis は除外。`~` / `$HOME` へ相対化する。判定は unanchored match のあと path shape を post-match で分類する(単一文字 lookbehind ではない)。名前の切り出しは path の境界になり得る文字(introducer と閉じ括弧)で必ず止める ── 止めないと名前がその1文字を飲んで charset から外れ、`/etc/passwd` の行が丸ごと clean と読まれる(2026-07-30 に閉じた。d-ah-20260730-042)。当たるのは絶対パスの根に付いた segment と、行内の flag 直結(`gcc -I/home/<名>` のように diff marker の位置ではない `-` に直結した形)・字下げ diff marker・redirect 先・`\\?\C:\Users\<名>` 形の extended-length prefix。`"$case_dir/home/config"`・`./home/config`・`foo/home/bar`・`$(pwd)/home/x` のように相対/展開の途中に現れる `home/<x>` は当たらない。
- DENY(fail): ローカル denylist(実名・勤務先・顧客名など generic パターンで拾えない自分固有の語)。global(全 repo)と repo 直下の2スコープを合成する。
- DATAFILE(warn): 追跡下の binary データ(xlsx/pdf/docx/zip/db 等・中身は未走査)。実データ・顧客データでないか人が確認。空テンプレ・合成 fixture なら通す。
- DATAFILE_TEXT(warn): 追跡下の csv/tsv。実質テキストなので中身は全検出器に通した上で、ファイルそのものが実/顧客データでないかは人が確認する。確認済みの中身は `<repo root>/.leak-dataok` に `<path> <blob oid 先頭12桁以上>` の1行で宣言すると warn が消える(warn 行が現在の oid をそのまま提示する)。oid 固定なので中身が変われば warn が再点灯し、再確認して1行を書き直すのが再 ack。path だけの宣言・binary 側の宣言は受けない(GATE: error)── 前者は「いつの中身を確認したか」が消え、後者は走査しない class の変更を黙って通す穴になる。抑制は [DATAOK] の数で見え、何も抑制しない宣言は [STALE-DATAOK] で報告される。.leak-dataok は path と oid だけなので追跡してよい。

## 何を走査したか(走査集合の可視化)

hit の一覧だけでは「検査して 0 件」と「そもそも検査していない」が同じ pass に見える。この gate の最大の故障は検出器が緩いことではなく、検査対象が黙って消えることなので、走査集合の大きさを毎回出す。

- `[SCAN-SET] 列挙 N 件 / 本文走査 S (読んだ中身: object x, 作業ツリー y)` を fail・warn・pass のどの結末でも必ず印字する。対象 0 件でも印字する ── 無言の結末を作らない。
- 未走査は理由別に別勘定で出す: `binary データ`(拡張子で判定・中身は読まず DATAFILE で報告)/ `binary skip`(未知拡張子で NUL 混じり)/ `submodule`(gitlink・親からは中身が見えない)/ `内容取得不能` / `対象ずれ`(公開される blob を読めず作業ツリーで代替した)。csv/tsv は走査済みなので未走査には入らない(DATAFILE_TEXT は名指しのみ)。.leak-dataok による抑制件数も SCAN-SET の下に出る。
- 見出しの `未走査/対象ずれ N 件(record 実数)` は record を重複なく数えた実数で、列挙件数を超えない。続く `理由別:` の内訳は1 record が2つの理由に該当しうる(blob を読めず作業ツリーへ落ちた binary など)ので、内訳の合計が実数と一致しないことがある。判定に使うのは実数のほう。
- 中身を1バイトも読めなかった path と submodule は `[UNSCANNED]` / `[UNSCANNED submodule]`、対象ずれは `[SUBJECT-MISMATCH]` として名指しする(件数だけではどれか分からない)。
- 未走査/対象ずれが1件でもあれば結末は `GATE: warn` であって `pass` ではない。走査集合が縮んだまま clean と読まれないため。別の中身を読んだ走行も「対象を見ていない」に数える。
- 列挙があるのに本文を1件も読めず、しかも `内容取得不能` が1件以上ある時は `GATE: error`(exit 2)。全盲の走行を通さない ── 全 path が disk に存在しない形は、列挙が壊れている時にそのまま起きる。方針上のスキップ(binary データ・binary skip・submodule)だけで走査 0 件になった時は error ではなく `warn`。
- 列挙コマンド自体が失敗した時(repo 外での実行・手元に無い object を指す push 差分など)も `GATE: error`(exit 2)。失敗した列挙は空を返すので、status を見ないと「対象が本当に 0 件」と同じ pass に潰れる。pre-push hook 側も同じで、列挙が非 0 なら空 flist を渡さず push を止める。
- 走査ループのどの skip 経路も必ずカウンタを上げてから抜ける。無計上の `continue` を作らないことがこの計器の不変条件で、次の同型故障を可視にするのはここ。

期待値は自分で照合する。`--tracked` なら `git ls-files -z | tr -cd '\0' | wc -c` と `列挙 N` が一致するはず ── ずれていたら列挙側の故障で、hit が 0 でも clean ではない。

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

stale 監査: `leak-ok` を含む行を suppress 無効で再検査し、どの検出器にも当たらない行を [STALE-SUPPRESSION] として情報表示だけで報告する(fail にしない・自動除去しない)。引用符/backtick 内の `leak-ok`(定義や doc の言及)は対象外。候補は grep と読みで判断し、不要な marker は手で外す。

## hit が出たときの処置

SECRET fail が既に commit / push 済みの内容に当たった時は、下の処置に入る前に止めて owner へ上げる。この skill は追跡下と staged しか扱わない ── HEAD から消しても過去 commit は clone で読めるので、履歴からの根絶は別作業(owner が手で `git-filter-repo` をかけて force-push する)。ただし先に provider 側で rotate すること。private 化も履歴書き換えも、その間ずっと secret は生きている ── 攻撃側から不可逆なのは rotation だけで、これは agent が待たずに owner へ即上げる。

1. redact / placeholder 化: email→noreply、絶対パス→`~`、実名/会社→placeholder(実値は追跡しないローカル config へ)。
2. gitignore: 実データ・秘密は「ローカル退避先」を作って gitignore する(例 `_dev/corpus-private/`・`local_defaults.json`)。ファイルは disk に残し追跡だけ外す(`git rm --cached`)。
3. denylist に追加: 自分固有の語(実名・顧客名)は `.leak-denylist` に足し、以後 DENY で自動検出させる。その repo だけの語・ID の形は repo 直下の `.leak-denylist` へ(global に入れると他 repo を巻き込む)。
4. 既知 FP は明示抑制: どうしても残す行(テスト用の "SECRET" 定数など)は行末に `leak-ok` を書く。安易に使わない ── 抑制した理由が自明な時だけ。

## denylist(自分固有語の登録)

2スコープを合成する。どちらも1行1語・`#` コメント可・語そのものが PII なので gitignore 必須(テンプレ = `.leak-denylist.example`)。

- global = この skill 直下の `.leak-denylist`。マシン上の全 repo に効く。初期化は `cp .leak-denylist.example .leak-denylist`。
- repo = `$(git rev-parse --git-common-dir)/leak-denylist`。その repo でだけ効き、その repo の全 worktree に効く。旧位置 `<repo root>/.leak-denylist` も読み続けるが、そちらは linked worktree から見えない。
- 置き場を git common dir にした理由: 2026-07-30 実測で、作業ツリー根に置いた宣言は `git worktree add` した先に存在せず、DENY 検出器が語 2 件から 1 件へ黙って狭まったまま `GATE: pass` を返し、語入りの blob が着地した。common dir は通常配置でも `--separate-git-dir` でも両 worktree から同一値を返した唯一のアンカーで、作業ツリーの外なので tracked になり得ない。`dirname(--git-common-dir)` と `git worktree list` の先頭 entry はどちらも separate-git-dir で本体 worktree を指さなかったので採らない(d-ah-20260730-039)。
- linked worktree に居て common dir 側に宣言が無い時は `[DENY-SCOPE]` を出す。そこは「宣言が無い repo」と「本体 worktree の旧位置にある宣言が届いていない」を局所には区別できない位置で、前者が大多数の正常な状態なので error にはしない ── repo denylist を持たない全 repo の linked worktree が毎回止まると `--no-verify` を教える側になる。
- `.leak-allowhome` は移さない。あれは「この repo は他機のホームを書く」という公開可能な宣言で意図的に tracked、つまり checkout で linked worktree にも付いてくる。
- 語の形: 既定は平文部分一致。`re:<正規表現>` と書くと pattern を張れる(例 `re:\b[0-9]{13}\b` = 申込番号13桁)。壊れた pattern は GATE: error で止まる ── 張ったつもりの網が黙って無効になるのが最悪。
- 照合は Unicode NFC へ寄せ、case を畳んだ側で行う。宣言ファイルの綴りは触らない ── 直すのは比較であって owner が書いた語ではない。2026-07-30 に両方の素通りを実測: NFC で宣言した日本語名が NFD の本文に当たらず(macOS の filesystem は NFD を返し、他ツール由来のテキストは NFC で来るので同じ名前が両方の形で repo に入る)、`Tanaka` と宣言して `tanaka` が通っていた。部分一致なので case を畳んでも網の形は変わらない。denyexempt の語も同じ正規形で突き合わせる ── 片方が NFC・片方が NFD だと宣言した例外が黙って効かない。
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
- `.gitignore` に恒久パターン `**/*-private/` を allow-list 内で落とす。git-init のテンプレにも含める。

DATAFILE(warn)はこの規約の網 ── tracked に binary データが出たら「これは `*-private/` に移すべきでは」を毎回問う。

## 二段の hook(commit と push)

- `hooks/pre-commit`: staged(index の blob)を検査。日々の commit の一次ゲート。
- `hooks/pre-push`: push される commit の blob を検査。feature branch に commit 済みで pre-commit をすり抜けた分を、公開の直前で止める最後の砦。漏洩の本質は「remote に何が届くか」なので pre-push が本命。両方入れる。差分が空でも scanner を呼ぶ ── 呼ばずに exit 0 すると GATE 行が1行も出ず、走ったかどうかが読めない。
- pre-push は scanner が `--records-from` を持つ世代かを確かめ、持たなければ push を止める。古い scanner に落として作業ツリーを読ませるのは、通ったように見えて中身を見ていない経路になる。
- remote の tip が手元に無い push は、止めるのではなく全数へ落とす。差分の基準が取れないので、push される ref から到達する全 blob と、全 commit の message と author/committer 行を対象にする。起きるのは fetch していない machine と、履歴書き換えの force-push。後者では remote の tip はもうどこにも存在せず fetch では解決しない ── 履歴からの漏洩除去は必ず force-push で終わるので、ここを止めたままにすると、最も検査が要る場面で毎回衝突し、`--no-verify` が常用になって検査そのものが消える。全数走査は遅いが、force-push の頻度なら払える。
- remote がまだ持たない ref(新規 branch)の基準は、`git rev-list <tip> --not --remotes` で取る ── 「どの remote-tracking ref からも到達できない commit」が範囲になる。基準の ref を1本選ぶ形は 2026-08-02 まで `for-each-ref refs/remotes | head -1`、つまり refname 順の先頭だった。remote が2つある repo や削除した remote の tracking ref が残る repo では、これが無関係な古い branch の tip を日常的に引き当て、merge-base が実際の公開点のはるか手前へ落ちる(firstmate repo で実測: 68 commit 手前まで遡り、既に origin にある commit の author 行で新規 branch の push が全部止まった)。公開済みの履歴で止まる gate は `--no-verify` を常用させる。tracking ref が1本も無い時と、壊れた ref で `rev-list` が落ちた時は全数へ落とす ── 失敗時に広く引くことは絶対にしない。落ちた時は stderr で告げる(壊れた ref が1本あるだけで絞り込みは恒久的に効かなくなり、黙って落ちると operator には遅さと誤 block しか見えない)。tracking ref が0本の場合は成功して全数になるので、これは劣化ではなく通知もしない(d-ah-20260802-008)。
- commit message と author/committer 行も読むのは、実際の漏洩がそこにあったため。PII を除去した時の commit が、除去した物の一覧として顧客名を message に書いていた。blob だけを見る検査ではこの種は原理的に見つからない。message は blob ではないので oid では渡せず(scanner は `cat-file blob` で型を固定して読む)、hook が一度 disk へ書いて path として渡す。

導入は `git config core.hooksPath <この skill>/hooks` で丸ごと有効化する。`.git/hooks/` へ cp + chmod +x してもよいが、更新が届かなくなるので hooksPath を既定にする。git hook は git の仕組みなので、どの容器に置いても自動では入らない。

## 対照試験(gate が生きているかを確かめる)

`tests/ab_prepush.sh`・`tests/ab_scan.sh`・`tests/ab_detectors.sh`。どれも引数なしで走り、最終行に `OK n / MISS m` を印字する。セル数はここに書かない ── 2026-07-30 に一度訂正した数を、同じ日にセルを足すたび3回 stale にした。数が要るときは走らせて最終行を読む(d-ah-20260730-057)。hook か scanner を触ったら3本とも走らせる。3本は見ている層が違う ── prepush は経路(差分/全数/message/author/新規 branch)、scan は走査集合と宣言ファイルの不変条件、detectors は検出器そのもの。前2本は検出器を1セルも見ていないので、pass を「検出器が生きている」と読んではいけない(2026-07-30 に実測、d-ah-20260730-033)。

対照の作り方は1つだけ: 語が入っている検体 A と、語を抜いただけで他は同じ検体 B を並べ、A で fail・B で pass することを見る。片側しか見ない試験は、検出できたのか何も見ていないのかを区別しない ── この skill が繰り返し踏んだのはその形で、`[SCAN-SET]` も同じ理由で在る。検体そのものが成立しているかも機械で確かめる(ab_prepush.sh は各検体の全 object を dump し、語の有無が意図どおりかを見てから hook に渡す)。

覆う形: 差分経路と全数経路の両方について、履歴の中間 commit にだけ在る blob・commit message・author 行(2026-07-30 まで、差分経路はこの3つをどれも見ていなかった。d-ah-20260730-056)、削除済み file の blob、新規 branch(語が公開済み側にだけ在る形・自分の commit に在る形・tracking ref が1本も無い形・壊れた tracking ref で `rev-list` が落ちる形。基準の取り方そのものを列挙件数で固定し、最後の形は全数へ落ちることと stderr の通知も見る。d-ah-20260802-008)、index と作業ツリーの食い違い、非 ASCII path、denylist を追跡してしまった場合。検体を作る側では `core.hooksPath` を切る ── 語を含む commit が global の pre-commit に止められ、検体が組み上がらないまま試験を回すことになる。

## 既知の穴(実証済み・未修正)

pass はこれらを検査した証明ではない。以下はいずれも実証済みで、いずれも取っていない範囲。優先順に:

- HOMEPATH は JSON escape された絶対パスを見ない。`{"root": "\\/Users/<名>/x"}` の形は `/Users/` の literal を持たないので当たらない(2026-07-30 実測・未修正)。
- DATAFILE のうち binary(xlsx/pdf/docx/zip/db 等)の中身は読まない。csv/tsv は 2026-07-30 から中身も検出器に通す(名指しは続ける ── 実/顧客データかは人が見る。d-ah-20260730-045)。xlsx の中身は parser が要るので未対応で、実在の追跡下 PII はそちら側にある。
- submodule の中身は走査しない。`[UNSCANNED submodule]` として名指しはするが、親の pass は submodule について何も言っていない。
- UTF-16 等の非 UTF-8 本文は検出器に当たらない(NUL 混じりで binary skip、または UTF-8 replace で pattern が崩れる)。
- `SECRET 代入(引用符なし)` の値は式の入らない charset(`[A-Za-z0-9_+-]`)に限る。`token = SOME_CONST` のように十分長い定数からの代入は撃つが(この doc の例は 12 文字の下限未満なので撃たない)、`token = uuid.uuid4().hex` のような式は撃たない。最初の実装は値側を「空白まで」にして追跡面で 10 件の誤検出を出したので絞った(2026-07-30・d-ah-20260730-044)。
- `HOMEPATH` の user 名は ASCII のみ。`/Users/<日本語名>` は当たらない。
- (HOMEPATH path-shape)`cd/home/<名>`・`pushd/home/<名>`・`source/home/<名>` のように、空白無しで command 名に直結した絶対 home 形は撃たない。path shape は `foo/home/bar` と同じ mid-path word であり、bare-word を撃つと fragment FP が戻る。token 規則の検証で衝突が証明済みで、knob ではない(honest residual FN。decisions/2026-07-26-leak-homepath-path-shape)。
- (HOMEPATH path-shape)flag が token 先頭に無い形(`word-I/home/<名>`・`foo-I/home/<名>`)は撃たない。行内の token 境界に立つ `-I/home` だけを flag glued と読む。
- diff marker の位置に立つ `-` に直結した flag(`-I/home/<名>`・`--prefix/home/<名>` が行頭・字下げ・tab、またはそれ自身が marker 位置にある引用符・`>` 引用の直後に立つ形。行頭の `` `-I/home/<名>` `` もこれ)は撃たない。行の途中の引用符はただの token 境界なので、`gcc "-I/home/<名>"`・`CC="-I/home/<名>"`・`["-I/home/<名>"]` は flag として撃つ。同じ位置の同じ形は diff で消された相対パス(`foo/home/bar` の前に `-` が付いた形)でもあり、局所には区別できない。marker 位置の定義は1箇所(`_home_marker_position`)にまとめてあるので、`-` と `+` が同じ位置で違う判定になることは構造上起きない。空白区切りの `-I /home/<名>`・`=` 連結の `-I=/home/<名>`・行内の `gcc -I/home/<名>` は撃つ。
- 行頭や切り詰めた log の `.../home/<名>`・`%/home/<名>` のように path 続き文字で始まる行の絶対 home は、mid-path として落ちる(従来どおり)。
- `*` は1文字でも glob として落とす。`*/home/<名>`・`**/home/<名>` はどちらも撃たない。glob pattern を絶対 home path と読む方が害が大きいので、狭めた側に倒してある。
- pre-push の「公開済み」判定は remote を区別しない。新規 branch の範囲から差し引くのは全 remote-tracking ref から到達できる commit なので、private remote へ押した履歴は public remote への初回 push でも差し引かれる。閉じるには push 先 remote の tracking namespace を解決して、その ref だけを公開の証拠にすることになるが、remote 名と namespace は一致せず(実測: push 先は `no-mistakes`・tracking は `gatecheck/`)、push 先の ref だけでは公開点に届かない repo が実在する(同じ実測で公開点は `origin` 側にしかなく、push 先だけに絞っても誤 block は消えなかった)。2026-08-02 の基準修正でこの穴は閉じていない ── 選び方が refname 順から全 ref の和に変わったので、複数 remote が在る repo では偶然ではなく毎回この形になる(d-ah-20260802-008)。
- `EMAIL` の除外は部分一致。`noreply` や `example.com` を含む実アドレスが除外側に落ちる。
- `leak-ok` は行全体・全検出器を抑制する。同じ行に本物の secret があっても黙る。stale 監査は「何も抑制していない marker」しか報告しない。
- hook が走らない経路(`--no-verify`・repo ローカルの `core.hooksPath` 上書き・clone 直後で未導入)は gate の外。clone には hook が付いてこない。

## 既知の誤検出(実証済み・未修正)

上の穴とは向きが逆 ── 撃つべきでない所で撃つと分かっている形。pass が隠すものではなく fail の側に出るので、穴の一覧には混ぜない。放置すると worker に `--no-verify` を教える側の負債なので、増えたらここで数える:

- `HOMEPATH` は `<...>` の placeholder の直後に絶対パス風の tail が続く行でも撃つ。`>` は path 続き文字ではなく introducer 側なので、doc の `<world>` の直後に `/home/<名>` の tail が続く形が根付きと読まれる。
- 上を閉じるために contiguous `<word>` を抑制してはいけない。同じ形は markup に包まれた本物の絶対パス(`<li>/home/<名>`・`Set <var>/home/<名> as root`)でもあり、抑制すると fail-on-hit の gate が黙る。局所の判別子が無く HTML tag 名の allowlist は判別子ではないので、静かな見逃しより騒がしい誤爆を取る。`>/home/<名>` は本物の redirect 先でもある。
- 根に直結した `+` `-` は、直前の1文字が word 文字(= `foo-/home/<名>` の mid-token)でない限り撃つ。`"-/home/<名>"`・`> -/home/<名>`・`echo "-/home/<名>"`・空白で切れた `foo -/home/<名>`・`ls -/home/<名>` はいずれも撃つ ── marker が何であれ後ろの絶対パスは根付きなので、fail 側に倒している。`+` 側も同じ位置で同じに撃つので、非対称ではない。
- 分類の知らない punctuation は fail 側に倒す(`!/home/<名>`・`?/home/<名>`・`#/home/<名>`・`@/home/<名>` は撃つ)。allow-list にすると数え落とした記号の分だけ検出器が黙って narrow になるため、意図的にこちら側。
- (EMAIL SSH remote URL)scp 形の `git@host:path` は shape 分類器で除外したが、scheme 形の `ssh://git@host/owner/repo.git` と `git+ssh://git@host/...` は今も EMAIL に当たって gate を落とす。同じ誤検出種の未修正分であって、出荷した shape 判定(local part が厳密に `git` かつ一致した domain の直後が `:`)の欠陥でも不整合でもない ── scheme 形は domain の直後が `/` なので、閉じるには scheme prefix を後ろ向きに見る別の判別子が要り、本 pass の範囲外(docs/decisions/units/d-ah-20260726-004)。follow-up として持つ。なお port 形 `ssh://git@host:22/...` は現分類器で既に除外される ── 実際に SSH remote URL なので判定として正しく、付随的に得られた正解であって閉じるべき不整合ではない(port 形で撃つように直すのは退行)。
- いずれも `leak-ok` で行単位に抑制する。同じ形が大量に出るなら pattern の欠陥なので、pattern 側で直して当欄を更新する。

## 反肥大 gate

判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わない ── 「実際に漏れた種別(email・home path・secret・実データ・固有名)」を確実に殺すことに絞る。誤検出は保守側(fail)に倒し、既知 FP は `leak-ok` か denylist 調整で個別に解く。個別抑制で解くのは「その行だけ」の FP に限る ── 同じ形が大量に出る時は fixture の注釈不足ではなく pattern の欠陥なので pattern 側で直す(実例と判定基準は decisions/2026-07-25-leak-homepath-absolute-root)。モデルが賢くなっても「現実の公開面を平文で照合する」価値は消えない。
