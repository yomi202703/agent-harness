"""What the vendor adapters give their vendors (docs/specs/agent-host.md item 5): the argv and environment of Claude Code
against the pinned SDK's own transport, the `config` of Codex's thread calls, and a real SDK's hold on a stand-in's input."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import CLAUDE, CODEX, ROOT, eventually, kept_schema, serving  # noqa: E402
from harness.agent_host import adapter as agent_adapter  # noqa: E402
from harness.agent_host import claude as claude_module  # noqa: E402
from harness.agent_host import service as agent_service  # noqa: E402
from harness.supervisor import supervisor as S  # noqa: E402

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
    """The pinned SDK's own transport starts the stand-in for the same options; what the stand-in saw is read."""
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


def test_the_claude_code_argv_and_environment_hold_what_the_sdks_own_transport_builds_for_the_same_options(tmp_path):
    home = tmp_path / 'home'
    (home / '.claude').mkdir(parents=True)
    (home / '.claude/settings.json').write_text(json.dumps({'permissions': {'ask': ['Bash(rm:*)'], 'allow': ['Bash']}}))
    with serving(tmp_path, env={'HOME': str(home)}) as serve:
        agent = serve.start_agent('claude', role='worker', model='sonnet', effort='high', permission_mode='acceptEdits',
                                  env={'EXTRA': 'one'}, settings=TEMPLATE, prompt='echo:hi')
        eventually(lambda: serve.log_lines())
        started = serve.directory_of(agent).start
        serve_environment = dict(serve.environment)
        stand_in = Path(serve.environment['STAND_IN_DIR'])
        argv, env = json.loads((stand_in / 'argv.json').read_text()), json.loads((stand_in / 'env.json').read_text())
    keyword = dict(model='sonnet', effort='high', permission_mode='acceptEdits', cwd=started['cwd'], setting_sources=['project'],
                   settings=json.dumps(claude_module.settings_of(started)), env=dict(started['env']),
                   system_prompt={'type': 'preset', 'preset': 'claude_code'}, cli_path=CLAUDE,
                   permission_prompt_tool_name='stdio', extra_args={'prompt-suggestions': None},
                   plugins=[{'type': 'local', 'path': started['plugin_dir']}])
    own_argv, own_env = own_transport_run(tmp_path / 'own', keyword, serve_environment)
    # Every flag the SDK's transport builds is in the argv, in its place; the host adds none of its own.
    assert without_settings(argv) == without_settings(own_argv) and settings_in(argv) == settings_in(own_argv)
    # Every variable it builds is in the environment, the same; the adapter adds the one that reports state.
    assert {k: v for k, v in env.items() if k not in own_env} == {claude_module.EMIT_STATE: '1'}
    assert {k: (env.get(k), v) for k, v in own_env.items() if env.get(k) != v and k not in ('PWD', 'STAND_IN_DIR')} == {}
    assert flag(argv, '--setting-sources') == 'project'
    settings = settings_in(argv)
    assert settings['crossSessionInbound'] == 'refuse'
    # The permission settings are the owner's questions and nothing else, whatever the start passed.
    assert settings['permissions'] == {'ask': ['Bash(rm:*)']}
    guards = json.loads((ROOT / 'harness/config/claude-settings.json').read_text())
    assert settings['env'] == {**TEMPLATE['env'], **guards['env']}
    assert set(settings['hooks']) == set(guards['hooks']) and '--hooks' not in argv
    assert flag(argv, '--permission-prompt-tool') == 'stdio'
    assert flag(argv, '--permission-mode') == 'acceptEdits'
    assert env['EXTRA'] == 'one'


def test_the_cli_the_sdk_bundles_is_the_one_an_agent_runs_when_no_other_is_named():
    adapter = claude_module.ClaudeAdapter()
    launch = adapter.launch(dict(cwd=str(ROOT), model='sonnet', effort='high', permission_mode='default', env={},
                                 settings={}))
    assert launch.argv[0] == adapter.bundled_cli() and Path(launch.argv[0]).exists()
    assert 'claude_agent_sdk' in launch.argv[0]


def test_a_start_naming_dontask_is_refused_by_the_adapter_and_no_hook_is_registered():
    adapter = claude_module.ClaudeAdapter(cli_path=CLAUDE)
    with pytest.raises(agent_adapter.Refused, match='dontAsk'):
        adapter.launch(dict(cwd=str(ROOT), permission_mode='dontAsk', env={}, settings={}))
    launch = adapter.launch(dict(cwd=str(ROOT), permission_mode='default', env={}, settings={'hooks': {}}))
    assert launch.argv[0] == CLAUDE


@pytest.mark.parametrize('resumed', [False, True])
def test_the_codex_thread_calls_hold_in_config_what_start_json_holds_with_its_guards_trusted_and_no_dash_c(
        tmp_path, resumed):
    config = {'sandbox_mode': 'workspace-write', 'model_reasoning_effort': 'high'}
    with serving(tmp_path) as serve:
        agent = serve.start_agent('codex', model='gpt-x', codex_config=config, prompt='echo:hi')
        started = serve.directory_of(agent)
        if resumed:
            eventually(lambda: [e for e in serve.events(agent)['events'] if e['kind'] == 'turn_ended'])
            os.kill(started.host_pid(), 9)
            eventually(lambda: len([e for e in started.read(0)[0] if e['s'] == 'start']) > 1 and serve.listing(agent)['status'] == 'attached', 40)
        calls = [m for m in serve.log_lines() if m.get('method') in ('thread/start', 'thread/resume')]
        argv = json.loads((Path(serve.environment['STAND_IN_DIR']) / 'argv.json').read_text())
        held = started.start['codex_config']
    assert [c['method'] for c in calls] == (['thread/start', 'thread/resume'] if resumed else ['thread/start'])
    assert {k: v for k, v in held.items() if k != 'hooks'} == config and 'state' not in held['hooks']
    for call in calls:
        given = dict(call['params']['config'])
        hooks = dict(given.pop('hooks'))
        state = hooks.pop('state')
        assert given == config and call['params']['model'] == 'gpt-x'
        assert hooks == held['hooks']
        assert len(state) == sum(len(g['hooks']) for groups in hooks.values() for g in groups)
        assert all(entry['trusted_hash'].startswith('sha256:') for entry in state.values())
    assert 'app-server' in argv
    assert '-c' not in argv and '--config' not in argv


def test_a_client_that_disconnects_and_a_prompt_stream_that_ends_leave_the_vendors_input_open(tmp_path):
    stand_in = tmp_path / 'stand-in'
    os.environ['STAND_IN_DIR'] = str(stand_in)
    try:
        asyncio.run(disconnects_and_ends(tmp_path, stand_in))
    finally:
        os.environ.pop('STAND_IN_DIR', None)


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
    """Claude Code 2.1.337 ends an interrupted turn with an error result whose terminal_reason is aborted_streaming."""
    adapter = claude_module.ClaudeAdapter()
    state = adapter.new_state()
    adapter.fold(dict(s='out', line=json.dumps(dict(type='system', subtype='session_state_changed', state='running'))),
                 state)
    line = json.dumps(dict(type='result', subtype='error_during_execution', is_error=True, result=None,
                           terminal_reason='aborted_streaming', stop_reason='tool_use'))
    ended = [event for event in adapter.fold(dict(s='out', line=line), state) if event['kind'] == 'turn_ended']
    assert [event['outcome'] for event in ended] == ['interrupted']
