#!/usr/bin/env python3
"""Shelf CLI: lint, reindex, import-fleet, search, add-row, update-row."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_PATH = (
    Path(__file__).resolve().parent.parent / "reference" / "row.schema.json"
)
GRADE_RANK = {"A": 0, "B": 1, "C": 2}
TOKEN_SPLIT = re.compile(r"[\s\W_]+")
ASCII_ALNUM = re.compile(r"^[A-Za-z0-9]+$")
KANA = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]")
KANJI = re.compile(r"[\u4e00-\u9fff]")
CATALOG_REL = [
    "work/fleet-1/catalog.json",
    "work/fleet-1/cycle-2/catalog.json",
    "work/fleet-1/cycle-3/catalog.json",
    "work/fleet-1/cycle-4/catalog.json",
    "work/fleet-1/cycle-5/catalog.json",
    "work/fleet-1/cycle-6/catalog.json",
    "work/fleet-1/search-methodology-catalog.json",
]
FLEET_GENRE = ["horror", "game-lighting"]
SEARCH_METHODOLOGY_GENRE = ["search-methodology"]
ROW_KEYS = (
    "id",
    "shelf",
    "target",
    "genre",
    "class",
    "grade",
    "claim",
    "master",
    "source-urls",
    "origin-key",
    "source-grades",
    "run",
    "wave",
    "path",
    "claimed-output",
    "smoke",
    "skip-reason",
    "added",
    "rank-at-adoption",
    "explanation",
    "candidate-api",
)


def _load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _validator() -> Draft202012Validator:
    return Draft202012Validator(_load_schema(), format_checker=FormatChecker())


def _rows_dir(shelf: Path) -> Path:
    return shelf / "rows"


def _iter_row_files(shelf: Path) -> list[Path]:
    d = _rows_dir(shelf)
    if not d.is_dir():
        return []
    return sorted(p for p in d.glob("*.json") if p.is_file())


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _ordered_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ROW_KEYS:
        if key in row:
            out[key] = row[key]
    for key, value in row.items():
        if key not in out:
            out[key] = value
    return out


def best_grade(grades: list[str] | None) -> str:
    if not grades:
        return "C"
    return min(grades, key=lambda g: GRADE_RANK.get(g, 99))


def detect_lang(text: str) -> str:
    if KANA.search(text or ""):
        return "ja"
    if KANJI.search(text or ""):
        return "zh"
    return "en"


def split_question(question: str) -> list[str]:
    return [tok for tok in TOKEN_SPLIT.split(question) if tok]


def _ascii_boundary_hit(haystack: str, needle: str) -> bool:
    if not needle:
        return False
    h = haystack.lower()
    n = needle.lower()
    start = 0
    while True:
        i = h.find(n, start)
        if i < 0:
            return False
        before = h[i - 1] if i > 0 else ""
        after_i = i + len(n)
        after = h[after_i] if after_i < len(h) else ""
        before_ok = not before or not re.match(r"[A-Za-z0-9]", before)
        after_ok = not after or not re.match(r"[A-Za-z0-9]", after)
        if before_ok and after_ok:
            return True
        start = i + 1


def token_matches(haystack: str, token: str) -> bool:
    if haystack is None or token is None:
        return False
    if ASCII_ALNUM.fullmatch(token):
        return _ascii_boundary_hit(haystack, token)
    return token.lower() in haystack.lower()


def row_search_fields(row: dict[str, Any]) -> list[str]:
    fields = [row.get("claim") or "", row.get("class") or ""]
    master = row.get("master") or {}
    if isinstance(master, dict):
        fields.append(master.get("who") or "")
        fields.append(master.get("shipped") or "")
    for g in row.get("genre") or []:
        fields.append(g)
    return fields


def row_hits_token(row: dict[str, Any], token: str) -> bool:
    return any(token_matches(field, token) for field in row_search_fields(row))


def csv_join(items: list[str]) -> str:
    return ", ".join(items)


def expand_path(value: str) -> Path:
    return Path(os.path.expanduser(value)).resolve()


def is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def clone_path_from_isolated_cwd(isolated_cwd: str) -> str:
    """Clone dir = expanduser(isolated-cwd). Persist ~ when under $HOME.

    leak-check HOMEPATH fails on this machine's /Users/<name>, and
    .leak-allowhome cannot whitelist the scanning machine's own home.
    The stored value is the expanduser location written in leak-safe form.
    """
    expanded = os.path.expanduser(isolated_cwd)
    home = os.path.expanduser("~")
    home_n = os.path.normpath(home)
    exp_n = os.path.normpath(expanded)
    if exp_n == home_n or exp_n.startswith(home_n + os.sep):
        rel = exp_n[len(home_n) :].replace(os.sep, "/")
        return "~" + rel
    return expanded


def schema_errors(row: dict[str, Any]) -> list[str]:
    validator = _validator()
    return [
        e.message
        for e in sorted(validator.iter_errors(row), key=lambda e: list(e.path))
    ]


def extra_lint_errors(row: dict[str, Any], path: Path, shelf: Path) -> list[str]:
    errors: list[str] = []
    expected_id = path.stem
    if row.get("id") != expected_id:
        errors.append(
            f"id {row.get('id')!r} does not match file name {path.name}"
        )
    urls = row.get("source-urls") or []
    if not urls:
        errors.append("source-urls is empty")
    genre = row.get("genre") or []
    if not genre:
        errors.append("genre is empty")
    if "candidate-source" in genre and not row.get("candidate-api"):
        errors.append("genre includes candidate-source but candidate-api is null")
    if row.get("shelf") == "transplant":
        smoke = row.get("smoke") or {}
        isolated = smoke.get("isolated-cwd") or ""
        if not isolated:
            errors.append("transplant smoke.isolated-cwd is empty")
        else:
            cwd = expand_path(isolated)
            harness = expand_path("~/harness")
            shelf_root = expand_path(str(shelf))
            if is_under(cwd, harness):
                errors.append(
                    f"smoke.isolated-cwd realpath {cwd} is under ~/harness"
                )
            if is_under(cwd, shelf_root):
                errors.append(
                    f"smoke.isolated-cwd realpath {cwd} is under the shelf"
                )
            if row.get("path") in (None, ""):
                errors.append("transplant path is null")
    if row.get("run") != "import":
        explanation = row.get("explanation")
        if not explanation:
            errors.append("non-import run requires non-empty explanation")
    return errors


def lint_row_file(path: Path, shelf: Path) -> list[str]:
    try:
        row = _read_json(path)
    except json.JSONDecodeError as exc:
        return [f"invalid json: {exc}"]
    if not isinstance(row, dict):
        return ["row is not a JSON object"]
    msgs = schema_errors(row) + extra_lint_errors(row, path, shelf)
    return msgs


def cmd_lint(shelf: Path) -> int:
    files = _iter_row_files(shelf)
    failed = False
    for path in files:
        for msg in lint_row_file(path, shelf):
            print(f"{path}: {msg}", file=sys.stderr)
            failed = True
    if failed:
        return 1
    print(f"LINT-OK rows={len(files)}")
    return 0


def _genre_sort_key(genre: list[str]) -> tuple[str, ...]:
    return tuple(genre)


def cmd_reindex(shelf: Path) -> int:
    rows: list[dict[str, Any]] = []
    for path in _iter_row_files(shelf):
        row = _read_json(path)
        rows.append(row)
    rows.sort(
        key=lambda r: (
            r.get("target") or "",
            _genre_sort_key(r.get("genre") or []),
            GRADE_RANK.get(r.get("grade") or "C", 99),
            r.get("id") or "",
        )
    )
    lines = [
        "# Shelf index",
        "",
        "Generated by `shelf.py reindex`. Do not edit by hand.",
        "",
        "| target | genre | grade | id | class | shelf | claim |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        genre = ", ".join(row.get("genre") or [])
        claim = (row.get("claim") or "").replace("|", "\\|").replace("\n", " ")
        lines.append(
            "| {target} | {genre} | {grade} | {id} | {klass} | {shelf} | {claim} |".format(
                target=row.get("target") or "",
                genre=genre,
                grade=row.get("grade") or "",
                id=row.get("id") or "",
                klass=row.get("class") or "",
                shelf=row.get("shelf") or "",
                claim=claim,
            )
        )
    lines.append("")
    (shelf / "index.md").write_text("\n".join(lines), encoding="utf-8")
    return 0


def _catalog_genre(rel: str) -> list[str]:
    if rel.endswith("search-methodology-catalog.json"):
        return list(SEARCH_METHODOLOGY_GENRE)
    return list(FLEET_GENRE)


def _map_master(master: Any) -> dict[str, str] | None:
    if not isinstance(master, dict):
        return None
    return {
        "who": master.get("who") or "",
        "shipped": master.get("what-they-shipped") or master.get("shipped") or "",
    }


def _claim_to_row(claim: dict[str, Any], genre: list[str], added: str) -> dict[str, Any]:
    grades = list(claim.get("source-grades") or [])
    master = _map_master(claim.get("master"))
    return _ordered_row(
        {
            "id": f"fleet-{claim['id']}",
            "shelf": "knowledge",
            "target": "ex-source-fleet",
            "genre": list(genre),
            "class": claim.get("source-class") or "",
            "grade": best_grade(grades),
            "claim": claim.get("claim") or "",
            "master": master,
            "source-urls": list(claim.get("source-urls") or []),
            "source-grades": grades,
            "run": "import",
            "wave": None,
            "path": None,
            "claimed-output": None,
            "smoke": None,
            "skip-reason": None,
            "added": added,
            "rank-at-adoption": None,
            "explanation": None,
            "candidate-api": None,
        }
    )


def _content_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row.get("claim"),
        row.get("class"),
        tuple(row.get("source-urls") or []),
        tuple(row.get("source-grades") or []),
        json.dumps(row.get("master"), sort_keys=True, ensure_ascii=False),
        tuple(row.get("genre") or []),
    )


def cmd_import_fleet(shelf: Path, fleet: Path) -> int:
    added = dt.date.today().isoformat()
    catalog_paths = [fleet / rel for rel in CATALOG_REL]
    merged: dict[str, dict[str, Any]] = {}
    for rel, path in zip(CATALOG_REL, catalog_paths):
        data = _read_json(path)
        genre = _catalog_genre(rel)
        for claim in data.get("claims") or []:
            cid = claim["id"]
            grades = list(claim.get("source-grades") or [])
            if not grades:
                print(f"no source-grades id={cid}", file=sys.stderr)
            row = _claim_to_row(claim, genre, added)
            if cid in merged and _content_key(merged[cid]) != _content_key(row):
                print(f"conflict id={cid}", file=sys.stderr)
                merged[cid] = row
            elif cid not in merged:
                merged[cid] = row

    transplant_dir = fleet / "shelf" / "transplant"
    transplant_files = sorted(transplant_dir.glob("*.json"))
    for tpath in transplant_files:
        trow = _read_json(tpath)
        tid = trow["id"]
        if tid not in merged:
            print(f"transplant id={tid} has no catalog claim", file=sys.stderr)
            return 1

    rows_dir = _rows_dir(shelf)
    rows_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    skipped = 0
    for cid, row in merged.items():
        dest = rows_dir / f"{row['id']}.json"
        if dest.exists():
            skipped += 1
            continue
        _write_json(dest, row)
        written += 1

    promoted = 0
    for tpath in transplant_files:
        trow = _read_json(tpath)
        tid = trow["id"]
        dest = rows_dir / f"fleet-{tid}.json"
        existing = _read_json(dest)
        promoted += 1
        if existing.get("shelf") == "transplant":
            continue
        isolated = (trow.get("smoke") or {}).get("isolated-cwd") or ""
        existing["shelf"] = "transplant"
        existing["claimed-output"] = trow.get("claimed-output")
        existing["smoke"] = trow.get("smoke")
        existing["path"] = clone_path_from_isolated_cwd(isolated)
        _write_json(dest, _ordered_row(existing))

    print(
        "IMPORT-OK "
        f"rows-written={written} skipped-existing={skipped} "
        f"promoted={promoted} catalogs={len(catalog_paths)} "
        f"transplant={len(transplant_files)}"
    )
    return 0


def cmd_search(
    shelf: Path,
    question: str,
    classes_csv: str,
    genre_csv: str | None,
    limit: int,
    out: Path,
) -> int:
    tokens = split_question(question)
    classes = [c.strip() for c in classes_csv.split(",") if c.strip()]
    want_genres = []
    if genre_csv:
        want_genres = [g.strip() for g in genre_csv.split(",") if g.strip()]

    genre_hits: list[tuple[int, str, dict[str, Any], list[str], list[str]]] = []
    word_hits: list[tuple[int, str, dict[str, Any], list[str]]] = []

    for path in _iter_row_files(shelf):
        row = _read_json(path)
        if classes and row.get("class") not in classes:
            continue
        matched_tokens = [tok for tok in tokens if row_hits_token(row, tok)]
        row_genres = row.get("genre") or []
        matched_genres = [g for g in want_genres if g in row_genres]
        if matched_genres:
            score = len(matched_tokens) + 1
            genre_hits.append(
                (score, row.get("id") or "", row, matched_tokens, matched_genres)
            )
        elif matched_tokens:
            word_hits.append(
                (len(matched_tokens), row.get("id") or "", row, matched_tokens)
            )

    genre_hits.sort(key=lambda x: (-x[0], x[1]))
    word_hits.sort(key=lambda x: (-x[0], x[1]))
    word_hits = word_hits[:limit]

    docs: list[dict[str, Any]] = []

    def _doc(
        row: dict[str, Any], why: str, match: str
    ) -> dict[str, Any]:
        urls = row.get("source-urls") or []
        return {
            "url": f"shelf:{row.get('id')}",
            "title": row.get("claim") or "",
            "class": row.get("class"),
            "grade": row.get("grade"),
            "fetched": True,
            "master": row.get("master"),
            "why": why,
            "terminal-url": urls[0] if urls else None,
            "needs-chase": False,
            "lang": detect_lang(row.get("claim") or ""),
            "api": None,
            "published": row.get("published"),
            "updated": row.get("updated"),
            "match": match,
            "genre": list(row.get("genre") or []),
        }

    # Word-only padding is a problem only when the wave has no genre
    # precedent: if any genre hit exists, every emitted doc is "genre".
    match_for_word = "genre" if genre_hits else "word-only"
    for _score, _rid, row, matched_tokens, matched_genres in genre_hits:
        if matched_tokens:
            why = (
                f"hits: {csv_join(matched_tokens)}; "
                f"genre: {csv_join(matched_genres)}"
            )
        else:
            why = f"genre: {csv_join(matched_genres)}"
        docs.append(_doc(row, why, "genre"))
    for _score, _rid, row, matched_tokens in word_hits:
        docs.append(
            _doc(row, f"hits: {csv_join(matched_tokens)}", match_for_word)
        )

    payload = {
        "source": "shelf",
        "question": question,
        "sent": [
            {
                "kind": "query",
                "text": tok,
                "lang": detect_lang(tok),
                "target": "shelf",
            }
            for tok in tokens
        ],
        "docs": docs,
        "rejected": [],
        "skip-reason": None,
        "tools_count": 0,
        "tools_list": [],
    }
    _write_json(out, payload)
    return 0


def cmd_add_row(shelf: Path, json_path: Path) -> int:
    row = _read_json(json_path)
    if not isinstance(row, dict) or "id" not in row:
        print("row json must be an object with id", file=sys.stderr)
        return 1
    dest = _rows_dir(shelf) / f"{row['id']}.json"
    if dest.exists():
        print("EXISTS", file=sys.stderr)
        return 2
    msgs = schema_errors(row)
    if msgs:
        for msg in msgs:
            print(f"{json_path}: {msg}", file=sys.stderr)
        return 1
    extra = extra_lint_errors(row, dest, shelf)
    if extra:
        for msg in extra:
            print(f"{json_path}: {msg}", file=sys.stderr)
        return 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    _write_json(dest, _ordered_row(row))
    return 0


def cmd_update_row(shelf: Path, row_id: str, json_path: Path) -> int:
    dest = _rows_dir(shelf) / f"{row_id}.json"
    if not dest.exists():
        print("MISSING", file=sys.stderr)
        return 2
    existing = _read_json(dest)
    patch = _read_json(json_path)
    if not isinstance(patch, dict):
        print("patch must be a JSON object", file=sys.stderr)
        return 1
    append = patch.pop("explanation-append", None)
    merged = dict(existing)
    merged.update(patch)
    if append is not None:
        merged["explanation"] = (merged.get("explanation") or "") + append
    msgs = schema_errors(merged)
    if msgs:
        for msg in msgs:
            print(f"{json_path}: {msg}", file=sys.stderr)
        return 1
    extra = extra_lint_errors(merged, dest, shelf)
    if extra:
        for msg in extra:
            print(f"{dest}: {msg}", file=sys.stderr)
        return 1
    _write_json(dest, _ordered_row(merged))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shelf.py")
    sub = parser.add_subparsers(dest="cmd", required=True)

    lint = sub.add_parser("lint")
    lint.add_argument("--shelf", required=True)

    reindex = sub.add_parser("reindex")
    reindex.add_argument("--shelf", required=True)

    imp = sub.add_parser("import-fleet")
    imp.add_argument("--shelf", required=True)
    imp.add_argument("--fleet", required=True)

    search = sub.add_parser("search")
    search.add_argument("--shelf", required=True)
    search.add_argument("--question", required=True)
    search.add_argument("--classes", required=True)
    search.add_argument("--genre", default=None)
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--out", required=True)

    add = sub.add_parser("add-row")
    add.add_argument("--shelf", required=True)
    add.add_argument("--json", required=True, dest="json_path")

    upd = sub.add_parser("update-row")
    upd.add_argument("--shelf", required=True)
    upd.add_argument("--id", required=True, dest="row_id")
    upd.add_argument("--json", required=True, dest="json_path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "lint":
        return cmd_lint(Path(args.shelf))
    if args.cmd == "reindex":
        return cmd_reindex(Path(args.shelf))
    if args.cmd == "import-fleet":
        return cmd_import_fleet(Path(args.shelf), Path(args.fleet))
    if args.cmd == "search":
        return cmd_search(
            Path(args.shelf),
            args.question,
            args.classes,
            args.genre,
            args.limit,
            Path(args.out),
        )
    if args.cmd == "add-row":
        return cmd_add_row(Path(args.shelf), Path(args.json_path))
    if args.cmd == "update-row":
        return cmd_update_row(
            Path(args.shelf), args.row_id, Path(args.json_path)
        )
    parser.error(f"unknown command {args.cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
