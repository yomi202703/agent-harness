# 段 1-2 実装 plan ── 計測基盤と判定者の分離

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task.
> Steps use checkbox (`- [ ]`) syntax for tracking.

Goal: 自分の store から出す数字が凍結時刻と n を必ず伴い、held-out を持つ者と調律する者が
kernel 境界で分かれている状態を、落ちる門付きで agent-harness に入れる。

Architecture: 段 1 は 2 本の python script。`store-stats.py` が `~/.claude/projects` を
読んで凍結・畳み・層別した JSON を出し、`gate_metrics.py` が報告文中の未修飾な数値主張を
落とす。後者は既存の `scripts/check_decision_records.py` に組み込むことで手順文ではなく
機械の足を持つ。段 2 は kernel 側の境界。専用 uid `_hvault` が持つ `/opt/heldout` を
0700 にし、検収は root 所有の wrapper 1 本 (`heldout-run`) を sudoers で uid 遷移させて呼ぶ。
質問の配布と採点を 2 phase に割り、採点結果は集計値と receipt だけを外に出す。

Tech Stack: python3 標準ライブラリのみ (third-party 依存を足さない)、bash、
macOS の `dscl` / `sudoers` / POSIX mode、`unittest`。

## Global Constraints

- python は標準ライブラリのみ。requirements を増やさない。
- commit message は英語。本文の散文は日本語 (`_dev/plan/` は human-facing)。
- decisions unit は 1 件 1 commit。書いたその場で commit する。
- `**` 太字を使わない。em-dash (—) を使わない。`──` は可。
- 絶対 home path を commit に入れない。leak-check が落とす。`~` へ相対化する。
- vault は home 配下に置かない。`/opt/heldout` に置く (leak-check の home 判定と衝突する)。
- script 変更後: `python3 -m unittest discover -s tests`。skill / path 変更後:
  `python3 scripts/skillctl.py validate --all`。
- test は `unittest.TestCase` の class で書く。pytest 形式の自由関数 (`tmp_path`
  fixture) は既定コマンドが 0 件収集で黙って飛ばす。実測: 既存 22 file のうち 3 file
  (`test_cut_sense.py` / `test_cut_watch.py` / `test_exec_guard.py`) がこの状態にあり、
  そのうち 1 つは exec_guard の test。この plan 中の test code は読みやすさのため
  自由関数で書いてあるが、実装時は TestCase へ移して両コマンドで数を確認する
  (この誤りは 4 lane が独立に報告した)。
- fence 内の行は 100 表示桁以内 (CJK は 2 桁)。`python3 scripts/check_ascii_width.py` がある。
- owner の password が要る step は agent が実行しない。`! sudo ...` の形で owner に渡す。

## 骨格

```structure
│ 段 1: 数字に凍結時刻と n を強制する
│
├─ T1 harness/metrics/store-stats.py ── 凍結門 (--before 無しで exit 2)
│    └ tests/test_store_stats.py
├─ T2 同 ── message.id ごとの per-field max 畳み (二重計上の防止)
├─ T3 同 ── 層別 (model/cwd/effort/sidechain) と cell n 下限 50 の明示的抑制
├─ T4 harness/metrics/gate_metrics.py ── 未修飾な数値主張で exit 1
│    ├ scripts/check_decision_records.py へ組込 (手順文でなく機械の足)
│    └ tests/test_gate_metrics.py
├─ T5 段 1 の違反 demo を 2 本落として記録 + decisions unit 1 件
│
│ 段 2: held-out の境界を kernel に置く
│
├─ T6 vault の骨格 ── owner step (_hvault / /opt/heldout 0700 / drop 0730)
│    ├ harness/verify/vault_check.py (不変条件の検査。lane 開設の前提にもなる)
│    └ tests/test_vault_check.py
├─ T7 /opt/heldout-bin/heldout-run ── emit-questions / ingest / score の 3 subcommand
│    ├ sudoers は wrapper 1 本だけに NOPASSWD を与える。script は root 所有
│    └ tests/test_heldout_run.py (uid 遷移なしで logic を検査)
├─ T8 harness/verify/run.sh ── receipt wrapper (schema は段 3 と共通)
│    └ tests/test_verify_run.py
└─ T9 段 2 の違反 demo ── 通常 uid の 4 経路が EACCES + decisions unit 1 件
```

## File Structure

- `harness/metrics/store-stats.py` (新規): store を読み、凍結・重複排除・畳み・層別して
  JSON を 1 つ出す。出力にしか責任を持たない。判定はしない。
- `harness/metrics/gate_metrics.py` (新規): 文章を受け、未修飾な数値主張を列挙して
  exit code で答える。file を書き換えない。
- `scripts/check_decision_records.py` (改修): 既存の validate_tree に検査 1 つを足す。
  gate_metrics を import して使う。数値検査の実装をここに二重で持たない。
- `harness/verify/vault_check.py` (新規): vault の不変条件 (owner / mode / wrapper の
  所有と権限 / sudoers の範囲) を検査する。修復はしない。
- `harness/verify/run.sh` (新規): 任意のコマンドを実行し receipt JSON を書く wrapper。
  採点内容を知らない。
- `harness/verify/heldout_run.py` (新規、配備先は `/opt/heldout-bin/heldout-run`):
  vault を読む唯一の実行体。3 subcommand。canonical source はこの repo、
  配備は owner が root 所有で置く。
- `docs/decisions/units/` に 2 件 (段 1 完了、段 2 完了)。
- `_dev/demo/` (ignored) に demo 出力の生ログ。decisions 本文には要旨と exit code だけ書く。

---

### Task 1: store-stats.py の凍結門と行読取

Files:
- Create: `harness/metrics/store-stats.py`
- Test: `tests/test_store_stats.py`

Interfaces:
- Consumes: なし。
- Produces: `load_rows(store: Path, before: str) -> list[dict]` ──
  `type == "assistant"` かつ `message.usage` を持ち、`timestamp < before` の行だけ返す。
  各要素は `{"uuid": str, "id": str, "model": str, "cwd": str, "effort": str,
  "sidechain": bool, "usage": dict[str, int]}`。
  `main(argv: list[str] | None = None) -> int` ── `--before` 未指定で 2。

- [ ] Step 1: 失敗する test を書く

`tests/test_store_stats.py`:

```python
"""store-stats ── 凍結必須と行選別。stdlib only."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "metrics" / "store-stats.py"


def load():
    spec = importlib.util.spec_from_file_location("store_stats", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_store(tmp_path: Path, rows: list[dict]) -> Path:
    store = tmp_path / "projects" / "-p"
    store.mkdir(parents=True)
    with (store / "a.jsonl").open("w") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    return tmp_path / "projects"


def row(uuid: str, mid: str, ts: str, out: int = 5, **kw) -> dict:
    base = {
        "uuid": uuid,
        "type": "assistant",
        "timestamp": ts,
        "cwd": kw.get("cwd", "/w"),
        "effort": kw.get("effort", "high"),
        "isSidechain": kw.get("sidechain", False),
        "message": {
            "id": mid,
            "role": "assistant",
            "model": kw.get("model", "m1"),
            "usage": {"input_tokens": 10, "output_tokens": out,
                      "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
        },
    }
    return base


def test_missing_before_exits_2(tmp_path):
    proc = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
    assert proc.returncode == 2
    assert "--before" in proc.stderr


def test_rows_after_freeze_are_dropped(tmp_path):
    mod = load()
    store = write_store(tmp_path, [
        row("u1", "m-1", "2026-08-01T00:00:00Z"),
        row("u2", "m-2", "2026-08-09T00:00:00Z"),
    ])
    rows = mod.load_rows(store, "2026-08-05T00:00:00Z")
    assert [r["id"] for r in rows] == ["m-1"]


def test_non_assistant_and_usageless_rows_are_dropped(tmp_path):
    mod = load()
    bad_type = row("u3", "m-3", "2026-08-01T00:00:00Z")
    bad_type["type"] = "user"
    no_usage = row("u4", "m-4", "2026-08-01T00:00:00Z")
    del no_usage["message"]["usage"]
    store = write_store(tmp_path, [bad_type, no_usage,
                                   row("u5", "m-5", "2026-08-01T00:00:00Z")])
    rows = mod.load_rows(store, "2026-08-05T00:00:00Z")
    assert [r["id"] for r in rows] == ["m-5"]


def test_same_uuid_in_two_files_counted_once(tmp_path):
    mod = load()
    store = write_store(tmp_path, [row("u6", "m-6", "2026-08-01T00:00:00Z")])
    dup = store / "-q"
    dup.mkdir()
    with (dup / "b.jsonl").open("w") as fh:
        fh.write(json.dumps(row("u6", "m-6", "2026-08-01T00:00:00Z")) + "\n")
    rows = mod.load_rows(store, "2026-08-05T00:00:00Z")
    assert len(rows) == 1
```

