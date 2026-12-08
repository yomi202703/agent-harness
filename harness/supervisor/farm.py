"""The farm, run by the Supervisor (docs/specs/farm-rebuild.md).

One thread with its own kqueue and its own registry connection. Every step the
farm runs is a child process of `step_launch.py`, in a session and process group
of its own, whose entry in the registry's `steps` table holds what the Supervisor
knows of it; the requests handed to the Supervisor are rows of the `requests`
table. A lane is read from its records; of the farm's work the Supervisor keeps
only the lanes it opened (the adoption request that opened a lane stays, unfinished,
until the lane is closed, its row dropped or its PR read closed), which step each
is running or waits to run, and the requests handed over to it.

While a lane's round runs, the farm reads the run state of its workers
(docs/specs/worker-alive.md): it raises one ESCALATION for a worker that rests
and for the texts that failed to reach one, withdraws it when the worker goes on
or the round's wait for it ends, and sends an answer to that same worker as a
`send-text` step. What it holds of these is the registry's `workers` table.

It also runs the steps that carry an investigation (docs/specs/spec-form.md) and
the items of a lane with a kept agent (docs/specs/keep-investigate.md):
`investigate-watch` (the messages of an investigation to its agent,
docs/specs/notice-route.md), `investigate-opened` (the message that its lane is
open, recorded for the watcher to send), `kept-item` (one item for the kept
agent) and `investigate-stop` (the removal of an investigation given up). They
take no turn, and one left without an exit status, as by a reboot, is started
again. A Supervisor that starts runs a watcher for each investigation of its
repositories whose review runs or that has a message not ended.
`investigate-merge` (the merge of one investigation into another) and
`investigate-send` (an investigate agent's text to a lane's workers) carry the
owner's `/inv merge` and `/inv send lane` (docs/specs/inv-toolkit.md items 7
and 8); they take no turn either and are not started again.

A finished lane is taken from its round to main (docs/specs/automerge.md item
3): `check-only` judges it, `landing` has the farm merge its PR, `read-pr` waits
for a merge the service took and does not show yet (ctx `taken`, the time of the
landing step's exit), and `follow-main` follows a merge found there. Every new
round of a lane with a round on record starts after a `selected-main` step, in a
turn of its own or in that of the step that found a conflict, and is given the
commit it printed.

Entry fields: repository, lane, row, request, name, argv, cwd, status
('waiting', 'started', 'escalated'), turns (the turns of the repository the entry
belongs to: its own key for the first step of a turn), due, ctx, pid, start, exit,
exit_at (the time of the exit, as `step_launch.py` wrote it),
escalation (the id of the ESCALATION item that holds it).
"""
from __future__ import annotations

import errno
import fcntl
import hashlib
import json
import os
import re
import select
import shlex
import socket
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import store as registry_store

HERE = Path(__file__).resolve().parent
LANE_REFS = 'refs/heads/lane/'  # open_lane.py LANE_REF_PREFIX
ROOT = HERE.parents[1]
for _path in (ROOT / 'scripts', ROOT / 'harness/workers/scripts', ROOT):
    sys.path.insert(0, str(_path))
sys.path.append(str(ROOT / 'harness/farm'))
import kept  # noqa: E402
import records  # noqa: E402
import todo_v3 as V  # noqa: E402
import _run_state as R  # noqa: E402

TOOLS = ROOT
RUNTIME = Path('_dev/farm/controller')
REVIEWS = 'reviews'
REVIEW = 'lane-review'
REVIEW_PERIOD = 3
LANE_START = 'lane-start'
PR_READ_SECONDS = 60
MERGE_WAIT_SECONDS = 600  # how long a merge the service took may stay unfinished
# The item of a merge the service has not finished; its answer judges the lane again.
MERGE_UNFINISHED = 'merge-unfinished'
# The steps of a lane that, ending when the lane is closed, are not acted on
# (but for those `kept_after_close` keeps).
LANE_STEPS = ('round', 'deliver', 'check-only', 'landing', 'read-pr', 'follow-main', 'selected-main')
CAP = 1024  # the bytes of a step's output an ESCALATION carries (`_common.STDOUT_CAP`)
EXIT_CANDIDATE, EXIT_FETCH, EXIT_UNMERGED, EXIT_PREPARATION = 5, 8, 9, 10
CARRIERS = ('investigate-watch', 'investigate-opened', 'kept-item', 'investigate-stop')
CARRIER_RESTART_SECONDS = 15
# The steps whose answer, when one failed, starts a round of the lane.
ROUND_STEPS = ('round', 'deliver', 'selected-main')
LANE_STOPS = (kept.TESTS, kept.LOOK, kept.CORRECTION)
# The items of a live worker: it rests, or texts for it failed (worker-alive).
WORKER_REST, WORKER_TEXT = 'worker-rest', 'worker-text'
WORKER_ITEMS = (WORKER_REST, WORKER_TEXT)
WORKER_POLL_SECONDS = 2
# The follow of main without a lane, started for each repository this long
# after its last `follow-main` step ended (docs/specs/landing-guard.md item 6).
FOLLOW_PERIOD_SECONDS = 600
EXIT_BUSY, EXIT_UNCLOSED = 4, 6
# The item of what the check after a follow found (docs/specs/landing-guard.md item 8).
FINDINGS = 'follow-findings'
FINDING_PREFIX = 'finding: '  # follow.py FINDING


def kept_after_close(entry) -> bool:
    """A step kept for a closed lane (item 5): the drop's `row_material.py` step,
    and a landing step or main follow that can go on after it closed the lane:
    one started or escalated, and its rerun of item 10. A first run still
    waiting starts no step for a lane already closed (items 5 and 7)."""
    if entry['name'] == 'row-material':
        return True
    return entry['name'] in ('landing', 'follow-main') and (
        entry['status'] != 'waiting' or bool(entry['ctx'].get('rerun')))


def step_env():
    """serve's environment with HERDR_ENV=1: the herdr scripts the steps run (round.py,
    spawn.py, cleanup.py, deliver.py) refuse without it, and the controller's steps
    carried it from the herdr pane that asked for the pass; serve's own START_ENV
    names no HERDR_ENV, so it is set for the steps alone."""
    return dict(os.environ, HERDR_ENV='1')


def shared(value):
    """Keep machine home paths out of the committed input queue."""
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


class Fatal(BaseException):
    """A refusal or ESCALATION that could not be written: it ends `serve` (item 5),
    passing through every piece, which catch `Exception` only."""


