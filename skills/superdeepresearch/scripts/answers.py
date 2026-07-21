#!/usr/bin/env python3
"""Verify judge cards against localized full texts and bake answers.html.

This is the revived full-read layer in its honest form (decisions 2026-07-21):
every card claim rides with verbatim spans that this script verifies against
the localized md ── a card with a failed span is rendered as REJECTED, loudly,
not silently dropped. Measured numbers are grepped mechanically from the md
(figure + unit sentences), never transcribed by a model. The optional synthesis
section is included verbatim from a file and labeled as model-written; it must
cite only card content, and the page says so.

    answers.py VAULT --ids pilot10.json [--cards cards] [--synthesis synthesis.md]
               [--out answers.html] [--title "..."]

verify-only mode (exit 1 on any failed span, no page written):
    answers.py VAULT --ids pilot10.json --check
"""
import argparse, html, json, os, re, sys

NUM_SENT = re.compile(
    r"[^.\n]{0,180}?\d+(?:\.\d+)?\s*(?:%|x|×|ms|s\b|sec|seconds|tokens?|steps?|points?|pp\b|GB|MB|hours?|minutes?)[^.\n]{0,120}\.",
    re.I)

CSS = """
:root{--ink:#1a1c23;--muted:#596270;--bg:#e9ebee;--card:#f8f9fb;--line:#ccd2da;
--panel:rgba(96,110,130,.08);--accent:#4c6ef5;--accent-fill:#3b5bde;--danger:#dc2626;
--mono:ui-monospace,"SF Mono",Menlo,monospace}
html,body{overflow-x:clip}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.6 system-ui,-apple-system,"Hiragino Sans","Noto Sans JP",sans-serif}
main{max-width:900px;margin:0 auto;padding:28px 20px 80px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
h1{font-size:23px;margin:0 0 6px;overflow-wrap:anywhere}
h2{font-size:17px;margin:34px 0 10px}
h1,h2,h3{font-style:normal}
.meta{color:var(--muted);font-size:13px;margin:0 0 18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:6px;
padding:14px 18px;margin:12px 0}
.card.tier-answers{box-shadow:inset 3px 0 0 var(--accent)}
.card.rejected{box-shadow:inset 3px 0 0 var(--danger)}
.ch{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.ch a{font-weight:600;flex:1 1 auto;min-width:0;overflow-wrap:anywhere}
.id{font-family:var(--mono);font-size:12.5px;color:var(--muted)}
.tier{font-size:12.5px;font-weight:600;color:#fff;background:var(--accent-fill);
border-radius:4px;padding:2px 8px;white-space:nowrap}
.tier.partial{background:var(--muted)}
.tier.off{background:var(--muted);opacity:.7}
.tier.rej{background:var(--danger)}
.sec{margin-top:8px;font-size:13.5px}
.lbl{color:var(--muted);font-size:12.5px;font-weight:600;margin-right:6px}
blockquote{margin:6px 0 6px 12px;padding:4px 10px;border-left:2px solid var(--line);
color:var(--muted);font-size:13px;overflow-wrap:anywhere}
blockquote .ok{color:var(--muted)}
.links{font-size:12.5px;color:var(--muted)}
.nums{font-family:var(--mono);font-size:12.5px;color:var(--muted);overflow-wrap:anywhere}
.synth{background:var(--card);border:1px solid var(--line);border-radius:6px;
padding:14px 18px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px}
@media print{body{background:#fff}}
"""


def esc(s):
    return html.escape(s or "", quote=True)


def verify(card, md_text):
    """Return (verified_evidence, failed_quotes). Exact substring, with a
    whitespace-collapsed fallback reported as 'loose'."""
    flat = re.sub(r"\s+", " ", md_text)
    good, bad = [], []
    for ev in card.get("evidence", []):
        q = ev.get("quote", "")
        if q and q in md_text:
            good.append({**ev, "match": "exact"})
        elif q and re.sub(r"\s+", " ", q) in flat:
            good.append({**ev, "match": "loose"})
        else:
            bad.append(q)
    return good, bad


