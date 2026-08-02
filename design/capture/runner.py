#!/usr/bin/env python3
"""Playwright. The only module in this unit that imports it.

Two things here are observations rather than detections, and both were forced
by the page this was built against.

Scroll: an earlier draft detected window.lenis and called its scrollTo. That
cannot work. lenis.min.js takes the name window.lenis for version metadata
(window.lenis.version, window.lenis.horizontal), so the truthiness test always
passes, while the page's own instance stays a closure variable that never
reaches window. So the runner asks for a position, watches window.scrollY per
frame, and re-applies while the number keeps coming back wrong. That works
under Lenis, under ScrollTrigger's normalizeScroll, under Locomotive, and
under no library at all, because none of them are named anywhere in here.

Settle: an earlier draft waited a fixed 400ms. The page carries five values
that ease toward a target every frame at coefficients 0.055 to 0.065; 0.055
needs roughly 83 frames, about 1.4s at 60fps, to come within one per cent. A
fixed 400ms reliably captures the middle of the move. So the runner takes
successive masked screenshots and stops when two in a row agree inside the
comparison threshold, quiet_frames times. settle.timeout bounds how many
frames that loop can take; when the budget cannot hold quiet_frames + 1
screenshots, settled stays False for lack of comparisons, not because the
page was measured moving. This is the mechanism Playwright documents for
toHaveScreenshot, with a mask added.

Parallelism is off unless asked for. The page under test measures its own
first ninety frame intervals and permanently lowers its render resolution if
they are slow (assets/app.js:155-158), so the number of contexts running at
once changes the picture that comes out. Concurrency added for determinism
would take determinism away.
"""

import asyncio
import io
import pathlib
import platform
import time
import urllib.parse

from PIL import Image

import compare
import manifest

GL_RENDERER_JS = """() => {
  const c = document.createElement('canvas');
  const gl = c.getContext('webgl2') || c.getContext('webgl');
  if (!gl) return null;
  const info = gl.getExtension('WEBGL_debug_renderer_info');
  return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL)
              : gl.getParameter(gl.RENDERER);
}"""

MASK_RECTS_JS = """(selectors) => selectors.flatMap(sel =>
  Array.from(document.querySelectorAll(sel)).map(el => {
    const r = el.getBoundingClientRect();
    return [r.left, r.top, r.width, r.height];
  }))"""

SCROLL_JS = """async ([selector, offset, fraction]) => {
  const doc = document.documentElement;
  const max = Math.max(0, doc.scrollHeight - window.innerHeight);
  let target;
  if (selector === null) {
    target = fraction * max;
  } else {
    const el = document.querySelector(selector);
    if (!el) return {error: 'selector not found: ' + selector};
    const r = el.getBoundingClientRect();
    target = r.top + window.scrollY + (offset || 0) * r.height;
  }
  target = Math.min(Math.max(target, 0), max);
  const rAF = () => new Promise(r => requestAnimationFrame(r));
  let last = window.scrollY;
  for (let attempt = 1; attempt <= 3; attempt++) {
    window.scrollTo({top: target, behavior: 'instant'});
    let stable = 0;
    for (let f = 0; f < 180; f++) {
      await rAF();
      const y = window.scrollY;
      if (Math.abs(y - last) < 0.5) stable++; else stable = 0;
      last = y;
      if (stable >= 3) break;
    }
    if (Math.abs(last - target) <= 2) {
      return {target: target, y: last, attempts: attempt, converged: true};
    }
  }
  return {target: target, y: window.scrollY, attempts: 3, converged: false};
}"""


class LaunchError(RuntimeError):
    """Chromium could not be started. cli.py turns this into exit 2."""


def _page_url(state):
    url = pathlib.Path(state["page"]).resolve().as_uri()
    return f"{url}?{state['query']}" if state["query"] else url


def _scaled_rects(rects, dpr, size):
    out = []
    for x, y, w, h in rects:
        x0, y0 = int(x * dpr), int(y * dpr)
        x1, y1 = int((x + w) * dpr), int((y + h) * dpr)
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(size[0], x1), min(size[1], y1)
        if x1 > x0 and y1 > y0:
            out.append((x0, y0, x1 - x0, y1 - y0))
    return out


