#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zeitgeist 静的 renderer — feed.json → feed.html。dumb・stateless。

server は立てない（2026-07-05 オーナー判断で廃止・完全削除）。fetch.py /
merge が feed.json を書くたびにここで feed.html を焼き直す。ブラウザは
file:// で開くだけ。スナップショットの古さは generated_at からクライアント
側 JS が計算して自己申告する（サーバが無いので描画時計算はできない）。

反 SNS 線は renderer にも掛かる: クリック・閲覧・pick を一切記録しない。
源 chips のフィルタも client-side の表示切替のみで、選択は保存しない。
"""
from __future__ import annotations

import html
import json
import os
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "feed.html")

CSS = """
*{box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
 max-width:980px;margin:0 auto;padding:1.5em 1em 4em;color:#1a1a1a;background:#fafafa}
h1{font-size:20px;margin:.2em 0}
.meta{color:#888;font-size:12px;margin-bottom:1.5em}
.stale{color:#c0392b;font-weight:600}
h2{font-size:15px;margin:1.8em 0 .6em;padding-bottom:.3em;border-bottom:2px solid #eee}
.tw{overflow-x:auto}
table.feed{width:100%;border-collapse:collapse;font-size:14px;background:#fff;
 border:1px solid #e6e6e6;border-radius:10px}
table.feed th{text-align:left;font-size:11px;color:#999;font-weight:600;
 padding:.5em .6em;border-bottom:2px solid #eee;white-space:nowrap}
table.feed td{padding:.55em .6em;border-top:1px solid #f0f0f0;vertical-align:top}
tr.row:hover td{background:#f7faff}
.c-date{white-space:nowrap;color:#999;font-size:12px;font-variant-numeric:tabular-nums;width:1%}
.c-src{white-space:nowrap;width:1%}
.c-vel{white-space:nowrap;width:1%;text-align:right}
table.feed a{color:#1a1a1a;text-decoration:none;font-weight:600}
table.feed a:hover{color:#2a6fd6}
.orig{font-size:11.5px;color:#999;margin-top:.15em;font-weight:400}
.new{font-size:12px;color:#555;margin-top:.2em;font-weight:400}
.src{display:inline-block;font-size:11px;color:#666;background:#f0f0f0;
 border-radius:4px;padding:1px 6px}
.flag{font-size:11px;color:#c0392b;margin-left:4px}
.vmain{font-weight:600;font-variant-numeric:tabular-nums}
.vsub{font-size:11px;color:#999;font-variant-numeric:tabular-nums}
.empty{color:#aaa;font-size:13px;padding:.5em}
footer{margin-top:3em;color:#aaa;font-size:11px;border-top:1px solid #eee;padding-top:1em}
.chips{position:sticky;top:0;background:#fafafa;padding:.5em 0;z-index:9}
.chip{display:inline-block;font-size:12px;color:#555;background:#eee;border:1px solid #ddd;
 border-radius:12px;padding:2px 10px;margin:0 4px 4px 0;cursor:pointer;user-select:none}
.chip.on{background:#2a6fd6;color:#fff;border-color:#2a6fd6}
.sort{font-size:12px;color:#888;margin:.2em 0 .4em}
.sortbtn{display:inline-block;font-size:12px;color:#555;background:#eee;border:1px solid #ddd;
 border-radius:12px;padding:2px 10px;margin:0 4px;cursor:pointer;user-select:none}
.sortbtn.on{background:#1a1a1a;color:#fff;border-color:#1a1a1a}
tr.row.hide{display:none}
tr.row.hide-lang{display:none}
"""

JS = """
document.querySelectorAll('.chip').forEach(function(c){
  c.addEventListener('click',function(){
    var was=c.classList.contains('on');
    document.querySelectorAll('.chip').forEach(function(x){x.classList.remove('on')});
    if(!was)c.classList.add('on');
    var sel=was?null:c.dataset.src;
    document.querySelectorAll('.row').forEach(function(k){
      k.classList.toggle('hide',!!sel&&(k.dataset.src||'').indexOf(sel)===-1);
    });
  });
});
function _sort(byDate){
  document.querySelectorAll('table.feed tbody').forEach(function(tb){
    var rows=Array.prototype.slice.call(tb.querySelectorAll('tr.row'));
    rows.sort(function(a,b){
      if(byDate){
        var x=+a.dataset.ts||0,y=+b.dataset.ts||0;
        return y-x;                         // UTC epoch 降順（新しい順）・時刻不明は末尾
      }
      return (+a.dataset.i)-(+b.dataset.i);  // 元の velocity/選抜順に復元
    });
    rows.forEach(function(r){tb.appendChild(r)});
  });
  document.querySelectorAll('.sortbtn').forEach(function(b){
    b.classList.toggle('on',(b.dataset.sort==='date')===byDate);
  });
}
document.querySelectorAll('.sortbtn[data-sort]').forEach(function(b){
  b.addEventListener('click',function(){_sort(b.dataset.sort==='date')});
});
_sort(true);   // 既定は新着順（日次ユーザーが昨日の既視を上で切れる）
// 「非日本語だけ」トグル。日本語題名しか見ない癖を構造で外す — 原題が日本語
// (data-lang=ja)の行を隠して、翻訳グロス付きの非日本語だけを総ざらいする。
// 状態は保存しない（反 SNS 線）・源チップの .hide とは別クラスで直交。
document.querySelectorAll('[data-langfilter]').forEach(function(b){
  b.addEventListener('click',function(){
    var on=b.classList.toggle('on');
    document.querySelectorAll('.row').forEach(function(k){
      k.classList.toggle('hide-lang',on&&(k.dataset.lang!=='other'));
    });
  });
});
(function(){
  var el=document.getElementById('age');
  if(!el)return;
  var g=Date.parse(el.dataset.gen);
  if(isNaN(g)){el.textContent='生成時刻不明';el.classList.add('stale');return}
  var h=(Date.now()-g)/36e5;
  el.textContent=h<1?Math.round(h*60)+'分前':h<24?h.toFixed(1)+'時間前':(h/24).toFixed(1)+'日前';
  if(h>12)el.classList.add('stale');
})();
"""


def _fmt_date(iso: str) -> str:
    # created_at（UTC ISO）を JST の投稿日時に。source をまたいだ日付の
    # 見分けが velocity の age だけでは付かない（4.9h と 30h が同じ列に並ぶ）
    # ので、実時刻を列として出す。パース不能は空。
    try:
        d = datetime.fromisoformat((iso or "").replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return ""
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(JST).strftime("%m/%d %H:%M")


def _epoch(iso: str) -> str:
    # 並び替えキー。源ごとに tz offset が違う（Ynet は +03:00 等）ため、生 ISO の
    # 辞書順ソートは offset を無視して誤る。UTC epoch 秒の数値に正規化して JS で
    # 数値比較させる。パース不能は空（末尾送り）。
    try:
        d = datetime.fromisoformat((iso or "").replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return ""
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return str(int(d.timestamp()))


def _vel_cell(it: dict) -> str:
    # 勢い列。ranked は velocity/vnorm を持つので compact（≈N/h ＋ 生 score/age・
    # 中央値倍率）に分解。fresh/lens は velocity 無し＝reason（勢い未確定）を出す。
    if it.get("velocity") is not None and it.get("age_h") is not None:
        main = f'≈{it["velocity"]:.1f}/h'
        parts = []
        if it.get("score") is not None:
            parts.append(f'{it["score"]}{it.get("unit", "")}/{it["age_h"]:.1f}h')
        if it.get("vnorm") is not None:
            parts.append(f'中央値{it["vnorm"]:.1f}倍')
        sub = " · ".join(parts)
        return (f'<div class=vmain>{html.escape(main)}</div>'
                + (f'<div class=vsub>{html.escape(sub)}</div>' if sub else ""))
    r = it.get("reason") or ""
    return f'<div class=vsub>{html.escape(str(r))}</div>' if r else ""


def _has_kana(s: str) -> bool:
    # fetch.has_kana と同判定。原題が日本語かどうか＝「非日本語だけ」フィルタと
    # アンカー選択に使う。ひらがな＋カタカナ。
    return any("぀" <= c <= "ヿ" for c in (s or ""))


def _row(it: dict, idx: int) -> str:
    # data-ts（created_at の生 ISO・UTC で同フォーマット＝辞書順＝時刻順）と
    # data-i（元の並び順＝velocity/選抜順）を持たせ、並び替えは JS が client 側で
    # やる。源チップと同じく表示切替のみ・状態は保存しない（反 SNS 線）。
    orig_title = str(it.get("title", ""))
    title_ja = str(it.get("title_ja", "")).strip()
    # 面の一等地(太字アンカー)は日本語グロスがあればそれ、無ければ原題。日本人
    # 読者の目が非日本語題名を滑るのを止める。原題は真実でリンクの手掛かりなので
    # 消さずグレー副行に併記する(翻訳の誤読を原題で照合できる)。
    anchor = html.escape(title_ja or orig_title)
    url = it.get("url") or ""
    head = f'<a href="{html.escape(url)}" target="_blank" rel="noopener">{anchor}</a>' if url else f"<b>{anchor}</b>"
    orig = (f'<div class=orig>{html.escape(orig_title)}</div>'
            if title_ja and title_ja != orig_title else "")
    srcname = str(it.get("source", ""))
    src = f'<span class=src>{html.escape(srcname)}</span>' if srcname else ""
    dt = _fmt_date(it.get("created_at", ""))
    ts = _epoch(it.get("created_at", ""))
    flags = "".join(f'<span class=flag>{html.escape(str(f))}</span>' for f in it.get("flags", []))
    new = f'<div class=new>{html.escape(str(it["whats_new"]))}</div>' if it.get("whats_new") else ""
    lang = "ja" if _has_kana(orig_title) else "other"
    return (
        f'<tr class=row data-src="{html.escape(srcname)}" data-ts="{ts}" data-i="{idx}" data-lang="{lang}">'
        f'<td class=c-date>{html.escape(dt)}</td>'
        f'<td class=c-src>{src}</td>'
        f'<td class=c-main>{head}{flags}{orig}{new}</td>'
        f'<td class=c-vel>{_vel_cell(it)}</td>'
        f'</tr>'
    )


def _table(items: list) -> str:
    if not items:
        return '<div class=empty>なし</div>'
    rows = "".join(_row(it, i) for i, it in enumerate(items))
    return (
        '<div class=tw><table class=feed><thead><tr>'
        '<th>日付</th><th>源</th><th>見出し・要約</th><th>勢い</th>'
        '</tr></thead><tbody>' + rows + '</tbody></table></div>'
    )


def _chips(feed: dict) -> str:
    # 源フィルタ chips — 描画時に源一覧を数えるだけ。選択は記録しない。
    counts: dict[str, int] = {}
    for it in (feed.get("raw") or []) + (feed.get("fresh") or []):
        s = str(it.get("source", "")).split("/")[0].split(":")[0]
        if s:
            counts[s] = counts.get(s, 0) + 1
    chips = "".join(
        f'<span class=chip data-src="{html.escape(s)}">{html.escape(s)} {n}</span>'
        for s, n in sorted(counts.items(), key=lambda x: -x[1])
    )
    return f'<div class=chips>{chips}</div>' if chips else ""


def render(feed: dict) -> str:
    lenses_applied = feed.get("lenses_applied") or []
    lens_label = "・".join(lenses_applied) if lenses_applied else "なし（純 velocity）"
    raw = feed.get("raw") or []
    fresh = feed.get("fresh") or []
    gen = str(feed.get("generated_at", ""))
    body = [
        "<h1>zeitgeist</h1>",
        f'<div class=meta>スナップショット: <span id=age data-gen="{html.escape(gen)}"></span>'
        f' （{html.escape(gen)}）· 目: {html.escape(lens_label)}'
        f' · raw {len(raw)}件 + fresh {len(fresh)}件'
        f' · 更新は <code>zeitgeist</code> 再走</div>',
        '<div class=sort>並び: '
        '<span class="sortbtn on" data-sort="date">新着順（日付降順）</span>'
        '<span class=sortbtn data-sort="vel">勢い順（velocity）</span>'
        '　絞り: <span class=sortbtn data-langfilter="other">非日本語だけ</span></div>',
        _chips(feed),
    ]

    body.append("<h2>勢いプール（velocity で選抜した上位・並びは上のトグルで切替）</h2>")
    body.append(_table(raw))

    if fresh:
        body.append("<h2>新着・勢い未確定（age&lt;1.5h または score 無し軸）</h2>")
        body.append(_table(fresh))

    for lens in feed.get("lenses") or []:
        body.append(f'<h2>👁 {html.escape(str(lens.get("name","")))} で読むと</h2>')
        items = lens.get("items") or []
        body.append(_table(items) if items else '<div class=empty>該当なし</div>')

    fails = feed.get("failures") or []
    if fails:
        body.append("<h2>取得失敗</h2>")
        body.append("".join(f'<div class=empty>{html.escape(str(f))}</div>' for f in fails))

    body.append(
        "<footer>静的 snapshot · fetch/LLM/クリック記録なし · "
        "最後に書かれた feed.json を焼いただけ · 更新は zeitgeist 再走</footer>"
    )
    return (
        f"<!doctype html><meta charset=utf-8><title>zeitgeist</title><style>{CSS}</style>"
        + "".join(body)
        + f"<script>{JS}</script>"
    )


def write_html(feed: dict) -> str:
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(render(feed))
    return OUT


if __name__ == "__main__":
    with open(os.path.join(HERE, "feed.json"), encoding="utf-8") as fh:
        print(write_html(json.load(fh)))
