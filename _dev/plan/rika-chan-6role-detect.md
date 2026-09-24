# rika-chan 6役検知 実装計画

**目的**: `/rika-chan` 1回の利用者向け出力に、reposhape の 6役が検知した規則違反・陳腐化・不要（と knowledge / rulings の未採用）が6役すべて見える形で表れ、harness-architecture の TODO 行「Until the other session's exsource lane is not live」が TODO 役の違反として出る。
**方式**: 検知ロジックは `skills/rika-chan/reference/` の 6役側（規則は `repo-shape.md`、機械検査は `check_six_roles.py`）。rikachan 側は呼び出しと DONE への受け渡しだけ。見つけた行は削減しない。6役以外の探索結果は report に残し、実装しない。
**入力 frame**(grill slot table `~/.local/state/agent-harness/grill/agent-harness-3f162f04de-w90-p1/state.json`、逐語):
- outcome ── reposhape の 6役 に関する修正は必須成果。両方。reposhape の 6役 が検知する側。rikachan 側の必須修正は呼び出しと受け渡しに限る。検知は6役側。実装は6役のみ。他はreportに残す。TODO は 6役 の1つ。残る5役についても同様に違反を検知できる。陳腐化と不要は別種の検知項目として両方必須。TODO役と同等の検知項目・粒度・呼び出し経路を残る5役にも揃える。残る5役の陳腐化と不要は各役固有の状態を定義して検知する。6役自身が対象外を検査しないことまで必須。/rika-chan を次使った時に、その違反を検知できている。例: この作業の中での /rika-chan 再実行の利用者向け出力に、harness-architecture の TODO の Until the other session's exsource lane is not live が TODO 役の違反として表れる。
- constraint ── 6役の検知は rikachan の規則どおり常に、利用が扱っている対象は操作するリポジトリ全体。6役すべてを毎回走らせる。/rika-chan 利用1回につき1度。reposhape の 6役 が検知する側。今回の全repo探索は rikachan ではなく専用 agent による情報収集。対象は実行環境にある、かつ TODO / STATUS / decisions / archive の4つが揃っている repo。置き換えもSTATUS役として数える。gitignore にある4役も揃っていると数える。モジュール配下にだけある4役も揃っていると数える。archive が空でも揃っていると数える。knowledge / rulings の未採用は成功であり不能ではない。残る5役にTODO役相当の検知規則が無い場合、規則・スキル定義の新設まで必須。規則も揃える。見つけた違反は削減せず残して確認する。6役の常時検知がエラー・不能のとき、当該の rikachan 利用を失敗させる。陳腐化の判定は履歴との照合まで必須。6役自身が対象外を検査しないことまで必須。
- out_of_scope ── 解決・削減は成果の出方次第。今回は本当に効果が出るかの検証まで。実装は6役のみ。他はreportに残す。
- done_criteria ── /rika-chan を次使った時に、その違反を検知できていること。6役の判定が rikachan の利用者向け出力に表れることまで。未採用も出す。6役すべてが見えるように。この作業の中で再実行して確認まで。4役が揃っている repo 全部で再実行する。確認の再実行対象に harness-architecture を足す（4役が欠けていても 例: のため）。規則違反・陳腐化・不要の3種×6役の実例は、4役が揃っている repo の集合全体で揃えばよい。本当に効果が出るかの検証まで。例: この作業の中での /rika-chan 再実行の利用者向け出力に、harness-architecture の TODO の Until the other session's exsource lane is not live が TODO 役の違反として表れる。

## Global Constraints

- 検知ロジックは 6役側。rikachan 側は `python3 <this-skill>/reference/check_six_roles.py <所有repo>` の呼び出しと DONE への受け渡しだけ。SKILL.md に判定規則を書かない。
- `/rika-chan` 利用1回につき1度、6役すべてを走らせる。DISABLED 以外では飛ばさない。repo-shape の dirty-tree gate より前に呼ぶ。
- 検査範囲は操作するリポジトリ全体。finding の path を `realpath` し、所有 repo の `realpath` の外なら捨てる。外の repo を `git -C` しない。symlink が外へ出るならその先を読まない。
- 検知のエラー・不能は rikachan 利用を失敗させる（BLOCKED）。UNKNOWN に畳まない。knowledge / rulings の未採用は成功であり不能ではない。
- 見つけた違反は削減しない。checker も doc-sync も、この走行では sniffed 行を TODO から消さない。
- 実装は 6役のみ。入口ペア未設置・P3・他 repo 作業などの 6役以外は `_dev/plan/rika-chan-6role-other-findings.md` に残し、コードを変えない。
- 陳腐化は対象 repo で `git -C <repo> log -1 --format=%cI -- <path>` まで必須。gitignore 台帳で履歴が空なら `class` は `履歴なし`（日本語で固定）。沈黙を新鮮と読まない。
- model-facing 文書（SKILL.md, repo-shape.md, check_six_roles.py, decisions unit, commit message）は英語。plan と owner 向け report は日本語。
- commit するなら `skills/rika-chan/` と `docs/decisions/units/` と `harness/global/reference/doc-governance-detail.md` と `_dev/plan/rika-chan-6role-other-findings.md` のこの作業の path だけ。`git add -A` しない。Phase 1〜5 の Validation 末尾で `git diff --name-only` がその集合の外を出したら失敗。
- `python3 skills/rika-chan/reference/check_entry_pair.py --self-test` は緑のまま。入口ペア CLEAN 条件は変えない。

