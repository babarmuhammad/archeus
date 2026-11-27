"""fyq383 rows: quota latch takeover, origin rename path, bash-log lock, sessions cache copy,
origin backend release race, test-filter codepage, system prompt handle, origin saturation log."""

import gc
import io
import json
import logging
import locale
import os
import sys
import types
import warnings

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# G04 2297-F2: a stale-lock waiter must not delete a fresh lock another holder just took
def test_a_stale_latch_lock_taken_over_by_another_holder_is_not_deleted(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    monkeypatch.setattr(quota, '_LATCH_LOCK_WAIT', 0.2)
    with open(lock, 'w') as f:
        f.write('old')
    os.utime(lock, (0, 0))

    real_remove, real_replace = os.remove, os.replace

    def fresh_holder_appears(path):
        # the other waiter wins the race: its new claim lands on the path we are about to take
        if os.path.abspath(path) == os.path.abspath(lock) and os.path.getmtime(lock) < 1000:
            with open(lock, 'w') as f:
                f.write('other holder')
        return None

    def remove(path, *a, **kw):
        fresh_holder_appears(path)
        return real_remove(path, *a, **kw)

    def replace(src, dst, *a, **kw):
        fresh_holder_appears(src)
        return real_replace(src, dst, *a, **kw)

    monkeypatch.setattr(os, 'remove', remove)
    monkeypatch.setattr(os, 'replace', replace)
    with quota._latch_lock():
        pass
    assert os.path.exists(lock)
    with open(lock) as f:
        assert f.read() == 'other holder'


# G05 2297-F5: a rename into an automation path is seen on the destination side
def test_a_rename_into_an_automation_path_is_reported():
    from archeus.core.execution import origin
    res = origin.classify(['R a.txt -> .claude/settings.json'], 1)
    assert res['automation_touched'] == ['.claude/settings.json']


def test_a_rename_out_of_an_automation_path_is_reported():
    from archeus.core.execution import origin
    res = origin.classify(['R .claude/settings.json -> a.txt'], 1)
    assert res['automation_touched'] == ['.claude/settings.json']


def test_a_copy_into_an_automation_path_is_reported():
    from archeus.core.execution import origin
    res = origin.classify(['C a.txt -> .git/hooks/pre-commit'], 0)
    assert res['automation_touched'] == ['.git/hooks/pre-commit']


# G08 2298-F10: a bash-log append must not run while another writer holds the log lock
def test_a_bash_log_append_waits_for_the_log_lock(tmp_path, monkeypatch):
    from claude_sessions import logbash_hook, proc, store
    monkeypatch.setattr(store, 'workdir', lambda cwd: str(tmp_path))
    payload = json.dumps({'cwd': str(tmp_path), 'tool_input': {'command': 'ls -la'}})
    monkeypatch.setattr(sys, 'stdin', io.StringIO(payload))
    log = tmp_path / 'bash-log.txt'
    with proc.file_lock(str(log) + '.lock', wait=1.0):
        logbash_hook.main([])
        assert not log.exists() or 'ls -la' not in log.read_text(encoding='utf-8')
    monkeypatch.setattr(sys, 'stdin', io.StringIO(payload))
    logbash_hook.main([])
    assert 'ls -la' in log.read_text(encoding='utf-8')


# G18 T2313-F9: a released connection must not be re-inserted by the reader path
def test_a_release_during_the_expired_check_leaves_no_entry(monkeypatch):
    from archeus.api import origin
    from archeus.node import attest as _attest
    from archeus.node import origin_windows as ow
    port = 54321
    ctx = origin.ConnectionContext(object(), ('127.0.0.1', 8731), ('127.0.0.1', port), 'f9')
    binding = _attest.ProcessBinding(port, 10, 5.0, 1000.0, False)
    readers = types.SimpleNamespace(
        reattest=True,
        attest_kwargs=lambda p: {'remote_port': p, 'clock': lambda: 1000.0},
        recheck_kwargs=lambda: {'clock': lambda: 1000.0})
    backend = ow.WindowsOriginBackend(readers=readers)
    ev = origin.OriginEvidence(origin=origin.OriginClass.EXECUTION, path=origin.PathClass.UNAPPROVED,
                               identity='p', process_binding=binding,
                               accept_generation=ctx.accept_generation, reason='attested')
    backend._rebound[ctx.accept_generation] = (binding, binding, None)

    def expired_and_released(b, **kw):
        backend.release(ctx, ev)
        return _attest.AttestResult(False, None, (_attest.EXPIRED,))

    monkeypatch.setattr(_attest, 'binding_valid', expired_and_released)
    monkeypatch.setattr(_attest, 'attest_peer',
                        lambda **kw: _attest.AttestResult(True, binding, ()))
    assert backend.valid(ctx, ev) is False
    assert ctx.accept_generation not in backend._rebound


@pytest.mark.xfail(strict=True, reason='T2313-F9 absent-key half: owner question T2313-F10')
def test_a_release_before_the_first_reattest_leaves_no_entry(monkeypatch):
    from archeus.api import origin
    from archeus.node import attest as _attest
    from archeus.node import origin_windows as ow
    port = 54321
    ctx = origin.ConnectionContext(object(), ('127.0.0.1', 8731), ('127.0.0.1', port), 'f9b')
    binding = _attest.ProcessBinding(port, 10, 5.0, 1000.0, False)
    readers = types.SimpleNamespace(
        reattest=True,
        attest_kwargs=lambda p: {'remote_port': p, 'clock': lambda: 1000.0},
        recheck_kwargs=lambda: {'clock': lambda: 1000.0})
    backend = ow.WindowsOriginBackend(readers=readers)
    ev = origin.OriginEvidence(origin=origin.OriginClass.EXECUTION, path=origin.PathClass.UNAPPROVED,
                               identity='p', process_binding=binding,
                               accept_generation=ctx.accept_generation, reason='attested')

    def expired_and_released(b, **kw):
        backend.release(ctx, ev)
        return _attest.AttestResult(False, None, (_attest.EXPIRED,))

    monkeypatch.setattr(_attest, 'binding_valid', expired_and_released)
    monkeypatch.setattr(_attest, 'attest_peer',
                        lambda **kw: _attest.AttestResult(True, binding, ()))
    assert backend.valid(ctx, ev) is False
    assert ctx.accept_generation not in backend._rebound


# T9097-F1: a non-UTF-8 pipe line is decoded in the console codepage, not as U+FFFD
@pytest.mark.parametrize('codepage, text', [('cp1252', 'café'), ('cp936', '中文')])
def test_a_non_utf8_test_output_line_keeps_its_text(monkeypatch, capsys, codepage, text):
    from claude_sessions import testfilter_filter
    monkeypatch.setattr(locale, 'getpreferredencoding', lambda do_setlocale=True: codepage)
    raw = ('FAILED test_x - assert %s == 1\n' % text).encode(codepage) + b'1 failed in 0.1s\n'
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=io.BytesIO(raw)))
    testfilter_filter.main()
    out = capsys.readouterr().out
    assert text in out
    assert '�' not in out


