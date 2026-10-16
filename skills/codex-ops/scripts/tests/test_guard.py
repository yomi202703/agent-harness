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
