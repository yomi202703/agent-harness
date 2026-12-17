from __future__ import annotations

import functools
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
MARKER = '.agent-harness.json'
NOTICES_KEPT = 100


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


@functools.lru_cache(maxsize=1024)
def checkout_of(directory):
    try:
        done = subprocess.run(['git', '-C', directory, 'rev-parse', '--path-format=absolute', '--show-toplevel',
                               '--git-common-dir'], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None, None
    lines = done.stdout.splitlines()
    if done.returncode or len(lines) != 2:
        return None, None
    return str(Path(lines[0]).resolve()), str(Path(lines[1]).parent.resolve())


def home_checkout(config):
    named = (config.get('page') or {}).get('home')
    return str(Path(named).resolve()) if named else checkout_of(str(ROOT))[1]


def agent_state(runtime):
    if runtime.status == 'closed':
        return 'ended'
    if runtime.status == 'ended':
        return 'failed'
    if runtime.status != 'attached':
        return 'unknown'
    if runtime.state['requests']:
        return 'asking'
    if runtime.state['turn_open']:
        return 'working'
    return 'limit' if runtime.state.get('limit') else 'waiting'


def session_state(session):
    if not session:
        return 'unknown'
    if session.get('liveness') == 'closed':
        return 'ended'
    return {'working': 'working', 'waiting': 'waiting', 'blocked': 'asking'}.get(session.get('response'), 'unknown')


def hosted_row(runtime):
    start = runtime.agent.start
    harness = start.get('harness') or {}
    return dict(id=runtime.agent.id, name=harness.get('name') or runtime.state.get('title') or runtime.agent.id,
                role=harness.get('role') or start.get('role'), vendor=start.get('vendor'), state=agent_state(runtime),
                status=runtime.status, created=start.get('created'), lane=harness.get('lane'),
                round=harness.get('round'), investigation=harness.get('investigation'),
                repository=harness.get('repository') or (checkout_of(start['cwd'])[1] if start.get('cwd') else None),
                title=runtime.state.get('title'))


def repositories(resident, hosted, others):
    found = set(resident.engine.s.get('queues', {}))
    found.update(str(Path(each).resolve()) for each in resident.config.get('queues', []))
    found.update(row['repository'] for row in (*hosted, *others) if row['repository'])
    if not resident.config:
        try:
            sys.path.append(str(ROOT / 'harness/farm'))
            import home
            from harness.supervisor.supervisor import main_root
            checkout = main_root(ROOT)
            found.add(str(checkout))
            found.update(str(each) for each in home.listed(checkout))
        except Exception:
            pass
    return sorted((path for path in found if Path(path).is_dir()), key=lambda p: (Path(p).name, p))


LEDGERS = {}


def ledger_sessions(roots):
    from harness.supervisor.supervisor import entry_session, session_key
    held = set()
    for root in roots:
        for path in Path(root).glob('_dev/explore/*/herdr/ledger.json'):
            try:
                stamp = path.stat().st_mtime_ns
                if LEDGERS.get(path, (None,))[0] != stamp:
                    keys = set()
                    for entry in read_json(path, {}).get('created', []):
                        session = entry_session(entry) or {}
                        try:
                            keys.add(session_key(session.get('agent') or entry.get('kind'), session.get('value')))
                        except ValueError:
                            pass
                    LEDGERS[path] = stamp, keys
                held.update(LEDGERS[path][1])
            except (OSError, AttributeError, TypeError):
                continue
    return held


TITLES = None


def session_title(session):
    global TITLES
    from harness.page import transcripts
    if TITLES is None:
        TITLES = transcripts.Titles()
    return TITLES.get(session.get('runtime'), session.get('native'), session.get('config_dir'))


def herdr_sessions(engine):
    workers = {work.get('session') for work in engine.s['work'].values()}
    rows = []
    for key, session in engine.s['sessions'].items():
        if session.get('hosted') or session.get('worker') or key in workers or not session.get('pane') \
                or session.get('liveness') != 'open' or session.get('identity') != 'confirmed' \
                or not session.get('repository'):
            continue
        checkout, repository = checkout_of(session['repository'])
        if repository:
            rows.append(dict(id=None, slot=key, native=session.get('native'), name=session.get('name'),
                             vendor=session.get('runtime'), state=session_state(session), where='herdr',
                             repository=repository, checkout=checkout))
    return rows


def session_in_herdr(engine, slot):
    session = engine.s['sessions'].get(slot)
    if not session or session.get('hosted') or session.get('runtime') not in ('claude', 'codex'):
        raise ValueError('herdr で動いているその会話はありません')
    return dict(session)


def investigations(engine, root, hosted):
    from harness.supervisor.supervisor import entry_session, session_key
    rows = []
    for path in sorted(Path(root).glob('_dev/explore/*/status.json')):
        status = read_json(path, {})
        name = path.parent.name
        if not isinstance(status, dict) or status.get('agent_state') in (None, 'ended'):
            continue
        herdr = status.get('herdr') or {}
        agent = next((a for a in hosted if a['id'] == herdr.get('host_agent')), None)
        if herdr.get('host_agent') and (agent is None or agent['status'] == 'closed'):
            continue
        if agent is None:
            key = session = None
            ledger = read_json(herdr.get('ledger'), {}) if herdr.get('ledger') else {}
            for entry in ledger.get('created', []):
                recorded = entry_session(entry) or {}
                value = recorded.get('value')
                if entry.get('attempt_id') == herdr.get('attempt_id') and value:
                    try:
                        key = session_key(recorded.get('agent') or entry.get('kind'), value)
                    except ValueError:
                        continue
                    session = engine.s['sessions'].get(key)
            agent = dict(id=None, name=name, role='investigate', vendor=status.get('provider'),
                         state=session_state(session), where='herdr', slot=key)
        row = dict(name=name, state=status.get('agent_state'), agent=dict(agent, name=name))
        if status.get('spec'):
            row['spec'] = status['spec']
        rows.append(row)
    return rows


def round_record(root, lane):
    found = []
    rounds = Path(root) / '_dev/farm/rounds'
    for directory in [rounds / lane, *sorted(rounds.glob(f'{lane}-c*'))]:
        for path in directory.glob('round-*.json'):
            try:
                found.append((path.stat().st_mtime, path))
            except OSError:
                pass
    return read_json(max(found)[1], {}) if found else {}


def worker_follow(record, attempt):
    try:
        run = Path(record['paths']['directory'])
        state = (read_json(run / 'wait-journal.json', None) or {}).get('state') or read_json(run / 'wait-state.json', {})
        follow = ((state.get('workers') or {}).get(attempt) or {}).get('follow') or {}
    except (KeyError, TypeError, AttributeError):
        return None
    judged = follow.get('judged') or {}
    if not follow:
        return None
    return dict(outcome=judged.get('outcome'), line=judged.get('line'), last_text_at=follow.get('last_text_at'))


def stop_reason(engine, root, lane, record):
    items = [n for n in engine.s['notices'].values()
             if n.get('repository') == root and n['record'].get('lane') == lane and not n.get('resolved')
             and n['record'].get('type') == 'ESCALATION' and n['record'].get('status', 'pending') == 'pending']
    if items:
        newest = max(items, key=lambda n: n.get('detected', 0))
        return newest['record'].get('decision') or newest['record'].get('request')
    if record.get('stop_state'):
        question = record.get('question') or {}
        error = record.get('error') or {}
        return question.get('line') or ': '.join(str(x) for x in (error.get('code'), error.get('message')) if x) \
            or record['stop_state']
    return None


BLOCKED = {
    'gone': 'エージェントがいないため、届けられずに待っています',
    'moved': 'エージェントの会話がバックグラウンドに移ったため、届けられずに待っています',
    'unshown': 'エージェントの状態が読めないため、届けられずに待っています',
    'unsent': '送信に失敗したため、送り直すのを待っています',
    'unstarted': '送った内容への着手が確認できないため、送り直すのを待っています（タブで届いたか確認できます）',
}


def waiting_on(record):
    if record.get('parked'):
        return f"エージェントが次の操作まで保留（park）しています: {record['parked'].get('until')}"
    if record.get('stopped') == 'error':
        return 'エラーで止まったエージェントを待っています。エージェントのタブにメッセージを送ると再開します'
    if record.get('blocked') in BLOCKED:
        return BLOCKED[record['blocked']]
    if record.get('stopped') == 'interrupted':
        return '中断されたエージェントの次のターンを待っています'
    if record.get('state') == 'testing':
        return 'レーンのテストの終了を待っています'
    if record.get('state') == 'asked':
        return 'エージェントのタブでのオーナーの回答を待っています'
    if record.get('background'):
        return 'エージェントのバックグラウンド作業の終了を待っています'
    if record.get('silent'):
        return 'エージェントは回答せずにターンを終えました。回答を待っています'
    if record.get('state') == 'new':
        return 'エージェントに届けるのを待っています'
    return 'エージェントの回答を待っています'


def waits(root, lane):
    try:
        sys.path.append(str(ROOT / 'harness/farm'))
        import kept
        data = kept.load(Path(root), lane)
        if not data or data.get('closed'):
            return []
        return [waiting_on(record) for record in data['items'].values()
                if record.get('state') not in ('ended', 'main')]
    except Exception:
        return []


def lanes(engine, root, hosted):
    try:
        sys.path.append(str(ROOT / 'scripts'))
        import records
        recorded = [each for each in records.lanes(Path(root)) if each.get('lane')]
    except Exception:
        recorded = []
    opened = [each for each in recorded if not each.get('closed_at')]
    closed = {each['lane'] for each in recorded if each.get('closed_at')}
    hosted = [a for a in hosted if a['status'] != 'closed']
    workers = [w for w in engine.s['work'].values() if w.get('kind') == 'worker']
    named = {each['lane']: each for each in opened}
    for agent in hosted:
        if agent['repository'] == root and agent['lane'] and agent['lane'] not in closed:
            named.setdefault(agent['lane'], dict(lane=agent['lane']))
    rows = []
    for lane, opened_record in sorted(named.items()):
        record = round_record(root, lane)
        agents = [a for a in hosted if a['repository'] == root and a['lane'] == lane]
        for worker in workers:
            if worker.get('lane') != lane or not worker.get('session'):
                continue
            session = engine.s['sessions'].get(worker['session'])
            if session and session.get('hosted'):
                continue
            agents.append(dict(id=None, name=worker.get('name') or worker.get('role'), role=worker.get('role'),
                               round=worker.get('loop_round') or worker.get('round'), where='herdr',
                               vendor=(session or {}).get('runtime'), state=session_state(session),
                               slot=worker['session'], follow=worker_follow(record, worker.get('id'))))
        rows.append(dict(lane=lane, row=opened_record.get('row'), spec=opened_record.get('spec'),
                         round=record.get('round'), stage=record.get('stage'),
                         stop_state=record.get('stop_state'), reason=stop_reason(engine, root, lane, record),
                         waits=waits(root, lane),
                         agents=sorted(agents, key=lambda a: (str(a.get('round')), str(a.get('role'))))))
    return rows


def idle_commands(engine):
    now, found = engine.clock(), {}
    for entry in engine.s.get('idle_commands', {}).values():
        found.setdefault(entry['session'], []).append(dict(
            command=entry['command'], minutes=int((now - entry['since']) // 60),
            processes=[f'{name} {pid}' for pid, _, name in entry['processes']],
            stop_at=entry['deadline'], survivors=list(entry['survivors'])))
    return found


def agent_rows(engine, shown, hosted):
    held = {s['hosted']: key for key, s in engine.s['sessions'].items() if s.get('hosted')}
    rows = [a for repo in shown for a in (*repo['mains'], *repo['others'],
            *(i['agent'] for i in repo['investigations']), *(a for lane in repo['lanes'] for a in lane['agents']))]
    return [(row, held.get(row['id']) if row['id'] else row.get('slot')) for row in (*rows, *hosted)]


def place_patrol(resident, shown, hosted):
    patrol = getattr(resident, 'patrol', None)
    if patrol is None:
        return
    for row, key in agent_rows(resident.engine, shown, hosted):
        found = patrol.row_of(key) if key else None
        if found:
            row['patrol'] = found


def place_commands(engine, shown, hosted):
    found = idle_commands(engine)
    if not found:
        return
    sessions = engine.s['sessions']
    placed = set()
    for row, key in agent_rows(engine, shown, hosted):
        if key in found:
            row['commands'] = found[key]
            placed.add(key)
    for key in sorted(set(found) - placed):
        session = sessions.get(key) or {}
        if session.get('hosted'):
            continue
        work = engine.s['work'].get(session.get('worker')) or {}
        where = work.get('repository') or session.get('repository')
        repository = checkout_of(str(where))[1] if where else None
        if repository is None:
            continue
        repo = next((r for r in shown if r['path'] == repository), None)
        if repo is None:
            repo = dict(path=repository, name=Path(repository).name, home=False, startable=False, mains=[],
                        investigations=[], lanes=[], others=[])
            shown.append(repo)
        repo['others'].append(dict(
            id=None, slot=key, name=work.get('name') or session.get('name') or key[:20], role=work.get('role'),
            vendor=session.get('runtime'), state=session_state(session), where='herdr', commands=found[key]))


def notices(resident, hosted):
    engine = resident.engine

    def pointed(repository, lane=None, session=None):
        held = (engine.s['sessions'].get(session) or {}).get('hosted') if session else None
        if held:
            return held
        alive = [a for a in hosted if a['repository'] == repository and a['state'] != 'ended']
        for wanted in ([a for a in alive if lane and a['lane'] == lane],
                       [a for a in alive if a['role'] == 'main']):
            if wanted:
                return max(wanted, key=lambda a: a.get('created') or 0)['id']
        return None

    found = []
    for notice in engine.s['notices'].values():
        record = notice['record']
        if notice.get('resolved') or record.get('status', 'pending') != 'pending' \
                or record.get('recipient', 'owner') != 'owner':
            continue
        found.append(dict(id=notice['key'], at=notice.get('detected'), repository=notice.get('repository'),
                          kind=record.get('type'), lane=record.get('lane'),
                          text=record.get('decision') or record.get('request') or record.get('type'),
                          agent=pointed(notice.get('repository'), record.get('lane'), notice.get('origin'))))
    for record, name, prefix in (('command_forms', 'Claude Code', 'command-forms'),
                                 ('codex_command_forms', 'Codex', 'codex-command-forms')):
        forms = engine.s.get(record)
        if forms and not forms.get('passed'):
            found.append(dict(id=f"{prefix}:{forms['version']}", at=forms.get('at'), repository=None,
                              kind='command watch', lane=None, agent=None,
                              text=f"{name} {forms['version']} のコマンドは見張れていません（待機の通知も停止もしません）: "
                                   f"{forms.get('reason')}"))
    if resident.agents is not None:
        try:
            raised = (resident.agents.root / 'owner-notices.jsonl').read_text().splitlines()[-NOTICES_KEPT:]
        except OSError:
            raised = []
        for line in raised:
            try:
                each = json.loads(line)
            except ValueError:
                continue
            row = next((a for a in hosted if a['id'] == each.get('agent')), None)
            found.append(dict(id=f"agent:{each.get('agent')}:{each.get('at')}", at=each.get('at'),
                              repository=(row or {}).get('repository'), kind='agent host', lane=None,
                              text=each.get('reason'), agent=each.get('agent')))
    return sorted(found, key=lambda n: n.get('at') or 0, reverse=True)[:NOTICES_KEPT]


def view(resident):
    engine = resident.engine
    runtimes = list(resident.agents.runtimes.values()) if resident.agents is not None else []
    hosted = [hosted_row(r) for r in runtimes]
    herdr = herdr_sessions(engine)
    home = home_checkout(resident.config)
    roots = repositories(resident, hosted, herdr)
    bound = ledger_sessions(roots)
    shown = []
    for root in roots:
        mine = [a for a in hosted if a['repository'] == root and a['status'] != 'closed']
        found_investigations = investigations(engine, root, hosted)
        found_lanes = lanes(engine, root, hosted)
        placed = {i['agent']['id'] for i in found_investigations if i['agent']['id']}
        placed.update(a['id'] for lane in found_lanes for a in lane['agents'] if a['id'])
        mains = [a for a in mine if a['role'] == 'main' and root == home]
        listed = {a['id'] for a in mains} | placed
        others = [a for a in mine if a['id'] not in listed]
        slots = {i['agent'].get('slot') for i in found_investigations}
        for row in herdr:
            if row['repository'] != root or row['slot'] in bound or row['slot'] in slots:
                continue
            shaped = {k: v for k, v in row.items() if k != 'checkout'}
            title = session_title(engine.s['sessions'][row['slot']])
            if row['checkout'] == home:
                mains.append(dict(shaped, role='main', name=row['name'] or 'main', title=title))
            else:
                others.append(dict(shaped, role=None, name=row['name'] or row['slot'][:20], title=title))
        startable = (Path(root) / MARKER).is_file()
        if not (startable or mine or mains or others or found_investigations or found_lanes):
            continue
        shown.append(dict(path=root, name=Path(root).name, home=root == home, startable=startable, mains=mains,
                          investigations=found_investigations, lanes=found_lanes, others=others))
    place_commands(engine, shown, hosted)
    place_patrol(resident, shown, hosted)
    return dict(repositories=shown, notices=notices(resident, hosted), agents=hosted)
