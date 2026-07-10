#!/usr/bin/env python3
"""_proto-reconcile.py — 編集ループ後半の抽出器。

人が編集して返してきた canvas 成果物(edited)を、焼いた元版(original)と突き合わせ、
「何がどう変わったか」を agent が意図として読める構造化 change list に落とす。
返却 HTML を literal 採用するのではなく、この change list + コメントを読んで
agent が真実(コード/token/design)側を直す ── がループの設計。

依存なし(標準ライブラリのみ)。使い方:
  python3 _proto-reconcile.py <original.html> <edited.html> [--json out.json]
"""
import sys, re, json
from html.parser import HTMLParser
from difflib import SequenceMatcher

BLK_CLASSES = ['h1', 'h2', 'lead', 'p', 'tile', 'callout', 'table']
CAMEL = {'font-size': 'fontSize', 'font-weight': 'fontWeight', 'font-family': 'fontFamily',
         'background-color': 'backgroundColor', 'color': 'color', 'width': 'width', 'height': 'height'}


def parse_style(style):
    style = style or ''
    out = {}
    for part in style.split(';'):
        if ':' not in part:
            continue
        k, v = part.split(':', 1)
        k, v = k.strip(), v.strip()
        if k in CAMEL:
            out[CAMEL[k]] = v
    m = re.search(r'translate\(\s*(-?[\d.]+)px[,\s]+(-?[\d.]+)px', style)
    out['x'] = round(float(m.group(1))) if m else 0
    out['y'] = round(float(m.group(2))) if m else 0
    r = re.search(r'rotate\(\s*(-?[\d.]+)deg', style)
    out['rotate'] = round(float(r.group(1))) if r else 0
    return out


class CanvasParser(HTMLParser):
    """#canvas の直下 .blk を1ブロックずつ収集(入れ子の内部 div/table は本文に畳む)。"""
    def __init__(self):
        super().__init__()
        self.in_canvas = False
        self.canvas_depth = None
        self.div_depth = 0
        self.blocks = []
        self.cur = None
        self.cur_depth = None
        self.comments = []
        self._in_comment_script = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'script' and a.get('id') == 'ivy-comments':
            self._in_comment_script = True
            return
        if tag == 'div':
            self.div_depth += 1
            if a.get('id') == 'canvas':
                self.in_canvas = True
                self.canvas_depth = self.div_depth
                return
            if self.in_canvas and self.cur is None and self.div_depth == self.canvas_depth + 1:
                cls = a.get('class') or ''
                if 'blk' in cls.split():
                    prim = next((c for c in cls.split() if c in BLK_CLASSES), '?')
                    self.cur = {'class': cls, 'prim': prim, 'style': parse_style(a.get('style')),
                                'note': a.get('data-note') or '', 'text': ''}
                    self.cur_depth = self.div_depth

    def handle_data(self, data):
        if self._in_comment_script:
            try:
                self.comments = json.loads(data.strip())
            except Exception:
                pass
            return
        if self.cur is not None:
            self.cur['text'] += data

    def handle_endtag(self, tag):
        if tag == 'script' and self._in_comment_script:
            self._in_comment_script = False
            return
        if tag == 'div':
            if self.cur is not None and self.div_depth == self.cur_depth:
                self.cur['text'] = re.sub(r'\s+', ' ', self.cur['text']).strip()
                self.blocks.append(self.cur)
                self.cur = None
            if self.in_canvas and self.div_depth == self.canvas_depth:
                self.in_canvas = False
            self.div_depth -= 1


def load(path):
    p = CanvasParser()
    p.feed(open(path, encoding='utf-8').read())
    return p.blocks, p.comments


def sim(a, b):
    return SequenceMatcher(None, a, b).ratio()


def match(orig, edited):
    """edited 各ブロックに orig の最良一致を割当(同 prim クラス優先・本文類似度で)。"""
    used = set()
    pairs = []
    for e in edited:
        best, bi, bs = None, -1, 0.30
        for i, o in enumerate(orig):
            if i in used or o['prim'] != e['prim']:
                continue
            s = sim(o['text'], e['text']) + (0.15 if o['text'] == e['text'] else 0)
            if s > bs:
                best, bi, bs = o, i, s
        if best is not None:
            used.add(bi)
            pairs.append((best, e))
        else:
            pairs.append((None, e))  # added
    removed = [o for i, o in enumerate(orig) if i not in used]
    return pairs, removed


def diff_block(o, e):
    ch = []
    dx, dy = e['style']['x'] - o['style']['x'], e['style']['y'] - o['style']['y']
    if abs(dx) > 2 or abs(dy) > 2:
        ch.append(f"移動 ({dx:+d},{dy:+d})px")
    if e['style']['rotate'] != o['style']['rotate']:
        ch.append(f"回転 {o['style']['rotate']}→{e['style']['rotate']}deg")
    for k in ['width', 'height']:
        if e['style'].get(k) != o['style'].get(k) and (e['style'].get(k) or o['style'].get(k)):
            ch.append(f"{k} {o['style'].get(k, 'auto')}→{e['style'].get(k, 'auto')}")
    for k in ['fontSize', 'fontWeight', 'fontFamily', 'color', 'backgroundColor']:
        if (e['style'].get(k) or '') != (o['style'].get(k) or ''):
            ch.append(f"{k} {o['style'].get(k, '-')}→{e['style'].get(k, '-')}")
    if e['text'] != o['text']:
        ch.append(f"文言 「{o['text'][:24]}」→「{e['text'][:24]}」")
    return ch


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) < 2:
        sys.exit("usage: python3 _proto-reconcile.py <original.html> <edited.html> [--json out.json]")
    orig, _ = load(args[0])
    edited, comments = load(args[1])
    pairs, removed = match(orig, edited)

    changes = []
    for o, e in pairs:
        if o is None:
            changes.append({'kind': 'added', 'block': e['prim'], 'text': e['text'][:40],
                            'at': [e['style']['x'], e['style']['y']]})
        else:
            d = diff_block(o, e)
            if d:
                changes.append({'kind': 'changed', 'block': e['prim'], 'text': e['text'][:40], 'changes': d})
    for o in removed:
        changes.append({'kind': 'removed', 'block': o['prim'], 'text': o['text'][:40]})

    report = {'changes': changes, 'comments': comments}

    print(f"# reconcile: {len(changes)} 変更 / {len(comments)} コメント\n")
    if not changes:
        print("(構造・様式の変更なし)")
    for c in changes:
        if c['kind'] == 'added':
            print(f"- 追加 [{c['block']}] 「{c['text']}」 @ ({c['at'][0]},{c['at'][1]})")
        elif c['kind'] == 'removed':
            print(f"- 削除 [{c['block']}] 「{c['text']}」")
        else:
            print(f"- 変更 [{c['block']}] 「{c['text']}」: " + " / ".join(c['changes']))
    if comments:
        print("\n## コメント(明示された意図)")
        for i, cm in enumerate(comments, 1):
            print(f"- {i}. 領域({cm['x']},{cm['y']} {cm['w']}x{cm['h']}): 「{cm['text']}」")

    if '--json' in sys.argv:
        outp = sys.argv[sys.argv.index('--json') + 1]
        json.dump(report, open(outp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f"\n[json → {outp}]")


if __name__ == '__main__':
    main()
