"""Guard for the mutation verdict (triage r54 T-9069 F5): only pytest exit 1 is a kill.
Collection, internal, usage and no-tests exits (2 to 5) mean the guard did not run the
tests, so they fail the run as ERROR instead of counting as killed. Nothing is started:
the guard is a fake."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), 'tools'))
import mutate_p11  # noqa: E402


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    return tmp_path


def _verdict_lines(out):
    return [ln for ln in out.splitlines() if ln.startswith('M1 ')]


@pytest.mark.parametrize('code', [2, 3, 4, 5])
def test_a_pytest_error_exit_is_not_a_kill(tree, capsys, code):
    (tree / 'mod.py').write_text('a = 1\n', encoding='utf-8')
    chosen = [('M1', 'a becomes 2', [('mod.py', 'a = 1', 'a = 2')], ['t'])]
    rc = mutate_p11.run_mutants(chosen, lambda tests: (code, ''))
    out = capsys.readouterr().out
    assert rc == 1
    assert len(_verdict_lines(out)) == 1
    assert 'killed' not in _verdict_lines(out)[0]
    assert 'ERROR' in _verdict_lines(out)[0]
    assert (tree / 'mod.py').read_text(encoding='utf-8') == 'a = 1\n'


def test_a_test_failure_exit_is_still_a_kill(tree, capsys):
    (tree / 'mod.py').write_text('a = 1\n', encoding='utf-8')
    chosen = [('M1', 'a becomes 2', [('mod.py', 'a = 1', 'a = 2')], ['t'])]
    rc = mutate_p11.run_mutants(chosen, lambda tests: (1, 'FAILED t'))
    assert rc == 0
    assert 'killed' in _verdict_lines(capsys.readouterr().out)[0]


def test_a_clean_pass_is_still_a_survivor(tree, capsys):
    (tree / 'mod.py').write_text('a = 1\n', encoding='utf-8')
    chosen = [('M1', 'a becomes 2', [('mod.py', 'a = 1', 'a = 2')], ['t'])]
    rc = mutate_p11.run_mutants(chosen, lambda tests: (0, ''))
    assert rc == 1
    assert 'SURVIVED' in _verdict_lines(capsys.readouterr().out)[0]
