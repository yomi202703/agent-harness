import asyncio
import time
from types import SimpleNamespace

from harness.supervisor import run_watch


def test_a_codex_worker_command_is_not_told_as_output_that_did_not_grow(monkeypatch):
    monkeypatch.setenv('AGENT_HARNESS_NUDGE_SECONDS', '10')
    sent = []

    async def deliver(key, text):
        sent.append(text)
        return True

    lane = dict(name='writer-1', lane='abc-1', role='writer', origin=None, repository=None)
    driver = SimpleNamespace(resident=None, engine=None, system=None, lane_of=lambda key: lane,
                             mains=lambda lane: ['claude:main'], deliver=deliver)
    runs = run_watch.Runs(driver)
    started = time.time() - 60
    runs.observe_commands([dict(agent='codex:worker', pid=4242, start=f'{started:.6f}', line='make check',
                                processes=[], processor=0, output=None, size=0, readable=True,
                                runtime='codex', sized=False)])
    asyncio.run(runs.tell_commands({'command-4242-' + f'{started:.6f}': 3.0}))
    assert len(sent) == 1
    assert 'did not grow' not in sent[0]
    assert 'Output: not readable' in sent[0]
