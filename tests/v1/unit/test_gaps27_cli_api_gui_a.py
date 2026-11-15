"""T-1945 probes for `archeus/cli/_api.py` and `archeus/cli/gui.py`: the edges that
test_gaps10/23 cli_api, test_cli_api_dot_ids, test_gaps9/27 gui credential,
test_fix_cli_gui and test_gui_shell do not reach. Route ids, the event notice
words, the cursor, the page address, the Core start command, and the attach
waits. The Core object is a stub and the spawner, discovery and log path are
monkeypatched: no socket is opened and no process is started.

Not covered here: the HTTP opener, the response body reader, the local token
file and the discovery record checks. They live in archeus/cli/tui/client.py
and archeus/infra/discovery.py, which are not this card's targets."""

import os

import pytest

from archeus.cli import gui, main
from archeus.cli._api import endpoints
from archeus.cli.tui import client
from archeus.infra import discovery, paths
from claude_sessions import proc

PORT = 8123
INFO = {'port': PORT}


class Own:
    def __init__(self, post=None, get=None):
        self._post, self._get = post, get
        self.calls = []

    def post(self, path, body):
        self.calls.append(('POST', path))
        return self._post(path, body)

    def get(self, path):
        self.calls.append(('GET', path))
        return self._get(path)


@pytest.mark.parametrize('bad', ['../../x', 'a\nb', 'a#frag', 'a\\b', '%2e%2e', 'a?b=c'])
def test_a_hostile_id_stays_inside_its_one_segment(bad):
    p = endpoints.get_mission(bad)
    rest = p[len('/v1/missions/'):]
    assert p.startswith('/v1/missions/')
    assert rest and not any(c in rest for c in '/#?\\\n')


@pytest.mark.xfail(strict=True, reason="archeus/cli/_api.py:21-24 an empty id is quoted to an "
                   "empty segment: get_mission('') becomes the list route and pause_mission('') "
                   "gives '//' in the path")
def test_an_empty_id_never_becomes_an_empty_path_segment():
    for p in (endpoints.get_mission(''), endpoints.pause_mission(''), endpoints.stop_mission('')):
        assert '//' not in p and not p.endswith('/')


def test_an_explicit_empty_text_filter_stays_as_an_empty_value():
    assert endpoints.search_titles(q='') == '/v1/search?q='


def test_an_approval_is_named_by_kind_and_its_content_is_never_said():
    said = gui.notice({'type': 'approval.requested',
                       'payload': {'kind': 'action', 'text': 'rm -rf secret-token'}})
    assert said == 'A tool call waits for your decision'


@pytest.mark.parametrize('payload', [None, {}, {'kind': 'mystery'}])
def test_an_approval_with_no_known_kind_says_request(payload):
    assert gui.notice({'type': 'approval.requested', 'payload': payload}) == \
        'A request waits for your decision'


@pytest.mark.parametrize('payload,expected', [
    ({'breaker': 'open'}, gui.CANNOT_START % 'codex'),
    ({'breaker': 'closed'}, None),
    ({'breaker': 'half-open'}, None),
    (None, None),
])
def test_only_an_open_start_breaker_is_said(payload, expected):
    ev = {'type': 'harness.state_changed', 'subject': {'id': 'codex'}, 'payload': payload}
    assert gui.notice(ev) == expected


def test_an_estop_is_said_and_other_events_are_not():
    assert gui.notice({'type': 'core.estopped'}) == gui.ESTOPPED
    assert gui.notice({'type': 'mission.started', 'payload': {}}) is None


def test_the_first_read_takes_only_the_head_and_says_nothing():
    own = Own(get=lambda path: ({'events': []}, 42))
    assert gui.Shell(INFO, own).notices(None) == (42, [])
    assert own.calls == [('GET', '/v1/events?limit=1')]


def test_a_cursor_reads_what_came_after_it_and_says_only_the_notable_events():
    evs = [{'seq': 5, 'type': 'core.estopped'},
           {'seq': 6, 'type': 'mission.started'},
           {'seq': 7, 'type': 'approval.requested', 'payload': {'kind': 'plan'}}]
    own = Own(get=lambda path: ({'events': evs}, None))
    assert gui.Shell(INFO, own).notices(4) == (7, [gui.ESTOPPED, 'A plan waits for your decision'])
    assert own.calls == [('GET', '/v1/events?after=4&limit=500')]


