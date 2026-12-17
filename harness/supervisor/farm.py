from __future__ import annotations

import errno
import fcntl
import hashlib
import json
import os
import re
import select
import shlex
import signal
import socket
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import store as registry_store

HERE = Path(__file__).resolve().parent
LANE_REFS = 'refs/heads/lane/'
ROOT = HERE.parents[1]
for _path in (ROOT / 'scripts', ROOT / 'harness/workers/scripts', ROOT):
    sys.path.insert(0, str(_path))
sys.path.append(str(ROOT / 'harness/farm'))
import kept
import records
import todo_v3 as V
import _run_state as R
import _turn
import board_store as B
from board_farm import BoardWork, BOARD_POLL_SECONDS, BOARD_UP, BOARD_UP_MAIN

TOOLS = ROOT
RUNTIME = Path('_dev/farm/controller')
REVIEWS = 'reviews'
REVIEW = 'lane-review'
REVIEW_PERIOD = 3
LANE_START = 'lane-start'
PR_READ_SECONDS = 60
MERGE_WAIT_SECONDS = 600
MERGE_UNFINISHED = 'merge-unfinished'
LANE_STEPS = ('round', 'deliver', 'check-only', 'landing', 'read-pr', 'follow-main', 'selected-main')
CAP = 1024
EXIT_CANDIDATE, EXIT_FETCH, EXIT_UNMERGED, EXIT_PREPARATION = 5, 8, 9, 10
CARRIERS = ('investigate-watch', 'investigate-opened', 'kept-item')
CARRIER_RESTART_SECONDS = 15
CODE_STEPS = ('landing', 'follow-main')
CODE_DIRECTORIES = ('harness', 'scripts')
ROUND_STEPS = ('round', 'deliver', 'selected-main')
LANE_STOPS = (kept.TESTS, kept.LOOK, kept.CORRECTION)
WORKER_REST, WORKER_TEXT = 'worker-rest', 'worker-text'
WORKER_ITEMS = (WORKER_REST, WORKER_TEXT)
WORKER_POLL_SECONDS = 2
FOLLOW_PERIOD_SECONDS = 600
ABSENT_SECONDS = 30
LIST_SETTLE_SECONDS = 0.5
EXIT_BUSY, EXIT_UNCLOSED = 4, 6
FINDINGS = 'follow-findings'
BRANCH_REFUSED = 'lane_branch_refused'
RESUME_ROUND = 'resume-round'
FINDING_PREFIX = 'finding: '


def kept_after_close(entry) -> bool:
    if entry['name'] == 'row-material':
        return True
    return entry['name'] in ('landing', 'follow-main') and (
        entry['status'] != 'waiting' or bool(entry['ctx'].get('rerun')))


def step_env():
    return dict(os.environ, HERDR_ENV='1')


def shared(value):
    if isinstance(value, dict):
        return {k: shared(v) for k, v in value.items()}
    if isinstance(value, list):
        return [shared(v) for v in value]
    if isinstance(value, str):
        return value.replace(str(Path.home()) + '/', '~/')
    return value


def tail(path, size=CAP) -> str:
    try:
        data = Path(path).read_bytes()
    except OSError:
        return ''
    return data[-size:].decode(errors='replace')


def command_line(argv) -> str:
    return shlex.join(map(str, argv))


NEXT_ROUND = "answer this item to start the next round of the lane"

class Fatal(BaseException):
    pass


