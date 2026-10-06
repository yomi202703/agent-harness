"""Detectors over the parser interface; policy defaults are intentionally permissive."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import posixpath
import re

from parser import canonical, mcp_server
from wait_poll import WaitClassifier, wall_span

CATEGORIES = ('reread', 'repeat_call', 'retry_loop', 'oversized_output', 'unused_config', 'wait_poll')


@dataclass
class Policy:
    reread_min_overlap: int = 1
    repeat_min_count: int = 2
    retry_window: int = 5
    retry_similarity: float = 0.6
    output_bytes: int = 8000


def path_identity(arguments, cwd):
    path = arguments.get('file_path') or arguments.get('notebook_path') or arguments.get('path')
    if not isinstance(path, str) or not path:
        return None
    return posixpath.normpath(path if path.startswith('/') else posixpath.join(cwd, path))


def read_range(arguments):
    start = arguments.get('offset', 1)
    limit = arguments.get('limit')
    if not isinstance(start, int) or start < 0:
        return None
    if limit is not None and (not isinstance(limit, int) or limit < 1):
        return None
    # Claude's start-of-file request is also accepted as offset 0.
    start = max(1, start)
    return start, start + limit - 1 if limit is not None else None


def read_identity(arguments):
    """Return basis and disjoint inclusive intervals; opaque pages match only themselves."""
    if 'pages' not in arguments:
        bounds = read_range(arguments)
        return ('lines', (bounds,)) if bounds else None
    value = arguments['pages']
    if isinstance(value, str):
        intervals = []
        for part in value.split(','):
            match = re.fullmatch(r'\s*([1-9]\d*)\s*(?:-\s*([1-9]\d*)\s*)?', part)
            if not match:
                break
            start, end = int(match[1]), int(match[2] or match[1])
            if end < start:
                break
            intervals.append((start, end))
        else:
            merged = []
            for start, end in sorted(intervals):
                if merged and start <= merged[-1][1] + 1:
                    merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
                else:
                    merged.append((start, end))
            return 'pages', tuple(merged)
    return 'opaque_pages', canonical(value)


def covered_read(call, result=None):
    requested = read_identity(call.data['arguments'])
    if result is None:
        return requested, 'requested_missing_result'
    if error_result(result.data, 'Read'):
        return requested, 'requested_error'
    coverage = result.data.get('line_coverage', {})
    if requested and requested[0] == 'lines' and coverage.get('ranges'):
        return ('lines', tuple(tuple(x) for x in coverage['ranges'])), coverage['basis']
    return requested, ('requested_pages' if requested and requested[0] != 'lines'
                       else 'requested_no_line_numbers')


def read_overlap(a, b):
    if a[0] != b[0]:
        return 0
    if a[0] == 'opaque_pages':
        return None if a[1] == b[1] else 0
    total = 0
    for x in a[1]:
        for y in b[1]:
            common = overlap(x, y)
            if common is None:
                return None
            total += common
    return total


def output_kind(call, value):
    """Separate observable media/PDF payloads; never infer bytes saved."""
    def media(v):
        if isinstance(v, dict):
            return v.get('type') in ('image', 'document') or any(media(x) for x in v.values())
        return isinstance(v, list) and any(media(x) for x in v)
    if media(value):
        return 'media'
    args = call.data['arguments'] if call else {}
    path = args.get('file_path', '')
    if call and call.data['name'] == 'Read' and isinstance(path, str) and path.lower().endswith('.pdf'):
        return 'pdf'
    return 'text_or_other'


def overlap(a, b):
    ends = [v for v in (a[1], b[1]) if v is not None]
    return max(0, min(ends) - max(a[0], b[0]) + 1) if ends else None


def similar(a, b):
    if a == b:
        return 1.0
    x, y = (set(re.findall(r'[\w./-]+', canonical(v).lower())) for v in (a, b))
    return len(x & y) / len(x | y) if x | y else 0.0


def error_result(data, tool):
    if data.get('is_error'):
        return True
    value = data.get('content')
    if isinstance(value, dict):
        if value.get('error') or value.get('is_error'):
            return True
        if any(isinstance(value.get(k), (int, float)) and value[k] != 0 for k in ('exitCode', 'exit_code')):
            return True
    if isinstance(value, list):
        return any(error_result({'content': x.get('text', x)}, tool) for x in value if isinstance(x, dict))
    if tool == 'Bash' and isinstance(value, str):
        return bool(re.search(r'(?im)^\s*(?:Exit code[: ]+|.*?exited with (?:code|status)\s+)([1-9]\d*)\b', value))
    return False


def content_size(value):
    return len((value if isinstance(value, str) else canonical(value)).encode('utf-8'))


def finding(category, transcript, event, details, related=()):
    return {'schema_version': 1, 'category': category, 'session_id': transcript.session_id,
            'project': transcript.project, 'context': event.context,
            'isSidechain': event.sidechain, 'source_session_id': event.source_session,
            'agent_id': event.agent_id, 'locator': event.locator,
            'related': list(related), 'details': details}


def detect(transcript, policy, classifier=None):
    classifier = classifier if classifier is not None else WaitClassifier()
    episodes = {}
    rows = []
    contexts = defaultdict(lambda: {'calls': {}, 'repeats': {}, 'reads': defaultdict(list),
                                    'errors': [], 'index': 0, 'epoch': 0, 'versions': Counter(), 'realized': set()})
    output_total = 0
    offers, used, visible = {}, set(), set()
    for e in transcript.events:
        s = contexts[e.context]
        if e.kind == 'compact':
            s['reads'].clear()
            s['epoch'] += 1
            episodes.pop(e.context, None)
        elif e.kind == 'edit':
            path = path_identity({'path': e.data['path']}, e.data['cwd'])
            s['reads'].pop(path, None)
            s['versions'][path] += 1
        elif e.kind == 'inventory':
            visible.add(e.data['kind'])
        elif e.kind == 'offer':
            offers.setdefault((e.data['kind'], e.data['name']), (transcript, e))
        elif e.kind == 'invoke':
            used.add((e.data['kind'], e.data['name']))
        elif e.kind == 'call':
            s['index'] += 1
            name, args = e.data['name'], e.data['arguments']
            classified = classifier.classify(args) if name == 'Bash' else None
            if classified is not None:
                rule, seconds = classified
                episode = episodes.get(e.context)
                if episode is None or s['index'] - episode['index'] > 3:
                    row = finding('wait_poll', transcript, e,
                                  {'cycles': 0, 'foreground_idle_seconds': 0, 'background_timer_seconds': 0,
                                   'first_locator': e.locator, 'last_locator': e.locator,
                                   'first_timestamp': e.timestamp, 'last_timestamp': e.timestamp,
                                   'wall_span_seconds': None, 'rules': []})
                    episode = {'row': row, 'index': s['index']}
                    episodes[e.context] = episode
                    rows.append(row)
                else:
                    episode['row']['related'].append(e.locator)
                d = episode['row']['details']
                d['cycles'] += 1
                duration_key = ('background_timer_seconds' if args.get('run_in_background') is True
                                else 'foreground_idle_seconds')
                d[duration_key] += seconds
                d['last_locator'] = e.locator
                d['last_timestamp'] = e.timestamp
                d['wall_span_seconds'] = wall_span(d['first_timestamp'], e.timestamp)
                d['rules'] = sorted(set(d['rules']) | {rule})
                episode['index'] = s['index']
            tid = e.locator['tool_use_id']
            path = path_identity(args, e.data['cwd'])
            if name in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
                s['reads'].pop(path, None)
                s['versions'][path] += 1
            s['calls'][tid or ('line', e.locator['line'])] = (e, s['epoch'], s['index'], s['versions'][path])
            server = mcp_server(name)
            if server:
                used.add(('mcp', server))
            if name == 'Skill' and isinstance(args.get('skill'), str):
                used.add(('skill', args['skill'].lstrip('/')))
            key = (name, canonical(args))
            count, previous = s['repeats'].get(key, (0, None))
            count += 1
            if count >= policy.repeat_min_count:
                rows.append(finding('repeat_call', transcript, e, {'tool': name, 'count': count}, [previous.locator]))
            s['repeats'][key] = (count, e)
            s['errors'] = [x for x in s['errors'] if s['index'] - x[0] <= policy.retry_window]
            for index, call, result in reversed(s['errors']):
                score = similar(args, call.data['arguments'])
                if name == call.data['name'] and score >= policy.retry_similarity:
                    rows.append(finding('retry_loop', transcript, e,
                                        {'tool': name, 'similarity': score, 'call_distance': s['index'] - index},
                                        [call.locator, result.locator]))
                    break
        elif e.kind == 'result':
            size = content_size(e.data.get('content', ''))
            output_total += size
            call_info = s['calls'].get(e.locator['tool_use_id'])
            call = call_info[0] if call_info else None
            tool = call.data['name'] if call else '(unpaired)'
            if size > policy.output_bytes:
                rows.append(finding('oversized_output', transcript, e, {'tool': tool, 'bytes': size, 'output_kind': output_kind(call, e.data.get('content'))},
                                    [call.locator] if call else []))
            if not call:
                continue
            failed = error_result(e.data, tool)
            if failed:
                # Window starts at the result, not at its potentially distant call.
                s['errors'].append((s['index'], call, e))
            if tool == 'Read' and not failed and call_info[1] == s['epoch']:
                args = call.data['arguments']
                path = path_identity(args, call.data['cwd'])
                bounds, coverage_basis = covered_read(call, e)
                if (not path or bounds is None or call_info[3] != s['versions'][path]
                        or call.locator['tool_use_id'] in s['realized']):
                    continue
                s['realized'].add(call.locator['tool_use_id'])
                for old_bounds, old, old_basis in reversed(s['reads'][path]):
                    common = read_overlap(bounds, old_bounds)
                    if common is None or common >= policy.reread_min_overlap:
                        rows.append(finding('reread', transcript, call,
                                            {'path': path, 'range': bounds[1][0] if bounds[0] == 'lines' and len(bounds[1]) == 1 else bounds[1],
                                             'previous_range': old_bounds[1][0] if bounds[0] == 'lines' and len(old_bounds[1]) == 1 else old_bounds[1],
                                             'overlap_lines': common if bounds[0] == 'lines' else None,
                                             'overlap_pages': common if bounds[0] == 'pages' else None,
                                             'range_basis': bounds[0], 'coverage_basis': coverage_basis, 'previous_coverage_basis': old_basis,
                                             'requested_range': read_identity(args)[1], 'pages': args.get('pages')}, [old.locator]))
                        break
                s['reads'][path].append((bounds, call, coverage_basis))
    return rows, output_total, offers, used, visible


def detect_session(transcripts, policy, classifier=None):
    classifier = classifier if classifier is not None else WaitClassifier()
    rows, total, offers, used, visible = [], 0, {}, set(), set()
    for t in transcripts:
        found, volume, offered, invoked, visibility = detect(t, policy, classifier)
        rows.extend(found)
        total += volume
        offers.update({k: v for k, v in offered.items() if k not in offers})
        used.update(invoked)
        visible.update(visibility)
    for key in sorted(offers.keys() - used):
        t, e = offers[key]
        rows.append(finding('unused_config', t, e, {'kind': key[0], 'name': key[1], 'basis': 'explicit offer; no explicit invocation'}))
    for r in rows:
        if r['category'] == 'oversized_output':
            r['details']['session_output_share'] = r['details']['bytes'] / total if total else 0
    return rows, {'tool_result_bytes': total, 'offered': len(offers), 'explicitly_used': len(used),
                  'configuration': [{'kind': k, 'name': n, 'offered': (k, n) in offers,
                                    'used': (k, n) in used} for k, n in sorted(offers.keys() | used)],
                  'visibility': {k: 'partial inventory observed' if k in visible else 'cannot-see: no explicit inventory'
                                 for k in ('skill', 'mcp')}}
