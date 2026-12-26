"""fyq1049 (triage fyq1034 leftovers): exec-first words, TUI read-cache eviction,
extra-paths line injection, and a non-string session id in save_name.
"""

import json

import pytest

from archeus.cli.tui import app as A, client as C
from archeus.cli.tui.view import Style
from claude_sessions import config as cfg, diffview, health, sessions


class _Core:
    def get(self, path, timeout=None, **_k):
        return {'path': path}, 1


def _app(monkeypatch, cap):
    monkeypatch.setattr(A, 'CACHE_MAX', cap)
    return A.App(_Core(), Style(), size=lambda: (100, 30), stream=False)


def _ok(app, path):
    app.cache[path] = {'data': {}, 'error': None, 'gen': app.conn['gen'], 'seq': 1,
                       'stale': False}


@pytest.mark.parametrize('word', ['wsl', 'wsl.exe', 'msiexec', 'rundll32', 'regsvr32',
                                  'installutil', 'msbuild', 'lua', 'php', 'tclsh', 'wish',
                                  'expect', 'irb'])
def test_allowlist_never_proposes_a_missing_exec_word(tmp_path, monkeypatch, word):
    monkeypatch.setattr(health, 'frequent_bash_commands',
                        lambda folder: [(word, 3), ('ls', 3)])
    seen = {}
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: seen.update(new=new) or True)
    monkeypatch.setattr(cfg, 'write_atomic', lambda p, text: True)
    health.propose_allowlist(str(tmp_path), str(tmp_path))
    assert json.loads(seen['new'])['permissions']['allow'] == ['Bash(ls:*)']


def test_cache_cap_never_evicts_a_pending_transient_retry(monkeypatch):
    app = _app(monkeypatch, 4)
    app.cache['/v1/err'] = {'data': None, 'error': C.CoreError(0, 'network', {}),
                            'gen': app.conn['gen'], 'seq': None, 'stale': False,
                            'retry_at': app.now_ms() + 60000}
    for n in range(3):
        _ok(app, '/v1/ok/%d' % n)
    app.read('/v1/new')
    assert '/v1/err' in app.cache
    assert app.reads_pending()


def test_a_reread_path_is_the_newest_and_not_the_next_evicted(monkeypatch):
    app = _app(monkeypatch, 3)
    for p in ('/a', '/b', '/c'):
        _ok(app, p)
    app.cache['/a']['stale'] = True
    app.read('/a')
    app.read('/d')
    assert '/a' in app.cache and '/b' not in app.cache


@pytest.mark.parametrize('paths', [['a\n/etc/x'], ['x\r\ny'], ['# /tmp/evil']])
def test_extra_paths_with_a_line_break_or_hash_are_refused(tmp_path, paths):
    assert sessions.save_extra_paths(str(tmp_path), paths) is False
    assert not (tmp_path / 'extra-paths.txt').exists()


def test_save_name_refuses_a_non_string_session_id(tmp_path):
    with pytest.raises(ValueError):
        sessions.save_name(str(tmp_path), 5, 'x')
