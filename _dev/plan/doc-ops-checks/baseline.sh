#!/usr/bin/env bash
# _dev/plan/doc-ops-skill.md の Phase 0 手順3。計画本文から一字も変えずに写した。
# 走らせ方: bash _dev/plan/doc-ops-checks/baseline.sh
# 基線2 file を書き、両 self-test と scripts/check.py を走らせる。
# `set -e` は意図的に置いていない ── 本文に貼られていたときと同じ振る舞いにする。

cd ~/harness/agent-harness
B=_dev/plan/doc-ops-skill.baseline.txt
: > "$B"
for f in skills/rika-chan/reference/check_six_roles.py \
         skills/rika-chan/reference/list_six_role_targets.py \
         skills/rika-chan/reference/doc-sync.md \
         harness/global/reference/doc-governance-detail.md; do
  echo "sha256 $f $(python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$f")" >> "$B"
done
echo "bytes harness/global/CLAUDE.md $(wc -c < harness/global/CLAUDE.md | tr -d ' ')" >> "$B"
python3 - >> "$B" <<'PY'
import hashlib, pathlib, subprocess

def h(b): return hashlib.sha256(b).hexdigest()

# Language policy 節: 見出し行から次の "## " 見出しの直前まで。
g = pathlib.Path("harness/global/CLAUDE.md").read_text(encoding="utf-8").splitlines(keepends=True)
start = next(i for i, l in enumerate(g) if l.startswith("## Language policy"))
end = next(i for i in range(start + 1, len(g)) if g[i].startswith("## "))
print("langpolicy", h("".join(g[start:end]).encode()))
# 見出し `## Language policy` より上(title 行と空行)。Phase 3 は file 全体を
# 「この頭 + Language policy 節 + Documentation governance 見出し + 引き金1行」と
# 組み立て直して照合するので、頭の側も基線に要る。
print("globalhead", h("".join(g[:start]).encode()))

# repo-shape.md の 1..88 行に Phase 2 が入れる唯一の編集を当てた姿。
rs = pathlib.Path("skills/rika-chan/reference/repo-shape.md").read_text(encoding="utf-8").splitlines(keepends=True)[:88]
body = "".join(rs)
for a, b in (
    ("The four-role governance docs, README orientation, and secret discipline",
     "The README orientation and secret discipline"),
    ("- repo-docs: owns four-role governance, README/orientation content, and secret discipline.",
     "- repo-docs: owns README/orientation content and secret discipline."),
):
    assert body.count(a) == 1, a
    body = body.replace(a, b)
assert "four-role" not in body
print("reposhapebody", h(body.encode()))

# TODO の対象行。Phase 5 はこの行が消えたことを見る。
print("todoline", h(b"- P1: Move the six governance roles out of rika-chan and global CLAUDE.md into a doc-ops skill."))

# git が追跡する file だけを path 込みで digest する。Phase 0 と Phase 5 で同一。
def tree(d):
    # --cached --others --exclude-standard: 追跡済み + まだ commit されていない実 file。
    # .gitignore が弾く残骸(`__pycache__/`、`.pytest_cache/`)だけが外れる。
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard", "--", d],
                         capture_output=True, check=True).stdout
    names = sorted({n.decode() for n in out.split(b"\0") if n})
    acc = hashlib.sha256()
    for n in names:
        acc.update(n.encode()); acc.update(b"\0")
        acc.update(pathlib.Path(n).read_bytes()); acc.update(b"\0")
    return acc.hexdigest()

print("grokops", tree("skills/grok-ops"))
print("herdrops", tree("skills/herdr-ops"))
PY
echo "units $(ls docs/decisions/units/*.md | wc -l | tr -d ' ')" >> "$B"
echo "relations $(ls docs/decisions/relations/r-*.md | wc -l | tr -d ' ')" >> "$B"

R=_dev/plan/doc-ops-skill.baseline.records.txt
{ ls docs/decisions/units | sed 's|^|units/|'
  ls docs/decisions/relations | sed 's|^|relations/|'
  python3 -c 'import tomllib,pathlib
for k in tomllib.loads(pathlib.Path("registry.toml").read_text())["skills"]: print("skills/" + k)'
} | LC_ALL=C sort > "$R"

python3 skills/rika-chan/reference/check_six_roles.py --self-test
python3 skills/rika-chan/reference/list_six_role_targets.py --self-test
python3 scripts/check.py
