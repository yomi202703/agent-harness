from __future__ import annotations

import json
import os
from pathlib import Path
import re
import threading

from harness.page.conversations import clipped

NATIVE_ID = re.compile(r'[0-9A-Za-z][0-9A-Za-z_-]{7,127}\Z')
COMMAND_NAME = re.compile(r'<command-name>(.*?)</command-name>', re.S)
COMMAND_ARGS = re.compile(r'<command-args>(.*?)</command-args>', re.S)
INTERRUPTED = '[Request interrupted'
CODEX_PREAMBLE = ('<', '# AGENTS.md instructions')


def claude_directory(config_dir=None):
    return Path(config_dir or os.environ.get('CLAUDE_CONFIG_DIR') or '~/.claude').expanduser()


def codex_directory():
    return Path(os.environ.get('CODEX_HOME') or '~/.codex').expanduser()


def find(runtime, native, config_dir=None):
    if not isinstance(native, str) or not NATIVE_ID.match(native):
        return None
    if runtime == 'claude':
        found = list(claude_directory(config_dir).glob(f'projects/*/{native}.jsonl'))
    elif runtime == 'codex':
        found = list(codex_directory().glob(f'sessions/*/*/*/rollout-*-{native}.jsonl'))
    else:
        return None
    try:
        return max(found, key=lambda path: path.stat().st_mtime) if found else None
    except OSError:
        return None


def message(role, text, **more):
    return dict(kind='message', role=role, text=text, human=role == 'user', **more)


