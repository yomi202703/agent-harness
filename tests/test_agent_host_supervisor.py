"""The Supervisor and its agents (docs/specs/agent-host.md items 4, 6, 7, 8 and 5's choice check), with stand-in vendors
that make no model call: a Claude Code that speaks stream-json to the real SDK and a `codex app-server`."""
import json
import os
from pathlib import Path
import signal
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import ROOT, THIRD, eventually, serving  # noqa: E402
from harness.agent_host import adapter as agent_adapter  # noqa: E402
from harness.supervisor import supervisor as S  # noqa: E402

VENDORS = ('claude', 'codex')
THIRD_CONFIG = dict(adapters=dict(third=dict(python=THIRD, **{'class': 'ThirdAdapter'})))


def ask_text(vendor):
    return 'ask:Bash:ls' if vendor == 'claude' else 'ask:ls'


def user_messages(serve, vendor):
    """What the stand-in vendor was sent as a user's input, in order."""
    found = []
    for line in serve.log_lines():
        if vendor == 'claude' and line.get('type') == 'user':
            content = line['message']['content']
            found.append(dict(text=content if isinstance(content, str) else '', composed=line.get('client_composed', False)))
        if vendor == 'codex' and line.get('method') == 'turn/start':
            found.append(dict(text=''.join(i['text'] for i in line['params']['input']), composed=False))
    return found


def answers_to(serve, vendor, request):
    """The lines the stand-in vendor was sent as the answer to a request it made."""
    found = []
    for line in serve.log_lines():
        if vendor == 'claude' and line.get('type') == 'control_response' and line['response']['request_id'] == request:
            found.append(line)
        if vendor == 'codex' and line.get('id') == request and 'method' not in line:
            found.append(line)
    return found


def outcomes(serve, agent):
    return [e['outcome'] for e in serve.events(agent)['events'] if e['kind'] == 'turn_ended']


def turn_open(serve, agent_id):
    """The Supervisor has seen a turn start that nothing has ended: killing the host now cuts it off."""
    kinds = serve.kinds(agent_id)
    return kinds.count('turn_started') > kinds.count('turn_ended')


def kill_host(agent):
    os.kill(agent.host_pid(), signal.SIGKILL)


def wait_attached_again(serve, agent_id, starts):
    """A new host runs and the agent is attached to it."""
    agent = serve.directory_of(agent_id)
    eventually(lambda: serve.listing(agent_id)['status'] == 'attached' and agent.host_alive()
               and len([e for e in agent.read(0)[0] if e['s'] == 'start']) > starts, 40)


@pytest.mark.parametrize('vendor', VENDORS)
def test_a_turn_running_while_the_supervisor_is_killed_and_started_again_is_followed_to_its_end(tmp_path, vendor):
    with serving(tmp_path) as serve:
        agent = serve.start_agent(vendor, prompt='sleep:4')
        eventually(lambda: 'turn_started' in serve.kinds(agent))
        serve.kill()
        serve.start()
        eventually(lambda: serve.listing(agent)['status'] == 'attached', 40)
        eventually(lambda: outcomes(serve, agent) == ['completed'], 30)
        # One turn, one input: the restart sent the vendor nothing.
        assert [m['text'] for m in user_messages(serve, vendor)] == ['sleep:4']
        assert serve.listing(agent)['host_alive']


@pytest.mark.parametrize('vendor', VENDORS)
def test_a_call_waiting_on_an_approval_survives_the_kill_and_is_handled_once(tmp_path, vendor):
    with serving(tmp_path) as serve:
        agent = serve.start_agent(vendor, prompt=ask_text(vendor))
        asked = eventually(lambda: [e for e in serve.events(agent)['events'] if e['kind'] == 'approval_asked'])
        request = asked[0]['request_id']
        serve.kill()
        serve.start()
        eventually(lambda: serve.listing(agent)['status'] == 'attached', 40)
        assert serve.listing(agent)['open_requests'] == [str(request)]
        serve.agent(agent, 'answer', request_id=request, allow=True)
        eventually(lambda: outcomes(serve, agent) == ['completed'], 30)
        with pytest.raises(S.Refused):
            serve.agent(agent, 'answer', request_id=request, allow=True)
        assert len(answers_to(serve, vendor, request)) == 1
        assert len([e for e in serve.events(agent)['events'] if e['kind'] == 'approval_asked']) == 1


