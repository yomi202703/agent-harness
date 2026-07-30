# 台帳横断検索 実装 plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** recall の `corpus/ledger` を、fleet の 9 repo の台帳が実際に引ける状態にする。

**Architecture:** 役割判定を Python モジュールに切り出し(段1で統治ディレクトリを特定、段2でその中だけ収集)、既存の shell スクリプトはそれを呼んで symlink を張るだけにする。検索側は走査対象数を先に出し、0 のとき原因を corpus と名指しする。写しは作らず、corpus はビューのまま。

**Tech Stack:** Python 3.11+、bash、pytest(新規導入)、uv。

承認済み設計: `_dev/plan/repo-knowledge-layer.md`(commit 3beafad)。問い木: `_dev/grill/repo-knowledge-layer.md`。

## Global Constraints

- 対象 repo は明示リスト。機械走査で fleet を広げない。
- `relations/` 配下は台帳として扱わない。
- 統治ディレクトリの外にある `archive` は見ない。
- corpus はコピーを作らない。symlink のみ。`corpus/ledger/` は gitignore 済みのまま。
- 0 件を黙って返さない。repo が 0 本なら名指しする。
- 判定器の試験は A/B で組む。陽性だけの試験は「全部拾う」判定器も通すので不可。
- 作業ディレクトリは `~/Projects/recall`(第1工程)。第2工程は各 repo。
- コミットは leak gate を通る。`git commit` は既存 hook 経由でそのまま。

## 前提として確認済みの事実

- `~/Projects/recall` に test は1つも無く、`pyproject.toml` に pytest が無い。試験基盤の導入が Task 1 に含まれる。
- 現行 `scripts/link_ledgers.sh` はリンク名が衝突すると `ln -s` が失敗し `set -euo pipefail` で中断する。黙って上書きはしないが、中断は部分的な corpus を残す。
- `src/recall_spike/search.py:31` が `chunks={len(ex)}` を含むヘッダ行、`:33` が `[GATE] EMPTY` の行、`:130` が `load_corpus(Path(args.corpus), ...)`。

## File Structure

作るもの / 触るもの(第1工程、すべて `~/Projects/recall` 配下)。

- `src/recall_spike/ledger_scan.py` ── 新規。役割判定だけを持つ。symlink も検索も知らない。
- `tests/conftest.py` ── 新規。合成 fleet fixture。
- `tests/test_ledger_scan.py` ── 新規。段1・段2・床・除外の試験。
- `tests/test_link_ledgers.py` ── 新規。スクリプトを fixture に対して実行する試験。
- `tests/test_search_gate.py` ── 新規。空 corpus と非空 corpus の A/B。
- `scripts/link_ledgers.sh` ── 書き直し。
- `src/recall_spike/search.py` ── ガード追加。
- `pyproject.toml` ── pytest を dev 依存に追加。

第2工程は各 repo の `AGENTS.md`(新規)と `CLAUDE.md`(symlink 化)。

---

### Task 1: 試験基盤と合成 fleet fixture、そして段1(統治ディレクトリの特定)

**Files:**
- Modify: `~/Projects/recall/pyproject.toml`
- Create: `~/Projects/recall/tests/conftest.py`
- Create: `~/Projects/recall/tests/test_ledger_scan.py`
- Create: `~/Projects/recall/src/recall_spike/ledger_scan.py`

**Interfaces:**
- Consumes: なし(最初の task)
- Produces: `find_governance_dirs(repo: Path) -> list[Path]` ── repo 直下から統治ディレクトリを返す。順序は昇順ソート済み。

- [ ] **Step 1: pytest を dev 依存に追加**

`pyproject.toml` の `[project]` テーブルの直後に追記する。

```toml
[dependency-groups]
dev = ["pytest>=8.0"]
```

- [ ] **Step 2: 合成 fleet fixture を書く**

`tests/conftest.py` を新規作成。6種類の統治ディレクトリ配置と、拾ってはいけない陰性を1つ持つ。

```python
"""合成 fleet。実測した6種類の統治ディレクトリ配置を再現する。

陰性を必ず同居させる: 陽性だけの fixture は「全部拾う」判定器も通すので、
pass が「検出器が区別した」ことの証明にならない。
"""
from pathlib import Path

import pytest


def _write(path: Path, text: str = "x\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def fleet(tmp_path: Path) -> Path:
    root = tmp_path / "fleet"

    # 陽性6種: 統治ディレクトリの名前は互いに違う
    _write(root / "ivy" / "_dev" / "STATUS.md")
    _write(root / "ivy" / "_dev" / "TODO.md")
    _write(root / "recall" / "成果物" / "STATUS.md")
    _write(root / "MSprimary" / "report" / "TODO.md")
    _write(root / "agent-harness" / "docs" / "STATUS.md")
    _write(root / "query-construction" / "STATUS.md")
    _write(root / "lab" / "factcheck" / "成果物" / "STATUS.md")

    # 陰性1: 成果物データであって台帳ではない
    _write(root / "firstmate" / "data" / "arxiv2" / "STATUS.md")

    return root
```

- [ ] **Step 3: 段1の失敗する試験を書く**

`tests/test_ledger_scan.py` を新規作成。

```python
from pathlib import Path

from recall_spike.ledger_scan import find_governance_dirs


def test_finds_each_of_the_six_layouts(fleet: Path):
    cases = {
        "ivy": "_dev",
        "recall": "成果物",
        "MSprimary": "report",
        "agent-harness": "docs",
        "lab": "factcheck/成果物",
    }
    for repo, rel in cases.items():
        found = find_governance_dirs(fleet / repo)
        assert found == [fleet / repo / rel], f"{repo} で {rel} を拾えていない"


def test_repo_root_counts_as_a_governance_dir(fleet: Path):
    repo = fleet / "query-construction"
    assert find_governance_dirs(repo) == [repo]


def test_does_not_pick_up_artifact_data(fleet: Path):
    # 陰性: data/arxiv2/STATUS.md は成果物であって台帳ではない。
    # この assert が落ちるなら、判定器は区別せず全部拾っている。
    assert find_governance_dirs(fleet / "firstmate") == []
```

