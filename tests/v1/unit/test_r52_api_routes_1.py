"""R52 probes for archeus/api/routes.py and archeus/api/sse.py: the refusal paths
of a gone minter or starter, the clarification-text branch, a reconnect cursor
of zero, the limit and before forwarding, and the SSE frame bytes for an event
with no project. Fake requests only: no Core, no HTTP, no OS calls.
"""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.api import routes, sse
from archeus.api.schemas import Invalid
from archeus.core.application import attention, errors

LOCAL_HOST = '127.0.0.1:7337'
LOOPBACK = ('127.0.0.1', 54321)
ALL_SCOPES = ['observe', 'control', 'approve', 'admin']


class _Rec:
    def __init__(self, ret=None, raises=None):
        self.calls, self.ret, self.raises = [], ret, raises

    def __call__(self, *args, **kw):
        self.calls.append((args, kw))
        if self.raises is not None:
            raise self.raises
        return self.ret


class _Db:
    @contextmanager
    def read(self):
        yield 'conn'


def _api(**over):
    api = SimpleNamespace(
        db=_Db(),
        origin=SimpleNamespace(local_host=lambda h: h == LOCAL_HOST, remote=None),
        launch=SimpleNamespace(mint=_Rec(ret='code'), redeem=_Rec(ret=None)),
        pairing=SimpleNamespace(mint=_Rec(ret='CODE'), redeem=_Rec(ret=None)),
        resources=SimpleNamespace(registry=None, callers=None),
        sse=SimpleNamespace(serve=_Rec(ret=None), close_device=_Rec()))
    api.__dict__.update(over)
    return api


class _Req:
    def __init__(self, api=None, body=None, query=None, headers=None, params=None,
                 principal=None, run_ret=None, raises=None):
        self.api = _api() if api is None else api
        self.body = {} if body is None else body
        self.query = {} if query is None else query
        self.headers = {} if headers is None else headers
        self.params = {} if params is None else params
        self.principal = principal or {'principal_id': 'prn_u', 'device_id': 'dvc_u',
                                       'scopes': ALL_SCOPES, 'origin': 'local'}
        self.peer = LOOPBACK
        self.replayed, self.proven = False, False
        self.runs = []
        self.ret = {'device_id': 'dvc_new'} if run_ret is None else run_ret
        self.raises = raises

    def run(self, fn, kwargs, *, actor_id=None, keyed=True):
        self.runs.append(SimpleNamespace(kwargs=kwargs, actor_id=actor_id, keyed=keyed))
        if self.raises is not None:
            raise self.raises
        return dict(self.ret)


def test_a_pair_start_asking_a_scope_the_minter_lacks_is_403_and_mints_nothing():
    api = _api()
    req = _Req(api=api, body={'scopes': ['observe', 'control']}, headers={'Host': LOCAL_HOST},
               principal={'principal_id': 'prn_u', 'device_id': 'dvc_u',
                          'scopes': ['observe', 'approve'], 'origin': 'local'})
    with pytest.raises(routes.Refused) as e:
        routes.pair_start(req)
    assert (e.value.status, e.value.code, e.value.detail) == (403, 'scope_required',
                                                              {'scope': 'control'})
    assert api.pairing.mint.calls == []


def test_a_launch_redeem_whose_minter_was_revoked_is_401_and_answers_no_token():
    api = _api()
    api.launch.redeem = _Rec(ret=('prn_m', 'dvc_m', ['observe'], None))
    req = _Req(api=api, body={'code': 'c', 'platform': 'web'}, headers={'Host': LOCAL_HOST},
               raises=errors.NotFound('dvc_m'))
    with pytest.raises(routes.Refused) as e:
        routes.launch_redeem(req)
    assert (e.value.status, e.value.code) == (401, 'invalid_launch_code')
    assert (req.runs[0].actor_id, req.runs[0].keyed) == ('prn_m', False)


def test_a_pair_redeem_whose_starter_is_gone_is_401_invalid_pairing_code():
    api = _api()
    api.pairing.redeem = _Rec(ret={'name': None, 'scopes': ['observe'], 'starter': 'prn_s',
                                   'device_id': 'dvc_s', 'host_label': None})
    req = _Req(api=api, body={'code': 'c', 'platform': 'web'}, raises=errors.NotFound('prn_s'))
    with pytest.raises(routes.Refused) as e:
        routes.pair_redeem(req)
    assert (e.value.status, e.value.code) == (401, 'invalid_pairing_code')


