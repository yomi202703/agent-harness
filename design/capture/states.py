#!/usr/bin/env python3
"""The state model: read states.json, resolve defaults, validate.

This layer knows nothing about browsers, and that is the point. Everything it
rejects is rejected before Chromium is launched, so an invalid declaration
costs nothing. runner.py consumes what load() returns and never re-reads the
file, which is what keeps the browser layer free of parsing.
"""

import copy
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
    timeout = value.get("timeout")
    quiet = value.get("quiet_frames")
    _require(isinstance(timeout, int) and not isinstance(timeout, bool) and timeout > 0,
             f"{where}: settle.timeout must be a positive integer of milliseconds")
    _require(isinstance(quiet, int) and not isinstance(quiet, bool) and quiet >= 1,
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
        mask = list(mask)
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
            "viewport": copy.deepcopy(merged["viewport"]), "dpr": merged["dpr"],
            "wait": copy.deepcopy(merged["wait"]),
            "settle": copy.deepcopy(merged["settle"]),
            "compare": copy.deepcopy(merged["compare"]), "query": query,
            "mask": mask, "probes": probes,
        })

    return {"root": root, "states_path": states_path,
            "probes_dir": probes_dir, "states": resolved}
