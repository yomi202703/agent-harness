#!/usr/bin/env python3
import json
import sys
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional
from one_line_parser import OneLineParser


SOFFICE_CANDIDATES = [
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    "/usr/local/bin/soffice",
    "/opt/homebrew/bin/soffice",
    "soffice",
]


def find_soffice() -> str:
    for p in SOFFICE_CANDIDATES:
        if p == "soffice":
            if shutil.which(p):
                return p
        elif Path(p).exists():
            return p
    raise RuntimeError(
        "soffice (LibreOffice) not found, so install LibreOffice"
    )


def xlsx_to_pdf(xlsx_path: Path, out_pdf_dir: Path) -> Path:
    soffice = find_soffice()
    out_pdf_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            soffice, "--headless", "--nologo", "--nofirststartwizard",
            "--convert-to", "pdf:calc_pdf_Export",
            "--outdir", str(out_pdf_dir),
            str(xlsx_path),
        ],
        check=True, capture_output=True,
    )
    pdf = out_pdf_dir / (xlsx_path.stem + ".pdf")
    if not pdf.exists():
        raise RuntimeError(f"soffice did not produce expected PDF: {pdf}")
    return pdf


def pdf_to_pngs(pdf_path: Path, out_dir: Path, dpi: int = 150) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = out_dir / "page"
    subprocess.run(
        ["pdftoppm", "-png", "-r", str(dpi), str(pdf_path), str(prefix)],
        check=True, capture_output=True,
    )
    produced = sorted(out_dir.glob("page-*.png"))
    paths: List[Path] = []
    for i, p in enumerate(produced, start=1):
        tgt = out_dir / f"page_{i:02d}.png"
        if p != tgt:
            p.rename(tgt)
        paths.append(tgt)
    return paths


def _single_sheet_xlsx(src: Path, sheet_name: str, tmpdir: Path) -> Path:
    import zipfile
    from xml.etree import ElementTree as ET
    ns_s = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    ET.register_namespace("", ns_s)
    ET.register_namespace("r", ns_r)

    out = tmpdir / (src.stem + "__" + _safe(sheet_name) + ".xlsx")
    tmpdir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(src) as zin:
        wb_xml_bytes = zin.read("xl/workbook.xml")
        root = ET.fromstring(wb_xml_bytes)
        sheets_el = root.find("{%s}sheets" % ns_s)
        if sheets_el is None:
            raise RuntimeError("workbook.xml has no <sheets> element")
        matched = False
        for s in list(sheets_el):
            if s.get("name") == sheet_name:
                s.attrib.pop("state", None)
                matched = True
            else:
                sheets_el.remove(s)
        if not matched:
            raise RuntimeError(f"sheet '{sheet_name}' not found in {src}")

        dn = root.find("{%s}definedNames" % ns_s)
        if dn is not None:
            root.remove(dn)
        new_wb = ET.tostring(root, encoding="UTF-8", xml_declaration=True)

        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
            for name in zin.namelist():
                if name == "xl/workbook.xml":
                    zout.writestr(name, new_wb)
                elif name == "xl/calcChain.xml":
                    continue
                else:
                    zout.writestr(name, zin.read(name))
    return out


def _safe(name: str) -> str:
    import re
    s = re.sub(r"[^a-zA-Z0-9_\u3040-\u30ff\u4e00-\u9fff\-]", "_", name.strip())
    s = re.sub(r"_+", "_", s).strip("_")
    return s[:64] or "sheet"


def render(xlsx_path: Path, out_dir: Path, dpi: int = 150,
           per_sheet: bool = False, sheets: Optional[List[str]] = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    result: dict = {
        "file": str(xlsx_path),
        "out_dir": str(out_dir),
        "mode": "per_sheet" if per_sheet else "workbook",
        "dpi": dpi,
        "sheets": {},
        "workbook_pages": [],
    }

    if per_sheet:
        import openpyxl
        wb = openpyxl.load_workbook(xlsx_path, data_only=True, read_only=True)
        names = list(wb.sheetnames)
        wb.close()
        if sheets:
            names = [n for n in names if n in set(sheets)]
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            for sn in names:
                per = _single_sheet_xlsx(xlsx_path, sn, td_path)
                pdf = xlsx_to_pdf(per, td_path / "pdf")
                sheet_out = out_dir / _safe(sn)
                pngs = pdf_to_pngs(pdf, sheet_out, dpi=dpi)
                result["sheets"][sn] = [str(p) for p in pngs]
    else:
        pdf = xlsx_to_pdf(xlsx_path, out_dir / "_pdf")
        pngs = pdf_to_pngs(pdf, out_dir / "pages", dpi=dpi)
        result["workbook_pages"] = [str(p) for p in pngs]

    return result


def main():
    p = OneLineParser()
    p.add_argument("file")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--dpi", type=int, default=150)
    p.add_argument("--per-sheet", action="store_true")
    p.add_argument("--sheets")
    args = p.parse_args()

    sheets = [s.strip() for s in args.sheets.split(",")] if args.sheets else None
    if not Path(args.file).is_file():
        print(f"ERROR: workbook not found, so pass the path of an existing .xlsx file: {args.file}", file=sys.stderr)
        sys.exit(2)
    if shutil.which("pdftoppm") is None:
        print("ERROR: pdftoppm (poppler) not found on PATH, so run `brew install poppler`", file=sys.stderr)
        sys.exit(2)
    try:
        find_soffice()
    except RuntimeError:
        print("ERROR: soffice (LibreOffice) not found, so run `brew install --cask libreoffice`", file=sys.stderr)
        sys.exit(2)
    try:
        manifest = render(
            Path(args.file).resolve(),
            Path(args.out_dir).resolve(),
            dpi=args.dpi,
            per_sheet=args.per_sheet,
            sheets=sheets,
        )
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: render failed, so retry once with --per-sheet --sheets <name>, after pkill soffice if "
              f"soffice is hung: {exc}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(manifest, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
