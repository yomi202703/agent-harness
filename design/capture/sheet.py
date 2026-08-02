#!/usr/bin/env python3
"""One image per sixteen states, with the names burned in.

This layer knows nothing about the web and nothing about comparison. It is
given tiles and it draws them. A dead state is drawn as a red tile carrying
its reason: a hole stays a hole, and is never softened into an absence by
being left off the sheet.
"""

import pathlib

from PIL import Image, ImageDraw, ImageFont

TILE_W = 480
TILE_H = 300
COLS = 4
PER_SHEET = 16
PAD = 8
LABEL_H = 20
BACKGROUND = (18, 18, 20)
TILE_BG = (32, 32, 36)
DEAD_BG = (140, 28, 28)
LABEL_FG = (235, 235, 228)
WARN_FG = (240, 190, 90)


def _font(size=13):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:            # Pillow older than 10.1 takes no size
        return ImageFont.load_default()


def _fit(img, box_w, box_h):
    scale = min(box_w / img.width, box_h / img.height)
    size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
    return img.resize(size, Image.Resampling.LANCZOS)


def _tile_label(tile):
    """Label text and whether it uses the warn colour.

    An entry can carry both a PNG and an error (capture writes the image
    before probes). The image is still drawn; the label must still mark the
    error, reusing the warn treatment rather than inventing a third state.
    """
    notes = []
    if tile.get("error"):
        notes.append(tile["error"])
    notes.extend(tile.get("warnings") or [])
    marked = bool(notes)
    label = ("! " if marked else "") + tile["name"]
    if notes:
        label += "  " + ", ".join(notes)
    return label, marked


def _draw_tile(canvas, draw, tile, origin, font):
    x0, y0 = origin
    dead = tile.get("png") is None
    draw.rectangle([x0, y0, x0 + TILE_W - 1, y0 + TILE_H - 1],
                   fill=DEAD_BG if dead else TILE_BG)
    if dead:
        reason = tile.get("error") or "no image"
        for i, line in enumerate(_wrap(reason, 52)[:6]):
            draw.text((x0 + 10, y0 + 10 + i * 16), line, fill=LABEL_FG, font=font)
    else:
        with Image.open(tile["png"]) as opened:
            shot = _fit(opened.convert("RGB"), TILE_W, TILE_H - LABEL_H)
        canvas.paste(shot, (x0 + (TILE_W - shot.width) // 2, y0))
    label, marked = _tile_label(tile)
    draw.rectangle([x0, y0 + TILE_H - LABEL_H, x0 + TILE_W - 1, y0 + TILE_H - 1],
                   fill=(0, 0, 0))
    draw.text((x0 + 6, y0 + TILE_H - LABEL_H + 3), label[:70],
              fill=WARN_FG if marked else LABEL_FG, font=font)


def _wrap(text, width):
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if len(candidate) > width and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def build(tiles, out_dir, prefix="contact-sheet"):
    """Write one sheet per PER_SHEET tiles. Returns the paths, in order."""
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not tiles:
        return []
    font = _font()
    written = []
    chunks = [tiles[i:i + PER_SHEET] for i in range(0, len(tiles), PER_SHEET)]
    for number, chunk in enumerate(chunks, start=1):
        rows = (len(chunk) + COLS - 1) // COLS
        width = COLS * (TILE_W + PAD) + PAD
        height = rows * (TILE_H + PAD) + PAD
        canvas = Image.new("RGB", (width, height), BACKGROUND)
        draw = ImageDraw.Draw(canvas)
        for index, tile in enumerate(chunk):
            col, row = index % COLS, index // COLS
            origin = (PAD + col * (TILE_W + PAD), PAD + row * (TILE_H + PAD))
            _draw_tile(canvas, draw, tile, origin, font)
        path = out_dir / f"{prefix}-{number}.png"
        canvas.save(path)
        written.append(path)
    return written