@pytest.mark.parametrize('vendor', VENDORS)
def test_a_request_withdrawn_while_the_supervisor_was_down_is_not_handled(tmp_path, vendor):
    with serving(tmp_path) as serve:
        agent = serve.start_agent(vendor, prompt=ask_text(vendor))
        request = eventually(lambda: [e for e in serve.events(agent)['events'] if e['kind'] == 'approval_asked'])[0]['request_id']
        serve.kill()
        (Path(serve.environment['STAND_IN_DIR']) / ('withdraw' if vendor == 'claude' else 'resolve')).write_text('1')
        agent_dir = serve.directory_of(agent)
        eventually(lambda: not (Path(serve.environment['STAND_IN_DIR']) / ('withdraw' if vendor == 'claude' else 'resolve')).exists())
        serve.start()
        eventually(lambda: serve.listing(agent)['status'] == 'attached', 40)
        assert serve.listing(agent)['open_requests'] == []
        closed = [e for e in serve.events(agent)['events'] if e['kind'] == 'request_closed']
        assert [(c['request_id'], c['how']) for c in closed] == [(request, 'withdrawn')]
        with pytest.raises(S.Refused):
            serve.agent(agent, 'answer', request_id=request, allow=True)
        assert answers_to(serve, vendor, request) == []
        assert agent_dir.host_alive()


def test_the_requests_a_claude_code_still_holds_are_fed_to_the_sdk_once_each_by_their_id(tmp_path):
    """`pending_permission_requests` of the initialize answer and the record give the same request: it is one."""
    from harness.agent_host import agentdir, claude
    agent = agentdir.AgentDir(tmp_path / 'a')
    agent.create(dict(vendor='claude', cwd=str(tmp_path)))
    request = dict(type='control_request', request_id='r-1', request=dict(subtype='can_use_tool', tool_name='Bash', input={}))
    held = dict(request_id='r-1', request=request['request'])
    link = agent_adapter.Link(agent=agent, start={}, write=lambda line: None)
    transport = claude.HostTransport(link, {})
    transport.replay(held)
    transport.replay(held)
    transport.replay(request)
    with agent.file(agentdir.RECORD).open('a') as stream:
        stream.write(json.dumps(dict(t=1, s='out', line=json.dumps(request))) + '\n')
        stream.write(json.dumps(dict(t=1, s='out', line=json.dumps(dict(type='result')))) + '\n')
    import asyncio

    async def read():
        found = []
        async for message in transport.read_messages():
            found.append(message)
            if message.get('type') == 'result':
                await transport.close()
        return found
    found = asyncio.run(read())
    assert [m.get('request_id') for m in found if m.get('type') == 'control_request'] == ['r-1']


@pytest.mark.parametrize('vendor', VENDORS)
def test_an_owners_session_whose_host_was_killed_comes_back_with_start_json_gets_nothing_and_its_turn_is_cut_off(tmp_path, vendor):
    with serving(tmp_path) as serve:
        agent_id = serve.start_agent(vendor, role='owner', prompt='sleep:30', permission_mode='acceptEdits' if vendor == 'claude' else 'default')
        agent = serve.directory_of(agent_id)
        eventually(lambda: agent.start.get('session_id') and turn_open(serve, agent_id))
        start_before = agent.start
        starts = len([e for e in agent.read(0)[0] if e['s'] == 'start'])
        kill_host(agent)
        wait_attached_again(serve, agent_id, starts)
        assert agent.start == start_before
        assert 'cut_off' in outcomes(serve, agent_id)
        assert [m['text'] for m in user_messages(serve, vendor)] == ['sleep:30']
        if vendor == 'claude':
            argv = json.loads((Path(serve.environment['STAND_IN_DIR']) / 'argv.json').read_text())
            assert f'--resume={start_before["session_id"]}' in argv
            assert '--model=sonnet' in argv and '--effort=high' in argv and '--permission-mode=acceptEdits' in argv
        else:
            resumes = [l for l in serve.log_lines() if l.get('method') == 'thread/resume']
            assert [r['params']['threadId'] for r in resumes] == [start_before['session_id']]
            assert resumes[0]['params']['model'] == 'sonnet' and resumes[0]['params']['approvalPolicy'] == 'never'


