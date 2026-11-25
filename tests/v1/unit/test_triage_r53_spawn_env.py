"""Triage r53 row 3: an unconfined spawn must not inherit Core's own env.

The non-isolated branch of `base.spawn` starts from the Core process environment;
the names Core's own tests and Core itself set (PYTEST_*, ARCHEUS_*) must not reach
the child, the same drop the own calls and the project checks already apply.
"""
import os

from archeus.core.domain import ids
from archeus.harnesses import base


class _Child:
    pid = 424243

    def poll(self):
        return None


def test_an_unisolated_child_does_not_inherit_pytest_or_archeus_names(tmp_path, monkeypatch):
    seen = []

    def detached(argv, *, cwd, env, **kw):
        seen.append(dict(env))
        return _Child(), None

    monkeypatch.setattr(base.proc, 'spawn_detached', detached)
    monkeypatch.setenv('ARCHEUS_LEAK_PROBE', 'x')
    monkeypatch.setenv('PYTEST_LEAK_PROBE', 'y')
    monkeypatch.setenv('KEEP_ME_PROBE', 'z')
    home = str(tmp_path / 'account-home')
    os.makedirs(home, exist_ok=True)
    spec = base.ExecutionSpec(
        execution_id=ids.new_id('execution'), workdir=str(tmp_path),
        account=base.AccountRef('claude_code:test', home),
        task_contract={'action_classes': [], 'estimate': 3}, prompt='p',
        hook_settings=('python', 'hook.py'))
    base.spawn(spec, ['python', '-c', 'pass'])
    env = seen[-1]
    assert 'PYTEST_LEAK_PROBE' not in env
    assert 'ARCHEUS_LEAK_PROBE' not in env
    assert env['KEEP_ME_PROBE'] == 'z'
    assert env['ARCHEUS_EXECUTION_ID'] == spec.execution_id