async def _wait_for(page, kinds):
    for kind in kinds:
        if kind == "fonts":
            await page.evaluate("() => document.fonts.ready.then(() => true)")
        else:
            await page.wait_for_load_state(kind)


async def _mask_rects(page, selectors, dpr, size):
    if not selectors:
        return []
    raw = await page.evaluate(MASK_RECTS_JS, selectors)
    return _scaled_rects(raw, dpr, size)


async def _settle(page, state):
    """Shoot until two successive masked frames agree, quiet_frames times.

    Returns (raw, elapsed_ms, settled, warning, comparisons). warning is None
    when settled; on timeout it names either a short budget (fewer comparisons
    than quiet_frames) or a page that kept differing (not settled).
    """
    timeout = state["settle"]["timeout"]
    needed = state["settle"]["quiet_frames"]
    threshold = state["compare"]["threshold"]
    max_ratio = state["compare"]["max_diff_ratio"]
    started = time.monotonic()
    previous, quiet, raw = None, 0, None
    comparisons = 0
    while True:
        raw = await page.screenshot()
        shot = Image.open(io.BytesIO(raw)).convert("RGB")
        rects = await _mask_rects(page, state["mask"], state["dpr"], shot.size)
        if previous is not None and previous.size == shot.size:
            _, share = await asyncio.to_thread(
                compare.ratio, previous, shot, threshold, rects)
            comparisons += 1
            quiet = quiet + 1 if share <= max_ratio else 0
            if quiet >= needed:
                return (raw, int((time.monotonic() - started) * 1000), True,
                        None, comparisons)
        previous = shot
        if (time.monotonic() - started) * 1000 >= timeout:
            elapsed = int((time.monotonic() - started) * 1000)
            if comparisons < needed:
                # quiet_frames K needs K comparisons, which needs K+1 shots.
                # Naming the shots rather than repeating K says what the budget
                # has to fit; "needs 3" beside "quiet_frames 3" says nothing.
                warning = (
                    f"settle budget too short: {comparisons} comparisons in "
                    f"{elapsed}ms, quiet_frames {needed} needs "
                    f"{needed + 1} screenshots")
            else:
                warning = "not settled"
            return raw, elapsed, False, warning, comparisons


def _blank_entry(state, error=None):
    """A captured-state skeleton. Used for per-state failures that never reach
    a finished entry, so the rest of the run still has a uniform shape."""
    return {"name": state["name"], "file": None, "sha256": None,
            "dpr": state["dpr"], "viewport": state["viewport"],
            "scroll_target": None, "scroll_actual": None,
            "settle_ms": None, "settle_frames": 0, "settled": False,
            "mask_rects": [],
            "probes": {}, "console": [], "warnings": [],
            "error": (str(error)[:400] if error is not None else None)}


async def _capture_one(browser, state, out_dir, assets):
    entry = _blank_entry(state)
    context = None
    try:
        context = await browser.new_context(
            viewport={"width": state["viewport"][0],
                      "height": state["viewport"][1]},
            device_scale_factor=state["dpr"])
        page = await context.new_page()
        page.on("console", lambda msg: entry["console"].append(msg.text)
                if msg.type == "error" else None)
        page.on("pageerror", lambda err: entry["console"].append(str(err)))
        page.on("request", lambda req: assets.add(req.url))

        await page.goto(_page_url(state), wait_until="load")
        await _wait_for(page, state["wait"])

        selector = state["scroll"] if isinstance(state["scroll"], str) else None
        fraction = 0.0 if selector else float(state["scroll"])
        moved = await page.evaluate(SCROLL_JS, [selector, state["offset"], fraction])
        if isinstance(moved, dict) and moved.get("error"):
            raise ValueError(moved["error"])
        entry["scroll_target"] = moved["target"]
        entry["scroll_actual"] = moved["y"]
        if not moved["converged"]:
            entry["warnings"].append("scroll not converged")

        raw, elapsed, settled, settle_warning, settle_frames = await _settle(
            page, state)
        entry["settle_ms"] = elapsed
        entry["settle_frames"] = settle_frames
        entry["settled"] = settled
        if settle_warning is not None:
            entry["warnings"].append(settle_warning)

        out_dir.mkdir(parents=True, exist_ok=True)
        png = out_dir / f"{state['name']}.png"
        png.write_bytes(raw)
        entry["file"] = png.name
        entry["sha256"] = manifest.sha256_file(png)

        # Recorded because --compare runs long after the browser is gone and
        # has no other way to know which regions were excluded. Without this
        # the canvas turns every state red, which masks exist to prevent.
        shot = Image.open(io.BytesIO(raw))
        entry["mask_rects"] = await _mask_rects(
            page, state["mask"], state["dpr"], shot.size)

        for probe in state["probes"]:
            source = pathlib.Path(probe["path"]).read_text(encoding="utf-8")
            try:
                entry["probes"][probe["name"]] = await page.evaluate(source)
            except Exception as exc:                     # one probe, not the state
                entry["probes"][probe["name"]] = {"error": str(exc)[:400]}
    except Exception as exc:
        entry["error"] = str(exc)[:400]
    finally:
        if context is not None:
            await context.close()
    return entry


