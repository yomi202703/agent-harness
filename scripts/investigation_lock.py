"""Serialize bare review starts and scratch registration with row removal."""

from contextlib import contextmanager
import fcntl
import os


ENDING = "bare-ending"


@contextmanager
def locked(directory, *, missing_ok=False, expected=None):
    """Yield the locked directory's identity, or None if its absence is allowed."""
    # Lock the directory itself so a waiter cannot recreate a removed lock file.
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    except FileNotFoundError:
        if not missing_ok:
            raise
        yield None
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        opened = os.fstat(fd)
        try:
            current = directory.stat()
        except FileNotFoundError:
            if not missing_ok:
                raise
            yield None
            return
        if not os.path.samestat(opened, current) or (
                expected is not None and not os.path.samestat(opened, expected)):
            raise FileNotFoundError(f"investigation directory was replaced: {directory}")
        yield opened
    finally:
        os.close(fd)