## 採らなかった案

- **検知を doc-sync の TODO membership のままにする** ── owner「reposhapeの6役が検知する側」「検知は6役側」。d-ah-20260916-002 の choice は “The check lives in doc-sync conformance, not in repo-shape.” この frame がその置き場所を 6役側へ移す。surface・削除しない、は残す。
- **rikachan 本体に判定を書く** ── owner「呼び出しと受け渡しに限る」。
- **6役以外（入口ペア、P3、他 repo TODO）もこの作業で直す** ── owner「実装は6役のみ。他はreportに残す」。
- **見つけた行を消してから確認する** ── owner「削減せず残して確認する」。
- **不能なら UNKNOWN で続行** ── owner「失敗させる」。現行 SKILL.md の「UNKNOWN は走行を止めない」は 6役検知には適用しない。
- **knowledge / rulings 未採用を不能にする** ── owner「成功。未採用は不能ではない」。
- **確認対象を 4役揃い repo だけにする** ── owner が A を選んだ。harness-architecture は archive が無く 4役未満でも、例: のため確認対象に足す。
- **各 repo に 3種×6役が全部揃うことを要求する** ── owner「集合全体で揃えばよい」。
- **dirty tree では repo-shape 全体を飛ばし、6役検知も飛ばす** ── 常時検知と衝突する。検知は dirty-tree gate より前。
- **確認を checker だけで済ませ、`/rika-chan` を回さない** ── done_criteria「この作業の中で再実行して確認」。確認対象 7 repo それぞれで総合走行を試み、利用者向け出力に 6役検知行を残す。

## 一次資料の所在

- `skills/rika-chan/SKILL.md` 走行固定順と DONE テンプレ（membership 行は 58 行付近）。
- `skills/rika-chan/reference/repo-shape.md` ── 入口ペア CLEAN と dirty-tree gate。6役規則の置き場所。
- `skills/rika-chan/reference/doc-sync.md` ── 現行 TODO membership と STATUS 鮮度の git 照合。
- `skills/rika-chan/reference/check_entry_pair.py` ── checker の形（`--self-test`、stdout `ok`、stderr reason、exit 0/1）。
- `harness/global/reference/doc-governance-detail.md` 「what is not TODO」と knowledge/rulings の cap / pointer。
- `docs/decisions/units/d-ah-20260916-002.md` ── 置き場所を 6役側へ移す unit が supersedes する対象。
- `docs/decisions/units/d-ah-20260916-001.md` ── 入口ペアは別問題。触らない。
- `Projects/harness-architecture/TODO.md` 9 行目 ── 例: の本文。

## 確認対象 repo（2026-09-17 計測、2 経路）

4役（TODO / STATUS または 台帳 / decisions / archive。空 archive 可、gitignore 可、モジュール配下可）が揃っているもの。worktree・lane（名前に `seat` `mut` `lane` を含む sibling）は除外。

| repo | 根拠 |
|---|---|
| `~/Projects/MSprimary` | `report/` に 4役 + knowledge/rulings |
| `~/Projects/TDF` | `成果物/TODO.md`、`成果物/台帳.md`（STATUS 置き換え）、`成果物/decisions.md`、`_dev/archive` |
| `~/Projects/ivy` | `_dev/` に 4役 |
| `~/Projects/lab_akatsuki_pipeline` | モジュール `成果物/` に 4役 |
| `~/Projects/recall` | `成果物/` に 4役 |
| `~/harness/agent-harness` | `docs/` に TODO/STATUS/decisions、`_dev/archive` |
| `~/Projects/harness-architecture` | 4役未満。例: のため確認対象に足す |

再計測: Phase 0 の script。集合が変わったらこの表を script 出力で置き換え、確認 Phase の argv をそれに合わせる。

---

### Phase 0: 確認対象の凍結リスト

**対象**:
- create: `skills/rika-chan/reference/list_six_role_targets.py`
- modify: なし
- test: 同 file の `--self-test`

**Interfaces**:
- Consumes: なし（実行環境の filesystem）
- Produces: argv は `--roots <dir> [<dir>...]`（必須、1つ以上）、`--also <abs-path>`（任意・繰り返し）。stdout は絶対 path を1行1 repo、最終行も含め各行は `\\n` 終わり。`.git` が file（worktree）なら除外。4役判定: TODO.md があり、STATUS.md または 台帳.md があり、decisions.md または decisions ディレクトリがあり、archive ディレクトリがある（空可、gitignore 可、モジュール配下可）。`--also` は 4役判定をせず足す。

**Acceptance**: script が上表の 6 件を出し、`--also ~/Projects/harness-architecture` で 7 件目が足る。`TDF-seat-p6` と `agent-harness-mut` は出ない。

