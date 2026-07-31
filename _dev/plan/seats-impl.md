# seats Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 進行中の作業に grok の席を並列で貼り、席ごとに非対称な brief と道具を与えて所見を集め、main が ranker として選別する skill を出す。

**Architecture:** 4 つの小さな script と 2 枚の reference。`catalog.py` が `reference/seats.md` の席定義を読んで検証する(withhold 欄が空の席を機械的に弾くのがこの層の仕事)。`plan.py` が選ばれた席の組を上限と権限の規則に当てる。`opus.py` が非 grok 席の launcher。`dispatch.py` が並列に配って席ごとの JSON を落とす。grok 側の launcher は書かず、`skills/arena/scripts/worker.py` の `run_worker` を import する。

**Tech Stack:** Python 3.14, 標準ライブラリのみ(re, json, os, subprocess, dataclasses, concurrent.futures, argparse), pytest。

## Global Constraints

- 設計は `_dev/plan/seats-design.md`(commit 2641788)。この計画はそこに書かれた形だけを実装する。
- grok 席は `skills/arena/scripts/worker.py` の `run_worker` を import して使う。`worker.py` は変更しない。arena が現在の唯一の呼び手であり、runtime 軸を共有モジュールに入れると arena が求めていない分岐を継承する。
- 検査席の上限 12、書く席の上限 3。別枠で数える。上限は定数として持ち、プロンプトの願いにしない。
- 深さ 0。席は席を立てられない。
- 既定の権限は read。write は opt-in で、git repo でなければ選べない。
- 死んだ席は穴として報告し、再実行しない。`run_worker` の resume は同一セッションの継続なのでこれに当たらない。
- 席の複製は readonly では禁止、write では競作として許す。この非対称を `plan.py` が持つ。
- 全席の出力スキーマに `findings` と、空を安く返すための経路を必ず持たせる。
- house の script 慣例に従う: shebang、用途を書いた module docstring、argparse の subcommand、標準ライブラリのみ。
- 秘密・PII・実業務データを commit しない。`reference/opus-json.md` に実測 envelope を貼るときは値を伏せる。

## Files

| Path | Role |
|------|------|
| `skills/seats/SKILL.md` | main が従う手順。席の選び方、brief の書き方、選別の規則 |
| `skills/seats/reference/seats.md` | 席カタログ。散文 + 機械可読な ```seat fence |
| `skills/seats/reference/opus-json.md` | claude CLI の envelope 実測記録 |
| `skills/seats/scripts/catalog.py` | 席カタログの解析と検証 |
| `skills/seats/scripts/plan.py` | 選ばれた席の組を上限・権限規則に当てる |
| `skills/seats/scripts/opus.py` | 非 grok 席の launcher。`WorkerResult` 互換を返す |
| `skills/seats/scripts/dispatch.py` | 並列配布、席ごと JSON 永続化、表の出力 |
| `skills/seats/scripts/tests/conftest.py` | scripts を sys.path に載せる |
| `skills/seats/scripts/tests/test_catalog.py` | Task 1 |
| `skills/seats/scripts/tests/test_plan.py` | Task 2 |
| `skills/seats/scripts/tests/test_opus.py` | Task 3 |
| `skills/seats/scripts/tests/test_dispatch.py` | Task 4 |
| `registry.toml` | `[skills.seats]` 追加 |

---

### Task 1: 席カタログと、その検証器

カタログは1枚の markdown。main は散文を読んで席を選び、同じファイルの ```seat fence を script が読む。1つの真実を2通りに読ませる。`withhold` を必須キーにすることが、設計の「4欄目が埋まらない席はカタログに入れない」の機械的な実装になる。

**Files:**
- Create: `skills/seats/reference/seats.md`
- Create: `skills/seats/scripts/catalog.py`
- Create: `skills/seats/scripts/tests/conftest.py`
- Test: `skills/seats/scripts/tests/test_catalog.py`

**Interfaces:**
- Consumes: なし(最初のタスク)
- Produces: `catalog.Seat`(dataclass: `id: str`, `group: str`, `runtime: str`, `permission: str`, `tools: tuple[str, ...]`, `withhold: tuple[str, ...]`)、`catalog.parse(text: str) -> list[Seat]`、`catalog.load(path: str) -> list[Seat]`、定数 `catalog.GROUPS`, `catalog.RUNTIMES`, `catalog.PERMISSIONS`

- [ ] **Step 1: conftest を置く**

`skills/seats/scripts/tests/conftest.py`:

```python
"""Put the scripts directory on sys.path so tests import the modules by name."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
```

- [ ] **Step 2: 失敗するテストを書く**

`skills/seats/scripts/tests/test_catalog.py`:

