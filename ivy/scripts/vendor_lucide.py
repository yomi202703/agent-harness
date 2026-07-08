#!/usr/bin/env python3
# lucide アイコンの vendoring(ISC ライセンス・lucide-static から取得)。
# ADE 画面(templates/ade-screen.js)が使う分だけを templates/ade-icons.js に焼く。
# 実行時 fetch はしない(単一 HTML・外部依存ゼロの確定制約)── これは build 時の道具。
# 再生成: python3 scripts/vendor_lucide.py
import json, re, sys, urllib.request, os

VER = "0.525.0"
OUT = os.path.expanduser("~/.claude/skills/ivy/templates/ade-icons.js")

# orca renderer 仕様書(2026-07-08 解析)に登場する lucide 名(kebab-case)
NAMES = """
activity arrow-left arrow-right arrow-up bell bell-dot bell-off book-open
calendar-clock case-sensitive check chevron-down chevron-right circle-alert
circle-check circle-help circle-slash circle-x clipboard clipboard-copy copy
corner-down-left crosshair ellipsis ellipsis-vertical eraser external-link eye
file-text files folder folder-input folder-open folder-plus folder-tree
git-branch git-branch-plus git-fork git-merge github globe kanban keyboard
link list-checks list-collapse list-filter loader-circle maximize-2 mic
message-square message-square-text minimize-2 moon panel-bottom-close
panel-left panel-right panel-right-close panels-top-left pencil pin pin-off
play plug plug-zap plus refresh-cw regex rotate-cw scroll-text search send
server server-off settings settings-2 shapes shield-question
sliders-horizontal smartphone square square-split-vertical square-terminal
star terminal trash-2 triangle-alert unlink whole-word workflow wrench x
""".split()

def fetch(name):
    url = f"https://unpkg.com/lucide-static@{VER}/icons/{name}.svg"
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            return r.read().decode("utf-8")
    except Exception as e:
        return None

# lucide の改名(旧名 → 現行名)。orca は旧名 import を使うが static パッケージは現行名。
RENAMES = {"circle-help": "circle-question-mark", "shield-question": "shield-question-mark"}

icons = {}
missing = []
for n in NAMES:
    svg = fetch(RENAMES.get(n, n))
    if svg is None:
        missing.append(n)
        continue
    # <svg ...> の中身だけ取り出す(描画時に共通属性で包み直す)
    m = re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S)
    inner = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    icons[n] = inner

with open(OUT, "w", encoding="utf-8") as f:
    f.write("// lucide-static v%s の vendoring(ISC License, https://lucide.dev)\n" % VER)
    f.write("// 再生成: python3 scripts/vendor_lucide.py ── 手で編集しない\n")
    f.write("var ADE_ICONS = " + json.dumps(icons, ensure_ascii=False, indent=0) + ";\n")
    f.write("""function adeIcon(name, size, cls){
  var inner = ADE_ICONS[name] || '';
  return '<svg width="' + (size||16) + '" height="' + (size||16) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="ade-i ' + (cls||'') + '">' + inner + '</svg>';
}
""")

print("wrote %d icons -> %s" % (len(icons), OUT))
if missing:
    print("MISSING:", " ".join(missing))
    sys.exit(1)