- [ ] **Step 4: 試験を走らせて落ちることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_ledger_scan.py -v`
Expected: FAIL、`ModuleNotFoundError: No module named 'recall_spike.ledger_scan'`

- [ ] **Step 5: 段1を実装**

`src/recall_spike/ledger_scan.py` を新規作成。

```python
"""台帳ファイルの役割判定。symlink も検索も知らない。

段1で統治ディレクトリを特定し、段2でその中だけを収集する。二段にするのは、
archive が2つの意味を持つため: docs/archive は台帳の凍結分だが、_dev/archive は
grill 木と計画書の保管庫で台帳ではない。統治ディレクトリの中に限れば区別できる。
"""
from pathlib import Path

# 統治ディレクトリの印。どれか1つあればそこが統治ディレクトリ。
GOVERNANCE_MARKERS = ("STATUS.md", "TODO.md")
GOVERNANCE_DIR_MARKER = "decisions"

# 走査から外す。成果物データや依存物が統治記録に見えることがある。
EXCLUDED_DIR_NAMES = frozenset({".git", "node_modules", "data", ".venv"})

# repo 直下から何階層まで統治ディレクトリを探すか。
# lab_akatsuki_pipeline の factcheck/成果物 が実測での最深(2)。
MAX_GOVERNANCE_DEPTH = 2


def _is_governance_dir(path: Path) -> bool:
    if any((path / marker).is_file() for marker in GOVERNANCE_MARKERS):
        return True
    return (path / GOVERNANCE_DIR_MARKER).is_dir()


def find_governance_dirs(repo: Path) -> list[Path]:
    """repo が持つ統治ディレクトリを昇順で返す。

    名前では探さない: 実測で _dev / 成果物 / report / docs / repo 直下 /
    ネストの6種があり、名前を決め打ちすると 12 repo 中 3 本しか見つからない。
    """
    if not repo.is_dir():
        return []
    found: list[Path] = []
    if _is_governance_dir(repo):
        found.append(repo)
    for depth in range(1, MAX_GOVERNANCE_DEPTH + 1):
        for candidate in sorted(repo.glob("/".join(["*"] * depth))):
            if not candidate.is_dir():
                continue
            if any(part in EXCLUDED_DIR_NAMES for part in candidate.parts):
                continue
            if _is_governance_dir(candidate):
                found.append(candidate)
    return sorted(set(found))
```

- [ ] **Step 6: 試験を走らせて通ることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_ledger_scan.py -v`
Expected: PASS 3件

- [ ] **Step 7: commit**

```bash
cd ~/Projects/recall
git add pyproject.toml tests/conftest.py tests/test_ledger_scan.py src/recall_spike/ledger_scan.py
git commit -m "ledger-scan: locate a governance directory by its contents, not its name

Measured across the fleet: 12 repos hold governance records under six
different directory names, so the existing 成果物 hardcode finds three of
them. Stage one looks for STATUS.md, TODO.md or a decisions directory
instead, at any name and up to two levels deep.

The fixture carries a negative beside every positive (data/arxiv2/STATUS.md,
which is artifact data rather than a ledger), so a pass proves the detector
discriminates rather than that it matched everything.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: 段2(統治ディレクトリの中だけを収集)

**Files:**
- Modify: `~/Projects/recall/tests/conftest.py`
- Modify: `~/Projects/recall/tests/test_ledger_scan.py`
- Modify: `~/Projects/recall/src/recall_spike/ledger_scan.py`

**Interfaces:**
- Consumes: `find_governance_dirs(repo: Path) -> list[Path]`(Task 1)
- Produces: `collect_ledger_files(repo: Path) -> list[Path]` ── repo の台帳ファイルを昇順で返す。

- [ ] **Step 1: fixture に段2用の中身を足す**

`tests/conftest.py` の `fleet` フィクスチャ内、陰性を書いている行の直前に追記する。

```python
    # 段2用: 統治ディレクトリの中身
    _write(root / "agent-harness" / "docs" / "TODO.md")
    _write(root / "agent-harness" / "docs" / "decisions" / "2026-07-23-a-thing.md")
    _write(root / "agent-harness" / "docs" / "decisions" / "units" / "d-ah-1.md")
    _write(root / "agent-harness" / "docs" / "decisions" / "relations" / "r-ah-1.md")
    _write(root / "agent-harness" / "docs" / "archive" / "old" / "decisions.md")

    # 陰性2: 統治ディレクトリの外の archive。grill 木と計画書の保管庫であって台帳ではない
    _write(root / "agent-harness" / "_dev" / "archive" / "grill" / "cmux-migration.md")
    _write(root / "agent-harness" / "_dev" / "archive" / "plan" / "cmux-migration.md")
```

- [ ] **Step 2: 段2の失敗する試験を書く**

`tests/test_ledger_scan.py` の末尾に追記する。

```python
from recall_spike.ledger_scan import collect_ledger_files


def test_collects_the_governance_directory_contents(fleet: Path):
    got = {p.name for p in collect_ledger_files(fleet / "agent-harness")}
    assert "STATUS.md" in got
    assert "TODO.md" in got
    assert "2026-07-23-a-thing.md" in got
    assert "d-ah-1.md" in got
    assert "decisions.md" in got


def test_excludes_relations(fleet: Path):
    # relation は id しか持たず topic 検索で当たらない。corpus を膨らませるだけ。
    paths = collect_ledger_files(fleet / "agent-harness")
    assert not any("relations" in p.parts for p in paths)


