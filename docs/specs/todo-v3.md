# SPEC v3 — Spec-Driven Execution
**TODO は仕様への参照。仕様が実装の唯一の作業指示となる。**

- Version: 3.0
- Date: 2026-10-16
- Authority: Owner decision
- Status: Authoritative
- Target: Personal coding-agent harness（Claude Code / Codex / herdr）
- Replaces: TODO v2 の作業定義方式、および必須 Design → Implementation フロー
- Preserves: Decision Ledger、Farm Lane、Owner-only Landing、SPEC v0.2 の Reconciliation

## Scope

本仕様は、harness の作業単位を TODO row から Markdown Spec に変更する。

実装する変更は以下のとおり。

1. Spec を唯一の実装指示とする。
2. TODO row を Spec への参照と最小限の実行状態に縮小する。
3. Design 段階と、その成果物を要求する制約を完全に削除する。
4. Decision Ledger を仕様の採用と意思決定の履歴に限定する。
5. SPEC v0.2 の統合時 Reconciliation を維持する。
6. Human Input Queue を Owner 権限が必要な操作に限定する。
7. 既存 TODO v2 を機械的に移行する。
8. Agent が Owner への質問を作成する代わりに実装を進めることを標準動作にする。

成功条件は、**Owner が Spec を採用した後、追加の Design、Phase 分割、質問票、仕様の再記述を経ずにコードの変更が始まること**である。

## Owned paths

本仕様自体の実装で変更可能な範囲は以下とする。

- `docs/TODO.jsonl`
- `docs/specs/**`
- `docs/archive/TODO.v2.jsonl`
- `docs/decisions/units/**`
- `scripts/todo_v3.py`
- `scripts/**`
- `skills/**/scripts/**`

For new admissions, `scripts/todo_v3.py admit` derives ownership from Scope and
tracked referrers before a lane opens. Owned paths do not limit edits; only the
contract's forbidden paths refuse a change, and conflicts are accepted at the PR
(d-ah-20261019-012614, d-ah-20261029-131753).

New Spec admission also requires `--investigation NAME`, naming a completed
owner-started `/investigate` run at `_dev/explore/NAME/status.json`. Missing,
dry-run, running and failed investigations are refused before writes or commits.
A new Spec admitted with `--hold` needs no investigation (owner, 2026-10-29:
「investigate打っていないtodoのケースも残せるようにしたいな」); a named one is still checked.
Readmission of an existing Spec is unchanged. The investigate skill fixes the
order: investigate, wait for completion, read the report, then write the Spec.

An owner's idea with no Spec yet is an `idea` row (section 3.7), recorded by
`todo_v3.py idea` from the owner's typed words, never by a hand-written Spec.
A session does not write `docs/specs/*.md` in the main checkout: the
`spec-guard` PreToolUse hook (`harness/hooks/spec_guard.py`) refuses it, and
only `investigate.py` and `todo_v3.py admit` write a Spec there (owner, 2026-11-07: 「todoってstatusがまだ構想段階ならspecなしでも受け入れるんじゃないの？違うのかいな？違うんだったらmainがそれを受け入れるように修正するべき、statusを追加するべきだと思う。そしてspecをmainが書くことを禁止するスクリプトを用意するべきだ。」, and on being offered an /investigate route instead, 「いやこれはあなたがやるべきだ.」).

`_dev/plan/**` 内の既存ファイルは変更対象としない。

## Acceptance

`python3 scripts/todo_v3.py validate`

このコマンドは v3 の構造的不変条件を検証する。実行フローの意味的な正しさは後述の完了条件でも確認する。

## Non-goals

- 新しい Design、Implementation Plan、Phase Plan の導入。
- TODO のための別の作業管理階層の追加。
- 既存 Decision Ledger 約500件の全面的な再構成。
- 既存 `_dev/plan/` ファイル112件の書き直し。
- Spec を新しいフォーマットへ全面的に整形すること。
- 仕様の完全性を証明する複雑な Validator の開発。
- すべての判断を Owner に確認すること。
- 全リポジトリのコードや履歴を外部の ChatGPT に送信すること。
- 本変更に伴う大規模なテストスイートの追加。

## Agent discretion

Owner が留保した権限を除き、実装上の判断は Agent と Controller に委譲する。

Spec に書かれていない実装詳細は、Agent が合理的な選択を行う。

Across this harness, an agent adds no behaviour that the Spec or an existing
contract does not lead to. This includes unrequested exception handling,
retries, fallbacks, automatic recovery and input limits. A failure is not hidden.
This rule applies whether or not a Spec contains Non-goals or Agent discretion
(d-ah-20261018-042132).

原則として以下を優先する。

1. Spec の明示的な要求。
2. 既存の Owner 決定。
3. 既存システムとの互換性。
4. 最小の変更範囲。
5. 単純で可逆的な実装。

判断が必要になった場合、Agent は次の順序で行動する。

1. 採用する方針を決める。
2. 実装する。
3. 選択理由と必要な注意点を報告する。

**質問の作成、回答待ち、Design の追加を通常の選択肢としない。**

Owner に判断を戻すのは、Landing、不可逆操作、過去に修正した不具合の再発の3種類のみとする。

---

### 1. 基本原則

#### 1.1 作業の単位

新しい作業単位は Spec である。

```text
Owner
  │
  ▼
Spec
  │
  ▼
TODO row
  │
  ▼
Farm Lane
  │
  ▼
Implementation
  │
  ▼
Acceptance
  │
  ▼
Owner Landing
  │
  ▼
Reconciliation
```

従来の次の経路は廃止する。

```text
TODO
  → Design
  → Design Review
  → Phase 分割
  → Phase Design
  → 質問
  → Owner 回答
  → Implementation
```

新しい経路では、Spec を読んだ Agent は直接実装に着手する。

Design の作成やレビューは実装開始条件ではない。

#### 1.2 権限

| 対象 | 決定者 |
|---|---|
| 新しい目的・要求の採用 | Owner |
| Spec の新規採用 | Owner |
| Spec 内の未指定事項 | Agent |
| 実装方法・ライブラリ・内部構造 | Agent |
| Acceptance の調整と Owned paths の機械的再導出 | Controller |
| Lane の割り当て | Controller |
| 実装上の依存関係の更新 | Controller |
| 統合時 Reconciliation | Controller |
| Landing | Owner |
| 不可逆操作 | Owner |
| 修正済み不具合の再発に対する方針 | Owner |

Remaining work is no longer derived into a Spec by the Controller: REMAINDER and CONSOLIDATE were removed by d-ah-20261112-144903.

---

### 2. Spec の定義

#### 2.1 保存場所

Spec は次のディレクトリに保存する。

`docs/specs/`

**1 Spec = 1 Markdown ファイル。**

ファイル名には内容を表す slug を使用する。

例：

- `docs/specs/todo-reconciliation-v02.md`
- `docs/specs/todo-v3.md`
- `docs/specs/ocr-duplicate-detection.md`

Spec ID を管理する別の台帳は作らない。

ファイルパスが Spec の識別子となる。

Spec の正本は Git にコミットされた Markdown ファイルとする。

#### 2.2 ChatGPT の回答

ChatGPT が作成した Markdown Spec は、そのまま Spec として採用できる。

別の Agent に書き直させない。

翻訳、要約、Design 化、Phase 分割も要求しない。

When the execution headings are present, admission preserves the reply except
for replacing Owned paths with the mechanically derived list. A reply with
nonempty Scope and Acceptance but no Owned paths heading is likewise kept in
place; admission inserts only the derived Owned paths section before Acceptance.

不足する実行項目がある場合は、同じ Markdown ファイルに最小限の実行ヘッダーを追加する。

元の回答は `## Source text` 以下にそのまま配置し、内容を改変しない。