```python
import pytest

import catalog

GOOD = """
### 列挙

```seat
id: enumerate
group: breadth
runtime: grok
permission: read
tools: read, grep
withhold: 他席の存在と結果, main の当たり
```

全経路を数え上げる席。

### refuter

```seat
id: refuter
group: independence
runtime: opus
permission: read
tools: read, grep
withhold: grok 席の推論過程
```

既定を refuted に置く席。
"""


def test_parse_returns_every_seat_in_order():
    seats = catalog.parse(GOOD)
    assert [s.id for s in seats] == ["enumerate", "refuter"]


def test_parse_splits_tools_and_withhold_into_tuples():
    seats = catalog.parse(GOOD)
    assert seats[0].tools == ("read", "grep")
    assert seats[0].withhold == ("他席の存在と結果", "main の当たり")


def test_parse_keeps_runtime_and_permission():
    seats = catalog.parse(GOOD)
    assert seats[1].runtime == "opus"
    assert seats[1].permission == "read"


def test_missing_withhold_is_rejected_by_seat_id():
    text = GOOD.replace("withhold: grok 席の推論過程\n", "")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)
    assert "withhold" in str(exc.value)


def test_empty_withhold_is_rejected():
    text = GOOD.replace("withhold: grok 席の推論過程", "withhold:")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "refuter" in str(exc.value)


def test_duplicate_id_is_rejected():
    with pytest.raises(ValueError) as exc:
        catalog.parse(GOOD + GOOD)
    assert "enumerate" in str(exc.value)


def test_unknown_group_is_rejected():
    text = GOOD.replace("group: breadth", "group: vibes")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "vibes" in str(exc.value)


def test_unknown_runtime_is_rejected():
    text = GOOD.replace("runtime: opus", "runtime: gemini")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "gemini" in str(exc.value)


def test_unknown_permission_is_rejected():
    text = GOOD.replace("permission: read\ntools: read, grep\nwithhold: grok",
                        "permission: sudo\ntools: read, grep\nwithhold: grok")
    with pytest.raises(ValueError) as exc:
        catalog.parse(text)
    assert "sudo" in str(exc.value)


def test_prose_outside_fences_is_ignored():
    seats = catalog.parse("前置き\n\n" + GOOD + "\n\nあとがき\n")
    assert len(seats) == 2


def test_shipped_catalogue_parses_and_covers_every_group():
    seats = catalog.load(catalog.DEFAULT_PATH)
    assert len(seats) >= 16
    assert {s.group for s in seats} == set(catalog.GROUPS)
    assert sum(1 for s in seats if s.runtime == "opus") == 1
    assert sum(1 for s in seats if s.permission == "write") == 1
```

- [ ] **Step 3: テストが失敗することを確認**

Run: `cd ~/harness/agent-harness && python3 -m pytest skills/seats/scripts/tests/test_catalog.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'catalog'`

- [ ] **Step 4: catalog.py を書く**

`skills/seats/scripts/catalog.py`:

```python
#!/usr/bin/env python3
"""Parse and validate the seat catalogue in reference/seats.md.

The catalogue is one markdown file read two ways. A reading agent picks seats
from the prose; this module reads the ```seat fence beside each heading. One
source, so the prose and the machine view cannot drift apart.

`withhold` is required and may not be empty. A seat with nothing withheld is
the org-chart-cosplay failure the design names: a title with no scope. The
check is here rather than in a reviewer's head because a catalogue grows by
copy-paste and the empty field is exactly what copy-paste produces.
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass

GROUPS = ("independence", "breadth", "evidence", "gap", "corroboration", "build")
RUNTIMES = ("grok", "opus")
PERMISSIONS = ("read", "write")
REQUIRED = ("id", "group", "runtime", "permission", "tools", "withhold")

DEFAULT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "reference", "seats.md",
)

_FENCE = re.compile(r"^```seat[ \t]*\n(.*?)^```", re.M | re.S)


@dataclass(frozen=True)
class Seat:
    id: str
    group: str
    runtime: str
    permission: str
    tools: tuple
    withhold: tuple


def _fields(block):
    """Return the key/value pairs in one seat fence, values unsplit."""
    out = {}
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"seat fence line is not key: value -- {line!r}")
        key, _, value = line.partition(":")
        out[key.strip()] = value.strip()
    return out


def _split(value):
    return tuple(p.strip() for p in value.split(",") if p.strip())


def _seat_from_fields(rec, index):
    where = rec.get("id") or f"fence #{index + 1}"
    for key in REQUIRED:
        if key not in rec:
            raise ValueError(f"seat {where}: missing required key {key!r}")
        if not rec[key].strip():
            raise ValueError(f"seat {where}: key {key!r} is empty")
    if rec["group"] not in GROUPS:
        raise ValueError(
            f"seat {where}: unknown group {rec['group']!r} "
            f"(one of {', '.join(GROUPS)})"
        )
    if rec["runtime"] not in RUNTIMES:
        raise ValueError(
            f"seat {where}: unknown runtime {rec['runtime']!r} "
            f"(one of {', '.join(RUNTIMES)})"
        )
    if rec["permission"] not in PERMISSIONS:
        raise ValueError(
            f"seat {where}: unknown permission {rec['permission']!r} "
            f"(one of {', '.join(PERMISSIONS)})"
        )
    return Seat(
        id=rec["id"],
        group=rec["group"],
        runtime=rec["runtime"],
        permission=rec["permission"],
        tools=_split(rec["tools"]),
        withhold=_split(rec["withhold"]),
    )


def parse(text):
    """Return the seats in catalogue text, in file order.

    Raises ValueError naming the offending seat. Never returns a partial list:
    a catalogue that half-parses would silently drop a seat the caller asked
    for, which reads as "that seat found nothing".
    """
    seats = []
    seen = {}
    for index, block in enumerate(_FENCE.findall(text)):
        seat = _seat_from_fields(_fields(block), index)
        if seat.id in seen:
            raise ValueError(
                f"seat {seat.id}: duplicate id (first at fence #{seen[seat.id] + 1})"
            )
        seen[seat.id] = index
        seats.append(seat)
    return seats


def load(path=DEFAULT_PATH):
    with open(path, encoding="utf-8") as handle:
        return parse(handle.read())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="print the catalogue as JSON")
    p_list.add_argument("--path", default=DEFAULT_PATH)
    p_check = sub.add_parser("check", help="validate the catalogue, exit non-zero on error")
    p_check.add_argument("--path", default=DEFAULT_PATH)
    args = ap.parse_args(argv)
    try:
        seats = load(args.path)
    except (OSError, ValueError) as exc:
        print(f"catalogue error: {exc}", file=sys.stderr)
        return 1
    if args.cmd == "list":
        print(json.dumps([s.__dict__ for s in seats], ensure_ascii=False, indent=1))
    else:
        print(f"ok: {len(seats)} seats")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 5: 席カタログを書く**