@pytest.mark.parametrize('vendor', VENDORS)
def test_a_worker_whose_host_was_killed_is_sent_one_go_on_message_and_is_raised_after_three_in_a_row(tmp_path, vendor):
    with serving(tmp_path, env=dict(STAND_IN_GOON='sleep')) as serve:
        agent_id = serve.start_agent(vendor, role='worker', prompt='sleep:30')
        agent = serve.directory_of(agent_id)
        eventually(lambda: agent.start.get('session_id') and turn_open(serve, agent_id))
        for round_number in range(1, 4):
            starts = len([e for e in agent.read(0)[0] if e['s'] == 'start'])
            kill_host(agent)
            wait_attached_again(serve, agent_id, starts)
            eventually(lambda: len(user_messages(serve, vendor)) == 1 + round_number, 30)
            eventually(lambda: turn_open(serve, agent_id), 30)
        messages = user_messages(serve, vendor)
        assert [m['text'] for m in messages] == ['sleep:30'] + [agent_adapter.GO_ON] * 3
        if vendor == 'claude':
            # A message the Supervisor composes carries client_composed: true; the owner's does not.
            assert [m['composed'] for m in messages] == [False, True, True, True]
        # The fourth is not sent: the Supervisor raises it with the owner.
        eventually(lambda: turn_open(serve, agent_id), 30)
        starts = len([e for e in agent.read(0)[0] if e['s'] == 'start'])
        kill_host(agent)
        wait_attached_again(serve, agent_id, starts)
        eventually(lambda: serve.listing(agent_id)['raised'])
        assert 'go-on' in serve.listing(agent_id)['raised'][-1]['reason']
        time.sleep(1)
        assert len(user_messages(serve, vendor)) == 4
        assert serve.call('agent_list')['notices']


@pytest.mark.parametrize('vendor', VENDORS)
def test_a_turn_waiting_on_an_approval_when_the_host_is_killed_is_not_answered_after_the_resume(tmp_path, vendor):
    with serving(tmp_path) as serve:
        agent_id = serve.start_agent(vendor, role='owner', prompt=ask_text(vendor))
        agent = serve.directory_of(agent_id)
        request = eventually(lambda: [e for e in serve.events(agent_id)['events'] if e['kind'] == 'approval_asked'])[0]['request_id']
        starts = len([e for e in agent.read(0)[0] if e['s'] == 'start'])
        kill_host(agent)
        wait_attached_again(serve, agent_id, starts)
        assert serve.listing(agent_id)['open_requests'] == []
        assert answers_to(serve, vendor, request) == []
        with pytest.raises(S.Refused):
            serve.agent(agent_id, 'answer', request_id=request, allow=True)
        assert 'cut_off' in outcomes(serve, agent_id)


@pytest.mark.parametrize('vendor', VENDORS)
def test_a_host_killed_while_the_supervisor_is_down_is_resumed_when_it_starts(tmp_path, vendor):
    with serving(tmp_path) as serve:
        agent_id = serve.start_agent(vendor, role='owner', prompt='sleep:30')
        agent = serve.directory_of(agent_id)
        eventually(lambda: agent.start.get('session_id') and turn_open(serve, agent_id))
        serve.kill()
        kill_host(agent)
        eventually(lambda: not agent.host_alive())
        serve.start()
        eventually(lambda: serve.listing(agent_id)['status'] == 'attached' and agent.host_alive(), 40)
        assert 'cut_off' in outcomes(serve, agent_id)
        assert [m['text'] for m in user_messages(serve, vendor)] == ['sleep:30']


@pytest.mark.parametrize('vendor', VENDORS)
def test_at_a_usage_limits_reset_one_go_on_message_is_sent_and_for_an_owners_session_none_when_cancelled(tmp_path, vendor):
    with serving(tmp_path) as serve:
        worker = serve.start_agent(vendor, role='worker', prompt='limit:2')
        owner = serve.start_agent(vendor, role='owner', prompt='limit:2', env=dict(STAND_IN_DIR=str(tmp_path / 'owner-stand-in')))
        eventually(lambda: 'usage_limit' in outcomes(serve, worker) and 'usage_limit' in outcomes(serve, owner))
        ended = [e for e in serve.events(worker)['events'] if e['kind'] == 'turn_ended'][0]
        assert ended['reset_at'] > time.time() - 5
        serve.call('agent_cancel_reset', id=owner)
        with pytest.raises(S.Refused):
            serve.call('agent_cancel_reset', id=worker)
        eventually(lambda: [m for m in user_messages(serve, vendor) if m['text'] == agent_adapter.GO_ON], 20)
        time.sleep(2)
        assert [m['text'] for m in user_messages(serve, vendor)].count(agent_adapter.GO_ON) == 1
        owner_log = tmp_path / 'owner-stand-in' / 'log.jsonl'
        assert agent_adapter.GO_ON not in owner_log.read_text()
        eventually(lambda: len(outcomes(serve, worker)) == 2 and outcomes(serve, worker)[1] == 'completed')


