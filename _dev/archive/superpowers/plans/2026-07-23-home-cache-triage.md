# ホームのツールキャッシュ選別 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ホーム配下のツールキャッシュと散乱ファイルを8体の読み取り専用エージェントで並列調査し、1枚の判定台帳にまとめる。

**Architecture:** エコシステム別に領域を8分割し、各エージェントが同一スキーマの JSON 配列を返す。main が結合して `size_mb` 降順の markdown 台帳を焼き、最後に検証エージェントが上位20行の容量を独立再測定する。削除・移動は一切行わない。

**Tech Stack:** Claude Code Agent tool (opus / sonnet ピン留め)、macOS coreutils (`du`, `find`, `stat`)、jq、markdown。

```structure
  ┌ W0 setup ──────────────┐ open   <- current
  │ pre-snapshot           │      § Task 1
  └──┬─────────────────────┘
     v
  ┌ W1 library-heavy ──────┐ open
  │ A1 Caches / A2 AppSup  │      § Task 2, § Task 3
  └──┬─────────────────────┘
     ├──> reviewer per branch (read-only, judges the JSON)
     v
  ┌ W2 lang-runtimes ──────┐ open
  │ A3 lib-rest A4 py A5 js│      § Task 4, § Task 5, § Task 6
  └──┬─────────────────────┘
     ├──> reviewer per branch
     v
  ┌ W3 compiled-and-loose ─┐ open
  │ A6 compiled A7 br A8 f │      § Task 7, § Task 8, § Task 9
  └──┬─────────────────────┘
     ├──> reviewer per branch
     v
  ┌ M merge ───────────────┐ open
  │ 8 json -> one ledger   │      § Task 10
  └──┬─────────────────────┘
     ├──> branch MISSING -> recorded as un-audited, never dropped
     v
  ┌ V verify ──────────────┐ open
  │ re-measure top20 + diff│      § Task 11
  └──┬─────────────────────┘
     ├──> size mismatch -> both values kept in the ledger
     v
  ┌ R record ──────────────┐ open
  │ spec status + decisions│      § Task 12
  └────────────────────────┘
```

legend: W = wave（この波の中だけ agent を同時投入する）。A1-A8 は調査枝、
各枝の直後に独立レビュア agent が 1 体つく。横に出る枝は本線に戻らない終端。

## Global Constraints

これは spec `_dev/archive/superpowers/specs/2026-07-23-home-cache-triage-design.md` の実行計画。以下は全タスクに暗黙に含まれる。

- 全エージェントは読み取り専用。削除・移動・リネーム・自分の報告以外への書き込みを禁止する。許可コマンドは `du`, `stat`, `ls`, `find`, `mdls`, `grep`, `ps`, `which` のみ。
- 全エージェントの model を明示的に `sonnet` に指定する (調査は定型のため)。検証エージェントのみ `opus`。fable は使わない。
- `size_mb` は `du -sm` の実測値のみ。推定は禁止。測れなければ `null` + 理由。
- `last_access` はディレクトリ自身の mtime ではなく、配下ファイルの最新 mtime。
- `verdict` は `keep` / `stale` / `regenerable` の3値のみ。`delete` は作らない。
- 投入は3波。W1 = A1, A2 / W2 = A3, A4, A5 / W3 = A6, A7, A8。波の中だけ同時投入し、波が閉じてから次へ進む。読み取り専用で書き先が枝ごとに分離しているため波内の衝突はない。
- 各枝は返却後に、その枝専用の独立レビュア agent (`model: sonnet`, 読み取り専用) を1体通す。レビュアは計画内の jq ゲートを実行したうえで、判定の妥当性（verdict と証拠が噛み合っているか、参照調査が実際に行われているか）を見る。合否と、不合格なら差し戻す path を返す。
- 中間 JSON の置き場: `~/research/cleanup/raw/A<N>.json`
- 最終台帳: `~/research/cleanup/2026-07-23-home-cache-ledger.md`
- 台帳と raw JSON は git 管理下に置かない。マシン固有の絶対パスが並ぶため。
- spec と plan (この repo 内) には絶対ホームパスを書かない。`~` に相対化する。leak-check hook が commit を止める。

### 共通エージェントプロンプト (model-facing, English)