`skills/seats/reference/seats.md`。設計の15席に、write 走行のための実装席を1つ足して16席。設計の席カタログ節は15席を並べたまま write 席を本文でしか触れておらず、そこを閉じる。

冒頭:

```markdown
# 席カタログ

席は名前ではなく scope で立つ。同じ仕事を別名で呼ぶ席は入れない。
各席は id / group / runtime / permission / tools / withhold を必ず持ち、
withhold が空の席はカタログに入らない(`catalog.py` が弾く)。

withhold は「この席に見せないもの」。全席に共通の既定として、他席の存在と結果、
および main の当たり(どこが怪しいと思っているか)は見せない。席ごとの追加分だけを
各 fence に書く。
```

以降、席ごとに `### <日本語名> (<id>)` の見出し、```seat fence、2〜4行の散文。16席の fence は次のとおり。

```
id: refuter        group: independence  runtime: opus  permission: read  tools: read, grep       withhold: grok 席の推論過程
id: enumerate      group: breadth       runtime: grok  permission: read  tools: read, grep       withhold: なし(共通分のみ)
id: backward       group: breadth       runtime: grok  permission: read  tools: read             withhold: 実装の詳細
id: attacker       group: breadth       runtime: grok  permission: read  tools: read, grep       withhold: 設計の意図
id: analogy        group: breadth       runtime: grok  permission: read  tools: scar-dict, git   withhold: 対象コードの新規性
id: coldread       group: breadth       runtime: grok  permission: read  tools: read             withhold: 本題の経緯, 過去の決定
id: domain         group: breadth       runtime: grok  permission: read  tools: domain           withhold: 領域外の文脈
id: citation       group: evidence      runtime: grok  permission: read  tools: read             withhold: 主張の是非, grep
id: repro          group: evidence      runtime: grok  permission: read  tools: test, scratchpad withhold: 他席の再現手順
id: execute        group: evidence      runtime: grok  permission: read  tools: bash             withhold: 期待される結果
id: reach          group: evidence      runtime: grok  permission: read  tools: read, grep       withhold: 削除の可否判断
id: completeness   group: gap           runtime: grok  permission: read  tools: findings         withhold: main の当たり
id: assumption     group: gap           runtime: grok  permission: read  tools: read             withhold: 明示された前提
id: external       group: corroboration runtime: grok  permission: read  tools: web              withhold: 自 repo の実装
id: primary        group: corroboration runtime: grok  permission: read  tools: read, web        withhold: 二次資料の要約
id: implement      group: build         runtime: grok  permission: write tools: edit, bash, test withhold: 他の実装席の成果
```

各 fence は1行1キーの縦書きで書くこと(上の表は一覧のための横書き)。`withhold: なし(共通分のみ)` のように、共通分だけの席も文字列を必ず埋める。空にすると `catalog.py` が弾く。

散文は席ごとに、何をする席か / なぜ独立した scope なのか / 何を返せば仕事をしたことになるか、を各1行。`citation` には「grep 禁止、read のみ」を、`execute` には「期待を書いたら失格」を明記する。

- [ ] **Step 6: テストが通ることを確認**

Run: `cd ~/harness/agent-harness && python3 -m pytest skills/seats/scripts/tests/test_catalog.py -q`
Expected: PASS(11 tests)

Run: `cd ~/harness/agent-harness && python3 skills/seats/scripts/catalog.py check`
Expected: `ok: 16 seats`

- [ ] **Step 7: commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/reference/seats.md skills/seats/scripts/catalog.py skills/seats/scripts/tests/
git commit -m "feat(seats): seat catalogue with a required withhold field

The catalogue is one markdown file read two ways: prose for the agent
picking seats, a seat fence per heading for catalog.py. withhold is
required and may not be empty, because a seat with nothing withheld is
a title with no scope, which is the anti-pattern the design names."
```

---

### Task 2: 上限と権限の規則

選ばれた席の組を規則に当てる層。上限、深さ、複製の可否、write と git repo の関係をここに閉じ込める。`dispatch.py` は規則を持たない。

**Files:**
- Create: `skills/seats/scripts/plan.py`
- Test: `skills/seats/scripts/tests/test_plan.py`

**Interfaces:**
- Consumes: `catalog.Seat`, `catalog.load`
- Produces: `plan.MAX_INSPECT = 12`, `plan.MAX_WRITE = 3`, `plan.PlanError(ValueError)`, `plan.validate(picks: list[str], seats: list[Seat], is_git_repo: bool) -> list[Seat]`。`picks` は席 id の列で、同じ id を複数回書けるのが競作。返るのは選ばれた順の `Seat` の列で、複製はその回数ぶん並ぶ。

- [ ] **Step 1: 失敗するテストを書く**

`skills/seats/scripts/tests/test_plan.py`:

