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

    def runner(argv, *, cwd, env, timeout):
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
