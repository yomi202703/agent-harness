# 段 5 [族F] 再現機構 ── 実装 plan

spec: `_dev/plan/full-overwrite-catchup.md` 節 5 (行 228-244)。
対象は段 3-4 で作った lane 状態機械 (開設 → 作業 → receipt → 統合)。
前段の決定: `d-ah-20260805-008` (lane の存在は git ref から読む)、
`d-ah-20260805-012` (並列の門。未検証のまま残した「lane A の attestation が
生きているうちに lane B を merge する」経路を、この段で払う)、
`d-ah-20260805-013` (門を enforcement と記録してよい条件)。

## 骨格

```structure
│ harness/farm/sim/  ── 実 I/O を持たない。非決定性は全部 seed から入れる
│   │
│   ├─ model.py      lane 生涯を純関数の状態遷移として持つ
│   │    World(lanes, refs, attest, merged, consumed, clocks, journal)
│   │    step(world, event) -> World
│   │      Integrate は integrate.gather_issues の 6 検査を同じ順で写す
│   │      BareMerge は hookcheck.check_commit + attest.consume を写す
│   │      拒否は例外ではなく journal 行。world は journal 以外不変
│   │
│   ├─ faults.py     seed → 事象列。random.Random(seed) だけを使う
│   │    process 死 / receipt 書きかけ / 契約途中書換え
│   │    / mint と merge の間の crash / 時計ずれ (mint 側と consume 側が別時計)
│   │    / lane 2 本並行 (d-012 が未検証で残した経路)
│   │
│   ├─ invariants.py 純述語 7 本。World -> str | None (None が合格)
│   │    I1 registry anchor の無い lane は存在しない
│   │    I2 acceptance を全部覆う receipt 無しに merge されない
│   │    I3 attestation を消費せずに lane commit が merge されない
│   │    I4 同じ attestation が 2 回消費されない
│   │    I5 crash→restart 後、開いている lane 集合が ref store から復元される
│   │    I6 mint した統合 run の外へ attestation が生き残らない
│   │    I7 時計ずれがあっても TTL を超えて有効にならない
│   │
│   ├─ runner.py     seed 列を回す → 反例 → 最小化 → issue 本文
│   │    exit 0 = 全 seed 合格 / exit 1 = 反例あり
│   │
│   └─ differential.py
│        最小化した事象列を temp の実 git repo で再演し、
│        実 integrate.py / attest.py / hookcheck.py が同じ結末に至るか見る
└──────── これが無いと「模型と実装のどちらが間違いか」を言えない。
          再演できない反例は bug ではなく model 不一致として報告する
```

## 全域制約

段 4 の plan から持ち越す。ここは変わっていない。

- test は `unittest.TestCase` の class。free function は canonical runner
  (`python3 -m unittest discover -s tests`) が黙って 0 件収集する。
- commit は pathspec 明示。`git add -A` 禁止 ── 最上位 `_dev/` は untracked だが
  gitignore されておらず、別 session の生きた file がある。
- 落ちた検査は全部出す。最初の 1 件で止めない。
- 数字を報告に使うなら、その数字を出した命令も報告に書く。
- lane の列挙は ref store から。作業ツリーの `lanes.jsonl` から読まない。
  model の `World.refs` がこの ref store に当たる。`World.lanes` は registry では
  なく実体の台帳であり、lane の存在判定に registry を使ってはならない。

この段だけの制約:

- `harness/farm/sim/` は実 I/O を持たない。`open()`、`subprocess`、`time.time()`、
  `os` を import しない。唯一の例外は `differential.py` で、ここだけは実 repo を
  触る (だから file を分けてある)。
- 時刻は `World.mint_clock` / `World.consume_clock` の float。壁時計を読まない。
- `random` は `faults.py` の中で `random.Random(seed)` として だけ 使う。
  module 級の `random.random()` は禁止。再現しなくなる。
- 模型は実装を「写す」のであって「直す」のではない。実 code に穴があるなら
  模型にも同じ穴が要る。穴を模型で塞ぐと sim は何も見つけない。
  実 code と違う判定を書いたら、それは fix ではなく model 不一致であり報告する。

## 既に疑っている 2 件 (sim の感度試験を兼ねる)

一次資料を読んで見えている穴。sim がこれを独立に再発見できなければ、
sim の感度が足りないということ。塞ぐのは段 5 の仕事ではない ── 見つけるのが仕事。

- `harness/farm/attest.py` の `consume`: `now - minted > ttl` は minted が未来だと
  負になるので、mint 側の時計が進んでいる attestation は永久に古くならない。→ I7
- `harness/farm/integrate.py` の `main`: mint してから merge する。その間で落ちると
  300 秒生きた持参人型の token が残り、素の `git merge` がそれを使える。→ I6

## task 1: 純核 (model / faults / invariants)

file:
- 新設 `harness/farm/sim/__init__.py` (空)
- 新設 `harness/farm/sim/model.py`
- 新設 `harness/farm/sim/faults.py`
- 新設 `harness/farm/sim/invariants.py`
- 新設 `tests/test_farm_sim_model.py`
- 新設 `tests/test_farm_sim_invariants.py`

