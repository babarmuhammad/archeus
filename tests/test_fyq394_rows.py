"""Round 55 triage rows built on pv20-fyq394: one section per row.

Seams: monkeypatched os, tempfile, io and datetime calls; scripted TUI keys.
No network, no real jobs.
"""

import importlib.util
import io
import os
import stat
import sys
import tempfile
import time
from pathlib import Path

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from harness import ESC, run_flow  # noqa: E402

from claude_sessions import conventions, diskgc, sessions, status_hook  # noqa: E402


def _load_tool(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(os.path.dirname(HERE), 'tools', name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── 9091-1 / 9092-2: the child PATH is joined with the platform separator ──

def test_9091_1_extra_path_joins_with_os_pathsep(monkeypatch):
    monkeypatch.setattr(os, 'pathsep', ':')
    assert sessions.prepend_path(['/a', '/b'], '/usr/bin') == '/a:/b:/usr/bin'


def test_9091_1_empty_base_path_adds_no_trailing_separator(monkeypatch):
    monkeypatch.setattr(os, 'pathsep', ':')
    assert sessions.prepend_path(['/a'], '') == '/a'


# ── 9091-2: a read-only file is removed after one chmod retry ──

@pytest.mark.skipif(os.name != 'nt', reason='the read-only flag blocks a delete on Windows only')
def test_9091_2_remove_retries_once_after_a_permission_error(tmp_path, monkeypatch):
    acct = tmp_path / 'acct'
    acct.mkdir()
    old = acct / 'old.jsonl'
    old.write_text('x', encoding='utf-8')
    real_remove, calls = os.remove, []

    def flaky(p, *a, **k):
        calls.append(p)
        if len(calls) == 1:
            raise PermissionError(13, 'Permission denied')
        return real_remove(p, *a, **k)

    monkeypatch.setattr(os, 'remove', flaky)
    assert diskgc._remove(str(old), str(acct)) is True
    assert not old.exists()
    assert len(calls) == 2


# ── 9091-7: a BOM in the global CLAUDE.md is not kept as text ──

def test_9091_7_bom_only_global_claude_md_gets_no_stray_bom(tmp_path, monkeypatch):
    from claude_sessions import config
    path = tmp_path / 'CLAUDE.md'
    path.write_bytes(b'\xef\xbb\xbf')
    monkeypatch.setattr(config, 'global_claude_md_for', lambda cfgdir=None: str(path))
    monkeypatch.setattr(conventions, 'build_block', lambda: 'block')
    assert conventions.sync_to_global(str(tmp_path)) is True
    text = path.read_bytes().decode('utf-8')
    assert '\ufeff' not in text
    assert 'block' in text


# ── G13 / 2308-F4: gen_tour keeps the mode of the file it replaces ──

def test_g13_gen_tour_keeps_the_mode_of_the_existing_output(tmp_path, monkeypatch):
    gt = _load_tool('gen_tour')
    out = tmp_path / 'tour.ts'
    out.write_text('old\n', encoding='utf-8')
    os.chmod(out, 0o640)
    mode = stat.S_IMODE(os.stat(out).st_mode)
    monkeypatch.setattr(gt, 'OUT', str(out))
    monkeypatch.setattr(gt, 'render', lambda: 'body\n')
    chmods, real_chmod = [], os.chmod

    def record(p, m, *a, **k):
        chmods.append((str(p), m))
        return real_chmod(p, m, *a, **k)

    monkeypatch.setattr(os, 'chmod', record)
    assert gt.main([]) == 0
    assert any(m == mode and p != str(out) for p, m in chmods)
    assert stat.S_IMODE(os.stat(out).st_mode) == mode


# ── 2308-F4 / F7: gen_tour closes its fd and removes a dangling staged link ──

def test_f7_gen_tour_closes_the_fd_and_removes_a_dangling_staged_link(tmp_path, monkeypatch):
    gt = _load_tool('gen_tour')
    out = tmp_path / 'tour.ts'
    monkeypatch.setattr(gt, 'OUT', str(out))
    monkeypatch.setattr(gt, 'render', lambda: 'body\n')
    seen, real_mkstemp, real_open = {}, tempfile.mkstemp, io.open

    def staged(dir=None, suffix=None, **k):
        fd, real = real_mkstemp(dir=dir, suffix=suffix)
        link = real + '.link'
        try:
            os.symlink(str(tmp_path / 'missing'), link)
        except OSError:
            link = real     # no symlink privilege here: the fd half still runs
        seen['fd'], seen['tmp'] = fd, link
        return fd, link

    def open_or_fail(f, *a, **k):
        if isinstance(f, int):
            raise OSError('disk full')
        return real_open(f, *a, **k)

    monkeypatch.setattr(tempfile, 'mkstemp', staged)
    monkeypatch.setattr(gt.io, 'open', open_or_fail)
    with pytest.raises(OSError):
        gt.main([])
    with pytest.raises(OSError):
        os.fstat(seen['fd'])
    assert not os.path.lexists(seen['tmp'])
    assert not out.exists()


# ── F7: gen_ui closes the fd when the staged file cannot be wrapped ──

def test_f7_gen_ui_closes_the_fd_when_fdopen_fails(tmp_path, monkeypatch):
    gu = _load_tool('gen_ui')
    target = tmp_path / 'out.ts'
    monkeypatch.setattr(gu, 'outputs', lambda: ({str(target): 'x'}, []))
    seen, real_mkstemp = {}, tempfile.mkstemp

    def staged(dir=None, suffix=None, **k):
        fd, p = real_mkstemp(dir=dir, suffix=suffix)
        seen['fd'], seen['tmp'] = fd, p
        return fd, p

    def fail(*a, **k):
        raise OSError('no wrapper')

    monkeypatch.setattr(tempfile, 'mkstemp', staged)
    monkeypatch.setattr(os, 'fdopen', fail)
    assert gu.main([]) == 1
    with pytest.raises(OSError):
        os.fstat(seen['fd'])
    assert not os.path.lexists(seen['tmp'])


# ── F6 (status_hook): the tmp sweep reaps future-dated and old debris ──

def test_f6_tmp_debris_a_future_or_hour_old_is_swept_and_a_fresh_one_kept(tmp_path):
    d = tmp_path / status_hook.DIRNAME
    d.mkdir()
    now = time.time()
    for name, when in {'future.1.tmp': now + 3600, 'old.2.tmp': now - 7200,
                       'fresh.3.tmp': now}.items():
        p = d / name
        p.write_text('{}', encoding='utf-8')
        os.utime(p, (when, when))
    status_hook.read_all(str(tmp_path))
    assert not (d / 'future.1.tmp').exists()
    assert not (d / 'old.2.tmp').exists()
    assert (d / 'fresh.3.tmp').exists()


# ── G59 / 9096-2: an out-of-range mtime shows a placeholder, the menu stays up ──

def test_g59_out_of_range_mtime_does_not_crash_the_sessions_menu(tmp_path, monkeypatch):
    import claude_sessions.session_menu as sm

    class _NoDate:
        @staticmethod
        def fromtimestamp(ts, *a):
            raise OSError(22, 'Invalid argument')

    monkeypatch.setattr(sm, 'datetime', _NoDate)
    rows = [(1.0, 'sid-1', 'hello preview', 0)]
    _ret, cap, _ex = run_flow(monkeypatch, [*ESC], sm.sessions_menu,
                              rows, str(tmp_path), 'alpha', str(tmp_path))
    assert 'hello preview' in cap.plain