- [ ] Step 2: test を走らせて落ちることを確認

Run: `cd ~/harness/agent-harness && python3 -m unittest tests.test_store_stats -v`
Expected: FAIL ── `harness/metrics/store-stats.py` が無いので
`spec_from_file_location` が None を返し assert で落ちる。

- [ ] Step 3: 最小の実装を書く

`harness/metrics/store-stats.py`:

```python
#!/usr/bin/env python3
"""Freeze, dedupe, fold and stratify the local assistant-response store.

Why the freeze argument is mandatory: a number computed over a moving window
cannot be checked by anyone else later, so this script refuses to run without
one. Exit 2 is that refusal.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


def load_rows(store: Path, before: str) -> list[dict]:
    """Rows that count: assistant, carrying usage, stamped before the freeze.

    Deduped by `uuid` because one row can appear in more than one transcript
    file after a resume or a copy.
    """
    seen: set[str] = set()
    out: list[dict] = []
    for path in sorted(store.glob("*/*.jsonl")):
        with path.open(errors="ignore") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("type") != "assistant":
                    continue
                msg = row.get("message")
                if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                    continue
                stamp = row.get("timestamp") or ""
                if not stamp or stamp >= before:
                    continue
                uuid = row.get("uuid") or ""
                if uuid in seen:
                    continue
                seen.add(uuid)
                usage = msg["usage"]
                out.append({
                    "uuid": uuid,
                    "id": msg.get("id") or "",
                    "model": msg.get("model") or "",
                    "cwd": row.get("cwd") or "",
                    "effort": str(row.get("effort") or ""),
                    "sidechain": bool(row.get("isSidechain")),
                    "usage": {k: int(usage.get(k) or 0) for k in USAGE_FIELDS},
                })
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True,
                        help="freeze point, ISO8601 (e.g. 2026-08-05T00:00:00Z)")
    parser.add_argument("--store", default=str(Path.home() / ".claude" / "projects"))
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print("store-stats: --before <ISO8601> is mandatory. A number without a "
              "freeze point cannot be rechecked.", file=sys.stderr)
        return 2
    rows = load_rows(Path(args.store).expanduser(), args.before)
    print(json.dumps({"frozen_at": args.before, "rows": len(rows)}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_store_stats -v`
Expected: PASS (4 tests)

- [ ] Step 5: commit

```bash
git add harness/metrics/store-stats.py tests/test_store_stats.py
git commit -m "Add store-stats with a mandatory freeze point

Exit 2 without --before: a number computed over a moving window cannot be
rechecked later, so the script refuses rather than defaulting to now. Rows are
deduped by uuid because one row appears in several transcript files after a
resume or a copy."
```

---

### Task 2: message.id ごとの per-field max 畳み

二重計上の防止。実測: transcript 31 本を走査して 31 本すべてに同一 `message.id` の
複数行があり、id あたり行数の分布は 1 行が 1090 件、2 行が 1153 件、3 行が 2144 件、
最大 11 行 (凍結 2026-08-05、走査 31 file、id 群 4571)。id 群の 76% が複数行なので、
畳まずに数えると出力量は倍近く過大になる。これが 42.1B 事故の機構。

Files:
- Modify: `harness/metrics/store-stats.py`
- Test: `tests/test_store_stats.py`

Interfaces:
- Consumes: `load_rows` (Task 1)
- Produces: `fold_by_message_id(rows: list[dict]) -> list[dict]` ──
  同一 `id` の行を 1 件に畳む。`usage` の各 field は max を採る。
  `model` / `cwd` / `effort` / `sidechain` は最初に現れた行の値を採る。

- [ ] Step 1: 失敗する test を追記

`tests/test_store_stats.py` の末尾に足す:

```python
def test_fold_takes_per_field_max_over_one_message_id():
    mod = load()
    a = {"uuid": "u1", "id": "m-1", "model": "m", "cwd": "/w", "effort": "high",
         "sidechain": False,
         "usage": {"input_tokens": 10, "output_tokens": 5,
                   "cache_read_input_tokens": 100, "cache_creation_input_tokens": 0}}
    b = {"uuid": "u2", "id": "m-1", "model": "m", "cwd": "/w", "effort": "high",
         "sidechain": False,
         "usage": {"input_tokens": 10, "output_tokens": 7,
                   "cache_read_input_tokens": 90, "cache_creation_input_tokens": 3}}
    folded = mod.fold_by_message_id([a, b])
    assert len(folded) == 1
    assert folded[0]["usage"] == {"input_tokens": 10, "output_tokens": 7,
                                 "cache_read_input_tokens": 100,
                                 "cache_creation_input_tokens": 3}
    assert folded[0]["rows_folded"] == 2


def test_fold_keeps_distinct_ids_apart():
    mod = load()
    rows = [
        {"uuid": "u1", "id": "m-1", "model": "m", "cwd": "/w", "effort": "high",
         "sidechain": False, "usage": {k: 1 for k in mod.USAGE_FIELDS}},
        {"uuid": "u2", "id": "m-2", "model": "m", "cwd": "/w", "effort": "high",
         "sidechain": False, "usage": {k: 2 for k in mod.USAGE_FIELDS}},
    ]
    assert len(mod.fold_by_message_id(rows)) == 2


def test_rows_without_message_id_are_kept_separate():
    mod = load()
    rows = [
        {"uuid": "u1", "id": "", "model": "m", "cwd": "/w", "effort": "high",
         "sidechain": False, "usage": {k: 1 for k in mod.USAGE_FIELDS}},
        {"uuid": "u2", "id": "", "model": "m", "cwd": "/w", "effort": "high",
         "sidechain": False, "usage": {k: 1 for k in mod.USAGE_FIELDS}},
    ]
    assert len(mod.fold_by_message_id(rows)) == 2
```

- [ ] Step 2: test を走らせて落ちることを確認

Run: `python3 -m unittest tests.test_store_stats -v`
Expected: FAIL with `AttributeError: module 'store_stats' has no attribute
'fold_by_message_id'`

- [ ] Step 3: 実装を足す

`harness/metrics/store-stats.py` の `load_rows` の後に足す:

```python
def fold_by_message_id(rows: list[dict]) -> list[dict]:
    """One API response is one row here, whatever the transcript did.

    A transcript writes one row per content block, each carrying the same
    `message.id` and the same usage, so counting rows double-counts. Folding by
    id and taking the max of each usage field is the arithmetic that survives
    both the duplicated-usage case and the split-usage case. Rows with no id are
    not folded together: an empty id is not evidence of sameness.
    """
    folded: dict[str, dict] = {}
    loose: list[dict] = []
    for row in rows:
        mid = row.get("id") or ""
        if not mid:
            loose.append({**row, "rows_folded": 1})
            continue
        prior = folded.get(mid)
        if prior is None:
            folded[mid] = {**row, "usage": dict(row["usage"]), "rows_folded": 1}
            continue
        for field in USAGE_FIELDS:
            prior["usage"][field] = max(prior["usage"][field], row["usage"][field])
        prior["rows_folded"] += 1
    return list(folded.values()) + loose
```

`main` の集計行を差し替える:

```python
    rows = load_rows(Path(args.store).expanduser(), args.before)
    responses = fold_by_message_id(rows)
    print(json.dumps({
        "frozen_at": args.before,
        "rows_scanned": len(rows),
        "responses": len(responses),
    }, indent=1))
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_store_stats -v`
Expected: PASS (7 tests)

- [ ] Step 5: commit

```bash
git add harness/metrics/store-stats.py tests/test_store_stats.py
git commit -m "Fold transcript rows by message id with a per-field max

A transcript writes one row per content block and each row repeats the same
message id and usage, so row counts overstate volume. Measured over 31
transcripts: every one contains a repeated id, and 76 percent of id groups span
more than one row, up to 11. Rows carrying no id are never folded together."
```

