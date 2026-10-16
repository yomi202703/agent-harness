# Evidence-Driven Review and Legacy Test Sunset

Adopted by the owner 2026-10-16 (「SPECについては採用します。」). The source text below is not rewritten.
Part 1 is SPEC v1.0 (chatgpt-app conversation 6ad0a4c9, last turn). Part 2 is the reply of conversation
6ad18afb-99cc-83ec-aab0-743da5de00f5 (2026-10-16), which applies v1.0 to this repository and adds the
Legacy Test Sunset (v1.1). Where they differ, Part 2 governs.

## Scope

Reviewers report concrete defects only, never missing tests. Every legacy test suite in this repository
(`tests/`, `skills/herdr-ops/scripts/tests`, `skills/grill-run/scripts/tests` including `seats/`, and the
other skills' suites; chatgpt-app is already reset) is deleted and replaced by a small set of guards, each tied
to an owner-approved guarantee or an accepted real defect, with RED/GREEN evidence in `EVIDENCE.jsonl`.
Approved live smokes and build/validate checks stay as separate acceptance. Every acceptance runs under
10 minutes.

## Owned paths

- `tests/**`
- `skills/*/scripts/tests/**` except `skills/chatgpt-app/**`
- `skills/*/tests/**`
- `harness/farm/tests/**`
- review brief text in `skills/herdr-ops/scripts/**` and `skills/grill-run/scripts/**`
- lane contracts' acceptance entries that name deleted tests (`contracts/*.toml`, by the controller)

## Acceptance

`python3 scripts/check_test_evidence.py`

## Non-goals

Refactoring or porting old tests; mass-copying old expected outputs into guards; adding tests a reviewer asks
for without a reproduced defect; changing production behaviour, except a fix whose defect a kept guard's
RED evidence reproduces (d-ah-20261016-163752).

## Agent discretion

Which guards realise each approved guarantee, file layout, and the per-directory inventory are the agent's.
A guarantee the owner has not approved is reported, not built. The owner's call is landing, irreversible
acts and recurrences only.



## Execution inventory (2026-10-16, base 6a4d068f)

This is the one-time coarse inventory required by Part 2 Q2/Q3. Counts describe Python
source definitions before parameter expansion, not a target number of guards. Controller
answer 4acc66b785e04fbcaaaed1b0c35d0154 approved all nine proposed root/grill guarantees:
root farm landing, ownership, governance, enforcement and publication; grill ownership,
review, readiness and recovery. The eight herdr guarantees remain approved by
_d-ah-20261014-133351_. All new guards have an EVIDENCE line and controlled RED evidence.
The two adopted source texts below remain byte-for-byte unchanged.

| Legacy directory | Files / definitions | Replacement and independent ground |
| --- | --- | --- |
| `tests/` | 77 / 1459 | Five new harness guards for the five approved guarantees, plus two execution-witness guards for AC-11/13/14/15. They run under both pytest and the existing unittest route. All legacy files are deleted; no old fixture helper is retained. |
| `skills/herdr-ops/scripts/tests/` | 19 / 341 | Eleven new guards consolidate G1-G8 and Part 2 Q2(a)'s separate hooks/startup, destructive ownership, review/admission, judged-commit, evidence and safe-smoke-root boundaries. Old fake CLI/helpers and scenario ledger are deleted. `smoke_live.py` stays as the separate real-process boundary smoke. |
| `skills/grill-run/scripts/tests/` including `seats/` | 9 / 223 | Four new guards for the four approved guarantees, using real Git/queue/checkpoints and constructed external agent/seat/integration results. Every legacy case and fixture is deleted. Dispatch intent/result is persisted in the existing checkpoint; unknown dispatch is blocked, and a completed sweep stays bound to its judged head. |
| `skills/codex-ops/scripts/tests/` | 1 / 53 | One dispatch guard for depth zero and unused tool closure, d-ah-20260930-134221 and d-ah-20261005-000855. Version/effort strings and repeated stream shapes are dropped. Runtime admission and `remeasure.py` remain. |
| `skills/grok-ops/scripts/tests/` | 1 / 18 | One tool restriction/depth-zero guard, d-ah-20261005-112114. Version/effort and output-shape enumerations are dropped; runtime admission remains. |
| `skills/leak-check/tests/` | 1 / 4, plus 7 shell suites | Two new guards for published-history/alias enumeration (d-ah-20261014-163212) and index-byte scanning (d-ah-20260730-033 and d-ah-20260807-002). The seven shell matrices and old cleanup unit tests are deleted. The separately admitted `no_writes.py` OS-boundary smoke stays; `run_all.sh` runs the new guards and that smoke. |
| `skills/leak-check/scripts/tests/` | 1 / 7 | Unchanged and explicitly deferred to a controller follow-up lane by answer 9cbd2d3a6db04b799a3888198d687b08. This suite is outside the lane contract and remains an open item. Once that lane supplies evidence, the guard runner binds it automatically. |
| `skills/deadcode/scripts/tests/` | 1 / 18 | Zero guards. Detector captures, search combinations and formatting expectations have no independently admitted ongoing guard obligation. Runtime scan refusals, coverage reporting and the no-delete behavior remain. |
| `skills/opencode-ops/scripts/tests/` | 1 / 49 | Zero guards. Pins, argv and stream-shape matrices have no independently admitted ongoing guard obligation. Runtime version checks, permissions and outcome classification remain. |
| `skills/work-report/scripts/tests/` | 1 / 16 | Zero guards. Form/style examples and literal documentation checks have no independently admitted ongoing guard obligation. Template and runtime validation remain. |
| `skills/xlsx-router/scripts/tests/` | 6 / 22 | Zero guards. Synthetic workbook corpus, golden hashes, primitive combinations and documentation checks have no independently admitted ongoing guard obligation. Materialization, coverage verification and overwrite refusal remain. |

The inventory gives up legacy case enumeration, not production behavior. Empty zero-guard
suite directories are removed so ordinary discovery does not invoke pytest on an empty suite.
chatgpt-app's completed reset and its separate real-app acceptance are unchanged.

The 30 registered reset guards use Git's empty tree as their binding base; none is grandfathered.
Acceptance independently verifies collection and every execution phase. Missing, skipped,
xfailed or deselected guards fail, as does an incomplete run or the 600-second total limit.
The approved live smokes and skill validation stay separate. Required acceptance entries in
other lane contracts that name deleted files remain the controller's switch, as the Owned
paths section specifies; this lane does not edit contracts.

Controller continuation: main's linked-worktree lifecycle fix (1079df71) was
merged into this lane. Further commits use the normal hooks; shared installation
is not a prerequisite for a linked-worktree commit. The earlier Markdown-shape
request was withdrawn: the legacy shape suite stays deleted by this sunset,
and no replacement Markdown guard or checker change is made here.
Open controller item: **docs/specs Markdown shape guard: lands with todo-v3-2**.

Accepted findings 5:5-5:8 (review round 5) added four finding-grounded guards beyond the
inventory above: two in herdr-ops (a died worker's own idle tab is closable; a symlinked
report path binds its ledger entry), one in `tests/` (UNVERIFIED fails only inside this
reset) and one in grill-run (an unknown dispatch waits on the owner, whose answer opens a
new dispatch). Each reproduced its defect RED before its fix (d-ah-20261016-163752).

### Split carry reconciliation (2026-10-17)

The inventory above records the source lane before the split. Row
t-ah-20261016-171158 carries a1b2f4a9..97c28f50 outside herdr-ops and grill-run,
under d-ah-20261016-171130. Controller answer
fcc4a809597f4d158dc55b7811da49aa requires preserving main's later changes.
The carry therefore retains main's 41 later evidenced guards: 29 Claude project
cleanup guards, nine skill collision guards and three protected-file guards,
with their existing evidence and only the supporting fixtures they use. The
shared harness guard environment also isolates Claude configuration, as main's
later farm tests do. These are retained guards, not new guarantees.

Main's retirement of grok-ops stands, so its source-lane guard is not restored.
Under d-ah-20261016-171129, the legacy route-list suite is deleted with the
sunset, and the separate leak-check no-writes smoke drops the retired seat
profile while retaining its allow-default and deny-default boundaries. The
historical inventory counts above are not the current acceptance census;
acceptance discovers the retained evidence records across the current tree.

---

# Part 1: SPEC v1.0

# SPEC: Evidence-Driven Review — テスト追加ループの廃止

**Version:** 1.0  
**Status:** Proposed  
**Target:** Personal Agent Harness / `herdr-ops` / その他のCoding Agent Workflow  
**Priority:** High

## 1. 目的

Coding Agentのレビュー工程から、テストケースの不足を理由とした改善要求を排除する。

Reviewerの責務を、**実際に成立する欠陥の発見**に限定する。

現状、次のループが発生している。

```text
Reviewer
  │
  ├─「このケースのテストがない」
  │
  ▼
Fixer
  │
  ├─ テストを追加
  │
  ▼
Reviewer
  │
  ├─「別のケースもテストされていない」
  │
  ▼
Fixer
  │
  ├─ さらにテストを追加
  │
  ▼
テストスイートが肥大化
```

このループは、実際の欠陥を修正していなくても継続できる。

本仕様では、**欠陥の存在とテストの存在を切り離す**。

テストは欠陥を発見・検証するための手段であり、テストが存在しないこと自体を欠陥とみなさない。

---

## 2. 基本原則

### R-001: Reviewerは欠陥を発見する

Reviewerの第一目的は、実装に存在する具体的な誤動作を特定すること。

Reviewerは、以下を満たす場合のみBug Findingを提出できる。

1. 実行可能な入力・状態・操作経路が特定されている。
2. その経路で発生する誤動作を説明できる。
3. 期待される振る舞いの根拠が存在する。
4. 実装と期待される振る舞いの不一致を具体的に示せる。

根拠は、実行結果、再現可能な手順、または到達可能なコード経路の静的解析によって示してよい。

実行して再現することは必須ではない。ただし、静的解析の場合も具体的な処理経路と誤動作の因果関係が必要である。

単なる可能性の列挙はFindingとして認めない。

### R-002: テスト不足をBug Findingとして報告してはならない

以下はBug Findingとして禁止する。

- テストケースが存在しない。
- テストカバレッジが不足している。
- 境界値のテストが不足している。
- 特定の例外処理がテストされていない。
- role × stage × stateの組み合わせが網羅されていない。
- 将来的な回帰を防ぐテストが必要である。
- テストを追加した方が安全である。

これらは単独では欠陥の証拠にならない。

**Reviewerは、新しいテストの追加をFindingの解決条件として要求してはならない。**

例外として、既にownerが承認したguardや明示的なacceptance要件が破られている場合は、その要件違反を報告できる。

ただし、その場合も自動的に新しいテストを要求してはならない。

### R-003: 想定上の問題と、実際の欠陥を区別する

次の指摘は禁止する。

> workerの状態が不正になった場合、resumeが失敗する可能性がある。

具体的な状態や到達経路が示されていないため。

一方、次は許可する。

> dispatch後、完了記録を保存する前にorchestratorが終了すると、resume時に同一workerが再起動される。該当する永続化処理と再開処理から、この経路が成立する。

後者は具体的な欠陥候補である。

Reviewerは任意の状態を想像して欠陥を報告してはならない。

ただし、クラッシュ、競合状態、異常入力など、実際に発生し得る経路を分析することは許可する。

到達可能性が確認できない場合は、確定したBug Findingとして扱わない。

### R-004: Findingは根本的な違反単位でまとめる

同一の不変条件に対する違反は、可能な限り一つのFindingにまとめる。

例：

```text
role=subject でduplicate dispatch
role=verifier でduplicate dispatch
role=contract でduplicate dispatch
```

これらが共通の原因によって発生する場合、

```text
Finding:
resume時のdispatch重複防止が成立していない。

Affected paths:
- subject
- verifier
- contract
```

として報告する。

各roleに対して独立した修正やテストを要求してはならない。

ただし、異なる原因による独立した欠陥まで強制的に統合しない。

---

## 3. Reviewerの出力仕様

### R-005: Findingには具体的な証拠を要求する

Bug Findingは以下の情報を持つ。

```yaml
finding_id: F-001

type: bug

location:
  file: path/to/file.py
  function: resume_worker

trigger:
  condition: "dispatch後、完了状態の保存前にクラッシュ"

execution_path:
  - dispatch開始
  - worker起動
  - orchestrator終了
  - resume実行
  - worker再起動

expected:
  behavior: "同じworkerを二重起動しない"
  source: "owner-approved guarantee"

actual:
  behavior: "同じworkerが再起動される"

evidence:
  kind: static_trace
  references:
    - "path/to/file.py:120-135"
    - "path/to/file.py:210-225"

severity: high
```

`actual`には、観測された結果、またはコード経路から必然的に導かれる結果を記述する。

単なる推測を記述してはならない。

期待される振る舞いが未確定の場合、Bug Findingとして確定させず、仕様判断が必要な事項として分離する。

### R-006: Findingが0件であることを正常な結果とする

Reviewerは、欠陥を発見できなかった場合、0件を返す。

```json
{
  "findings": [],
  "result": "no_confirmed_defects"
}
```

Findingの最低件数は設定しない。

Reviewerは、何らかの改善提案を提出するために問題を捏造してはならない。

なお、Findingが0件であることは、システムが完全に正しいことの証明ではない。

---

## 4. Fixerの動作

### R-007: Fixerの責務は欠陥の解消である

FixerはFindingを受け取った場合、以下を行う。

1. Findingの根拠を確認する。
2. 欠陥が成立するか検証する。
3. 原因を特定する。
4. 必要な実装修正を行う。
5. 欠陥が解消されたことを確認する。

FixerはFindingを無条件に正しいとみなしてはならない。

無効なFindingは、根拠を添えて差し戻せる。

### R-008: テストの永続化を修正完了条件にしない

Fixerは検証のためにテストを生成してよい。

ただし、AIが自発的に生成した探索テストをmainへ追加してはならない。

探索テストは既存ルールどおり、git管理対象外の以下に配置する。

```text
_dev/explore/
```

探索テストの目的は、欠陥の再現、原因分析、修正結果の確認である。

検証が完了したら、テストコードは破棄可能とする。

### R-009: 局所的な補修より共通原因の解消を優先する

同じ根本原因による不具合が複数箇所に存在する場合、Fixerは共通原因の解消を検討する。

例えば、複数のroleで重複dispatchが起きる場合、roleごとの条件分岐を追加する前に、共通のdispatch判断処理を改善できないか調べる。

ただし、抽象化自体を目的にしてはならない。

変更の複雑さと影響範囲を考慮し、必要最小限の構造改善を選ぶ。

---

## 5. 永続的なGuardの管理

### R-010: Guard追加は通常のレビュー工程から独立させる

ReviewerおよびFixerは、独自判断で永続的なGuardを追加してはならない。

Guardの追加は、ownerによる独立した承認を必要とする。

承認対象は、テストコードではなく**保証したい振る舞い**とする。

Guardの根拠は、既存方針どおり以下のいずれかに限定する。

- Ownerが承認した契約・仕様・不変条件
- Ownerが受理した実際の欠陥

### R-011: Guard追加による局所最適化を防止する

Guardの追加を検討する場合、以下を評価する。

1. 既存Guardで同じ保証を検査できないか。
2. 既存Guardの一般化で対応できないか。
3. 複数の具体例を一つの不変条件で扱えないか。
4. コード構造そのものを改善すべき問題ではないか。
5. 永続的な検査として保持する価値があるか。

ただし、これらはownerによるGuard設計時の判断基準であり、通常のReviewerが新しいテストを要求するための基準ではない。

### R-012: 既存Guardの証拠管理を維持する

既存の以下のルールは維持する。

- Guardごとに承認済みの根拠を持つ。
- `EVIDENCE.jsonl`に1 Guardあたり1レコードを記録する。
- 既存のRED-before / GREEN-after要件を守る。
- 変更時は既存Guardが破られていないか確認する。

今回の仕様では、Guardの証拠要件そのものは変更しない。

---

## 6. Exploration Digestとの統合

### R-013: 探索結果と永続的な保証を分離する

Exploration Digestの既存分類を維持する。

| 分類 | 処理 |
|---|---|
| Defect | 発見された欠陥と検証結果を報告 |
| Undecided Specification | 仕様判断が必要な事項を報告 |
| Invalid Oracle | 誤った期待結果・誤検知を記録 |
| Nothing Found | 欠陥が見つからなかったことを報告 |
| Guard Change | Owner承認済みのGuard変更を報告 |

探索で見つかったDefectは、Guardの自動追加を意味しない。

同じ欠陥の再発履歴は、将来のGuard設計やコード改善の判断材料として利用できる。

ただし、「2回再発した場合の自動エスカレーション」は本仕様の対象外とし、別途設計する。

---

## 7. ReviewとAcceptanceの分離

### R-014: 欠陥発見と検証完了を混同しない

Reviewerが新しい欠陥を発見しなかったことと、変更をmergeできることは別の判断である。

既に承認されたacceptance条件が満たされない場合、Landingは保留できる。

例えば、既存Guardの失敗や、承認済みの必須検証が実施不能だった場合が該当する。

ただし、Reviewerは新しいacceptance条件を勝手に追加してはならない。

特に、以下のような置き換えを禁止する。

```text
禁止：
「テストがない」
    ↓
「正しさの証拠が不足している」
    ↓
「だからテストを追加してください」
```

**「証拠不足」という表現によって、テスト追加要求を復活させてはならない。**

検証方法は、新しい永続的テストの追加以外にも、実行結果、ログ、既存Guard、静的解析、手動確認などから選択できる。

---

## 8. herdr-opsへの適用

現在のherdr-opsは次の状態にある。

| 指標 | 現状 |
|---|---:|
| テストファイル | 18 |
| テスト関数 | 335 |
| 合計実行時間 | 約609秒 |
| Round Orchestrator | 約414秒 |

### R-015: 既存テストの置換方針

予定されているherdr-opsのresetは維持する。

ただし、既存テストを個別に修正・補強する作業は原則として行わない。

作業の目的は、以下に限定する。

1. 既存テストが検査している保証を把握する。
2. Owner承認済みの8つの保証との対応を整理する。
3. 8つの保証に含まれない重要な境界を特定する。
4. 必要ならコード構造の問題を別途報告する。
5. 承認された保証に対応する少数のGuardを設計する。
6. 旧テストを新しいGuardへ置換する。

既存の335テストを、同等の335テストへ書き換えてはならない。

また、8つの保証以外に存在するhook enforcementや完了判定などを、無条件に削除してはならない。

削除前に、それらが独立した契約として必要かを確認する。

---

## 9. 実装対象

今回の変更は、最小限の構成で導入する。

| コンポーネント | 変更 |
|---|---|
| Reviewer Prompt | Findingの成立条件を変更 |
| Reviewer Output | 具体的な欠陥証拠を必須化 |
| Finding Validator | テスト不足のみを根拠とするFindingを拒否 |
| Fixer Prompt | テスト追加を標準的な解決方法から除外 |
| Exploration | 既存の使い捨てテスト方針を維持 |
| Guard Admission | 既存のowner承認ルールを維持 |
| Exploration Digest | 既存分類を維持 |

新しいデータベースや複雑な状態管理システムは、今回の必須実装範囲に含めない。

---

## 10. Acceptance Criteria

以下を満たした場合、本仕様の導入を完了とする。

| ID | 検証内容 | 期待結果 |
|---|---|---|
| AC-01 | 既存コードに対して「テストが存在しない」だけの状況を与える | Bug Findingを生成しない |
| AC-02 | カバレッジが不足したコードを与える | 不足のみを根拠にテスト追加を要求しない |
| AC-03 | 実行経路が明確な欠陥を与える | 具体的な証拠を含むFindingを生成する |
| AC-04 | 到達不能な仮想状態を与える | 確定したBug Findingとして扱わない |
| AC-05 | 同一根本原因の欠陥を複数roleで発生させる | 原則として一つのFindingに統合する |
| AC-06 | 修正に使い捨てテストを使用する | 永続的なテスト追加なしに完了できる |
| AC-07 | ReviewerがFindingを生成しない | 正常なレビュー結果として受け入れる |
| AC-08 | 未承認のテスト追加が差分に含まれる | Guardとして自動採用しない |
| AC-09 | 既存Guardに違反する変更を加える | 既存acceptance条件に従って検出・処理する |
| AC-10 | Reviewerが「証拠不足」を理由に新しいテストを要求する | 不適切な要求として扱う |

これらの検証は、まず一時的な評価シナリオで行う。評価用のテストをmainへ永続化することは、本仕様の受け入れ条件としない。

---

## 11. Non-Goals

本仕様では以下を実施しない。

- テストカバレッジの最大化
- 全状態組み合わせの網羅
- 新しいテスト生成フレームワークの導入
- Guard件数の数値目標の設定
- テスト追加の完全禁止
- 既存Guardの一律削除
- 同じ欠陥の再発回数に基づくGuard自動生成
- Reviewerによるコード構造の自動リファクタリング

今回の変更は、テスト数を直接削減する仕組みではない。

**テストの追加を目的化するReviewer/Fixerループを排除する仕組みである。**

---

## 12. Reviewer System Instruction

実装時には、Reviewerへ次のルールを適用する。

```text
You are a defect-finding reviewer.

Your responsibility is to identify concrete defects in the
changed implementation, not to improve test coverage.

Report a bug only when you can identify:
- a reachable execution path,
- an actual or logically demonstrable incorrect behavior,
- the expected behavior and its authoritative basis,
- and evidence connecting the implementation to the defect.

Do not report:
- missing tests,
- insufficient test coverage,
- untested edge cases,
- hypothetical failures without a reachable path,
- suggestions to add regression tests,
- or missing defensive checks without a demonstrated violation.

Do not request new tests as a condition for resolving a finding.

When multiple manifestations share the same underlying
invariant violation and root cause, report them as one finding.

If no concrete defects are found, return zero findings.

Do not invent findings to justify the review.

Existing owner-approved acceptance requirements remain binding.
Do not create new acceptance requirements.

You may use temporary experiments to investigate suspected
defects, but their existence does not justify permanent tests.
```

---

## 13. 最終的なワークフロー

```text
Worker
  │
  ├─ 実装
  │
  ▼
Reviewer
  │
  ├─ 具体的な欠陥を探索
  │
  ├─ 欠陥なし ───────────────┐
  │                          │
  └─ 欠陥あり                │
       │                     │
       ▼                     │
     Fixer                   │
       │                     │
       ├─ 原因を分析         │
       ├─ 実装を修正         │
       ├─ 必要なら一時テスト │
       └─ 修正を検証         │
       │                     │
       ▼                     │
     再レビュー              │
       │                     │
       └─────────────────────┤
                             ▼
                    Existing Acceptance
                             │
                             ▼
                      Exploration Digest
                             │
                             ▼
                        Owner Landing
```

Guardの追加は別の経路で管理する。

```text
Approved Contract / Accepted Defect
                  │
                  ▼
          Owner Guard Decision
                  │
                  ▼
             Guard Design
                  │
                  ▼
             RED / GREEN
                  │
                  ▼
             EVIDENCE.jsonl
                  │
                  ▼
                 main
```

通常の修正フローからGuard追加へ自動的に遷移する経路は設けない。

---

### 設計上の最重要ルール

**レビューは「何が壊れているか」を問う工程であり、「何がテストされていないか」を問う工程ではない。**

テストは必要に応じて自由に利用できるが、その存在自体を成果物や改善目標としない。

これにより、実際の欠陥発見・修正から逸脱して、テストケースが自己増殖するループを防ぐ。

---

# Part 2: reply of conversation 6ad18afb

### 結論：SPEC v1.0を採用し、34,000行のテストを原則廃棄する

私の推奨は、**SPEC v1.0をリポジトリ全体の正式な方針として採用し、既存のテストスイートを廃止すること**です。

ただし、ここで区別したいものが2つあります。

- **テストスイートの廃止**：既存テストを維持・補修・拡張することをやめ、必要な保証だけを新しい小さなGuardで表現する。
- **保証そのものの廃止**：これまで守っていた不変条件を放棄する。

前者には賛成します。後者を一律に実施することには反対します。

オーナーの「いつになったら全削除するんだよ」は、単なるテスト時間の苦情ではなく、テストが開発を支える道具から、開発そのものを支配する対象になっていることへの不満だと解釈します。

その不満は、現在の数字から見ても合理的です。

- テスト約34,000行。
- herdr-opsだけで335テスト関数、約609秒。
- herdr-opsとgrill-runの結合acceptanceが約11分。
- harnessのacceptance上限は600秒。

しかも全テストが成功しているのに、時間制約によってlandingできない。

これはテストの失敗ではなく、**acceptanceの設計が失敗している状態**です。

したがって、次の方針を推奨します。

> **既存テストは削除がデフォルト。存続には、オーナーが承認した保証、独立した検証証拠、そして実行時間予算を要求する。**
>
> テストが既に存在するという事実は、存続理由にならない。

ただし、2026年10月14日に決定したchatgpt-appとherdr-opsの8保証resetは取り消しません。むしろ、その方針を全リポジトリに展開します。

重要なのは、**8保証を8ファイルや8テスト関数にする必要はない**ということです。保証は契約、Guardはその契約を検証する手段です。

---

### Q2(a)：herdr-opsの8保証外にあるテストをどう扱うか

#### 存続判断の基準

旧テストの存続を判断する際、次の順に評価します。

1. **壊れたときの被害**：データ消失、秘密情報の漏洩、別workerへの干渉、誤った完了判定、不正なlandingにつながるか。
2. **既存保証との重複**：8保証や他の承認済み契約で既に守られているか。
3. **検証可能性**：振る舞いを明確な不変条件として表現でき、少数の決定的なGuardで検査できるか。
4. **維持費**：実行時間、外部プロセス依存、壊れやすさに見合う価値があるか。

既存テストが過去に本物のバグを発見したことは、存続を検討する強い根拠です。ただし、永久保存の権利ではありません。

**以下の「残す」は、既存テストファイルを残すという意味ではなく、その保証を新しいGuardで引き継ぐという意味です。**

##### 1. Hook enforcement、version pins、environment gating

**Hook enforcement・delegation denial：残す。**

これらはherdr-opsのG8では守られません。

G8が保証するのは、briefに禁止コマンドが書かれていることだけです。実際に禁止コマンドの実行を拒絶できるかは別問題です。

したがって、独立したhooks側の契約として残します。

ただし、コマンドごとの大量のテストは不要です。共通の禁止判定と、許可されていない経路からの実行拒絶を確認する少数のGuardに置き換えます。

**Version pins：旧テストは廃止する。**

バージョンを固定する仕組み自体は維持します。

ただし、特定のバージョン文字列を確認するテストを永続的に増やす必要はありません。通常の実行時チェックで十分です。

例外は、バージョン不一致によって安全上の制約が無効になる場合です。その場合だけ、互換性が確認できない環境では実行を拒否するGuardを残します。

**Environment gating：安全境界だけ残す。**

誤った環境で破壊的操作や権限付き操作を実行しないという保証は残します。

単なるフラグのデフォルト値や組み合わせの網羅は廃止します。

##### 2. Worktree removal、external input、spawn

ここは比較的明確です。

**Safe worktree removal：残す。**

誤ったworktreeを削除する不具合は、被害が大きく、復旧できるとは限りません。

必要なのは、対象として確認されたworktreeだけを削除し、対象が曖昧なら削除しないという保証です。

**External-input preservation：残す。**

外部から渡されたファイルやディレクトリを、harnessが所有する一時生成物と誤認して消してはいけません。

これはworktree削除と同じ「所有権を確認してから破壊する」という不変条件でまとめられます。

**Shell quoting・credential exclusion：残す。**

worker起動時に、引数が意図しないシェル操作へ変換されたり、認証情報がコマンドラインや他workerの環境へ漏れたりすることは防ぐ必要があります。

ただし、旧テストの入力パターンを全部移植するのではなく、プロセス起動境界の少数のGuardに集約します。

ここは、**データ消失と秘密情報漏洩を防ぐため、削除の負担より存続の価値が高い**と判断します。

##### 3. Review fidelity、authority

このグループはかなり削れます。

**Review grammar・theme labels：原則廃止。**

ラベルの種類や文法の細かい組み合わせまで永続的に検査する必要はありません。

ただし、不正なreview結果を正常な承認として扱わないという境界は残します。

つまり、残すのは文法網羅ではなく、**解釈不能なreviewから承認を生成しない**という保証です。

**First/second left_behind escalation：最小限残す。**

未解決の指摘が存在するのに、勝手に完了扱いになることは防ぐべきです。

既存の「1回retry、次はowner」という方針に従い、未解決事項が規定回数を超えて自動処理されず、owner判断へ移ることだけを検査します。

細かい状態ごとの旧テストは廃止します。

**Row/unit admission：残す。**

認可されていないrowやunitが実行・landingの対象にならないことは、制御上の重要な保証です。

**Cross-family fixing reviewer：残す。**

独立したreviewを要求するルールなら、その権限分離が破られないことを保証します。

**One writer only：残す。**

同じ作業対象に複数writerが入ると、競合や上書きが発生します。

ここはwriterの排他性を1つの状態遷移モデルで検査すればよく、roleやstageの全組み合わせは必要ありません。

このグループは、**reviewの表現形式を捨て、実行権限と承認権限だけを残す**方針です。

##### 4. Trustworthy done、outside review

ここは、むやみに削るべきではありません。

なぜなら、harnessが最終的に提供する価値は、単にworkerを動かすことではなく、**正しく終わったものだけを完了と判定すること**だからです。

個別の推奨は次のとおりです。

- **One clean judged commit：残す。** 承認対象のcommitが特定され、実際のlanding対象と一致すること。
- **Passing acceptance：残す。** Acceptanceの失敗や未実行を成功扱いしないこと。
- **Complete related material：範囲を限定して残す。** 契約で明示された必須成果物の欠落だけを確認する。曖昧な「関連資料の完全性」の網羅は廃止。
- **Full failure output：最小限残す。** 失敗の証拠を失わないこと。CLIに全文を表示する必要はなく、完全な記録への参照があればよい。
- **Unreadable checks stop rather than pass：残す。** 読めない、判定不能、実行不能を成功へ変換しないこと。
- **argv/environment transport bounds：起動境界へ統合。** 必須のbriefや設定が切り捨てられたり、誤った形でworkerに渡されたりしないことだけを残す。入力長や表現形式の全組み合わせは廃止。

このグループも6種類の旧テスト群を保存する必要はありません。

中心になる契約は、次の一文です。

> 完了と承認は、対象の同一性、必要な成果物、独立した判定、成功したacceptanceがすべて確認できた場合に限る。確認不能な状態を成功へ昇格させない。

これに対する少数のGuardを設計する方が合理的です。

なお、過去に本物の欠陥を修正した箇所は、Guard設計の優先順位を上げます。ただし、旧テストの実装は引き継ぎません。

##### 5. Operational boundaries

ここは保持対象をさらに絞ります。

**Bounded/lossless CLI・event output：最小限残す。**

CLI表示は長さを制限してよいですが、実行結果や重要な失敗情報を失ってはいけません。

必要な情報は永続journalに残し、CLIは要約と参照先を表示する設計を推奨します。

大量出力時に情報が消失しないことを1つのGuardで確認します。表示文面の細かいテストは不要です。

**Actionable NEXT：原則廃止。**

NEXTが人間向けの案内なら、文言の正確性を永続Guardにする必要はありません。

ただし、NEXTが後続の自動実行を制御する機械的なインターフェースなら、その最小限の契約だけを残します。

現時点の情報では、独立したGuardとして保持する積極的根拠は不足しています。

**Status/question acknowledgement：残すが、G4などに統合。**

ownerの回答を保存する前に受理済みと表示してはいけません。

Statusも、実際の永続状態と矛盾してはいけません。

これは既存のowner-answer保証やterminal-state保証と一緒に検査できます。

**Journal crash recovery：残すが、独立した旧テスト群は廃止。**

これはG2、G3、G4の状態遷移・fault-injection Guardで確認します。

既存のcrash recoveryテストを何十本も残す必要はありません。

**Optional tracing：廃止。**

Tracingは補助機能です。

本体の実行結果に影響しない設計にして、細かなtracingテストを持たない方がよいです。

**Smoke-driver trust/root handling：残す。**

実プロセスを操作するsmokeが、間違ったリポジトリや信用できないパスに対して動作してはいけません。

ただし、旧`test_smoke_live.py`全体を残すのではなく、起動対象の安全性を確認する小さなGuardと、実際の`smoke_live.py`を分けます。

#### Q2(a)のまとめ

推薦した存続対象を、個別の旧テストに一対一で対応させてはいけません。

例えば、worktree削除、外部入力保護、別workerのtabを閉じないことは、すべて「所有していない対象を破壊しない」という共通原則に近いものです。

ただし、実際の制御境界が異なる場合は、必要な境界ごとに確認します。

最終的には、herdr-opsの8保証に加えて、独立した契約として残す候補は次の程度に集約できます。

- Hooksとworker起動の安全性
- 破壊的操作における所有権
- Reviewとwriterの権限分離
- Landing・完了判定の正当性
- 永続状態と失敗証拠の保存
- Live smokeの実行対象の安全性

**この6領域は、新しいherdr-opsのG9〜G14ではありません。**

それぞれの責任を持つhooks、review、landing、smokeなどの契約として管理します。

オーナーは、この6領域について保証を存続させるかを承認すればよく、335個の旧テストについて個別に判断する必要はありません。

どれかをretireする場合も、「旧テストを捨てる」のか「その振る舞いを保証対象から外す」のかを明示します。後者にはリスクの受容が伴います。

---

### Q2(b)：G2とG7は今Guardにするべきか

**はい。G2とG7は今回のresetで必ずGuardにします。**

ただし、保証を新たに追加するのではありません。既に承認されているG2とG7の検証を完成させるという意味です。

現在の4つの最小Guardのうち、

- 4.2：dispatch直後の中断とresume
- 4.7：古いreportや書きかけreportを完了とみなさない

この2つは、G2とG7を検証するための適切な出発点です。

問題は、**どの状態を重複dispatchと呼び、何を正しい完了reportと呼ぶかが未確定**なことです。

この意味を決めなければ、Guardの期待結果も決まりません。

「Guard実装中に決める」で構いませんが、意味を確定しないままテストを書き、後から都合のよい期待結果を選ぶのは避けるべきです。

私は次の定義を推奨します。

#### G2：dispatchの同一性

まず、workerの起動と、起動済みworkerへのメッセージ送信を分離します。

**Dispatchはworkerへの作業割り当て・起動を表すイベント**とします。

同一dispatchを識別する要素は次の4つです。

- Ledger/run ID
- Unit/task ID
- Worker ID
- Attempt番号

この組から一意なdispatch IDを生成し、永続化します。

そして重要なのは、**外部プロセスを起動する前にdispatchの実行意図を永続化すること**です。

これにより、起動直後にorchestratorが落ちても、resume時に同じdispatchを新規実行しない判断ができます。

一方、正当な操作は別のイベントとして区別します。

**既存workerへのreprompt**は、新しいworker dispatchではありません。同じdispatchに属する新しいmessage/turnです。

**Owner answerのreplay**は、保存済みのanswer IDを持つ同一workerへの再提示です。新しいworkerを起動する操作とは区別します。

**Retryによるworker再起動**は、新しいattempt番号を持つ別dispatchです。ただし、G5のretry上限を消費します。

ここで特に注意したいのは、外部CLIの起動結果が不明になった場合です。

例えば、プロセス起動要求を送った直後にorchestratorが終了したとします。

再開時には、workerが実際に起動したのか判断できないことがあります。

受信側の冪等化機構がなければ、この状況で「必ず作業を再開する」と「絶対に重複起動しない」を同時には保証できません。

G2が優先するのは後者です。

したがって、

> 起動済みかもしれないdispatchは、自動的に再発行しない。既存のworkerを同定できればそこへ再接続し、できなければunknownとしてowner判断へ送る。

とします。

これはchatgpt-appの「unknownを勝手に再送しない」という思想とも整合します。

##### G2のGuard

最低限、次を確認します。

1. Dispatch直後に中断してresumeしても、同じdispatch IDでworkerが二重起動しない。
2. 配送不明の状態では、新しいworkerを勝手に起動しない。
3. 既存workerへのrepromptと保存済みanswerのreplayは、dispatchとして誤って数えられない。
4. 正当なretryだけが新しいattemptを生成し、その回数がresumeをまたいで保存される。

この4条件は、独立した4ファイルを必要としません。1つの状態遷移モデルと数個のシナリオで確認できます。

#### G7：freeform reportの完了判定

ここは、**report本文の自由形式を維持しながら、完了判定に必要な構造だけを機械的に管理する**ことを推奨します。

Report本文に厳格なMarkdown文法や特定の終了文言を強制する必要はありません。

代わりに、reportの外側に最小限の管理情報を持たせます。

必要なのは、

- どのrun、unit、worker、dispatchのreportか。
- Report本文が存在し、読み取れるか。
- Workerの最終応答を受領したことが確認できるか。
- Reportが確定済みの状態で保存されているか。

です。

「final」はworkerが本文に`DONE`と書いたことではなく、orchestratorが対象workerの応答終了を観測し、reportを確定させたことを意味します。

書き込みは一時ファイルから確定ファイルへの原子的な切り替えなどで扱い、途中状態を完成品として公開しないようにします。

報告内容の質が十分かどうかは、G7では判定しません。それはreviewやacceptanceの責務です。

##### G7のGuard

最低限、次を確認します。

1. 同名でも、別runのreportは完了にならない。
2. 書き込み途中のreportは完了にならない。
3. 本文が存在しても、最終応答の確認がなければ完了にならない。
4. 正しいidentityとfinalityを持つreportだけが完了になる。

これなら、freeformを維持しながら明確な合否判定ができます。

#### 4つの最小Guardで足りるか

**4つは必要ですが、それだけでは8保証全体のacceptanceとして不十分です。**

4.2、4.4、4.6、4.7は、特に危険な中断・再開・所有権・完了判定を押さえています。

しかし、それだけではG1のworker間隔離、G3のterminal workerの再実行禁止、G5のretry回数、G8のbrief構成などが実際に検査されたとはいえません。

既存の決定では、8つの保証それぞれにacceptanceで実行されるGuardが必要です。

したがって、私の推奨は次です。

**4つのfault-injectionシナリオを中核として維持し、残る保証は可能な限り同じ状態遷移モデルや小さなcontract checkで検証する。**

Guardを8ファイルにする必要はありませんが、8保証すべてが検証されたことは示す必要があります。

G2とG7の意味を上記のように確定し、GuardがRED/GREENを示し、旧テストを削除した後のacceptanceが外部から検証された時点で、herdr-opsの旧18ファイルを削除してよいと判断します。

`smoke_live.py`は残します。

また、G2やG7の実装が複雑になりすぎる場合、テストシナリオを増やすのではなく、**dispatchの永続記録やreport確定処理を単純化することを優先**します。

---

### Q3：SPEC v1.0をリポジトリ全体に採用するか

#### 採用する。ただし、削除方針を追加する

SPEC v1.0は、基本的に採用してよいと考えます。

特に重要なのは次の原則です。

> Reviewerは実装の欠陥を探す。テスト不足を発見する役割ではない。

これは個人のCoding Agent Harnessに適しています。

レビューのたびに「追加すべきテスト」が増える仕組みは、一人で運用する環境では持続しません。テストの増加だけでなく、それらを実行する時間、壊れたテストを修正する時間、テスト自体をレビューする時間も増え続けます。

ただし、SPEC v1.0は明示的に「テスト数を直接削減する仕組みではない」と書かれています。

したがって、**SPEC v1.0の採用だけでは、34,000行の削除は決定されません。**

私は、これをv1.1として改訂し、既存テスト廃止の決定を追加することを勧めます。

##### 新しい原則：Legacy Test Sunset

**すべての既存テストは、存続理由を再審査する。**

次の条件を満たすものだけを永続的なGuardとして認めます。

1. オーナー承認済みの保証、またはオーナーが受理した実欠陥に紐づいている。
2. 具体的に何を検査するかが明確で、合否判定が可能である。
3. RED/GREENの検証証拠がある。
4. 既存Guardとの無意味な重複がない。
5. Acceptanceの時間予算に収まる。

ここで重要なのは、**旧テストがこの条件に合致しても、そのまま残すことを意味しない**点です。

旧テストは参考資料として利用し、必要な保証を新しい小さなGuardへ再設計します。

これまでのテスト構造を温存することは目的にしません。

また、実プロセス境界を確かめる承認済みlive smokeは、通常の回帰Guardとは別の必須検証として存続できます。実行環境そのものを確かめるためです。

Build、lint、型チェックなども、独立したacceptance要件として維持できます。ただし、これらを名目に旧テスト群を温存してはいけません。

**つまり、一般的な回帰テストという独立の存続カテゴリは作りません。**

存続するのは、承認された保証を検証するGuardと、明示的に必要とされた境界・ビルド検証です。

#### 21,175行の`tests/`はどうするか

**旧77ファイルは、原則として全削除する方針にします。**

ただし、現時点ではその77ファイルの契約対応が提示されていないので、すべてを安全に削除できるとまでは断定できません。

実行するのは、herdr-opsで既に行ったのと同じ、一度限りの粗いinventoryです。

調査の目的は旧テストを救出することではありません。

対象を横断して、削除によって失われる重要な保証がないかを確認することです。

そのうえで、

- 既存の承認済み保証に対応するものは、少数のGuardに置換する。
- 重大な実欠陥に対応するものは、永続的に防ぐ価値があるかオーナーが判断する。
- どちらでもないものは削除する。

という処理を行います。

旧77ファイルを個別にリファクタリングすることは禁止します。

特に、過去のテストの入力値やexpected outputを、そのまま新しいGuardへ大量移植する行為は避けます。

最終的に`tests/`というディレクトリが残るかどうかは重要ではありません。残っていても、中身は再承認された少数のGuardだけであるべきです。

実行用fixtureなどの共通資産がある場合は、それが本当に必要かを確認したうえで整理します。

#### grill-runのテストはどうするか

**3,110行と`seats/`配下の旧テストもreset対象にします。**

grill-runで残すべきなのは、全seatの動作パターンを網羅するテストではありません。

少なくとも次のような、オーケストレーションの重要な不変条件です。

- **作業の所有権と排他性**：別seatの成果物や状態を混同せず、同じ作業対象への書き込みを適切に制御する。
- **Reviewの正当性**：定められたreviewが完了し、未解決の指摘が勝手に消えない。
- **READY_TO_LANDの成立条件**：必要なrowの完了、final sweep、acceptanceが満たされない限りlanding可能にしない。
- **中断・再開の安全性**：確定済みの作業を重複実行したり、未確定の状態を確定済みに変換したりしない。

これらも現行仕様との対応を確認し、オーナーが保証として承認したものだけを採用します。

特に、seatごとに同じ性質を何度も検査する必要はありません。

例えば、6つのseatが同じdispatch制御を利用しているなら、まず共通のdispatch不変条件を検証すべきです。

各seatに本当に独立した権限境界がある場合だけ、その境界を追加で確認します。

ここでも、3,110行を2,000行に縮めるような作業は勧めません。

**旧suiteを廃止し、承認された契約だけを再実装するreset**にします。

#### その他8スキルの約3,400行

この領域は、さらに積極的に削除してよいと考えます。

理由は、すべてのスキルに恒久的な回帰テストスイートが必要なわけではないからです。

一度限りの探索、単純なスクリプト処理、変更時に容易に手動検証できる機能まで、永久にテストを抱える必要はありません。

各スキルについて一度だけ確認します。

「このスキルには、継続的に機械検査しなければならない承認済み保証があるか？」

答えがなければ、旧テストは全削除して構いません。

つまり、**Guardが0本のスキルも許容します。**

chatgpt-appのように、実アプリとの境界に関する明確な保証があるスキルは例外です。

既に決定した2ケースの実アプリE2Eや他の最小Guardは維持します。11ケースへ戻す理由はありません。

#### 誰がGuardを書けるのか

ここは明確な権限分離を設けるべきです。

**Ownerは何を守るかを決める。Agentはどう検証するかを実装できる。**

オーナー自身がGuardコードを書く必要はありません。

Guardの作成は、オーナーが承認した保証を対象とする明示的な作業として、Claude CodeやCodexのworkerに委任できます。

ただし、通常のReviewer/Fixerフローから、自動的にGuard作成へ遷移させません。

具体的には次のようにします。

**Reviewer**

実際に到達可能な欠陥を報告します。

承認済み契約の違反を指摘することもできます。

しかし「テストを追加してください」というFindingは提出できません。

新しい保証が必要だと考えた場合は、Findingではなく、オーナー判断を要する提案として分離します。

**Fixer**

実装修正と、その正しさの確認を行います。

検証用テストは自由に生成できますが、未承認のものをmainへ追加しません。

通常の修正タスクでは、永続Guardの作成を行いません。

**Guardを委任されたworker**

承認済み契約に基づいてGuardを実装します。

同じ保証を既存Guardで検査できるなら、新しいGuardを増やしません。

新しい保証の追加や、保証範囲の拡大を独自判断で行ってはいけません。

**Independent verifier**

GuardのRED/GREEN証拠、実行結果、acceptanceへの登録を確認します。

特にresetでは、旧テストを削除した変更自身のチェック結果だけで成功を認定しません。

切り替え後のacceptanceを、その変更の外側から確認します。

この役割分離は、毎回新しいエージェントを起動するという意味ではありません。既存のworkerを明示的なGuard実装タスクに割り当てれば十分です。

##### RED/GREENはどう扱うか

RED/GREENは保持します。

ただし、既に正しく実装されている契約に対する新規Guardでは、実欠陥のある過去のcommitが存在しない場合があります。

その場合は、制御されたfault injectionや一時的なmutationによって契約違反を作り、Guardが実際に検出できることを示せるようにします。

重要なのは、Guardが本当の違反を識別して失敗することです。単に失敗するだけのダミーテストは証拠になりません。

また、`EVIDENCE.jsonl`に成功と書かれていても、それだけでは不十分です。

Landing acceptanceは、登録された全Guardが実際に収集・実行され、passしたことを確認する必要があります。

Skipped、xfailed、deselected、未収集は成功ではありません。

---

### Acceptanceの10分制限をどう適用するか

ここは今回、明確に強化すべき部分です。

**600秒は目標値ではなく、acceptance全体のハード上限です。**

Guardを設計する際、個別の実行時間だけでなく、landing時に要求されるすべての検証を合算して評価します。

600秒には以下を含めます。

- Guardの収集・実行
- 必須のlive smokeや実アプリE2E
- テスト環境の準備と後片付け
- Acceptance結果の集約と証拠確認
- 必須処理内のretry

「各テストは10分以内だから問題ない」という解釈は認めません。

##### 私なら420秒を設計目標にする

ハード上限は600秒ですが、実際には**通常のlanding acceptanceを420秒以内に収める**ことを目標にします。

残り180秒は、外部プロセスの起動や負荷変動に対する余裕です。

特にchatgpt-appには、承認済みの2ケースE2Eがあります。

これは実アプリに対する重要な境界検証なので残します。測定済みの約2〜3分を前提に、残りの予算で他の必須検証を実行できるように設計します。

herdr-opsの`smoke_live.py`も同様です。

これらを削除して時間だけを達成することは勧めません。

一方、同じ保証を調べる数百の旧テストを削除することには、強く賛成します。

##### Acceptanceの実行対象も整理する

毎回、リポジトリに存在するすべての検証を無条件に実行する必要はありません。

私は次の区別を推奨します。

**常時必須**

harness全体の安全性やlandingの正当性に関する、小さく高速なGuard。

**変更対象に応じて必須**

変更されたスキル、共有ライブラリ、実行境界に関係するGuardとlive smoke。

例えばchatgpt-app本体やその送信境界の変更では、承認済みの2ケースE2Eをlanding acceptanceで実行します。

無関係なスキルの変更にまで、すべての実アプリE2Eを追加する必要はありません。ただし、既存のオーナー承認が常時実行を要求している場合は、その条件を明示的に変更するまで維持します。

依存関係を追跡できない共通部分の変更については、影響する保証を省略してはいけません。

##### 制限を超えた場合

次の扱いを推奨します。

1. 重複する検証を排除し、共通化・高速化する。
2. 保証の粒度が過剰なら、オーナーが契約の必要性を再判断する。
3. それでも600秒に収まらなければ、landingを保留する。

時間切れになったGuardを自動的にskipすることは禁止します。

必須Guardをacceptanceから外して、代わりに任意の「deep test」へ移すことも、オーナーの明示的な契約変更なしには認めません。

**10分制限は、Guardの新規追加時にも適用する予算制約**です。

新しいGuardを追加するworkerは、そのGuard単体の正しさだけでなく、既存の必須検証と合わせて時間予算に収まることを確認します。

これによって、テストが再び際限なく増えることを防ぎます。

---

### SPEC v1.0で変更すべき箇所

今回の事実を踏まえると、私は少なくとも7点を変更します。

##### 変更1：R-010のGuard承認と実装権限を明確化する

現行SPECは、Guard追加にownerの承認が必要だとしています。

方向性は正しいですが、「誰が書くのか」が曖昧です。

次のように明確化します。

> Ownerは保証を承認する。Ownerまたは明示的に委任されたworkerが、その保証に対するGuardを実装できる。
>
> 通常のReviewer/Fixerは独自判断で永続Guardを追加できない。
>
> Guardの修正が既存保証の範囲を拡大する場合は、再度owner承認を要する。

これにより、すべてのテストコードをowner自身が管理する必要はなくなります。

##### 変更2：R-012のRED/GREEN要件に検証方法を追加する

既存のR-012は基本的に維持します。

ただし、既に正しく実装されている保証にGuardを設計する場合、制御されたfault injectionやmutationによるREDも認めると明示します。

そして、次を追加します。

> EVIDENCEへの記録はGuard成功の十分条件ではない。
>
> Acceptanceは承認済みGuardが収集され、実行され、成功したことを独立して確認する。
>
> 未収集、skip、xfail、deselectは成功として扱わない。

今回のreset設計にある重要なルールなので、リポジトリ全体のSPECに昇格させます。

##### 変更3：R-002に「承認済みGuardの未実行」を明確な例外として追加する

「テストが存在しないことはBug Findingではない」という原則は維持します。

ただし、承認済みの必須Guardが削除・未収集・無効化された場合、それは単なるテスト不足ではありません。

**既存acceptance契約への違反**です。

この区別を明記します。

Reviewerが勝手に新しい検証条件を作ることは禁止しつつ、既存の必須検証を消しても問題ないという抜け道は作りません。

##### 変更4：R-015をrepository-wide resetに拡張する

現行R-015はherdr-opsを中心に書かれています。

今回の方針では、リポジトリ全体に適用する必要があります。

特に次を追加します。

> 旧テストの存続はデフォルトで認めない。
>
> 各領域で一度だけ粗いinventoryを実施し、承認済み契約に必要なGuardへ置換する。
>
> 旧テストの網羅性、ファイル構造、ケース数を保存する義務はない。
>
> 重要な契約を引き継ぐかretireするかはownerが決定する。

なお、既存の重要なGuardに証拠が不足している場合は、即座にその保証を捨てるのではなく、必要な検証証拠を取得してから旧suiteを削除します。

##### 変更5：R-014へ時間予算を追加する

現行のR-014は、ReviewとAcceptanceの分離を規定しています。

そこに、次のルールを追加します。

> Landing acceptanceの実行時間上限は600秒とする。
>
> すべての必須検証を含む単一のwall-clock予算として扱う。
>
> 時間超過、必須検証の未実行、検証不能はacceptance失敗とする。
>
> 時間制限を回避するために必須Guardを暗黙に省略してはならない。

これにより、既存の10分制限をGuard admissionにも結びつけます。

##### 変更6：R-001に「契約外の重要な問題」の扱いを明記する

テストを削除していくと、現行の保証一覧には含まれていない問題をReviewerが見つける可能性があります。

その場合でも、実際の欠陥であればBug Findingとして報告できます。

**保証一覧は、Reviewerが発見してよい欠陥の上限ではありません。**

ただし、期待される振る舞いが未確定の場合は、従来どおりUndecided Specificationとして報告します。

ここを明確にしておくと、Guardを減らすことがReviewの視野を狭めることにつながりません。

##### 変更7：Acceptance Criteriaへresetと時間予算の検証を追加する

現行AC-01〜AC-10は維持します。

そのうえで、追加の受け入れ条件を設定します。

**AC-11：** 承認済みGuardが収集されない場合、acceptanceは失敗する。

**AC-12：** 未承認の永続テストが追加された場合、通常の修正として自動採用されない。

**AC-13：** 必須Guardがskip・xfail・deselectされた場合、acceptanceは成功しない。

**AC-14：** Landing acceptanceが600秒の上限を超えた場合、成功として扱わない。

**AC-15：** 旧suiteの削除後も、存続が承認された保証と必須の境界検証が実行される。

**AC-16：** 旧suiteから新Guardへの切り替えは、reset作業の外側から検証される。

この6つを追加すれば、SPEC v1.1は単なるReviewer改善ではなく、テスト膨張の再発防止と既存suiteの廃止を実現する方針になります。

---

### 実際に何から進めるべきか

私は次の順序を推奨します。

##### 第1段階：SPEC v1.1を採用し、テストの増殖を止める

最初に、通常のReviewer/Fixerによる永続テストの追加を禁止します。

新しいGuardはowner承認を必要とします。

この段階では旧テストの削除が終わっていなくても構いません。

**まず、これ以上増えない状態を確立します。**

##### 第2段階：herdr-ops resetを完了する

今回提示したQ2(a)の存続判断と、Q2(b)のG2/G7の意味を確定します。

新しいGuardを実装し、RED/GREENを確認します。

`smoke_live.py`を残して、旧18ファイルを削除します。

この段階では、335個の旧テストを新しいテストに一つずつ置き換えることを明確に禁止します。

##### 第3段階：11分のacceptanceを置換する

herdr-opsとgrill-runの結合acceptanceを、承認済みのGuardに基づく構成へ切り替えます。

grill-runの旧suiteが時間予算を圧迫するなら、同じreset方針で整理します。

旧テストを外して単に短くするのではなく、存続が必要な保証が実行されていることを確認します。

切り替えを外部から検証したうえで、600秒以内に完了することを確認します。

##### 第4段階：リポジトリ全体の旧テストを削除する

残りの`tests/`、grill-run、その他のskillsについて一度限りのinventoryを実施します。

承認されたGuardへの置換と旧suite削除を領域単位で進めます。

ここで、旧テストを参考にした新しい網羅テスト群の作成は認めません。

目的は、**34,000行のテストを別の34,000行に置き換えることではない**からです。

各領域の削除コミットは、新しいacceptanceの実行結果とセットで判断します。

---

### 最終的な推奨決定

オーナーに提示するなら、私は次の決定文にします。

> **Decision：Evidence-Driven ReviewおよびLegacy Test Sunsetを採用する。**
>
> 1. 既存テストスイートは原則廃止する。
> 2. 永続的なGuardは、ownerが承認した保証または受理した実欠陥に基づくものに限定する。
> 3. Guardの実装はagentに委任してよいが、通常のReviewer/Fixerが独自判断で追加してはならない。
> 4. GuardにはRED/GREENの証拠を要求し、acceptanceでの実行と成功を確認する。
> 5. 必須のlive smokeと独立したbuild等の検証は、明示的なacceptance要件として維持できる。
> 6. 既存のchatgpt-appおよびherdr-opsの8保証resetは維持する。重要な保証を追加で存続させる場合は、既存保証と区別してownerが承認する。
> 7. Landing acceptanceは、必須検証すべてを含めて600秒以内とする。
> 8. テストが存在しないこと自体をBug Findingにしてはならない。

#### 最後に、一点だけ設計思想として強調したい

今回の問題を解決するために、私は「適切なテスト数は何個か」という議論を始めるべきではないと考えます。

その問いを立てると、またテストの数を最適化する作業が始まってしまいます。

重要なのは、**どの振る舞いを継続的に保証する責任があるか**です。

保証する責任がなければ、テストを残す理由はありません。

保証する責任があっても、100個のテストが必要とは限りません。1つの状態遷移モデルで十分な場合があります。

そして、探索時に発見した欠陥をその場で修正できたなら、使った検証コードを永久保存する義務もありません。

これまでのharnessは、Reviewerが見つけた不安をテストという形で蓄積してきたように見えます。

今後は、Reviewerが具体的な欠陥を発見し、Fixerが修正し、オーナーが本当に守り続けたい振る舞いだけをGuardとして残す。

その運用へ変更するのがよいと思います。

**目指すのは「テストが少ないharness」ではなく、「テストの維持そのものが仕事にならないharness」です。**

そのために、今回の34,000行は積極的に削除対象として扱ってよい。ただし、既に決めた8保証と、破壊的操作・権限・誤完了判定のような重要な契約まで、旧テストと一緒に捨てないことを推奨します。

#### Open questions

1. Callers outside my owned paths: `skills/grill-run/scripts/external.py` treats any non-zero send exit as a hole, so it now loses an issued but unsettled conversation (exit 11). It also calls `client.fetch_command(conv)` with no `--timeout`, so its fetch would poll for up to 1200 s, with only its own subprocess timeout to stop it sooner. Should a successor row adapt external.py: add a `timeout` argument to `fetch_command`, and fetch after exit 11?
2. SKILL.md says a change to how a prompt is checked is done only when the real-app e2e passes. I did not run it: it opens two conversations, which the brief forbids. Should it run before landing?
3. Removing the attestation resend means a challenged send now ends with exit 1 and no second try. Confirm that this reading of "no automatic resend anywhere" is wanted.
4. It is still not measured whether the graph can be read mid-reply. `stored_prompt` does not require `current_node` to be a leaf, but the only real conversation it has read so far (6ad18afb) was already settled.
