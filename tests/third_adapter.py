"""A third adapter for the agent-host tests, declaring other operations than the two this work builds and no
resume. The Supervisor is given it by its config and is changed in no way."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.agent_host.adapter import Adapter, Launch  # noqa: E402

VENDOR = Path(__file__).resolve().with_name('stand_in_echo.py')


class ThirdAdapter(Adapter):
    vendor = 'third'
    operations = frozenset({'send_input', 'ping'})
    can_resume = False

    def launch(self, start, resume=False):
        import os
        env = dict(os.environ)
        env.update(start.get('env') or {})
        return Launch(argv=[sys.executable, str(VENDOR)], env=env, cwd=start['cwd'])

    def fold(self, entry, state):
        if entry.get('s') not in ('in', 'out'):
            return self.fold_host_note(entry, state)
        if entry['s'] == 'out':
            try:
                message = json.loads(entry['line'])
            except ValueError:
                return []
            return [dict(kind='message', role='assistant', text=entry['line'], n=message.get('n'))]
        return [dict(kind='message', role='user', text=entry['line'][:40])]

    async def operate(self, link, state, op, **arguments):
        self.check(op)
        link.write(arguments['text'] if op == 'send_input' else 'ping')
        return {}
