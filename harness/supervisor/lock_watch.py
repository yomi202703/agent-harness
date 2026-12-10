#!/usr/bin/env python3
import fcntl
import json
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
        text = (f'The agent-harness Supervisor (process {args.pid}, started {args.start}) ended without a stop. '
                f'Start it again with `{START}`.\nThe last lines of serve.err:\n{tail}\n'
                f'Its step entries: {json.dumps([entry for _, entry in steps], sort_keys=True)[:6000]}')
        for origin, repository, row in found:
            try:
                send(directory, state, origin, f'Row {row} of {repository}: ' + text)
            except Exception:
                with open(directory / 'serve.err', 'a') as err:
                    err.write(f'lock_watch: notice to {origin} failed:\n{traceback.format_exc()}')
    except Exception:
        with open(directory / 'serve.err', 'a') as err:
            err.write(f'lock_watch: notice failed:\n{traceback.format_exc()}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
