# design/capture Implementation Plan

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Goal: build a CLI at `design/capture/` that screenshots a web page at declared states, measures inside it, and compares a run against a per-platform baseline, so that the two slow halves of visual iteration (looking and measuring) become one command.

Architecture: five layers with one responsibility each and no upward dependency. `states.py` reads and validates the declaration and knows nothing about browsers. `runner.py` is the only module that imports Playwright. `compare.py`, `sheet.py` and `manifest.py` never touch the web. `cli.py` wires them and owns the exit codes. `contrast_pixels.py` is the one shipped consumer, so the PNGs feed a check rather than ending at a human eye.

Tech Stack: Python 3.14, Pillow 12.2.0 (already installed), Playwright confined to `design/capture/.venv`, Chromium via `playwright install chromium`. Probes are plain JavaScript files evaluated in the page.

Source spec: `docs/superpowers/specs/2026-08-02-design-capture-design.md`.

## Global Constraints

Every task's requirements implicitly include this section.

- No existing file in this repository may be modified. `git diff --stat` over the whole plan must show additions only, and only under `design/capture/` and `design/tests/`. (Spec acceptance 15.)
- Playwright may be imported by `design/capture/runner.py` and by nothing else. `states.py`, `compare.py`, `sheet.py`, `manifest.py` and `contrast_pixels.py` must import successfully with no venv on the path. (Spec acceptance 16.)
- Tests run as `cd design && python3 -m unittest discover -s tests` and must stay green on a machine with no venv and no Chromium. Browser-dependent tests use `unittest.skipUnless`.
- numpy is NOT installed on this machine and must not be introduced. Per-pixel arithmetic goes through `PIL.ImageMath.lambda_eval`, which is C-speed.
- Pillow 12.2.0 has removed `ImageMath.eval`. Use `ImageMath.lambda_eval` only.
- Python version in use: 3.14.6.
- Tests follow the house pattern in `design/tests/test_absorption.py`: compute `ROOT = pathlib.Path(__file__).resolve().parents[2]`, insert `ROOT / "design" / "capture"` into `sys.path`, import the module by bare name.
- Code, docstrings and comments in English. Commit messages in English. No em-dash (`—`) anywhere, in code, comments, docs or commit messages. Use `──`, a plain hyphen, or a colon.
- YIQ constants, fixed and taken from pixelmatch v5.3.0 `index.js` (the version Playwright bundles), verified against the source on 2026-08-02:
  - `rgb2y(r,g,b) = r*0.29889531 + g*0.58662247 + b*0.11448223`
  - `rgb2i(r,g,b) = r*0.59597799 - g*0.27417610 - b*0.32180189`
  - `rgb2q(r,g,b) = r*0.21147017 - g*0.52261711 + b*0.31114694`
  - `delta = 0.5053*dy*dy + 0.299*di*di + 0.1957*dq*dq`
  - a pixel differs when `delta > 35215 * threshold * threshold`
- Default `threshold` is 0.2, which is Playwright's documented default for `toHaveScreenshot`. Default `max_diff_ratio` is 0.002, which is NOT a Playwright default (Playwright leaves `maxDiffPixelRatio` unset). Treat 0.002 as this unit's own untuned choice; the spec's "Playwright parity" wording covers `threshold` only.
- Exit codes, uniform across the CLI: 0 clean, 1 any state error or any comparison that is `fail` or `new`, 2 states.json validation failure or browser launch failure. A warning alone never makes the exit non-zero.

## Shape of the work

```structure
design/capture ── built bottom up. Nothing above depends on a layer that is not green yet

T1 states.py ────────> reads and validates states.json. No browser. No Pillow
│
T2 compare.py ───────> YIQ diff, mask painting, diff image. Pillow only
│  └─ used by T5's settle loop and by T7's --compare
T3 sheet.py ─────────> contact sheet, red tiles for dead states. Pillow only
│
T4 manifest.py ──────> the run record. The only basis for --replay and for T8
│
T5 venv + runner.py ─> Playwright. Fixtures land here. Skipped when the venv is absent
│  └─ imports compare (settle by observation) and nothing else from this unit
T6 probes/text_boxes.js ─> the in-page measurement. Runs under T5
│
T7 cli.py ───────────> arguments, orchestration, exit codes, --states / --compare / --replay
│
T8 contrast_pixels.py > manifest + text-boxes + PNG -> per-box WCAG verdicts
│
T9 the real page ────> 13 states against x-webdesign-lab. Acceptance 17
│
T10 decisions record > d-ah-20260802-011, STATUS and TODO
```

## File Structure

Created by this plan, all additive:

```
design/capture/
  README.md              how to build the venv, how to run, what each layer owns
  .gitignore             .venv/, runs/, baseline/, __pycache__/
  states.py              state model: load, resolve defaults, validate. Raises StateError
  compare.py             differing(), paint(), ratio(), compare_files(), write_diff()
  sheet.py               build() -> contact-sheet-N.png
  manifest.py            new_run_id(), write(), read(), sha256_file()
  runner.py              run(): Playwright, scroll by observation, settle by observation
  cli.py                 argument parsing, orchestration, exit codes
  contrast_pixels.py     the one shipped consumer of the PNGs
  probes/
    text_boxes.js        visible text rects, computed colour, font size, weight, CSS path
  examples/
    x-webdesign-lab.states.json   the 13-state declaration from Task 9

design/tests/
  test_capture_states.py
  test_capture_compare.py
  test_capture_sheet.py
  test_capture_manifest.py
  test_capture_runner.py         skipUnless(playwright importable)
  test_capture_cli.py            skipUnless(playwright importable)
  test_capture_contrast.py
  fixtures/capture/
    static.html      a still document, one hidden element, one zero-size element
    lagged.html      a colour that converges over ~800ms
    ticking.html     a canvas that never stops
    scrolled.html    smooth-scroll emulation that pulls scrollY back
    stuck.html       smooth-scroll emulation that never reaches the target
    missing.html     a plain page; the bad selector lives in the test's states.json
    contrast_pass.html   known-good text on background
    contrast_fail.html   known-bad text on background
```

---

### Task 1: states.py, the state model

Files:
- Create: `design/capture/states.py`
- Create: `design/capture/.gitignore`
- Test: `design/tests/test_capture_states.py`

Interfaces:
- Consumes: nothing.
- Produces:
  - `StateError(ValueError)`
  - `DEFAULTS: dict`
  - `probe_path(name: str, probes_dir: Path) -> Path` ── `"text-boxes"` maps to `probes_dir/"text_boxes.js"`, one to one, kebab to snake, no other rule
  - `load(states_path, probes_dir=None) -> dict` with keys `root: Path`, `states_path: Path`, `probes_dir: Path`, `states: list[dict]`
  - each resolved state dict has keys: `name: str`, `page: Path`, `scroll: float|str`, `offset: float|None`, `viewport: [int,int]`, `dpr: float`, `wait: list[str]`, `settle: {"timeout": int, "quiet_frames": int}`, `compare: {"threshold": float, "max_diff_ratio": float}`, `query: str`, `mask: list[str]`, `probes: list[{"name": str, "path": Path}]`

- [ ] Step 1: Write the failing test

Create `design/tests/test_capture_states.py`:

```python
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "capture"))
from states import DEFAULTS, StateError, load, probe_path  # noqa: E402


def _tree(states, page_names=("page.html",), probes=("text_boxes.js",)):
    """Write a throwaway states.json next to real page and probe files."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    for name in page_names:
        (tmp / name).write_text("<!doctype html><title>t</title>", encoding="utf-8")
    probes_dir = tmp / "probes"
    probes_dir.mkdir()
    for name in probes:
        (probes_dir / name).write_text("() => 1", encoding="utf-8")
    path = tmp / "states.json"
    path.write_text(json.dumps(states), encoding="utf-8")
    return path, probes_dir


MINIMAL = {"page": "page.html", "states": [{"name": "hero", "scroll": 0.0}]}


class ProbeNameTest(unittest.TestCase):
    def test_kebab_becomes_snake(self):
        self.assertEqual(probe_path("text-boxes", pathlib.Path("/p")).name, "text_boxes.js")

    def test_a_name_with_no_hyphen_is_unchanged(self):
        self.assertEqual(probe_path("boxes", pathlib.Path("/p")).name, "boxes.js")


class LoadTest(unittest.TestCase):
    def test_a_minimal_file_resolves_every_default(self):
        path, probes = _tree(MINIMAL)
        model = load(path, probes)
        state = model["states"][0]
        self.assertEqual(state["name"], "hero")
        self.assertEqual(state["viewport"], DEFAULTS["viewport"])
        self.assertEqual(state["dpr"], DEFAULTS["dpr"])
        self.assertEqual(state["settle"], DEFAULTS["settle"])
        self.assertEqual(state["compare"], DEFAULTS["compare"])
        self.assertEqual(state["mask"], [])
        self.assertEqual(state["probes"], [])
        self.assertTrue(state["page"].is_file())

    def test_a_state_overrides_one_default_and_inherits_the_rest(self):
        doc = {"page": "page.html", "defaults": {"dpr": 1},
               "states": [{"name": "a", "viewport": [390, 844]}]}
        path, probes = _tree(doc)
        state = load(path, probes)["states"][0]
        self.assertEqual(state["viewport"], [390, 844])
        self.assertEqual(state["dpr"], 1)
        self.assertEqual(state["settle"], DEFAULTS["settle"])

    def test_a_state_may_override_the_page(self):
        doc = {"page": "page.html",
               "states": [{"name": "a"}, {"name": "b", "page": "lab.html"}]}
        path, probes = _tree(doc, page_names=("page.html", "lab.html"))
        states = load(path, probes)["states"]
        self.assertEqual(states[0]["page"].name, "page.html")
        self.assertEqual(states[1]["page"].name, "lab.html")

    def test_a_leading_question_mark_is_stripped_from_query(self):
        doc = {"page": "page.html", "states": [{"name": "a", "query": "?ch=0.4"}]}
        path, probes = _tree(doc)
        self.assertEqual(load(path, probes)["states"][0]["query"], "ch=0.4")

    def test_a_declared_probe_resolves_to_its_file(self):
        doc = {"page": "page.html", "states": [{"name": "a", "probes": ["text-boxes"]}]}
        path, probes = _tree(doc)
        probe = load(path, probes)["states"][0]["probes"][0]
        self.assertEqual(probe["name"], "text-boxes")
        self.assertTrue(probe["path"].is_file())


class RejectionTest(unittest.TestCase):
    def _rejects(self, doc, fragment, **tree):
        path, probes = _tree(doc, **tree)
        with self.assertRaises(StateError) as caught:
            load(path, probes)
        self.assertIn(fragment, str(caught.exception))

    def test_a_duplicate_name_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a"}, {"name": "a"}]}, "duplicate")

    def test_an_empty_name_is_rejected(self):
        self._rejects({"page": "page.html", "states": [{"name": ""}]}, "name")

    def test_a_name_with_a_path_separator_is_rejected(self):
        self._rejects({"page": "page.html", "states": [{"name": "a/b"}]}, "name")

    def test_a_scroll_fraction_above_one_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "scroll": 1.5}]}, "0.0..1.0")

    def test_a_scroll_fraction_below_zero_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "scroll": -0.1}]}, "0.0..1.0")

    def test_an_unknown_probe_name_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "probes": ["no-such"]}]}, "no probe named")

    def test_an_empty_mask_selector_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "mask": [""]}]}, "mask")

    def test_a_missing_page_is_rejected(self):
        self._rejects({"page": "gone.html", "states": [{"name": "a"}]}, "page not found")

    def test_an_offset_without_a_selector_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "scroll": 0.5, "offset": 0.5}]}, "offset")

    def test_an_unknown_state_key_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "freeze": 3.0}]}, "unknown keys")

    def test_an_empty_states_array_is_rejected(self):
        self._rejects({"page": "page.html", "states": []}, "non-empty")

    def test_broken_json_is_rejected(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        path = tmp / "states.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(StateError):
            load(path, tmp)


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: Run the test to verify it fails

Run: `cd design && python3 -m unittest tests.test_capture_states -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'states'`

- [ ] Step 3: Write the implementation

Create `design/capture/states.py`:

```python
#!/usr/bin/env python3
"""The state model: read states.json, resolve defaults, validate.

This layer knows nothing about browsers, and that is the point. Everything it
rejects is rejected before Chromium is launched, so an invalid declaration
costs nothing. runner.py consumes what load() returns and never re-reads the
file, which is what keeps the browser layer free of parsing.
"""

import json
import pathlib
import re

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

DEFAULTS = {
    "viewport": [1440, 900],
    "dpr": 2,
    "wait": ["fonts", "networkidle"],
    "settle": {"timeout": 6000, "quiet_frames": 3},
    "compare": {"threshold": 0.2, "max_diff_ratio": 0.002},
}

TOP_KEYS = {"page", "defaults", "states"}
OVERRIDABLE = {"viewport", "dpr", "wait", "settle", "compare"}
STATE_KEYS = OVERRIDABLE | {"name", "page", "scroll", "offset", "query", "mask", "probes"}
WAIT_KINDS = {"fonts", "networkidle", "load", "domcontentloaded"}


class StateError(ValueError):
    """states.json is not usable. cli.py turns this into exit 2."""


def probe_path(name, probes_dir):
    """Kebab to snake, one to one. There is no other resolution rule."""
    return pathlib.Path(probes_dir) / (name.replace("-", "_") + ".js")