各タスクはこのテンプレートの `<BRANCH_ID>` と `<PATHS>` と `<GRANULARITY>` だけを差し替えて使う。

```
You are auditing one branch of a personal macOS home directory for stale
caches and migration leftovers. Your branch id is <BRANCH_ID>.
Your assigned paths are: <PATHS>

Granularity: <GRANULARITY>

Write your result to ~/research/cleanup/raw/<BRANCH_ID>.json as a JSON
array. This file is the ONLY file you may write. One object per unit:

{
  "path": "<absolute path>",
  "size_mb": <integer or null>,
  "last_access": "<YYYY-MM-DD or null>",
  "last_access_witness": "<absolute path or null>",
  "regen_cost_min": <integer or null>,
  "regen_cost_basis": "<one sentence, or \"unknown\">",
  "referenced_by": "<referencing file:line, or list of places searched>",
  "verdict": "keep" | "stale" | "regenerable",
  "note": "<one line>"
}

Rules:
- size_mb MUST come from an actual `du -sm` run. Never estimate. If the
  measurement fails (permission denied, symlink loop), set size_mb to null
  and write the reason in note, e.g. "permission denied at <path>".
- last_access MUST be the newest mtime of a file BENEATH the directory.
  Use: find <dir> -type f -print0 | xargs -0 stat -f '%m %N' | sort -rn | head -1
  Do NOT use the directory's own mtime; it updates without the contents
  being touched.
- last_access_witness is the path of the file carrying that mtime.
- regen_cost_min is an integer estimate in minutes of how long it takes to
  rebuild this if deleted. regen_cost_basis is one sentence saying how you
  arrived at it. If you cannot justify a number, set regen_cost_min to null
  and basis to "unknown".
- referenced_by: prove it. If something references this path, give the
  referencing file and its line number. If nothing does, list which places
  you actually searched: shell rc files (~/.zshrc, ~/.zprofile, ~/.profile),
  $PATH, running processes (`ps aux`), and config files under ~/.config.
- verdict definitions:
    keep        = something live references it, OR regen cost outweighs size
    stale       = nothing references it; migration leftovers land here
    regenerable = referenced but reproducible by an official documented step
  Never emit "delete".
- Do NOT follow symlinks. Record a symlink as its own single row.
- Do not conclude from a filename alone. A directory named "cache" may hold
  the only copy of something. Open it and look.
- You are READ-ONLY. Do not delete, move, rename, or write anything except
  your own report file. Allowed commands: du, stat, ls, find, mdls, grep,
  ps, which.

Your final message must be the count of rows you wrote and the sum of
size_mb, nothing else.
```

---

### Task 1: 出力先の用意と実行前スナップショット

**Files:**
- Create: `~/research/cleanup/raw/` (ディレクトリ)
- Create: `~/research/cleanup/pre-snapshot.txt`

**Interfaces:**
- Consumes: なし
- Produces: `~/research/cleanup/pre-snapshot.txt` (Task 11 の無改変検証が比較対象に使う)

- [ ] **Step 1: 出力ディレクトリを作る**

```bash
mkdir -p ~/research/cleanup/raw
```

- [ ] **Step 2: 実行前スナップショットを取る**

削除が1件も起きていないことを最後に機械的に示すため、対象領域の一覧と容量を先に記録する。

```bash
du -sm ~/Library ~/miniforge3 ~/.conda ~/.mamba ~/.ipython ~/.pytest_cache \
       ~/.matplotlib ~/.npm ~/.bun ~/.cache ~/.cargo ~/.rustup ~/go \
       ~/.swiftpm ~/.homebrew ~/chrome-for-testing ~/.gemini-chrome \
       ~/.ivy-app-chrome ~/.chrome-devtools-axi ~/.cmuxterm \
       ~/.tabby-claude-state ~/.lavish-axi ~/.no-mistakes ~/.cmux ~/.treehouse \
       2>&1 | sort -k2 > ~/research/cleanup/pre-snapshot.txt
wc -l ~/research/cleanup/pre-snapshot.txt
```

Expected: 25行前後。読めないパスは `du: ...: Permission denied` として同ファイルに残る（それも記録の一部）。

- [ ] **Step 3: スナップショットが空でないことを確認**

