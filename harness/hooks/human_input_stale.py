#!/usr/bin/env python3
"""Surface new requests once per checkout, and stale requests on every prompt."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def queue_root(directory: Path, v3) -> Path | None:
    """Prefer the session's main queue, then the checkout holding this hook."""
    for candidate in (directory, SCRIPTS.parent):
        result = v3.git(candidate, "rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD", check=False)
        if result.returncode:
            continue
        root_name, branch = result.stdout.decode().strip().splitlines()
        root = Path(root_name)
        if not v3.v3_queue(root / v3.records.ROWS):
            continue
        # A worker must not consume the main session's notifications.
        if f"refs/heads/{branch}" != v3.main_ref(root):
            return None
        if (root / v3.records.INPUT_ITEMS).is_dir():
            return root
    return None


def new_inputs(root: Path, v3) -> tuple[list[dict], list[str]]:
    """Read/prune/replace shown IDs under a nonblocking, checkout-wide lock.

    Lock the common directory itself: unlike the state inode it survives atomic
    replacement, and it needs no extra persistent file. A competing prompt
    leaves notification to the holder rather than waiting on the session path.
    """
    def pending_inputs():
        return [item for item in v3.input_records(root)
                if item.get("status") == "pending"
                and item.get("recipient", "owner") in {"owner", "session"}]

    descriptor = None
    temporary = None
    warnings = []
    try:
        common = Path(v3.git(root, "rev-parse", "--git-common-dir").stdout.decode().strip())
        if not common.is_absolute():
            common = root / common
        state = common / "human-input-shown.json"
        descriptor = os.open(common, os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return [], []
        # Read after acquiring the lock, so concurrent sessions see the same
        # queue and the preceding notification's remembered IDs.
        pending = pending_inputs()
        shown = set()
        try:
            saved = json.loads(state.read_text(encoding="utf-8"))
            if not isinstance(saved, list) or not all(isinstance(identity, str) for identity in saved):
                raise ValueError("expected a JSON list of record ids")
            shown = set(saved)
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as error:
            warnings.append(f"Human Input Queue remembered state {state} is unreadable: {error}. "
                            "Pending requests are being reported again.")
        identities = {item["id"] for item in pending}
        fresh = [item for item in pending if item["id"] not in shown]
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=common,
                                         prefix=".human-input-shown-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(sorted(identities), stream)
            stream.write("\n")
        os.replace(temporary, state)
        return fresh, warnings
    except OSError as error:
        warnings.append(f"Human Input Queue remembered state could not be written: {error}. "
                        "Pending requests may be reported again.")
        return pending_inputs(), warnings
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as error:
                warnings.append(f"Human Input Queue temporary state could not be removed: {error}")
        if descriptor is not None:
            os.close(descriptor)


def main() -> int:
    event = "UserPromptSubmit"
    try:
        payload = json.load(sys.stdin)
        event = payload.get("hook_event_name", "UserPromptSubmit")
        if event not in {"SessionStart", "UserPromptSubmit"}:
            return 0
        # Imported here so a broken todo_v3 is reported, not a bare traceback.
        sys.path.insert(0, str(SCRIPTS))
        import todo_v3 as V3
        directory = Path(payload.get("cwd") or Path.cwd()).resolve()
        root = queue_root(directory, V3)
        if root is None:
            return 0
        stale = V3.stale_inputs(root)
        fresh, messages = new_inputs(root, V3)
        # Stale records already have a more specific, repeated report below.
        stale_ids = {item["id"] for item in stale}
        fresh = [item for item in fresh if item["id"] not in stale_ids]
        if fresh:
            messages.append(
                f"Human Input Queue: {len(fresh)} new pending input(s) in {root / V3.records.INPUT_ITEMS}.\n" +
                "\n".join(f"- {item['id']} ({item['type']}; recipient {item.get('recipient', 'owner')}; "
                          f"{', '.join(item.get('rows', []))}): {item.get('decision', '')}"
                          for item in fresh))
        if stale:
            messages.append(
                f"Human Input Queue: {len(stale)} stale pending input(s) in {root / V3.records.INPUT_ITEMS}. "
                "Close a stale LANDING request with `todo_v3.py withdraw-input`; any other type "
                "is closed only by the owner through resolve-input, so ask the owner about it.\n" +
                "\n".join(f"- {item['id']} ({item['type']}; {', '.join(item['rows'])}): {item['reason']}"
                          for item in stale))
        if not messages:
            return 0
        message = "\n\n".join(messages)
    except Exception as error:
        # A notification never blocks the session or silently claims a clean queue.
        message = f"Human Input Queue check could not run: {error}"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": message}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