class Farm(BoardWork):
    def __init__(self, directory, checkout, *, notify, enroll, unenroll, submit, fault, precise_start, row_origin,
                 identify=None, restart=None, python=sys.executable):
        self.directory = Path(directory)
        self.checkout = Path(checkout).resolve() if checkout else None
        self.notify, self.enroll, self.unenroll = notify, enroll, unenroll
        self.submit_message, self.fault = submit, fault
        self.precise_start, self.row_origin, self.identify = precise_start, row_origin, identify
        self.restart, self.head = restart, None
        self.restarting = None
        self.python, self.clock = python, time.time
        self.procs = {}
        self.drops_seen = {}
        self.served = {}
        self.absent = {}
        self.drop_fds = {}
        self.follow_ended = {}
        self.started_at = None
        self.stopping = False


    def err(self, text):
        with open(self.directory / 'serve.err', 'a') as stream:
            stream.write(text if text.endswith('\n') else text + '\n')

    def piece(self, label, function, *args, on_error=None):
        try:
            return function(*args)
        except Exception:
            text = traceback.format_exc()
            self.err(f'farm: {label}:\n{text}')
            if on_error:
                try:
                    on_error(text)
                except Exception as error:
                    raise Fatal(f'farm: {label}: the refusal or ESCALATION was not written') from error
            return None

    def run(self):
        self.store = registry_store.Store(self.directory, serve=True)
        self.kq = select.kqueue()
        self.stop_r, self.stop_w = socket.socketpair()
        self.kq.control([select.kevent(self.stop_r.fileno(), select.KQ_FILTER_READ, select.KQ_EV_ADD)], 0, 0)
        self.watches = {}
        self.descriptors = []
        try:
            self.startup()
            while not self.stopping:
                self.schedule()
                self.piece('workers', self.watch_workers)
                timeout = self.next_timeout()
                for event in self.kq.control(None, 64, timeout):
                    if event.ident == self.stop_r.fileno():
                        self.stopping = True
                        break
                    self.dispatch(event)
        finally:
            for descriptor in self.descriptors:
                os.close(descriptor)
            self.kq.close()
            self.store.close()

    def stop(self):
        self.stopping = True
        try:
            self.stop_w.send(b'x')
        except OSError:
            pass

    def vnode(self, path, flags, kind, data=None):
        fd = os.open(path, os.O_RDONLY)
        self.descriptors.append(fd)
        self.kq.control([select.kevent(fd, select.KQ_FILTER_VNODE, select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                                       flags)], 0, 0)
        self.watches[(fd, select.KQ_FILTER_VNODE)] = (kind, data)
        return fd

    def dispatch(self, event):
        kind, data = self.watches.get((event.ident, event.filter), (None, None))
        if kind == 'wake':
            self.piece('requests', self.read_requests)
        elif kind == 'repositories':
            self.piece('repository list', self.read_repositories)
        elif kind == 'drops':
            self.piece(f'drop records of {data}', self.read_drops, data)
        elif kind == 'proc':
            self.piece(f'exit of entry {data}', self.process_ended, data)
        elif kind == 'restarter':
            self.piece('exit of the restart', self.restart_ended)

    def next_timeout(self):
        if self.restarting:
            return None
        dues = [e['due'] for _, e in self.store.all('steps') if e['status'] == 'waiting' and e.get('due')]
        dues += list(self.follow_dues().values())
        wait = max(0.0, min(dues) - self.clock()) if dues else None
        if self.absent or self.served:
            wait = ABSENT_SECONDS if wait is None else min(wait, ABSENT_SECONDS)
        if self.watched_rounds() or self.store.all('workers'):
            wait = WORKER_POLL_SECONDS if wait is None else min(wait, WORKER_POLL_SECONDS)
        if self.board_any():
            wait = BOARD_POLL_SECONDS if wait is None else min(wait, BOARD_POLL_SECONDS)
        return wait


    def startup(self):
        self.started_at = self.clock()
        self.head = self.checkout_head()
        self.vnode(self.directory / registry_store.WAKE, select.KQ_NOTE_ATTRIB, 'wake')
        if self.checkout is not None:
            home = _load_home(TOOLS / 'harness/farm/home.py')
            self.home = home
            path = self.checkout / home.REPOSITORIES
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.touch()
            self.vnode(path, select.KQ_NOTE_WRITE | select.KQ_NOTE_EXTEND, 'repositories')
            self.serve_repository(self.checkout)
            self.read_repositories(held=self.held_queues())
        self.clean_files()
        due = self.clock() + PR_READ_SECONDS
        with self.store.transaction():
            for key, entry in self.store.all('steps'):
                if entry['status'] == 'waiting' and entry['name'] == 'read-pr':
                    self.store.update('steps', key, lambda e: e.update(due=due))
        self.check_held()
        for key, request in self.store.all('requests'):
            if request.get('taken') and request.get('kind') == 'answer':
                self.piece(f'answer request {key}', self.serve_answer, key, request,
                           on_error=lambda text, k=key, r=request: self.answer_raised(k, r, text))
            elif request.get('taken') and request.get('kind') == 'submit':
                self.submit_message(request['message'], key)
        self.read_requests()
        for root in self.served.values():
            self.piece(f'items of live workers of {root}', self.hold_worker_items, root)
        for key, entry in self.store.all('steps'):
            if entry['name'] == 'kept-item' and entry['status'] == 'started':
                self.piece(f'replacement of entry {key}', self.replace_step, key, entry)
            elif entry['status'] == 'started':
                self.piece(f'entry {key}', self.take_over, key, entry)

    def clean_files(self):
        keep = {key for key, _ in self.store.all('steps')}
        for path in self.directory.glob('step-*'):
            number = re.match(r'step-(\d+)(\.err)?\Z', path.name)
            if number and int(number.group(1)) not in keep:
                path.unlink(missing_ok=True)

    def serve_repository(self, root):
        root = Path(root).resolve()
        if str(root) in self.served:
            return
        if not root.is_dir():
            if str(root) not in self.absent:
                self.absent[str(root)] = root
                self.enroll(str(root))
            return
        self.absent.pop(str(root), None)
        self.served[str(root)] = root
        self.enroll(str(root))
        directory = root / records.STORE / records.ROWS
        try:
            directory.mkdir(parents=True, exist_ok=True)
            self.drops_seen[str(directory)] = {p.name for p in directory.glob('*.json')}
            self.drop_fds[str(root)] = self.vnode(directory, select.KQ_NOTE_WRITE, 'drops', (str(root), str(directory)))
        except OSError as error:
            return self.fault_drops(directory, error)
        self.read_drops((str(root), str(directory)))
        for status in sorted((root / kept.EXPLORE).glob('*/status.json')):
            self.piece(f'investigation {status.parent}', self.watch_pending, root, status.parent.name)

    def unlisted(self, listed, held=()):
        wanted = {str(repository) for repository in listed} | {str(self.checkout)}
        return [root for root in dict.fromkeys((*self.served, *self.absent, *held)) if root not in wanted]

    def held_queues(self):
        data = self.store.read_state()
        return list((json.loads(data) if data else {}).get('queues') or {})

    def read_repositories(self, held=()):
        if not (self.checkout / self.home.REPOSITORIES).exists():
            return
        listed = self.home.listed(self.checkout)
        if self.unlisted(listed, held):
            time.sleep(LIST_SETTLE_SECONDS)
            listed = self.home.listed(self.checkout)
        for repository in listed:
            self.piece(f'repository {repository}', self.serve_repository, repository)
        for root in self.unlisted(listed, held):
            self.piece(f'removal of repository {root}', self.unserve_repository, root)

    def serve_absent(self):
        for root, path in list(self.served.items()):
            if not path.is_dir() and root != str(self.checkout):
                self.served.pop(root)
                self.absent[root] = path
                self.stop_watching(root)
        for root in [r for r, path in self.absent.items() if path.is_dir()]:
            self.serve_repository(root)

    def stop_watching(self, root):
        self.follow_ended.pop(root, None)
        self.drops_seen.pop(str(Path(root) / records.STORE / records.ROWS), None)
        fd = self.drop_fds.pop(root, None)
        if fd is not None:
            self.watches.pop((fd, select.KQ_FILTER_VNODE), None)
            self.descriptors.remove(fd)
            os.close(fd)

    def unserve_repository(self, root):
        self.served.pop(root, None)
        self.absent.pop(root, None)
        self.stop_watching(root)
        self.unenroll(root)


    def read_requests(self):
        for key, request in self.store.all('requests'):
            if not request.get('taken'):
                on_error = self.answer_raised if request.get('kind') == 'answer' else self.refuse
                self.piece(f'request {key}', self.serve_request, key, request,
                           on_error=lambda text, k=key, r=request, f=on_error: f(k, r, text))

    def refuse(self, key, request, text):
        origin = self.request_origin(request)
        message = f'The Supervisor refused a request ({request.get("kind")}): {text.strip().splitlines()[-1]}'
        self.store.delete('requests', key)
        if origin:
            self.notify(origin, request.get('repository', ''), message)

    def request_origin(self, request):
        root = Path(request.get('repository', '.'))
        if request.get('kind') == 'adopt':
            return self.row_origin_of(root, request['row'], request.get('worktree'), request)
        if request.get('kind') == 'answer':
            item = self.item(root, request['id'])
            if item:
                return self.origin_of_item(item)
        if request.get('kind') in ('notice', 'inv-merge'):
            return self.origin_of_item(request)
        return None

    def origin_of_item(self, item):
        sys_ = {'session': item.get('session'), 'runtime': item.get('runtime')}
        return self.row_origin(sys_) if item.get('session') else None

    def row_origin_of(self, root, row, tree=None, request=None):
        record = self.row_record(root, row, tree)
        if not record.get('session'):
            record = self.handed_by(request)
        return self.row_origin(record) if record.get('session') else None

    def handed_by(self, request):
        if not request or request.get('kind') not in ('adopt', BOARD_UP):
            return {}
        if request.get('session'):
            return dict(session=request['session'], runtime=request.get('runtime'))
        if request.get('kind') == BOARD_UP:
            return {}
        try:
            found = self.identify(request.get('caller') or []) if self.identify else None
        except ValueError:
            found = None
        return dict(session=found['native'], runtime=found['runtime']) if found else {}

    def serve_request(self, key, request):
        kind = request.get('kind')
        if kind == 'submit':
            self.store.update('requests', key, lambda r: r.update(taken=True))
            self.submit_message(request['message'], key)
        elif kind == 'adopt':
            self.serve_adopt(key, request)
        elif kind == 'answer':
            self.serve_answer(key, request)
        elif kind == 'watch':
            root, name = request['repository'], request['investigation']
            self.apply(add=[] if self.watched(root, name) else [self.watch_entry(root, name)],
                       delete_requests=[key])
        elif kind == 'notice':
            origin = self.request_origin(request)
            self.store.delete('requests', key)
            if origin:
                self.notify(origin, request['repository'], request['text'])
            else:
                self.err(f"farm: no session to tell about {request['repository']}: {request['text']}")
        elif kind == 'inv-merge':
            root, name = request['repository'], request['investigation']
            step = self.make('investigate-merge', [self.python, TOOLS / 'scripts/investigate.py', 'merge-step',
                                                   '--name', name, '--with', request['other']], root,
                             ctx=dict(investigation=name, other=request['other']))
            self.apply(add=[step], delete_requests=[key])
        elif kind == 'board-up':
            self.piece(f'board up {key}', self.serve_board_up, key, request,
                       on_error=lambda text, k=key, r=request: self.refuse(k, r, text))
        elif kind == 'board-addition':
            self.serve_board_addition(key, request)
        else:
            raise ValueError(f'unsupported request {kind}')


    def make(self, name, argv, repository, *, lane=None, row=None, request=None, cwd=None,
             turn=None, due=None, ctx=None):
        return dict(name=name, argv=[str(a) for a in argv], repository=str(repository), lane=lane, row=row,
                    request=request, cwd=str(cwd or repository), status='waiting', turn=turn, turns=[],
                    due=due, ctx=ctx or {}, exit=None, pid=None, start=None)

    def apply(self, remove=(), add=(), requests=(), delete_requests=()):
        added = []
        with self.store.transaction():
            for key in remove:
                self.store.delete('steps', key)
            for entry in add:
                turn = entry.pop('turn', None)
                key = self.store.add('steps', entry)
                if turn is not None:
                    value = key if turn == 'own' else turn
                    self.store.update('steps', key, lambda e, v=value: e.__setitem__('turns', [v]))
                added.append(key)
            for key, change in requests:
                self.store.update('requests', key, change)
            for key in delete_requests:
                self.store.delete('requests', key)
        for key in remove:
            for suffix in ('', '.err'):
                (self.directory / f'step-{key}{suffix}').unlink(missing_ok=True)
        return added

    def out(self, key):
        return self.directory / f'step-{key}'

    def err_file(self, key):
        return self.directory / f'step-{key}.err'


    def schedule(self):
        if self.restarting:
            return
        tried = set()
        self.piece('listed repositories not on disk', self.serve_absent)
        self.piece('follows of main', self.plan_follows)
        while True:
            now = self.clock()
            entries = self.store.all('steps')
            held = {}
            for key, entry in entries:
                if entry['status'] != 'escalated' or key in self.procs:
                    held.setdefault(entry['repository'], set()).update(entry['turns'])
            due = None
            for key, entry in sorted(entries):
                if key in tried or entry['status'] != 'waiting' or (entry.get('due') and entry['due'] > now):
                    continue
                if entry['turns'] == [key] and key != min(held[entry['repository']]):
                    continue
                due = key
                break
            if due is None:
                return
            tried.add(due)
            self.piece(f'launch of entry {due}', self.launch, due,
                       on_error=lambda text, k=due: self.entry_raised(k, text))

    def follow_dues(self):
        if self.started_at is None:
            return {}
        busy = {e['repository'] for _, e in self.store.all('steps') if e['name'] == 'follow-main'}
        return {root: self.follow_ended.get(root, self.started_at) + FOLLOW_PERIOD_SECONDS
                for root in self.served if root not in busy}

    def plan_follows(self):
        now = self.clock()
        due = [root for root, at in sorted(self.follow_dues().items()) if at <= now]
        if due:
            self.apply(add=[self.follow_entry(root) for root in due])

    def follow_entry(self, root, lane=None, row=None, request=None):
        return self.make('follow-main', [self.python, HERE.parent / 'farm/follow.py', 'follow-main', '--repo', root,
                                         *(['--lane', lane] if lane else [])], root, lane=lane, row=row,
                         request=request, turn='own')

    def lane_closed(self, entry) -> bool:
        if not entry.get('lane'):
            return False
        record = next((r for r in records.lanes(Path(entry['repository'])) if r['lane'] == entry['lane']), None)
        return bool(record and record.get('closed_at'))

    def launch(self, key):
        entry = self.store.get('steps', key)
        if entry is None or entry['status'] != 'waiting':
            return
        if entry['name'] != 'row-material' and self.dropped(entry['repository'], entry.get('row')):
            return
        if not kept_after_close(entry) and entry.get('lane') and entry['name'] != 'open-lane':
            if self.lane_closed(entry):
                self.lane_gone(entry)
                return
        if entry['name'] == 'adopt-close-tab':
            return self.on_adopt_admit(key, entry, 0)
        argv = [str(a) for a in self.resolve(entry)]
        self.store.update('steps', key, lambda e: e.update(status='started', launched_at=self.clock(), argv=argv))
        out = open(self.out(key), 'ab')
        err = open(self.err_file(key), 'ab')
        try:
            finish = ['--finish-on-term'] if entry['name'] == 'kept-item' else []
            process = subprocess.Popen([self.python, str(HERE / 'step_launch.py'), '--state-dir', str(self.directory),
                                        '--key', str(key), *finish, '--', *argv], cwd=entry['cwd'],
                                       stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True,
                                       close_fds=True, env=step_env())
        finally:
            out.close()
            err.close()
        start = self.precise_start(process.pid)
        self.procs[key] = (process, start)
        gone = False
        try:
            self.kq.control([select.kevent(process.pid, select.KQ_FILTER_PROC,
                                           select.KQ_EV_ADD | select.KQ_EV_ONESHOT, select.KQ_NOTE_EXIT)], 0, 0)
            self.watches[(process.pid, select.KQ_FILTER_PROC)] = ('proc', key)
        except OSError as error:
            if error.errno != errno.ESRCH:
                raise
            gone = True
        try:
            self.store.update('steps', key, lambda e: e.update(pid=process.pid, start=start))
        except Exception:
            text = traceback.format_exc()
            self.err(f'farm: the launch id of entry {key} was not written:\n{text}')
            self.escalate_no_exit(key, 'The launch id of the step was not written and its launch is held and watched, '
                                       'as the write raised:\n' + text[-CAP:])
        if gone:
            self.process_ended(key)

    def resolve(self, entry):
        if entry['name'] == 'open-lane':
            ctx = entry['ctx']
            refs = subprocess.run(['git', '-C', entry['repository'], 'for-each-ref', '--format=%(refname)',
                                   LANE_REFS], capture_output=True, text=True).stdout.split()
            open_lanes = [ref.removeprefix(LANE_REFS) for ref in refs if ref != LANE_REFS + entry['lane']]
            return [self.python, HERE.parent / 'farm/open_lane.py', entry['lane'], '--worktree', ctx['worktree'],
                    '--existing', '--contract', ctx['contract'], '--repo', entry['repository'],
                    '--independent-of', *open_lanes]
        return entry['argv']

    def process_ended(self, key):
        held = self.procs.pop(key, None)
        if held:
            process, _ = held
            process.poll()
            if process.returncode is None:
                process.wait()
        entry = self.store.get('steps', key)
        if entry is None:
            return
        self.settle(key, entry)

    def settle(self, key, entry):
        source = self.code_source(entry)
        self.settle_step(key, entry)
        if source:
            self.piece('restart onto the landed code', self.restart_if_landed, *source)

    def settle_step(self, key, entry):
        if entry['status'] == 'escalated':
            return
        if entry.get('replaced'):
            return self.apply(remove=[key], add=[self.kept_step(entry['repository'], entry['row'], entry['lane'],
                                                                entry['ctx']['item'])])
        if entry['name'] in LANE_STEPS and not kept_after_close(entry):
            if self.piece(f'close record of entry {key}', self.ended_with_lane, entry,
                          on_error=lambda text: self.entry_raised(key, text)) is not False:
                return
        code = entry.get('exit')
        if code is None and entry['name'] == 'kept-item':
            code = -1
        if code is None and entry['name'] == 'send-text':
            return self.piece(f'exit of entry {key}', self.on_send_text, key, entry, None,
                              on_error=lambda text: self.entry_raised(key, text))
        if code is None:
            self.escalate_no_exit(key, 'the step has no exit status')
            return
        self.piece(f'exit of entry {key}', self.act, key, entry, code,
                   on_error=lambda text: self.entry_raised(key, text))

    def ended_with_lane(self, entry) -> bool:
        if not self.lane_closed(entry):
            return False
        self.lane_gone(entry)
        return True

    def take_over(self, key, entry):
        if entry.get('exit') is not None or entry.get('pid') is None:
            return self.settle(key, entry)
        pid = entry['pid']
        try:
            self.kq.control([select.kevent(pid, select.KQ_FILTER_PROC, select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                                           select.KQ_NOTE_EXIT)], 0, 0)
        except OSError as error:
            if error.errno != errno.ESRCH:
                raise
            return self.settle(key, entry)
        if self.precise_start(pid) != entry.get('start'):
            return self.settle(key, entry)
        self.watches[(pid, select.KQ_FILTER_PROC)] = ('proc', key)


    def replace_step(self, key, entry):
        self.store.update('steps', key, lambda e: e.update(replaced=True))
        pid = entry.get('pid')
        if pid and entry.get('exit') is None and self.precise_start(pid) == entry.get('start'):
            try:
                os.killpg(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        self.take_over(key, self.store.get('steps', key))

    def git(self, *args):
        done = subprocess.run(['git', '-C', str(self.checkout), *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)
        if done.returncode:
            raise ValueError(f"git {' '.join(args)} exited {done.returncode}: {done.stderr.strip()[-CAP:]}")
        return done.stdout

    def checkout_head(self):
        if self.checkout is None:
            return None
        return self.piece('commit of the checkout', lambda: self.git('rev-parse', '--verify', 'HEAD').strip())

    def code_source(self, entry):
        if (entry['name'] not in CODE_STEPS or self.checkout is None
                or Path(entry['repository']).resolve() != self.checkout):
            return None
        request = self.store.get('requests', entry['request']) if entry.get('request') else None
        return entry.get('row'), request

    def restart_if_landed(self, row, request):
        if self.restarting or self.restart is None or self.head is None:
            return
        head = self.git('rev-parse', '--verify', 'HEAD').strip()
        if head == self.head:
            return
        changed = self.git('diff', '--name-only', '--no-renames', '-z', self.head, head, '--', *CODE_DIRECTORIES)
        if not any(name.endswith('.py') for name in changed.split('\0')):
            return
        origins = self.piece('sessions the landed lanes were asked by', self.landed_origins, row, request, head)
        process = self.restart(sorted(origins or []))
        if process is None:
            return
        self.restarting = process
        try:
            self.kq.control([select.kevent(process.pid, select.KQ_FILTER_PROC,
                                           select.KQ_EV_ADD | select.KQ_EV_ONESHOT, select.KQ_NOTE_EXIT)], 0, 0)
            self.watches[(process.pid, select.KQ_FILTER_PROC)] = ('restarter', None)
        except OSError as error:
            if error.errno != errno.ESRCH:
                raise
            self.restart_ended()

    def restart_ended(self):
        process, self.restarting = self.restarting, None
        if process:
            self.err(f'farm: the restart onto the landed code exited {process.wait()} without stopping this '
                     'Supervisor')

    def landed_origins(self, row, request, head):
        rows = {row} if row else set()
        if not rows:
            added = self.git('diff', '--name-only', '--no-renames', '--diff-filter=A', '-z', self.head, head, '--',
                             records.LANES_CLOSED)
            lanes = {json.loads(self.git('show', f'{head}:{name}')).get('lane')
                     for name in added.split('\0') if name.endswith('.json')}
            rows = {r.get('row_id') for r in records.lanes(self.checkout) if r.get('lane') in lanes}
        return {self.row_origin_of(self.checkout, each, request=request) for each in rows if each} - {None}

    def row_record(self, root, row, tree=None):
        if not row:
            return {}
        try:
            return next((r for r in V.record_rows(Path(tree) if tree else V.row_tree(root, row))
                         if r['id'] == row), {})
        except Exception:
            return next((r for r in records.current_rows(Path(root)) if r['id'] == row), {})

    def row_status(self, root, row):
        return next((r['status'] for r in records.current_rows(Path(root)) if r['id'] == row), None)

    def spec_blob(self, root, row, tree=None):
        if not row:
            return ''
        where = Path(tree) if tree else V.row_tree(root, row)
        path = self.row_record(root, row, tree).get('spec', '')
        found = V.git(where, 'rev-parse', f'HEAD:{path}', check=False)
        return found.stdout.decode().strip() if found.returncode == 0 else ''

    def item(self, root, identity):
        return next((i for i in V.input_records(Path(root)) if i.get('id') == identity), None)

    def escalate(self, root, row, lane, condition, decision, evidence, tree=None, request=None):
        root = Path(root)
        rows = [row] if row else []
        if tree and not Path(tree).is_dir():
            tree = None
        blob = self.spec_blob(root, row, tree)
        with V.queue_lock(root):
            source = self.row_record(root, row, tree)
            if not source.get('session'):
                source = self.handed_by(request)
            known = {i.get('id'): i for i in V.input_records(root)}
            occurrence = 0
            while True:
                key = [rows, lane, condition, blob] + ([occurrence] if occurrence else [])
                identity = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:20]
                item = known.get(identity)
                if item is None or item.get('status') == 'pending':
                    break
                occurrence += 1
            if item is None:
                hint = (f"\nRepository: {root}\nAnswer: `cd {shlex.quote(str(root))}"
                        f" && python3 ~/harness/agent-harness/harness/supervisor/supervisor.py answer --id {identity} --text W`")
                item = dict(id=identity, type='ESCALATION', recipient='session', status='pending', rows=rows,
                            lane=lane, decision=shared(decision + hint), evidence=shared(evidence),
                            created_at=datetime.now().astimezone().isoformat(), origin_writer=True)
                if source.get('session'):
                    item['session'] = source['session']
                    if origin := self.row_origin(source):
                        item['runtime'] = origin.split(':', 1)[0]
                data = kept.load(root, lane) if lane else None
                if data and not data.get('closed') and kept.kind_of(evidence):
                    item['kept'] = data['investigation']
                    with kept.locked(root, lane) as current:
                        current['items'].setdefault(identity, {'state': 'new'})
                V.write_input(root, records.INPUT_ITEMS, {k: v for k, v in item.items() if k != 'status'})
        if item.get('kept') and item.get('status', 'pending') == 'pending':
            self.carry(root, row, lane, item['id'])
        return item

    def escalate_step(self, key, entry, code, why=None, resume='step', extra=None):
        argv = command_line(entry['argv'])
        status = 'none' if code is None else code
        ended = f"ended with exit status {code}" if code is not None else "has no exit status"
        first = "look for its process first and then " if code is None else ""
        text = (f"Step {entry['name']} of lane {entry.get('lane') or '(none)'} {ended}, so {first}answer this item "
                "to run it again or drop the row."
                + f"\nCommand: {argv}"
                + (f"\nReason: {why}" if why else '')
                + f"\nOutput ends:\n{tail(self.out(key))}\nError output ends:\n{tail(self.err_file(key))}")
        evidence = dict(kind='step-failed', resume=resume, entry=key, step=entry['name'], argv=entry['argv'],
                        exit_code=code, output_file=str(self.out(key)), error_file=str(self.err_file(key)),
                        stdout=tail(self.out(key)), stderr=tail(self.err_file(key)), **(extra or {}))
        tree = entry['ctx'].get('worktree') if entry['name'].startswith(('adopt', 'open')) else None
        if entry['name'] in ROUND_STEPS:
            evidence['starts_round'] = True
        item = self.escalate(entry['repository'], entry.get('row'), entry.get('lane'),
                             ['step', entry['name'], argv, status], text, evidence, tree=tree,
                             request=self.request_of(entry))
        self.store.update('steps', key, lambda e: e.update(status='escalated', escalation=item['id']))
        return item

    def escalate_no_exit(self, key, why):
        entry = self.store.get('steps', key)
        if entry is None or entry['status'] == 'escalated':
            return
        if entry['name'] in CARRIERS and key not in self.procs:
            return self.apply(remove=[key], add=[self.again(entry, self.clock() + CARRIER_RESTART_SECONDS)])
        resume = 'stop' if entry['name'] == 'round' else 'step'
        rows = (entry.get('ctx') or {}).get('then_rows') or []
        self.escalate_step(key, entry, None, why, resume=resume, extra=dict(rows=rows) if rows else None)

    def entry_raised(self, key, text):
        entry = self.store.get('steps', key)
        if entry is None:
            return
        self.escalate_step(key, entry, entry.get('exit'),
                           'Handling the exit status raised:\n' + text[-CAP:], resume='handling-raised')


    def act(self, key, entry, code):
        if entry['name'] == 'adopt-close-tab':
            return self.on_adopt_admit(key, entry, 0)
        handler = getattr(self, 'on_' + entry['name'].replace('-', '_'))
        handler(key, entry, code)
        rows = entry['ctx'].get('then_rows')
        if rows:
            self.apply(add=[self.row_material_entry(entry['repository'], rows)])

    def fail(self, key, entry, code, **kwargs):
        self.escalate_step(key, entry, code, **kwargs)

    def stdout_of(self, key):
        try:
            return self.out(key).read_text(errors='replace')
        except OSError:
            return ''

    def request_of(self, entry):
        return self.store.get('requests', entry['request']) if entry.get('request') else None


    def serve_adopt(self, key, request):
        root = Path(request['repository'])
        who = self.handed_by(request)
        request = dict(request, **who)
        origin = self.row_origin_of(root, request['row'], request.get('worktree'), request)
        for other_key, other in self.store.all('requests'):
            if (other_key != key and other.get('kind') == 'adopt' and other.get('taken')
                    and (other['repository'], other['investigation']) == (request['repository'], request['investigation'])):
                self.store.delete('requests', key)
                if origin:
                    self.notify(origin, str(root), f"The adoption of {request['investigation']} was refused as an earlier "
                                "adoption of it is still held and not finished, so tell the owner to adopt again "
                                "once it has finished.")
                return
        step = self.make('adopt-check', [self.python, HERE.parent / 'farm/adopt.py', 'check', '--repo', root,
                                         '--investigation', request['investigation']],
                         root, row=request['row'], request=key, turn='own',
                         ctx=dict(worktree=request['worktree']))
        self.apply(add=[step], requests=[(key, lambda r: r.update(taken=True, **who))])

    def adopt_step(self, request, command, key, turn=None, **extra):
        root = request['repository']
        argv = [self.python, HERE.parent / 'farm/adopt.py', command, '--repo', root,
                '--investigation', request['investigation']]
        return self.make('adopt-' + command, argv, root, row=request['row'], request=key, turn=turn,
                         ctx=dict(worktree=request['worktree'], **extra))

    def refuse_adoption(self, key, entry, request):
        import investigation_states
        origin = self.row_origin_of(Path(request['repository']), request['row'], request['worktree'], request)
        reason = self.stdout_of(key).strip()
        root, name = request['repository'], request['investigation']
        taken = investigation_states.refused(Path(root), name, reason)
        self.apply(remove=[key], delete_requests=[entry['request']],
                   add=[self.watch_entry(root, name)] if taken and not self.watched(root, name) else [])
        if origin and not taken:
            self.notify(origin, request['repository'], investigation_states.cause_sentence(
                reason, f"The adoption of {name} was refused because {{cause}}, so tell the owner once that cause "
                        "is gone."))

    def on_adopt_check(self, key, entry, code):
        request = self.request_of(entry)
        if request is None:
            return self.apply(remove=[key])
        if code == 0:
            nxt = self.adopt_step(request, 'worktree', entry['request'], turn=entry['turns'][0])
            return self.apply(remove=[key], add=[nxt])
        if code == 3:
            return self.refuse_adoption(key, entry, request)
        self.fail(key, entry, code)

    def on_adopt_worktree(self, key, entry, code):
        request = self.request_of(entry)
        if request is None:
            return self.apply(remove=[key])
        if code == 3:
            return self.refuse_adoption(key, entry, request)
        if code != 0:
            return self.fail(key, entry, code)
        self.apply(remove=[key], add=[self.adopt_step(request, 'admit', entry['request'])])

    on_adopt_merge = on_adopt_worktree

    def on_adopt_admit(self, key, entry, code):
        request = self.request_of(entry)
        if request is None:
            return self.apply(remove=[key])
        if code == 3:
            return self.refuse_adoption(key, entry, request)
        if code != 0:
            return self.fail(key, entry, code)
        self.apply(remove=[key], add=[self.adopt_step(request, 'contract', entry['request'])])

    def on_adopt_contract(self, key, entry, code):
        request = self.request_of(entry)
        if request is None:
            return self.apply(remove=[key])
        if code != 0:
            return self.fail(key, entry, code)
        made = json.loads(self.stdout_of(key).strip().splitlines()[-1])
        step = self.make('open-lane', [], request['repository'], lane=made['lane'], row=request['row'],
                         request=entry['request'], cwd=request['worktree'], turn='own',
                         ctx=dict(worktree=request['worktree'], contract=made['contract']))
        self.apply(remove=[key], add=[step],
                   requests=[(entry['request'], lambda r: r.update(lane=made['lane'], contract=made['contract']))])

    def on_open_lane(self, key, entry, code):
        request = self.request_of(entry)
        if request is None:
            return self.apply(remove=[key])
        if code != 0:
            item = self.escalate(entry['repository'], entry['row'], entry['lane'], ['open-refused', code],
                                 f"open_lane.py refused the start with exit status {code}, so answer this item to "
                                 f"run it again or drop the row.\nCommand: {command_line(entry['argv'])}",
                                 dict(kind=LANE_START, resume='step', entry=key, step='open-lane', exit_code=code,
                                      argv=entry['argv'],
                                      stdout=tail(self.out(key)), stderr=tail(self.err_file(key)),
                                      tree=entry['ctx']['worktree'], output_file=str(self.out(key)),
                                      error_file=str(self.err_file(key))), tree=entry['ctx']['worktree'])
            self.store.update('steps', key, lambda e: e.update(status='escalated', escalation=item['id']))
            return
        origin = self.row_origin_of(Path(entry['repository']), entry['row'], entry['ctx']['worktree'])
        first = self.round_entry(entry['repository'], entry['lane'], entry['row'], entry['request'], [])
        add = [first]
        name = request.get('investigation')
        if name and self.keep_agent(Path(entry['repository']), entry['lane'], name, entry['row']):
            add.append(self.make('investigate-opened',
                                 [self.python, TOOLS / 'scripts/investigate.py', 'opened', '--name', name,
                                  '--lane', entry['lane']], entry['repository'], lane=entry['lane'],
                                 row=entry['row']))
        self.apply(remove=[key], add=add)
        self.piece(f"board record of lane {entry['lane']}", self.board_open_lane, entry['repository'],
                   entry['lane'], entry['row'], len(add) > 1)
        if origin and len(add) == 1:
            self.notify(origin, entry['repository'],
                        f"Row {entry['row']} is admitted and its lane {entry['lane']} is open.")


    def keep_agent(self, root, lane, name, row):
        herdr = kept.status_of(root, name).get('herdr') or {}
        try:
            ledger = json.loads(Path(herdr['ledger']).read_text())
        except (KeyError, OSError, ValueError):
            return False
        if ledger.get('cleaned_at'):
            return False
        kept.create(root, lane, name, row)
        return True

    def again(self, entry, due=None):
        again = self.make(entry['name'], entry['argv'], entry['repository'], lane=entry.get('lane'),
                          row=entry.get('row'), request=entry.get('request'), cwd=entry['cwd'], due=due,
                          ctx=dict(entry['ctx']))
        return again

    def watch_entry(self, root, name):
        return self.make('investigate-watch', [self.python, TOOLS / 'scripts/investigate.py', 'watch', '--name',
                                               name], root, ctx=dict(investigation=name))

    def watched(self, root, name):
        return any(e['name'] == 'investigate-watch' and e['repository'] == str(root)
                   and e['ctx'].get('investigation') == name and e['status'] != 'escalated'
                   for _, e in self.store.all('steps'))

    def investigation_waits(self, root, name):
        import investigation_states as states
        directory = Path(root) / kept.EXPLORE / name
        if (directory / states.I.investigation_lock.ENDING).exists():
            return False
        with states.I.investigation_lock.locked(directory, missing_ok=True) as held:
            status = kept.status_of(Path(root), name) if held is not None else {}
            return bool(status) and states.needs_watch(Path(root), name, status)

    def watch_pending(self, root, name):
        if self.investigation_waits(root, name) and not self.watched(root, name):
            self.apply(add=[self.watch_entry(str(root), name)])

    def carry(self, root, row, lane, identity):
        if any(e['name'] == 'kept-item' and e['ctx'].get('item') == identity for _, e in self.store.all('steps')):
            return
        self.apply(add=[self.kept_step(root, row, lane, identity)])

    def kept_step(self, root, row, lane, identity, due=None):
        return self.make('kept-item', [self.python, TOOLS / 'scripts/investigate.py', 'item', '--lane', lane,
                                       '--id', identity], root, lane=lane, row=row, due=due, ctx=dict(item=identity))

    def on_investigate_watch(self, key, entry, code):
        if code != 0:
            return self.fail(key, entry, code)
        name = entry['ctx']['investigation']
        waits = self.investigation_waits(entry['repository'], name)
        self.apply(remove=[key], add=[self.again(entry, self.clock() + CARRIER_RESTART_SECONDS)] if waits else [])

    def on_investigate_merge(self, key, entry, code):
        if code not in (0, 1):
            return self.fail(key, entry, code)
        self.apply(remove=[key])

    def on_investigate_opened(self, key, entry, code):
        if code != 0:
            return self.fail(key, entry, code)
        self.apply(remove=[key])

    def on_kept_item(self, key, entry, code):
        root, lane, identity = Path(entry['repository']), entry['lane'], entry['ctx']['item']
        add = []
        if code != 0:
            self.err(f'farm: the step carrying item {identity} for the agent exited {code}')
            data = kept.load(root, lane)
            if data and not data.get('closed') and data['items'].get(identity, {}).get('state') != 'ended':
                add = [self.kept_step(root, entry['row'], lane, identity, self.clock() + CARRIER_RESTART_SECONDS)]
        self.apply(remove=[key], add=add)

    def lane_item(self, entry, record, path):
        stop = record['lane_stop']
        text = stop['text']
        return self.escalate(entry['repository'], entry['row'], entry['lane'],
                             ['lane-stop', record['round'], record.get('gone_on', 0), stop['kind']], text,
                             dict(kind=stop['kind'], resume='lane', record=str(path), commit=stop['commit'],
                                  starts_round=True))


    def round_dir(self, root, lane):
        return Path(root) / '_dev/farm/rounds' / lane

    def history(self, directory):
        found = []
        for path in Path(directory).glob('round-*.json'):
            if re.fullmatch(r'round-\d+\.json', path.name):
                record = json.loads(path.read_text())
                if not isinstance(record.get('round'), int) or path.name != f"round-{record['round']}.json":
                    raise ValueError(f'invalid round identity at {path}')
                found.append(record)
        return sorted(found, key=lambda r: r['round'])

    def round_entry(self, root, lane, row, request, flags):
        root = Path(root)
        lane_record = next(r for r in records.lanes(root) if r['lane'] == lane)
        directory = self.round_dir(root, lane)
        history = self.history(directory)
        last = history[-1] if history else None
        number = (last['round'] if {'--resume', '--go-on'} & set(flags) else last['round'] + 1) if last else 1
        before = (hashlib.sha256(json.dumps(last, sort_keys=True).encode()).hexdigest()
                  if last and last['round'] == number else '')
        argv = [self.python, HERE.parent / 'farm/workspace.py', '--repo', root, '--', self.python,
                TOOLS / 'harness/workers/scripts/round.py', '--lane', lane, '--worktree',
                str(Path(lane_record['worktree']).expanduser()), '--branch', f'lane/{lane}', '--base',
                lane_record['base_commit'], '--row', row, '--round-dir', directory, '--round-offset', '0',
                '--judgments', root / RUNTIME / REVIEWS / f'{lane}.json', *flags]
        return self.make('round', argv, root, lane=lane, row=row, request=request,
                         ctx=dict(number=number, before=before, flags=flags))

    def waiting_item(self, entry, code, record, path, stdout):
        lane = entry['lane']
        if record is None and code == 12:
            refusal = stdout.get('error', stdout)
            candidate = refusal.get('round')
            if not candidate and refusal.get('code') == 'needs_decision' and path and Path(path).exists():
                candidate = json.loads(Path(path).read_text())
            if (candidate and candidate.get('exit_code') == 12 and candidate.get('stop_state') == 'needs_decision'
                    and candidate.get('question')):
                record = candidate
        evidence = dict(exit_code=code, stop_state=record.get('stop_state') if record else None)
        if record:
            evidence['record'] = str(path)
        else:
            evidence['refusal'] = stdout
        if record and record.get('stop_state') == 'needs_decision':
            question = record.get('question', {})
            text = question.get('line', record.get('error', {}).get('message', 'needs_decision'))
            condition = ['question', question.get('question_key', ''), text]
            resume = 12
        else:
            if record:
                error = record.get('error') or {}
                if 'exit_code' not in record:
                    text = (f"Round {record['round']} of lane {lane} has no outcome, as its driver was lost at "
                            f"stage {record['stage']} before round.py recorded one, so {NEXT_ROUND}.")
                    condition = ['no-outcome', record['round']]
                else:
                    text = (f"Round {record['round']} of lane {lane} stopped at stage {record['stage']} as "
                            f"{record.get('stop_state')}, so {NEXT_ROUND}.\nError: {error.get('code')}: "
                            f"{error.get('message')}")
                    condition = ['round-stop', record['round'], record.get('stop_state'), error.get('code')]
                resume = 'terminal' if record.get('stop_state') == 'terminal' else 'stop'
            else:
                refusal = stdout.get('error', stdout)
                text = (f"The round of lane {lane} was refused without a matching record, so {NEXT_ROUND}.\n"
                        f"Refusal: {refusal.get('message', 'none given')}")
                condition = ['refusal', refusal.get('code', refusal)]
                resume = 'stop' if refusal.get('code') == 'landing-preparation' else None
            refused = (record.get('error') if record else refusal) or {}
            if refused.get('code') == BRANCH_REFUSED:
                if not record and '--resume' in entry['ctx'].get('flags', []):
                    resume = RESUME_ROUND
                    text = text.replace(f"so {NEXT_ROUND}", "so correct the branch and answer this item to resume "
                                        "the round stopped at its worker's question", 1)
                else:
                    text = text.replace(f"so {NEXT_ROUND}", f"so correct the branch and then {NEXT_ROUND}", 1)
        evidence['resume'] = resume
        evidence['starts_round'] = True
        return self.escalate(entry['repository'], entry['row'], lane, condition, text, evidence)

    def round_stdout(self, key):
        text = self.stdout_of(key)
        try:
            stdout = json.loads(text.strip().splitlines()[-1])
            pointer = stdout.get('detail_path') or stdout.get('result', {}).get('detail_path')
            if pointer:
                stdout = json.loads(Path(pointer).read_text())
        except (ValueError, IndexError):
            stdout = dict(stdout=text, stderr=tail(self.err_file(key)))
        return stdout

    def on_round(self, key, entry, code):
        root, lane = entry['repository'], entry['lane']
        stdout = self.round_stdout(key)
        number = entry['ctx']['number']
        path = self.round_dir(root, lane) / f'round-{number}.json'
        if stdout.get('error', {}).get('code') == 'round_busy' or stdout.get('code') == 'round_busy':
            return self.round_stop(key, entry, code, None, path, stdout)
        try:
            record = json.loads(path.read_text())
            if record.get('round') != number or record.get('exit_code') != code:
                record = None
            elif entry['ctx'].get('before') == hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest():
                record = None
        except (OSError, ValueError):
            record = None
        if record is None:
            return self.round_stop(key, entry, code, None, path, stdout)
        if code in (0, 10) and record.get('lane_stop'):
            if code == 10 and record['lane_stop']['kind'] == kept.CORRECTION:
                review = self.review_due(entry)
                if review is not None and review.get('status') == 'pending':
                    with kept.locked(Path(entry['repository']), entry['lane']) as current:
                        current['stop'] = 'wanted'
                    return self.hold_for(key, review)
            return self.hold_for(key, self.lane_item(entry, record, path))
        if code == 10:
            review = self.review_due(entry)
            if review is not None and review.get('status') == 'pending':
                return self.hold_for(key, review)
            repeat = self.repeat_item(entry, number)
            if repeat is not None:
                return self.hold_for(key, repeat)
            nxt = self.next_round(root, lane, entry['row'], entry['request'])
            return self.apply(remove=[key], add=[nxt])
        if code == 0:
            return self.apply(remove=[key], add=[self.judging_entry(entry, 'own')])
        self.round_stop(key, entry, code, record, path, stdout)

    def round_stop(self, key, entry, code, record, path, stdout):
        item = self.waiting_item(entry, code, record, path, stdout)
        self.hold_for(key, item)

    def hold_for(self, key, item):
        self.store.update('steps', key, lambda e: e.update(status='escalated', escalation=item['id']))

    def round_dirs(self, root, lane):
        rounds = Path(root) / '_dev/farm/rounds'
        found = [rounds / lane] if (rounds / lane).is_dir() else []
        continued = [p for p in rounds.glob(f'{lane}-c*')
                     if re.fullmatch(re.escape(lane) + r'-c\d+', p.name) and p.is_dir()]
        return [str(p) for p in found + sorted(continued, key=lambda p: int(p.name.rsplit('-c', 1)[1]))]

    def review_due(self, entry):
        root, lane = Path(entry['repository']), entry['lane']
        cycle = sum(1 for directory in self.round_dirs(root, lane) for record in self.history(directory)
                    if record.get('exit_code') in (10, 11))
        if not cycle or cycle % REVIEW_PERIOD:
            return None
        for item in V.input_records(root):
            evidence = item.get('evidence') or {}
            if (item.get('type') == 'ESCALATION' and item.get('lane') == lane and isinstance(evidence, dict)
                    and evidence.get('kind') == REVIEW and evidence.get('cycle') == cycle):
                return item
        decision = (f'Lane review: lane {lane} has run {cycle} cycles (rounds that ended with open items), so read '
                    'its round records in the directories listed, look for a loop (the same point raised again, which '
                    'choice is right, whether the point or the implementation is needed at all) and record your '
                    'judgment by answering this item. Answering it starts the lane\'s next round; a lane whose open '
                    'items wait only on an act of the owner is parked with `inv NAME park --item ID --until TEXT`, '
                    'not answered.')
        return self.escalate(root, entry['row'], lane, [REVIEW, cycle], decision,
                             dict(kind=REVIEW, cycle=cycle, resume='review', round_dirs=self.round_dirs(root, lane),
                                  starts_round=True))


    @staticmethod
    def failing_tests(record):
        items = record.get('open_items')
        if not isinstance(items, list) or not items or any(
                not isinstance(i, dict) or i.get('source') != 'lane-test' for i in items):
            return None
        return frozenset(i.get('test') for i in items)

    def unchanged_repeat(self, last, before):
        failing = self.failing_tests(last)
        same = ('judged_commit', 'lane_tests_digest', 'judgments', 'answers', 'amendments_told')
        return (failing is not None and failing == self.failing_tests(before)
                and last.get('exit_code') == 10 and before.get('exit_code') == 10
                and all(last.get(k) is not None and last.get(k) == before.get(k) for k in same[:2])
                and all(last.get(k) == before.get(k) for k in same[2:])
                and not last.get('escalation_answers')
                and (last.get('rejoin') or {}).get('main') is not None
                and (last.get('rejoin') or {}).get('main') == (before.get('rejoin') or {}).get('main'))

    def repeat_item(self, entry, number):
        root, lane = entry['repository'], entry['lane']
        history = [r for r in self.history(self.round_dir(root, lane)) if r['round'] <= number]
        if len(history) < 2 or history[-1]['round'] != number or not self.unchanged_repeat(history[-1], history[-2]):
            return None
        first, second = history[-2]['round'], number
        decision = (f'Rounds {first} and {second} of lane {lane} ended with the same open items (the failing lane '
                    f'tests {", ".join(sorted(self.failing_tests(history[-1])))}) and nothing differs between them: the judged '
                    'commit, the main rejoined, the lane tests, what was answered, judged or amended. So no next round has '
                    'started. Answering this item starts the lane\'s next round; when the open items wait only on an '
                    'act of the owner, park the lane with `inv NAME park --item ID --until TEXT`, not answered.')
        return self.escalate(root, entry['row'], lane, [kept.REPEAT, first, second], decision,
                             dict(kind=kept.REPEAT, rounds=[first, second], resume='repeat', starts_round=True))

    def next_round(self, root, lane, row, request):
        if self.history(self.round_dir(root, lane)):
            return self.main_entry(root, lane, row, request, 'own')
        return self.round_entry(root, lane, row, request, [])

    def main_entry(self, root, lane, row, request, turn):
        return self.make('selected-main', [self.python, TOOLS / 'scripts/repo_policy.py', '--root', root,
                                           'selected-main'], root, lane=lane, row=row, request=request, turn=turn)

    def judging_entry(self, entry, turn):
        root, lane = entry['repository'], entry['lane']
        return self.make('check-only', ['bash', TOOLS / 'harness/farm/integrate.sh', lane, '--repo', root,
                                        '--check-only'], root, lane=lane, row=entry['row'],
                         request=entry['request'], turn=turn)

    def landing_entry(self, entry, turn):
        root, lane = entry['repository'], entry['lane']
        return self.make('landing', ['bash', TOOLS / 'harness/farm/integrate.sh', lane, '--repo', root], root,
                         lane=lane, row=entry['row'], request=entry['request'], turn=turn)

    def send_back(self, key, entry):
        step = self.main_entry(entry['repository'], entry['lane'], entry['row'], entry['request'],
                               entry['turns'][0] if entry['turns'] else None)
        return self.apply(remove=[key], add=[step])

    def on_selected_main(self, key, entry, code):
        if code != 0:
            return self.fail(key, entry, code, why='The selected main could not be read.')
        commit = self.stdout_of(key).strip().splitlines()[-1]
        nxt = self.round_entry(entry['repository'], entry['lane'], entry['row'], entry['request'],
                               ['--rejoin-main', commit])
        if entry['ctx'].get('answered'):
            nxt['ctx']['answered'] = True
        self.apply(remove=[key], add=[nxt])

    def on_check_only(self, key, entry, code):
        if code == EXIT_FETCH:
            return self.fail(key, entry, code, why='The selected main could not be read.')
        if code == 0:
            return self.apply(remove=[key], add=[self.landing_entry(entry, entry['turns'][0])])
        if code == EXIT_CANDIDATE:
            return self.send_back(key, entry)
        self.fail(key, entry, code)

    def on_landing(self, key, entry, code):
        if code == 0:
            return self.finish_lane(key, entry)
        if code == EXIT_CANDIDATE:
            return self.send_back(key, entry)
        if code == EXIT_UNMERGED:
            taken = entry.get('exit_at') or self.clock()
            return self.apply(remove=[key], add=[self.read_pr_entry(entry, taken)])
        if code == EXIT_FETCH:
            return self.fail(key, entry, code, why='The selected main could not be read.')
        if code == EXIT_PREPARATION:
            failure = f'Landing preparation failed: {self.stdout_of(key)} {tail(self.err_file(key))}'
            item = self.waiting_item(entry, code, None, None, dict(code='landing-preparation', message=shared(failure)))
            return self.hold_for(key, item)
        rows = re.findall(r'^row-material: (\S+): not removed$', self.stdout_of(key), re.M)
        if code == EXIT_UNCLOSED:
            return self.hold_follow(key, entry, code, rows)
        self.fail(key, entry, code, extra=dict(rows=rows))

    def hold_follow(self, key, entry, code, rows):
        outputs = []
        for path in (self.out(key), self.err_file(key)):
            try:
                outputs.append(path.read_bytes())
            except OSError:
                outputs.append(b'')
        step = self.follow_entry(entry['repository'], entry['lane'], entry.get('row'), entry.get('request'))
        step['exit'] = code
        step['exit_at'] = entry.get('exit_at')
        [held] = self.apply(remove=[key], add=[step])
        for path, data in zip((self.out(held), self.err_file(held)), outputs):
            path.write_bytes(data)
        landing = command_line(entry['argv'])
        why = (f"The landing step `{landing}` exited {code} after the lane's PR merged, so local main or the lane's "
               "removal was not finished and answering this item runs the follow again.")
        self.escalate_step(held, self.store.get('steps', held), code, why, extra=dict(rows=rows))

    def finish_lane(self, key, entry):
        step = self.piece('next round of a fullauto', self.fullauto_step, entry)
        self.apply(remove=[key], add=[step] if step else [],
                   delete_requests=[entry['request']] if entry.get('request') else [])

    def fullauto_step(self, entry):
        root = Path(entry['repository'])
        data = kept.load(root, entry['lane'])
        if not data:
            return None
        name = data['investigation']
        try:
            status = json.loads((root / '_dev/explore' / name / 'status.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        held = (status.get('inv') or {}).get('fullauto')
        if not isinstance(held, dict):
            return None
        return self.make('fullauto-next', [self.python, TOOLS / 'scripts/investigate.py', 'fullauto-next',
                                           '--name', name], root, lane=entry['lane'], row=entry.get('row'),
                         ctx=dict(investigation=name))

    def on_fullauto_next(self, key, entry, code):
        if code != 0:
            return self.fail(key, entry, code, why=f"The next round of fullauto after investigation "
                             f"{entry['ctx']['investigation']} was not started: {self.stdout_of(key).strip()[-400:]} "
                             f"{tail(self.err_file(key))}")
        self.apply(remove=[key])

    def read_pr_entry(self, entry, taken):
        root = entry['repository']
        return self.make('read-pr', [self.python, HERE.parent / 'farm/follow.py', 'read-pr', '--repo', root,
                                     '--lane', entry['lane']], root, lane=entry['lane'], row=entry['row'],
                         request=entry['request'], due=self.clock() + PR_READ_SECONDS, ctx=dict(taken=taken))

    def on_read_pr(self, key, entry, code):
        if code != 0:
            return self.fail(key, entry, code)
        read = json.loads(self.stdout_of(key).strip().splitlines()[-1])
        root, lane = entry['repository'], entry['lane']
        if read['state'] == 'merged':
            return self.apply(remove=[key], add=[self.follow_entry(root, lane, entry['row'], entry['request'])])
        if read['state'] == 'closed':
            request = self.request_of(entry)
            origin = self.row_origin_of(Path(root), entry['row'], (request or {}).get('worktree'))
            self.apply(remove=[key], delete_requests=[entry['request']] if entry.get('request') else [])
            if origin:
                self.notify(origin, root, f"The PR #{read['number']} of lane {lane} was closed without merging, so the lane "
                            'stays open until the row is dropped.')
            return
        taken = entry['ctx'].get('taken')
        if taken is None:
            return self.apply(remove=[key], add=[self.judging_entry(entry, 'own')])
        if self.clock() - taken < MERGE_WAIT_SECONDS:
            return self.apply(remove=[key], add=[self.read_pr_entry(entry, taken)])
        self.hold_for(key, self.unfinished_item(entry, read['number'], taken))

    def unfinished_item(self, entry, number, taken):
        lane = entry['lane']
        when = datetime.fromtimestamp(taken).astimezone().isoformat(timespec='seconds')
        text = (f"The service took the merge of PR #{number} of lane {lane} at {when} and the PR is still open, so "
                'answer this item to judge the lane again and ask for its merge again, or drop the row.')
        return self.escalate(entry['repository'], entry['row'], lane, [MERGE_UNFINISHED, number, taken], text,
                             dict(kind=MERGE_UNFINISHED, number=number, taken=taken), request=self.request_of(entry))

    def on_follow_main(self, key, entry, code):
        self.follow_ended[entry['repository']] = self.clock()
        if code == EXIT_BUSY and not entry.get('lane'):
            return self.apply(remove=[key])
        if code != EXIT_BUSY:
            self.piece(f'findings of entry {key}', self.read_findings, key, entry)
        if code == 0:
            return self.finish_lane(key, entry)
        rows = re.findall(r'^row-material: (\S+): not removed$', self.stdout_of(key), re.M)
        self.fail(key, entry, code, extra=dict(rows=rows))


    def findings_items(self, root):
        return [i for i in V.input_records(Path(root)) if i.get('type') == 'ESCALATION'
                and isinstance(i.get('evidence'), dict) and i['evidence'].get('kind') == FINDINGS]

    def findings_state(self, root):
        items = self.findings_items(root)
        if not items:
            return 'none', None
        newest = max(items, key=lambda i: (datetime.fromisoformat(i['created_at']).timestamp()
                                           if i.get('created_at') else 0.0))
        status = newest.get('status', 'pending')
        return ('none' if status == 'withdrawn' else status), newest

    def read_findings(self, key, entry):
        try:
            text = self.out(key).read_text(errors='replace')
        except OSError:
            return
        root = entry['repository']
        lines = sorted(shared([line for line in text.splitlines() if line.startswith(FINDING_PREFIX)]))
        state, item = self.findings_state(root)
        held = sorted((item or {}).get('evidence', {}).get('findings') or [])
        if state == 'pending':
            if lines == held:
                return
            V.withdraw_input(Path(root), item['id'], 'a later follow of main found '
                             + ('other findings' if lines else 'nothing'))
            if lines:
                self.findings_item(root, lines)
        elif state == 'answered':
            if lines and lines != held:
                self.findings_item(root, lines)
        elif lines:
            self.findings_item(root, lines)

    def findings_item(self, root, lines):
        command = command_line(['python3', TOOLS / 'harness/farm/follow.py', 'check', '--repo', root])
        text = (f"The check after a follow of main in {root} found what a landing left behind, so run it again "
                f"with `{command}`.\n" + '\n'.join(f"- {line}" for line in lines))
        return self.escalate(root, None, None, [FINDINGS, lines], text,
                             dict(kind=FINDINGS, findings=lines, command=command))

    def on_row_material(self, key, entry, code):
        if code == 0:
            return self.apply(remove=[key])
        self.fail(key, entry, code)

    def on_deliver(self, key, entry, code):
        ctx = entry['ctx']
        text = self.stdout_of(key)
        if code != 0 and not self.recorded_answer(text):
            item = self.escalate(entry['repository'], entry['row'], entry['lane'],
                                 ['answer-refused', ctx['question_key'], ctx['answer']],
                                 f"deliver.py refused the answer to the item below, so answer it again.\nItem: {ctx['decision']}",
                                 dict(exit_code=code, resume=12, answered=ctx['item'], starts_round=True,
                                      stdout=tail(self.out(key)),
                                      stderr=tail(self.err_file(key)), record=ctx['record']))
            return self.hold_for(key, item)
        nxt = self.round_entry(entry['repository'], entry['lane'], entry['row'], entry['request'], ['--resume'])
        nxt['ctx']['answered'] = True
        self.apply(remove=[key], add=[nxt])

    @staticmethod
    def recorded_answer(text):
        try:
            failure = json.loads(text).get('error') or {}
        except (ValueError, AttributeError):
            return False
        record = failure.get('answer_record')
        return failure.get('code') == 'delivery_unconfirmed' and bool(record) and Path(record).expanduser().is_file()


    def watched_rounds(self):
        return sorted({(e['repository'], e['lane'], e.get('row') or '') for _, e in self.store.all('steps')
                       if e['name'] == 'round' and (e['status'] == 'started'
                                                    or e['status'] == 'escalated' and e.get('exit') is None)})

    def watch_workers(self):
        for key, held in self.store.all('workers'):
            if held['kind'] != 'send':
                self.piece(f"item {held['item']}", self.review_worker_item, key, held)
        for root, lane, row in self.watched_rounds():
            self.piece(f'workers of lane {lane}', self.read_workers, root, lane, row)
        self.piece('texts to workers', self.start_sends)
        self.board_tick()

    def hold_worker_items(self, root):
        for item in V.input_records(root):
            if item.get('status') == 'pending' and self.items_evidence(item).get('kind') in WORKER_ITEMS:
                self.hold_worker_item(root, item)

    def hold_worker_item(self, root, item):
        if any(held['item'] == item['id'] for _, held in self.store.all('workers')):
            return
        evidence = item['evidence']
        self.store.add('workers', dict(kind='rest' if evidence['kind'] == WORKER_REST else 'text', repository=str(root),
                                       run=os.path.expanduser(evidence['run']), attempt=evidence['attempt'],
                                       episode=evidence.get('episode'), item=item['id']))

    def review_worker_item(self, key, held):
        root = Path(held['repository'])
        item = self.item(root, held['item'])
        if item is None or item.get('status') != 'pending':
            return self.store.delete('workers', key)
        reason = R.wait_ended(held['run'], held['attempt'])
        if reason is None and held['kind'] == 'rest':
            state, _ = R.stored_state(Path(held['run']), R.read_json(Path(held['run']) / 'ledger.json')['run_id'])
            rest = state['workers'].get(held['attempt'], {}).get('rest') or {}
            if rest.get('episode') != held['episode']:
                reason = 'the worker went on'
        if reason:
            V.withdraw_input(root, item['id'], reason)
            self.store.delete('workers', key)

    def read_workers(self, root, lane, row):
        record = R.latest_round(self.round_dir(root, lane))
        if not record or 'exit_code' in record:
            return
        run = Path(record['paths']['directory'])
        ledger = R.read_json(run / 'ledger.json')
        if not ledger:
            return
        state, _ = R.stored_state(run, ledger['run_id'])
        workers = {e['attempt_id']: e for e in ledger['created'] if e.get('role') in ('writer', 'reviewer')}
        self.piece(f'board participants of lane {lane}', self.board_workers, root, lane,
                   [dict(round=record['round'], role=entry['role'], name=entry.get('name'))
                    for attempt, entry in workers.items() if not R.wait_ended(run, attempt)])
        for attempt, entry in workers.items():
            rest = state['workers'].get(attempt, {}).get('rest')
            if rest and not R.wait_ended(run, attempt):
                worker = dict(repository=root, lane=lane, row=row, run=str(run), attempt=attempt,
                              round=record['round'], role=entry['role'], pane=entry.get('pane_id'))
                self.tell_rest(worker, rest, state['workers'][attempt].get('follow'))
        for path in sorted((run / 'failed-texts').glob('*.json')):
            failed = R.read_json(path)
            attempt = failed['attempt_id']
            if attempt in workers and not R.wait_ended(run, attempt):
                worker = dict(repository=root, lane=lane, row=row, run=str(run), attempt=attempt,
                              round=record['round'], role=failed['role'], pane=workers[attempt].get('pane_id'))
                self.tell_texts(worker, path.stem, failed['texts'])
            path.rename(path.with_suffix('.told'))

    def tell_rest(self, worker, rest, follow=None):
        for _, held in self.store.all('workers'):
            if (held['run'], held['attempt']) != (worker['run'], worker['attempt']):
                continue
            if (held['kind'] == 'rest' and held['episode'] == rest['episode']
                    or held['kind'] == 'send' and held['source'] == 'rest'):
                return
        if not self.rest_to_raise(worker, rest, follow):
            return
        if rest['status'] != 'blocked' and self.board_lane_agent(worker['repository'], worker['lane'],
                                                                 worker.get('row')):
            return self.board_rest(worker, rest, False)
        status = 'unreadable (herdr could not show it)' if rest['status'] == 'unreadable' else rest['status']
        text = (f"The {worker['role']} of round {worker['round']} of lane {worker['lane']} rests, as it has not been "
                f"seen working for 10 s and the round has accepted no report of it, so answer this item to send an "
                f"answer to this same worker or leave it to be withdrawn when the worker goes on."
                f"\nPane: {worker['pane']}\nStatus: {status}"
                + (f"\nScreen: saved at {rest['screen']}" if rest.get('screen') else '\nScreen: could not be read')
                + (f"\nLast status line: {rest['line']}" if rest.get('line') else ''))
        item = self.escalate(worker['repository'], worker['row'], worker['lane'],
                             [WORKER_REST, worker['round'], worker['attempt'], rest['episode']], text,
                             dict(self.worker_evidence(worker, WORKER_REST), episode=rest['episode'],
                                  status=rest['status'], screen=rest.get('screen'), line=rest.get('line')))
        self.hold_worker_item(worker['repository'], item)

    def rest_to_raise(self, worker, rest, follow):
        judged = (follow or {}).get('judged') or {}
        if judged.get('episode') == rest['episode']:
            return judged['raise']
        answered = (follow or {}).get('answered') or {}
        if answered.get('pending'):
            since, line = answered['at'], answered.get('line')
        elif judged:
            since, line = judged['rest_at'], judged['line']
        else:
            return True
        herdr = dict(ledger=str(Path(worker['run']) / 'ledger.json'), attempt_id=worker['attempt'])
        try:
            calls = _turn.calls_since(herdr, since)
            ended = calls is False and _turn.turn_failure(
                herdr, (_turn.session_of(_turn.entry_of(herdr)) or {}).get('agent')) is None
        except Exception:
            calls, ended = None, False
        if rest.get('line') != line:
            outcome, raised = 'stopped anew', True
        elif calls is None or calls:
            outcome, raised = 'resumed', True
        elif ended:
            outcome, raised = 'replied only', rest['status'] == 'blocked'
        else:
            outcome, raised = None, True
        record = dict(episode=rest['episode'], outcome=outcome, line=rest.get('line'),
                      rest_at=rest.get('at') or self.clock(), **{'raise': raised})

        def keep(held):
            held['judged'] = record
            if held.get('answered'):
                held['answered']['pending'] = False

        R.change_follow(worker['run'], worker['attempt'], keep)
        return raised

    def tell_texts(self, worker, source, texts):
        text = (f"Text for the {worker['role']} of round {worker['round']} of lane {worker['lane']}, pane "
                f"{worker['pane']}, failed to be delivered, so answer this item to send an answer to this same "
                "worker, or leave it if the text has arrived.")
        for failed in texts:
            arrived = 'nothing sent' if failed['nothing_sent'] else 'may have arrived'
            text += f"\n\nReason: {failed['reason']}\nSent: {arrived}\nText:\n{failed['text']}"
        item = self.escalate(worker['repository'], worker['row'], worker['lane'],
                             [WORKER_TEXT, worker['round'], worker['attempt'], source], text,
                             dict(self.worker_evidence(worker, WORKER_TEXT), texts=texts))
        self.hold_worker_item(worker['repository'], item)

    @staticmethod
    def worker_evidence(worker, kind):
        return dict(kind=kind, run=worker['run'], attempt=worker['attempt'], round=worker['round'],
                    role=worker['role'], pane=worker['pane'])

    def answer_worker(self, root, item, evidence, words):
        held = [(k, r) for k, r in self.store.all('workers') if r['item'] == item['id']]
        if any(r['kind'] == 'send' for _, r in held):
            return
        send = dict(kind='send', repository=str(root), lane=item.get('lane'), row=(item.get('rows') or [None])[0],
                    run=os.path.expanduser(evidence['run']), attempt=evidence['attempt'], round=evidence['round'],
                    role=evidence['role'], pane=evidence['pane'], item=item['id'], words=words, step=None,
                    source='rest' if evidence['kind'] == WORKER_REST else 'text',
                    rest=dict(line=evidence.get('line')) if evidence['kind'] == WORKER_REST else None)
        with self.store.transaction():
            for key, _ in held:
                self.store.delete('workers', key)
            self.store.add('workers', send)
        self.start_sends()

    def start_sends(self):
        busy = set()
        for key, send in self.store.all('workers'):
            if send['kind'] != 'send':
                continue
            worker = (send['run'], send['attempt'])
            if send['step'] is not None:
                if self.store.get('steps', send['step']) is None:
                    self.tell_not_sent(send, "the lane's steps were stopped")
                    self.store.delete('workers', key)
                else:
                    busy.add(worker)
                continue
            if worker in busy:
                continue
            busy.add(worker)
            argv = [self.python, TOOLS / 'harness/workers/scripts/deliver.py', '--target', send['pane'],
                    '--created-file', Path(send['run']) / 'ledger.json', '--attempt-id', send['attempt'],
                    '--while-waited', f"--text={send['words']}"]
            step = self.make('send-text', argv, send['repository'], lane=send['lane'], row=send['row'],
                             ctx=dict(send=key))
            with self.store.transaction():
                added = self.apply(add=[step])[0]
                self.store.update('workers', key, lambda r, s=added, at=self.clock(): r.update(step=s, began=at))

    def tell_not_sent(self, send, why):
        item = self.item(Path(send['repository']), send['item'])
        origin = self.origin_of_item(item) if item else None
        if origin:
            self.notify(origin, send['repository'],
                        f"The answer to item {send['item']} was not sent to the {send['role']} because {why}.")

    def on_send_text(self, key, entry, code):
        send = self.store.get('workers', entry['ctx']['send'])
        if send is None:
            return self.apply(remove=[key])
        if send['source'] == 'board' and send.get('recipient'):
            B.Notices(self.directory).touch(send['recipient'])
        if code == 0 and send.get('run'):
            self.piece('the record of the text sent to a worker', R.note_text, send['run'], send['attempt'],
                       self.clock(), send.get('began') or self.clock(), send.get('rest'))
        if code != 0 and send['source'] == 'board':
            self.store.delete('workers', entry['ctx']['send'])
            self.apply(remove=[key])
            return self.start_sends()
        if code != 0:
            error = self.round_stdout(key).get('error') if code is not None else None
            error = error or dict(code='failed', message=(f'deliver.py exited {code}' if code is not None
                                                          else 'deliver.py ended without an exit status'))
            reason = f"{error.get('code')}: {error.get('message')}"
            nothing = error.get('nothing_sent') is True
            if error.get('code') == 'wait_ended' or R.wait_ended(send['run'], send['attempt']):
                self.tell_not_sent(send, reason if nothing else f'{reason}, and part of it may have arrived')
            else:
                self.tell_texts({k: send[k] for k in ('repository', 'lane', 'row', 'run', 'attempt', 'round',
                                                      'role', 'pane')}, f"answer:{send['item']}",
                                [dict(text=send['words'], reason=reason, nothing_sent=nothing)])
        if send['source'] == 'rest' and Path(send['run'], 'ledger.json').exists():
            R.restart_rest(send['run'], send['attempt'])
        self.store.delete('workers', entry['ctx']['send'])
        self.apply(remove=[key])
        self.start_sends()


    def lane_gone(self, entry):
        keys = [k for k, e in self.store.all('steps') if e['repository'] == entry['repository']
                and e.get('lane') == entry.get('lane') and not kept_after_close(e)]
        requests = [k for k, r in self.store.all('requests')
                    if r.get('repository') == entry['repository'] and r.get('lane') == entry.get('lane')
                    and r.get('kind') == 'adopt']
        self.apply(remove=keys, delete_requests=requests)

    def dropped(self, root, row) -> bool:
        if not row:
            return False
        record = next((r for r in records.current_rows(Path(root)) if r['id'] == row), None)
        if record is None or record.get('status') != 'dropped' or records.ended_into(record):
            return False
        if not self.drop_held(root, row):
            self.piece(f'drop of {row}', self.serve_drop, root, record,
                       on_error=lambda text: self.drop_raised(root, record, text))
        return True

    def drop_held(self, root, row) -> bool:
        return any(e['repository'] == str(root) and e.get('row') == row and e['name'] == 'row-material'
                   for _, e in self.store.all('steps'))

    def check_held(self):
        held = {(e['repository'], e.get('row'), e.get('lane')) for _, e in self.store.all('steps')}
        held |= {(r['repository'], r.get('row'), r.get('lane')) for _, r in self.store.all('requests')
                 if r.get('kind') == 'adopt' and r.get('taken')}
        for root, row, lane in sorted(held, key=lambda h: tuple(map(str, h))):
            def check(root=root, row=row, lane=lane):
                if self.dropped(root, row):
                    return
                if lane and self.lane_closed(dict(repository=root, lane=lane)):
                    self.lane_gone(dict(repository=root, lane=lane))
            self.piece(f'held lane {lane} of row {row}', check)


    def read_drops(self, where):
        root, directory = where
        seen = self.drops_seen.setdefault(directory, set())
        try:
            paths = sorted(Path(directory).glob('*.json'))
        except OSError as error:
            return self.fault_drops(directory, error)
        for path in paths:
            if path.name in seen:
                continue
            seen.add(path.name)
            try:
                record = json.loads(path.read_text())
            except (OSError, ValueError) as error:
                self.fault_file(path, error)
                continue
            if (isinstance(record, dict) and record.get('status') == 'dropped'
                    and not records.ended_into(record)
                    and not self.drop_held(root, record.get('id'))):
                self.piece(f'drop of {record.get("id")}', self.serve_drop, root, record,
                           on_error=lambda text, r=record, rt=root: self.drop_raised(rt, r, text))

    def fault_drops(self, directory, error):
        self.err(f'farm: the drop record directory {directory} cannot be created, watched or read: {error}')
        self.fault(str(directory), 'drops', str(error))

    def fault_file(self, path, error):
        self.err(f'farm: drop record {path} cannot be read: {error}')
        self.fault(str(path), 'drop-record', str(error))

    def serve_drop(self, root, record):
        row = record['id']
        entries = [(k, e) for k, e in self.store.all('steps') if e['repository'] == root
                   and (e.get('row') == row)]
        requests = [(k, r) for k, r in self.store.all('requests') if r.get('repository') == root
                    and r.get('kind') == 'adopt' and r.get('row') == row]
        stops, turns, unknown = [], [], []
        for key, entry in entries:
            held = self.procs.get(key)
            stop = (f"{entry['pid']}:{entry['start']}" if entry.get('pid') and entry.get('start')
                    else f'{held[0].pid}:{held[1]}' if held and held[1] else None)
            if stop:
                stops.append(stop)
                turns.extend(entry['turns'])
            if (entry['status'] != 'waiting' and entry.get('exit') is None and entry.get('pid') is None
                    and key not in self.procs):
                unknown.append(f"{entry['name']}: {command_line(entry['argv'])}")
        argv = [self.python, TOOLS / 'harness/farm/row_material.py', 'remove', '--repo', root, '--row', row]
        for stop in stops:
            argv += ['--stop', stop]
        step = self.make('row-material', argv, root, row=row, ctx=dict(drop=record.get('reason', '')))
        step['turns'] = sorted(set(turns))
        self.apply(remove=[k for k, _ in entries], add=[step], delete_requests=[k for k, _ in requests])
        origin = self.row_origin(record) if record.get('session') else None
        if origin:
            text = f'Row {row} is dropped, its steps are stopped and its material is being removed.'
            if unknown:
                text += '\nSteps taken over without an id, which may still be running: ' + '; '.join(unknown)
            self.notify(origin, root, text)

    def drop_raised(self, root, record, text):
        self.escalate(root, record['id'], None, ['drop-failed', record['id']],
                             f"Serving the drop of row {record['id']} raised, so answer this item to serve it again."
                             f"\nError:\n{text[-CAP:]}",
                             dict(kind='drop-failed', resume='drop', record=record))


    def serve_answer(self, key, request):
        root = Path(request['repository'])
        item = self.item(root, request['id'])
        taken = request.get('taken')
        if item is None or item.get('type') not in ('ESCALATION', 'LANDED'):
            return self.store.delete('requests', key)
        if item.get('status') == 'answered' and not taken:
            self.store.delete('requests', key)
            if not self.board_correct(root, item, request['text'], request.get('author')):
                origin = self.origin_of_item(item)
                if origin:
                    self.notify(origin, str(root), f"The answer to item {item['id']} was refused: it is answered, "
                                'and its thread is closed or has no record of it.')
            return None
        if not taken:
            earlier = [k for k, r in self.store.all('requests') if k < key and r.get('kind') == 'answer'
                       and r.get('id') == request['id']]
            if item.get('status') != 'pending' or earlier:
                why = {'pending': 'already being answered', 'withdrawn': 'withdrawn'}.get(item.get('status'), 'answered')
                return self.refuse_answer(key, item, root, f'it is {why}')
            self.store.update('requests', key, lambda r: r.update(taken=True))
        if item.get('status') == 'pending':
            with V.queue_lock(root):
                testing = kept.holds_answer(root, item)
            if testing:
                return self.refuse_answer(key, item, root,
                                          'a run of the lane tests goes on, so answer when the run has ended')
            author = Path(root) / RUNTIME / 'answers' / f"{item['id']}.author"
            if request.get('author'):
                V.atomic_write(author, request['author'])
            else:
                author.unlink(missing_ok=True)
            try:
                self.record_answer(root, item, request['text'])
            except V.V3Error:
                if self.item(root, request['id']).get('status') != 'withdrawn':
                    raise
            item = self.item(root, request['id'])
        if item.get('status') == 'withdrawn':
            return self.refuse_answer(key, item, root, 'it is withdrawn')
        self.end_kept_item(root, item)
        self.resume(root, item)
        self.store.delete('requests', key)

    def refuse_answer(self, key, item, root, why):
        origin = self.origin_of_item(item)
        self.store.delete('requests', key)
        if origin:
            self.notify(origin, str(root), f"The answer to item {item['id']} was refused because {why}.")

    def end_kept_item(self, root, item):
        if not item.get('lane'):
            return
        with kept.locked(root, item['lane']) as current:
            if current and item['id'] in current['items']:
                current['items'][item['id']]['state'] = 'ended'

    def answer_raised(self, key, request, text):
        root = Path(request['repository'])
        item = self.item(root, request['id'])
        if item is None or item.get('status') == 'pending':
            return self.refuse(key, request, text)
        self.escalate(root, (item.get('rows') or [None])[0], item.get('lane'), ['answer-raised', item['id']],
                      f"Serving the answer to item {item['id']} raised after it was recorded, so answer this item "
                      f"to resume the lane from the answer already recorded.\nError:\n{text[-CAP:]}",
                      dict(kind='answer-raised', resume='answered', answered=item['id']))
        self.store.delete('requests', key)

    def words(self, root, item):
        path = Path(root) / RUNTIME / 'answers' / f"{item['id']}.txt"
        try:
            words = path.read_text()
        except OSError:
            return item['answer']
        return words if shared(words) == item['answer'] else item['answer']

    def record_answer(self, root, item, words):
        V.atomic_write(Path(root) / RUNTIME / 'answers' / f"{item['id']}.txt", words)
        V.resolve_input(root, item['id'], shared(words))

    def judgments(self, root, lane):
        return Path(root) / RUNTIME / REVIEWS / f'{lane}.json'

    def record_judgment(self, root, lane, record, field='judgments'):
        path = self.judgments(root, lane)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                data = json.loads(path.read_text())
            except FileNotFoundError:
                data = dict(lane=lane, judgments=[])
            data.setdefault(field, []).append(record)
            V.atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2) + '\n')

    def brief_answer(self, root, lane, item, account, words):
        self.record_judgment(root, lane, dict(item=item['id'], account=account, answer=words,
                                              recorded_at=datetime.now().astimezone().isoformat()), 'answers')

    def resume(self, root, item):
        evidence = item.get('evidence') if isinstance(item.get('evidence'), dict) else {}
        lane = item.get('lane')
        row = (item.get('rows') or [None])[0]
        words = self.words(root, item)
        kind, resume = evidence.get('kind'), evidence.get('resume')
        if kind in WORKER_ITEMS or kind in (BOARD_UP, BOARD_UP_MAIN) and evidence.get('attempt'):
            return self.answer_worker(root, item, evidence, words)
        if kind in (FINDINGS, BOARD_UP, BOARD_UP_MAIN):
            return None
        held = next(((k, r) for k, r in self.store.all('requests') if r.get('repository') == str(root)
                     and r.get('kind') == 'adopt' and r.get('lane') == lane and lane), None)
        if kind == REVIEW and lane:
            if not any(e.get('item') == item['id'] for e in self.read_review(root, lane).get('judgments', [])):
                self.record_judgment(root, lane, dict(item=item['id'], cycle=evidence.get('cycle'), judgment=words,
                                                      recorded_at=datetime.now().astimezone().isoformat()))
        entry = next(((k, e) for k, e in self.store.all('steps') if e.get('escalation') == item['id']), None)
        if kind == 'drop-failed':
            return self.serve_drop(str(root), evidence['record'])
        if kind == 'answer-raised':
            answered = self.item(root, evidence['answered'])
            return self.resume(root, answered) if answered else None
        if entry and (kind in ('step-failed', LANE_START) or resume in ('step', 'handling-raised')):
            key, e = entry
            if e['name'] != 'row-material':
                if self.dropped(str(root), e.get('row')):
                    return self.apply(remove=[key]) if self.store.get('steps', key) else None
                if not kept_after_close(e) and self.lane_closed(e):
                    return self.lane_gone(e)
            return self.rerun(key, e, item, resume)
        if entry and kind == MERGE_UNFINISHED:
            key, e = entry
            if self.dropped(str(root), e.get('row')):
                return self.apply(remove=[key]) if self.store.get('steps', key) else None
            if self.lane_closed(e):
                return self.lane_gone(e)
            return self.apply(remove=[key], add=[self.judging_entry(e, 'own')])
        old_key = entry[0] if entry else None
        if self.lane_closed(dict(repository=str(root), lane=lane)):
            self.lane_gone(dict(repository=str(root), lane=lane))
            return self.apply(remove=[old_key] if old_key and self.store.get('steps', old_key) else [])
        dropped = row is not None and self.row_status(root, row) == 'dropped'
        if held is None or dropped:
            return
        hkey = held[0]
        parked = self.parked_besides(root, lane, item['id'])
        if parked:
            if entry and self.store.get('steps', entry[0]):
                self.store.update('steps', entry[0], lambda e: e.update(escalation=parked))
            return
        flags = []
        if kind in LANE_STOPS:
            flags = self.after_lane_stop(root, lane, item, words)
        elif resume == 12:
            record = (self.history(self.round_dir(root, lane)) or [{}])[-1]
            if self.asked_before_reboot(record):
                self.brief_answer(root, lane, item, f"Round {record['round']} crossed a reboot at stage "
                                  f"{record['stage']} while its worker's question was open: {item['decision']}", words)
            elif not self.asking_choice(record):
                self.brief_answer(root, lane, item, item['decision'], words)
                flags = ['--resume']
            else:
                return self.deliver(root, lane, row, hkey, item, record, words, old_key)
        elif resume == RESUME_ROUND:
            flags = ['--resume']
        elif kind != REVIEW:
            self.brief_answer(root, lane, item, item.get('decision', ''), words)
        nxt = (self.round_entry(root, lane, row, hkey, flags) if flags
               else self.next_round(root, lane, row, hkey))
        nxt['ctx']['answered'] = True
        self.apply(remove=[old_key] if old_key else [], add=[nxt])

    def parked_besides(self, root, lane, identity):
        data = kept.load(root, lane) if lane else None
        for other, record in ((data or {}).get('items') or {}).items():
            if other != identity and record.get('parked') and record.get('state') not in ('ended', 'main'):
                found = self.item(root, other)
                if found and found.get('status') == 'pending':
                    return other
        return None

    def after_lane_stop(self, root, lane, item, words):
        kind = self.items_evidence(item).get('kind')
        self.brief_answer(root, lane, item, item.get('decision', ''), words)
        if kind != kept.CORRECTION:
            return ['--go-on']
        data = kept.load(root, lane)
        with kept.locked(root, lane) as current:
            current['stop'] = 'none'
        record = (self.history(self.round_dir(root, lane)) or [{}])[-1]
        amended = len(data['amendments']) > data['correction']['amendments']
        return ['--go-on'] if amended or record.get('exit_code') == 0 else []

    def read_review(self, root, lane):
        try:
            return json.loads(self.judgments(root, lane).read_text())
        except FileNotFoundError:
            return dict(lane=lane, judgments=[])

    def asking_choice(self, record):
        asking = next(record[role] for role in record['roles']
                      if record[role].get('attempt_id') == record['question']['attempt_id'])
        return all(asking.get(key) for key in ('provider', 'model', 'effort'))

    def asked_before_reboot(self, record):
        import _reports as P
        ledger = json.loads(Path(record['paths']['ledger']).read_text())
        return any(P.predates_reboot(worker) for worker in ledger['created']
                   if worker.get('attempt_id') == record['question']['attempt_id'])

    def deliver(self, root, lane, row, hkey, item, record, words, old_key):
        question = record['question']
        ledger = Path(record['paths']['ledger'])
        saved = json.loads(ledger.read_text())
        worker = next(e for e in saved['created'] if e['attempt_id'] == question['attempt_id'])
        argv = [self.python, TOOLS / 'harness/workers/scripts/deliver.py', '--target', worker['name'], '--created-file',
                ledger, '--attempt-id', question['attempt_id'], '--resolve-key', question['question_key'], '--text', words]
        step = self.make('deliver', argv, root, lane=lane, row=row, request=hkey,
                         ctx=dict(answered=True, item=item['id'], question_key=question['question_key'], answer=item.get('answer', ''),
                                  decision=item.get('decision', ''), record=str(ledger)))
        self.apply(remove=[old_key] if old_key else [], add=[step])

    def rerun(self, key, entry, item, resume):
        evidence = self.items_evidence(item)
        code = entry.get('exit')
        if code is None:
            lines = [re.fullmatch(r'step-launch: exit (-?\d+)', t) for t in tail(self.err_file(key), 1 << 20).splitlines()]
            lines = [m for m in lines if m]
            code = int(lines[-1].group(1)) if lines else None
        if code is not None and (resume == 'handling-raised' or evidence.get('exit_code') is None):
            self.store.update('steps', key, lambda e: e.update(status='started', escalation=None, exit=code))
            entry = self.store.get('steps', key)
            if entry['turns']:
                entry['turns'] = ['own']
            return self.piece(f'exit of entry {key}', self.act, key, entry, code,
                              on_error=lambda text: self.entry_raised(key, text))
        if entry['name'] == 'round':
            self.brief_answer(entry['repository'], entry['lane'], item, item.get('decision', ''),
                              self.words(entry['repository'], item))
            nxt = self.next_round(entry['repository'], entry['lane'], entry['row'], entry.get('request'))
            nxt['ctx']['answered'] = True
            return self.apply(remove=[key], add=[nxt])
        again = dict(entry)
        for field in ('status', 'exit', 'exit_at', 'pid', 'start', 'escalation', 'launched_at'):
            again.pop(field, None)
        again.update(status='waiting', exit=None, pid=None, start=None, turns=[])
        again['turn'] = 'own' if entry.get('turns') and entry['name'] != 'row-material' else None
        again['ctx'] = dict({k: v for k, v in entry['ctx'].items() if k != 'then_rows'}, rerun=True)
        if entry['name'] in ROUND_STEPS:
            again['ctx']['answered'] = True
        rows = evidence.get('rows') or []
        if rows:
            again['ctx']['then_rows'] = rows
        return self.apply(remove=[key], add=[again])

    def row_material_entry(self, root, rows):
        row, rest = rows[0], rows[1:]
        return self.make('row-material', [self.python, TOOLS / 'harness/farm/row_material.py', 'remove', '--repo',
                                          root, '--row', row], root, row=row,
                         ctx=dict(then_rows=rest) if rest else None)

    @staticmethod
    def items_evidence(item):
        return item.get('evidence') if isinstance(item.get('evidence'), dict) else {}


def _load_home(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location('farm_home', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
