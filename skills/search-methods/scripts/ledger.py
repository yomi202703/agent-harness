"""Append-only ledger for search-methods.

The driver is the only writer. Workers return schema-constrained JSON and never
touch these files. A record is superseded by appending a new revision with the
same id; nothing is ever rewritten and nothing is ever deleted.
"""

import fcntl
import json
import re
from datetime import datetime, timezone
from pathlib import Path

RECORD_FILES = {
    "sighting": "sighting.jsonl",
    "reject": "reject.jsonl",
    "mechanism": "mechanism.jsonl",
    "contradiction": "contradiction.jsonl",
    "window": "window.jsonl",
}

ID_PREFIX = {
    "sighting": "s",
    "reject": "r",
    "mechanism": "m",
    "contradiction": "k",
    "window": "w",
}

SIGHTING_REQUIRED = (
    "generation", "window", "surface", "source_url", "source_kind",
    "source_date", "primary", "span", "claim", "collector",
)


class Ledger:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.root / ".lock"

    def path(self, kind):
        return self.root / RECORD_FILES[kind]

    def read(self, kind):
        path = self.path(kind)
        if not path.exists():
            return []
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def latest(self, kind):
        """Fold revisions: the highest rev per id wins."""
        best = {}
        for rec in self.read(kind):
            current = best.get(rec["id"])
            if current is None or rec["rev"] > current["rev"]:
                best[rec["id"]] = rec
        return [best[key] for key in sorted(best)]

    def next_id(self, kind):
        highest = 0
        pattern = re.compile(rf"{ID_PREFIX[kind]}-(\d+)$")
        for rec in self.read(kind):
            match = pattern.match(rec["id"])
            if match:
                highest = max(highest, int(match.group(1)))
        return f"{ID_PREFIX[kind]}-{highest + 1:06d}"

    def append(self, kind, fields, record_id=None):
        if kind not in RECORD_FILES:
            raise ValueError(f"unknown record kind: {kind}")
        with open(self.lock_path, "a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if record_id is None:
                record_id = self.next_id(kind)
                rev = 1
            else:
                seen = [r["rev"] for r in self.read(kind) if r["id"] == record_id]
                rev = max(seen) + 1 if seen else 1
            rec = dict(fields)
            rec.update({
                "type": kind,
                "id": record_id,
                "rev": rev,
                "ts": datetime.now(timezone.utc).isoformat(),
            })
            line = json.dumps(rec, ensure_ascii=False, sort_keys=True)
            with open(self.path(kind), "a", encoding="utf-8") as out:
                out.write(line + "\n")
        return rec

    def record_sighting(self, fields):
        """Return (sighting, None) on success, (None, reject) on a missing field.

        A row that cannot become a sighting is written to the reject ledger with
        its reason. There is no path by which a row simply disappears.
        """
        for name in SIGHTING_REQUIRED:
            if fields.get(name) in (None, "", []):
                reject = self.append("reject", {
                    "reason": f"missing_field:{name}",
                    "window": fields.get("window"),
                    "surface": fields.get("surface"),
                    "payload": fields,
                })
                return None, reject
        record = dict(fields)
        record.setdefault("span_check", "unchecked")
        return self.append("sighting", record), None
