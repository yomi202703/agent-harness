#!/usr/bin/env python3
"""xlsx 内のセルコメントを抽出し、アンカーセル (row,col) 付きで返す。

2 系統を扱う:
  - 旧コメント / メモ (legacy): xl/comments{N}.xml（rel type .../comments）。
      openpyxl も cell.comment で拾えるが、スレッドコメント併用時の重複処理と
      作者解決を自前で制御したいので OOXML を直接読む（drawings と同方針）。
  - スレッドコメント (threaded): xl/threadedComments/threadedComment{N}.xml。
      作者は xl/persons/person*.xml の displayName で解決する。

同一セルに threaded と legacy が両方あるとき（Excel は後方互換のため threaded を
legacy にも二重書きする）は threaded を優先し、その ref の legacy は捨てる（重複防止）。

sheet ↔ comments パートの対応は必ずそのシートの .rels 経由で解決する
（comments1.xml がどのシートのものかはファイル名では決まらない）。rel type は
バージョン差に強いよう末尾一致で判定する。

返り値: {sheet_name: {(row1, col1): ["作者: 本文", ...]}}  # 1-indexed の (row, col)
スレッドは投稿順（親→返信）に並ぶ。
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from openpyxl.utils import coordinate_to_tuple

sys.path.insert(0, str(Path(__file__).parent))
# drawings と同じパッケージ・グラフ解決を共用する（重複実装を避ける）。
from xlsx_drawings import (  # noqa: E402
    NS, _parse_xml, _read_relationships, _resolve_target, _sheet_map,
)
from one_line_parser import OneLineParser  # noqa: E402

def _local(tag: str) -> str:
    """'{ns}local' → 'local'。MS 拡張は名前空間版が変わり得るので局所名で当てる。"""
    return tag.split("}", 1)[-1]


def _ref_to_rc(ref: str) -> Optional[Tuple[int, int]]:
    """コメントの ref ('B2' 等) を 1-indexed (row, col) に。範囲指定は左上を採る。"""
    ref = (ref or "").split(":")[0].strip()
    if not ref:
        return None
    try:
        r, c = coordinate_to_tuple(ref)  # openpyxl: (row, column) いずれも 1-index
        return (r, c)
    except Exception:
        return None


def _fmt(author: str, text: str) -> str:
    """注記 1 件を「作者: 本文」の 1 行に畳む（改行・連続空白は 1 空白に圧縮）。"""
    text = " ".join((text or "").split())
    author = (author or "").strip()
    return f"{author}: {text}" if author else text


def _runs_text(text_el, s_ns: str) -> str:
    """legacy comment の <text> 配下 <t> を全連結（複数 run をまたいで本文を復元）。"""
    return "".join(t.text or "" for t in text_el.iter("{%s}t" % s_ns))


# ---------- 個別パート parse ----------

def _parse_legacy(z: zipfile.ZipFile, path: str) -> Dict[Tuple[int, int], List[str]]:
    """xl/comments{N}.xml を parse → {(row1,col1): ["作者: 本文", ...]}。"""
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
    """xl/threadedComments/threadedComment{N}.xml を parse。作者は persons で解決。

    局所名で当てるので名前空間バージョン差に強い。文書順を保つのでスレッドは
    親→返信の順に並ぶ。"""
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
    """xl/persons/person*.xml から {personId: displayName}。無ければ空。"""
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


# ---------- シート単位のオーケストレーション ----------

def _rel_targets(rels: Dict[str, Dict[str, str]], sheet_xml_path: str, suffix: str) -> List[str]:
    """rel Type が suffix で終わるものの Target をシート基準で解決して返す。"""
    return [
        _resolve_target(sheet_xml_path, r["Target"])
        for r in rels.values()
        if (r.get("Type") or "").endswith(suffix)
    ]


def extract(xlsx_path: Path, only_sheet: Optional[str] = None) -> Dict[str, dict]:
    """{sheet_name: {(row1,col1): ["作者: 本文", ...]}} を返す。コメント無しのシートは省く。"""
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
                if rc in threaded:  # threaded を正とし legacy の後方互換複製は捨てる
                    continue
                merged.setdefault(rc, []).extend(texts)

            if merged:
                result[name] = merged
    return result


# ---------- CLI ----------

def main():
    p = OneLineParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file")
    p.add_argument("--sheet", help="limit to one sheet")
    args = p.parse_args()

    raw = extract(Path(args.file).resolve(), args.sheet)
    # tuple キーは JSON 不可 → CLI では 'B2' 表記に直して出す。
    from xlsx_drawings import col_letter
    out = {
        sheet: {f"{col_letter(c - 1)}{r}": texts for (r, c), texts in sorted(cells.items())}
        for sheet, cells in raw.items()
    }
    print(json.dumps({"file": str(Path(args.file).resolve()), "sheets": out},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
