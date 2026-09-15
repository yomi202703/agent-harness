#!/usr/bin/env python3
"""Run loop: waves, ranking, Q&A, adopt, stop."""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
SOURCES_PATH = ROOT / "reference" / "sources.json"
EXPLAIN_TMPL = ROOT / "templates" / "explain.md"
STUDY_TMPL = ROOT / "templates" / "study.md"
QA_TMPL = ROOT / "templates" / "qa.md"
BRIEF_PY = SCRIPTS / "brief.py"
DISPATCH_PY = SCRIPTS / "dispatch.py"
SHELF_PY = SCRIPTS / "shelf.py"
TRAWL_PY = Path.home() / "Projects" / "trawl" / "trawl.py"
DEFAULT_PARALLEL = 4
STAGGER_S = 2.0
WAVE_TIMEOUT = 1200
AB = {"A", "B"}
SMOKE_HEAD_LINES = 12
SMOKE_TAIL_LINES = 8
SMOKE_MAX_CHARS = 1600
TOKENISH = re.compile(
    r"(?i)("
    r"ghp_[A-Za-z0-9]{10,}"
    r"|github_pat_[A-Za-z0-9_]{10,}"
    r"|sk-[A-Za-z0-9_-]{10,}"
    r"|Bearer\s+[A-Za-z0-9._\-]+"
    r"|url_token=[^&\s\"']+"
    r"|https?://(?:www\.)?paypal\.com/[^\s\"')]+"
    r")"
)
GRADE_RANK = {"A": 0, "B": 1, "C": 2}
GH_KEY = re.compile(r"^gh:([^/]+)/([^/]+)")
HF_KEY = re.compile(r"^hf:([^/]+)/([^/]+)")
EXPLAIN_HEAD = re.compile(r"^## (\d+)\.\s+(.*)$")