```bash
test -s ~/research/cleanup/pre-snapshot.txt && echo OK || echo EMPTY
```

Expected: `OK`

---

### Task 2: A1 `~/Library/Caches` の調査

**Files:**
- Create: `~/research/cleanup/raw/A1.json`

**Interfaces:**
- Consumes: Global Constraints の共通プロンプト
- Produces: `A1.json` (Task 10 の結合が読む)

- [ ] **Step 1: エージェントを投入する**

Agent tool、`subagent_type: general-purpose`、`model: sonnet`。共通プロンプトを以下で差し替える。

- `<BRANCH_ID>` = `A1`
- `<PATHS>` = `~/Library/Caches` の直下エントリすべて
- `<GRANULARITY>` = `one row per immediate child directory of ~/Library/Caches. Do not descend further unless a child exceeds 500 MB, in which case add rows for its immediate children too.`

- [ ] **Step 2: 返却物を検収する**

```bash
jq -e 'type == "array" and length > 0' ~/research/cleanup/raw/A1.json && echo SCHEMA_OK
jq -r '.[] | select(.verdict | IN("keep","stale","regenerable") | not) | .path' ~/research/cleanup/raw/A1.json
jq -r '.[] | select(.size_mb == null and (.note | test("null|denied|fail") | not)) | .path' ~/research/cleanup/raw/A1.json
```

Expected: 1行目 `SCHEMA_OK`。2行目・3行目は出力なし（不正 verdict と、理由なき null がゼロ）。

- [ ] **Step 3: 不合格なら再投入**

上の2行目・3行目に path が出た場合、その path だけを列挙して同じエージェントへ差し戻す。全体をやり直させない。

- [ ] **Step 4: 中間結果を退避（commit はしない）**

台帳系は git 管理外。`cp ~/research/cleanup/raw/A1.json ~/research/cleanup/raw/A1.json.bak` で上書き事故に備える。

---

### Task 3: A2 `~/Library/Application Support` と `~/Library/Containers` の調査

**Files:**
- Create: `~/research/cleanup/raw/A2.json`

**Interfaces:**
- Consumes: Global Constraints の共通プロンプト
- Produces: `A2.json`

- [ ] **Step 1: エージェントを投入する**

Agent tool、`subagent_type: general-purpose`、`model: sonnet`。差し替え:

- `<BRANCH_ID>` = `A2`
- `<PATHS>` = `~/Library/Application Support`, `~/Library/Containers`
- `<GRANULARITY>` = `one row per immediate child directory of each assigned path.`

プロンプト末尾に以下を追記する（この枝だけ判定を保守側に倒すため）:

```
This branch holds application STATE, not just cache. Settings, license
files, local databases, and unsynced app data live here and are often NOT
regenerable. Default to verdict "keep" unless you have positive evidence
the owning application is gone from this machine (not in /Applications,
not in ~/Applications, not in `brew list --cask`). State that evidence in
note.
```

- [ ] **Step 2: 返却物を検収する**

```bash
jq -e 'type == "array" and length > 0' ~/research/cleanup/raw/A2.json && echo SCHEMA_OK
jq -r '.[] | select(.verdict | IN("keep","stale","regenerable") | not) | .path' ~/research/cleanup/raw/A2.json
jq -r '.[] | select(.verdict == "stale" and (.note | test("/Applications|brew list") | not)) | .path' ~/research/cleanup/raw/A2.json
```

Expected: `SCHEMA_OK` のみ。3行目に path が出たら、アプリ消失の実証なしに stale 判定した行なので差し戻す。

- [ ] **Step 3: 不合格なら該当 path だけ再投入**

- [ ] **Step 4: `A2.json.bak` へ退避**

---

### Task 4: A3 `~/Library` のその他の調査

**Files:**
- Create: `~/research/cleanup/raw/A3.json`

**Interfaces:**
- Consumes: Global Constraints の共通プロンプト
- Produces: `A3.json`

- [ ] **Step 1: エージェントを投入する**

`model: sonnet`。差し替え:

- `<BRANCH_ID>` = `A3`
- `<PATHS>` = `~/Library` の直下エントリのうち `Caches`, `Application Support`, `Containers` を除く全部
- `<GRANULARITY>` = `one row per immediate child of ~/Library, excluding Caches, Application Support, and Containers. If Developer/Xcode/DerivedData exists, give it its own row.`

