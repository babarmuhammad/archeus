"""Q123 (owner answer 123): `archeus automation show --json` refuses a non-finite number in
the Core answer with one stderr line and exit 1, instead of printing a NaN token that is
not JSON. Same fake-_get seam as test_gaps12_cli_main_a.py; no real Core."""

from types import SimpleNamespace

import pytest

from archeus.cli import main as cli_main
from archeus.infra import discovery

INFO = {'port': 1234}


@pytest.fixture
def core(monkeypatch):
    core = SimpleNamespace(answers=[], discovered=('running', INFO))
    monkeypatch.setattr(cli_main, '_get', lambda *_a, **_k: core.answers.pop(0))
    monkeypatch.setattr(discovery, 'discover', lambda: core.discovered)
    return core


def test_show_with_a_nan_in_the_answer_exits_one_with_one_stderr_line(core, capsys):
    core.answers = [{'id': 'rule1', 'score': float('nan')}]
    assert cli_main.automation('show', 'rule1') == 1
    captured = capsys.readouterr()
    assert captured.out == ''
    assert captured.err.count('\n') == 1 and 'cannot print as JSON' in captured.err
