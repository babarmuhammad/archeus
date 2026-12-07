"""P24 fixes from the versions and skills review: the Claude card version, the
self-update restore of an orphaned console script, and the git URL dash gate."""
from types import SimpleNamespace

import pytest

from claude_sessions import gui_api, harnesses, proc, versions


@pytest.fixture
def homes(monkeypatch, tmp_path):
    for name in ('ARCHEUS_HOME', 'CLAUDE_CONFIG_DIR'):
        d = tmp_path / name
        d.mkdir()
        monkeypatch.setenv(name, str(d))
    return tmp_path


def test_the_claude_card_takes_its_version_from_status(monkeypatch, homes):
    monkeypatch.setattr(harnesses, 'exe', lambda hid: str(homes / 'claude.exe'))
    monkeypatch.setattr(versions, 'status',
                        lambda refresh=False: {'installed': '2.1.240', 'latest': '2.1.241'})
    card = gui_api.api_harness_setup({'hid': harnesses.DEFAULT}, {})
    assert card['version'] == '2.1.240'
    assert card['latest'] == '2.1.241'
    assert card['auth'] == 'ok'


def test_restore_puts_back_a_script_left_aside_when_none_is_in_place(monkeypatch, tmp_path):
    path = tmp_path / 'archeus.exe'
    aside = tmp_path / 'archeus.exe.old-1700000000'
    aside.write_text('old')
    monkeypatch.setattr(proc, 'pid_alive', lambda p: False)
    monkeypatch.setattr(proc, 'run', lambda argv, timeout=None: SimpleNamespace(
        returncode=0, stdout='', stderr=''))
    proc.wait_and_run(0, ['pip', 'install', '-U', 'archeus'], free=[str(path)],
                      out=lambda m: None)
    assert path.read_text() == 'old'
    assert not aside.exists()


def test_a_script_in_place_is_not_overwritten_by_an_orphan(monkeypatch, tmp_path):
    path = tmp_path / 'archeus.exe'
    path.write_text('new')
    aside = tmp_path / 'archeus.exe.old-1700000000'
    aside.write_text('old')
    monkeypatch.setattr(proc, 'pid_alive', lambda p: False)
    monkeypatch.setattr(proc, 'run', lambda argv, timeout=None: SimpleNamespace(
        returncode=0, stdout='', stderr=''))
    proc.wait_and_run(0, ['pip'], free=[str(path)], out=lambda m: None)
    assert path.read_text() == 'new'
    assert aside.exists()


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: pid_alive None stops the wait and runs the install; pinned by '
    'test_wait_and_run_stops_waiting_when_the_pid_cannot_be_read. Recommend: '
    'treat None as alive and give up without installing after a bounded wait'))
def test_an_unknown_pid_state_does_not_install_over_archeus(monkeypatch):
    monkeypatch.setattr(proc, 'pid_alive', lambda p: None)
    ran = []
    monkeypatch.setattr(proc, 'run', lambda argv, timeout=None: ran.append(argv) or
                        SimpleNamespace(returncode=0, stdout='', stderr=''))
    rc = proc.wait_and_run(1234, ['pip', 'install', '-U', 'archeus'],
                           timeout=0.05, poll=0.01, out=lambda m: None)
    assert ran == [] and rc != 0


@pytest.mark.parametrize('url', [
    'ssh://-oProxyCommand=calc@h/x',
    'ssh://-oProxyCommand=calc@h:22/x',
    'ssh://user@-oProxyCommand=calc/x',
    'https://h/-upload-pack=x',
    'ssh://h/-oProxyCommand=calc',
    'git@h:-oProxyCommand=calc',
])
def test_a_dash_at_the_start_of_the_user_host_or_path_is_refused(url):
    assert not proc.remote_url_ok(url)


@pytest.mark.parametrize('url', [
    'ssh://git@h/r',
    'https://h/r/x.git',
    'git@h:r/x.git',
])
def test_ordinary_remotes_still_pass_the_dash_gate(url):
    assert proc.remote_url_ok(url)
