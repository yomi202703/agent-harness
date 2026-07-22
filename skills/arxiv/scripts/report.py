#!/usr/bin/env python3
"""Bake a vault's verified artifacts into one self-contained report.

Deterministic rendering only: everything in the output comes from recs.json,
verdicts.json, canaries.json and the vault STATUS criterion. No model sits in
this path, and the renderer adds no claims -- the one-line `why` strings are the
checked verdict artifact, reproduced verbatim. Never add a narration layer here;
narration belongs to the owner-triggered answers layer.

Two formats, chosen by the `--out` extension: `.md` renders markdown, anything
else renders the html page. Both are rendered from the same computed groups, so
neither can show an in set the other does not -- two renderers walking the
verdicts independently would eventually disagree, and a deliverable that
disagrees with itself is worse than having one format.

The html page is also the reaction instrument: per-row 読む/違う marks and
per-section discards, kept in localStorage, exported as a text blob the next
criterion fold can eat. Markdown carries no such instrument and does not pretend
to. What it carries instead is a diff between rounds, which the page cannot, and
it opens in whatever annotation surface the reader already keeps.

    report.py VAULT_DIR [--recs recs.json] [--verdicts verdicts.json]
              [--canaries batches/canaries.json] [--blocks blocks.json]
              [--manifest manifest.json]
              [--window "2026-07-01..21"] [--out report.html | report.md]

--manifest is `trawl.py enumerate --manifest` output: it supplies the dead-arm
section and the effective window, and replaces the declared --window when
present. Optional, but a path that is passed and does not resolve is an error,
never a silent fallback.

blocks.json (optional) names the labeled sections beyond the automatic two:
    {"sections": [{"label": "...", "ids": ["2607.00001", ...]}, ...]}
Rows whose why starts with "boundary:" form the boundary section automatically;
blocks.json sections may also pull ids whose verdict is `out` (unsettled cases
ride the deliverable default-in regardless of the executor's call).
"""
import argparse, html, json, os, re, sys

CSS_JS = """
/* Hallmark · macrostructure: Index-First · genre: editorial · theme: house register (project design system)
 * nav: none (internal instrument) · footer: none · enrichment: none · motion: none
 * Hallmark · pre-emit critique: P4 H4 E4 S4 R5 V4
 */
:root {
  --ink:#1a1c23; --muted:#596270; --faint:#8a919c;
  --bg:#e9ebee; --card:#f8f9fb; --line:#ccd2da; --panel:rgba(96,110,130,.08);
  --accent:#4c6ef5; --accent-fill:#3b5bde; --ok:#16a34a; --warn:#d97706; --danger:#dc2626;
  --mono:ui-monospace,"SF Mono",Menlo,monospace;
}
html,body{overflow-x:clip}
body{margin:0;background:var(--bg);color:var(--ink);
  font:15px/1.6 system-ui,-apple-system,"Hiragino Sans","Noto Sans JP",sans-serif}
main{max-width:900px;margin:0 auto;padding:28px 20px 80px}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
h1{font-size:23px;line-height:1.3;margin:0 0 6px;overflow-wrap:anywhere}
h2{font-size:17px;margin:34px 0 10px}
h3{font-size:15px;margin:22px 0 8px}
h1,h2,h3{font-style:normal}
.meta{color:var(--muted);font-size:13px;margin:0 0 18px}
.meta b{font-weight:600;color:var(--ink)}
.crit{background:var(--card);border:1px solid var(--line);border-radius:6px;
  padding:12px 16px;font-size:13px;color:var(--muted);white-space:pre-wrap;overflow-wrap:anywhere}
.ctrl{display:flex;gap:10px;align-items:center;flex-wrap:wrap;
  background:var(--card);border:1px solid var(--line);border-radius:6px;
  padding:8px 12px;margin:14px 0;font-size:13px;color:var(--muted)}
.notice{background:var(--panel);border:1px solid var(--line);border-radius:6px;
  padding:8px 12px;margin:14px 0;font-size:13px;color:var(--muted);display:none}
button{font:600 12.5px/1 inherit;color:var(--muted);background:var(--card);
  border:1px solid var(--line);border-radius:5px;padding:5px 10px;cursor:pointer;white-space:nowrap}
button:hover{border-color:var(--accent);color:var(--accent)}
ul.rows{list-style:none;margin:0;padding:0;background:var(--card);
  border:1px solid var(--line);border-radius:6px}
li.row{padding:10px 14px;border-top:1px solid var(--line)}
li.row:first-child{border-top:0}
.rh{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.rh a{flex:1 1 auto;min-width:0;overflow-wrap:anywhere;font-weight:600}
.id{font-family:var(--mono);font-size:12.5px;color:var(--muted)}
.why{color:var(--muted);font-size:13px;margin-top:2px;overflow-wrap:anywhere}
li.row[data-mark=keep]{background:rgba(76,110,245,.07);box-shadow:inset 3px 0 0 var(--accent)}
li.row[data-mark=no]{opacity:.55;box-shadow:inset 3px 0 0 var(--line)}
li.row[data-mark=keep] button[data-m=keep],li.row[data-mark=no] button[data-m=no]{
  color:#fff;background:var(--accent-fill);border-color:var(--accent-fill)}
li.row[data-mark=no] button[data-m=no]{background:var(--muted);border-color:var(--muted)}
section[data-discard] ul.rows{opacity:.5}
section[data-discard] .sec-note{display:inline}
.sec-note{display:none;color:var(--muted);font-size:13px;margin-left:8px}
.sechead{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.count{color:var(--muted);font-size:13px;font-weight:400}
textarea.export{width:100%;box-sizing:border-box;height:140px;margin-top:8px;display:none;
  font:12.5px/1.5 var(--mono);color:var(--ink);background:var(--card);
  border:1px solid var(--line);border-radius:6px;padding:8px}
@media print{body{background:#fff}}
"""

