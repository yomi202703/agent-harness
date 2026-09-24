# _dev/plan/doc-ops-skill.md が呼ぶ検査。計画本文から一字も変えずに写した。
# 走らせ方: cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/precondition.py
# 緑は exit 0 と stdout に `PRECONDITION-CLEAN` の1語。赤は exit 1 で、stderr が落ちた検査を名指す。

import subprocess, sys
# `--porcelain -z` はこの計画が3箇所(ここ・`CLEAN`・Phase 5 の最終掃き出し)で使う唯一の
# 読み方で、空白を含む path でも壊れないことがその理由。使えない git なら迂回路を作らず
# **ここで止める** ── 3箇所に別々の行読み parser を配ると、rename record の形が `-z` と
# 行 mode で違う(`R  new\0old` と `R  old -> new`)ので、読み方が2つに割れる。
probe = subprocess.run(["git", "status", "--porcelain", "-z"], capture_output=True)
if probe.returncode != 0:
    print("`git status --porcelain -z` failed here, and this plan reads the working tree that "
          "way in three places. Stop and take it to the owner: no phase carries a second "
          f"parser. git said: {probe.stderr.decode(errors='replace').strip()[:200]}",
          file=sys.stderr)
    sys.exit(1)
# 許すのはこの計画 file と、計画が呼ぶ検査 script の directory だけ。両者は同じ Phase 0 の
# commit に入るので、ここでは同じ扱いにする。基線 file も TODO もまだ書いていないので
# ここには出ない。directory は prefix で見る ── 中の file 名を数え上げると、検査を1本
# 足したときにこの行と Phase 5 の PHASE_TARGETS の2箇所を直すことになり、片方を忘れる。
allowed = {"_dev/plan/doc-ops-skill.md"}
CHECKS = "_dev/plan/doc-ops-checks/"
raw = probe.stdout.split(b"\0")
dirty, i = [], 0
while i < len(raw):
    rec = raw[i].decode(); i += 1
    if not rec: continue
    xy, path = rec[:2], rec[3:]
    if "R" in xy or "C" in xy:
        if i < len(raw) and raw[i]:
            src = raw[i].decode(); i += 1
            if src not in allowed and not src.startswith(CHECKS): dirty.append(src)
    if path not in allowed and not path.startswith(CHECKS): dirty.append(path)
if dirty:
    print("the working tree carries uncommitted paths outside this plan file and its checks:",
          file=sys.stderr)
    for d in sorted(set(dirty)): print("  " + d, file=sys.stderr)
    sys.exit(1)
print("PRECONDITION-CLEAN")
