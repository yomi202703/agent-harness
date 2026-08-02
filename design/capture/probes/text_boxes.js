// Visible text rects, with what is needed to judge them against the pixels
// underneath. Returned to the runner as the probe result named "text-boxes"
// and consumed by contrast_pixels.py.
//
// Coordinates are CSS pixels relative to the viewport. The consumer multiplies
// by the state's dpr, because the PNG is in device pixels.
//
// Only elements inside the viewport are returned: the screenshot does not hold
// anything else, so a box outside it could not be measured against real pixels.
() => {
  const cssPath = (el) => {
    const parts = [];
    while (el && el.nodeType === 1 && parts.length < 6) {
      let part = el.tagName.toLowerCase();
      if (el.id) { parts.unshift(part + '#' + el.id); break; }
      const kin = el.parentNode
        ? Array.from(el.parentNode.children).filter(c => c.tagName === el.tagName)
        : [];
      if (kin.length > 1) part += ':nth-of-type(' + (kin.indexOf(el) + 1) + ')';
      parts.unshift(part);
      el = el.parentElement;
    }
    return parts.join(' > ');
  };

  const invisible = (el) => {
    for (let node = el; node; node = node.parentElement) {
      const style = getComputedStyle(node);
      if (style.visibility === 'hidden' || style.display === 'none') return true;
      if (parseFloat(style.opacity) === 0) return true;
    }
    return false;
  };

  const out = [];
  const seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    if (!node.nodeValue || !node.nodeValue.trim()) continue;
    const el = node.parentElement;
    if (!el || seen.has(el)) continue;
    seen.add(el);
    if (invisible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    if (r.bottom <= 0 || r.top >= window.innerHeight) continue;
    if (r.right <= 0 || r.left >= window.innerWidth) continue;
    const style = getComputedStyle(el);
    out.push({
      rect: [r.left, r.top, r.width, r.height],
      color: style.color,
      font_size: parseFloat(style.fontSize),
      weight: style.fontWeight,
      path: cssPath(el),
      text: node.nodeValue.trim().slice(0, 60)
    });
  }
  return out;
}
