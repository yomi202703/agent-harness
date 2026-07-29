"""Resolve search-methods' measured grok launcher instead of copying it.

`run_worker` is a tested launcher with a measured JSON envelope parser and a
resume path that continues a session rather than silently retrying the work.
Copying those 400 lines here would create a second copy that drifts from the
one that gets fixed. Arena imports it and fails loudly when it is absent, so a
missing dependency is a named error rather than a mysterious NameError.
"""
import os
import sys

_SEARCH_METHODS = os.path.expanduser(
    "~/harness/agent-harness/skills/search-methods/scripts")


def _load():
    path = os.path.join(_SEARCH_METHODS, "worker.py")
    if not os.path.exists(path):
        raise RuntimeError(
            "arena needs search-methods' grok launcher and it is missing: "
            f"{path}. Arena does not carry its own copy on purpose (one "
            "launcher, one place it gets fixed). Restore search-methods or "
            "point _worker.py at the launcher's new home.")
    if _SEARCH_METHODS not in sys.path:
        sys.path.insert(0, _SEARCH_METHODS)
    import worker  # noqa: E402
    return worker


_worker = _load()
run_worker = _worker.run_worker
MODEL = _worker.MODEL
EFFORT = _worker.EFFORT
