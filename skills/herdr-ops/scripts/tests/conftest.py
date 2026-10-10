"""Route script and fake-herdr calls in process unless a test needs processes (tests/inproc.py)."""
import subprocess

import pytest

from tests import inproc


@pytest.fixture(autouse=True)
def _in_process(request):
    marked = getattr(request.function, "process_level", False) or getattr(request.cls, "process_level", False)
    if marked or not inproc.enabled():
        yield
        return
    subprocess.run = inproc.route
    inproc._Clock.on = bool(getattr(request.function, "virtual_time", False)
                            or getattr(request.cls, "virtual_time", False))
    try:
        yield
    finally:
        inproc._Clock.on = False
        subprocess.run = inproc.REAL_RUN