class Farm:
    def __init__(self, directory, checkout, *, notify, enroll, submit, fault, precise_start, row_origin,
                 identify=None, kept_main=None, python=sys.executable):
        self.directory = Path(directory)
        # None: a run with a config naming no checkout drives no repository and serves only requests.
        self.checkout = Path(checkout).resolve() if checkout else None
        self.notify, self.enroll, self.submit_message, self.fault = notify, enroll, submit, fault
        self.precise_start, self.row_origin, self.identify = precise_start, row_origin, identify
        self.kept_main = kept_main
        self.python, self.clock = python, time.time
        self.procs = {}      # entry key -> (Popen, start): launches this serve holds as children
        self.drops_seen = {}  # drop-record directory -> names read since the start
        self.served = {}     # repository -> main checkout path served
        self.follow_ended = {}  # repository -> when its last `follow-main` step ended
        self.started_at = None
        self.stopping = False

    # ---- the thread

    def err(self, text):
        with open(self.directory / 'serve.err', 'a') as stream:
            stream.write(text if text.endswith('\n') else text + '\n')

    def piece(self, label, function, *args, on_error=None):
        """One piece of work: an exception does not end the Supervisor; it is
        written to serve.err and told to the main session by `on_error`."""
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
        self.watches = {}  # (ident, filter) -> (kind, data)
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

    def next_timeout(self):
        dues = [e['due'] for _, e in self.store.all('steps') if e['status'] == 'waiting' and e.get('due')]
        dues += list(self.follow_dues().values())
        wait = max(0.0, min(dues) - self.clock()) if dues else None
        if self.watched_rounds() or self.store.all('workers'):
            # A worker's run state is written by its round, which tells nobody.
            wait = WORKER_POLL_SECONDS if wait is None else min(wait, WORKER_POLL_SECONDS)
        return wait

    # ---- start

    def startup(self):
        self.started_at = self.clock()
        # `main` created registry.wake before this thread started; the watch comes
        # before the first read of the request rows.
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
            self.read_repositories()
        self.clean_files()
        # A waiting PR read runs a minute after this Supervisor's start (item 5).
        due = self.clock() + PR_READ_SECONDS
        with self.store.transaction():
            for key, entry in self.store.all('steps'):
                if entry['status'] == 'waiting' and entry['name'] == 'read-pr':
                    self.store.update('steps', key, lambda e: e.update(due=due))
        # Every lane and request taken over: a dropped row is served and a closed
        # lane held no longer before any of their entries is acted on (item 5).
        self.check_held()
        # An answer request already taken is recorded first, then the other requests are served.
        for key, request in self.store.all('requests'):
            if request.get('taken') and request.get('kind') == 'answer':
                self.piece(f'answer request {key}', self.serve_answer, key, request,
                           on_error=lambda text, k=key, r=request: self.answer_raised(k, r, text))
            elif request.get('taken') and request.get('kind') == 'submit':
                # Taken by an earlier Supervisor and not finished: handled again,
                # its event id keeping a message handled once (item 2).
                self.submit_message(request['message'], key)
        self.read_requests()
        for root in self.served.values():
            self.piece(f'items of live workers of {root}', self.hold_worker_items, root)
        for key, entry in self.store.all('steps'):
            if entry['status'] == 'started':
                self.piece(f'entry {key}', self.take_over, key, entry)

    def clean_files(self):
        """An output or error file with neither an entry nor an unanswered ESCALATION is removed."""
        keep = {key for key, _ in self.store.all('steps')}
        for path in self.directory.glob('step-*'):
            number = re.match(r'step-(\d+)(\.err)?\Z', path.name)
            if number and int(number.group(1)) not in keep:
                path.unlink(missing_ok=True)

    def serve_repository(self, root):
        root = Path(root).resolve()
        if str(root) in self.served:
            return
        self.served[str(root)] = root
        self.enroll(str(root))
        directory = root / records.STORE / records.ROWS
        try:
            directory.mkdir(parents=True, exist_ok=True)
            self.drops_seen[str(directory)] = {p.name for p in directory.glob('*.json')}
            self.vnode(directory, select.KQ_NOTE_WRITE, 'drops', (str(root), str(directory)))
        except OSError as error:
            # A fault while the other repositories are served (item 8).
            return self.fault_drops(directory, error)
        self.read_drops((str(root), str(directory)))
        for status in sorted((root / kept.EXPLORE).glob('*/status.json')):
            self.piece(f'investigation {status.parent}', self.watch_pending, root, status.parent.name)

    def read_repositories(self):
        for repository in self.home.listed(self.checkout):
            self.piece(f'repository {repository}', self.serve_repository, repository)

    # ---- requests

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
        if request.get('kind') in ('notice', 'stop-investigation', 'inv-merge'):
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
        """The session that handed an adoption over, named from the ancestry
        `investigate.py adopt` recorded: an idea row holds no session, so the
        refusals and ESCALATIONs made before its row is admitted reach that
        session (item 3). A binding that is ambiguous or not yet confirmed names
        no session: the adoption is served all the same, since item 6 refuses
        no caller it cannot identify, and its notices then reach nobody."""
        if not request or request.get('kind') != 'adopt':
            return {}
        if request.get('session'):
            return dict(session=request['session'], runtime=request.get('runtime'))
        try:
            found = self.identify(request.get('caller') or []) if self.identify else None
        except ValueError:
            found = None
        return dict(session=found['native'], runtime=found['runtime']) if found else {}

    def serve_request(self, key, request):
        kind = request.get('kind')
        if kind == 'submit':
            # Marked taken here; the loop removes the row in the write that records
            # the message handled (item 6).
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
        elif kind == 'stop-investigation':
            self.serve_stop(key, request)
        elif kind == 'kept-main':
            self.store.delete('requests', key)
            self.to_main(request['repository'], request['id'])
        elif kind == 'inv-merge':
            # docs/specs/inv-toolkit.md item 7: a step of the Supervisor's own.
            root, name = request['repository'], request['investigation']
            step = self.make('investigate-merge', [self.python, TOOLS / 'scripts/investigate.py', 'merge-step',
                                                   '--name', name, '--with', request['other']], root,
                             ctx=dict(investigation=name, other=request['other']))
            self.apply(add=[step], delete_requests=[key])
        elif kind == 'inv-send':
            # docs/specs/inv-toolkit.md item 8: the text to a lane's workers.
            root, name = request['repository'], request['investigation']
            step = self.make('investigate-send', [self.python, TOOLS / 'scripts/investigate.py', 'lane-send',
                                                  '--name', name, '--lane', request['lane'], '--text-file',
                                                  request['file']], root, ctx=dict(investigation=name))
            self.apply(add=[step], delete_requests=[key])
        else:
            raise ValueError(f'unsupported request {kind}')

    # ---- entries

    def make(self, name, argv, repository, *, lane=None, row=None, request=None, cwd=None,
             turn=None, due=None, ctx=None):
        """An entry waiting to run. `turn` is 'own' (the first step of a turn), a
        turn's key (a later step of that turn) or None."""
        return dict(name=name, argv=[str(a) for a in argv], repository=str(repository), lane=lane, row=row,
                    request=request, cwd=str(cwd or repository), status='waiting', turn=turn, turns=[],
                    due=due, ctx=ctx or {}, exit=None, pid=None, start=None)

    def apply(self, remove=(), add=(), requests=(), delete_requests=()):
        """One registry write: the entries the step ended removed, the next
        written, the requests updated or finished."""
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

    # ---- scheduling and launches

    def schedule(self):
        """Start each due waiting entry. A turn's first step starts only when its
        turn is the oldest held in its repository (turns run in the order of their
        keys, one at a time); the turns held are read again after each launch, so a
        turn given up at its launch lets the next one start, and each entry is
        tried once per call."""
        tried = set()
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
        """{repository: when its follow without a lane is due} for each served
        repository with no `follow-main` step running, waiting to run or
        waiting at its item (docs/specs/landing-guard.md item 6)."""
        if self.started_at is None:
            return {}
        busy = {e['repository'] for _, e in self.store.all('steps') if e['name'] == 'follow-main'}
        return {root: self.follow_ended.get(root, self.started_at) + FOLLOW_PERIOD_SECONDS
                for root in self.served if root not in busy}

    def plan_follows(self):
        """A `follow-main` step without a lane, in a turn of its own, for each
        repository whose follow is due."""
        now = self.clock()
        due = [root for root, at in sorted(self.follow_dues().items()) if at <= now]
        if due:
            self.apply(add=[self.follow_entry(root) for root in due])

    def follow_entry(self, root, lane=None, row=None, request=None):
        return self.make('follow-main', [self.python, HERE.parent / 'farm/follow.py', 'follow-main', '--repo', root,
                                         *(['--lane', lane] if lane else [])], root, lane=lane, row=row,
                         request=request, turn='own')

    def lane_closed(self, entry) -> bool:
        """Whether an entry's lane has its close record."""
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
            # Held from before: adoption closes no tab (item 1).
            return self.on_adopt_admit(key, entry, 0)
        argv = [str(a) for a in self.resolve(entry)]
        # The command line resolved at the turn is kept in the entry, which every
        # ESCALATION of it and a drop's notice name (items 5 and 8).
        self.store.update('steps', key, lambda e: e.update(status='started', launched_at=self.clock(), argv=argv))
        out = open(self.out(key), 'ab')
        err = open(self.err_file(key), 'ab')
        try:
            process = subprocess.Popen([self.python, str(HERE / 'step_launch.py'), '--state-dir', str(self.directory),
                                        '--key', str(key), '--', *argv], cwd=entry['cwd'], stdin=subprocess.DEVNULL,
                                       stdout=out, stderr=err, start_new_session=True, close_fds=True,
                                       env=step_env())
        finally:
            out.close()
            err.close()
        start = self.precise_start(process.pid)
        self.procs[key] = (process, start)
        # Registered first, then the exit is looked for: a launch that has already
        # exited is still this process's unreaped child and answers ESRCH.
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
            # Item 5: this ESCALATION carries the traceback's last 1,024 bytes.
            self.escalate_no_exit(key, 'The launch id of the step was not written; its launch is held and watched. '
                                       'The write raised:\n' + text[-CAP:])
        if gone:
            self.process_ended(key)

    def resolve(self, entry):
        if entry['name'] == 'open-lane':
            # Named at the turn, so no lane that opened since is left out, and read
            # as open_lane.py `lane_refs` reads the open lanes, from the lane
            # branches (a failed listing naming none, as there), so a branch left
            # of a closed lane does not refuse the open.
            ctx = entry['ctx']
            refs = subprocess.run(['git', '-C', entry['repository'], 'for-each-ref', '--format=%(refname)',
                                   LANE_REFS], capture_output=True, text=True).stdout.split()
            open_lanes = [ref.removeprefix(LANE_REFS) for ref in refs if ref != LANE_REFS + entry['lane']]
            return [self.python, HERE.parent / 'farm/open_lane.py', entry['lane'], '--worktree', ctx['worktree'],
                    '--existing', '--contract', ctx['contract'], '--repo', entry['repository'],
                    '--independent-of', *open_lanes]
        return entry['argv']

    def process_ended(self, key):
        """A launch ended: this process's child is reaped through its Popen, an
        earlier Supervisor's launch is read from the entry."""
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
        if entry['status'] == 'escalated':
            return
        if entry['name'] in LANE_STEPS and not kept_after_close(entry):
            # A lane closed by the time its step ended is ended: no step follows
            # and no item is written, whatever the exit. None: the read raised,
            # and the item of that holds the step.
            if self.piece(f'close record of entry {key}', self.ended_with_lane, entry,
                          on_error=lambda text: self.entry_raised(key, text)) is not False:
                return
        code = entry.get('exit')
        if code is None and entry['name'] == 'send-text':
            # A send that ended without an exit status has failed (worker-alive).
            return self.piece(f'exit of entry {key}', self.on_send_text, key, entry, None,
                              on_error=lambda text: self.entry_raised(key, text))
        if code is None:
            # At once the ESCALATION of an entry without an exit status; only its
            # answer reads a `step-launch: exit N` line (items 5 and 10).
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

    # ---- ESCALATIONs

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
        """One pending ESCALATION item, the main session's to read. An unresolved
        item of the same rows, lane, condition and Spec blob is taken instead of
        a new one; once answered or withdrawn, the same condition is a new item."""
        root = Path(root)
        rows = [row] if row else []
        if tree and not Path(tree).is_dir():
            tree = None  # An adoption's worktree is made by its second step.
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
                hint = (f"\n\nThis item belongs to the repository at {root}. Answer it with `cd {shlex.quote(str(root))}"
                        f" && python3 ~/harness/agent-harness/harness/supervisor/supervisor.py answer --id {identity} --text W`.")
                item = dict(id=identity, type='ESCALATION', recipient='session', status='pending', rows=rows,
                            lane=lane, decision=shared(decision + hint), evidence=shared(evidence),
                            created_at=datetime.now().astimezone().isoformat(), origin_writer=True)
                if source.get('session'):
                    item['session'] = source['session']
                    if origin := self.row_origin(source):
                        item['runtime'] = origin.split(':', 1)[0]
                data = kept.load(root, lane) if lane else None
                if data and not data.get('closed') and kept.kind_of(evidence):
                    # It goes to the kept agent, and to the session above only
                    # once the agent does not answer it (item 2).
                    item['kept'] = data['investigation']
                    with kept.locked(root, lane) as current:
                        current['items'].setdefault(identity, {'state': 'new'})
                V.write_input(root, records.INPUT_ITEMS, {k: v for k, v in item.items() if k != 'status'})
        if item.get('kept') and item.get('status', 'pending') == 'pending':
            self.carry(root, row, lane, item['id'])
        return item

    def escalate_step(self, key, entry, code, why=None, resume='step', extra=None):
        """The ESCALATION of a failed step: the lane, the step, its command line and
        exit status with its output; the entry is kept, marked escalated, with its
        output and error files, until the item is answered."""
        argv = command_line(entry['argv'])
        status = 'none' if code is None else code
        text = (f"Step {entry['name']} of lane {entry.get('lane') or '(none)'} "
                f"{'ended with exit status ' + str(code) if code is not None else 'has no exit status'}: {argv}"
                + (f"\n{why}" if why else '')
                + ('\nThe step may still be running; look for its process first.' if code is None else '')
                + f"\nIts output ends:\n{tail(self.out(key))}\nIts error output ends:\n{tail(self.err_file(key))}"
                + '\nAnswering runs the step again; or drop the row.')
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
        # Rows still to remove after this step (then_rows) were not started, as
        # its exit was never acted on: its answer's rerun carries them (item 8).
        rows = (entry.get('ctx') or {}).get('then_rows') or []
        self.escalate_step(key, entry, None, why, resume=resume, extra=dict(rows=rows) if rows else None)

    def entry_raised(self, key, text):
        entry = self.store.get('steps', key)
        if entry is None:
            return
        self.escalate_step(key, entry, entry.get('exit'),
                           'Handling the exit status raised:\n' + text[-CAP:], resume='handling-raised')

    # ---- the exit of a step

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

    # -- adoption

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
                    self.notify(origin, str(root), f"The adoption of {request['investigation']} was refused: an earlier "
                                "adoption of it is still held and not finished.")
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
        """An adoption step's refusal (exit 3): it admits nothing, ends the
        adoption and reaches the investigation's agent with the step's whole
        output (a refused admit's leak-scan hits head it), or, with no agent to
        take it, the origin session as a notice."""
        import investigation_states
        origin = self.row_origin_of(Path(request['repository']), request['row'], request['worktree'], request)
        reason = self.stdout_of(key).strip()
        root, name = request['repository'], request['investigation']
        taken = investigation_states.refused(Path(root), name, reason)
        self.apply(remove=[key], delete_requests=[entry['request']],
                   add=[self.watch_entry(root, name)] if taken and not self.watched(root, name) else [])
        if origin and not taken:
            self.notify(origin, request['repository'], f"The adoption of {request['investigation']} was refused: {reason}")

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

    # The name of a step held from before.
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
                                 f"open_lane.py refused the start (exit status {code}): {command_line(entry['argv'])}",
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
        # A kept agent is told in the main session's stead, which hears of it
        # only when the agent cannot be (docs/specs/notice-route.md item 5).
        if origin and len(add) == 1:
            self.notify(origin, entry['repository'],
                        f"Row {entry['row']} is admitted and its lane {entry['lane']} is open.")

    # -- the kept agent and the investigations (docs/specs/keep-investigate.md)

    def keep_agent(self, root, lane, name, row):
        """Keep the investigation's agent for the lane it opened, unless its tab
        was closed by then (item 1)."""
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
        """A new entry that runs this one's command once more."""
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
        """`needs_watch` of the investigation, read under its lock so that a
        change being made is seen whole."""
        import investigation_states as states
        directory = Path(root) / kept.EXPLORE / name
        if (directory / states.I.investigation_lock.ENDING).exists():
            return False  # Its removal holds the lock for long.
        with states.I.investigation_lock.locked(directory, missing_ok=True) as held:
            status = kept.status_of(Path(root), name) if held is not None else {}
            return bool(status) and states.needs_watch(Path(root), name, status)

    def watch_pending(self, root, name):
        if self.investigation_waits(root, name) and not self.watched(root, name):
            self.apply(add=[self.watch_entry(str(root), name)])

    def carry(self, root, row, lane, identity):
        if any(e['name'] == 'kept-item' and e['ctx'].get('item') == identity for _, e in self.store.all('steps')):
            return
        if kept.load(root, lane)['items'].get(identity, {}).get('state') == 'main':
            return
        self.apply(add=[self.make('kept-item', [self.python, TOOLS / 'scripts/investigate.py', 'item', '--lane', lane,
                                                '--id', identity], root, lane=lane, row=row,
                                  ctx=dict(item=identity))])

    def to_main(self, repository, identity):
        """The item goes to the main session (rows T67 and T68)."""
        if self.kept_main:
            self.kept_main(str(repository), identity)

    def on_investigate_watch(self, key, entry, code):
        if code != 0:
            return self.fail(key, entry, code)
        # A state set while the watcher was ending is watched by the next one.
        name = entry['ctx']['investigation']
        waits = self.investigation_waits(entry['repository'], name)
        self.apply(remove=[key], add=[self.again(entry, self.clock() + CARRIER_RESTART_SECONDS)] if waits else [])

    def on_investigate_merge(self, key, entry, code):
        """The merge step reports to the agent itself; an exit other than 0 or 1
        (a merge that stopped, reported) is one it could not report."""
        if code not in (0, 1):
            return self.fail(key, entry, code)
        self.apply(remove=[key])

    def on_investigate_send(self, key, entry, code):
        if code != 0:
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
            # An item nothing carries is the main session's.
            self.err(f'farm: the step carrying item {identity} for the agent exited {code}')
            with kept.locked(root, lane) as current:
                if current:
                    item = current['items'].setdefault(identity, {})
                    if item.get('state') != 'main':  # Else the step has said why.
                        item.update(state='main', case='step')
                    if item.get('result') or (current.get('testing') or {}).get('item') == identity:
                        # A result of its lane tests still has to follow it there (T65).
                        add = [self.again(entry, self.clock() + CARRIER_RESTART_SECONDS)]
        self.apply(remove=[key], add=add)
        if code != 0:
            self.to_main(root, identity)

    def serve_stop(self, key, request):
        """`state stopped` (item 12): a failed step of its adoption goes with
        it, then the investigation is removed."""
        root, name = request['repository'], request['investigation']
        held = [k for k, r in self.store.all('requests') if r.get('kind') == 'adopt'
                and r.get('repository') == root and r.get('investigation') == name]
        entries = [(k, e) for k, e in self.store.all('steps') if e.get('request') in held]
        for _, entry in entries:
            if entry.get('escalation'):
                V.withdraw_input(Path(root), entry['escalation'], f'investigation {name} was given up')
        argv = [self.python, TOOLS / 'harness/farm/row_material.py', 'stop-investigation', '--repo', root,
                '--name', name]
        if request.get('row'):
            argv += ['--row', request['row']]
        if request.get('summary'):
            argv.append(f"--summary={request['summary']}")
        step = self.make('investigate-stop', argv, root, row=request.get('row'),
                         ctx=dict(investigation=name, session=request.get('session'),
                                  runtime=request.get('runtime')))
        self.apply(remove=[k for k, _ in entries], add=[step], delete_requests=[*held, key])

    def on_investigate_stop(self, key, entry, code):
        ctx = entry['ctx']
        origin = self.origin_of_item(ctx)
        text = (f"Investigation {ctx['investigation']} was given up (exit {code}):\n"
                f"{self.stdout_of(key).strip()[-3000:]}")
        if code != 0:
            self.fail(key, entry, code)
        else:
            self.apply(remove=[key])
        if origin:
            self.notify(origin, entry['repository'], text)

    def lane_item(self, entry, record, path):
        """The item of a round that stopped before its PR opens."""
        stop = record['lane_stop']
        text = (stop['text'] + '\nThe lane is stopped until this item is answered.')
        return self.escalate(entry['repository'], entry['row'], entry['lane'],
                             ['lane-stop', record['round'], record.get('gone_on', 0), stop['kind']], text,
                             dict(kind=stop['kind'], resume='lane', record=str(path), commit=stop['commit'],
                                  starts_round=True))

    # -- rounds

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
        """The round stop of a lane: the same item as `controller.py` `waiting` wrote."""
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
                    text = (f"Round {record['round']} of lane {lane} has no outcome: its driver was lost at "
                            f"stage {record['stage']} before round.py recorded one.")
                    condition = ['no-outcome', record['round']]
                else:
                    text = (f"Round {record['round']} of lane {lane} stopped at stage {record['stage']} as "
                            f"{record.get('stop_state')}: {error.get('code')}: {error.get('message')}")
                    condition = ['round-stop', record['round'], record.get('stop_state'), error.get('code')]
                resume = 'terminal' if record.get('stop_state') == 'terminal' else 'stop'
            else:
                refusal = stdout.get('error', stdout)
                text = refusal.get('message', 'round refused without a matching record')
                condition = ['refusal', refusal.get('code', refusal)]
                resume = 'stop' if refusal.get('code') == 'landing-preparation' else None
            text += ('\nThe lane is stopped until this item is answered; the answer starts its next round in '
                     'the same round directory, and that round\'s workers are told this stop and the answer.')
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
            # A second round.py of the lane: the round stops again.
            return self.round_stop(key, entry, code, None, path, stdout)
        try:
            record = json.loads(path.read_text())
            if record.get('round') != number or record.get('exit_code') != code:
                record = None
            elif entry['ctx'].get('before') == hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest():
                record = None  # A startup refusal on a resume can have the old exit code.
        except (OSError, ValueError):
            record = None
        if record is None:
            return self.round_stop(key, entry, code, None, path, stdout)
        if code in (0, 10) and record.get('lane_stop'):
            if code == 10 and record['lane_stop']['kind'] == kept.CORRECTION:
                review = self.review_due(entry)
                if review is not None and review.get('status') == 'pending':
                    # The round stops at another item, so the correction stays wanted (row T18).
                    with kept.locked(Path(entry['repository']), entry['lane']) as current:
                        current['stop'] = 'wanted'
                    return self.hold_for(key, review)
            return self.hold_for(key, self.lane_item(entry, record, path))
        if code == 10:
            review = self.review_due(entry)
            if review is not None and review.get('status') == 'pending':
                return self.hold_for(key, review)
            nxt = self.next_round(root, lane, entry['row'], entry['request'])
            return self.apply(remove=[key], add=[nxt])
        if code == 0:
            return self.apply(remove=[key], add=[self.judging_entry(entry, 'own')])
        self.round_stop(key, entry, code, record, path, stdout)

    def round_stop(self, key, entry, code, record, path, stdout):
        item = self.waiting_item(entry, code, record, path, stdout)
        self.hold_for(key, item)

    def hold_for(self, key, item):
        """The step's entry stays, escalated, until the item is answered."""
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
        decision = (f'Lane review: lane {lane} has run {cycle} cycles (rounds that ended with open items). '
                    'Read its round records in the directories listed and look for a loop: whether the same '
                    'point is being raised again; if so, which choice is right; whether the point, or the implementation '
                    'itself, is needed at all. Record your judgment by answering this item; it reaches every later '
                    "worker of the lane. If you want the owner's view, ask the owner yourself before you answer. "
                    'The lane is stopped until this item is answered.')
        return self.escalate(root, entry['row'], lane, [REVIEW, cycle], decision,
                             dict(kind=REVIEW, cycle=cycle, resume='review', round_dirs=self.round_dirs(root, lane),
                                  starts_round=True))

    # -- landing

    def next_round(self, root, lane, row, request):
        """The entry of a new round that is due: the step that reads the selected
        main for it, in a turn of its own, or, for a lane with no round on record,
        the round itself."""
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
            # A launch that could not write the exit status wrote no time of it.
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
        """A landing step that stopped after its merge (exit 6) is held, in its
        place, as a failed `follow-main` step of the same lane, with the landing
        step's output and the rows not removed in its item; answering it runs
        `follow.py follow-main --lane LANE`, which reads no PR journal
        (docs/specs/landing-guard.md item 7)."""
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
        why = (f"The landing step `{landing}` exited {code} after the lane's PR merged: local main or the lane's "
               "removal was not finished. This follow-main step holds its place, with the landing step's output "
               "below; answering runs the follow again, which reads no PR journal.")
        self.escalate_step(held, self.store.get('steps', held), code, why, extra=dict(rows=rows))

    def finish_lane(self, key, entry):
        self.apply(remove=[key], delete_requests=[entry['request']] if entry.get('request') else [])

    def read_pr_entry(self, entry, taken):
        """The read of a PR whose merge the service took at `taken`, in no turn."""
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
                self.notify(origin, root, f"The PR #{read['number']} of lane {lane} was closed without merging; the lane "
                            'stays open until the row is dropped.')
            return
        taken = entry['ctx'].get('taken')
        if taken is None:
            # A step stored when the owner merged hosted PRs: the lane is judged and merged.
            return self.apply(remove=[key], add=[self.judging_entry(entry, 'own')])
        if self.clock() - taken < MERGE_WAIT_SECONDS:
            return self.apply(remove=[key], add=[self.read_pr_entry(entry, taken)])
        self.hold_for(key, self.unfinished_item(entry, read['number'], taken))

    def unfinished_item(self, entry, number, taken):
        """The item of a merge the service took and has not finished."""
        lane = entry['lane']
        when = datetime.fromtimestamp(taken).astimezone().isoformat(timespec='seconds')
        text = (f"The service took the merge of PR #{number} of lane {lane} at {when} and the PR is still open. "
                'Answering this judges the lane again and asks for its merge again; or drop the row.')
        return self.escalate(entry['repository'], entry['row'], lane, [MERGE_UNFINISHED, number, taken], text,
                             dict(kind=MERGE_UNFINISHED, number=number, taken=taken), request=self.request_of(entry))

    def on_follow_main(self, key, entry, code):
        self.follow_ended[entry['repository']] = self.clock()
        if code == EXIT_BUSY and not entry.get('lane'):
            # Another landing holds the lock: no failure, and no state (F10).
            return self.apply(remove=[key])
        if code != EXIT_BUSY:
            self.piece(f'findings of entry {key}', self.read_findings, key, entry)
        if code == 0:
            return self.finish_lane(key, entry)
        rows = re.findall(r'^row-material: (\S+): not removed$', self.stdout_of(key), re.M)
        self.fail(key, entry, code, extra=dict(rows=rows))

    # -- the item of findings (docs/specs/landing-guard.md item 8)

    def findings_items(self, root):
        return [i for i in V.input_records(Path(root)) if i.get('type') == 'ESCALATION'
                and isinstance(i.get('evidence'), dict) and i['evidence'].get('kind') == FINDINGS]

    def findings_state(self, root):
        """(state, item) of the repository's newest item of findings: 'none'
        when it has none or the newest was withdrawn, else its status."""
        items = self.findings_items(root)
        if not items:
            return 'none', None
        newest = max(items, key=lambda i: (datetime.fromisoformat(i['created_at']).timestamp()
                                           if i.get('created_at') else 0.0))
        status = newest.get('status', 'pending')
        return ('none' if status == 'withdrawn' else status), newest

    def read_findings(self, key, entry):
        """The end of a `follow-main` step whose output can be read is an event
        of the table of item 8."""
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
                return  # F3
            V.withdraw_input(Path(root), item['id'], 'a later follow of main found '
                             + ('other findings' if lines else 'nothing'))  # F4, F5
            if lines:
                self.findings_item(root, lines)
        elif state == 'answered':
            if lines and lines != held:
                self.findings_item(root, lines)  # F8; F7 and F9 keep the state
        elif lines:
            self.findings_item(root, lines)  # F2; F1 keeps none

    def findings_item(self, root, lines):
        command = command_line(['python3', TOOLS / 'harness/farm/follow.py', 'check', '--repo', root])
        text = (f"The check after a follow of main in {root} found what a landing left behind:\n"
                + '\n'.join(lines)
                + f"\nRun the check again with `{command}`. Answering this resumes nothing; a later follow "
                  "withdraws it when it finds nothing and replaces it when it finds something else.")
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
                                 f"deliver.py refused the answer to: {ctx['decision']}",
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

    # ---- live workers (docs/specs/worker-alive.md)

    def watched_rounds(self):
        """(repository, lane, row) of each lane whose round runs, or may: an
        entry escalated without an exit status may still be running."""
        return sorted({(e['repository'], e['lane'], e.get('row') or '') for _, e in self.store.all('steps')
                       if e['name'] == 'round' and (e['status'] == 'started'
                                                    or e['status'] == 'escalated' and e.get('exit') is None)})

    def watch_workers(self):
        """Withdraw what has ended, then raise what the running rounds hold. A
        rest or text already over when it is read raises nothing."""
        for key, held in self.store.all('workers'):
            if held['kind'] != 'send':
                self.piece(f"item {held['item']}", self.review_worker_item, key, held)
        for root, lane, row in self.watched_rounds():
            self.piece(f'workers of lane {lane}', self.read_workers, root, lane, row)
        self.piece('texts to workers', self.start_sends)

    def hold_worker_items(self, root):
        """At start: an item an earlier Supervisor wrote and ended before it
        held it is watched, and so withdrawn, like any other."""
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
        """Withdraw the item of a worker that went on, or whose round waits for
        it no longer; a failed text's item stays when the worker goes on."""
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
        for attempt, entry in workers.items():
            rest = state['workers'].get(attempt, {}).get('rest')
            if rest and not R.wait_ended(run, attempt):
                worker = dict(repository=root, lane=lane, row=row, run=str(run), attempt=attempt,
                              round=record['round'], role=entry['role'], pane=entry.get('pane_id'))
                self.tell_rest(worker, rest)
        for path in sorted((run / 'failed-texts').glob('*.json')):
            failed = R.read_json(path)
            attempt = failed['attempt_id']
            if attempt in workers and not R.wait_ended(run, attempt):
                worker = dict(repository=root, lane=lane, row=row, run=str(run), attempt=attempt,
                              round=record['round'], role=failed['role'], pane=workers[attempt].get('pane_id'))
                self.tell_texts(worker, path.stem, failed['texts'])
            # Kept until a Supervisor has acted on it.
            path.rename(path.with_suffix('.told'))

    def tell_rest(self, worker, rest):
        """The one item of a rest. None while an answer to this worker's rest is
        being sent: the 10 s start again once that is over (row T9)."""
        for _, held in self.store.all('workers'):
            if (held['run'], held['attempt']) != (worker['run'], worker['attempt']):
                continue
            if (held['kind'] == 'rest' and held['episode'] == rest['episode']
                    or held['kind'] == 'send' and held['source'] == 'rest'):
                return
        status = 'unreadable (herdr could not show it)' if rest['status'] == 'unreadable' else rest['status']
        text = (f"The {worker['role']} of round {worker['round']} of lane {worker['lane']} rests: it has not been "
                f"seen working for 10 s and the round has accepted no report of it. Pane {worker['pane']}, status "
                f"{status}."
                + (f"\nIts screen is saved at {rest['screen']}." if rest.get('screen')
                   else '\nIts screen could not be read.')
                + (f"\nIts last status line: {rest['line']}" if rest.get('line') else '')
                + '\nThe round is still waiting for this worker. This item is withdrawn by itself when the worker '
                'goes on; an answer is sent to this same worker.'
                + ('\nBefore the answer is sent, what its screen asks for is declined.'
                   if rest['status'] == 'blocked' else ''))
        item = self.escalate(worker['repository'], worker['row'], worker['lane'],
                             [WORKER_REST, worker['round'], worker['attempt'], rest['episode']], text,
                             dict(self.worker_evidence(worker, WORKER_REST), episode=rest['episode'],
                                  status=rest['status'], screen=rest.get('screen'), line=rest.get('line')))
        self.hold_worker_item(worker['repository'], item)

    def tell_texts(self, worker, source, texts):
        """The one item of texts that did not reach the worker (item 8)."""
        text = (f"Text for the {worker['role']} of round {worker['round']} of lane {worker['lane']}, pane "
                f"{worker['pane']}, failed to be delivered; the round goes on waiting for this worker.")
        for failed in texts:
            arrived = 'Nothing was sent.' if failed['nothing_sent'] else 'It may have arrived.'
            text += f"\n\nReason: {failed['reason']}\n{arrived}\nText:\n{failed['text']}"
        text += ('\n\nAn answer to this item is sent to this same worker; none is needed when the text has arrived. '
                 "This item stays, also when the worker goes on, until it is answered or the round's wait for this "
                 'worker ends.')
        item = self.escalate(worker['repository'], worker['row'], worker['lane'],
                             [WORKER_TEXT, worker['round'], worker['attempt'], source], text,
                             dict(self.worker_evidence(worker, WORKER_TEXT), texts=texts))
        self.hold_worker_item(worker['repository'], item)

    @staticmethod
    def worker_evidence(worker, kind):
        return dict(kind=kind, run=worker['run'], attempt=worker['attempt'], round=worker['round'],
                    role=worker['role'], pane=worker['pane'])

    def answer_worker(self, root, item, evidence, words):
        """Queue the answer for the item's worker; answers of one worker are
        sent one after the other, in the order recorded (item 5)."""
        held = [(k, r) for k, r in self.store.all('workers') if r['item'] == item['id']]
        if any(r['kind'] == 'send' for _, r in held):
            return
        send = dict(kind='send', repository=str(root), lane=item.get('lane'), row=(item.get('rows') or [None])[0],
                    run=os.path.expanduser(evidence['run']), attempt=evidence['attempt'], round=evidence['round'],
                    role=evidence['role'], pane=evidence['pane'], item=item['id'], words=words, step=None,
                    source='rest' if evidence['kind'] == WORKER_REST else 'text')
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
                    # A drop or a closed lane removed the step.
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
                self.store.update('workers', key, lambda r, s=added: r.update(step=s))

    def tell_not_sent(self, send, why):
        item = self.item(Path(send['repository']), send['item'])
        origin = self.origin_of_item(item) if item else None
        if origin:
            self.notify(origin, send['repository'],
                        f"The answer to item {send['item']} was not sent to the {send['role']}: {why}.")

    def on_send_text(self, key, entry, code):
        send = self.store.get('workers', entry['ctx']['send'])
        if send is None:
            return self.apply(remove=[key])
        if code != 0:
            error = self.round_stdout(key).get('error') if code is not None else None
            error = error or dict(code='failed', message=(f'deliver.py exited {code}' if code is not None
                                                          else 'deliver.py ended without an exit status'))
            reason = f"{error.get('code')}: {error.get('message')}"
            nothing = error.get('nothing_sent') is True
            if error.get('code') == 'wait_ended' or R.wait_ended(send['run'], send['attempt']):
                # No item for a wait that is over (rows T10 and T14); the session is told.
                self.tell_not_sent(send, reason if nothing else f'{reason}; part of it may have arrived')
            else:
                self.tell_texts({k: send[k] for k in ('repository', 'lane', 'row', 'run', 'attempt', 'round',
                                                      'role', 'pane')}, f"answer:{send['item']}",
                                [dict(text=send['words'], reason=reason, nothing_sent=nothing)])
        if send['source'] == 'rest' and Path(send['run'], 'ledger.json').exists():
            R.restart_rest(send['run'], send['attempt'])
        self.store.delete('workers', entry['ctx']['send'])
        self.apply(remove=[key])
        self.start_sends()

    # ---- the lane's end

    def lane_gone(self, entry):
        """The lane's close record: no step starts and the hold ends, but for the
        steps kept for a closed lane (item 5)."""
        keys = [k for k, e in self.store.all('steps') if e['repository'] == entry['repository']
                and e.get('lane') == entry.get('lane') and not kept_after_close(e)]
        requests = [k for k, r in self.store.all('requests')
                    if r.get('repository') == entry['repository'] and r.get('lane') == entry.get('lane')
                    and r.get('kind') == 'adopt']
        self.apply(remove=keys, delete_requests=requests)

    def dropped(self, root, row) -> bool:
        """Whether the row reads dropped; when it does, the drop is served at once,
        unless its `row_material.py` step is already held (item 5)."""
        if not row:
            return False
        record = next((r for r in records.current_rows(Path(root)) if r['id'] == row), None)
        if record is None or record.get('status') != 'dropped' or records.ended_into(record):
            return False  # A row `merge` or `split` ended is not served as a drop.
        if not self.drop_held(root, row):
            self.piece(f'drop of {row}', self.serve_drop, root, record,
                       on_error=lambda text: self.drop_raised(root, record, text))
        return True

    def drop_held(self, root, row) -> bool:
        """Whether the row's `row_material.py` step, or its rerun, is held (item 5)."""
        return any(e['repository'] == str(root) and e.get('row') == row and e['name'] == 'row-material'
                   for _, e in self.store.all('steps'))

    def check_held(self):
        """At start, for every lane and request taken over."""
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

    # ---- drops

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
                # The drop's step names the turn of each step it stops (item 2).
                stops.append(stop)
                turns.extend(entry['turns'])
            # Taken over without an id: marked started by an earlier Supervisor with no
            # id written, escalated or not yet (item 8); not a launch this serve holds.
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
            text = f'Row {row} is dropped; its steps are stopped and its material is being removed.'
            if unknown:
                text += ' Steps taken over without an id, which may still be running: ' + '; '.join(unknown)
            self.notify(origin, root, text)

    def drop_raised(self, root, record, text):
        self.escalate(root, record['id'], None, ['drop-failed', record['id']],
                             f"Serving the drop of row {record['id']} raised:\n{text[-CAP:]}\nAnswering serves it again.",
                             dict(kind='drop-failed', resume='drop', record=record))

    # ---- answers

    def serve_answer(self, key, request):
        root = Path(request['repository'])
        item = self.item(root, request['id'])
        taken = request.get('taken')
        if item is None or item.get('type') not in ('ESCALATION', 'LANDED'):
            return self.store.delete('requests', key)
        if not taken:
            earlier = [k for k, r in self.store.all('requests') if k < key and r.get('kind') == 'answer'
                       and r.get('id') == request['id']]
            if item.get('status') != 'pending' or earlier:
                why = {'pending': 'already being answered', 'withdrawn': 'withdrawn'}.get(item.get('status'), 'answered')
                return self.refuse_answer(key, item, root, f'it is {why}')
            self.store.update('requests', key, lambda r: r.update(taken=True))
        if item.get('status') == 'pending':
            # Under the lock `amend` and `lane-tests` hold from their checks: one
            # that began before this answer was handed over has finished.
            with V.queue_lock(root):
                testing = kept.holds_answer(root, item)
            if testing:
                return self.refuse_answer(key, item, root,
                                          'a run of the lane tests goes on; answer when the run has ended')
            try:
                self.record_answer(root, item, request['text'])
            except V.V3Error:
                if self.item(root, request['id']).get('status') != 'withdrawn':
                    raise
            item = self.item(root, request['id'])
        if item.get('status') == 'withdrawn':
            # Of an answer and a withdrawal the one recorded first stands.
            return self.refuse_answer(key, item, root, 'it is withdrawn')
        self.end_kept_item(root, item)
        self.resume(root, item)
        self.store.delete('requests', key)

    def refuse_answer(self, key, item, root, why):
        origin = self.origin_of_item(item)
        self.store.delete('requests', key)
        if origin:
            self.notify(origin, str(root), f"The answer to item {item['id']} was refused: {why}.")

    def end_kept_item(self, root, item):
        """An answered item ends, whoever gave the answer (row T70)."""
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
                      f"Serving the answer to item {item['id']} raised after it was recorded:\n{text[-CAP:]}\n"
                      'Answering this resumes the lane from the answer already recorded.',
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
        """What an answered item starts: the lane's next round, a delivery, a
        rerun of its step, or nothing."""
        evidence = item.get('evidence') if isinstance(item.get('evidence'), dict) else {}
        lane = item.get('lane')
        row = (item.get('rows') or [None])[0]
        words = self.words(root, item)
        kind, resume = evidence.get('kind'), evidence.get('resume')
        if kind in WORKER_ITEMS:
            # No round starts and no tab closes: the worker is sent the words.
            return self.answer_worker(root, item, evidence, words)
        if kind == FINDINGS:
            return None  # Its answer resumes nothing (docs/specs/landing-guard.md item 8).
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
            # Resumed from the answer already recorded (item 5).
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
            # An entry of a landing step that held a round's item stays no longer either.
            return self.apply(remove=[old_key] if old_key and self.store.get('steps', old_key) else [])
        dropped = row is not None and self.row_status(root, row) == 'dropped'
        if held is None or dropped:
            return
        hkey = held[0]
        flags = []
        if kind in LANE_STOPS:
            flags = self.after_lane_stop(root, lane, item, words)
        elif resume == 12:
            record = (self.history(self.round_dir(root, lane)) or [{}])[-1]
            if self.asked_before_reboot(record):
                self.brief_answer(root, lane, item, f"Round {record['round']} crossed a reboot at stage "
                                  f"{record['stage']} while its worker's question was open: {item['decision']}", words)
            elif not self.asking_choice(record):
                # Stored before docs/specs/model-choice.md: its worker is not resumed (item 3). round.py
                # refuses the round, and the next round's workers are told the answer.
                self.brief_answer(root, lane, item, item['decision'], words)
                flags = ['--resume']
            else:
                return self.deliver(root, lane, row, hkey, item, record, words, old_key)
        elif kind != REVIEW:
            self.brief_answer(root, lane, item, item.get('decision', ''), words)
        # `--resume` and `--go-on` take a round up again; without them a new one is due.
        nxt = (self.round_entry(root, lane, row, hkey, flags) if flags
               else self.next_round(root, lane, row, hkey))
        # An answer given and its round not started (item 7).
        nxt['ctx']['answered'] = True
        self.apply(remove=[old_key] if old_key else [], add=[nxt])

    def after_lane_stop(self, root, lane, item, words):
        """The flags of the round that follows the answer to a lane's stop."""
        kind = self.items_evidence(item).get('kind')
        self.brief_answer(root, lane, item, item.get('decision', ''), words)
        if kind != kept.CORRECTION:
            return ['--go-on']
        data = kept.load(root, lane)
        with kept.locked(root, lane) as current:
            current['stop'] = 'none'
        record = (self.history(self.round_dir(root, lane)) or [{}])[-1]
        amended = len(data['amendments']) > data['correction']['amendments']
        # T21, T22: a round left with open items and no amendment is followed by the next one.
        return ['--go-on'] if amended or record.get('exit_code') == 0 else []

    def read_review(self, root, lane):
        try:
            return json.loads(self.judgments(root, lane).read_text())
        except FileNotFoundError:
            return dict(lane=lane, judgments=[])

    def asking_choice(self, record):
        """Whether the asking worker's record holds a provider, model and effort.
        A round stored before roles had a choice may name a model alone."""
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
        """The answer to the ESCALATION of a failed step: the step runs once more,
        at a turn of its own when it takes one, with an entry of its own. For an
        entry escalated without an exit status, an exit status its launch wrote
        since (in the entry, or as the last `step-launch: exit N` line of its error
        file) is acted on instead (item 10)."""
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
                # Its turn ended when it was escalated: the next step it writes
                # takes a turn of its own, due now (items 2 and 5).
                entry['turns'] = ['own']
            return self.piece(f'exit of entry {key}', self.act, key, entry, code,
                              on_error=lambda text: self.entry_raised(key, text))
        if entry['name'] == 'round':
            # The round stop of item 4: its answer reaches the next round's workers,
            # as any other round stop's answer does (item 10).
            self.brief_answer(entry['repository'], entry['lane'], item, item.get('decision', ''),
                              self.words(entry['repository'], item))
            nxt = self.next_round(entry['repository'], entry['lane'], entry['row'], entry.get('request'))
            nxt['ctx']['answered'] = True
            return self.apply(remove=[key], add=[nxt])
        again = dict(entry)
        for field in ('status', 'exit', 'exit_at', 'pid', 'start', 'escalation', 'launched_at'):
            again.pop(field, None)
        again.update(status='waiting', exit=None, pid=None, start=None, turns=[])
        # A step that took a turn takes one of its own; a row_material.py rerun takes none (item 2).
        again['turn'] = 'own' if entry.get('turns') and entry['name'] != 'row-material' else None
        again['ctx'] = dict({k: v for k, v in entry['ctx'].items() if k != 'then_rows'}, rerun=True)
        if entry['name'] in ROUND_STEPS:
            again['ctx']['answered'] = True
        rows = evidence.get('rows') or []
        if rows:
            # Started one at a time once this rerun has ended, whatever its exit status (item 8).
            again['ctx']['then_rows'] = rows
        return self.apply(remove=[key], add=[again])

    def row_material_entry(self, root, rows):
        """The `row_material.py remove --row` step of the first row, carrying the rest."""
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