@pytest.mark.xfail(strict=True, reason="routes.py:298 pair_redeem stores the name untrimmed; "
                                       "launch_redeem (routes.py:242) trims it")
def test_a_paired_device_name_is_stored_trimmed_as_a_launch_name_is():
    api = _api()
    api.pairing.redeem = _Rec(ret={'name': None, 'scopes': ['observe'], 'starter': 'prn_s',
                                   'device_id': 'dvc_s', 'host_label': None})
    req = _Req(api=api, body={'code': 'c', 'platform': 'web', 'name': '  Phone  '})
    routes.pair_redeem(req)
    assert req.runs[0].kwargs['name'] == 'Phone'


def test_a_clarification_answer_posts_into_the_question_conversation(monkeypatch):
    monkeypatch.setattr(routes.queries, 'question_of',
                        lambda conn, intent_id: {'id': 'msg_q', 'conversation_id': 'cnv_1'})
    req = _Req(body={'text': 'yes'}, params={'id': 'int_1'}, run_ret={'message_id': 'msg_9'})
    status, out = routes.clarify_intent(req)
    assert status == 200
    assert out == {'reply_id': None, 'intent_id': None, 'resolution': None, 'message_id': 'msg_9'}
    assert req.runs[0].kwargs == {'text': 'yes', 'conversation_id': 'cnv_1', 'in_reply_to': 'msg_q'}


def test_a_mission_resource_expected_version_is_forwarded_only_when_given():
    req = _Req(body={'preferred_accounts': ['a'], 'max_cost_band': None, 'expected_version': 3},
               params={'id': 'msn_1'})
    routes.set_mission_resources(req)
    assert req.runs[0].kwargs == {'mission_id': 'msn_1', 'preferences': {'preferred_accounts': ['a']},
                                  'expected_version': 3}
    req = _Req(body={'preferred_accounts': ['a']}, params={'id': 'msn_1'})
    routes.set_mission_resources(req)
    assert 'expected_version' not in req.runs[0].kwargs


def test_a_timeline_before_of_zero_is_a_cursor_not_an_absent_one(monkeypatch):
    seen = {}

    def timeline(conn, mission_id, before, limit, *, homes):
        seen.update(before=before, limit=limit)
        return {'events': []}
    monkeypatch.setattr(attention, 'timeline', timeline)
    monkeypatch.setattr(routes, '_read_homes', lambda req, conn: {})
    routes.mission_timeline(_Req(query={'before': ['0']}, params={'id': 'msn_1'}))
    assert seen == {'before': 0, 'limit': 50}


def test_an_event_limit_of_one_thousand_is_taken_and_one_thousand_and_one_is_not(monkeypatch):
    seen = []
    monkeypatch.setattr(routes.queries, 'events',
                        lambda conn, after, *, limit, homes: seen.append((after, limit)) or [])
    routes.events(_Req(query={'limit': ['1000']}))
    assert seen == [(0, 1000)]
    with pytest.raises(Invalid) as e:
        routes.events(_Req(query={'limit': ['1001']}))
    assert e.value.field == 'limit'
    assert len(seen) == 1


def test_a_reconnect_header_of_zero_is_the_cursor_and_beats_the_after_query():
    api = _api()
    routes.events_stream(_Req(api=api, headers={'Last-Event-ID': '0'}, query={'after': ['9']}))
    (req_arg, cursor, _keep), _kw = api.sse.serve.calls[0]
    assert cursor == 0


def test_a_frame_for_an_event_with_no_project_writes_a_null_scope_on_one_data_line():
    ev = SimpleNamespace(seq=7, type='run.updated', workspace='wsp_1', project=None,
                         subject=SimpleNamespace(kind='mission', id='msn_1'))
    assert sse.frame(ev) == (b'id: 7\nevent: run.updated\n'
                             b'data: {"subject":{"kind":"mission","id":"msn_1"},'
                             b'"scope":{"workspace":"wsp_1","project":null}}\n\n')
