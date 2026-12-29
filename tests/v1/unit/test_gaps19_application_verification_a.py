"""T-1618: the uncovered branches of archeus/core/application/verification.py (hold,
the Decisions facade and decide), lines 373-441.

test_gaps_core_application_verification.py already drives decide over a real database:
the system principal refused, the bad decision value, a row not awaiting a human, the
criteria rewrite and decided_by, the resume only when the last waiting row is decided,
and the block of an executing mission by hold. This file adds what it does not: the
facade's own refusals and delegation, the facade's review that is always the user's,
and the event hold writes when the mission is not executing (the from and to states of
the verification event are the same). The store is not used: the transaction is a
recorder and the missions a fake, so nothing here reads a database or a process.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import verification as V
from archeus.core.domain import ids
from archeus.core.domain.values import Ref


class Missions:
    def __init__(self):
        self.calls = []

    def fire(self, tx, *, actor, mission_id, trigger, reason, expected_version=None):
        self.calls.append((trigger, mission_id))


class Tx:
    def __init__(self):
        self.updates = []
        self.events = []

    def update(self, cls, eid, fields, actor=None):
        self.updates.append((cls.__name__, eid, fields))

    def append(self, event):
        self.events.append(event)
        return event


def test_the_facade_refuses_a_non_device_and_a_bad_decision_before_it_reads_anything():
    facade = V.Decisions(object())
    with pytest.raises(V.Refused, match='only a user device'):
        facade.decide(None, actor=Ref('system', ids.new_id('principal')),
                      verification_id='vf_1', decision='accept')
    with pytest.raises(ValueError, match='accept or reject'):
        facade.decide(None, actor=Ref('user_device', ids.new_id('principal')),
                      verification_id='vf_1', decision='maybe')


def test_the_facade_decide_hands_its_missions_and_arguments_to_decide(monkeypatch):
    seen = {}

    def fake(tx, **kw):
        seen.update(kw, tx=tx)
        return 'decided'

    monkeypatch.setattr(V, 'decide', fake)
    ms, actor = object(), Ref('user_device', ids.new_id('principal'))
    assert V.Decisions(ms).decide('TX', actor=actor, verification_id='vf_1',
                                  decision='reject', note='no') == 'decided'
    assert seen == {'tx': 'TX', 'actor': actor, 'missions': ms, 'verification_id': 'vf_1',
                    'decision': 'reject', 'note': 'no'}


def test_the_facade_review_is_always_the_users_and_takes_plain_lists(monkeypatch):
    seen = {}

    def fake(tx, **kw):
        seen.update(kw)
        return 'reviewed'

    monkeypatch.setattr(V, 'record_review', fake)
    ms, actor = object(), Ref('user_device', ids.new_id('principal'))
    assert V.Decisions(ms).review('TX', actor=actor, mission_id='mi_1', verdict='accept',
                                  note='', requirements_met=('r1',),
                                  requirements_missing=None) == 'reviewed'
    assert seen['reviewer'] == 'user' and seen['user'] is True
    assert seen['summary'] == '' and seen['missions'] is ms and seen['actor'] is actor
    assert seen['requirements_met'] == ['r1'] and seen['requirements_missing'] == []


def test_a_hold_on_an_executing_mission_blocks_it_and_records_a_same_state_event():
    tx, ms = Tx(), Missions()
    m = SimpleNamespace(id='mi_1', state='EXECUTING', workspace_id=ids.GLOBAL_WORKSPACE,
                        project_id=None)
    vid = ids.new_id('verification')
    row = SimpleNamespace(entity=SimpleNamespace(id=vid, state='AWAITING_HUMAN'))
    actor = Ref('system', ids.new_id('principal'))
    out = V._hold(tx, actor, ms, m, row, 'verification could not run: boom')
    assert out == {'verification_id': vid, 'held': True}
    assert tx.updates == [('Verification', vid, {'holds_mission': True})]
    (ev,) = tx.events
    assert ev.type == 'verification.state_changed'
    assert ev.payload['from'] == ev.payload['to'] == 'AWAITING_HUMAN'
    assert ev.payload['holds_mission'] is True
    assert ms.calls == [('block', 'mi_1')]


def test_a_hold_on_a_verifying_mission_records_the_event_and_fires_nothing():
    tx, ms = Tx(), Missions()
    m = SimpleNamespace(id='mi_2', state='VERIFYING', workspace_id=ids.GLOBAL_WORKSPACE,
                        project_id=None)
    row = SimpleNamespace(entity=SimpleNamespace(id=ids.new_id('verification'), state='AWAITING_HUMAN'))
    V._hold(tx, Ref('system', ids.new_id('principal')), ms, m, row, 'withheld')
    assert len(tx.events) == 1 and ms.calls == []
