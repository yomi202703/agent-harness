#!/usr/bin/env python3
"""Render audit-station.html from the ledger.

The station is a projection of `ledger.toml`, not a document. When a row's
target, note or disposition changes, re-run this rather than editing the HTML:
a hand-edited page drifts from the ledger silently, which is the same class of
failure the station exists to catch.

    python3 design/absorption/build_audit_station.py

Scope: the rows whose disposition is `absorbed` or `present`. Those are the
only rows that claim a hallmark passage carries the upstream rule, so they are
the only rows an audit can rule on. `rejected` and `deferred` rows claim
nothing.
"""
import html
import json
import pathlib
import re
import sys
import tomllib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "design"))

from rule_index import all_ids  # noqa: E402

LEDGER = HERE / "ledger.toml"
UPSTREAM = HERE / "upstream.json"
OUT = HERE / "audit-station.html"

FORM = "design/forms.md entry 12 (comparison across many instances)"
REGISTER = "house"
FORM_KEY = "bef165dc"
CRITIQUE = "P4 H4 E4 S5 R5 V4"
BUILT = "2026-08-02"

CLAIMING = ("absorbed", "present")
VERDICTS = (
    ("covers", "覆っている"),
    ("partial", "部分的"),
    ("no", "覆っていない"),
)


# --- reading the ledger -----------------------------------------------------

def passage(loc: str) -> tuple:
    """(path, line, text) for a rule id's location, as `rule_index` reports it.

    Two shapes exist in the tree and each is read its own way: a marker on a
    `###` heading owns everything down to the next heading, and a marker at the
    end of a ledger bullet owns that bullet only.
    """
    path, line = loc.rsplit(":", 1)
    line = int(line)
    lines = (ROOT / path).read_text(encoding="utf-8").split("\n")
    i = line - 1
    if lines[i].startswith("###"):
        j = i + 1
        while j < len(lines) and not (lines[j].startswith("###") or lines[j].startswith("---")):
            j += 1
        block = lines[i:j]
    else:
        s = i
        while s > 0 and not lines[s].lstrip().startswith("- "):
            s -= 1
        block = lines[s:i + 1]
    text = "\n".join(block).strip()
    return path, line, re.sub(r"<!--\s*rule:[a-z0-9-]+\s*-->", "", text).strip()


def load_rows() -> tuple:
    ledger = tomllib.loads(LEDGER.read_text(encoding="utf-8"))
    idx = all_ids()
    rows = []
    for r in sorted(
        (r for r in ledger["rule"] if r["disposition"] in CLAIMING),
        key=lambda r: r["id"],
    ):
        loc = idx.get(r["target"])
        if loc is None:
            raise SystemExit(f"{r['id']}: target {r['target']} resolves to nothing")
        path, line, text = passage(loc)
        rows.append({**r, "path": path, "line": line, "text": text})
    return rows, ledger


# --- markdown, only as much as the passages actually use --------------------

INLINE_CODE = re.compile(r"`([^`]+)`")
MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
EMPH = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")


def inline(s: str) -> str:
    s = MD_LINK.sub(r"\1", s)
    s = html.escape(s)
    s = INLINE_CODE.sub(r"<code>\1</code>", s)
    return EMPH.sub(r"<em>\1</em>", s)


def render_markdown(text: str) -> str:
    """The passages are prose, bullets, and at most one `###` title."""
    out, buf, bullets = [], [], []

    def flush_para():
        if buf:
            out.append(f"<p>{inline(' '.join(buf))}</p>")
            buf.clear()

    def flush_bullets():
        if bullets:
            items = "".join(f"<li>{inline(b)}</li>" for b in bullets)
            out.append(f"<ul>{items}</ul>")
            bullets.clear()

    for raw in text.split("\n"):
        line = raw.rstrip()
        if line.startswith("### "):
            flush_para(); flush_bullets()
            out.append(f'<h4 class="half__title">{inline(line[4:])}</h4>')
        elif line.lstrip().startswith("- "):
            flush_para()
            bullets.append(line.lstrip()[2:])
        elif not line.strip():
            flush_para(); flush_bullets()
        elif bullets:
            bullets[-1] += " " + line.strip()
        else:
            buf.append(line.strip())
    flush_para(); flush_bullets()
    return "\n".join(out)


