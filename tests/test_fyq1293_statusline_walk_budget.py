"""fyq1293 (OWNER Q114 a): the statusline's roots-cache-miss walk has a small
directory budget. A walk cut short shows no repo count and stores no roots list."""
import os

from claude_sessions import config as cfg
from claude_sessions import repos
from claude_sessions import statusline


def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    os.makedirs(str(tmp_path / 'cfg'), exist_ok=True)


def _repo(path):
    os.makedirs(os.path.join(path, '.git'))
    with open(os.path.join(path, '.git', 'index'), 'wb') as f:
        f.write(b'x')
    return path


def test_statusline_walk_cut_short_shows_no_count_and_caches_nothing(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    parent = tmp_path / 'parent'
    for i in range(400):
        os.makedirs(str(parent / ('d%03d' % i)))
    _repo(str(parent / 'zz' / 'deep' / 'inner' / 'repo'))

    assert statusline._git_bits(str(parent)) == ('', '')
    assert not os.path.exists(repos._cache_file())


def test_statusline_counts_repos_when_the_walk_finishes(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    parent = tmp_path / 'parent'
    for i in range(18):
        os.makedirs(str(parent / ('d%02d' % i)))
    _repo(str(parent / 'a'))
    _repo(str(parent / 'b'))

    _, subs = statusline._git_bits(str(parent))
    assert '2 repos' in subs