def test_excludes_archive_outside_the_governance_dir(fleet: Path):
    # _dev/archive は grill 木と計画書の保管庫。台帳ではない。
    # この assert が落ちるなら、archive を名前だけで拾っている。
    paths = collect_ledger_files(fleet / "agent-harness")
    assert not any("_dev" in p.parts for p in paths)
```

- [ ] **Step 3: 試験を走らせて落ちることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_ledger_scan.py -v`
Expected: FAIL、`ImportError: cannot import name 'collect_ledger_files'`

- [ ] **Step 4: 段2を実装**

`src/recall_spike/ledger_scan.py` の末尾に追記する。

```python
# 統治ディレクトリ直下で台帳と認めるファイル名。
LEDGER_FILE_NAMES = frozenset({"STATUS.md", "TODO.md"})
LEDGER_FILE_PREFIX = "decisions"

# 統治ディレクトリ配下で中を見るディレクトリ。ここに relations は入れない。
LEDGER_SUBDIR_NAMES = frozenset({"decisions", "archive", "units"})
EXCLUDED_SUBDIR_NAMES = frozenset({"relations"})


def _is_ledger_name(name: str) -> bool:
    if name in LEDGER_FILE_NAMES:
        return True
    return name.startswith(LEDGER_FILE_PREFIX) and name.endswith(".md")


def collect_ledger_files(repo: Path) -> list[Path]:
    """repo の台帳ファイルを昇順で返す。統治ディレクトリの外は見ない。"""
    found: list[Path] = []
    for gov in find_governance_dirs(repo):
        for child in sorted(gov.iterdir()):
            if child.is_file() and _is_ledger_name(child.name):
                found.append(child)
                continue
            if not child.is_dir() or child.name not in LEDGER_SUBDIR_NAMES:
                continue
            for entry in sorted(child.rglob("*.md")):
                if any(part in EXCLUDED_SUBDIR_NAMES for part in entry.parts):
                    continue
                found.append(entry)
    return sorted(set(found))
```

- [ ] **Step 5: 試験を走らせて通ることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_ledger_scan.py -v`
Expected: PASS 6件

- [ ] **Step 6: commit**

```bash
cd ~/Projects/recall
git add tests/conftest.py tests/test_ledger_scan.py src/recall_spike/ledger_scan.py
git commit -m "ledger-scan: collect inside the governance directory only

archive means two different things. docs/archive holds the frozen ledger;
_dev/archive holds archived grill trees and plan documents, which are working
documents. Measured in agent-harness: 7 files in the first, 15 in the second.
Bounding collection to the governance directory is what separates them.

relations/ is excluded: a relation record carries ids and a provenance line,
so a topic query can never hit it, and it would only pad the corpus.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: 空を pass にしない床

**Files:**
- Modify: `~/Projects/recall/tests/test_ledger_scan.py`
- Modify: `~/Projects/recall/src/recall_spike/ledger_scan.py`

**Interfaces:**
- Consumes: `collect_ledger_files(repo: Path) -> list[Path]`(Task 2)
- Produces: `scan_repo(repo: Path) -> RepoScan` ── `RepoScan` は `repo: Path`、`files: list[Path]`、`state: str`(`"ok"` / `"empty"` / `"missing"`)を持つ dataclass。

- [ ] **Step 1: 床の失敗する試験を書く**

`tests/test_ledger_scan.py` の末尾に追記する。

```python
from recall_spike.ledger_scan import scan_repo


def test_a_repo_with_no_ledger_is_reported_not_silently_empty(fleet: Path):
    # 空リストを黙って返すと、走査したのか何も無かったのか区別できない。
    scan = scan_repo(fleet / "firstmate")
    assert scan.state == "empty"
    assert scan.files == []


def test_a_missing_repo_is_its_own_state(fleet: Path):
    scan = scan_repo(fleet / "does-not-exist")
    assert scan.state == "missing"


def test_a_repo_with_a_ledger_is_ok(fleet: Path):
    scan = scan_repo(fleet / "agent-harness")
    assert scan.state == "ok"
    assert len(scan.files) > 0
```

- [ ] **Step 2: 試験を走らせて落ちることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_ledger_scan.py -v`
Expected: FAIL、`ImportError: cannot import name 'scan_repo'`

- [ ] **Step 3: 床を実装**

`src/recall_spike/ledger_scan.py` の import 行を差し替え、末尾に追記する。

import 行を次に差し替える。

```python
from dataclasses import dataclass, field
from pathlib import Path
```

末尾に追記する。

```python
@dataclass(frozen=True)
class RepoScan:
    """1 repo の走査結果。空リストと「走査していない」を区別するために state を持つ。"""

    repo: Path
    state: str  # "ok" | "empty" | "missing"
    files: list[Path] = field(default_factory=list)


def scan_repo(repo: Path) -> RepoScan:
    """repo を走査する。0 件は空リストではなく state="empty" として返す。

    空の列挙を黙って pass にしないための床。同じ規則が seams.registered_sources
    にはあり、filesystem 側には無かった。
    """
    if not repo.is_dir():
        return RepoScan(repo=repo, state="missing")
    files = collect_ledger_files(repo)
    return RepoScan(repo=repo, state="ok" if files else "empty", files=files)
```

- [ ] **Step 4: 試験を走らせて通ることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_ledger_scan.py -v`
Expected: PASS 9件

- [ ] **Step 5: commit**