- [ ] **Step 2: 返却物を検収する**

```bash
jq -e 'type == "array" and length > 0' ~/research/cleanup/raw/A3.json && echo SCHEMA_OK
jq -r '.[] | select(.verdict | IN("keep","stale","regenerable") | not) | .path' ~/research/cleanup/raw/A3.json
jq -r '.[] | select(.path | test("Caches$|Application Support$|Containers$")) | .path' ~/research/cleanup/raw/A3.json
```

Expected: `SCHEMA_OK` のみ。3行目に出たら A1/A2 と担当が重複しているので差し戻す。

- [ ] **Step 3: 不合格なら該当 path だけ再投入**

- [ ] **Step 4: `A3.json.bak` へ退避**

---

### Task 5: A4 Python 系の調査

**Files:**
- Create: `~/research/cleanup/raw/A4.json`

**Interfaces:**
- Consumes: Global Constraints の共通プロンプト
- Produces: `A4.json`

- [ ] **Step 1: エージェントを投入する**

`model: sonnet`。差し替え:

- `<BRANCH_ID>` = `A4`
- `<PATHS>` = `~/miniforge3`, `~/.conda`, `~/.mamba`, `~/.ipython`, `~/.pytest_cache`, `~/.matplotlib`
- `<GRANULARITY>` = `one row per conda environment under ~/miniforge3/envs, plus one row for ~/miniforge3/pkgs, plus one row for each remaining assigned path.`

プロンプト末尾に追記:

```
For each conda environment, run `conda list -n <env> | wc -l` to get the
package count and use it in regen_cost_basis. An environment with a
committed environment.yml or requirements.txt somewhere on this machine is
regenerable; find that file and cite its path in referenced_by. An
environment with no such file is NOT regenerable, because the exact package
set cannot be recovered; mark it keep and say so.
```

- [ ] **Step 2: 返却物を検収する**

```bash
jq -e 'type == "array" and length > 0' ~/research/cleanup/raw/A4.json && echo SCHEMA_OK
jq -r '.[] | select(.verdict | IN("keep","stale","regenerable") | not) | .path' ~/research/cleanup/raw/A4.json
jq -r '.[] | select(.path | test("envs/")) | select(.regen_cost_basis | test("package|environment.yml|requirements") | not) | .path' ~/research/cleanup/raw/A4.json
```

Expected: `SCHEMA_OK` のみ。3行目に出たら、env 行なのにパッケージ数も定義ファイルも根拠に挙げていないので差し戻す。

- [ ] **Step 3: 不合格なら該当 path だけ再投入**

- [ ] **Step 4: `A4.json.bak` へ退避**

---

### Task 6: A5 Node/JS 系の調査

**Files:**
- Create: `~/research/cleanup/raw/A5.json`

**Interfaces:**
- Consumes: Global Constraints の共通プロンプト
- Produces: `A5.json`

- [ ] **Step 1: エージェントを投入する**

`model: sonnet`。差し替え:

- `<BRANCH_ID>` = `A5`
- `<PATHS>` = `~/.npm`, `~/.bun`, `~/.cache`
- `<GRANULARITY>` = `one row per immediate child directory of each assigned path. ~/.cache holds caches for many unrelated tools, so give each of its children its own row and identify which tool owns it.`

- [ ] **Step 2: 返却物を検収する**

```bash
jq -e 'type == "array" and length > 0' ~/research/cleanup/raw/A5.json && echo SCHEMA_OK
jq -r '.[] | select(.verdict | IN("keep","stale","regenerable") | not) | .path' ~/research/cleanup/raw/A5.json
jq -r '.[] | select(.path | startswith("/Users") | not) | .path' ~/research/cleanup/raw/A5.json
```

Expected: `SCHEMA_OK` のみ。3行目に出たら相対パスを書いているので差し戻す（raw JSON は絶対パスで持つ。git 管理外なので leak-check の対象外）。

- [ ] **Step 3: 不合格なら該当 path だけ再投入**

- [ ] **Step 4: `A5.json.bak` へ退避**

---

### Task 7: A6 コンパイル言語系の調査

