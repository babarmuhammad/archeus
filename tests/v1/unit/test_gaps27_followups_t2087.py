"""T-2087 probes for `archeus/cli/main.py`: every value a Core reply prints on the terminal goes
through the sanitiser, so a reply that carries an escape sequence or a line break can neither
drive the terminal nor split a line. One case per printed field: each reply carries
'x' + ESC[2J + 'y' + newline + 'z', which must show as 'xy z' on one line with no escape.

Seams: main._running, main._core_or_say, main._get and discovery.discover are replaced by a
recording fake (as in test_gaps27_cli_main_b); the refusal cases use a client.Core that refuses.
No socket, process, discovery file, token or home directory is touched.
"""

import pytest

from archeus.cli import main as cli
from archeus.cli.tui import client
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}
ESC = '\x1b'
POISON = 'x' + ESC + '[2J' + 'y\nz'


def core(monkeypatch, reply):
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(discovery, 'token_protection', lambda: (True, None))
    monkeypatch.setattr(cli, '_running', lambda: INFO)
    monkeypatch.setattr(cli, '_core_or_say', lambda: INFO)
    monkeypatch.setattr(cli, '_get', lambda info, method, path, body=None, **kw: reply)


def shown(capsys):
    got = capsys.readouterr()
    return got.out + got.err


def assert_inert(text):
    assert ESC not in text and '\nz' not in text and 'xy z' in text, text


def device(**over):
    return dict({'id': 'dev_1', 'state': 'PAIRED', 'origin': 'phone', 'platform': 'ios',
                 'presence': {'state': 'online'}, 'name': 'phone', 'host_label': None}, **over)


def approval(**over):
    return dict({'id': 'apr_1', 'kind': 'EXEC', 'mission_id': 'msn_1', 'state': 'PENDING',
                 'action_hash': 'h1', 'presented': {'what': [{'class': 'c', 'target': 't'}]}},
                **over)


def verification(**over):
    return dict({'id': 'ver_1', 'state': 'PASSED', 'verifier': 'tests', 'criterion': 1,
                 'subject': {'kind': 'mission'}, 'revision': 'abc',
                 'checks': [{'result': 'pass', 'name': 'unit', 'detail': None}]}, **over)


def review(**over):
    return dict({'id': 'rev_1', 'state': 'DONE', 'reviewer': 'model', 'independent': True,
                 'summary': 'ok', 'verdict': None}, **over)


def case(name, argv, reply):
    return pytest.param(argv, reply, id=name)


