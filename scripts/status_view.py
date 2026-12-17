#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser

sys.dont_write_bytecode = True


def instant(value):
    try:
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return value if value.tzinfo else None
    except (ValueError, AttributeError, TypeError):
        return None


def attempt_key(entry):
    if entry.get('attempt_id'):
        return entry['attempt_id']
    identity = {k: entry.get(k) for k in ('name', 'pane_id', 'tab_id', 'created_at', 'report')}
    return 'legacy-' + hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]


class Reader:
    def __init__(self, root):
        self.root = root
        self.errors = []

    def path(self, value):
        path = Path(value).expanduser()
        return path if path.is_absolute() else self.root / path

    def error(self, path, error):
        self.errors.append({'path': str(path), 'error': str(error)})

    def text(self, path, quiet=False):
        try:
            return path.read_text(encoding='utf-8')
        except (OSError, UnicodeError) as exc:
            if not quiet:
                self.error(path, exc)
            return None

    def object(self, path):
        text = self.text(path)
        if text is not None:
            try:
                result = json.loads(text)
                if not isinstance(result, dict):
                    raise ValueError('expected a JSON object')
                return result
            except ValueError as exc:
                self.error(path, exc)
        return {}

    def records(self, path):
        text = self.text(path)
        records = []
        for number, line in enumerate((text or '').split('\n'), 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError('expected a JSON object')
                records.append(record)
            except ValueError as exc:
                self.error(path, f'line {number}: {exc}')
        return records

    def glob(self, directory, pattern):
        try:
            return sorted(p for p in directory.iterdir() if p.match(pattern))
        except OSError as exc:
            self.error(directory, exc)
            return []

    def mtime(self, path):
        try:
            return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        except OSError as exc:
            self.error(path, exc)
            return None


def _records():
    scripts = str(Path(__file__).resolve().parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import records
    return records


def stored(reader, kind):
    records = _records()
    read = {'rows': records.current_rows, 'inputs': records.input_items, 'lanes': records.lanes}[kind]
    try:
        return [r for r in read(reader.root) if isinstance(r, dict)]
    except records.RecordError as exc:
        reader.error(reader.root, exc)
        return []


def commit_times(reader, identities, directory="docs/human-input/items", *, status=None, field='id'):
    if not identities:
        return {}
    records = _records()
    try:
        listed = records.listing(reader.root, directory)
    except records.RecordError as exc:
        reader.error(reader.root / directory, exc)
        return {}
    found = {}
    for name, record in listed:
        identity = record.get(field)
        if identity not in identities:
            continue
        if status is not None and record.get('status') != status:
            found.pop(identity, None)
        elif identity not in found:
            try:
                found[identity] = (None if len(name) > 15 else
                                   datetime.strptime(name, '%Y%m%d-%H%M%S').astimezone().isoformat())
            except ValueError:
                found[identity] = None
    return {identity: stamp for identity, stamp in found.items() if stamp}


def round_records(reader, directory):
    found = []
    if not directory.exists():
        return found
    for path in reader.glob(directory, 'round-*.json'):
        match = re.fullmatch(r'round-(\d+)\.json', path.name)
        if match:
            found.append((int(match[1]), path, reader.object(path)))
    return found


def lane_number(lane):
    match = re.fullmatch(r'(.+)-(\d+)', lane or '')
    return (match[1], int(match[2])) if match else (lane, -1)


def escalation_reasons(item, rows, states, registry, rounds, reader):
    reasons = []
    name = item.get('lane')
    state = states.get(name)
    evidence = item.get('evidence')
    record = evidence.get('record') if isinstance(evidence, dict) else None
    asked = reader.path(record) if isinstance(record, str) and record else None
    number = re.fullmatch(r'round-(\d+)\.json', asked.name) if asked else None
    if state is not None:
        later = number and any(n > int(number[1]) for n, _, _ in rounds.get(name, []))
        live = isinstance(evidence, dict) and evidence.get('kind') in ('worker-rest', 'worker-text')
        if not live and (state.get('input') != item.get('id') or later):
            reasons.append('lane-advanced')
    if (state and state.get('state') == 'closed') or any(
            entry.get('lane') == name and entry.get('closed_at') for entry in registry):
        reasons.append('lane-closed')
    prefix, sequence = lane_number(name)
    identities = item.get('rows', [])
    recreated = any(s.get('row') in identities and lane_number(other)[0] == prefix
                    and lane_number(other)[1] > sequence for other, s in states.items())
    if state and state.get('round_dir') and asked and number:
        recreated |= reader.path(state['round_dir']).resolve() != asked.parent.resolve()
    if recreated:
        reasons.append('lane-recreated')
    if identities and all(rows.get(row, {}).get('status') == 'done' for row in identities):
        reasons.append('row-done')
    return reasons


def other_reasons(item, previous, rows, mine=lambda other: True):
    reasons = []
    identities = set(item.get('rows', []))
    if identities and all(rows.get(row, {}).get('status') in ('done', 'dropped') for row in identities):
        reasons.append('all rows are done or dropped')
    duplicates = [other for other in previous if other.get('type') == item.get('type')
                  and identities.intersection(other.get('rows', []))]
    if duplicates:
        named = [other['id'] for other in duplicates if mine(other)]
        hidden = len(duplicates) - len(named)
        if hidden:
            named.append(f'{hidden} of another session')
        reasons.append('overlaps pending input(s): ' + ', '.join(named))
    return reasons


def counted(reasons):
    return Counter(reason.split(':', 1)[0] for reason in reasons)


SESSION_KEYS = ('session', 'session_id', 'session_key', 'origin_session')


def own_part(value, current):
    def foreign(item):
        return isinstance(item, dict) and any(
            item.get(key) not in (None, '', current) for key in SESSION_KEYS)
    if isinstance(value, list):
        return [own_part(v, current) for v in value if not foreign(v)]
    if isinstance(value, dict):
        return {k: (own_part({s: v[s] for s in v if s == current}, current)
                    if k == 'sessions' and isinstance(v, dict) else own_part(v, current))
                for k, v in value.items() if not foreign(v)}
    return value


def own_lines(text, current, foreign=()):
    keys = [key for key in foreign if key and key != current]
    kept, block, header = [], None, None
    for line in text.split('\n'):
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if block is not None and indent > block:
            continue
        block = None
        if header is not None and indent <= header:
            header = None
        named = re.findall(r'\bsession(?:[ _-]?(?:id|key))?\b\W*([\w.-]+)', line, re.I)
        mine = bool(current) and current in line
        if (any(key in line for key in keys) or any(n != current for n in named)
                or (header is not None and not mine)):
            block = indent
            continue
        if re.search(r'\bsessions\b', line, re.I):
            header = indent
        kept.append(line)
    return kept


def supervisor_state(reader, current, foreign=()):
    path = reader.root / 'harness/supervisor/supervisor.py'
    if not path.exists():
        return {'state': 'not-installed', 'path': str(path)}
    try:
        result = subprocess.run([sys.executable, '-B', str(path), 'audit'], cwd=reader.root,
                                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'},
                                capture_output=True, text=True, timeout=5)
        if result.returncode:
            raise ValueError(result.stderr.strip() or f'audit exited {result.returncode}')
        try:
            data = json.loads(result.stdout)
        except ValueError:
            text = own_lines(result.stdout, current, foreign)
            return {'state': 'readable', 'source': 'audit', 'text': text,
                    'last_stored': 'last stored' in result.stdout.lower()}
        source = data.get('source', 'audit') if isinstance(data, dict) else 'audit'
        return {'state': 'readable', 'source': source, 'data': own_part(data, current)}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        reader.error(path, exc)
        return {'state': 'unreadable', 'path': str(path), 'error': str(exc)}


def supervisor_steps(reader):
    path = Path(__file__).resolve().parents[1] / 'harness/supervisor/store.py'
    try:
        spec = importlib.util.spec_from_file_location('supervisor_store', path)
        store = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(store)
        directory = store.state_directory()
        if not (directory / store.REGISTRY).exists():
            return []
        connection = store.Store(directory, readonly=True)
        try:
            return [entry for _, entry in connection.all('steps')]
        finally:
            connection.close()
    except Exception as exc:
        reader.error(path, exc)
        return []


LANDING_STEPS = frozenset({'check-only', 'landing', 'read-pr', 'follow-main', 'row-material'})


def lane_states(reader, root, lanes, inputs):
    entries = [e for e in supervisor_steps(reader) if e.get('lane')
               and str(Path(e.get('repository', '')).resolve()) == str(root)]
    items = {i.get('id'): i for i in inputs}
    states = {}
    for record in lanes:
        name = record.get('lane')
        if not name:
            continue
        state = dict(row=record.get('row_id'), round_dir=f'_dev/farm/rounds/{name}')
        entry = next((e for e in entries if e['lane'] == name and e.get('name') != 'send-text'), None)
        resting = next((i for i in inputs if i.get('lane') == name and i.get('status') == 'pending'
                        and isinstance(i.get('evidence'), dict) and i['evidence'].get('kind') == 'worker-rest'), None)
        if record.get('closed_at'):
            state['state'] = 'closed'
        elif entry and entry.get('status') == 'escalated':
            item = items.get(entry.get('escalation')) or {}
            evidence = item.get('evidence') if isinstance(item.get('evidence'), dict) else {}
            state.update(state='waiting', input=entry.get('escalation'), resume_kind=evidence.get('resume'),
                         stopped_at=item.get('created_at'))
        elif resting:
            state.update(state='waiting', input=resting.get('id'), resume_kind='resting',
                         stopped_at=resting.get('created_at'))
        elif entry:
            state['state'] = 'landing' if entry.get('name') in LANDING_STEPS else 'running'
        else:
            state['state'] = 'waiting'
        states[name] = state
    return states


def with_agent(reader, root, item):
    if not item.get('kept') or not item.get('lane'):
        return False
    path = root / '_dev/farm/controller/kept' / f"{item['lane']}.json"
    if not path.exists():
        return False
    held = reader.object(path)
    state = (held.get('items') or {}).get(item.get('id'), {}).get('state')
    return not held.get('closed') and state != 'main'


def parked_until(reader, root, item):
    path = root / '_dev/farm/controller/kept' / f"{item.get('lane')}.json"
    if not item.get('lane') or not path.exists():
        return None
    held = (reader.object(path).get('items') or {}).get(item.get('id'), {})
    return (held.get('parked') or {}).get('until')


def collect(root, *, now=None):
    root = Path(root).resolve()
    now = now or datetime.now().astimezone()
    reader = Reader(root)
    current_session = os.environ.get('CLAUDE_CODE_SESSION_ID') or os.environ.get('CODEX_THREAD_ID') or None
    rows = {row['id']: row for row in stored(reader, 'rows') if row.get('id')}
    requests = stored(reader, 'inputs')
    registry = stored(reader, 'lanes')
    rounds = {}
    states = lane_states(reader, root, registry, requests)

    def session(item, row_ids=()):
        if item.get('session'):
            return item['session']
        sessions = {rows[r].get('session') for r in row_ids if r in rows and rows[r].get('session')}
        return next(iter(sessions)) if len(sessions) == 1 else None

    def ours(item, row_ids=()):
        return session(item, row_ids) in (None, '', current_session)

    quiet = Reader(root)
    for name, state in states.items():
        history = []
        if state.get('round_dir'):
            source = reader if ours(state, [state.get('row')]) else quiet
            history = round_records(source, source.path(state['round_dir']))
        rounds[name] = sorted(history)

    others = {}

    def peer(key):
        return others.setdefault(key, {'pending_requests': 0, 'stale_counts': {}, 'workers': []})

    sections = {
        'waiting_owner': {'requests': [], 'stale_counts': {}, 'investigations': []},
        'waiting_main': {'requests': [], 'stale_counts': {}},
        'waiting_agent': {'requests': [], 'stale_counts': {}},
        'moving': {'lanes': [], 'investigations': [], 'workers': []},
        'stopped': {'items': []},
    }
    legacy = commit_times(reader, {i.get('id') for i in requests
                                if i.get('status') == 'pending' and not i.get('created_at')})
    previous = []
    for item in requests:
        if item.get('status') != 'pending':
            continue
        is_escalation = item.get('type') == 'ESCALATION'
        reasons = (escalation_reasons(item, rows, states, registry, rounds, reader) if is_escalation
                   else other_reasons(item, previous, rows,
                                     lambda other: ours(other, other.get('rows', []))))
        if not is_escalation and item.get('recipient', 'owner') == 'owner':
            previous.append(item)
        if not ours(item, item.get('rows', [])):
            summary = peer(session(item, item.get('rows', [])))
            summary['pending_requests'] += 1
            summary['stale_counts'] = dict(Counter(summary['stale_counts']) + counted(reasons))
            continue
        section = ('waiting_owner' if item.get('recipient', 'owner') == 'owner'
                   else 'waiting_main' if is_escalation and item.get('recipient') == 'session' else None)
        if section is None:
            continue
        if section == 'waiting_main' and with_agent(reader, root, item):
            section = 'waiting_agent'
        created = instant(item.get('created_at'))
        origin = 'created_at' if created else 'unknown'
        if not created and item.get('id') in legacy:
            created = instant(legacy[item['id']])
            origin = 'git-commit' if created else 'unknown'
        shown = dict(item, stale=bool(reasons), stale_reasons=reasons,
                     waited_seconds=max(0, (now - created).total_seconds()) if created else None,
                     time_source=origin, wait_started_at=created.isoformat() if created else None)
        if section == 'waiting_agent' and (until := parked_until(reader, root, item)):
            shown['parked_until'] = until
        sections[section]['requests'].append(shown)
        sections[section]['stale_counts'] = dict(Counter(sections[section]['stale_counts']) + counted(reasons))

    monitor = Path(os.environ.get('AGENT_HARNESS_INFRA_STATE_DIR',
                                  Path.home() / '.local/state/agent-harness/infrastructure'))
    events = reader.records(monitor / 'history.jsonl')

    def stopped(kind, item, stamp, **details):
        start = instant(stamp)
        related = []
        for event in events:
            begin, end = instant(event.get('start')), instant(event.get('end'))
            if (start and event.get('kind') in ('sleep', 'network') and begin
                    and begin < now and (end is None or end > start)):
                related.append(event)
        sections['stopped']['items'].append(dict(kind=kind, state=item,
                                                stopped_at=stamp, infrastructure=related, **details))

    for name, state in states.items():
        if not ours(state, [state.get('row')]):
            continue
        history = rounds.get(name, [])
        latest = history[-1] if history else None
        moved = reader.mtime(latest[1]) if latest else None
        if state.get('state') in ('starting', 'running', 'landing'):
            sections['moving']['lanes'].append(dict(lane=name, row=state.get('row'),
                state=state['state'], round=latest[0] if latest else None, last_moved_at=moved))
        status = state.get('state')
        if status == 'waiting':
            status = state.get('resume_kind')
        if state.get('state') == 'closed':
            continue
        if status in ('blocked', 'stop', 'terminal', 'resting'):
            stopped('lane', status, state.get('stopped_at') or moved, lane=name, row=state.get('row'),
                input=state.get('input'))
    blocked_times = commit_times(reader, {r['id'] for r in rows.values() if r.get('status') == 'blocked'},
                                 'docs/rows', status='blocked')
    for row in rows.values():
        if row.get('status') == 'blocked' and ours(row):
            stopped('row', 'blocked', row.get('blocked_at') or row.get('updated_at') or blocked_times.get(row['id']),
                    row=row['id'], reason=row.get('reason'))

    for directory in reader.glob(root / '_dev/explore', '*'):
        if not directory.is_dir():
            continue
        path = directory / 'status.json'
        if not path.exists():
            continue
        probe = Reader(root)
        status = probe.object(path)
        spec = status.get('spec') or f'docs/specs/{directory.name}.md'
        associated = [r['id'] for r in rows.values() if r.get('spec') == spec]
        if not ours(status, associated):
            continue
        reader.errors.extend(probe.errors)
        shown = dict({k: v for k, v in status.items() if k != 'agent_state'}, name=directory.name)
        agent_state = status.get('agent_state')
        if agent_state in ('adopted', 'ended'):
            continue
        if agent_state == 'adopting':
            sections['moving']['investigations'].append(shown)
        else:
            sections['waiting_owner']['investigations'].append(dict(shown, waits_for=['/inv adopt']))

    workers_root = Path(os.environ.get('HERDR_OPS_RUNS_ROOT', Path.home() / '.local/state/herdr-ops/runs'))
    ledgers = set()

    def subdirectories(directory):
        return [p for p in reader.glob(directory, '*') if p.is_dir()]

    for base in (workers_root, root / '_dev/farm/rounds'):
        if not base.exists():
            if base == workers_root:
                reader.error(base, 'directory is missing')
            continue
        for run in subdirectories(base):
            children = subdirectories(run)
            rounds_below = [p for child in children for p in subdirectories(child)
                            if re.fullmatch(r'round-\d+', p.name)]
            for directory in [run, *children, *rounds_below]:
                for file in reader.glob(directory, '*'):
                    if file.name == 'ledger.json' or file.name.endswith(('-ledger.json', '.ledger')):
                        ledgers.add(file.resolve())
                    elif file.name == 'run-owner.json':
                        named = reader.object(file).get('created_file')
                        if isinstance(named, str) and named:
                            ledgers.add((directory / named).resolve())
    for path in sorted(ledgers):
        ledger = reader.object(path)
        if ledger.get('cleaned_at'):
            continue
        saved = {}
        for filename in ('wait-state.json', 'wait-journal.json'):
            candidate = path.parent / filename
            if candidate.exists():
                data = reader.object(candidate)
                saved = data.get('state', data)
        for entry in ledger.get('created', []):
            if not isinstance(entry, dict):
                reader.error(path, 'worker is not an object')
                continue
            ownership = {**ledger, **entry}
            lane_binding = entry.get('lane') or {}
            lane_name = lane_binding.get('name') if isinstance(lane_binding, dict) else lane_binding
            bound_repo = lane_binding.get('repo') if isinstance(lane_binding, dict) else None
            if bound_repo and reader.path(bound_repo).resolve() != root.resolve():
                lane_name = None
            elif not lane_name:
                lane_name = next((name for name, state in states.items()
                                  if state.get('round_dir') and reader.path(state['round_dir']).resolve()
                                  in path.parents), None)
            lane_state = states.get(lane_name, {})
            row_id = lane_state.get('row')
            if not ownership.get('session') and lane_state.get('session'):
                ownership['session'] = lane_state['session']
            worker = saved.get('workers', {}).get(attempt_key(entry), {})
            error = worker.get('error')
            error = {'WORKER_BLOCKED': 'blocked', 'NEEDS_DECISION': 'needs-decision'}.get(
                error, str(error).lower().replace('_', '-')) if error else None
            state = (worker.get('terminal')
                     or error or worker.get('pane_status') or worker.get('state')
                     or entry.get('spawn_state') or 'unknown')
            owner = session(ownership, [row_id])
            mine = owner not in (None, '') and ours(ownership, [row_id])
            if worker.get('terminal') and (owner in (None, '') or mine):
                continue
            status_path = entry.get('status_file') or (entry.get('report', '') + '.status' if entry.get('report') else None)
            last_status = None
            if status_path and not worker.get('terminal'):
                text = reader.text(reader.path(status_path), quiet=not mine)
                lines = (text or '').split('\n')
                last_status = next((line for line in reversed(lines) if line.strip()), None)
                if last_status:
                    kind = last_status.split(':', 1)[0]
                    if kind in ('needs-decision', 'blocked'):
                        state = kind
            short = {'name': entry.get('name'), 'state': state}
            if owner in (None, ''):
                sections['moving']['workers'].append(dict(short, source='stored', session=None))
            elif mine:
                sections['moving']['workers'].append(dict(entry, **short, source='stored', last_status=last_status, ledger=str(path)))
            else:
                peer(owner)['workers'].append(short)
    return dict(generated_at=now.isoformat(), session=current_session, sections=sections,
                other_sessions=others, supervisor=supervisor_state(reader, current_session, others), unreadable=reader.errors)


def render(result):
    lines = [f"As of {result['generated_at']}; session {result['session'] or 'unassigned'}"]
    for name, label in [('waiting_owner', 'Waiting for the owner (私待ち)'),
                        ('waiting_main', 'Waiting for main (main 待ち)'),
                        ('waiting_agent', 'Waiting for an investigation agent (調査エージェント待ち)'),
                        ('moving', 'Moving (動いているもの)'), ('stopped', 'Stopped (止まっているもの)')]:
        lines.append(label)
        section = result['sections'][name]
        for category, items in section.items():
            if category == 'stale_counts':
                lines.append('  stale counts: ' + (json.dumps(items, ensure_ascii=False) if items else 'none'))
                continue
            for item in items:
                lines.append('  ' + category + ': ' + json.dumps(item, ensure_ascii=False))
        if not any(v for k, v in section.items() if k != 'stale_counts'):
            lines.append('  none')
    lines.append('Other sessions: ' + json.dumps(result['other_sessions'], ensure_ascii=False))
    lines.append('Supervisor: ' + json.dumps(result['supervisor'], ensure_ascii=False))
    for error in result['unreadable']:
        lines.append('Unreadable: ' + error['path'] + ': ' + error['error'])
    return '\n'.join(lines)


def main(argv=None):
    parser = OneLineParser()
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    result = collect(Path(__file__).resolve().parents[1])
    print(json.dumps(result, ensure_ascii=False) if args.json else render(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
