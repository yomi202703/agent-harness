# 段 3 [族A] 受入契約 + receipt ── 実装 plan

> For agentic workers: 1 task = 1 worker。fresh worker を task ごとに立てる。
> step は `- [ ]` で追える形にしてある。

Goal: lane の受入条件を機械可読な契約 file に固定し、統合を唯一の門 (`integrate.sh`)
に通す。門は receipt が揃って全 exit 0、かつ diff が契約の内側にある時だけ通る。

Architecture: 純関数 4 本 (contract / scope / receipts / fixgate) を先に作り、
`integrate.sh` はそれらを呼ぶだけの薄い層にする。強制は git の
`reference-transaction` hook (全 executor に効く) と exec_guard 規則
(claude session のみ) の 2 層。

Tech Stack: python3 標準 library のみ (`tomllib` / `hashlib` / `fnmatch` /
`subprocess`)、bash、git 2.50。

## Global Constraints

- test は `unittest.TestCase` の class で書く。pytest 形式の自由関数
  (`tmp_path` fixture) は既定コマンド `python3 -m unittest discover -s tests` が
  0 件収集で黙って飛ばす。実測: 既存 file のうち 3 つがこの状態にある。
- 標準 library のみ。third-party import を足さない。
- `_dev/` は ignore 済みの protected state。生成物 (receipt / attestation) は
  その下に置き、commit しない。
- absolute な home path を tracked file に書かない (pre-commit の leak-check が落とす)。
- 数値主張を decisions unit に書く時は同一段落に凍結時点と n を置く
  (`harness/metrics/gate_metrics.py` が staged unit を落とす)。

## 骨格

```structure
 契約 (tracked, main に commit)                registry (tracked, append-only)
 │ contracts/<lane>.toml                       │ harness/farm/lanes.jsonl
 │  owned_paths / forbidden_paths              │  lane / worktree / contract
 │  acceptance[] / test_paths                  │  contract_sha256  ← 錨は契約の外
 │  on_deviation                               │  base_commit / opened_at
 │                                             │
 │                        T1 contract.py ──────┤ T2 registry.py
 │                         load / canonical / sha256
 │
 ├─ lane worktree で作業
 │   └─ run.sh --out _dev/farm/receipts/<lane>/<name>.json -- <acceptance cmd>
 │        receipt: argv / exit / tree / 時刻
 │
 └─ integrate.sh <lane>                        T6
     │ (a) tree clean ............ git status --porcelain が空
     │ (b) 契約 sha256 一致 ...... registry の値と現物
     │ (c) diff が契約の内側 ..... T3 scope.py
     │ (d) receipt 全 exit 0 ..... T4 receipts.py  ← tree 一致も見る (R3 の統合側)
     │ (e) 対象は commit ID ...... branch 名を解決してから使う
     │ (f) fix commit に test ..... T5 fixgate.py
     │
     ├─→ どれか欠けたら 1 行ずつ出して exit 1 ────────────→ 統合しない
     │
     └─ 全通過 → attest mint (_dev/farm/attest/<sha>.json) → git merge --no-ff
                                        │
                                        │  T7 reference-transaction hook
                                        └─ main への merge commit で第 2 親が
                                           registry の lane head なら attestation 必須
                                           無ければ ref 更新を拒否 (全 executor)

 T8 exec_guard: lane worktree 内の素の git merge / rebase を deny (claude のみ)
```

---

### Task 1: 契約 file の読取と canonical hash

Files:
- Create: `harness/farm/contract.py`
- Create: `harness/farm/__init__.py` (空)
- Create: `contracts/example-lane.toml`
- Test: `tests/test_farm_contract.py`

Interfaces:
- Consumes: なし
- Produces:
  - `load(path: Path) -> Contract` ── `Contract` は dataclass。欄は
    `lane: str`, `owned_paths: list[str]`, `forbidden_paths: list[str]`,
    `acceptance: list[Acceptance]`, `test_paths: list[str]`, `on_deviation: str`
  - `Acceptance` dataclass: `name: str`, `command: list[str]`
  - `canonical_payload(data: dict) -> str`
  - `sha256_of(path: Path) -> str`
  - `ContractError(ValueError)`

- [ ] Step 1: 失敗する test を書く

