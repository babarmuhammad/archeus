import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        'tool_fyq847_indexnow', os.path.join(ROOT, 'tools', 'indexnow.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_main(monkeypatch, capsys, status):
    ix = _load()
    monkeypatch.setattr(ix, 'HOSTS', ('claudectl.space',))
    monkeypatch.setattr(ix, 'urls_for', lambda host: ['https://%s/a' % host])
    monkeypatch.setattr(ix, 'key_is_served', lambda host: True)
    monkeypatch.setattr(ix, 'submit', lambda host, urls: (status, ''))
    monkeypatch.setattr(ix.time, 'sleep', lambda s: None)
    rc = ix.main(['--submit'])
    return rc, capsys.readouterr().out


def test_a_2xx_other_than_200_or_202_is_not_a_success(monkeypatch, capsys):
    rc, out = _run_main(monkeypatch, capsys, 204)
    assert rc != 0
    assert 'submitted' not in out


def test_200_and_202_are_success(monkeypatch, capsys):
    for status in (200, 202):
        rc, out = _run_main(monkeypatch, capsys, status)
        assert rc == 0, status
        assert 'submitted: HTTP %d' % status in out
