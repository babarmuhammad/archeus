"""fyq433 rows (triage r56, T-2346..T-2367): each test fails on the defect its row names."""

import io
import os
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests' / 'v1' / 'unit'))


# ── 2351 #3, #4 · 2353 #3 · 2367 F1 (fail closed on a denied e-stop lookup) ──

@pytest.fixture
def denied_lstat(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))

    def lstat(path, *a, **k):
        if str(path).endswith('STOP'):
            raise PermissionError(13, 'Access is denied', path)
        return real(path, *a, **k)
    real = os.lstat
    monkeypatch.setattr(os, 'lstat', lstat)


def test_a_denied_e_stop_lookup_reads_as_armed_in_every_reader(denied_lstat):
    from archeus.core.application import authorization
    from archeus.core import runtime
    from archeus.node import local
    assert local.LocalNode.disarmed() is True
    assert runtime.paths_disarmed() is True
    assert authorization.estop_armed() is True


def test_a_missing_e_stop_sentinel_still_reads_as_not_armed(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    from archeus.node import local
    assert local.LocalNode.disarmed() is False


def test_the_run_check_cap_keeps_watching_when_one_fstat_is_denied(tmp_path, monkeypatch):
    from archeus.node import local as L
    real = os.fstat
    seen = []

    def fstat(fd):
        if threading.current_thread() is not threading.main_thread() and not seen:
            seen.append(fd)
            raise PermissionError(13, 'denied')
        return real(fd)
    monkeypatch.setattr(os, 'fstat', fstat)
    monkeypatch.setattr(L, 'CHECK_OUTPUT_CAP', 2000)
    code = 'import sys\nwhile True:\n    sys.stdout.write("x" * 100)\n    sys.stdout.flush()'
    r = L.LocalNode.run_check(str(tmp_path), [sys.executable, '-c', code],
                              timeout=10, out_path=str(tmp_path / 'check.out'))
    assert seen, 'the watcher never read the size'
    assert r['truncated'] is True and 'passed 2000 bytes' in r['error']


# ── 2366 #12 (gen_ui staging cleanup on any exception) ──

def test_an_interrupted_ui_staging_leaves_no_temp_file(tmp_path, monkeypatch):
    import gen_ui
    one = tmp_path / 'one.ts'
    one.write_text('old\n', encoding='utf-8')
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({str(one): 'new\n'}, []))

    def interrupted(*_a):
        raise KeyboardInterrupt
    monkeypatch.setattr(gen_ui.os, 'chmod', interrupted)
    with pytest.raises(KeyboardInterrupt):
        gen_ui.main([])
    assert list(tmp_path.glob('*.tmp')) == []
    assert one.read_text(encoding='utf-8') == 'old\n'


# ── 2346 F10 (mutate_p18 names pytest only, node and timeout runs also land here) ──

def test_a_broken_mutant_message_does_not_name_pytest_alone(monkeypatch, capsys):
    import mutate_p18
    monkeypatch.setattr(mutate_p18, 'MUTATIONS', [('X1', 'a mutant', [], ['t.py::a'])])
    results = iter([(0, ''), (2, 'collection error')])
    monkeypatch.setattr(mutate_p18, '_run', lambda tests, fail_fast=True: next(results))
    monkeypatch.setattr(mutate_p18, '_needs_build', lambda tests: False)
    mutate_p18._suite([])
    out = capsys.readouterr().out
    assert '1 broken' in out
    assert 'pytest exit' not in out


# ── 2359 F2 (a malformed <loc> aborts the whole sitemap read) ──

def test_a_loc_that_urlparse_rejects_is_left_out_and_the_rest_kept(monkeypatch, capsys):
    import indexnow
    monkeypatch.setattr(indexnow, '_get', lambda url: (
        '<loc>https://[bad</loc><loc>https://claudectl.space/a</loc>'))
    assert indexnow.urls_for('claudectl.space') == ['https://claudectl.space/a']


# ── 2362 F1 (a binding ceiling above Core policy is refused on every field) ──

@pytest.mark.parametrize('field, value', [('idle_s', 999.0), ('max_response', 1 << 40),
                                          ('max_headers', 10000), ('max_header_bytes', 1 << 30)])
def test_a_binding_above_core_policy_is_refused_on_every_ceiling(field, value):
    import test_broker_gaps as H
    from archeus.node import broker as B
    b, _ = H.broker()
    with pytest.raises(B.Refused) as raised:
        b.issue(H.binding(limits=B.BrokerLimits(max_requests=3, **{field: value})))
    assert raised.value.status == 403
