"""R53 fyq289: CLI and TUI hardening from the T-9001 triage (F7, F8, F10)."""

from archeus.cli import main
from archeus.cli.tui import client, sync
from archeus.infra import discovery

ESC = chr(27)
BEL = chr(7)


def _core_on(monkeypatch, *, get=None, post=None):
    monkeypatch.setattr(main, '_running', lambda: {'port': 1})
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'tok')
    if get is not None:
        monkeypatch.setattr(client.Core, 'get', get)
    if post is not None:
        monkeypatch.setattr(client.Core, 'post', post)


def test_a_revoke_id_with_a_terminal_escape_is_printed_without_the_escape(monkeypatch, capsys):
    dev = 'dvc_' + ESC + ']0;x' + BEL
    _core_on(monkeypatch, post=lambda self, path, body: {'state': 'revoked'})
    assert main.main(['devices', 'revoke', dev]) == 0
    out = capsys.readouterr()
    assert ESC not in out.out and BEL not in out.out and ESC not in out.err


def test_a_shape_error_after_a_second_read_names_the_path_and_the_exception(monkeypatch, capsys):
    answers = [{'a': 1}, {}]
    _core_on(monkeypatch, get=lambda self, path, *a, **k: (answers.pop(0), 200))

    def verb(argv):
        main._get({'port': 1}, 'GET', '/v1/first')
        return main._get({'port': 1}, 'GET', '/v1/second')['missing']
    monkeypatch.setattr(main, '_main', verb)
    assert main.main(['status']) == 2
    err = capsys.readouterr().err
    assert 'KeyError' in err and '/v1/second' in err


def test_a_subject_id_longer_than_200_characters_compiles_no_rule(monkeypatch):
    compiled = []
    real = sync._compile
    monkeypatch.setattr(sync, '_compile', lambda p, sid: compiled.append(sid) or real(p, sid))
    big = 'a' * 1000000
    stale = sync.stale_by({'data': {'subject': {'kind': 'plan', 'id': big}}})
    assert compiled == [] and stale('/v1/plans/' + big) is False