# --- the page ---------------------------------------------------------------

CSS = """/* Hallmark · form: {form} · register: {register} · form-key: {key} */
/* Hallmark · pre-emit critique: {critique} */

:root {{
  /* identity - carried verbatim from design/tokens.css, the palette this
     repository had already settled. The values are hex rather than OKLCH
     because the project's own design system outranks this skill. */
  --ink:   #1a1c23;
  --muted: #596270;
  --bg:    #e9ebee;
  --card:  #f8f9fb;
  --line:  #ccd2da;
  --edge:  #7a828c;
  --accent: #4c6ef5;
  /* --warn is a boundary colour here and never a text colour: measured
     3.02:1 on --card, which clears the 3:1 UI floor and fails the 4.5:1
     body floor. What is wrong is said in words; the rule only points. */
  --warn:  #d97706;

  --font-display: "Zen Kaku Gothic New", "Hiragino Sans", "Yu Gothic", sans-serif;
  --font-body: "Hiragino Sans", "Yu Gothic Medium", "Noto Sans JP", sans-serif;
  --font-mono: ui-monospace, "SF Mono", Menlo, monospace;

  --text-xs:   .8125rem;
  --text-sm:   .9375rem;
  --text-base: 1rem;
  --text-lg:   1.125rem;
  --text-xl:   1.375rem;
  --text-2xl:  1.75rem;
  --text-3xl:  2.25rem;

  --space-3xs: 4px;
  --space-2xs: 8px;
  --space-xs:  12px;
  --space-s:   16px;
  --space-m:   24px;
  --space-l:   32px;
  --space-xl:  48px;
  --space-2xl: 64px;
  --space-3xl: 80px;
  --space-4xl: 96px;
  --space-5xl: 128px;

  --radius-sm: 2px;
  --dur-fast: 120ms;
  --ease-standard: cubic-bezier(.2, 0, 0, 1);
  --z-sticky: 200;
}}

*, *::before, *::after {{ box-sizing: border-box; }}
html, body {{ overflow-x: clip; }}
body {{
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: var(--font-body);
  font-size: var(--text-base);
  line-height: 1.75;
  word-break: auto-phrase;
  padding-block-end: var(--space-4xl);
  -webkit-font-smoothing: antialiased;
}}
h1, h2, h3, h4 {{ font-style: normal; margin: 0; overflow-wrap: anywhere; min-width: 0; }}
p, ul {{ margin: 0; }}
code {{ font-family: var(--font-mono); font-size: .95em; color: inherit; }}

.wrap {{ max-width: 76rem; margin-inline: auto; padding-inline: clamp(1rem, 4vw, 3rem); }}

/* nav - N9 edge-aligned minimal. Two destinations only, so the space is the design. */
.nav {{
  display: flex; justify-content: space-between; align-items: center;
  gap: var(--space-s); padding-block: var(--space-m) var(--space-s);
  border-block-end: 1px solid var(--line);
}}
.nav__mark {{ font-family: var(--font-display); font-weight: 700; font-size: var(--text-base); letter-spacing: .01em; line-height: 1; white-space: nowrap; }}
.nav__count {{ font-family: var(--font-mono); font-size: var(--text-sm); color: var(--muted); font-variant-numeric: tabular-nums; line-height: 1; white-space: nowrap; }}

/* restore notice - a restored state is never silent */
.notice {{
  display: none; align-items: center; justify-content: space-between; gap: var(--space-s);
  margin-block-start: var(--space-s); padding: var(--space-2xs) var(--space-s);
  border: 1px solid var(--warn); background: var(--card); color: var(--ink);
  font-size: var(--text-sm);
}}
.notice[data-on="1"] {{ display: flex; }}

/* lede - H2 split diptych, typography only */
/* The lede is held short on purpose. The comparison IS this page, so a tall
   announcement above it makes the entry screen read as an announcement and its
   expansion rather than as a comparison - measured, first perception pass. */
.lede {{
  display: grid; grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
  gap: var(--space-l); align-items: start;
  padding-block: var(--space-m) var(--space-l);
}}
.lede__display {{
  font-family: var(--font-display); font-weight: 700;
  font-size: clamp(1.75rem, 2.6vw + .8rem, var(--text-3xl));
  line-height: 1.18; letter-spacing: -.01em;
}}
.lede__body {{ margin-block-start: var(--space-s); max-width: 58ch; color: var(--ink); }}
.gloss {{
  border-block-start: 1px solid var(--line); padding-block-start: var(--space-2xs);
  margin-block-end: var(--space-s); max-width: 74ch;
  font-size: var(--text-sm); color: var(--muted);
}}

/* Two columns, so the count block does not set the lede's height on its own. */
.facts {{
  margin: 0; font-variant-numeric: tabular-nums;
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: var(--space-m); border-block-start: 2px solid var(--edge);
}}
.facts__row {{
  display: flex; justify-content: space-between; align-items: baseline; gap: var(--space-2xs);
  padding-block: var(--space-3xs); border-block-end: 1px solid var(--line);
}}
.facts__k {{ font-size: var(--text-xs); color: var(--muted); }}
.facts__v {{ font-family: var(--font-mono); font-size: var(--text-base); font-weight: 700; line-height: 1.4; }}

/* the thirteen. No frame on any row: they are peers, and an identical frame
   on every peer carries zero grouping information. A hairline divides them. */
.rows {{ padding-block-end: var(--space-2xl); }}
.row {{ padding-block: var(--space-xl); }}
.row:first-child {{ padding-block-start: var(--space-s); }}
.row + .row {{ border-block-start: 1px solid var(--line); }}
.row__head {{ display: block; margin-block-end: var(--space-m); }}
.row__id {{
  font-family: var(--font-mono); font-size: var(--text-lg); font-weight: 700;
  line-height: 1.35; letter-spacing: -.01em; color: var(--ink);
}}
.row__meta {{ margin-block-start: var(--space-3xs); font-family: var(--font-mono); font-size: var(--text-xs); color: var(--muted); }}
.row__flag {{ margin-block-start: var(--space-2xs); font-size: var(--text-sm); color: var(--muted); max-width: 74ch; }}
.row__state {{ margin-block-start: var(--space-2xs); font-size: var(--text-sm); color: var(--muted); }}
.row[data-ruled="1"] .row__state {{ color: var(--ink); font-weight: 700; }}

/* the pair - equal spans on purpose. Weighting one half would pre-load the
   verdict the reader is here to give. */
.pair {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: var(--space-m) var(--space-xl); }}
.half {{ min-width: 0; }}
.half__label {{
  border-block-start: 2px solid var(--edge); padding-block-start: var(--space-2xs);
  font-family: var(--font-mono); font-size: var(--text-xs); font-weight: 500; color: var(--muted);
  line-height: 1.5; margin-block-end: var(--space-2xs);
}}
.half__title {{ font-size: var(--text-base); font-weight: 700; margin-block-end: var(--space-2xs); }}
.half__body {{ font-size: var(--text-sm); line-height: 1.8; max-width: 60ch; }}
.half__body > * + * {{ margin-block-start: var(--space-2xs); }}
.half__body ul {{ padding-inline-start: 1.2em; }}

/* verdict - a native radio group. The radios stay in normal flow at zero size
   so a label click cannot scroll-jump the page. */
.verdict {{ border: 0; padding: 0; margin: var(--space-m) 0 0; min-width: 0; }}
.verdict__legend {{ padding: 0; font-family: var(--font-mono); font-size: var(--text-xs); color: var(--muted); }}
.chips {{ display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2xs); margin-block-start: var(--space-2xs); }}
.chips input {{ position: static; width: 0; height: 0; opacity: 0; margin: 0; padding: 0; border: 0; appearance: none; }}
.chip {{
  display: inline-flex; align-items: center; min-height: 36px;
  padding-inline: var(--space-s); line-height: 1;
  border: 1px solid var(--edge); border-radius: var(--radius-sm);
  background: var(--card); color: var(--ink);
  font-size: var(--text-sm); white-space: nowrap; cursor: pointer;
  outline: 2px solid transparent; outline-offset: 2px;
  transition: background-color var(--dur-fast) var(--ease-standard),
              color var(--dur-fast) var(--ease-standard),
              border-color var(--dur-fast) var(--ease-standard);
}}
@media (hover: hover) {{ .chip:hover {{ background: var(--bg); }} }}
@media (pointer: coarse) {{ .chip {{ min-height: 48px; }} }}
.chip:active {{ background: var(--line); }}
.chips input:focus-visible + .chip {{ outline-color: var(--accent); }}
.chips input:checked + .chip {{ background: var(--ink); color: var(--card); border-color: var(--ink); }}
.chips input:disabled + .chip {{ opacity: .55; cursor: not-allowed; }}

/* emit - the one drawn surface on the page, and the one that must be found */
.emit {{
  border: 1px solid var(--edge); background: var(--card); color: var(--ink);
  padding: var(--space-l); margin-block-end: var(--space-2xl);
}}
.emit__head {{ font-family: var(--font-display); font-weight: 700; font-size: var(--text-xl); line-height: 1.3; }}
.emit__note {{ margin-block-start: var(--space-2xs); font-size: var(--text-sm); color: var(--muted); max-width: 68ch; }}
.field {{ margin-block-start: var(--space-m); max-width: 30rem; }}
.field__label {{ display: block; font-size: var(--text-sm); margin-block-end: var(--space-3xs); }}
.field__input {{
  display: block; width: 100%; height: 44px; padding-inline: var(--space-xs);
  border: 1px solid var(--edge); border-radius: var(--radius-sm);
  background: var(--card); color: var(--ink);
  font-family: var(--font-body); font-size: var(--text-sm); line-height: 1;
  outline: 2px solid transparent; outline-offset: 1px;
  transition: background-color var(--dur-fast) var(--ease-standard);
}}
@media (hover: hover) {{ .field__input:hover {{ background: var(--bg); }} }}
.field__input:focus-visible {{ outline-color: var(--accent); }}
.field__input:disabled {{ opacity: .55; cursor: not-allowed; }}
.field__help {{ display: block; min-height: 1lh; margin-block-start: var(--space-3xs); font-size: var(--text-sm); color: var(--muted); }}
.field__help[data-warn="1"] {{ color: var(--ink); }}
.field__input[aria-invalid="true"] {{ border-color: var(--warn); }}

.patch__label {{
  margin-block-start: var(--space-m); border-block-start: 2px solid var(--edge);
  padding-block-start: var(--space-2xs);
  font-family: var(--font-mono); font-size: var(--text-xs); color: var(--muted);
}}
.patch {{
  margin: var(--space-2xs) 0 0; padding: 0 0 var(--space-s);
  border-block-end: 1px solid var(--line);
  overflow-x: auto; font-family: var(--font-mono); font-size: var(--text-xs);
  line-height: 1.7; white-space: pre; color: var(--ink);
}}

.btn {{
  display: inline-flex; align-items: center; min-height: 44px;
  padding-inline: var(--space-s); line-height: 1;
  border: 1px solid var(--edge); border-radius: var(--radius-sm);
  background: var(--card); color: var(--ink);
  font-family: var(--font-body); font-size: var(--text-sm); white-space: nowrap; cursor: pointer;
  outline: 2px solid transparent; outline-offset: 2px;
  transition: background-color var(--dur-fast) var(--ease-standard);
}}
@media (hover: hover) {{ .btn:hover {{ background: var(--bg); }} }}
.btn:active {{ background: var(--line); }}
.btn:focus-visible {{ outline-color: var(--accent); }}
.btn:disabled {{ opacity: .55; cursor: not-allowed; }}
.btn--quiet {{ border-color: var(--line); min-height: 36px; }}

/* persistent bar - the count and the action stay reachable across every row */
.bar {{
  position: fixed; inset-inline: 0; inset-block-end: 0; z-index: var(--z-sticky);
  display: flex; align-items: center; justify-content: space-between; gap: var(--space-s);
  padding: var(--space-2xs) clamp(1rem, 4vw, 3rem);
  background: var(--card); border-block-start: 1px solid var(--edge);
}}
.bar__count {{ font-family: var(--font-mono); font-size: var(--text-sm); font-variant-numeric: tabular-nums; white-space: nowrap; line-height: 1; }}

.foot {{ border-block-start: 1px solid var(--line); padding-block: var(--space-m) var(--space-l); font-family: var(--font-mono); font-size: var(--text-xs); color: var(--muted); line-height: 1.9; }}

@media (max-width: 56rem) {{
  .lede {{ grid-template-columns: minmax(0, 1fr); gap: var(--space-m); }}
  .pair {{ grid-template-columns: minmax(0, 1fr); }}
}}
@media (max-width: 30rem) {{
  .facts {{ grid-template-columns: minmax(0, 1fr); }}
}}

@media (prefers-reduced-motion: reduce) {{
  * {{ transition-duration: 1ms !important; }}
}}
"""