async def _environment(browser, parallel):
    context = await browser.new_context()
    page = await context.new_page()
    try:
        renderer = await page.evaluate(GL_RENDERER_JS)
    except Exception:
        renderer = None
    await context.close()
    try:
        import importlib.metadata
        version = importlib.metadata.version("playwright")
    except Exception:
        version = "unknown"
    return {"playwright": version,
            "chromium": browser.version,
            "os": platform.platform(),
            "gl_renderer": renderer,
            "parallel": parallel}


def _hash_assets(urls):
    out = []
    for url in sorted(urls):
        if url.startswith("file://"):
            path = pathlib.Path(urllib.parse.unquote(urllib.parse.urlparse(url).path))
            out.append({"url": url,
                        "sha256": manifest.sha256_file(path) if path.is_file() else None})
        else:
            out.append({"url": url, "sha256": None})
    return out


async def _run(model, out_dir, parallel):
    from playwright.async_api import async_playwright

    async with async_playwright() as driver:
        try:
            browser = await driver.chromium.launch()
        except Exception as exc:
            raise LaunchError(
                f"could not launch chromium: {exc}. Run "
                f"design/capture/.venv/bin/playwright install chromium") from exc
        try:
            environment = await _environment(browser, parallel)
            assets = set()
            gate = asyncio.Semaphore(max(1, parallel))

            async def one(state):
                async with gate:
                    return await _capture_one(browser, state, out_dir, assets)

            # return_exceptions is defence in depth: _capture_one already
            # records per-state failures, but anything that still escapes must
            # degrade to one red entry rather than discard every sibling.
            raw = await asyncio.gather(*(one(s) for s in model["states"]),
                                       return_exceptions=True)
            captured = []
            for state, result in zip(model["states"], raw):
                if isinstance(result, Exception):
                    captured.append(_blank_entry(state, result))
                else:
                    captured.append(result)
        finally:
            await browser.close()
    return {"environment": environment, "captured": list(captured),
            "assets": _hash_assets(assets)}


def run(model, out_dir, parallel=1):
    """Capture every state. Never raises for one bad state: it records it."""
    return asyncio.run(_run(model, pathlib.Path(out_dir), max(1, int(parallel))))


def capture_after_fixed_wait(state, out_png, wait_ms):
    """A fixed wait, for the test that shows why the product does not have one.

    Not reachable from cli.py and not declarable in states.json. It exists so
    the test suite can show, in pixels, that a fixed 400ms lands in the middle
    of a move that observation waits out.
    """
    async def go():
        from playwright.async_api import async_playwright
        async with async_playwright() as driver:
            try:
                browser = await driver.chromium.launch()
            except Exception as exc:
                raise LaunchError(
                    f"could not launch chromium: {exc}. Run "
                    f"design/capture/.venv/bin/playwright install chromium") from exc
            try:
                context = await browser.new_context(
                    viewport={"width": state["viewport"][0],
                              "height": state["viewport"][1]},
                    device_scale_factor=state["dpr"])
                page = await context.new_page()
                await page.goto(_page_url(state), wait_until="load")
                await _wait_for(page, state["wait"])
                await page.wait_for_timeout(wait_ms)
                out = pathlib.Path(out_png)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(await page.screenshot())
                return out
            finally:
                await browser.close()
    return asyncio.run(go())
