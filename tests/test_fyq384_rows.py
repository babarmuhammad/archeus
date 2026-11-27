"""Audit rows of triage-r55 (T-9072..9084) built in fyq384: 9075-3, 9077-6, 9078-3,
9080-6, 9084-A2."""

import contextlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from archeus.core.application import authorization, commands, resources
from archeus.core.domain.actions import Action
from archeus.core.world import digest
from archeus.infra.eventlog import outbox


def test_pin_proof_is_checked_after_the_read_connection_closes(monkeypatch):
    state = {'open': False}

    @contextlib.contextmanager
    def read():
        state['open'] = True
        try:
            yield None
        finally:
            state['open'] = False

    monkeypatch.setattr(authorization, 'paired_pin_hashes', lambda conn, actor: ['H1', 'H2'])
    seen = []
    monkeypatch.setattr(commands, 'pin_matches',
                        lambda h, proof: seen.append((state['open'], h, proof)) or True)
    db = SimpleNamespace(read=read)
    assert authorization.pin_verdict(db, SimpleNamespace(id='dv_1'), 'P') is True
    assert seen == [(False, 'H1', 'P'), (False, 'H2', 'P')]
    monkeypatch.setattr(authorization, 'paired_pin_hashes', lambda conn, actor: [])
    assert authorization.pin_verdict(db, SimpleNamespace(id='dv_1'), 'P') is False


def test_paired_pin_hashes_maps_a_device_id_to_its_principal(monkeypatch):
    dev = SimpleNamespace(id='dv_1', principal_id='pr_1', origin='paired', platform='web',
                          pin_hash='H')
    seen = {}
    monkeypatch.setattr(authorization.rows, 'get',
                        lambda conn, cls, key: SimpleNamespace(entity=dev) if key == 'dv_1' else None)
    monkeypatch.setattr(authorization.rows, 'where',
                        lambda conn, cls, **kw: seen.update(kw=kw)
                        or [SimpleNamespace(entity=dev)])
    assert authorization.paired_pin_hashes(None, SimpleNamespace(id='dv_1')) == ['H']
    assert seen['kw'] == {'principal_id': 'pr_1'}


def test_blank_fillers_are_spelled_as_escapes_in_the_source():
    src = Path(__file__).parents[1] / 'archeus' / 'core' / 'application' / 'conversation.py'
    line = next(x for x in src.read_text(encoding='utf-8').splitlines()
                if x.startswith('_BLANK_FILLERS'))
    assert line.isascii(), line


def test_action_refuses_a_mapping_for_argv():
    with pytest.raises(ValueError):
        Action(action_class='read', target='t', argv={'a': 1})


def test_action_refuses_a_set_for_paths():
    with pytest.raises(ValueError):
        Action(action_class='read', target='t', paths={'b', 'a'})


def test_digest_keeps_the_event_at_the_floor_when_the_cursor_is_behind_it(monkeypatch):
    events = {s: SimpleNamespace(seq=s, type='task.updated', payload={},
                                 subject=SimpleNamespace(kind='task', id='t%d' % s),
                                 project=None) for s in range(5, 10)}
    monkeypatch.setattr(outbox, 'head', lambda conn: 9)
    monkeypatch.setattr(outbox, 'floor', lambda conn: 5)
    monkeypatch.setattr(outbox, 'decode', lambda r: events[r['seq']])
    monkeypatch.setattr(digest, '_mission_of', lambda conn, kind, eid: None)
    monkeypatch.setattr(digest, '_headline', lambda conn, kind, eid, evs, drift: 'progressed')
    conn = SimpleNamespace(execute=lambda sql, p: [{'seq': s} for s in events if p[0] <= s <= p[1]])
    out = digest.digest(conn, since=2)
    assert out['truncated'] is True
    assert sorted(g['first_seq'] for g in out['groups']) == [5, 6, 7, 8, 9]


def test_iso_refuses_an_epoch_outside_the_instant_range():
    with pytest.raises(ValueError):
        resources._iso(2e11)


def test_a_feed_value_that_is_not_seconds_does_not_fail_the_read(monkeypatch):
    account = SimpleNamespace(id='a1', harness_id='h1', home_ref=None, label='L',
                              auth_kind='oauth', health='ok')
    fields = dict.fromkeys(resources.POLICY_FIELDS) | {
        'account_id': 'a1', 'budgets': None, 'project_allow': [], 'project_deny': []}
    policy = SimpleNamespace(**fields)

    def where(conn, cls, **kw):
        if cls is resources.entities.Account:
            return [SimpleNamespace(entity=account)]
        return [SimpleNamespace(entity=policy)]

    class Feed:
        def read(self, ref):
            return {'observed_at': 1.7e12, 'windows': {'5h': 10}, 'source': 'feed'}

    monkeypatch.setattr(resources.rows, 'where', where)
    monkeypatch.setattr(resources, 'latest_usage', lambda conn, account_id: None)
    monkeypatch.setattr(resources, 'ledger_totals', lambda *a, **k: None)
    out, readings = resources._registered(None, {'h1'}, Feed(), 1_700_000_000.0)
    assert out[0]['usage'] is None
    assert readings == {}
