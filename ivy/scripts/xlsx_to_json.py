#!/usr/bin/env python3
# ivy xlsx→JSON(値+結合+列幅+書式) ── stdlib のみ。serve.py の /api/xlsx が subprocess で呼ぶ
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta

MAX_SHEETS = 50
MAX_ROWS = 5000
MAX_COLS = 256
NOTE = "数式はキャッシュ値。日付/時刻は書式を検出して文字列化(不明な数値書式は生値)。辺別罫線・縦位置・折返し・下線・indexed/theme 色を best-effort で反映。チャート・画像は対象外。"
DEFAULT_STYLE_DEF = {
    "b": False, "i": False, "u": False, "sz": None, "fg": None, "bg": None,
    "align": None, "valign": None, "wrap": False,
    "bt": None, "br": None, "bb": None, "bl": None,
}

# Excel シリアル日付の基準(1900 閏バグを吸収する 1899-12-30 起点)
EXCEL_EPOCH = datetime(1899, 12, 30)

# 組込の日付/時刻 numFmt(ECMA-376 の予約 id)
BUILTIN_DATE = {14, 15, 16, 17, 22}
BUILTIN_TIME = {18, 19, 20, 21, 45, 46, 47}
BUILTIN_DATETIME = {22}

# Excel の辺線種 → CSS 記述(色は別途付与)
BORDER_CSS = {
    "thin": "1px solid", "hair": "1px solid", "medium": "2px solid",
    "thick": "3px solid", "double": "3px double",
    "dashed": "1px dashed", "mediumDashed": "2px dashed",
    "dotted": "1px dotted", "dashDot": "1px dashed", "dashDotDot": "1px dashed",
    "mediumDashDot": "2px dashed", "mediumDashDotDot": "2px dashed",
    "slantDashDot": "1px dashed",
}

# レガシー indexed パレット(ECMA-376 標準・64/65 は自動色 → None)
INDEXED_PALETTE = [
    "000000", "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF", "00FFFF",
    "000000", "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF", "00FFFF",
    "800000", "008000", "000080", "808000", "800080", "008080", "C0C0C0", "808080",
    "9999FF", "993366", "FFFFCC", "CCFFFF", "660066", "FF8080", "0066CC", "CCCCFF",
    "000080", "FF00FF", "FFFF00", "00FFFF", "800080", "800000", "008080", "0000FF",
    "00CCFF", "CCFFFF", "CCFFCC", "FFFF99", "99CCFF", "FF99CC", "CC99FF", "FFCC99",
    "3366FF", "33CCCC", "99CC00", "FFCC00", "FF9900", "FF6600", "666699", "969696",
    "003366", "339966", "003300", "333300", "993300", "993366", "333399", "333333",
]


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


def argb_to_hex(rgb):
    if not rgb:
        return None
    rgb = rgb.strip()
    if len(rgb) == 8:
        rgb = rgb[2:]
    if len(rgb) != 6:
        return None
    return "#" + rgb.upper()


def apply_tint(hex6, tint):
    # theme/indexed 色に付く tint(-1..1)で明度を調整(best-effort)
    if not hex6 or not tint:
        return hex6
    try:
        t = float(tint)
    except (TypeError, ValueError):
        return hex6
    if t == 0:
        return hex6
    h = hex6.lstrip("#")
    if len(h) != 6:
        return hex6
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    mx, mn = max(r, g, b), min(r, g, b)
    lum = (mx + mn) / 2.0
    d = mx - mn
    if d == 0:
        hue = sat = 0.0
    else:
        sat = d / (2 - mx - mn) if lum > 0.5 else d / (mx + mn)
        if mx == r:
            hue = ((g - b) / d) % 6
        elif mx == g:
            hue = (b - r) / d + 2
        else:
            hue = (r - g) / d + 4
        hue /= 6.0
    lum = lum * (1 + t) if t < 0 else lum * (1 - t) + t
    lum = max(0.0, min(1.0, lum))
    if sat == 0:
        rr = gg = bb = lum
    else:
        q = lum * (1 + sat) if lum < 0.5 else lum + sat - lum * sat
        p = 2 * lum - q

        def hue2rgb(tc):
            tc %= 1.0
            if tc < 1 / 6:
                return p + (q - p) * 6 * tc
            if tc < 1 / 2:
                return q
            if tc < 2 / 3:
                return p + (q - p) * (2 / 3 - tc) * 6
            return p
        rr, gg, bb = hue2rgb(hue + 1 / 3), hue2rgb(hue), hue2rgb(hue - 1 / 3)
    return "#" + "".join("%02X" % round(v * 255) for v in (rr, gg, bb))


