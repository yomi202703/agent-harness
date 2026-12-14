import socket
import subprocess
import sys

import pytest

from test_main_skill import MAIN, THIRD, machine, make_repo, todo


def with_socket(cwd, *args):
    ours, theirs = socket.socketpair()
    with ours, theirs:
        ours.sendall(b'A text that is never read.\n')
        done = subprocess.run([sys.executable, str(MAIN), *args], cwd=cwd, stdin=theirs.fileno(),
                              capture_output=True, text=True, timeout=60)
        ours.setblocking(False)
        return done, theirs.recv(4096)


def with_text(kind, tmp_path, cwd, text, *args):
    command = [sys.executable, str(MAIN), *args]
    if kind == 'pipe':
        return subprocess.run(command, cwd=cwd, input=text, capture_output=True, text=True, timeout=120)
    given = tmp_path / 'given'
    given.write_text(text)
    with given.open() as stream:
        return subprocess.run(command, cwd=cwd, stdin=stream, capture_output=True, text=True, timeout=120)


def ideas(repo):
    return todo(repo, 'ideas').stdout


def test_a_socket_is_no_text_and_holds_no_understanding(tmp_path):
    repo = make_repo(tmp_path / 'repo')
    before = ideas(repo)
    idea, unread = with_socket(repo, 'idea')
    assert idea.returncode == 0 and "the idea row's summary" in idea.stdout, idea.stderr
    assert unread == b'A text that is never read.\n'
    assert ideas(repo) == before
    started, unread = with_socket(repo, 'inv', 'topic')
    assert started.returncode == 0 and 'your understanding of the topic' in started.stdout, started.stderr
    assert unread == b'A text that is never read.\n'


@pytest.mark.parametrize('kind', ['pipe', 'file'])
def test_text_on_a_pipe_or_in_a_file_is_read_and_on_a_socket_is_not(tmp_path, kind):
    repo = make_repo(tmp_path / 'repo')
    refused, _ = with_socket(repo, 'idea')
    assert "the idea row's summary" in refused.stdout, refused.stderr
    recorded = with_text(kind, tmp_path, repo, 'A matter given on standard input.', 'idea')
    assert recorded.returncode == 0, recorded.stderr
    assert 'A matter given on standard input.' in ideas(repo)
    started = with_text(kind, tmp_path, repo, f'idea-row: {THIRD}\n\nAn understanding.\n', 'inv', 'topic')
    assert 'investigation refused' in started.stderr, started.stderr
