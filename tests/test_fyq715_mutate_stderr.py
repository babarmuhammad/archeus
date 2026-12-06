import importlib.util
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        'mutate_p11_fyq715', os.path.join(ROOT, 'tools', 'mutate_p11.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_pytest_guard_output_keeps_stderr(monkeypatch):
    mod = _load()
    fake = subprocess.CompletedProcess(['pytest'], 2, 'stdout-part', 'ERROR collecting: boom-on-stderr')
    monkeypatch.setattr(mod, 'run_guard', lambda cmd, **kw: fake)
    code, out = mod.pytest_guard(['tests/x.py'])
    assert code == 2
    assert 'boom-on-stderr' in out
