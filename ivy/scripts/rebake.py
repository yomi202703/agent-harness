#!/usr/bin/env python3
# ivy rebake — 逐語ブロック・鮮度ハッシュ・日付・刺し層の機械焼き直し(決定論部分のみ)。
# 図や散文の中身は直さない ── それは LLM の仕事。持っている部品だけ焼き直す:
#   1. .pr[data-src] の <pre> を、repo ルート相対のソースファイルの今の中身(HTML エスケープ)で差し替え
#   2. .stamp の data-hash-src(repo ルート相対・空白区切り・連結順)のファイルを連結した
#      sha256 先頭12桁を新ハッシュとし、旧ハッシュ(.rev の中身)の全出現を置換
#   3. 「YYYY-MM-DD 時点」を今日に
#   4. <!-- ivy:strike-layer gen=N --> マーカーがあれば、中身を strike-layer.js の今の版で焼き直す
# logic 図は 1〜4 全部を持つ。grill(decision)/logic-tokens は 1〜3 を持たないので、
# 該当マーカーが無い step は黙って飛ばし、刺し層(4)だけ焼き直す ── これで全 genre に通る。
# 使い方: python3 ~/.claude/skills/ivy/scripts/rebake.py <view.html>
#   repo ルート = view を含む .ivy(旧 .lavish)の親(serve.py と同じ規約)
import datetime
import hashlib
import html
import os
import re
import sys


def main():
    view = os.path.realpath(sys.argv[1])
    root = os.path.dirname(os.path.dirname(view))  # .lavish の親
    t = open(view, encoding="utf-8").read()

    # 0. strikes 保証 — data-strikes の空ファイルが無いと /file 404 で poll が立たない(serve.py は新規作成しない)
    strikes = ""
    ms = re.search(r'<main data-strikes="(?P<s>[^"]+)"', t)
    if ms:
        if ms.group("s").startswith("("):
            sys.exit("main の data-strikes が未差し替え ── repo ルート相対の .strikes.md を刻んでから")
        sp = os.path.join(root, ms.group("s"))
        if not os.path.isfile(sp):
            open(sp, "w", encoding="utf-8").close()
            strikes = " / 空 strikes を作成 " + ms.group("s")
        else:
            strikes = " / strikes 実在 " + ms.group("s")

    # 1. 逐語ブロック差し替え
    def repl_pr(m):
        path = os.path.join(root, m.group("src"))
        body = html.escape(open(path, encoding="utf-8").read(), quote=False)
        return m.group("head") + body + "</pre>"

    t, n = re.subn(
        r'(?P<head><div class="pr" data-src="(?P<src>[^"()]+)">.*?<pre>).*?</pre>',
        repl_pr, t, flags=re.S)

    # 2. 鮮度ハッシュ(stamp を持つ view だけ。grill/logic-tokens は持たないので飛ばす)
    old = new = None
    m = re.search(r'<div class="stamp" data-hash-src="(?P<srcs>[^"()]+)">', t)
    if m:
        blob = b"".join(open(os.path.join(root, s), "rb").read() for s in m.group("srcs").split())
        new = hashlib.sha256(blob).hexdigest()[:12]
        old_m = re.search(r'<span class="rev">([0-9a-f]{12})</span>', t)
        if old_m:
            old = old_m.group(1)
            t = t.replace(old, new)

    # 3. 日付
    today = datetime.date.today().isoformat()
    t = re.sub(r"\d{4}-\d{2}-\d{2} 時点", today + " 時点", t)

    # 4. 刺し層の同期 — canonical (strike-layer.js) が読めて、view にマーカーがある時だけ焼き直す
    canon_path = os.path.expanduser("~/.claude/skills/ivy/templates/strike-layer.js")
    if os.path.isfile(canon_path):
        canon = open(canon_path, encoding="utf-8").read()
        gen_m = re.search(r"gen=(\d+)", canon)
        if gen_m and re.search(r"<!-- ivy:strike-layer[^>]*-->.*?<!-- /ivy:strike-layer -->", t, re.S):
            marker = (f'<!-- ivy:strike-layer gen={gen_m.group(1)} -->\n'
                      f'<script>\n{canon}</script>\n<!-- /ivy:strike-layer -->')
            t = re.sub(r"<!-- ivy:strike-layer[^>]*-->.*?<!-- /ivy:strike-layer -->",
                       lambda _: marker, t, flags=re.S)

    # 5. gate-bridge の同期 — worker の decision gate を木に live 表示する注入層(2026-07-09)。
    #    canonical (gate-bridge.js) が読めて、view にマーカーがある時だけ焼き直す(strike-layer と同型)。
    gb_path = os.path.expanduser("~/.claude/skills/ivy/templates/gate-bridge.js")
    if os.path.isfile(gb_path) and re.search(r"<!-- ivy:gate-bridge -->.*?<!-- /ivy:gate-bridge -->", t, re.S):
        gb = open(gb_path, encoding="utf-8").read()
        gb_marker = f'<!-- ivy:gate-bridge -->\n<script>\n{gb}</script>\n<!-- /ivy:gate-bridge -->'
        t = re.sub(r"<!-- ivy:gate-bridge -->.*?<!-- /ivy:gate-bridge -->",
                   lambda _: gb_marker, t, flags=re.S)

    # 6. view-style の同期 — 読む面の canonical 様式(view-style.css)を注入する基礎層(2026-07-09)。
    #    canonical が読めて、view にマーカーがある時だけ焼き直す(strike-layer / gate-bridge と同型)。
    vs_path = os.path.expanduser("~/.claude/skills/ivy/templates/view-style.css")
    if os.path.isfile(vs_path) and re.search(r"<!-- ivy:view-style -->.*?<!-- /ivy:view-style -->", t, re.S):
        vs = open(vs_path, encoding="utf-8").read()
        vs_marker = f'<!-- ivy:view-style -->\n<style>\n{vs}</style>\n<!-- /ivy:view-style -->'
        t = re.sub(r"<!-- ivy:view-style -->.*?<!-- /ivy:view-style -->",
                   lambda _: vs_marker, t, flags=re.S)

    open(view, "w", encoding="utf-8").write(t)
    ver = f" / 版 {old}→{new}" if new else ""
    print(f"rebake: 逐語 {n} ブロック{ver} / 刺し層 gen 同期 / {os.path.relpath(view, root)}{strikes}")


if __name__ == "__main__":
    main()
