"""fyq751/fyq781: an isolated Claude Code launch keeps the broker's
ANTHROPIC_AUTH_TOKEN. _isolated_env drops a name Core derives when spec.env asks
(test_fyq438_rows pins that), so the adapter must not ask for the credential
removals on an isolated launch, whose environment starts empty anyway.
"""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base
from archeus.harnesses.claude_code import adapter as cc


def _paths(tmp_path):
    for d in ('h', 't', 'c'):
        (tmp_path / d).mkdir()
    return SimpleNamespace(home=str(tmp_path / 'h'), tmp=str(tmp_path / 't'),
                           config=str(tmp_path / 'c'))


def _spec(tmp_path, **kw):
    w = tmp_path / 'w'
    w.mkdir(exist_ok=True)
    return base.ExecutionSpec(execution_id=ids.new_id('execution'), prompt='p',
                              workdir=str(w), **kw)


def test_an_isolated_claude_launch_keeps_the_broker_token(tmp_path):
    spec = _spec(tmp_path, broker=base.BrokerLaunch(4321, 'brk_tok'), isolation=object())
    asked = cc.ClaudeCodeAdapter(exe='claude')._env(spec)
    assert 'ANTHROPIC_AUTH_TOKEN' not in asked
    paths = _paths(tmp_path)
    paths.config = base.ExecPaths(spec.execution_id).config    # the adapter names it
    env = base._isolated_env(replace(spec, env=asked), paths)
    assert env['ANTHROPIC_AUTH_TOKEN'] == 'brk_tok'
    assert env['ANTHROPIC_BASE_URL'] == 'http://127.0.0.1:4321'
    assert 'ANTHROPIC_API_KEY' not in env and 'CLAUDE_CODE_OAUTH_TOKEN' not in env


def test_a_plain_claude_launch_still_removes_the_inherited_credentials(tmp_path):
    asked = cc.ClaudeCodeAdapter(exe='claude')._env(_spec(tmp_path))
    for name in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN'):
        assert name in asked and asked[name] is None, name


def test_an_unknown_name_is_still_refused(tmp_path):
    with pytest.raises(ValueError, match='not a variable an isolated execution may be given'):
        base._isolated_env(_spec(tmp_path, env={'NOPE': 'x'}), _paths(tmp_path))
