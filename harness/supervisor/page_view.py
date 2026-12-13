from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
MARKER = '.agent-harness.json'
NOTICES_KEPT = 100


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def agent_state(runtime):
    if runtime.status in ('closed', 'ended'):
        return 'ended'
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
                repository=harness.get('repository') or start.get('cwd'), title=runtime.state.get('title'))


def repositories(resident, hosted):
    found = set(resident.engine.s.get('queues', {}))
    found.update(str(Path(each).resolve()) for each in resident.config.get('queues', []))
    found.update(row['repository'] for row in hosted if row['repository'])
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


def investigations(engine, root, hosted):
    rows = []
    for path in sorted(Path(root).glob('_dev/explore/*/status.json')):
        status = read_json(path, {})
        name = path.parent.name
        if not isinstance(status, dict) or status.get('agent_state') in (None, 'ended'):
            continue
        herdr = status.get('herdr') or {}
        agent = next((a for a in hosted if a['id'] == herdr.get('host_agent')), None)
        if agent is None:
            session = None
            ledger = read_json(herdr.get('ledger'), {}) if herdr.get('ledger') else {}
            for entry in ledger.get('created', []):
                value = (entry.get('agent_session') or {}).get('value')
                if entry.get('attempt_id') == herdr.get('attempt_id') and value:
                    session = engine.s['sessions'].get(f"{entry['agent_session'].get('agent')}:{value}")
            agent = dict(id=None, name=name, role='investigate', vendor=status.get('provider'),
                         state='ended' if herdr.get('host_agent') else session_state(session),
                         where='ended' if herdr.get('host_agent') else 'herdr',
                         slot=(session or {}).get('key'))
        rows.append(dict(name=name, state=status.get('agent_state'), agent=dict(agent, name=name)))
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
    """What an item kept with the investigate agent waits on."""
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
    """One line for each item of the lane that is with its investigate agent."""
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
        opened = [each for each in records.lanes(Path(root)) if not each.get('closed_at') and each.get('lane')]
    except Exception:
        opened = []
    workers = [w for w in engine.s['work'].values() if w.get('kind') == 'worker']
    named = {each['lane']: each for each in opened}
    for agent in hosted:
        if agent['repository'] == root and agent['lane']:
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
                               slot=worker['session']))
        rows.append(dict(lane=lane, row=opened_record.get('row'), round=record.get('round'), stage=record.get('stage'),
                         stop_state=record.get('stop_state'), reason=stop_reason(engine, root, lane, record),
                         waits=waits(root, lane),
                         agents=sorted(agents, key=lambda a: (str(a.get('round')), str(a.get('role'))))))
    return rows


def idle_commands(engine):
    """The commands found idle (command_watch.py), by the session of their agent."""
    now, found = engine.clock(), {}
    for entry in engine.s.get('idle_commands', {}).values():
        found.setdefault(entry['session'], []).append(dict(
            command=entry['command'], minutes=int((now - entry['since']) // 60),
            processes=[f'{name} {pid}' for pid, _, name in entry['processes']],
            stop_at=entry['deadline'], survivors=list(entry['survivors'])))
    return found


def place_commands(engine, shown, hosted):
    """Puts each idle command on its agent's row; an agent the page has no row for,
    as a main session in herdr, gets one under its repository."""
    found = idle_commands(engine)
    if not found:
        return
    sessions = engine.s['sessions']
    held = {s['hosted']: key for key, s in sessions.items() if s.get('hosted')}
    rows = [a for repo in shown for a in (*repo['mains'], *repo['others'],
            *(i['agent'] for i in repo['investigations']), *(a for lane in repo['lanes'] for a in lane['agents']))]
    placed = set()
    for row in (*rows, *hosted):
        key = held.get(row['id']) if row['id'] else row.get('slot')
        if key in found:
            row['commands'] = found[key]
            placed.add(key)
    for key in sorted(set(found) - placed):
        session = sessions.get(key) or {}
        work = engine.s['work'].get(session.get('worker')) or {}
        repository = str(Path(work.get('repository') or session.get('repository') or '/').resolve())
        repo = next((r for r in shown if r['path'] == repository), None)
        if repo is None:
            repo = dict(path=repository, name=Path(repository).name, startable=False, mains=[], investigations=[],
                        lanes=[], others=[])
            shown.append(repo)
        repo['others' if work else 'mains'].append(dict(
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
    forms = engine.s.get('command_forms')
    if forms and not forms.get('passed'):
        found.append(dict(id=f"command-forms:{forms['version']}", at=forms.get('at'), repository=None,
                          kind='command watch', lane=None, agent=None,
                          text=f"Claude Code {forms['version']} のコマンドは見張れていません（待機の通知も停止もしません）: "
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
    runtimes = list(resident.agents.runtimes.values()) if resident.agents is not None else []
    hosted = [hosted_row(r) for r in runtimes]
    shown = []
    for root in repositories(resident, hosted):
        mine = [a for a in hosted if a['repository'] == root]
        found_investigations = investigations(resident.engine, root, hosted)
        found_lanes = lanes(resident.engine, root, hosted)
        placed = {i['agent']['id'] for i in found_investigations if i['agent']['id']}
        placed.update(a['id'] for lane in found_lanes for a in lane['agents'] if a['id'])
        mains = [a for a in mine if a['role'] == 'main' and a['status'] != 'closed']
        others = [a for a in mine if a['id'] not in placed and a['role'] != 'main' and a['status'] != 'closed']
        startable = (Path(root) / MARKER).is_file()
        if not (startable or mine or found_investigations or found_lanes):
            continue
        shown.append(dict(path=root, name=Path(root).name, startable=startable, mains=mains,
                          investigations=found_investigations, lanes=found_lanes, others=others))
    place_commands(resident.engine, shown, hosted)
    return dict(repositories=shown, notices=notices(resident, hosted), agents=hosted)
