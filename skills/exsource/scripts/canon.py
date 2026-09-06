#!/usr/bin/env python3
"""Canonical document key from a URL."""
from __future__ import annotations

import re
import sys
from urllib.parse import parse_qsl, unquote, urlparse

ARXIV_NEW = re.compile(r"^(\d{4}\.\d{4,5})(?:v\d+)?$", re.I)
ARXIV_OLD = re.compile(r"^([a-z-]+/\d{7})(?:v\d+)?$", re.I)
YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
BV_ID = re.compile(r"^BV[0-9A-Za-z]+$")
STATUS_ID = re.compile(r"^\d+$")


def _strip_www(host: str) -> str:
    host = (host or "").lower()
    if host.startswith("www."):
        return host[4:]
    return host


def _drop_tracking(query: str) -> list[tuple[str, str]]:
    kept: list[tuple[str, str]] = []
    for key, value in parse_qsl(query, keep_blank_values=True):
        low = key.lower()
        if low.startswith("utm_") or low == "fbclid":
            continue
        kept.append((key, value))
    return kept


def _trim_slash(path: str) -> str:
    if path == "/":
        return ""
    return path.rstrip("/")


def _arxiv_id(text: str) -> str | None:
    text = unquote(text).strip().removesuffix(".pdf").removesuffix(".html")
    text = text.lstrip("/")
    m = ARXIV_NEW.match(text) or ARXIV_OLD.match(text)
    if m:
        return m.group(1)
    if text.lower().endswith(".pdf"):
        return _arxiv_id(text[: -4])
    return None


def _youtube_id(host: str, path: str, query: list[tuple[str, str]]) -> str | None:
    parts = [p for p in path.split("/") if p]
    if host in ("youtu.be", "www.youtu.be"):
        if parts and YT_ID.match(parts[0]):
            return parts[0]
    if host in ("youtube.com", "m.youtube.com", "music.youtube.com"):
        for key, value in query:
            if key == "v" and YT_ID.match(value):
                return value
        if len(parts) >= 2 and parts[0] in ("embed", "shorts", "live", "v"):
            if YT_ID.match(parts[1]):
                return parts[1]
        if parts and parts[0] == "watch":
            for key, value in query:
                if key == "v" and YT_ID.match(value):
                    return value
    return None


def _bili_id(host: str, path: str) -> str | None:
    parts = [p for p in path.split("/") if p]
    if host in ("bilibili.com", "www.bilibili.com", "m.bilibili.com"):
        if len(parts) >= 2 and parts[0] == "video" and BV_ID.match(parts[1].split("?")[0]):
            return parts[1].split("?")[0]
    if host in ("b23.tv",):
        if parts and BV_ID.match(parts[0]):
            return parts[0]
    return None


def _x_id(host: str, path: str) -> str | None:
    if host not in ("x.com", "twitter.com", "mobile.twitter.com", "www.twitter.com"):
        return None
    parts = [p for p in path.split("/") if p]
    if "status" in parts:
        i = parts.index("status")
        if i + 1 < len(parts) and STATUS_ID.match(parts[i + 1]):
            return parts[i + 1]
    if "statuses" in parts:
        i = parts.index("statuses")
        if i + 1 < len(parts) and STATUS_ID.match(parts[i + 1]):
            return parts[i + 1]
    return None


def _github_key(host: str, path: str) -> str | None:
    parts = [p for p in path.split("/") if p]
    if host == "raw.githubusercontent.com":
        if len(parts) >= 3:
            owner, repo, _ref = parts[0], parts[1], parts[2]
            rest = parts[3:]
            tail = "/".join(rest)
            return f"gh:{owner}/{repo}" + (f"/{tail}" if tail else "")
        if len(parts) == 2:
            return f"gh:{parts[0]}/{parts[1]}"
        return None
    if host != "github.com":
        return None
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1]
    rest = parts[2:]
    if rest and rest[0] in ("blob", "tree", "raw") and len(rest) >= 2:
        rest = rest[2:]
    tail = "/".join(rest)
    return f"gh:{owner}/{repo}" + (f"/{tail}" if tail else "")


def _hf_key(host: str, path: str) -> str | None:
    if host not in ("huggingface.co", "hf.co"):
        return None
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 2:
        if parts[0] in ("datasets", "spaces", "models"):
            if len(parts) >= 3:
                return f"hf:{parts[1]}/{parts[2]}"
            return None
        return f"hf:{parts[0]}/{parts[1]}"
    return None


def _arxiv_key(host: str, path: str) -> str | None:
    if host not in ("arxiv.org", "export.arxiv.org", "www.arxiv.org"):
        return None
    parts = [p for p in path.split("/") if p]
    if not parts:
        return None
    if parts[0] in ("abs", "pdf", "html", "src"):
        rest = "/".join(parts[1:])
        aid = _arxiv_id(rest)
        if aid:
            return f"arxiv:{aid}"
        if len(parts) >= 3 and parts[0] == "abs":
            aid = _arxiv_id("/".join(parts[1:]))
            if aid:
                return f"arxiv:{aid}"
    aid = _arxiv_id("/".join(parts))
    if aid:
        return f"arxiv:{aid}"
    return None


def key(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    if raw.startswith("shelf:"):
        return raw
    parsed = urlparse(raw)
    if not parsed.scheme and not parsed.netloc:
        parsed = urlparse("https://" + raw)
    host = _strip_www(parsed.netloc.split("@")[-1].split(":")[0])
    path = _trim_slash(parsed.path or "")
    query = _drop_tracking(parsed.query or "")
    arxiv = _arxiv_key(host, path)
    if arxiv:
        return arxiv
    github = _github_key(host, path)
    if github:
        return github
    yt = _youtube_id(host, path, query)
    if yt:
        return f"yt:{yt}"
    bili = _bili_id(host, path)
    if bili:
        return f"bili:{bili}"
    xid = _x_id(host, path)
    if xid:
        return f"x:{xid}"
    hf = _hf_key(host, path)
    if hf:
        return hf
    q = ""
    if query:
        q = "?" + "&".join(
            f"{k}={v}" if v != "" else k for k, v in query
        )
    return f"{host}{path}{q}"


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] != "key" or len(args) != 2:
        print("usage: canon.py key <url>", file=sys.stderr)
        return 2
    print(key(args[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