JS = """
(function(){
  var KEY='sdr-report:'+document.body.dataset.vault;
  var st={marks:{},secs:{}};
  try{st=JSON.parse(localStorage.getItem(KEY))||st}catch(e){}
  var n0=Object.keys(st.marks).length+Object.keys(st.secs).length;
  function save(){localStorage.setItem(KEY,JSON.stringify(st));paint()}
  function paint(){
    document.querySelectorAll('li.row').forEach(function(li){
      var m=st.marks[li.dataset.id];
      if(m)li.setAttribute('data-mark',m);else li.removeAttribute('data-mark');
    });
    document.querySelectorAll('section[data-sec]').forEach(function(s){
      if(st.secs[s.dataset.sec])s.setAttribute('data-discard','');
      else s.removeAttribute('data-discard');
    });
    var k=0,x=0;Object.values(st.marks).forEach(function(v){v==='keep'?k++:x++});
    document.getElementById('cnt').textContent=
      '読む '+k+' · 違う '+x+' · 不要な類型 '+Object.keys(st.secs).length;
  }
  document.addEventListener('click',function(e){
    var b=e.target.closest('button');if(!b)return;
    if(b.dataset.m){
      var li=b.closest('li.row'),id=li.dataset.id;
      st.marks[id]=(st.marks[id]===b.dataset.m)?undefined:b.dataset.m;
      if(!st.marks[id])delete st.marks[id];
      save();
    }else if(b.dataset.secbtn){
      var s=b.closest('section');
      if(st.secs[s.dataset.sec])delete st.secs[s.dataset.sec];
      else st.secs[s.dataset.sec]=true;
      save();
    }else if(b.id==='clear'){
      st={marks:{},secs:{}};save();
      document.getElementById('notice').style.display='none';
    }else if(b.id==='exp'){
      var lines=['# reactions '+document.body.dataset.vault+' '+new Date().toISOString().slice(0,10)];
      var ks=[],xs=[];
      Object.keys(st.marks).forEach(function(i){(st.marks[i]==='keep'?ks:xs).push(i)});
      if(ks.length)lines.push('keep: '+ks.join(' '));
      if(xs.length)lines.push('wrong-scope: '+xs.join(' '));
      Object.keys(st.secs).forEach(function(s){lines.push('discard-section: '+s)});
      if(lines.length===1)lines.push('(no reactions marked)');
      var ta=document.getElementById('expout');
      ta.value=lines.join('\\n');ta.style.display='block';ta.select();
      try{navigator.clipboard.writeText(ta.value)}catch(err){}
    }else if(b.id==='dismiss'){
      document.getElementById('notice').style.display='none';
    }
  });
  if(n0>0){
    var nt=document.getElementById('notice');
    nt.style.display='block';
    document.getElementById('nmsg').textContent=
      '前回の反応 '+n0+' 件を復元しました(この表示は状態を変えません)。';
  }
  paint();
})();
"""


