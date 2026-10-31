"""Dispatch safety contract: d-ah-20260930-134221 and d-ah-20261005-000855."""
import importlib.util
from pathlib import Path
import sys

import pytest

spec = importlib.util.spec_from_file_location('sunset_codex_client', Path(__file__).resolve().parents[1] / 'client.py')
client = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = client
spec.loader.exec_module(client)


def test_read_only_dispatch_keeps_depth_zero_and_closes_unused_tools(monkeypatch, tmp_path):
    # The runtime admission gate is separate; no live codex process is started.
    monkeypatch.setattr(client, 'check_version', lambda *a, **kw: client.TESTED_VERSION)
    config = tmp_path / 'config.toml'
    config.write_text('[mcp_servers.node_repl]\ncommand = "node"\n')
    for resume in (None, 'guard-thread'):
        argv = client.exec_argv('inspect the assigned material', access='read-only', cwd=tmp_path,
                                home=tmp_path, resume=resume)
        assert 'agents.enabled=false' in argv
        assert '--disable' in argv and 'multi_agent' in argv and 'multi_agent_v2' in argv
        assert 'plugins' in argv and 'apps' in argv and 'mcp_servers.node_repl.enabled=false' in argv
        assert '--dangerously-bypass-approvals-and-sandbox' not in argv
        if resume:
            assert 'sandbox_mode=read-only' in argv
        else:
            assert argv[argv.index('--sandbox') + 1] == 'read-only'
    with pytest.raises(client.CodexOpsError):
        client.exec_argv('inspect', access='unrecognized-access', cwd=tmp_path)


class _Captured(Exception):
    pass


@pytest.mark.parametrize('resume', [None, 'guard-thread'])
def test_a_run_starts_in_the_absolute_directory_it_names(monkeypatch, tmp_path, resume):
    # f-ah-20261005-012844: a resume ran in the caller's directory, not the session's;
    # f-ah-20261005-013019: a relative cwd was resolved twice, giving toolprobe/toolprobe.
    monkeypatch.setattr(client, 'check_version', lambda *a, **kw: client.TESTED_VERSION)
    (tmp_path / 'toolprobe').mkdir()
    monkeypatch.chdir(tmp_path)
    seen = {}

    def runner(argv, *, cwd, env, timeout, input):
        seen.update(argv=argv, cwd=cwd)
        raise _Captured

    with pytest.raises(_Captured):
        client.run_exec('probe', access='read-only', cwd='toolprobe', resume=resume, runner=runner)
    assert seen['cwd'] == str(tmp_path.resolve() / 'toolprobe')
    if '-C' in seen['argv']:
        assert seen['argv'][seen['argv'].index('-C') + 1] == str(tmp_path.resolve() / 'toolprobe')


def test_a_refused_request_prints_the_api_message_not_its_json(tmp_path):
    # f-ah-20261005-013020: the error event's message held the whole pretty-printed JSON error.
    nested = '{\n  "error": {\n    "message": "Invalid schema for response_format",\n    "type": "invalid_request_error"\n  }\n}'
    assert client._error_text(nested) == 'Invalid schema for response_format'
    assert client._error_text({'message': nested}) == 'Invalid schema for response_format'


def _stream(*events):
    import json
    return '\n'.join(json.dumps(e) for e in events)


def test_a_failure_phrase_in_the_work_is_not_a_failure():
    # f-ah-20261026-132650: a completed run whose items quoted 'Not logged in' was refused as auth.
    for phrase in ('Not logged in', 'hit your usage limit', 'invalid_json_schema'):
        stdout = _stream({'type': 'thread.started', 'thread_id': 't'},
                         {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': f'the doc says {phrase}'}},
                         {'type': 'turn.completed', 'usage': {}})
        assert client.outcome(0, stdout, '').thread_id == 't'


def test_a_401_turn_failure_is_auth():
    # Measured 2026-10-27 on codex-cli 0.164.0 with an empty CODEX_HOME: no 'Not logged in'
    # anywhere, only a 401 in the error events and turn.failed, exit 1.
    message = 'unexpected status 401 Unauthorized: Missing bearer or basic authentication in header'
    stdout = _stream({'type': 'thread.started', 'thread_id': 't'}, {'type': 'turn.started'},
                     {'type': 'error', 'message': message}, {'type': 'turn.failed', 'error': {'message': message}})
    with pytest.raises(client.CodexOpsError) as caught:
        client.outcome(1, stdout, 'Reading additional input from stdin...\n')
    assert caught.value.kind == 'auth'


def test_a_schema_refusal_is_named_by_its_error_code():
    # codex-manual.md section 4 (measured 2026-08-06): the code, not the message, names it.
    stdout = _stream({'type': 'error', 'error': {'code': 'invalid_json_schema', 'message': "... In context=()"},
                      'status': 400})
    with pytest.raises(client.CodexOpsError) as caught:
        client.outcome(1, stdout, '')
    assert caught.value.kind == 'schema-refused'