sys.path.insert(0, str(SCRIPTS))
import canon  # noqa: E402
import dispatch as dispatch_mod  # noqa: E402
import gate as gate_mod  # noqa: E402
import shelf as shelf_mod  # noqa: E402


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_json_optional(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return load_json(path)


HOME_STR = str(Path.home())


def tildify_text(text: str) -> str:
    """Absolute home paths become `~/...` in every record written to the shelf
    (its leak-check hook rejects HOMEPATH hits); expand on use."""
    return text.replace(HOME_STR + "/", "~/").replace(HOME_STR, "~")


def tildify(data: Any) -> Any:
    if isinstance(data, str):
        return tildify_text(data)
    if isinstance(data, list):
        return [tildify(x) for x in data]
    if isinstance(data, dict):
        return {k: tildify(v) for k, v in data.items()}
    return data


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(tildify(data), ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> str:
    return dt.date.today().isoformat()


def load_sources() -> list[dict[str, Any]]:
    data = load_json(SOURCES_PATH)
    if not isinstance(data, list):
        raise RuntimeError("sources.json is not an array")
    return data


def active_rows() -> list[dict[str, Any]]:
    return [r for r in load_sources() if r.get("status") == "active"]


def active_ids() -> list[str]:
    return [r["id"] for r in active_rows()]


def class_ids_active_or_partner(
    sources: list[dict[str, Any]] | None = None,
) -> set[str]:
    rows = sources if sources is not None else load_sources()
    return {
        r["id"]
        for r in rows
        if r.get("status") in ("active", "partner") and isinstance(r.get("id"), str)
    }


def resolve_class(
    doc: dict[str, Any], sid: str, allowed: set[str]
) -> tuple[str, str | None]:
    """Keep payload class only when it is an active or partner source id.

    Otherwise class is the dispatching source id and the worker's word is
    returned as worker-class (None when it does not differ).
    """
    raw = doc.get("class")
    if isinstance(raw, str) and raw in allowed:
        klass = raw
    else:
        klass = sid
    worker = raw if isinstance(raw, str) and raw and raw != klass else None
    return klass, worker


def find_source(source_id: str) -> dict[str, Any] | None:
    for row in load_sources():
        if row.get("id") == source_id:
            return row
    return None


def effective_bind(row: dict[str, Any]) -> str | None:
    send = row.get("send-shape") or {}
    if isinstance(send, dict) and send.get("bind") is not None:
        return send.get("bind")
    return row.get("bind")


def wave_name(n: int) -> str:
    return f"{n:02d}"


def parse_wave(value: str) -> int:
    return int(value)


def run_dir(shelf: Path, run_id: str) -> Path:
    return shelf / "runs" / run_id


def wave_path(rd: Path, n: int) -> Path:
    return rd / "waves" / wave_name(n)


def existing_waves(rd: Path) -> list[int]:
    waves = rd / "waves"
    if not waves.is_dir():
        return []
    out: list[int] = []
    for p in waves.iterdir():
        if p.is_dir():
            try:
                out.append(int(p.name))
            except ValueError:
                continue
    return sorted(out)


def csv_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [x.strip() for x in value.split(",") if x.strip()]


def csv_join(items: list[str]) -> str:
    return ",".join(items)


def die(code: int, token: str) -> int:
    print(token, file=sys.stderr)
    return code


def parse_since_value(text: str) -> str | None:
    """Return YYYY-MM-DD when text is a calendar date, else None."""
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        parsed = dt.date.fromisoformat(text)
    except ValueError:
        return None
    if parsed.isoformat() != text:
        return None
    return text


def parse_published(value: Any) -> tuple[dt.date | None, bool]:
    """Return (UTC calendar date, unparseable).

    None is undated, not unparseable. Accepted: YYYY-MM-DD, or
    YYYY-MM-DDTHH:MM:SS[.fff]Z / with a numeric offset. Comparison is the
    calendar date in UTC.
    """
    if value is None:
        return None, False
    if not isinstance(value, str):
        return None, True
    text = value.strip()
    if not text:
        return None, True
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return dt.date.fromisoformat(text), False
        except ValueError:
            return None, True
    if "T" not in text:
        return None, True
    raw = text
    if raw.endswith("Z") or raw.endswith("z"):
        raw = raw[:-1] + "+00:00"
    else:
        compact = re.search(r"([+-])(\d{2})(\d{2})$", raw)
        if compact is not None and ":" not in raw[compact.start() :]:
            raw = raw[: compact.start()] + (
                f"{compact.group(1)}{compact.group(2)}:{compact.group(3)}"
            )
    try:
        parsed = dt.datetime.fromisoformat(raw)
    except ValueError:
        return None, True
    if parsed.tzinfo is None:
        return None, True
    return parsed.astimezone(dt.timezone.utc).date(), False


def fresh_date(doc: dict[str, Any]) -> str | None:
    """Freshness key: the later of a parseable `updated` and `published`,
    as an ISO calendar date, or None when neither parses. Used as the second
    rank key after grade; null sorts last."""
    dates = []
    for field in ("updated", "published"):
        date, _unparseable = parse_published(doc.get(field))
        if date is not None:
            dates.append(date)
    return max(dates).isoformat() if dates else None


def apply_since_window(
    docs: list[dict[str, Any]], since: str | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """Drop docs dated before since. Returns (kept, dropped records, undated)."""
    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    undated = 0
    since_date: dt.date | None = None
    if isinstance(since, str) and since:
        parsed = parse_since_value(since)
        if parsed is not None:
            since_date = dt.date.fromisoformat(parsed)
    for doc in docs:
        pub = doc.get("published")
        date, unparseable = parse_published(pub)
        if unparseable:
            print(
                f"PUBLISHED-UNPARSEABLE {doc.get('class')} {doc.get('key')} {pub}",
                file=sys.stderr,
            )
        if since_date is not None and date is not None and date < since_date:
            dropped.append(
                {
                    "key": doc.get("key"),
                    "class": doc.get("class"),
                    "published": pub,
                    "since": since,
                }
            )
            continue
        if date is None:
            undated += 1
        kept.append(doc)
    return kept, dropped, undated


def question_since(question: Any) -> str | None:
    if not isinstance(question, dict):
        return None
    value = question.get("since")
    if isinstance(value, str) and value.strip():
        return value
    return None


def question_class_ids(question: Any) -> list[str] | None:
    """Named classes from question.json, or None when absent or empty.

    None means an older run: every active source.
    """
    if not isinstance(question, dict):
        return None
    raw = question.get("classes")
    if not isinstance(raw, list) or not raw:
        return None
    return [c for c in raw if isinstance(c, str) and c]


def wanted_active_ids(question: Any) -> list[str]:
    """Active source ids the question named, else every active id."""
    named = question_class_ids(question)
    active = active_ids()
    if named is None:
        return active
    allowed = set(active)
    return [c for c in named if c in allowed]


def prior_keys(rd: Path, wave_n: int) -> set[str]:
    keys: set[str] = set()
    for n in existing_waves(rd):
        if n >= wave_n:
            continue
        data = load_json_optional(wave_path(rd, n) / "new.json", {})
        docs = data.get("docs") if isinstance(data, dict) else None
        if not isinstance(docs, list):
            continue
        for doc in docs:
            if isinstance(doc, dict) and doc.get("key"):
                keys.add(doc["key"])
    return keys


def _index_put(index: dict[str, str], k: str, row_id: str) -> None:
    if k and k not in index:
        index[k] = row_id


def shelf_url_index(shelf: Path) -> dict[str, str]:
    index: dict[str, str] = {}
    rows = shelf / "rows"
    if not rows.is_dir():
        return index
    for path in sorted(rows.glob("*.json")):
        try:
            row = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(row, dict) or not row.get("id"):
            continue
        rid = row["id"]
        for url in row.get("source-urls") or []:
            if not isinstance(url, str) or not url:
                continue
            k = canon.key(url)
            _index_put(index, k, rid)
            _index_put(index, canon.project_key(k), rid)
    return index


def _lookup_seen(index: dict[str, str], k: str) -> str | None:
    if not k:
        return None
    seen = index.get(k)
    if seen is not None:
        return seen
    pk = canon.project_key(k)
    if pk and pk != k:
        return index.get(pk)
    return None


def doc_key_seen(doc: dict[str, Any], index: dict[str, str]) -> tuple[str, str | None]:
    url = doc.get("url") or ""
    if isinstance(url, str) and url.startswith("shelf:"):
        rid = url[len("shelf:") :]
        term = doc.get("terminal-url")
        key = canon.key(term) if isinstance(term, str) and term else url
        return key, rid
    term = doc.get("terminal-url") or url
    key = canon.key(term) if isinstance(term, str) else canon.key(str(term))
    seen = _lookup_seen(index, key)
    if seen is None:
        for fp in fingerprint_urls(doc):
            seen = _lookup_seen(index, fp)
            if seen is not None:
                break
    return key, seen


def fingerprint_urls(doc: dict[str, Any]) -> set[str]:
    found: set[str] = set()
    for field in ("url", "terminal-url"):
        raw = doc.get(field)
        if isinstance(raw, str) and raw.strip():
            k = canon.key(raw)
            if k:
                found.add(k)
    return found


def prior_url_fingerprints(rd: Path, wave_n: int) -> set[str]:
    found: set[str] = set()
    for n in existing_waves(rd):
        if n >= wave_n:
            continue
        data = load_json_optional(wave_path(rd, n) / "new.json", {})
        docs = data.get("docs") if isinstance(data, dict) else None
        if not isinstance(docs, list):
            continue
        for doc in docs:
            if isinstance(doc, dict):
                found |= fingerprint_urls(doc)
                key = doc.get("key")
                if isinstance(key, str) and key:
                    found.add(key)
    return found


def url_dup_of_known(doc: dict[str, Any], key: str, prior: set[str], prior_fps: set[str], index: dict[str, str]) -> bool:
    """True when a normalized url or terminal-url already exists under another key."""
    if key in prior:
        return True
    foreign = fingerprint_urls(doc) - {key}
    if foreign & prior_fps:
        return True
    if foreign & set(index.keys()):
        return True
    if foreign & prior:
        return True
    return False


def cap_unchased_grade(grade: Any) -> str:
    g = str(grade or "C")
    if g in ("A", "B"):
        return "C"
    return g


def scrub_smoke_log(
    log: str,
    head: int = SMOKE_HEAD_LINES,
    tail: int = SMOKE_TAIL_LINES,
    max_chars: int = SMOKE_MAX_CHARS,
) -> str:
    text = log or ""
    lines = text.splitlines()
    if len(lines) > head + tail + 1:
        omitted = len(lines) - head - tail
        lines = lines[:head] + [f"...({omitted} lines omitted)..."] + lines[-tail:]
    text = "\n".join(lines)
    text = TOKENISH.sub("[redacted]", text)
    if len(text) > max_chars:
        keep = max(200, max_chars // 2)
        text = text[:keep] + "\n...truncated...\n" + text[-keep:]
    return text


def grok_bind(bind: str | None) -> bool:
    return bind in ("web", "shell", "x", "mixed")


def run_has_inspect(rd: Path) -> bool:
    for n in existing_waves(rd):
        if (wave_path(rd, n) / "inspect.json").is_file():
            return True
    return False


def is_exhausted(rec: dict[str, Any]) -> bool:
    hole = str(rec.get("hole") or "")
    env = rec.get("envelope") if isinstance(rec.get("envelope"), dict) else {}
    err = str(env.get("error") or "") if isinstance(env, dict) else ""
    blob = f"{hole} {err}".lower()
    if "rate" in blob or "quota" in blob:
        return True
    if rec.get("exit") not in (None, 0) and "limit" in blob:
        return True
    return False


def is_auth_lock(rec: dict[str, Any]) -> bool:
    hole = rec.get("hole")
    if not hole or str(hole).startswith("timeout "):
        return False
    seconds = rec.get("seconds")
    try:
        sec = float(seconds)
    except (TypeError, ValueError):
        return False
    return sec >= 45 and rec.get("envelope") is None


def apply_canary_filled(source_id: str, filled: int) -> None:
    rows = load_sources()
    changed = False
    for row in rows:
        if row.get("id") != source_id:
            continue
        send = row.get("send-shape")
        if isinstance(send, dict) and send.get("bind") is not None:
            send["canary"] = filled
            row["send-shape"] = send
        else:
            row["canary"] = filled
        row["canary-note"] = None
        changed = True
        break
    if changed:
        write_json(SOURCES_PATH, rows)


def render_brief(
    source_id: str,
    question: str,
    focus: str,
    queries_path: Path | None,
    pointers_path: Path | None,
    out: Path,
    since: str | None = None,
) -> int:
    cmd = [
        sys.executable,
        str(BRIEF_PY),
        "render",
        "--source",
        source_id,
        "--question",
        question,
        "--out",
        str(out),
    ]
    if focus:
        cmd.extend(["--focus", focus])
    if queries_path is not None:
        cmd.extend(["--queries", str(queries_path)])
    if pointers_path is not None:
        cmd.extend(["--pointers", str(pointers_path)])
    if since:
        cmd.extend(["--since", since])
    return subprocess.run(cmd, check=False).returncode


def run_dispatch(
    source_id: str,
    brief: Path,
    out: Path,
    cwd: Path,
    shelf: Path,
    classes_csv: str,
    genre_csv: str,
    question: str,
    inspect_out: Path | None,
    substitute: str | None = None,
) -> dict[str, Any]:
    cwd.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(DISPATCH_PY),
        "--source",
        source_id,
        "--brief",
        str(brief),
        "--out",
        str(out),
        "--cwd",
        str(cwd),
        "--shelf",
        str(shelf),
        "--classes",
        classes_csv,
        "--question",
        question,
    ]
    if genre_csv:
        cmd.extend(["--genre", genre_csv])
    if inspect_out is not None:
        cmd.extend(["--inspect-out", str(inspect_out)])
    if substitute:
        cmd.extend(["--substitute-runtime", substitute])
    timeout = int(os.environ.get("EXSOURCE_TIMEOUT") or WAVE_TIMEOUT)
    if timeout < 1:
        timeout = WAVE_TIMEOUT
    cmd.extend(["--timeout", str(timeout)])
    subprocess.run(cmd, check=False, env=os.environ.copy())
    if out.is_file():
        try:
            rec = load_json(out)
            if isinstance(rec, dict):
                return rec
        except (OSError, json.JSONDecodeError):
            pass
    return {
        "source": source_id,
        "ok": False,
        "hole": f"dispatch wrote no output for {source_id}",
        "payload": None,
        "envelope": None,
        "seconds": None,
        "canary-filled": None,
    }


def source_queries(
    plan: dict[str, Any], source_id: str
) -> list[dict[str, str]]:
    shared = list(plan.get("shared") or [])
    per = plan.get("per-class") or {}
    extra = list(per.get(source_id) or []) if isinstance(per, dict) else []
    items: list[dict[str, str]] = []
    for item in shared + extra:
        if isinstance(item, dict) and item.get("text") is not None:
            items.append(
                {
                    "text": str(item.get("text") or ""),
                    "lang": str(item.get("lang") or "en"),
                }
            )
    return items


def apply_site_prefix(
    source_id: str, items: list[dict[str, str]], site: str | None
) -> list[dict[str, str]]:
    if not site or source_id != "web-general":
        return items
    prefix = f"site:{site} "
    out: list[dict[str, str]] = []
    for item in items:
        text = item.get("text") or ""
        if not text.startswith(prefix):
            text = prefix + text
        out.append({"text": text, "lang": item.get("lang") or "en"})
    return out


def skip_entry(wave_n: int, class_id: str, reason: str) -> dict[str, Any]:
    return {"wave": wave_n, "class": class_id, "reason": reason}


def payload_docs(rec: dict[str, Any]) -> list[dict[str, Any]]:
    if rec.get("ok") is not True:
        return []
    payload = rec.get("payload")
    if not isinstance(payload, dict):
        return []
    docs = payload.get("docs")
    if not isinstance(docs, list):
        return []
    return [d for d in docs if isinstance(d, dict)]


def write_skips(rd: Path, wave_n: int, entries: list[dict[str, Any]]) -> None:
    path = rd / "skips.json"
    existing = load_json_optional(path, [])
    if not isinstance(existing, list):
        existing = []
    kept = [x for x in existing if not (isinstance(x, dict) and x.get("wave") == wave_n)]
    kept.extend(entries)
    write_json(path, kept)


def consecutive_zero(rd: Path, upto: int) -> int:
    n = 0
    for i in range(upto, -1, -1):
        data = load_json_optional(wave_path(rd, i) / "new.json", None)
        if not isinstance(data, dict):
            break
        counts = data.get("counts") if isinstance(data.get("counts"), dict) else {}
        if counts.get("new") == 0:
            n += 1
        else:
            break
    return n


def write_stop(rd: Path, wave_n: int, by: str, reason: str, zero: int) -> None:
    obj = {"by": by, "wave": wave_n, "reason": reason, "zero-waves": zero}
    write_json(rd / "stop.json", obj)
    write_json(wave_path(rd, wave_n) / "stop.json", obj)


def delete_stops(rd: Path) -> None:
    path = rd / "stop.json"
    if path.is_file():
        path.unlink()
    for n in existing_waves(rd):
        p = wave_path(rd, n) / "stop.json"
        if p.is_file():
            p.unlink()


def skip_lines(rd: Path, wave_n: int) -> str:
    skips = load_json_optional(rd / "skips.json", [])
    lines: list[str] = []
    if isinstance(skips, list):
        for item in skips:
            if isinstance(item, dict) and item.get("wave") == wave_n:
                lines.append(f"- {item.get('class')}: {item.get('reason')}")
    return "\n".join(lines) if lines else "なし"


def moved_lines(entries: list[dict[str, Any]], first_wave: int) -> str:
    lines: list[str] = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        if e.get("first-wave") == first_wave:
            continue
        prev = e.get("prev-rank")
        now = e.get("rank")
        if prev is None or prev == now:
            continue
        lines.append(f"{e.get('key')}: {prev} → {now}")
    return "\n".join(lines) if lines else "なし"


def format_doc_section(doc: dict[str, Any]) -> str:
    rank = doc.get("rank")
    title = doc.get("title") or doc.get("key") or ""
    master = doc.get("master") if isinstance(doc.get("master"), dict) else {}
    who = master.get("who") if isinstance(master, dict) else ""
    shipped = master.get("shipped") if isinstance(master, dict) else ""
    seen = doc.get("seen-in-shelf")
    claim = (doc.get("why") or title or "").strip() or title
    lines = [
        f"## {rank}. {title}",
        f"claim: {claim}",
        f"source: {doc.get('source')}",
        f"grade: {doc.get('grade')}",
        f"fresh: {doc.get('fresh') or 'undated'}",
        f"master.who: {who} shipped {shipped}",
        f"why: {doc.get('why')}",
        f"URL: {doc.get('url')}",
        f"shelf row: {seen if seen else 'なし'}",
        "",
    ]
    return "\n".join(lines)


def matched_tokens_from_why(why: str) -> str:
    text = (why or "").strip()
    if text.startswith("hits:"):
        return text[len("hits:") :].strip()
    return text


def format_word_only_line(doc: dict[str, Any]) -> str:
    key = doc.get("key") or ""
    rid = doc.get("seen-in-shelf") or ""
    genre = doc.get("genre") or []
    if isinstance(genre, list):
        genre_s = ", ".join(str(g) for g in genre if g)
    else:
        genre_s = str(genre)
    tokens = matched_tokens_from_why(str(doc.get("why") or ""))
    return f"- {key} id={rid} genre={genre_s} tokens={tokens}\n"


def write_explain(
    wp: Path,
    wave_n: int,
    docs: list[dict[str, Any]],
    moved: str,
    skips: str,
) -> None:
    ordered = sorted(
        docs,
        key=lambda d: (d.get("rank") is None, d.get("rank") or 0, d.get("key") or ""),
    )
    full = [d for d in ordered if not d.get("seen-in-shelf-word-only")]
    word_only = [d for d in ordered if d.get("seen-in-shelf-word-only")]
    body = "".join(format_doc_section(d) for d in full)
    if word_only:
        body += "## word-only, no precedent\n"
        body += "".join(format_word_only_line(d) for d in word_only)
        body += "\n"
    tmpl = EXPLAIN_TMPL.read_text(encoding="utf-8")
    text = (
        tmpl.replace("{{wave}}", wave_name(wave_n))
        .replace("{{n}}", str(len(full)))
        .replace("{{docs}}", body)
        .replace("{{moved}}", moved)
        .replace("{{skips}}", skips)
    )
    wp.joinpath("explain.md").write_text(tildify_text(text), encoding="utf-8")


def dispatched_source_ids(wp: Path) -> list[str]:
    d = wp / "dispatch"
    if not d.is_dir():
        return []
    known = {r["id"] for r in load_sources()}
    ids: list[str] = []
    for path in sorted(d.glob("*.json")):
        name = path.name
        if name.endswith(".queries.json") or name.endswith(".pointers.json"):
            continue
        if not name.endswith(".json"):
            continue
        stem = name[:-5]
        if stem in known:
            ids.append(stem)
    return ids


def study_project_id(doc: dict[str, Any]) -> str:
    named = doc.get("same-project")
    if isinstance(named, str) and named.strip():
        return canon.project_key(named)
    return canon.project_key(str(doc.get("key") or ""))


def cluster_study_projects(
    docs: list[dict[str, Any]],
) -> list[tuple[str, list[dict[str, Any]]]]:
    ranked = sorted(
        docs,
        key=lambda d: (d.get("rank") is None, d.get("rank") or 0, d.get("key") or ""),
    )
    groups: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for doc in ranked:
        pid = study_project_id(doc) or str(doc.get("key") or "")
        if pid not in groups:
            groups[pid] = []
            order.append(pid)
        groups[pid].append(doc)
    return [(pid, groups[pid]) for pid in order]


def sns_study_docs(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ranked = sorted(
        docs,
        key=lambda d: (d.get("rank") is None, d.get("rank") or 0, d.get("key") or ""),
    )
    out: list[dict[str, Any]] = []
    for doc in ranked:
        val = doc.get("class")
        if isinstance(val, str) and val.startswith("community-"):
            out.append(doc)
    return out


def _study_grades(members: list[dict[str, Any]]) -> str:
    seen: set[str] = set()
    grades: list[str] = []
    for doc in members:
        g = str(doc.get("grade") or "C")
        if g not in seen:
            seen.add(g)
            grades.append(g)
    grades.sort(key=lambda g: GRADE_RANK.get(g, 9))
    return ",".join(grades)


def write_study(
    rd: Path,
    wp: Path,
    wave_n: int,
    docs: list[dict[str, Any]],
    restudy: bool = False,
) -> None:
    """Skeleton study.<lang>.md from templates/study.md. Planner fills placeholders."""
    if wave_n == 0:
        return
    docs = gate_mod.study_docs(docs)
    if not docs:
        print(
            f"STUDY-NONE waves/{wave_name(wave_n)} all word-only",
            file=sys.stderr,
        )
        return
    qobj = load_json_optional(rd / "question.json", {})
    question = ""
    if isinstance(qobj, dict) and isinstance(qobj.get("question"), str):
        question = qobj["question"]
    lang = shelf_mod.detect_lang(question)
    path = wp / f"study.{lang}.md"
    if path.is_file() and not restudy:
        print(f"STUDY-EXISTS {path}", file=sys.stderr)
        return
    tmpl = STUDY_TMPL.read_text(encoding="utf-8")
    start = tmpl.find("## 節 1:")
    sns_at = tmpl.find("## SNS")
    if start < 0 or sns_at < 0 or sns_at <= start:
        head, section, tail = tmpl, "", ""
    else:
        head = tmpl[:start]
        section = tmpl[start:sns_at]
        tail = tmpl[sns_at:]
    clusters = cluster_study_projects(docs)
    blocks: list[str] = []
    for k, (pid, members) in enumerate(clusters, 1):
        key_parts: list[str] = []
        for d in members:
            item_key = str(d.get("key") or "")
            origin = d.get("origin-key")
            if isinstance(origin, str) and origin.strip():
                key_parts.append(f"{item_key} (origin {origin})")
            else:
                key_parts.append(item_key)
        keys = ", ".join(key_parts)
        block = section
        block = block.replace("## 節 1:", f"## 節 {k}:", 1)
        block = block.replace("{{project}}", pid)
        block = block.replace("{{count}}", str(len(members)))
        block = block.replace("{{grades}}", _study_grades(members))
        block = block.replace("{{keys}}", keys)
        blocks.append(block.rstrip())
    body = ("\n\n".join(blocks) + "\n\n") if blocks else ""
    sns_lines = [
        f"- {d.get('key') or ''} ({d.get('class') or ''}, grade {d.get('grade') or 'C'}): {{{{disposition}}}}"
        for d in sns_study_docs(docs)
    ]
    sns_block = "\n".join(sns_lines)
    sources = csv_join(dispatched_source_ids(wp))
    text = (
        head.replace("{{wave}}", wave_name(wave_n))
        .replace("{{n}}", str(len(docs)))
        .replace("{{question}}", question)
        .replace("{{sources}}", sources)
        + body
        + tail.replace("{{sns_items}}", sns_block)
    )
    path.write_text(tildify_text(text), encoding="utf-8")


def parse_explain(text: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in text.splitlines():
        m = EXPLAIN_HEAD.match(line)
        if m:
            if current is not None:
                sections.append(current)
            current = {
                "rank": int(m.group(1)),
                "title": m.group(2),
                "lines": [line],
            }
            continue
        if line.startswith("## "):
            if current is not None:
                sections.append(current)
                current = None
            continue
        if current is not None:
            current["lines"].append(line)
    if current is not None:
        sections.append(current)
    out: list[dict[str, Any]] = []
    for sec in sections:
        body_lines = sec["lines"]
        claim = ""
        for ln in body_lines[1:]:
            if ln.startswith("claim:"):
                claim = ln[len("claim:") :].strip()
                break
        body = "\n".join(body_lines).rstrip() + "\n"
        out.append(
            {
                "rank": sec["rank"],
                "title": sec["title"],
                "claim": claim,
                "body": body,
            }
        )
    return out


def diversify(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items = list(entries)
    i = 0
    while i < len(items) - 1:
        if items[i].get("class") == items[i + 1].get("class"):
            target_grade = items[i + 1].get("grade")
            for j in range(i + 2, len(items)):
                if (
                    items[j].get("class") != items[i].get("class")
                    and items[j].get("grade") == target_grade
                ):
                    items[i + 1], items[j] = items[j], items[i + 1]
                    break
        i += 1
    return items


def rebuild_ranking(
    entries: list[dict[str, Any]],
    order_index: dict[str, int],
) -> list[dict[str, Any]]:
    live = [e for e in entries if e.get("status") != "rejected"]
    rejected = [e for e in entries if e.get("status") == "rejected"]

    def sort_key(e: dict[str, Any]) -> tuple[Any, ...]:
        grade_i = GRADE_RANK.get(str(e.get("grade") or "C"), 9)
        key = e.get("key") or ""
        if key in order_index:
            second = order_index[key]
        else:
            second = e.get("rank") if e.get("rank") is not None else 10_000
        return (grade_i, second, e.get("first-wave") or 0, key)

    live.sort(key=sort_key)
    live = diversify(live)
    combined = live + rejected
    for i, e in enumerate(combined, 1):
        e["rank"] = i
    return combined


def append_qa(path: Path, wave_n: int, said: str | None, tags: list[str]) -> None:
    if not path.is_file():
        tmpl = QA_TMPL.read_text(encoding="utf-8")
        text = tmpl.replace("{{wave}}", wave_name(wave_n)).replace("{{items}}", "")
        path.write_text(tildify_text(text), encoding="utf-8")
    label = "[owner]" if said is not None else "[planner]"
    block_lines = [said if said is not None else "", ""]
    block_lines.append(label)
    block_lines.extend(tags)
    block_lines.append("")
    with path.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(block_lines) + "\n")


def next_wave_to_run(rd: Path) -> int:
    completed = [
        n
        for n in existing_waves(rd)
        if (wave_path(rd, n) / "new.json").is_file()
    ]
    if not completed:
        return 0
    return max(completed) + 1


def prior_probe_domains(rd: Path, wave_n: int) -> set[str]:
    seen: set[str] = set()
    for n in existing_waves(rd):
        if n >= wave_n:
            continue
        plan = load_json_optional(wave_path(rd, n) / "queries.json", {})
        if not isinstance(plan, dict):
            continue
        site = plan.get("site")
        if isinstance(site, str) and site:
            seen.add(site)
        for d in plan.get("probe-sites") or []:
            if isinstance(d, str) and d:
                seen.add(d)
    return seen


def cmd_new(args: argparse.Namespace) -> int:
    shelf = Path(os.path.expanduser(args.shelf))
    slug = args.target
    run_id = f"r-{dt.date.today().strftime('%Y%m%d')}-{slug}"
    rd = run_dir(shelf, run_id)
    if rd.exists():
        return die(2, f"RUN-EXISTS {run_id}")
    since = None
    if args.since is not None:
        since = parse_since_value(args.since)
        if since is None:
            return die(2, f"SINCE-INVALID {args.since}")
    classes = csv_list(args.classes) if args.classes else active_ids()
    genre = csv_list(args.genre)
    question = {
        "question": args.question,
        "target": args.target,
        "genre": genre,
        "classes": classes,
        "started": iso_now(),
        "since": since,
    }
    rd.mkdir(parents=True)
    write_json(rd / "question.json", question)
    write_json(rd / "rejects.json", [])
    write_json(rd / "skips.json", [])
    write_json(
        rd / "ranking.json",
        {"updated": iso_now(), "wave": 0, "entries": []},
    )
    wp = wave_path(rd, 0)
    wp.mkdir(parents=True)
    lang = shelf_mod.detect_lang(args.question)
    write_json(
        wp / "queries.json",
        {
            "wave": 0,
            "shared": [{"text": args.question, "lang": lang}],
            "per-class": {},
            "focus": "",
            "site": None,
            "probe-sites": [],
            "since": since,
        },
    )
    print(run_id)
    return 0


def cmd_queries(args: argparse.Namespace) -> int:
    shelf = Path(os.path.expanduser(args.shelf))
    rd = run_dir(shelf, args.run)
    wave_n = args.wave
    if wave_n < 1:
        return die(2, "QUERIES-WAVE")
    src = Path(args.file)
    try:
        data = load_json(src)
    except (OSError, json.JSONDecodeError) as exc:
        return die(2, f"QUERIES-INVALID {exc}")
    if not isinstance(data, dict):
        return die(2, "QUERIES-INVALID")
    if "site" in data or "probe-sites" in data:
        return die(2, "SITE-FROM-NEXT")
    if "since" in data:
        return die(2, "SINCE-FROM-QUESTION")
    if data.get("wave") != wave_n:
        return die(2, "QUERIES-WAVE")
    if "shared" not in data or "per-class" not in data or "focus" not in data:
        return die(2, "QUERIES-SHAPE")
    prev = load_json_optional(wave_path(rd, wave_n - 1) / "next.json", {})
    if not isinstance(prev, dict):
        prev = {}
    site = prev.get("site")
    if site == "":
        site = None
    probe = prev.get("probe-sites")
    if not isinstance(probe, list):
        probe = []
    data["site"] = site if site is not None else None
    data["probe-sites"] = probe
    data["wave"] = wave_n
    question = load_json_optional(rd / "question.json", {})
    data["since"] = question_since(question)
    wp = wave_path(rd, wave_n)
    wp.mkdir(parents=True, exist_ok=True)
    dest = wp / "queries.json"
    if dest.is_file() and (wp / "new.json").is_file():
        return die(2, "QUERIES-LOCKED")
    write_json(dest, data)
    return 0


def _dispatch_one(job: dict[str, Any]) -> dict[str, Any]:
    rec = run_dispatch(
        job["source_id"],
        job["brief"],
        job["out"],
        job["cwd"],
        job["shelf"],
        job["classes_csv"],
        job["genre_csv"],
        job["question"],
        job["inspect_out"],
    )
    row = job["row"]
    bind = effective_bind(row)
    if rec.get("ok") is not True and is_exhausted(rec) and bind == "shell":
        rec = run_dispatch(
            job["source_id"],
            job["brief"],
            job["out"],
            job["cwd"],
            job["shelf"],
            job["classes_csv"],
            job["genre_csv"],
            job["question"],
            None,
            substitute="codex",
        )
    filled = rec.get("canary-filled")
    if isinstance(filled, int) and not isinstance(filled, bool):
        apply_canary_filled(job["source_id"], filled)
    rec["_source_id"] = job["source_id"]
    rec["_bind"] = bind
    return rec


def _run_jobs(jobs: list[dict[str, Any]], parallel: int) -> list[dict[str, Any]]:
    if not jobs:
        return []
    if parallel <= 1:
        return [_dispatch_one(job) for job in jobs]
    results: list[dict[str, Any] | None] = [None] * len(jobs)
    with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
        futs: list[concurrent.futures.Future[dict[str, Any]]] = []
        for i, job in enumerate(jobs):
            if i:
                time.sleep(STAGGER_S)
            futs.append(pool.submit(_dispatch_one, job))
        for i, fut in enumerate(futs):
            results[i] = fut.result()
    return [r for r in results if r is not None]


def _chase_dispatch(job: dict[str, Any]) -> dict[str, Any]:
    """Chase path: run_dispatch only. No codex substitute, no canary writeback."""
    return run_dispatch(
        job["partner_id"],
        job["brief"],
        job["out"],
        job["cwd"],
        job["shelf"],
        job["classes_csv"],
        job["genre_csv"],
        job["question"],
        None,
    )


def _run_chase_jobs(jobs: list[dict[str, Any]], parallel: int) -> list[dict[str, Any]]:
    if not jobs:
        return []
    if parallel <= 1:
        return [_chase_dispatch(job) for job in jobs]
    results: list[dict[str, Any] | None] = [None] * len(jobs)
    with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
        futs: list[concurrent.futures.Future[dict[str, Any]]] = []
        for i, job in enumerate(jobs):
            if i:
                time.sleep(STAGGER_S)
            futs.append(pool.submit(_chase_dispatch, job))
        for i, fut in enumerate(futs):
            results[i] = fut.result()
    return [r for r in results if r is not None]


def cmd_wave(args: argparse.Namespace) -> int:
    shelf = Path(os.path.expanduser(args.shelf))
    rd = run_dir(shelf, args.run)
    if args.force:
        delete_stops(rd)
    wave_n = next_wave_to_run(rd)
    wp = wave_path(rd, wave_n)
    qpath = wp / "queries.json"
    if not qpath.is_file():
        return die(2, f"QUERIES-MISSING waves/{wave_name(wave_n)}/queries.json")
    plan = load_json(qpath)
    question = load_json(rd / "question.json")
    since = None
    if isinstance(plan, dict) and "since" in plan:
        since = plan.get("since")
    else:
        since = question_since(question)
    if not isinstance(since, str) or not since.strip():
        since = None
    prev_next = load_json_optional(wave_path(rd, wave_n - 1) / "next.json", None)
    sources = load_sources()
    prev_narrowed = isinstance(prev_next, dict) and bool(prev_next.get("classes"))
    if wave_n == 0:
        wanted = {"shelf"}
    elif prev_narrowed:
        wanted = set(prev_next["classes"])
    else:
        wanted = set(wanted_active_ids(question))
    skips: list[dict[str, Any]] = []
    to_dispatch: list[dict[str, Any]] = []
    for row in sources:
        status = row.get("status")
        sid = row.get("id")
        if status == "partner":
            continue
        if status == "stub":
            skips.append(skip_entry(wave_n, sid, "stub"))
            continue
        if sid in wanted:
            to_dispatch.append(row)
        elif wave_n == 0:
            skips.append(skip_entry(wave_n, sid, "wave-0-shelf-only"))
        elif prev_narrowed:
            skips.append(skip_entry(wave_n, sid, "owner-narrowed-out"))
        else:
            skips.append(skip_entry(wave_n, sid, "not-in-question-classes"))
    disp_dir = wp / "dispatch"
    disp_dir.mkdir(parents=True, exist_ok=True)
    focus = ""
    if isinstance(prev_next, dict) and prev_next.get("focus"):
        focus = str(prev_next.get("focus") or "")
    elif isinstance(plan, dict):
        focus = str(plan.get("focus") or "")
    site = plan.get("site") if isinstance(plan.get("site"), str) else None
    classes_csv = csv_join(question.get("classes") or active_ids())
    genre_csv = csv_join(question.get("genre") or [])
    qtext = question.get("question") or ""
    inspect_needed = (not run_has_inspect(rd)) and any(
        grok_bind(effective_bind(r)) for r in to_dispatch
    )
    inspect_assigned = False
    jobs: list[dict[str, Any]] = []
    for row in to_dispatch:
        sid = row["id"]
        items = apply_site_prefix(sid, source_queries(plan, sid), site)
        qfile = disp_dir / f"{sid}.queries.json"
        write_json(qfile, {"queries": items})
        brief = disp_dir / f"{sid}.brief.md"
        code = render_brief(sid, qtext, focus, qfile, None, brief, since=since)
        if code != 0:
            hole = "brief failed"
            write_json(
                disp_dir / f"{sid}.json",
                {
                    "source": sid,
                    "ok": False,
                    "hole": hole,
                    "payload": None,
                    "envelope": None,
                    "seconds": None,
                    "canary-filled": None,
                },
            )
            skips.append(skip_entry(wave_n, sid, f"hole: {hole}"))
            continue
        inspect_out = None
        if inspect_needed and not inspect_assigned and grok_bind(effective_bind(row)):
            inspect_out = wp / "inspect.json"
            inspect_assigned = True
        jobs.append(
            {
                "source_id": sid,
                "row": row,
                "brief": brief,
                "out": disp_dir / f"{sid}.json",
                "cwd": disp_dir / "scratch" / sid,
                "shelf": shelf,
                "classes_csv": classes_csv,
                "genre_csv": genre_csv,
                "question": qtext,
                "inspect_out": inspect_out,
            }
        )
    try:
        parallel = int(os.environ.get("EXSOURCE_PARALLEL") or DEFAULT_PARALLEL)
    except ValueError:
        parallel = DEFAULT_PARALLEL
    if parallel < 1:
        parallel = DEFAULT_PARALLEL
    recs = _run_jobs(jobs, parallel)
    lock_hits = [r for r in recs if is_auth_lock(r)]
    if len(lock_hits) >= 2:
        retry_ids = {r.get("_source_id") for r in lock_hits}
        retry_jobs = [j for j in jobs if j["source_id"] in retry_ids]
        retried = _run_jobs(retry_jobs, 1)
        by_id = {r.get("_source_id"): r for r in recs}
        for r in retried:
            by_id[r.get("_source_id")] = r
        recs = list(by_id.values())
    rec_by_id = {r.get("_source_id"): r for r in recs}
    candidates: list[tuple[str, dict[str, Any]]] = []
    for row in to_dispatch:
        sid = row["id"]
        rec = rec_by_id.get(sid)
        if rec is None:
            path = disp_dir / f"{sid}.json"
            rec = load_json_optional(path, None)
        if not isinstance(rec, dict):
            continue
        if isinstance(rec, dict):
            rec = dispatch_mod.apply_auth_hole(rec)
            rec_by_id[sid] = rec
        if rec.get("ok") is True:
            for doc in payload_docs(rec):
                candidates.append((sid, doc))
            continue
        hole = rec.get("hole") or "unknown hole"
        bind = effective_bind(row)
        if is_exhausted(rec) and bind in ("web", "x", "mixed"):
            reason = f"grok exhausted; no substitute route for {bind}"
        else:
            reason = f"hole: {hole}"
        skips.append(skip_entry(wave_n, sid, reason))

    # Hold each row's no-terminal skips and flush them at the start of that
    # row's post-dispatch rewrite so skips.json order matches the old loop.
    chase_prep: list[dict[str, Any]] = []
    for row in to_dispatch:
        sid = row["id"]
        partner_id = row.get("chase")
        if not isinstance(partner_id, str) or not partner_id:
            continue
        if effective_bind(row) == "local":
            continue
        rec = rec_by_id.get(sid)
        if not (isinstance(rec, dict) and rec.get("ok") is True):
            continue
        pointer_only = bool(row.get("pointer-only"))
        shared = partner_id == "web-chase"
        file_stem = f"{partner_id}.{sid}" if shared else partner_id
        pointers: list[dict[str, Any]] = []
        normalized: list[tuple[str, dict[str, Any]]] = []
        held_skips: list[dict[str, Any]] = []
        for cand_sid, doc in candidates:
            if cand_sid != sid:
                normalized.append((cand_sid, doc))
                continue
            item = dict(doc)
            if pointer_only:
                item["needs-chase"] = True
            if not item.get("needs-chase"):
                normalized.append((sid, item))
                continue
            url = item.get("url")
            term = item.get("terminal-url")
            url_key = (
                canon.key(url) if isinstance(url, str) and url.strip() else ""
            )
            dest = term if isinstance(term, str) and term.strip() else None
            dest_key = canon.key(dest) if dest else ""
            if not dest_key or dest_key == url_key:
                item["needs-chase"] = True
                item["terminal-url"] = None
                item["grade"] = cap_unchased_grade(item.get("grade"))
                if pointer_only:
                    item["pointer-only"] = True
                normalized.append((sid, item))
                held_skips.append(skip_entry(wave_n, sid, f"no-terminal: {url}"))
                continue
            pointers.append(
                {
                    "url": dest,
                    "from-post": url,
                    "why": item.get("why") or "needs-chase",
                }
            )
            normalized.append((sid, item))
        candidates = normalized
        ppath = disp_dir / f"{file_stem}.pointers.json"
        write_json(ppath, pointers)
        brief = None
        if pointers:
            brief = disp_dir / f"{file_stem}.brief.md"
            render_brief(partner_id, qtext, focus, None, ppath, brief, since=since)
        chase_prep.append(
            {
                "sid": sid,
                "partner_id": partner_id,
                "shared": shared,
                "pointer_only": pointer_only,
                "file_stem": file_stem,
                "pointers": pointers,
                "brief": brief,
                "held_skips": held_skips,
            }
        )

    chase_jobs: list[dict[str, Any]] = []
    chase_job_preps: list[dict[str, Any]] = []
    for prep in chase_prep:
        if not prep["pointers"]:
            continue
        chase_jobs.append(
            {
                "partner_id": prep["partner_id"],
                "brief": prep["brief"],
                "out": disp_dir / f"{prep['file_stem']}.json",
                "cwd": disp_dir / "scratch" / prep["file_stem"],
                "shelf": shelf,
                "classes_csv": classes_csv,
                "genre_csv": genre_csv,
                "question": qtext,
            }
        )
        chase_job_preps.append(prep)
    for prep, rec in zip(chase_job_preps, _run_chase_jobs(chase_jobs, parallel)):
        prep["chase_rec"] = rec

    for prep in chase_prep:
        skips.extend(prep["held_skips"])
        if not prep["pointers"]:
            continue
        sid = prep["sid"]
        partner_id = prep["partner_id"]
        shared = prep["shared"]
        pointer_only = prep["pointer_only"]
        chase_rec = prep["chase_rec"]
        chase_docs = payload_docs(chase_rec)
        by_key: dict[str, dict[str, Any]] = {}
        for d in chase_docs:
            for field in ("terminal-url", "url"):
                raw = d.get(field)
                if isinstance(raw, str) and raw.strip():
                    ck = canon.key(raw)
                    if ck and ck not in by_key:
                        by_key[ck] = d
        chase_ok = chase_rec.get("ok") is True
        if not chase_ok:
            hole_text = chase_rec.get("hole") or "chase returned no docs"
            reason = f"hole: {hole_text}"
            if shared:
                reason = f"{reason} (for {sid})"
            skips.append(
                {
                    "wave": wave_n,
                    "class": partner_id,
                    "reason": reason,
                    "exit": chase_rec.get("exit"),
                    "seconds": chase_rec.get("seconds"),
                    "hole": chase_rec.get("hole"),
                }
            )
        replaced: list[tuple[str, dict[str, Any]]] = []
        for cand_sid, doc in candidates:
            if cand_sid != sid or not doc.get("needs-chase"):
                replaced.append((cand_sid, doc))
                continue
            dest = doc.get("terminal-url")
            dest_key = (
                canon.key(dest) if isinstance(dest, str) and dest.strip() else ""
            )
            url = doc.get("url")
            url_key = (
                canon.key(url) if isinstance(url, str) and url.strip() else ""
            )
            if not dest_key or dest_key == url_key:
                replaced.append((cand_sid, doc))
                continue
            chase_doc = by_key.get(dest_key)
            if chase_doc is None:
                kept = dict(doc)
                kept["needs-chase"] = True
                kept["grade"] = cap_unchased_grade(kept.get("grade"))
                if pointer_only:
                    kept["pointer-only"] = True
                replaced.append((sid, kept))
                if chase_ok:
                    skips.append(skip_entry(wave_n, sid, f"chase-miss: {dest}"))
                continue
            merged = dict(chase_doc)
            merged["from-post"] = doc.get("url")
            pointer_url = doc.get("url") or ""
            if pointer_url:
                merged["origin-key"] = canon.key(pointer_url)
            merged["origin-class"] = sid
            replaced.append((sid, merged))
        candidates = replaced

    probe_domains: list[tuple[str, str]] = []
    seen_domains = prior_probe_domains(rd, wave_n)
    added_domains: set[str] = set()
    if isinstance(site, str) and site and site not in seen_domains:
        probe_domains.append((site, "narrowed site"))
        added_domains.add(site)
    for d in plan.get("probe-sites") or []:
        if isinstance(d, str) and d and d not in seen_domains and d not in added_domains:
            probe_domains.append((d, "owner probe"))
            added_domains.add(d)
    if probe_domains:
        pointers = [
            {"url": f"https://{domain}/", "from-post": None, "why": why}
            for domain, why in probe_domains
        ]
        ppath = disp_dir / "api-probe.pointers.json"
        write_json(ppath, pointers)
        brief = disp_dir / "api-probe.brief.md"
        render_brief("api-probe", qtext, focus, None, ppath, brief, since=since)
        probe_rec = run_dispatch(
            "api-probe",
            brief,
            disp_dir / "api-probe.json",
            disp_dir / "scratch" / "api-probe",
            shelf,
            classes_csv,
            genre_csv,
            qtext,
            None,
        )
        if probe_rec.get("ok") is True:
            for doc in payload_docs(probe_rec):
                candidates.append(("api-probe", doc))

    index = shelf_url_index(shelf)
    returned = len(candidates)
    keyed: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    project_first: dict[str, str] = {}
    prior = prior_keys(rd, wave_n)
    prior_fps = prior_url_fingerprints(rd, wave_n)
    for k in prior:
        pk = canon.project_key(k)
        if pk and pk not in project_first:
            project_first[pk] = k
        if pk == k:
            project_first[pk] = k
    allowed_classes = class_ids_active_or_partner(sources)
    for sid, doc in candidates:
        key, seen = doc_key_seen(doc, index)
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        api = doc.get("api") if sid == "api-probe" else None
        klass, worker_class = resolve_class(doc, sid, allowed_classes)
        pub = doc.get("published")
        upd = doc.get("updated")
        item: dict[str, Any] = {
            "key": key,
            "url": doc.get("url"),
            "title": doc.get("title") or "",
            "class": klass,
            "grade": doc.get("grade") or "C",
            "published": pub if isinstance(pub, str) or pub is None else None,
            "updated": upd if isinstance(upd, str) or upd is None else None,
            "fresh": fresh_date(doc),
            "master": doc.get("master"),
            "why": doc.get("why") or "",
            "terminal-url": doc.get("terminal-url"),
            "source": sid,
            "rank": None,
            "seen-in-shelf": seen,
            "candidate-api": api if isinstance(api, str) and api else None,
        }
        if worker_class:
            item["worker-class"] = worker_class
        if doc.get("match") == "word-only":
            item["seen-in-shelf-word-only"] = True
        genre = doc.get("genre")
        if isinstance(genre, list) and genre:
            item["genre"] = genre
        pk = canon.project_key(key)
        if pk and pk in project_first and project_first[pk] != key:
            item["same-project"] = project_first[pk]
        elif pk and pk not in project_first:
            project_first[pk] = key
        keyed.append(item)
        if doc.get("from-post"):
            keyed[-1]["from-post"] = doc.get("from-post")
        if doc.get("needs-chase"):
            keyed[-1]["needs-chase"] = True
        if doc.get("origin-key"):
            keyed[-1]["origin-key"] = doc.get("origin-key")
        if doc.get("origin-class"):
            keyed[-1]["origin-class"] = doc.get("origin-class")
        if doc.get("pointer-only"):
            keyed[-1]["pointer-only"] = True
    new_docs = [
        d
        for d in keyed
        if not url_dup_of_known(d, d["key"], prior, prior_fps, index)
    ]
    new_docs, dropped_before, n_undated = apply_since_window(new_docs, since)
    write_json(wp / "dropped-before-since.json", dropped_before)
    new_obj = {
        "wave": wave_n,
        "docs": new_docs,
        "counts": {
            "returned": returned,
            "deduped": len(keyed),
            "new": len(new_docs),
            "before-since": len(dropped_before),
            "undated": n_undated,
        },
    }
    write_json(wp / "new.json", new_obj)

    richness: dict[str, Any] = {}
    new_keys = {d["key"] for d in new_docs}
    richness_rows = [r for r in to_dispatch]
    by_source: dict[str, list[dict[str, Any]]] = {r["id"]: [] for r in richness_rows}
    for d in keyed:
        sid = d.get("source")
        if sid in by_source:
            by_source[sid].append(d)
    x_keyed = [d for d in keyed if d.get("source") == "community-x"]
    if x_keyed:
        by_source["community-x"] = x_keyed
    for row in richness_rows:
        sid = row["id"]
        rec = rec_by_id.get(sid) or load_json_optional(disp_dir / f"{sid}.json", {})
        if isinstance(rec, dict):
            rec = dispatch_mod.apply_auth_hole(rec)
        docs_s = by_source.get(sid) or []
        hole = None
        skip_reason = None
        rec_ok = isinstance(rec, dict) and rec.get("ok") is True
        if isinstance(rec, dict) and not rec_ok:
            hole = rec.get("hole")
        if isinstance(rec, dict) and isinstance(rec.get("payload"), dict):
            skip_reason = rec["payload"].get("skip-reason")
        richness[sid] = {
            "returned": len(docs_s) if rec_ok else 0,
            "new": len([d for d in docs_s if d["key"] in new_keys]) if rec_ok else 0,
            "ab": len([d for d in docs_s if d.get("grade") in AB]) if rec_ok else 0,
            "hole": hole,
            "skip-reason": skip_reason,
        }
    write_json(wp / "richness.json", richness)

    write_skips(rd, wave_n, skips)
    if new_obj["counts"]["new"] == 0:
        write_explain(
            wp,
            wave_n,
            [],
            "なし",
            skip_lines(rd, wave_n),
        )
        zero = consecutive_zero(rd, wave_n)
        if zero >= 2:
            write_stop(
                rd,
                wave_n,
                "skill",
                "two consecutive waves with zero new documents",
                zero,
            )
    return 0


def cmd_rank(args: argparse.Namespace) -> int:
    shelf = Path(os.path.expanduser(args.shelf))
    rd = run_dir(shelf, args.run)
    wave_n = args.wave
    wp = wave_path(rd, wave_n)
    new_obj = load_json(wp / "new.json")
    docs = list(new_obj.get("docs") or [])
    order = load_json(Path(args.order))
    if not isinstance(order, list):
        return die(2, "ORDER-SHAPE")
    keys = [d.get("key") for d in docs]
    if set(order) != set(keys):
        return die(2, "ORDER-KEYS")
    for i, key in enumerate(order, 1):
        for doc in docs:
            if doc.get("key") == key:
                doc["rank"] = i
    new_obj["docs"] = docs
    write_json(wp / "new.json", new_obj)
    ranking = load_json_optional(rd / "ranking.json", {"entries": []})
    entries = list(ranking.get("entries") or [])
    by_key = {e.get("key"): e for e in entries if isinstance(e, dict)}
    for e in entries:
        if isinstance(e, dict):
            e["prev-rank"] = e.get("rank")
    order_index = {k: i for i, k in enumerate(order)}
    for doc in docs:
        key = doc["key"]
        existing = by_key.get(key)
        if existing is None:
            entry = {
                "key": key,
                "rank": doc["rank"],
                "prev-rank": None,
                "first-wave": wave_n,
                "grade": doc.get("grade"),
                "class": doc.get("class"),
                "status": "live",
                "row": None,
                "candidate-api": doc.get("candidate-api"),
            }
            entries.append(entry)
            by_key[key] = entry
        else:
            existing["grade"] = doc.get("grade")
            existing["class"] = doc.get("class")
            if doc.get("candidate-api"):
                existing["candidate-api"] = doc.get("candidate-api")
    entries = rebuild_ranking(entries, order_index)
    ranking = {"updated": iso_now(), "wave": wave_n, "entries": entries}
    write_json(rd / "ranking.json", ranking)
    ranked_docs = sorted(docs, key=lambda d: d.get("rank") or 0)
    write_explain(
        wp,
        wave_n,
        ranked_docs,
        moved_lines(entries, wave_n),
        skip_lines(rd, wave_n),
    )
    lang = getattr(args, "owner_lang", None)
    if lang:
        write_owner_sheet(wp, wave_n, ranked_docs, lang)
    write_study(
        rd,
        wp,
        wave_n,
        ranked_docs,
        restudy=bool(getattr(args, "restudy", False)),
    )
    return 0


def write_owner_sheet(
    wp: Path, wave_n: int, docs: list[dict[str, Any]], lang: str
) -> None:
    """Question-first decision sheet beside explain.md. Japanese is the default shape."""
    ranked = sorted(docs, key=lambda d: (d.get("rank") is None, d.get("rank") or 0))
    if lang == "ja":
        lines = [
            f"# 第 {wave_n} 波 判断シート",
            "",
            "一件一行。判定は owner が書く。★落とす / △迷い / 空=残す。",
            "",
            "| # | 格 | source | 題名 | 何か | 判定 | URL |",
            "|---|---|---|---|---|---|---|",
        ]
        for d in ranked:
            why = (d.get("why") or d.get("title") or "").replace("|", "/")
            why = why.split("\n")[0][:80]
            title = (d.get("title") or d.get("key") or "").replace("|", "/")[:60]
            url = d.get("url") or ""
            lines.append(
                f"| #{d.get('rank')} | {d.get('grade') or ''} | {d.get('source') or ''} "
                f"| {title} | {why} |  | {url} |"
            )
    else:
        lines = [
            f"# Wave {wave_n} owner sheet",
            "",
            "One line per document. Fill 判定: drop / maybe / keep.",
            "",
            "| # | grade | source | title | why | 判定 | URL |",
            "|---|---|---|---|---|---|---|",
        ]
        for d in ranked:
            why = (d.get("why") or d.get("title") or "").replace("|", "/")
            why = why.split("\n")[0][:80]
            title = (d.get("title") or d.get("key") or "").replace("|", "/")[:60]
            url = d.get("url") or ""
            lines.append(
                f"| #{d.get('rank')} | {d.get('grade') or ''} | {d.get('source') or ''} "
                f"| {title} | {why} |  | {url} |"
            )
    wp.joinpath(f"ranking.{lang}.md").write_text(
        tildify_text("\n".join(lines) + "\n"), encoding="utf-8"
    )


def cmd_qa(args: argparse.Namespace) -> int:
    shelf = Path(os.path.expanduser(args.shelf))
    rd = run_dir(shelf, args.run)
    wave_n = args.wave
    wp = wave_path(rd, wave_n)
    question_tag = (getattr(args, "question", None) or "").strip()
    if question_tag and args.said is None:
        return die(2, "QUESTION-NEEDS-SAID")
    tags: list[str] = []
    if args.drop:
        if not (args.reason and str(args.reason).strip()):
            return die(2, "REASON-REQUIRED")
        rejects = load_json_optional(rd / "rejects.json", [])
        if not isinstance(rejects, list):
            rejects = []
        new_obj = load_json_optional(wp / "new.json", {})
        url = None
        docs = new_obj.get("docs") if isinstance(new_obj, dict) else []
        if isinstance(docs, list):
            for doc in docs:
                if isinstance(doc, dict) and doc.get("key") == args.drop:
                    url = doc.get("url")
                    break
        ranking = load_json_optional(rd / "ranking.json", {"entries": []})
        entries = list(ranking.get("entries") or [])
        found = False
        for e in entries:
            if e.get("key") == args.drop:
                e["status"] = "rejected"
                e["prev-rank"] = e.get("rank")
                found = True
        if not found:
            return die(2, "NOT-LIVE")
        entries = rebuild_ranking(entries, {})
        ranking["entries"] = entries
        ranking["updated"] = iso_now()
        write_json(rd / "ranking.json", ranking)
        rejects.append(
            {
                "key": args.drop,
                "url": url,
                "wave": wave_n,
                "reason": args.reason,
                "said": args.said,
            }
        )
        write_json(rd / "rejects.json", rejects)
        tags.append(f"[drop {args.drop}: {args.reason}]")
    if args.drop_word_only:
        new_obj = load_json_optional(wp / "new.json", {})
        docs = new_obj.get("docs") if isinstance(new_obj, dict) else []
        word_only = [
            d
            for d in docs
            if isinstance(d, dict) and d.get("seen-in-shelf-word-only")
        ]
        if not word_only:
            return die(2, "NO-WORD-ONLY")
        rejects = load_json_optional(rd / "rejects.json", [])
        if not isinstance(rejects, list):
            rejects = []
        ranking = load_json_optional(rd / "ranking.json", {"entries": []})
        entries = list(ranking.get("entries") or [])
        by_key = {e.get("key"): e for e in entries if isinstance(e, dict)}
        for doc in word_only:
            key = doc.get("key")
            found = by_key.get(key)
            if found is None:
                return die(2, "NOT-LIVE")
            found["status"] = "rejected"
            found["prev-rank"] = found.get("rank")
            rejects.append(
                {
                    "key": key,
                    "url": doc.get("url"),
                    "wave": wave_n,
                    "reason": "word-only, no precedent",
                    "said": args.said,
                }
            )
        entries = rebuild_ranking(entries, {})
        ranking["entries"] = entries
        ranking["updated"] = iso_now()
        write_json(rd / "ranking.json", ranking)
        write_json(rd / "rejects.json", rejects)
        tags.append(f"[drop-word-only {len(word_only)}]")
    if args.narrow is not None:
        if wave_n == 0:
            return die(2, "NARROW-AT-WAVE-0")
        classes = csv_list(args.narrow)
        site = args.site
        if site and "web-general" not in classes:
            return die(2, "SITE-NEEDS-WEB-GENERAL")
        focus = args.focus if args.focus is not None else ""
        write_json(
            wp / "next.json",
            {
                "wave": wave_n + 1,
                "classes": classes,
                "focus": focus,
                "site": site if site else None,
                "probe-sites": [],
                "queries-hint": [],
            },
        )
        tags.append(
            f"[narrow: {csv_join(classes)}; focus: {focus}; site: {site if site else None}]"
        )
    if args.do_continue:
        existing_next = load_json_optional(wp / "next.json", None)
        already_narrowed = (
            isinstance(existing_next, dict)
            and isinstance(existing_next.get("classes"), list)
            and len(existing_next.get("classes") or []) > 0
        )
        if already_narrowed:
            tags.append("[continue]")
        else:
            question = load_json_optional(rd / "question.json", {})
            if wave_n == 0:
                classes = wanted_active_ids(question)
                focus = ""
                site = None
            else:
                prev = load_json_optional(wave_path(rd, wave_n - 1) / "next.json", {})
                plan = load_json_optional(wp / "queries.json", {})
                if isinstance(prev, dict) and prev.get("classes"):
                    classes = list(prev.get("classes") or [])
                else:
                    classes = wanted_active_ids(question)
                focus = ""
                if isinstance(plan, dict) and plan.get("focus") is not None:
                    focus = str(plan.get("focus") or "")
                elif isinstance(prev, dict):
                    focus = str(prev.get("focus") or "")
                site = None
                if isinstance(plan, dict) and "site" in plan:
                    site = plan.get("site")
                elif isinstance(prev, dict):
                    site = prev.get("site")
            write_json(
                wp / "next.json",
                {
                    "wave": wave_n + 1,
                    "classes": classes,
                    "focus": focus,
                    "site": site if site else None,
                    "probe-sites": [],
                    "queries-hint": [],
                },
            )
            tags.append("[continue]")
    if args.probe:
        nxt = load_json_optional(wp / "next.json", None)
        if not isinstance(nxt, dict):
            return die(2, "NEXT-MISSING")
        probes = list(nxt.get("probe-sites") or [])
        if args.probe not in probes:
            probes.append(args.probe)
        nxt["probe-sites"] = probes
        write_json(wp / "next.json", nxt)
        tags.append(f"[probe: {args.probe}]")
    if args.candidate_source:
        ranking = load_json_optional(rd / "ranking.json", {"entries": []})
        entries = list(ranking.get("entries") or [])
        found = None
        for e in entries:
            if e.get("key") == args.candidate_source:
                found = e
                break
        if found is None or found.get("status") != "live":
            return die(2, "NOT-LIVE")
        found["candidate-api"] = args.api
        ranking["entries"] = entries
        ranking["updated"] = iso_now()
        write_json(rd / "ranking.json", ranking)
        tags.append(f"[candidate-source {args.candidate_source}: {args.api}]")
    if args.note:
        tags.append("[note]")
        if args.batch_explain:
            tags.append("[batch-explain]")
    elif args.batch_explain:
        tags.append("[batch-explain]")
    if args.stop:
        if not (args.reason and str(args.reason).strip()):
            return die(2, "REASON-REQUIRED")
        by = args.by if args.by in ("owner", "planner") else "owner"
        zero = consecutive_zero(rd, wave_n)
        write_stop(rd, wave_n, by, args.reason, zero)
        tags.append(f"[stop by {by}]")
    if question_tag:
        tags.append(f"[{question_tag}]")
    if not tags:
        return die(2, "QA-EMPTY")
    append_qa(wp / "qa.md", wave_n, args.said, tags)
    return 0


def row_count_for(shelf: Path, run_id: str, klass: str) -> int:
    n = 0
    rows = shelf / "rows"
    if not rows.is_dir():
        return 0
    for path in rows.glob("*.json"):
        try:
            row = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if row.get("run") == run_id and row.get("class") == klass:
            n += 1
    return n


def next_row_id(shelf: Path, run_id: str, klass: str) -> str:
    return f"{run_id}-{klass}-{row_count_for(shelf, run_id, klass) + 1:03d}"


def shelf_cli(argv: list[str]) -> int:
    return subprocess.run(
        [sys.executable, str(SHELF_PY), *argv], check=False
    ).returncode


def clone_github(owner: str, repo: str, dest: Path) -> tuple[bool, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "git",
        "clone",
        "--depth",
        "1",
        f"https://github.com/{owner}/{repo}",
        str(dest),
    ]
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout or "git clone failed")[:400]
    return True, ""


def clone_hf(org: str, name: str, isolated: Path) -> tuple[bool, str, Path]:
    dest = isolated / "raw" / "clones" / f"{org}__{name}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if TRAWL_PY.is_file():
        cmd = [
            sys.executable,
            str(TRAWL_PY),
            "clone",
            f"hf:{org}/{name}",
            "--vault",
            str(isolated),
        ]
        proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
        if proc.returncode == 0:
            return True, "", dest
        return False, (proc.stderr or proc.stdout or "trawl clone failed")[:400], dest
    cmd = [
        "git",
        "-c",
        "filter.lfs.smudge=",
        "-c",
        "filter.lfs.process=",
        "-c",
        "filter.lfs.required=false",
        "clone",
        "--depth",
        "1",
        f"https://huggingface.co/{org}/{name}",
        str(dest),
    ]
    env = os.environ.copy()
    env["GIT_LFS_SKIP_SMUDGE"] = "1"
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout or "hf clone failed")[:400], dest
    return True, "", dest


def run_smoke(clone_dir: Path, log_path: Path) -> tuple[bool, str]:
    readme = None
    for name in ("README.md", "README", "README.txt"):
        if (clone_dir / name).is_file():
            readme = clone_dir / name
            break
    sandbox = shutil.which("sandbox-exec")
    if not sandbox:
        log = "no sandbox-exec on this host\nDid not silently disable deny.\n"
        log_path.write_text(tildify_text(log), encoding="utf-8")
        return False, log
    if readme:
        cmd = [sandbox, "-n", "no-network", "/usr/bin/head", "-n", "40", str(readme)]
        what = f"head -n 40 {readme.name}"
    else:
        cmd = [sandbox, "-n", "no-network", "/bin/ls", str(clone_dir)]
        what = "ls clone dir"
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=60)
    log = (
        f"ran: {what}\n"
        f"cmd: {cmd}\n"
        f"exit: {proc.returncode}\n"
        f"stdout:\n{proc.stdout}\n"
        f"stderr:\n{proc.stderr}\n"
        "Did not silently disable deny.\n"
    )
    log = scrub_smoke_log(log)
    log_path.write_text(tildify_text(log), encoding="utf-8")
    return proc.returncode == 0, log


def try_transplant(
    shelf: Path, run_id: str, row: dict[str, Any]
) -> dict[str, Any]:
    if not shutil.which("sandbox-exec"):
        row["skip-reason"] = "no sandbox-exec on this host"
        return row
    master = row.get("master") if isinstance(row.get("master"), dict) else {}
    shipped = (master.get("shipped") or "").strip() if isinstance(master, dict) else ""
    if not shipped:
        return row
    kind = None
    owner = name = ""
    for url in row.get("source-urls") or []:
        k = canon.key(url)
        m = GH_KEY.match(k or "")
        if m:
            kind, owner, name = "gh", m.group(1), m.group(2)
            break
        m = HF_KEY.match(k or "")
        if m:
            kind, owner, name = "hf", m.group(1), m.group(2)
            break
    if kind is None:
        return row
    isolated = Path.home() / "exsource-smoke" / run_id / row["id"]
    isolated.mkdir(parents=True, exist_ok=True)
    isolated_stored = shelf_mod.clone_path_from_isolated_cwd(str(isolated))
    real = shelf_mod.expand_path(isolated_stored)
    harness = shelf_mod.expand_path("~/harness")
    shelf_root = shelf_mod.expand_path(str(shelf))
    if shelf_mod.is_under(real, harness) or shelf_mod.is_under(real, shelf_root):
        row["skip-reason"] = "isolated-cwd inside harness or shelf"
        return row
    if kind == "gh":
        clone_dir = isolated / "repo"
        ok, err = clone_github(owner, name, clone_dir)
        if not ok:
            row["skip-reason"] = err
            return row
        path_store = shelf_mod.clone_path_from_isolated_cwd(str(clone_dir))
    else:
        ok, err, clone_dir = clone_hf(owner, name, isolated)
        if not ok:
            row["skip-reason"] = err
            return row
        path_store = shelf_mod.clone_path_from_isolated_cwd(str(clone_dir))
    log_path = isolated / "smoke.log"
    ok, log = run_smoke(clone_dir, log_path)
    if not ok:
        row["skip-reason"] = "smoke failed"
        return row
    row["shelf"] = "transplant"
    row["path"] = path_store
    row["smoke"] = {"log": log, "isolated-cwd": isolated_stored}
    return row


def cmd_adopt(args: argparse.Namespace) -> int:
    shelf = Path(os.path.expanduser(args.shelf))
    rd = run_dir(shelf, args.run)
    wave_n = args.wave
    wp = wave_path(rd, wave_n)
    new_obj = load_json(wp / "new.json")
    docs = [d for d in (new_obj.get("docs") or []) if isinstance(d, dict)]
    ranking = load_json_optional(rd / "ranking.json", {"entries": []})
    entries = list(ranking.get("entries") or [])
    by_key = {e.get("key"): e for e in entries if isinstance(e, dict)}
    explain = (wp / "explain.md").read_text(encoding="utf-8") if (wp / "explain.md").is_file() else ""
    sections = parse_explain(explain)
    by_rank = {s["rank"]: s for s in sections}
    question = load_json(rd / "question.json")
    dry = str(args.run).endswith("-dry")
    added = 0
    staged = ["index.md"]
    tmpdir = Path(os.environ.get("TMPDIR") or "/tmp")
    for doc in docs:
        key = doc.get("key")
        entry = by_key.get(key)
        if not isinstance(entry, dict):
            continue
        if entry.get("status") in ("rejected", "adopted"):
            continue
        if doc.get("seen-in-shelf-word-only"):
            continue
        if doc.get("grade") not in AB:
            continue
        sec = by_rank.get(doc.get("rank"))
        body = sec["body"] if sec else ""
        claim = (sec["claim"] if sec else "") or (doc.get("why") or doc.get("title") or key)
        if doc.get("seen-in-shelf"):
            rid = doc["seen-in-shelf"]
            if not dry:
                append = f"\n\n[{args.run} wave {wave_n}] {body}"
                patch = tmpdir / f"exsource-append-{rid}.json"
                write_json(patch, {"explanation-append": append})
                shelf_cli(
                    [
                        "update-row",
                        "--shelf",
                        str(shelf),
                        "--id",
                        rid,
                        "--json",
                        str(patch),
                    ]
                )
                staged.append(f"rows/{rid}.json")
            entry["status"] = "adopted"
            entry["row"] = rid
            continue
        rid = next_row_id(shelf, args.run, doc.get("class") or "unknown")
        urls = [doc.get("url")]
        if doc.get("terminal-url"):
            urls.append(doc.get("terminal-url"))
        urls = [u for u in urls if isinstance(u, str) and u]
        genre = list(question.get("genre") or [])
        candidate_api = entry.get("candidate-api") or doc.get("candidate-api")
        if candidate_api and "candidate-source" not in genre:
            genre.append("candidate-source")
        pub = doc.get("published")
        pub_date, pub_unparseable = parse_published(pub)
        if pub_unparseable:
            print(
                f"PUBLISHED-UNPARSEABLE {doc.get('class') or 'unknown'} {key} {pub}",
                file=sys.stderr,
            )
            published = None
        elif pub_date is None:
            published = None
        else:
            published = pub_date.isoformat()
        upd = doc.get("updated")
        upd_date, upd_unparseable = parse_published(upd)
        if upd_unparseable:
            print(
                f"UPDATED-UNPARSEABLE {doc.get('class') or 'unknown'} {key} {upd}",
                file=sys.stderr,
            )
            updated = None
        elif upd_date is None:
            updated = None
        else:
            updated = upd_date.isoformat()
        row = {
            "id": rid,
            "shelf": "knowledge",
            "target": question.get("target"),
            "genre": genre,
            "class": doc.get("class"),
            "grade": doc.get("grade"),
            "claim": claim,
            "master": doc.get("master"),
            "source-urls": urls,
            "source-grades": [doc.get("grade")] if doc.get("grade") else [],
            "run": args.run,
            "wave": wave_n,
            "path": None,
            "claimed-output": None,
            "smoke": None,
            "skip-reason": None,
            "added": today(),
            "rank-at-adoption": entry.get("rank"),
            "explanation": body or claim,
            "candidate-api": candidate_api,
            "published": published,
            "updated": updated,
        }
        if doc.get("origin-key"):
            row["origin-key"] = doc.get("origin-key")
        row = try_transplant(shelf, args.run, row)
        row_path = tmpdir / f"exsource-add-{rid}.json"
        write_json(row_path, row)
        code = shelf_cli(["add-row", "--shelf", str(shelf), "--json", str(row_path)])
        if code != 0:
            continue
        if row.get("shelf") == "transplant" or row.get("skip-reason"):
            patch = {
                k: row[k]
                for k in ("shelf", "path", "smoke", "skip-reason")
                if k in row
            }
            patch_path = tmpdir / f"exsource-tx-{rid}.json"
            write_json(patch_path, patch)
            shelf_cli(
                [
                    "update-row",
                    "--shelf",
                    str(shelf),
                    "--id",
                    rid,
                    "--json",
                    str(patch_path),
                ]
            )
        entry["status"] = "adopted"
        entry["row"] = rid
        added += 1
        staged.append(f"rows/{rid}.json")
    ranking["entries"] = entries
    ranking["updated"] = iso_now()
    write_json(rd / "ranking.json", ranking)
    shelf_cli(["reindex", "--shelf", str(shelf)])
    # Pathspecs only: never `git add rows` as a directory, which would pick up
    # concurrent untracked rows from another run.
    subprocess.run(
        ["git", "-C", str(shelf), "add", "--", *staged],
        check=False,
    )
    diff = subprocess.run(
        ["git", "-C", str(shelf), "diff", "--cached", "--quiet"],
        check=False,
    )
    if diff.returncode == 1:
        msg = f"exsource: {args.run} wave {wave_n} adopt {added} rows"
        subprocess.run(
            ["git", "-C", str(shelf), "commit", "-m", msg],
            check=False,
        )
        return 0
    print(f"ADOPT-NOTHING wave {wave_n}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    shelf = Path(os.path.expanduser(args.shelf))
    rd = run_dir(shelf, args.run)
    waves = existing_waves(rd)
    news: list[str] = []
    for n in waves:
        data = load_json_optional(wave_path(rd, n) / "new.json", {})
        counts = data.get("counts") if isinstance(data, dict) else {}
        news.append(str(counts.get("new") if isinstance(counts, dict) else "?"))
    last = waves[-1] if waves else -1
    zero = consecutive_zero(rd, last) if last >= 0 else 0
    stop = load_json_optional(rd / "stop.json", None)
    by = stop.get("by") if isinstance(stop, dict) else "none"
    since, _rows, undated, _before = gate_mod.published_window_stats(shelf, args.run)
    print(
        f"run={args.run} waves={len(waves)} new={','.join(news) or '-'} "
        f"zero-waves={zero} stop={by} since={since or 'none'} undated={len(undated)}"
    )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="run.py")
    sub = parser.add_subparsers(dest="cmd", required=True)

    new_p = sub.add_parser("new")
    new_p.add_argument("--shelf", required=True)
    new_p.add_argument("--question", required=True)
    new_p.add_argument("--target", required=True)
    new_p.add_argument("--genre", required=True)
    new_p.add_argument("--classes", default=None)
    new_p.add_argument("--since", default=None)

    q_p = sub.add_parser("queries")
    q_p.add_argument("--shelf", required=True)
    q_p.add_argument("--run", required=True)
    q_p.add_argument("--wave", type=parse_wave, required=True)
    q_p.add_argument("--file", required=True)

    w_p = sub.add_parser("wave")
    w_p.add_argument("--shelf", required=True)
    w_p.add_argument("--run", required=True)
    w_p.add_argument("--force", action="store_true")

    r_p = sub.add_parser("rank")
    r_p.add_argument("--shelf", required=True)
    r_p.add_argument("--run", required=True)
    r_p.add_argument("--wave", type=parse_wave, required=True)
    r_p.add_argument("--order", required=True)
    r_p.add_argument("--owner-lang", default=None)
    r_p.add_argument("--restudy", action="store_true")

    qa_p = sub.add_parser("qa")
    qa_p.add_argument("--shelf", required=True)
    qa_p.add_argument("--run", required=True)
    qa_p.add_argument("--wave", type=parse_wave, required=True)
    qa_p.add_argument("--drop", default=None)
    qa_p.add_argument("--drop-word-only", dest="drop_word_only", action="store_true")
    qa_p.add_argument("--reason", default=None)
    qa_p.add_argument("--said", default=None)
    qa_p.add_argument("--question", default=None)
    qa_p.add_argument("--narrow", default=None)
    qa_p.add_argument("--focus", default=None)
    qa_p.add_argument("--site", default=None)
    qa_p.add_argument("--continue", dest="do_continue", action="store_true")
    qa_p.add_argument("--probe", default=None)
    qa_p.add_argument("--candidate-source", default=None)
    qa_p.add_argument("--api", default=None)
    qa_p.add_argument("--note", action="store_true")
    qa_p.add_argument("--batch-explain", action="store_true")
    qa_p.add_argument("--stop", action="store_true")
    qa_p.add_argument("--by", choices=("owner", "planner"), default="owner")

    a_p = sub.add_parser("adopt")
    a_p.add_argument("--shelf", required=True)
    a_p.add_argument("--run", required=True)
    a_p.add_argument("--wave", type=parse_wave, required=True)

    s_p = sub.add_parser("status")
    s_p.add_argument("--shelf", required=True)
    s_p.add_argument("--run", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "new":
        return cmd_new(args)
    if args.cmd == "queries":
        return cmd_queries(args)
    if args.cmd == "wave":
        return cmd_wave(args)
    if args.cmd == "rank":
        return cmd_rank(args)
    if args.cmd == "qa":
        return cmd_qa(args)
    if args.cmd == "adopt":
        return cmd_adopt(args)
    if args.cmd == "status":
        return cmd_status(args)
    parser.error(f"unknown command {args.cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