実行ヘッダーと元の本文が矛盾する場合は、Owner が採用した元の要求を優先する。

ただし、新しい Owner 決定が古い手順を明示的に廃止している場合は、新しい決定を優先する。

**Spec を別の仕様書へ変換する処理は禁止する。**

#### 2.3 最低限必要な項目

An executable Spec requires these three nonempty headings. The existing
`scripts/todo_v3.py validate` checks them.

| Heading | Required content |
|---|---|
| `## Scope` | Behaviour to add, change or remove, concrete enough to check |
| `## Owned paths` | Mechanically derived files that may change; with `--spec`, each glob must match a tracked file unless Scope names it as a file to create |
| `## Acceptance` | One command that checks completion |

The optional hand-off section `## Next step of` contains exactly one existing
TODO row id in backticks. `scripts/todo_v3.py validate` checks its syntax,
that the row exists, and that it is not the Spec's own row (section 3.8).

The optional `## Replaces` section starts with exactly one existing row id in
backticks on its first nonblank line, followed by the owner's nonempty,
verbatim words saying this row replaces it. `scripts/todo_v3.py validate`
refuses malformed ids, missing words, unknown rows and self-replacement.
A target that later becomes terminal remains valid. `admit` additionally
refuses a done or dropped target, or one with an open lane or carried by one.

`## Non-goals` is optional, for exclusions that need stating. New Specs omit
`## Agent discretion`; existing Specs containing either section remain valid,
and validation requires neither. Specs state the behaviour of the finished
work. Steps and their order belong to the agent unless the order itself is a
contract. Do not add Phase, Forbidden changes, Verification or Authority sections.
See `docs/specs/spec-writing.md` for writing and requesting a Spec.

`python3 scripts/todo_v3.py owned --spec PATH` prints the sorted repository
files named in Scope, plus their direct tracked referrers. References include
paths (also spelled through a checkout, as in
`~/harness/agent-harness/scripts/check.py`, or relative to the directory a
`$(...)` expression or a variable the file assigns from one resolves to, as
`"$ROOT/scripts/check.py"` or `"$(dirname "$0")/check.py"`), bare filenames
shared by no other file or naming a sibling in the referrer's own directory,
and imports in Python files, extensionless ones with a Python shebang included.
Derivation excludes
`docs/decisions/**`, `contracts/**`, `_dev/plan/**`, archive directories,
`docs/TODO.jsonl` and `docs/TODO.done.jsonl`. Missing files are allowed only when Scope explicitly
names them for creation, for example `Create scripts/new_guard.py` or
`This lane creates scripts/new_guard.py`. Such a
path with a directory has an alphabetic extension or sits in an existing
directory; a root-level name has an extension a tracked file already uses or
is conventional, as `Makefile`, `LICENSE` or `.gitignore` are.
A root path in Scope, such as `README.md`, names the root file even when
other files share its filename. `admit` writes this derived list in place of
the section's path bullets (annotated ones included), keeping its other prose, even if the
reply already has Owned paths; it takes no caller-supplied `--owned-path`. Rerunning `admit`
on an admitted Spec rewrites its Owned paths without adding a row or decision, and
needs no `--owner-words`. Headerless replies become Scope
without paraphrasing (their level-two headings demoted one level), with the
original also preserved under Source text.
The implementation is `scripts/todo_v3.py`; no main-session ownership choice
is required (d-ah-20261019-012614).

詳細仕様、データ構造、アルゴリズム、UI、エラー処理、移行方法などは必要に応じて本文に記述する。

長い Spec でも問題ない。

**長い Spec を短い Design ファイルに変換してはならない。**

#### 2.4 Acceptance

Acceptance は1つの実行コマンドとする。

複数のテストや確認が必要な場合は、1つのスクリプトにまとめてもよい。

ただし、Acceptance のために巨大なテスト基盤を作らない。

原則として、変更箇所に直接関係する検証を選択する。

既存の10分の実行上限を超える Acceptance は、そのまま実行条件として固定しない。

Controller は、要求を実質的に検証できる、より小さいコマンドへ変更できる。

変更時には理由と省略した検証範囲を Execution notes に記録する。

Acceptance を短縮することと、検証を実質的に無効化することは区別する。

`true` や単なる成功メッセージの出力を Acceptance として扱わない。

#### 2.5 Spec が不完全な場合

Spec が全実装詳細を定義している必要はない。

未指定事項に対する Agent の動作は次のとおり。

- 技術選択が未指定：Agent が選ぶ。
- ファイル構造が未指定：既存コードを調査して決める。
- Error handling is unspecified: follow behaviour required by the Spec or an existing contract; add no unrequested handling and do not hide failure.
- 複数の実装案が成立：推奨案を1つ選ぶ。
- An owned path is missing: report the gap to the Controller. The hand-off is corrected before a new lane opens; the current lane is not extended.
- Acceptance が重すぎる：Controller が実質的に同等の軽量な確認方法を選ぶ。
- An external resource is unavailable: report the failure; use an alternative only when the Spec or an existing contract leads to it. If execution cannot proceed, report the concrete reason as `blocked`.

いずれも Design ファイルや Owner 質問を作成する理由にはならない。

ただし、不可逆操作は実行せず Owner に判断を戻す。

Git で通常復元できるコード変更やファイル削除は、それだけでは不可逆操作に該当しない。

本番データの破壊、復元不能な外部変更、金銭的な確定行為などは不可逆操作として扱う。

#### 2.6 Spec の変更

Owner が採用した目的・要求は Agent が勝手に変更できない。

変更の扱いを以下に分ける。

**実装上の変更**

The Controller may adjust Acceptance and rerun mechanical ownership derivation
(`scripts/todo_v3.py admit`) before opening a lane. Owned paths are not selected by hand or added to an
open lane; a readmission that rewrites a Spec an open lane holds closes that lane
instead (section 5.4).

変更理由を Execution notes に記録する。

**進捗情報**

Agent は `## Execution notes` を追加・更新できる。

**要求そのものの変更**

`Scope`、`Non-goals`、Owner が採用した本文の意味を変更する場合は、新しい Owner 決定を必要とする。

When an Owner decision changes, update the current Spec to reflect it so agents
do not have to reconcile old and new decisions (d-ah-20261018-042132).

#### 2.7 Execution notes

Agent は必要に応じて Spec 内に次の見出しを追加する。

`## Execution notes`

ここには簡潔に以下を記録する。

- 実装した内容。
- 重要な技術判断と理由。
- Acceptance の実行結果。
- 残作業。
- 関連する commit または Lane。

Execution notes は新たな要求を定義しない。

作業過程の全文や Agent 間の議論を保存する必要はない。

---

### 3. TODO v3

#### 3.1 保存場所

既存のファイルを継続使用する。

`docs/TODO.jsonl`

JSONL 形式は変更しない。

ただし、row の役割を変更する。

**TODO は作業内容を記述しない。Spec を指すだけにする。**

#### 3.2 Row fields

| Field | 用途 |
|---|---|
| `id` | 既存形式 `t-ah-YYYYMMDD-HHMMSS` の一意な行ID |
| `spec` | 実行する Markdown Spec のリポジトリ相対パス。`idea` row (and an idea row dropped as one) holds `null` |
| `status` | `open` / `waiting_owner` / `blocked` / `done` / `dropped` / `idea` |
| `p` | 優先度。1が最高、3が最低 |
| `depends_on` | 実装上、本当に完了を待つ必要がある row ID の配列 |
| `reason` | 停止・破棄などの理由。不要な場合は空文字 |
| `session` | Optional nonempty string: the admitting `CLAUDE_CODE_SESSION_ID` |
| `hold` | Optional boolean: `true` withholds the row from `ready_rows` |
| `owner_words` | Optional nonempty string: the owner's verbatim words an `idea` row was recorded from; kept on adoption and drop |
| `owner_date` | Optional `YYYY-MM-DD`: the local date of the human message holding `owner_words` |
| `merged_from` | Optional nonempty list of existing row ids, not the row itself: the idea rows `todo_v3.py merge` gathered into this row, in the order given |
| `failures` | Optional nonempty list of ids of the repository's failure records (`scripts/check_failure_records.py`'s form): those `todo_v3.py merge --failure` gathered into this row, in the order given, then those of the merged rows, a repeated id once. Absent when that list is empty |