```python
import pytest

import catalog
import plan

SEATS = catalog.load(catalog.DEFAULT_PATH)


def test_picks_resolve_to_seats_in_order():
    got = plan.validate(["enumerate", "citation"], SEATS, is_git_repo=True)
    assert [s.id for s in got] == ["enumerate", "citation"]


def test_unknown_pick_is_rejected_by_name():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["enumerate", "nosuchseat"], SEATS, is_git_repo=True)
    assert "nosuchseat" in str(exc.value)


def test_inspection_seats_cap_at_twelve():
    picks = ["enumerate"] * 13
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(picks, SEATS, is_git_repo=True)
    assert "12" in str(exc.value)


def test_duplicate_readonly_seat_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["enumerate", "enumerate"], SEATS, is_git_repo=True)
    assert "enumerate" in str(exc.value)
    assert "readonly" in str(exc.value)


def test_duplicate_write_seat_is_allowed_as_a_bake_off():
    got = plan.validate(["implement"] * 3, SEATS, is_git_repo=True)
    assert [s.id for s in got] == ["implement"] * 3


def test_write_seats_cap_at_three():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["implement"] * 4, SEATS, is_git_repo=True)
    assert "3" in str(exc.value)


def test_write_and_inspect_budgets_are_counted_separately():
    picks = ["enumerate", "citation", "attacker", "reach", "assumption",
             "external", "primary", "coldread", "backward", "analogy",
             "execute", "repro"] + ["implement"] * 3
    got = plan.validate(picks, SEATS, is_git_repo=True)
    assert len(got) == 15


def test_write_seat_outside_a_git_repo_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["implement"], SEATS, is_git_repo=False)
    assert "git" in str(exc.value)


def test_readonly_run_outside_a_git_repo_is_fine():
    got = plan.validate(["enumerate"], SEATS, is_git_repo=False)
    assert [s.id for s in got] == ["enumerate"]


def test_more_than_one_refuter_needs_the_odd_panel_size():
    got = plan.validate(["refuter"] * 3, SEATS, is_git_repo=True)
    assert len(got) == 3
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["refuter"] * 2, SEATS, is_git_repo=True)
    assert "1 か 3" in str(exc.value)


def test_empty_pick_list_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate([], SEATS, is_git_repo=True)
    assert "空" in str(exc.value)
```

- [ ] **Step 2: テストが失敗することを確認**

Run: `cd ~/harness/agent-harness && python3 -m pytest skills/seats/scripts/tests/test_plan.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'plan'`

- [ ] **Step 3: plan.py を書く**

`skills/seats/scripts/plan.py`:

```python
#!/usr/bin/env python3
"""Check a chosen set of seats against the run's limits.

Every rule the design fixes lives here and nowhere else, so dispatch stays a
dispatcher. The two that are easy to get backwards:

Duplication flips with permission. Copying a readonly seat only redraws the
same distribution, so it is refused. Copying a writing seat gives each copy
its own worktree and the owner picks a winner, so it is allowed. A single
"no duplicates" rule would have banned the bake-off the owner actually asked
for; a single "duplicates fine" rule would have sold correlated seats as
independent ones.

Budgets are separate, not one total. Twelve inspection seats cost reading;
three writing seats cost merging, which is a different currency and a much
steeper one.
"""

import argparse
import json
import subprocess
import sys

import catalog

MAX_INSPECT = 12
MAX_WRITE = 3
REFUTER_PANEL_SIZES = (1, 3)


class PlanError(ValueError):
    """A chosen seat set that breaks a run limit. Message names the seat."""


def is_git_repo(path="."):
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def validate(picks, seats, is_git_repo):
    """Return the picked seats in order, or raise PlanError naming the seat."""
    if not picks:
        raise PlanError("席が空です。最低1席を選んでください")
    by_id = {s.id: s for s in seats}
    chosen = []
    for pick in picks:
        if pick not in by_id:
            raise PlanError(
                f"未知の席 {pick!r}。カタログにあるのは: "
                f"{', '.join(sorted(by_id))}"
            )
        chosen.append(by_id[pick])

    writes = [s for s in chosen if s.permission == "write"]
    inspects = [s for s in chosen if s.permission != "write"]

    if len(inspects) > MAX_INSPECT:
        raise PlanError(
            f"検査席が {len(inspects)} 席。上限は {MAX_INSPECT} です"
        )
    if len(writes) > MAX_WRITE:
        raise PlanError(
            f"書く席が {len(writes)} 席。上限は {MAX_WRITE} です"
        )
    if writes and not is_git_repo:
        raise PlanError(
            "書く席は git repo でのみ選べます。worktree を切れないため、"
            "readonly の席に置き換えてください"
        )

    counts = {}
    for seat in chosen:
        counts[seat.id] = counts.get(seat.id, 0) + 1
    for seat_id, count in counts.items():
        if count == 1:
            continue
        seat = by_id[seat_id]
        if seat.id == "refuter":
            if count not in REFUTER_PANEL_SIZES:
                raise PlanError(
                    f"refuter は 1 か 3 です({count} 席が選ばれました)。"
                    "偶数だと多数決が割れます"
                )
            continue
        if seat.permission != "write":
            raise PlanError(
                f"席 {seat_id!r} を {count} 席複製できません。readonly の席は"
                "複製しても同じ確率分布を引き直すだけです。席の種類を変えてください"
            )
    return chosen


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("picks", nargs="+", help="seat ids, repeat for a bake-off")
    ap.add_argument("--cwd", default=".", help="path tested for a git worktree")
    args = ap.parse_args(argv)
    try:
        chosen = validate(args.picks, catalog.load(), is_git_repo(args.cwd))
    except (OSError, ValueError) as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps([s.__dict__ for s in chosen], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd ~/harness/agent-harness && python3 -m pytest skills/seats/scripts/tests/test_plan.py -q`
Expected: PASS(11 tests)

- [ ] **Step 5: commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/plan.py skills/seats/scripts/tests/test_plan.py
git commit -m "feat(seats): run limits, with duplication flipping on permission

Copying a readonly seat is refused: it redraws the same distribution and
sells correlation as independence. Copying a writing seat is allowed and
is the bake-off the owner asked for on 2026-07-28. Inspection and writing
budgets are counted separately because merging is the steeper currency."
```

---

### Task 3: 非 grok 席の launcher

`worker.py` は `grok` を直に叩くので opus 席は通れない。arena が唯一の呼び手である共有モジュールに runtime 分岐を入れず、seats 側に別の launcher を置く。envelope の形は推測せず実測する。

**Files:**
- Create: `skills/seats/reference/opus-json.md`
- Create: `skills/seats/scripts/opus.py`
- Test: `skills/seats/scripts/tests/test_opus.py`

**Interfaces:**
- Consumes: `arena/scripts/worker.py` の `WorkerResult`(import して同じ型を返す)
- Produces: `opus.MODEL = "opus"`, `opus.build_command(prompt, schema, model=MODEL) -> list[str]`, `opus.run_opus_worker(prompt, schema, label, timeout=900, runner=None) -> WorkerResult`

- [ ] **Step 1: envelope を実測する**

Run:

```bash
SCRATCH=<このセッションの scratchpad ディレクトリ>
claude -p 'Reply with the single word ok.' --model opus \
  --output-format json \
  --json-schema '{"type":"object","properties":{"word":{"type":"string"}},"required":["word"]}' \
  > "$SCRATCH"/opus-probe.json 2>&1
