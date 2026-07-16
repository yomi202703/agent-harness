#!/usr/bin/env python3
# ファイル名検索の索引(ivy-serve.py の _walk_index / _search_index)の repro テスト。
# 実サーバ非依存 ── 使い捨て fixture ツリーで純関数を直接叩く(gate 内)。exit 0 = pass。
#   使い方: `python3 tests/search_repro.py`
#
# 由来 = T10「検索の被覆崩壊」(bugs/2026-07-17_search-coverage-collapse.md)。旧実装は DFS(stack.pop の
# 成り行き)+ per-entry の relpath/祖先照合で、予算(6s)が .codex/.tmp 級の junk 部分木に流れ、
# 人の repo(Projects 等)に届く前に打ち切られていた ── HOME で q="ivy-lean" が実在ファイルなのに
# ヒット0。truncated 索引が TTL でキャッシュされ全打鍵がそれを見ていた。
#
# ここで固定する3つ:
#   1. junk 大量 + 深い実ファイル → 実ファイルが索引に入る(junk に予算を食われない)。
#   2. 歩行順 = 普通名 dir を先に・ドット dir を後に(打ち切られても普通の場所は歩き終える)。
#      加えて _SEARCH_PRUNE の subtree(node_modules 等)は索引に入らない。
#   3. stale-while-revalidate: TTL 超過は前回索引を即返し、裏で1回だけ歩き直してキャッシュ更新。
import os, sys, time, shutil, tempfile, importlib.util

TPL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates")
spec = importlib.util.spec_from_file_location("ivyserve", os.path.join(TPL, "ivy-serve.py"))
m = importlib.util.module_from_spec(spec)
sys.path.insert(0, os.path.abspath(TPL))
spec.loader.exec_module(m)

fails = []
def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)

def touch(*parts):
    p = os.path.join(*parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write("x")
    return p

# 使い捨て fixture(tmpdir ── HOME 直下には作らない: residue の掟)
root = tempfile.mkdtemp(prefix="ivy-search-repro-")
try:
    # 深い実ファイル(普通名 dir の連なり)
    target = touch(root, "Projects", "repo", "a", "b", "c", "ivy_target_unique.md")
    # 浅い普通ファイル + 浅い普通/ドット dir 直下のマーカー(歩行順の観測用)
    touch(root, "normaldir", "marker_normal.txt")
    touch(root, ".dotdir", "marker_dot.txt")
    # prune 対象(索引に入ってはいけない)
    touch(root, "node_modules", "should_not_index.js")
    touch(root, ".codex", ".tmp", "junk_should_not_index.md")
    # junk を大量に(旧 DFS ならここに予算が流れて target に届かなかった)
    for i in range(4000):
        touch(root, ".cache", "blob", "d%d" % (i % 50), "j%d.tmp" % i)

    rules = []  # fixture に .ivyignore 無し
    names, truncated = m._walk_index(root, root, rules)
    paths = {p for p, _ in names}

    # 1. 深い実ファイルが索引に入る / prune が効く
    check(target in paths, "深い実ファイルが索引に入っていない(junk に予算を食われた?)")
    check(not truncated, "小さい fixture が truncated=True(完走できていない)")
    check(not any("/node_modules/" in p for p in paths), "node_modules が prune されていない")
    check(not any("/.codex/.tmp/" in p for p in paths), ".codex/.tmp が prune されていない")
    check(not any("/.cache/" in p for p in paths), ".cache が prune されていない")

    # 2. 歩行順: 普通名 dir の中身が全て、ドット dir の中身より先に並ぶ
    order = [p for p, _ in names]
    idx_normal = next((i for i, p in enumerate(order) if p.endswith("marker_normal.txt")), None)
    idx_dot = next((i for i, p in enumerate(order) if p.endswith("marker_dot.txt")), None)
    check(idx_normal is not None and idx_dot is not None, "マーカーが両方 index に無い")
    if idx_normal is not None and idx_dot is not None:
        check(idx_normal < idx_dot, "普通名 dir がドット dir より後に歩かれている(defer 崩れ)")
    # 普通名 subtree の全ファイルがどのドット subtree のファイルより前
    last_normal = max((i for i, p in enumerate(order) if "/.dotdir/" not in p and "/.codex/" not in p
                       and "/.cache/" not in p), default=-1)
    first_dot = min((i for i, p in enumerate(order) if "/.dotdir/" in p), default=len(order))
    check(first_dot > last_normal, "ドット subtree のファイルが普通名 subtree より前に混ざった")

    # 3. 予算切れでも「浅い普通の場所」は歩き終える。多数の浅い普通名 dir を撒き、budget を極小にして
    #    「truncated するが、浅い(root 直下)ファイルは索引に入っている」ことを観測する。deadline は
    #    走査コストを抑えるため 64 dir-pop ごとにしか見ないので、閾値を跨ぐだけの dir 数が要る。
    shallow_marker = touch(root, "shallow_root_marker.txt")
    for i in range(200):
        touch(root, "s%03d" % i, "f.txt")
    saved_budget = m._SEARCH_BUDGET
    try:
        m._SEARCH_BUDGET = 0.0   # 走査開始直後に打ち切り(deadline は過去)
        n2, trunc2 = m._walk_index(root, root, rules)
        p2 = {p for p, _ in n2}
        check(trunc2, "多数 dir + budget=0 で truncated にならない(打ち切り機構が効いていない)")
        check(shallow_marker in p2, "打ち切られても root 直下の浅いファイルが索引に無い(浅さ優先が崩れた)")
    finally:
        m._SEARCH_BUDGET = saved_budget

    # 4. stale-while-revalidate: TTL 超過で前回索引を即返し、裏で歩き直す
    m._search_cache.clear()
    m._search_inflight.clear()
    swr_root = os.path.join(root, "Projects", "repo")     # 小さめの部分木で速く
    n_before, _ = m._search_index(swr_root, swr_root)      # 初回 = 同期走査 + キャッシュ
    count_before = len(n_before)
    check(count_before >= 1, "初回索引が空")
    # 新ファイルを足しても、TTL 内は古い索引(fresh)を返す
    touch(swr_root, "added_after_index.md")
    n_fresh, _ = m._search_index(swr_root, swr_root)
    check(len(n_fresh) == count_before, "TTL 内なのに再走査した(fresh を返していない)")
    # TTL を跨がせる ── stale 呼び出しは即「古い索引」を返し、裏で revalidate を起動する
    saved_ttl = m._SEARCH_TTL
    try:
        m._SEARCH_TTL = 0.0
        n_stale, _ = m._search_index(swr_root, swr_root)   # stale を即返す(新ファイルはまだ無い)
        check(len(n_stale) == count_before, "stale 呼び出しが即答で古い索引を返していない")
        # 裏の revalidate が完走するのを待つ(常駐 poll ではなく1回きり)
        deadline = time.time() + 5
        while m._search_inflight and time.time() < deadline:
            time.sleep(0.02)
        check(not m._search_inflight, "revalidate が終わらない(inflight が残った)")
        n_after, _ = m._search_index(swr_root, swr_root)   # 更新後 = 新ファイルを含む
        check(len(n_after) == count_before + 1, "revalidate 後も新ファイルが索引に入っていない")
    finally:
        m._SEARCH_TTL = saved_ttl
finally:
    shutil.rmtree(root, ignore_errors=True)

if fails:
    print("search_repro: FAILED (%d)" % len(fails))
    sys.exit(1)
print("search_repro: OK — 深い実ファイル索引 / prune / 歩行順(普通→ドット)/ budget 打ち切り / stale-while-revalidate")
sys.exit(0)
