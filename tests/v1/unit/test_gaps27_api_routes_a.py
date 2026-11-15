"""T-1974 · route-boundary probes for archeus/api/routes.py (P20 probe card).

Passing probes pin edge behaviour the route table already gets right: path matching,
cursor and limit bounds, repeated query values, the launch and pairing refusals that
run before a code is spent, the keyless digest ack, and the answer for an unexpected
exception. One strict xfail: the repository focus check (routes.py:407) refuses `..`,
`.` and backslash but accepts an absolute focus, which its own refusal says is not
allowed.

Grepped before writing: test_gaps3_api_routes_a..e, test_gaps19_api_routes_a,
test_gaps25_routes_a, test_api_structure (the scope table), test_api_errors (the
translate table, which pins a ValueError's text as the answer) and test_gaps22 cover
the neighbouring branches, so those are not repeated here. Fakes only: no socket, no
Core, no process, no real home.
"""

import re
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes, server
from archeus.core.application import attention, graph
from archeus.core import metrics
from archeus.core.domain.values import Ref

LOCAL = {'Host': 'localhost:8000'}


class NoRead:
    def read(self):
        raise AssertionError('the database was read before the refusal')


class _Conn:
    def __enter__(self):
        return 'conn'

    def __exit__(self, *exc):
        return False


class Db:
    def read(self):
        return _Conn()


def api(db=None, **parts):
    origin = SimpleNamespace(local_host=lambda host: host == 'localhost:8000', remote=None)
    return SimpleNamespace(db=db or Db(), origin=origin, **parts)


def recording_run(fn, kw, **opts):
    return {'kw': kw, 'opts': opts}


def req(*, api_=None, db=None, query=None, params=None, body=None, headers=None,
        peer='127.0.0.1', scopes=None, run=None):
    return SimpleNamespace(
        api=api_ or api(db),
        query={k: list(v) for k, v in (query or {}).items()},
        params=params or {},
        body=body,
        headers=headers or {},
        peer=peer,
        principal={'principal_id': 'usr_1', 'device_id': 'dvc_1', 'origin': 'local',
                   'scopes': list(auth.SCOPES) if scopes is None else scopes},
        run=run or recording_run,
        replayed=False,
        proven=False,
    )


@pytest.fixture(autouse=True)
def _homes(monkeypatch):
    monkeypatch.setattr(routes, '_read_homes', lambda r, conn: {})


# ── path matching ──

def test_an_empty_id_segment_is_not_found():
    with pytest.raises(routes.Refused) as e:
        routes.match('GET', '/v1/missions/')
    assert e.value.status == 404


def test_an_id_cannot_span_two_segments():
    with pytest.raises(routes.Refused) as e:
        routes.match('GET', '/v1/missions/a/b')
    assert e.value.status == 404


def test_an_encoded_slash_stays_inside_one_segment():
    route, params = routes.match('GET', '/v1/missions/a%2Fb')
    assert route.handler is routes.get_mission
    assert params == {'id': 'a%2Fb'}


@pytest.mark.parametrize('segment', ['..', '.', 'a%2F..%2Fb', '%2e%2e'])
def test_dot_segments_are_plain_ids_at_the_route_layer(segment):
    _, params = routes.match('GET', '/v1/missions/' + segment)
    assert params == {'id': segment}


def test_a_fullwidth_solidus_is_not_a_separator():
    _, params = routes.match('GET', '/v1/missions/a\uff0fb')
    assert params == {'id': 'a\uff0fb'}


def test_another_kinds_prefix_is_routed_by_the_table_not_the_id():
    route, params = routes.match('GET', '/v1/plans/mis_0000000000')
    assert route.handler is routes.get_plan
    assert params == {'id': 'mis_0000000000'}


def test_a_long_id_is_matched_whole():
    long = 'x' * 4096
    _, params = routes.match('GET', '/v1/missions/' + long)
    assert params['id'] == long


# ── cursors and repeated values ──

@pytest.mark.parametrize('raw', ['', ' 1', '1 ', '+1', '-1', '1.0', '1e3', '0x1', '1_000',
                                 'true', '\u0661', '\uff19', '1\n', '\x001'])
def test_a_cursor_takes_ascii_digits_only(raw):
    with pytest.raises(routes.Invalid) as e:
        routes._cursor(raw, 'cursor')
    assert e.value.field == 'cursor'


def test_a_cursor_holds_up_to_eighteen_digits():
    assert routes._cursor('9' * 18, 'cursor') == 10 ** 18 - 1
    with pytest.raises(routes.Invalid):
        routes._cursor('9' * 19, 'cursor')


def test_a_huge_cursor_is_refused_without_converting_it():
    with pytest.raises(routes.Invalid) as e:
        routes._cursor('1' + '0' * 400, 'after')
    assert e.value.field == 'after'