python3 -m json.tool "$SCRATCH"/opus-probe.json | head -40
```

Expected: JSON が1つ返る。トップレベルのキー名(`result` か `structured_output` か、`is_error`、`session_id`、`total_cost_usd` の有無)を読む。

- [ ] **Step 2: 実測を reference に記録する**

`skills/seats/reference/opus-json.md` に、上のコマンド、返ってきた envelope のキー構造、payload がどのキーに入るか、session id と cost のキー名を書く。値は伏せる(session id は伏字、cost は形だけ)。arena の `reference/grok-json.md` と同じ役割で、後から envelope が変わったときにここが基準になる。

- [ ] **Step 3: 失敗するテストを書く**

`skills/seats/scripts/tests/test_opus.py`。`PAYLOAD_KEY` と `SESSION_KEY` は Step 1 の実測で確定した実際のキー名に置き換える。

```python
import json

import opus


def test_command_pins_opus_and_carries_the_schema():
    schema = {"type": "object", "properties": {"a": {"type": "string"}},
              "required": ["a"]}
    cmd = opus.build_command("do it", schema)
    assert cmd[0] == "claude"
    assert "--model" in cmd and cmd[cmd.index("--model") + 1] == "opus"
    assert "-p" in cmd
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == schema


def test_success_returns_the_payload():
    schema = {"type": "object", "properties": {"a": {"type": "string"}},
              "required": ["a"]}
    envelope = {opus.PAYLOAD_KEY: {"a": "yes"}, opus.SESSION_KEY: "s-1",
                "is_error": False}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is True
    assert res.payload == {"a": "yes"}
    assert res.label == "refuter"


def test_non_zero_exit_is_a_failure_not_an_empty_finding():
    def runner(cmd, timeout):
        return 1, "", "boom"

    res = opus.run_opus_worker("p", {"type": "object", "required": []},
                               "refuter", runner=runner)
    assert res.ok is False
    assert res.payload is None
    assert "boom" in res.error


def test_missing_required_key_is_a_failure():
    schema = {"type": "object", "properties": {"a": {"type": "string"}},
              "required": ["a"]}
    envelope = {opus.PAYLOAD_KEY: {"b": 1}, opus.SESSION_KEY: "s-1"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = opus.run_opus_worker("p", schema, "refuter", runner=runner)
    assert res.ok is False
    assert "a" in res.error


def test_unparseable_stdout_is_a_failure():
    def runner(cmd, timeout):
        return 0, "not json at all", ""

    res = opus.run_opus_worker("p", {"type": "object", "required": []},
                               "refuter", runner=runner)
    assert res.ok is False


def test_runner_exception_becomes_a_failure_result():
    def runner(cmd, timeout):
        raise TimeoutError("too slow")

    res = opus.run_opus_worker("p", {"type": "object", "required": []},
                               "refuter", runner=runner)
    assert res.ok is False
    assert "TimeoutError" in res.error


def test_no_resume_path_exists():
    assert not hasattr(opus, "build_resume_command")
```

- [ ] **Step 4: テストが失敗することを確認**

Run: `cd ~/harness/agent-harness && python3 -m pytest skills/seats/scripts/tests/test_opus.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'opus'`

- [ ] **Step 5: opus.py を書く**

`PAYLOAD_KEY` と `SESSION_KEY` は Step 1 の実測値に置き換える。下は `result` / `session_id` を仮に置いた形。

```python
#!/usr/bin/env python3
"""Launch one opus worker and return its schema-constrained payload.

seats runs every seat on grok except the refuter, which must sit on a
different vendor: an all-grok panel buys breadth but not independence, and a
seat meant to kill the other seats' claims is exactly where that matters.

arena/scripts/worker.py hardcodes the grok binary. It is not generalised
here. arena is its only caller, and pushing a runtime axis into a shared
module hands arena a branch it never asked for -- the same reason gh-seek's
reading budget was kept out of vet.py.

There is no resume path. A resume asks a live session to emit work it already
did; the failure it recovers from was measured on grok, not here. Until the
same interruption is measured on this CLI, a dead opus seat is a hole.

The envelope this parses is recorded in reference/opus-json.md with the
command that measured it.
"""

import json
import subprocess
import sys
import os

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))),
    "arena", "scripts",
))

from worker import WorkerResult  # noqa: E402

MODEL = "opus"
TIMEOUT = 900
PAYLOAD_KEY = "result"
SESSION_KEY = "session_id"
COST_KEY = "total_cost_usd"


def build_command(prompt, schema, model=MODEL):
    return [
        "claude", "-p", prompt,
        "--model", model,
        "--output-format", "json",
        "--permission-mode", "acceptEdits",
        "--json-schema", json.dumps(schema),
    ]


def _subprocess_runner(cmd, timeout):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def _missing_required(payload, schema):
    required = schema.get("required") or []
    if not isinstance(payload, dict):
        return list(required)
    return [name for name in required if name not in payload]