def blocks_text(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ''
    return '\n'.join(str(block.get('text') or '') for block in content
                     if isinstance(block, dict) and block.get('type') in ('text', 'input_text', 'output_text'))


def typed(text):
    if text.startswith(INTERRUPTED):
        return None
    if text.startswith(('<command-message>', '<command-name>')):
        name = COMMAND_NAME.search(text)
        args = COMMAND_ARGS.search(text)
        return ' '.join(x for x in (name and name[1].strip(), args and args[1].strip()) if x) or None
    if text.startswith(('<local-command-', '<bash-stdout>', '<bash-stderr>', '<system-reminder>', '<task-notification>')):
        return None
    if text.startswith('<bash-input>'):
        return '!' + text[len('<bash-input>'):].split('</bash-input>')[0]
    return text


def checklist(entries, text):
    return dict(kind='checklist', items=[dict(text=entry.get(text), status=entry.get('status'))
                                         for entry in entries or [] if isinstance(entry, dict)])


def claude_events(record):
    kind = record.get('type')
    if record.get('isSidechain') or record.get('isMeta') or record.get('isCompactSummary') \
            or record.get('isVisibleInTranscriptOnly'):
        return []
    if kind == 'attachment':
        attachment = record.get('attachment') or {}
        if attachment.get('type') != 'queued_command' or (attachment.get('origin') or {}).get('kind') != 'human':
            return []
        text = blocks_text(attachment.get('prompt'))
        return [message('user', text)] if text else []
    content = (record.get('message') or {}).get('content')
    if kind == 'assistant':
        events = []
        for block in content if isinstance(content, list) else []:
            if block.get('type') == 'text' and str(block.get('text') or '').strip():
                events.append(message('assistant', block['text']))
            elif block.get('type') == 'tool_use':
                events.append(dict(kind='tool_use', id=block.get('id'), name=block.get('name'),
                                   input=block.get('input')))
                if block.get('name') == 'TodoWrite':
                    events.append(checklist((block.get('input') or {}).get('todos'), 'content'))
        return events
    if kind != 'user' or (record.get('origin') or {}).get('kind') not in (None, 'human'):
        return []
    events = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get('type') == 'tool_result':
                events.append(dict(kind='tool_result', id=block.get('tool_use_id'),
                                   is_error=bool(block.get('is_error')), text=blocks_text(block.get('content'))))
    text = blocks_text(content)
    if text.startswith(INTERRUPTED):
        events.append(dict(kind='turn_ended', outcome='interrupted'))
    elif text and typed(text):
        events.append(message('user', typed(text)))
    return events


def codex_events(record):
    payload = record.get('payload') or {}
    kind = payload.get('type')
    if record.get('type') == 'event_msg':
        return [dict(kind='turn_ended', outcome='interrupted')] if kind == 'turn_aborted' else []
    if record.get('type') != 'response_item':
        return []
    if kind == 'message' and payload.get('role') in ('user', 'assistant'):
        text = blocks_text(payload.get('content'))
        if not text.strip() or payload['role'] == 'user' and text.startswith(CODEX_PREAMBLE):
            return []
        return [message(payload['role'], text)]
    if kind in ('function_call', 'custom_tool_call'):
        value = payload.get('arguments', payload.get('input'))
        if kind == 'function_call' and isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                pass
        events = [dict(kind='tool_use', id=payload.get('call_id'), name=payload.get('name'), input=value)]
        if payload.get('name') == 'update_plan' and isinstance(value, dict):
            events.append(checklist(value.get('plan'), 'step'))
        return events
    if kind in ('function_call_output', 'custom_tool_call_output'):
        output = payload.get('output')
        return [dict(kind='tool_result', id=payload.get('call_id'), is_error=False,
                     text=output if isinstance(output, str) else blocks_text(output))]
    return []


def kept_title(record, titles):
    if record.get('type') == 'ai-title':
        titles['ai'] = record.get('aiTitle')
    elif record.get('type') == 'custom-title':
        titles['custom'] = record.get('customTitle')
    else:
        return False
    return True


def title_of(titles):
    return titles.get('custom') or titles.get('ai')


class Transcript:
    def __init__(self, runtime, path):
        self.path = path
        self.fold = claude_events if runtime == 'claude' else codex_events
        self.offset = 0
        self.events = []
        self.titles = {}

    def read_on(self):
        try:
            if self.path.stat().st_size < self.offset:
                self.offset, self.events, self.titles = 0, [], {}
            with open(self.path, 'rb') as stream:
                stream.seek(self.offset)
                for raw in stream:
                    if not raw.endswith(b'\n'):
                        break
                    self.offset += len(raw)
                    try:
                        record = json.loads(raw)
                        if not isinstance(record, dict):
                            continue
                        if not kept_title(record, self.titles):
                            self.events.extend(clipped(event) for event in self.fold(record))
                    except (ValueError, AttributeError, TypeError, KeyError):
                        continue
        except OSError:
            pass

    @property
    def title(self):
        return title_of(self.titles)


class Transcripts:
    def __init__(self):
        self.held = {}
        self.lock = threading.Lock()

    def get(self, runtime, native, config_dir=None):
        with self.lock:
            key = (runtime, native, config_dir)
            held = self.held.get(key)
            if held is None or not held.path.exists():
                path = find(runtime, native, config_dir)
                if path is None:
                    self.held.pop(key, None)
                    return None
                held = self.held[key] = Transcript(runtime, path)
            held.read_on()
            return held


class Titles:

    def __init__(self):
        self.held = {}

    def get(self, runtime, native, config_dir=None):
        if runtime != 'claude':
            return None
        path, offset, titles = self.held.get((native, config_dir)) or (None, 0, {})
        if path is None or not path.exists():
            path, offset, titles = find(runtime, native, config_dir), 0, {}
        if path is None:
            return None
        try:
            with open(path, 'rb') as stream:
                stream.seek(offset)
                for raw in stream:
                    if not raw.endswith(b'\n'):
                        break
                    offset += len(raw)
                    if b'-title"' not in raw:
                        continue
                    try:
                        kept_title(json.loads(raw), titles)
                    except (ValueError, AttributeError):
                        continue
        except OSError:
            pass
        self.held[(native, config_dir)] = path, offset, titles
        return title_of(titles)
