"""tools/check.py: which tests a change selects, and what counts as a verdict."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import check  # noqa: E402

MODULE = 'archeus/core/world/worker.py'


@pytest.mark.parametrize('text', [
    'from archeus.core.world import worker',
    'from archeus.core.world import inspection, worker as w',
    'from archeus.core.world import (\n    inspection,\n    worker)',
    'import archeus.core.world.worker',
    "SRC = 'archeus/core/world/worker.py'",
    "SRC = ROOT / 'archeus' / 'core' / 'world' / 'worker.py'",
])
def test_a_test_that_names_a_changed_module_is_selected(text):
    assert check.tests_for([MODULE], {'tests/test_x.py': text}) == ['tests/test_x.py']


def test_the_same_file_name_in_another_package_is_not_selected():
    text = 'from archeus.core.verification import worker'
    assert check.tests_for([MODULE], {'tests/test_x.py': text}) == []


@pytest.mark.parametrize('text', ["(SURFACES / 'Control.tsx').read_text()",
                                  "'clients/app/src/surfaces/Control.tsx'"])
def test_a_test_that_names_a_changed_file_of_another_kind_is_selected(text):
    files = ['clients/app/src/surfaces/Control.tsx']
    assert check.tests_for(files, {'tests/test_x.py': text}) == ['tests/test_x.py']
    assert check.tests_for(files, {'tests/test_x.py': "'RemoteControl.tsx'"}) == []


def test_a_changed_test_is_selected_and_a_deleted_one_is_not():
    files = ['tests/test_a.py', 'tests/test_gone.py']
    assert check.tests_for(files, {'tests/test_a.py': ''}) == ['tests/test_a.py']


def test_a_known_failure_passes_and_any_other_one_does_not(monkeypatch):
    monkeypatch.setattr(check, 'KNOWN', (r'test_gaps27_cs_brief_a\.py::',))
    known = 'FAILED tests/v1/unit/test_gaps27_cs_brief_a.py::test_run_scan_persists_its_one_model_answer - x'
    assert check.verdict(1, known) == ([], True)
    assert check.verdict(1, known + '\nFAILED tests/test_a.py::test_b - boom') == (
        ['tests/test_a.py::test_b - boom'], True)
    # a parameter with a space in it, and the reason, are kept
    assert check.verdict(1, 'FAILED tests/test_a.py::test_b[POST /v1/x] - assert 503 < 500') == (
        ['tests/test_a.py::test_b[POST /v1/x] - assert 503 < 500'], True)


@pytest.mark.parametrize('code', [None, 2, 3, 4, 5, 1])
def test_a_run_that_named_no_failing_test_is_no_verdict(code):
    assert check.verdict(code, 'INTERNALERROR') == ([], False)


def test_every_fixed_gate_exists():
    assert [g for g in check.GATES + check.SLOW if not (check.ROOT / g).exists()] == []


def test_inherited_pytest_options_do_not_reach_the_gate(monkeypatch):
    seen = []
    monkeypatch.setenv('PYTEST_ADDOPTS', '-x')
    monkeypatch.setattr(check, 'changed', lambda base: [])
    monkeypatch.setattr(check, 'run', lambda cmd, env=None, **kw: seen.append(env) or (0, 'ok'))
    assert check.main(['--base', 'x']) == 0
    assert seen[0]['PYTEST_ADDOPTS'] == ''


def test_a_base_git_does_not_know_is_no_verdict(capsys):
    assert check.main(['--base', 'no-such-commit']) == 2
    assert 'NO VERDICT git: ' in capsys.readouterr().out


def test_a_client_change_without_npm_is_no_verdict(monkeypatch):
    monkeypatch.setattr(check, 'changed', lambda base: ['clients/app/src/x.ts'])
    monkeypatch.setattr(check, 'run', lambda cmd, **kw: (0, 'ok'))
    monkeypatch.setattr(check.shutil, 'which', lambda name: None)
    assert check.main(['--base', 'x']) == 2


def test_the_parts_together_run_each_group_and_each_fixed_check_once(monkeypatch, tmp_path):
    (tmp_path / 'tests').mkdir()
    for n in range(check.CHUNK * 4):
        (tmp_path / 'tests' / ('test_%03d.py' % n)).write_text('', encoding='utf-8')
    monkeypatch.setattr(check, 'ROOT', tmp_path)
    monkeypatch.setattr(check, 'changed', lambda base: ['tests/' + p.name for p in
                                                        (tmp_path / 'tests').iterdir()])
    ran = []
    monkeypatch.setattr(check, 'run', lambda cmd, **k: ran.append(tuple(cmd)) or (0, 'ok'))
    assert check.main(['--base', 'x']) == 0
    whole, ran[:] = sorted(ran), []
    for k in ('1/3', '2/3', '3/3'):
        assert check.main(['--base', 'x', '--part', k]) == 0
    assert sorted(ran) == whole and len(whole) == 5 + 3


@pytest.mark.parametrize('text', ['0/3', '4/3', '3', 'a/b'])
def test_a_part_that_does_not_exist_is_refused(text):
    with pytest.raises(SystemExit):
        check.main(['--base', 'x', '--part', text])


def test_a_failure_the_console_cannot_print_still_ends_with_the_verdict(monkeypatch):
    out = io.TextIOWrapper(io.BytesIO(), encoding='cp1252')
    monkeypatch.setattr(sys, 'stdout', out)
    monkeypatch.setattr(check, 'changed', lambda base: ['clients/app/src/x.ts'])
    monkeypatch.setattr(check.shutil, 'which', lambda name: name)
    monkeypatch.setattr(check, 'run', lambda cmd, **kw: (1, '\u26a0 bad') if cmd == 'npm test' else (0, 'ok'))
    assert check.main(['--base', 'x']) == 1
    out.flush()
    assert b'check.py: failed' in out.buffer.getvalue()


def test_a_failure_is_printed_with_its_reason(monkeypatch, capsys):
    monkeypatch.setattr(check, 'changed', lambda base: [])
    monkeypatch.setattr(check, 'run', lambda cmd, **kw: (1, 'E   TimeoutError: no answer\nFAILED tests/x.py::a')
                        if 'pytest' in cmd else (0, 'ok'))
    assert check.main(['--base', 'x']) == 1
    assert 'E   TimeoutError: no answer' in capsys.readouterr().out
