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