def run_opus_worker(prompt, schema, label, timeout=TIMEOUT, runner=None):
    runner = runner or _subprocess_runner
    cmd = build_command(prompt, schema)
    try:
        code, stdout, stderr = runner(cmd, timeout)
    except Exception as exc:
        return WorkerResult(False, None, f"{type(exc).__name__}: {exc}", label)
    if code != 0:
        return WorkerResult(
            False, None, f"exit {code}: {(stderr or '').strip()[:400]}", label,
        )
    try:
        envelope = json.loads(stdout)
    except (TypeError, ValueError):
        return WorkerResult(
            False, None, f"unparseable envelope: {(stdout or '').strip()[:400]}",
            label,
        )
    if not isinstance(envelope, dict):
        return WorkerResult(False, None, "envelope is not an object", label)
    session_id = envelope.get(SESSION_KEY) or None
    cost = envelope.get(COST_KEY)
    cost = cost if isinstance(cost, (int, float)) else None
    if envelope.get("is_error"):
        return WorkerResult(
            False, None, str(envelope.get(PAYLOAD_KEY))[:400], label,
            cost_usd=cost, invocations=1, session_id=session_id,
        )
    payload = envelope.get(PAYLOAD_KEY)
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (TypeError, ValueError):
            return WorkerResult(
                False, None, f"payload is not JSON: {payload[:400]}", label,
                cost_usd=cost, invocations=1, session_id=session_id,
            )
    missing = _missing_required(payload, schema)
    if missing:
        return WorkerResult(
            False, None, f"missing required keys: {', '.join(missing)}", label,
            cost_usd=cost, invocations=1, session_id=session_id,
        )
    return WorkerResult(True, payload, None, label, cost_usd=cost,
                        invocations=1, session_id=session_id)
```

- [ ] **Step 6: テストが通ることを確認**

Run: `cd ~/harness/agent-harness && python3 -m pytest skills/seats/scripts/tests/test_opus.py -q`
Expected: PASS(7 tests)

- [ ] **Step 7: 実物で1回だけ通す**

Run:

```bash
cd ~/harness/agent-harness && python3 -c "
import sys; sys.path.insert(0, 'skills/seats/scripts')
import opus
schema = {'type':'object','properties':{'word':{'type':'string'}},'required':['word']}
res = opus.run_opus_worker('Reply with the single word ok.', schema, 'probe')
print(res.ok, res.payload, res.error)
"
```

Expected: `True {'word': 'ok'} None`。失敗したら Step 1 の実測と `PAYLOAD_KEY` の対応を直す。

- [ ] **Step 8: commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/opus.py skills/seats/scripts/tests/test_opus.py skills/seats/reference/opus-json.md
git commit -m "feat(seats): opus launcher for the one non-grok seat

arena's worker.py is left alone rather than generalised: arena is its
only caller and a runtime axis in a shared module hands it a branch it
never asked for. No resume path here, because the interruption resume
recovers from was measured on grok and not on this CLI, so a dead opus
seat stays a hole. Envelope recorded in reference/opus-json.md."
```

---

### Task 4: 並列配布

席を並列に走らせ、席ごとの JSON を scratchpad に落とし、表を出す。規則は持たない(Task 2 が持つ)。死んだ席は穴。

**Files:**
- Create: `skills/seats/scripts/dispatch.py`
- Test: `skills/seats/scripts/tests/test_dispatch.py`

**Interfaces:**
- Consumes: `catalog.Seat`, `plan.validate`, `worker.run_worker`, `opus.run_opus_worker`
- Produces: `dispatch.MAX_PARALLEL = 6`, `dispatch.FINDINGS_SCHEMA`, `dispatch.run(seat_briefs: list[tuple[Seat, str]], dest_dir: str, runner_for=None) -> list[dict]`。返る dict は `{"seat", "ok", "error", "payload", "path"}`。

- [ ] **Step 1: 失敗するテストを書く**

`skills/seats/scripts/tests/test_dispatch.py`:

```python
import json
import os

import catalog
import dispatch

SEATS = {s.id: s for s in catalog.load(catalog.DEFAULT_PATH)}


class FakeResult:
    def __init__(self, ok, payload, error, label):
        self.ok = ok
        self.payload = payload
        self.error = error
        self.label = label
        self.resumes = 0
        self.cost_usd = None
        self.invocations = 1
        self.session_id = None


def test_every_seat_gets_a_file_and_a_row(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief A"), (SEATS["citation"], "brief B")],
        str(tmp_path), runner_for=runner_for,
    )
    assert [r["seat"] for r in rows] == ["enumerate", "citation"]
    assert all(os.path.exists(r["path"]) for r in rows)
    saved = json.load(open(rows[0]["path"], encoding="utf-8"))
    assert saved["seat"] == "enumerate"
    assert saved["ok"] is True


def test_a_dead_seat_is_a_hole_not_a_retry(tmp_path):
    calls = []

    def runner_for(seat):
        def go(prompt, schema, label, **kw):
            calls.append(label)
            return FakeResult(False, None, "exit 1: boom", label)
        return go

    rows = dispatch.run([(SEATS["enumerate"], "brief")], str(tmp_path),
                        runner_for=runner_for)
    assert rows[0]["ok"] is False
    assert "boom" in rows[0]["error"]
    assert len(calls) == 1


def test_a_dead_seat_never_becomes_an_empty_finding(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            False, None, "exit 1", label)

    rows = dispatch.run([(SEATS["enumerate"], "brief")], str(tmp_path),
                        runner_for=runner_for)
    assert rows[0]["payload"] is None


def test_duplicate_write_seats_get_distinct_files(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["implement"], "b1"), (SEATS["implement"], "b2")],
        str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["path"] != rows[1]["path"]
    assert len({r["path"] for r in rows}) == 2


def test_opus_seat_is_routed_to_the_opus_runner(tmp_path):
    seen = {}

    def runner_for(seat):
        seen[seat.id] = seat.runtime
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    dispatch.run([(SEATS["refuter"], "b")], str(tmp_path),
                 runner_for=runner_for)
    assert seen["refuter"] == "opus"


def test_default_router_picks_by_runtime():
    assert dispatch.default_runner_for(SEATS["refuter"]).__name__ == "run_opus_worker"
    assert dispatch.default_runner_for(SEATS["enumerate"]).__name__ == "run_worker"


def test_findings_schema_allows_an_empty_result():
    schema = dispatch.FINDINGS_SCHEMA
    assert schema["required"] == ["findings"]
    assert schema["properties"]["findings"]["type"] == "array"
    item = schema["properties"]["findings"]["items"]
    assert set(item["required"]) == {"claim", "evidence", "confidence", "kind"}
```