**Files:**
- Create: `~/research/cleanup/raw/A6.json`

**Interfaces:**
- Consumes: Global Constraints の共通プロンプト
- Produces: `A6.json`

- [ ] **Step 1: エージェントを投入する**

`model: sonnet`。差し替え:

- `<BRANCH_ID>` = `A6`
- `<PATHS>` = `~/.cargo`, `~/.rustup`, `~/go`, `~/.swiftpm`, `~/.homebrew`
- `<GRANULARITY>` = `one row per immediate child directory of each assigned path. For ~/.rustup/toolchains, give each installed toolchain its own row.`

プロンプト末尾に追記:

```
For ~/.rustup/toolchains, check which toolchain is the active default with
`rustup show active-toolchain` and cite that output in referenced_by.
Non-default toolchains that no rust-toolchain.toml on this machine pins are
candidates for stale; search for such files before deciding.
```

- [ ] **Step 2: 返却物を検収する**

```bash
jq -e 'type == "array" and length > 0' ~/research/cleanup/raw/A6.json && echo SCHEMA_OK
jq -r '.[] | select(.verdict | IN("keep","stale","regenerable") | not) | .path' ~/research/cleanup/raw/A6.json
jq -r '.[] | select(.path | test("toolchains/")) | select(.referenced_by | test("active-toolchain|rust-toolchain") | not) | .path' ~/research/cleanup/raw/A6.json
```

Expected: `SCHEMA_OK` のみ。

- [ ] **Step 3: 不合格なら該当 path だけ再投入**

- [ ] **Step 4: `A6.json.bak` へ退避**

---

### Task 8: A7 ブラウザ / 常駐エージェント系の調査

**Files:**
- Create: `~/research/cleanup/raw/A7.json`

**Interfaces:**
- Consumes: Global Constraints の共通プロンプト
- Produces: `A7.json`

- [ ] **Step 1: エージェントを投入する**

`model: sonnet`。差し替え:

- `<BRANCH_ID>` = `A7`
- `<PATHS>` = `~/chrome-for-testing`, `~/.gemini-chrome`, `~/.ivy-app-chrome`, `~/.chrome-devtools-axi`, `~/.cmuxterm`, `~/.tabby-claude-state`, `~/.lavish-axi`, `~/.no-mistakes`, `~/.cmux`, `~/.treehouse`
- `<GRANULARITY>` = `one row per assigned path, plus one row per immediate child for any path exceeding 100 MB.`

プロンプト末尾に追記:

```
Several of these are browser profiles used by agent tooling. A browser
profile may hold logged-in session cookies that cannot be regenerated
without the human re-authenticating by hand. Before marking any browser
profile directory regenerable, check for a Cookies or Login Data file
beneath it; if one exists and is non-empty, verdict is keep, and say in
note that re-authentication would be required.
```

- [ ] **Step 2: 返却物を検収する**

```bash
jq -e 'type == "array" and length > 0' ~/research/cleanup/raw/A7.json && echo SCHEMA_OK
jq -r '.[] | select(.verdict | IN("keep","stale","regenerable") | not) | .path' ~/research/cleanup/raw/A7.json
jq -r '.[] | select(.path | test("chrome|Chrome")) | select(.note | test("[Cc]ookie|auth") | not) | .path' ~/research/cleanup/raw/A7.json
```

Expected: `SCHEMA_OK` のみ。3行目に出たら chrome プロファイルの cookie 確認を書いていないので差し戻す。

- [ ] **Step 3: 不合格なら該当 path だけ再投入**

- [ ] **Step 4: `A7.json.bak` へ退避**

---

### Task 9: A8 ホーム直下の散乱ファイルの調査

**Files:**
- Create: `~/research/cleanup/raw/A8.json`

**Interfaces:**
- Consumes: Global Constraints の共通プロンプト
- Produces: `A8.json`

- [ ] **Step 1: 対象一覧を先に固定する**

ファイル単位なので、エージェントに探させず main が一覧を確定して渡す。

```bash
find ~ -maxdepth 1 -type f -print0 | xargs -0 stat -f '%z %m %N' | sort -rn > ~/research/cleanup/raw/A8-inventory.txt
wc -l ~/research/cleanup/raw/A8-inventory.txt
```

