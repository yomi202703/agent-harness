"""Stands in for the `claude` a hook runs under: its arguments are the ones a
test gives, and with STAND_IN_TERMINAL it takes a controlling terminal of its
own before it runs STAND_IN_RUN. It is started in a new session."""
import fcntl
import os
import subprocess
import sys
import termios


def main():
    if os.environ.get('STAND_IN_TERMINAL') == '1':
        _, follower = os.openpty()
        terminal = os.open(os.ttyname(follower), os.O_RDWR)
        fcntl.ioctl(terminal, termios.TIOCSCTTY, 0)
    return subprocess.run([sys.executable, os.environ['STAND_IN_RUN']]).returncode


if __name__ == '__main__':
    raise SystemExit(main())