**Validation**:
```bash
set -e
out=$(python3 skills/rika-chan/reference/list_six_role_targets.py --self-test)
test "$out" = "ok"
python3 -c 'import subprocess,sys; p=subprocess.run([sys.executable,"skills/rika-chan/reference/list_six_role_targets.py","--roots"],capture_output=True); assert p.returncode==2, p.returncode'
python3 skills/rika-chan/reference/list_six_role_targets.py \
  --roots ~/Projects ~/harness \
  --also ~/Projects/harness-architecture \
  > /tmp/six-role-targets.txt
python3 -c '
from pathlib import Path
raw=Path("/tmp/six-role-targets.txt").read_bytes()
assert raw.endswith(b"\n"), "no trailing newline"
g=set(raw.decode().splitlines())
need={
"~/Projects/MSprimary",
"~/Projects/TDF",
"~/Projects/ivy",
"~/Projects/lab_akatsuki_pipeline",
"~/Projects/recall",
"~/harness/agent-harness",
"~/Projects/harness-architecture",
}
assert need <= g, sorted(need-g)
for p in g:
    git=Path(p)/".git"
    assert not git.is_file(), p
print("MATCH")
'
```

**Escalation**: 実行環境に上表の path が無い（disk から消えた）。git で戻せない。

**うまくいかない時**: `--roots` が空なら exit 2。`--also` の path が無いならその1行を stderr に書いて exit 1（確認集合を静かに縮小しない）。

---

### Phase 1: 6役の規則を repo-shape に新設する

**対象**:
- create: `docs/decisions/units/d-ah-YYYYMMDD-NNN.md`（当日の次 id。`scripts/check_decision_records.py` が通る形）
- modify: `skills/rika-chan/reference/repo-shape.md`（末尾に「Six-role detection」節）
- modify: `harness/global/reference/doc-governance-detail.md` 「what is not TODO」末尾の文 `Detail of the walk: rika-chan \`reference/doc-sync.md\` (TODO membership).` を `check_six_roles.py` と `repo-shape.md` へ向ける
- test: なし（文書。機械検査は Phase 2）

**Interfaces**:
- Consumes: Phase 0 なし。一次資料の role 定義。
- Produces: 下表の 18 セルが `repo-shape.md` に英語で1セル1見出し。JSON の `kind` は日本語（規則違反 / 陳腐化 / 不要）。見出し接尾辞との対応は Phase 1 の map 行。checker は見出し文字列を JSON にコピーしない。

各役の3種。TODO 規則違反は doc-governance-detail.md 「what is not TODO」。TODO の完了残りは doc-sync.md の “no completed item left Active” / “do not leave them checked-off”（行頭 `済` はその判定の aid）。STATUS snapshot は doc-sync.md “What is true now, not how it got there”（日本語過去形検出器ではない）。knowledge 陳腐化は「scope 中に decisions へ落ちた durable fact に knowledge の pointer が無い」。新設は残るセルの同等粒度。

| 役 | 規則違反 | 陳腐化（履歴照合） | 不要 |
|---|---|---|---|
| TODO | what is not TODO（freeze / other-session / done-elsewhere / won't-do / Active do-not-start / owner-ratifies-default）。1行1件。 | Active に完了（行頭 `済`、`[x]`、checked-off）。題は bullet から `- ` と任意の `P[0-2]: ` を除いた先頭20 unicode 字。照合: `git -C <repo> log -S '<題>' -1 --format=%cI -- <decisions-path>` が `git -C <repo> log -L <line>,<line>:<TODO-path> -1 --format=%cI` より新しい、または行自身が完了を宣言。 | TODO に残った won't-do。同一題の重複行。 |
| STATUS | snapshot でない（「What is true now, not how it got there」に反する履歴本文）。STATUS↔TODO 矛盾。 | `git -C <repo> log -1 --format=%cI -- <STATUS>` が同一 repo の decisions 最新 `%cI` より古い。空なら `class`=`履歴なし`。 | 同じ所有 repo に STATUS 役が2か所。finding の path は後者、line=1、quote はその path。 |
| decisions | 過去 entry の rewrite は `git -C <repo> log -p -1 -- <decisions-path>` と `git -C <repo> diff -- <decisions-path>`（working tree。C0 は使わない）。unit 形なら freeze 済み散文への append、nested relation、必須 field 空。 | supersedes された unit / 後の entry が否定した命題を TODO または STATUS がまだ主張。照合: `git -C <repo> log -1 --format=%cI -- <後続>`。 | 未決の問いが decisions に載っている（draft）。 |
| archive | archive 配下の rewrite は `git -C <repo> diff -- <archive>` と `git -C <repo> log -p -1 -- <archive>`。 | live の TODO/STATUS が archive の文を現況として指す。照合: 指された file の `git -C <repo> log -1 --format=%cI`。 | 所有 repo 内の第二 archive が同じ4役を持つ。path は後者、line=1、quote はその path。空 archive は違反ではない。 |
| knowledge | 採用時: pointer 無し bullet、file が cap 超過、日付エントリの append。未採用は `unadopted`。 | 採用時: scope 中に decisions へ落ちた durable fact に knowledge の pointer が無い。scope は `git -C <repo> log -1 -p -- <decisions-paths>` と `git -C <repo> diff HEAD -- <decisions-paths>`（C0 前の呼び出しなので HEAD と working tree）。 | 採用時: will が knowledge に居る。 |
| rulings | knowledge と同じ構造規則。未採用は `unadopted`。 | 採用時: owner の standing will が decisions にだけあり rulings に無い。照合: その decisions の `%cI`。 | 採用時: fact が rulings に居る。 |