Expected: 30行前後。

- [ ] **Step 2: エージェントを投入する**

`model: sonnet`。差し替え:

- `<BRANCH_ID>` = `A8`
- `<PATHS>` = `~/research/cleanup/raw/A8-inventory.txt` に列挙された全ファイル（サイズ・mtime 付きで渡す）
- `<GRANULARITY>` = `one row per file in the inventory. size_mb may be fractional here; round up to 1 for anything non-empty and under 1 MB, and note the byte size.`

プロンプト末尾に追記:

```
This branch is loose files, not directories. For each file:
- If it looks like a crash/temp artifact of a known tool (name contains
  .tmp., .bak, .backup, a pid, or a random hex suffix), identify the owning
  tool and say whether that tool reads it on startup. Grep the tool's own
  config or, if available, its source under ~/.claude/plugins or /opt/homebrew.
- Zero-byte files still get a row. A zero-byte file that a tool creates as a
  lock or marker is keep, not stale; distinguish the two and say which.
- Never judge from the filename alone. Open the file and look at its first
  lines before deciding.
```

- [ ] **Step 3: 返却物を検収する**

```bash
jq -e 'type == "array" and length > 0' ~/research/cleanup/raw/A8.json && echo SCHEMA_OK
INV=$(wc -l < ~/research/cleanup/raw/A8-inventory.txt)
ROWS=$(jq 'length' ~/research/cleanup/raw/A8.json)
echo "inventory=$INV rows=$ROWS"
```

Expected: `SCHEMA_OK` が出て、`inventory` と `rows` が一致する。一致しなければ取りこぼしなので、欠けた path を差分で出して再投入する。

```bash
comm -13 <(jq -r '.[].path' ~/research/cleanup/raw/A8.json | sort) \
         <(awk '{print $3}' ~/research/cleanup/raw/A8-inventory.txt | sort)
```

Expected: 出力なし。出たものが未調査の取りこぼし。

- [ ] **Step 4: 不合格なら欠落 path だけ再投入**

- [ ] **Step 5: `A8.json.bak` へ退避**

---

### Task 10: 8本の結合と台帳の生成

**Files:**
- Create: `~/research/cleanup/2026-07-23-home-cache-ledger.md`
- Create: `~/research/cleanup/raw/merged.json`

**Interfaces:**
- Consumes: `A1.json` から `A8.json`
- Produces: `merged.json` (Task 11 の検証エージェントが上位20行を取る)、台帳 markdown

- [ ] **Step 1: 8本そろっているか確認する**

```bash
for n in 1 2 3 4 5 6 7 8; do
  f=~/research/cleanup/raw/A$n.json
  if [ -s "$f" ]; then echo "A$n OK $(jq 'length' $f) rows"; else echo "A$n MISSING"; fi
done
```

Expected: 8行すべて `OK`。`MISSING` があればその枝は Task 11 の台帳で「未調査」の節として明記する。黙って落とさない。

- [ ] **Step 2: 結合して降順に並べる**

```bash
jq -s 'add | sort_by(.size_mb // -1) | reverse' \
  ~/research/cleanup/raw/A[1-8].json > ~/research/cleanup/raw/merged.json
jq 'length' ~/research/cleanup/raw/merged.json
jq '[.[].size_mb // 0] | add' ~/research/cleanup/raw/merged.json
```

Expected: 総行数と合計 MB が出る。合計は Task 1 の `pre-snapshot.txt` の総和と桁が合うはず。合わなければ枝の取りこぼしを疑う。

- [ ] **Step 3: 台帳 markdown を生成する**

