"""pv20-fyq1766: the TUI shows the two Control sections the SPA gained, Usage and Logs."""
from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style


class _Core:
    def __init__(self, answers):
        self.answers = {endpoints.sync(): {'client': {'scopes': ['observe']}, 'head_seq': 120,
                                           'floor_seq': 1},
                        endpoints.attention_items(): {'count': 0, 'items': []},
                        endpoints.list_missions(): {'missions': []},
                        endpoints.list_accounts(): {'accounts': [{'id': 'acc_1', 'label': 'Mine'}]},
                        endpoints.list_projects(): {'projects': [{'id': 'prj_1', 'name': 'Atlas'}]},
                        **answers}

    def get(self, path):
        return self.answers.get(path), 5


def _screen(section, answers):
    app = A.App(_Core(answers), Style(False, 'dark', False), size=lambda: (200, 300), stream=False)
    app.signal('stream_open')
    app.go({'view': 'control', 'section': section})
    return '\n'.join(app.frame())


def _row(by, key, **over):
    return {by: key, 'calls': 1, 'tokens_in': None, 'tokens_out': 7, 'cache_read': None,
            'cache_write': None, 'cost_usd': None, 'complete': True, **over}


def test_usage_names_the_account_project_and_day_and_an_unreported_figure_is_unknown():
    text = _screen('usage', {
        endpoints.usage_by(by='account'): {'by': 'account', 'rows': [_row('account', 'acc_1')]},
        endpoints.usage_by(by='project'): {'by': 'project', 'rows': [_row('project', 'prj_1'),
                                                                     _row('project', None)]},
        endpoints.usage_by(by='day'): {'by': 'day', 'rows': [
            _row('day', '2026-01-01'), _row('day', '2026-01-02', complete=False)]}})
    assert 'Mine' in text and 'Atlas' in text and 'not attributed' in text
    assert text.index('2026-01-02') < text.index('2026-01-01')
    assert 'tokens in unknown' in text and 'tokens out at least 7' in text


def test_logs_show_the_newest_entries_without_their_payload():
    ev = {'seq': 120, 'type': 'mission.state_changed', 'at': '2026-01-02T00:00:00.000000Z',
          'actor': {'kind': 'core', 'id': 'x'}, 'subject': {'kind': 'mission', 'id': 'msn_1'},
          'payload': {'to': 'EXECUTING', 'reason': 'SECRETWORD'}}
    older = dict(ev, seq=119, type='account.registered', payload={},
                 subject={'kind': 'account', 'id': 'acc_1'})
    tick = dict(ev, seq=121, type='execution.progress', payload={},
                subject={'kind': 'execution', 'id': 'exe_1'})
    text = _screen('logs', {endpoints.events(after=0, limit=1000): {'events': [older, ev, tick]}})
    assert 'SECRETWORD' not in text and 'execution.progress' not in text
    assert text.index('Mission: Executing') < text.index('account.registered')


def test_logs_are_not_called_empty_because_of_progress_ticks():
    def ev(seq, type_):
        return {'seq': seq, 'type': type_, 'at': '2026-01-02T00:00:00.000000Z', 'payload': {},
                'actor': {'kind': 'core', 'id': 'x'}, 'subject': {'kind': 'mission', 'id': 'msn_1'}}

    def logs(head, events):
        sync = {'client': {'scopes': ['observe']}, 'head_seq': head, 'floor_seq': 1}
        return _screen('logs', {endpoints.sync(): sync, endpoints.events(
            after=max(0, head - 950), limit=1000): {'events': events}})

    ticks = [ev(n, 'execution.progress') for n in range(21, 121)]
    assert 'account.registered' in logs(120, [ev(20, 'account.registered'), *ticks])
    text = logs(5000, ticks)
    assert 'Nothing has been recorded yet.' not in text and 'the app shows older' in text
    assert logs(120, [ev(n, 'account.registered') for n in range(1, 121)]).count(
        'account.registered') == 50
