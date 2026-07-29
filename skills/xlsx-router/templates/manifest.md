# Workbook: <original filename>

> 元ファイル: <absolute path>
> シート数: <N>
> 生成日: <YYYY-MM-DD>

## Sheets

| シート | 規模 (行×列) | 形式 | 図形/コメント | 出力ファイル |
|---|---|---|---|---|
| <sheet1> | 11×21 | html | 0 / 12 | `<slug1>.html` |
| <sheet2> | 60×32 | html | 52 / 0 | `<slug2>.html` |
| <sheet3> | 3862×11 | jsonl | 17 / 0 | `<slug3>.jsonl` + `<slug3>.meta.json` |
| <sheet4> | 7472×3 | jsonl | 0 / 0 | `<slug4>.jsonl` + `<slug4>.meta.json` |

## Detected relationships (heuristic)

(If none found, write `なし` explicitly. Do not omit the section.)

- `<slug3>.jsonl` と `<slug4>.jsonl` に共通カラム候補: `プランコード`
  - 各 `.meta.json` の列インデックスで、その列が値を持つ行範囲を確認できる
  - 備考: heuristic - 人間確認が必要

## 原本要否

- 各シートの manifest.md 冒頭の判定を1行で写す。未対応パート / 未表現機能があれば名指しする。

## Notes

- 判定根拠 / 未解決事項を自由記述。
- 結合解釈で特殊な判断をした場合はここに書く（例: `sheet3` の D11:G11 は Rule 2b でD列のみに帰属させた）。
