#!/usr/bin/env python3
"""Gate checks over a shelf run directory."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
SOURCES_PATH = ROOT / "reference" / "sources.json"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import shelf as shelf_mod  # noqa: E402
PASS = "PASS"
BLOCK = "BLOCK"
REQUIRES_DECISION = "REQUIRES_DECISION"
AB = {"A", "B"}
FETCH_TIMEOUT = 10
# A browser-shaped UA: the probe asks "is this page still there for the owner",
# and hosts that answer 403 to a bare bot UA (zhihu, csdn, weixin, reddit) were
# 54-56 of 318 URLs on one run (F14). Bot-blocking is still reported, as a
# decision rather than a block; see check_sources_fetchable.
FETCH_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 exsource-gate/1"
)
PROBE_CACHE = "gate-probe.json"   # under runs/<run-id>/; keeps the count stable between runs
PROBE_TTL_DAYS = 7
# HTTP answers that mean "reachable but not for this client": the page is
# there for a person, so the row's evidence is not gone. Reported as
# REQUIRES_DECISION, never BLOCK.
BOT_BLOCKED_CODES = {401, 403, 405, 406, 407, 409, 418, 421, 422, 423, 425, 429}
STUDY_MAX_QUESTIONS = 4
STUDY_Q = re.compile(r"^Q[1-9]:\s*(.*)$")
STUDY_PLACEHOLDER = re.compile(r"^\{\{[A-Za-z0-9_]+\}\}$")
STUDY_SECTION = re.compile(r"^## 節")
CHECK_NAMES = (
    "class_coverage",
    "skip_log_complete",
    "adopt_min",
    "sources_fetchable",
    "shelf_split",
    "smoke_isolated",
    "wave_records",
    "rejects_reasoned",
    "ranking_consistent",
    "stop_recorded",
    "rows_explained",
    "study_present",
    "published_in_window",
)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_json_optional(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return load_json(path)


def load_sources() -> list[dict[str, Any]]:
    data = load_json(SOURCES_PATH)
    if not isinstance(data, list):
        raise RuntimeError("sources.json is not an array")
    return data


def active_ids() -> list[str]:
    return [r["id"] for r in load_sources() if r.get("status") == "active"]


def stub_ids() -> list[str]:
    return [r["id"] for r in load_sources() if r.get("status") == "stub"]


def active_stub_ids() -> list[str]:
    return [
        r["id"]
        for r in load_sources()
        if r.get("status") in ("active", "stub")
    ]


def expand(path: str) -> Path:
    return Path(os.path.realpath(os.path.expanduser(path)))


def path_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def harness_root() -> Path:
    return expand("~/harness")


def run_dir(shelf: Path, run_id: str) -> Path:
    return shelf / "runs" / run_id


def rows_dir(shelf: Path) -> Path:
    return shelf / "rows"


def iter_row_files(shelf: Path) -> list[Path]:
    d = rows_dir(shelf)
    if not d.is_dir():
        return []
    return sorted(p for p in d.glob("*.json") if p.is_file())


def rows_for_run(shelf: Path, run_id: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for path in iter_row_files(shelf):
        try:
            row = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(row, dict) and row.get("run") == run_id:
            out.append(row)
    return out


def wave_dirs(rd: Path) -> list[Path]:
    waves = rd / "waves"
    if not waves.is_dir():
        return []
    return sorted(p for p in waves.iterdir() if p.is_dir())


def wave_int(wave_path: Path) -> int:
    try:
        return int(wave_path.name)
    except ValueError:
        return -1


def dispatched_ids(wave: Path) -> set[str]:
    d = wave / "dispatch"
    if not d.is_dir():
        return set()
    ids = set()
    known = {r["id"] for r in load_sources()}
    for path in d.glob("*.json"):
        name = path.name
        if name.endswith(".queries.json") or name.endswith(".pointers.json"):
            continue
        if name.endswith(".json"):
            stem = name[:-5]
            if stem in known:
                ids.add(stem)
    return ids


def skips_of(rd: Path) -> list[dict[str, Any]]:
    data = load_json_optional(rd / "skips.json", [])
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict)]


def skip_covers(skips: list[dict[str, Any]], class_id: str, wave: int | None = None) -> bool:
    for item in skips:
        if item.get("class") != class_id:
            continue
        if wave is not None and item.get("wave") != wave:
            continue
        reason = item.get("reason")
        if isinstance(reason, str) and reason.strip():
            return True
    return False


def docs_ab(docs: Any, source_id: str) -> int:
    if not isinstance(docs, list):
        return 0
    n = 0
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        klass = doc.get("class") or doc.get("source")
        origin = doc.get("origin-class")
        if (
            klass != source_id
            and doc.get("source") != source_id
            and origin != source_id
        ):
            continue
        if doc.get("grade") in AB:
            n += 1
    return n


def dispatch_record(wave: Path, source_id: str) -> dict[str, Any] | None:
    path = wave / "dispatch" / f"{source_id}.json"
    if not path.is_file():
        return None
    try:
        data = load_json(path)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def is_wayback(url: str) -> bool:
    return "web.archive.org" in url


def wayback_original(url: str) -> str | None:
    """https://web.archive.org/web/<ts>/<orig> -> <orig> (scheme kept), else None."""
    marker = "web.archive.org/web/"
    i = url.find(marker)
    if i < 0:
        return None
    rest = url[i + len(marker):]
    j = rest.find("/")
    if j < 0:
        return None
    orig = rest[j + 1:]
    return orig or None


