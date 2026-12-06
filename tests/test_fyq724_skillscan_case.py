import os
import runpy

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'mutate_skillscan.py')


def test_a_case_mutant_that_is_not_in_the_table_is_reported(monkeypatch, capsys):
    monkeypatch.setattr(os.path, 'normcase', lambda p: p)
    runpy.run_path(TOOL, run_name='mutate_skillscan_case_free')
    assert 'SK88' in capsys.readouterr().err
