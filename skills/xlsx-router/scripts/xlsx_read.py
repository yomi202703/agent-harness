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
refuses until all sheets have been sampled; for two or more sheets it then writes
_manifest.md. Relationship text is always placed under a heuristic heading;
without text it remains unassessed.

--register WORKBOOK is the wrapper interface: validate converter JSON from stdin,
compare all sheet names with workbook.xml, then persist report.json. Exit 0 keeps
a represented package (unsampled sheets are named on a NEXT line); exit 1 keeps a
usable package whose converter exit or gap verdict (unsupported, unrepresented,
count mismatch) needs attention; exit 2 is a refusal. Failures print ERROR and NEXT.

An original workbook path instead reads one range of the original, for the gaps
the package names (openpyxl, cached values):

  xlsx_read.py foo.xlsx --sheet "003申込書" --range A1:V2
  xlsx_read.py foo.xlsx --sheet "チェックシート" --range A5:H30 --include-merges --format json

Without --sheet the first sheet is read; without --range its whole used range.
Output past 65536 characters is refused; pass a narrower --range.
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile, BadZipFile


PAYLOAD_LIMIT = 65536
CONTENT_INDENT = 6  # result -> slice -> content -> record
# NEXT lines name runnable paths: the caller's working directory is the project, not this skill.
HERE = Path(__file__).resolve().parent
READER = f"python3 {HERE / 'xlsx_read.py'}"
RECONVERT = f"run {HERE / 'xlsx_artifact.sh'} on the original into a new directory, then read that package"


class Refusal(Exception):
    def __init__(self, message, next_move):
        super().__init__(message)
        self.next_move = next_move


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"ERROR: {message}\nNEXT: run {READER} --help\n")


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
    require(any(expected in line for line in verdict), "manifest and report verdicts disagree")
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
    missing = [s["name"] for s in report["sheets"] if s["name"] not in state["sampled"]]
    reader_manifest = root / "_manifest.md"
    return {
        "outDir": str(root), "manifest": str(root / "manifest.md"),
        "readerManifest": str(reader_manifest) if reader_manifest.is_file() else None,
        "report": str(root / "report.json"),
        "sheets": report["sheets"], "counts": report["counts"],
        "files": report.get("files", []), "warnings": report.get("warnings", []),
        "exitCode": int(bool(report["exitCode"] or report["needsOriginal"])),
        "needsOriginal": report["needsOriginal"], "verdict": verdict,
        "unsupported": report["unsupported"], "unrepresented": report["unrepresented"],
        "coverage": {"meaning": "at least one primary-file slice per sheet; not exhaustive",
                     "sampled": state["sampled"],
                     "missing": missing,
                     "next": coverage_next(root, missing, len(report["sheets"]) > 1)},
    }


def coverage_next(root, missing, multi):
    # The reader manifest summarises across sheets, so only a multi-sheet package needs one.
    if missing:
        return (f"read every sheet: {READER} {root} --sheet <name> for each of "
                + json.dumps(missing, ensure_ascii=False) + (", then --check-coverage" if multi else ""))
    if multi:
        return f"{READER} {root} --check-coverage writes _manifest.md"
    return "every sheet has been sampled; a single-sheet workbook needs no _manifest.md"


def skip_chars(stream, count):
    while count:
        chunk = stream.read(min(count, PAYLOAD_LIMIT))
        if not chunk:
            return False
        count -= len(chunk)
    return True


TOO_LARGE = ("one JSONL record exceeds the reader payload budget",
             "inspect that record locally with a targeted field extraction; do not dump the sheet")


def printed_size(record):
    # The budget counts a record as main prints it: indent=2 at slice.content depth.
    text = json.dumps(record, ensure_ascii=False, indent=2)
    return len(text) + (text.count("\n") + 1) * CONTENT_INDENT + 2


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
            require(len(line) <= PAYLOAD_LIMIT, *TOO_LARGE)
            record = json.loads(line)
            printed = printed_size(record)
            require(printed <= PAYLOAD_LIMIT, *TOO_LARGE)
            if size + printed > PAYLOAD_LIMIT:
                stream.seek(position)
                break
            records.append(record)
            size += printed
        return records, offset + len(records), bool(stream.read(1))


