#!/usr/bin/env python3
# ivy xlsx→JSON(値+結合+列幅+基本書式) ── stdlib のみ。serve.py の /api/xlsx が subprocess で呼ぶ
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

MAX_SHEETS = 50
MAX_ROWS = 5000
MAX_COLS = 256
NOTE = "日付・時刻は Excel シリアル値(数値)のまま。数式はキャッシュ値。書式は基本のみ反映(太字/斜体/文字色/塗り/罫線/中央揃え等)。チャートは対象外。"
DEFAULT_STYLE_DEF = {"b": False, "i": False, "sz": None, "fg": None, "bg": None, "align": None, "border": False}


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


def flag_true(el):
    # <b/> のような空要素は真、val="0"/"false" のみ偽扱い
    if el is None:
        return False
    v = el.get("val")
    return True if v is None else v not in ("0", "false")


def clean_num(s):
    if s is None:
        return None
    try:
        f = float(s)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else f


def color_rgb(parent, tag):
    if parent is None:
        return None
    el = child(parent, tag)
    return el.get("rgb") if el is not None else None


def argb_to_hex(rgb):
    # theme/indexed 色(rgb 属性なし)は対応せず null
    if not rgb:
        return None
    rgb = rgb.strip()
    if len(rgb) == 8:
        rgb = rgb[2:]
    if len(rgb) != 6:
        return None
    return "#" + rgb.upper()


def load_shared_strings(z):
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    root = ET.fromstring(z.read("xl/sharedStrings.xml"))
    out = []
    for si in children(root, "si"):
        out.append("".join(t.text or "" for t in si.iter() if local(t.tag) == "t"))
    return out


def parse_styles(z):
    if "xl/styles.xml" not in z.namelist():
        return [dict(DEFAULT_STYLE_DEF)]
    root = ET.fromstring(z.read("xl/styles.xml"))
    fonts_el = child(root, "fonts")
    fills_el = child(root, "fills")
    borders_el = child(root, "borders")
    cellxfs_el = child(root, "cellXfs")

    fonts = []
    for f_el in (children(fonts_el, "font") if fonts_el is not None else []):
        sz_el = child(f_el, "sz")
        fonts.append({
            "b": flag_true(child(f_el, "b")),
            "i": flag_true(child(f_el, "i")),
            "sz": clean_num(sz_el.get("val")) if sz_el is not None else None,
            "fg": argb_to_hex(color_rgb(f_el, "color")),
        })

    fills = []
    for fill_el in (children(fills_el, "fill") if fills_el is not None else []):
        pf = child(fill_el, "patternFill")
        fills.append(argb_to_hex(color_rgb(pf, "fgColor")))

    borders = []
    for border_el in (children(borders_el, "border") if borders_el is not None else []):
        has_border = False
        for side in ("left", "right", "top", "bottom"):
            side_el = child(border_el, side)
            st = side_el.get("style") if side_el is not None else None
            if st and st != "none":
                has_border = True
        borders.append(has_border)

    style_defs = []
    for xf_el in (children(cellxfs_el, "xf") if cellxfs_el is not None else []):
        font_id = int(xf_el.get("fontId") or 0)
        fill_id = int(xf_el.get("fillId") or 0)
        border_id = int(xf_el.get("borderId") or 0)
        font = fonts[font_id] if 0 <= font_id < len(fonts) else {}
        # fillId 0,1 は既定塗り(none / gray125)なので無視
        bg = fills[fill_id] if fill_id not in (0, 1) and 0 <= fill_id < len(fills) else None
        border = borders[border_id] if 0 <= border_id < len(borders) else False
        align_el = child(xf_el, "alignment")
        h = align_el.get("horizontal") if align_el is not None else None
        align = h if h in ("left", "center", "right") else None
        style_defs.append({
            "b": font.get("b", False),
            "i": font.get("i", False),
            "sz": font.get("sz"),
            "fg": font.get("fg"),
            "bg": bg,
            "align": align,
            "border": border,
        })
    return style_defs if style_defs else [dict(DEFAULT_STYLE_DEF)]


def parse_merges(root):
    mc_el = child(root, "mergeCells")
    if mc_el is None:
        return []
    merges = []
    for m_el in children(mc_el, "mergeCell"):
        ref = m_el.get("ref") or ""
        if ":" not in ref:
            continue
        a, b = ref.split(":", 1)
        c1, r1 = split_ref(a)
        c2, r2 = split_ref(b)
        if not (c1 and r1 and c2 and r2):
            continue
        merges.append([r1 - 1, col_to_index(c1), r2 - 1, col_to_index(c2)])
    return merges


def parse_cols(root):
    cols_el = child(root, "cols")
    if cols_el is None:
        return []
    entries = []
    max_idx = -1
    for col_el in children(cols_el, "col"):
        try:
            mn = int(col_el.get("min"))
            mx = int(col_el.get("max"))
        except (TypeError, ValueError):
            continue
        width = clean_num(col_el.get("width"))
        mx = min(mx, MAX_COLS)
        entries.append((mn - 1, mx - 1, width))
        max_idx = max(max_idx, mx - 1)
    if max_idx < 0:
        return []
    max_idx = min(max_idx, MAX_COLS - 1)
    widths = [None] * (max_idx + 1)
    for mn0, mx0, width in entries:
        for i in range(mn0, min(mx0, max_idx) + 1):
            if 0 <= i <= max_idx:
                widths[i] = width
    return widths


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


def parse_sheet(z, path, shared, style_count):
    root = ET.fromstring(z.read(path))
    sheet_data = child(root, "sheetData")
    rows, styles_out, row_heights = [], [], {}
    truncated = False
    if sheet_data is not None:
        for row_el in children(sheet_data, "row"):
            if len(rows) >= MAX_ROWS:
                truncated = True
                break
            r_attr = row_el.get("r")
            row_idx0 = int(r_attr) - 1 if r_attr else len(rows)
            row_vals, row_styles = [], []
            for c_el in children(row_el, "c"):
                col_letters, _ = split_ref(c_el.get("r"))
                idx = col_to_index(col_letters) if col_letters else len(row_vals)
                if idx >= MAX_COLS:
                    truncated = True
                    continue
                while len(row_vals) < idx:
                    row_vals.append("")
                    row_styles.append(0)
                row_vals.append(cell_value(c_el, shared))
                s_attr = c_el.get("s")
                s_idx = int(s_attr) if s_attr else 0
                if not (0 <= s_idx < style_count):
                    s_idx = 0
                row_styles.append(s_idx)
            rows.append(row_vals)
            styles_out.append(row_styles)
            if row_el.get("customHeight") in ("1", "true", "True"):
                ht = clean_num(row_el.get("ht"))
                if ht is not None:
                    row_heights[str(row_idx0)] = ht
    merges = parse_merges(root)
    col_widths = parse_cols(root)
    return rows, styles_out, merges, col_widths, row_heights, truncated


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
        style_defs = parse_styles(z)
        sheet_defs = list_sheets(z)
        truncated = len(sheet_defs) > MAX_SHEETS
        sheet_defs = sheet_defs[:MAX_SHEETS]
        sheets_out = []
        for name, target in sheet_defs:
            rows, styles, merges, col_widths, row_heights, sheet_trunc = parse_sheet(
                z, target, shared, len(style_defs)
            )
            truncated = truncated or sheet_trunc
            sheets_out.append({
                "name": name,
                "rows": rows,
                "styles": styles,
                "merges": merges,
                "colWidths": col_widths,
                "rowHeights": row_heights,
            })
        result = {"sheets": sheets_out, "styleDefs": style_defs, "note": NOTE}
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