# T9097-F5: the existing system prompt file is closed after it is read
def test_the_existing_system_prompt_file_is_closed(tmp_path, monkeypatch):
    from claude_sessions import system_prompt, memory
    sp = tmp_path / 'system-prompt.txt'
    sp.write_text('old prompt', encoding='utf-8')
    monkeypatch.setattr(system_prompt, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(system_prompt, 'text_input', lambda *a, **kw: '')
    monkeypatch.setattr(system_prompt, '_cls', lambda: None)
    monkeypatch.setattr(system_prompt, 'pause', lambda *a, **kw: None)
    monkeypatch.setattr(system_prompt, 'flash', lambda *a, **kw: None)
    monkeypatch.setattr(memory, '_claude_stdin', lambda *a, **kw: '')
    monkeypatch.setattr(memory, 'last_call_cancelled', False, raising=False)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always', ResourceWarning)
        system_prompt.ai_generate_system_prompt(str(sp), 'proj', str(tmp_path), str(tmp_path))
        gc.collect()
    assert not [w for w in seen if issubclass(w.category, ResourceWarning)
                and 'system-prompt' in str(w.message)]


# 9075-6: a saturated origin backend logs why it refused
def test_a_saturated_origin_backend_logs_a_warning(monkeypatch, caplog):
    from archeus.api import origin
    monkeypatch.setattr(origin, '_slots', origin.threading.BoundedSemaphore(1))
    origin._slots.acquire()
    with caplog.at_level(logging.WARNING, logger='archeus.api.origin'):
        with pytest.raises(TimeoutError):
            origin.bounded(lambda: None)
    assert any('saturated' in r.getMessage() for r in caplog.records)
