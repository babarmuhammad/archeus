"""fyq684: the baseline lookup matches a failed check whose stored name was redacted."""
from contextlib import contextmanager

from archeus.core.application import optins
from archeus.core.verification import evidence
from archeus.core.verification import worker as W

SECRET = 'sk-abcdefgh12345678'
CMD = 'npm test --token=' + SECRET


class _Db:
    @contextmanager
    def read(self):
        yield None


class _Node:
    def base_checkout(self, root, tree, rev):
        pass

    def drop_checkout(self, root, tree):
        return True


def test_a_redacted_failed_test_still_gets_its_base_run(monkeypatch):
    monkeypatch.setattr(optins, 'effective', lambda *a, **k: {W.BASELINE})
    monkeypatch.setattr(W, '_rows', lambda *a, **k: [])
    ran = []

    def fake_run(node, tree, todo, **kw):
        ran.extend(todo)
        return [{'name': 'x', 'kind': 'command', 'result': 'fail', 'baseline': None}]

    monkeypatch.setattr(evidence, 'run_commands', fake_run)
    w = W.VerifyWorker.__new__(W.VerifyWorker)
    w.db, w.node, w.timeout_s = _Db(), _Node(), 1
    checks = [evidence.check_of('test', CMD, ['npm', 'test', '--token=' + SECRET],
                                {'output': None, 'exit_code': 1, 'duration_ms': 1,
                                 'output_bytes': 0, 'truncated': False, 'error': None})]
    assert checks[0]['result'] == 'fail' and SECRET not in checks[0]['name']
    from types import SimpleNamespace
    m = SimpleNamespace(project_id='p')
    w._with_base('ver_fyq684', m, 'plan', '/root', 'a' * 40, [('test', CMD)], checks, 'v')
    assert ran == [('test', CMD)]
