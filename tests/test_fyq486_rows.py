import re
from urllib.error import URLError

import pytest

from archeus.cli import main as cli
from archeus.cli.tui import client, screens, sync
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}


def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def test_status_reads_core_started_at_with_milliseconds_as_a_numeric_uptime(
        tmp_path, monkeypatch, capsys):
    _isolate(tmp_path, monkeypatch)
    health = {'core': {'pid': 7, 'started_at': '2000-01-01T00:00:00.123Z', 'version': '1',
                       'schema': 's', 'ports': 'real'}, 'engine': {'state': 'ok'}}
    monkeypatch.setattr(cli, '_get', lambda info, method, path, body=None, **kw: health)
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(discovery, 'token_protection', lambda: (True, None))
    assert cli.main(['status']) == 0
    line = capsys.readouterr().out.splitlines()[0]
    assert re.fullmatch(r'Core: running \(pid 7, port 9001, up \d+s, version 1\)', line), line


def test_pair_whose_applied_answer_is_unreadable_says_it_may_have_been_applied(
        tmp_path, monkeypatch, capsys):
    _isolate(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, '_running', lambda: INFO)
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'tok')

    class Core:
        def __init__(self, port, token):
            pass

        def post(self, path, body):
            return {'scopes': [], 'url': None}     # no 'code', no 'expires_in'

    monkeypatch.setattr(client, 'Core', Core)
    assert cli.main(['pair']) == 2
    err = capsys.readouterr().err
    assert 'Core accepted the change (/v1/' in err and 'may have been applied' in err, err


class _Refuse:
    def __init__(self, reason):
        self.reason = reason

    def open(self, req, timeout=None):
        raise URLError(self.reason)


@pytest.mark.parametrize('reason, sent', [
    (ConnectionResetError(), True),
    (ConnectionRefusedError(), False),
], ids=['connection-cut-after-send', 'connection-refused'])
def test_a_post_whose_connection_failed_says_whether_it_may_have_reached_core(
        reason, sent, monkeypatch):
    monkeypatch.setattr(client, '_DEADLINE_OPENER', _Refuse(reason))
    with pytest.raises(client.CoreError) as caught:
        client.Core(9001, 'tok').post('/v1/estop', {})
    text = sync.explain(caught.value.refusal())
    assert ('cut off' in text) is sent, text
    assert ('Nothing was sent' in text) is (not sent), text


class _Style:
    def paint(self, text, *a, **k):
        return text

    def t(self, text, *a, **k):
        return text


class _App:
    def __init__(self, reads):
        self.reads, self.ui, self.st = reads, {}, _Style()

    def read(self, path):
        return self.reads[path]

    def now_ms(self):
        return 0


class _Doc:
    def __init__(self, app):
        self.app, self.acts, self.rows = app, [], []

    def load(self, path, what):
        return self.app.read(path)['data']

    def add(self, *a, **k):
        self.rows.append(a)

    def empty(self, text):
        self.rows.append(text)

    def hint(self, text):
        self.rows.append(text)

    def act(self, key, label, scope, run, **kw):
        self.acts.append((key, run))


def test_a_timeline_page_that_fails_to_load_is_dropped_and_load_more_asks_again():
    first = screens.endpoints.mission_timeline('mis_1', limit=50, before=None)
    older = screens.endpoints.mission_timeline('mis_1', limit=50, before='c1')
    app = _App({first: {'data': {'events': [], 'next_before': 'c1'}, 'error': None},
                older: {'data': None, 'error': None}})
    app.ui['timeline:mis_1'] = [None, 'c1']
    doc = _Doc(app)
    screens.timeline(app, doc, {'id': 'mis_1'}, None)
    assert app.ui['timeline:mis_1'] == [None]
    assert [key for key, _ in doc.acts] == ['L']
