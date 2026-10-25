#!/usr/bin/env python3
"""Read an xlsx_artifact.sh package, with its verdict preceding every slice.

  xlsx_read.py data/book                         # inventory and complete gap lists
  xlsx_read.py data/book --sheet Sheet1           # bounded HTML or JSONL slice
  xlsx_read.py data/book --sheet Large --offset 100 --limit 50
  xlsx_read.py data/book --sheet Large --section metadata --offset 0 --limit 4096
  xlsx_read.py data/book --check-coverage         # require every sheet sampled
  xlsx_read.py data/book --check-coverage --relationships findings.txt

JSONL offsets/limits count records (limit <= 200); HTML and metadata use Unicode
characters (limit <= 16384). Every slice has a 65536-character payload budget.
JSONL is streamed, including skipped records; it is never loaded as a whole.
Metadata slices expose the companion's merges, comments and shapes as well as
its column index. Slice output contains source content for local interpretation;
the default summary does not include cell values. Coverage means a primary-file
slice was read, not that every cell or relationship was understood. --check-coverage
writes _manifest.md only after all sheets have been sampled. Relationship text
is always placed under a heuristic heading; without text it remains unassessed.

--register WORKBOOK is the wrapper interface: validate converter JSON from stdin,
compare all sheet names with workbook.xml, then persist report.json. Exit 1
preserves a usable package with coverage gaps; exit 2 is a refusal. Failures print
ERROR and NEXT. Original workbooks must go through xlsx_artifact.sh first.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile, BadZipFile


PAYLOAD_LIMIT = 65536
RECONVERT = "run xlsx_artifact.sh on the original into a new directory, then read that package"


class Refusal(Exception):
    def __init__(self, message, next_move):
        super().__init__(message)
        self.next_move = next_move


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"ERROR: {message}\nNEXT: run xlsx_read.py --help\n")


def require(condition, message, next_move=RECONVERT):
    if not condition:
        raise Refusal(message, next_move)


def package_file(root, name):
    require(isinstance(name, str), "artifact file name is missing")
    path = (root / name).resolve()
    require(path.is_relative_to(root) and path.is_file(), f"missing or outside-package artifact: {name}")
    return path


def validate(root, report):
    require(isinstance(report, dict), "converter report must be an object")
    for key in ("unsupported", "unrepresented", "sheets"):
        require(isinstance(report.get(key), list), f"report lacks {key} list")
    for gap in report["unsupported"] + report["unrepresented"]:
        require(isinstance(gap, dict) and isinstance(gap.get("name"), str), "gap lacks its name")
    require(isinstance(report.get("counts"), dict), "report lacks count gate")
    gate = report["counts"].get("countGateOk")
    require(type(gate) is bool and type(report.get("needsOriginal")) is bool, "report lacks boolean verdict")
    require(report["needsOriginal"] == bool(report["unsupported"] or report["unrepresented"] or not gate),
            "report verdict disagrees with gaps/count gate")
    require(type(report.get("exitCode")) is int and report["exitCode"] in (0, 1), "invalid converter exitCode")
    names, files = [], []
    for sheet in report["sheets"]:
        require(isinstance(sheet, dict) and isinstance(sheet.get("name"), str), "invalid sheet entry")
        kind = sheet.get("format")
        require(kind in ("html", "jsonl"), f"unsupported sheet format: {kind}")
        path = package_file(root, sheet.get("file"))
        require(path.suffix == "." + kind, "sheet file extension disagrees with format")
        for key in ("rows", "cols", "recordedCells", "shapes", "comments"):
            require(type(sheet.get(key)) is int and sheet[key] >= 0, f"sheet lacks {key} count")
        if kind == "jsonl":
            package_file(root, str(path.relative_to(root).with_suffix(".meta.json")))
        names.append(sheet["name"])
        files.append(str(path))
    require(len(set(names)) == len(names) and len(set(files)) == len(files), "sheet names or output paths collide")
    manifest = package_file(root, "manifest.md")
    # Only the opening verdict block, never defined names or cell-like formulas.
    verdict = []
    with manifest.open(encoding="utf-8") as stream:
        for line in stream:
            if line.startswith("## ") and verdict:
                break
            if verdict or line.strip() == "## 原本について":
                verdict.append(line.rstrip())
    expected = "この問いに触れるなら原本が要る" if report["needsOriginal"] else "原本を開く必要はない"
    require(expected in verdict, "manifest and report verdicts disagree")
    return "\n".join(verdict).strip()


def fingerprint(root, report):
    digest = hashlib.sha256((root / "report.json").read_bytes() + (root / "manifest.md").read_bytes())
    for sheet in report["sheets"]:
        paths = [root / sheet["file"]]
        if sheet["format"] == "jsonl":
            paths.append(paths[0].with_suffix(".meta.json"))
        for path in paths:
            stat = path.stat()
            digest.update(f"{path.name}:{stat.st_size}:{stat.st_mtime_ns}".encode())
    return digest.hexdigest()


def load_coverage(root, report):
    identity = fingerprint(root, report)
    path = root / ".reader-coverage.json"
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("fingerprint") == identity:
            return state
    return {"fingerprint": identity, "sampled": []}


def summary(root, report, verdict, state):
    return {
        "outDir": str(root), "manifest": str(root / "manifest.md"),
        "readerManifest": str(root / "_manifest.md"), "report": str(root / "report.json"),
        "sheets": report["sheets"], "counts": report["counts"],
        "files": report.get("files", []), "warnings": report.get("warnings", []),
        "exitCode": int(bool(report["exitCode"] or report["needsOriginal"])),
        "needsOriginal": report["needsOriginal"], "verdict": verdict,
        "unsupported": report["unsupported"], "unrepresented": report["unrepresented"],
        "coverage": {"meaning": "at least one primary-file slice per sheet; not exhaustive",
                     "sampled": state["sampled"],
                     "missing": [s["name"] for s in report["sheets"] if s["name"] not in state["sampled"]]},
    }


def skip_chars(stream, count):
    while count:
        chunk = stream.read(min(count, PAYLOAD_LIMIT))
        if not chunk:
            return False
        count -= len(chunk)
    return True


def read_slice(path, kind, offset, limit):
    with path.open(encoding="utf-8", newline="") as stream:
        if kind != "jsonl":
            reached = skip_chars(stream, offset)
            text = stream.read(limit) if reached else ""
            more = bool(stream.read(1))
            return text, offset + len(text), more
        # A record can itself be large: cap each readline as well as the batch.
        for _ in range(offset):
            while True:
                piece = stream.readline(PAYLOAD_LIMIT)
                if not piece:
                    return [], offset, False
                if piece.endswith("\n"):
                    break
        records, size = [], 0
        for _ in range(limit):
            position = stream.tell()
            line = stream.readline(PAYLOAD_LIMIT + 1)
            if not line:
                break
            require(len(line) <= PAYLOAD_LIMIT, "one JSONL record exceeds the reader payload budget",
                    "inspect that record locally with a targeted field extraction; do not dump the sheet")
            if size + len(line) > PAYLOAD_LIMIT:
                stream.seek(position)
                break
            records.append(json.loads(line))
            size += len(line)
        return records, offset + len(records), bool(stream.read(1))


def write_reader_manifest(root, result, relationships):
    # JSON string quoting avoids sheet-name Markdown table/newline ambiguity.
    lines = ["# Workbook reader inventory", "", f"Package: {root}",
             f"Converter manifest: {result['manifest']}", "",
             "Coverage: each primary sheet sampled; this is not an exhaustive cell review.", "", "## Sheets", ""]
    for sheet in result["sheets"]:
        lines.append("- " + json.dumps(sheet, ensure_ascii=False))
    lines.extend(["", "## Detected relationships (heuristic)", "",
                  relationships or "Unassessed; no relationship claim has been supplied.",
                  "", "## Original needed", "", result["verdict"], ""])
    (root / "_manifest.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    parser = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package", help="artifact directory, not an original workbook")
    parser.add_argument("--sheet", help="exact sheet name from the inventory")
    parser.add_argument("--section", choices=("cells", "metadata"), default="cells")
    parser.add_argument("--offset", type=int, default=0, help="zero-based record/character offset")
    parser.add_argument("--limit", type=int, help="default 100 records or 16384 characters")
    parser.add_argument("--check-coverage", action="store_true")
    parser.add_argument("--relationships", type=Path, help="local caller-written heuristic findings")
    parser.add_argument("--register", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--converter-exit", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        root = Path(args.package).resolve()
        incoming = json.load(sys.stdin) if args.register else None
        require(root.is_dir(), "reader needs an artifact directory", RECONVERT)
        require(not (args.sheet and args.check_coverage), "choose a slice or a coverage check", "run the two commands separately")
        require(args.check_coverage or args.relationships is None, "relationships require a coverage check", "pass --check-coverage --relationships <file>")
        if args.register:
            report = incoming
            verdict = validate(root, report)
            require(args.converter_exit is None or args.converter_exit == report["exitCode"],
                    "converter process exit disagrees with its report",
                    "inspect converter diagnostics and reconvert into a new directory")
            with ZipFile(args.register) as archive:
                tree = ET.fromstring(archive.read("xl/workbook.xml"))
            expected = [s.attrib["name"] for s in tree.findall("{*}sheets/{*}sheet")]
            require(expected == [s["name"] for s in report["sheets"]], "converter inventory does not cover every workbook sheet")
            report["outDir"] = str(root)
            report["source"] = str(args.register.resolve())
            (root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        else:
            report = json.loads((root / "report.json").read_text(encoding="utf-8"))
            verdict = validate(root, report)
        state = load_coverage(root, report)
        result = summary(root, report, verdict, state)
        if args.sheet is not None:
            matches = [s for s in report["sheets"] if s["name"] == args.sheet]
            require(matches, "sheet not found in inventory", "run xlsx_read.py <package> and use an exact sheet name")
            sheet = matches[0]
            path = root / sheet["file"]
            kind = sheet["format"]
            if args.section == "metadata":
                require(kind == "jsonl", "HTML carries its metadata inline", "read the HTML cells section instead")
                path, kind = path.with_suffix(".meta.json"), "metadata"
            maximum = 200 if kind == "jsonl" else 16384
            limit = args.limit if args.limit is not None else min(100 if kind == "jsonl" else 16384, maximum)
            require(args.offset >= 0 and 1 <= limit <= maximum, "slice is outside reader bounds",
                    f"use --offset >= 0 and --limit 1..{maximum}; paginate with nextOffset")
            content, next_offset, more = read_slice(path, kind, args.offset, limit)
            require(content or (args.offset == 0 and path.stat().st_size == 0), "slice starts past the sheet content",
                    "start at --offset 0 or use the preceding slice's nextOffset")
            if args.section == "cells" and args.sheet not in state["sampled"]:
                state["sampled"].append(args.sheet)
                (root / ".reader-coverage.json").write_text(json.dumps(state, ensure_ascii=False) + "\n", encoding="utf-8")
            result = summary(root, report, verdict, state)
            result["slice"] = {"sheet": args.sheet, "file": str(path), "format": kind,
                               "offset": args.offset, "nextOffset": next_offset, "more": more, "content": content}
        elif args.offset or args.limit is not None or args.section != "cells":
            raise Refusal("slice options need a sheet", "pass --sheet <name> from the inventory")
        if args.check_coverage:
            require(not result["coverage"]["missing"],
                    "sheets not yet sampled: " + json.dumps(result["coverage"]["missing"], ensure_ascii=False),
                    "run xlsx_read.py <package> --sheet <name> for each missing sheet, then --check-coverage")
            relationships = args.relationships.read_text(encoding="utf-8") if args.relationships else None
            write_reader_manifest(root, result, relationships)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.register and (report["exitCode"] or report["needsOriginal"]):
            print("ERROR: package has unsupported/unrepresented content or a count mismatch; names and verdict are in the report", file=sys.stderr)
            print(f"NEXT: read {root}/manifest.md; use the original for the named gaps and answer only from represented content", file=sys.stderr)
            return 1
        return 0
    except Refusal as exc:
        print(f"ERROR: {exc}\nNEXT: {exc.next_move}", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, ET.ParseError) as exc:
        # Do not echo parse payloads: a malformed artifact can contain private data.
        print(f"ERROR: package or reader input is invalid ({type(exc).__name__})\nNEXT: {RECONVERT}; run xlsx_read.py --help for reader arguments", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