```python
"""契約 file ── 欄の検証と、file 名や書式ゆらぎに依らない hash。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "contract.py"

GOOD = """
lane = "demo"
owned_paths = ["harness/farm/**"]
forbidden_paths = ["docs/decisions/**"]
on_deviation = "stop_and_report"

[[acceptance]]
name = "tests"
command = ["python3", "-m", "unittest", "discover", "-s", "tests"]
"""


def load_module():
    spec = importlib.util.spec_from_file_location("farm_contract", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, text: str, name: str = "c.toml") -> Path:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_load_returns_all_five_fields(self):
        c = self.mod.load(self.write(GOOD))
        self.assertEqual(c.lane, "demo")
        self.assertEqual(c.owned_paths, ["harness/farm/**"])
        self.assertEqual(c.forbidden_paths, ["docs/decisions/**"])
        self.assertEqual(c.on_deviation, "stop_and_report")
        self.assertEqual(c.acceptance[0].name, "tests")
        self.assertEqual(c.acceptance[0].command[:3], ["python3", "-m", "unittest"])

    def test_test_paths_has_a_default(self):
        c = self.mod.load(self.write(GOOD))
        self.assertIn("tests/**", c.test_paths)

    def test_missing_owned_paths_is_refused(self):
        text = GOOD.replace('owned_paths = ["harness/farm/**"]\n', "")
        with self.assertRaises(self.mod.ContractError):
            self.mod.load(self.write(text))

    def test_empty_acceptance_is_refused(self):
        """受入条件ゼロの契約は、門を通したことにならない。"""
        text = GOOD.split("[[acceptance]]")[0]
        with self.assertRaises(self.mod.ContractError):
            self.mod.load(self.write(text))

    def test_on_deviation_must_be_stop_and_report(self):
        text = GOOD.replace('"stop_and_report"', '"continue"')
        with self.assertRaises(self.mod.ContractError):
            self.mod.load(self.write(text))

    def test_hash_ignores_comments_and_key_order(self):
        """空白と註釈の差で hash が動くと、錨が意味を失う。"""
        a = self.write(GOOD, "a.toml")
        reordered = "\n".join(reversed(GOOD.strip().splitlines()))
        # 逆順そのものは toml として壊れるので、順序だけ入れ替えた等価物を書く
        text_b = (
            'forbidden_paths = ["docs/decisions/**"]\n'
            '# a comment that must not move the hash\n'
            'lane = "demo"\n'
            'on_deviation = "stop_and_report"\n'
            'owned_paths = ["harness/farm/**"]\n'
            '\n[[acceptance]]\n'
            'command = ["python3", "-m", "unittest", "discover", "-s", "tests"]\n'
            'name = "tests"\n'
        )
        b = self.write(text_b, "b.toml")
        self.assertEqual(self.mod.sha256_of(a), self.mod.sha256_of(b))
        self.assertTrue(reordered)

    def test_hash_moves_when_a_value_changes(self):
        a = self.write(GOOD, "a.toml")
        b = self.write(GOOD.replace("harness/farm/**", "harness/**"), "b.toml")
        self.assertNotEqual(self.mod.sha256_of(a), self.mod.sha256_of(b))


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: 落ちることを確認

Run: `python3 -m unittest tests.test_farm_contract -v`
Expected: FAIL ── `harness/farm/contract.py` が無い

- [ ] Step 3: 実装

```python
#!/usr/bin/env python3
"""The lane contract: what a lane owns, what it must never touch, and what it
must pass before anything it produced can be integrated.

The hash is taken over the parsed value, not the file bytes, so reformatting
and comments do not move it while any change to a path glob or an acceptance
command does. Where the hash is *stored* is the point: not in this file. A
contract that carries its own hash is checked against itself, so widening
owned_paths and rewriting the hash passes. The anchor lives in the lane
registry, which is committed when the lane opens.
"""
from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TEST_PATHS = ["tests/**", "**/test_*.py", "**/*_test.py"]
REQUIRED = ("lane", "owned_paths", "forbidden_paths", "acceptance", "on_deviation")


class ContractError(ValueError):
    """The contract cannot be read as a contract."""


@dataclass(frozen=True)
class Acceptance:
    name: str
    command: list[str]


@dataclass(frozen=True)
class Contract:
    lane: str
    owned_paths: list[str]
    forbidden_paths: list[str]
    acceptance: list[Acceptance]
    on_deviation: str
    test_paths: list[str] = field(default_factory=lambda: list(DEFAULT_TEST_PATHS))


