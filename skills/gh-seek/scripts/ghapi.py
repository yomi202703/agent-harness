#!/usr/bin/env python3
"""GitHub API access for gh-seek and gh-pulse. stdlib only.

Token comes from GITHUB_TOKEN or `gh auth token`, never from source.
Every caller gets rate-limit courtesy for free: one retry on 403/429
honoring Retry-After, and a hard error after that so no sweep silently
truncates."""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
_TOKEN = None


def token():
    global _TOKEN
    if _TOKEN is None:
        _TOKEN = os.environ.get("GITHUB_TOKEN") or subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True
        ).stdout.strip()
        if not _TOKEN:
            sys.exit("no GitHub token: set GITHUB_TOKEN or run `gh auth login`")
    return _TOKEN


def get(path, accept="application/vnd.github+json"):
    """Return (status, headers-dict, parsed-body). Raises on double failure."""
    url = path if path.startswith("http") else API + path
    for attempt in (1, 2):
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token()}",
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "gh-seek",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
                try:
                    parsed = json.loads(body)
                except ValueError:
                    parsed = body.decode("utf-8", "replace")
                return r.status, dict(r.headers), parsed
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                if attempt == 1:
                    wait = int(e.headers.get("Retry-After") or 60)
                    time.sleep(min(wait, 120))
                    continue
                raise RuntimeError(
                    f"rate limit not recovered after one retry: "
                    f"{e.code} on {url}")
            body = e.read().decode("utf-8", "replace")
            return e.code, dict(e.headers), body


def graphql(query, variables=None):
    data = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(API + "/graphql", data=data, headers={
        "Authorization": f"Bearer {token()}",
        "User-Agent": "gh-seek",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())