On a row with `merged_from`, `owner_words` is the merged pieces ordered by
date and separated by one blank line, each the owner's verbatim words behind
its `YYYY-MM-DD: ` date prefix (a piece from a row that itself has
`merged_from` is that row's `owner_words` unchanged), and `owner_date` is the
oldest piece's date.

The first six fields are required; `session`, `hold`, `owner_words` and
`owner_date` are optional, as are `merged_from` and `failures`. An `idea` row requires `owner_words` and
`owner_date`, has `spec: null` and takes no `hold`.
`admit` records `session` when `CLAUDE_CODE_SESSION_ID` is set. Rows without
`session` retain their existing dispatch behaviour. A controller pass starts
an assigned row only when its `session` matches the caller's environment.

新しい通常 row の初期値は次のとおり。

- `status`: `open`
- `p`: 2
- `depends_on`: empty unless supplied by `admit --after ROW`
- `reason`: 空

#### 3.3 v2 から削除する項目

| v2 Field | v3 での扱い |
|---|---|
| `body` | Spec 本文へ移動 |
| `quote` | 削除。逐語一致検証も廃止 |
| `decision` | Row から削除。権限の根拠は Ledger と Git 履歴で保持 |
| `origin` | 削除。採用時の provenance に移動 |
| `owned_paths` | Spec に移動 |
| `acceptance` | Spec に移動 |
| `checked` | 削除 |
| `kept` | 削除 |

`reason` は継続するが、要求や Design を書く場所として使わない。

#### 3.4 期限切れ

7日間の `checked` / `kept` 更新制度を廃止する。

Spec と TODO row は自動失効しない。

Agent は期限更新のために作業を中断しない。

不要になった row は Controller が `dropped` とし、理由を残す。

`python3 scripts/todo_v3.py drop --row ROW --owner-words WORDS` drops one
unfinished row, an `idea` row included, and records WORDS verbatim in its reason. It accepts `--root PATH`,
uses the same validated, receipted queue writer as `admit`, and commits the queue
change. It refuses empty or whitespace-only WORDS and rows already `done` or
`dropped`; it changes only the selected row's status and reason.

新たな優先順位を決めるための定期的な再確認処理は設けない。

#### 3.5 優先順位

`p` は実行順のヒントであり、実行の許可条件ではない。

Controller は次の順序で Lane を選択する。

1. 実行可能な `open` row。
2. 必要な依存が完了しているもの。
3. 他 Lane と所有パスが競合していないもの。
4. `p` が高いもの。
5. 同順位なら古い row。

パス競合がある row は実行候補として残し、別の実行可能な row を進める。

パス競合だけを理由に `waiting_owner` にしない。

`scripts/todo_v3.py ready_rows` withholds a row named in `## Replaces`
while the current replacing row is open, waiting_owner or blocked. A controller
plan neither starts nor escalates it. A CONTINUE landing leaves this in place.
A row named in `## Replaces` whose replacement is not done is also never
carried as another row's next step, so no lane implements it meanwhile;
`admit` still counts a lane owning its Spec as carrying it.
Section 3.8 defines completion and the case with no survivor.

#### 3.6 依存関係

`python3 scripts/todo_v3.py admit --spec SPEC --owner-words WORDS --why REASON --hold`
admits a new row with `hold: true` and does not trigger the controller.
`ready_rows` excludes held rows. Use
`python3 scripts/todo_v3.py release --row ROW` to remove the hold through the
validated, receipted queue writer, commit the change and trigger the controller.
Both commands accept `--root PATH`. `--hold` applies only to new admissions;
`release` refuses terminal rows and preserves all other row fields.

`python3 scripts/todo_v3.py admit --spec SPEC --owner-words WORDS --why REASON --after ROW`
sets a new row's `depends_on`. Repeat `--after ROW` to name multiple
prerequisites; repeated IDs are stored once. For an already admitted row, use
`python3 scripts/todo_v3.py after --row ROW --on OTHER` to add a prerequisite.
Both commands accept `--root PATH`. The `after` command uses the same validated,
receipted queue writer as `admit` and commits the queue change. Unknown rows,
self dependencies and dependency cycles are refused before publication.
`after` refuses terminal rows and rows with an open lane. A dependency is
satisfied only when its row is `done`; `ready_rows` withholds rows with any
unfinished dependency. These commands do not remove dependencies.

`depends_on` records an implementation dependency, an order the owner chose
even when the later row needs nothing the earlier row builds, or a next-step
link (section 3.8). An implementation dependency may require an API, data
structure or other result another row builds. Do not use it for Design or
Review completion, answers to questions, deadline updates, phases of one Spec,
or file conflicts alone. A prerequisite is satisfied only when it is `done`.

When reconciliation drops a replaced row after its replacement is done,
`scripts/todo_v3.py reconcile` moves every other unfinished row's dependency
from the replaced row to the done row, deduplicated. Direct next steps lose
`## Next step of` and become ordinary rows; their Execution notes name the
old parent and the done dependency. These queue and Spec changes publish
and roll back together.

For other `dropped` dependencies, the Controller does not re-evaluate or remove the
dependency by itself: it has the judge decide what happens to the waiting row,
including a next step of the dropped row; the judge and its cancel or update
answers are defined and built by admit-no-start.
Until that judge exists, a waiting row whose dependency is `dropped` keeps waiting, as it does today.

#### 3.7 Status

**open**

未完了であり、実行対象となる状態。

Farm Lane で実行中かどうかは既存の Lane 管理で判定する。

同じ row を重複 dispatch しない。

**waiting_owner**

次の3種類だけに使用する。

- Landing の承認待ち。
- 不可逆操作の承認待ち。
- 修正済み不具合の再発に関する判断待ち。

**blocked**

Required resources or execution conditions are objectively unavailable, and execution cannot proceed. Report the concrete reason as `blocked`; attempting alternatives is not required. Use an alternative only when the Spec or an existing contract leads to it (d-ah-20261018-042132).

単なる仕様の曖昧さは `blocked` の理由にならない。

**done**

Owner が Landing を承認し、統合後の Reconciliation で Spec の要求が満たされたと確認された状態。

Acceptance 成功だけでは `done` にしない。

**dropped**

中止、置換、重複統合などによって、その row 自体を今後実行しない状態。

部分実装後に残作業を別 Spec に移す場合も、元の Spec を満たしていなければ `done` ではなく `dropped` とする。

A replacement closes the replaced row only when its current replacing row
is done. `reconcile` changes only the old row's status and reason, leaving
already done or dropped rows unchanged. The reason is
`Replaced by ROW (SPEC), done in COMMIT: WORDS`, using the done row's own
`Reconciliation COMMIT ROW DONE:` reason and the original `## Replaces`
words verbatim. If a survivor took over, `, taking over from ORIGINAL_ROW`
follows COMMIT. Every reconciliation that publishes a queue change applies
this rule, including replacements already done before this feature landed.

**idea**

An idea-stage row: the owner wants the work kept but no Spec exists yet
(owner, 2026-11-07: 「todoってstatusがまだ構想段階ならspecなしでも受け入れるんじゃないの？違うのかいな？違うんだったらmainがそれを受け入れるように修正するべき、statusを追加するべきだと思う。そしてspecをmainが書くことを禁止するスクリプトを用意するべきだ。」, and on being offered an /investigate route instead, 「いやこれはあなたがやるべきだ.」). It has `spec: null` and carries the owner's verbatim words
and their date in `owner_words` and `owner_date`. It is never handed to a
lane: `ready_rows` returns only `open` rows, and `contract`, `brief`,
`acceptance`, `reconcile` and `input` refuse it. No script or hand edit moves
it to another status except the ways below; validation refuses any other
status with `spec: null`.

`python3 scripts/todo_v3.py idea --transcript PATH [--owner-words WORDS] [--p N]`
records one and commits the queue. PATH is the current session transcript;
the words are taken from it as `admit --transcript` takes `/adopt` words:
only a user record of human origin that is not a compact summary counts.
WORDS must stand verbatim inside one such message, whose timestamp gives
`owner_date`; without WORDS the latest human message is taken whole. Words
no human message holds are refused before any write, so a row cannot be made
from words the owner did not type. Recording the same words twice returns the
existing idea row.

An idea row leaves this status in one of four ways:

- Adoption. The owner starts `/investigate` for the idea, and on `/adopt NAME`
  `python3 scripts/todo_v3.py admit --investigation NAME --transcript PATH --row ID`
  gives the investigated Spec to idea row ID in place: the same row becomes
  `open` with that Spec, its reason empty, its `depends_on` kept and its
  `owner_words`/`owner_date` kept as provenance; `session` becomes the
  adopting session's. No second row is made. `--row` requires
  `--investigation`, an `idea` row and a Spec no row holds; the decision unit
  and commit are those of any admission, the subject ending "(idea row
  adopted)". The commit guard accepts this one change of a row's `spec`.