```bash
cd ~/Projects/recall
git add tests/test_ledger_scan.py src/recall_spike/ledger_scan.py
git commit -m "ledger-scan: put a floor under the empty result

A bare empty list cannot tell a caller whether the repo was scanned and holds
nothing, or was never reachable. scan_repo returns a state of ok, empty or
missing so the caller can name what happened instead of counting zero.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: 張り替えスクリプトの書き直し

**Files:**
- Create: `~/Projects/recall/src/recall_spike/link_ledgers.py`
- Create: `~/Projects/recall/tests/test_link_ledgers.py`
- Modify: `~/Projects/recall/scripts/link_ledgers.sh`

**Interfaces:**
- Consumes: `scan_repo(repo: Path) -> RepoScan`(Task 3)
- Produces: `link_name(repo_name: str, gov: Path, path: Path) -> str` と `rebuild(dest: Path, repos: list[Path]) -> list[RepoScan]`

- [ ] **Step 1: 張り替えの失敗する試験を書く**

`tests/test_link_ledgers.py` を新規作成。

```python
from pathlib import Path

import pytest

from recall_spike.link_ledgers import CollisionError, rebuild


def test_links_are_symlinks_not_copies(fleet: Path, tmp_path: Path):
    dest = tmp_path / "ledger"
    rebuild(dest, [fleet / "agent-harness"])
    links = list(dest.iterdir())
    assert links, "何も張られていない"
    assert all(p.is_symlink() for p in links)


def test_reports_a_repo_that_contributed_nothing(fleet: Path, tmp_path: Path):
    scans = rebuild(tmp_path / "ledger", [fleet / "agent-harness", fleet / "firstmate"])
    states = {s.repo.name: s.state for s in scans}
    assert states["firstmate"] == "empty"
    assert states["agent-harness"] == "ok"


def test_a_name_collision_fails_instead_of_losing_a_ledger(tmp_path: Path):
    # 平坦化は情報を落とすので、異なる2ファイルが同名になり得る。
    # 上書きは台帳を1本消す。中断も部分的な corpus を残す。先に検出して落とす。
    #
    # 名前は repo 相対パスなので、残る衝突経路はパス要素に `__` が入る場合だけ。
    # docs/decisions/a__b/x.md と docs/decisions/a/b__x.md はどちらも
    # repo__docs__decisions__a__b__x.md になる。ここが最後の穴で、
    # 上書きすれば台帳が1本消えるので、書き込み前に落とす。
    repo = tmp_path / "repo"
    (repo / "docs" / "decisions" / "a__b").mkdir(parents=True, exist_ok=True)
    (repo / "docs" / "decisions" / "a__b" / "x.md").write_text("x\n", encoding="utf-8")
    (repo / "docs" / "decisions" / "a").mkdir(parents=True, exist_ok=True)
    (repo / "docs" / "decisions" / "a" / "b__x.md").write_text("x\n", encoding="utf-8")
    (repo / "docs" / "STATUS.md").write_text("x\n", encoding="utf-8")
    with pytest.raises(CollisionError):
        rebuild(tmp_path / "ledger", [repo])


def test_two_governance_dirs_with_the_same_name_do_not_collide(tmp_path: Path):
    # 実測の退行そのもの: lab_akatsuki_pipeline は aegis/成果物 と factcheck/成果物 を
    # 持ち、統治ディレクトリ名だけを識別子にすると STATUS.md が同名になる。
    repo = tmp_path / "repo"
    for mid in ("aegis", "factcheck"):
        (repo / mid / "成果物").mkdir(parents=True, exist_ok=True)
        (repo / mid / "成果物" / "STATUS.md").write_text("x\n", encoding="utf-8")
    dest = tmp_path / "ledger"
    rebuild(dest, [repo])
    names = sorted(p.name for p in dest.iterdir())
    assert names == [
        "repo__aegis__成果物__STATUS.md",
        "repo__factcheck__成果物__STATUS.md",
    ]
```

- [ ] **Step 2: 試験を走らせて落ちることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_link_ledgers.py -v`
Expected: FAIL、`ModuleNotFoundError: No module named 'recall_spike.link_ledgers'`

- [ ] **Step 3: 張り替えを実装**

`src/recall_spike/link_ledgers.py` を新規作成。

```python
"""corpus/ledger を張り替える。コピーは作らない。

symlink にする理由: コピーは必ず陳腐化する(corpus/repo_md/decisions_pipe13 が
本体より2〜3週遅れていた実績がある)。symlink なら書いた瞬間に検索対象へ入る。
ファイル単位で張る理由: Python 3.13+ の Path.rglob は symlink ディレクトリを
辿らないので、ディレクトリを1本張ると中身が丸ごと検索から落ちる。
"""
import shutil
from pathlib import Path

from .ledger_scan import RepoScan, find_governance_dirs, scan_repo


class CollisionError(RuntimeError):
    """平坦化後のリンク名が衝突した。上書きすれば台帳が1本消える。"""


def link_name(repo_name: str, repo: Path, path: Path) -> str:
    """出所が名前だけで分かるように平坦化する: <repo>__<repo からの相対パス>

    統治ディレクトリ名だけを識別子にすると衝突する。実測: lab_akatsuki_pipeline は
    aegis/成果物/ と factcheck/成果物/ の2つを持ち、どちらも名前は 成果物 なので
    STATUS.md が同名になる。相対パス全体を使えば、パス要素に `__` が現れない限り
    構造的に一意になる。その残りの穴は衝突検出が引き受ける。
    """
    return "__".join([repo_name, *path.relative_to(repo).parts])


def rebuild(dest: Path, repos: list[Path]) -> list[RepoScan]:
    """dest を作り直して symlink を張り、repo ごとの走査結果を返す。"""
    scans = [scan_repo(repo) for repo in repos]

    planned: dict[str, Path] = {}
    for scan in scans:
        for path in scan.files:
            name = link_name(scan.repo.name, scan.repo, path)
            if name in planned and planned[name] != path:
                raise CollisionError(
                    f"リンク名が衝突: {name}\n  {planned[name]}\n  {path}"
                )
            planned[name] = path

    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for name, path in sorted(planned.items()):
        (dest / name).symlink_to(path)
    return scans
```

