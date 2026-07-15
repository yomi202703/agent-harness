#!/usr/bin/env python3
"""Ivy.app のアイコンを生成する。
ivy の暗い端末テーマ(#0b0e14 基調 + amber アクセント)に寄せた squircle タイルに
端末プロンプト ❯ を焼く ── ivy の本質(1画面の端末+AI)をそのまま図に。
出力: app/Ivy.iconset/*.png(iconutil が icns へ束ねる)。
外部ネット不要・PIL のみ。フォントは system の Menlo を使い、無ければ default に落とす。"""
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ISET = os.path.join(HERE, "Ivy.iconset")
os.makedirs(ISET, exist_ok=True)

M = 1024  # master 解像度


def load_font(size):
    for p in ("/System/Library/Fonts/Menlo.ttc",
              "/System/Library/Fonts/SFNSMono.ttf",
              "/System/Library/Fonts/Monaco.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def vgrad(w, h, top, bot):
    base = Image.new("RGB", (w, h), top)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        base.paste((r, g, b), (0, y, w, y + 1))
    return base


def master():
    img = Image.new("RGBA", (M, M), (0, 0, 0, 0))
    # squircle タイル(macOS 風の丸角・padding つき)
    inset = int(M * 0.085)
    box = (inset, inset, M - inset, M - inset)
    radius = int((M - 2 * inset) * 0.235)

    # 背景グラデ(端末テーマ #12161f→#0b0e14)を丸角マスクで抜く
    grad = vgrad(M, M, (18, 22, 31), (11, 14, 20)).convert("RGBA")
    mask = Image.new("L", (M, M), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    # 内側の淡いリング(奥行き)
    d.rounded_rectangle(box, radius=radius, outline=(60, 68, 84, 90), width=max(2, M // 340))

    # 端末プロンプト ❯(amber)+ カーソルブロック
    amber = (244, 201, 93, 255)
    f = load_font(int(M * 0.40))
    chev = "❯"  # ❯
    bb = d.textbbox((0, 0), chev, font=f)
    ch = bb[3] - bb[1]
    cx = int(M * 0.34) - bb[0]
    cy = int(M * 0.50) - ch // 2 - bb[1]
    d.text((cx, cy), chev, font=f, fill=amber)

    # カーソルブロック(prompt の右・点滅の"入力待ち"を静止で)
    bw, bh = int(M * 0.115), int(M * 0.135)
    bx = int(M * 0.55)
    by = int(M * 0.50) - bh // 2
    d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=int(bw * 0.18),
                        fill=(200, 204, 212, 235))
    return img


def main():
    m = master()
    specs = [(16, ""), (16, "@2x"), (32, ""), (32, "@2x"),
             (128, ""), (128, "@2x"), (256, ""), (256, "@2x"),
             (512, ""), (512, "@2x")]
    for base, suf in specs:
        px = base * (2 if suf == "@2x" else 1)
        im = m.resize((px, px), Image.LANCZOS)
        im.save(os.path.join(ISET, f"icon_{base}x{base}{suf}.png"))
    print("iconset written:", ISET)


if __name__ == "__main__":
    main()