```bash
{
  echo "# ホームのツールキャッシュ判定台帳"
  echo
  echo "date: 2026-07-23"
  echo "spec: agent-harness _dev/archive/superpowers/specs/2026-07-23-home-cache-triage-design.md"
  echo
  echo "削除・移動は1件も実行していない。verdict は事実の分類であり、削除指示ではない。"
  echo
  echo "- keep = 参照元が生きている、または再生成コストが容量に見合わない"
  echo "- stale = 参照元が死んでいる。移行期の残骸はここ"
  echo "- regenerable = 参照は生きているが公式手順で作り直せる"
  echo
  echo "## 集計"
  echo
  jq -r 'group_by(.verdict) | map("- \(.[0].verdict): \(length) 行, \([.[].size_mb // 0] | add) MB") | .[]' \
    ~/research/cleanup/raw/merged.json
  echo
  echo "## 全行 (size_mb 降順)"
  echo
  echo "| path | size_mb | last_access | regen_min | verdict | referenced_by | note |"
  echo "|---|---|---|---|---|---|---|"
  jq -r '.[] | "| \(.path) | \(.size_mb // "null") | \(.last_access // "-") | \(.regen_cost_min // "?") | \(.verdict) | \(.referenced_by | gsub("\\|"; "/") | .[0:80]) | \(.note | gsub("\\|"; "/") | .[0:80]) |"' \
    ~/research/cleanup/raw/merged.json
} > ~/research/cleanup/2026-07-23-home-cache-ledger.md
wc -l ~/research/cleanup/2026-07-23-home-cache-ledger.md
```

Expected: `merged.json` の行数 + 20行前後。

- [ ] **Step 4: 台帳が読める形か目視確認する**

```bash
head -40 ~/research/cleanup/2026-07-23-home-cache-ledger.md
```

Expected: 集計節に3つの verdict が並び、表のヘッダが崩れていない。

---

### Task 11: 上位20行の独立再測定と無改変の実証

**Files:**
- Modify: `~/research/cleanup/2026-07-23-home-cache-ledger.md` (検証節を追記)
- Create: `~/research/cleanup/raw/verify.json`
- Create: `~/research/cleanup/post-snapshot.txt`

**Interfaces:**
- Consumes: `merged.json`, `pre-snapshot.txt`
- Produces: 検証済みの台帳

- [ ] **Step 1: 上位20行のパスだけを取り出す**

元の測定値は渡さない。アンカリングを避けるため。

```bash
jq -r '.[0:20] | .[].path' ~/research/cleanup/raw/merged.json > ~/research/cleanup/raw/verify-targets.txt
cat ~/research/cleanup/raw/verify-targets.txt
```

Expected: 20パス。

- [ ] **Step 2: 検証エージェントを投入する**

Agent tool、`subagent_type: general-purpose`、`model: opus`。プロンプト:

```
Independently measure the on-disk size of each path listed in
~/research/cleanup/raw/verify-targets.txt.

For each path, run `du -sm <path>` yourself and record the integer result.
If the measurement fails, record null and the reason.

Write ~/research/cleanup/raw/verify.json as a JSON array of
{"path": "...", "size_mb": <int or null>, "note": "..."}.

You have NOT been told what anyone else measured, and you must not look for
prior measurements in ~/research/cleanup/raw/merged.json or any ledger file.
Measure from scratch.

You are READ-ONLY apart from writing verify.json. Allowed commands: du, stat,
ls, find.

Your final message is the row count and the summed size_mb, nothing else.
```

- [ ] **Step 3: 食い違いを機械的に出す**

```bash
jq -n --slurpfile m ~/research/cleanup/raw/merged.json \
      --slurpfile v ~/research/cleanup/raw/verify.json '
  ($m[0] | INDEX(.path)) as $mi
  | $v[0] | map(. as $row
      | ($mi[$row.path].size_mb) as $orig
      | select($orig != $row.size_mb)
      | {path: $row.path, reported: $orig, verified: $row.size_mb})
' > ~/research/cleanup/raw/discrepancies.json
jq 'length' ~/research/cleanup/raw/discrepancies.json
```

Expected: 差分の件数。0 なら一致。0 でなくても失敗ではない（`du` はタイミングで揺れる）が、必ず台帳に残す。

- [ ] **Step 4: 検証節を台帳へ追記する**

```bash
{
  echo
  echo "## 容量の独立再検証 (上位20行)"
  echo
  echo "別エージェントが元の測定値を知らされずに再測定した結果。"
  echo
  N=$(jq 'length' ~/research/cleanup/raw/discrepancies.json)
  if [ "$N" -eq 0 ]; then
    echo "食い違いなし。20行すべて一致。"
  else
    echo "食い違い $N 件:"
    echo
    echo "| path | 台帳の値 | 再測定値 |"
    echo "|---|---|---|"
    jq -r '.[] | "| \(.path) | \(.reported // "null") | \(.verified // "null") |"' \
      ~/research/cleanup/raw/discrepancies.json
  fi
} >> ~/research/cleanup/2026-07-23-home-cache-ledger.md
```

