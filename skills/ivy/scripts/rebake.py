#!/usr/bin/env python3
# ivy rebake — 逐語ブロック・鮮度ハッシュ・日付・刺し層の機械焼き直し(決定論部分のみ)。
# 図や散文の中身は直さない ── それは LLM の仕事。持っている部品だけ焼き直す:
#   1. .pr[data-src] の <pre> を、repo ルート相対のソースファイルの今の中身(HTML エスケープ)で差し替え
#   2. .stamp の data-hash-src(repo ルート相対・空白区切り・連結順)のファイルを連結した
#      sha256 先頭12桁を新ハッシュとし、旧ハッシュ(.rev の中身)の全出現を置換
#   3. 「YYYY-MM-DD 時点」を今日に ── ただし 步1/步2 が実際にデータを読み直した時だけ。
#      逐語0ブロック かつ data-hash-src 無しの view は1バイトも読んでいないので日付に触らない
#      (触ると裏付けの無い鮮度を主張する)。据え置いた事実は stdout に出す。
#   4. <!-- ivy:strike-layer gen=N --> マーカーがあれば、中身を strike-layer.js の今の版で焼き直す
#   5. <!-- ivy:view-style --> マーカーがあれば、中身を view-style.css の今の版で焼き直す
#   6. 様式 lint(検証層・reference/design.md の4層ハーネス)── <main data-style=…> を宣言した
#      view のみ: page CSS(canonical は除外)を templates/view-rules.json の禁則 registry に
#      照合する。detector は id/severity/alternative 付き ── error は exit 1(焼き自体は済ませた
#      上で報せる)、warn は注意を出して通す。旧様式 view は黙って通る。registry 欠損でも止めない。
# logic 図は 1〜5 全部を持つ。grill(decision)/logic-tokens は 1〜3 を持たないので、
# 該当マーカーが無い step は黙って飛ばし、刺し層(4)だけ焼き直す ── これで全 genre に通る。
# 使い方: python3 ~/.claude/skills/ivy/scripts/rebake.py <view.html>
#   repo ルート = view を含む .ivy(旧 .lavish)の親(serve.py と同じ規約)
import datetime
import hashlib
import html
import json
import os
import re
import sys


# ── 検証層の detector 群(reference/design.md 4層ハーネス)。禁則の機械可読 registry =
#    templates/view-rules.json。各 detector は page CSS 文字列 + rule params を受け、
#    (hard[], warn[]) への寄与を id 付きメッセージで返す。canonical(view-style/strike-layer
#    マーカー内)は真実ゆえ呼び出し側で除外済み ── ページ側 <style> だけを見る。
def _det_font_size_min(css, p, msg):
    hard, warn = [], []
    hf, wf = p.get("hardFloorPx", 12), p.get("warnFloorPx", 12.5)
    for m in re.finditer(r"font-size:\s*([\d.]+)px", css):
        px = float(m.group(1))
        if px < hf:
            hard.append(f"{msg}: font-size {px}px")
        elif px < wf:
            warn.append(f"{msg}: font-size {px}px")
    return hard, warn


def _det_token_root_redef(css, p, msg):
    names = p.get("tokens", [])
    alt = "|".join(re.escape(n) for n in names)
    for m in re.finditer(r":root\s*{([^}]*)}", css):
        toks = re.findall(r"--(" + alt + r")\s*:", m.group(1)) if alt else []
        if toks:
            return [f"{msg}: --" + ",--".join(sorted(set(toks)))], []
    return [], []


