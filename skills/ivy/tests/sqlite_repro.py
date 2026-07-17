#!/usr/bin/env python3
# /api/sqlite の unit 実射 ── 実サーバを立てず、ivy-serve.py を import して Handler の sqlite
# メソッドを直に叩く(server start は __main__ ガード内なので import は安全)。gate 常連。
#
# 使い捨て fixture DB を作って:
#   - 複数テーブル + ビュー・1000行級・BLOB・日本語 が無傷で表 JSON に出る
#   - 壊れた DB / 空ファイル / HOME 外 は「開けない理由」を返す(黙って空にしない・落ちない)
#   - WAL モード DB も読める(immutable → mode=ro fallback の経路)
#   - 巨大表(10万超)は COUNT が cap され rowsCapped/totalCapped が立つ(全走査で固まらない)
# を確認する。fixture 根は under_home を通す必要があるので HOME の部分 dir(~/.cache 配下)へ置き、
# finally で必ず消す(HOME 直下 mkdtemp は禁 ── bugs/2026-07-15_test-residue-in-home.md)。
import importlib.util, os, sqlite3, tempfile, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVE = os.path.join(HERE, "..", "templates", "ivy-serve.py")


def load_mod():
    spec = importlib.util.spec_from_file_location("ivy_serve_test", SERVE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)   # __main__ ガードにより server は起動しない
    return m


def make_handler(mod):
    h = mod.Handler.__new__(mod.Handler)   # socket 無しで生成(BaseHTTPRequestHandler.__init__ を通さない)

    def _json(code, obj):
        return (code, obj)
    h._json = _json
    return h


def call(h, path, table=None, offset=None):
    qs = {"path": [path]}
    if table is not None:
        qs["table"] = [table]
    if offset is not None:
        qs["offset"] = [str(offset)]
    return h._api_sqlite(qs)


def build_fixture(root):
    db = os.path.join(root, "fixture.sqlite")
    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, note TEXT, score REAL, avatar BLOB)")
    rows = []
    for i in range(1, 1201):
        blob = ("画像データ%d" % i).encode("utf-8") if i % 3 == 0 else None
        rows.append((i, "田中さん%d号" % i, "日本語のメモ ── 全角記号「」も。行 %d" % i, i * 1.5, blob))
    cur.executemany("INSERT INTO people VALUES (?,?,?,?,?)", rows)
    cur.execute("CREATE TABLE tags (id INTEGER, label TEXT)")
    cur.executemany("INSERT INTO tags VALUES (?,?)", [(i, "タグ%d" % i) for i in range(1, 6)])
    cur.execute("CREATE VIEW v_people AS SELECT id, name FROM people")
    # 巨大表 ── COUNT の cap を実射する(10万超)
    cur.execute("CREATE TABLE big (n INTEGER)")
    cur.executemany("INSERT INTO big VALUES (?)", ((i,) for i in range(100001)))
    conn.commit()
    conn.close()
    return db


def build_wal(root):
    db = os.path.join(root, "wal.db")
    conn = sqlite3.connect(db)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE t (a TEXT)")
    conn.executemany("INSERT INTO t VALUES (?)", [("値%d" % i,) for i in range(50)])
    conn.commit()
    conn.close()
    return db


def build_broken(root):
    p = os.path.join(root, "broken.db")
    with open(p, "wb") as f:
        f.write(b"this is not a sqlite database at all \x00\x01\x02" * 20)
    return p


def build_empty(root):
    p = os.path.join(root, "empty.sqlite")
    open(p, "wb").close()
    return p


FAILS = []


def check(cond, msg):
    if cond:
        print("  ok  " + msg)
    else:
        FAILS.append(msg)
        print("  FAIL " + msg)