def numbers_of(md_text, limit=6):
    seen, out = set(), []
    for m in NUM_SENT.finditer(md_text):
        s = re.sub(r"\s+", " ", m.group(0)).strip()
        if len(s) > 30 and s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= limit:
            break
    return out


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("--ids", required=True)
    ap.add_argument("--cards", default="cards")
    ap.add_argument("--synthesis", default="")
    ap.add_argument("--out", default="answers.html")
    ap.add_argument("--title", default="")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    v = a.vault.rstrip("/")
    ids = json.load(open(os.path.join(v, a.ids), encoding="utf-8"))
    recs = {r["id"]: r for r in json.load(open(os.path.join(v, "recs.json"), encoding="utf-8"))}

    cards, failures = [], 0
    for i in ids:
        cp = os.path.join(v, a.cards, i + ".json")
        mp = os.path.join(v, "raw", "arxiv", i + ".md")
        if not os.path.exists(cp):
            cards.append({"id": i, "missing": True})
            failures += 1
            continue
        card = json.load(open(cp, encoding="utf-8"))
        md = open(mp, encoding="utf-8").read() if os.path.exists(mp) else ""
        good, bad = verify(card, md)
        card["evidence"], card["failed_quotes"] = good, bad
        card["rejected"] = bool(bad) or not good
        card["numbers"] = numbers_of(md)
        if card["rejected"]:
            failures += 1
        cards.append(card)

    if a.check:
        for c in cards:
            print(c["id"], "MISSING" if c.get("missing") else
                  ("REJECTED %d bad quote(s)" % len(c["failed_quotes"]) if c["rejected"] else "ok"))
        return 1 if failures else 0

    tier_rank = {"answers": 0, "partial": 1, "off": 2}
    cards.sort(key=lambda c: (3 if c.get("missing") or c.get("rejected") else tier_rank.get(c.get("fit"), 2), c["id"]))

    body = []
    for c in cards:
        i = c["id"]
        r = recs.get(i, {})
        if c.get("missing"):
            body.append('<div class="card rejected"><div class="ch"><span class="id">%s</span>'
                        '<span class="tier rej">カード欠落</span></div></div>' % esc(i))
            continue
        tier = ("rej", "検証却下") if c["rejected"] else \
               {"answers": ("answers", "答えている"), "partial": ("partial", "部分的"),
                "off": ("off", "文脈違い")}.get(c.get("fit"), ("off", "?"))
        evid = "".join(
            '<blockquote>"%s" <span class="ok">(%s · %s)</span></blockquote>'
            % (esc(e["quote"]), esc(e.get("about", "")), "逐語一致" if e["match"] == "exact" else "空白差のみ")
            for e in c["evidence"])
        fails = "".join('<blockquote style="border-left-color:var(--danger)">検証失敗: "%s"</blockquote>' % esc(q)
                        for q in c["failed_quotes"])
        nums = ("<div class='sec'><span class='lbl'>数値(機械抽出)</span><div class='nums'>%s</div></div>"
                % " ▸ ".join(esc(n) for n in c["numbers"])) if c.get("numbers") else ""
        tp = ("<div class='sec'><span class='lbl'>移植メモ</span>%s</div>" % esc(c["transplant"])) \
            if c.get("transplant") else ""
        body.append(
            '<div class="card %s%s"><div class="ch">'
            '<a href="https://arxiv.org/abs/%s">%s</a><span class="id">%s</span>'
            '<span class="tier %s">%s</span></div>'
            '<div class="sec"><span class="lbl">機構</span>%s</div>'
            '<div class="sec"><span class="lbl">根拠(原典逐語・機械検証済)</span>%s%s</div>'
            '<div class="sec"><span class="lbl">反証</span>%s</div>'
            '<div class="sec"><span class="lbl">判定理由</span>%s</div>'
            "%s%s"
            '<div class="sec links">原典: <a href="raw/arxiv/%s.md">md(⌘Fで引用へ)</a> · '
            '<a href="raw/arxiv/%s.pdf">pdf</a></div></div>'
            % ("tier-answers " if (not c["rejected"] and c.get("fit") == "answers") else "",
               "rejected" if c["rejected"] else "",
               esc(i), esc(r.get("title", i).strip()), esc(i), tier[0], tier[1],
               esc(c.get("mechanism", "")), evid, fails, esc(c.get("refute", "")),
               esc(c.get("fit_why", "")), nums, tp, esc(i), esc(i)))

    synth = ""
    if a.synthesis and os.path.exists(os.path.join(v, a.synthesis)):
        synth = ('<h2>統合所見</h2><p class="meta">モデル産。下のカードに引用済みの内容のみを根拠とする。'
                 '原典確認はカード側の動線で。</p><div class="synth">%s</div>'
                 % esc(open(os.path.join(v, a.synthesis), encoding="utf-8").read().strip()))

    name = a.title or (os.path.basename(v) + " · answers")
    n_ok = sum(1 for c in cards if not c.get("missing") and not c.get("rejected"))
    doc = ("<!doctype html><html lang=ja><head><meta charset=utf-8>"
           '<meta name=viewport content="width=device-width,initial-scale=1">'
           "<title>%s</title><style>%s</style></head><body><main>"
           "<h1>%s</h1>"
           '<p class="meta">原典読解つき判定 %d本(検証通過 %d)。引用は全て localized md との照合済み。'
           "判定・機構・反証の文はモデル産、数値は機械抽出、引用は逐語。</p>"
           "%s<h2>候補カード</h2>%s"
           "</main></body></html>"
           % (esc(name), CSS, esc(name), len(cards), n_ok, synth, "".join(body)))
    out = os.path.join(v, a.out)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print(json.dumps({"out": out, "cards": len(cards), "verified": n_ok,
                      "rejected_or_missing": failures}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