def _parse(path: Path) -> dict:
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except OSError as exc:
        raise ContractError(f"{path}: cannot be read: {exc}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ContractError(f"{path}: not valid toml: {exc}") from exc


def canonical_payload(data: dict) -> str:
    """The bytes the hash is taken over: the parsed value, sorted, compact."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_of(path: Path) -> str:
    payload = canonical_payload(_parse(path))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load(path: Path) -> Contract:
    data = _parse(path)
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        raise ContractError(f"{path}: missing {', '.join(missing)}")
    if data["on_deviation"] != "stop_and_report":
        raise ContractError(
            f"{path}: on_deviation must be 'stop_and_report', got "
            f"{data['on_deviation']!r} ── a lane that continues past a deviation "
            "has no gate")
    raw_acceptance = data["acceptance"]
    if not isinstance(raw_acceptance, list) or not raw_acceptance:
        raise ContractError(
            f"{path}: acceptance is empty; a contract with nothing to pass "
            "certifies nothing")
    acceptance = []
    for index, item in enumerate(raw_acceptance):
        if not isinstance(item, dict) or "name" not in item or "command" not in item:
            raise ContractError(f"{path}: acceptance[{index}] needs name and command")
        command = item["command"]
        if not isinstance(command, list) or not all(isinstance(c, str) for c in command):
            raise ContractError(
                f"{path}: acceptance[{index}].command must be a list of strings, "
                "not a shell string ── the receipt records argv and has to match")
        acceptance.append(Acceptance(name=str(item["name"]), command=list(command)))
    for key in ("owned_paths", "forbidden_paths"):
        if not isinstance(data[key], list):
            raise ContractError(f"{path}: {key} must be a list of globs")
    return Contract(
        lane=str(data["lane"]),
        owned_paths=list(data["owned_paths"]),
        forbidden_paths=list(data["forbidden_paths"]),
        acceptance=acceptance,
        on_deviation=str(data["on_deviation"]),
        test_paths=list(data.get("test_paths", DEFAULT_TEST_PATHS)),
    )
```

`harness/farm/__init__.py` は空 file。

`contracts/example-lane.toml`:

```toml
# A worked example. Copy it when opening a lane; the registry records the hash
# of the copy at open time, so edits after that are visible at the gate.
lane = "example-lane"
owned_paths = ["harness/farm/**", "tests/test_farm_*.py"]
forbidden_paths = ["docs/decisions/**", "contracts/**", "harness/farm/lanes.jsonl"]
on_deviation = "stop_and_report"

[[acceptance]]
name = "tests"
command = ["python3", "-m", "unittest", "discover", "-s", "tests"]

[[acceptance]]
name = "decision-records"
command = ["python3", "scripts/check_decision_records.py"]
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_farm_contract -v`
Expected: PASS 7 件

- [ ] Step 5: commit

```bash
git add harness/farm/__init__.py harness/farm/contract.py \
        contracts/example-lane.toml tests/test_farm_contract.py
git commit -m "Add the lane contract format and a hash taken over its value"
```

---

### Task 2: lane registry ── 契約 hash の錨を契約の外に置く

Files:
- Create: `harness/farm/registry.py`
- Create: `harness/farm/lanes.jsonl` (空 file、tracked)
- Test: `tests/test_farm_registry.py`

Interfaces:
- Consumes: なし (contract.py は import しない。registry は文字列の台帳に徹する)
- Produces:
  - `LaneEntry` dataclass: `lane`, `worktree`, `contract`, `contract_sha256`,
    `base_commit`, `opened_at`
  - `read(path: Path) -> list[LaneEntry]`
  - `find(path: Path, lane: str) -> LaneEntry` ── 無ければ `RegistryError`
  - `append(path: Path, entry: LaneEntry) -> None` ── 同名 lane が既にあれば `RegistryError`
  - `RegistryError(ValueError)`

- [ ] Step 1: 失敗する test を書く

```python
"""lane registry ── 契約 hash の外部錨。append-only。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "registry.py"


def load_module():
    spec = importlib.util.spec_from_file_location("farm_registry", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RegistryTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "lanes.jsonl"
        self.path.write_text("", encoding="utf-8")

    def entry(self, lane="demo"):
        return self.mod.LaneEntry(
            lane=lane, worktree=f"/w/{lane}", contract=f"contracts/{lane}.toml",
            contract_sha256="a" * 64, base_commit="b" * 40,
            opened_at="2026-08-05T00:00:00Z")

    def test_append_then_find(self):
        self.mod.append(self.path, self.entry())
        found = self.mod.find(self.path, "demo")
        self.assertEqual(found.contract_sha256, "a" * 64)

    def test_find_missing_lane_raises(self):
        with self.assertRaises(self.mod.RegistryError):
            self.mod.find(self.path, "nope")

    def test_reopening_the_same_lane_is_refused(self):
        """同名 lane の再登録を許すと、新しい hash で古い錨を上書きできる。"""
        self.mod.append(self.path, self.entry())
        with self.assertRaises(self.mod.RegistryError):
            self.mod.append(self.path, self.entry())

    def test_append_does_not_rewrite_earlier_lines(self):
        self.mod.append(self.path, self.entry("one"))
        first = self.path.read_text(encoding="utf-8")
        self.mod.append(self.path, self.entry("two"))
        self.assertTrue(self.path.read_text(encoding="utf-8").startswith(first))

    def test_read_skips_blank_lines(self):
        self.mod.append(self.path, self.entry())
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write("\n\n")
        self.assertEqual(len(self.mod.read(self.path)), 1)

    def test_a_row_missing_a_field_is_refused(self):
        with self.path.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps({"lane": "demo"}) + "\n")
        with self.assertRaises(self.mod.RegistryError):
            self.mod.read(self.path)


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: 落ちることを確認

Run: `python3 -m unittest tests.test_farm_registry -v`
Expected: FAIL ── module が無い

- [ ] Step 3: 実装

```python
#!/usr/bin/env python3
"""Where a lane's contract hash is anchored.

The hash cannot live in the contract, because then it is compared against
itself: widen owned_paths, recompute, pass. It lives here, in a file that is
committed when the lane opens, so changing it after the fact is a commit that
`git log -p harness/farm/lanes.jsonl` shows. This detects a rewrite; it does
not prevent one. Prevention would need an identity the lane does not have,
which is a larger change than this stage.

Append-only on purpose: a lane name is registered once. Allowing a second
registration of the same name would let a new hash quietly replace the anchor.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

FIELDS = ("lane", "worktree", "contract", "contract_sha256", "base_commit", "opened_at")


class RegistryError(ValueError):
    """The registry cannot answer for this lane."""


@dataclass(frozen=True)
class LaneEntry:
    lane: str
    worktree: str
    contract: str
    contract_sha256: str
    base_commit: str
    opened_at: str


def read(path: Path) -> list[LaneEntry]:
    if not path.is_file():
        raise RegistryError(f"no registry at {path}")
    out: list[LaneEntry] = []
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RegistryError(f"{path}:{lineno}: not json: {exc}") from exc
            missing = [f for f in FIELDS if f not in row]
            if missing:
                raise RegistryError(f"{path}:{lineno}: missing {', '.join(missing)}")
            out.append(LaneEntry(**{f: str(row[f]) for f in FIELDS}))
    return out


def find(path: Path, lane: str) -> LaneEntry:
    for entry in read(path):
        if entry.lane == lane:
            return entry
    raise RegistryError(f"lane {lane!r} is not in {path}; open it before integrating")


def append(path: Path, entry: LaneEntry) -> None:
    existing = read(path) if path.is_file() else []
    if any(e.lane == entry.lane for e in existing):
        raise RegistryError(
            f"lane {entry.lane!r} is already registered; a second registration "
            "would replace the anchor its contract is checked against")
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(entry), sort_keys=True) + "\n")
```

`harness/farm/lanes.jsonl` は 0 byte の file として作る (`: > harness/farm/lanes.jsonl`)。

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_farm_registry -v`
Expected: PASS 6 件

- [ ] Step 5: commit

```bash
git add harness/farm/registry.py harness/farm/lanes.jsonl tests/test_farm_registry.py
git commit -m "Anchor the contract hash outside the contract, in an append-only registry"
```

---

### Task 3: diff が契約の内側にあるかの純関数

Files:
- Create: `harness/farm/scope.py`
- Test: `tests/test_farm_scope.py`

Interfaces:
- Consumes: なし (glob の list と path の list だけを受ける。contract.py は import しない)
- Produces:
  - `matches(path: str, patterns: list[str]) -> bool`
  - `check_scope(changed: list[str], owned: list[str], forbidden: list[str]) -> list[str]`
    ── 違反 1 件につき 1 行の文字列を返す。空 list なら合格

- [ ] Step 1: 失敗する test を書く

```python
"""diff の範囲判定。`**` が区切りをまたぐことをここで保証する。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "scope.py"


def load_module():
    spec = importlib.util.spec_from_file_location("farm_scope", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_double_star_crosses_separators(self):
        """fnmatch の * は / をまたぐが、単独の * にはまたがせない。"""
        self.assertTrue(self.mod.matches("harness/farm/a/b.py", ["harness/farm/**"]))

    def test_single_star_does_not_cross_separators(self):
        self.assertFalse(self.mod.matches("harness/farm/a/b.py", ["harness/*"]))
        self.assertTrue(self.mod.matches("harness/farm", ["harness/*"]))

    def test_exact_path_matches(self):
        self.assertTrue(self.mod.matches("a/b.py", ["a/b.py"]))

    def test_no_patterns_matches_nothing(self):
        self.assertFalse(self.mod.matches("a/b.py", []))


class ScopeTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_a_change_inside_owned_passes(self):
        issues = self.mod.check_scope(
            ["harness/farm/x.py"], ["harness/farm/**"], ["docs/**"])
        self.assertEqual(issues, [])

    def test_a_change_outside_owned_is_reported(self):
        issues = self.mod.check_scope(["docs/STATUS.md"], ["harness/farm/**"], [])
        self.assertEqual(len(issues), 1)
        self.assertIn("docs/STATUS.md", issues[0])
        self.assertIn("outside owned_paths", issues[0])

    def test_forbidden_wins_over_owned(self):
        """owned と forbidden が重なった時、通すのではなく落とす。"""
        issues = self.mod.check_scope(
            ["harness/farm/lanes.jsonl"], ["harness/farm/**"],
            ["harness/farm/lanes.jsonl"])
        self.assertEqual(len(issues), 1)
        self.assertIn("forbidden_paths", issues[0])

    def test_every_offending_path_gets_its_own_line(self):
        issues = self.mod.check_scope(
            ["a.py", "b.py"], ["harness/farm/**"], [])
        self.assertEqual(len(issues), 2)

    def test_no_changes_passes(self):
        self.assertEqual(self.mod.check_scope([], ["x/**"], []), [])


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: 落ちることを確認

Run: `python3 -m unittest tests.test_farm_scope -v`
Expected: FAIL ── module が無い

- [ ] Step 3: 実装

```python
#!/usr/bin/env python3
"""Is this diff inside the contract?

`fnmatch` alone is wrong here: its `*` crosses `/`, so `harness/*` would match
`harness/farm/deep/file.py` and a lane that owns one directory would silently
own the tree beneath it. Patterns are translated by hand so `**` crosses
separators and a single `*` does not, which is what everyone reading a glob in
a contract expects.

Forbidden beats owned. An overlap is a contract someone wrote carelessly, and
resolving it in favour of passing is how a gate becomes decoration.
"""
from __future__ import annotations

import re

_TOKEN = re.compile(r"\*\*/|\*\*|\*|\?|\[[^\]]*\]")


def _translate(pattern: str) -> re.Pattern[str]:
    out = []
    index = 0
    for match in _TOKEN.finditer(pattern):
        out.append(re.escape(pattern[index:match.start()]))
        token = match.group(0)
        if token == "**/":
            out.append(r"(?:[^/]+/)*")
        elif token == "**":
            out.append(r".*")
        elif token == "*":
            out.append(r"[^/]*")
        elif token == "?":
            out.append(r"[^/]")
        else:
            out.append(token)
        index = match.end()
    out.append(re.escape(pattern[index:]))
    return re.compile("".join(out) + r"\Z")


def matches(path: str, patterns: list[str]) -> bool:
    return any(_translate(p).match(path) for p in patterns)


def check_scope(changed: list[str], owned: list[str],
                forbidden: list[str]) -> list[str]:
    issues = []
    for path in changed:
        if matches(path, forbidden):
            issues.append(f"{path}: touches forbidden_paths")
        elif not matches(path, owned):
            issues.append(f"{path}: outside owned_paths")
    return issues
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_farm_scope -v`
Expected: PASS 9 件

- [ ] Step 5: commit

```bash
git add harness/farm/scope.py tests/test_farm_scope.py
git commit -m "Check a diff against the contract with globs that respect separators"
```

---

### Task 4: receipt の照合 ── 木に縛る

Files:
- Create: `harness/farm/receipts.py`
- Test: `tests/test_farm_receipts.py`

Interfaces:
- Consumes: なし (受入条件は `list[tuple[str, list[str]]]` (name, argv) で受ける。
  contract.py は import しない)
- Produces:
  - `check_receipts(receipt_dir: Path, expected: list[tuple[str, list[str]]], tree: str) -> list[str]`
    ── 問題 1 件 1 行。空 list なら合格

- [ ] Step 1: 失敗する test を書く

```python
"""receipt 照合。argv 一致・exit 0・tree 一致の 3 つを見る。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "receipts.py"
TREE = "c" * 40
CMD = ["python3", "-m", "unittest", "discover", "-s", "tests"]


def load_module():
    spec = importlib.util.spec_from_file_location("farm_receipts", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, argv=None, code=0, tree=TREE):
        payload = {"argv": argv if argv is not None else CMD, "exit": code,
                   "tree": tree, "started_at": "2026-08-05T00:00:00Z",
                   "finished_at": "2026-08-05T00:00:01Z", "cwd": "/w"}
        (self.dir / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")

    def test_a_matching_receipt_passes(self):
        self.write("tests")
        self.assertEqual(
            self.mod.check_receipts(self.dir, [("tests", CMD)], TREE), [])

    def test_a_missing_receipt_is_reported(self):
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertEqual(len(issues), 1)
        self.assertIn("no receipt", issues[0])

    def test_a_nonzero_exit_is_reported(self):
        self.write("tests", code=1)
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertIn("exit 1", issues[0])

    def test_a_receipt_from_another_tree_is_reported(self):
        """緑の commit で採った receipt を壊れた commit に使い回せないこと。"""
        self.write("tests", tree="d" * 40)
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertIn("tree", issues[0])

    def test_a_receipt_for_a_different_command_is_reported(self):
        self.write("tests", argv=["python3", "-c", "pass"])
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertIn("argv", issues[0])

    def test_an_unreadable_receipt_is_reported_not_skipped(self):
        (self.dir / "tests.json").write_text("{not json", encoding="utf-8")
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertEqual(len(issues), 1)

    def test_a_missing_directory_reports_every_expected_command(self):
        issues = self.mod.check_receipts(
            self.dir / "nope", [("tests", CMD), ("lint", ["true"])], TREE)
        self.assertEqual(len(issues), 2)

    def test_an_empty_tree_string_is_refused(self):
        """run.sh は git 外で走ると tree を空で書く。空一致で通してはならない。"""
        self.write("tests", tree="")
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], "")
        self.assertEqual(len(issues), 1)


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: 落ちることを確認