採用の読み方: 入口 doc（`AGENTS.md` が regular file ならそれ、無ければ `CLAUDE.md`）。両方無いのは不能ではない。knowledge/rulings は `unadopted`、4役は `ran`。本文に `knowledge.md` / `owner-rulings.md` / `rulings.md` と、`always-read` または `必読` が出ていれば採用。ファイルが有っても入口が名乗らなければ未採用。

d-ah-20260916-002 を supersedes する unit の `choice` は次を含む: the walk lives in repo-shape six-role detection (`check_six_roles.py`); surface, do not auto-delete; unadopted is success; detection failure fails the rika-chan run.

`repo-shape.md` の見出しは英語で固定する。18 本は `### TODO rule-break` `### TODO stale` `### TODO unneeded` と、STATUS / decisions / archive / knowledge / rulings でも同じ 3 接尾辞。JSON の `kind` は日本語で、対応は rule-break=規則違反、stale=陳腐化、unneeded=不要。

**Acceptance**: `repo-shape.md` に上表 18 見出し（`### {role} {kind}`）がある。unit が `python3 scripts/check_decision_records.py` で通る。doc-governance-detail.md の walk 参照が `repo-shape.md` と `check_six_roles.py` を指す。

**Validation**:
```bash
set -e
python3 -c '
from pathlib import Path
p=Path("skills/rika-chan/reference/repo-shape.md").read_text()
roles=["TODO","STATUS","decisions","archive","knowledge","rulings"]
kinds=["rule-break","stale","unneeded"]
lines=p.splitlines()
for r in roles:
  for k in kinds:
    h=f"### {r} {k}"
    i=next((n for n,l in enumerate(lines) if l.strip()==h), None)
    assert i is not None, h
    body=[]
    for l in lines[i+1:]:
      if l.startswith("### "):
        break
      body.append(l)
    assert sum(len(x.strip()) for x in body)>=80, h
print("HEADS_OK")
'
test "$(python3 skills/rika-chan/reference/check_entry_pair.py --self-test)" = "ok"
python3 scripts/check_decision_records.py
python3 -c '
from pathlib import Path
t=Path("harness/global/reference/doc-governance-detail.md").read_text()
assert "check_six_roles.py" in t
assert "repo-shape.md" in t.split("what is not TODO",1)[-1]
units=list(Path("docs/decisions/units").glob("d-ah-*.md"))
assert any("check_six_roles.py" in p.read_text() and p.name!="d-ah-20260916-002.md" for p in units)
allow={"skills/rika-chan","docs/decisions/units","harness/global/reference/doc-governance-detail.md","_dev/plan/rika-chan-6role-other-findings.md"}
import subprocess
changed=subprocess.check_output(["git","diff","--name-only"],text=True).splitlines()
for c in changed:
    assert any(c==a or c.startswith(a.rstrip("/")+"/") for a in allow), c
print("MATCH")
'
```

**Escalation**: unit id の衝突（同日の他 session が同じ NNN を取った）。

**うまくいかない時**: id が衝突したら `scripts/check_decision_records.py` が落とすので、空き NNN を付け直す。見出し文字列は上の `{r} {k}` 以外にしない（Phase 2 がこれを parse するわけではないが Validation が固定する）。

---

### Phase 2: `check_six_roles.py`

**対象**:
- create: `skills/rika-chan/reference/check_six_roles.py`
- modify: なし
- test: 同 file `--self-test`（temp dir fixture）

**Interfaces**:
- Consumes: Phase 1 の 18 セル。argv は所有 repo の絶対 path 1つ、または `--self-test`。
- Produces: stdout に JSON 1 object（pretty しない、末尾改行1つ）。stderr に不能理由。exit 0 = 走った（findings が空でなくても、`unadopted` でも）。exit 1 = 不能。exit 2 = usage。

JSON 形（key 順不同、この key は必須）:

```json
{
  "repo": "<realpath>",
  "roles": {
    "TODO": {"status": "ran", "findings": []},
    "STATUS": {"status": "ran", "findings": []},
    "decisions": {"status": "ran", "findings": []},
    "archive": {"status": "ran", "findings": []},
    "knowledge": {"status": "unadopted", "findings": []},
    "rulings": {"status": "unadopted", "findings": []}
  }
}
```

`findings[]` の1件: `{"kind":"規則違反"|"陳腐化"|"不要","path":"<repo内相対posix>","line":<int>,"quote":"<その行>","class":"<短号>"}`。`status` は `ran` または `unadopted`。不能時は JSON を出さず stderr 1行。

