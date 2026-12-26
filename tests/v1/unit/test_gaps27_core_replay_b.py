"""T-2165 (P20 probe) for `archeus/core/application/replay.py`: a read-only sweep for
wrong replay order, dropped or double-applied events, crashes on real logs, and state
that diverges from the live path. Result: no confirmed defect reachable by a real
caller, so there are no xfails. Pins below cover settlement attribution for the two
machines the existing unit files never settle by a named actor.

  test_a_user_device_rejecting_a_candidate_settles_the_knowledge_item_as_device  (line 39)
  test_a_system_retire_of_an_execution_node_settles_as_core                      (line 50)

Fake conn only (one `execute` returning a canned row), plain namespaces, no
database, clock, subprocess, socket or filesystem. Probes checked and found correct
(already pinned elsewhere, not repeated): newest-seq event judged
(test_gaps_core_application_replay.py), payload that is not an object refused
(test_gaps27_app_replay_trace_b.py), LOST execution unsettled by a non-settling
event (test_gaps3_core_application_replay.py), settlement edges and their categories
agree with states.py, empty event log answers UNKNOWN (tests/v1/integration/test_replay.py).
"""

import json
from types import SimpleNamespace

from archeus.core.application import replay
from archeus.core.domain import ids


class _Conn:
    def __init__(self, row):
        self.row = row

    def execute(self, sql, args):
        return SimpleNamespace(fetchone=lambda: self.row)


def _event(payload, actor_kind, seq=11):
    return {'payload': json.dumps(payload), 'actor_kind': actor_kind,
            'actor_id': ids.new_id('principal'), 'seq': seq}


def test_a_user_device_rejecting_a_candidate_settles_the_knowledge_item_as_device():
    # replay.py:120-126: 'reject' is a settlement trigger for knowledge_item, so a
    # device rejecting a CANDIDATE is the settling actor (settled_by 'device').
    entity = SimpleNamespace(id=ids.new_id('knowledge_item'))
    row = _event({'from': 'CANDIDATE', 'to': 'RETRACTED', 'trigger': 'reject'}, 'user_device')
    rec = replay._record(_Conn(row), entity, 'knowledge_item', 'RETRACTED', None)
    assert (rec['answer'], rec['reason']) == ('RECONCILED', 'recorded_settlement_edge')
    assert (rec['settled_by'], rec['settlement_reason'], rec['settlement_seq']) == (
        'device', 'event_actor', 11)


def test_a_system_retire_of_an_execution_node_settles_as_core():
    # replay.py:120-126 with machine 'execution_node' (_SETTLEMENT 'retire'): the
    # OFFLINE -> RETIRED edge by the system principal settles as core, not device.
    entity = SimpleNamespace(id=ids.new_id('execution_node'))
    row = _event({'from': 'OFFLINE', 'to': 'RETIRED', 'trigger': 'retire'}, 'system')
    rec = replay._record(_Conn(row), entity, 'execution_node', 'RETIRED', None)
    assert (rec['answer'], rec['reason']) == ('RECONCILED', 'recorded_settlement_edge')
    assert (rec['settled_by'], rec['settlement_reason'], rec['settlement_seq']) == (
        'core', 'event_actor', 11)