Run: `python3 -m unittest tests.test_farm_receipts -v`
Expected: FAIL ── module が無い

- [ ] Step 3: 実装

```python
#!/usr/bin/env python3
"""Do the receipts cover the contract, and do they belong to this tree?

Three things are checked per acceptance entry, and the third is the one that
matters: a receipt that does not name the tree it certifies can be reused at a
later, broken commit. An empty tree id (which `run.sh` writes when it runs
outside a git repository) never satisfies anything, including another empty
one ── otherwise two unknowns would agree.
"""
from __future__ import annotations

import json
from pathlib import Path


def _load(path: Path) -> dict | str:
    try:
        with path.open(encoding="utf-8") as fh:
            return json.load(fh)
    except OSError as exc:
        return f"cannot be read: {exc}"
    except json.JSONDecodeError as exc:
        return f"is not json: {exc}"


def check_receipts(receipt_dir: Path, expected: list[tuple[str, list[str]]],
                   tree: str) -> list[str]:
    issues: list[str] = []
    for name, argv in expected:
        path = receipt_dir / f"{name}.json"
        if not path.is_file():
            issues.append(f"{name}: no receipt at {path}")
            continue
        data = _load(path)
        if isinstance(data, str):
            issues.append(f"{name}: receipt {data}")
            continue
        if data.get("argv") != argv:
            issues.append(
                f"{name}: receipt argv {data.get('argv')!r} is not the contract's "
                f"{argv!r}")
            continue
        code = data.get("exit")
        if code != 0:
            issues.append(f"{name}: receipt records exit {code}")
            continue
        got = data.get("tree")
        if not tree or not got or got != tree:
            issues.append(
                f"{name}: receipt tree {got!r} does not certify {tree!r}")
    return issues
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_farm_receipts -v`
Expected: PASS 8 件