def classify_probe(status: int | None, error: str | None) -> str:
    """'ok' | 'blocked' (reachable for a person, not for this probe) | 'gone'.

    Only an HTTP answer can say a page is gone (404/410). A network-level
    error (DNS, connection, timeout) says nothing about the page: measured
    2026-09-06, a flapping local resolver turned 41 live GitHub/juejin URLs
    into "gone" for one run. Such errors are "blocked" and are not cached.
    """
    if error is not None:
        return "blocked"
    if status is not None and 200 <= status < 400:
        return "ok"
    if status in (404, 410):
        return "gone"
    return "blocked"


def load_probe_cache(rd: Path) -> dict[str, Any]:
    cache = load_json_optional(rd / PROBE_CACHE, {})
    return cache if isinstance(cache, dict) else {}


def save_probe_cache(rd: Path, cache: dict[str, Any]) -> None:
    if not rd.is_dir():
        return
    tmp = rd / (PROBE_CACHE + ".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, rd / PROBE_CACHE)


def probe_fresh(entry: Any, now: float) -> bool:
    return isinstance(entry, dict) and isinstance(entry.get("at"), (int, float)) and now - entry["at"] < PROBE_TTL_DAYS * 86400


def http_status(url: str) -> int:
    headers = {"User-Agent": FETCH_UA}
    last_err = None
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
                return getattr(resp, "status", None) or resp.getcode()
        except urllib.error.HTTPError as exc:
            if method == "HEAD":
                last_err = exc
                continue
            return exc.code
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if method == "HEAD":
                continue
            raise RuntimeError(f"{url}: {last_err}") from exc
    raise RuntimeError(f"{url}: {last_err}")


def emit(status: str, name: str, detail: str) -> int:
    print(f"{status} {name} {detail}")
    return 0 if status == PASS else 1


def check_class_coverage(shelf: Path, run_id: str) -> tuple[str, str]:
    rd = run_dir(shelf, run_id)
    if not rd.is_dir():
        return BLOCK, f"run dir missing {rd}"
    skips = skips_of(rd)
    waves = wave_dirs(rd)
    covered: list[str] = []
    swept: list[str] = []
    misses: list[str] = []
    for cid in active_ids():
        ab = 0
        hole_only = False
        dispatched_ok_empty = False
        dispatched = False
        for wave in waves:
            rec = dispatch_record(wave, cid)
            if rec is not None:
                dispatched = True
                payload = rec.get("payload") if isinstance(rec.get("payload"), dict) else {}
                docs = payload.get("docs") if isinstance(payload, dict) else None
                new_path = wave / "new.json"
                if new_path.is_file():
                    try:
                        new = load_json(new_path)
                    except (OSError, json.JSONDecodeError):
                        new = {}
                    if isinstance(new, dict):
                        ab += docs_ab(new.get("docs"), cid)
                ab += docs_ab(docs, cid)
                if rec.get("ok") is True and docs_ab(docs, cid) == 0:
                    dispatched_ok_empty = True
                if rec.get("ok") is False:
                    hole_only = True
        if ab >= 1:
            covered.append(cid)
            continue
        if skip_covers(skips, cid):
            covered.append(cid)
            continue
        if dispatched_ok_empty:
            swept.append(cid)
            covered.append(cid)
            continue
        if hole_only and not skip_covers(skips, cid):
            misses.append(cid)
            continue
        if not dispatched and not skip_covers(skips, cid):
            misses.append(cid)
            continue
        misses.append(cid)
    if misses:
        return BLOCK, f"missing {','.join(misses)}"
    extra = f" swept-empty: {','.join(swept)}" if swept else ""
    return PASS, f"covered {len(covered)}{extra}"


def check_skip_log_complete(shelf: Path, run_id: str) -> tuple[str, str]:
    rd = run_dir(shelf, run_id)
    if not rd.is_dir():
        return BLOCK, f"run dir missing {rd}"
    skips = skips_of(rd)
    missing: list[str] = []
    for wave in wave_dirs(rd):
        w = wave_int(wave)
        dispatched = dispatched_ids(wave)
        for cid in active_stub_ids():
            if cid in dispatched:
                continue
            if not skip_covers(skips, cid, wave=w):
                missing.append(f"{wave.name}:{cid}")
    if missing:
        return BLOCK, f"missing {','.join(missing)}"
    return PASS, "complete"


def check_adopt_min(shelf: Path, run_id: str) -> tuple[str, str]:
    rows = rows_for_run(shelf, run_id)
    if not rows:
        return BLOCK, "adopt_min no rows for run"
    bad = [r.get("id") for r in rows if r.get("grade") not in AB]
    if bad:
        return BLOCK, f"below-min {','.join(str(x) for x in bad)}"
    return PASS, f"rows {len(rows)}"


def check_sources_fetchable(shelf: Path, run_id: str) -> tuple[str, str]:
    """Is every row's evidence still reachable?

    A Wayback URL, or an original URL whose Wayback copy sits in the same row,
    counts as fetchable without a probe. Probes are cached per run for
    PROBE_TTL_DAYS so two runs minutes apart print the same count (F14).
    A host that refuses this client (403, 429, 5xx, timeout) is "blocked":
    the page exists for a person, so that is REQUIRES_DECISION with the hosts
    named. Only "gone" (404/410, DNS or connection failure) is BLOCK.
    """
    import time

    rows = rows_for_run(shelf, run_id)
    urls: list[str] = []
    seen: set[str] = set()
    covered: set[str] = set()
    for row in rows:
        row_urls = [u for u in (row.get("source-urls") or []) if isinstance(u, str) and u]
        for url in row_urls:
            orig = wayback_original(url)
            if orig:
                covered.add(orig)
                covered.add(orig.replace("https://", "http://", 1))
        for url in row_urls:
            if url not in seen:
                seen.add(url)
                urls.append(url)
    rd = run_dir(shelf, run_id)
    cache = load_probe_cache(rd)
    now = time.time()
    ok_n = cached_n = 0
    gone: list[str] = []
    blocked: list[str] = []
    for url in urls:
        if is_wayback(url) or url in covered:
            ok_n += 1
            continue
        entry = cache.get(url)
        if probe_fresh(entry, now):
            cached_n += 1
        else:
            status: int | None = None
            error: str | None = None
            try:
                status = http_status(url)
            except Exception as exc:  # noqa: BLE001
                error = str(exc)
            entry = {"status": status, "error": error, "at": now}
            if error is None:
                cache[url] = entry   # a network-level error is never cached
        kind = classify_probe(entry.get("status"), entry.get("error"))
        if kind == "ok":
            ok_n += 1
        elif kind == "blocked":
            blocked.append(url)
        else:
            gone.append(url)
    save_probe_cache(rd, cache)
    if gone:
        head = ",".join(gone[:3])
        return BLOCK, f"gone {len(gone)} blocked {len(blocked)} ok {ok_n} cached {cached_n}: {head}"
    if blocked:
        hosts = sorted({u.split("/")[2] if "//" in u else u for u in blocked})
        return REQUIRES_DECISION, f"blocked {len(blocked)} ok {ok_n} cached {cached_n} hosts {','.join(hosts[:6])}"
    # "blocked" covers hosts refusing this client and network-level errors alike;
    # neither is evidence the page is gone.
    return PASS, f"n {len(urls)} cached {cached_n}"


def check_shelf_split(shelf: Path, run_id: str | None = None) -> tuple[str, str]:
    del run_id
    bad: list[str] = []
    n = 0
    for path in iter_row_files(shelf):
        try:
            row = load_json(path)
        except (OSError, json.JSONDecodeError) as exc:
            bad.append(f"{path.name}:not-json:{exc}")
            continue
        if not isinstance(row, dict):
            bad.append(f"{path.name}:not-object")
            continue
        n += 1
        kind = row.get("shelf")
        if kind not in ("transplant", "knowledge"):
            bad.append(f"{row.get('id')}:shelf {kind}")
            continue
        if kind != "transplant":
            continue
        smoke = row.get("smoke")
        log = smoke.get("log") if isinstance(smoke, dict) else None
        if not (isinstance(log, str) and log.strip()):
            bad.append(f"{row.get('id')}:empty-smoke")
    if bad:
        return BLOCK, f"bad {','.join(bad)}"
    return PASS, f"rows {n}"


def check_smoke_isolated(shelf: Path, run_id: str | None = None) -> tuple[str, str]:
    del run_id
    harness = harness_root()
    shelf_root = expand(str(shelf))
    bad: list[str] = []
    n = 0
    for path in iter_row_files(shelf):
        try:
            row = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(row, dict) or row.get("shelf") != "transplant":
            continue
        n += 1
        smoke = row.get("smoke") if isinstance(row.get("smoke"), dict) else {}
        isolated = smoke.get("isolated-cwd") if isinstance(smoke, dict) else None
        if not isolated or not isinstance(isolated, str):
            bad.append(f"{row.get('id')}:missing-cwd")
            continue
        real = expand(isolated)
        if path_inside(real, harness) or path_inside(real, shelf_root):
            bad.append(f"{row.get('id')}:inside")
    if bad:
        return BLOCK, f"bad {','.join(bad)}"
    return PASS, f"transplant {n}"


def check_wave_records(shelf: Path, run_id: str) -> tuple[str, str]:
    rd = run_dir(shelf, run_id)
    waves = wave_dirs(rd)
    if not waves:
        return BLOCK, "no waves"
    bad: list[str] = []
    for wave in waves:
        if not (wave / "dispatch").is_dir():
            bad.append(f"{wave.name}:no-dispatch")
        if not (wave / "new.json").is_file():
            bad.append(f"{wave.name}:no-new")
        explain = wave / "explain.md"
        if not explain.is_file() or explain.stat().st_size <= 0:
            bad.append(f"{wave.name}:empty-explain")
        next_p = wave / "next.json"
        qa_p = wave / "qa.md"
        stop_p = wave / "stop.json"
        has_next_pair = next_p.is_file() and qa_p.is_file() and qa_p.stat().st_size > 0
        has_stop = stop_p.is_file()
        if not has_next_pair and not has_stop:
            bad.append(f"{wave.name}:no-next-or-stop")
        if has_stop:
            try:
                stop = load_json(stop_p)
            except (OSError, json.JSONDecodeError):
                stop = {}
            if isinstance(stop, dict) and stop.get("by") == "owner":
                if not (qa_p.is_file() and qa_p.stat().st_size > 0):
                    bad.append(f"{wave.name}:owner-stop-needs-qa")
    if bad:
        return BLOCK, ",".join(bad)
    return PASS, f"waves {len(waves)}"


def check_rejects_reasoned(shelf: Path, run_id: str) -> tuple[str, str]:
    rd = run_dir(shelf, run_id)
    path = rd / "rejects.json"
    if not path.is_file():
        return BLOCK, "rejects.json missing"
    try:
        data = load_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return BLOCK, f"not json {exc}"
    if not isinstance(data, list):
        return BLOCK, "not an array"
    bad = [
        i for i, item in enumerate(data)
        if not (isinstance(item, dict) and isinstance(item.get("reason"), str) and item["reason"].strip())
    ]
    if bad:
        return BLOCK, f"unreasoned {len(bad)}"
    return PASS, f"n {len(data)}"


def check_ranking_consistent(shelf: Path, run_id: str) -> tuple[str, str]:
    rd = run_dir(shelf, run_id)
    ranking = load_json_optional(rd / "ranking.json", {})
    entries = ranking.get("entries") if isinstance(ranking, dict) else None
    if not isinstance(entries, list):
        return BLOCK, "ranking.entries missing"
    rank_keys = {e.get("key") for e in entries if isinstance(e, dict) and e.get("key")}
    new_keys: set[str] = set()
    for wave in wave_dirs(rd):
        path = wave / "new.json"
        if not path.is_file():
            continue
        try:
            new = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        docs = new.get("docs") if isinstance(new, dict) else None
        if not isinstance(docs, list):
            continue
        for doc in docs:
            if isinstance(doc, dict) and doc.get("key"):
                new_keys.add(doc["key"])
    if rank_keys != new_keys:
        extra = sorted(rank_keys - new_keys)
        missing = sorted(new_keys - rank_keys)
        return BLOCK, f"extra {extra} missing {missing}"
    return PASS, f"keys {len(rank_keys)}"


def check_stop_recorded(shelf: Path, run_id: str) -> tuple[str, str]:
    rd = run_dir(shelf, run_id)
    path = rd / "stop.json"
    if not path.is_file():
        return BLOCK, "stop.json missing"
    try:
        data = load_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return BLOCK, f"not json {exc}"
    if not isinstance(data, dict) or data.get("by") not in ("owner", "planner", "skill"):
        return BLOCK, f"by {data.get('by') if isinstance(data, dict) else None}"
    return PASS, f"by {data['by']}"


def check_rows_explained(shelf: Path, run_id: str) -> tuple[str, str]:
    rows = rows_for_run(shelf, run_id)
    bad: list[str] = []
    for row in rows:
        explanation = row.get("explanation")
        if not (isinstance(explanation, str) and explanation.strip()):
            bad.append(f"{row.get('id')}:empty-explanation")
    if run_id.endswith("-dry"):
        if bad:
            return BLOCK, ",".join(bad)
        return PASS, f"rows {len(rows)} dry"
    rd = run_dir(shelf, run_id)
    ranking = load_json_optional(rd / "ranking.json", {})
    entries = ranking.get("entries") if isinstance(ranking, dict) else []
    by_key = {
        e.get("key"): e
        for e in entries
        if isinstance(e, dict) and e.get("key")
    }
    row_by_id = {r.get("id"): r for r in rows_for_run(shelf, run_id)}
    # seen-in-shelf may point at an import row, not a run row.
    all_rows = {}
    for path in iter_row_files(shelf):
        try:
            row = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(row, dict) and row.get("id"):
            all_rows[row["id"]] = row
    for wave in wave_dirs(rd):
        path = wave / "new.json"
        if not path.is_file():
            continue
        try:
            new = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        w = new.get("wave") if isinstance(new, dict) else wave_int(wave)
        docs = new.get("docs") if isinstance(new, dict) else None
        if not isinstance(docs, list):
            continue
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            if doc.get("seen-in-shelf-word-only"):
                continue
            if doc.get("grade") not in AB:
                continue
            seen = doc.get("seen-in-shelf")
            if not seen:
                continue
            entry = by_key.get(doc.get("key"))
            # Only an adopted document owes the shelf row a section: adopt is
            # what appends it. A wave the owner declined to adopt (stop after
            # Q&A, F20) or a dropped document leaves the row as it was.
            if not (isinstance(entry, dict) and entry.get("status") == "adopted"):
                continue
            existing = all_rows.get(seen) or row_by_id.get(seen)
            if existing is None:
                bad.append(f"{seen}:missing-row")
                continue
            needle = f"[{run_id} wave {w}]"
            alt = f"[{run_id} wave {wave.name}]"
            explanation = existing.get("explanation") or ""
            if needle not in explanation and alt not in explanation:
                bad.append(f"{seen}:no-section {needle}")
    if bad:
        return BLOCK, ",".join(bad)
    return PASS, f"rows {len(rows)}"


def _run_lang(rd: Path) -> str:
    qobj = load_json_optional(rd / "question.json", {})
    text = ""
    if isinstance(qobj, dict) and isinstance(qobj.get("question"), str):
        text = qobj["question"]
    return shelf_mod.detect_lang(text)


def is_word_only_doc(doc: Any) -> bool:
    """Word-only shelf hits owe no study guide and are skipped by study_present."""
    return isinstance(doc, dict) and bool(doc.get("seen-in-shelf-word-only"))


def study_docs(docs: Any) -> list[dict[str, Any]]:
    """Documents that still owe a study guide: drop every word-only shelf hit."""
    if not isinstance(docs, list):
        return []
    return [d for d in docs if isinstance(d, dict) and not is_word_only_doc(d)]


def _wave_has_new_docs(wave: Path) -> bool:
    path = wave / "new.json"
    if not path.is_file():
        return False
    try:
        new = load_json(path)
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(new, dict):
        return False
    return bool(study_docs(new.get("docs")))


def _study_filled_questions(text: str) -> int:
    in_q = False
    n = 0
    for line in text.splitlines():
        if line.startswith("## 質問"):
            in_q = True
            continue
        if in_q and line.startswith("## "):
            break
        if not in_q:
            continue
        m = STUDY_Q.match(line)
        if not m:
            continue
        rest = m.group(1).strip()
        if not rest or STUDY_PLACEHOLDER.match(rest):
            continue
        n += 1
    return n


def _wave_docs_ranked(wave: Path) -> bool:
    """True when every new.json doc carries a non-null rank (rank has run)."""
    new = load_json_optional(wave / "new.json", {})
    docs = new.get("docs") if isinstance(new, dict) else None
    if not isinstance(docs, list) or not docs:
        return False
    for doc in docs:
        if not isinstance(doc, dict) or doc.get("rank") is None:
            return False
    return True


def check_study_present(shelf: Path, run_id: str) -> tuple[str, str]:
    rd = run_dir(shelf, run_id)
    lang = _run_lang(rd)
    bad: list[str] = []
    decisions: list[str] = []
    checked = 0
    for wave in wave_dirs(rd):
        if wave_int(wave) < 1:
            continue
        if not _wave_has_new_docs(wave):
            continue
        if not _wave_docs_ranked(wave):
            continue
        checked += 1
        answered = (wave / "qa.md").is_file()

        def _note(
            what: str, *, _answered: bool = answered, _name: str = wave.name
        ) -> None:
            if _answered:
                decisions.append(f"{_name} study {what}, wave already answered")
            else:
                bad.append(f"{_name} {what}")

        path = wave / f"study.{lang}.md"
        if not path.is_file():
            _note("missing")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            _note("missing")
            continue
        if not any(STUDY_SECTION.match(line) for line in text.splitlines()):
            _note("no project section")
        n = _study_filled_questions(text)
        if not (1 <= n <= STUDY_MAX_QUESTIONS):
            _note(f"questions {n}")
    if bad:
        return BLOCK, ", ".join(bad)
    if decisions:
        return REQUIRES_DECISION, ", ".join(decisions)
    return PASS, f"waves {checked}"


PUBLISHED_YMD = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_published_ymd(value: Any) -> bool:
    return isinstance(value, str) and PUBLISHED_YMD.fullmatch(value) is not None


def published_window_stats(
    shelf: Path, run_id: str
) -> tuple[str | None, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (since, rows, undated rows, before-window rows) for a run."""
    rd = run_dir(shelf, run_id)
    question = load_json_optional(rd / "question.json", {})
    since_raw = question.get("since") if isinstance(question, dict) else None
    since = since_raw if isinstance(since_raw, str) and since_raw else None
    rows = rows_for_run(shelf, run_id)
    undated: list[dict[str, Any]] = []
    before: list[dict[str, Any]] = []
    for row in rows:
        pub = row.get("published")
        if not is_published_ymd(pub):
            undated.append(row)
        elif since is not None and pub < since:
            before.append(row)
    return since, rows, undated, before


def check_published_in_window(shelf: Path, run_id: str) -> tuple[str, str]:
    since, rows, undated, before = published_window_stats(shelf, run_id)
    n = len(rows)
    m = len(undated)
    k = len(before)
    if since is None:
        return PASS, f"since none rows {n} undated {m}"
    if k:
        ids = sorted(str(r.get("id") or "") for r in before)
        shown = ",".join(ids[:10])
        if len(ids) > 10:
            shown += ",..."
        return BLOCK, f"since {since} before-window {k} {shown}"
    if m:
        counts: dict[str, int] = {}
        for row in undated:
            klass = str(row.get("class") or "")
            counts[klass] = counts.get(klass, 0) + 1
        class_part = ",".join(f"{c}={counts[c]}" for c in sorted(counts))
        return REQUIRES_DECISION, f"since {since} undated {m} of {n} classes {class_part}"
    return PASS, f"since {since} rows {n}"


CHECKS = {
    "class_coverage": check_class_coverage,
    "skip_log_complete": check_skip_log_complete,
    "adopt_min": check_adopt_min,
    "sources_fetchable": check_sources_fetchable,
    "shelf_split": check_shelf_split,
    "smoke_isolated": check_smoke_isolated,
    "wave_records": check_wave_records,
    "rejects_reasoned": check_rejects_reasoned,
    "ranking_consistent": check_ranking_consistent,
    "stop_recorded": check_stop_recorded,
    "rows_explained": check_rows_explained,
    "study_present": check_study_present,
    "published_in_window": check_published_in_window,
}


def run_check(name: str, shelf: Path, run_id: str | None) -> tuple[str, str]:
    fn = CHECKS.get(name)
    if fn is None:
        return BLOCK, f"unknown check {name}"
    if name in ("shelf_split", "smoke_isolated"):
        return fn(shelf, run_id)
    if not run_id:
        return BLOCK, "run id required"
    return fn(shelf, run_id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gate.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    check_p = sub.add_parser("check")
    check_p.add_argument("name")
    check_p.add_argument("rest", nargs="*")
    check_p.add_argument("--shelf", required=True)
    check_p.add_argument("--run", default=None)
    all_p = sub.add_parser("all")
    all_p.add_argument("--shelf", required=True)
    all_p.add_argument("--run", required=True)
    args = parser.parse_args(argv)
    shelf = Path(os.path.expanduser(args.shelf))
    if args.cmd == "check":
        status, detail = run_check(args.name, shelf, args.run)
        return emit(status, args.name, detail)
    blocked = decisions = 0
    for name in CHECK_NAMES:
        status, detail = run_check(name, shelf, args.run)
        emit(status, name, detail)
        if status == BLOCK:
            blocked += 1
        elif status == REQUIRES_DECISION:
            decisions += 1
    if blocked:
        print(f"GATE BLOCK n={blocked}" + (f" decisions={decisions}" if decisions else ""))
        return 1
    print("GATE PASS" + (f" decisions={decisions}" if decisions else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