def test_a_third_adapter_declaring_other_operations_and_no_resume_runs_with_no_change_to_the_supervisor(tmp_path):
    with serving(tmp_path, agents=THIRD_CONFIG) as serve:
        agent_id = serve.start_agent('third')
        agent = serve.directory_of(agent_id)
        serve.agent(agent_id, 'ping')
        serve.agent(agent_id, 'send_input', text='hello')
        eventually(lambda: len([e for e in serve.events(agent_id)['events'] if e['kind'] == 'message' and e['role'] == 'assistant']) == 2)
        # An operation the adapter does not declare is refused, one the other adapters declare among them.
        for undeclared in ('interrupt', 'steer', 'set_model'):
            with pytest.raises(S.Refused, match='does not declare'):
                serve.agent(agent_id, undeclared)
        starts = len([e for e in agent.read(0)[0] if e['s'] == 'start'])
        kill_host(agent)
        # Its ended process is raised with the owner instead of resumed.
        eventually(lambda: serve.listing(agent_id)['raised'])
        assert 'no resume' in serve.listing(agent_id)['raised'][-1]['reason']
        time.sleep(1)
        assert not agent.host_alive()
        assert len([e for e in agent.read(0)[0] if e['s'] == 'start']) == starts
        assert serve.listing(agent_id)['status'] == 'ended'
        serve.kill()
        serve.start()
        eventually(lambda: serve.listing(agent_id)['status'] == 'ended')
        assert not agent.host_alive()


def test_a_codex_whose_schema_differs_from_the_kept_copy_starts_no_agent_is_raised_and_leaves_a_running_one(tmp_path):
    with serving(tmp_path) as serve:
        running = serve.start_agent('codex', prompt='echo:first')
        eventually(lambda: outcomes(serve, running) == ['completed'])
        stand_in = Path(serve.environment['STAND_IN_DIR'])
        (stand_in / 'schema-difference').write_text('v2/ThreadStartParams.json')
        with pytest.raises(S.Refused, match='differs from the kept copy in v2/ThreadStartParams.json'):
            serve.start_agent('codex', prompt='echo:second')
        assert [a['id'] for a in serve.call('agent_list')['agents']] == [running]
        assert 'differs from the kept copy' in serve.call('agent_list')['notices'][-1]['reason']
        # The running agent goes on.
        serve.agent(running, 'send_input', text='echo:third')
        eventually(lambda: outcomes(serve, running) == ['completed', 'completed'])
        assert serve.listing(running)['host_alive']


@pytest.mark.parametrize('field,value', [('model', 'a-model-that-is-not-listed'), ('effort', 'maximum')])
def test_a_model_or_effort_the_initialize_answer_does_not_list_closes_the_agent_and_is_raised(tmp_path, field, value):
    with serving(tmp_path) as serve:
        with pytest.raises(S.Refused, match='not one Claude Code lists'):
            serve.start_agent('claude', prompt='echo:hi', **{field: value})
        listed = serve.call('agent_list')
        assert [a['status'] for a in listed['agents']] == ['closed']
        assert listed['agents'][0]['raised'] and not listed['agents'][0]['host_alive']
        assert 'not one Claude Code lists' in listed['notices'][-1]['reason']
        assert user_messages(serve, 'claude') == []


def test_input_the_owner_typed_goes_without_client_composed_and_a_dontask_start_is_refused_with_no_directory(tmp_path):
    with serving(tmp_path) as serve:
        agent = serve.start_agent('claude', role='owner')
        eventually(lambda: serve.listing(agent)['status'] == 'attached')
        serve.agent(agent, 'send_input', text='echo:typed')
        serve.agent(agent, 'send_input', text='echo:composed', composed=True)
        eventually(lambda: len(user_messages(serve, 'claude')) == 2)
        assert [m['composed'] for m in user_messages(serve, 'claude')] == [False, True]
        before = sorted(p.name for p in serve.agents_root.iterdir())
        with pytest.raises(S.Refused, match='dontAsk'):
            serve.start_agent('claude', permission_mode='dontAsk')
        assert sorted(p.name for p in serve.agents_root.iterdir()) == before
