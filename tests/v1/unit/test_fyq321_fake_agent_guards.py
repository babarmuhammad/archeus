"""fyq321 (triage r53 T-9010.5): the fake's hook timeout is read outside the call's `try`.

A malformed ARCHEUS_HOOK_TIMEOUT used to be swallowed inside the hook's `try`, so the
call went ahead as 'proceed'. The value is read before the call and a bad one raises,
so the fake halts instead of allowing the call.
(T-9010.4, `..` in a scripted Write, is not changed here: test_FA22 pins that the fake
writes relative paths as a real agent does. Open question in the fyq321 report.)
"""

import subprocess

import pytest

from archeus.harnesses import fake_agent as fa


def test_hook_with_bad_timeout_does_not_run_the_call(monkeypatch):
    def must_not_run(*a, **kw):
        raise AssertionError('the hook must not run with a bad timeout')

    monkeypatch.setattr(subprocess, 'run', must_not_run)
    monkeypatch.setenv('ARCHEUS_HOOK_TIMEOUT', 'abc')
    with pytest.raises(ValueError):
        fa.hook(['hook-cmd'], {'name': 'Bash', 'input': {}})
