# _dev/plan/doc-ops-skill.md が呼ぶ検査たちの、顔ぶれそのもの。
# 走らせ方: 単体では走らない ── 同じ directory の検査が `import checkset` する
# (`python3 _dev/plan/doc-ops-checks/<x>.py` で走らせる限り sys.path[0] がこの dir)。
# 検査を1本足すとき・減らすときに直すのは、この file の CHECKS だけ。

CHECKS_DIR = "_dev/plan/doc-ops-checks/"

# 計画 Phase 0 の Targets が名指す顔ぶれ。ここを prefix(`startswith`)で許していた
# 間は、検査を1本**消した**走行と1本**足した**走行がどちらも素通りした ── 凍結が
# 始まるのは Phase 0 の commit からなので、その前に判定そのものを差し替える窓が
# 開いていた(seats round 55: coldread・attacker が同じ穴を別の経路で指した)。
# 数え上げは prefix より手間が多い代わりに、その窓を閉じる。
CHECKS = tuple(CHECKS_DIR + n for n in (
    "checkset.py",
    "precondition.py",
    "baseline.sh",
    "phase0.py",
    "phase1.py",
    "phase2.py",
    "phase3.py",
    "phase4.py",
    "phase5.py",
    "phase5_commits.py",
))


def allows(path):
    """この計画の検査 script か。prefix ではなく顔ぶれで見る。"""
    return path in CHECKS


def set_errors(root):
    """検査 directory の中身が CHECKS ちょうどでなければ、その差を並べて返す。

    `root` は repo の toplevel。commit されているかどうかは見ない ── 見るのは
    「判定を下す file の顔ぶれ」で、それが揃っていない状態で先へ進めば、凍結は
    揃っていない顔ぶれのほうを正本にしてしまう。
    """
    import pathlib
    d = pathlib.Path(root) / CHECKS_DIR
    if not d.is_dir():
        return [f"{CHECKS_DIR} does not exist"]
    have = {CHECKS_DIR + p.name for p in d.iterdir() if p.is_file()}
    want = set(CHECKS)
    out = []
    for p in sorted(want - have):
        out.append(f"missing check: {p}")
    for p in sorted(have - want):
        out.append(f"unnamed file under the checks dir: {p} "
                   "(add it to checkset.CHECKS and to the plan's Phase 0 Targets, or delete it)")
    return out
