import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness.supervisor import command_watch as W


def test_the_codex_forms_check_passes_only_on_a_form_whose_plain_command_the_watch_reads():
    import os
    import signal
    import subprocess
    import time
    import uuid
    import pytest
    if sys.platform != 'darwin':
        pytest.skip('the command watch reads processes on macOS only')
    system = W.System()
    runner = 'import subprocess, sys; subprocess.run(["/bin/zsh", "-lc", sys.argv[1]])'

    def run_as_codex(command, marker, look):
        codex = subprocess.Popen([sys.executable, '-c', runner, command])
        try:
            end = time.monotonic() + 10
            while time.monotonic() < end:
                if any(marker in ' '.join(system.arguments(each))
                       for each in W.below(W.children_of(system.table()), [codex.pid])):
                    return look(codex.pid)
                time.sleep(.1)
            raise AssertionError(f'the command marked {marker} did not start')
        finally:
            for child in W.below(W.children_of(system.table()), [codex.pid]):
                try:
                    os.kill(child, signal.SIGKILL)
                except OSError:
                    pass
            codex.kill()
            codex.wait()

    marker = 'harness-forms-' + uuid.uuid4().hex
    passed, _ = run_as_codex(W.forms_command(marker), marker,
                             lambda pid: W.look_for_codex_forms(system, pid, marker))
    plain = 'harness-plain-' + uuid.uuid4().hex
    seen = run_as_codex(f"perl -e 'sleep 8' {plain}", plain, lambda pid: any(
        plain in reading['line'] for reading in W.read(system, {'codex:T': (pid, system.start(pid), 'codex')})))
    assert not passed or seen, ('the forms check passed on a Codex that runs its command in `zsh -lc`, '
                                'while a plain command that Codex runs the same way is not read by the watch')


def test_the_codex_forms_check_does_not_pass_on_the_shell_before_it_execs_the_command(tmp_path):
    import os
    import signal
    import subprocess
    import time
    import uuid
    import pytest
    if sys.platform != 'darwin':
        pytest.skip('the command watch reads processes on macOS only')
    system = W.System()
    runner = 'import subprocess, sys; subprocess.run(["/bin/zsh", "-lc", sys.argv[1]])'
    (tmp_path / '.zprofile').write_text('sleep 0.3\n')
    for _ in range(3):
        marker = 'harness-forms-' + uuid.uuid4().hex
        codex = subprocess.Popen([sys.executable, '-c', runner, W.forms_command(marker)],
                                 env=dict(os.environ, ZDOTDIR=str(tmp_path)))
        try:
            end = time.monotonic() + 3
            while time.monotonic() < end:
                passed, wrong = W.look_for_codex_forms(system, codex.pid, marker)
                assert not passed, ('the forms check passed on the `zsh -lc` that Codex 0.177.4 runs a command in, '
                                    'seen before it replaced itself with the command')
                if wrong:
                    break
                time.sleep(.005)
        finally:
            for child in W.below(W.children_of(system.table()), [codex.pid]):
                try:
                    os.kill(child, signal.SIGKILL)
                except OSError:
                    pass
            codex.kill()
            codex.wait()


def test_the_codex_forms_check_takes_no_forked_copy_of_the_shell_for_the_command():
    class Table:
        def __init__(self, processes):
            self.processes = processes

        def table(self):
            return {pid: (parent, 0, False, argv[0]) for pid, (parent, argv) in self.processes.items()}

        def arguments(self, pid):
            return self.processes[pid][1]

    marker = 'harness-forms-copy'
    shell = ['/bin/zsh', '-lc', W.forms_command(marker)]
    system = Table({10: (1, ['codex']), 11: (10, shell), 12: (11, list(shell))})
    assert W.look_for_codex_forms(system, 10, marker) == (False, None), (
        'the forms check took the copy a login shell forks to run a line of its profile, before that copy execs, '
        'for the command the shell runs')
