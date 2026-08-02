#!/usr/bin/env python3
"""The run record: the only basis for --replay and the only input to the
consumers downstream of a run.

The sha256 fields are provenance, not a verdict. Comparison is compare.py's
thresholded diff; nothing here decides pass or fail.
"""

import datetime
import hashlib
import json
import pathlib

SCHEMA = 1


class ManifestError(ValueError):
    """The record is missing, unreadable, or from a schema this build predates."""


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stamp(when=None):
    if when is None:
        when = datetime.datetime.now(datetime.timezone.utc)
    elif when.tzinfo is not None:
        when = when.astimezone(datetime.timezone.utc)
    # Naive when is treated as already UTC; only aware values are converted.
    return when.strftime("%Y%m%dT%H%M%SZ")


def new_run_id(when=None, salt=None):
    """A sortable timestamp plus four hex characters, so two runs in one second
    do not collide."""
    stamp = _stamp(when)
    material = f"{stamp}:{salt if salt is not None else id(object())}"
    return f"{stamp}-{hashlib.sha256(material.encode('utf-8')).hexdigest()[:4]}"


def write(run_dir, data):
    run_dir = pathlib.Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    record = dict(data)
    # Stamp after the merge so schema and created are always this module's.
    record["schema"] = SCHEMA
    record["created"] = (datetime.datetime.now(datetime.timezone.utc)
                         .strftime("%Y-%m-%dT%H:%M:%SZ"))
    path = run_dir / "manifest.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str),
                    encoding="utf-8")
    return path


def read(path):
    path = pathlib.Path(path)
    if not path.is_file():
        raise ManifestError(f"no manifest at {path}")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"{path}: not valid JSON: {exc}") from exc
    schema = record.get("schema")
    if schema != SCHEMA:
        raise ManifestError(f"{path}: schema {schema!r}, this build reads {SCHEMA}")
    return record
