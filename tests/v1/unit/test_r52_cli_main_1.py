"""archeus/cli/main.py, archeus/cli/_api.py and archeus/cli/gui.py: status, pause, top, wait,
the route builders and the gui shell's replies. Core is faked: `_get`, `_core_or_say` and
the discovery reads are monkeypatched, so there is no socket, no file and no process."""

import pytest

from archeus.cli import gui
from archeus.cli import main as cli
from archeus.cli._api import endpoints
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}


class Own:
    def __init__(self, answer):
        self.answer = answer

    def get(self, path):
        return self.answer, 1

    def post(self, path, body):
        return self.answer


@pytest.fixture
def running(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', dict(INFO)))
    monkeypatch.setattr(cli, '_core_or_say', lambda: dict(INFO))
    monkeypatch.setattr(discovery, 'token_protection', lambda: (True, None))
    return monkeypatch


def _health():
    core = {'pid': 7, 'started_at': '2026-11-17T00:00:00Z', 'version': '1.0.0',
            'schema': 'v1', 'ports': 'real'}
    return {'core': core, 'engine': {'state': 'ready'}}


def test_status_with_a_health_answer_whose_started_at_is_garbage_says_up_unknown(running, capsys):
    h = _health()
    h['core']['started_at'] = 'yesterday'
    running.setattr(cli, '_get', lambda *a, **k: h)
    assert cli.status() == 0
    assert 'up ?' in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="defect: archeus/cli/main.py:945 health['engine'] "
                   "raises KeyError on a health answer without engine")
def test_status_with_a_health_answer_missing_engine_is_exit_2_not_a_crash(running):
    h = _health()
    del h['engine']
    running.setattr(cli, '_get', lambda *a, **k: h)
    assert cli.status() == 2


@pytest.mark.xfail(strict=True, reason="defect: archeus/cli/main.py:494 clean(out['state']) "
                   "raises KeyError on a pause answer without state")
def test_pause_on_a_reply_without_a_state_is_exit_2_not_a_crash(running):
    running.setattr(cli, '_get', lambda *a, **k: {'id': 'msn_1'})
    assert cli.main(['pause', 'msn_1']) == 2


@pytest.mark.xfail(strict=True, reason="defect: archeus/cli/main.py:328-330 _get returns None "
                   "silently with no local token, so top (main.py:594-596) exits 2 with nothing said")
def test_top_with_no_local_token_says_why_on_stderr(running, capsys):
    running.setattr(discovery, 'read_local_token', lambda: None)
    assert cli.main(['top', '--once']) == 2
    assert capsys.readouterr().err.strip()


def test_wait_with_an_empty_timeout_is_usage_and_never_asks_core(running):
    running.setattr(cli, '_running', lambda: pytest.fail('asked Core'))
    assert cli.main(['wait', 'msn_1', '--timeout', '']) == 2


def test_an_events_cursor_of_zero_is_kept_in_the_query():
    assert endpoints.events(after=0, limit=500) == '/v1/events?after=0&limit=500'


def test_a_nul_in_a_mission_id_is_percent_encoded_inside_its_segment():
    assert endpoints.get_mission('msn\x00x') == '/v1/missions/msn%00x'


def test_attach_on_an_unreadable_discovery_file_starts_nothing_and_sends_nothing(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('unreadable', {'port': 9001}))
    started = []
    shell, why = gui.attach(start=lambda: started.append(1) or '', wait_s=0)
    assert shell is None and started == []
    assert 'cannot be read' in why and discovery.core_json_path() in why
    assert 'nothing was sent' in why


@pytest.mark.xfail(strict=True, reason="defect: archeus/cli/gui.py:215 body['events'] raises "
                   "KeyError on a dict reply without events")
def test_notices_on_a_reply_without_events_leaves_the_cursor_and_says_nothing():
    assert gui.Shell(INFO, Own({'count': 1})).notices(7) == (7, [])


@pytest.mark.xfail(strict=True, reason="defect: archeus/cli/gui.py:189 len() on a missions "
                   "value that is not a list raises TypeError")
def test_pause_all_on_a_missions_field_that_is_not_a_list_is_said_in_words():
    assert gui.Shell(INFO, Own({'missions': 5})).pause_all() == 'Core did not answer'