def esc(s):
    return html.escape(s or "", quote=True)


def criterion_of(status_path):
    text = open(status_path, encoding="utf-8").read()
    m = re.search(r"^##\s+criterion\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def coverage_note(manifest):
    """The proof line, built from the manifest or refused outright.

    This page used to print the literal `coverage proof ok` into its header,
    unconditionally, from no input at all: `--manifest` is optional, so a run
    that passed none still published the claim. The one sentence on the page
    that asserts the sweep was lossless was the one sentence nothing backed.

    Every number here now comes out of the file. With no manifest the line says
    so, because "unknown" is a true statement about a page built without the
    evidence and "ok" is not. What the manifest's existence does prove is real:
    `enumerate` raises on a partition that loses records, so a manifest is only
    written by a sweep that finished lossless. Over-counts are benign and
    recorded rather than raised, and a dead arm is a hole the proof cannot see,
    so both are stated rather than folded into a verdict.
    """
    if not manifest:
        return "coverage proof 不明(manifest なし)"
    arms = len(manifest.get("predicate_hits") or {})
    dead = len(manifest.get("dead_predicates") or [])
    over = len(manifest.get("span_overcounts") or {})
    note = "coverage proof 取りこぼし 0 / %d 述語" % arms
    if over:
        note += " · 重複超過 %d 述語" % over
    if dead:
        note += " · 空アーム %d" % dead
    return note


def row(rec, why):
    return (
        '<li class="row" data-id="%s"><div class="rh">'
        '<a href="https://arxiv.org/abs/%s">%s</a>'
        '<span class="id">%s</span>'
        '<span><button data-m="keep">読む</button> <button data-m="no">違う</button></span>'
        "</div>"
        '<div class="why">%s</div></li>'
        % (esc(rec["id"]), esc(rec["id"]),
           esc(rec.get("title", "").strip()), esc(rec["id"]), esc(why))
    )


def section(key, label, rows_html, n, discardable):
    btn = ' <button data-secbtn="1">この類型は不要</button><span class="sec-note">不要とマーク中(取り消しは同じボタン)</span>' if discardable else ""
    return (
        '<section data-sec="%s"><div class="sechead"><h3>%s <span class="count">%d件</span></h3>%s</div>'
        '<ul class="rows">%s</ul></section>' % (esc(key), esc(label), n, btn, rows_html)
    )


def md_esc(s):
    """Escape only what would restructure the document, not what would look odd.

    A title carrying `[` or `]` would otherwise swallow or truncate the link it
    sits inside, and a leading `#` or `-` would promote a row into a heading or a
    nested bullet. Everything else (underscores in identifiers, asterisks inside
    a formula) is left verbatim: the `why` strings are a checked artifact and
    over-escaping them would put backslashes into text the owner compares against
    verdicts.json by eye.
    """
    s = (s or "").replace("[", "\\[").replace("]", "\\]")
    return re.sub(r"^([#\-+>])", r"\\\1", s.strip())


def md_row(rec, why):
    return "- [%s](https://arxiv.org/abs/%s) `%s`\n  %s\n" % (
        md_esc(rec.get("title", "").strip()), rec["id"], rec["id"], md_esc(why))


def render_md(name, window_label, trail, coverage, canary_note, criterion,
              groups, dead, hits):
    o = ["# %s\n" % name]
    o.append("- 窓: %s" % (window_label or "(宣言なし)"))
    o.append("- 削減: %s" % trail)
    o.append("- 検査: %s%s" % (coverage, canary_note))
    o.append("- 焼き出しは決定論(モデル不在)。理由1行は triage の verdict をそのまま転記。\n")
    o.append("## 基準\n")
    o.append("\n".join(("> " + ln).rstrip() for ln in criterion.splitlines()) + "\n")
    for g in groups:
        if g["heading"]:
            o.append("## %s\n\n%s\n" % (g["heading"][0], g["heading"][1]))
            lvl = "###"
        else:
            lvl = "##"
        o.append("%s %s (%d件)\n" % (lvl, md_esc(g["label"]), len(g["ids"])))
        o.append("".join(md_row(g["recs"][i], g["whys"][i]) for i in g["ids"]) or "(なし)\n")
    if dead:
        o.append("## 空の述語\n\n照合 0 件 · 述語が壊れている可能性\n")
        o.append("".join("- `%s` · %d 件\n" % (p, hits.get(p, 0)) for p in dead))
    return "\n".join(o).rstrip() + "\n"


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("--recs", default="recs.json")
    ap.add_argument("--verdicts", default="verdicts.json")
    ap.add_argument("--canaries", default="")
    ap.add_argument("--blocks", default="")
    ap.add_argument("--manifest", default="",
                    help="trawl enumerate --manifest output: dead arms and the effective window")
    ap.add_argument("--window", default="")
    ap.add_argument("--out", default="report.html")
    a = ap.parse_args()
    v = a.vault.rstrip("/")
    name = os.path.basename(v)

    recs_list = json.load(open(os.path.join(v, a.recs), encoding="utf-8"))
    recs = {r["id"]: r for r in recs_list}

    # An explicitly-passed --manifest MUST resolve. Gating the load on exists()
    # made a typo'd or missing path render a page byte-indistinguishable from a
    # correct no-manifest run: declared window, no dead-arm section, same proof
    # line. A check that cannot fail is the defect this pipeline exists to catch,
    # so the flag either produces its evidence or stops the run. Omitting the flag
    # stays silent and optional.
    manifest = {}
    if a.manifest:
        mpath = os.path.join(v, a.manifest)
        if not os.path.exists(mpath):
            raise SystemExit(
                "report.py: --manifest %s does not resolve (looked at %s).\n"
                "  Run `trawl.py enumerate --manifest manifest.json` first, or drop\n"
                "  the flag to render without the coverage trail." % (a.manifest, mpath))
        manifest = json.load(open(mpath, encoding="utf-8"))

    verdicts = json.load(open(os.path.join(v, a.verdicts), encoding="utf-8"))
    if isinstance(verdicts, dict):
        verdicts = verdicts.get("verdicts", [])
    first = {}
    for vd in verdicts:
        first.setdefault(vd.get("id"), vd)

    canary_note = ""
    if a.canaries and os.path.exists(os.path.join(v, a.canaries)):
        cids = set(json.load(open(os.path.join(v, a.canaries), encoding="utf-8")).get("canaries", []))
        splits = sum(
            1 for i in cids
            if len({x.get("verdict") for x in verdicts if x.get("id") == i}) > 1)
        canary_note = " · canary %d本中 不一致 %d" % (len(cids), splits)

    blocks = []
    blocked_ids = set()
    if a.blocks and os.path.exists(os.path.join(v, a.blocks)):
        blocks = json.load(open(os.path.join(v, a.blocks), encoding="utf-8")).get("sections", [])
        for b in blocks:
            blocked_ids.update(b["ids"])

    ins = [i for i, vd in first.items() if vd.get("verdict") == "in" and i in recs]
    core = [i for i in ins if not first[i]["why"].startswith("boundary:") and i not in blocked_ids]
    bound = [i for i in ins if first[i]["why"].startswith("boundary:") and i not in blocked_ids]
    core.sort(reverse=True)
    bound.sort(reverse=True)

    # One computed group list, two renderers. The formats differ in markup only:
    # anything that decides WHICH ids land in WHICH section is settled here, once,
    # so md and html cannot drift into showing different in sets.
    groups = [{"heading": None, "key": "core", "label": "本体", "ids": core,
               "whys": {i: first[i]["why"] for i in core},
               "recs": recs, "discardable": False}]
    if bound:
        groups.append({"heading": ("境界ブロック", "既定で in · 節ごと読み飛ばし自由"),
                       "key": "boundary", "label": "基準が既定 in と名指しした類型",
                       "ids": bound,
                       "whys": {i: first[i]["why"][len("boundary:"):].strip() for i in bound},
                       "recs": recs, "discardable": True})
    for n, b in enumerate(blocks):
        ids = [i for i in b["ids"] if i in recs]
        groups.append({"heading": ("未決ブロック", "基準が決めていない · 既定で in 扱い") if n == 0 else None,
                       "key": "blk:" + b["label"], "label": b["label"], "ids": ids,
                       "whys": {i: (first[i]["why"] if i in first else "") for i in ids},
                       "recs": recs, "discardable": True})

    parts = []
    for g in groups:
        if g["heading"]:
            parts.append('<h2>%s <span class="count">%s</span></h2>'
                         % (esc(g["heading"][0]), esc(g["heading"][1])))
        parts.append(section(g["key"], g["label"],
                             "".join(row(g["recs"][i], g["whys"][i]) for i in g["ids"]),
                             len(g["ids"]), g["discardable"]))

    # An arm that matched nothing and an arm that is broken are indistinguishable
    # everywhere else. Three of 26 predicates on a real run returned zero over 21
    # days, one of them named for the criterion's own subject.
    dead = manifest.get("dead_predicates") or []
    hits = manifest.get("predicate_hits") or {}
    if dead:
        rows = "".join(
            "<li><code>%s</code> · %d 件</li>" % (esc(p), hits.get(p, 0))
            for p in dead)
        parts.append(
            '<h2>空の述語 <span class="count">照合 0 件 · 述語が壊れている可能性</span></h2>'
            "<ul>%s</ul>" % rows)

    n_total = len(recs)
    trail = "%d 件を判定 → 本体 %d + 境界 %d + 未決 %d" % (
        n_total, len(core), len(bound), sum(len(b["ids"]) for b in blocks))

    window_label = a.window
    if manifest.get("effective_until"):
        # The declared window is not the swept window: arxiv had not announced
        # the trailing days when the sweep ran.
        window_label = "%s..%s" % (manifest.get("since", ""), manifest["effective_until"])

    if a.out.lower().endswith(".md"):
        doc = render_md(name, window_label, trail, coverage_note(manifest),
                        canary_note, criterion_of(os.path.join(v, "STATUS.md")),
                        groups, dead, hits)
        out = os.path.join(v, a.out)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(doc)
        print(json.dumps({"out": out, "format": "md",
                          "rows": len(core) + len(bound) + sum(len(b["ids"]) for b in blocks)},
                         ensure_ascii=False))
        return 0

    doc = (
        "<!doctype html><html lang=ja><head><meta charset=utf-8>"
        '<meta name=viewport content="width=device-width,initial-scale=1">'
        "<title>%s</title><style>%s</style></head>"
        '<body data-vault="%s"><main>'
        "<h1>%s</h1>"
        '<p class="meta">%s · <b>%s</b> · %s%s · 焼き出しは決定論(モデル不在)。理由1行は triage の verdict をそのまま転記。</p>'
        '<div class="crit">%s</div>'
        '<div id="notice" class="notice"><span id="nmsg"></span> <button id="dismiss">閉じる</button></div>'
        '<div class="ctrl"><span id="cnt"></span>'
        '<button id="exp">反応を書き出す</button><button id="clear">全マーク取消</button></div>'
        '<textarea id="expout" class="export" readonly></textarea>'
        "%s"
        "</main><script>%s</script></body></html>"
        % (esc(name), CSS_JS, esc(name), esc(name),
           esc(window_label) if window_label else "", trail,
           esc(coverage_note(manifest)), canary_note,
           esc(criterion_of(os.path.join(v, "STATUS.md"))),
           "".join(parts), JS)
    )
    out = os.path.join(v, a.out)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print(json.dumps({"out": out, "rows": len(core) + len(bound) + sum(len(b["ids"]) for b in blocks)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