task 2 が下の署名にそのまま依存する。名前と型を変えないこと。変える必要が
出たら実装を曲げずに報告する。

```python
# model.py
@dataclass(frozen=True)
class Receipt:
    name: str
    argv: tuple[str, ...]
    exit: int
    tree: str
    complete: bool          # False = 書きかけ。json として読めない扱い

@dataclass(frozen=True)
class Lane:
    name: str
    phase: str              # "open" | "worked" | "receipted" | "merged" | "dead"
    anchor_sha: str         # 開設時に registry へ固定した契約 hash
    contract_sha: str       # 「今」の契約 hash。RewriteContract で動く
    acceptance: tuple[str, ...]
    tree: str               # head tree id (模型なので合成文字列で良い)
    head: str               # head commit id (同上)
    receipts: tuple[Receipt, ...]
    owned: tuple[str, ...]  # owned_paths glob
    touched: tuple[str, ...]# この lane が実際に触った path
    dirty: bool             # worktree が汚れているか

@dataclass(frozen=True)
class World:
    lanes: Mapping[str, Lane]
    refs: frozenset[str]            # "lane/<name>" の集合。ref store
    attest: Mapping[str, float]     # commit -> minted_at
    merged: tuple[str, ...]         # main に入った commit、順序つき
    consumed: tuple[str, ...]       # 消費した attestation の commit、順序つき
    mint_clock: float
    consume_clock: float
    journal: tuple[str, ...]
    in_flight: str | None           # 落ちた統合の途中相 (None か "minted")

def initial() -> World
def step(world: World, event: Event) -> World
```

事象 (すべて frozen dataclass、`Event` は Union alias):

- `OpenLane(name, acceptance, contract_sha, owned)`
- `Work(name, tree, head, touched, dirty)`
- `WriteReceipt(name, acceptance_name, exit, tree, complete)`
- `RewriteContract(name, new_sha)`
- `Integrate(name, crash_after)` ── `crash_after` は `None` か `"mint"`
- `BareMerge(commit)` ── 統合 script を通さない素の merge。hook だけが見る
- `Crash()` ── 実行中の作業を捨てる。ref store と attest file は残る
- `Restart()` ── 作業ツリー由来の状態を捨て、ref store から lane を組み直す
- `AdvanceClock(mint_delta, consume_delta)` ── 別々に進むので時計ずれが出る

`step` の要点。ここが実装の写しであることが全部の前提:

- `Integrate` は `harness/farm/integrate.py:gather_issues` の 6 検査を同じ順で
  すべて評価し、落ちたものを全部 journal に書く。1 件でも落ちたら merge しない。
  (a) worktree clean (b) 契約 hash が anchor と一致 (c) 触った path が owned の内側
  (d) acceptance ごとに exit 0・argv 一致・tree 一致の receipt がある
  (e) 統合先が commit id (f) fix commit に test がある
  全部通ったら `attest[head] = mint_clock` を書き、`crash_after == "mint"` なら
  そこで止めて `in_flight = "minted"` にする。そうでなければ merge へ進み、
  hook 経由の consume を通す。
- `BareMerge` と `Integrate` の merge 段は同じ consume 経路を通る。
  consume は `attest.py` の写し: 存在確認 → `consume_clock - minted > TTL_SECONDS`
  なら stale → 通ったら `attest` から消して `consumed` に積む。
  `TTL_SECONDS = 300` は `attest.py` から取る。ここで実装を直さないこと。
- `Restart` は `lanes` を `refs` から組み直す。ref にある lane は残り、
  ref に無い lane は消える。receipts と dirty は作業ツリー由来なので捨てる。
  `attest` は `_dev/` の file なので残る (ここが I6 の効く場所)。

`faults.py`:

```python
def events(seed: int, steps: int = 40) -> list[Event]
```

`random.Random(seed)` だけで事象列を作る。満たすこと:

- lane を最大 2 本まで開ける。1 本だけの列も出す。
  2 本開いた状態で片方を merge する列を必ず出せること (d-012 の未検証経路)。
- 上の 5 種の非決定性がそれぞれ「出うる」こと。seed 空間全体で出ればよく、
  1 seed に全部詰めなくてよい。
- 生成した列は `step` に食わせて例外を出さないこと。ありえない事象
  (存在しない lane への `Work` など) は生成しないか、`step` が journal に
  拒否を書いて素通りすること。例外で落とさない。

test (`tests/test_farm_sim_model.py`): 同じ seed が同じ列を出すこと、
`step` が入力 World を変異させないこと (frozen なので構造的にも確認)、
6 検査それぞれが単独で merge を止めること。
test (`tests/test_farm_sim_invariants.py`): 各不変条件について、
それを破る World を手で組んで述語が違反を返すこと、
正常な World で 7 本とも None を返すこと。

`invariants.py`:

```python
INVARIANTS: dict[str, Callable[[World], str | None]]   # "I1".."I7"
def check(world: World) -> list[tuple[str, str]]        # (id, detail) を全部返す
```

