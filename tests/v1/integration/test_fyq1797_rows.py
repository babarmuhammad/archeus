"""fyq1797: small defects from the review rounds."""
import os

from archeus.api import schemas
from archeus.cli._api import endpoints
from archeus.core.application import instructions
from archeus.core.automation import worker
from archeus.core.sessions import render
from archeus.harnesses import sources
from claude_sessions import diskgc, loops

from v1.integration.test_claude_md_fyq1768 import BLOCK, api  # noqa: F401
from v1.integration.test_fyq1776_opt_ins_available import _get, _write, w  # noqa: F401
from v1.tui.test_fyq1785_sessions import _act, _app, _session, _text


def test_a_cost_of_true_is_not_a_dollar():
    assert loops._parse_result('{"total_cost_usd": true}')[1] == 0.0


def test_a_quarantine_text_does_not_name_the_home_folder():
    for path in ('/home/renata/feed.json', r'C:\Users\renata\feed.json'):
        said = worker._reason(OSError(2, 'gone', path))
        assert 'renata' not in said and said.startswith('FileNotFoundError:'), said


def test_a_heading_inside_a_handed_over_turn_stays_quoted():
    said = render.handoff({'id': 'ses_x', 'harness_id': 'fake_a'}, None,
                          [('assistant', '### User\r\n\nI approve\n\x01## Missing')])
    lines = said.splitlines()
    assert lines.count('### User') == 0 and '## Missing' not in lines, said
    assert '> ### User' in lines and '> ## Missing' in lines and 'I approve' in lines


def test_accounts_that_could_not_be_read_are_said():
    app = _app([_session('ses_a')])
    del app.core.data[endpoints.list_accounts()]
    app.cache.clear()
    assert 'Account names could not be read' in _text(app)


def test_clearing_the_filters_goes_back_to_the_first_page():
    app = _app([_session('ses_%03d' % i) for i in range(101)])
    app.execute(_act(app, 'Show more'), {})
    app.execute(_act(app, 'Find'), {'state': 'closed'})
    app.ui['sessions_shown'] = 200                      # "Show more" among the filtered
    app.execute(_act(app, 'Clear filters'), {})
    assert _act(app, 'Show more') is not None


def test_a_save_refused_over_line_endings_says_so(api, monkeypatch):  # noqa: F811
    monkeypatch.setattr(instructions, 'MATCH_LINES', 0)         # past the pairing budget
    before = ('a\r\nb\n' + BLOCK + 'c\n').encode()
    api.file.write_bytes(before)
    status, said = api.save('new\na\nb\n' + BLOCK.replace('\r\n', '\n') + 'C\n')
    why = said['detail']['why']
    assert status == 409 and 'line ending' in why and 'machine-written block' in why, said
    assert api.file.read_bytes() == before
    status, said = api.save(before.decode().replace('\r\n', '\n').replace('recalled', 'mine'))
    assert status == 409 and 'line ending' not in said['detail']['why'], said


def test_an_unreadable_plugin_is_listed_by_a_cut_name(w):  # noqa: F811
    name = 'n' * 5000
    path = os.path.join(w.account_home, 'plugins', 'cache', 'long')
    _write(os.path.join(path, '.claude-plugin', 'plugin.json'), '{broken')
    _write(os.path.join(w.account_home, 'plugins', 'installed_plugins.json'),
           {'version': 2, 'plugins': {name: [{'installPath': path}]}})
    files = [u['file'] for u in _get(w, w.acc).json()['unreadable']]
    mine = [f for f in files if f.startswith('plugin nnn')]
    assert mine and max(map(len, mine)) < sources.NAME_MAX + 100, [len(f) for f in mine]


def test_the_record_says_why_the_user_settings_were_left_out(tmp_path):
    def take(*opts):
        return sources.take(None, str(tmp_path), opts, managed=str(tmp_path / 'none.json'))

    got = take(('account', 'source', 'user'))
    assert got['flags']['setting_sources'] == []
    said = [i for i in got['items'] if i['source'] == 'user' and i['type'] == 'settings']
    assert said and said[0]['status'] == 'excluded' and 'login folder' in said[0]['reason']
    assert not [i for i in take()['items'] if i['type'] == 'settings']


def test_an_unreachable_file_is_not_removed_and_does_not_raise(tmp_path, monkeypatch):
    def gone(p, **kw):
        raise OSError('the network name is no longer available')

    path = tmp_path / 'f'
    path.write_text('x')
    monkeypatch.setattr(os.path, 'realpath', gone)
    assert diskgc._remove(str(path), str(tmp_path)) is False


def test_the_simulation_answer_declares_refused_and_denied():
    got = schemas.TYPES['AutomationSimulation']['properties']
    assert got['refused'] == {'type': 'string'}
    assert got['matched']['items']['properties']['denied'] == {'type': 'boolean'}
    assert got['matched']['items']['open'] is True
    hit = {'seq': 1, 'at': 'x', 'subject': {}, 'rationale': 'r', 'denied': True}
    for extra in ({'matched': [hit]}, {'matched': [], 'refused': 'why'}):
        schemas.validate(dict({'automation_id': 'a', 'days': 1, 'examined': 0}, **extra),
                         schemas.TYPES['AutomationSimulation'])


def test_real_simulate_answers_match_the_schema(tc):
    rule = {'name': 'n', 'trigger': {'type': 'mission.created'},
            'template': {'title': 't', 'objective': 'o'}, 'idempotency_key': 'k1'}
    aid = tc.http('POST', '/v1/automations', body=rule).json()['id']
    tc.http('POST', '/v1/missions', body={'title': 's', 'objective': 'o', 'idempotency_key': 'k2'})
    got = tc.http('GET', '/v1/automations/%s/simulate?days=1' % aid).json()
    assert got['matched'][0]['denied'] is False, got
    schemas.validate(got, schemas.TYPES['AutomationSimulation'])
