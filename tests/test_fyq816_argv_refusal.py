import os

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base
from archeus.harnesses.claude_code import adapter as cc


def test_a_refused_argv_writes_no_settings_or_mcp_config(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    work = tmp_path / 'work'
    work.mkdir()
    spec = base.ExecutionSpec(execution_id=ids.new_id('execution'), prompt='p',
                              workdir=str(work), resume_ref='-x',
                              hook_settings=['py', 'hook.py'])
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter(exe='claude').argv(spec, '-x')
    res = base.ExecPaths(spec.execution_id).res
    assert not os.path.exists(os.path.join(res, 'settings.json'))
    assert not os.path.exists(os.path.join(res, 'mcp.json'))