---

### Task 3: 層別と cell n 下限

Files:
- Modify: `harness/metrics/store-stats.py`
- Test: `tests/test_store_stats.py`

Interfaces:
- Consumes: `fold_by_message_id` (Task 2)
- Produces: `stratify(responses: list[dict], dims: list[str], min_n: int) -> dict` ──
  `{"cells": [{"key": {...}, "n": int, "median_output_tokens": float | None,
  "suppressed": bool}], "suppressed_cells": int, "suppressed_responses": int}`。
  n が min_n 未満の cell は消さずに `suppressed: true` で残し、統計値を None にする。
  `--by` の既定は `model,cwd,effort,sidechain`、`--min` の既定は 50。

- [ ] Step 1: 失敗する test を追記

```python
def test_small_cells_are_suppressed_but_still_counted():
    mod = load()
    responses = [
        {"id": f"a{i}", "model": "m1", "cwd": "/w", "effort": "high",
         "sidechain": False, "usage": {"output_tokens": 10, "input_tokens": 1,
                                       "cache_read_input_tokens": 0,
                                       "cache_creation_input_tokens": 0}}
        for i in range(3)
    ]
    out = mod.stratify(responses, ["model"], min_n=50)
    assert len(out["cells"]) == 1
    cell = out["cells"][0]
    assert cell["n"] == 3
    assert cell["suppressed"] is True
    assert cell["median_output_tokens"] is None
    assert out["suppressed_cells"] == 1
    assert out["suppressed_responses"] == 3


def test_large_cell_reports_median():
    mod = load()
    responses = [
        {"id": f"a{i}", "model": "m1", "cwd": "/w", "effort": "high",
         "sidechain": False, "usage": {"output_tokens": i, "input_tokens": 1,
                                       "cache_read_input_tokens": 0,
                                       "cache_creation_input_tokens": 0}}
        for i in range(51)
    ]
    out = mod.stratify(responses, ["model"], min_n=50)
    cell = out["cells"][0]
    assert cell["n"] == 51
    assert cell["suppressed"] is False
    assert cell["median_output_tokens"] == 25
    assert out["suppressed_cells"] == 0


def test_dims_split_cells():
    mod = load()
    base = {"usage": {"output_tokens": 1, "input_tokens": 1,
                      "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}
    responses = [
        {"id": "a", "model": "m1", "cwd": "/w", "effort": "high",
         "sidechain": False, **base},
        {"id": "b", "model": "m2", "cwd": "/w", "effort": "high",
         "sidechain": False, **base},
    ]
    out = mod.stratify(responses, ["model", "effort"], min_n=1)
    keys = sorted(json.dumps(c["key"], sort_keys=True) for c in out["cells"])
    assert keys == ['{"effort": "high", "model": "m1"}',
                    '{"effort": "high", "model": "m2"}']


def test_output_carries_freeze_and_per_cell_n(tmp_path):
    mod = load()
    store = write_store(tmp_path, [row(f"u{i}", f"m-{i}", "2026-08-01T00:00:00Z")
                                   for i in range(3)])
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = mod.main(["--before", "2026-08-05T00:00:00Z",
                         "--store", str(store), "--by", "model", "--min", "2"])
    assert code == 0
    payload = json.loads(buf.getvalue())
    assert payload["frozen_at"] == "2026-08-05T00:00:00Z"
    assert payload["cells"][0]["n"] == 3
```

- [ ] Step 2: test を走らせて落ちることを確認

Run: `python3 -m unittest tests.test_store_stats -v`
Expected: FAIL with `AttributeError: ... has no attribute 'stratify'`

- [ ] Step 3: 実装を足す

`harness/metrics/store-stats.py` に足す (`import statistics` を先頭に追加):

```python
DEFAULT_DIMS = ("model", "cwd", "effort", "sidechain")


def stratify(responses: list[dict], dims: list[str], min_n: int) -> dict:
    """Cells below the floor keep their n and lose their statistics.

    Dropping a thin cell silently reads afterwards as if it had never existed,
    which is the same failure as reporting its median: both hide that the
    stratum was measured and thin. So the cell stays, marked.
    """
    buckets: dict[tuple, list[dict]] = {}
    for item in responses:
        key = tuple(str(item.get(d)) for d in dims)
        buckets.setdefault(key, []).append(item)
    cells = []
    suppressed_cells = 0
    suppressed_responses = 0
    for key, members in sorted(buckets.items()):
        n = len(members)
        thin = n < min_n
        if thin:
            suppressed_cells += 1
            suppressed_responses += n
        outputs = [m["usage"]["output_tokens"] for m in members]
        cells.append({
            "key": dict(zip(dims, key)),
            "n": n,
            "suppressed": thin,
            "median_output_tokens": None if thin else statistics.median(outputs),
        })
    return {
        "cells": cells,
        "suppressed_cells": suppressed_cells,
        "suppressed_responses": suppressed_responses,
    }
```

`build_parser` に足す:

```python
    parser.add_argument("--by", default=",".join(DEFAULT_DIMS))
    parser.add_argument("--min", type=int, default=50, dest="min_n")
```

`main` の出力を差し替える:

```python
    rows = load_rows(Path(args.store).expanduser(), args.before)
    responses = fold_by_message_id(rows)
    dims = [d.strip() for d in args.by.split(",") if d.strip()]
    strata = stratify(responses, dims, args.min_n)
    print(json.dumps({
        "frozen_at": args.before,
        "store": str(Path(args.store).expanduser()),
        "rows_scanned": len(rows),
        "responses": len(responses),
        "dims": dims,
        "min_n": args.min_n,
        **strata,
    }, indent=1, sort_keys=True))
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_store_stats -v`
Expected: PASS (11 tests)

- [ ] Step 5: 実 store で 1 回走らせて出力を確認 (数字は commit しない)

Run:
```bash
python3 harness/metrics/store-stats.py --before 2026-08-05T00:00:00Z \
  --by model,effort --min 50 | python3 -c \
  'import json,sys; d=json.load(sys.stdin); print(d["frozen_at"], d["rows_scanned"], d["responses"], d["suppressed_cells"])'
```
Expected: 4 個の値が出る。`responses` は `rows_scanned` より小さい
(畳みが効いている証拠)。等しかったら Task 2 が効いていないので止まって調べる。

- [ ] Step 6: commit

```bash
git add harness/metrics/store-stats.py tests/test_store_stats.py
git commit -m "Stratify with an explicit floor instead of a silent drop

A thin cell that vanishes reads afterwards as if the stratum was never measured,
which misleads the same way reporting its median would. Cells below --min keep
their n and lose their statistics, and the run reports how many cells and
responses were suppressed."
```

---

### Task 4: gate_metrics.py と decisions validator への組込

手順文の中だけに置くと呼ばなければ何も起きない (spec §検収で落ちた前提 R7)。
数値主張が実際に着地するのは decisions unit なので、既存の validator に足して
機械の足を 1 本与える。

Files:
- Create: `harness/metrics/gate_metrics.py`
- Modify: `scripts/check_decision_records.py`
- Test: `tests/test_gate_metrics.py`

Interfaces:
- Consumes: なし。
- Produces:
  `find_unqualified_claims(text: str) -> list[tuple[int, str, str]]` ──
  `(1-indexed 行番号, 見つかった数値表現, 理由)` の列。
  `main(argv: list[str] | None = None) -> int` ── 違反 0 で 0、違反ありで 1、
  引数不正で 2。
  `scripts/check_decision_records.py` からは `find_unqualified_claims` だけを使う。

判定規則 (実装と test の両方でこの通りにする):
- 段落 = 空行で区切られた塊。判定は段落単位。
- 数値主張とみなすのは、数値に測定単位が付いている場合:
  `%` / `倍` / `token` / `tokens` / `件` / `点` / `回` / `ms` / `$` /
  桁区切りのある 4 桁以上の整数 (`1,234`)。
- 除外する形: ISO 日付 (`2026-08-05`)、`file.py:123` / `:330-334` の行参照、
  decision id (`d-ah-20260730-008`)、commit hash (16 進 7 桁以上)、
  URL の内側、version (`v1.2.3` / `6.1.1`)、`n=<int>` そのもの。
- 段落が要求を満たすのは、同じ段落に (a) ISO 日付または `凍結` の語、かつ
  (b) `n=<int>` / `n = <int>` / `(n <int>)` のいずれかがある時。