- Drop. `todo_v3.py drop --row ID --owner-words WORDS` drops it like any row;
  it keeps `spec: null` and its owner words.
- Land. `todo_v3.py land --row ID --pr PR` marks it `done` by the merged PR
  that carried it, with `landed` naming that PR.
- Merge. `todo_v3.py merge --row ID [--row ID ...] [--failure ID ...]
  [--transcript PATH [--owner-words WORDS]]` gathers the owner's words of one
  or more idea rows, optionally failure records committed on the
  repository's main, and optionally new words taken as `idea` takes them,
  into one new idea row, so one topic is held by one row; with one `--row`
  and no `--failure` the new words are required. A failure gives no piece of
  `owner_words`; the row's `failures` names the given ids and those of the
  merged rows (docs/specs/failure-merge.md), and a failure id not on main is
  refused before any write. The new row has `merged_from` (the ids in the order given, a
  repeated id once), `depends_on` the union of the merged rows' less the
  merged rows, and `p` their smallest. Each merged row becomes `dropped`,
  keeping its owner words, with reason `Merged into NEW_ID`; every other
  unfinished row depending on a merged row depends on NEW_ID instead. An
  unknown or non-idea row, one row without new words, or words no human
  message holds is refused before any write. Like `idea`, it commits on the
  checkout's branch and lands through `land_records.land_quietly`. The new
  row is investigated and adopted like any idea row.
- `todo_v3.py failures` prints, oldest observed first, one JSON line per
  failure record of the `--root` repository's main that no row other than a
  `dropped` one names in `failures`, with its `id`, `observed` date,
  `premise` and `broke`: the list the owner and the main session read before
  a merge.

Rows hand-admitted with a placeholder Spec before 2026-11-07 are left as they
are; they are not migrated.

#### 3.8 Row と Spec の対応

**1 Spec = 1 Row.** A lane implements one row R and that row's next steps,
each with its own Spec, Acceptance and owner words. Do not split one Spec into
phase rows. A row has at most one implementing lane at a time. A large Spec
can continue through several lanes using `CONTINUE`; only independent
remaining work takes a new Spec, admitted as its own row.

The later Spec's writer adds `## Next step of` at hand-off, naming R in
backticks. `admit` records R in its `depends_on` and commits the queue and
Spec together. Readmission to link an existing row needs no new owner words;
it records R and `--why` in Execution notes. Admission refuses an unknown,
done or dropped R, self-links and a terminal later row; a later row with an
open lane or carried by one has that lane closed first (section 5.4). An earlier TODO not yet admitted takes the later
work from the writer of its Spec; this mechanism refuses that case.

An open row is R's next step when its dependency and Spec section both name
R. `direct_next_steps` lists them by id, leaving out a held row and a row
whose `session` differs from R's; `next_steps` carries those rows and
then their own next steps through the whole chain. A row left out waits for R
to finish and then starts on its own. The dependency prevents
independent dispatch while R is unfinished. The generated contract includes
every carried Spec and its Owned paths, and requires committed Specs. The
worker brief reproduces each Spec and tells the worker to implement it in the
same lane. Acceptance runs R then the chain its open lane carries, or the
whole chain without one, stopping at the first failure and naming its row. Each carried Spec is notes-only, just like R's Spec;
implementation changes must stay outside the contract's forbidden paths.

No running lane's contract is extended. If a next step arrives after the
lane opened, `late_next_steps` identifies it by its missing Spec in that
lane's ownership. `next_step_issues` also identifies next steps waiting on
unfinished rows outside the chain. Preflight refuses DONE with such issues,
names the affected rows and requires CONTINUE. The following lane of R has
a fresh contract carrying the chain. This can repeat without a limit.

A CONTINUE landing with late next steps needs no owner approval or answered
LANDING request: pass `--outcome CONTINUE` and `--note`. It still runs on main
and satisfies all other landing checks, before and after the merge. `finish`
withdraws the pending LANDING requests as after any landing. Every other
landing still needs owner approval, including DONE and a CONTINUE whose lane
carries the whole chain.

DONE refuses unfinished dependencies outside R and the chain. Success sets
R and every carried row done in the same queue write; each carried row's
reason is `Reconciliation COMMIT F DONE: Next step of R; NOTE`. CONTINUE leaves
the chain unchanged. DONE and CONTINUE are the only outcomes; REMAINDER and
CONSOLIDATE were removed by d-ah-20261112-144903.

A next step of a row dropped without a survivor is, like any other dependant,
given to the judge (section 3.6). A judge answering update for such a next step
removes its `## Next step of` from the revised Spec, because `admit` refuses
a hand-off naming a dropped row. The revised Spec is admitted as an ordinary
row. The controller does not discover links or notify running workers.

For `## Replaces`, `scripts/todo_v3.py` starts at the row holding that
section and follows the survivor named in each dropped row's REMAINDER or
CONSOLIDATE reason, repeatedly. Those reasons exist only in rows reconciled
before d-ah-20261112-144903 removed both outcomes; they are still read. No Spec is
rewritten to transfer replacement; the owner words stay in the original
section. If a recorded CONSOLIDATE reaches the replaced row itself, replacement ends and that row returns to normal without
a question. If the current row becomes done, reconciliation closes the old
row and moves dependants as described in sections 3.6 and 3.7; this also
covers a replacing row completed as a carried next step.

If the replacement ends unfinished without a surviving row, whatever landed
before, `harness/farm/controller.py pass_once` records an owner-addressed
ESCALATION for the replaced row with no lane. Its evidence names the current
row, Spec, dropped reason, original replacing row if different, and original
owner words. The pair of replaced row and original replacing row identifies
the question across Spec changes, including answered or withdrawn items.
The old row stays out of `ready_rows` while the question is unresolved.

