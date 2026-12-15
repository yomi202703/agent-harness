#!/usr/bin/env python3
import fcntl
import json
import re
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import store
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser

START = 'python3 ~/harness/agent-harness/harness/supervisor/supervisor.py start'
STARTED = 'lock_watch_started.json'
START_SECONDS = 180


def origins(directory):
    connection = store.Store(directory, readonly=True)
    try:
        requests = connection.all('requests')
        steps = connection.all('steps')
        state = json.loads(connection.read_state() or '{}')
    finally:
        connection.close()
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / 'scripts'))
    import records
    from harness.supervisor.supervisor import row_origin
    found, seen = [], set()
    for _, request in requests:
        if not request.get('taken'):
            continue
        item = None
        if request.get('row') is None and request.get('kind') == 'answer':
            item = next((i for i in records.input_items(Path(request['repository']))
                         if i.get('id') == request.get('id')), None)
            request = dict(request, row=((item or {}).get('rows') or [None])[0])
        if request.get('row') is None:
            continue
        key = (request['repository'], request['row'])
        if key in seen:
            continue
        seen.add(key)
        tree = Path(request.get('worktree') or request['repository'])
        row = next((r for r in records.current_rows(tree) if r['id'] == request['row']), None)
        origin = row_origin(row) if row else None
        if not origin and item:
            origin = row_origin(item)
        if origin:
            found.append((origin, request['repository'], request['row']))
    return found, steps, state


def send(directory, state, origin, text):
    from harness.supervisor.supervisor import send_notice
    session = state.get('sessions', {}).get(origin)
    if not session:
        raise ValueError(f'no registered session {origin}')
    work = state.get('work', {}).get(session.get('worker'), {})
    send_notice(directory, dict(session, key=origin), work, text)


def main_session(state):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / 'scripts'))
    import investigation_tools
    import records
    from harness.supervisor.supervisor import wake_kind
    home = records.main_checkout(ROOT).resolve()
    lineage, agents, left = state.get('lineage') or {}, set(), []
    for path in sorted((home / '_dev/explore').glob('*/status.json')):
        try:
            left.append(investigation_tools.agent_session(json.loads(path.read_text(encoding='utf-8'))))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    while left:
        each = left.pop()
        if each and each not in agents:
            agents.add(each)
            left.extend(lineage.get(each, ()))
    found = []
    for key, session in state.get('sessions', {}).items():
        if (key in agents or session.get('identity') != 'confirmed' or session.get('liveness') == 'closed'
                or session.get('worker') or not session.get('repository')
                or wake_kind(session) not in ('waiter', 'codex')):
            continue
        try:
            if records.main_checkout(Path(session['repository'])).resolve() == home:
                found.append((session.get('registered_at') or 0, key))
        except Exception:
            continue
    return max(found)[1] if found else None


def started_by_watch(directory, pid, start):
    try:
        marked = json.loads((directory / STARTED).read_text())
    except (OSError, ValueError):
        return False
    return isinstance(marked, dict) and marked.get('pid') == int(pid) and marked.get('start') == start


def start_again(directory):
    command = [sys.executable, str(HERE / 'supervisor.py'), '--state-dir', str(directory), 'start']
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=START_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        return False, f'{type(error).__name__}: {error}'
    printed = ' '.join(f'{done.stdout} {done.stderr}'.split())
    started = re.search(r'Supervisor started: process (\d+)\.', done.stdout)
    if done.returncode or not started:
        return False, printed
    sys.path.insert(0, str(ROOT))
    from harness.supervisor.supervisor import precise_start
    pid = int(started.group(1))
    (directory / STARTED).write_text(json.dumps(dict(pid=pid, start=str(precise_start(pid)))))
    return True, printed


def main(argv=None):
    parser = OneLineParser()
    parser.add_argument('--state-dir', required=True, type=Path)
    parser.add_argument('--pid', required=True)
    parser.add_argument('--start', required=True)
    args = parser.parse_args(argv)
    directory = args.state_dir
    with (directory / 'supervisor.lock').open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_SH)
        fcntl.flock(stream, fcntl.LOCK_UN)
    try:
        found, steps, state = origins(directory)
        tail = store.serve_err_tail(directory)
        ended = (f'The agent-harness Supervisor (process {args.pid}, started {args.start}) ended without a stop.')
        evidence = (f'\nThe last lines of serve.err:\n{tail}\n'
                    f'Its step entries: {json.dumps([entry for _, entry in steps], sort_keys=True)[:6000]}')
        if started_by_watch(directory, args.pid, args.start):
            text = (f'{ended} lock_watch had started it, so lock_watch does not start it again. This is for the '
                    f'main session: start it with `{START}`, and do not ask the owner first.{evidence}')
        else:
            started, printed = start_again(directory)
            if started:
                text = f'{ended} lock_watch started it again, and `start` printed: {printed}{evidence}'
            else:
                text = (f'{ended} lock_watch tried to start it again and no Supervisor was started; `start` printed: '
                        f'{printed or "nothing"}. This is for the main session: start it with `{START}`, and do not '
                        f'ask the owner first.{evidence}')
        try:
            main = main_session(state)
        except Exception:
            main = None
            with open(directory / 'serve.err', 'a') as err:
                err.write(f'lock_watch: the main session was not found:\n{traceback.format_exc()}')
        notices = [(origin, f'Row {row} of {repository}: ' + text) for origin, repository, row in found]
        if main and main not in {origin for origin, _ in notices}:
            notices.append((main, text))
        for origin, told in notices:
            try:
                send(directory, state, origin, told)
            except Exception:
                with open(directory / 'serve.err', 'a') as err:
                    err.write(f'lock_watch: notice to {origin} failed:\n{traceback.format_exc()}')
    except Exception:
        with open(directory / 'serve.err', 'a') as err:
            err.write(f'lock_watch: notice failed:\n{traceback.format_exc()}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