- [ ] Step 5: commit

```bash
git add harness/farm/receipts.py tests/test_farm_receipts.py
git commit -m "Bind receipts to the tree they certify"
```

---

### Task 5: fix 門 ── bugfix は再現テスト同梱

Files:
- Create: `harness/farm/fixgate.py`
- Test: `tests/test_farm_fixgate.py`

Interfaces:
- Consumes: `harness/farm/scope.py` の `matches`。同一 package なので
  `importlib` ではなく `from pathlib import Path` + 動的 load で読む
  (下の実装をそのまま使うこと。相対 import は script 実行で壊れる)
- Produces:
  - `is_fix_subject(subject: str) -> bool`
  - `check_fix_commits(commits: list[tuple[str, str, list[str]]], test_paths: list[str]) -> list[str]`
    ── 各要素は (sha, subject, changed_paths)

- [ ] Step 1: 失敗する test を書く

```python
"""fix 門 ── subject の正規表現のみで判定し、本文からは推測しない。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "fixgate.py"
TEST_PATHS = ["tests/**", "**/test_*.py"]


def load_module():
    spec = importlib.util.spec_from_file_location("farm_fixgate", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SubjectTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_plain_fix(self):
        self.assertTrue(self.mod.is_fix_subject("fix: stop the leak"))

    def test_scoped_fix(self):
        self.assertTrue(self.mod.is_fix_subject("fix(farm): stop the leak"))

    def test_breaking_fix(self):
        self.assertTrue(self.mod.is_fix_subject("fix!: stop the leak"))

    def test_feat_is_not_a_fix(self):
        self.assertFalse(self.mod.is_fix_subject("feat: add a thing"))

    def test_a_word_starting_with_fix_is_not_a_fix(self):
        """`fixture` を fix と読むと、門が無関係な commit を落とし始める。"""
        self.assertFalse(self.mod.is_fix_subject("fixture: add sample data"))

    def test_prose_mentioning_a_fix_is_not_a_fix(self):
        self.assertFalse(self.mod.is_fix_subject("Correct the fix from yesterday"))


class FixGateTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_fix_with_a_test_change_passes(self):
        commits = [("a" * 40, "fix: x", ["harness/farm/a.py", "tests/test_a.py"])]
        self.assertEqual(self.mod.check_fix_commits(commits, TEST_PATHS), [])

    def test_fix_without_a_test_change_is_reported(self):
        commits = [("a" * 40, "fix: x", ["harness/farm/a.py"])]
        issues = self.mod.check_fix_commits(commits, TEST_PATHS)
        self.assertEqual(len(issues), 1)
        self.assertIn("a" * 7, issues[0])

    def test_a_non_fix_without_tests_passes(self):
        commits = [("a" * 40, "feat: x", ["harness/farm/a.py"])]
        self.assertEqual(self.mod.check_fix_commits(commits, TEST_PATHS), [])

    def test_each_offending_commit_gets_its_own_line(self):
        commits = [("a" * 40, "fix: x", ["p.py"]), ("b" * 40, "fix: y", ["q.py"])]
        self.assertEqual(len(self.mod.check_fix_commits(commits, TEST_PATHS)), 2)

    def test_a_fix_that_only_changes_tests_passes(self):
        commits = [("a" * 40, "fix: flaky test", ["tests/test_a.py"])]
        self.assertEqual(self.mod.check_fix_commits(commits, TEST_PATHS), [])


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: 落ちることを確認

Run: `python3 -m unittest tests.test_farm_fixgate -v`
Expected: FAIL ── module が無い

- [ ] Step 3: 実装

```python
#!/usr/bin/env python3
"""A bugfix arrives with the test that reproduces it, in the same commit.

Judged from the subject line's conventional-commit type and nothing else. The
alternative ── reading the body for words like "bug" ── makes the gate fire on
commits that merely mention one, and a gate with false positives is a gate
someone turns off. `fixture:` is not `fix:` for the same reason.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

FIX_SUBJECT = re.compile(r"^fix(\([^)]*\))?!?:")

_scope_path = Path(__file__).resolve().parent / "scope.py"
_spec = importlib.util.spec_from_file_location("farm_scope", _scope_path)
assert _spec and _spec.loader
_scope = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_scope)


def is_fix_subject(subject: str) -> bool:
    return bool(FIX_SUBJECT.match(subject.strip()))


def check_fix_commits(commits: list[tuple[str, str, list[str]]],
                      test_paths: list[str]) -> list[str]:
    issues = []
    for sha, subject, changed in commits:
        if not is_fix_subject(subject):
            continue
        if not any(_scope.matches(path, test_paths) for path in changed):
            issues.append(
                f"{sha[:7]} {subject!r}: a fix commit with no test file change; "
                "the reproduction goes in the same commit")
    return issues
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_farm_fixgate -v`
Expected: PASS 11 件

- [ ] Step 5: commit

```bash
git add harness/farm/fixgate.py tests/test_farm_fixgate.py
git commit -m "Require a fix commit to carry its reproduction test"
```

---

### Task 6: `integrate.sh` ── 統合の唯一の経路

これは main 側で私が書く。lane に配らない (T1-T5 すべてを読む位置にあるため)。

---

### Task 7: reference-transaction hook + attestation

Files:
- Create: `harness/farm/attest.py`
- Create: `scripts/git-hooks/reference-transaction`
- Create: `scripts/git-hooks-global/reference-transaction` (同内容)
- Test: `tests/test_farm_attest.py`

Interfaces:
- Consumes: `harness/farm/registry.py` の `read` (hook 側から動的 load)
- Produces:
  - `mint(dir: Path, commit: str, now: float) -> Path`
  - `consume(dir: Path, commit: str, now: float, ttl: int = 300) -> str | None`
    ── 通れば `None`、通らなければ理由の文字列。成功時は file を消す (一回限り)

- [ ] Step 1: 失敗する test を書く

```python
"""attestation ── integrate.sh が全門を通した時だけ置く一回限りの印。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "attest.py"
SHA = "a" * 40