The owner answers with `controller.py answer --id ID --owner-words WORDS`.
The controller acts on the whole answer after stripping surrounding whitespace:
`drop` uses the same queue writer as `todo_v3.py drop`, retaining the answer
in the reason; `戻す` releases the replacement hold without changing the row.
Any other first answer, or a first item closed without an answer, changes no
row and records one re-ask, whose evidence includes the first item and answer.
Its answer is handled in the same way, except that when the re-ask is closed
with neither `drop` nor `戻す`, answered or not, the hold is released as `戻す`
does, so the old row is never left silently stopped. Only `--owner-words`
answers a replacement question. There are at most two
items per pair, including pending, answered and withdrawn items. Pending items
keep the hold. The session takes no further step.

#### 3.9 Row を追加できる主体

新しい要求を表す Root Spec は、Owner の採用によってのみ作成できる。

Owner が「この Spec を実行する」と明示した時点で、Controller は Spec の登録と TODO row の追加を行う。

追加の確認は行わない。

**実装前の Phase 分割を理由に row を追加することは禁止する。**

---

### 4. Spec admission と Decision Ledger

#### 4.1 Admission

新しい Root Spec の採用条件は Owner の明示的な意思表示とする。

Controller は次の処理を行う。

1. Markdown Spec を `docs/specs/` に配置する。
2. Supply missing execution headings and write mechanically derived Owned paths using `scripts/todo_v3.py admit`.
3. 対応する TODO row を1件追加する。
4. Decision Ledger に採用を記録する。
5. Farm Lane に dispatch できる状態にする。

この間に Design 生成や別 Agent による仕様の再検討を挟まない。

Owner が ChatGPT の回答を Spec として採用した場合、その回答を正本として扱う。

#### 4.2 Ledger の役割

Decision Ledger は存続する。

ただし、役割を次に限定する。

- Owner が何を採用したか。
- なぜ採用したか。
- 何を退けたか。
- どの判断によって置き換えられたか。
- どの出来事が再検討を必要とするか。
- 判断の provenance。

**Ledger は作業指示書ではない。**

実装すべき内容は Spec に置く。

#### 4.3 新しい Decision Unit

Root Spec を採用するとき、原則として1つの Decision Unit を追加する。

その Unit は次の事実だけを記録する。

- Choice: `docs/specs/<file>.md` を実装の正本として採用。
- Why: 採用理由を簡潔に記述。
- Rejected: 明示的に退けた代替案があれば記述。
- Provenance: Owner の指示と日時。
- Version: 採用時の Git commit またはファイルハッシュ。
- Relations: 必要な `supersedes` 等。

Spec 本文を Ledger に転載しない。

従来の Ledger schema が必須とする項目は、必要最小限の値で満たす。

#### 4.4 新しい Unit を作らない場合

以下では Decision Unit を追加しない。

- Agent の実装上の判断。
- 使用ライブラリの選択。
- 内部 API の設計。
- Acceptance の技術的な調整。
- Execution notes の更新。
- Farm Lane の作成。

これらは Git 履歴、Execution notes、または統合履歴で追跡する。

#### 4.5 派生 Spec の権限

Removed by d-ah-20261112-144903: with REMAINDER and CONSOLIDATE gone, reconciliation derives no Spec.

既存の約500 Decision Unit は保持する。

全面的な移行や再記述は行わない。

---

### 5. Farm Lane と実装フロー

#### 5.1 Dispatch

Controller は実行可能な row を選び、`spec` が指す Markdown を Farm Lane に渡す。

Lane contract の内容は Spec から取得する。

- Owned paths
- Acceptance
- Spec path
- Row ID

A lane never writes `contracts/**`, even when the Spec owns it. A path the Spec
owns is not otherwise forbidden. Contract generation uses the farm scope glob
rules to omit `registry.toml` from forbidden paths when an owned path matches it;
otherwise `registry.toml` stays forbidden.

同じ要求を contract に再記述しない。

既存の Worktree、Terminal Multiplexer、Worker 起動方式を継続使用する。

#### 5.2 Worker の開始動作

Worker は次の順序で作業する。

1. Spec を読む。
2. 関連コードを調査する。
3. 必要な実装方針を自分で決める。
4. コードを変更する。
5. Acceptance を実行する。
6. Execution notes と実装結果を残す。
7. Controller に完了を報告する。

Design ファイル作成は含まれない。

Spec 内に未解決の詳細があっても、通常は手順3で決定する。

#### 5.3 Worker の出力

Worker の通常の成果物は以下とする。

- コード差分。
- Acceptance の結果。
- 必要最小限の Execution notes。
- Landing に向けた変更概要。

質問票、長文の計画書、Phase Design は成果物として要求しない。

独立した Writer → Reviewer の複数ラウンドは必須にしない。

#### 5.4 Ownership before lane opening

Owned paths are derived before opening a lane. They do not limit edits: a
Worker may change any file outside the contract's forbidden paths, and
conflicts are accepted at the PR (d-ah-20261029-131753).

An open lane's contract is not extended. When `admit` readmits a Spec and
would rewrite it (its re-derived Owned paths differ, or it has
`## Next step of`) while the row is held by an open lane, as `held_rows`
finds it, admit closes that lane itself with `close_lane.py --readmit`; the
owner's `/adopt` is the word for it. Unlanded commits are abandoned as
`--abandon` does, kept by hash and subject in `contracts/lanes.jsonl` and the
close commit; uncommitted changes go with the worktree. A pending LANDING
request naming the row is withdrawn as `withdraw-input` does. The row becomes
`open` without `hold`, unless a pending IRREVERSIBLE or RECURRENCE request
still holds it, and the controller is triggered to open a fresh lane from main.
A working worker tab, or any other refusal of `close_lane.py` but unlanded
commits and uncommitted changes, refuses the readmission and writes nothing.

Owner への質問は作成しない。

Spec 自身の Execution notes の編集は、その row に暗黙に許可する。

TODO と Decision Ledger の変更は Controller が担当する。

#### 5.5 Landing

Landing 権限は従来どおり Owner に限定する。

Worker の完了報告は Landing の承認ではない。

Controller は Acceptance 結果、差分、パス検査結果をまとめ、Owner に Landing を提案する。

Owner が承認した場合だけ既存の integrate 処理を実行する。

Landing していないコードを根拠に TODO row を `done` にしない。

---

### 6. SPEC v0.2 — Reconciliation

2026-10-15 に Owner が採用した SPEC v0.2 の Reconciliation は維持する。

ただし、対象が長文 TODO body から Spec に変わる。

Reconciliation は **Landing 後のイベント** として実行する。

単独の事前 Design 作業にはしない。

#### 6.1 DONE

条件：

Landing された変更により Spec の要求が満たされた。

処理：

- 元 row を `done` にする。
- 新しい row は作らない。
- 統合 commit を履歴に残す。

#### 6.2 REMAINDER and 6.3 CONSOLIDATE

Removed by d-ah-20261112-144903. A landing records DONE or CONTINUE. Independent
remaining work is written as a new Spec and admitted as its own row;
duplicate rows are merged with `scripts/todo_v3.py merge` or dropped with
`drop`. Row reasons recorded by these outcomes before their removal stay
valid and are still read for `## Replaces` (section 3.8).

#### 6.4 CONTINUE

条件：

Landing で作業が前進したが、元 Spec の残作業を同じ実行単位として継続するのが適切。

処理：

- 元 row を `open` に戻す。
- Spec は維持する。
- Execution notes に Landing 済みの範囲を記録する。
- 次回は未完了部分から再開する。

新しい row は作らない。

#### 6.5 Reconciliation の判断権限

どの outcome を適用するかは Controller が決定する。

通常の Reconciliation に Owner の追加承認は不要とする。

Owner の承認が必要なのは Landing 自体、不可逆操作、修正済み不具合の再発に関わる判断だけである。

---

