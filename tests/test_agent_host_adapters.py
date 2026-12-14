import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import CLAUDE, CODEX, ROOT, eventually, kept_schema, serving
from harness.agent_host import adapter as agent_adapter
from harness.agent_host import claude as claude_module
from harness.agent_host import service as agent_service
from harness.supervisor import supervisor as S

TEMPLATE = {'permissions': {'allow': ['Read'], 'deny': ['Bash(rm:*)']}, 'env': {'FROM_TEMPLATE': 'yes'}}
OWN_TRANSPORT = """
import asyncio, json, os, sys
from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient
spec = json.loads(sys.argv[1])
async def main():
    options = ClaudeAgentOptions(**spec)
    client = ClaudeSDKClient(options)
    await client.connect()
    await client.disconnect()
asyncio.run(main())
"""


def own_transport_run(directory, keyword, base):
    directory.mkdir()
    environment = dict(base, STAND_IN_DIR=str(directory))
    done = subprocess.run([sys.executable, '-c', OWN_TRANSPORT, json.dumps(keyword)], env=environment, capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return (json.loads((directory / 'argv.json').read_text()), json.loads((directory / 'env.json').read_text()))


def without_settings(argv):
    at = argv.index('--settings')
    return argv[:at + 1] + argv[at + 2:]


def flag(argv, name):
    for index, word in enumerate(argv):
        if word == name:
            return argv[index + 1]
        if word.startswith(name + '='):
            return word.split('=', 1)[1]


def settings_in(argv):
    return json.loads(argv[argv.index('--settings') + 1])












async def disconnects_and_ends(tmp_path, stand_in):
    root = tmp_path / 'agents'
    factories = agent_service.default_factories(dict(claude_cli=CLAUDE, codex=CODEX, codex_schema=str(kept_schema(tmp_path))))
    service = agent_service.AgentService(root, factories, grace=3)
    try:
        agent = await service.start_agent('claude', str(tmp_path), model='sonnet', effort='high')
        runtime = service.runtimes[agent]
        client = runtime.link.data['client']

        async def prompts():
            yield {'type': 'user', 'message': {'role': 'user', 'content': 'echo:one'}, 'parent_tool_use_id': None,
                   'session_id': 'default'}
        await client.query(prompts())
        for _ in range(200):
            if any(e['kind'] == 'turn_ended' for e in service.events(agent, -1)['events']):
                break
            await asyncio.sleep(0.05)
        assert not (stand_in / 'stdin-eof').exists() and runtime.agent.host_alive()
        await runtime.adapter.detach(runtime.link)
        await asyncio.sleep(1)
        assert not (stand_in / 'stdin-eof').exists() and runtime.agent.host_alive()
    finally:
        await service.stop()
        for agent_directory in root.glob('*'):
            pid = int((agent_directory / 'host.pid').read_text() or 0) if (agent_directory / 'host.pid').exists() else 0
            if pid:
                try:
                    os.kill(pid, 9)
                except ProcessLookupError:
                    pass


def test_a_claude_code_turn_the_owner_interrupts_ends_interrupted_not_failed():
    adapter = claude_module.ClaudeAdapter()
    state = adapter.new_state()
    adapter.fold(dict(s='out', line=json.dumps(dict(type='system', subtype='session_state_changed', state='running'))),
                 state)
    line = json.dumps(dict(type='result', subtype='error_during_execution', is_error=True, result=None,
                           terminal_reason='aborted_streaming', stop_reason='tool_use'))
    ended = [event for event in adapter.fold(dict(s='out', line=line), state) if event['kind'] == 'turn_ended']
    assert [event['outcome'] for event in ended] == ['interrupted']