CASES = [
    case('devices.id', ['devices'], {'devices': [device(id=POISON)]}),
    case('devices.state', ['devices'], {'devices': [device(state=POISON)]}),
    case('devices.origin', ['devices'], {'devices': [device(origin=POISON)]}),
    case('devices.platform', ['devices'], {'devices': [device(platform=POISON)]}),
    case('devices.presence.state', ['devices'], {'devices': [device(presence={'state': POISON})]}),
    case('devices.name', ['devices'], {'devices': [device(name=POISON)]}),
    case('devices.host_label', ['devices'], {'devices': [device(host_label=POISON)]}),
    case('devices.revoke.state', ['devices', 'revoke', 'dev_1'], {'state': POISON}),
    case('pair.code', ['pair'], {'expires_in': 120, 'code': POISON, 'scopes': ['observe'],
                                 'url': None}),
    case('pair.scopes', ['pair'], {'expires_in': 120, 'code': 'c', 'scopes': [POISON],
                                   'url': None}),
    case('pair.url', ['pair'], {'expires_in': 120, 'code': 'c', 'scopes': ['observe'],
                                'url': POISON}),
    case('terms.id', ['terms'], {'provider_terms': [{'id': POISON, 'headless': 'unknown',
                                                     'rotation': 'unknown'}]}),
    case('terms.headless', ['terms'], {'provider_terms': [{'id': 'pi', 'headless': POISON,
                                                           'rotation': 'unknown'}]}),
    case('terms.rotation', ['terms'], {'provider_terms': [{'id': 'pi', 'headless': 'unknown',
                                                           'rotation': POISON}]}),
    case('terms.set.id', ['terms', 'pi', 'permit'], {'provider_terms': {
        'id': POISON, 'headless': 'permitted', 'rotation': 'refused'}}),
    case('terms.set.headless', ['terms', 'pi', 'permit'], {'provider_terms': {
        'id': 'pi', 'headless': POISON, 'rotation': 'refused'}}),
    case('terms.set.rotation', ['terms', 'pi', 'permit'], {'provider_terms': {
        'id': 'pi', 'headless': 'permitted', 'rotation': POISON}}),
    case('route.id', ['route', 'why', 'msn_1'], {'route_decisions': [
        {'id': POISON, 'result': 'selected', 'explanation': 'e'}]}),
    case('route.result', ['route', 'why', 'msn_1'], {'route_decisions': [
        {'id': 'rd_1', 'result': POISON, 'explanation': 'e'}]}),
    case('route.explanation', ['route', 'why', 'msn_1'], {'route_decisions': [
        {'id': 'rd_1', 'result': 'selected', 'explanation': POISON}]}),
    case('pause.state', ['pause', 'msn_1'], {'id': 'msn_1', 'state': POISON}),
    case('status.mission.id', ['status', 'msn_1'], {'id': POISON, 'state': 'RUNNING',
                                                    'title': 't'}),
    case('status.mission.state', ['status', 'msn_1'], {'id': 'msn_1', 'state': POISON,
                                                       'title': 't'}),
    case('status.mission.title', ['status', 'msn_1'], {'id': 'msn_1', 'state': 'RUNNING',
                                                       'title': POISON}),
    case('wait.mission.title', ['wait', 'msn_1'], {'id': 'msn_1', 'state': 'COMPLETED',
                                                   'title': POISON}),
    case('top.account', ['top', '--once'], {'rows': [{
        'account': POISON, 'calls': 1, 'tokens_in': 1, 'tokens_out': 1, 'cache_read': 0,
        'cache_write': 0, 'cost_usd': 0.5, 'complete': True}]}),
    case('status.core.version', ['status'], {'core': {
        'pid': 7, 'port': 9001, 'started_at': '2026-01-01T00:00:00Z', 'version': POISON,
        'schema': 's', 'ports': 'real'}, 'engine': {'state': 'running'}}),
    case('status.core.schema', ['status'], {'core': {
        'pid': 7, 'port': 9001, 'started_at': '2026-01-01T00:00:00Z', 'version': 'v',
        'schema': POISON, 'ports': 'real'}, 'engine': {'state': 'running'}}),
    case('status.core.ports', ['status'], {'core': {
        'pid': 7, 'port': 9001, 'started_at': '2026-01-01T00:00:00Z', 'version': 'v',
        'schema': 's', 'ports': POISON}, 'engine': {'state': 'running'}}),
    case('status.engine.state', ['status'], {'core': {
        'pid': 7, 'port': 9001, 'started_at': '2026-01-01T00:00:00Z', 'version': 'v',
        'schema': 's', 'ports': 'real'}, 'engine': {'state': POISON}}),
    case('verify.verification.id', ['verify', 'msn_1'], {
        'verifications': [verification(id=POISON)], 'reviews': []}),
    case('verify.verification.state', ['verify', 'msn_1'], {
        'verifications': [verification(state=POISON)], 'reviews': []}),
    case('verify.verification.verifier', ['verify', 'msn_1'], {
        'verifications': [verification(verifier=POISON)], 'reviews': []}),
    case('verify.verification.task', ['verify', 'msn_1'], {
        'verifications': [verification(subject={'kind': 'task', 'id': POISON})], 'reviews': []}),
    case('verify.verification.revision', ['verify', 'msn_1'], {
        'verifications': [verification(revision=POISON)], 'reviews': []}),
    case('verify.check.result', ['verify', 'msn_1'], {'verifications': [verification(
        checks=[{'result': POISON, 'name': 'unit', 'detail': None}])], 'reviews': []}),
    case('verify.check.name', ['verify', 'msn_1'], {'verifications': [verification(
        checks=[{'result': 'pass', 'name': POISON, 'detail': None}])], 'reviews': []}),
    case('verify.check.detail', ['verify', 'msn_1'], {'verifications': [verification(
        checks=[{'result': 'pass', 'name': 'unit', 'detail': POISON}])], 'reviews': []}),
    case('verify.review.id', ['verify', 'msn_1'], {'verifications': [], 'reviews': [
        review(id=POISON)]}),
    case('verify.review.state', ['verify', 'msn_1'], {'verifications': [], 'reviews': [
        review(state=POISON)]}),
    case('verify.review.reviewer', ['verify', 'msn_1'], {'verifications': [], 'reviews': [
        review(reviewer=POISON)]}),
    case('verify.review.summary', ['verify', 'msn_1'], {'verifications': [], 'reviews': [
        review(summary=POISON)]}),
    case('verify.review.verdict', ['verify', 'msn_1'], {'verifications': [], 'reviews': [
        review(summary=None, verdict=POISON)]}),
    case('decide.state', ['decide', 'msn_1', 'accept'], {'state': POISON}),
    case('decide.verdict', ['decide', 'msn_1', 'accept'], {'verdict': POISON}),
    case('approve.list.id', ['approve'], {'approvals': [approval(id=POISON)]}),
    case('approve.list.kind', ['approve'], {'approvals': [approval(kind=POISON)]}),
    case('approve.list.mission_id', ['approve'], {'approvals': [approval(mission_id=POISON)]}),
    case('approve.list.what', ['approve'], {'approvals': [approval(presented={'what': [
        {'class': 'c', 'target': POISON}]})]}),
    case('approve.show.id', ['approve', 'apr_1'], approval(id=POISON)),
    case('approve.show.kind', ['approve', 'apr_1'], approval(kind=POISON)),
    case('approve.show.state', ['approve', 'apr_1'], approval(state=POISON)),
    case('approve.show.mission_id', ['approve', 'apr_1'], approval(mission_id=POISON)),
    case('approve.show.action_hash', ['approve', 'apr_1'], approval(action_hash=POISON)),
    case('approve.decide.state', ['approve', 'apr_1', 'allow', '--hash', 'h1'],
         {'state': POISON}),
    case('automation.list.id', ['automation', 'list'], {'automations': [
        {'id': POISON, 'state': 'ENABLED', 'trigger': {'type': 'event'}, 'name': 'n'}],
        'quarantined': []}),
    case('automation.list.state', ['automation', 'list'], {'automations': [
        {'id': 'auto_1', 'state': POISON, 'trigger': {'type': 'event'}, 'name': 'n'}],
        'quarantined': []}),
    case('automation.list.trigger', ['automation', 'list'], {'automations': [
        {'id': 'auto_1', 'state': 'ENABLED', 'trigger': {'type': POISON}, 'name': 'n'}],
        'quarantined': []}),
    case('automation.list.name', ['automation', 'list'], {'automations': [
        {'id': 'auto_1', 'state': 'ENABLED', 'trigger': {'type': 'event'}, 'name': POISON}],
        'quarantined': []}),
    case('automation.list.quarantined', ['automation', 'list'], {'automations': [],
                                                                 'quarantined': [
        {'seq': 1, 'error': POISON}]}),
    case('automation.set.id', ['automation', 'enable', 'auto_1'], {'id': POISON,
                                                                   'state': 'ENABLED'}),
    case('automation.set.state', ['automation', 'enable', 'auto_1'], {'id': 'auto_1',
                                                                      'state': POISON}),
    case('executions.opt_ins.id', ['executions', 'opt-ins'], {'opt_ins': [
        {'id': POISON, 'owner': 'account', 'owner_id': 'a', 'kind': 'mcp', 'opted_in': True,
         'name': 'n', 'version': 1}]}),
    case('executions.opt_ins.owner', ['executions', 'opt-ins'], {'opt_ins': [
        {'id': 'oi_1', 'owner': POISON, 'owner_id': 'a', 'kind': 'mcp', 'opted_in': True,
         'name': 'n', 'version': 1}]}),
    case('executions.opt_ins.owner_id', ['executions', 'opt-ins'], {'opt_ins': [
        {'id': 'oi_1', 'owner': 'account', 'owner_id': POISON, 'kind': 'mcp', 'opted_in': True,
         'name': 'n', 'version': 1}]}),
    case('executions.opt_ins.kind', ['executions', 'opt-ins'], {'opt_ins': [
        {'id': 'oi_1', 'owner': 'account', 'owner_id': 'a', 'kind': POISON, 'opted_in': True,
         'name': 'n', 'version': 1}]}),
    case('executions.opt_ins.name', ['executions', 'opt-ins'], {'opt_ins': [
        {'id': 'oi_1', 'owner': 'account', 'owner_id': 'a', 'kind': 'mcp', 'opted_in': True,
         'name': POISON, 'version': 1}]}),
    case('sessions.id', ['sessions'], {'sessions': [{'id': POISON, 'state': 'IDLE',
        'harness_id': 'claude', 'model': 'm', 'cwd': 'c'}]}),
    case('sessions.state', ['sessions'], {'sessions': [{'id': 'ses_1', 'state': POISON,
        'harness_id': 'claude', 'model': 'm', 'cwd': 'c'}]}),
    case('sessions.harness_id', ['sessions'], {'sessions': [{'id': 'ses_1', 'state': 'IDLE',
        'harness_id': POISON, 'model': 'm', 'cwd': 'c'}]}),
    case('sessions.model', ['sessions'], {'sessions': [{'id': 'ses_1', 'state': 'IDLE',
        'harness_id': 'claude', 'model': POISON, 'cwd': 'c'}]}),
    case('sessions.cwd', ['sessions'], {'sessions': [{'id': 'ses_1', 'state': 'IDLE',
        'harness_id': 'claude', 'model': 'm', 'cwd': POISON}]}),
    case('sessions.handoff_from', ['sessions'], {'sessions': [{'id': 'ses_1', 'state': 'IDLE',
        'harness_id': 'claude', 'model': 'm', 'cwd': 'c',
        'handoff_from_session_id': POISON}]}),
    case('resume.harness_id', ['resume', 'ses_1'], {'harness_id': POISON, 'model': 'm',
                                                    'brief': {'changes': {'count': 0}},
                                                    'launch': {}}),
    case('resume.model', ['resume', 'ses_1'], {'harness_id': 'claude', 'model': POISON,
                                               'brief': {'changes': {'count': 0}},
                                               'launch': {}}),
    case('resume.launch.error', ['resume', 'ses_1'], {'harness_id': 'claude', 'model': 'm',
                                                      'brief': {'changes': {'count': 0}},
                                                      'launch': {'error': POISON}}),
    case('handoff.id', ['handoff', 'ses_1', '--to', 'pi'], {'id': POISON,
                                                            'harness_id': 'pi'}),
    case('handoff.harness_id', ['handoff', 'ses_1', '--to', 'pi'], {'id': 'ses_2',
                                                                   'harness_id': POISON}),
]


@pytest.mark.parametrize('argv, reply', CASES)
def test_a_core_reply_field_printed_on_the_terminal_is_inert(argv, reply, monkeypatch, capsys):
    core(monkeypatch, reply)
    cli.main(argv)
    assert_inert(shown(capsys))


class Refuses:
    def __init__(self, port, token):
        pass

    def post(self, path, body):
        raise client.CoreError(403, 'scope_required', {'scope': POISON})


@pytest.mark.parametrize('argv', [['pause', 'msn_1'], ['estop']], ids=['pause', 'estop'])
def test_a_refusal_explained_on_the_terminal_is_inert(argv, monkeypatch, capsys):
    monkeypatch.setattr(cli, '_running', lambda: INFO)
    monkeypatch.setattr(cli, '_core_or_say', lambda: INFO)
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'tok')
    monkeypatch.setattr(client, 'Core', Refuses)
    cli.main(argv)
    assert_inert(shown(capsys))