JS = """
(() => {
  "use strict";
  const KEY = "hallmark.absorption.audit.v1";
  const TOTAL = %(total)d;
  const rows = Array.from(document.querySelectorAll(".row"));
  const patch = document.getElementById("patch");
  const who = document.getElementById("auditor");
  const help = document.getElementById("auditor-help");
  const copy = document.getElementById("copy");
  const counts = Array.from(document.querySelectorAll("[data-count]"));
  const notice = document.getElementById("notice");
  const noticeText = document.getElementById("notice-text");
  const state = {};

  const read = () => {
    try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; }
  };
  const write = () => {
    try { localStorage.setItem(KEY, JSON.stringify({ v: state, who: who.value })); } catch (e) {}
  };

  const build = () => {
    const ruled = Object.keys(state).filter((k) => state[k]);
    const name = who.value.trim();
    counts.forEach((el) => { el.textContent = ruled.length + " / " + TOTAL; });
    rows.forEach((row) => {
      const v = state[row.dataset.id];
      row.dataset.ruled = v ? "1" : "0";
      row.querySelector(".row__state").textContent =
        "裁定 " + (v ? row.querySelector('input[value="' + v + '"]').dataset.ja : "未");
    });
    const head = [
      "# absorption audit patch · " + ruled.length + " of " + TOTAL + " rows ruled",
      "# Not an append. Each block names the [[rule]] block in",
      "# design/absorption/ledger.toml whose id matches; add the three lines to",
      "# that block. A row whose audit_by equals its writer is not audited.",
    ];
    const body = ruled.sort().map((id) => [
      "",
      "[audit." + id + "]",
      'audit = "' + state[id] + '"',
      'audit_by = "' + name + '"',
      'audit_date = "%(built)s"',
    ].join("\\n"));
    patch.textContent = ruled.length ? head.concat(body).join("\\n") : head[0] + "\\n#\\n# まだ裁定がありません。";
    const blocked = !ruled.length || !name;
    copy.disabled = blocked;
    copy.setAttribute("aria-disabled", String(blocked));
    const missing = !name;
    help.dataset.warn = missing ? "1" : "0";
    who.setAttribute("aria-invalid", String(missing));
    help.textContent = missing
      ? "監査者名が空です。名前が入るまで断片は写せません。"
      : "各行の書き手は行に書いてあります。自分が書いた行は監査できません。";
  };

  rows.forEach((row) => {
    row.querySelectorAll('input[type="radio"]').forEach((input) => {
      input.addEventListener("change", () => {
        state[row.dataset.id] = input.value;
        write();
        build();
      });
    });
  });

  who.addEventListener("input", () => { write(); build(); });

  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(patch.textContent);
      copy.textContent = "コピー済み";
      setTimeout(() => { copy.textContent = "断片を写す"; }, 2500);
    } catch (e) {
      copy.textContent = "コピーできません";
      setTimeout(() => { copy.textContent = "断片を写す"; }, 2500);
    }
  });

  document.getElementById("discard").addEventListener("click", () => {
    Object.keys(state).forEach((k) => delete state[k]);
    rows.forEach((row) => row.querySelectorAll("input").forEach((i) => { i.checked = false; }));
    try { localStorage.removeItem(KEY); } catch (e) {}
    notice.dataset.on = "0";
    build();
  });

  const saved = read();
  const restored = saved.v ? Object.keys(saved.v).filter((k) => saved.v[k]) : [];
  if (restored.length) {
    restored.forEach((id) => {
      const row = document.querySelector('.row[data-id="' + CSS.escape(id) + '"]');
      if (!row) return;
      const input = row.querySelector('input[value="' + saved.v[id] + '"]');
      if (!input) return;
      input.checked = true;
      state[id] = saved.v[id];
    });
    if (saved.who) who.value = saved.who;
    noticeText.textContent = "前回の裁定 " + restored.length + " 件を復元しました。";
    notice.dataset.on = "1";
  }
  build();
})();
"""