- [ ] **Step 5: 無改変を実証する**

```bash
du -sm ~/Library ~/miniforge3 ~/.conda ~/.mamba ~/.ipython ~/.pytest_cache \
       ~/.matplotlib ~/.npm ~/.bun ~/.cache ~/.cargo ~/.rustup ~/go \
       ~/.swiftpm ~/.homebrew ~/chrome-for-testing ~/.gemini-chrome \
       ~/.ivy-app-chrome ~/.chrome-devtools-axi ~/.cmuxterm \
       ~/.tabby-claude-state ~/.lavish-axi ~/.no-mistakes ~/.cmux ~/.treehouse \
       2>&1 | sort -k2 > ~/research/cleanup/post-snapshot.txt
diff ~/research/cleanup/pre-snapshot.txt ~/research/cleanup/post-snapshot.txt && echo "NO_DELETION_CONFIRMED"
```

Expected: `NO_DELETION_CONFIRMED`。差分が出た場合、それは調査中の通常の書き込み（ブラウザキャッシュ等が動いている）か、あってはならない削除かを1件ずつ判定して台帳に書く。減っている行があれば必ず報告する。

- [ ] **Step 6: 未調査の枝があれば明記する**

Task 10 Step 1 で `MISSING` だった枝があれば台帳末尾に追記する。

```bash
cat >> ~/research/cleanup/2026-07-23-home-cache-ledger.md <<'EOF'

## 未調査の枝

（該当なしなら「なし」と書く。あればここに枝 id と理由を1行ずつ）
EOF
```

- [ ] **Step 7: 検収基準を全部通す**

```bash
echo "--- 全行に size_mb か理由付き null があるか"
jq -r '.[] | select(.size_mb == null and (.note | test("null|denied|fail|unknown") | not)) | .path' ~/research/cleanup/raw/merged.json
echo "--- 全行に referenced_by が埋まっているか"
jq -r '.[] | select((.referenced_by // "") | length < 5) | .path' ~/research/cleanup/raw/merged.json
echo "--- delete verdict が混入していないか"
jq -r '.[] | select(.verdict == "delete") | .path' ~/research/cleanup/raw/merged.json
```

Expected: 3つとも出力なし。出たものは該当エージェントへ差し戻す。

---

### Task 12: plan の完了記録

**Files:**
- Modify: `_dev/archive/superpowers/specs/2026-07-23-home-cache-triage-design.md` (status 行)
- Create: `_dev/archive/decisions/2026-07-23-home-cache-triage.md`

**Interfaces:**
- Consumes: 完成した台帳
- Produces: 追跡可能な記録

- [ ] **Step 1: spec の status を更新する**

`status: approved (design), not yet executed` を `status: executed 2026-07-23` に書き換える。

- [ ] **Step 2: decisions へ追記する**

`_dev/archive/decisions/2026-07-23-home-cache-triage.md` を新規に作る（既存は `_dev/archive/decisions/2026-07-23-global-git-hook-dispatcher.md` などの `YYYY-MM-DD-<topic>.md` 形式。append-only の ADR 台帳なので過去エントリは書き換えない）。英語で書く（model-facing なガバナンス台帳のため）。書く内容:

- なぜ削除を実行せず台帳だけにしたか
- 8分割の切り方をエコシステム別にした理由（判定に必要なツール知識が枝内に閉じるため）
- 検証エージェントを立てた理由（数値を根拠にする時は独立再測定を要求する運用ルール）
- 台帳の置き場所が git 管理外である理由

台帳のパスは書くが、中身は転記しない（git 管理外に置いた意味がなくなるため）。

- [ ] **Step 3: commit する**

```bash
cd ~/harness/agent-harness
git add _dev/archive/superpowers/specs/2026-07-23-home-cache-triage-design.md decisions/
git commit -m "docs: record execution of home cache triage"
```

Expected: leak-check hook が `GATE: pass` を出して commit が通る。絶対ホームパスを書いていれば止まるので、その場合は `~` に相対化して再 commit する。
