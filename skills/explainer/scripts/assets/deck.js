// The deck's behaviour: part and section tabs, the figure of the section being read with its parts lit,
// tables moved to the right pane, the source dialog, shown original pages, and #<id> links to a section or
// sub-heading. Pages are written by explainer.py build; EXPL.outline, EXPL.figs and EXPL.sources come with them.
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = t => String(t).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
  window.EXPL = window.EXPL || {};
  // the right pane follows the section whose heading has scrolled above this many px below the top of the text column
  EXPL.TOGGLE = 120;

  function mk(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) if (attrs[k] != null) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  // a figure is the SVG drawio exported; each named part gets an outline over it, lit by a sub-heading's claims
  EXPL.fig = function (svg, spec) {
    if (!spec) {
      const t = mk("text", {x: 380, y: 250, "text-anchor": "middle", class: "note"}, svg);
      t.textContent = "図がまだない：explainer.py build で描く";
      return;
    }
    svg.setAttribute("aria-label", spec.label || "");
    const im = mk("image", {href: spec.img + "?v=" + (spec.v || ""), x: 0, y: 0, width: 760, height: 500,
      preserveAspectRatio: "xMidYMid meet"}, svg);
    svg.classList.add("pic");
    const pic = new Image();
    pic.onload = () => {
      svg.setAttribute("viewBox", `0 0 ${pic.naturalWidth} ${pic.naturalHeight}`);
      im.setAttribute("width", pic.naturalWidth); im.setAttribute("height", pic.naturalHeight);
    };
    pic.src = spec.img;
    for (const p of spec.parts || []) {
      const g = mk("g", {class: "op", "data-id": p.id}, svg);
      if (p.r) mk("rect", {x: p.r[0] - 4, y: p.r[1] - 4, width: p.r[2] + 8, height: p.r[3] + 8, rx: 8}, g);
      else if (p.d) mk("path", {d: p.d}, g);
    }
  };

  function lit(svg, ids) {
    if (!svg) return;
    svg.classList.toggle("lit", !!ids && ids.length > 0);
    for (const e of $$("[data-id]", svg)) e.classList.toggle("hl", !!ids && ids.includes(e.dataset.id));
  }

  EXPL.init = function () {
    const scr = $("section.scr"), left = $(".left", scr), figs = $$("svg.fg", scr);
    figs.forEach(svg => EXPL.fig(svg, (EXPL.figs || {})[svg.id]));

    // ---- title > parts > pages, from the outline ----
    const file = location.pathname.split("/").pop() || "index.html", flat = [];
    const outline = EXPL.outline || {parts: []};
    for (const pt of outline.parts) for (const h of pt.h2s) flat.push({...h, part: pt});
    const me = flat.findIndex(h => h.file === file);
    const tabs = document.createElement("nav");
    tabs.className = "h2s";
    tabs.setAttribute("aria-label", "部の一覧");
    tabs.innerHTML = outline.parts.map(pt => {
      const first = pt.h2s[0], lab = `<span class="n">${esc(pt.p)}</span>${esc(pt.t)}`;
      if (me >= 0 && flat[me].part === pt) return `<b aria-current="page" title="${esc(pt.name)}">${lab}</b>`;
      return first ? `<a href="${first.file}" title="${esc(pt.name)}">${lab}</a>` : `<span class="todo" title="${esc(pt.name)}">${lab}</span>`;
    }).join("");
    $("header.top h1").after(tabs);
    const n2 = me >= 0 ? flat[me].part.p + (flat[me].part.h2s.findIndex(h => h.file === file) + 1) : "";
    if (n2) $("header.top h2").dataset.n = n2;
    const prevPage = me > 0 ? flat[me - 1] : null, nextPage = me >= 0 && me < flat.length - 1 ? flat[me + 1] : null;
    $("#prev").disabled = !prevPage; $("#next").disabled = !nextPage;
    if (prevPage) { $("#prev").title = prevPage.q; $("#prev").onclick = () => (location.href = prevPage.file); }
    if (nextPage) { $("#next").title = nextPage.q; $("#next").onclick = () => (location.href = nextPage.file); }

    // ---- a source opens the cited places, quoted locally ----
    const dlg = document.createElement("dialog");
    dlg.className = "srcdlg";
    document.body.appendChild(dlg);
    dlg.addEventListener("click", ev => { if (ev.target === dlg || ev.target.closest("button.close")) dlg.close(); });
    document.addEventListener("click", ev => {
      const a = ev.target.closest && ev.target.closest("a.cite");
      if (!a) return;
      ev.preventDefault(); ev.stopPropagation();
      const s = (EXPL.sources || {})[a.dataset.src];
      let body = `<p class="none">原本の抜き出しがない。explainer.py build で作る。</p>`;
      if (s) body = (s.url ? `<p><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.url)}</a></p>` : "") +
        (s.text ? `<pre>${esc(s.text)}</pre>` : "");
      dlg.innerHTML = `<header><b>${esc(s ? s.title : a.textContent)}</b>${s && s.path ? `<code>${esc(s.path)}</code>` : ""}` +
        `<button class="close">閉じる</button></header><div class="body">${body}</div>`;
      dlg.showModal();
    }, true);
    // a shown original page opens at full size with the others of its sub-heading
    document.addEventListener("click", ev => {
      const t = ev.target.closest && ev.target.closest("figure.shot");
      if (!t) return;
      ev.preventDefault(); ev.stopPropagation();
      const all = $$("figure.shot", t.closest(".shots"));
      dlg.innerHTML = `<header><b>${esc($("img", t).alt)}</b><button class="close">閉じる</button></header><div class="body">` +
        all.map(f => `<figure><img src="${$("img", f).getAttribute("src")}" alt="${esc($("img", f).alt)}"><figcaption>${esc($("img", f).alt)}</figcaption></figure>`).join("") + "</div>";
      dlg.showModal();
      const i = all.indexOf(t);
      if (i > 0) $$("figure", dlg)[i].scrollIntoView({block: "start"});
    }, true);
    // an id beside a heading copies itself, to name the place in a chat
    document.addEventListener("click", ev => {
      const x = ev.target.closest && ev.target.closest(".xid");
      if (!x) return;
      ev.stopPropagation();
      try { navigator.clipboard.writeText(x.textContent); } catch (e) { /* no clipboard on file:// */ }
      history.replaceState(null, "", "#" + x.textContent);
    }, true);

    // ---- sheets fill in from EXPL.sheets ----
    for (const x of $$(".left div.xl-sheet", scr)) {
      const sh = (EXPL.sheets || {})[x.dataset.sheet];
      x.innerHTML = sh ? `<p class="xl-cap">${esc(sh.label || x.dataset.sheet)}</p><div class="xl-wrap">${sh.html}</div>`
        : `<p class="xl-cap">（表 ${esc(x.dataset.sheet)} がない）</p>`;
    }

    // ---- sections: tabs in the header; a table moves to the right pane above its section's figure ----
    const hs = $$("h3", left), beats = $$(".beat", left);
    const h3Of = e => hs.filter(h => h === e || h.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING).pop();
    const moved = [];
    for (const t of $$(".left table.cmp, .left div.xl-sheet", scr)) {
      const h = h3Of(t), f = h && document.getElementById(h.dataset.fig);
      if (f) { t.sec = h; f.before(t); moved.push(t); }
    }
    let svg = figs[0];
    const show = h => {
      const f = (h && document.getElementById(h.dataset.fig)) || figs[0];
      svg = f;
      figs.forEach(x => (x.style.display = x === f ? "" : "none"));
      moved.forEach(t => (t.style.display = t.sec === h ? "" : "none"));
      $(".fig", scr).classList.toggle("stack", moved.some(t => !t.style.display));
      $(".figcap", scr).textContent = (f && f.getAttribute("aria-label")) || "";
    };
    const h3s = document.createElement("nav");
    h3s.className = "h3s";
    h3s.setAttribute("aria-label", "このページの節");
    hs.forEach(h => {
      const b = document.createElement("button");
      b.title = h.textContent;
      b.innerHTML = `<span class="n">${esc(h.id)}</span>${esc(h.dataset.short || "")}`;
      b.onclick = () => { left.scrollTo({top: h.offsetTop - left.offsetTop - 8, behavior: "smooth"}); choose(h); };
      h3s.appendChild(b);
    });
    $("header.top").appendChild(h3s);
    const ids = e => (e && e.dataset.hl ? e.dataset.hl.split(" ").filter(Boolean) : []);
    let clickedAt = 0, shown = null;
    function choose(b, byScroll) {
      if (!byScroll) clickedAt = Date.now();
      shown = h3Of(b) || b;
      beats.forEach(x => x.classList.toggle("on", x === b));
      show(shown);
      lit(svg, ids(b));
      $$("button", h3s).forEach((x, j) => x.setAttribute("aria-current", String(hs[j] === shown)));
      $(".where").textContent = `${shown.id}　${shown.textContent.replace(shown.id, "")}`;
    }
    beats.forEach(b => b.addEventListener("click", () => choose(b)));
    for (const tr of $$("table.cmp tr[data-hl]", scr)) tr.addEventListener("click", () => lit(svg, ids(tr)));
    const mark = () => {
      const line = left.getBoundingClientRect().top + EXPL.TOGGLE;
      const cur = hs.filter(h => h.getBoundingClientRect().top < line).pop() || hs[0];
      if (cur && cur !== shown && Date.now() - clickedAt > 700) choose(cur, true);
    };
    left.addEventListener("scroll", mark, {passive: true});

    // ---- #<id> opens the page at that section or sub-heading ----
    const want = decodeURIComponent(location.hash.slice(1));
    const hit = want && document.getElementById(want);
    if (hit && left.contains(hit)) {
      choose(hit);
      setTimeout(() => left.scrollTo({top: hit.offsetTop - left.offsetTop - 8}), 0);
    } else if (hs.length) choose(hs[0], true);
  };
})();