def write_reader_manifest(root, report, result, relationships):
    # Follows templates/manifest.md. Sheet names are JSON-quoted and pipes escaped
    # so a name cannot break the table or start a new line.
    cell = lambda text: json.dumps(text, ensure_ascii=False).replace("|", "\\|")
    source = Path(report.get("source", ""))
    lines = [f"# Workbook: {source.name}", "", f"> 元ファイル: {source}",
             f"> シート数: {len(result['sheets'])}", f"> 生成日: {date.today().isoformat()}", "",
             "## Sheets", "", "| シート | 規模 (行×列) | 形式 | 図形/コメント | 出力ファイル |", "|---|---|---|---|---|"]
    for sheet in result["sheets"]:
        files = f"`{sheet['file']}`"
        if sheet["format"] == "jsonl":
            files += f" + `{Path(sheet['file']).with_suffix('.meta.json')}`"
        lines.append(f"| {cell(sheet['name'])} | {sheet['rows']}×{sheet['cols']} | {sheet['format']} | "
                     f"{sheet['shapes']} / {sheet['comments']} | {cell(files)[1:-1]} |")
    lines.extend(["", "## Detected relationships (heuristic)", "",
                  relationships.strip() if relationships else "未評価: --relationships で所見が渡されていない（「なし」の主張ではない）。",
                  "", "## 原本要否", "",
                  "\n".join(l for l in result["verdict"].splitlines() if not l.startswith("## ")).strip(), "",
                  "## Notes", "", f"- 変換側 manifest: {result['manifest']}",
                  "- 各シートは少なくとも一度スライスを読んだ。全セルの精読や関係の理解を保証するものではない。", ""])
    (root / "_manifest.md").write_text("\n".join(lines), encoding="utf-8")


def read_original(args):
    require(args.offset == 0 and args.limit is None and args.section == "cells"
            and not args.check_coverage and args.relationships is None,
            "package options do not apply to an original workbook",
            "pass --sheet/--range/--include-merges/--format, or read the converted package instead")
    try:
        import openpyxl
        from openpyxl.utils import range_boundaries, get_column_letter
    except ImportError:
        raise Refusal("openpyxl is not installed; the original-range read needs it",
                      "install openpyxl for this python3 (python3 -m pip install openpyxl), then rerun") from None
    try:
        wb = openpyxl.load_workbook(args.package, data_only=True)
    except Exception as exc:
        raise Refusal(f"original workbook cannot be opened ({type(exc).__name__})",
                      "check that the file is a readable, unencrypted .xlsx/.xlsm; otherwise read its converted package") from None
    sheet_name = args.sheet if args.sheet else wb.sheetnames[0]
    require(sheet_name in wb.sheetnames, f"sheet {sheet_name!r} not found; the workbook has {wb.sheetnames}",
            "pass --sheet with one of those names, exactly as spelled")
    ws = wb[sheet_name]
    if args.range_:
        try:
            min_col, min_row, max_col, max_row = range_boundaries(args.range_)
        except (ValueError, TypeError):
            min_col = None
        require(min_col is not None and None not in (min_row, max_col, max_row),
                f"--range {args.range_!r} is not a bounded cell range",
                "pass --range as two corners such as A1:H20, or omit it for the whole used range")
    else:
        min_col, min_row, max_col, max_row = 1, 1, ws.max_column, ws.max_row
    rows = [list(row) for row in ws.iter_rows(min_row=min_row, max_row=max_row,
                                               min_col=min_col, max_col=max_col, values_only=True)]
    merges = []
    if args.include_merges:
        for r in ws.merged_cells.ranges:
            if r.max_row < min_row or r.min_row > max_row or r.max_col < min_col or r.min_col > max_col:
                continue
            merges.append({"range": str(r), "value": ws.cell(row=r.min_row, column=r.min_col).value,
                           "rows": [r.min_row, r.max_row], "cols": [r.min_col, r.max_col]})
    span = f"{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{max_row}"
    if args.format == "json":
        out = {"sheet": ws.title, "range": span, "rows": rows}
        if args.include_merges:
            out["merges"] = merges
        text, notes = json.dumps(out, ensure_ascii=False, indent=2, default=str), ""
    else:
        text = "\n".join("\t".join("" if v is None else str(v) for v in row) for row in rows)
        notes = "".join(f"  {m['range']}\tvalue={m['value']}\n" for m in merges)
    require(len(text) + len(notes) <= PAYLOAD_LIMIT,
            f"range {span} exceeds the {PAYLOAD_LIMIT}-character read budget",
            "pass a narrower --range covering the gap the package names")
    print(text)
    if notes:
        print("\n--- merged ranges in output ---\n" + notes, end="", file=sys.stderr)
    return 0


def rejected_register(root, incoming, refusal):
    """Keep the converter's gap names and verdict when registration is refused."""
    gaps = {key: [g for g in incoming.get(key, []) if isinstance(g, dict)] if isinstance(incoming.get(key), list) else None
            for key in ("unsupported", "unrepresented")}
    kept = root / "converter-report.rejected.json"
    if not root.is_dir():
        return RECONVERT
    kept.write_text(json.dumps(incoming, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"outDir": str(root), "manifest": str(root / "manifest.md"), "rejectedReport": str(kept),
                      "refusal": str(refusal), "needsOriginal": incoming.get("needsOriginal"), **gaps},
                     ensure_ascii=False, indent=2))
    return (f"the package is unvalidated and the reader will not slice it; relay the gaps and verdict above "
            f"(full converter JSON in {kept}, verdict in {root}/manifest.md), and read named gaps from the original "
            f"with {READER} <workbook> --sheet <name> --range <A1:B2>")