def _det_literal_color(css, p, msg):
    # color リテラル: #hex / rgb( / rgba( / hsl( / hsla(。var()・transparent・inherit・
    # currentColor・none は正当。対象は色を担うプロパティだけ(box-shadow 等は除外)。
    props = "|".join(re.escape(x) for x in p.get("properties", []))
    if not props:
        return [], []
    warn = []
    for m in re.finditer(r"\b(" + props + r")\s*:\s*([^;{}]+)", css):
        val = m.group(2)
        if re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(", val):
            warn.append(f"{msg}: {m.group(1)}: {val.strip()}")
    return warn, []  # severity=warn は呼び出し側が仕分ける(ここは検出のみ)


_DETECTORS = {
    "css-font-size-min": _det_font_size_min,
    "css-token-root-redef": _det_token_root_redef,
    "css-literal-color": _det_literal_color,
}


def _load_rules():
    path = os.path.expanduser("~/.claude/skills/ivy/templates/view-rules.json")
    try:
        return json.load(open(path, encoding="utf-8")).get("rules", [])
    except (OSError, ValueError):
        return []  # registry 欠損/壊れでも rebake 自体は止めない(単体完結の耐性)


def _style_lint(css):
    hard, warn = [], []
    for rule in _load_rules():
        det = _DETECTORS.get(rule.get("detector"))
        if not det:
            continue
        tag = f"[{rule.get('id', '?')}] {rule.get('alternative', '')}".strip()
        h, w = det(css, rule.get("params", {}), tag)
        # severity で仕分け: error の検出は hard、warn は常に warn へ。
        # detector が返す hard/warn は「検出の強さ」ではなく font-size のような二段閾値専用。
        if rule.get("severity") == "error":
            hard += h
            warn += w
        else:
            warn += h + w
    return hard, warn


def main():
    view = os.path.realpath(sys.argv[1])
    root = os.path.dirname(os.path.dirname(view))  # .lavish の親
    t = open(view, encoding="utf-8").read()

    # 0. strikes 保証 — data-strikes の空ファイルが無いと /file 404 で poll が立たない(serve.py は新規作成しない)
    strikes = ""
    # <main> の属性順に依存しない(data-style 等が先に付く view で不発だった・2026-07-10)
    ms = re.search(r'<main[^>]*\bdata-strikes="(?P<s>[^"]+)"', t)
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

    # 2. 鮮度ハッシュ(data-hash-src を持つ view だけ。grill/logic-tokens は持たないので飛ばす)
    #    置き場は <main> でも .stamp でもよい ── 最初の data-hash-src を採る(旧 regex は div.stamp 限定で
    #    main 置きの既存 view では一度も発火していなかった・2026-07-10)。
    old = new = None
    m = re.search(r'data-hash-src="(?P<srcs>[^"()]+)"', t)
    if m:
        blob = b"".join(open(os.path.join(root, s), "rb").read() for s in m.group("srcs").split())
        new = hashlib.sha256(blob).hexdigest()[:12]
        old_m = re.search(r'<span class="rev">([0-9a-f]{12})</span>', t)
        if old_m:
            old = old_m.group(1)
            t = t.replace(old, new)

    # 3. 日付 — 実際にデータを読み直した時だけ進める。データを読む step は 1(逐語 n ブロック)と
    #    2(data-hash-src の連結読み)だけ ── 両方とも空振りなら1バイトも読み直していないので、
    #    日付は「その view が最後に本当にデータを見た日」のまま残すのが真実(繰り上げると view が
    #    裏付けのない鮮度を owner に主張する・bugs/2026-07-16_rebake-date-advances-without-reread.md)。
    reread = n > 0 or new is not None
    dated = None
    if reread:
        today = datetime.date.today().isoformat()
        t, dated = re.subn(r"\d{4}-\d{2}-\d{2} 時点", today + " 時点", t)

    # 4. 刺し層の同期 — canonical (strike-layer.js) が読めて、view にマーカーがある時だけ焼き直す
    canon_path = os.path.expanduser("~/.claude/skills/ivy/templates/strike-layer.js")
    if os.path.isfile(canon_path):
        canon = open(canon_path, encoding="utf-8").read()
        gen_m = re.search(r"gen=(\d+)", canon)
        sl_re = r"<!-- ivy:strike-layer[^>]*-->.*?^<!-- /ivy:strike-layer -->"  # 閉じは行頭のみ(step5 と同じ防御)
        if gen_m and re.search(sl_re, t, re.S | re.M):
            marker = (f'<!-- ivy:strike-layer gen={gen_m.group(1)} -->\n'
                      f'<script>\n{canon}</script>\n<!-- /ivy:strike-layer -->')
            t = re.sub(sl_re, lambda _: marker, t, flags=re.S | re.M)

    # 5. view-style の同期 — 読む面の canonical 様式(view-style.css)を注入する基礎層(2026-07-09)。
    #    canonical が読めて、view にマーカーがある時だけ焼き直す(strike-layer と同型)。
    #    閉じは行頭のものだけに掛ける(^ anchor)── 中身(CSS/JS のコメント)に閉じマーカーの
    #    文字列が現れても早期終了して尾部を marker 外に取り残さない(bugs/2026-07-10 rebake 二重焼き破壊)。
    vs_path = os.path.expanduser("~/.claude/skills/ivy/templates/view-style.css")
    vs_re = r"<!-- ivy:view-style -->.*?^<!-- /ivy:view-style -->"
    if os.path.isfile(vs_path) and re.search(vs_re, t, re.S | re.M):
        vs = open(vs_path, encoding="utf-8").read()
        vs_marker = f'<!-- ivy:view-style -->\n<style>\n{vs}</style>\n<!-- /ivy:view-style -->'
        t = re.sub(vs_re, lambda _: vs_marker, t, flags=re.S | re.M)

    open(view, "w", encoding="utf-8").write(t)
    ver = f" / 版 {old}→{new}" if new else ""
    # 日付は黙って飛ばさない(no silent caps)── 据え置きを報せないと「古い日付が残っている」と誤読される
    if not reread:
        day = " / 日付 据え置き(逐語0・hash-src 無 = データ未読み直し)"
    elif dated:
        day = f" / 日付 {datetime.date.today().isoformat()} 時点 ×{dated}"
    else:
        day = " / 日付 記載なし"
    print(f"rebake: 逐語 {n} ブロック{ver}{day} / 刺し層 gen 同期 / {os.path.relpath(view, root)}{strikes}")

    # 6. 様式 lint — data-style 宣言 view のみ(旧様式 view は黙って通る)。reference/design.md の検証層。
    if re.search(r'<main[^>]*\bdata-style="(editorial|deck)"', t):
        # canonical(view-style/strike-layer マーカー内)は真実ゆえ対象外 ── ページ側 <style> だけ見る
        page = re.sub(r"<!-- ivy:view-style -->.*?^<!-- /ivy:view-style -->", "", t, flags=re.S | re.M)
        page = re.sub(r"<!-- ivy:strike-layer[^>]*-->.*?^<!-- /ivy:strike-layer -->", "", page, flags=re.S | re.M)
        css = "\n".join(m.group(1) for m in re.finditer(r"<style[^>]*>(.*?)</style>", page, re.S))
        hard, warn = _style_lint(css)  # detector は templates/view-rules.json 由来
        for w in warn:
            print(f"lint 注意: {w}")
        if hard:
            for h in hard:
                print(f"lint 違反: {h}", file=sys.stderr)
            sys.exit("様式 lint NG ── reference/design.md の禁則を直してから(焼き自体は済んでいる)")


if __name__ == "__main__":
    main()
