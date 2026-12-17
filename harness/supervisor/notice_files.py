import hashlib
import os
from pathlib import Path

SUFFIX = '.notice'
TAKEN = '.taken'
WIDTH = 12


def directory_of(state_directory, key):
    return Path(state_directory) / 'waiters' / (hashlib.sha256(key.encode()).hexdigest() + '.notices')


def number_of(path):
    try:
        return int(Path(path).name.split('.')[0])
    except ValueError:
        return None


def waiting(directory):
    try:
        names = os.listdir(directory)
    except FileNotFoundError:
        return []
    found = [(number_of(name), name) for name in names if name.endswith(SUFFIX)]
    return [Path(directory) / name for number, name in sorted(found) if number is not None]


def write(directory, text):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)
    stage = directory / f'.{os.getpid()}.{os.urandom(6).hex()}.stage'
    descriptor = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(text)
        found = waiting(directory)
        number = (number_of(found[-1]) or 0) + 1 if found else 1
        while True:
            try:
                os.link(stage, directory / f'{number:0{WIDTH}d}{SUFFIX}')
                return number
            except FileExistsError:
                number += 1
    finally:
        os.unlink(stage)


def take(directory):
    for path in waiting(directory):
        taken = path.with_suffix(TAKEN)
        try:
            os.rename(path, taken)
        except FileNotFoundError:
            continue
        try:
            return taken.read_text()
        finally:
            taken.unlink(missing_ok=True)
    return None