### 7. Human Input Queue

Human Input Queue は存続するが、役割を縮小する。

Spec に不足している設計情報を集めるためには使用しない。

#### 7.1 許可する入力要求

Human Input Queue に追加できる項目は3種類だけとする。

| Type | 内容 |
|---|---|
| `LANDING` | Landing の承認 |
| `IRREVERSIBLE` | 不可逆操作の承認 |
| `RECURRENCE` | 修正済み不具合の再発に関する判断 |

その他の技術的な質問は Human Input Queue に入れない。

#### 7.2 Recipient

上記3種類の判断権限を持つ Recipient は Owner とする。

Recipient の概念自体は残すが、通常の技術判断を別の人間へ配送するために使用しない。

#### 7.3 Batch

Batch 処理は維持する。

複数の Landing 候補などが存在する場合は、Owner がまとめて確認できる形にする。

1件ごとに独立した長文説明を作らない。

各項目には以下だけを含める。

- 対象 Spec / row。
- 必要な判断。
- Controller の推奨。
- 判断に必要な証拠または参照先。
- Request creation time (`created_at`), optional for LANDING, IRREVERSIBLE and RECURRENCE records.

#### 7.4 廃止する用途

以下を Human Input Queue から排除する。

- Design の質問。
- 実装案の選択。
- ライブラリの選択。
- 命名の相談。
- Spec に書かれていない細部の確認。
- Phase 開始の承認。
- Review 完了確認。
- TODO の7日期限更新。
- Agent が選択可能な代替案の比較依頼。

従来の17問の Owner 質問票のような動作を禁止する。

Agent は推奨案を自分で採用し、結果として報告する。

#### 7.5 再発の扱い

過去に Landing 済みの修正と同じ不具合が再び発生したことが確認された場合は `RECURRENCE` とする。

Agent は原因調査と可逆的な検証までは継続できる。

再発に対する修正方針の確定は Owner に戻す。

単なる新規バグや、初回修正の実装途中に発見した問題は原則として再発に該当しない。

---

### 8. Design layer の完全撤廃

#### 8.1 新規作成の禁止

以下の成果物を要求してはならない。

- `_dev/plan/<topic>-design.md`
- `_dev/plan/<topic>-impl.md`
- Phase 単位の Design ファイル。
- 実装開始のためだけの Review 文書。
- Spec を言い換えた Implementation Plan。

これらのファイルを作成しなければ実装できない、という条件をコードから削除する。

#### 8.2 既存112ファイル

現在の112ファイル、36,914行は **そのまま残す**。

一括削除も、一括アーカイブも行わない。

理由は、削除や移動だけで大きな差分が発生し、今回の目的である実装開始を遅らせるためである。

ただし、これらは今後の実装に対して権威を持たない。

既存 Plan は必要に応じて過去の参考資料として閲覧できる。

Spec と Plan が矛盾する場合は Spec を優先する。

#### 8.3 大きな Spec

大きな Spec に対しても Design を作成しない。

Agent は実装順序を自分で決める。

長期間にわたる場合は、元 Spec の `## Execution notes` に進捗と残作業を記録する。

作業状態を引き継ぐための別ファイルは作らない。

When several landings are needed, use `CONTINUE`.

#### 8.4 既存の必須条件の削除

Controller は既存コードから以下の条件を取り除く。

- Design ファイルの存在確認。
- Design Review の完了確認。
- Phase Plan の存在確認。
- Implementation Plan の存在確認。
- 質問への回答完了を要求する一般的な Gate。

ただし、Owner-only Landing、不可逆操作、再発に対する Gate は残す。

---

### 9. Validation

Validator は少数に保つ。

v3 固有の構造検査は次の1つのプログラムに集約する。

`scripts/todo_v3.py`

既存の類似 Validator は、v3 の運用に必要ない場合は実行経路から外す。

#### 9.1 通常の検証

実行コマンド：

`python3 scripts/todo_v3.py validate`

検証対象：

1. TODO row の必須6フィールドが存在する。
2. `id` が一意である。
3. `spec` が `docs/specs/` 以下の既存 `.md` ファイルを指す。`idea` row（および idea のまま dropped になった row）だけは `null` で、`owner_words` と `owner_date` を持つ。
4. 同じ Spec を複数の row が指していない。
5. The Spec contains Scope, Owned paths and Acceptance. Non-goals and Agent discretion are optional.
6. 必須セクションが空でない。
7. `Acceptance` が1つのコマンドとして記述されている。
8. Owned paths contains parseable globs. With `--spec PATH`, each glob must also match a tracked file unless Scope explicitly names the exact path as a file to create.
9. `status` と `p` が許可された値である。
10. `depends_on` に自己参照や循環がない。

Markdown の見出しは完全一致で判定する。

ChatGPT の原文を保持する `Source text` の内部は構造検査の対象にしない。

Acceptance のコマンドは単一のコマンド呼び出しとする。シェル上で複数コマンドを連結する記述は認めない。

#### 9.2 Lane の検証

実装済み Lane については次の形式で検証する。

`python3 scripts/todo_v3.py validate --lane <lane-id>`

通常の検証に加え、次を確認する。

- Lane に紐づく row と Spec が存在する。
- Commit に含まれる変更ファイルが contract の forbidden paths に触れない。
- Rename の移動元と移動先が forbidden paths に触れない。
- Spec 自身の Execution notes の変更は許可する。
- ほかの稼働 Lane と所有範囲が競合していない。

変更パスの取得には Git の差分情報を使用する。

既存の Farm Lane 管理を参照し、新しい Lock Manager は作らない。

#### 9.3 Validator に実装しないこと

以下は機械的な Gate としない。

- Spec の文章品質。
- 設計が最適かどうか。
- Agent の技術選択が最善かどうか。
- Non-goals の意味的な解釈。
- 実装が将来のすべてのケースに対応するか。
- Decision Ledger 全文との自然言語的一致。
- Spec の十分性を判断する LLM Review。
- Owner 質問がすべて解消されたかどうか。

これらを理由に新しい Design または Review 段階を追加してはならない。

#### 9.4 検証と Landing の関係

Validator は構造と変更境界を検証する。

Acceptance は実装内容を検証する。

Owner は Landing を判断する。

この3つの責務を混在させない。

Validator の成功だけで仕様達成と判定しない。

一方で、Validator が自然言語の品質を判断できないことを理由に実装を停止しない。

---

### 10. TODO v2 → v3 Migration

Migration は専用コマンド1つで完了する。

`python3 scripts/todo_v3.py migrate`

手動で80行を書き直さない。

#### 10.1 移行方針

**v2 の全80行を保存し、未完了 row だけを v3 の実行キューへ移行する。**

完了済み・破棄済み row は履歴として保存するが、v3 の実行キューには持ち込まない。

理由は、過去の完了履歴よりも、現在実行すべき仕事を小さく保つことを優先するためである。

#### 10.2 バックアップ

最初に既存 `docs/TODO.jsonl` の完全なコピーを作成する。

保存先：

`docs/archive/TODO.v2.jsonl`

すべての v2 フィールドを保持する。

以後の v3 運用では、このアーカイブを変更しない。

#### 10.3 Spec の機械的生成

対象は以下の status を持つ row とする。

- `open`
- `waiting_owner`
- `blocked`

各 row から次の Spec を生成する。

`docs/specs/<row-id>.md`

内容の変換規則：

| v2 | v3 Spec |
|---|---|
| `body` | `Source text` に原文のまま配置 |
| `owned_paths` | `Owned paths` に転記 |
| `acceptance` | `Acceptance` に転記 |
| `body` に記された成功条件 | `Scope` が参照する要求としてそのまま保持 |
| 明示されていない非目標 | 要求外への拡張を禁止する標準 `Non-goals` |

