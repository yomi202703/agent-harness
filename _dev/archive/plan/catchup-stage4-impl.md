# 段 4 [族E] 並列の構造 ── 実装 plan

spec: `_dev/plan/full-overwrite-catchup.md` 節 4。
前段の決定: `d-ah-20260805-008` (lane の存在は git ref から読む)、
`d-ah-20260805-009` (門の形と fail 方向)。

## 骨格

```structure
│ open_lane.py ── farm 側の唯一の chokepoint
│   │
│   ├─ collision_check.check(new, existing, dirty, live_cwds) : 純関数
│   │    (a) owned_paths が既存 lane と交差        → halt
│   │    (b) dirty file ∩ owned_paths が非空        → halt
│   │    (c) 生きた process の cwd が sibling worktree → halt
│   │    (d) idle な sibling branch の同一 file      → warn (通す)
│   │
│   ├─ fan-out 上限 4 ── 同時に開いている lane が 4 本なら 5 本目を halt
│   ├─ --independent-of ── 既存 lane を全部名指ししていなければ halt
│   │
│   └─ 全部通ってから registry 追記 → worktree 作成
│        (現状は registry を先に書くので、halt 時に entry が残る)
│
│ spawn 側 ── clean fork
│   └─ PreToolUse gate。matcher が spawn tool を捕まえられるかは未確認
└──── 捕まえられない場合は実装せず clean negative を返す (禁止: 手順文への退避)
```

## 全域制約

- lane の列挙は `harness/farm/hookcheck.py` の `lane_refs(root)` を使う。
  作業ツリーの `lanes.jsonl` から lane 名を読まない。`git reset --hard` が
  作業ツリーの registry を巻き戻して門が黙って空振りした前例がある
  (`d-ah-20260805-008`)。registry は「壊れていたら拒否」にだけ使う。
- 契約が読めない既存 lane は halt。交差が無いことを証明できないので通せない。
- 落ちた検査は全部出す。最初の 1 件で止めない (段 3 の `integrate.py` と同じ)。
- test は `unittest.TestCase` の class。free function は canonical runner が
  黙って 0 件収集する。
- commit は pathspec 明示。`git add -A` 禁止 ── 最上位 `_dev/` は untracked だが
  gitignore されておらず、別 session の生きた file がある。
- 数字を報告に使うなら、その数字を出した命令も報告に書く。

## task 1: collision_check.py (純関数)

`harness/farm/collision_check.py`。I/O を持たない。呼び手が集めた材料だけを見る。

- `Finding(check: str, severity: str, detail: str)`、severity は `halt` / `warn`
- `check(new, existing, dirty, live_cwds) -> list[Finding]`
- glob の交差判定は `harness/farm/scope.py` の translation を再利用する。
  2 個目の glob 実装を持たない。
- (d) は「同じ file を owned に持つが worktree に生きた process が無い sibling」。
  (c) と同じ材料から出るので、(c) が halt を出した lane は (d) を出さない。

test は `tests/test_farm_collision_check.py`。純関数なので temp repo は要らない。

## task 2: open_lane.py への前置

- `--independent-of LANE [LANE ...]` を必須にする。現に開いている lane を
  全部名指ししていなければ halt し、欠けている lane 名を出す。
  「並列にできそうか」ではなく「独立の証拠があるか」に反転させるのがこの引数の役目。
- 同時に開いている lane が 4 本なら 5 本目を halt。
- 検査は registry 追記より前。現状は追記が先で、halt すると entry が残る。
- dirty は `git status --porcelain --untracked-files=all`。
  live_cwds の取得手段は実装者判断。取れない環境では (c) を warn に落とし、
  「(c) を判定できなかった」と明示して通す。黙って通さない。

test は `tests/test_farm_open_lane.py` (無ければ新設)。実 temp repo。

## task 3: clean fork の門 (先に可否を確かめる)

子への prompt は task 文 + 契約 file の path のみ。親履歴の同梱は理由 1 行つきの
opt-in。これを PreToolUse で機械化できるか。

先に確かめること: `harness/config/hooks.toml` の matcher が subagent 起動 tool を
捕まえられるか。`harness/hooks/exec_guard.py` と `obs_budget.py` の宣言と、
matcher がどう解決されるかを読む。

- 捕まえられる → `harness/hooks/clean_fork.py` を obs_budget と同じ形で置く。
  prompt に理由行が無いまま閾値を超える文字数を積んでいたら exit 2。
  閾値は決め打ちで良いが、根拠を docstring に書く。fail 方向は obs_budget と同じ
  (判定材料が読めなければ通す)。
- 捕まえられない → 実装しない。何を読んで捕まえられないと判断したかを報告する。
  skill の手順文に退避させない。段 3 で「使うことになっている script」は
  enforcement ではないと決めてある。

## 違反 demo

`_dev/demo/stage4-violation.log` に追記。1 検査 1 件。

- 同一 path を owned に持つ契約 2 枚で lane 2 本 → (a) halt
- dirty を残して lane 開設 → (b) halt
- sibling worktree に生きた process → (c) halt
- idle sibling の同一 file → (d) warn で通る
- `--independent-of` に既存 lane が欠けている → halt
- lane 5 本目 → halt
- 通るべき経路 → 通る

halt した時に registry entry と worktree が残っていないことも log に出す。

## 完了条件

`python3 -m unittest discover -s tests` が green。件数を報告に書く。
決定 unit は main loop 側で書く。実装側は書かない。
