# leak-check パス ── commit に PII/secret/実データを巻き込まないゲート

rika-chan が commit する前(step 1 の C0・step 6 の締め commit)に必ず挟む決定論ゲート。公開 repo に個人情報・秘密・実業務データが焼き込まれる事故を、人の目でなく機構で止める。実装 = `leak_scan.sh`(同ディレクトリ)。

## いつ走るか
- rika-chan の commit-first(C0)の直前 ── 既存の未 commit を種にする前に、その diff を走査。
- rika-chan の締め commit(step 6)の直前 ── パイプラインが生んだ変更を走査。
- 独立にも: `sh reference/leak_scan.sh --staged`(commit 直前)/ `--tracked`(公開面の全数監査)。
- 恒久化: pre-commit hook(`reference/hooks/pre-commit`)を入れると全 commit で自動発火する(git-init.md 参照)。rika-chan のゲートは「hook を入れていない repo でも効かせる」ための doctrine 層。

## 何を見るか(高信号・保守側に倒す)
- SECRET(fail): API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・`api_key=/token=/password=` 形の代入。
- EMAIL(fail): 個人 email。noreply / example.com / .invalid は除外。
- HOMEPATH(fail): 絶対ホームパス `/Users/<名>`・`/home/<名>`・`C:\Users\<名>`。placeholder 名(victim/you/user…)と ellipsis は除外。→ `~` / `$HOME` へ相対化。
- DENY(fail): ローカル denylist(実名・勤務先・顧客名など generic パターンで拾えない自分固有の語)。
- DATAFILE(warn): 追跡下の binary データ(xlsx/pdf/docx/csv 等)。実/顧客データでないか人が確認。空テンプレ・合成 fixture なら通す。

## 出力の形(fingerprint のみ)
- hit 行は file:line + 種別 + fingerprint(len / head の先頭数文字 / 伏せ字)で示し、マッチした生の値(secret 本文・email 全体・実ユーザ名・denylist 語)は印字しない。scan 出力は scrollback や session transcript に落ちるので、印字自体が再漏洩になる。処置は file:line から対象を開いて行う。
- stale 監査: `leak-ok` を含む行を suppress 無効で再検査し、どの検出器にも当たらない行を [STALE-SUPPRESSION] として情報表示だけで報告する(fail にしない・自動除去しない)。引用符/backtick 内の `leak-ok`(定義や doc の言及)は対象外。候補は grep+読みで判断し、不要な marker は手で外す。

## 三択の処置(hit が出たら)
SECRET fail が既に commit/push 済みの内容に当たった時は、下の三択の前に history-rewrite.md へ ── provider で rotate してから履歴を scrub する(rotation だけが攻撃側から不可逆)。
1. redact / placeholder 化: email→noreply、絶対パス→`~`、実名/会社→placeholder(実値は追跡しないローカル config へ)。
2. gitignore: 実データ・秘密は「ローカル退避先」を作って gitignore する(例: `_dev/corpus-private/`・`local_defaults.json`)。ファイルは disk に残し追跡だけ外す(`git rm --cached`)。
3. denylist に追加: 自分固有の語(実名・顧客名)は `.leak-denylist`(gitignore 必須)に足し、以後 DENY で自動検出させる。
4. 既知 FP は明示抑制: どうしても残す行(テスト用の "SECRET" 定数など)は行末に `leak-ok` を書く。安易に使わない ── 抑制した理由が自明な時だけ。

## denylist(自分固有語の登録)
- 置き場: `reference/.leak-denylist`(1行1語・`#` コメント可)。これ自体が PII なので gitignore 必須(テンプレ = `.leak-denylist.example`)。
- 入れるもの: 実名の全表記ゆれ(姓・フルネーム・ローマ字)・勤務先・過去に扱った顧客名・その他 generic パターンでは拾えない固有語。
- 初期化: `cp reference/.leak-denylist.example reference/.leak-denylist` して自分の語を書く。

## 実データ隔離(根本原因の予防 ── 検出より上流)

今回の client データ漏洩の根本は「実案件のデータを tracked な test corpus に置いた」こと。検出(leak_scan)は最後の網であって、そもそも実データを追跡パスに入れないのが上流の防御。規約:

- 実/機密の入力(顧客ファイル・実案件データ・個人データ)は tracked パスに置かない。gitignore 下の `*-private/`(例 `_dev/corpus-private/`)に置く。
- tracked な test corpus/fixtures は「合成 or 生成物だけ」。生成スクリプト(例 xlsx-router の generate_corpus.py)で作れる物だけを追跡する。実ファイルを corpus に cp して回帰 golden を焼くと、その golden にも中身が転写されて二重に漏れる(今回そうなった)。
- 新しい実データで skill を試す時は corpus-private/ に置いて回す。golden を残すなら合成版で。
- `.gitignore` に恒久パターン: `**/*-private/`(実データ退避先)を allow-list 内で落とす。git-init.md のテンプレにも含める。

leak_scan の DATAFILE(warn)はこの規約の網 ── tracked に binary データが出たら「これは corpus-private に移すべきでは?」を毎回問う。

## 二段の hook(commit と push)

- pre-commit(`hooks/pre-commit`): staged を検査。日々の commit の一次ゲート。
- pre-push(`hooks/pre-push`): push される差分全体を検査。feature branch に commit 済みで pre-commit をすり抜けた分を、公開の直前で止める最後の砦。漏洩の本質は「remote に何が届くか」なので pre-push が本命。両方入れる。

## 反肥大 gate
判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わない ── 「実際に漏れた種別(email・home path・secret・実データ・固有名)」を確実に殺すことに絞る。誤検出は保守側(fail)に倒し、既知 FP は `leak-ok` か denylist 調整で個別に解く。モデルが賢くなっても「現実の公開面を平文で照合する」価値は消えない。
