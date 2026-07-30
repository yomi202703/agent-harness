# Windows 共有 - 移植性メモ

このリポジトリ(`~/.claude/skills`)を Windows の Claude Code へ `git clone` / `pull` で渡すときの送り手側メモ。

## 前提: clone なので全 skill が降りる

共有は `git clone` / `pull`。全 skill がそのまま Windows 側に入る。自動除外はしない
(`git archive` 専用の `export-ignore` は clone では無効なため、属性での除外は不採用)。
clone でも効くのは改行正規化(`.gitattributes` の `eol=lf`)だけで、これは checkout 時に
適用され shell スクリプト(`skills/rika-chan/reference/deadcode-setup.sh` 等)の CRLF 破壊を防ぐ。

このため、下記「Windows で動かない skill」も Windows 側 Claude の skill 一覧に載る。
誤って起動すると失敗する。手動で使わない運用で回避する(必要なら後から各マシンで削除)。

## 移植性の階層

そのまま動く(Windows 可搬)
- 文書系(方法論・プロンプト)中心の大多数は OS 非依存。
- Python 実行系(ai-wiki / work-report / pdf-to-md)は
  `Path.home()` / `expanduser` / `os.environ` 経由でパス可搬。

注意が要る
- chatgpt-web - Chrome パスを OS 判定で解決するよう修正済み。Windows でも Chrome が
  インストール済み + ChatGPT に手動ログイン済みなら動く。
- rika-chan の deadcode パス - `reference/deadcode-setup.sh` は `brew` 前提で Windows では自動セットアップ不可。ast-grep 等を
  winget/choco/手動で入れれば dead-code 検出は動く。
- ai-wiki 等の起動手順に出る `python3` は Windows では `python` / `py` に読み替える。
- xlsx-router - 入口が `scripts/xlsx_artifact.sh`(bash + Node)に変わった。bash が要る
  ので Windows では Git Bash / WSL 経由になる。中身は
  `node <repo>/dist/cli.mjs artifact` を呼ぶだけなので、PowerShell から直接その1行を
  叩けば動く。変換器の場所は `XLSX_JSF_HOME` で上書きできる。残る Python 経路
  (`xlsx_visual.py` の PNG レンダ)は LibreOffice と poppler が要る。

Windows で動かない(降りてくるが起動しないこと)
- recall - `~/Projects/recall` を絶対パス参照(別マシン固定。recall 本体を用意し
  パスを書き換えれば動く)。

## 検証していないこと(W1)

「Windows で実際に動くか」は実機がないため未検証。上記は送り手側・静的監査の結論であり、
runtime の pass/fail は受領側で確認すること。

## harness の受け取り

Windows 側では `harness/machines/default.toml` を基準に、必要なら端末名と
Python launcher を上書きする machine overlay を追加する。canonical config
へ credential を書かない。clone 後は次の順で確認する。

```powershell
py scripts/render_harness.py
py scripts/harnessctl.py --machine <device> doctor --source-only
py scripts/harnessctl.py --machine <device> install --replace --retire-legacy --dry-run
py scripts/harnessctl.py --machine <device> install --replace --retire-legacy
py scripts/harnessctl.py --machine <device> probe
```

`sync pull` は dirty tree を拒否し `git pull --ff-only` だけを実行する。
Windows実機でのHook command quotingとClaude/Codexプロセス探索は引き続きW1である。

## ターミナル

mac の常用ターミナルは WezTerm + herdr。harness 側の設定は不要。

Windows デスクトップに常用ターミナルの写像は無い。Tabby とその自作2プラグイン
(注意インジケータ・日本語 IME 二重入力の修正)は 2026-07-30 に完全撤去した
(`docs/decisions/units/d-ah-20260730-037.md`)。プラグインの記録は
`docs/archive/tabby-retirement-2026-07/` に凍結してある。Windows へ新規に配置する
物はもう無い。

写像表の一次記述だった `skills/transplant/reference/windows.md` は transplant 退役で
失われた(`docs/decisions/2026-07-23-four-skill-retirement.md`。必要なら git 履歴から
復元する)。
