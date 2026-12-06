"""fyq751: archeus/harnesses/base.py _isolated_env. An adapter's spec.env removal
request (value None) must not drop a name Core derived, e.g. the broker's
ANTHROPIC_AUTH_TOKEN. claude_code/adapter.py _env asks for those three removals
on every launch.
"""
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base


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


def test_a_removal_request_keeps_the_broker_token_core_derives(tmp_path):
    """base.py:_isolated_env pops a derived name on a None request; the adapter sends
    None for ANTHROPIC_AUTH_TOKEN, which removed the broker's token (isolated launch
    then starts unauthenticated)."""
    p = _paths(tmp_path)
    spec = _spec(tmp_path, broker=base.BrokerLaunch(4321, 'brk_tok'),
                 env={'ANTHROPIC_API_KEY': None, 'ANTHROPIC_AUTH_TOKEN': None,
                      'CLAUDE_CODE_OAUTH_TOKEN': None})
    env = base._isolated_env(spec, p)
    assert env['ANTHROPIC_AUTH_TOKEN'] == 'brk_tok'
    assert env['ANTHROPIC_BASE_URL'] == 'http://127.0.0.1:4321'
    assert env['CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'] == '1'
    assert 'ANTHROPIC_API_KEY' not in env and 'CLAUDE_CODE_OAUTH_TOKEN' not in env


def test_a_removal_request_keeps_names_core_derives_itself(tmp_path, monkeypatch):
    monkeypatch.setenv('PATH', '')
    p = _paths(tmp_path)
    plain = base._isolated_env(_spec(tmp_path), p)
    asked = base._isolated_env(_spec(tmp_path, env={'HOME': None, 'TEMP': None, 'PATH': None}), p)
    for name in ('HOME', 'TEMP', 'PATH'):
        assert name in asked, name
        assert asked[name] == plain[name], name


def test_an_unknown_name_is_still_refused(tmp_path):
    with pytest.raises(ValueError, match='not a variable an isolated execution may be given'):
        base._isolated_env(_spec(tmp_path, env={'NOPE': 'x'}), _paths(tmp_path))