def build_row(row: dict, shared: dict) -> str:
    rid = html.escape(row["id"])
    target = html.escape(row["target"])
    loc = f"{row['path']}:{row['line']}"
    note = html.escape(row["note"])
    kind = (
        "台帳が記録した引用"
        if row["disposition"] == "present"
        else "吸収の記録。上流の逐語ではありません"
    )
    flags = []
    if row.get("audit"):
        flags.append(
            f"既存の裁定 {html.escape(row['audit'])}"
            f"({html.escape(row.get('audit_by', ''))}, {html.escape(row.get('audit_date', ''))})。"
            "書き手と同じ名前なので、無効の疑いがあります。"
        )
    others = [o for o in shared.get(row["target"], []) if o != row["id"]]
    if others:
        joined = "、".join(html.escape(o) for o in others)
        flags.append(f"この一節は {joined} も同時に指しています。1つの一節が2つの上流規則を引き受けています。")
    flag_html = "".join(f'<p class="row__flag">{f}</p>' for f in flags)

    chips = []
    for value, ja in VERDICTS:
        cid = f"{rid}--{value}"
        chips.append(
            f'<input type="radio" id="{cid}" name="{rid}" value="{value}" data-ja="{ja}">'
            f'<label class="chip" for="{cid}">{ja}</label>'
        )

    return f"""<article class="row" data-id="{rid}" data-ruled="0">
  <header class="row__head">
    <h2 class="row__id">{rid}</h2>
    <p class="row__meta">{html.escape(row['disposition'])} · {html.escape(row['source'])} · {target}</p>
    <p class="row__meta">この行を書いたのは {html.escape(row.get('written_by', '不明'))}</p>
    {flag_html}
    <p class="row__state">裁定 未</p>
  </header>
  <div class="pair">
    <section class="half">
      <h3 class="half__label">上流 impeccable · {kind}</h3>
      <div class="half__body"><p>{note}</p></div>
    </section>
    <section class="half">
      <h3 class="half__label">hallmark · {html.escape(loc)}</h3>
      <div class="half__body">{render_markdown(row['text'])}</div>
    </section>
  </div>
  <fieldset class="verdict">
    <legend class="verdict__legend">右の一節は左の規則を覆っているか</legend>
    <div class="chips">{''.join(chips)}</div>
  </fieldset>
</article>"""


