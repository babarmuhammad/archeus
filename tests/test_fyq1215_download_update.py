"""download_update(): fetch the new archeus and its dependencies while archeus runs.

The runner is faked (proc.run); nothing here runs pip or touches the network.
The archeus home is a temp folder (config.config_dir), so the real one is never read.
"""
import os
import types

from claude_sessions import config as config_mod
from claude_sessions import jsonstore
from claude_sessions import versions as v
from claude_sessions import proc

LATEST = '1.7.0'
WHEELS = ('archeus-1.7.0-py3-none-any.whl', 'click-8.1.0-py3-none-any.whl')


def _home(monkeypatch, tmp_path, latest=LATEST, mode='pip'):
    home = tmp_path / 'archeus-home'
    home.mkdir()
    monkeypatch.setattr(config_mod, 'config_dir', str(home))
    monkeypatch.setattr(v, 'self_install_mode', lambda: mode)
    monkeypatch.setattr(v.proc, 'python_exe', lambda: 'PY')
    jsonstore.save(v._self_cache_path(), {'latest': latest, 'fetched': 0})
    return home


def _fake_pip(monkeypatch, rc=0, wheels=WHEELS, partial=False):
    calls = []

    def run(args, **kw):
        calls.append(list(args))
        dest = args[args.index('-d') + 1]
        os.makedirs(dest, exist_ok=True)
        if partial:
            with open(os.path.join(dest, WHEELS[0] + '.part'), 'w') as f:
                f.write('truncated')
        for name in wheels:
            with open(os.path.join(dest, name), 'w') as f:
                f.write('wheel')
        return types.SimpleNamespace(returncode=rc, stdout='', stderr='')

    monkeypatch.setattr(v.proc, 'run', run)
    return calls


def _files(root):
    out = set()
    for d, _, names in os.walk(root):
        for n in names:
            out.add(os.path.relpath(os.path.join(d, n), root))
    return out


def test_a_good_download_leaves_one_staged_folder_and_returns_it(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    calls = _fake_pip(monkeypatch)
    staged = v.download_update()
    staging = home / 'update-staging'
    assert staged == str(staging / LATEST)
    assert sorted(os.listdir(staging)) == [LATEST]
    assert sorted(os.listdir(staged)) == sorted(WHEELS)
    argv = calls[0]
    assert argv[:4] == ['PY', '-m', 'pip', 'download']
    assert 'archeus==1.7.0' in argv
    assert '--no-deps' not in argv and 'install' not in argv


def test_a_failed_download_leaves_no_folder_that_looks_ready(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    _fake_pip(monkeypatch, rc=1, partial=True)
    assert v.download_update() is None
    staging = home / 'update-staging'
    assert not (staging / LATEST).exists()
    assert not staging.exists() or os.listdir(staging) == []


def test_a_download_that_exits_zero_with_no_files_is_not_staged(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    _fake_pip(monkeypatch, rc=0, wheels=())
    assert v.download_update() is None
    assert not (home / 'update-staging' / LATEST).exists()


def test_a_second_call_for_the_same_version_reuses_the_staged_folder(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path)
    calls = _fake_pip(monkeypatch)
    first = v.download_update()
    second = v.download_update()
    assert first == second
    assert len(calls) == 1


def test_nothing_outside_the_staging_folder_is_written(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    before = _files(home)
    _fake_pip(monkeypatch)
    v.download_update()
    new = _files(home) - before
    assert new and all(p.startswith(os.path.join('update-staging', LATEST) + os.sep)
                       for p in new)


def test_pipx_returns_none_and_runs_nothing(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path, mode='pipx')
    calls = _fake_pip(monkeypatch)
    assert v.download_update() is None
    assert calls == []


def test_no_cached_version_returns_none_and_runs_nothing(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path, latest='')
    calls = _fake_pip(monkeypatch)
    assert v.download_update() is None
    assert calls == []
