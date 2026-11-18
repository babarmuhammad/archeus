"""T-2219 (Qwen defect hunt on archeus/cli): probes for F1 to F5. Each strict xfail
goes red under --runxfail for the reason in its marker. Core and discovery are
monkeypatched, so there is no socket, no file and no process."""

import webbrowser

import pytest

from archeus.api import auth
from archeus.cli import gui
from archeus.cli import main as cli
from archeus.cli._api import endpoints
from archeus.cli.tui import app as tapp
from archeus.cli.tui import present as P
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}
BAD_HOST = 'bad' + '_host.ts.net'


def _shell_answering(body):
    shell = object.__new__(gui.Shell)

    class Own:
        def get(self, path):
            return body, 1

    shell._own = Own()
    return shell


def test_F1_a_missing_local_token_is_said_as_no_token_not_as_a_refusal(monkeypatch, capsys):
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(discovery, 'read_local_token', lambda: None)
    assert cli.main(['pause', 'msn_7']) == 2
    err = capsys.readouterr().err
    assert 'no local token' in err and 'Core refused' not in err


@pytest.mark.xfail(strict=True, reason='an unreadable discovery file is said to be "not running"')
def test_F1_b_an_unreadable_discovery_file_is_not_called_not_running(monkeypatch, capsys):
    monkeypatch.setattr(discovery, 'discover', lambda: ('unreadable', None))
    cli.main(['pause', 'msn_7'])
    assert 'not running' not in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason='core --open returns 0 and opens the browser before --remote-host is validated')
def test_F2_a_malformed_remote_host_is_refused_before_the_browser_opens(monkeypatch):
    with pytest.raises(ValueError):
        auth.remote_host(BAD_HOST)
    opened = []
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(cli, 'launch_url', lambda info, slot=None: 'http://127.0.0.1:9001/#launch=x')
    monkeypatch.setattr(webbrowser, 'open', lambda url: opened.append(url) or True)
    assert cli.main(['core', '--open', '--remote-host', BAD_HOST]) == 2
    assert opened == []


@pytest.mark.xfail(strict=True, reason='_path builds /v1/missions/ for an empty id instead of refusing it')
def test_F3_a_path_refuses_an_empty_id():
    with pytest.raises(ValueError):
        endpoints.get_mission('')


@pytest.mark.xfail(strict=True, reason='_path raises TypeError for a non-text id instead of a refusal')
def test_F3_b_path_refuses_a_non_text_id_with_a_value_error():
    with pytest.raises(ValueError):
        endpoints.get_mission(123)


@pytest.mark.xfail(strict=True, reason='devices revoke with an empty id sends /v1/devices//revoke')
def test_F3_c_devices_revoke_with_an_empty_id_sends_nothing(monkeypatch):
    sent = []
    monkeypatch.setattr(cli, '_running', lambda: INFO)
    monkeypatch.setattr(cli, '_get', lambda info, method, path, body=None, **kw: sent.append(path))
    assert cli.main(['devices', 'revoke', '']) == 2
    assert sent == []


@pytest.mark.xfail(strict=True, reason='archeus tui --open with no /ID opens an object with an empty id')
def test_F3_d_tui_open_without_an_id_is_refused(monkeypatch):
    opened = []

    class Fake:
        def __init__(self, core, style):
            pass

        def open(self, kind, id_):
            opened.append((kind, id_))

    monkeypatch.setattr(tapp, 'App', Fake)
    monkeypatch.setattr(tapp, 'run', lambda *a, **k: None)
    monkeypatch.setattr(tapp.C.Core, 'local', lambda: (object(), None))
    tapp.main(['--open', 'mission', '--once'])
    assert opened == []


@pytest.mark.xfail(strict=True, reason='notices reads events[-1]["seq"] outside its guard, so a newest row without seq raises')
def test_F4_a_newest_event_without_a_seq_does_not_raise():
    shell = _shell_answering({'events': [{'type': 'core.estopped', 'seq': 4}, {'type': 'core.estopped'}]})
    shell.notices(3)


@pytest.mark.xfail(strict=True, reason='notice reads a non-object event with .get and raises AttributeError')
def test_F4_b_a_non_object_event_does_not_raise():
    shell = _shell_answering({'events': ['junk', {'type': 'core.estopped', 'seq': 4}]})
    shell.notices(3)


@pytest.mark.xfail(strict=True, reason='presence_label raises KeyError on a presence state it does not list')
def test_F5_an_unknown_presence_state_is_shown_as_itself():
    assert P.presence_label({'state': 'idle', 'connections': 0}) == 'idle'
