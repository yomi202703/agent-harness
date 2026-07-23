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
- HOMEPATH(fail): 絶対ホームパス `/Users/<名>`・`/home/<名>`・`C:\Users\<名>`。placeholder 名(victim/you/user…)と ellipsis は除外。`~` / `$HOME` へ相対化する。
- DENY(fail): ローカル denylist(実名・勤務先・顧客名など generic パターンで拾えない自分固有の語)。global(全 repo)と repo 直下の2スコープを合成する。
- DATAFILE(warn): 追跡下の binary データ(xlsx/pdf/docx/csv 等)。実データ・顧客データでないか人が確認。空テンプレ・合成 fixture なら通す。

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

DENY は denylist が空だと「検査して0件」ではなく「検出器が動いていない」。出力の `[DENY-INSTRUMENT]` 行がどちらかを毎回明示する ── 不活性な gate の pass を clean と読み違えないため。

## 実データ隔離(検出より上流の予防)

漏洩の根本は「実案件のデータを tracked な test corpus に置いた」こと。検出は最後の網であって、そもそも実データを追跡パスに入れないのが上流の防御。

- 実/機密の入力(顧客ファイル・実案件データ・個人データ)は tracked パスに置かない。gitignore 下の `*-private/`(例 `_dev/corpus-private/`)に置く。
- tracked な test corpus / fixtures は「合成 or 生成物だけ」。生成スクリプトで作れる物だけを追跡する。実ファイルを corpus に cp して回帰 golden を焼くと、その golden にも中身が転写されて二重に漏れる。
- 新しい実データで skill を試す時は `*-private/` に置いて回す。golden を残すなら合成版で。
- `.gitignore` に恒久パターン `**/*-private/` を allow-list 内で落とす。git-init のテンプレにも含める。

DATAFILE(warn)はこの規約の網 ── tracked に binary データが出たら「これは `*-private/` に移すべきでは」を毎回問う。

## 二段の hook(commit と push)

- `hooks/pre-commit`: staged を検査。日々の commit の一次ゲート。
- `hooks/pre-push`: push される差分全体を検査。feature branch に commit 済みで pre-commit をすり抜けた分を、公開の直前で止める最後の砦。漏洩の本質は「remote に何が届くか」なので pre-push が本命。両方入れる。

導入は `.git/hooks/` へ cp + chmod +x するか、`git config core.hooksPath <この skill>/hooks` で丸ごと有効化する。git hook は git の仕組みなので、どの容器に置いても自動では入らない。

## 反肥大 gate

判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わない ── 「実際に漏れた種別(email・home path・secret・実データ・固有名)」を確実に殺すことに絞る。誤検出は保守側(fail)に倒し、既知 FP は `leak-ok` か denylist 調整で個別に解く。モデルが賢くなっても「現実の公開面を平文で照合する」価値は消えない。