- [ ] **Step 2: テストが失敗することを確認**

Run: `cd ~/harness/agent-harness && python3 -m pytest skills/seats/scripts/tests/test_dispatch.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'dispatch'`

- [ ] **Step 3: dispatch.py を書く**

```python
#!/usr/bin/env python3
"""Run the chosen seats in parallel and persist one file per seat.

This module holds no rules. Limits and permissions are plan.py's; which seat
exists is catalog.py's. Here the only judgments are that a seat is routed to
the launcher its runtime names, and that a dead seat is written down as dead.

A dead seat is a hole, never a retry and never an empty findings list. Both
substitutions make a seat that never ran look like a seat that looked and
found nothing, which is the exact reading the owner is trying to avoid.
"""

import argparse
import concurrent.futures as cf
import json
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))),
    "arena", "scripts",
))

import catalog  # noqa: E402
import opus  # noqa: E402
import plan  # noqa: E402
from worker import run_worker  # noqa: E402

MAX_PARALLEL = int(os.environ.get("SEATS_PARALLEL", "6"))

# Every seat returns this shape. `findings: []` is a first-class answer and
# must stay cheap to give: a seat that cannot say "nothing here" invents
# something instead.
FINDINGS_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "claim": {"type": "string"},
                    "evidence": {"type": "string"},
                    "confidence": {"type": "integer"},
                    "kind": {"type": "string"},
                },
                "required": ["claim", "evidence", "confidence", "kind"],
            },
        },
        "looked_at": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["findings"],
}


def default_runner_for(seat):
    return opus.run_opus_worker if seat.runtime == "opus" else run_worker


def _dest(dest_dir, seat_id, ordinal):
    name = f"{ordinal:02d}-{seat_id}.json"
    return os.path.join(dest_dir, name)


def _atomic_write(path, text):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def run(seat_briefs, dest_dir, runner_for=None):
    """Dispatch every (seat, brief) pair and return one row per seat."""
    runner_for = runner_for or default_runner_for
    os.makedirs(dest_dir, exist_ok=True)

    def job(index, seat, brief):
        def go():
            path = _dest(dest_dir, seat.id, index)
            launcher = runner_for(seat)
            res = launcher(brief, FINDINGS_SCHEMA, f"seats:{seat.id}")
            row = {
                "seat": seat.id,
                "runtime": seat.runtime,
                "permission": seat.permission,
                "ok": bool(res.ok),
                "error": res.error,
                "payload": res.payload if res.ok else None,
                "path": path,
            }
            _atomic_write(path, json.dumps(row, ensure_ascii=False, indent=1))
            mark = "ok  " if row["ok"] else "FAIL"
            tail = "" if row["ok"] else f" :: {str(row['error'])[:140]}"
            print(f"[seats] {mark} {seat.id}{tail}", flush=True)
            return index, row
        return go

    jobs = [job(i, seat, brief)
            for i, (seat, brief) in enumerate(seat_briefs)]
    rows = {}
    with cf.ThreadPoolExecutor(max_workers=MAX_PARALLEL) as ex:
        for index, row in ex.map(lambda j: j(), jobs):
            rows[index] = row
    return [rows[i] for i in range(len(jobs))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--briefs", required=True,
                    help="JSON file: [{\"seat\": id, \"brief\": text}, ...]")
    ap.add_argument("--dest", required=True, help="directory for per-seat JSON")
    ap.add_argument("--cwd", default=".", help="path tested for a git worktree")
    args = ap.parse_args(argv)
    with open(args.briefs, encoding="utf-8") as handle:
        spec = json.load(handle)
    picks = [row["seat"] for row in spec]
    try:
        chosen = plan.validate(picks, catalog.load(), plan.is_git_repo(args.cwd))
    except (OSError, ValueError) as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    rows = run(list(zip(chosen, [row["brief"] for row in spec])), args.dest)
    dead = [r["seat"] for r in rows if not r["ok"]]
    if dead:
        print(f"[seats] holes: {', '.join(dead)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd ~/harness/agent-harness && python3 -m pytest skills/seats/scripts/tests/ -q`
Expected: PASS(全 36 tests)

- [ ] **Step 5: commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/scripts/dispatch.py skills/seats/scripts/tests/test_dispatch.py
git commit -m "feat(seats): parallel dispatch, one file per seat, holes stay holes