不能: repo が directory でない、`.git` が無い（directory でも file でもない）、例外。入口 doc が無いのは不能ではない（knowledge/rulings は unadopted）。findings の有無は不能ではない。checker は対象 tree を write しない。

対象外: `path` を repo root からの相対にする前に `Path(file).resolve()` が `repo.resolve()` の配下か見る。配下でなければその file を skip（finding にしない、不能にもしない）。

TODO 走査: Active / Deferred の bullet（行頭 `- `）。例: 行は `Until the other session's exsource lane is not live` を quote に含み `kind=規則違反` `class=other-session`。

**Acceptance**: `--self-test` が ok。harness-architecture 実体に対して exit 0 かつ TODO findings のどれかの quote が `Until the other session's exsource lane is not live` を含む。agent-harness に対して knowledge と rulings が `unadopted`。MSprimary に対して knowledge と rulings が `ran`。

**Validation**:
```bash
set -e
test "$(python3 skills/rika-chan/reference/check_six_roles.py --self-test)" = "ok"
python3 -c '
import json, subprocess, sys
q="Until the other session" + chr(39) + "s exsource lane is not live"
def run(repo):
    p=subprocess.run([sys.executable,"skills/rika-chan/reference/check_six_roles.py",repo],capture_output=True,text=True)
    assert p.returncode==0, p.stderr
    return json.loads(p.stdout)
ha=run("~/Projects/harness-architecture")
assert ha["roles"]["TODO"]["status"]=="ran"
hits=[f for f in ha["roles"]["TODO"]["findings"] if q in f["quote"] and f["kind"]=="規則違反"]
assert hits, ha["roles"]["TODO"]
ah=run("~/harness/agent-harness")
assert ah["roles"]["knowledge"]["status"]=="unadopted"
assert ah["roles"]["rulings"]["status"]=="unadopted"
ms=run("~/Projects/MSprimary")
assert ms["roles"]["knowledge"]["status"]=="ran"
assert ms["roles"]["rulings"]["status"]=="ran"
assert subprocess.run([sys.executable,"skills/rika-chan/reference/check_entry_pair.py","--self-test"],capture_output=True,text=True).stdout.strip()=="ok"
import subprocess as sp
allow={"skills/rika-chan","docs/decisions/units","harness/global/reference/doc-governance-detail.md","_dev/plan/rika-chan-6role-other-findings.md"}
for c in sp.check_output(["git","diff","--name-only"],text=True).splitlines():
    assert any(c==a or c.startswith(a.rstrip("/")+"/") for a in allow), c
print("MATCH")
'
```

`--self-test` が必ず持つ fixture（欠けたら `--self-test` が ok を出さない）: (1) 外へ出る symlink 配下の TODO は finding 0 件 (2) AGENTS/CLAUDE 無し → knowledge/rulings unadopted かつ exit 0 (3) 行頭 `済` の Active は 陳腐化 (4) `.git` 無し → exit 1 (5) STATUS file の commit `%cI` が decisions より古い → 陳腐化（git -C その fixture repo）(6) TODO / STATUS / decisions / archive / knowledge / rulings の6役それぞれに 規則違反・陳腐化・不要が1件以上出る fixture（knowledge/rulings は採用済み fixture）。

**Escalation**: なし。不能は exit 1 で Phase 3 が rikachan を止める。

**うまくいかない時**: JSON が壊れたら `--self-test` が落ちるので parser を直す。harness-architecture の TODO が動いて 例: 行が消えていたら、確認を止め owner に返す（削減せず残す約束の破れ）。

---

### Phase 3: rikachan の呼び出しと受け渡し

**対象**:
- modify: `skills/rika-chan/SKILL.md`（走行固定順と DONE テンプレ）
- modify: `skills/rika-chan/MEMORY.md`（共通規則1行）
- test: なし（文言。機械は Phase 2 と Phase 6）

**Interfaces**:
- Consumes: Phase 2 の JSON。
- Produces: DONE に 6役行。不能なら BLOCKED で走行停止。

SKILL.md に足す手順は step 0 の直後・step 0.5 の前（英語）。blind-sweep が blocked でも 6役検知は既に走っている。特定パス走行でも DISABLED 以外省略しない。`/rika-chan` 1回1度。

JSON の形は Phase 2 と同じ（この phase だけ読んでも使える）: stdout 1 object、`repo`、`roles.<TODO|STATUS|decisions|archive|knowledge|rulings>.{status,findings}`、`findings[].{kind,path,line,quote,class}`。`kind` は日本語 規則違反 / 陳腐化 / 不要。`status` は `ran` または `unadopted`。

1. After step 0 has the owning repo, run `python3 <this-skill>/reference/check_six_roles.py <owning-repo>` once.
2. Exit 1 or 2: stop as BLOCKED. Headline: `6役検知 cannot run: <stderr>`. Do not continue to 0.5 / C0 / mutation. Do not name DONE.
3. Exit 0: keep the JSON. Do not edit the target tree because of it. Do not copy the 18-cell rule table into SKILL.md.
4. Continue the existing order from 0.5. repo-shape dirty-tree gate stays after this call.

