"""fyq1625 (triage T-2774 rows 3, 4, 9, 10): the automation simulate and the candidate scan.

Row 3: simulate logged a refused trigger once and marked it logged, so the candidate scan
       for the same automation stayed silent. simulate reports the refusal in its reply.
Row 4: simulate's schedule branch called every_s on the stored trigger unguarded; a bad
       `every` raised. It answers with a refusal instead.
Row 9: the refused branch answered examined 0 with nothing saying why.
Row 10: the candidate scan validated every enabled automation's trigger before the cheap
        type test; only the automations whose type is the event's are validated now.
"""

import logging
from types import SimpleNamespace

from archeus.core.application import automations as A
from archeus.core.automation import matcher as M

AUTO = 'automation-1'
MODEL_ADDED = 'repository.model_added'


def _auto(trigger, **kw):
    base = {'id': AUTO, 'workspace_id': 'w', 'project_id': None, 'trigger': trigger}
    base.update(kw)
    return base


def test_simulate_answers_a_schedule_with_a_bad_every_instead_of_raising(monkeypatch):
    monkeypatch.setattr(A, 'get_automation', lambda *a, **k: _auto({'kind': 'schedule',
                                                                    'every': 'soon'}))
    out = A.simulate(None, AUTO, now='2026-12-01T00:00:00.000Z', days=30)
    assert out['scheduled'] == 0
    assert out['refused']


def test_simulate_says_why_a_refused_event_trigger_matched_nothing(monkeypatch):
    bad = {'kind': 'event', 'type': 'no.such.type', 'where': {}}
    monkeypatch.setattr(A, 'get_automation', lambda *a, **k: _auto(bad))
    out = A.simulate(None, AUTO, now='2026-12-01T00:00:00.000Z', days=30)
    assert out['examined'] == 0 and out['matched'] == []
    assert 'no.such.type' in out['refused']


def _refused_for_the_type():
    # the type is the event's, so the candidate scan reaches the trigger; the where value
    # is a list, which validate_trigger refuses
    return {'kind': 'event', 'type': MODEL_ADDED, 'where': {'x': [1]}}


def test_simulate_refusal_is_not_logged_and_does_not_silence_the_candidate_scan(
        monkeypatch, caplog):
    bad = _refused_for_the_type()
    monkeypatch.setattr(A, 'get_automation', lambda *a, **k: _auto(bad))
    monkeypatch.setattr(A, '_REFUSED_LOGGED', set())
    caplog.set_level(logging.WARNING, logger='archeus.core')
    A.simulate(None, AUTO, now='2026-12-01T00:00:00.000Z', days=30)
    assert not [r for r in caplog.records if 'refused at match time' in r.getMessage()]
    stored = _auto(_refused_for_the_type(), armed_seq=-1, project_id=None, workspace_id='w')
    monkeypatch.setattr(A, 'enabled', lambda conn: [SimpleNamespace(**stored)])
    A.candidates(None, SimpleNamespace(type=MODEL_ADDED, seq=5, payload={}))
    assert [r for r in caplog.records if 'refused at match time' in r.getMessage()]


def test_candidate_scan_validates_only_the_triggers_of_the_event_type(monkeypatch):
    calls = []
    real = M.validate_trigger

    def counting(trigger, types):
        calls.append(trigger)
        return real(trigger, types)
    monkeypatch.setattr(M, 'validate_trigger', counting)
    other = {'kind': 'event', 'type': 'repository.model_added', 'where': {}}
    autos = [SimpleNamespace(id='a%d' % i, armed_seq=-1, trigger=other, workspace_id='w',
                             project_id=None) for i in range(3)]
    autos.append(SimpleNamespace(id='x', armed_seq=-1, workspace_id='w', project_id=None,
                                 trigger={'kind': 'schedule', 'every': '1h'}))
    monkeypatch.setattr(A, 'enabled', lambda conn: autos)
    e = SimpleNamespace(type='mission.state_changed', seq=9, payload={}, subject=None)
    assert A.candidates(None, e) == []
    assert calls == []