dispatch holds no rules: limits are plan.py's and the catalogue is
catalog.py's. A dead seat is written down as dead and never retried or
softened into an empty findings list, because both make a seat that never
ran read as a seat that looked and found nothing."
```

---

### Task 5: SKILL.md と設置

script は道具で、手順は SKILL.md が持つ。main はここを読んで席を選び、brief を書き、選別する。

**Files:**
- Create: `skills/seats/SKILL.md`
- Modify: `registry.toml`(`[skills.rika-chan]` の直前、アルファベット順の位置)
- Test: `python3 scripts/skillctl.py validate --all`

**Interfaces:**
- Consumes: Task 1〜4 の全て
- Produces: なし(最終タスク)

- [ ] **Step 1: SKILL.md を書く**

frontmatter の `description` は、いつ発火していつ発火しないかを書く。発火する例として owner の実際の言い回しを入れる(「1だが grok cli 活用して」「反証と検証 agent も立てて」「複数の grok cli agent にやらせて」)。発火しない例として arena(議題が複数ある討論)、単一の質問、長時間探索ループを書く。

本文の節:

1. `## 何をする skill か` ── 進行中の作業に席を貼る。独立走行ではない。停止点は1回。
2. `## 席を選ぶ` ── `reference/seats.md` を読む。既定は検査4席。本題の型ごとの出発点を4行(実装 / 設計判断 / 調査 / 棚卸し)。一行で提案して owner の承認を待つ。承認前に dispatch しない。
3. `## brief を書く` ── 共通部分(本題 / 対象パス / 成功条件 / 返す形)と席固有部分(推論様式 / 道具の限定 / withhold)。全席共通の withhold は他席の存在と結果、および main の当たり。疑っている箇所は席を配り終えてから main が自分で見る。
4. `## 走らせる` ── `plan.py` で規則に当て、`dispatch.py` で配る。brief JSON と dest の作り方をコマンドで示す。dest は scratchpad。
5. `## 完全性席は最後` ── 他席が終わってから、全席の所見を渡して別に走らせる。他席の所見を見る唯一の席。
6. `## 選別する` ── main が ranker。証拠欄が空の所見を落とす。落としたものも1行ずつ見せる。全席が高 confidence で一致したら groupthink 疑いとして明示し、異議が可能だった構成だったかを言えないなら一致を数えない。
7. `## 死んだ席` ── 穴として報告する。再実行しない。
8. `## やらないこと` ── arena の代わりにしない。ループしない。席に席を立てさせない。merge は main。

コマンド例:

````markdown
```bash
S=~/harness/agent-harness/skills/seats/scripts
DEST=<scratchpad>/seats-<topic>

python3 $S/catalog.py list                      # 席の一覧
python3 $S/plan.py enumerate citation attacker  # 規則に当てる(承認後)
python3 $S/dispatch.py --briefs briefs.json --dest "$DEST"
```
````

- [ ] **Step 2: registry に足す**

`registry.toml` に、`[skills.rika-chan]` の直前へ挿入:

```toml
[skills.seats]
source = "skills/seats"
targets = ["claude"]  # grok から grok を起動する形は想定しない
```

- [ ] **Step 3: 検証する**

Run: `cd ~/harness/agent-harness && python3 scripts/skillctl.py validate --all`
Expected: seats を含めて全 skill が ok

Run: `cd ~/harness/agent-harness && python3 -m unittest discover -s tests`
Expected: 既存テストが全て通る(registry を触ったため)

- [ ] **Step 4: install する**

Run: `cd ~/harness/agent-harness && python3 scripts/harnessctl.py --machine mac-main install`
Expected: seats が `~/.claude/skills/seats` に link される

Run: `cd ~/harness/agent-harness && python3 scripts/harnessctl.py --machine mac-main audit`
Expected: 全 target が `ok-link`、surface drift なし

- [ ] **Step 5: commit**

```bash
cd ~/harness/agent-harness
git add skills/seats/SKILL.md registry.toml
git commit -m "feat(seats): SKILL.md and registry entry

targets is claude only: the skill exists so a claude session can open grok
seats, and a grok session opening grok seats is not a shape this was
designed for."
```

- [ ] **Step 6: decisions に1件書いて commit する**

`docs/decisions/units/d-ah-<YYYYMMDD>-<nnn>.md` を unit 形式で1件。`question` は「日常的な grok 委譲を skill にするとき、席をどう定義しどう選ばせるか」。`choice` は随伴型・一行承認・全席 grok で refuter のみ opus・権限は走行ごと。`rejected` に、全席 readonly 固定(owner が write の実例を持っていた)、worker.py の一般化(arena が求めていない分岐)、arena の拡張(議題が1つで席が多い形に封印フェーズは引けない)。`unknown-then` に、初期16席が適切か、競作の勝者を誰が選ぶか、opus refuter が実際に grok の見落としを拾うか未測定であること。`retrigger` に、実走行で席が選ばれない偏りが出たとき、opus refuter の拾い率が測れたとき。

Run: `cd ~/harness/agent-harness && python3 scripts/check_decision_records.py`
Expected: pass

```bash
git add docs/decisions/units/
git commit -m "docs(decisions): record the seats design ruling"
```

---

## Self-Review

**Spec coverage:** 設計の各節と task の対応。走行の流れ → Task 5(SKILL.md)。権限(readonly/write) → Task 2。席カタログ16席 → Task 1。brief と withhold → Task 1(欄の強制)+ Task 5(書き方)。上限と停止 → Task 2。出力と失敗 → Task 4。実装の土台 → Task 3、4。設置 → Task 5。

設計にあって計画に無いものが1つある。`~/.treehouse` と `superpowers:using-git-worktrees` のどちらで worktree を切るかは設計の「決めていないこと」に残っており、この計画は write 席の dispatch までしか作らない。worktree の実際の切り出しは main が SKILL.md の手順でやる形にし、script は持たない。Task 5 の SKILL.md にその手順を書く。

**Placeholder scan:** `PAYLOAD_KEY` と `SESSION_KEY` は Task 3 Step 1 の実測で確定する。これは TBD ではなく計測ステップで、値の出どころと確定の手順が計画内にある。それ以外の未確定は無い。

**Type consistency:** `Seat` の属性名(`id`, `group`, `runtime`, `permission`, `tools`, `withhold`)は Task 1 で定義し Task 2、4 で同名で使う。`WorkerResult` は arena から import するので `ok` / `payload` / `error` / `label` が両 launcher で共通。`run_worker` と `run_opus_worker` は `(prompt, schema, label)` を同じ順で取るので `dispatch.run` が同じ呼び方で両方を叩ける。

テスト数の内訳: catalog 11、plan 11、opus 7、dispatch 7 で合計 36。Task 4 Step 4 の期待値と一致する。
