"""Serialize bare review starts and scratch registration with row removal."""

from contextlib import contextmanager
import fcntl
import os


ENDING = "bare-ending"


@contextmanager
def locked(directory):
    # Lock the directory itself so a waiter cannot recreate a removed lock file.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if not os.path.samestat(os.fstat(fd), directory.stat()):
            raise FileNotFoundError(f"investigation directory was replaced: {directory}")
        yield
    finally:
        os.close(fd)