def test_a_repeated_query_value_takes_the_last():
    assert routes._one({'state': ['a', 'b']}, 'state') == 'b'


def test_a_missing_or_empty_list_is_none():
    assert routes._one({}, 'state') is None
    assert routes._one({'state': []}, 'state') is None


def test_an_empty_value_is_kept_as_empty_not_none():
    assert routes._one({'state': ['']}, 'state') == ''


# ── limits and depths at their edges ──

def test_inspection_limit_is_one_to_five_hundred(monkeypatch):
    seen = []
    monkeypatch.setattr(routes.world_status, 'inspections',
                        lambda conn, rid, limit: seen.append(limit) or [])
    for ok in ('1', '500'):
        routes.list_inspections(req(params={'id': 'rep_1'}, query={'limit': [ok]}))
    assert seen == [1, 500]
    for bad in ('0', '501', '-1', 'abc'):
        with pytest.raises(routes.Invalid) as e:
            routes.list_inspections(req(params={'id': 'rep_1'}, query={'limit': [bad]},
                                        db=NoRead()))
        assert e.value.field == 'limit'


def test_world_graph_defaults_and_bounds(monkeypatch):
    seen = []
    monkeypatch.setattr(routes.graph, 'world_graph',
                        lambda conn, focus, depth, limit: seen.append((focus, depth, limit)) or {})
    routes.world_graph(req())
    routes.world_graph(req(query={'depth': [str(graph.DEPTH_MAX)],
                                  'limit': [str(graph.LIMIT_MAX)]}))
    assert seen == [(None, None, graph.LIMIT_DEFAULT), (None, graph.DEPTH_MAX, graph.LIMIT_MAX)]
    for query in ({'depth': ['0']}, {'depth': ['3']}, {'limit': ['0']},
                  {'limit': [str(graph.LIMIT_MAX + 1)]}):
        with pytest.raises(routes.Invalid):
            routes.world_graph(req(query=query, db=NoRead()))


@pytest.mark.parametrize('focus', ['mission', 'mission:', 'nope:x', 'event:evt_1'])
def test_world_graph_focus_must_name_a_graph_kind(focus):
    with pytest.raises(routes.Invalid) as e:
        routes.world_graph(req(query={'focus': [focus]}, db=NoRead()))
    assert e.value.field == 'focus'


def test_metrics_days_is_one_to_the_maximum(monkeypatch):
    seen = []
    monkeypatch.setattr(metrics, 'daily', lambda conn, days: seen.append(days) or [])
    routes.metrics_days(req(query={'days': [str(metrics.MAX_DAYS)]}))
    assert seen == [metrics.MAX_DAYS]
    for bad in ('0', str(metrics.MAX_DAYS + 1)):
        with pytest.raises(routes.Invalid) as e:
            routes.metrics_days(req(query={'days': [bad]}, db=NoRead()))
        assert e.value.field == 'days'


def test_simulate_days_is_one_to_one_eighty(monkeypatch):
    seen = []
    monkeypatch.setattr(routes.automations, 'simulate',
                        lambda conn, aid, now, days, homes: seen.append(days) or {})
    routes.simulate_automation(req(params={'id': 'aut_1'}, query={'days': ['180']}))
    assert seen == [180]
    for bad in ('0', '181'):
        with pytest.raises(routes.Invalid):
            routes.simulate_automation(req(params={'id': 'aut_1'}, query={'days': [bad]},
                                           db=NoRead()))


def test_timeline_limit_and_before_are_bounded(monkeypatch):
    seen = []
    monkeypatch.setattr(attention, 'timeline',
                        lambda conn, mid, before, limit, homes: seen.append((before, limit)) or [])
    routes.mission_timeline(req(params={'id': 'mis_1'},
                                query={'limit': [str(attention.MAX_TIMELINE)], 'before': ['9']}))
    assert seen == [(9, attention.MAX_TIMELINE)]
    for query in ({'limit': [str(attention.MAX_TIMELINE + 1)]}, {'limit': ['0']}):
        with pytest.raises(routes.Invalid):
            routes.mission_timeline(req(params={'id': 'mis_1'}, query=query, db=NoRead()))
    with pytest.raises(routes.Invalid) as e:
        routes.mission_timeline(req(params={'id': 'mis_1'}, query={'before': ['-1']}))
    assert e.value.field == 'before'


def test_search_needle_is_stripped_and_bounded(monkeypatch):
    seen = []
    monkeypatch.setattr(routes.queries, 'search', lambda conn, needle: seen.append(needle) or {})
    routes.search_titles(req(query={'q': ['  ab  ']}))
    routes.search_titles(req(query={'q': ['x' * 200]}))
    assert seen == ['ab', 'x' * 200]
    for bad in ('   ', 'x' * 201, ''):
        with pytest.raises(routes.Invalid) as e:
            routes.search_titles(req(query={'q': [bad]}, db=NoRead()))
        assert e.value.field == 'q'