def main() -> int:
    rows, ledger = load_rows()
    total = len(rows)
    present = sum(1 for r in rows if r["disposition"] == "present")
    absorbed = total - present
    with_audit = sum(1 for r in rows if r.get("audit"))
    all_rules = len(ledger["rule"])
    all_files = len(ledger["file"])
    all_modules = len(ledger["module"])
    upstream = json.loads(UPSTREAM.read_text(encoding="utf-8"))

    shared: dict = {}
    for r in rows:
        shared.setdefault(r["target"], []).append(r["id"])

    facts = [
        ("裁定を待つ行", total),
        ("うち present", present),
        ("うち absorbed", absorbed),
        ("裁定を持つ行", with_audit),
        ("台帳の全 rule 行", all_rules),
        ("module / file 行", f"{all_modules} / {all_files}"),
    ]
    facts_html = "".join(
        f'<div class="facts__row"><span class="facts__k">{html.escape(k)}</span>'
        f'<span class="facts__v">{v}</span></div>'
        for k, v in facts
    )

    css = CSS.format(form=FORM, register=REGISTER, key=FORM_KEY, critique=CRITIQUE)
    js = JS % {"total": total, "built": BUILT}
    rows_html = "\n".join(build_row(r, shared) for r in rows)

    doc = f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>吸収監査 · impeccable から hallmark へ渡ったと言われている{total}行</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Zen+Kaku+Gothic+New:wght@500;700&display=swap">