def main():
    mod = load_mod()
    h = make_handler(mod)
    root = tempfile.mkdtemp(prefix="ivy-sqlite-test-", dir=os.path.join(mod.HOME, ".cache"))
    try:
        db = build_fixture(root)

        # 1) テーブル/ビュー一覧
        code, j = call(h, db)
        check(code == 200 and j.get("ok") and j.get("readonly") is True, "一覧: ok/readonly")
        names = {t["name"]: t for t in j.get("tables", [])}
        check({"people", "tags", "v_people", "big"} <= set(names), "一覧: 全 table/view が出る " + str(sorted(names)))
        check(names.get("people", {}).get("rows") == 1200 and not names["people"]["rowsCapped"], "一覧: people=1200行")
        check(names.get("big", {}).get("rows") == 100000 and names["big"]["rowsCapped"], "一覧: big は 10万で cap")
        check(names.get("v_people", {}).get("type") == "view", "一覧: v_people は view 種別")

        # 2) 頁めくり + BLOB + 日本語
        code, j = call(h, db, table="people", offset=0)
        check(code == 200 and j.get("ok"), "people 頁1: ok")
        check(len(j.get("rows", [])) == 500 and j.get("hasMore") is True, "people 頁1: 500行/hasMore")
        check(j.get("columns") == ["id", "name", "note", "score", "avatar"], "people: columns")
        check(j.get("total") == 1200 and not j.get("totalCapped"), "people: total=1200")
        # 日本語無傷(3行目 = id 3・name)
        r3 = j["rows"][2]
        check(r3[1] == "田中さん3号" and "全角記号「」" in r3[2], "people: 日本語無傷 " + repr(r3[1]))
        # BLOB は {__blob__:n}(id 3 は i%3==0 で BLOB あり)
        check(isinstance(r3[4], dict) and r3[4].get("__blob__") == len("画像データ3".encode("utf-8")), "people: BLOB=バイト数 " + repr(r3[4]))
        # NULL(id 1 は BLOB 無し)
        check(j["rows"][0][4] is None, "people: NULL セルは null")

        # offset ページ送り
        code, j2 = call(h, db, table="people", offset=1000)
        check(len(j2.get("rows", [])) == 200 and j2.get("hasMore") is False, "people 頁3(offset1000): 200行/末尾")
        check(j2["rows"][0][0] == 1001, "people 頁3: 先頭 id=1001")

        # 巨大表 ── 頁は LIMIT で軽い・total は cap
        code, jb = call(h, db, table="big", offset=0)
        check(len(jb.get("rows", [])) == 500 and jb.get("hasMore"), "big: 頁は 500行(全走査しない)")
        check(jb.get("total") == 100000 and jb.get("totalCapped"), "big: total は cap")

        # 3) 開けない系 ── 理由を返す・落ちない・空にしない
        code, jbk = call(h, build_broken(root))
        check(code == 200 and jbk.get("ok") is False and jbk.get("error"), "壊れDB: ok:false+理由 " + repr(jbk.get("error"))[:60])
        code, jem = call(h, build_empty(root))
        # 空ファイルは sqlite 的には空 DB として開ける(テーブル無し)か、環境により開けない ── どちらでも落ちない
        check(code == 200 and ("tables" in jem or jem.get("ok") is False), "空ファイル: 落ちずに応答")

        # 存在しない table
        code, jnt = call(h, db, table="no_such_table")
        check(code == 200 and jnt.get("ok") is False, "存在しない table: ok:false")

        # HOME 外 / 実在しない
        code, joob = call(h, "/etc/hosts")
        check(code == 404, "HOME 外: 404")
        code, jne = call(h, os.path.join(root, "nope.sqlite"))
        check(code == 404, "実在しない: 404")

        # 4) WAL モード DB も読める(immutable → ro fallback)
        wal = build_wal(root)
        code, jw = call(h, wal)
        check(code == 200 and jw.get("ok"), "WAL: 一覧 ok(mode=%s)" % jw.get("mode"))
        code, jwr = call(h, wal, table="t", offset=0)
        check(code == 200 and jwr.get("ok") and len(jwr.get("rows", [])) == 50, "WAL: 50行読める")
        # immutable で開いても人の dir に -wal/-shm を作らない(副作用ゼロ)
        side = [f for f in os.listdir(root) if f.startswith("wal.db-")]
        check(side == [], "WAL: -wal/-shm を作らない " + str(side))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("")
    if FAILS:
        print("SQLITE REPRO: %d FAIL" % len(FAILS))
        sys.exit(1)
    print("SQLITE REPRO: all green")


if __name__ == "__main__":
    main()
