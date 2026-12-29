"""Two guards in the desktop web app, pinned on its source the way the other
web tests do: a list that failed to load must never be saved back over the
file, and the session list globals must change only when the list is painted."""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'claude_sessions', 'web', 'app.js')


def _src():
    with open(APP, encoding='utf-8') as f:
        return f.read()


def _fn(src, name):
    m = re.search(r'(?:async )?function ' + name + r'\(', src)
    assert m, name
    nxt = re.search(r'\n(?:async )?function |\n/\* ', src[m.end():])
    return src[m.start(): m.end() + (nxt.start() if nxt else len(src))]


def test_saving_an_extra_path_or_dir_list_needs_a_loaded_list_and_checks_the_reply():
    src = _src()
    for name in ('savePaths', 'saveDirs'):
        body = _fn(src, name)
        assert 'dataset.loaded' in body, name
        assert 'r.ok' in body, name


def test_a_list_is_marked_loaded_only_by_a_successful_read():
    src = _src()
    assert "dataset.loaded='1'" in _fn(src, 'dirRows')
    # an error reply is JSON too: only a reply that carries the list may paint it
    assert "Array.isArray(d.paths)&&dirRows('xpaths'" in src
    assert "Array.isArray(d.dirs)&&dirRows('xdirs'" in src
    assert "dirRows('xpaths',d.paths||[])" not in src


def test_session_globals_change_only_when_the_list_is_painted():
    body = _fn(_src(), 'drawSessions')
    painted = body.index('if(!shell(nav')
    assert 'SESS=d.sessions' not in body
    assert body.index('SESS=list') > painted
