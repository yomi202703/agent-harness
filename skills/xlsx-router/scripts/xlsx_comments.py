#!/usr/bin/env python3
import json
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from openpyxl.utils import coordinate_to_tuple

sys.path.insert(0, str(Path(__file__).parent))
from xlsx_drawings import (
    NS, _parse_xml, _read_relationships, _resolve_target, _sheet_map,
)
from one_line_parser import OneLineParser

def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _ref_to_rc(ref: str) -> Optional[Tuple[int, int]]:
    ref = (ref or "").split(":")[0].strip()
    if not ref:
        return None
    try:
        r, c = coordinate_to_tuple(ref)
        return (r, c)
    except Exception:
        return None


def _fmt(author: str, text: str) -> str:
    text = " ".join((text or "").split())
    author = (author or "").strip()
    return f"{author}: {text}" if author else text


def _runs_text(text_el, s_ns: str) -> str:
    return "".join(t.text or "" for t in text_el.iter("{%s}t" % s_ns))



def _parse_legacy(z: zipfile.ZipFile, path: str) -> Dict[Tuple[int, int], List[str]]:
    try:
        root = _parse_xml(z.read(path))
    except KeyError:
        return {}
    s = NS["s"]
    authors = [a.text or "" for a in root.findall("{%s}authors/{%s}author" % (s, s))]
    out: Dict[Tuple[int, int], List[str]] = {}
    for c in root.findall("{%s}commentList/{%s}comment" % (s, s)):
        rc = _ref_to_rc(c.get("ref"))
        if rc is None:
            continue
        author = ""
        aid = c.get("authorId")
        if aid is not None:
            try:
                author = authors[int(aid)]
            except (ValueError, IndexError):
                author = ""
        text_el = c.find("{%s}text" % s)
        text = _runs_text(text_el, s).strip() if text_el is not None else ""
        if not text:
            continue
        out.setdefault(rc, []).append(_fmt(author, text))
    return out


def _parse_threaded(z: zipfile.ZipFile, path: str,
                    persons: Dict[str, str]) -> Dict[Tuple[int, int], List[str]]:
    try:
        root = _parse_xml(z.read(path))
    except KeyError:
        return {}
    out: Dict[Tuple[int, int], List[str]] = {}
    for tc in root:
        if _local(tc.tag) != "threadedComment":
            continue
        rc = _ref_to_rc(tc.get("ref"))
        if rc is None:
            continue
        pid = tc.get("personId")
        author = persons.get(pid, "") if pid else ""
        text = ""
        for child in tc:
            if _local(child.tag) == "text":
                text = (child.text or "").strip()
                break
        if not text:
            continue
        out.setdefault(rc, []).append(_fmt(author, text))
    return out


def _person_map(z: zipfile.ZipFile) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for name in z.namelist():
        if not (name.startswith("xl/persons/") and name.endswith(".xml")):
            continue
        try:
            root = _parse_xml(z.read(name))
        except KeyError:
            continue
        for p in root.iter():
            if _local(p.tag) != "person":
                continue
            pid = p.get("id")
            if pid:
                out[pid] = p.get("displayName") or ""
    return out



def _rel_targets(rels: Dict[str, Dict[str, str]], sheet_xml_path: str, suffix: str) -> List[str]:
    return [
        _resolve_target(sheet_xml_path, r["Target"])
        for r in rels.values()
        if (r.get("Type") or "").endswith(suffix)
    ]


def extract(xlsx_path: Path, only_sheet: Optional[str] = None) -> Dict[str, dict]:
    result: Dict[str, dict] = {}
    with zipfile.ZipFile(xlsx_path) as z:
        persons = _person_map(z)
        for name, sheet_path in _sheet_map(z):
            if only_sheet and name != only_sheet:
                continue
            rels_path = (sheet_path.rsplit("/", 1)[0] + "/_rels/"
                         + sheet_path.rsplit("/", 1)[1] + ".rels")
            rels = _read_relationships(z, rels_path)

            threaded: Dict[Tuple[int, int], List[str]] = {}
            for p in _rel_targets(rels, sheet_path, "/threadedComment"):
                for rc, texts in _parse_threaded(z, p, persons).items():
                    threaded.setdefault(rc, []).extend(texts)

            legacy: Dict[Tuple[int, int], List[str]] = {}
            for p in _rel_targets(rels, sheet_path, "/comments"):
                for rc, texts in _parse_legacy(z, p).items():
                    legacy.setdefault(rc, []).extend(texts)

            merged: Dict[Tuple[int, int], List[str]] = {rc: list(v) for rc, v in threaded.items()}
            for rc, texts in legacy.items():
                if rc in threaded:
                    continue
                merged.setdefault(rc, []).extend(texts)

            if merged:
                result[name] = merged
    return result



def main():
    p = OneLineParser()
    p.add_argument("file")
    p.add_argument("--sheet")
    args = p.parse_args()

    raw = extract(Path(args.file).resolve(), args.sheet)
    from xlsx_drawings import col_letter
    out = {
        sheet: {f"{col_letter(c - 1)}{r}": texts for (r, c), texts in sorted(cells.items())}
        for sheet, cells in raw.items()
    }
    print(json.dumps({"file": str(Path(args.file).resolve()), "sheets": out},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