- [ ] **Step 4: 試験を走らせて通ることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_link_ledgers.py -v`
Expected: PASS 3件

- [ ] **Step 5: shell スクリプトを書き直す**

`scripts/link_ledgers.sh` の全文を次に差し替える。

```bash
#!/usr/bin/env bash
# 台帳を recall の corpus へ symlink で載せ直す。
#
# 判定は src/recall_spike/ledger_scan.py が持つ。ここは対象 repo の一覧と
# 呼び出しだけ。統治ディレクトリを名前で決め打ちしない理由と、
# archive が2つの意味を持つ話は ledger_scan.py の docstring にある。
#
# 使い方: bash scripts/link_ledgers.sh [リポジトリのルート...]
#   引数なしなら明示リストを見る。台帳を持つ repo が増えたらここへ足す。
set -euo pipefail

RECALL_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

DEFAULT_REPOS=(
  "$HOME/Projects/ivy"
  "$HOME/Projects/lab_akatsuki_pipeline"
  "$HOME/Projects/MSprimary"
  "$HOME/Projects/personal-recommender"
  "$HOME/Projects/query-construction"
  "$HOME/Projects/recall"
  "$HOME/Projects/TDF"
  "$HOME/harness/xlsx-jsf"
  "$HOME/harness/agent-harness"
)
REPOS=("${@:-${DEFAULT_REPOS[@]}}")

