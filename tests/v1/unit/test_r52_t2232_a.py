"""Strict xfail probes for the T-2232 review of the mutation runner (tools/mutate_p18.py)
and of the mxc suites' headers. Each probe fails today for the reason in its marker;
the fixes flip them to plain tests. The runner is driven on a temp tree, never on the
real archeus sources."""

import importlib
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mutate_p11  # noqa: E402
import mutate_p18  # noqa: E402

MID = 'T01'
ORIGINAL = 'alpha = 1\n'


def _tree(tmp_path, monkeypatch):
    target = tmp_path / 'target.py'
    target.write_text(ORIGINAL, encoding='utf-8', newline='')
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    monkeypatch.setattr(mutate_p18, 'MUTATIONS', [
        (MID, 'alpha becomes beta', [('target.py', 'alpha', 'beta')], ['tests/x.py::t'])])
    return target


@pytest.mark.xfail(strict=True, reason='an unknown mutant id is not refused: the run exits 0 '
                                       'after "0/0 killed"')
@pytest.mark.parametrize('argv', [['W48'], ['--help']])
def test_an_unknown_id_on_a_real_suite_exits_non_zero(argv):
    proc = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'mutate_mxc_wire.py'), *argv],
                          cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert proc.returncode != 0, proc.stdout


@pytest.mark.xfail(strict=True, reason='a selection that names an unknown id next to a known one '
                                       'silently drops the unknown id')
def test_a_selection_with_an_unknown_id_is_refused(tmp_path, monkeypatch):
    target = _tree(tmp_path, monkeypatch)
    monkeypatch.setattr(mutate_p18, '_run', lambda tests, fail_fast=True: (0, ''))
    with pytest.raises(SystemExit):
        mutate_p18.run([MID, 'T99'])
    assert target.read_text(encoding='utf-8') == ORIGINAL


@pytest.mark.xfail(strict=True, reason='a timed-out mutant run is scored killed (caught = code != 0)')
def test_a_timed_out_mutant_run_is_not_reported_as_killed(tmp_path, monkeypatch, capsys):
    _tree(tmp_path, monkeypatch)
    calls = {'n': 0}

    def fake_run(cmd, *args, **kwargs):
        calls['n'] += 1
        if calls['n'] == 1:                              # the unmutated baseline passes
            return subprocess.CompletedProcess(cmd, 0, '', '')
        raise subprocess.TimeoutExpired(cmd, 1)

    monkeypatch.setattr(subprocess, 'run', fake_run)
    mutate_p18.run([MID])
    out = capsys.readouterr().out
    assert re.search(r'^%s\s+killed' % MID, out, re.M) is None, out


@pytest.mark.xfail(strict=True, reason='a second run starts while the first holds the tree; '
                                       'nothing refuses it, so both write the same files')
def test_a_second_run_is_refused_while_a_first_holds_the_tree(tmp_path, monkeypatch):
    _tree(tmp_path, monkeypatch)
    seen = []

    def fake_run(tests, fail_fast=True):
        if not fail_fast and not seen:                   # inside the first run's pre-check
            seen.append('nested')
            try:
                mutate_p18.run([MID])
                seen.append('ran')
            except SystemExit:
                seen.append('refused')
        return 0, ''

    monkeypatch.setattr(mutate_p18, '_run', fake_run)
    mutate_p18.run([MID])
    assert seen[-1:] == ['refused'], seen


@pytest.mark.xfail(strict=True, reason='there is no --check mode: the flag is taken as an unknown '
                                       'id and the anchors are only checked inside a full run')
def test_check_mode_validates_anchors_without_running_a_test(tmp_path, monkeypatch):
    target = _tree(tmp_path, monkeypatch)
    ran = []
    monkeypatch.setattr(mutate_p18, '_run', lambda tests, fail_fast=True: ran.append(tests) or (0, ''))
    assert mutate_p18.run(['--check']) == 0
    assert ran == [], ran
    assert target.read_text(encoding='utf-8') == ORIGINAL


SUITE_HEADERS = [
    'mutate_mxc_boundary', 'mutate_mxc_broker', 'mutate_mxc_g', 'mutate_mxc_gen',
    'mutate_mxc_lifecycle', 'mutate_mxc_policy', 'mutate_mxc_verifier', 'mutate_mxc_watchdog_host',
    'mutate_mxc_wire',
    pytest.param('mutate_mxc_seed', marks=pytest.mark.xfail(
        strict=True, reason='the header does not name archeus/node/local.py, which MS29/MS30 edit')),
    pytest.param('mutate_mxc_job', marks=pytest.mark.xfail(
        strict=True, reason='no module header: no usage line, no target files, no warning')),
    pytest.param('mutate_mxc_ledger', marks=pytest.mark.xfail(
        strict=True, reason='no module header: no usage line, no target files, no warning')),
    pytest.param('mutate_mxc_native', marks=pytest.mark.xfail(
        strict=True, reason='no module header: no usage line, no target files, no warning')),
    pytest.param('mutate_mxc_w32', marks=pytest.mark.xfail(
        strict=True, reason='no module header: no usage line, no target files, no warning')),
]


@pytest.mark.parametrize('suite', SUITE_HEADERS)
def test_every_mxc_suite_header_names_the_files_it_edits(suite):
    mod = importlib.import_module(suite)
    doc = mod.__doc__ or ''
    files = {rel for m in mod.MUTATIONS for rel, _old, _new in m[2]}
    missing = sorted(os.path.basename(f) for f in files if os.path.basename(f) not in doc)
    assert doc and not missing, missing