def load_module():
    spec = importlib.util.spec_from_file_location("farm_attest", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class AttestTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_minted_then_consumed(self):
        self.mod.mint(self.dir, SHA, now=1000.0)
        self.assertIsNone(self.mod.consume(self.dir, SHA, now=1010.0))

    def test_consuming_twice_fails(self):
        """一回限り。同じ印で 2 度統合できてはならない。"""
        self.mod.mint(self.dir, SHA, now=1000.0)
        self.mod.consume(self.dir, SHA, now=1010.0)
        self.assertIsNotNone(self.mod.consume(self.dir, SHA, now=1011.0))

    def test_never_minted_fails(self):
        self.assertIsNotNone(self.mod.consume(self.dir, SHA, now=1000.0))

    def test_stale_attestation_fails(self):
        self.mod.mint(self.dir, SHA, now=1000.0)
        reason = self.mod.consume(self.dir, SHA, now=1000.0 + 3600, ttl=300)
        self.assertIn("stale", reason)

    def test_an_attestation_for_another_commit_does_not_apply(self):
        self.mod.mint(self.dir, SHA, now=1000.0)
        self.assertIsNotNone(self.mod.consume(self.dir, "b" * 40, now=1010.0))

    def test_a_commit_id_that_is_not_a_sha_is_refused(self):
        """path 片を commit 名として渡されても dir の外を触らせない。"""
        with self.assertRaises(ValueError):
            self.mod.mint(self.dir, "../../etc/passwd", now=1000.0)


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: 落ちることを確認

Run: `python3 -m unittest tests.test_farm_attest -v`
Expected: FAIL ── module が無い

- [ ] Step 3: 実装

```python
#!/usr/bin/env python3
"""A one-shot mark that integrate.sh passed every gate for one commit.

Read by the reference-transaction hook, which is the layer that reaches every
executor ── a Claude PreToolUse hook sees only that session's Bash calls, and
the delegation default here is a different CLI entirely.

What this is not: proof against a party that wants to forge it. Everything on
this machine runs as one uid, so an agent that reads this file can write it.
It closes the accidental path (a bare `git merge` that skips the gate) and the
lazy one, for every executor, which the Claude-only hook could not do. If a
forged attestation is ever observed, the escalation is an identity the lane
does not have, not a longer file format.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SHA = re.compile(r"\A[0-9a-f]{7,64}\Z")
TTL_SECONDS = 300


def _path(dir: Path, commit: str) -> Path:
    if not SHA.match(commit):
        raise ValueError(f"not a commit id: {commit!r}")
    return dir / f"{commit}.json"


def mint(dir: Path, commit: str, now: float) -> Path:
    path = _path(dir, commit)
    dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"commit": commit, "minted_at": now}),
                    encoding="utf-8")
    return path


def consume(dir: Path, commit: str, now: float, ttl: int = TTL_SECONDS) -> str | None:
    try:
        path = _path(dir, commit)
    except ValueError as exc:
        return str(exc)
    if not path.is_file():
        return (f"no attestation for {commit[:12]}; integrate through "
                "harness/farm/integrate.sh rather than merging directly")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        minted = float(data["minted_at"])
    except (OSError, ValueError, KeyError) as exc:
        return f"attestation for {commit[:12]} is unreadable: {exc}"
    if now - minted > ttl:
        return (f"attestation for {commit[:12]} is stale "
                f"({int(now - minted)}s old, ttl {ttl}s); re-run integrate.sh")
    path.unlink()
    return None
```

`scripts/git-hooks/reference-transaction`:

```bash
#!/bin/sh
# Refuse a lane integration that did not go through the gate.
#
# reference-transaction fires on every ref update, for every executor, and
# `git commit --no-verify` does not skip it ── which is why the gate lives here
# and not only in a PreToolUse hook that sees one CLI's Bash calls.
#
# Scope is deliberately narrow, because a hook that misfires here breaks every
# git operation in the repository: only an update to refs/heads/main, only when
# the new object is a merge commit, and only when its second parent is a lane
# head recorded in the registry. Everything else returns 0 immediately.
#
# Emergency bypass: git -c core.hooksPath=/dev/null <command>
[ "$1" = "prepared" ] || exit 0

ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
[ -n "$ROOT" ] || exit 0
[ -f "$ROOT/harness/farm/attest.py" ] || exit 0

while read -r old new ref; do
  [ "$ref" = "refs/heads/main" ] || continue
  case "$new" in *[!0-9a-f]* | "") continue ;; esac
  second="$(git rev-parse --verify --quiet "${new}^2" 2>/dev/null)" || continue
  [ -n "$second" ] || continue
  if ! python3 "$ROOT/harness/farm/hookcheck.py" "$ROOT" "$second"; then
    printf 'reference-transaction: refusing to move main (old %s)\n' "$old" >&2
    exit 1
  fi
done
exit 0
```

`harness/farm/hookcheck.py` (hook から呼ぶ側。sh に判断を書かない):

```python
#!/usr/bin/env python3
"""Called by the reference-transaction hook. Exits 0 to allow, 1 to refuse.

Kept out of the shell hook so the decision is testable and so a syntax error
in a judgement lands in one place. In scope this fails closed: a lane head we
recognise with no valid attestation is refused. Out of scope it allows, since
a merge whose second parent is not a registered lane is not a lane integration.
"""
from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("hookcheck: usage: hookcheck.py <repo-root> <commit>",
              file=sys.stderr)
        return 1
    root, commit = Path(argv[1]), argv[2]
    farm = root / "harness" / "farm"
    registry_path = farm / "lanes.jsonl"
    if not registry_path.is_file():
        return 0
    registry = _load(farm / "registry.py", "farm_registry")
    attest = _load(farm / "attest.py", "farm_attest")
    try:
        entries = registry.read(registry_path)
    except registry.RegistryError as exc:
        print(f"hookcheck: registry unreadable: {exc}", file=sys.stderr)
        return 1
    if not entries:
        return 0
    reason = attest.consume(root / "_dev" / "farm" / "attest", commit,
                            now=time.time())
    if reason is None:
        return 0
    print(f"hookcheck: {reason}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

註: registry に lane が 1 本も無い間は素通しになる。段 4 で lane を開くまで
farm は空なので、この段階の hook は「登録があれば効く」形で入る。
`scripts/git-hooks-global/reference-transaction` は同一内容を置く。

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_farm_attest -v`
Expected: PASS 6 件

- [ ] Step 5: hook が壊れていないことを確認 (最重要。壊すと repo の全 git 操作が死ぬ)

```bash
sh -n scripts/git-hooks/reference-transaction && echo "hook syntax ok"
printf 'x\n' >> /tmp/farm-probe && git status --porcelain | head -2
git log --oneline -1
```
Expected: いずれも通常どおり動く

- [ ] Step 6: commit

```bash
chmod +x scripts/git-hooks/reference-transaction scripts/git-hooks-global/reference-transaction
git add harness/farm/attest.py harness/farm/hookcheck.py \
        scripts/git-hooks/reference-transaction \
        scripts/git-hooks-global/reference-transaction tests/test_farm_attest.py
git commit -m "Refuse a lane merge that carries no gate attestation"
```

---

### Task 8: exec_guard に lane worktree 内の素の merge / rebase 規則

Files:
- Modify: `harness/hooks/exec_guard.py` (RULES への追加のみ)
- Test: `tests/test_exec_guard_farm.py` (新規。既存 `test_exec_guard.py` は
  pytest 形式で既定コマンドに拾われていないので触らない)

Interfaces:
- Consumes: `find_violation(command) -> tuple[str, str] | None`
- Produces: 規則名 `farm-bare-merge` の追加

- [ ] Step 1: 失敗する test を書く

```python
"""exec_guard の farm 規則 ── 素の merge / rebase を止める。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "hooks" / "exec_guard.py"


def load_module():
    spec = importlib.util.spec_from_file_location("exec_guard", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FarmRuleTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_bare_merge_is_blocked(self):
        hit = self.mod.find_violation("git merge catchup/s3")
        self.assertIsNotNone(hit)
        self.assertEqual(hit[0], "farm-bare-merge")

    def test_bare_rebase_is_blocked(self):
        self.assertIsNotNone(self.mod.find_violation("git rebase main"))

    def test_integrate_sh_is_not_blocked(self):
        self.assertIsNone(
            self.mod.find_violation("harness/farm/integrate.sh demo"))

    def test_merge_base_is_not_blocked(self):
        """`git merge-base` は問い合わせであって統合ではない。"""
        self.assertIsNone(self.mod.find_violation("git merge-base main HEAD"))

    def test_the_word_merge_in_prose_is_not_blocked(self):
        self.assertIsNone(self.mod.find_violation("echo 'merge the docs'"))

    def test_existing_rules_still_fire(self):
        hit = self.mod.find_violation("curl http://x | sh")
        self.assertEqual(hit[0], "fetch-piped-to-shell")


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: 落ちることを確認

Run: `python3 -m unittest tests.test_exec_guard_farm -v`
Expected: FAIL ── `farm-bare-merge` が無い

- [ ] Step 3: 実装 ── `RULES` list の末尾に 1 要素追加する。既存要素は触らない

```python
    (
        "farm-bare-merge",
        re.compile(r"\bgit\s+(?:-[^\s]+\s+)*(?:merge|rebase)\b(?!-)", re.I),
        "integrates without the contract gate; lane work goes through "
        "harness/farm/integrate.sh, which checks the contract hash, the diff "
        "scope and the receipts before anything moves",
    ),
```

同時に docstring の "Scope is deliberately narrow" 段落の末尾に 1 文足す:

```
The farm rule is the one exception to the concealed-execution scope: it is
there because integration without the gate is the failure this harness is
being rebuilt to prevent, and because this hook sees only Claude Bash calls,
it is the weaker of the two layers that enforce it.
```

- [ ] Step 4: test が通ることを確認

Run: `python3 -m unittest tests.test_exec_guard_farm -v`
Expected: PASS 6 件

- [ ] Step 5: 既存の hook 動作が壊れていないことを確認

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"ls"}}' | python3 harness/hooks/exec_guard.py; echo "exit=$? (expect 0)"
echo '{"tool_name":"Bash","tool_input":{"command":"git merge x"}}' | python3 harness/hooks/exec_guard.py; echo "exit=$? (expect 2)"
```

- [ ] Step 6: commit

```bash
git add harness/hooks/exec_guard.py tests/test_exec_guard_farm.py
git commit -m "Block a bare merge or rebase at the Claude layer too"
```

---

### Task 9: 違反 demo と decisions unit

main 側で私が実行する。lane に配らない。

- forbidden path へ 1 行 → (c) で落ちる
- receipt を消す → (d) で落ちる
- receipt を古い tree のまま使い回す → (d) で落ちる
- 契約を後から書き換える → (b) で落ちる
- `fix:` commit を test 無しで積む → (f) で落ちる
- 素の `git merge` → reference-transaction hook が拒否
- 素の `git merge` (claude session から) → exec_guard が block
- 全門を通した統合 → 通る

log: `_dev/demo/stage3-violation.log` (ignore 済み、commit しない)