def _require(condition, message):
    if not condition:
        raise StateError(message)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _merge(base, override):
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _check_viewport(value, where):
    _require(isinstance(value, list) and len(value) == 2,
             f"{where}: viewport must be [width, height], got {value!r}")
    for n in value:
        _require(isinstance(n, int) and not isinstance(n, bool) and n > 0,
                 f"{where}: viewport entries must be positive integers, got {value!r}")


def _check_dpr(value, where):
    _require(_is_number(value) and value > 0,
             f"{where}: dpr must be a positive number, got {value!r}")


def _check_wait(value, where):
    _require(isinstance(value, list), f"{where}: wait must be an array")
    unknown = [w for w in value if w not in WAIT_KINDS]
    _require(not unknown,
             f"{where}: unknown wait kinds {unknown}, known are {sorted(WAIT_KINDS)}")


def _check_settle(value, where):
    _require(isinstance(value, dict),
             f"{where}: settle must be an object with timeout and quiet_frames")
    unknown = set(value) - {"timeout", "quiet_frames"}
    _require(not unknown, f"{where}: settle has unknown keys {sorted(unknown)}")
    _require(isinstance(value.get("timeout"), int) and value["timeout"] > 0,
             f"{where}: settle.timeout must be a positive integer of milliseconds")
    _require(isinstance(value.get("quiet_frames"), int) and value["quiet_frames"] >= 1,
             f"{where}: settle.quiet_frames must be an integer of at least 1")


def _check_compare(value, where):
    _require(isinstance(value, dict),
             f"{where}: compare must be an object with threshold and max_diff_ratio")
    unknown = set(value) - {"threshold", "max_diff_ratio"}
    _require(not unknown, f"{where}: compare has unknown keys {sorted(unknown)}")
    for key in ("threshold", "max_diff_ratio"):
        n = value.get(key)
        _require(_is_number(n) and 0.0 <= n <= 1.0,
                 f"{where}: compare.{key} must be within 0.0..1.0, got {n!r}")


def load(states_path, probes_dir=None):
    """Read, resolve and validate. Raises StateError on anything unusable."""
    states_path = pathlib.Path(states_path).resolve()
    _require(states_path.is_file(), f"states file not found: {states_path}")
    try:
        raw = json.loads(states_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StateError(f"{states_path}: not valid JSON: {exc}") from exc

    _require(isinstance(raw, dict), f"{states_path}: the top level must be an object")
    unknown = set(raw) - TOP_KEYS
    _require(not unknown, f"{states_path}: unknown top-level keys {sorted(unknown)}")

    root = states_path.parent
    probes_dir = (pathlib.Path(probes_dir) if probes_dir
                  else pathlib.Path(__file__).resolve().parent / "probes")

    given_defaults = raw.get("defaults", {})
    _require(isinstance(given_defaults, dict), f"{states_path}: defaults must be an object")
    unknown = set(given_defaults) - set(DEFAULTS)
    _require(not unknown, f"defaults: unknown keys {sorted(unknown)}")
    defaults = _merge(DEFAULTS, given_defaults)
    _check_viewport(defaults["viewport"], "defaults")
    _check_dpr(defaults["dpr"], "defaults")
    _check_wait(defaults["wait"], "defaults")
    _check_settle(defaults["settle"], "defaults")
    _check_compare(defaults["compare"], "defaults")

    entries = raw.get("states")
    _require(isinstance(entries, list) and entries,
             f"{states_path}: states must be a non-empty array")

    seen = set()
    resolved = []
    for index, entry in enumerate(entries):
        where = f"state {index}"
        _require(isinstance(entry, dict), f"{where}: must be an object")
        unknown = set(entry) - STATE_KEYS
        _require(not unknown, f"{where}: unknown keys {sorted(unknown)}")

        name = entry.get("name")
        _require(isinstance(name, str) and NAME_RE.match(name),
                 f"{where}: name must match {NAME_RE.pattern}, got {name!r}")
        _require(name not in seen, f"duplicate state name {name!r}")
        seen.add(name)
        where = f"state {name!r}"

        page_rel = entry.get("page", raw.get("page"))
        _require(isinstance(page_rel, str) and page_rel,
                 f"{where}: no page, and no top-level page to fall back to")
        page = (root / page_rel).resolve()
        _require(page.is_file(), f"{where}: page not found: {page}")

        merged = _merge(defaults, {k: v for k, v in entry.items() if k in OVERRIDABLE})
        _check_viewport(merged["viewport"], where)
        _check_dpr(merged["dpr"], where)
        _check_wait(merged["wait"], where)
        _check_settle(merged["settle"], where)
        _check_compare(merged["compare"], where)

        scroll = entry.get("scroll", 0.0)
        if isinstance(scroll, str):
            _require(scroll.strip(), f"{where}: scroll selector is empty")
        else:
            _require(_is_number(scroll),
                     f"{where}: scroll must be a number 0..1 or a CSS selector, got {scroll!r}")
            _require(0.0 <= scroll <= 1.0,
                     f"{where}: scroll fraction must be within 0.0..1.0, got {scroll}")

        offset = entry.get("offset")
        if offset is not None:
            _require(isinstance(scroll, str),
                     f"{where}: offset needs a selector scroll, not a fraction")
            _require(_is_number(offset) and 0.0 <= offset <= 1.0,
                     f"{where}: offset must be within 0.0..1.0, got {offset!r}")

        query = entry.get("query", "")
        _require(isinstance(query, str), f"{where}: query must be a string")
        query = query.lstrip("?")

        mask = entry.get("mask", [])
        _require(isinstance(mask, list), f"{where}: mask must be an array of selectors")
        for selector in mask:
            _require(isinstance(selector, str) and selector.strip(),
                     f"{where}: mask entries must be non-empty selectors, got {selector!r}")

        names = entry.get("probes", [])
        _require(isinstance(names, list), f"{where}: probes must be an array of names")
        probes = []
        for probe_name in names:
            _require(isinstance(probe_name, str) and probe_name.strip(),
                     f"{where}: probe names must be non-empty strings")
            path = probe_path(probe_name, probes_dir)
            _require(path.is_file(),
                     f"{where}: no probe named {probe_name!r} (looked for {path})")
            probes.append({"name": probe_name, "path": path})

        resolved.append({
            "name": name, "page": page, "scroll": scroll, "offset": offset,
            "viewport": merged["viewport"], "dpr": merged["dpr"],
            "wait": merged["wait"], "settle": merged["settle"],
            "compare": merged["compare"], "query": query,
            "mask": mask, "probes": probes,
        })

    return {"root": root, "states_path": states_path,
            "probes_dir": probes_dir, "states": resolved}
```

Create `design/capture/.gitignore`:

```
.venv/
runs/
baseline/
__pycache__/
```

- [ ] Step 4: Run the test to verify it passes

Run: `cd design && python3 -m unittest tests.test_capture_states -v`
Expected: PASS, all tests OK

- [ ] Step 5: Run the whole design suite to confirm nothing else moved

Run: `cd design && python3 -m unittest discover -s tests`
Expected: OK, test count is 78 plus the new tests

- [ ] Step 6: Commit

```bash
git add design/capture/states.py design/capture/.gitignore design/tests/test_capture_states.py
git commit -m "Add the capture state model

states.py reads states.json, resolves defaults per state, and validates
before any browser exists. Everything it rejects costs no browser launch:
duplicate or unusable names, a scroll fraction outside 0..1, an offset with
no selector, an unknown probe name, an empty mask selector, a page that is
not on disk, and any unknown key.

Probe names resolve kebab to snake, one to one, and there is no other rule."
```

---

### Task 2: compare.py, the thresholded pixel diff

Files:
- Create: `design/capture/compare.py`
- Test: `design/tests/test_capture_compare.py`

Interfaces:
- Consumes: nothing from earlier tasks.
- Produces:
  - `MAX_YIQ_DELTA = 35215.0`, `MASK_FILL = (255, 0, 255)`
  - `differing(img_a, img_b, threshold) -> PIL.Image` in mode `"L"`, 255 where the pixels differ
  - `paint(img, rects, fill=MASK_FILL) -> PIL.Image` ── returns a copy with each `[x, y, w, h]` filled
  - `ratio(img_a, img_b, threshold, rects=()) -> (int, float)` ── differing pixel count and its share of the image. This is what `runner.py` calls per settle frame.
  - `compare_files(baseline_path, actual_path, threshold, max_diff_ratio, rects=(), diff_path=None) -> dict` with keys `verdict` in `{"pass", "fail"}`, `reason`, `diff_pixels`, `diff_ratio`, `diff`
  - `write_diff(img_new, mask, out_path) -> Path`

- [ ] Step 1: Write the failing test

Create `design/tests/test_capture_compare.py`:

```python
import pathlib
import sys
import tempfile
import unittest

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "capture"))
import compare  # noqa: E402

W, H = 200, 100


def _flat(colour=(11, 11, 12)):
    return Image.new("RGB", (W, H), colour)


def _with_block(colour, box, fill):
    img = _flat(colour)
    x, y, w, h = box
    img.paste(Image.new("RGB", (w, h), fill), (x, y))
    return img


class DifferingTest(unittest.TestCase):
    def test_identical_images_differ_nowhere(self):
        a = _flat()
        self.assertEqual(sum(compare.differing(a, a.copy(), 0.2).histogram()[1:]), 0)

    def test_one_loud_pixel_is_counted_once(self):
        a = _flat()
        b = a.copy()
        b.putpixel((5, 5), (255, 0, 0))
        self.assertEqual(sum(compare.differing(a, b, 0.2).histogram()[1:]), 1)

    def test_a_block_is_counted_by_area(self):
        a = _flat()
        b = _with_block((11, 11, 12), (10, 10, 20, 10), (200, 180, 20))
        self.assertEqual(sum(compare.differing(a, b, 0.2).histogram()[1:]), 200)

    def test_a_quiet_difference_is_below_the_default_threshold(self):
        a = _flat((100, 100, 100))
        b = _flat((101, 100, 100))
        self.assertEqual(sum(compare.differing(a, b, 0.2).histogram()[1:]), 0)

    def test_the_same_quiet_difference_is_visible_at_a_strict_threshold(self):
        a = _flat((100, 100, 100))
        b = _flat((101, 100, 100))
        self.assertEqual(sum(compare.differing(a, b, 0.0).histogram()[1:]), W * H)

    def test_a_size_mismatch_raises(self):
        with self.assertRaises(ValueError):
            compare.differing(_flat(), Image.new("RGB", (10, 10)), 0.2)


class RatioTest(unittest.TestCase):
    def test_a_mask_hides_a_difference_inside_it(self):
        a = _flat()
        b = _with_block((11, 11, 12), (10, 10, 40, 40), (200, 180, 20))
        count, share = compare.ratio(a, b, 0.2, rects=[(0, 0, 60, 60)])
        self.assertEqual(count, 0)
        self.assertEqual(share, 0.0)

    def test_a_mask_does_not_hide_a_difference_outside_it(self):
        a = _flat()
        b = _with_block((11, 11, 12), (100, 10, 40, 40), (200, 180, 20))
        count, _ = compare.ratio(a, b, 0.2, rects=[(0, 0, 60, 60)])
        self.assertEqual(count, 1600)


class CompareFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def _save(self, img, name):
        path = self.tmp / name
        img.save(path)
        return path

    def test_the_same_image_passes(self):
        path = self._save(_flat(), "a.png")
        result = compare.compare_files(path, path, 0.2, 0.002)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["diff_pixels"], 0)

    def test_one_changed_pixel_passes_at_the_default_ratio(self):
        a = _flat()
        b = a.copy()
        b.putpixel((5, 5), (255, 0, 0))
        result = compare.compare_files(self._save(a, "a.png"), self._save(b, "b.png"),
                                       0.2, 0.002)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["diff_pixels"], 1)

    def test_one_changed_pixel_fails_when_the_ratio_is_zero(self):
        a = _flat()
        b = a.copy()
        b.putpixel((5, 5), (255, 0, 0))
        result = compare.compare_files(self._save(a, "a.png"), self._save(b, "b.png"),
                                       0.2, 0.0)
        self.assertEqual(result["verdict"], "fail")

    def test_a_failing_comparison_writes_a_diff_image(self):
        a = _flat()
        b = _with_block((11, 11, 12), (10, 10, 40, 40), (200, 180, 20))
        out = self.tmp / "diff" / "state.png"
        result = compare.compare_files(self._save(a, "a.png"), self._save(b, "b.png"),
                                       0.2, 0.002, diff_path=out)
        self.assertEqual(result["verdict"], "fail")
        self.assertTrue(out.is_file())
        diff = Image.open(out).convert("RGB")
        self.assertEqual(diff.getpixel((20, 20)), (255, 0, 0))
        self.assertNotEqual(diff.getpixel((150, 80)), (255, 0, 0))

    def test_a_size_mismatch_fails_with_a_named_reason(self):
        a = self._save(_flat(), "a.png")
        b = self._save(Image.new("RGB", (10, 10), (0, 0, 0)), "b.png")
        result = compare.compare_files(a, b, 0.2, 0.002)
        self.assertEqual(result["verdict"], "fail")
        self.assertIn("size", result["reason"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: Run the test to verify it fails

Run: `cd design && python3 -m unittest tests.test_capture_compare -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'compare'`

- [ ] Step 3: Write the implementation

Create `design/capture/compare.py`:

```python
#!/usr/bin/env python3
"""Thresholded pixel comparison. sha256 equality appears nowhere in here.

Exact equality is the wrong instrument for a rendered page: a Chromium point
release turns every state red at once, and a check that has gone red once stops
being read. So a pixel counts as different only when its YIQ distance clears a
threshold, and a state fails only when the share of such pixels clears a second
one.

The constants are pixelmatch v5.3.0's, which is the version Playwright bundles
behind toHaveScreenshot. Playwright's documented default threshold is 0.2.

The arithmetic runs through ImageMath.lambda_eval rather than a Python loop
because a 2880x1800 frame is 5.2 million pixels and the settle loop in
runner.py compares one of those per frame. Measured at 0.19s per comparison on
this machine. numpy is deliberately not used: nothing else in design/ needs it.
"""

import pathlib

from PIL import Image, ImageDraw, ImageMath

MAX_YIQ_DELTA = 35215.0
MASK_FILL = (255, 0, 255)


def differing(img_a, img_b, threshold):
    """An "L" image, 255 where the two differ by more than threshold in YIQ."""
    if img_a.size != img_b.size:
        raise ValueError(f"size mismatch: {img_a.size} vs {img_b.size}")
    limit = MAX_YIQ_DELTA * threshold * threshold
    r1, g1, b1 = img_a.convert("RGB").split()
    r2, g2, b2 = img_b.convert("RGB").split()

    def expression(env):
        as_float = env["float"]

        def yiq(r, g, b):
            r, g, b = as_float(r), as_float(g), as_float(b)
            return (r * 0.29889531 + g * 0.58662247 + b * 0.11448223,
                    r * 0.59597799 - g * 0.27417610 - b * 0.32180189,
                    r * 0.21147017 - g * 0.52261711 + b * 0.31114694)

        y1, i1, q1 = yiq(env["r1"], env["g1"], env["b1"])
        y2, i2, q2 = yiq(env["r2"], env["g2"], env["b2"])
        dy, di, dq = y1 - y2, i1 - i2, q1 - q2
        # Scale by 255 so convert("L") yields a paste-ready mask (0 or 255).
        # Unscaled, the comparison returns 0.0/1.0 on Pillow 12 and the L
        # convert keeps 1, which paste treats as nearly transparent. The scale
        # stays inside the expression so the settle path is one C pass.
        return ((0.5053 * dy * dy + 0.299 * di * di + 0.1957 * dq * dq) > limit) * 255

    out = ImageMath.lambda_eval(expression, r1=r1, g1=g1, b1=b1, r2=r2, g2=g2, b2=b2)
    return out.convert("L")


def paint(img, rects, fill=MASK_FILL):
    """Fill each [x, y, w, h] with one flat colour, on a copy.

    Both sides of a comparison get the same fill, so whatever is under a mask
    cannot reach the verdict. This is how a canvas whose clock never stops is
    kept from turning every state red.
    """
    if not rects:
        return img
    out = img.copy()
    draw = ImageDraw.Draw(out)
    for x, y, w, h in rects:
        if w <= 0 or h <= 0:
            continue
        draw.rectangle([x, y, x + w - 1, y + h - 1], fill=fill)
    return out


def ratio(img_a, img_b, threshold, rects=()):
    """(count, share) of differing pixels. runner.py calls this per settle frame."""
    mask = differing(paint(img_a, rects), paint(img_b, rects), threshold)
    count = sum(mask.histogram()[1:])
    total = mask.size[0] * mask.size[1]
    return count, (count / total if total else 0.0)


def write_diff(img_new, mask, out_path):
    """Dim the new frame and paint the differing pixels solid red."""
    base = img_new.convert("RGB").point(lambda v: v // 4)
    base.paste(Image.new("RGB", base.size, (255, 0, 0)), (0, 0), mask)
    out_path = pathlib.Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.save(out_path)
    return out_path


def compare_files(baseline_path, actual_path, threshold, max_diff_ratio,
                  rects=(), diff_path=None):
    """Compare two PNGs on disk. Never raises on a mismatch: it reports one."""
    a = Image.open(baseline_path).convert("RGB")
    b = Image.open(actual_path).convert("RGB")
    if a.size != b.size:
        return {"verdict": "fail", "reason": f"size {a.size} vs {b.size}",
                "diff_pixels": b.size[0] * b.size[1], "diff_ratio": 1.0, "diff": None}
    mask = differing(paint(a, rects), paint(b, rects), threshold)
    count = sum(mask.histogram()[1:])
    total = b.size[0] * b.size[1]
    share = count / total if total else 0.0
    verdict = "pass" if share <= max_diff_ratio else "fail"
    written = None
    if verdict == "fail" and diff_path is not None:
        written = str(write_diff(b, mask, diff_path))
    return {"verdict": verdict, "reason": None, "diff_pixels": count,
            "diff_ratio": share, "diff": written}
```

- [ ] Step 4: Run the test to verify it passes

Run: `cd design && python3 -m unittest tests.test_capture_compare -v`
Expected: PASS

- [ ] Step 5: Commit

```bash
git add design/capture/compare.py design/tests/test_capture_compare.py
git commit -m "Add the thresholded pixel comparison

Pixels differ when their YIQ distance clears a threshold; a state fails when
the share of such pixels clears a second one. Constants are pixelmatch
v5.3.0's, which is what Playwright bundles. Exact sha256 equality is not used
anywhere: one Chromium point release would turn every state red at once, and
a check that has gone red once stops being read.

Masked regions are filled with one flat colour on both sides before the
comparison, which is what keeps a canvas with a running clock from failing
every state.

The arithmetic goes through ImageMath.lambda_eval, 0.19s for a 2880x1800
frame. A Python loop would be unusable in the settle loop, and numpy is not
installed on this fleet."
```

---

### Task 3: sheet.py, the contact sheet

Files:
- Create: `design/capture/sheet.py`
- Test: `design/tests/test_capture_sheet.py`

Interfaces:
- Consumes: nothing.
- Produces:
  - `TILE_W = 480`, `TILE_H = 300`, `COLS = 4`, `PER_SHEET = 16`
  - `build(tiles, out_dir, prefix="contact-sheet") -> list[Path]`
  - a tile is `{"name": str, "png": Path|None, "error": str|None, "warnings": list[str]}`
  - files are always numbered: `contact-sheet-1.png`, `contact-sheet-2.png`. This is a deliberate small deviation from the spec's single `contact-sheet.png`, forced by the split at 16, and the manifest key is `sheets` (a list) rather than `sheet`.

- [ ] Step 1: Write the failing test

Create `design/tests/test_capture_sheet.py`:

```python
import pathlib
import sys
import tempfile
import unittest

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "capture"))
import sheet  # noqa: E402


class SheetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.png = self.tmp / "shot.png"
        Image.new("RGB", (960, 600), (30, 40, 60)).save(self.png)

    def _tiles(self, count, error_at=(), warn_at=()):
        return [{"name": f"s{i}",
                 "png": None if i in error_at else self.png,
                 "error": "selector not found: #nope" if i in error_at else None,
                 "warnings": ["not settled"] if i in warn_at else []}
                for i in range(count)]

    def test_one_sheet_for_up_to_sixteen_tiles(self):
        out = sheet.build(self._tiles(16), self.tmp)
        self.assertEqual([p.name for p in out], ["contact-sheet-1.png"])

    def test_seventeen_tiles_split_into_two_sheets(self):
        out = sheet.build(self._tiles(17), self.tmp)
        self.assertEqual([p.name for p in out],
                         ["contact-sheet-1.png", "contact-sheet-2.png"])
        self.assertTrue(all(p.is_file() for p in out))

    def test_the_grid_is_four_wide(self):
        out = sheet.build(self._tiles(4), self.tmp)
        img = Image.open(out[0])
        self.assertEqual(img.width, sheet.COLS * (sheet.TILE_W + sheet.PAD) + sheet.PAD)

    def test_a_dead_state_is_drawn_red(self):
        # Sampled clear of the wrapped reason text and clear of the label bar.
        out = sheet.build(self._tiles(1, error_at=(0,)), self.tmp)
        img = Image.open(out[0]).convert("RGB")
        r, g, b = img.getpixel((sheet.PAD + 400, sheet.PAD + 200))
        self.assertGreater(r, g + 40)
        self.assertGreater(r, b + 40)

    def test_a_live_state_is_not_drawn_red(self):
        out = sheet.build(self._tiles(1), self.tmp)
        img = Image.open(out[0]).convert("RGB")
        r, g, b = img.getpixel((sheet.PAD + 400, sheet.PAD + 200))
        self.assertLess(r, 120)

    def test_an_empty_tile_list_writes_nothing(self):
        self.assertEqual(sheet.build([], self.tmp), [])


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: Run the test to verify it fails

Run: `cd design && python3 -m unittest tests.test_capture_sheet -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'sheet'`

- [ ] Step 3: Write the implementation

Create `design/capture/sheet.py`:

```python
#!/usr/bin/env python3
"""One image per sixteen states, with the names burned in.

This layer knows nothing about the web and nothing about comparison. It is
given tiles and it draws them. A dead state is drawn as a red tile carrying
its reason: a hole stays a hole, and is never softened into an absence by
being left off the sheet.
"""

import pathlib

from PIL import Image, ImageDraw, ImageFont

TILE_W = 480
TILE_H = 300
COLS = 4
PER_SHEET = 16
PAD = 8
LABEL_H = 20
BACKGROUND = (18, 18, 20)
TILE_BG = (32, 32, 36)
DEAD_BG = (140, 28, 28)
LABEL_FG = (235, 235, 228)
WARN_FG = (240, 190, 90)


def _font(size=13):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:            # Pillow older than 10.1 takes no size
        return ImageFont.load_default()


def _fit(img, box_w, box_h):
    scale = min(box_w / img.width, box_h / img.height)
    size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
    return img.resize(size, Image.Resampling.LANCZOS)


def _draw_tile(canvas, draw, tile, origin, font):
    x0, y0 = origin
    dead = tile.get("png") is None
    draw.rectangle([x0, y0, x0 + TILE_W - 1, y0 + TILE_H - 1],
                   fill=DEAD_BG if dead else TILE_BG)
    if dead:
        reason = tile.get("error") or "no image"
        for i, line in enumerate(_wrap(reason, 52)[:6]):
            draw.text((x0 + 10, y0 + 10 + i * 16), line, fill=LABEL_FG, font=font)
    else:
        shot = _fit(Image.open(tile["png"]).convert("RGB"), TILE_W, TILE_H - LABEL_H)
        canvas.paste(shot, (x0 + (TILE_W - shot.width) // 2, y0))
    warned = bool(tile.get("warnings"))
    label = ("! " if warned else "") + tile["name"]
    if warned:
        label += "  " + ", ".join(tile["warnings"])
    draw.rectangle([x0, y0 + TILE_H - LABEL_H, x0 + TILE_W - 1, y0 + TILE_H - 1],
                   fill=(0, 0, 0))
    draw.text((x0 + 6, y0 + TILE_H - LABEL_H + 3), label[:70],
              fill=WARN_FG if warned else LABEL_FG, font=font)


def _wrap(text, width):
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if len(candidate) > width and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def build(tiles, out_dir, prefix="contact-sheet"):
    """Write one sheet per PER_SHEET tiles. Returns the paths, in order."""
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not tiles:
        return []
    font = _font()
    written = []
    chunks = [tiles[i:i + PER_SHEET] for i in range(0, len(tiles), PER_SHEET)]
    for number, chunk in enumerate(chunks, start=1):
        rows = (len(chunk) + COLS - 1) // COLS
        width = COLS * (TILE_W + PAD) + PAD
        height = rows * (TILE_H + PAD) + PAD
        canvas = Image.new("RGB", (width, height), BACKGROUND)
        draw = ImageDraw.Draw(canvas)
        for index, tile in enumerate(chunk):
            col, row = index % COLS, index // COLS
            origin = (PAD + col * (TILE_W + PAD), PAD + row * (TILE_H + PAD))
            _draw_tile(canvas, draw, tile, origin, font)
        path = out_dir / f"{prefix}-{number}.png"
        canvas.save(path)
        written.append(path)
    return written
```

- [ ] Step 4: Run the test to verify it passes

Run: `cd design && python3 -m unittest tests.test_capture_sheet -v`
Expected: PASS

- [ ] Step 5: Commit

```bash
git add design/capture/sheet.py design/tests/test_capture_sheet.py
git commit -m "Add the contact sheet

Four tiles across, sixteen per sheet, name burned into every tile. A state
that failed is a red tile carrying its reason rather than a gap in the grid:
a hole stays visible as a hole. A state that captured but did not settle
keeps its image and gets a marked label.

Sheets are always numbered (contact-sheet-1.png), which is a small deviation
from the spec's single file name and is what the split at sixteen forces."
```

---

### Task 4: manifest.py, the run record

Files:
- Create: `design/capture/manifest.py`
- Test: `design/tests/test_capture_manifest.py`

Interfaces:
- Consumes: nothing.
- Produces:
  - `SCHEMA = 1`
  - `sha256_file(path) -> str`
  - `new_run_id(when=None, salt=None) -> str` shaped `20260802T134512Z-a3f1`
  - `write(run_dir, data) -> Path` ── writes `manifest.json`, adds `schema` and `created`
  - `read(path) -> dict` ── raises `ManifestError` on a missing file, bad JSON, or an unknown schema

`mask_rects` is in device pixels, measured in the browser at capture time. It is
recorded because `--compare` runs long after the browser is gone and has no
other way to know which regions were excluded. Without it the canvas would turn
every state red, which is the exact failure masks exist to prevent.

Record shape produced by `cli.py` and consumed by `--replay` and `contrast_pixels.py`:

```json
{"schema": 1, "run_id": "...", "created": "2026-08-02T13:45:12Z",
 "inputs": {"states": {"path": "...", "sha256": "..."},
            "assets": [{"url": "file:///...", "sha256": "..."}]},
 "environment": {"playwright": "1.x", "chromium": "...", "os": "Darwin-25.4.0-arm64",
                 "gl_renderer": "...", "parallel": 1},
 "captured": [{"name": "hero", "file": "hero.png", "sha256": "...", "dpr": 2,
               "viewport": [1440, 900], "scroll_target": 0.0, "scroll_actual": 0.0,
               "settle_ms": 812, "settled": true, "mask_rects": [[0, 0, 2880, 1800]],
               "probes": {}, "console": [], "warnings": [], "error": null}],
 "compared": [{"name": "hero", "verdict": "pass", "diff_pixels": 0,
               "diff_ratio": 0.0, "diff": null, "baseline": "..."}],
 "sheets": ["contact-sheet-1.png"]}
```

- [ ] Step 1: Write the failing test

Create `design/tests/test_capture_manifest.py`:

```python
import datetime
import json
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "capture"))
import manifest  # noqa: E402


class RunIdTest(unittest.TestCase):
    def test_the_shape_is_timestamp_then_a_short_hash(self):
        when = datetime.datetime(2026, 8, 2, 13, 45, 12, tzinfo=datetime.timezone.utc)
        self.assertTrue(re.fullmatch(r"20260802T134512Z-[0-9a-f]{4}",
                                     manifest.new_run_id(when, salt="x")))

    def test_the_same_salt_and_time_give_the_same_id(self):
        when = datetime.datetime(2026, 8, 2, 13, 45, 12, tzinfo=datetime.timezone.utc)
        self.assertEqual(manifest.new_run_id(when, salt="x"),
                         manifest.new_run_id(when, salt="x"))

    def test_a_different_salt_gives_a_different_id(self):
        when = datetime.datetime(2026, 8, 2, 13, 45, 12, tzinfo=datetime.timezone.utc)
        self.assertNotEqual(manifest.new_run_id(when, salt="x"),
                            manifest.new_run_id(when, salt="y"))


class RoundTripTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def test_write_then_read_returns_the_same_record(self):
        record = {"run_id": "r", "captured": [{"name": "hero"}]}
        path = manifest.write(self.tmp, record)
        back = manifest.read(path)
        self.assertEqual(back["run_id"], "r")
        self.assertEqual(back["captured"][0]["name"], "hero")

    def test_write_stamps_the_schema_and_a_created_time(self):
        path = manifest.write(self.tmp, {"run_id": "r"})
        back = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(back["schema"], manifest.SCHEMA)
        self.assertTrue(back["created"].endswith("Z"))

    def test_reading_a_missing_file_is_a_named_error(self):
        with self.assertRaises(manifest.ManifestError):
            manifest.read(self.tmp / "nope.json")

    def test_reading_a_future_schema_is_a_named_error(self):
        path = self.tmp / "manifest.json"
        path.write_text(json.dumps({"schema": 99}), encoding="utf-8")
        with self.assertRaises(manifest.ManifestError):
            manifest.read(path)


class HashTest(unittest.TestCase):
    def test_the_same_bytes_hash_the_same(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        (tmp / "a").write_bytes(b"abc")
        (tmp / "b").write_bytes(b"abc")
        self.assertEqual(manifest.sha256_file(tmp / "a"), manifest.sha256_file(tmp / "b"))

    def test_different_bytes_hash_differently(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        (tmp / "a").write_bytes(b"abc")
        (tmp / "b").write_bytes(b"abd")
        self.assertNotEqual(manifest.sha256_file(tmp / "a"), manifest.sha256_file(tmp / "b"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: Run the test to verify it fails

Run: `cd design && python3 -m unittest tests.test_capture_manifest -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'manifest'`

- [ ] Step 3: Write the implementation

Create `design/capture/manifest.py`:

```python
#!/usr/bin/env python3
"""The run record: the only basis for --replay and the only input to the
consumers downstream of a run.

The sha256 fields are provenance, not a verdict. Comparison is compare.py's
thresholded diff; nothing here decides pass or fail.
"""

import datetime
import hashlib
import json
import pathlib

SCHEMA = 1


class ManifestError(ValueError):
    """The record is missing, unreadable, or from a schema this build predates."""


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stamp(when=None):
    when = when or datetime.datetime.now(datetime.timezone.utc)
    return when.strftime("%Y%m%dT%H%M%SZ")


def new_run_id(when=None, salt=None):
    """A sortable timestamp plus four hex characters, so two runs in one second
    do not collide."""
    stamp = _stamp(when)
    material = f"{stamp}:{salt if salt is not None else id(object())}"
    return f"{stamp}-{hashlib.sha256(material.encode('utf-8')).hexdigest()[:4]}"


def write(run_dir, data):
    run_dir = pathlib.Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    record = {"schema": SCHEMA,
              "created": datetime.datetime.now(datetime.timezone.utc)
                                  .strftime("%Y-%m-%dT%H:%M:%SZ")}
    record.update(data)
    path = run_dir / "manifest.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str),
                    encoding="utf-8")
    return path


def read(path):
    path = pathlib.Path(path)
    if not path.is_file():
        raise ManifestError(f"no manifest at {path}")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"{path}: not valid JSON: {exc}") from exc
    schema = record.get("schema")
    if schema != SCHEMA:
        raise ManifestError(f"{path}: schema {schema!r}, this build reads {SCHEMA}")
    return record
```

- [ ] Step 4: Run the test to verify it passes

Run: `cd design && python3 -m unittest tests.test_capture_manifest -v`
Expected: PASS

- [ ] Step 5: Commit

```bash
git add design/capture/manifest.py design/tests/test_capture_manifest.py
git commit -m "Add the run record

manifest.json is the only basis for --replay and the only input the
downstream consumers read. sha256 fields are provenance and never a verdict:
comparison is compare.py's thresholded diff.

A record from an unknown schema is a named error rather than a partial read."
```

---

### Task 5: the venv, the fixtures, and runner.py

Files:
- Create: `design/capture/runner.py`
- Create: `design/capture/README.md`
- Create: `design/tests/fixtures/capture/static.html`
- Create: `design/tests/fixtures/capture/lagged.html`
- Create: `design/tests/fixtures/capture/ticking.html`
- Create: `design/tests/fixtures/capture/scrolled.html`
- Create: `design/tests/fixtures/capture/stuck.html`
- Create: `design/tests/fixtures/capture/missing.html`
- Test: `design/tests/test_capture_runner.py`

Interfaces:
- Consumes: `states.load()`'s return value (Task 1), `compare.ratio()` (Task 2).
- Produces:
  - `LaunchError(RuntimeError)`
  - `run(model, out_dir, parallel=1) -> dict` with keys `environment: dict`, `captured: list[dict]`, `assets: list[dict]`
  - each `captured` entry carries the keys listed in Task 4's record shape

- [ ] Step 1: Build the venv

```bash
cd ~/harness/agent-harness
python3 -m venv design/capture/.venv
design/capture/.venv/bin/pip install --quiet --upgrade pip
design/capture/.venv/bin/pip install --quiet playwright Pillow
design/capture/.venv/bin/playwright install chromium
design/capture/.venv/bin/python -c "import playwright, PIL; print('playwright ok', PIL.__version__)"
```

Expected: `playwright ok 12.x`. If `playwright install chromium` fails, stop and report: the plan cannot proceed past Task 5 without a browser, and Tasks 1 to 4 are already green and committed.

- [ ] Step 2: Write the fixtures

Create `design/tests/fixtures/capture/static.html`:

```html
<!doctype html>
<meta charset="utf-8">
<title>static</title>
<style>
  html, body { margin: 0; background: #0b0b0c; color: #edede8;
               font: 16px/1.5 system-ui, sans-serif; }
  main { height: 3000px; padding: 40px; }
  #findings { margin-top: 1200px; }
  .hidden { visibility: hidden; }
  .zero { width: 0; height: 0; overflow: hidden; }
  .dim { color: #6a6a68; }
</style>
<main>
  <h1 id="title">A still document</h1>
  <p id="body">Nothing on this page moves.</p>
  <p class="hidden" id="secret">This text is hidden.</p>
  <p class="zero" id="collapsed">Zero sized.</p>
  <section id="findings"><h2 id="findings-head">Findings</h2>
    <p class="dim" id="dim">Quiet text.</p></section>
</main>
```

Create `design/tests/fixtures/capture/lagged.html`:

```html
<!doctype html>
<meta charset="utf-8">
<title>lagged</title>
<style>
  html, body { margin: 0; background: #0b0b0c; }
  #patch { width: 400px; height: 400px; }
</style>
<div id="patch"></div>
<script>
  // An exponential approach with the same coefficient the real page uses
  // (assets/app.js:145, 0.055). At 60fps this needs about 83 frames, near
  // 1.4s, to come within 1% of the target. A fixed 400ms wait lands
  // partway, which is the whole reason settle is observed and not timed.
  var value = 0, target = 255;
  function frame() {
    value += (target - value) * 0.055;
    var v = Math.round(value);
    document.getElementById('patch').style.background =
      'rgb(' + v + ',' + v + ',' + v + ')';
    if (Math.abs(target - value) > 0.4) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
</script>
```

Create `design/tests/fixtures/capture/ticking.html`:

```html
<!doctype html>
<meta charset="utf-8">
<title>ticking</title>
<style>
  html, body { margin: 0; background: #0b0b0c; }
  #stage { display: block; width: 400px; height: 400px; }
  #still { color: #edede8; font: 16px system-ui, sans-serif; padding: 8px; }
</style>
<canvas id="stage" width="400" height="400"></canvas>
<div id="still">This part never changes.</div>
<script>
  // Never converges, on purpose. Masked, the state settles; unmasked, it
  // must hit the timeout, keep its PNG, and carry a warning.
  var ctx = document.getElementById('stage').getContext('2d');
  var t = 0;
  function frame() {
    t += 7;
    ctx.fillStyle = 'hsl(' + (t % 360) + ' 80% 50%)';
    ctx.fillRect(0, 0, 400, 400);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
</script>
```

Create `design/tests/fixtures/capture/scrolled.html`:

```html
<!doctype html>
<meta charset="utf-8">
<title>scrolled</title>
<style>
  html, body { margin: 0; background: #0b0b0c; color: #edede8;
               font: 16px system-ui, sans-serif; }
  main { height: 4000px; }
  #marker { margin-top: 1800px; }
</style>
<main><h1>top</h1><h2 id="marker">marker</h2></main>
<script>
  // A smooth-scroll emulation with Lenis's own lerp (0.08). Any instant
  // scrollTo is pulled back toward an eased value for about 40 frames.
  // This is what the runner's poll-and-reapply loop has to survive, and it
  // is why the runner detects nothing and observes instead.
  var el = document.scrollingElement;
  var smooth = 0, target = 0, writing = false;
  window.addEventListener('scroll', function () {
    if (!writing) target = el.scrollTop;
  });
  function frame() {
    smooth += (target - smooth) * 0.08;
    writing = true;
    el.scrollTop = smooth;
    writing = false;
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
</script>
```

Create `design/tests/fixtures/capture/stuck.html`:

```html
<!doctype html>
<meta charset="utf-8">
<title>stuck</title>
<style>
  html, body { margin: 0; background: #0b0b0c; color: #edede8; }
  main { height: 4000px; }
</style>
<main><h1>top</h1></main>
<script>
  // Refuses to go past a quarter of the document, whatever is asked. The
  // runner must give up after three attempts, warn, and record the scrollY
  // it actually got rather than the one it wanted.
  var el = document.scrollingElement;
  var cap = 0;
  function frame() {
    cap = (document.documentElement.scrollHeight - window.innerHeight) * 0.25;
    if (el.scrollTop > cap) el.scrollTop = cap;
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
</script>
```

Create `design/tests/fixtures/capture/missing.html`:

```html
<!doctype html>
<meta charset="utf-8">
<title>missing</title>
<style>html, body { margin: 0; background: #0b0b0c; } main { height: 2000px; }</style>
<main><h1 id="present">This page has no #absent element.</h1></main>
```

- [ ] Step 3: Write the failing test

Create `design/tests/test_capture_runner.py`:

```python
import importlib.util
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "design" / "capture"
FIXTURES = ROOT / "design" / "tests" / "fixtures" / "capture"
sys.path.insert(0, str(CAPTURE))

HAS_PLAYWRIGHT = importlib.util.find_spec("playwright") is not None
WHY = "playwright is not on this interpreter; run through design/capture/.venv"


def _model(states, tmp):
    """Write a states.json pointing at the fixtures and load it."""
    import states as state_model
    path = pathlib.Path(tmp) / "states.json"
    path.write_text(json.dumps(states), encoding="utf-8")
    return state_model.load(path, CAPTURE / "probes")


@unittest.skipUnless(HAS_PLAYWRIGHT, WHY)
class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.out = self.tmp / "out"

    def _run(self, states, parallel=1):
        import runner
        return runner.run(_model(states, self.tmp), self.out, parallel=parallel)

    def _doc(self, page, extra):
        return {"page": str(FIXTURES / page), "states": [dict(extra)]}

    def test_a_still_page_captures_a_png(self):
        result = self._run(self._doc("static.html", {"name": "hero"}))
        entry = result["captured"][0]
        self.assertIsNone(entry["error"])
        self.assertTrue((self.out / entry["file"]).is_file())
        self.assertTrue(entry["settled"])

    def test_the_environment_carries_the_gl_renderer_and_the_parallel_count(self):
        result = self._run(self._doc("static.html", {"name": "hero"}))
        env = result["environment"]
        self.assertEqual(env["parallel"], 1)
        self.assertIn("chromium", env)
        self.assertIn("gl_renderer", env)

    # The default threshold 0.2 is very lax on greyscale: a pixel counts as
    # different only past roughly 53 RGB units of step. This state tightens
    # it so the settle loop is genuinely driven by observing the motion
    # rather than by the screenshot cadence happening to outlast it.
    LAGGED = {"name": "lag", "compare": {"threshold": 0.02, "max_diff_ratio": 0.0005}}

    def test_a_lagging_colour_is_captured_after_it_converges(self):
        from PIL import Image
        result = self._run(self._doc("lagged.html", dict(self.LAGGED)))
        entry = result["captured"][0]
        img = Image.open(self.out / entry["file"]).convert("RGB")
        self.assertGreater(img.getpixel((10, 10))[0], 240)

    def test_a_fixed_four_hundred_millisecond_wait_would_have_caught_it_midway(self):
        # Not a product setting. This exists only to show the difference
        # between waiting a fixed time and observing that motion stopped.
        # At 60fps, 400ms is about 24 frames, which reaches roughly 190 of 255.
        from PIL import Image
        import runner
        model = _model(self._doc("lagged.html", dict(self.LAGGED)), self.tmp)
        png = runner.capture_after_fixed_wait(model["states"][0], self.out / "fixed.png", 400)
        img = Image.open(png).convert("RGB")
        self.assertLess(img.getpixel((10, 10))[0], 230)

    def test_a_masked_ticking_canvas_settles(self):
        result = self._run(self._doc("ticking.html", {"name": "tick", "mask": ["#stage"]}))
        entry = result["captured"][0]
        self.assertTrue(entry["settled"])
        self.assertEqual(entry["warnings"], [])

    def test_an_unmasked_ticking_canvas_warns_and_still_writes_its_png(self):
        result = self._run({"page": str(FIXTURES / "ticking.html"),
                            "states": [{"name": "tick",
                                        "settle": {"timeout": 2500, "quiet_frames": 3}}]})
        entry = result["captured"][0]
        self.assertFalse(entry["settled"])
        self.assertIn("not settled", entry["warnings"])
        self.assertTrue((self.out / entry["file"]).is_file())
        self.assertIsNone(entry["error"])

    def test_a_smooth_scroll_page_converges_on_the_target(self):
        result = self._run(self._doc("scrolled.html", {"name": "mark", "scroll": "#marker"}))
        entry = result["captured"][0]
        self.assertLessEqual(abs(entry["scroll_actual"] - entry["scroll_target"]), 2)
        self.assertEqual(entry["warnings"], [])

    def test_a_page_that_refuses_to_scroll_warns_and_records_what_it_got(self):
        result = self._run(self._doc("stuck.html", {"name": "stuck", "scroll": 0.9}))
        entry = result["captured"][0]
        self.assertIn("scroll not converged", entry["warnings"])
        self.assertLess(entry["scroll_actual"], entry["scroll_target"])
        self.assertIsNotNone(entry["scroll_actual"])

    def test_a_missing_selector_is_an_error_on_that_state_only(self):
        result = self._run({"page": str(FIXTURES / "missing.html"),
                            "states": [{"name": "gone", "scroll": "#absent"},
                                       {"name": "fine", "scroll": 0.0}]})
        by_name = {e["name"]: e for e in result["captured"]}
        self.assertIn("#absent", by_name["gone"]["error"])
        self.assertIsNone(by_name["gone"]["file"])
        self.assertIsNone(by_name["fine"]["error"])
        self.assertTrue((self.out / by_name["fine"]["file"]).is_file())

    def test_local_assets_are_hashed_into_the_inputs(self):
        result = self._run(self._doc("static.html", {"name": "hero"}))
        self.assertTrue(any(a["sha256"] for a in result["assets"]))


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 4: Run the test to verify it fails

Run: `cd design && ./capture/.venv/bin/python -m unittest tests.test_capture_runner -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'runner'`

Run: `cd design && python3 -m unittest tests.test_capture_runner -v`
Expected: OK, all skipped with the message about the venv

- [ ] Step 5: Write the implementation

Create `design/capture/runner.py`:

```python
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
comparison threshold, quiet_frames times. This is the mechanism Playwright
documents for toHaveScreenshot, with a mask added.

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
    """Shoot until two successive masked frames agree, quiet_frames times."""
    timeout = state["settle"]["timeout"]
    needed = state["settle"]["quiet_frames"]
    threshold = state["compare"]["threshold"]
    max_ratio = state["compare"]["max_diff_ratio"]
    started = time.monotonic()
    previous, quiet, raw = None, 0, None
    while True:
        raw = await page.screenshot()
        shot = Image.open(io.BytesIO(raw)).convert("RGB")
        rects = await _mask_rects(page, state["mask"], state["dpr"], shot.size)
        if previous is not None and previous.size == shot.size:
            _, share = await asyncio.to_thread(
                compare.ratio, previous, shot, threshold, rects)
            quiet = quiet + 1 if share <= max_ratio else 0
            if quiet >= needed:
                return raw, int((time.monotonic() - started) * 1000), True
        previous = shot
        if (time.monotonic() - started) * 1000 >= timeout:
            return raw, int((time.monotonic() - started) * 1000), False


async def _capture_one(browser, state, out_dir, assets):
    entry = {"name": state["name"], "file": None, "sha256": None,
             "dpr": state["dpr"], "viewport": state["viewport"],
             "scroll_target": None, "scroll_actual": None,
             "settle_ms": None, "settled": False, "mask_rects": [],
             "probes": {}, "console": [], "warnings": [], "error": None}
    context = await browser.new_context(
        viewport={"width": state["viewport"][0], "height": state["viewport"][1]},
        device_scale_factor=state["dpr"])
    try:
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

        raw, elapsed, settled = await _settle(page, state)
        entry["settle_ms"] = elapsed
        entry["settled"] = settled
        if not settled:
            entry["warnings"].append("not settled")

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

            captured = await asyncio.gather(*(one(s) for s in model["states"]))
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
            browser = await driver.chromium.launch()
            context = await browser.new_context(
                viewport={"width": state["viewport"][0], "height": state["viewport"][1]},
                device_scale_factor=state["dpr"])
            page = await context.new_page()
            await page.goto(_page_url(state), wait_until="load")
            await _wait_for(page, state["wait"])
            await page.wait_for_timeout(wait_ms)
            out = pathlib.Path(out_png)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(await page.screenshot())
            await browser.close()
            return out
    return asyncio.run(go())
```

Create `design/capture/README.md`:

```markdown
# design/capture

One command captures a page at declared states, measures inside it, and
compares the run against a per-platform baseline.

## Install

Playwright is confined to a venv here so the rest of `design/` keeps its
zero-dependency property.

    python3 -m venv design/capture/.venv
    design/capture/.venv/bin/pip install playwright Pillow
    design/capture/.venv/bin/playwright install chromium

## Run

    design/capture/.venv/bin/python design/capture/cli.py --states states.json
    design/capture/.venv/bin/python design/capture/cli.py --states states.json --compare
    design/capture/.venv/bin/python design/capture/cli.py --replay runs/<id>/manifest.json

`--compare` asks whether an unintended change got in, against
`baseline/<os>-<chromium major>/`. `--replay` asks whether the same run
reproduces, against the PNGs the recorded manifest points at. They are
different questions and they have separate flags.

## Layers

| file | owns | knows nothing about |
| --- | --- | --- |
| `states.py` | reading and validating `states.json` | browsers |
| `runner.py` | Playwright, scrolling, settling, probing | file layout |
| `compare.py` | the thresholded pixel diff | the web |
| `sheet.py` | the contact sheet | the web |
| `manifest.py` | the run record | everything else |
| `cli.py` | arguments, orchestration, exit codes | ── |
| `contrast_pixels.py` | WCAG verdicts off the real pixels | how the PNG was made |

Only `runner.py` imports Playwright. The others run on the system
interpreter, which is what lets their tests stay in
`python3 -m unittest discover -s tests`.

## Exit codes

| code | meaning |
| --- | --- |
| 0 | every state captured, every comparison passed |
| 1 | a state failed, or a comparison came back `fail` or `new` |
| 2 | `states.json` did not validate, or Chromium would not start |

A warning (scroll not converged, not settled) never changes the exit code. It
is recorded in the manifest and marked on the contact sheet.
```

- [ ] Step 6: Run the test to verify it passes

Run: `cd design && ./capture/.venv/bin/python -m unittest tests.test_capture_runner -v`
Expected: PASS, all tests OK

- [ ] Step 7: Confirm the suite still runs, and skips, without the venv

Run: `cd design && python3 -m unittest discover -s tests`
Expected: OK, with the runner tests reported as skipped

- [ ] Step 8: Commit

```bash
git add design/capture/runner.py design/capture/README.md \
        design/tests/test_capture_runner.py design/tests/fixtures/capture/
git commit -m "Add the Playwright runner and its fixtures

Two mechanisms here are observations, not detections, and both were forced by
the page this was built against.

Scroll asks for a position and then watches window.scrollY per frame,
re-applying up to three times. It detects no library. Detecting one cannot
work: lenis.min.js takes window.lenis for its own version metadata, so the
truthiness test always passes while the page's instance stays a closure
variable that never reaches window.

Settle shoots successive masked screenshots and stops when two agree inside
the comparison threshold, quiet_frames times. A fixed 400ms was in the first
draft and is wrong: the page eases five values at coefficients near 0.055,
which needs about 1.4s at 60fps to come within one per cent.

Parallelism defaults to one context. The page under test permanently lowers
its own render resolution based on its first ninety frame intervals, so
concurrency changes the picture that comes out."
```

---

### Task 6: probes/text_boxes.js

Files:
- Create: `design/capture/probes/text_boxes.js`
- Modify: `design/tests/test_capture_runner.py` (append a test class)

Interfaces:
- Consumes: the probe loading in `runner.py` (Task 5).
- Produces: a probe returning a JSON array, one entry per element holding visible text:
  `{"rect": [x, y, w, h], "color": "rgb(r, g, b)", "font_size": float, "weight": str, "path": str, "text": str}`. Coordinates are CSS pixels relative to the viewport; `contrast_pixels.py` multiplies by `dpr`.

- [ ] Step 1: Write the failing test

Append to `design/tests/test_capture_runner.py`, before the `if __name__` block:

```python
@unittest.skipUnless(HAS_PLAYWRIGHT, WHY)
class TextBoxesProbeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.out = self.tmp / "out"

    def _boxes(self):
        import runner
        model = _model({"page": str(FIXTURES / "static.html"),
                        "states": [{"name": "hero", "probes": ["text-boxes"]}]}, self.tmp)
        result = runner.run(model, self.out)
        return result["captured"][0]["probes"]["text-boxes"]

    def test_visible_text_is_returned_with_a_rect_and_a_colour(self):
        boxes = self._boxes()
        self.assertTrue(boxes)
        titles = [b for b in boxes if "title" in b["path"]]
        self.assertEqual(len(titles), 1)
        box = titles[0]
        self.assertEqual(len(box["rect"]), 4)
        self.assertGreater(box["rect"][2], 0)
        self.assertTrue(box["color"].startswith("rgb"))
        self.assertGreater(box["font_size"], 0)

    def test_a_hidden_element_is_not_returned(self):
        self.assertFalse(any("secret" in b["path"] for b in self._boxes()))

    def test_a_zero_sized_element_is_not_returned(self):
        self.assertFalse(any("collapsed" in b["path"] for b in self._boxes()))

    def test_an_offscreen_element_is_not_returned(self):
        # #findings sits 1200px down; the default viewport is 900 tall.
        self.assertFalse(any("findings-head" in b["path"] for b in self._boxes()))
```

- [ ] Step 2: Run the test to verify it fails

Run: `cd design && ./capture/.venv/bin/python -m unittest tests.test_capture_runner.TextBoxesProbeTest -v`
Expected: FAIL, `states.StateError: state 'hero': no probe named 'text-boxes'`

- [ ] Step 3: Write the implementation

Create `design/capture/probes/text_boxes.js`:

```javascript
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
```

- [ ] Step 4: Run the test to verify it passes

Run: `cd design && ./capture/.venv/bin/python -m unittest tests.test_capture_runner -v`
Expected: PASS

- [ ] Step 5: Commit

```bash
git add design/capture/probes/text_boxes.js design/tests/test_capture_runner.py
git commit -m "Add the text-boxes probe

Returns every element holding visible text as a viewport-relative rect plus
its computed colour, size, weight and a CSS path a person can follow.
Elements that are hidden, zero sized, transparent through an ancestor, or
outside the viewport are dropped: the screenshot does not hold them, so
nothing could be measured against real pixels there.

This is what makes decision 0003's contrast sweep a declaration in
states.json rather than a script someone writes again after every visual
change."
```

---

### Task 7: cli.py, orchestration and exit codes

Files:
- Create: `design/capture/cli.py`
- Test: `design/tests/test_capture_cli.py`

Interfaces:
- Consumes: `states.load` (T1), `compare.compare_files` (T2), `sheet.build` (T3), `manifest.*` (T4), `runner.run` (T5).
- Produces:
  - `main(argv=None) -> int`
  - `baseline_dir(root, environment) -> Path` ── `root / f"{platform.system().lower()}-{major}"`
  - CLI surface:
    - `--states PATH [--out DIR] [--parallel N] [--compare] [--baseline DIR]`
    - `--replay PATH`

- [ ] Step 1: Write the failing test

Create `design/tests/test_capture_cli.py`:

```python
import importlib.util
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "design" / "capture"
FIXTURES = ROOT / "design" / "tests" / "fixtures" / "capture"
sys.path.insert(0, str(CAPTURE))
import cli  # noqa: E402

HAS_PLAYWRIGHT = importlib.util.find_spec("playwright") is not None
WHY = "playwright is not on this interpreter; run through design/capture/.venv"


def _write(tmp, doc):
    path = pathlib.Path(tmp) / "states.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


class ValidationExitTest(unittest.TestCase):
    """These must not need a browser, and must prove they did not start one."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def test_an_unknown_probe_name_exits_two_without_launching(self):
        path = _write(self.tmp, {"page": str(FIXTURES / "static.html"),
                                 "states": [{"name": "a", "probes": ["no-such"]}]})
        with mock.patch.object(cli, "runner") as fake:
            code = cli.main(["--states", str(path), "--out", str(self.tmp / "runs")])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()

    def test_a_duplicate_name_exits_two_without_launching(self):
        path = _write(self.tmp, {"page": str(FIXTURES / "static.html"),
                                 "states": [{"name": "a"}, {"name": "a"}]})
        with mock.patch.object(cli, "runner") as fake:
            code = cli.main(["--states", str(path), "--out", str(self.tmp / "runs")])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()

    def test_a_scroll_fraction_out_of_range_exits_two_without_launching(self):
        path = _write(self.tmp, {"page": str(FIXTURES / "static.html"),
                                 "states": [{"name": "a", "scroll": 2.0}]})
        with mock.patch.object(cli, "runner") as fake:
            code = cli.main(["--states", str(path), "--out", str(self.tmp / "runs")])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()

    def test_a_page_that_is_not_on_disk_exits_two_without_launching(self):
        path = _write(self.tmp, {"page": "gone.html", "states": [{"name": "a"}]})
        with mock.patch.object(cli, "runner") as fake:
            code = cli.main(["--states", str(path), "--out", str(self.tmp / "runs")])
        self.assertEqual(code, 2)
        fake.run.assert_not_called()


class BaselineDirTest(unittest.TestCase):
    def test_the_directory_carries_the_platform_and_the_chromium_major(self):
        got = cli.baseline_dir(pathlib.Path("/b"), {"chromium": "141.0.7390.37"})
        self.assertIn("141", got.name)


@unittest.skipUnless(HAS_PLAYWRIGHT, WHY)
class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.runs = self.tmp / "runs"

    def _states(self, doc):
        return _write(self.tmp, doc)

    def _latest(self):
        run = sorted(self.runs.iterdir())[-1]
        return run, json.loads((run / "manifest.json").read_text(encoding="utf-8"))

    def test_a_clean_run_exits_zero_and_writes_a_manifest_and_a_sheet(self):
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "states": [{"name": "hero", "scroll": 0.0}]})
        code = cli.main(["--states", str(path), "--out", str(self.runs)])
        self.assertEqual(code, 0)
        run, record = self._latest()
        self.assertEqual(record["environment"]["parallel"], 1)
        self.assertIn("gl_renderer", record["environment"])
        self.assertTrue((run / record["sheets"][0]).is_file())
        self.assertTrue((run / record["captured"][0]["file"]).is_file())

    def test_a_dead_state_makes_the_exit_non_zero_and_the_others_still_capture(self):
        path = self._states({"page": str(FIXTURES / "missing.html"),
                             "states": [{"name": "gone", "scroll": "#absent"},
                                        {"name": "fine", "scroll": 0.0}]})
        code = cli.main(["--states", str(path), "--out", str(self.runs)])
        self.assertEqual(code, 1)
        run, record = self._latest()
        by_name = {e["name"]: e for e in record["captured"]}
        self.assertIsNotNone(by_name["gone"]["error"])
        self.assertTrue((run / by_name["fine"]["file"]).is_file())
        self.assertTrue((run / record["sheets"][0]).is_file())

    def test_seventeen_states_split_the_sheet_in_two(self):
        # A short settle: seventeen browser captures at the default 6s ceiling
        # would dominate the suite, and this test is about the split.
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "defaults": {"settle": {"timeout": 1500,
                                                     "quiet_frames": 2}},
                             "states": [{"name": f"s{i}", "scroll": i / 100}
                                        for i in range(17)]})
        code = cli.main(["--states", str(path), "--out", str(self.runs)])
        self.assertEqual(code, 0)
        _, record = self._latest()
        self.assertEqual(len(record["sheets"]), 2)
        self.assertEqual(len(record["captured"]), 17)

    def test_the_first_compare_reports_new_and_does_not_pass(self):
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "states": [{"name": "hero", "scroll": 0.0}]})
        base = self.tmp / "baseline"
        code = cli.main(["--states", str(path), "--out", str(self.runs),
                         "--compare", "--baseline", str(base)])
        self.assertEqual(code, 1)
        _, record = self._latest()
        self.assertEqual(record["compared"][0]["verdict"], "new")

    def test_the_second_compare_against_that_baseline_passes(self):
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "states": [{"name": "hero", "scroll": 0.0}]})
        base = self.tmp / "baseline"
        cli.main(["--states", str(path), "--out", str(self.runs),
                  "--compare", "--baseline", str(base)])
        code = cli.main(["--states", str(path), "--out", str(self.runs),
                         "--compare", "--baseline", str(base)])
        self.assertEqual(code, 0)
        _, record = self._latest()
        self.assertEqual(record["compared"][0]["verdict"], "pass")

    def test_replay_runs_at_the_recorded_parallel_count(self):
        path = self._states({"page": str(FIXTURES / "static.html"),
                             "states": [{"name": "hero", "scroll": 0.0}]})
        cli.main(["--states", str(path), "--out", str(self.runs)])
        run, _ = self._latest()
        code = cli.main(["--replay", str(run / "manifest.json")])
        self.assertEqual(code, 0)
        _, record = self._latest()
        self.assertEqual(record["environment"]["parallel"], 1)


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: Run the test to verify it fails

Run: `cd design && python3 -m unittest tests.test_capture_cli -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'cli'`

- [ ] Step 3: Write the implementation

Create `design/capture/cli.py`:

```python
#!/usr/bin/env python3
"""One command: capture the declared states, measure inside them, compare.

Two flags ask two different questions and are deliberately not merged.
--compare asks whether an unintended change got in, against a baseline kept
per platform. --replay asks whether the same run reproduces, against the PNGs
a recorded manifest points at.

Exit codes: 0 clean, 1 a state failed or a comparison came back fail or new,
2 the declaration did not validate or Chromium would not start. A warning
never changes the exit code.
"""

import argparse
import pathlib
import platform
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import compare                                            # noqa: E402
import manifest                                           # noqa: E402
import runner                                             # noqa: E402
import sheet                                              # noqa: E402
import states as state_model                              # noqa: E402


def baseline_dir(root, environment):
    """One baseline per platform. A Chromium major bump gets its own set
    rather than turning every state red at once."""
    major = str(environment.get("chromium") or "unknown").split(".")[0]
    return pathlib.Path(root) / f"{platform.system().lower()}-{major}"


def _do_compare(record, run_dir, model, base_root):
    """Compare every captured state against the per-platform baseline."""
    base = baseline_dir(base_root, record["environment"])
    base.mkdir(parents=True, exist_ok=True)
    by_name = {s["name"]: s for s in model["states"]}
    out = []
    for entry in record["captured"]:
        if not entry["file"]:
            out.append({"name": entry["name"], "verdict": "fail",
                        "reason": entry["error"], "diff_pixels": None,
                        "diff_ratio": None, "diff": None, "baseline": None})
            continue
        state = by_name[entry["name"]]
        actual = run_dir / entry["file"]
        golden = base / f"{entry['name']}.png"
        if not golden.is_file():
            golden.write_bytes(actual.read_bytes())
            out.append({"name": entry["name"], "verdict": "new", "reason": None,
                        "diff_pixels": None, "diff_ratio": None, "diff": None,
                        "baseline": str(golden)})
            continue
        result = compare.compare_files(
            golden, actual,
            state["compare"]["threshold"], state["compare"]["max_diff_ratio"],
            rects=[tuple(r) for r in entry.get("mask_rects") or []],
            diff_path=run_dir / "diff" / f"{entry['name']}.png")
        result.update({"name": entry["name"], "baseline": str(golden)})
        out.append(result)
    return out


def _do_replay(record, run_dir, model, previous_dir):
    """Compare this run against the PNGs the recorded manifest points at."""
    previous = {e["name"]: e for e in record["replay_of"]["captured"]}
    by_name = {s["name"]: s for s in model["states"]}
    out = []
    for entry in record["captured"]:
        was = previous.get(entry["name"])
        if not entry["file"] or not was or not was["file"]:
            out.append({"name": entry["name"], "verdict": "fail",
                        "reason": "no image on one side", "diff_pixels": None,
                        "diff_ratio": None, "diff": None, "baseline": None})
            continue
        settings = by_name[entry["name"]]["compare"]
        golden = previous_dir / was["file"]
        result = compare.compare_files(
            golden, run_dir / entry["file"],
            settings["threshold"], settings["max_diff_ratio"],
            rects=[tuple(r) for r in entry.get("mask_rects") or []],
            diff_path=run_dir / "diff" / f"{entry['name']}.png")
        result.update({"name": entry["name"], "baseline": str(golden)})
        out.append(result)
    return out


def _report(record):
    for entry in record["captured"]:
        marks = []
        if entry["error"]:
            marks.append(f"ERROR {entry['error']}")
        marks += entry["warnings"]
        note = ("  " + "; ".join(marks)) if marks else ""
        print(f"  {entry['name']:<20} "
              f"{'-' if not entry['file'] else entry['file']}{note}")
    for entry in record.get("compared", []):
        print(f"  {entry['name']:<20} {entry['verdict']}"
              + (f"  ratio {entry['diff_ratio']:.6f}"
                 if entry.get("diff_ratio") is not None else ""))


def _execute(model, run_dir, parallel, compare_root, replay_of=None,
             previous_dir=None):
    try:
        result = runner.run(model, run_dir, parallel=parallel)
    except runner.LaunchError as exc:
        print(exc, file=sys.stderr)
        return 2

    record = {"run_id": run_dir.name,
              "inputs": {"states": {"path": str(model["states_path"]),
                                    "sha256": manifest.sha256_file(model["states_path"])},
                         "assets": result["assets"]},
              "environment": result["environment"],
              "captured": result["captured"],
              "compared": [],
              "sheets": []}
    if replay_of is not None:
        record["replay_of"] = replay_of

    tiles = [{"name": e["name"],
              "png": (run_dir / e["file"]) if e["file"] else None,
              "error": e["error"], "warnings": e["warnings"]}
             for e in record["captured"]]
    record["sheets"] = [p.name for p in sheet.build(tiles, run_dir)]

    if replay_of is not None:
        record["compared"] = _do_replay(record, run_dir, model, previous_dir)
    elif compare_root is not None:
        record["compared"] = _do_compare(record, run_dir, model, compare_root)

    manifest.write(run_dir, record)
    _report(record)

    failed = any(e["error"] for e in record["captured"])
    failed = failed or any(c["verdict"] in {"fail", "new"}
                           for c in record["compared"])
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Capture a page at declared states, measure it, compare it.")
    parser.add_argument("--states", help="path to states.json")
    parser.add_argument("--replay", help="path to a manifest.json to re-run")
    parser.add_argument("--out", default="runs", help="where runs are written")
    parser.add_argument("--parallel", type=int, default=1,
                        help="contexts at once. Off by default on purpose: a "
                             "page that adapts to its own frame rate renders "
                             "differently under load")
    parser.add_argument("--compare", action="store_true",
                        help="compare against baseline/<platform>/")
    parser.add_argument("--baseline", default="baseline",
                        help="baseline root")
    args = parser.parse_args(argv)

    if bool(args.states) == bool(args.replay):
        parser.error("give exactly one of --states or --replay")

    if args.replay:
        try:
            previous = manifest.read(args.replay)
        except manifest.ManifestError as exc:
            print(exc, file=sys.stderr)
            return 2
        previous_dir = pathlib.Path(args.replay).resolve().parent
        states_path = previous["inputs"]["states"]["path"]
        parallel = previous["environment"].get("parallel", 1)
        out_root = previous_dir.parent
        compare_root = None
        replay_of = {"run_id": previous["run_id"], "captured": previous["captured"]}
    else:
        states_path = args.states
        parallel = args.parallel
        out_root = pathlib.Path(args.out)
        compare_root = args.baseline if args.compare else None
        previous_dir = None
        replay_of = None

    try:
        model = state_model.load(states_path)
    except state_model.StateError as exc:
        print(exc, file=sys.stderr)
        return 2

    # The salt carries a nanosecond clock as well as the declaration path. Two
    # runs of the same states.json inside one second would otherwise land in
    # the same directory, and a replay would overwrite the run it is comparing
    # itself against.
    run_dir = pathlib.Path(out_root) / manifest.new_run_id(
        salt=f"{model['states_path']}:{time.monotonic_ns()}")
    return _execute(model, run_dir, parallel, compare_root,
                    replay_of=replay_of, previous_dir=previous_dir)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] Step 4: Run the tests to verify they pass

Run: `cd design && python3 -m unittest tests.test_capture_cli -v`
Expected: PASS for the validation and baseline-directory tests, SKIP for `RunTest`

Run: `cd design && ./capture/.venv/bin/python -m unittest tests.test_capture_cli -v`
Expected: PASS, all tests OK

- [ ] Step 5: Commit

```bash
git add design/capture/cli.py design/tests/test_capture_cli.py
git commit -m "Add the CLI

--compare and --replay are separate flags because they ask separate
questions: did an unintended change get in, versus does the same run
reproduce. Merging them would answer neither clearly.

A missing baseline is reported as new and never counted as a pass. A first
run that came out all green would make green mean nothing.

Validation failures exit 2 before any browser exists, and the test proves it
by asserting the runner was never called."
```

---

### Task 8: contrast_pixels.py, the one shipped consumer

Files:
- Create: `design/capture/contrast_pixels.py`
- Create: `design/tests/fixtures/capture/contrast_pass.html`
- Create: `design/tests/fixtures/capture/contrast_fail.html`
- Test: `design/tests/test_capture_contrast.py`

Interfaces:
- Consumes: `manifest.read` (T4), the `text-boxes` probe result (T6), `design/check_contrast.py`'s `ratio`, `AA_NORMAL`, `AA_LARGE_OR_UI`, and `design/hyab.py`'s `hyab`.
- Produces:
  - `parse_css_color(value) -> (int, int, int)`
  - `to_hex(rgb) -> str`
  - `floor_for(font_size, weight) -> float`
  - `background_of(crop, text_hex, distance) -> dict|None` with keys `dominant`, `share`, `worst`
  - `judge(record, run_dir, distance=0.10) -> list[dict]` with keys `state`, `path`, `ratio`, `floor`, `verdict` in `{"pass", "fail", "indeterminate"}`, `worst`
  - `main(argv=None) -> int`

Method, stated because the spec left it open: for each box, crop the PNG at `rect * dpr`, take the exact colour histogram, drop every colour within `distance` of the declared text colour in OKLab HyAB (`design/hyab.py`), and judge against the most common surviving colour. The dominant background is one untuned rule and is robust to antialiased glyph edges, which are always a minority of a text rect. The worst surviving colour is reported alongside as a diagnostic and does not drive the verdict. A box where the surviving colours are under 20 per cent of the crop is `indeterminate`, reported and counted, never silently passed. That follows `hyab.py`'s own convention for role holes.

New unknown this introduces, not present in the spec: `distance` defaults to 0.10 and is not a measured value. It is exposed as `--text-distance` and must be revisited against real runs, not against fixtures, so that whoever tunes it is not holding the test set.

- [ ] Step 1: Write the fixtures and the failing test

Create `design/tests/fixtures/capture/contrast_pass.html`:

```html
<!doctype html>
<meta charset="utf-8">
<title>contrast pass</title>
<style>
  html, body { margin: 0; background: #0b0b0c; }
  p { margin: 0; padding: 40px; color: #edede8;
      font: 16px/1.5 system-ui, sans-serif; }
</style>
<p id="loud">Readable text on a dark ground.</p>
```

Create `design/tests/fixtures/capture/contrast_fail.html`:

```html
<!doctype html>
<meta charset="utf-8">
<title>contrast fail</title>
<style>
  html, body { margin: 0; background: #0b0b0c; }
  /* #4a4a4e on #0b0b0c: contrast 2.23:1, well under the 4.5 floor, and
     0.265 away from the ground in OKLab HyAB, well clear of the 0.10
     cutoff that decides what counts as the text itself. Both margins are
     wide on purpose: a fixture that sits near a threshold tests the
     threshold rather than the thing. */
  p { margin: 0; padding: 40px; color: #4a4a4e;
      font: 16px/1.5 system-ui, sans-serif; }
</style>
<p id="quiet">Text that does not clear AA.</p>
```

Create `design/tests/test_capture_contrast.py`:

```python
import pathlib
import sys
import tempfile
import unittest

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "design" / "capture"
sys.path.insert(0, str(CAPTURE))
import contrast_pixels as cp  # noqa: E402


class ParseTest(unittest.TestCase):
    def test_an_rgb_string_parses(self):
        self.assertEqual(cp.parse_css_color("rgb(237, 237, 232)"), (237, 237, 232))

    def test_an_rgba_string_parses_and_drops_the_alpha(self):
        self.assertEqual(cp.parse_css_color("rgba(11, 11, 12, 0.5)"), (11, 11, 12))

    def test_a_hex_string_parses(self):
        self.assertEqual(cp.parse_css_color("#0b0b0c"), (11, 11, 12))

    def test_a_colour_it_cannot_read_raises(self):
        with self.assertRaises(ValueError):
            cp.parse_css_color("papayawhip-ish")


class FloorTest(unittest.TestCase):
    def test_body_text_takes_the_four_point_five_floor(self):
        self.assertEqual(cp.floor_for(16.0, "400"), 4.5)

    def test_large_text_takes_the_three_floor(self):
        self.assertEqual(cp.floor_for(24.0, "400"), 3.0)

    def test_bold_text_takes_the_three_floor_from_eighteen_point_six_six(self):
        self.assertEqual(cp.floor_for(19.0, "700"), 3.0)

    def test_bold_body_text_still_takes_four_point_five(self):
        self.assertEqual(cp.floor_for(16.0, "700"), 4.5)


class BackgroundTest(unittest.TestCase):
    def _crop(self, bg, text, text_pixels):
        img = Image.new("RGB", (40, 20), bg)
        for i in range(text_pixels):
            img.putpixel((i % 40, i // 40), text)
        return img

    def test_the_dominant_background_is_the_ground_not_the_glyphs(self):
        crop = self._crop((11, 11, 12), (237, 237, 232), 80)
        found = cp.background_of(crop, "edede8", 0.10)
        self.assertEqual(found["dominant"], (11, 11, 12))

    def test_a_crop_that_is_nearly_all_text_is_indeterminate(self):
        crop = self._crop((237, 237, 231), (237, 237, 232), 700)
        self.assertIsNone(cp.background_of(crop, "edede8", 0.10))


class JudgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def _record(self, bg, text_colour, text_hex):
        img = Image.new("RGB", (200, 100), bg)
        for x in range(20, 60):
            img.putpixel((x, 50), text_colour)
        img.save(self.tmp / "s.png")
        return {"captured": [{"name": "s", "file": "s.png", "dpr": 1, "error": None,
                              "probes": {"text-boxes": [
                                  {"rect": [0, 0, 200, 100], "color": text_hex,
                                   "font_size": 16.0, "weight": "400",
                                   "path": "p#quiet", "text": "x"}]}}]}

    def test_readable_text_passes(self):
        record = self._record((11, 11, 12), (237, 237, 232), "rgb(237, 237, 232)")
        results = cp.judge(record, self.tmp)
        self.assertEqual(results[0]["verdict"], "pass")
        self.assertGreater(results[0]["ratio"], 4.5)

    def test_unreadable_text_fails_and_names_the_element(self):
        # #4a4a4e on #0b0b0c: 2.23:1, and 0.265 apart in HyAB so the ground
        # is not mistaken for the text.
        record = self._record((11, 11, 12), (74, 74, 78), "rgb(74, 74, 78)")
        results = cp.judge(record, self.tmp)
        self.assertEqual(results[0]["verdict"], "fail")
        self.assertLess(results[0]["ratio"], 4.5)
        self.assertEqual(results[0]["path"], "p#quiet")
        self.assertEqual(results[0]["floor"], 4.5)

    def test_a_state_with_no_text_boxes_probe_yields_nothing(self):
        record = {"captured": [{"name": "s", "file": "s.png", "dpr": 1,
                                "error": None, "probes": {}}]}
        self.assertEqual(cp.judge(record, self.tmp), [])


if __name__ == "__main__":
    unittest.main()
```

- [ ] Step 2: Run the test to verify it fails

Run: `cd design && python3 -m unittest tests.test_capture_contrast -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'contrast_pixels'`

- [ ] Step 3: Write the implementation

Create `design/capture/contrast_pixels.py`:

```python
#!/usr/bin/env python3
"""Text contrast measured against the pixels that were actually drawn.

Why this ships with capture rather than as a separate thing: without one
consumer, capture solves the cheap half of iteration (looking) and leaves the
expensive half (measuring) where it was. Decision 0003 in x-webdesign-lab
priced that half at thirteen screenshots and a script written by hand, and
recorded that any change to the shader, the exposure, the scrim or the text
colour invalidates the whole sweep. With this, the sweep is a declaration in
states.json instead.

Why hex pairs will not do: the ground under the text is whatever the shader
drew at that scroll position and that instant. check_contrast.py answers "is
this hex readable on that hex". This answers "is this text readable on what
is underneath it", which is a different question and needs the PNG.

The rule, one sentence: drop every colour in the box that is within
--text-distance of the declared text colour in OKLab HyAB, and judge against
the most common colour left. The dominant colour is chosen because
antialiased glyph edges are always a minority of a text rect while the ground
is the plurality; taking the worst pixel instead would fail every box on its
own antialiasing. The worst survivor is still reported, as a diagnostic.

A box whose survivors are under MIN_BACKGROUND_SHARE of the crop is reported
as indeterminate. It is neither passed nor failed, following hyab.py's
handling of role holes: a case the instrument cannot decide is named, not
rounded to green.
"""

import argparse
import pathlib
import re
import sys

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from check_contrast import AA_LARGE_OR_UI, AA_NORMAL, ratio   # noqa: E402
from hyab import hyab                                          # noqa: E402
import manifest                                                # noqa: E402

MIN_BACKGROUND_SHARE = 0.20
DEFAULT_TEXT_DISTANCE = 0.10
MAX_COLOURS = 1 << 20

RGB_RE = re.compile(r"rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)")
HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def parse_css_color(value):
    """getComputedStyle returns rgb() or rgba(). Hex is accepted for callers
    that hand-write a fixture."""
    match = RGB_RE.match(value.strip())
    if match:
        return tuple(int(round(float(g))) for g in match.groups())
    match = HEX_RE.match(value.strip())
    if match:
        digits = match.group(1)
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))
    raise ValueError(f"cannot read colour {value!r}")


def to_hex(rgb):
    return "{:02x}{:02x}{:02x}".format(*rgb)


def floor_for(font_size, weight):
    """WCAG large text: 24px, or 18.66px when bold."""
    text = str(weight)
    bold = text in {"bold", "bolder"} or (text.isdigit() and int(text) >= 700)
    if font_size >= 24 or (bold and font_size >= 18.66):
        return AA_LARGE_OR_UI
    return AA_NORMAL


def _colours(crop):
    found = crop.getcolors(maxcolors=MAX_COLOURS)
    if found is None:                       # too many distinct colours: quantise
        found = crop.quantize(colors=256).convert("RGB").getcolors(maxcolors=MAX_COLOURS)
    return found or []


def background_of(crop, text_hex, distance):
    """The ground under a text rect, or None when the instrument cannot say."""
    colours = _colours(crop)
    total = sum(count for count, _ in colours)
    if not total:
        return None
    survivors = [(count, rgb) for count, rgb in colours
                 if hyab(text_hex, to_hex(rgb)) > distance]
    kept = sum(count for count, _ in survivors)
    if not survivors or kept < MIN_BACKGROUND_SHARE * total:
        return None
    dominant = max(survivors)[1]
    worst = min(ratio(text_hex, to_hex(rgb)) for _, rgb in survivors)
    return {"dominant": dominant, "share": kept / total, "worst": worst}


def judge(record, run_dir, distance=DEFAULT_TEXT_DISTANCE):
    """One verdict per text box, over every state that carries the probe."""
    run_dir = pathlib.Path(run_dir)
    results = []
    for entry in record["captured"]:
        boxes = (entry.get("probes") or {}).get("text-boxes")
        if not boxes or not entry.get("file") or isinstance(boxes, dict):
            continue
        image = Image.open(run_dir / entry["file"]).convert("RGB")
        dpr = entry.get("dpr", 1)
        for box in boxes:
            x, y, w, h = (v * dpr for v in box["rect"])
            left, top = max(0, int(x)), max(0, int(y))
            right = min(image.width, int(x + w))
            bottom = min(image.height, int(y + h))
            if right <= left or bottom <= top:
                continue
            text_hex = to_hex(parse_css_color(box["color"]))
            floor = floor_for(box["font_size"], box["weight"])
            found = background_of(image.crop((left, top, right, bottom)),
                                  text_hex, distance)
            if found is None:
                results.append({"state": entry["name"], "path": box["path"],
                                "ratio": None, "worst": None, "floor": floor,
                                "verdict": "indeterminate", "text": box.get("text", "")})
                continue
            measured = ratio(text_hex, to_hex(found["dominant"]))
            results.append({"state": entry["name"], "path": box["path"],
                            "ratio": measured, "worst": found["worst"],
                            "floor": floor,
                            "verdict": "pass" if measured >= floor else "fail",
                            "text": box.get("text", "")})
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="WCAG contrast for every text box, off the real pixels.")
    parser.add_argument("manifest", help="path to a run's manifest.json")
    parser.add_argument("--text-distance", type=float, default=DEFAULT_TEXT_DISTANCE,
                        help="OKLab HyAB distance below which a colour counts as "
                             "the text itself rather than its ground. Not a "
                             "measured value; revisit against real runs")
    args = parser.parse_args(argv)

    path = pathlib.Path(args.manifest)
    try:
        record = manifest.read(path)
    except manifest.ManifestError as exc:
        print(exc, file=sys.stderr)
        return 2

    results = judge(record, path.parent, args.text_distance)
    failed = [r for r in results if r["verdict"] == "fail"]
    unclear = [r for r in results if r["verdict"] == "indeterminate"]
    for row in failed:
        print(f"[FAIL] {row['state']} {row['path']}: "
              f"{row['ratio']:.2f}:1 (floor {row['floor']}:1)  {row['text']!r}")
    for row in unclear:
        print(f"[????] {row['state']} {row['path']}: "
              f"no readable ground under this box  {row['text']!r}")
    print(f"{len(results)} boxes, {len(failed)} failed, "
          f"{len(unclear)} indeterminate")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] Step 4: Run the test to verify it passes

Run: `cd design && python3 -m unittest tests.test_capture_contrast -v`
Expected: PASS

- [ ] Step 5: Verify it end to end against a real capture

`page` resolves relative to the states.json that names it, so the declaration is written beside the fixtures.

```bash
cd ~/harness/agent-harness
SCRATCH=$(mktemp -d)
for CASE in contrast_fail contrast_pass; do
  cat > "$SCRATCH/$CASE.json" <<JSON
{"page": "$PWD/design/tests/fixtures/capture/$CASE.html",
 "states": [{"name": "text", "probes": ["text-boxes"]}]}
JSON
  design/capture/.venv/bin/python design/capture/cli.py \
    --states "$SCRATCH/$CASE.json" --out "$SCRATCH/runs-$CASE"
  RUN=$(ls -d "$SCRATCH/runs-$CASE"/*/ | tail -1)
  design/capture/.venv/bin/python design/capture/contrast_pixels.py "$RUN/manifest.json"
  echo "$CASE exit: $?"
done
```

Expected: `contrast_fail` exits 1 with one `[FAIL]` line naming `p#quiet` at roughly 2.2:1 against a floor of 4.5. `contrast_pass` exits 0 with `0 failed, 0 indeterminate`.

- [ ] Step 6: Commit

```bash
git add design/capture/contrast_pixels.py design/tests/test_capture_contrast.py \
        design/tests/fixtures/capture/contrast_pass.html \
        design/tests/fixtures/capture/contrast_fail.html
git commit -m "Add the pixel-contrast consumer

Without a consumer, capture would solve the cheap half of iteration and
leave the expensive half where it was. Decision 0003 priced that half at
thirteen screenshots and a hand-written script, invalidated by any change to
the shader, the exposure, the scrim or the text colour.

Hex pairs cannot answer this: the ground under the text is whatever the
shader drew at that scroll position and that instant, so the judgement has to
come off the PNG.

The rule is one sentence: drop colours within a HyAB distance of the declared
text colour, judge against the most common colour left. Antialiased glyph
edges are always a minority of a text rect, so the dominant colour is the
ground; taking the worst pixel would fail every box on its own antialiasing.
A box whose survivors are under a fifth of the crop is indeterminate, named
and counted rather than rounded to green.

The distance defaults to 0.10 and is not a measured value. It is exposed as a
flag and must be revisited against real runs, never against these fixtures."
```

---

### Task 9: the real page, thirteen states

Files:
- Create: `design/capture/examples/x-webdesign-lab.states.json`
- Test: manual, recorded in the commit message. This task's deliverable is evidence, not code.

Interfaces:
- Consumes: everything above.
- Produces: the example declaration, plus the numbers that go into Task 10's decisions record.

Note on the path: the page lives in a sibling checkout, so the example resolves `../../../../x-webdesign-lab/report/index.html` from `design/capture/examples/`. That assumes `~/harness/x-webdesign-lab` sits next to `~/harness/agent-harness`. State the assumption in the file's own `README` line rather than hiding it.

- [ ] Step 1: Confirm the sibling checkout is there

Run: `ls ~/harness/x-webdesign-lab/report/index.html`
Expected: the path prints. If it does not, stop and report: Task 9 cannot run and Tasks 1 to 8 stand on their own.

- [ ] Step 2: Write the declaration

Create `design/capture/examples/x-webdesign-lab.states.json`:

```json
{
  "page": "../../../../x-webdesign-lab/report/index.html",
  "defaults": {
    "viewport": [1440, 900],
    "dpr": 2,
    "wait": ["fonts", "networkidle"],
    "settle": {"timeout": 9000, "quiet_frames": 3},
    "compare": {"threshold": 0.2, "max_diff_ratio": 0.002}
  },
  "states": [
    {"name": "hero",          "scroll": 0.00, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "hero-late",     "scroll": 0.06, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "findings-top",  "scroll": 0.14, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "findings-mid",  "scroll": 0.22, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "stack-enter",   "scroll": 0.30, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "stack-mid",     "scroll": 0.38, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "stack-exit",    "scroll": 0.46, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "method-1",      "scroll": 0.54, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "method-3",      "scroll": 0.62, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "signal",        "scroll": 0.72, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "sources",       "scroll": 0.86, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "footer",        "scroll": 1.00, "mask": ["#stage"], "probes": ["text-boxes"]},
    {"name": "hero-mobile",   "scroll": 0.00, "viewport": [390, 844], "mask": ["#stage"],
     "probes": ["text-boxes"]}
  ]
}
```

- [ ] Step 3: Run it and read the result

```bash
cd ~/harness/agent-harness
design/capture/.venv/bin/python design/capture/cli.py \
  --states design/capture/examples/x-webdesign-lab.states.json \
  --out design/capture/runs
```

Expected: thirteen PNGs, one contact sheet, one manifest. Exit 0, or exit 1 with a named cause. Record which.

Check the manifest carries what the acceptance conditions ask for:

```bash
RUN=$(ls -d design/capture/runs/*/ | tail -1)
python3 - "$RUN" <<'PY'
import json, pathlib, sys
run = pathlib.Path(sys.argv[1])
m = json.loads((run / "manifest.json").read_text())
env = m["environment"]
print("chromium:", env["chromium"])
print("os:", env["os"])
print("gl_renderer:", env["gl_renderer"])
print("parallel:", env["parallel"])
print("states:", len(m["captured"]))
print("sheets:", m["sheets"])
for e in m["captured"]:
    print(f"  {e['name']:<15} settled={e['settled']} {e['settle_ms']}ms "
          f"scrollY={e['scroll_actual']} warnings={e['warnings']} error={e['error']}")
PY
```

- [ ] Step 4: Run the contrast consumer over that run

```bash
design/capture/.venv/bin/python design/capture/contrast_pixels.py "$RUN/manifest.json"
```

Expected: a per-box verdict at the same scroll positions decision 0003 swept. Record the box count, the failure count and the indeterminate count. Compare the box count against the 292 that decision recorded and note whether they are in the same range; they will not match exactly, because that sweep hid the content layer and this one does not.

- [ ] Step 5: Take a baseline and prove the compare loop

```bash
design/capture/.venv/bin/python design/capture/cli.py \
  --states design/capture/examples/x-webdesign-lab.states.json \
  --out design/capture/runs --compare --baseline design/capture/baseline
```

Expected: exit 1, every state reported `new`.

Run it again unchanged.
Expected: exit 0, every state `pass`. If some states are `fail` on an unchanged page, that is a real finding about settle stability on this page: record which states, and their diff ratios, rather than raising the threshold to make it green.

- [ ] Step 6: Confirm the whole suite and the additions-only property

Run: `cd design && python3 -m unittest discover -s tests`
Expected: OK

Run: `cd ~/harness/agent-harness && git status --short design/`
Expected: only untracked additions under `design/capture/` and `design/tests/`, and no `M` line anywhere.

- [ ] Step 7: Commit

```bash
git add design/capture/examples/x-webdesign-lab.states.json
git commit -m "Add the thirteen-state declaration for the field report page

Run against ~/harness/x-webdesign-lab/report/index.html, which the example
reaches as a sibling checkout. Records what the run actually produced: state
count, settle times, scroll convergence, GL renderer, and the contrast
consumer's verdict count at the same positions decision 0003 swept by hand.

runs/ and baseline/ stay out of git; the declaration is the part worth
keeping."
```

---

### Task 10: the decisions record

Files:
- Create: `docs/decisions/units/d-ah-20260802-011.md`
- Modify (separate commit, after the record lands): `docs/STATUS.md` and `docs/TODO.md`

The additions-only constraint in the Global Constraints section covers `design/` only. Governance records are updated normally: the completed work moves out of TODO and into the decisions ledger, and STATUS is rewritten to the current snapshot.

- [ ] Step 1: Confirm the next free id

Run: `ls docs/decisions/units | tail -3`
Expected: the highest existing id for today. Use the next number.

- [ ] Step 2: Write the record

Create `docs/decisions/units/d-ah-20260802-011.md`, filling every field from what Task 9 actually measured. Any field that cannot be filled honestly is written as UNKNOWN, never guessed.

```markdown
# d-ah-20260802-011

- id: d-ah-20260802-011
- question: <fill: what design/capture is for and what it deliberately does not do>
- choice: <fill: the layers, the two observations that replaced two detections, the exit codes, and the numbers Task 9 measured>
- rejected:
  - Detect window.lenis and call its scrollTo ── rejected because lenis.min.js takes that name for version metadata while the page's instance never reaches window, so the test always passes and the call is always undefined.
  - Wait a fixed 400ms for settle ── rejected because the page eases five values at coefficients near 0.055, which needs about 1.4s at 60fps to come within one per cent.
  - Compare on sha256 equality ── rejected because one Chromium point release turns every state red at once, and a check that has gone red once stops being read.
  - Run states in parallel by default ── rejected because the page permanently lowers its own render resolution from its first ninety frame intervals, so concurrency changes the picture.
  - Build in x-webdesign-lab first and promote later ── rejected because the work is purely additive, so a later move buys no risk reduction and costs the move.
  - Claim this addresses reproducibility across projects ── rejected by the four-seat panel: the manifest is keyed to one page's asset hashes and carries no signal to a later project. That half went to the absorption spec.
- unknown-then: <fill: the spec's five unknowns, plus the text-distance default this plan introduced, plus whatever Task 9 turned up>
- retrigger: <fill: when the thresholds get revisited against accumulated runs, when a second consumer appears and contrast_pixels.py may move up a level, when headless WebGL is measured against the real machine, when the shader accent mismatch is ruled on>
- confirmation: <fill: the acceptance conditions that passed, the test counts, the commits>
- provenance: date=2026-08-02; actor=<fill>; model=<fill>; basis=`docs/superpowers/specs/2026-08-02-design-capture-design.md`, `docs/superpowers/plans/2026-08-02-design-capture.md`, the Task 9 run manifest; kind=<fill>
```

- [ ] Step 3: Validate the record

Run: `python3 scripts/check_decision_records.py`
Expected: exit 0

- [ ] Step 4: Commit, on its own

```bash
git add docs/decisions/units/d-ah-20260802-011.md
git commit -m "Record the design/capture decision"
```

One decision, one commit. The commit is the only external attestation of when the record was fixed.

- [ ] Step 5: Update the governance snapshot, in a second commit

Find where this repository keeps STATUS and TODO rather than assuming a path:

Run: `ls docs/STATUS.md docs/TODO.md`

Move the completed item out of TODO (it now lives in the decisions ledger, not as a checked-off line), and rewrite STATUS to the current snapshot including whatever Task 9 left open.

```bash
git add docs/STATUS.md docs/TODO.md
git commit -m "Move design/capture out of the queue and into the snapshot"
```

---

## Acceptance conditions, mapped to tasks

The spec's seventeen conditions and where each is proved:

| # | condition | where |
| --- | --- | --- |
| 1 | validation exits 2 without launching | T7, `ValidationExitTest` asserts `runner.run` was never called |
| 2 | observed settle catches the converged colour, a fixed 400ms does not | T5, `test_a_lagging_colour_is_captured_after_it_converges` and its fixed-wait pair |
| 3 | masked ticking canvas settles, unmasked warns and still writes | T5 |
| 4 | scrollY converges within 2px, a stuck page warns and records | T5 |
| 5 | `parallel: 1` recorded, replay runs at the recorded value | T7 |
| 6 | a missing baseline reports `new` and does not pass | T7 |
| 7 | threshold behaviour across identical, one-pixel, and ratio 0 | T2 |
| 8 | mask hides a difference inside it, not outside | T2 |
| 9 | a failure writes a diff image with the changed area painted | T2 |
| 10 | text boxes returned, hidden elements not | T6 |
| 11 | contrast fails on a known-bad fixture, greens on a known-good one | T8 |
| 12 | a dead state is a red tile, others capture, exit non-zero | T5 and T7 |
| 13 | tile count equals state count, 17 splits into 2 | T3 and T7 |
| 14 | manifest carries GL renderer, Chromium, OS, parallel | T5 and T7 |
| 15 | no existing file modified, additions confined | T9 step 6 |
| 16 | the suite is green and four layers need no browser | T9 step 6 |
| 17 | thirteen states against the real page, contrast verdict at the same positions | T9 |

## Deviations from the spec, all deliberate

- Test files are split per module (`test_capture_states.py` and so on) rather than one `test_capture.py`. Acceptance 16 constrains the run, not the file count.
- Contact sheets are always numbered `contact-sheet-<n>.png` and the manifest key is `sheets`, a list. The spec named a single `contact-sheet.png`, which cannot survive the split at sixteen.
- A sixth fixture, `stuck.html`, was added. Acceptance 4 needs both a page that converges and a page that does not, and the spec's table listed only five files.
- `contrast_pixels.py` needed a background-selection rule the spec left open. The rule is stated in Task 8 and introduces one new untuned constant, `--text-distance`, which is recorded as an unknown rather than presented as measured.
- The spec says the defaults 0.2 and 0.002 both match Playwright. Only `threshold` 0.2 does; Playwright leaves `maxDiffPixelRatio` unset. 0.002 is this unit's own choice and is treated as untuned.
