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

# Text fields must be a string with non-whitespace content.
SIGHTING_TEXT_FIELDS = (
    "window", "surface",
    "source_url", "source_kind", "source_date", "span", "claim",
)

LEGAL_SPAN_CHECKS = frozenset({
    "unchecked", "verified", "mismatch", "unfetchable",
})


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
        for line_no, line in enumerate(
            path.read_text(encoding="utf-8", errors="surrogatepass").splitlines(),
            start=1,
        ):
            line = line.strip()
            if line:
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"malformed JSON in {path} at line {line_no}"
                    ) from exc
                # Contract: a ledger record is a JSON object, never an array,
                # number, string, or null. Enforce here so every consumer sees
                # one ValueError shape instead of its own crash later.
                if not isinstance(obj, dict):
                    raise ValueError(
                        f"malformed JSON in {path} at line {line_no}"
                    )
                out.append(obj)
        return out

    def latest(self, kind):
        """Fold revisions: highest rev per id wins; last line wins on equal rev."""
        best = {}
        for rec in self.read(kind):
            rev = rec.get("rev")
            # bool is a subclass of int; reject it the same as any non-int.
            if not isinstance(rev, int) or isinstance(rev, bool):
                raise ValueError(
                    f"{kind} record {rec.get('id')!r} has non-int rev: {rev!r}"
                )
            current = best.get(rec["id"])
            if current is None or rev >= current["rev"]:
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

    def append(self, kind, fields, record_id=None, require_existing=False):
        if kind not in RECORD_FILES:
            raise ValueError(f"unknown record kind: {kind}")
        with open(self.lock_path, "a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if record_id is None:
                record_id = self.next_id(kind)
                rev = 1
            else:
                seen = [r["rev"] for r in self.read(kind) if r["id"] == record_id]
                if not seen:
                    if require_existing:
                        raise ValueError(
                            f"record id not found: {record_id}"
                        )
                    rev = 1
                else:
                    rev = max(seen) + 1
            rec = dict(fields)
            rec.update({
                "type": kind,
                "id": record_id,
                "rev": rev,
                "ts": datetime.now(timezone.utc).isoformat(),
            })
            line = json.dumps(rec, ensure_ascii=False, sort_keys=True)
            with open(
                self.path(kind), "a", encoding="utf-8", errors="surrogatepass"
            ) as out:
                out.write(line + "\n")
        return rec

    def _reject(self, reason, fields):
        return self.append("reject", {
            "reason": reason,
            "window": fields.get("window"),
            "surface": fields.get("surface"),
            "payload": fields,
        })

    def _safe_payload(self, fields):
        """JSON-serialisable payload, or repr(fields) truncated to 2000 chars."""
        try:
            json.dumps(fields, ensure_ascii=False, sort_keys=True)
            return fields
        except Exception:
            try:
                return repr(fields)[:2000]
            except Exception:
                return "<unrepresentable>"

    def _unhandled_reject(self, exc, fields):
        """Write a reject for an unexpected failure at the worker-data boundary.

        Reason keeps the exception type and message visible so this path never
        quietly relabels a failure as success.
        """
        reason = f"unhandled:{type(exc).__name__}:{exc}"
        payload = self._safe_payload(fields)
        window = None
        surface = None
        if isinstance(fields, dict):
            try:
                window = fields.get("window")
                surface = fields.get("surface")
                json.dumps({"window": window, "surface": surface})
            except Exception:
                window = None
                surface = None
        return self.append("reject", {
            "reason": reason,
            "window": window,
            "surface": surface,
            "payload": payload,
        })

    def record_sighting(self, fields):
        """Return (sighting, None) on success, (None, reject) on a bad field.

        A row that cannot become a sighting is written to the reject ledger with
        its reason. There is no path by which a row simply disappears.

        This is the only entry that accepts worker-authored data. Any unexpected
        exception while building or writing becomes a reject with reason
        unhandled:<ExceptionType>:<message>; this method does not raise for any
        input. append, latest, and read still fail loudly.
        """
        try:
            return self._record_sighting_body(fields)
        except Exception as exc:
            return None, self._unhandled_reject(exc, fields)

    def _record_sighting_body(self, fields):
        for name in SIGHTING_REQUIRED:
            value = fields.get(name)
            if value is None or value == "":
                return None, self._reject(f"missing_field:{name}", fields)

            if name in SIGHTING_TEXT_FIELDS:
                if not isinstance(value, str) or not value.strip():
                    return None, self._reject(f"bad_field:{name}", fields)
            elif name == "collector":
                if not isinstance(value, dict) or not value:
                    return None, self._reject(f"bad_field:{name}", fields)
            elif name == "primary":
                if not isinstance(value, bool):
                    return None, self._reject(f"bad_field:{name}", fields)
            elif name == "generation":
                if not isinstance(value, int) or isinstance(value, bool):
                    return None, self._reject(f"bad_field:{name}", fields)

        # Missing key defaults to unchecked. An explicit None or any non-string
        # (or string outside the allowlist) is a reject, never a crash.
        if "span_check" not in fields:
            span_check = "unchecked"
        else:
            span_check = fields["span_check"]
            if (
                not isinstance(span_check, str)
                or span_check not in LEGAL_SPAN_CHECKS
            ):
                return None, self._reject(
                    f"bad_span_check:{span_check!r}", fields
                )

        record = dict(fields)
        record["span_check"] = span_check
        return self.append("sighting", record), None