`Scope` には、Source text の要求と完了条件を実現することを明記する。

`Non-goals` には、Source text にない新規目的の追加と Design 成果物の作成を禁止することを記載する。

Generated Specs do not add an `Agent discretion` section. Admission adds only
missing required execution headings, writes Owned paths as
`scripts/todo_v3.py owned` derives them, and preserves the original reply
under `Source text`; a Spec with the three required headings already present
is kept in place except for replacing Owned paths, as section 2.2 states.
Contract and brief generation require no Agent discretion
section.

本文の要約や LLM による書き直しは実施しない。

`owned_paths` が空の場合は、当初はリポジトリ全体を対象とする排他的な Lane として扱う。

The Controller does not narrow this ownership by hand; it reruns
`scripts/todo_v3.py admit` while the row has no open lane, which replaces it
with the mechanically derived Owned paths. A migrated Scope delegates to its
Source text, so derivation reads both; when neither names a repository file,
admission is refused and the whole-repository lane remains
(d-ah-20261019-012614).

#### 10.4 Row の変換

- `id`: 維持する。
- `spec`: 新しく作成した Spec パス。
- `p`: 維持する。
- `status`: 原則 `open` に戻す。
- `depends_on`: 空にする。
- `reason`: 原則空にする。

v2 の `depends_on` は、実装依存と Governance 上の待機が混在しているため、移行時にいったん破棄する。

既存の依存履歴は v2 アーカイブに残る。

実装に必要な依存は、Controller がコードと Spec を確認して再設定する。

これにより、旧 Governance の待機チェーンが v3 にそのまま引き継がれることを防ぐ。

#### 10.5 既存の Owner 待ち

移行時に、現在の Lane 状態と Human Input Queue を参照する。

実際に Landing、不可逆操作、再発判断を待っている row だけ `waiting_owner` を維持する。

それ以外の旧 `waiting_owner` は `open` に戻す。

既存の承認待ち Landing は移行によって自動承認されない。

稼働中の Lane も重複 dispatch しない。

#### 10.6 Design-only Row

成果物が `_dev/plan/**` 内の Design / Plan ファイルだけである旧 row は、v3 では実行しない。

該当 row は `dropped` とし、理由を記録する。

これは要求の中止ではなく、廃止された中間成果物の中止である。

実際の実装要求は、採用済みの Spec に残す。

#### 10.7 SPEC v0.2 の Phase Row

SPEC v0.2 から生成された既存の3つの Phase row は、独立した Owner 採用がない限り、新規の実行単位として扱わない。

Controller は既存の `decision`、`origin`、参照先を使い、同じ Owner 採用済み Spec から派生したことを確認する。

確認できた場合は、元の SPEC v0.2 を指す1つの row に統合する。

Phase row は `dropped` とし、置換先を記録する。

元の SPEC v0.2 の全文がリポジトリ内に存在する場合、それをそのまま Markdown Spec として保存する。

存在しない場合、603行の Design を正本として採用してはならない。v2 row の原文と本仕様の Reconciliation 規則を保持して実行可能な Spec を構成し、元の全文が未収録であることを Execution notes に明示する。

機械的に同一 Spec 由来と確認できない row は、要求の消失を避けるため保持する。

その場合も Design 作成は実行せず、実装を進めながら統合時に `CONSOLIDATE` を適用する。

#### 10.8 Migration の安全性

Migration は次の性質を満たすこと。

- 既存 v2 を上書き消失させない。
- 中途半端な状態で TODO を公開しない。
- 再実行しても重複 Spec や重複 row を作らない。
- 既存 Lane の Owner 権限を変更しない。
- 112件の既存 Plan ファイルを変更しない。
- 変換に LLM を必要としない。

移行完了後、Controller は v3 の Validation を実行する。

Migration のための独立した Design Review は行わない。

---

### 11. Event-driven operation

TODO の状態変更はイベントに応じて実行する。

#### 11.1 イベント

| Event | Controller の動作 |
|---|---|
| Owner が Spec を採用 | Spec 登録、Ledger 記録、row 追加 |
| Lane を開始 | 既存 Lane 管理に実行状態を記録 |
| Worker が Acceptance 成功 | Landing 候補として扱う |
| Owner が Landing 承認 | Integrate 実行 |
| Integrate 成功 | Reconciliation 実行 |
| Reconciliation = DONE | row を `done` |
| Reconciliation = CONTINUE | 元 row を `open` |
| 実装依存が発見される | `depends_on` を更新 |
| 客観的な実行障害が発生 | `blocked` と理由を設定 |
| Owner が要求を撤回 | `dropped` |
| 不可逆操作が必要 | Human Input Queue に追加 |
| 修正済み不具合が再発 | Human Input Queue に追加 |

状態変更のたびに、全 TODO を自然言語で再評価しない。

影響を受ける row だけを更新する。

#### 11.2 新しい待機チェーンの禁止

次のような行列を生成してはならない。

```text
仕様確認待ち
  → Design 待ち
    → Review 待ち
      → Phase 分割待ち
        → 実装待ち
```

Spec が採用され、実行可能な Lane が存在する場合、次の有効な操作は実装である。

---

### 12. 実装順序

本仕様の実装は、次の順序で行う。

1. `scripts/todo_v3.py` に Migration と Validation を実装する。
2. TODO 読み取り処理を v3 schema に対応させる。
3. Dispatch が Spec から Lane contract を生成するよう変更する。
4. 必須 Design / Plan Gate を削除する。
5. Owner-only Landing を維持したまま Integrate と Reconciliation を接続する。
6. Human Input Queue の追加条件を3種類に制限する。
7. Migration を1回実行する。
8. Validation を通す。
9. 実際の Spec row を少なくとも1件、Design を作成せず実装開始できることを確認する。

これは実装順序であり、Phase row の作成を要求するものではない。

途中の Design や Phase 承認は不要とする。

既存実装の具体的な関数名・ファイル名は Worker がリポジトリ内で調査して決定する。

### 13. 完了条件

本仕様の実装が完了したと判断する条件を以下に定める。

**A. Spec admission**

Owner が採用した Markdown Spec から、Controller が1つの TODO row を作成できる。

別の Design ファイルは生成されない。

**B. Dispatch**

TODO row に `body` がなくても、Worker が Spec を読み実装を開始できる。

**C. Agent discretion**

Spec に実装詳細が不足していても、Agent が推奨案を選んで進める。

通常の技術判断は Human Input Queue に追加されない。

**D. Lane isolation**

Spec の Owned paths から既存の Lane ownership を構築できる。

範囲外変更は Landing 前に検出される。

**E. Owner authority**

Acceptance 成功だけでは Landing されない。

Owner の Landing 承認が維持される。

**F. Reconciliation**

DONE / CONTINUE が Spec と row に対して動作する。

**G. Migration**

既存80行の v2 TODO が完全にアーカイブされ、未完了要求が v3 Spec に機械的に移行される。

既存の ID と要求本文が失われない。

**H. Design removal**

`_dev/plan/` に Design が存在しないことを理由に、Dispatch や実装が失敗しない。

**I. Execution**

移行後、少なくとも1つの実際の作業で、Spec の採用からコード変更までの間に Design、Phase 分割、Owner 質問を要求しないことを確認する。

Validation の成功だけでなく、この実行経路を確認して完了とする。

---

### 14. リスクと採用するトレードオフ

#### 14.1 Spec の曖昧さ

Agent が実装判断を誤る可能性は残る。

ただし、それを防ぐために全判断を Owner に戻すことはしない。

変更範囲を限定し、技術選択を Execution notes に残し、Landing を Owner が判断する方式を採用する。

#### 14.2 Acceptance の弱体化