`check` は最初の違反で止めない。全部返す。

## task 2: 走行機構 (runner / differential)

file:
- 新設 `harness/farm/sim/runner.py`
- 新設 `harness/farm/sim/differential.py`
- 新設 `tests/test_farm_sim_runner.py`
- 新設 `tests/test_farm_sim_differential.py`

task 1 の署名を上からそのまま読む。task 1 の file は触らない。

`runner.py`:

```python
@dataclass(frozen=True)
class Counterexample:
    seed: int
    invariant: str
    detail: str
    events: list          # 最小化後
    step_index: int

def run_seed(seed: int, steps: int = 40) -> Counterexample | None
def minimize(seed: int, events: list) -> list
def issue_body(ce: Counterexample) -> str
def main(argv: list[str]) -> int
```

- `run_seed` は 1 事象進めるごとに `invariants.check` を回す。違反が出た時点で
  止め、そこまでの事象列を返す。違反を「全部」返すのは `check` の役目で、
  `run_seed` は最初に違反が出た地点で止めてよい (最小化のため)。
- `minimize` は delta debugging。事象を 1 つずつ落として、同じ不変条件が
  同じように破れるなら落としたままにする。実 I/O が無いので何百回回しても安い。
  最小化後の列でも違反が再現することを返す前に必ず確認する。
- `issue_body` は seed と再現命令を必ず含む。再現命令はそのまま貼って動く形:
  `python3 -m harness.farm.sim.runner --seed <n>`。事象列も本文に入れる。
- `main(argv)`: `--seeds a,b,c` (既定は下の固定列) と `--random N` (既定 1)、
  `--issue-out PATH`、`--repo PATH` (differential 用)。
  固定 seed 列は `1,2,3,5,8,13,21,34,55,89` を既定にする (根拠は特に無い。
  固定であることだけが要件なので、決め打ちであることを docstring に書く)。
  乱数 seed は `random.Random()` から引き、必ず本文に出す ── 出さなければ
  再現できず、この段の意味が無くなる。
  反例が 1 件でもあれば exit 1、issue 本文を `--issue-out` に書く。
  無ければ exit 0 で何も書かない。

`differential.py`:

```python
def replay(events: list, repo: Path) -> str
```

- 実 git repo を `repo` 配下の temp に作り、事象列を実物で再演する:
  実 lane branch を切り、実 receipt を `_dev/farm/receipts/<lane>/` に書き、
  実 `harness/farm/integrate.py` を呼び、実 `attest.py` の mint/consume を通し、
  実 `hookcheck.py` に merge を判定させる。
- 戻り値は 3 種のいずれかで始まる文字列:
  `reproduced: <何が起きたか>` / `not-reproduced: <実物はこう振る舞った>` /
  `cannot-replay: <なぜ再演できないか>`。
- 再演できない事象 (模型にしか無い抽象) がある場合は、その事象名を挙げて
  `cannot-replay` を返す。無理に近似しない。近似した再演は反例の証拠にならない。
- `runner.main` は `--repo` が与えられた時だけ `replay` を呼び、結果を issue 本文に
  追記する。呼べない時は「差分再演していない」と本文に明記する。黙って省かない。

test (`tests/test_farm_sim_runner.py`): 最小化が違反を保つこと、
issue 本文に seed と再現命令が入ること、反例なしで exit 0 になること。
test (`tests/test_farm_sim_differential.py`): 実 temp repo で
`reproduced` を返す列が 1 本あること。git が無い環境では skip ではなく
`cannot-replay` を返すことを確認する。

## 違反 demo

`_dev/demo/stage5-violation.log` に追記する。

1. 不変条件を 1 つわざと破る変更を入れる。破るのは model 側ではなく
   実装の写しの側 ── 例えば `step` の `Integrate` から receipt 検査を落とす。
   sim を回して I2 の反例が seed つきで出ることを示す。変更は戻す。
2. 上で戻したあと、素の sim を固定 seed 列 + 乱数 1 本で回す。
   I6 と I7 が出るかどうかを、出ても出なくてもそのまま記録する。
   出なければ「sim の感度が足りない」と書く。出たことにしない。
3. `gh issue create` で反例を 1 件、実際に origin へ起票する。
   起票した issue 番号と URL を log に書く。本文に seed と再現命令が
   入っていることを、起票後の issue 本文から確認して log に貼る。

## 完了条件

- `python3 -m unittest discover -s tests` が green。件数と、それを出した命令を報告に書く。
- 上の demo 3 件が log に揃っている。
- 判別: 新設 test file を変更前の tree に対して回して落ちること。
  段 4 でやったのと同じ ── 門を外したら門の test が落ちることを示す。
- 決定 unit は main loop 側で書く。実装側は書かない。
  `d-ah-20260805-013` の規則により、この段が門を出すなら
  「実際に落ちた記録」を confirmation に持つか、持たないと明記する。
  sim は門ではなく計測器なので、ここでの「落ちた記録」は
  起票された実 issue にあたる。
