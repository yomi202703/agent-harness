from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _path in (ROOT / 'scripts', ROOT / 'harness/workers/scripts', ROOT / 'harness/farm', ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
import board_service as BS
import board_store as B
import kept
import records
import todo_v3 as V

BOARD_UP = kept.BOARD
BOARD_UP_MAIN = 'board-up-main'
BOARD_POLL_SECONDS = 5
ANSWERS = Path('_dev/farm/controller/answers')
RECORDED_KINDS = ('ESCALATION', 'LANDING', 'LANDED')
SESSION_RECORD_LIMIT = 6000


def unshared(key: str) -> str:
    return key.replace('|~/', f'|{Path.home()}/')


def clipped(text: str) -> str:
    text = text or ''
    return text if len(text) <= SESSION_RECORD_LIMIT else text[:SESSION_RECORD_LIMIT] + '\n(cut here; the item holds the rest)'


class BoardWork:

    def board_any(self):
        return bool(B.all_ids(self.directory))

    def board_status(self, root, name):
        return kept.status_of(Path(root), name)

    def board_agent_alive(self, root, name):
        return BS.agent_alive(root, name)

    def board_lane_agent(self, root, lane, row=None):
        tid = BS.ensure_lane_thread(self.directory, root, lane, row)
        return self.board_agent_key(B.read_thread(self.directory, tid)) is not None

    def board_agent_key(self, thread):
        return BS.agent_key(thread)

    def board_thread_of_item(self, root, item):
        lane = item.get('lane')
        row = (item.get('rows') or [None])[0]
        if lane:
            return BS.ensure_lane_thread(self.directory, root, lane, row)
        tid = self.items_evidence(item).get('tid')
        if tid and B.read_thread(self.directory, tid) is not None:
            return tid
        if row:
            work = BS.work_of_row(root, row)
            if work:
                return BS.ensure_investigation_thread(self.directory, root, work)
        return None

    def board_starter(self, thread):
        root = thread['repository']
        status = self.board_status(root, thread['work'])
        if status:
            import investigation_states as states
            who = states.origin(Path(root), status)
            if who and who.get('session') and who.get('runtime'):
                return dict(session=who['session'], runtime=who['runtime'])
        return {}

    def board_main_origin(self, thread):
        root = thread['repository']
        started = self.board_starter(thread)
        if started:
            return self.row_origin(started)
        row = thread.get('row')
        if row:
            return self.row_origin_of(Path(root), row)
        return None


    def board_sync(self, root):
        closed = {each['lane'] for each in records.lanes(Path(root)) if each.get('closed_at')}
        for item in V.input_records(Path(root)):
            if item.get('type') not in RECORDED_KINDS:
                continue
            lane = item.get('lane')
            if lane and lane in closed:
                tid = B.find(self.directory, root, BS.work_of_lane(root, lane)) or B.find(self.directory, root, lane)
                thread = B.read_thread(self.directory, tid) if tid else None
                if thread is None or thread['closed_at']:
                    continue
            elif item.get('status', 'pending') != 'pending':
                tid = BS.thread_of_item(self.directory, root, item)
                thread = B.read_thread(self.directory, tid) if tid else None
                if thread is None or thread['closed_at'] or item['id'] not in thread['items']:
                    continue
            tid = self.board_thread_of_item(root, item)
            if tid is None:
                continue
            self.board_record_item(root, tid, item)
        self.board_lanes(root)

    def board_item_for(self, item, thread):
        return 'kept' if item.get('kept') else 'main'

    def board_record_item(self, root, tid, item):
        identity = item['id']
        with B.locked(self.directory, tid) as thread:
            if thread is None:
                return
            for_whom = self.board_item_for(item, thread)
            if identity not in thread['items']:
                agent = self.board_agent_key(thread)
                evidence = self.items_evidence(item)
                asker = unshared(evidence['author']) if evidence.get('kind') in (BOARD_UP, BOARD_UP_MAIN) else None
                recipients = [agent] if agent and for_whom != 'kept' and agent != asker else []
                B.write_text(thread, kind=item['type'], author=asker or 'system',
                             body=clipped(item.get('decision', '')),
                             recipients=recipients, item=identity, once=f'item:{identity}')
                thread['items'][identity] = dict(state='pending', recipient=for_whom, type=item['type'],
                                                 evidence_kind=evidence.get('kind'))
            held = thread['items'][identity]
            status = item.get('status', 'pending')
            if status == 'answered' and held['state'] == 'pending':
                self.board_record_answer(root, thread, item, held)
            elif status == 'withdrawn' and held['state'] == 'pending':
                held['state'] = 'withdrawn'
                agent = self.board_agent_key(thread)
                B.write_text(thread, kind='withdrawal', author='system',
                             body=f"Item {identity} was withdrawn: {item.get('withdrawn') or 'its cause is gone'}.",
                             recipients=[agent] if agent and held['recipient'] != 'kept' else [], item=identity,
                             once=f'withdrawn:{identity}')

    def board_first_reached(self, thread, item):
        reached = []
        evidence = self.items_evidence(item)
        if evidence.get('kind') in (BOARD_UP, BOARD_UP_MAIN) and evidence.get('attempt'):
            reached.append(unshared(evidence['author']))
        elif evidence.get('kind') in ('worker-rest', 'worker-text') and evidence.get('role') is not None:
            reached.append(B.worker_key(thread['repository'], item.get('lane') or '', str(evidence.get('round')),
                                        evidence['role']))
        return reached

    def board_answerer(self, root, identity):
        try:
            return (Path(root) / ANSWERS / f'{identity}.author').read_text(encoding='utf-8').strip() or 'system'
        except (OSError, UnicodeError):
            return 'system'

    def board_record_answer(self, root, thread, item, held):
        identity = item['id']
        reached = self.board_first_reached(thread, item)
        author = self.board_answerer(root, identity)
        everyone = [key for key in B.participant_keys(thread) if key not in reached and key != author]
        held['state'] = 'answered'
        held['first_reached'] = reached
        held['answer_recipients'] = everyone
        B.write_text(thread, kind='answer', author=author, item=identity, once=f'answer:{identity}',
                     body=f"Answer to item {identity}:\n{clipped(item.get('answer', ''))}", recipients=everyone)

    def board_correct(self, root, item, words, author=None):
        tid = self.board_thread_of_item(root, item)
        if tid is None:
            return False
        with B.locked(self.directory, tid) as thread:
            held = (thread or {}).get('items', {}).get(item['id'])
            if thread is None or thread['closed_at'] or held is None:
                return False
            if held['state'] == 'pending':
                return False
            who = list(dict.fromkeys([*B.participant_keys(thread), *held.get('first_reached', []),
                                      *held.get('answer_recipients', [])]))
            author = author or 'system'
            who = [key for key in who if key != author]
            number = len(held.setdefault('corrections', [])) + 1
            held['corrections'].append(dict(at=B.now(), text=words))
            B.write_text(thread, kind='correction', author=author, item=item['id'], recipients=who,
                         body=f"Correction {number} to the answer to item {item['id']}:\n{clipped(words)}",
                         once=f"correction:{item['id']}:{number}")
        return True

    def board_open_lane(self, root, lane, row, kept_agent):
        tid = BS.ensure_lane_thread(self.directory, root, lane, row)
        with B.locked(self.directory, tid) as thread:
            agent = self.board_agent_key(thread)
            B.write_text(thread, kind='lane-open', author='system',
                         body=f"Row {row} is admitted and its lane {lane} is open.",
                         recipients=[agent] if agent and not kept_agent else [], once=f'open:{lane}')

    def board_rest(self, worker, rest, makes_item):
        tid = BS.ensure_lane_thread(self.directory, worker['repository'], worker['lane'], worker.get('row'))
        with B.locked(self.directory, tid) as thread:
            agent = self.board_agent_key(thread)
            status = 'unreadable (herdr could not show it)' if rest['status'] == 'unreadable' else rest['status']
            body = (f"The {worker['role']} of round {worker['round']} rests: it has not been seen working for 10 s "
                    f"and the round has accepted no report of it. Pane {worker['pane']}, status {status}."
                    + (f"\nIts screen is saved at {rest['screen']}." if rest.get('screen') else '')
                    + (f"\nIts last status line: {rest['line']}" if rest.get('line') else ''))
            B.write_text(thread, kind='rest', author='system', body=body, recipients=[agent] if agent else [],
                         once=f"rest:{worker['attempt']}:{rest['episode']}")

    def board_workers(self, root, lane, workers):
        BS.worker_recipients_changed(self.directory, root, lane, workers)

    def board_lanes(self, root):
        closed = {each['lane']: each for each in records.lanes(Path(root)) if each.get('closed_at')}
        for tid in B.all_ids(self.directory):
            thread = B.read_thread(self.directory, tid)
            if (thread is None or thread['closed_at'] or thread['repository'] != os.path.realpath(root)
                    or not thread['lanes'] or not all(lane in closed for lane in thread['lanes'])):
                continue
            with B.locked(self.directory, tid) as thread:
                for lane in thread['lanes']:
                    if f'merge:{lane}' in thread['keys']:
                        continue
                    if closed[lane].get('abandoned') or time.time() - lane_closed_at(closed[lane]) > 120:
                        agent = self.board_agent_key(thread)
                        B.write_text(thread, kind='lane-closed', author='system', once=f'merge:{lane}',
                                     recipients=[agent] if agent else [],
                                     body=f"Lane {lane} is closed" + (" without a merge." if closed[lane].get(
                                         'abandoned') else "."))
                if all(f'merge:{lane}' in thread['keys'] for lane in thread['lanes']) and B.can_close(thread):
                    thread['closed_at'] = B.now()

    def board_close_idle(self, root):
        for tid in B.all_ids(self.directory):
            thread = B.read_thread(self.directory, tid)
            if (thread is None or thread['closed_at'] or thread['lanes'] or thread['repository'] != os.path.realpath(root)
                    or thread['work'] not in {each['name'] for each in thread['inv']}):
                continue
            status = self.board_status(root, thread['work'])
            if status and status.get('agent_state') == 'ended':
                B.close(self.directory, tid)


    def serve_board_up(self, key, request):
        root = Path(request['repository'])
        lane, row = request.get('lane'), request.get('row')
        text = request['text']
        number = request.get('at')
        data = kept.load(root, lane) if lane else None
        who = request['author']
        carried = bool(data and not data.get('closed')
                       and who != B.inv_key(root, data['investigation']))
        decision = (f"Asked by {B.describe(who)} on the board, for the thread of {request['work']}:\n{text}")
        evidence = dict(kind=BOARD_UP if carried else BOARD_UP_MAIN, author=who, tid=request['tid'], at=number,
                        **self.board_worker_place(who))
        thread = B.read_thread(self.directory, request['tid'])
        started = self.board_starter(thread) if thread else {}
        self.store.delete('requests', key)
        self.escalate(root, row, lane, [BOARD_UP, request['tid'], who, text], decision, evidence,
                      request=dict(kind=BOARD_UP, **started))
        self.board_sync(root)

    def board_worker_place(self, who):
        parts = B.key_parts(who)
        if parts['kind'] != 'worker':
            return {}
        _, run, entry = self.board_worker_entry(Path(parts['repository']), parts['lane'], parts['round'],
                                                parts['role'])
        if entry is None:
            return {}
        return dict(run=str(run), attempt=entry['attempt_id'], round=parts['round'], role=parts['role'],
                    pane=entry.get('pane_id'))

    def board_worker_entry(self, root, lane, round_, role):
        import _run_state as R
        record = self.board_round_of(root, lane, round_)
        if record is None:
            return None, None, None
        run = Path(record['paths']['directory'])
        ledger = R.read_json(run / 'ledger.json') or {}
        return record, run, next((e for e in ledger.get('created', []) if e.get('role') == role
                          and str(e.get('round', record['round'])) == str(round_) and e.get('attempt_id')), None)

    def serve_board_addition(self, key, request):
        self.store.delete('requests', key)
        root = Path(request['repository'])
        text = (f"Addition to item {request['item']} from {B.describe(request['author'])}:\n{request['text']}")
        thread = B.read_thread(self.directory, request['tid'])
        if request.get('recipient') == 'kept':
            return
        origin = self.board_main_origin(thread) if thread else None
        if origin:
            self.notify(origin, str(root), text)


    def board_registry(self):
        try:
            data = self.store.read_state()
            return json.loads(data) if data else {}
        except (OSError, ValueError):
            return {}

    def board_deliver(self):
        notices = B.Notices(self.directory)
        for recipient, tids in sorted(B.recipients_with_unread(self.directory).items()):
            if not notices.due(recipient):
                continue
            parts = B.key_parts(recipient)
            try:
                if parts['kind'] == 'inv':
                    self.board_tell_agent(notices, recipient, parts, tids)
                else:
                    self.board_tell_worker(notices, recipient, parts, tids)
            except Exception as error:
                self.err(f'farm: the board notice for {recipient} was not put: {type(error).__name__}: {error}')

    def board_tell_agent(self, notices, recipient, parts, tids):
        import investigation_states as states
        import investigate as I
        root = Path(parts['repository'])
        name = parts['name']
        directory = I.run_path(root, name)
        if not (directory / 'status.json').is_file():
            return
        status = self.board_status(root, name)
        if status.get('agent_state') == 'ended':
            return
        herdr = status.get('herdr') or {}
        moved = self.board_moved(herdr)
        if moved:
            if not notices.moved_told(recipient, moved):
                notices.tell_moved(recipient, moved)
                thread = B.read_thread(self.directory, tids[0])
                origin = self.board_main_origin(thread) if thread else None
                if origin:
                    self.notify(origin, str(root),
                                f"The conversation of the agent of investigation {name} was moved to a background "
                                "session, so nothing is typed into its pane; its unread texts wait on the board.")
            return
        with I.accepting(directory):
            current = I.read_json(directory / 'status.json')
            if any(each.get('kind') == 'board' for each in states.pending_messages(current)):
                return
            states.add_message(directory, current, 'board', B.notice_text(self.directory, recipient, tids),
                               recipient=recipient, board=str(self.directory))
            I.write_json(directory / 'status.json', current)
        self.watch_pending(root, name)

    def board_moved(self, herdr):
        if herdr.get('host_agent'):
            return None
        import _turn
        try:
            entry = _turn.entry_of(herdr)
            session = _turn.session_of(entry)
            found = _turn.registered(session)
        except Exception:
            return None
        if not found:
            return None
        from harness.supervisor import claude_sessions
        parked = (claude_sessions.of_session(found) or {}).get('parkedJobId')
        return f"{found.get('key')}:{parked}" if parked else None

    def board_tell_worker(self, notices, recipient, parts, tids):
        root = Path(parts['repository'])
        lane, round_, role = parts['lane'], parts['round'], parts['role']
        import _run_state as R
        record, run, entry = self.board_worker_entry(root, lane, round_, role)
        if entry is None or R.wait_ended(run, entry['attempt_id']):
            return
        move = self.board_worker_moved(entry)
        if move:
            if not notices.moved_told(recipient, move):
                notices.tell_moved(recipient, move)
                thread = B.read_thread(self.directory, tids[0])
                origin = self.board_main_origin(thread) if thread else None
                if origin:
                    self.notify(origin, str(root), f"The conversation of the {role} of round {round_} of lane "
                                f"{lane} was moved to a background session, so nothing is typed into its pane; "
                                "its unread texts wait on the board.")
            return
        if any(held.get('kind') == 'send' and held.get('source') == 'board' and held.get('attempt') == entry['attempt_id']
               for _, held in self.store.all('workers')):
            return
        resting = R.stored_state(run, R.read_json(run / 'ledger.json')['run_id'])[0]['workers'].get(
            entry['attempt_id'], {}).get('rest')
        send = dict(kind='send', repository=str(root), lane=lane, row=record.get('row'), run=str(run),
                    attempt=entry['attempt_id'], round=record['round'], role=role, pane=entry.get('pane_id'),
                    item=None, words=B.notice_text(self.directory, recipient, tids), step=None, source='board',
                    recipient=recipient, rest=dict(line=resting.get('line')) if resting else None)
        self.store.add('workers', send)
        self.start_sends()

    def board_worker_moved(self, entry):
        registry = self.board_registry()
        work = (registry.get('work') or {}).get(entry['attempt_id']) or {}
        session = (registry.get('sessions') or {}).get(work.get('session') or '') or {}
        if not session:
            return None
        from harness.supervisor import claude_sessions
        parked = (claude_sessions.of_session(session) or {}).get('parkedJobId')
        return f"{session.get('key')}:{parked}" if parked else None

    def board_round_of(self, root, lane, round_):
        import _run_state as R
        directory = self.round_dir(root, lane)
        for each in sorted(Path(directory).glob('round-*.json'), reverse=True):
            record = R.read_json(each)
            if record and str(record.get('round')) == str(round_):
                return record
        return None

    def board_gone(self, recipient):
        parts = B.key_parts(recipient)
        if parts['kind'] == 'inv':
            if not self.board_agent_alive(parts['repository'], parts['name']):
                return True
            return bool(self.board_moved(self.board_status(parts['repository'], parts['name']).get('herdr') or {}))
        record = self.board_round_of(Path(parts['repository']), parts['lane'], parts['round'])
        if record is None:
            return True
        import _run_state as R
        run = Path(record['paths']['directory'])
        ledger = R.read_json(run / 'ledger.json') or {}
        entry = next((e for e in ledger.get('created', []) if e.get('role') == parts['role']
                      and e.get('attempt_id')), None)
        return entry is None or bool(R.wait_ended(run, entry['attempt_id'])) or bool(self.board_worker_moved(entry))

    def board_tick(self):
        if not self.board_any() and not self.served:
            return
        for root in list(self.served.values()):
            self.piece(f'board records of {root}', self.board_sync, root)
            self.piece(f'board close of {root}', self.board_close_idle, root)
        self.piece('board notices', self.board_deliver)
        self.piece('board sweep', B.sweep, self.directory, self.board_gone)


def lane_closed_at(lane):
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(lane['closed_at']).replace('Z', '+00:00')).timestamp()
    except (ValueError, KeyError):
        return 0