<style>
{css}
</style>
</head>
<body>
<div class="wrap">
  <header class="nav">
    <span class="nav__mark">吸収監査</span>
    <span class="nav__count" data-count>0 / {total}</span>
  </header>

  <div class="notice" id="notice" data-on="0">
    <span id="notice-text"></span>
    <button type="button" class="btn btn--quiet" id="discard">破棄して最初から</button>
  </div>

  <section class="lede">
    <div>
      <h1 class="lede__display">id は一致した。意味はまだ誰も見ていない。</h1>
      <p class="lede__body">id が実在することは <code>check_absorption.py</code> が確かめます。指された一節が本当にその規則を言っているかは、誰も確かめていません ── 同じ検査は、人が読んで初めて誤りと分かった9行にも緑を返しました。</p>
    </div>
    <div class="facts">{facts_html}</div>
  </section>

  <p class="gloss">左半分は上流そのものではありません。impeccable の clone はこの木に残っておらず、残っているのは台帳の行を書いた者が写した引用と、<code>upstream.json</code> が持つファイルの sha256 だけです。逐語で確かめ直すには commit <code>{html.escape(upstream['commit'][:12])}</code> を取り直す必要があります。</p>

  <main class="rows">
{rows_html}
  </main>

  <section class="emit">
    <h2 class="emit__head">裁定を断片として持ち出す</h2>
    <p class="emit__note">この面は台帳に書き戻しません。書き戻すのは人です。下の断片は追記用ではなく、id が一致する <code>[[rule]]</code> ブロックに3行を入れるための指示です。</p>

    <div class="field">
      <label class="field__label" for="auditor">監査者</label>
      <input class="field__input" id="auditor" type="text" name="auditor" autocomplete="off"
             aria-invalid="true" aria-describedby="auditor-help" placeholder="grok-4.5 以外">
      <span class="field__help" id="auditor-help" data-warn="1">監査者名が空です。名前が入るまで断片は写せません。</span>
    </div>

    <p class="patch__label">audit patch</p>
    <pre class="patch" id="patch"></pre>
  </section>

  <footer class="foot">
    台帳 design/absorption/ledger.toml · 上流 {html.escape(upstream['repo'])}@{html.escape(upstream['commit'][:12])}<br>
    形 15 Split Studio (key {FORM_KEY}) · register {REGISTER} · 生成 build_audit_station.py · {BUILT}
  </footer>
</div>

<aside class="bar">
  <span class="bar__count" data-count>0 / {total}</span>
  <button type="button" class="btn" id="copy" disabled aria-disabled="true">断片を写す</button>
</aside>

<script>
{js}
</script>
</body>
</html>
"""
    OUT.write_text(doc, encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}  {total} rows  {len(doc)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
