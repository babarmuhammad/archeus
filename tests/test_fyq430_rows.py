"""fyq430 rows (triage r56 T-2324 to T-2345): latch lock claim and link failure, test-filter
codepage, system prompt encoding, repos config header, short-name cache, doctor consumer
errors, diskgc removal logging and link containment, CLAUDE.md read error message,
protect_section line endings, statusline interpreter name, harness exe directories."""

import logging
import os
import sqlite3
import sys
import types
import io

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def _isolated_homes(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


# 2334-6 / 2341-4: a fresh lock that the stale takeover moved away is restored when the
# link back fails for a reason other than another holder taking the lock
def test_a_fresh_latch_lock_is_restored_when_linking_it_back_fails(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    with open(lock, 'w') as f:
        f.write('old')
    os.utime(lock, (0, 0))
    real_replace = os.replace

    def replace(src, dst, *a, **kw):
        if os.path.abspath(src) == os.path.abspath(lock):
            with open(lock, 'w') as f:            # a live holder re-created it meanwhile
                f.write('live holder')
        return real_replace(src, dst, *a, **kw)

    def link(src, dst, *a, **kw):
        raise PermissionError(13, 'denied')

    monkeypatch.setattr(os, 'replace', replace)
    monkeypatch.setattr(os, 'link', link)
    quota._take_stale_latch_lock(lock)
    with open(lock) as f:
        assert f.read() == 'live holder'
    assert [p for p in os.listdir(tmp_path) if p.startswith(os.path.basename(lock) + '.')] == []


# 2334-6: the claim file is removed even when a step after the move fails
def test_a_latch_lock_claim_is_removed_when_its_age_cannot_be_read(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    with open(lock, 'w') as f:
        f.write('old')
    os.utime(lock, (0, 0))
    real_getmtime = os.path.getmtime

    def getmtime(path):
        if '.lock.' in os.path.basename(str(path)):
            raise OSError(5, 'cannot stat')
        return real_getmtime(path)

    monkeypatch.setattr(os.path, 'getmtime', getmtime)
    quota._take_stale_latch_lock(lock)
    assert [p for p in os.listdir(tmp_path) if '.lock.' in p] == []


# 2334-2: a test runner output that is not in the console codepage still gets through
def test_test_output_in_an_unknown_codepage_is_still_filtered(monkeypatch, capsys):
    import locale
    from claude_sessions import testfilter_filter
    monkeypatch.setattr(locale, 'getpreferredencoding', lambda do_setlocale=True: 'no-such-codec')
    raw = b'FAILED test_x - assert caf\xe9 == 1\n1 failed in 0.1s\n'
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=io.BytesIO(raw)))
    testfilter_filter.main()
    out = capsys.readouterr().out
    assert 'FAILED test_x' in out
    assert '1 failed in 0.1s' in out


# 2334-12: the existing system prompt is read with the same encoding rule as the merge
def test_a_utf16_system_prompt_is_read_as_text_for_the_regeneration(tmp_path, monkeypatch):
    from claude_sessions import system_prompt, memory
    sp = tmp_path / 'system-prompt.txt'
    sp.write_bytes('OLD PROMPT TEXT'.encode('utf-16'))
    sent = []
    monkeypatch.setattr(system_prompt, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(system_prompt, 'text_input', lambda *a, **kw: '')
    monkeypatch.setattr(system_prompt, '_cls', lambda: None)
    monkeypatch.setattr(system_prompt, 'pause', lambda *a, **kw: None)
    monkeypatch.setattr(system_prompt, 'flash', lambda *a, **kw: None)
    monkeypatch.setattr(memory, '_claude_stdin', lambda prompt, *a, **kw: sent.append(prompt) or '')
    monkeypatch.setattr(memory, 'last_call_cancelled', False, raising=False)
    system_prompt.ai_generate_system_prompt(str(sp), 'proj', str(tmp_path), str(tmp_path))
    assert 'OLD PROMPT TEXT' in sent[0]
    assert '\x00' not in sent[0]


# 2333-5: a malformed section header ends the section; a worktree key below it is not git's
def test_a_malformed_config_header_does_not_keep_the_previous_section(tmp_path):
    from claude_sessions import repos
    tree = tmp_path / 'tree'
    tree.mkdir()
    gd = tmp_path / 'gd'
    gd.mkdir()
    (gd / 'config').write_text('[core]\n[core\nworktree = %s\n' % tree.as_posix(), encoding='utf-8')
    assert repos._linked_back(str(tree), str(gd)) is False


# 2328-3: a short or long name that could not be resolved is looked up again next time
def test_a_failed_short_name_lookup_is_retried_not_cached(monkeypatch):
    from archeus.core import homes as H
    calls = []

    def api(name):
        def fn(path, buf, n):
            calls.append(path)
            if len(calls) == 1:
                return 0
            buf.value = 'C:\\LONG~1'
            return 9
        return fn

    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setattr(H, '_win_api', api)
    assert H._win_name('C:/fyq430-probe-2328-3', 'GetLongPathNameW') is None
    assert H._win_name('C:/fyq430-probe-2328-3', 'GetLongPathNameW') == 'C:\\LONG~1'


# 2324-6: a locked consumer table is a finding, and the stuck check still runs
def test_a_locked_consumer_table_does_not_abort_the_doctor(tmp_path, monkeypatch, capsys):
    from archeus.core import doctor as doc
    from archeus.core.execution import manager
    from archeus.infra.db import connection, migrate
    db = tmp_path / 'archeus.db'
    db.write_bytes(b'')
    hook = tmp_path / 'hook.py'
    hook.write_text('x = 1\n', encoding='utf-8')
    seen = []

    class Rows:
        def __init__(self, rows):
            self.rows = rows

        def fetchone(self):
            return self.rows[0]

        def __iter__(self):
            return iter(self.rows)

    class Conn:
        def execute(self, sql, *a):
            seen.append(sql)
            if 'consumer_cursors' in sql:
                raise sqlite3.OperationalError('database is locked')
            if 'integrity_check' in sql:
                return Rows([('ok',)])
            if 'MAX(seq)' in sql:
                return Rows([(0,)])
            return Rows([])

        def close(self):
            pass

    monkeypatch.setattr(connection, 'db_path', lambda: str(db))
    monkeypatch.setattr(connection, 'inspect', lambda path: Conn())
    monkeypatch.setattr(migrate, 'version', lambda conn: 1)
    monkeypatch.setattr(migrate, 'migrations', lambda: [(1, 'x')])
    monkeypatch.setattr(manager, 'HOOK', str(hook))
    doc.doctor()
    out = capsys.readouterr().out
    assert 'cannot be read' not in out
    assert any('FROM executions' in s for s in seen)


# 2338-3b: a removal the OS refuses is logged, not silent
def test_a_refused_removal_logs_a_warning(tmp_path, monkeypatch, caplog):
    from claude_sessions import diskgc
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    f = cfg / 'x.jsonl'
    f.write_text('x', encoding='utf-8')

    def refuse(path):
        raise PermissionError(13, 'denied')

    monkeypatch.setattr(os, 'remove', refuse)
    with caplog.at_level(logging.WARNING, logger='archeus'):
        assert diskgc._remove(str(f), str(cfg)) is False
    assert any('x.jsonl' in r.getMessage() for r in caplog.records)


# 2338-3c: a dangling link inside the account directory is removed (the link, not its target)
def test_a_dangling_link_inside_the_account_directory_is_removed(tmp_path):
    from claude_sessions import diskgc
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    outside = tmp_path / 'elsewhere' / 'gone.jsonl'
    link = cfg / 'link.jsonl'
    try:
        os.symlink(str(outside), str(link))
    except OSError:
        pytest.skip('symlinks not available here')
    assert diskgc._remove(str(link), str(cfg)) is True
    assert not os.path.lexists(link)


# 2338-7: the KEEP fence takes the line ending of the section, not of some other line
def test_the_keep_fence_uses_the_line_ending_of_its_section(tmp_path):
    from claude_sessions import ctxaudit
    from claude_sessions import config as _c
    md = tmp_path / 'CLAUDE.md'
    md.write_bytes(b'intro\r\n# H\nbody\n# Other\r\n')
    assert ctxaudit.protect_section(str(md), 'body') is True
    out = md.read_bytes().decode('utf-8')
    assert (_c._KEEP_START + '\n') in out
    assert (_c._KEEP_START + '\r\n') not in out


# 2338-5: the windowless interpreter is found for a versioned python3.exe too
def test_the_windowless_interpreter_is_found_for_a_versioned_python_exe(tmp_path, monkeypatch):
    from claude_sessions import statusline
    exe = tmp_path / 'python3.exe'
    exe.write_text('x', encoding='utf-8')
    w = tmp_path / 'pythonw.exe'
    w.write_text('x', encoding='utf-8')
    monkeypatch.setattr(statusline.os, 'name', 'nt')
    monkeypatch.setattr(sys, 'executable', str(exe))
    assert statusline._interpreter() == str(w)


# 2338-2: a directory named like a harness binary is not an executable
def test_a_directory_matching_a_harness_binary_glob_is_not_the_exe(tmp_path, monkeypatch):
    import glob
    from claude_sessions import harnesses, proc
    d = tmp_path / 'tool.exe'
    d.mkdir()
    monkeypatch.setattr(glob, 'glob', lambda pat: [str(d)])
    monkeypatch.setattr(harnesses, 'descriptor',
                        lambda hid=None: {'exe_names': ['tool'], 'exe_globs': ['%s.exe']})
    monkeypatch.setattr(proc, 'which', lambda name: None)
    assert harnesses.exe('claude') is None


# 2336-6: an unreadable CLAUDE.md is reported as unreadable, not as an encoding problem
def test_an_unreadable_global_claude_md_is_not_reported_as_non_utf8(tmp_path, monkeypatch, caplog):
    from claude_sessions import conventions, config
    path = tmp_path / 'CLAUDE.md'
    path.write_text('mine\n', encoding='utf-8')
    monkeypatch.setattr(config, 'global_claude_md_for', lambda cfgdir=None: str(path))
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(conventions, 'build_block', lambda: 'block')

    def denied(*a, **kw):
        raise PermissionError(13, 'denied')

    monkeypatch.setattr(conventions, 'open', denied, raising=False)
    with caplog.at_level(logging.WARNING, logger='archeus'):
        assert conventions.sync_to_global(str(tmp_path)) is False
    messages = [r.getMessage() for r in caplog.records]
    assert messages and not any('not UTF-8' in m for m in messages)