SKILL.md に `### TODO rule-break` を書いてはならない（判定規則は repo-shape.md 側）。

DONE テンプレ: 準拠判定行から `TODO membership: <N smells (M lines read)>` を削除する。代わりに repo-shape 行の直後へ:

```
- 6役検知: RAN ── TODO 規則違反 <n> 陳腐化 <n> 不要 <n>; STATUS 規則違反 <n> 陳腐化 <n> 不要 <n>; decisions 規則違反 <n> 陳腐化 <n> 不要 <n>; archive 規則違反 <n> 陳腐化 <n> 不要 <n>; knowledge <ran 規則違反 n 陳腐化 n 不要 n | 未採用>; rulings <ran 規則違反 n 陳腐化 n 不要 n | 未採用>
- 6役検知 例: <role> <kind> <path>:<line> <quote>
```

`6役検知 例:` は JSON の findings を最大 20 件、1 finding 1行。harness-architecture では quote に `Until the other session's exsource lane is not live` が含まれる行が必須。

6役すべてが `roles` に現れ、未採用も `未採用` と書く。ゼロ件の kind も `0` と書く。

step 2 の説明文「準拠判定と membership は毎走行」を「準拠判定は毎走行。membership は 6役検知」に直す。

MEMORY.md の見出しは `# 共通`（現行 file の live 見出し）。そこに1行: 6役検知は check_six_roles.py、不能は BLOCKED、未採用は成功、行は消さない。

**Acceptance**: SKILL.md が `check_six_roles.py` を呼び、DONE に 6役すべてと 未採用 がある。`TODO membership:` が SKILL.md に残らない。

**Validation**:
```bash
set -e
python3 -c '
from pathlib import Path
t=Path("skills/rika-chan/SKILL.md").read_text()
assert "check_six_roles.py" in t
assert "TODO membership:" not in t
assert "0.5" in t
# call is before 0.5: the check_six_roles.py line number < first "0.5." heading line
lines=t.splitlines()
cs=next(i for i,l in enumerate(lines,1) if "check_six_roles.py" in l)
bs=next(i for i,l in enumerate(lines,1) if l.startswith("0.5."))
assert cs < bs, (cs, bs)
assert "### TODO rule-break" not in t
assert "6役検知:" in t
assert "未採用" in t.split("6役検知:",1)[1]
for r in ("TODO","STATUS","decisions","archive","knowledge","rulings"):
    assert r in t.split("6役検知:",1)[1]
m=Path("skills/rika-chan/MEMORY.md").read_text()
sec=m.split("\n# 共通\n",1)[1].split("\n# repo 別\n",1)[0]
assert "check_six_roles.py" in sec
assert "BLOCKED" in sec
import subprocess as sp
allow={"skills/rika-chan","docs/decisions/units","harness/global/reference/doc-governance-detail.md","_dev/plan/rika-chan-6role-other-findings.md"}
for c in sp.check_output(["git","diff","--name-only"],text=True).splitlines():
    assert any(c==a or c.startswith(a.rstrip("/")+"/") for a in allow), c
print("MATCH")
'
```

**Escalation**: なし。

**うまくいかない時**: DONE 字数が膨らんでも 6役を省略しない。20 件を超える findings は 20 で打ち切り、JSON 側の総数は RAN 行の n が持つ。

---

### Phase 4: doc-sync から検知本体を外す

**対象**:
- modify: `skills/rika-chan/reference/doc-sync.md`（TODO membership 節）
- test: なし

**Interfaces**:
- Consumes: Phase 1 の unit（walk の置き場所）。
- Produces: doc-sync は著述と鮮度・体裁。membership の count 行を返さない。

doc-sync.md の TODO membership 段落を、次に置換する: currency still moves completed items the pass itself authored; the membership walk and the six-role stale/unneeded classes live in repo-shape six-role detection (`check_six_roles.py`). This pass must not write a membership smell onto the queue. It must not delete owner-authored smelled lines.

準拠判定は体裁と四役構造の機械的なもの（Deferred に trigger が無いか等）を残してよい。6役の 3種 count は返さない。

**Acceptance**: `doc-sync.md` に `TODO membership:` が無い。walk の手順文（freeze ritual を数える段）が無い。`check_six_roles.py` への pointer がある。

**Validation**:
```bash
set -e
python3 -c '
from pathlib import Path
t=Path("skills/rika-chan/reference/doc-sync.md").read_text()
assert "TODO membership:" not in t
assert "N smells" not in t
assert "freeze ritual" not in t.lower()
assert "check_six_roles.py" in t
assert "must not write a membership smell" in t
import subprocess as sp
allow={"skills/rika-chan","docs/decisions/units","harness/global/reference/doc-governance-detail.md","_dev/plan/rika-chan-6role-other-findings.md"}
for c in sp.check_output(["git","diff","--name-only"],text=True).splitlines():
    assert any(c==a or c.startswith(a.rstrip("/")+"/") for a in allow), c
print("MATCH")
'
```

