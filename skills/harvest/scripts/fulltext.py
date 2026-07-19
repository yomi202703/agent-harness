#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""harvest full-text fetch ── hand the deep-read the BODY, not a summary. stdlib + optional pdftotext.

For web-system / paper donors: fetch the primary artifact directly.
WebFetch's 10MB cap is a tool limit, not the body. The full text is fetchable:
  - arxiv: 全文 HTML(arxiv.org/html/<id>)を取ってタグを剥ぐ。落ちたら PDF→pdftotext。
  - その他 PDF: 落として pdftotext(あれば)。
  - その他 HTML: 取ってタグを剥ぐ。

使い方:
  python3 fulltext.py <url> [outfile]   # 全文を stdout(or outfile)へ
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import urllib.request

UA = {"User-Agent": "harvest-fulltext/1.0 (personal)"}
TIMEOUT = 30
ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf|html)/([0-9]{4}\.[0-9]{4,5})(v\d+)?", re.I)


def _get(url, binary=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", "replace")


def strip_html(html):
    html = re.sub(r"(?is)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def pdf_to_text(pdf_bytes):
    if not _has("pdftotext"):
        return None
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(pdf_bytes)
        path = f.name
    try:
        out = subprocess.run(["pdftotext", path, "-"], capture_output=True, timeout=60)
        return out.stdout.decode("utf-8", "replace")
    except Exception:
        return None
    finally:
        os.unlink(path)


def _has(cmd):
    return subprocess.call(["which", cmd], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL) == 0


def fulltext(url):
    m = ARXIV_RE.search(url)
    if m:
        aid = m.group(1) + (m.group(2) or "")
        # 全文 HTML を優先(WebFetch 上限も size 問題も無い)
        try:
            html = _get(f"https://arxiv.org/html/{aid}")
            txt = strip_html(html)
            if len(txt) > 2000:
                return txt
        except Exception:
            pass
        # 落ちたら PDF→text
        try:
            txt = pdf_to_text(_get(f"https://arxiv.org/pdf/{aid}", binary=True))
            if txt:
                return txt
        except Exception:
            pass
        return "(arxiv 全文取得に失敗。abstract ページで代替してください)"
    # 一般 URL
    try:
        raw = _get(url, binary=True)
    except Exception as e:
        return f"(取得失敗: {e})"
    if raw[:4] == b"%PDF":
        txt = pdf_to_text(raw)
        return txt or "(PDF。pdftotext が無いので text 化不可 ── brew install poppler)"
    return strip_html(raw.decode("utf-8", "replace"))


def main():
    if len(sys.argv) < 2:
        print("usage: fulltext.py <url> [outfile]", file=sys.stderr)
        sys.exit(2)
    txt = fulltext(sys.argv[1])
    if len(sys.argv) > 2:
        open(sys.argv[2], "w").write(txt)
        print(f"{len(txt)} 文字 → {sys.argv[2]}")
    else:
        sys.stdout.write(txt)


if __name__ == "__main__":
    main()