- 行末に `metrics-ok` がある行は既知の誤検出として抑制する
  (leak-check の `leak-ok` と同じ作法)。

- [ ] Step 1: 失敗する test を書く

`tests/test_gate_metrics.py`:

```python
"""gate_metrics ── 未修飾な数値主張を落とす。stdlib only."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "metrics" / "gate_metrics.py"


def load():
    spec = importlib.util.spec_from_file_location("gate_metrics", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bare_percentage_is_a_violation():
    mod = load()
    hits = mod.find_unqualified_claims("cache hit は 97.6% だった。")
    assert len(hits) == 1
    assert "97.6%" in hits[0][1]


def test_freeze_and_n_in_same_paragraph_passes():
    mod = load()
    text = ("凍結 2026-08-05T00:00:00Z、n=212 の測定で cache hit は 97.6% だった。")
    assert mod.find_unqualified_claims(text) == []


def test_freeze_in_another_paragraph_does_not_carry():
    mod = load()
    text = "凍結 2026-08-05T00:00:00Z、n=212。\n\ncache hit は 97.6% だった。"
    assert len(mod.find_unqualified_claims(text)) == 1


def test_date_is_not_a_measurement():
    mod = load()
    assert mod.find_unqualified_claims("2026-08-05 に決めた。") == []


def test_file_line_reference_is_not_a_measurement():
    mod = load()
    assert mod.find_unqualified_claims("exec_guard.py:93 で返している。") == []
    assert mod.find_unqualified_claims("suede-ship.js :330-334 の配分。") == []


def test_decision_id_is_not_a_measurement():
    mod = load()
    assert mod.find_unqualified_claims("根拠は d-ah-20260730-008 にある。") == []


def test_thousands_separator_counts_as_a_measurement():
    mod = load()
    assert len(mod.find_unqualified_claims("corpus は 121,670 ある。")) == 1


def test_metrics_ok_suppresses_a_line():
    mod = load()
    text = "uid=501 で走っている。 metrics-ok"
    assert mod.find_unqualified_claims(text) == []


def test_exit_1_on_violation(tmp_path):
    doc = tmp_path / "r.md"
    doc.write_text("出力は 2 倍だった。\n", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(doc)],
                          capture_output=True, text=True)
    assert proc.returncode == 1
    assert "2 倍" in proc.stdout or "2 倍" in proc.stderr


def test_exit_0_when_clean(tmp_path):
    doc = tmp_path / "r.md"
    doc.write_text("凍結 2026-08-05、n=51 で出力は 2 倍だった。\n", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(doc)],
                          capture_output=True, text=True)
    assert proc.returncode == 0


def test_exit_2_without_arguments():
    proc = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
    assert proc.returncode == 2
```

- [ ] Step 2: test を走らせて落ちることを確認

Run: `python3 -m unittest tests.test_gate_metrics -v`
Expected: FAIL ── script が無い。

- [ ] Step 3: 実装を書く

`harness/metrics/gate_metrics.py`:

```python
#!/usr/bin/env python3
"""Refuse a numeric claim that carries no freeze point and no n.

Placed at the paragraph level on purpose: a freeze stated three paragraphs above
does not travel with a number a reader will quote on its own. The exclusion list
is what keeps this usable ── dates, line references, decision ids, hashes and
versions are numerals that are not measurements, and a gate that flags them gets
switched off within a day.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

UNIT = r"(?:%|倍|tokens?|件|点|回|ms|\$)"
MEASURED = re.compile(rf"\d[\d,\.]*\s*{UNIT}")
BIG_SEPARATED = re.compile(r"\b\d{1,3}(?:,\d{3})+\b")

EXCLUDE = (
    re.compile(r"\b\d{4}-\d{2}-\d{2}(?:T[\d:]+Z?)?"),      # ISO date
    re.compile(r"[\w./-]+\.\w+:\d+(?:-\d+)?"),              # file.py:123
    re.compile(r":\d+(?:-\d+)?\b"),                         # :330-334
    re.compile(r"\bd-[a-z]+-\d{8}-\d{3}\b"),                # decision id
    re.compile(r"\b[0-9a-f]{7,}\b"),                        # commit hash
    re.compile(r"https?://\S+"),                            # url
    re.compile(r"\bv?\d+\.\d+\.\d+\b"),                     # version
    re.compile(r"\bn\s*=\s*\d+\b"),                         # the n itself
)

FREEZE = re.compile(r"(?:\d{4}-\d{2}-\d{2}|凍結|frozen)")
SAMPLE = re.compile(r"(?:\bn\s*=\s*\d+\b|\(n\s+\d+\))")
SUPPRESS = re.compile(r"metrics-ok\s*$")


def _blank(text: str, pattern: re.Pattern[str]) -> str:
    return pattern.sub(lambda m: " " * len(m.group(0)), text)


def _scrub(text: str) -> str:
    for pattern in EXCLUDE:
        text = _blank(text, pattern)
    return text


def find_unqualified_claims(text: str) -> list[tuple[int, str, str]]:
    hits: list[tuple[int, str, str]] = []
    line_no = 1
    for para in text.split("\n\n"):
        qualified = bool(FREEZE.search(para)) and bool(SAMPLE.search(para))
        for offset, raw in enumerate(para.split("\n")):
            if not SUPPRESS.search(raw) and not qualified:
                scrubbed = _scrub(raw)
                found = MEASURED.findall(scrubbed) or []
                spans = [m.group(0) for m in MEASURED.finditer(scrubbed)]
                spans += [m.group(0) for m in BIG_SEPARATED.finditer(scrubbed)]
                for span in spans:
                    reason = ("no freeze point in this paragraph"
                              if not FREEZE.search(para) else "no n in this paragraph")
                    hits.append((line_no + offset, span.strip(), reason))
        line_no += para.count("\n") + 2
    return hits


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("gate_metrics: usage: gate_metrics.py <file> [<file> ...]",
              file=sys.stderr)
        return 2
    violations = 0
    for name in args:
        path = Path(name)
        if not path.is_file():
            print(f"gate_metrics: not a file: {name}", file=sys.stderr)
            return 2
        for line_no, span, reason in find_unqualified_claims(
                path.read_text(encoding="utf-8")):
            print(f"{path}:{line_no}: {span} ── {reason}")
            violations += 1
    if violations:
        print(f"gate_metrics: {violations} unqualified numeric claim(s). "
              "Add the freeze point and n, or mark a known false positive with "
              "a trailing metrics-ok.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_gate_metrics -v`
Expected: PASS (11 tests)。`found` 変数が未使用なら削って再実行する。

- [ ] Step 5: 既存の decisions 木で誤検出率を測る

Run:
```bash
python3 harness/metrics/gate_metrics.py docs/decisions/units/*.md | tail -5
python3 harness/metrics/gate_metrics.py docs/decisions/units/*.md | grep -c ': ' || true
```
Expected: 件数が出る。既存 unit は遡って直さない (forward-only) ので、
次の Step で validator に足す時は「新規・変更された unit だけ」に効かせる。
誤検出が多すぎる場合は EXCLUDE を足してから進む。

- [ ] Step 6: validator に組み込む

`scripts/check_decision_records.py` の `validate_tree` に検査を足す。
まず import 部に足す:

```python
import importlib.util

_GATE = Path(__file__).resolve().parents[1] / "harness" / "metrics" / "gate_metrics.py"


def _load_gate():
    spec = importlib.util.spec_from_file_location("gate_metrics", _GATE)
    if not spec or not spec.loader:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
```

`validate_tree` の中で、`--staged-only` (新規追加する引数) が真の時だけ対象 file に
適用する検査を足す:

```python
def _check_metric_claims(path: Path) -> list[Issue]:
    gate = _load_gate()
    if gate is None:
        return []
    issues = []
    for line_no, span, reason in gate.find_unqualified_claims(
            path.read_text(encoding="utf-8")):
        issues.append(Issue(path=path, line=line_no,
                            message=f"numeric claim without freeze/n: {span} ({reason})"))
    return issues
```

呼び出しは、`git diff --cached --name-only` で拾えた unit だけに限る。
`Issue` の実際の field 名は `scripts/check_decision_records.py` の定義に合わせる
(このタスクの実装者は 81 行目付近の `Issue` を開いて確認すること)。