def test_repository_focus_refuses_dot_segments_backslash_and_length(monkeypatch):
    monkeypatch.setattr(routes.graph, 'repository_graph', lambda *a: pytest.fail('graph read'))
    for bad in ['a/../b', '../x', 'a/./b', '.', 'a\\b', 'x' * 1025]:
        with pytest.raises(routes.Invalid) as e:
            routes.repository_graph(req(params={'id': 'rep_1'}, query={'focus': [bad]},
                                        db=NoRead()))
        assert e.value.field == 'focus'


def test_repository_focus_accepts_a_dotted_name_and_the_length_boundary(monkeypatch):
    seen = []
    monkeypatch.setattr(routes.graph, 'repository_graph',
                        lambda conn, rid, read, focus, depth, limit: seen.append(focus) or {})
    routes.repository_graph(req(params={'id': 'rep_1'}, query={'focus': ['src/a..b']}))
    routes.repository_graph(req(params={'id': 'rep_1'}, query={'focus': ['x' * 1024]}))
    assert seen == ['src/a..b', 'x' * 1024]


@pytest.mark.xfail(strict=True, reason=(
    "archeus/api/routes.py:407 the repository focus check refuses '..', '.' and a backslash "
    "but not a leading '/', so an absolute focus reaches graph.repository_graph; the refusal "
    "text says the focus must be 'a path inside the repository'. The read matches tree nodes "
    "(graph.py:455-480) and opens no file, so the severity is low"))
def test_repository_focus_refuses_an_absolute_path(monkeypatch):
    got = []
    monkeypatch.setattr(routes.graph, 'repository_graph', lambda *a: got.append(a) or {})
    with pytest.raises(routes.Invalid):
        routes.repository_graph(req(params={'id': 'rep_1'}, query={'focus': ['/etc/passwd']}))


# ── launch, pairing and the grant ──

def test_launch_code_refuses_a_peer_that_is_not_loopback():
    with pytest.raises(routes.Refused) as e:
        routes.launch_code(req(peer='10.0.0.5', headers=LOCAL, db=NoRead()))
    assert (e.value.status, e.value.code) == (403, 'host_not_allowed')


def test_launch_code_defaults_to_read_only_and_always_carries_observe():
    minted = []
    a = api(launch=SimpleNamespace(mint=lambda *args: minted.append(args) or 'CODE'))
    status, out = routes.launch_code(req(api_=a, headers=LOCAL))
    assert status == 200
    assert out == {'code': 'CODE', 'expires_in': 60, 'scopes': ['observe']}
    assert minted == [('usr_1', 'dvc_1', ['observe'], None)]


def test_launch_code_refuses_a_grant_without_observe():
    with pytest.raises(routes.Invalid) as e:
        routes.launch_code(req(api_=api(), body={'scopes': ['control']}, headers=LOCAL))
    assert e.value.field == 'scopes'


def test_launch_code_cannot_grant_a_scope_the_minter_lacks():
    with pytest.raises(routes.Refused) as e:
        routes.launch_code(req(api_=api(), body={'scopes': ['observe', 'control']},
                               headers=LOCAL, scopes=['observe']))
    assert (e.value.status, e.value.detail) == (403, {'scope': 'control'})


def test_pair_start_grant_is_the_minter_scopes_in_table_order():
    minted = []
    a = api(pairing=SimpleNamespace(mint=lambda grant: minted.append(grant) or 'PAIR'))
    status, out = routes.pair_start(req(api_=a, body={'scopes': ['approve', 'observe']},
                                        headers=LOCAL))
    assert status == 200
    assert out == {'code': 'PAIR', 'expires_in': 120, 'scopes': ['observe', 'approve'],
                   'url': None}
    assert minted[0]['scopes'] == ['observe', 'approve']


def test_pair_start_refuses_a_grant_without_observe_and_a_blank_name():
    with pytest.raises(routes.Invalid) as e:
        routes.pair_start(req(api_=api(), body={'scopes': ['control']}, headers=LOCAL))
    assert e.value.field == 'scopes'
    with pytest.raises(routes.Invalid) as e:
        routes.pair_start(req(api_=api(), body={'name': '   '}, headers=LOCAL))
    assert e.value.field == 'name'


