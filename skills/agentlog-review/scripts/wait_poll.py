"""Hook-backed classification and literal duration accounting; no deny logic here."""
from datetime import datetime
import hashlib
import importlib.util
from pathlib import Path
import re
import shlex


def default_classifier_path():
    return Path(__file__).resolve().parents[1].parent.parent / 'harness/hooks/idle_wait_guard.py'


class WaitClassifier:
    def __init__(self, path=None):
        self.path = Path(path).expanduser().resolve() if path is not None else default_classifier_path()
        self.module = None
        self.classifier_errors = 0
        self.metadata = {'path': str(self.path), 'sha256': None, 'status': 'unavailable'}
        try:
            self.metadata['sha256'] = hashlib.sha256(self.path.read_bytes()).hexdigest()
            spec = importlib.util.spec_from_file_location('agentlog_idle_wait_guard', self.path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if not callable(getattr(module, 'find_violation', None)):
                raise ValueError('missing callable find_violation')
            self.module = module
            self.metadata['status'] = 'available'
        except Exception as exc:
            self.metadata['reason'] = f'{type(exc).__name__}: {exc}'.replace('\n', ' ')

    def classify(self, arguments):
        """Return (rule, idle seconds), or None if unclassified or either step fails."""
        command = arguments.get('command')
        if self.module is None or not isinstance(command, str):
            return None
        try:
            rule = self.module.find_violation(command, arguments.get('run_in_background') is True)
            return (rule, self.idle_seconds(command)) if rule is not None else None
        except Exception:
            self.classifier_errors += 1
            return None

    def idle_seconds(self, command):
        parts = getattr(self.module, '_parts', None)
        sleep = getattr(self.module, '_sleep', None)
        if callable(parts) and callable(sleep):
            # The hook accepts sleep at the start of a part or after loop-body do.
            return sum(sleep(part[1:] if part[0] == 'do' else part) or 0
                       for part in (parts(command) or []))
        # Tokenize quoted arguments as opaque words so embedded shell text is
        # not counted. This fallback accounts only plain literal sleep commands.
        lexer = shlex.shlex(command, posix=False, punctuation_chars=True)
        lexer.whitespace = ' \t\r'
        try:
            tokens = list(lexer)
        except ValueError:
            return 0
        segments, segment = [], []
        for token in tokens:
            if token in (';', '&&', '\n'):
                segments.append(segment)
                segment = []
            else:
                segment.append(token)
        segments.append(segment)
        total = 0
        for segment in segments:
            if segment[:1] == ['do']:
                segment = segment[1:]
            if len(segment) != 2 or segment[0] != 'sleep':
                continue
            match = re.fullmatch(r'(\d+(?:\.\d+)?)([smhd]?)', segment[1])
            if match:
                total += float(match[1]) * {'': 1, 's': 1, 'm': 60, 'h': 3600, 'd': 86400}[match[2]]
        return total



def wall_span(first, last):
    if not first or not last:
        return None
    try:
        delta = (datetime.fromisoformat(last.replace('Z', '+00:00'))
                 - datetime.fromisoformat(first.replace('Z', '+00:00'))).total_seconds()
        return delta if delta >= 0 else None
    except (ValueError, TypeError):
        return None