exec uv run --directory "$RECALL_ROOT" python -m recall_spike.link_ledgers "${REPOS[@]}"
```

- [ ] **Step 6: CLI 入口を足す**

`src/recall_spike/link_ledgers.py` の末尾に追記する。

```python
def main(argv: list[str] | None = None) -> int:
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    # --paths: 拾ったファイルを全部出す。役割判定の偽陽性は件数では見えないので、
    # 目視で確かめる経路を残す。
    verbose = "--paths" in args
    repos = [Path(a) for a in args if a != "--paths"]
    dest = Path(__file__).resolve().parents[2] / "corpus" / "ledger"
    scans = rebuild(dest, repos)

    total = 0
    for scan in sorted(scans, key=lambda s: s.repo.name):
        total += len(scan.files)
        mark = {"ok": "  ", "empty": "!!", "missing": "??"}[scan.state]
        print(f"{mark} {scan.repo.name:28s} {len(scan.files):4d}  ({scan.state})")
        if verbose:
            for path in scan.files:
                print(f"      {path}")
    print(f"linked {total} files -> {dest}")

    bad = [s for s in scans if s.state != "ok"]
    if bad:
        names = ", ".join(s.repo.name for s in bad)
        print(f"注意: 寄与 0 本または不在の repo があります: {names}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 7: 実 fleet で走らせて確認**

Run: `cd ~/Projects/recall && bash scripts/link_ledgers.sh`
Expected: 9 行の repo ごとの件数が出て、合計が 0 でないこと。`!!` や `??` が付いた repo があればその名前が最後に出ること。

- [ ] **Step 8: commit**

```bash
cd ~/Projects/recall
git add src/recall_spike/link_ledgers.py tests/test_link_ledgers.py scripts/link_ledgers.sh
git commit -m "link-ledgers: an explicit repo list, per-repo counts, and a collision that fails first

The script found three of the fleet's twelve governance-holding repos, and the
other nine disappeared without an error. It now prints a line per repo and
names any that contributed nothing.

A flattened link name is lossy, so two different files can collide. The old
form let ln -s fail mid-run under set -e, which leaves a partial corpus; the
collision is now detected before anything is written.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: 検索側のガード

**Files:**
- Create: `~/Projects/recall/tests/test_search_gate.py`
- Modify: `~/Projects/recall/src/recall_spike/search.py:28-34`

**Interfaces:**
- Consumes: なし
- Produces: `corpus_state(corpus: Path) -> tuple[int, int]` ── `(リンク総数, 壊れたリンク数)`

- [ ] **Step 1: ガードの失敗する試験を書く**

`tests/test_search_gate.py` を新規作成。

```python
from pathlib import Path

from recall_spike.search import corpus_state, empty_corpus_note


def test_an_empty_corpus_is_counted_as_empty(tmp_path: Path):
    corpus = tmp_path / "ledger"
    corpus.mkdir()
    assert corpus_state(corpus) == (0, 0)


def test_a_broken_link_is_counted(tmp_path: Path):
    corpus = tmp_path / "ledger"
    corpus.mkdir()
    target = tmp_path / "gone.md"
    target.write_text("x\n", encoding="utf-8")
    (corpus / "a__b__gone.md").symlink_to(target)
    target.unlink()
    assert corpus_state(corpus) == (1, 1)


def test_the_empty_note_names_the_corpus_not_the_query(tmp_path: Path):
    corpus = tmp_path / "ledger"
    corpus.mkdir()
    note = empty_corpus_note(corpus)
    assert note is not None
    assert "corpus" in note
    assert "link_ledgers.sh" in note
    assert "語を変える" not in note


def test_a_non_empty_corpus_gets_no_note(tmp_path: Path):
    # A/B: 中身がある時に同じ助言が出るなら、検出器は状態を見ていない。
    corpus = tmp_path / "ledger"
    corpus.mkdir()
    target = tmp_path / "here.md"
    target.write_text("x\n", encoding="utf-8")
    (corpus / "a__b__here.md").symlink_to(target)
    assert empty_corpus_note(corpus) is None
```

- [ ] **Step 2: 試験を走らせて落ちることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/test_search_gate.py -v`
Expected: FAIL、`ImportError: cannot import name 'corpus_state'`

- [ ] **Step 3: ガードを実装**

`src/recall_spike/search.py` の `GATE_TOK = 3000` の行の直後に追記する。

```python
def corpus_state(corpus: Path) -> tuple[int, int]:
    """(リンク総数, 壊れたリンク数) を返す。走査対象を先に数えるため。"""
    if not corpus.is_dir():
        return (0, 0)
    entries = [p for p in corpus.iterdir() if p.is_symlink() or p.is_file()]
    broken = [p for p in entries if p.is_symlink() and not p.exists()]
    return (len(entries), len(broken))


def empty_corpus_note(corpus: Path) -> str | None:
    """corpus が空なら、原因を corpus 側と名指しする一行を返す。

    hit ゼロの原因が corpus 側にある時に「語を変える/広げる」と助言すると、
    読み手は query をいくら広げても何も出ないまま「無い」と結論する。
    """
    total, broken = corpus_state(corpus)
    if total == 0:
        return (
            f"[GATE] CORPUS EMPTY: {corpus} にリンクが 0 本。query ではなく corpus が空です。"
            " `bash scripts/link_ledgers.sh` で張り直してください。"
        )
    if broken:
        return (
            f"[GATE] CORPUS BROKEN: {broken}/{total} 本のリンクが切れています。"
            " `bash scripts/link_ledgers.sh` で張り直してください。"
        )
    return None
```

- [ ] **Step 4: `render_search` に corpus を渡せるようにする**

対象の関数は `render_search`(`src/recall_spike/search.py:22`)。CLI と MCP の両方がこれを呼ぶので、既定値つきの追加にして呼び出し側を壊さない。

シグネチャの次の行を探す。

```python
def render_search(docs, query: str, *, precise: bool = False, before: int = 1,
                  after: int = 2, max_chars: int = 1200, coverage: str | None = None) -> str:
```

次に差し替える。

```python
def render_search(docs, query: str, *, precise: bool = False, before: int = 1,
                  after: int = 2, max_chars: int = 1200, coverage: str | None = None,
                  corpus: Path | None = None) -> str:
```

- [ ] **Step 5: EMPTY の助言を差し替える**

同じファイルの次の行を探す。

```python
        out.append("[GATE] EMPTY: hit ゼロ。語を変える/広げる。")
```

次に差し替える。

```python
        note = empty_corpus_note(corpus) if corpus is not None else None
        out.append(note or "[GATE] EMPTY: hit ゼロ。語を変える/広げる。")
```

- [ ] **Step 6: 呼び出し側から corpus を渡す**

同じファイルの `main()` 内、次の行を探す。

```python
    print(render_search(docs, args.query, precise=args.precise, before=args.before,
                        after=args.after, max_chars=args.max_chars, coverage=args.coverage))
```

次に差し替える。

```python
    print(render_search(docs, args.query, precise=args.precise, before=args.before,
                        after=args.after, max_chars=args.max_chars, coverage=args.coverage,
                        corpus=Path(args.corpus)))
```

- [ ] **Step 7: 試験を走らせて通ることを確認**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/ -v`
Expected: PASS 17件

- [ ] **Step 8: 実際に空 corpus と非空 corpus で A/B を取る**

```bash
cd ~/Projects/recall
mkdir -p /tmp/empty-ledger
uv run python -m recall_spike.search --query firstmate --corpus /tmp/empty-ledger | head -3
uv run python -m recall_spike.search --query firstmate --corpus corpus/ledger | head -3
```

Expected: 前者に `CORPUS EMPTY` が出て、後者には出ないこと。両方に出るなら状態を見ていない。

- [ ] **Step 9: commit**

```bash
cd ~/Projects/recall
git add tests/test_search_gate.py src/recall_spike/search.py
git commit -m "search: when the corpus is empty, say so instead of blaming the query

A query against an empty corpus printed chunks=0 and advised broadening the
wording. A reader following that advice broadens forever and concludes the
material does not exist. The gate now counts the scan set first and names the
corpus as the cause, with the command that fixes it.

Broken links are counted too: a ledger deleted after linking otherwise reads
as nothing found.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: 第2工程 ── 8 repo の入口ファイル

**Files:**
- Rename: `CLAUDE.md` → `AGENTS.md`(5 repo。中身は動かさない)
- Create: `AGENTS.md`(2 repo。入口ファイルが1本も無い repo だけ)
- Modify: `AGENTS.md`(agent-harness。台帳の在り処を書き足す)
- Create: `CLAUDE.md`(symlink、8 repo すべて)

**Interfaces:**
- Consumes: Task 4 で確定した台帳の場所
- Produces: なし(最終成果物)

対象と、着手前に実測した現況。**既存の CLAUDE.md を消して雛形で置き換えてはならない**
── ivy だけで 13,535 バイトの固有教義が入っており、消せば戻らない。

| repo | 台帳の場所 | 現況 | やること |
| --- | --- | --- | --- |
| `~/Projects/ivy` | `_dev/` | CLAUDE.md 13,535B / AGENTS.md 無し | 改名 + symlink |
| `~/Projects/lab_akatsuki_pipeline` | `factcheck/成果物/` ほか | CLAUDE.md 4,952B / AGENTS.md 無し | 改名 + symlink |
| `~/Projects/MSprimary` | `report/` | CLAUDE.md 1,314B / AGENTS.md 無し | 改名 + symlink |
| `~/Projects/personal-recommender` | `_dev/` | CLAUDE.md 2,083B / AGENTS.md 無し | 改名 + symlink |
| `~/Projects/query-construction` | repo 直下 | CLAUDE.md 3,582B / AGENTS.md 無し | 改名 + symlink |
| `~/Projects/recall` | `成果物/` | どちらも無し | 新規作成 + symlink |
| `~/harness/xlsx-jsf` | `_dev/` | どちらも無し | 新規作成 + symlink |
| `~/harness/agent-harness` | `docs/` | AGENTS.md 2,341B / CLAUDE.md 180B の転送用 stub | 追記 + symlink |

台帳の在り処の記述は、改名する 5 repo すべてに既にある(実測)。ivy は `_dev/STATUS.md`
以下を読み順として、lab_akatsuki_pipeline は「ドキュメント (成果物/)」節でモジュールごとの
在り処を、MSprimary は `report/(STATUS=今 / TODO=次 / decisions=なぜ)` を、
personal-recommender は `_dev/` の読み順を、query-construction は repo 直下の
`STATUS.md` / `TODO.md` を名指ししている。よってこの 5 repo は中身を書き換えない。
書き足すのは agent-harness だけで、皮肉にも harness 自身の AGENTS.md にだけ
`docs/` を名指しする行が無い。

- [ ] **Step 1: 1 repo(ivy)で改名と symlink を確かめる**

```bash
cd ~/Projects/ivy
git status --porcelain          # 空であること。汚れていたら止める
git mv CLAUDE.md AGENTS.md
ln -s AGENTS.md CLAUDE.md
ls -l CLAUDE.md
git show HEAD:CLAUDE.md | diff - AGENTS.md && echo "CONTENT UNCHANGED"
```

Expected: `CLAUDE.md -> AGENTS.md`、そして `CONTENT UNCHANGED`。
diff が出るなら中身を触ってしまっているので `git checkout` で戻す。

- [ ] **Step 2: commit して1本目を確定**

```bash
cd ~/Projects/ivy
git add AGENTS.md CLAUDE.md
git commit -m "docs: one entry file, named for every agent rather than one

The body moves to AGENTS.md unchanged and CLAUDE.md becomes a symlink to it,
so a second copy of the same instructions is structurally impossible rather
than merely absent. Codex reads AGENTS.md and Claude Code reads CLAUDE.md;
both now reach the same bytes.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

- [ ] **Step 3: 残り 4 repo を同じ手順で改名する**

`lab_akatsuki_pipeline`、`MSprimary`、`personal-recommender`、`query-construction`。
Step 1 と 2 をそのまま繰り返す。`lab_akatsuki_pipeline` と `agent-harness` は
作業ツリーが汚れているので、`git add` は AGENTS.md と CLAUDE.md の2本だけに限る。
`lab_akatsuki_pipeline/deploy/CLAUDE.md` は下位ディレクトリの別ファイルで、対象外。

- [ ] **Step 4: 入口ファイルが無い 2 repo に新規作成する**

`~/Projects/recall/AGENTS.md` と `~/harness/xlsx-jsf/AGENTS.md`。
`<台帳の場所>` は recall が `成果物/`、xlsx-jsf が `_dev/`。

```markdown
# Repository instructions

このリポジトリの統治記録は `<台帳の場所>` にある。STATUS(現況)、TODO(次にやること)、
decisions(なぜそう決めたか)、archive(凍結履歴)の四役。

グローバル規則は各ツールが自分の側を自動で読むので、ここには書かない。
ここに書くのはこのリポジトリ固有のことだけ。
```

その後 `ln -s AGENTS.md CLAUDE.md` して、Step 2 と同じ本文で commit する。

- [ ] **Step 5: agent-harness に台帳の在り処を書き足し、stub を symlink にする**

`~/harness/agent-harness/AGENTS.md` の `# Repository instructions` 見出しの直後に
次を挿入する。

```markdown
This repository keeps its governance records in `docs/`: STATUS (where things
stand), TODO (what is next), decisions (why a choice was made), and archive
(frozen history). The decisions ledger is in unit form under
`docs/decisions/units/`, one file per decision, with relations as separate
records in `docs/decisions/relations/`.
```

続いて 180 バイトの転送用 stub を symlink に置き換える。stub は
`~/.claude/CLAUDE.md` とは別物で、`harnessctl` が管理しているのは
`harness/global/CLAUDE.md` → `~/.claude/CLAUDE.md` の線だけ(確認済み)。
この repo 直下の CLAUDE.md はどの install 経路にも乗っていない。

```bash
cd ~/harness/agent-harness
git rm --cached CLAUDE.md
rm -f CLAUDE.md
ln -s AGENTS.md CLAUDE.md
ls -l CLAUDE.md
```

- [ ] **Step 6: 全 8 repo で symlink になっていることを確認**

```bash
for r in ~/Projects/ivy ~/Projects/lab_akatsuki_pipeline ~/Projects/MSprimary \
         ~/Projects/personal-recommender ~/Projects/query-construction \
         ~/Projects/recall ~/harness/xlsx-jsf ~/harness/agent-harness; do
  printf "%-40s %s\n" "$(basename $r)" "$(readlink $r/CLAUDE.md || echo 'NOT A SYMLINK')"
done
```

Expected: 8 行すべて `AGENTS.md`

- [ ] **Step 7: 改名した 5 repo で中身が1バイトも動いていないことを確認**

```bash
for r in ~/Projects/ivy ~/Projects/lab_akatsuki_pipeline ~/Projects/MSprimary \
         ~/Projects/personal-recommender ~/Projects/query-construction; do
  n=$(basename $r)
  if (cd $r && git show HEAD~1:CLAUDE.md | diff -q - AGENTS.md >/dev/null 2>&1); then
    printf "%-40s SAME\n" "$n"
  else
    printf "%-40s CHANGED\n" "$n"
  fi
done
```

Expected: 5 行すべて `SAME`。`CHANGED` が出た repo は中身を失っている可能性がある。

---

### Task 7: TDF の2実体を1本に畳む

**Files:**
- Modify: `~/Projects/TDF/AGENTS.md`
- Delete: `~/Projects/TDF/CLAUDE.md`(symlink に置き換え)

**Interfaces:**
- Consumes: なし
- Produces: なし(最終成果物)

TDF が2実体を持つのは、次の1行が互いに違うためだけ。他は同一。

```
CLAUDE.md : グローバル規則は `~/.claude/CLAUDE.md` に従う
AGENTS.md : グローバル規則は `~/.Codex/AGENTS.md` に従う
```

harness はグローバル教義を `~/.claude/CLAUDE.md` と `~/.codex/AGENTS.md` の両方に install しており、各ツールは自分の側を自動で読む。この行は不要。落とせば byte 同一になり symlink が成立する。なお `~/.Codex` は大文字の C で、実体は `~/.codex`。macOS は大小同一視で動くが Linux では外れる。この行が消えるので同時に解消する。

- [ ] **Step 1: 差分が1行だけであることを確認**

```bash
cd ~/Projects/TDF && diff CLAUDE.md AGENTS.md
```

Expected: 3行目の1箇所だけ。ほかに差分があれば、それを解消してから進む。

- [ ] **Step 2: AGENTS.md から参照行を落とす**

`~/Projects/TDF/AGENTS.md` の次の行を削除する。

```
グローバル規則（出力スタイル・ドキュメントガバナンス4役割・プロンプト規則・自分でやる方針）は `~/.Codex/AGENTS.md` に従う。ここは TDF 固有のみ。
```

代わりに次の1行を同じ位置に置く。

```
ここに書くのは TDF 固有のことだけ。グローバル規則は各ツールが自分の側を自動で読む。
```

- [ ] **Step 3: 台帳の場所を明記する**

`~/Projects/TDF/AGENTS.md` の見出し直後に次を追記する。

```markdown
このリポジトリの統治記録は `成果物/` にある。STATUS(現況)、TODO(次にやること)、
decisions(なぜそう決めたか)、archive(凍結履歴)の四役。
```

- [ ] **Step 4: CLAUDE.md を symlink にする**

```bash
cd ~/Projects/TDF
git rm --cached CLAUDE.md
rm -f CLAUDE.md
ln -s AGENTS.md CLAUDE.md
ls -l CLAUDE.md
```

Expected: `CLAUDE.md -> AGENTS.md`

- [ ] **Step 5: commit**

```bash
cd ~/Projects/TDF
git add AGENTS.md CLAUDE.md
git commit -m "docs: fold the two doctrine files into one

The two files differed by a single line, each pointing at its own global
doctrine. The harness installs that doctrine to both runtime locations and
each tool reads its own automatically, so the line was not carrying anything.
Dropping it makes the files identical, which is what lets CLAUDE.md become a
symlink and makes a second copy structurally impossible.

The dropped line also spelled ~/.Codex with a capital C, which resolves on a
case-insensitive filesystem and would not on Linux.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 8: 検収

**Files:**
- なし(確認のみ)

- [ ] **Step 1: 全試験を走らせる**

Run: `cd ~/Projects/recall && uv run --group dev pytest tests/ -v`
Expected: PASS 13件、FAIL 0件

- [ ] **Step 2: 実 fleet で張り替えて件数を見る**

Run: `cd ~/Projects/recall && bash scripts/link_ledgers.sh`
Expected: 9 repo の行がすべて `ok`。`!!` や `??` が付く repo があれば、その repo の統治記録の在り処を確かめてから進む。

- [ ] **Step 2b: 拾ったパスを目視で確かめる**

件数は偽陽性を隠す。実際に何を台帳と見なしたかを一度は見る。

Run: `cd ~/Projects/recall && bash scripts/link_ledgers.sh --paths | head -60`
Expected: 統治ディレクトリの外(`_dev/archive/` の grill 木や計画書、`data/` 配下の成果物)が1本も含まれないこと。含まれていたら Task 2 の除外規則が効いていない。

- [ ] **Step 3: 実際に引けることを確かめる**

```bash
cd ~/Projects/recall
uv run python -m recall_spike.search --query "firstmate 不採用" --corpus corpus/ledger | head -8
```

Expected: `chunks=` が 0 でなく、`d-ah-20260730-008` を含むチャンクが出ること。出なければ agent-harness の走査が効いていない。

- [ ] **Step 4: 入口ファイルを全数確認**

```bash
for r in ~/Projects/ivy ~/Projects/lab_akatsuki_pipeline ~/Projects/MSprimary \
         ~/Projects/personal-recommender ~/Projects/query-construction \
         ~/Projects/recall ~/Projects/TDF ~/harness/xlsx-jsf ~/harness/agent-harness; do
  printf "%-40s %s\n" "$(basename $r)" "$(readlink $r/CLAUDE.md || echo 'NOT A SYMLINK')"
done
```

Expected: 9 行すべて `AGENTS.md`

- [ ] **Step 5: decisions に記録を残す**

agent-harness に unit を1本書く。id は `ls docs/decisions/units/ | grep 20260731 | tail -1` で空きを確認してから採る。cutoff 後の日付になるので `confirmation` と `provenance` の `model=` が必須。

内容は、四要件に対して何を作り何を作らなかったか、`成果物` 決め打ちが 12 中 3 しか見つけなかったという実測、archive が2つの意味を持つこと、そして relation の supersession が検索に出ないという範囲外事項。

```bash
cd ~/harness/agent-harness
python3 scripts/check_decision_records.py
```

Expected: exit 0

## 範囲外(黙って落とさず明記する)

- relation を corpus から外した結果、「この判断は後で覆されている」という信号は検索では出ない。hit の id で relation を引き直す仕組みは作らない。
- 保留した 3 repo(`firstmate`、`requirements-agent`、`tabby-claude-status`)は対象外。再検討の条件は設計文書に記載済み。
- 生成ツール(Graphify / agentmap 等)は入れない。
- `MAX_GOVERNANCE_DEPTH = 2` は実測での最深値。3階層に置く repo が現れたら試験ごと更新する。
