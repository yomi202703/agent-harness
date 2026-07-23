# ホームのツールキャッシュ・散乱ファイル選別 (design)

date: 2026-07-23
status: approved (design), not yet executed

## 目的

`~` (ホームディレクトリ) に溜まった過去の残骸・移行期のキャッシュ・ログを、複数エージェントの並列調査によって選別し、1枚の判定台帳にする。台帳を読んだ owner が自分で削除判断を下せる状態にすることがゴール。

## 範囲

対象に含む:

- ツールキャッシュ: `~/Library`, `~/miniforge3`, `~/.cargo`, `~/.rustup`, `~/.npm`, `~/.bun`, `~/go`, `~/chrome-for-testing` ほか同種
- ホーム直下の散乱ファイル: `.claude.json.tmp.*`, `.pytest_cache`, 各種 dotfile の残骸

対象に含まない (今回は触らない):

- エージェント基盤: `~/.claude`, `~/harness`, `~/agentic-engineering`
- 作業ディレクトリ群: `~/Projects`, `~/research`, `~/mineru-test`, `~/preprocessed`, `~/Downloads`

範囲外を扱わない理由は容量が小さいからではなく、判定に別種の文脈 (どの harness が正典か、どの実験がまだ再現要求を持つか) が要るため。別セッションで別の spec を立てる。

## 成果物

判定台帳 1枚のみ。削除・移動・アーカイブは一切実行しない。

- 出力先: `~/research/cleanup/2026-07-23-home-cache-ledger.md`
- git 管理下には置かない。マシン固有の絶対パスが全行に並ぶため。
- 形式: markdown の表 + 枝ごとの節。行は `size_mb` 降順。

## エージェント構成

8体の調査エージェント + 1体の検証エージェント。すべて読み取り専用。model は opus または sonnet を明示的にピン留めする (fable は使わない)。

| id | 担当領域 |
|----|----------|
| A1 | `~/Library/Caches` |
| A2 | `~/Library/Application Support`, `~/Library/Containers` |
| A3 | `~/Library` のその他 (Developer, Logs, Group Containers, Preferences ほか) |
| A4 | Python 系: `~/miniforge3`, `~/.conda`, `~/.mamba`, `~/.ipython`, `~/.pytest_cache`, `~/.matplotlib` |
| A5 | Node/JS 系: `~/.npm`, `~/.bun`, `~/.cache`, ホーム直下の孤児 `node_modules` |
| A6 | コンパイル言語系: `~/.cargo`, `~/.rustup`, `~/go`, `~/.swiftpm`, `~/.homebrew` |
| A7 | ブラウザ/常駐エージェント系: `~/chrome-for-testing`, `~/.gemini-chrome`, `~/.ivy-app-chrome`, `~/.chrome-devtools-axi`, `~/.cmuxterm`, `~/.tabby-claude-state`, `~/.lavish-axi`, `~/.no-mistakes`, `~/.cmux`, `~/.treehouse` |
| A8 | ホーム直下の散乱ファイル (ディレクトリ以外の全ファイル) |

`~/Library` を3枝に割るのは、そこだけ 27G と桁が違い、1体では判定粒度が粗くなるため。

各エージェントの許可ツールは Read / Grep / Glob / Bash。Bash は `du`, `stat`, `ls`, `find`, `mdls`, および参照元照会 (`grep`, `ps`, `which`) に限定する。削除・移動・書き込みを行うコマンドは禁止と明記する。

## 行スキーマ

判定の粒度はディレクトリ単位。A8 のみファイル単位。

- `path`: 絶対パス
- `size_mb`: `du -sm` の実測値。推定禁止。測定不能なら `null` と理由を `note` に書く
- `last_access`: 配下で最も新しい mtime の日付。ディレクトリ自身の mtime は使わない (中身を触らなくても更新されるため)
- `last_access_witness`: その mtime を持つファイルのパス
- `regen_cost_min`: 分単位の整数見積もり。根拠が書けなければ `null`
- `regen_cost_basis`: 見積もりの根拠1行。書けなければ `"unknown"`
- `referenced_by`: 参照ありなら参照元のパスと行番号、なしなら「どこを探して無かったか」
- `verdict`: `keep` / `stale` / `regenerable` の3値
- `note`: 1行。移行期の残骸と判断した根拠があればここ

`delete` という verdict は作らない。削除判断は owner のものであり、台帳は事実の側に留める。

verdict の定義:

- `keep`: 参照元が生きている、または再生成コストが容量に見合わない
- `stale`: 参照元が死んでいる。移行期の残骸はここに落ちる
- `regenerable`: 参照は生きているが公式手順で作り直せる。容量が要る時に切る枝

## 実行フロー

1. A1 から A8 を並列に起動する。エージェント間に依存はなく、共有状態も持たない。
2. 全体の完了を待ち、8本の結果を1枚の台帳へ結合する。`size_mb` 降順で並べる。
3. 検証エージェントを1体立て、上位20行の `size_mb` を独立に再測定させる。元の測定値は渡さない (アンカリングを避けるため)。
4. 食い違った行は台帳に両方の値を残し、差分を明記する。数値を握り潰さない。
5. 台帳を書き出し、要約を owner に返す。

## エージェントへの指示テンプレート (model-facing, English)

Each investigation agent receives:

```
You are auditing a single branch of a personal macOS home directory for
stale caches and migration leftovers. Your assigned branch is: <PATHS>

Output a JSON array. One object per directory (or per file, if assigned
branch A8). Fields: path, size_mb, last_access, last_access_witness,
regen_cost_min, regen_cost_basis, referenced_by, verdict, note.

Rules:
- size_mb MUST come from an actual `du -sm` run. Never estimate. If the
  measurement fails (permissions, symlink loop), set size_mb to null and
  explain in note.
- last_access MUST be the newest mtime of a file BENEATH the directory,
  found via `find <dir> -type f -newermt ...` or equivalent. Do NOT use
  the directory's own mtime.
- last_access_witness is the path of the file carrying that mtime.
- regen_cost_min is an integer estimate in minutes. regen_cost_basis is
  one sentence saying how you arrived at it. If you cannot justify a
  number, set regen_cost_min to null and basis to "unknown".
- referenced_by: prove it. If something references this path, give the
  referencing file and line number. If nothing does, state which places
  you searched (shell rc files, PATH, running processes, project configs)
  and found nothing.
- verdict is exactly one of: keep, stale, regenerable. Never "delete".
- You are READ-ONLY. Do not delete, move, rename, or write any file
  outside your own report. Do not run any command that mutates state.
  Allowed commands: du, stat, ls, find, mdls, grep, ps, which.
- Do not conclude from a filename alone. A directory named "cache" may
  hold the only copy of something.
```

## エラー処理

- 権限拒否 (`~/Library/Containers` の一部は TCC で読めない): その行を落とさず、`size_mb: null` と `note: "permission denied at <path>"` で台帳に残す。見えなかったものを見えなかったと書く。
- エージェントが落ちた場合: その枝は台帳に「未調査」の節として明記する。黙って欠落させない。
- symlink: 追わない。`du -sm` は symlink を辿らない既定のまま使い、symlink 自体は1行として記録する。

## 検収基準

- 8枝すべてが台帳に節を持つ (未調査なら未調査と書かれている)
- 全行に `size_mb` の実測値または null + 理由がある
- 全行の `referenced_by` が、参照元パスか「探した場所の列挙」のどちらかで埋まっている
- 上位20行が独立再測定を通っている
- 削除・移動が1件も発生していない (実行フロー上そもそも起こらないが、報告で明言する)
