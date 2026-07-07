#!/usr/bin/env python3
# ivy xlsx→JSON ── stdlib のみ。serve.py の /api/xlsx が subprocess で呼ぶ
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

MAX_SHEETS = 50
MAX_ROWS = 5000
MAX_COLS = 256
NOTE = "日付・時刻は Excel シリアル値(数値)のまま。数式はキャッシュ値。書式・チャートは対象外。"


def local(tag):
    return tag.split("}")[-1] if "}" in tag else tag


def children(el, name):
    return [c for c in list(el) if local(c.tag) == name]


def child(el, name):
    cs = children(el, name)
    return cs[0] if cs else None


def attr_local(el, name):
    for k, v in el.attrib.items():
        if local(k) == name:
            return v
    return None


def col_to_index(letters):
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx - 1


def split_ref(ref):
    m = re.match(r"([A-Za-z]+)(\d+)", ref or "")
    return (m.group(1), int(m.group(2))) if m else (None, None)


def resolve_target(target):
    target = target.lstrip("/")
    return target if target.startswith("xl/") else "xl/" + target


def load_shared_strings(z):
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    root = ET.fromstring(z.read("xl/sharedStrings.xml"))
    out = []
    for si in children(root, "si"):
        out.append("".join(t.text or "" for t in si.iter() if local(t.tag) == "t"))
    return out


def list_sheets(z):
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {}
    rels_path = "xl/_rels/workbook.xml.rels"
    if rels_path in z.namelist():
        rroot = ET.fromstring(z.read(rels_path))
        for rel in list(rroot):
            if local(rel.tag) == "Relationship":
                rels[rel.get("Id")] = rel.get("Target")
    sheets_el = child(wb, "sheets")
    result = []
    for sh in children(sheets_el, "sheet") if sheets_el is not None else []:
        target = rels.get(attr_local(sh, "id"), "")
        if target:
            result.append((sh.get("name") or "", resolve_target(target)))
    return result


def cell_value(c_el, shared):
    t = c_el.get("t")
    v_el = child(c_el, "v")
    if t == "s":
        i = int(v_el.text) if v_el is not None and v_el.text else -1
        return shared[i] if 0 <= i < len(shared) else ""
    if t == "inlineStr":
        is_el = child(c_el, "is")
        if is_el is None:
            return ""
        return "".join(t2.text or "" for t2 in is_el.iter() if local(t2.tag) == "t")
    if t == "str":
        return v_el.text if v_el is not None and v_el.text is not None else ""
    if t == "b":
        return (v_el.text if v_el is not None else None) == "1"
    if v_el is None or v_el.text is None or v_el.text == "":
        return ""
    try:
        f = float(v_el.text)
    except ValueError:
        return v_el.text
    return int(f) if f.is_integer() else f


def parse_sheet(z, path, shared):
    root = ET.fromstring(z.read(path))
    sheet_data = child(root, "sheetData")
    rows, truncated = [], False
    if sheet_data is None:
        return rows, truncated
    for row_el in children(sheet_data, "row"):
        if len(rows) >= MAX_ROWS:
            truncated = True
            break
        row_vals = []
        for c_el in children(row_el, "c"):
            col_letters, _ = split_ref(c_el.get("r"))
            idx = col_to_index(col_letters) if col_letters else len(row_vals)
            if idx >= MAX_COLS:
                truncated = True
                continue
            while len(row_vals) < idx:
                row_vals.append("")
            row_vals.append(cell_value(c_el, shared))
        rows.append(row_vals)
    return rows, truncated


def main():
    if len(sys.argv) != 2:
        print(json.dumps({"error": "引数は xlsx ファイルパスを1つ指定してください"}, ensure_ascii=False))
        return
    path = sys.argv[1]
    try:
        z = zipfile.ZipFile(path)
    except FileNotFoundError:
        print(json.dumps({"error": "指定されたファイルが見つかりません"}, ensure_ascii=False))
        return
    except zipfile.BadZipFile:
        print(json.dumps({"error": "有効な xlsx (zip) ファイルではありません"}, ensure_ascii=False))
        return
    try:
        shared = load_shared_strings(z)
        sheet_defs = list_sheets(z)
        truncated = len(sheet_defs) > MAX_SHEETS
        sheet_defs = sheet_defs[:MAX_SHEETS]
        sheets_out = []
        for name, target in sheet_defs:
            rows, sheet_trunc = parse_sheet(z, target, shared)
            truncated = truncated or sheet_trunc
            sheets_out.append({"name": name, "rows": rows})
        result = {"sheets": sheets_out, "note": NOTE}
        if truncated:
            result["truncated"] = True
        print(json.dumps(result, ensure_ascii=False))
    except ET.ParseError:
        print(json.dumps({"error": "シートの XML 解析に失敗しました"}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"error": f"読み込み中にエラーが発生しました: {e}"}, ensure_ascii=False))
    finally:
        z.close()


if __name__ == "__main__":
    main()