軽量な Acceptance は、大規模テストほど広範囲の不具合を検出できない場合がある。

そのため、Acceptance を短くする場合は対象の振る舞いを実際に確認することを要求する。

全スイートの実行を機械的に強制して、実装が進まなくなる状態は避ける。

#### 14.3 Legacy dependencies

v2 の依存関係を移行時に解除するため、一部の実装順序を再調整する可能性がある。

これは、不要な待機を温存するよりも、実行を開始して実際の依存だけを発見する方を選ぶという判断である。

ただし、パス競合の検査と Owner-only Landing は弱めない。

#### 14.4 Spec の巨大化

Spec が大きくなる可能性は許容する。

巨大な Spec 自体よりも、それを Design、Phase、質問票へ再展開することによる重複作業を避ける。

Agent が一度に完了できない場合は、同じ Spec に Execution notes を残して継続する。

#### 14.5 Governance の再増殖

新しい Validator、承認条件、Decision Unit、補助的な作業ファイルを追加するときは、それが実装を進めるために不可欠かを判断する。

便利という理由だけで、新しい実行前 Gate を追加してはならない。

---

### 15. 最終規則

この harness における作業の基本形は、以下とする。

**Owner**

> この Spec を実行する。

**Controller**

> Spec を登録し、TODO row を1件作り、実行可能な Lane に割り当てる。

**Worker**

> Spec を読み、未指定事項を自分で決め、実装し、検証する。

**Controller**

> 結果を確認し、Owner に Landing を提案する。

**Owner**

> Landing を承認または拒否する。

**Controller**

> 統合結果を Reconciliation し、完了または残作業を処理する。

これ以外の中間工程は、必要性が具体的に示されない限り追加しない。

**Spec は実装の準備資料ではない。Spec が実装指示そのものである。**

**TODO は仕様書ではない。TODO は実行すべき Spec を指す。**

**Agent に委譲された判断を、Design や Owner 質問に変換してはならない。**

**実装可能な Spec が存在するなら、次に行う仕事は実装である。**

## Execution notes

Lane `todo-v3-2`, row `t-ah-20261016-123944`. Controller answer
`656f673ecb884198aaf8b876ce64e8d5` confirms that this entire Spec is the
implementation basis. The adopted Owned paths header is kept unchanged; the
controller narrowed this lane through contracts/todo-v3-2.toml, so skill scripts,
farm implementation files and tests/ remain outside this lane's ownership.

`scripts/todo_v3.py` implements structural and lane validation, mechanical
migration, root admission with adoption records, Spec-based contract/brief
generation, executable-row selection, bounded acceptance, the three owner-input
types with batch listing and durable answers, and post-landing reconciliation.
The existing queue validator/writer/completion entrypoints recognize v3 while
retaining legacy/v2 behavior. Reviewer acceptance produces a landing candidate;
only reconciliation on main can mark a v3 row done. Lane validation reuses the
farm's globs and active refs, checks rename endpoints and the anchored contract,
and permits only notes under a Spec's implicit ownership. Lane conflicts are
judged on the lane contract's owned paths, as the farm grants them; a contract
opened before derivation may be narrower than the Spec, so changed paths must
fall within both.

Migration was rehearsed on a copy of the actual 83-line v2 queue: its archive
preserves all bytes; 45 v3 rows remain, including the three dropped phase rows
and their one consolidated SPEC v0.2 successor. Original bodies are preserved
without summarization. The already-adopted `docs/specs/todo-v3.md` remains the
current row's authority. The full original SPEC v0.2 reply is absent; the
consolidated Spec preserves its three row bodies and section 6 above and says
that the historical Design is not authority. Missing v2 acceptance commands
become explicit failing checks for the controller to replace with implementation
checks; structural validation does not invent completion evidence.

Validation and migration retries, interrupted archive/queue publication,
admission through generated acceptance, owner authority, all four reconciliation
outcomes, dependency reassignment, lane conflicts, notes-only access, rename
boundaries and staged receipts were exercised in copied repositories. The
repository shape check accepts a Markdown file under docs/specs/ only when its
staged blob carries the five section 2.3 headings, so a spec passes while notes
or a README there are still refused, and the existing shape tests pass
unchanged. Migration carries a v2 `! ` negated acceptance, the staged guard
reads a partial commit's temporary index, and a refused reconciliation restores
the spec note it wrote. Skill validation passed for all 10 skills. No new kept test suite or Design file was added.

Open integration work: the excluded herdr/grill scripts still need to consume
Spec rows, use the generated briefs/contracts and acceptance adapter, and remove
v2 quotation/unit/admission and general technical-question gates. The excluded
farm open/integrate/registry code still needs row/Spec binding and automatic
post-landing reconciliation, including refusing successful integration until
outcomes are recorded. This lane leaves `docs/TODO.jsonl` unchanged. Following
section 12, the actual queue migration (step 7) runs on main only after the
dispatch, gate-removal, integrate/reconciliation and Human Input Queue hookups
(steps 3-6) have landed, not as soon as this lane lands; migrating earlier would
strand the v2 round loop that still has to finish this row. These connections
remain necessary before claiming all completion conditions in section 13.

Lane `todo-v3-3`, row `t-ah-20261016-182655` (section 12 steps 3-9):
herdr rounds now consume the generated Spec brief, validate the bound lane,
run the Spec acceptance adapter, and provide the committed Spec to the outside
checker. V3 dispatch and controller answers do not require decision-unit or
verbatim-quotation admission. Reviewer instructions judge Scope and Non-goals;
own-Spec changes remain limited to Execution notes even with a broad
`docs/specs/**` ownership glob. Validation checks the stored queue directly.

New farm lanes require the generated contract's row/Spec binding, paths and
acceptance, and record the binding in the registry. Existing pre-migration
contracts may bind through one unambiguous archived-row annotation. Clean
completed v3 rounds create batched Owner LANDING inputs on main with commit and
check evidence. Technical answers stay with the controller; in-flight repeated
findings do not become Owner recurrence requests. The existing input command
continues to admit only LANDING, IRREVERSIBLE and RECURRENCE.

For v3 landing, integrate requires `--owner-approved` and an answered
`--owner-input` LANDING item naming the lane head, except for a CONTINUE with
late next steps missing from the lane's ownership (section 3.8), which needs
no owner approval. Every landing requires the controller's `--outcome` and
`--note`. It runs on main, reconciles after the merge, commits
the queue/Spec outcome before closing, and returns exit 7 if reconciliation
cannot be recorded. Reinvoking with the same inputs retries the recorded
candidate rather than merging again.

Disposable copied-repository checks migrated this lane's actual 90-row v2
queue to 14 v3 rows, preserving the archive byte for byte. The migrated
`t-ah-20261016-182655` row generated a contract, opened a lane, produced its
Spec brief, began a code change without Design, passed lane/acceptance checks,
required Owner input, and recorded CONTINUE before lane closure. Separate
checks exercised admission without Design, all four reconciliation outcomes,
all three Owner input types, rejection of technical input types, broad-glob
Spec boundaries, derived-Spec provenance, and idempotent recovery after a
forced reconciliation commit failure. The existing herdr/farm checks passed
(60 tests), as did skill source and lifecycle validation. No kept tests or
Design files were added.

The worker brief forbids editing the tracked queue and requires migration on
main after the hookups land. Accordingly, this lane does not migrate
`docs/TODO.jsonl`: strict `python3 scripts/todo_v3.py validate` intentionally
refuses its stored v2 rows. After Owner landing, the controller must run
`python3 scripts/todo_v3.py migrate` on main, validate the stored result, and
confirm section 13's execution condition there. This row is not complete
until that main-only work is recorded; copied-repository evidence is a
rehearsal, not a claim of migration on main.