def load_theme_palette(z):
    # theme index → hex。clrScheme 文書順は [dk1,lt1,dk2,lt2,a1..a6,hlink,folHlink]。
    # Excel の theme 属性は 0/1・2/3 が入れ替わる(0=lt1,1=dk1,...)ので remap で吸収。
    path = "xl/theme/theme1.xml"
    if path not in z.namelist():
        return []
    try:
        root = ET.fromstring(z.read(path))
    except ET.ParseError:
        return []
    elements = child(root, "themeElements")
    scheme = child(elements, "clrScheme") if elements is not None else None
    if scheme is None:
        return []
    doc_order = []
    for slot in list(scheme):
        inner = list(slot)
        if not inner:
            doc_order.append(None)
            continue
        c = inner[0]
        tag = local(c.tag)
        if tag == "sysClr":
            doc_order.append(c.get("lastClr") or c.get("val"))
        elif tag == "srgbClr":
            doc_order.append(c.get("val"))
        else:
            doc_order.append(None)
    # remap: theme idx → 文書順 index
    remap = [1, 0, 3, 2, 4, 5, 6, 7, 8, 9, 10, 11]
    out = []
    for src in remap:
        raw = doc_order[src] if 0 <= src < len(doc_order) else None
        out.append(argb_to_hex(raw))
    return out


def resolve_color(color_el, theme_pal, indexed_pal):
    # rgb / theme / indexed / auto を best-effort で hex に。tint も適用。
    if color_el is None:
        return None
    if color_el.get("auto") in ("1", "true"):
        return None
    tint = color_el.get("tint")
    rgb = color_el.get("rgb")
    if rgb:
        return apply_tint(argb_to_hex(rgb), tint)
    theme = color_el.get("theme")
    if theme is not None:
        try:
            ti = int(theme)
        except ValueError:
            ti = -1
        base = theme_pal[ti] if 0 <= ti < len(theme_pal) else None
        return apply_tint(base, tint)
    indexed = color_el.get("indexed")
    if indexed is not None:
        try:
            ix = int(indexed)
        except ValueError:
            ix = -1
        if ix in (64, 65):  # 自動(前景/背景)
            return None
        raw = indexed_pal[ix] if 0 <= ix < len(indexed_pal) else None
        return apply_tint(argb_to_hex(raw), tint) if raw else None
    return None


def side_css(side_el, theme_pal, indexed_pal):
    if side_el is None:
        return None
    st = side_el.get("style")
    if not st or st == "none":
        return None
    css = BORDER_CSS.get(st, "1px solid")
    color = resolve_color(child(side_el, "color"), theme_pal, indexed_pal) or "#000000"
    return css + " " + color


def load_shared_strings(z):
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    root = ET.fromstring(z.read("xl/sharedStrings.xml"))
    out = []
    for si in children(root, "si"):
        out.append("".join(t.text or "" for t in si.iter() if local(t.tag) == "t"))
    return out


def numfmt_kind(fmt_id, custom_codes):
    # 組込 id / カスタム formatCode から日付種別を判定。None=数値扱い。
    if fmt_id in BUILTIN_DATETIME:
        return "datetime"
    if fmt_id in BUILTIN_DATE:
        return "date"
    if fmt_id in BUILTIN_TIME:
        return "time"
    code = custom_codes.get(fmt_id)
    if not code:
        return None
    # リテラル("..." / \x)と角括弧([Red],[$-411] 等)を除去してからトークン判定
    stripped = re.sub(r'"[^"]*"', "", code)
    stripped = re.sub(r"\\.", "", stripped)
    stripped = re.sub(r"\[[^\]]*\]", "", stripped)
    stripped = stripped.lower()
    has_date = ("y" in stripped) or ("d" in stripped)
    has_time = ("h" in stripped) or ("s" in stripped)
    if has_date and has_time:
        return "datetime"
    if has_date:
        return "date"
    if has_time:
        return "time"
    return None