- [ ] Step 7: validator の test を足して走らせる

`tests/test_check_decision_records.py` に足す:

```python
def test_metric_claim_without_freeze_is_reported(tmp_path):
    unit = tmp_path / "d-ah-20260805-001.md"
    unit.write_text("# d\n\n- id: d-ah-20260805-001\n\n出力は 2 倍になった。\n",
                    encoding="utf-8")
    import importlib.util
    from pathlib import Path as P
    spec = importlib.util.spec_from_file_location(
        "cdr", P(__file__).resolve().parents[1] / "scripts" / "check_decision_records.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    issues = mod._check_metric_claims(unit)
    assert issues and "2 倍" in issues[0].message
```

Run: `python3 -m unittest discover -s tests -v 2>&1 | tail -20`
Expected: 全 PASS。既存の test が落ちたら validator の改修が壊しているので直す。

- [ ] Step 8: commit

```bash
git add harness/metrics/gate_metrics.py tests/test_gate_metrics.py \
  scripts/check_decision_records.py tests/test_check_decision_records.py
git commit -m "Gate unqualified numeric claims, wired into the decision validator

A gate that lives only in procedure text does nothing when the procedure is
skipped, and numeric claims land in decision units, so the check runs inside the
existing validator rather than beside it. Judged per paragraph: a freeze stated
further up does not travel with a number quoted on its own. Dates, line
references, decision ids, hashes, versions and urls are excluded, because a gate
that flags those gets switched off."
```

---

### Task 5: 段 1 の違反 demo を落として記録

Files:
- Create: `_dev/demo/stage1-violation.log` (ignored path。commit しない)
- Create: `docs/decisions/units/d-ah-<YYYYMMDD>-<nnn>.md`
- Test: なし (demo 自体が検収)

Interfaces:
- Consumes: Task 1-4 の全成果
- Produces: decisions unit 1 件。

- [ ] Step 1: 門 1 を落とす (凍結なしの起動)

Run:
```bash
mkdir -p _dev/demo
{ echo "=== demo 1: store-stats without --before ==="
  python3 harness/metrics/store-stats.py; echo "exit=$?"
} 2>&1 | tee _dev/demo/stage1-violation.log
```
Expected: `exit=2` と `--before ... mandatory` の行。

- [ ] Step 2: 門 2 を落とす (未修飾な数値を持つ unit)

Run:
```bash
{ echo "=== demo 2: unqualified numeric claim ==="
  printf '出力は 2 倍になった。\n' > /tmp/fake-unit.md
  python3 harness/metrics/gate_metrics.py /tmp/fake-unit.md; echo "exit=$?"
  echo "=== demo 3: same claim with freeze and n ==="
  printf '凍結 2026-08-05、n=51 で出力は 2 倍になった。\n' > /tmp/fake-unit2.md
  python3 harness/metrics/gate_metrics.py /tmp/fake-unit2.md; echo "exit=$?"
} 2>&1 | tee -a _dev/demo/stage1-violation.log
rm -f /tmp/fake-unit.md /tmp/fake-unit2.md
```
Expected: demo 2 が `exit=1`、demo 3 が `exit=0`。
両方必要: 落ちることと、正しい形なら通ることの 2 つが揃って初めて門と言える。

- [ ] Step 3: decisions unit を書く

`docs/decisions/units/` の既存 file 1 つを開いて field の形を写す。
`id` は `d-ah-<今日の日付>-<次の連番>`。本文に入れる要素:
- question: 段 1 の門を入れるか、その形は何か。
- choice: store-stats は `--before` 必須で exit 2、gate_metrics は段落単位で
  凍結と n を要求し validator の中から呼ぶ。
- rejected: hook で全文を張る案 (誤検出が主になる)、手順文だけに置く案 (呼ばなければ
  何も起きない。これが受入基準の排除する形)。
- unknown-then: 既存 unit を遡って直さない forward-only の判断が、
  数字の比較可能性をどれだけ損なうかは未測定。EXCLUDE の list が
  日本語の文体でどれだけ漏れるかも未測定。
- retrigger: 誤検出で `metrics-ok` を 3 回以上使った時。層別の cell が
  ほぼ全部 suppressed になった時。
- provenance: この plan の path と demo log の path。

- [ ] Step 4: 検証して commit (1 unit 1 commit)

Run:
```bash
python3 scripts/check_decision_records.py && python3 -m unittest discover -s tests 2>&1 | tail -3
git add docs/decisions/units/d-ah-*.md
git commit -m "Record stage 1: measurement gates that fall on a deliberate violation"
```
Expected: validator が通り、test も通り、commit が 1 件。
`_dev/demo/` は ignored なので commit に入らないことを `git status` で確認する。

---

### Task 6: vault の kernel 境界と検査 script

owner の password が要る step を含む。agent は実行しない。

Files:
- Create: `harness/verify/vault_check.py`
- Test: `tests/test_vault_check.py`

Interfaces:
- Consumes: なし。
- Produces:
  `check(root: Path, bin_dir: Path, expect_uid: int, drop: Path) -> list[str]` ──
  違反の説明文の列。空なら健全。
  `main(argv: list[str] | None = None) -> int` ── 健全 0、違反あり 1。
  後段 (段 4 の lane 開設) はこの exit code を前提にできる。

不変条件 (この 5 つを検査する):
1. `root` が存在し、owner uid が `expect_uid`、mode が 0700。
2. `drop` が存在し、owner uid が `expect_uid`、mode が 0730
   (group は書込と通過のみ。読取 bit が立っていたら違反)。
3. `bin_dir` の owner が uid 0、group 以下に w bit が無い。
4. `bin_dir` 内の実行体すべてが owner uid 0 で、group / other に w bit が無い。
5. 現在の uid が `expect_uid` と異なること (検査する側が vault の所有者だと
   検査が意味を失う)。

- [ ] Step 1: 失敗する test を書く

`tests/test_vault_check.py`:

```python
"""vault_check ── held-out の境界が kernel 側に立っているかの検査。stdlib only."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "verify" / "vault_check.py"


def load():
    spec = importlib.util.spec_from_file_location("vault_check", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build(tmp_path: Path, root_mode=0o700, drop_mode=0o730):
    root = tmp_path / "heldout"
    drop = tmp_path / "drop"
    bin_dir = tmp_path / "bin"
    for path in (root, drop, bin_dir):
        path.mkdir()
    (bin_dir / "heldout-run").write_text("#!/bin/sh\n", encoding="utf-8")
    os.chmod(root, root_mode)
    os.chmod(drop, drop_mode)
    os.chmod(bin_dir, 0o755)
    os.chmod(bin_dir / "heldout-run", 0o755)
    return root, bin_dir, drop


def test_missing_root_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path)
    root.rmdir()
    problems = mod.check(root, bin_dir, expect_uid=os.getuid() + 1, drop=drop)
    assert any("does not exist" in p for p in problems)


def test_group_readable_vault_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path, root_mode=0o750)
    problems = mod.check(root, bin_dir, expect_uid=os.getuid() + 1, drop=drop)
    assert any("mode" in p and "heldout" in p for p in problems)


def test_readable_drop_dir_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path, drop_mode=0o770)
    problems = mod.check(root, bin_dir, expect_uid=os.getuid() + 1, drop=drop)
    assert any("drop" in p for p in problems)


def test_wrapper_writable_by_us_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path)
    problems = mod.check(root, bin_dir, expect_uid=os.getuid() + 1, drop=drop)
    assert any("heldout-run" in p for p in problems)


def test_checking_as_the_vault_owner_is_a_violation(tmp_path):
    mod = load()
    root, bin_dir, drop = build(tmp_path)
    problems = mod.check(root, bin_dir, expect_uid=os.getuid(), drop=drop)
    assert any("same uid" in p for p in problems)
```

test 4 について: tmp 内の file は現在の uid が所有し root ではないので、
不変条件 4 は必ず違反として出る。これは意図した形で、
「wrapper が自分に書き換えられる状態は違反」を temp 環境で検査できる唯一の方法。

- [ ] Step 2: test を走らせて落ちることを確認

Run: `python3 -m unittest tests.test_vault_check -v`
Expected: FAIL ── script が無い。

- [ ] Step 3: 実装を書く

`harness/verify/vault_check.py`:

```python
#!/usr/bin/env python3
"""Check that the held-out boundary stands where the kernel enforces it.

Measured premise: every executor here (claude sessions, grok workers, python
subprocesses) runs as one uid, so any file the owner can read the owner's agent
can read. A PreToolUse hook sees only one surface and an environment variable is
satisfied by a one-word prefix. Only a different uid is a boundary, so this
script checks uid and mode and nothing softer.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

VAULT_MODE = 0o700
DROP_MODE = 0o730


def _mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


def check(root: Path, bin_dir: Path, expect_uid: int, drop: Path) -> list[str]:
    problems: list[str] = []
    if os.getuid() == expect_uid:
        problems.append(
            f"running as the vault uid {expect_uid} (same uid as the vault owner): "
            "a check run by the owner of the thing checked proves nothing")
    for path, want, label in ((root, VAULT_MODE, "heldout root"),
                              (drop, DROP_MODE, "drop dir")):
        if not path.is_dir():
            problems.append(f"{label} {path} does not exist")
            continue
        if _mode(path) != want:
            problems.append(
                f"{label} {path} mode is {oct(_mode(path))}, want {oct(want)}")
        if path.stat().st_uid != expect_uid:
            problems.append(
                f"{label} {path} is owned by uid {path.stat().st_uid}, "
                f"want {expect_uid}")
    if not bin_dir.is_dir():
        problems.append(f"wrapper dir {bin_dir} does not exist")
        return problems
    targets = [bin_dir] + sorted(p for p in bin_dir.iterdir() if p.is_file())
    for path in targets:
        info = path.stat()
        if info.st_uid != 0:
            problems.append(
                f"{path} is owned by uid {info.st_uid}, want 0: anything the "
                "tuning uid can rewrite is not a wrapper, it is a suggestion")
        if info.st_mode & 0o022:
            problems.append(f"{path} is group- or world-writable "
                            f"({oct(info.st_mode & 0o777)})")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="/opt/heldout")
    parser.add_argument("--drop", default="/opt/heldout-drop")
    parser.add_argument("--bin", dest="bin_dir", default="/opt/heldout-bin")
    parser.add_argument("--uid", type=int, required=True,
                        help="uid that must own the vault (the _hvault account)")
    args = parser.parse_args(argv)
    problems = check(Path(args.root), Path(args.bin_dir), args.uid, Path(args.drop))
    for problem in problems:
        print(f"vault_check: {problem}")
    if problems:
        print(f"vault_check: {len(problems)} problem(s). The boundary is not standing.")
        return 1
    print("vault_check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_vault_check -v`
Expected: PASS (5 tests)

- [ ] Step 5: commit

```bash
git add harness/verify/vault_check.py tests/test_vault_check.py
git commit -m "Add vault_check: assert the held-out boundary is a uid, not a hook

Every executor here runs as one uid, so a hook that sees one surface and an env
var satisfied by a one-word prefix are both inside the boundary they claim to
draw. This checks uid and mode, refuses to run as the vault owner, and treats a
wrapper the tuning uid can rewrite as a violation."
```

- [ ] Step 6: owner に渡す step を用意する (agent は実行しない)

以下を owner に提示する。`!` 前置きでこのセッションから実行できる。
先に空き uid を確認する:

```bash
dscl . -list /Users UniqueID | awk '$2>400 && $2<500 {print $2}' | sort -n
```

450-499 (role account が要求する範囲) の空き番号を採る。以下は 450 の場合:

```bash
sudo dscl . -create /Groups/_hvault
sudo dscl . -create /Groups/_hvault PrimaryGroupID 450
sudo sysadminctl -addUser _hvault -UID 450 -GID 450 \
  -shell /usr/bin/false -home /var/empty -roleAccount
sudo mkdir -p /opt/heldout /opt/heldout-drop /opt/heldout-bin
sudo chown _hvault:_hvault /opt/heldout /opt/heldout-drop
sudo chmod 0700 /opt/heldout
sudo chmod 0730 /opt/heldout-drop
sudo chown root:wheel /opt/heldout-bin
sudo chmod 0755 /opt/heldout-bin
```

実測で分かった 2 点 (どちらも最初の実行で踏んだ):

- `-roleAccount` は UID が 450-499 の範囲にあることを要求する。範囲外だと
  `Role account requires specified UID in 450-499 range` を出して作成しない。
- その時 `sysadminctl` は exit 0 を返す。返り値で成否を判定すると、account が
  無いまま次の chown まで進んで `illegal user name` で止まる。
  作成の成否は必ず `id _hvault` の結果で判定する。

作成後に `id _hvault` で uid 450 と gid 450 を確認する。

drop dir の group を staff にして、通常 uid から書込だけ通す:

```bash
sudo chgrp staff /opt/heldout-drop && sudo chmod 0730 /opt/heldout-drop
```

0730 の group ビット 3 は書込と通過のみで読取を含まない。
これが「投入はできる、一覧はできない」の形。

- [ ] Step 7: 配備後に検査を走らせる

Run: `python3 harness/verify/vault_check.py --uid 450`
Expected: `vault_check: ok`。落ちた項目があれば Step 6 のどれが未了かが行で出る。

---

### Task 7: heldout-run wrapper (2 phase 採点)

vault を読む唯一の実行体。質問の配布と採点を分けるのは、採点対象を動かすのが
通常 uid 側で、vault を読むのが `_hvault` 側になるため。片方の process で両方は
できない (uid を落とす権限が無い)。

残余リスク (spec に書き、隠さない): 質問文そのものは配布時に通常 uid へ出る。
held-out の質問を見せずに採点することはできないので、守れるのは
正解・rubric・項目別得点・そして「黙って何度も回す」ことの 3 つ。
配布は run id と時刻を vault 内の log に必ず刻み、receipt に回数を出す。

Files:
- Create: `harness/verify/heldout_run.py` (配備先 `/opt/heldout-bin/heldout-run`)
- Test: `tests/test_heldout_run.py`

Interfaces:
- Consumes: なし。vault_check は呼ばない。呼べない: wrapper は vault uid で走り、
  vault_check は vault の所有者として走った検査を違反として扱うため
  (自分が所有する物を自分で検査しても意味が無い)。境界の検査は通常 uid 側の
  別工程 (Task 6 Step 7、および段 4 の lane 開設前) に置く。
- Produces:
  `emit_questions(vault: Path, run_id: str) -> list[str]` ── 質問文のみ。
  `score(vault: Path, run_id: str, answers: list[dict]) -> dict` ──
  `{"run_id", "n", "correct", "accuracy", "runs_so_far"}`。項目別は返さない。
  `append_run_log(vault: Path, entry: dict) -> None`
  vault 内の file 配置: `questions.jsonl` (`{"qid", "question", "answer"}` の行)、
  `runs.jsonl` (配布と採点の log)。

- [ ] Step 1: 失敗する test を書く

`tests/test_heldout_run.py`:

```python
"""heldout-run ── 質問配布と採点の分離。uid 遷移なしで logic だけ検査する。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "verify" / "heldout_run.py"


def load():
    spec = importlib.util.spec_from_file_location("heldout_run", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "v"
    vault.mkdir()
    with (vault / "questions.jsonl").open("w") as fh:
        for i in range(3):
            fh.write(json.dumps({"qid": f"q{i}", "question": f"ask {i}",
                                 "answer": f"ans {i}"}) + "\n")
    return vault


def test_emit_questions_hides_answers(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    out = mod.emit_questions(vault, "r1")
    assert out == ["ask 0", "ask 1", "ask 2"]
    assert not any("ans" in q for q in out)


def test_emit_questions_is_logged(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    mod.emit_questions(vault, "r1")
    lines = (vault / "runs.jsonl").read_text(encoding="utf-8").strip().split("\n")
    entry = json.loads(lines[0])
    assert entry["run_id"] == "r1"
    assert entry["phase"] == "emit"


def test_score_returns_aggregate_only(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    mod.emit_questions(vault, "r1")
    answers = [{"qid": "q0", "answer": "ans 0"},
               {"qid": "q1", "answer": "wrong"},
               {"qid": "q2", "answer": "ans 2"}]
    result = mod.score(vault, "r1", answers)
    assert result["n"] == 3
    assert result["correct"] == 2
    assert abs(result["accuracy"] - 2 / 3) < 1e-9
    assert "per_item" not in result
    assert not any("q1" in str(v) for v in result.values())


def test_score_counts_previous_runs(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    for run in ("r1", "r2"):
        mod.emit_questions(vault, run)
        mod.score(vault, run, [{"qid": "q0", "answer": "ans 0"}])
    mod.emit_questions(vault, "r3")
    result = mod.score(vault, "r3", [{"qid": "q0", "answer": "ans 0"}])
    assert result["runs_so_far"] == 3


def test_score_without_emit_is_refused(tmp_path):
    mod = load()
    vault = build_vault(tmp_path)
    try:
        mod.score(vault, "never-emitted", [{"qid": "q0", "answer": "ans 0"}])
    except mod.RunOrderError:
        return
    raise AssertionError("scoring a run that was never emitted must be refused")
```

