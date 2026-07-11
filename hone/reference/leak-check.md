# leak-check パス ── commit に PII/secret/実データを巻き込まないゲート

hone が commit する前(step 1 の C0・step 6 の締め commit)に必ず挟む決定論ゲート。公開 repo に個人情報・秘密・実業務データが焼き込まれる事故を、人の目でなく機構で止める。実装 = `leak_scan.sh`(同ディレクトリ)。

## いつ走るか
- hone の commit-first(C0)の直前 ── 既存の未 commit を種にする前に、その diff を走査。
- hone の締め commit(step 6)の直前 ── パイプラインが生んだ変更を走査。
- 独立にも: `sh reference/leak_scan.sh --staged`(commit 直前)/ `--tracked`(公開面の全数監査)。
- 恒久化: pre-commit hook(`reference/hooks/pre-commit`)を入れると全 commit で自動発火する(git-init.md 参照)。hone のゲートは「hook を入れていない repo でも効かせる」ための doctrine 層。

## 何を見るか(高信号・保守側に倒す)
- SECRET(fail): API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・`api_key=/token=/password=` 形の代入。
- EMAIL(fail): 個人 email。noreply / example.com / .invalid は除外。
- HOMEPATH(fail): 絶対ホームパス `/Users/<名>`・`/home/<名>`・`C:\Users\<名>`。placeholder 名(victim/you/user…)と ellipsis は除外。→ `~` / `$HOME` へ相対化。
- DENY(fail): ローカル denylist(実名・勤務先・顧客名など generic パターンで拾えない自分固有の語)。
- DATAFILE(warn): 追跡下の binary データ(xlsx/pdf/docx/csv 等)。実/顧客データでないか人が確認。空テンプレ・合成 fixture なら通す。

## 三択の処置(hit が出たら)
1. redact / placeholder 化: email→noreply、絶対パス→`~`、実名/会社→placeholder(実値は追跡しないローカル config へ)。
2. gitignore: 実データ・秘密は「ローカル退避先」を作って gitignore する(例: `_dev/corpus-private/`・`local_defaults.json`)。ファイルは disk に残し追跡だけ外す(`git rm --cached`)。
3. denylist に追加: 自分固有の語(実名・顧客名)は `.leak-denylist`(gitignore 必須)に足し、以後 DENY で自動検出させる。
4. 既知 FP は明示抑制: どうしても残す行(テスト用の "SECRET" 定数など)は行末に `leak-ok` を書く。安易に使わない ── 抑制した理由が自明な時だけ。

## denylist(自分固有語の登録)
- 置き場: `reference/.leak-denylist`(1行1語・`#` コメント可)。**これ自体が PII なので gitignore 必須**(テンプレ = `.leak-denylist.example`)。
- 入れるもの: 実名の全表記ゆれ(姓・フルネーム・ローマ字)・勤務先・過去に扱った顧客名・その他 generic パターンでは拾えない固有語。
- 初期化: `cp reference/.leak-denylist.example reference/.leak-denylist` して自分の語を書く。

## 反肥大 gate
判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わない ── 「実際に漏れた種別(email・home path・secret・実データ・固有名)」を確実に殺すことに絞る。誤検出は保守側(fail)に倒し、既知 FP は `leak-ok` か denylist 調整で個別に解く。モデルが賢くなっても「現実の公開面を平文で照合する」価値は消えない。