def test_pair_redeem_checks_the_pin_before_the_code_is_spent():
    spent = []
    a = api(pairing=SimpleNamespace(redeem=lambda code: spent.append(code)))
    for pin in ['12345', '1234567890123', '12345a', '\u0661\u0662\u0663\u0664\u0665\u0666']:
        with pytest.raises(routes.Invalid) as e:
            routes.pair_redeem(req(api_=a, body={'code': 'c', 'platform': 'web', 'pin': pin}))
        assert e.value.field == 'pin'
    assert spent == []


def test_pair_redeem_refuses_a_blank_name_before_the_code_is_spent():
    spent = []
    a = api(pairing=SimpleNamespace(redeem=lambda code: spent.append(code)))
    with pytest.raises(routes.Invalid) as e:
        routes.pair_redeem(req(api_=a, body={'code': 'c', 'platform': 'web', 'name': ' '}))
    assert e.value.field == 'name'
    assert spent == []


def test_pair_redeem_answers_a_locked_pairing_with_retry_after():
    def locked(code):
        raise auth.PairingLocked('too many failed redemptions')

    a = api(pairing=SimpleNamespace(redeem=locked))
    with pytest.raises(routes.Refused) as e:
        routes.pair_redeem(req(api_=a, body={'code': 'c', 'platform': 'web'}))
    assert e.value.status == 429
    assert e.value.headers == {'Retry-After': str(int(auth.PairingCodes.FAIL_WINDOW_S))}


def test_pair_redeem_answers_an_unknown_code_with_401():
    a = api(pairing=SimpleNamespace(redeem=lambda code: None))
    with pytest.raises(routes.Refused) as e:
        routes.pair_redeem(req(api_=a, body={'code': 'c', 'platform': 'web'}))
    assert (e.value.status, e.value.code) == (401, 'invalid_pairing_code')


# ── idempotency and sessions ──

def test_create_session_launch_keeps_the_key_and_drops_the_provider_ref():
    got = []
    svc = SimpleNamespace(
        launch=lambda device, **kw: got.append(('launch', device, kw)) or {'ok': 1},
        register=lambda device, **kw: got.append(('register', device, kw)) or {'ok': 2})
    body = {'idempotency_key': 'k-1', 'launch': True, 'provider_session_ref': 'ext',
            'project_id': None, 'mission_id': 'mis_1', 'title': 't'}
    routes.create_session(req(api_=api(sessions=svc), body=body))
    kind, device, kw = got[0]
    assert kind == 'launch'
    assert device == Ref('user_device', 'usr_1')
    assert kw == {'key': 'k-1', 'mission_id': 'mis_1', 'title': 't'}


def test_create_session_without_launch_registers_and_keeps_the_provider_ref():
    got = []
    svc = SimpleNamespace(register=lambda device, **kw: got.append(kw) or {'ok': 2})
    body = {'idempotency_key': 'k-2', 'launch': False, 'provider_session_ref': 'ext'}
    routes.create_session(req(api_=api(sessions=svc), body=body))
    assert got == [{'key': 'k-2', 'provider_session_ref': 'ext'}]


def test_digest_ack_runs_without_an_idempotency_key():
    status, out = routes.ack_digest(req(body={'up_to_seq': 7}))
    assert status == 200
    assert out == {'kw': {'up_to_seq': 7}, 'opts': {'keyed': False}}


# ── preview: the token limit ──

def test_preview_context_refuses_a_zero_or_negative_token_limit(monkeypatch):
    monkeypatch.setattr(routes.context, 'assemble',
                        lambda *a, **kw: pytest.fail('assembled a refused preview'))
    subject = {'kind': 'mission', 'id': 'mis_1'}
    for bad in (0, -5):
        with pytest.raises(routes.Invalid) as e:
            routes.preview_context(req(body={'subject': subject, 'limit_tokens': bad},
                                       db=NoRead()))
        assert e.value.field == 'limit_tokens'


def test_preview_context_forwards_only_the_fields_given(monkeypatch):
    got = []
    monkeypatch.setattr(routes.context, 'assemble',
                        lambda conn, kind, sid, homes, **kw: got.append(kw) or {})
    monkeypatch.setattr(routes, 'public_context', lambda body, h: body)
    routes.preview_context(req(body={'subject': {'kind': 'mission', 'id': 'mis_1'},
                                     'limit_tokens': 10, 'query': None}))
    assert got == [{'limit_tokens': 10}]


# ── an unexpected exception answers a reference only ──

def test_an_unexpected_exception_answers_only_a_reference():
    secret = r'C:\Users\someone\.claude\.credentials.json sk-test-ABCDEF0123456789'
    status, code, detail, headers = server.translate(RuntimeError(secret))
    assert (status, code, headers) == (500, 'internal', {})
    assert set(detail) == {'ref'}
    assert re.fullmatch(r'[0-9a-f]{12}', detail['ref'])
    shown = repr(detail)
    assert 'sk-test' not in shown and 'Users' not in shown
