"""Each V1 verb explains itself, and the help holds nothing only a developer can read."""

import re

import pytest

from archeus.cli import main as cli


@pytest.mark.parametrize('flag', ['--help', '-h'])
@pytest.mark.parametrize('verb', cli.VERBS)
def test_a_verb_prints_its_own_help_and_asks_nobody(verb, flag, monkeypatch, capsys):
    monkeypatch.setattr(cli, '_running', lambda: pytest.fail('help must not look for Core'))
    assert cli.main([verb, flag]) == 0
    out, err = capsys.readouterr()
    assert err == '' and out.startswith('usage: archeus %s' % verb)
    assert {m for m in re.findall(r'^(?:usage:|      ) archeus ([a-z]+)', out, re.M)} == {verb}


def test_a_verb_used_wrongly_shows_only_its_own_usage(capsys):
    assert cli.main(['wait']) == 2
    err = capsys.readouterr().err
    assert err.startswith('usage: archeus wait') and 'archeus handoff' not in err


def test_no_verb_or_an_unknown_one_shows_the_whole_usage(capsys):
    for argv in ([], ['nonsense']):
        assert cli.main(argv) == 2
        assert capsys.readouterr().err.strip() == cli.USAGE


def test_the_help_names_no_card_phase_or_decision_record():
    assert not re.search(r'\b(P\d+(\.\d+\w?)?|T-\d+|ADR-\d+|Q\d+|PV-?\d+)\b', cli.USAGE)


def test_verifying_an_unknown_mission_says_so_once(monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(cli, '_running', lambda: {'port': 1})
    monkeypatch.setattr(cli, '_get', lambda info, method, path, *a, **k: asked.append(path))
    assert cli.main(['verify', 'msn_gone']) == 2
    assert len(asked) == 1
    assert 'msn_gone' in capsys.readouterr().err