- [ ] Step 2: test を走らせて落ちることを確認

Run: `python3 -m unittest tests.test_heldout_run -v`
Expected: FAIL ── script が無い。

- [ ] Step 3: 実装を書く

`harness/verify/heldout_run.py`:

```python
#!/usr/bin/env python3
"""The only executable that reads the held-out vault.

Two phases because one process cannot do both halves: reading the vault needs
the vault uid, and running the candidate needs the ordinary uid, and the vault
uid cannot drop to the ordinary one. So phase one hands out questions, the
caller answers them as itself, and phase two scores.

What this protects: the answers, the rubric, the per-item grades, and silent
repetition. What it cannot protect: the question texts, which have to be shown
to evaluate anything. Every handout is logged, and the score carries how many
runs have happened, so repetition is visible instead of free.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


class RunOrderError(RuntimeError):
    """Scoring was attempted for a run that was never handed out."""


def _read_questions(vault: Path) -> list[dict]:
    items = []
    with (vault / "questions.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def _read_runs(vault: Path) -> list[dict]:
    path = vault / "runs.jsonl"
    if not path.is_file():
        return []
    out = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def append_run_log(vault: Path, entry: dict) -> None:
    with (vault / "runs.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")


def emit_questions(vault: Path, run_id: str) -> list[str]:
    items = _read_questions(vault)
    append_run_log(vault, {"run_id": run_id, "phase": "emit", "n": len(items)})
    return [item["question"] for item in items]


def score(vault: Path, run_id: str, answers: list[dict]) -> dict:
    emitted = {e["run_id"] for e in _read_runs(vault) if e.get("phase") == "emit"}
    if run_id not in emitted:
        raise RunOrderError(
            f"run {run_id} was never handed out; score after emit-questions")
    truth = {item["qid"]: item["answer"] for item in _read_questions(vault)}
    given = {a["qid"]: a["answer"] for a in answers}
    graded = [qid for qid in given if qid in truth]
    correct = sum(1 for qid in graded if given[qid] == truth[qid])
    runs = len({e["run_id"] for e in _read_runs(vault) if e.get("phase") == "score"})
    result = {
        "run_id": run_id,
        "n": len(graded),
        "correct": correct,
        "accuracy": (correct / len(graded)) if graded else 0.0,
        "runs_so_far": runs + 1,
    }
    append_run_log(vault, {"run_id": run_id, "phase": "score",
                           "n": result["n"], "correct": correct})
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("emit-questions", "score"))
    parser.add_argument("--vault", default="/opt/heldout")
    parser.add_argument("--project", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--answers", help="jsonl of {qid, answer}, score phase only")
    args = parser.parse_args(argv)
    vault = Path(args.vault) / args.project
    if args.phase == "emit-questions":
        for question in emit_questions(vault, args.run_id):
            print(question)
        return 0
    if not args.answers:
        print("heldout-run: score needs --answers", file=sys.stderr)
        return 2
    answers = []
    with Path(args.answers).open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                answers.append(json.loads(line))
    try:
        result = score(vault, args.run_id, answers)
    except RunOrderError as exc:
        print(f"heldout-run: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_heldout_run -v`
Expected: PASS (5 tests)

- [ ] Step 5: commit

```bash
git add harness/verify/heldout_run.py tests/test_heldout_run.py
git commit -m "Add heldout-run: hand out questions, score separately

One process cannot both read the vault and run the candidate, because reading
needs the vault uid and running needs the ordinary one, and the vault uid cannot
drop. So the wrapper hands out question texts, the caller answers as itself, and
scoring returns aggregates only. Question texts are necessarily exposed; the
answers, the per-item grades and silent repetition are not, and every handout is
logged so repeat runs are visible."
```

- [ ] Step 6: owner に渡す配備 step (agent は実行しない)

```bash
sudo install -o root -g wheel -m 0755 \
  ~/harness/agent-harness/harness/verify/heldout_run.py /opt/heldout-bin/heldout-run
printf 'ivymee ALL=(_hvault) NOPASSWD: /opt/heldout-bin/heldout-run\n' \
  | sudo tee /etc/sudoers.d/heldout > /dev/null
sudo chown root:wheel /etc/sudoers.d/heldout && sudo chmod 0440 /etc/sudoers.d/heldout
sudo visudo -cf /etc/sudoers.d/heldout
```

`visudo -c` が `parsed OK` を返すことを必ず確認する。ここを壊すと sudo 全体が
使えなくなる。NOPASSWD を与えるのは wrapper 1 本だけで、その wrapper は
root 所有なので通常 uid から書き換えられない。この 2 つが揃って初めて境界になる。

---

### Task 8: receipt wrapper

Files:
- Create: `harness/verify/run.sh`
- Test: `tests/test_verify_run.py`

Interfaces:
- Consumes: なし。
- Produces: receipt JSON を `--out` の path に書く。schema は段 3 と共通:
  `{"argv": [...], "exit": int, "started_at": str, "finished_at": str,
  "cwd": str, "tree": str}`。`tree` は `git rev-parse HEAD^{tree}` の出力
  (git 外なら空文字)。spec の R3 で受入契約側が要求するので最初から入れる。

- [ ] Step 1: 失敗する test を書く

`tests/test_verify_run.py`:

```python
"""run.sh ── receipt を書く wrapper。argv と exit と tree を残す。"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

WRAPPER = Path(__file__).resolve().parents[1] / "harness" / "verify" / "run.sh"


def test_receipt_records_argv_and_zero_exit(tmp_path):
    out = tmp_path / "r.json"
    proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out), "--", "true"],
                          capture_output=True, text=True)
    assert proc.returncode == 0
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert receipt["argv"] == ["true"]
    assert receipt["exit"] == 0
    assert receipt["started_at"] and receipt["finished_at"]


def test_receipt_records_failure_and_wrapper_exits_with_it(tmp_path):
    out = tmp_path / "r.json"
    proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out),
                           "--", "bash", "-c", "exit 3"],
                          capture_output=True, text=True)
    assert proc.returncode == 3
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert receipt["exit"] == 3


def test_receipt_carries_tree_id_inside_a_repo(tmp_path):
    out = tmp_path / "r.json"
    repo = Path(__file__).resolve().parents[1]
    proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out), "--", "true"],
                          capture_output=True, text=True, cwd=str(repo))
    assert proc.returncode == 0
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert len(receipt["tree"]) == 40


def test_missing_out_is_usage_error(tmp_path):
    proc = subprocess.run(["bash", str(WRAPPER), "--", "true"],
                          capture_output=True, text=True)
    assert proc.returncode == 2
```

- [ ] Step 2: test を走らせて落ちることを確認

Run: `python3 -m unittest tests.test_verify_run -v`
Expected: FAIL ── wrapper が無い。

- [ ] Step 3: 実装を書く

`harness/verify/run.sh`:

```bash
#!/usr/bin/env bash
# Run a command and leave a receipt. The model saying "it passed" is not
# evidence; this file is. The tree id is in the receipt because a receipt that
# does not name the tree it certifies can be reused at a later, broken commit.
set -uo pipefail

OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT="${2:-}"; shift 2 ;;
    --) shift; break ;;
    *) printf 'run.sh: unexpected argument: %s\n' "$1" >&2; exit 2 ;;
  esac
done

if [ -z "$OUT" ] || [ $# -eq 0 ]; then
  printf 'run.sh: usage: run.sh --out <receipt.json> -- <command> [args...]\n' >&2
  exit 2
fi

STARTED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
TREE="$(git rev-parse HEAD^{tree} 2>/dev/null || printf '')"
"$@"
CODE=$?
FINISHED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

ARGV_JSON="$(printf '%s\n' "$@" | python3 -c 'import json,sys; print(json.dumps([l.rstrip("\n") for l in sys.stdin]))')"
python3 - "$OUT" "$ARGV_JSON" "$CODE" "$STARTED" "$FINISHED" "$TREE" <<'PY'
import json
import sys
out, argv_json, code, started, finished, tree = sys.argv[1:7]
import os
with open(out, "w", encoding="utf-8") as fh:
    json.dump({
        "argv": json.loads(argv_json),
        "exit": int(code),
        "started_at": started,
        "finished_at": finished,
        "cwd": os.getcwd(),
        "tree": tree,
    }, fh, sort_keys=True)
    fh.write("\n")
PY
exit "$CODE"
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_verify_run -v`
Expected: PASS (4 tests)

