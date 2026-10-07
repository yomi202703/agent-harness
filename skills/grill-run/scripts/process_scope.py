"""Keep adapter-created sessions inside the controller's deadline cleanup.

The outer controller owns one process group. Each adapter child gets its own
tracked session, including legacy clients and seats sandbox replays. Close
those groups on child completion and before watchdog termination, including
when a client kills only its direct child. Never signal unrelated processes.
"""
from contextlib import contextmanager
import os
import signal
import subprocess


@contextmanager
def adapter_scope(on_terminate=lambda: None):
    if os.environ.get("GRILL_OWNED_GROUP") != "1":
        yield
        return
    original = subprocess.Popen
    groups = set()

    def close_group(pid):
        if pid not in groups:
            return
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        groups.discard(pid)

    class OwnedPopen(original):
        def __init__(self, *args, **kwargs):
            # Give each direct child an owned group, including legacy clients
            # using subprocess.run, so their grandchildren can be closed too.
            kwargs["start_new_session"] = True
            super().__init__(*args, **kwargs)
            groups.add(self.pid)

        def _internal_poll(self, *args, **kwargs):
            code = super()._internal_poll(*args, **kwargs)
            if code is not None:
                close_group(self.pid)
            return code

        def communicate(self, *args, **kwargs):
            result = super().communicate(*args, **kwargs)
            close_group(self.pid)
            return result

        def __exit__(self, exc_type, value, traceback):
            try:
                return super().__exit__(exc_type, value, traceback)
            finally:
                close_group(self.pid)

    def terminate(signum, frame):
        for pid in tuple(groups):
            close_group(pid)
        # Cleanup commands inherit the outer group, so the watchdog's final
        # SIGKILL also bounds a cleanup helper that itself stalls.
        subprocess.Popen = original
        try:
            on_terminate()
        finally:
            os.killpg(os.getpgrp(), signal.SIGKILL)

    previous = signal.signal(signal.SIGTERM, terminate)
    subprocess.Popen = OwnedPopen
    try:
        yield
    finally:
        for pid in tuple(groups):
            close_group(pid)
        subprocess.Popen = original
        signal.signal(signal.SIGTERM, previous)