def serial_to_str(value, kind):
    try:
        serial = float(value)
    except (TypeError, ValueError):
        return None
    if kind in ("date", "datetime") and serial < 1:
        return None
    try:
        dt = EXCEL_EPOCH + timedelta(days=serial)
    except (OverflowError, OSError):
        return None
    if kind == "time":
        return dt.strftime("%H:%M:%S") if dt.second else "%d:%02d" % (dt.hour, dt.minute)
    if kind == "datetime":
        base = "%d/%d/%d %d:%02d" % (dt.year, dt.month, dt.day, dt.hour, dt.minute)
        return base
    return "%d/%d/%d" % (dt.year, dt.month, dt.day)


def parse_styles(z):
    theme_pal = load_theme_palette(z)
    indexed_pal = list(INDEXED_PALETTE)
    if "xl/styles.xml" not in z.namelist():
        return [dict(DEFAULT_STYLE_DEF)], [None]
    root = ET.fromstring(z.read("xl/styles.xml"))

    # colors/indexedColors によるパレット上書き
    colors_el = child(root, "colors")
    if colors_el is not None:
        idx_el = child(colors_el, "indexedColors")
        if idx_el is not None:
            for i, rc in enumerate(children(idx_el, "rgbColor")):
                if i < len(indexed_pal) and rc.get("rgb"):
                    hx = argb_to_hex(rc.get("rgb"))
                    if hx:
                        indexed_pal[i] = hx.lstrip("#")

    # カスタム numFmt(id → formatCode)
    custom_codes = {}
    numfmts_el = child(root, "numFmts")
    if numfmts_el is not None:
        for nf in children(numfmts_el, "numFmt"):
            try:
                custom_codes[int(nf.get("numFmtId"))] = nf.get("formatCode") or ""
            except (TypeError, ValueError):
                continue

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
            "u": child(f_el, "u") is not None,
            "sz": clean_num(sz_el.get("val")) if sz_el is not None else None,
            "fg": resolve_color(child(f_el, "color"), theme_pal, indexed_pal),
        })

    fills = []
    for fill_el in (children(fills_el, "fill") if fills_el is not None else []):
        pf = child(fill_el, "patternFill")
        pt = pf.get("patternType") if pf is not None else None
        if pf is None or pt in (None, "none"):
            fills.append(None)
        else:
            fills.append(resolve_color(child(pf, "fgColor"), theme_pal, indexed_pal))

    borders = []
    for border_el in (children(borders_el, "border") if borders_el is not None else []):
        borders.append({
            "bt": side_css(child(border_el, "top"), theme_pal, indexed_pal),
            "br": side_css(child(border_el, "right"), theme_pal, indexed_pal),
            "bb": side_css(child(border_el, "bottom"), theme_pal, indexed_pal),
            "bl": side_css(child(border_el, "left"), theme_pal, indexed_pal),
        })

    style_defs, date_kinds = [], []
    for xf_el in (children(cellxfs_el, "xf") if cellxfs_el is not None else []):
        font_id = int(xf_el.get("fontId") or 0)
        fill_id = int(xf_el.get("fillId") or 0)
        border_id = int(xf_el.get("borderId") or 0)
        num_id = int(xf_el.get("numFmtId") or 0)
        font = fonts[font_id] if 0 <= font_id < len(fonts) else {}
        # fillId 0,1 は既定塗り(none / gray125)なので無視
        bg = fills[fill_id] if fill_id not in (0, 1) and 0 <= fill_id < len(fills) else None
        border = borders[border_id] if 0 <= border_id < len(borders) else {}
        align_el = child(xf_el, "alignment")
        h = align_el.get("horizontal") if align_el is not None else None
        align = h if h in ("left", "center", "right") else None
        v = align_el.get("vertical") if align_el is not None else None
        valign = {"top": "top", "center": "middle", "bottom": "bottom"}.get(v)
        wrap = (align_el.get("wrapText") in ("1", "true")) if align_el is not None else False
        style_defs.append({
            "b": font.get("b", False),
            "i": font.get("i", False),
            "u": font.get("u", False),
            "sz": font.get("sz"),
            "fg": font.get("fg"),
            "bg": bg,
            "align": align,
            "valign": valign,
            "wrap": wrap,
            "bt": border.get("bt"),
            "br": border.get("br"),
            "bb": border.get("bb"),
            "bl": border.get("bl"),
        })
        date_kinds.append(numfmt_kind(num_id, custom_codes))
    if not style_defs:
        return [dict(DEFAULT_STYLE_DEF)], [None]
    return style_defs, date_kinds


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
    fmt_el = child(root, "sheetFormatPr")
    default_w = clean_num(fmt_el.get("defaultColWidth")) if fmt_el is not None else None
    if cols_el is None:
        return [], []
    entries = []
    max_idx = -1
    hidden = set()
    for col_el in children(cols_el, "col"):
        try:
            mn = int(col_el.get("min"))
            mx = int(col_el.get("max"))
        except (TypeError, ValueError):
            continue
        width = clean_num(col_el.get("width"))
        is_hidden = col_el.get("hidden") in ("1", "true")
        mx = min(mx, MAX_COLS)
        entries.append((mn - 1, mx - 1, width, is_hidden))
        max_idx = max(max_idx, mx - 1)
    if max_idx < 0:
        return [], []
    max_idx = min(max_idx, MAX_COLS - 1)
    widths = [None] * (max_idx + 1)
    for mn0, mx0, width, is_hidden in entries:
        for i in range(mn0, min(mx0, max_idx) + 1):
            if 0 <= i <= max_idx:
                widths[i] = width
                if is_hidden:
                    hidden.add(i)
    # 末尾のデフォルト幅(= sheet default に等しい)の連続を刈る
    if default_w is not None:
        while widths and widths[-1] is not None and abs(widths[-1] - default_w) < 0.01 and (len(widths) - 1) not in hidden:
            widths.pop()
    return widths, sorted(hidden)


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