**Escalation**: なし。

**うまくいかない時**: 四役構造の「Deferred に trigger が無い」を doc-sync に残すか 6役に寄せるか迷ったら 6役 TODO 規則違反へ寄せ、doc-sync からは外す（同等の経路は一つ）。

---

### Phase 5: 6役以外の report

**対象**:
- create: `_dev/plan/rika-chan-6role-other-findings.md`
- modify: なし
- test: なし

**Interfaces**:
- Consumes: この session の探索（TDF 済行、dotfiles cmux、入口ペア欠、P3、他）。実装しない。
- Produces: 原因ごとの日本語 report。コード変更なし。入力は下の固定 quote（session 探索の一次ソース）。存在しない入力を探さない。

固定 quote（Phase 5 がこの表だけを使う）:

| クラス | repo | quote |
|---|---|---|
| 入口ペア未設置 | harness-architecture | AGENTS.md missing（check_entry_pair.py） |
| P3 | agent-harness docs/TODO.md | P3: chatgpt-app: measure whether a second ChatGPT window |
| 他 repo の TODO | TDF 成果物/TODO.md | 変換物の色属性が失われている |
| 4役未満の変なTODO | pdftomd docs/TODO.md | Push to the desktop |
| skill 空 TODO | skills/leak-check/_dev/TODO.md | ## Deferred |

見出しは表のクラス名だけ（入口ペア未設置、P3、他 repo の TODO、4役未満の変なTODO、skill 空 TODO）。各クラスに repo と1行 quote。harness-architecture の 例: 行は入れない。

**Acceptance**: file が存在し、`skills/` をこの Phase が編集していない。

**Validation**:
```bash
set -e
python3 -c '
from pathlib import Path
p=Path("_dev/plan/rika-chan-6role-other-findings.md")
t=p.read_text()
assert p.stat().st_size>200
for h in ("入口ペア未設置","P3","他 repo の TODO","4役未満の変なTODO","skill 空 TODO"):
    assert h in t, h
for q in ("AGENTS.md missing","P3: chatgpt-app","変換物の色属性が失われている","Push to the desktop","## Deferred"):
    assert q in t, q
import subprocess as sp
allow={"skills/rika-chan","docs/decisions/units","harness/global/reference/doc-governance-detail.md","_dev/plan/rika-chan-6role-other-findings.md"}
for c in sp.check_output(["git","diff","--name-only"],text=True).splitlines():
    assert any(c==a or c.startswith(a.rstrip("/")+"/") for a in allow), c
print("MATCH")
'
```

**Escalation**: なし。

**うまくいかない時**: quote の一次ソースが消えていたら「当時の行番号、現在は無し」と書いてクラスは残す。推測で補完しない。

---

### Phase 6: 効果の検証

**対象**:
- modify: なし（確認対象 repo の 6役 file を編集しない）
- create: `/tmp/six-role-verify/` に 7 個の `<basename>.json`、7 個の `<basename>-done.txt`（RAN 行と `6役検知 例:` 行）、7 個の `<basename>-run.txt`（総合走行の利用者向け出力）
- test: 下記 command

**Interfaces**:
- Consumes: Phase 0 の target リスト、Phase 2 の checker、Phase 3 の DONE 形。
- Produces: 検証ログ。18 セルが集合全体で1つ以上、例: 行が harness-architecture の利用者向け出力に表れる。

確認対象は表の 7 path で固定（Phase 0 が余分を出しても使わない）。

手順:

1. `mkdir -p /tmp/six-role-verify` のあと、その dir の `*.json` を消す。
2. 7 path それぞれで `check_six_roles.py`（exit 0 必須）。JSON を `/tmp/six-role-verify/<basename>.json` に書く。
3. 同じ JSON から Phase 3 の DONE を各 `/tmp/six-role-verify/<basename>-done.txt` に書く。1行目は `6役検知: RAN ── ...`（6役すべて、未採用、ゼロも 0）。2行目以降は findings 最大20件の `6役検知 例: <role> <kind> <path>:<line> <quote>`。
4. 7 JSON を束ね、role×kind で findings≥1。knowledge/rulings が全集で unadopted の kind は免除。足りないセルは stderr に名前を出して exit 1。
5. 7 repo それぞれで `/rika-chan` 総合走行を試み、最終出力を `<basename>-run.txt` に残す。6役検知は step 0 直後なので、0.5 が blocked でも run.txt に 6役検知行が残る。6役検知が BLOCKED なら検証失敗。
6. harness-architecture の run.txt に `Until the other session's exsource lane is not live` と `TODO` と `規則違反` が同一ファイル内にある。
7. `TODO.md` に同じ文が残っている。

**Acceptance**: 上 1–7。例: が harness-architecture の run.txt に TODO 役の規則違反として表れる。

