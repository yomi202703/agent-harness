#!/usr/bin/env python3
"""Gate checks over a shelf run directory."""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SOURCES_PATH = ROOT / "reference" / "sources.json"
PASS = "PASS"
BLOCK = "BLOCK"
REQUIRES_DECISION = "REQUIRES_DECISION"
AB = {"A", "B"}
FETCH_TIMEOUT = 10
FETCH_UA = "exsource-gate/1"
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
        if klass != source_id and doc.get("source") != source_id:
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


def http_status(url: str) -> int:
    headers = {"User-Agent": FETCH_UA}
    last_err = None
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
                return getattr(resp, "status", None) or resp.getcode()
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 405, 501):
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
    rows = rows_for_run(shelf, run_id)
    urls: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for url in row.get("source-urls") or []:
            if isinstance(url, str) and url and url not in seen:
                seen.add(url)
                urls.append(url)
    failures: list[str] = []
    ok_n = 0
    for url in urls:
        if is_wayback(url):
            ok_n += 1
            continue
        try:
            status = http_status(url)
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{url}:{exc}")
            continue
        if 200 <= status < 300:
            ok_n += 1
        else:
            failures.append(f"{url}:http {status}")
    if failures:
        return BLOCK, f"failures {len(failures)} ok {ok_n}"
    return PASS, f"n {len(urls)}"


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
    if not isinstance(data, dict) or data.get("by") not in ("owner", "skill"):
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
            if doc.get("grade") not in AB:
                continue
            seen = doc.get("seen-in-shelf")
            if not seen:
                continue
            entry = by_key.get(doc.get("key"))
            if isinstance(entry, dict) and entry.get("status") == "rejected":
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
    blocked = 0
    for name in CHECK_NAMES:
        status, detail = run_check(name, shelf, args.run)
        emit(status, name, detail)
        if status != PASS:
            blocked += 1
    if blocked:
        print(f"GATE BLOCK n={blocked}")
        return 1
    print("GATE PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
