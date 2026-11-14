#!/usr/bin/env python3
"""Regenerate the DIGIT_METRICS literal in src/utils/mdw.ts.

For each font in FONTS, reads unitsPerEm (head table) and the widest advance over digits 0-9
(hmtx table) from the font file, and prints the TypeScript literal. See mdw.ts for the font set
and how those metrics become an MDW.

Also measures CJK normal fonts from Excel for Mac TrueType collections and writes
_dev/measure/digit-metrics-cjk.json.

Requires macOS with Microsoft Excel installed and `fonttools` (`pip install fonttools`).
Run:  python3 scripts/extract-digit-metrics.py
"""
from fontTools.ttLib import TTFont, TTCollection

DFONTS = '/Applications/Microsoft Excel.app/Contents/Resources/DFonts/'

# family -> font file (8 from Excel's DFonts, Georgia from the macOS system font)
FONTS = {
    'Aptos Narrow':    DFONTS + 'Aptos-Narrow.ttf',
    'Aptos':           DFONTS + 'Aptos.ttf',
    'Calibri':         DFONTS + 'Calibri.ttf',
    'Calibri Light':   DFONTS + 'calibril.ttf',
    'Arial':           DFONTS + 'arial.ttf',
    'Times New Roman': DFONTS + 'times.ttf',
    'Verdana':         DFONTS + 'Verdana.ttf',
    'Georgia':         '/System/Library/Fonts/Supplemental/Georgia.ttf',
    'Tahoma':          DFONTS + 'tahoma.ttf',
}
DIGITS = range(ord('0'), ord('9') + 1)

# family -> (collection file, face index). Excel for Mac ships these TrueType
# collections; the face index picks one family out of the collection. The
# family strings are the names the font files themselves carry, which is also
# what Excel writes into styles.xml for a Japanese workbook.
CJK_FACES = {
    'ＭＳ ゴシック':   (DFONTS + 'msgothic.ttc', 0),
    'MS UI Gothic':  (DFONTS + 'msgothic.ttc', 1),
    'ＭＳ Ｐゴシック':  (DFONTS + 'msgothic.ttc', 2),
    'メイリオ':        (DFONTS + 'meiryo.ttc', 0),
    'Meiryo UI':     (DFONTS + 'meiryo.ttc', 2),
    '游ゴシック':      (DFONTS + 'YuGothR.ttc', 0),
    # YuGothR.ttc face 1 is 'Yu Gothic UI Semilight' (nameID 16 alone reads
    # 'Yu Gothic UI') and its digits are proportional, 768 to 1124. The
    # Regular face a workbook means by 'Yu Gothic UI' is YuGothM.ttc face 1,
    # whose digits are monospaced at 1104.
    'Yu Gothic UI':  (DFONTS + 'YuGothM.ttc', 1),
}


def metrics(path):
    font = TTFont(path)
    cmap = font.getBestCmap()
    hmtx = font['hmtx']
    advances = [hmtx[cmap[cp]][0] for cp in DIGITS]
    return font['head'].unitsPerEm, max(advances)


def cjk_metrics():
    """Return {family: {advance, upm}} measured from the collections above."""
    out = {}
    for family, (path, index) in CJK_FACES.items():
        font = TTCollection(path).fonts[index]
        cmap = font.getBestCmap()
        upm = font['head'].unitsPerEm
        advance = max(
            font['hmtx'][cmap[code]][0]
            for code in range(ord('0'), ord('9') + 1)
            if code in cmap
        )
        out[family] = {'advance': advance, 'upm': upm}
    return out


if __name__ == '__main__':
    import json
    import pathlib

    print("const DIGIT_METRICS: Record<string, DigitMetric> = {")
    for family, path in FONTS.items():
        upm, advance = metrics(path)
        print(f"  '{family.lower()}': {{ advance: {advance}, upm: {upm} }},")
    print("};")

    dest = pathlib.Path(__file__).resolve().parent.parent / '_dev' / 'measure'
    dest.mkdir(parents=True, exist_ok=True)
    measured = cjk_metrics()
    (dest / 'digit-metrics-cjk.json').write_text(
        json.dumps(measured, ensure_ascii=False, indent=1) + '\n',
        encoding='utf-8',
    )
    print(json.dumps(measured, ensure_ascii=False, indent=1))