def parse_sheet(z, path, shared, style_count, date_kinds):
    root = ET.fromstring(z.read(path))
    sheet_data = child(root, "sheetData")
    rows, styles_out, row_heights = [], [], {}
    hidden_rows = []
    truncated = False
    if sheet_data is not None:
        for row_el in children(sheet_data, "row"):
            if len(rows) >= MAX_ROWS:
                truncated = True
                break
            row_out_idx = len(rows)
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
                s_attr = c_el.get("s")
                s_idx = int(s_attr) if s_attr else 0
                if not (0 <= s_idx < style_count):
                    s_idx = 0
                val = cell_value(c_el, shared)
                # 数値かつ日付書式 → 文字列化(t 属性なしのセルのみ数値扱い)
                kind = date_kinds[s_idx] if 0 <= s_idx < len(date_kinds) else None
                if kind and c_el.get("t") in (None, "n") and isinstance(val, (int, float)) and not isinstance(val, bool):
                    conv = serial_to_str(val, kind)
                    if conv is not None:
                        val = conv
                row_vals.append(val)
                row_styles.append(s_idx)
            rows.append(row_vals)
            styles_out.append(row_styles)
            if row_el.get("hidden") in ("1", "true", "True"):
                hidden_rows.append(row_out_idx)
            if row_el.get("customHeight") in ("1", "true", "True"):
                ht = clean_num(row_el.get("ht"))
                if ht is not None:
                    row_heights[str(row_out_idx)] = ht
    merges = parse_merges(root)
    col_widths, hidden_cols = parse_cols(root)
    return {
        "rows": rows, "styles": styles_out, "merges": merges,
        "colWidths": col_widths, "rowHeights": row_heights,
        "hiddenRows": hidden_rows, "hiddenCols": hidden_cols,
        "truncated": truncated,
    }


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
        style_defs, date_kinds = parse_styles(z)
        sheet_defs = list_sheets(z)
        truncated = len(sheet_defs) > MAX_SHEETS
        sheet_defs = sheet_defs[:MAX_SHEETS]
        sheets_out = []
        for name, target in sheet_defs:
            sh = parse_sheet(z, target, shared, len(style_defs), date_kinds)
            truncated = truncated or sh.pop("truncated")
            sh["name"] = name
            sheets_out.append(sh)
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