def test_a_cursor_with_no_new_events_keeps_the_cursor():
    own = Own(get=lambda path: ({'events': []}, 9))
    assert gui.Shell(INFO, own).notices(4) == (4, [])


@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:204 notices(None) on a 410 calls "
                   "itself with None again, and the head read is the call that gets the 410: "
                   "it recurses without bound (RecursionError if unbounded)")
def test_a_refused_head_read_returns_instead_of_recursing():
    own = Own()

    def gone(path):
        if len(own.calls) > 50:
            raise RuntimeError('notices(None) keeps retrying on 410')
        raise client.CoreError(410, 'cursor_expired')

    own._get = gone
    head, said = gui.Shell(INFO, own).notices(None)
    assert said == []


def test_a_pause_all_counts_its_missions_in_words():
    own = Own(post=lambda path, body: {'missions': ['m1', 'm2']})
    assert gui.Shell(INFO, own).pause_all() == 'Paused 2 running missions'


@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:181 a 200 answer without 'missions' "
                   "raises KeyError out of the tray instead of an answer in words")
def test_a_pause_all_answer_without_missions_is_said_in_words():
    own = Own(post=lambda path, body: {})
    assert isinstance(gui.Shell(INFO, own).pause_all(), str)


def test_attention_reads_the_count():
    own = Own(get=lambda path: ({'count': 3}, None))
    assert gui.Shell(INFO, own).attention() == 3


@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:190 a 200 answer without 'count' "
                   "raises KeyError where the docstring says None when Core cannot be read")
def test_an_attention_answer_without_a_count_is_unreadable():
    own = Own(get=lambda path: ({}, None))
    assert gui.Shell(INFO, own).attention() is None


def test_the_page_address_carries_its_launch_code_in_the_fragment_only(monkeypatch):
    seen = []

    def launch_code(info, slot=None):
        seen.append(slot)
        return 'CODE'

    monkeypatch.setattr(main, '_launch_code', launch_code)
    url = gui.Shell(INFO, Own()).page_url()
    assert url == 'http://127.0.0.1:%d/#launch=CODE&memory=1' % PORT
    assert '?' not in url
    assert seen == [gui.PAGE_SLOT]


def test_a_page_address_with_no_launch_code_is_none(monkeypatch):
    monkeypatch.setattr(main, '_launch_code', lambda info, slot=None: None)
    assert gui.Shell(INFO, Own()).page_url() is None


def test_the_core_start_passes_a_spaced_interpreter_and_home_as_data(monkeypatch, tmp_path):
    py = str(tmp_path / 'Program Files' / 'Python' / 'python.exe')
    home = str(tmp_path / 'my home')
    got = {}

    def spawn_detached(argv, **kw):
        got['argv'], got['kw'] = argv, kw
        return object(), ''

    monkeypatch.setattr(proc, 'spawn_detached', spawn_detached)
    monkeypatch.setattr(proc, 'python_exe', lambda: py)
    monkeypatch.setattr(paths, 'archeus_home', lambda *a, **k: home)
    assert gui.start_core() == ''
    assert isinstance(got['argv'], list) and got['argv'][0] == py
    assert got['kw']['log'] == os.path.join(home, 'logs', 'gui-core.log')
    assert got['kw']['hidden_console'] is True


def test_a_core_start_with_no_process_and_no_reason_says_it_could_not_be_run(monkeypatch, tmp_path):
    monkeypatch.setattr(proc, 'spawn_detached', lambda argv, **kw: (None, ''))
    monkeypatch.setattr(proc, 'python_exe', lambda: 'PY')
    monkeypatch.setattr(paths, 'archeus_home', lambda *a, **k: str(tmp_path))
    assert gui.start_core() == 'it could not be run'


def test_an_unreadable_core_lock_is_never_started_over(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(discovery, 'discover', lambda: ('unreadable', None))
    monkeypatch.setattr(discovery, 'core_json_path', lambda: str(tmp_path / 'core.json'))
    shell, why = gui.attach(start=lambda: started.append(1) or '', wait_s=0)
    assert shell is None and started == []
    assert str(tmp_path / 'core.json') in why


def test_a_core_started_but_not_up_at_the_deadline_points_at_its_log(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('not_running', None))
    monkeypatch.setattr(gui, 'start_log', lambda: 'LOG')
    shell, why = gui.attach(start=lambda: '', wait_s=0)
    assert shell is None and why == 'Archeus Core did not start (see LOG)'
