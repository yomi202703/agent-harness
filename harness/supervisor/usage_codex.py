"""Own a short-lived app-server solely to read account/rateLimits/read."""
import importlib.util
import json
from pathlib import Path
import selectors
import subprocess
import time


def parse(result):
    windows = []
    limits = result.get('rateLimitsByLimitId') or {'default': result.get('rateLimits', {})}
    for name, limit in limits.items():
        for label in ('primary', 'secondary'):
            window = limit.get(label)
            if isinstance(window, dict):
                windows.append(dict(name=f'{name}/{label}', used_percent=window.get('usedPercent'),
                                    reset_at=window.get('resetsAt')))
    return dict(runtime='codex', windows=windows, limit_reached=result.get('limitReached'),
                how='codex app-server account/rateLimits/read', reason=None if windows else 'no readable windows')


def read():
    process = None
    try:
        spec = importlib.util.spec_from_file_location('usage_queue_client', Path(__file__).with_name('wake_codex.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        process = subprocess.Popen(module.client().usage_argv_unchecked(), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        def send(value):
            process.stdin.write((json.dumps(value) + '\n').encode())
            process.stdin.flush()
        send(dict(id=1, method='initialize', params={'clientInfo': {'name': 'agent-supervisor', 'version': '1'}}))
        deadline, buffer = time.monotonic() + 20, b''
        while time.monotonic() < deadline:
            if not selector.select(max(0, deadline - time.monotonic())):
                break
            import os
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                break
            buffer += chunk
            while b'\n' in buffer:
                line, buffer = buffer.split(b'\n', 1)
                reply = json.loads(line)
                if reply.get('error'):
                    raise ValueError('usage app-server refused request')
                if reply.get('id') == 1:
                    send(dict(method='initialized', params={}))
                    send(dict(id=2, method='account/rateLimits/read', params={}))
                if reply.get('id') == 2:
                    return parse(reply['result'])
        raise ValueError('usage app-server timed out or ended')
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        return dict(runtime='codex', windows=[], how='codex app-server account/rateLimits/read', reason=str(error))
    finally:
        if 'selector' in locals():
            selector.close()
        if process:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            process.stdin.close()
            process.stdout.close()