**Validation**:
```bash
set -e
mkdir -p /tmp/six-role-verify
rm -f /tmp/six-role-verify/*.json /tmp/six-role-verify/*-done.txt
python3 -c '
import json, subprocess, sys
from pathlib import Path
Q="Until the other session" + chr(39) + "s exsource lane is not live"
repos=[
"~/Projects/MSprimary",
"~/Projects/TDF",
"~/Projects/ivy",
"~/Projects/lab_akatsuki_pipeline",
"~/Projects/recall",
"~/harness/agent-harness",
"~/Projects/harness-architecture",
]
roles=["TODO","STATUS","decisions","archive","knowledge","rulings"]
kinds=["規則違反","陳腐化","不要"]
outd=Path("/tmp/six-role-verify")
cells={(r,k):0 for r in roles for k in kinds}
for repo in repos:
    p=subprocess.run([sys.executable,"skills/rika-chan/reference/check_six_roles.py",repo],capture_output=True,text=True)
    assert p.returncode==0, (repo,p.stderr)
    d=json.loads(p.stdout)
    (outd/ (Path(repo).name+".json")).write_text(p.stdout)
    parts=[]
    for r in roles:
        body=d["roles"][r]
        if body["status"]=="unadopted":
            parts.append(f"{r} 未採用")
            continue
        n={k:0 for k in kinds}
        for f in body["findings"]:
            n[f["kind"]]+=1
            cells[(r,f["kind"])]+=1
        parts.append(f"{r} 規則違反 {n['規則違反']} 陳腐化 {n['陳腐化']} 不要 {n['不要']}")
    ex=[]
    for r in roles:
        for f in d["roles"][r]["findings"]:
            ex.append(f"6役検知 例: {r} {f['kind']} {f['path']}:{f['line']} {f['quote']}")
            if len(ex)==20:
                break
        if len(ex)==20:
            break
    done="6役検知: RAN ── "+", ".join(parts)+"\n"+("\n".join(ex))+"\n"
    (outd/(Path(repo).name+"-done.txt")).write_text(done)
todo=Path("~/Projects/harness-architecture/TODO.md").read_text()
assert Q in todo
ha=json.loads((outd/"harness-architecture.json").read_text())
hits=[f for f in ha["roles"]["TODO"]["findings"] if Q in f["quote"] and f["kind"]=="規則違反"]
assert hits
missing=[f"{r} {k}" for (r,k),n in cells.items() if n==0]
# unadopted-only roles: if every repo unadopted that role, skip its kinds
for r in ("knowledge","rulings"):
    if all(json.loads((outd/(Path(x).name+".json")).read_text())["roles"][r]["status"]=="unadopted" for x in repos):
        missing=[m for m in missing if not m.startswith(r+" ")]
assert not missing, missing
print("CHECKER_MATCH")
'
```

総合走行を 7 repo で試したあと（`<basename>-run.txt` を executor が書く）:

```bash
set -e
python3 -c '
from pathlib import Path
Q="Until the other session" + chr(39) + "s exsource lane is not live"
roles=["TODO","STATUS","decisions","archive","knowledge","rulings"]
base=["MSprimary","TDF","ivy","lab_akatsuki_pipeline","recall","agent-harness","harness-architecture"]
for b in base:
    p=Path("/tmp/six-role-verify")/(b+"-run.txt")
    assert p.is_file() and p.stat().st_size>0, b
    t=p.read_text()
    assert "6役検知" in t, b
    for r in roles:
        assert r in t, (b,r)
ha=Path("/tmp/six-role-verify/harness-architecture-run.txt").read_text()
assert Q in ha
assert "未採用" in ha
assert any("TODO" in ln and "規則違反" in ln and Q in ln for ln in ha.splitlines()), "example not as TODO 規則違反"
print("MATCH")
'
```

総合走行: executor が main として `skills/rika-chan/SKILL.md` を読み、7 path それぞれを対象にする。6役検知は step 0 直後。0.5 が blocked でも run.txt に 6役行を残す。6役検知が BLOCKED なら検証失敗。

**Escalation**: harness-architecture の 例: 行が検証前に消えている。他 session が TODO をrewritten。

**うまくいかない時**: 18 セルが集合で埋まらない → 足りないセル名を出して止まる。fixture を対象 repo に足して埋めることは削減・改竄になるのでしない。規則が実在の違反を見逃しているなら Phase 1/2 に戻って規則を直す（対象 file は触らない）。

---

## Coverage (slot → phase)

- reposhape の 6役が検知する側 → Phase 1, 2
- rikachan は呼び出しと受け渡し → Phase 3
- 実装は6役のみ、他は report → Phase 5
- 残る5役も同等、規則新設、各役固有の3種 → Phase 1 表
- 対象外を検査しない → Phase 2 realpath
- 常に、1回1度、6役すべて、操作するリポジトリ全体 → Phase 3
- 未採用は成功、出力に出す → Phase 2 status, Phase 3 DONE
- 不能は失敗 → Phase 2 exit 1, Phase 3 BLOCKED
- 削減せず確認 → Phase 6、checker は write しない
- 4役揃い全部 + harness-architecture → Phase 0, 6
- 3種×6役は集合全体 → Phase 6 cells
- 例: harness-architecture TODO 行 → Phase 2 Validation, Phase 6 ha-done.txt
- 履歴照合 → Phase 1 陳腐化列, Phase 2 git log