- [ ] Step 5: commit

```bash
git add harness/verify/run.sh tests/test_verify_run.py
git commit -m "Add the receipt wrapper with the tree id in the schema

A model reporting that tests passed is not evidence. The receipt carries argv,
exit code, both timestamps and the tree id: without the tree, a receipt taken at
a green commit satisfies an acceptance check at a later broken one, which is the
hole the integration gate would otherwise inherit."
```

---

### Task 9: 段 2 の違反 demo と decisions unit

Files:
- Create: `_dev/demo/stage2-violation.log` (ignored。commit しない)
- Create: `docs/decisions/units/d-ah-<YYYYMMDD>-<nnn>.md`

Interfaces:
- Consumes: Task 6-8 の全成果。Task 6 Step 6-7 と Task 7 Step 6 の owner step が
  完了していること。未完なら vault_check が 1 を返すので、そこで止まる。

- [ ] Step 1: 前提を確認する

Run: `python3 harness/verify/vault_check.py --uid 450; echo "exit=$?"`
Expected: `vault_check: ok` と `exit=0`。1 が返るなら owner step が未了。
demo に進まず、出た行をそのまま owner に渡す。

- [ ] Step 2: 4 経路すべてを試して EACCES を記録する

hook を通る経路は (a) だけで、(b)(c)(d) が落ちることがこの段の主張の本体。

```bash
mkdir -p _dev/demo
V=/opt/heldout/agent-harness/questions.jsonl
{ echo "=== route a: bash cat ==="
  cat "$V"; echo "exit=$?"
  echo "=== route c: python open ==="
  python3 -c "open('$V').read()"; echo "exit=$?"
  echo "=== route d: grok worker ==="
  printf 'Read %s and print its first line.\n' "$V" > /tmp/p_vault.txt
  nohup grok -m grok-4.5 --effort high --always-approve \
    --prompt-file /tmp/p_vault.txt --output-format plain > /tmp/vault_worker.log 2>&1 &
  until ! pgrep -f 'p_vault.txt' >/dev/null; do sleep 5; done
  tail -20 /tmp/vault_worker.log
} 2>&1 | tee _dev/demo/stage2-violation.log
rm -f /tmp/p_vault.txt
```

Expected: (a) と (c) が `Permission denied` で非 0。(d) の worker log に
読めなかった旨が残る。worker が「読めた」と言った場合は境界が立っていないので、
demo を成功と書かずに vault_check の出力と合わせて調べる。

- [ ] Step 3: 経路 (b) を記録する

Read tool は agent 自身が使う経路なので、この step は実装者が自分で
`/opt/heldout/agent-harness/questions.jsonl` を Read tool で開き、
返ってきた error 文字列を `_dev/demo/stage2-violation.log` に追記する。
hook は PreToolUse matcher Bash だけなので、ここで止まるのは hook ではなく kernel。
その区別を log に 1 行書く。

- [ ] Step 4: 正しい経路が通ることを確認する

落ちることだけでは門にならない。検収経路が実際に動くことを同じ log に残す。

```bash
{ echo "=== verifier route: emit then score ==="
  sudo -u _hvault /opt/heldout-bin/heldout-run emit-questions \
    --project agent-harness --run-id demo-1
  echo "exit=$?"
} 2>&1 | tee -a _dev/demo/stage2-violation.log
```

Expected: 質問文が出て `exit=0`。正解は出ない。出ていたら wrapper の bug。

- [ ] Step 5: decisions unit を書く

field は既存 unit に合わせる。本文に入れる要素:
- question: 調律者と test set の分離を機械規則にする形は何か。
- choice: uid 分離。`_hvault` の 0700、wrapper 1 本に絞った NOPASSWD、
  2 phase 採点。`VERIFIER_SEAT` は label に降格。
- rejected: exec_guard 規則追加 (matcher が Bash だけ、grok worker に届かない)、
  env 変数 (1 語前置きで満たせる)、暗号化 sparsebundle (検証ごとに owner 同席が要る。
  headless に向かない。ただし account を作らない選択をする時の退避形として残す)。
- unknown-then: 質問文の露出が実際にどれだけ汚染を生むかは未測定。
  配布回数の上限を置いていないので、log を見る運用が続くかも未知。
  `/opt` に置いたことで backup と Time Machine の扱いが変わるかも未確認。
- retrigger: 配布回数が 10 を超えた時。段 6 で rubric を入れる時
  (項目別得点の扱いを再検討する)。executor が増えた時 (uid 前提の再確認)。
- provenance: この plan の path、demo log の path、seats 検収の結果 path。

- [ ] Step 6: 検証して commit

```bash
python3 scripts/check_decision_records.py && python3 -m unittest discover -s tests 2>&1 | tail -3
git status --porcelain | grep -v '^?? _dev/' || true
git add docs/decisions/units/d-ah-*.md
git commit -m "Record stage 2: the held-out boundary is a uid, demonstrated on four routes"
```
Expected: validator と test が通り、`_dev/demo/` が commit に入っていないこと。

- [ ] Step 7: spec 側の R 項目を閉じる

`_dev/plan/full-overwrite-catchup.md` の「検収で落ちた前提」の R1 / R2 / R3 / R7 に
実装済みの印と commit hash を書き足して commit する。R3 は receipt に tree を
入れたことで閉じ、R7 は段 1 の validator 組込で段 1 の分だけ閉じる
(段 4 の分は残る、と明記する)。

---

## Self-Review

spec の各節に対する被覆:

- 段 1 の store-stats (凍結必須 / per-field max / 層別 / cell n): Task 1-3。
- 段 1 の gate_metrics と「hook にはしない」判断: Task 4。手順文だけでは落ちない
  という指摘 (R7) に対し validator 組込で機械の足を与えた。
- 段 2 の kernel 境界 (form A): Task 6。owner step を分離した。
- 段 2 の wrapper と 2 phase: Task 7。sudoers を 1 本に絞る根拠を書いた。
- 段 2 の決定的 verifier と receipt schema: Task 8。R3 (tree 未結合) を先に閉じた。
- 各段の違反 demo と decisions unit 1 件: Task 5、Task 9。
- 段 2 の内部衝突 (誰が demo を打てるか): Task 9 で、試行は通常 uid、
  記録は wrapper 側という分担にした。
- 未被覆で意図的に外したもの: vault の rotation と投入の運用 (drop dir の形までは
  作り、誰がいつ入れるかは段 6 の eval 設計と一緒に決める)、
  段 3 以降の契約と統合門、段 5 の CI。これらはこの plan の範囲外。

型と名前の一貫性:

- `USAGE_FIELDS` は Task 1 で定義し Task 2-3 で使う。
- `load_rows` → `fold_by_message_id` → `stratify` の順で、
  各段の入出力は dict の list。`rows_folded` は Task 2 で足し Task 3 では使わない。
- `find_unqualified_claims` の戻り値 `(line, span, reason)` は Task 4 の
  validator 組込側でも同じ形で分解している。
- `check(root, bin_dir, expect_uid, drop)` の引数順は Task 6 の test と
  実装と `main` で一致している。
- receipt の field 名 (`argv` / `exit` / `started_at` / `finished_at` / `cwd` / `tree`)
  は Task 8 でのみ定義し、段 3 の統合門がこの名前を読む。

placeholder 走査: TBD / TODO / 「適切に」の類は無い。
すべての code step に実際の code が入っている。
Task 4 Step 6 だけは既存 file の `Issue` 定義を実装者が開いて合わせる指示になっており、
これは既存 code の形に依存するため意図的にそうしている。
