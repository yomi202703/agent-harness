"""Arena's pin over the measured grok launcher in `worker.py`.

`run_worker` is a tested launcher with a measured JSON envelope parser
(`reference/grok-json.md`) and a resume path that continues a session rather
than silently retrying the work. It was written for `search-methods` and was
imported from there until that skill was retired on 2026-07-31
(d-ah-20260731-001). Arena was its only other caller, so the launcher moved
here rather than being copied: there is still exactly one of it.
"""
import worker as _worker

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
    loud because it means the launcher and this skill no longer agree about what
    a worker is, and silence there is how a stated invariant rots.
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
