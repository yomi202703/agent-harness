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
_run_worker = _worker.run_worker

# Arena's own pin, written here as a literal because SKILL.md names these values
# and a name that lives in another module can change without this skill's
# statement of it becoming false. The launcher's own defaults are read only to
# be compared: a drift is surfaced once per process rather than changing what
# arena runs.
MODEL = "grok-4.5"
EFFORT = "high"


def launcher_drift():
    """Return a message when the launcher's defaults have moved off arena's pin.

    Not an error. Arena keeps running its own pin; the drift is worth saying out
    loud because it means the two skills no longer agree about what a worker is,
    and silence there is how a stated invariant rots.
    """
    theirs = (getattr(_worker, "MODEL", None), getattr(_worker, "EFFORT", None))
    if theirs == (MODEL, EFFORT):
        return None
    return (f"launcher default is {theirs[0]}/{theirs[1]}, arena pins "
            f"{MODEL}/{EFFORT}; arena's pin wins and SKILL.md states it")


def run_worker(prompt, schema, label, **kw):
    kw.setdefault("model", MODEL)
    kw.setdefault("effort", EFFORT)
    return _run_worker(prompt, schema, label, **kw)
