"""Synthetic workbooks covering the sheet shapes the converters route on.

Ported from the skill's _dev/generate_corpus.py (untracked) so the suite owns
its fixtures. Deterministic: the same six workbooks every run, which is what
the HTML goldens in test_html_regression.py rely on.
"""
from pathlib import Path

import openpyxl

NAMES = ("db_small", "db_large", "structured_small", "structured_large", "multi_sheet", "huge")


def db_small(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "orders"
    ws.append(["id", "name", "qty", "price", "date"])
    for i in range(1, 21):
        ws.append([i, f"product_{i}", i * 2, i * 100, "2026-01-01"])
    wb.save(path)


def db_large(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "log"
    ws.append([f"col_{i}" for i in range(1, 11)])
    for r in range(500):
        ws.append([f"v{r}_{c}" for c in range(10)])
    wb.save(path)


def structured_small(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "チェックシート"
    ws["A1"] = "【法人契約チェックシート】"
    ws.merge_cells("A1:E1")
    ws["A3"], ws["B3"], ws["C3"], ws["D3"], ws["E3"] = "区分", "帳票", "項目", "確認事項", "チェック"
    ws["A4"] = "新契約"
    ws.merge_cells("A4:A30")
    ws["B4"] = "申込書"
    ws.merge_cells("B4:B15")
    ws["B16"] = "取扱報告書"
    ws.merge_cells("B16:B30")
    for i in range(4, 31):
        ws[f"C{i}"] = f"項目{i - 3}"
        ws[f"D{i}"] = f"確認事項の内容 {i - 3}"
        ws[f"E{i}"] = "はい/いいえ"
    wb.save(path)


def structured_large(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "大規模ルール"
    ws["A1"] = "【大規模チェックシート】"
    ws.merge_cells("A1:E1")
    ws["A3"], ws["B3"], ws["C3"], ws["D3"], ws["E3"] = "区分", "帳票", "項目", "確認事項", "チェック"
    ws["A4"] = "新契約"
    ws.merge_cells("A4:A120")
    ws["A121"] = "増額"
    ws.merge_cells("A121:A203")
    row = 4
    for form in ("申込書", "意向確認書", "取扱報告書", "届出書", "同意書"):
        ws[f"B{row}"] = form
        ws.merge_cells(f"B{row}:B{row + 39}")
        row += 40
    for i in range(4, 204):
        ws[f"C{i}"] = f"項目{i - 3}"
        ws[f"D{i}"] = f"確認事項の内容 {i - 3}（詳細は特記事項参照のこと）"
        ws[f"E{i}"] = "はい/非該当/いいえ"
    wb.save(path)


def multi_sheet(path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    ws1 = wb.create_sheet("basic_info")
    ws1.append(["id", "name", "type"])
    for i in range(10):
        ws1.append([i, f"item{i}", "A"])
    ws2 = wb.create_sheet("master_table")
    ws2.append(["code", "label", "cat"])
    for i in range(2000):
        ws2.append([f"M{i:04d}", f"label{i}", "cat1"])
    ws3 = wb.create_sheet("rules_sheet")
    ws3["A1"] = "【ルール一覧】"
    ws3.merge_cells("A1:C1")
    ws3["A2"], ws3["B2"], ws3["C2"] = "区分", "内容", "判定"
    ws3["A3"] = "新規"
    ws3.merge_cells("A3:A20")
    for i in range(3, 21):
        ws3[f"B{i}"] = f"内容{i}"
        ws3[f"C{i}"] = "OK/NG"
    wb.save(path)


def huge(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "big_data"
    ws.append([f"col_{i}" for i in range(1, 51)])
    for r in range(2000):
        ws.append([f"v{r}_{c}" for c in range(50)])
    wb.save(path)


def build(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    out = {}
    for name in NAMES:
        path = root / f"{name}.xlsx"
        globals()[name](path)
        out[name] = path
    return out


if __name__ == "__main__":
    import sys
    for name, path in build(sys.argv[1] if len(sys.argv) > 1 else "corpus").items():
        print(name, path)