def main(argv=None):
    parser = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package", help="artifact directory, or an original workbook for one range")
    parser.add_argument("--sheet", help="exact sheet name from the inventory")
    parser.add_argument("--section", choices=("cells", "metadata"), default="cells")
    parser.add_argument("--offset", type=int, default=0, help="zero-based record/character offset")
    parser.add_argument("--limit", type=int, help="default 100 records or 16384 characters")
    parser.add_argument("--check-coverage", action="store_true")
    parser.add_argument("--relationships", type=Path, help="local caller-written heuristic findings")
    parser.add_argument("--range", dest="range_", help="original workbook only: cell range such as A1:H20")
    parser.add_argument("--include-merges", action="store_true", help="original workbook only: merged ranges")
    parser.add_argument("--format", choices=("tsv", "json"), default="tsv", help="original workbook only")
    parser.add_argument("--register", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--converter-exit", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    incoming = None
    try:
        root = Path(args.package).resolve()
        require(args.register or root.exists(), f"workbook or package not found: {args.package}",
                "pass the path of an existing .xlsx file or package directory")
        if root.is_file() and not args.register:
            require(root.suffix.lower() in (".xlsx", ".xlsm"), "reader needs an artifact directory or a workbook",
                    "pass a package directory or an .xlsx/.xlsm file")
            return read_original(args)
        require(args.range_ is None and not args.include_merges and args.format == "tsv",
                "--range/--include-merges/--format read an original workbook",
                "pass the original .xlsx path, or use --sheet/--offset/--limit on the package")
        if args.register:
            raw = sys.stdin.read()
            try:
                incoming = json.loads(raw)
            except ValueError:
                raise Refusal(f"converter exited {args.converter_exit} without a JSON report",
                              "read the converter diagnostics above on stderr, fix their cause, "
                              f"then rerun {HERE / 'xlsx_artifact.sh'} with --force or another --out") from None
        require(root.is_dir(), "reader needs an artifact directory or a workbook", RECONVERT)
        require(not (args.sheet and args.check_coverage), "choose a slice or a coverage check", "run the two commands separately")
        require(args.check_coverage or args.relationships is None, "relationships require a coverage check", "pass --check-coverage --relationships <file>")
        require(args.relationships is None or args.relationships.is_file(),
                f"relationships file not found: {args.relationships}", "pass the path of your findings file")
        if args.register:
            report = incoming
            verdict = validate(root, report)
            require(args.converter_exit is None or args.converter_exit == report["exitCode"],
                    "converter process exit disagrees with its report",
                    "inspect converter diagnostics and reconvert into a new directory")
            with ZipFile(args.register) as archive:
                tree = ET.fromstring(archive.read("xl/workbook.xml"))
            expected = [s.attrib["name"] for s in tree.findall("{*}sheets/{*}sheet")]
            emitted = [s["name"] for s in report["sheets"]]
            require(expected == emitted, "converter inventory differs from workbook.xml: missing "
                    + json.dumps([n for n in expected if n not in emitted], ensure_ascii=False) + ", unexpected "
                    + json.dumps([n for n in emitted if n not in expected], ensure_ascii=False))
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
            require(matches, "sheet not found in inventory", f"run {READER} {root} and use an exact sheet name")
            sheet = matches[0]
            path = root / sheet["file"]
            kind = sheet["format"]
            if args.section == "metadata":
                require(kind == "jsonl", "HTML carries its metadata inline", "read the HTML cells section instead")
                path, kind = path.with_suffix(".meta.json"), "metadata"
            maximum = 200 if kind == "jsonl" else 16384
            limit = args.limit if args.limit is not None else (100 if kind == "jsonl" else maximum)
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
                    result["coverage"]["next"])
            if len(report["sheets"]) > 1:
                relationships = args.relationships.read_text(encoding="utf-8") if args.relationships else None
                write_reader_manifest(root, report, result, relationships)
                result["readerManifest"] = str(root / "_manifest.md")
            else:
                require(args.relationships is None, "a single-sheet workbook has no cross-sheet relationships",
                        f"run {READER} {root} --check-coverage without --relationships")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.register and (report["exitCode"] or report["needsOriginal"]):
            print("ERROR: package has unsupported/unrepresented content or a count mismatch; names and verdict are in the report", file=sys.stderr)
            print(f"NEXT: read {root}/manifest.md; read the named gaps from the original with {READER} <workbook> --sheet <name> --range <A1:B2>, "
                  f"answer only from represented content, and {result['coverage']['next']}", file=sys.stderr)
            return 1
        if args.register:
            print(f"NEXT: {result['coverage']['next']}", file=sys.stderr)
        return 0
    except Refusal as exc:
        next_move = exc.next_move
        if args.register and isinstance(incoming, dict):
            next_move = rejected_register(root, incoming, exc)
        print(f"ERROR: {exc}\nNEXT: {next_move}", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, ET.ParseError) as exc:
        # Do not echo parse payloads: a malformed artifact can contain private data.
        next_move = f"{RECONVERT}; run {READER} --help for reader arguments"
        if args.register and isinstance(incoming, dict):
            next_move = rejected_register(root, incoming, type(exc).__name__)
        print(f"ERROR: package or reader input is invalid ({type(exc).__name__})\nNEXT: {next_move}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
