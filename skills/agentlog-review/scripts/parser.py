"""Claude JSONL adapter; detector-facing types contain no Claude-specific schema."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Protocol


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def returned_lines(value):
    """Extract inclusive coverage only; never export the returned body."""
    if isinstance(value, str):
        texts = [value]
    elif isinstance(value, list):
        texts = [x['text'] for x in value if isinstance(x, dict)
                 and x.get('type') == 'text' and isinstance(x.get('text'), str)]
    else:
        texts = []
    numbers = sorted({int(m[1]) for text in texts
                      for m in re.finditer(r'^\s*([1-9]\d*)(?:\t|→)', text, re.M)})
    if numbers:
        ranges = []
        for n in numbers:
            if ranges and n == ranges[-1][1] + 1:
                ranges[-1] = (ranges[-1][0], n)
            else:
                ranges.append((n, n))
        return {'ranges': ranges, 'basis': 'result_line_numbers'}
    # Only an explicit returned/shown interval proves coverage; a total-file
    # line count or a request to use offset/limit does not.
    ranges = [(int(m[1]), int(m[2])) for text in texts for m in
              re.finditer(r'(?i)(?:showing|returned) lines\s+(\d+)\s*[-–]\s*(\d+)', text)
              if 0 < int(m[1]) <= int(m[2])]
    return {'ranges': ranges, 'basis': 'result_notice' if ranges else 'requested_no_line_numbers'}


@dataclass
class Event:
    kind: str
    context: str
    locator: dict
    data: dict
    sidechain: bool = False
    parent_uuid: str | None = None
    source_session: str | None = None
    agent_id: str | None = None
    timestamp: str | None = None


@dataclass
class Transcript:
    path: str
    session_id: str
    project: str
    child: bool
    events: list[Event] = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    messages: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    metadata: Counter = field(default_factory=Counter)
    timestamps: list[str] = field(default_factory=list)
    cwd_names: set[str] = field(default_factory=set)
    records: int = 0
    sidechain_records: int = 0


class Parser(Protocol):
    def parse(self, path: Path, root: Path) -> Transcript: ...


class ClaudeParser:
    def parse(self, path, root):
        relative = path.relative_to(root)
        parts = relative.parts
        child = 'subagents' in parts
        sid = parts[parts.index('subagents') - 1] if child else path.stem
        t = Transcript(str(relative), sid, parts[0] if len(parts) > 1 else '', child)
        aliases, groups, message_blocks, seen_blocks, seen_calls, seen_results = {}, {}, {}, set(), set(), set()
        with path.open(encoding='utf-8') as stream:
            for line, raw in enumerate(stream, 1):
                if not raw.strip():
                    continue
                try:
                    r = json.loads(raw)
                    if not isinstance(r, dict):
                        raise ValueError('record is not an object')
                    for key in ('uuid', 'requestId', 'agentId', 'cwd'):
                        if r.get(key) is not None and not isinstance(r[key], str):
                            raise ValueError('invalid identity field')
                except (ValueError, UnicodeError):
                    t.errors.append({'file': str(relative), 'line': line, 'reason': 'invalid JSON/object'})
                    continue
                t.records += 1
                side = bool(r.get('isSidechain', False))
                t.sidechain_records += side
                agent = r.get('agentId')
                context = str(relative) + (':sidechain:' + str(agent or 'unknown') if side else ':main')
                loc = {'file': str(relative), 'line': line, 'uuid': r.get('uuid'), 'tool_use_id': None}
                timestamp = r.get('timestamp')
                if isinstance(timestamp, str):
                    t.timestamps.append(timestamp)
                if isinstance(r.get('cwd'), str):
                    t.cwd_names.add(Path(r['cwd']).name)

                def emit(kind, data, tool_id=None):
                    t.events.append(Event(kind, context, {**loc, 'tool_use_id': tool_id}, data,
                                          side, r.get('parentUuid'), r.get('sessionId'), agent,
                                          timestamp if isinstance(timestamp, str) else None))

                if r.get('subtype') == 'compact_boundary':
                    emit('compact', {'metadata': r.get('compactMetadata', {}),
                                     'logical_parent_uuid': r.get('logicalParentUuid')})
                a = r.get('attachment')
                if isinstance(a, dict):
                    typ = a.get('type')
                    bad = ((typ == 'skill_listing' and not isinstance(a.get('content', ''), str))
                           or any(not isinstance(a.get(k, []), list) for k in
                                  ('skills', 'entries', 'addedNames', 'readdedNames')))
                    if bad:
                        t.errors.append({**loc, 'reason': 'invalid attachment fields'})
                        continue
                    t.metadata['attachment:' + str(typ)] += 1
                    if typ == 'skill_listing':
                        for name in re.findall(r'^- ([\w.:-]+?)(?=:\s|\s|$)', a.get('content', ''), re.M):
                            emit('offer', {'kind': 'skill', 'name': name})
                        emit('inventory', {'kind': 'skill'})
                    elif typ == 'invoked_skills':
                        for skill in a.get('skills', []):
                            if isinstance(skill, dict) and isinstance(skill.get('name'), str):
                                emit('invoke', {'kind': 'skill', 'name': skill['name']})
                    elif typ in ('deferred_tools_record', 'deferred_tools_delta'):
                        names = ([x.get('name', '') for x in a.get('entries', []) if isinstance(x, dict)]
                                 if typ == 'deferred_tools_record' else a.get('addedNames', []) + a.get('readdedNames', []))
                        emit('inventory', {'kind': 'mcp'})
                        for name in names:
                            server = mcp_server(name)
                            if server:
                                emit('offer', {'kind': 'mcp', 'name': server})
                    elif typ == 'edited_text_file' and isinstance(a.get('filename'), str):
                        emit('edit', {'path': a['filename'], 'cwd': r.get('cwd', '')})
                message = r.get('message', {})
                if (not isinstance(message, dict) or
                        (message.get('id') is not None and not isinstance(message['id'], str))):
                    t.errors.append({**loc, 'reason': 'message is not an object'})
                    continue
                # Aliases can be learned late. Merge existing groups before maxima.
                ids = [(context, 'request', r['requestId'])] if r.get('requestId') else []
                if message.get('id'):
                    ids.append((context, 'message', message['id']))
                if not ids:
                    ids = [(context, 'uuid', r.get('uuid') or line)]
                existing = {aliases[x] for x in ids if x in aliases}
                group = min(existing) if existing else len(groups)
                if not existing:
                    while group in groups:
                        group += 1
                    groups[group] = {}
                    message_blocks[group] = {}
                for old in existing - {group}:
                    message_blocks[group].update(message_blocks.pop(old))
                    for k, v in groups.pop(old).items():
                        groups[group][k] = max(groups[group].get(k, 0), v)
                    for key, g in list(aliases.items()):
                        if g == old:
                            aliases[key] = group
                for key in ids:
                    aliases[key] = group
                usage = message.get('usage', {})
                if isinstance(usage, dict):
                    for k, v in usage.items():
                        if isinstance(v, (int, float)) and not isinstance(v, bool):
                            groups[group][k] = max(groups[group].get(k, 0), v)
                content = message.get('content', r.get('content', []))
                if isinstance(content, str):
                    content = [{'type': 'text', 'text': content}]
                if not isinstance(content, list):
                    t.errors.append({**loc, 'reason': 'content is not a list/string'})
                    continue
                for block in content:
                    if not isinstance(block, dict):
                        t.errors.append({**loc, 'reason': 'block is not an object'})
                        continue
                    # Both aliases suppress replay, while distinct blocks survive.
                    signature = canonical(block)
                    message_blocks[group].setdefault(signature, block)
                    keys = [(x, signature) for x in ids]
                    duplicate = any(x in seen_blocks for x in keys)
                    seen_blocks.update(keys)
                    typ = block.get('type')
                    if any(block.get(k) is not None and not isinstance(block[k], str)
                           for k in ('id', 'tool_use_id')):
                        t.errors.append({**loc, 'reason': 'invalid block identity'})
                        continue
                    if typ == 'tool_use':
                        key = (context, block.get('id'))
                        if key in seen_calls or duplicate:
                            continue
                        if not isinstance(block.get('name'), str) or not isinstance(block.get('input', {}), dict):
                            t.errors.append({**loc, 'reason': 'invalid tool call'})
                            continue
                        if block.get('id'):
                            seen_calls.add(key)
                        emit('call', {'name': block['name'], 'arguments': block.get('input', {}),
                                      'cwd': r.get('cwd', '')}, block.get('id'))
                    elif typ == 'tool_result':
                        key = (context, block.get('tool_use_id'), signature)
                        if key not in seen_results and not duplicate:
                            seen_results.add(key)
                            emit('result', {**block, 'line_coverage': returned_lines(block.get('content'))}, block.get('tool_use_id'))
                    elif typ == 'text' and not duplicate and r.get('type') in ('user', 'system'):
                        value = block.get('text', '')
                        if isinstance(value, str):
                            names = re.findall(r'<command-name>/?([^<\s]+)</command-name>', value)
                            leading = re.match(r'^/([\w.:-]+)(?:\s|$)', value)
                            if leading:
                                names.append(leading[1])
                            for name in names:
                                emit('invoke', {'kind': 'skill', 'name': name})
                    elif typ not in ('text', 'thinking', 'tool_use', 'tool_result'):
                        t.metadata['block:' + str(typ)] += 1
                if r.get('type') not in ('assistant', 'user', 'system', 'attachment'):
                    t.metadata['record:' + str(r.get('type'))] += 1
        t.messages = [{'content': list(message_blocks[g].values()), 'usage': u}
                      for g, u in groups.items() if message_blocks[g] or u]
        t.usage = dict(sum((Counter(v) for v in groups.values()), Counter()))
        return t


def mcp_server(name):
    if isinstance(name, str) and name.startswith('mcp__'):
        parts = name.split('__', 2)
        if len(parts) == 3 and parts[1] and parts[2]:
            return parts[1]
    return None
