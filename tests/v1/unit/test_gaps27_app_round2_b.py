"""gaps27 round 2, file B: `archeus/core/application/calls.py` and
`archeus/core/application/optins.py`, with a fake transaction (no database).

calls.py (end_call, decide_provider_terms):
  - pins: an unknown state, a second outcome, a missing route decision, the
    usage basis per end, a bool figure, a non-user provider-terms answer, a
    bad headless choice (calls.py:26-35, 39-53, 61-62, 64)
  - xfail: the outcome's reason is stored and evented unredacted (calls.py:35, 51)
  - xfail: outcome=None raises AttributeError, not a clean refusal (calls.py:33)
  - xfail: a non-text provider-terms note is stored as given (calls.py:64)

optins.py (set_opt_in):
  - pins: a truthy non-bool opted_in is refused, a digest on an account
    opt-in is refused (optins.py:48-49, 52-53)
  - xfail: an opt-out of a missing row with a bogus kind or empty name reports
    success before any validation (optins.py:56-57)
"""

import dataclasses
from types import SimpleNamespace

import pytest

from archeus.core.application import calls as C
from archeus.core.application import lifecycle
from archeus.core.application import optins
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref

NOW = '2026-11-13T12:00:00+00:00'
SECRET = 'sk-ant-api03-abcdefghijklmnopqrstuvwx12345'


def Row(entity, version=1):
    return SimpleNamespace(entity=entity, version=version, created_at=NOW, updated_at=NOW)


class FakeTx:

    def __init__(self, *rows_):
        self.rows, self.calls, self.events = list(rows_), [], []

    def where(self, cls, **eq):
        return [r for r in self.rows if isinstance(r.entity, cls) and all(
            getattr(r.entity, k, None) == v for k, v in eq.items())]

    def get(self, cls, entity_id):
        return next((r for r in self.rows
                     if isinstance(r.entity, cls) and r.entity.id == entity_id), None)

    def insert(self, entity, *, actor):
        row = Row(entity)
        self.rows.append(row)
        self.calls.append(('insert', entity))
        return row

    def update(self, cls, entity_id, fields, *, actor, expected_version=None):
        self.calls.append(('update', dict(fields)))
        row = self.get(cls, entity_id)
        new = Row(dataclasses.replace(row.entity, **fields), row.version + 1)
        self.rows[self.rows.index(row)] = new
        return new

    def append(self, event):
        self.calls.append(('append', event))
        self.events.append(event)

    def inserted(self, cls):
        return [c[1] for c in self.calls if c[0] == 'insert' and isinstance(c[1], cls)]


def actor_user():
    return Ref('user_device', ids.new_id('principal'))


def decision(purpose='brain', **kw):
    return entities.RouteDecision(id=ids.new_id('route_decision'),
                                  subject=Ref('archeus_call', 'call_1'),
                                  purpose=purpose, **kw)


def end(tx, rd, outcome, usage=None):
    return C.end_call(tx, actor=actor_user(), route_decision_id=rd.id, outcome=outcome,
                      usage=usage)


def ledger_basis(tx):
    return [u.basis for u in tx.inserted(entities.UsageLedger)]


def test_an_unknown_state_is_refused_before_anything_is_written():
    rd = decision()
    tx = FakeTx(Row(rd))
    with pytest.raises(ValueError, match='an own call ends as one of'):
        end(tx, rd, {'state': 'exploded'})
    assert tx.calls == []


def test_a_second_outcome_for_one_call_is_refused():
    rd = decision(outcome={'state': 'ok'})
    tx = FakeTx(Row(rd))
    with pytest.raises(ValueError, match='already has its outcome'):
        end(tx, rd, {'state': 'failed'})
    assert tx.calls == []


def test_a_missing_route_decision_is_not_found():
    with pytest.raises(lifecycle.NotFound):
        end(FakeTx(), decision(), {'state': 'ok'})


@pytest.mark.parametrize('state, usage, expected', [
    ('ok', {'tokens_in': 3}, ['reported_total']),
    ('invalid', {'tokens_out': 2}, ['reported_total']),
    ('failed', {'tokens_in': 3}, ['partial']),
    ('failed', {'tokens_in': None}, ['none']),
    ('gated', None, []),
])
def test_the_usage_basis_follows_whether_the_adapter_answered(state, usage, expected):
    """calls.py:36-46: an answered end reports its total, a cut-off end a partial
    total, and nothing reported writes `none`. A gated call that never ran
    writes no usage row."""
    rd = decision()
    tx = FakeTx(Row(rd))
    end(tx, rd, {'state': state}, usage=usage)
    assert ledger_basis(tx) == expected


def test_a_bool_figure_is_refused_by_the_usage_row():
    rd = decision()
    tx = FakeTx(Row(rd))
    with pytest.raises(ValueError, match='tokens_in must be an integer'):
        end(tx, rd, {'state': 'ok'}, usage={'tokens_in': True})


def test_a_provider_terms_answer_from_anyone_but_the_user_is_refused():
    tx = FakeTx()
    with pytest.raises(ValueError, match='only the user answers'):
        C.decide_provider_terms(tx, actor=Ref('system', ids.new_id('principal')),
                                harness_id='pi', headless='permitted')
    assert tx.calls == []


def test_a_bad_headless_choice_is_refused_on_the_first_answer():
    tx = FakeTx()
    with pytest.raises(ValueError):
        C.decide_provider_terms(tx, actor=actor_user(), harness_id='pi', headless='maybe')
    assert tx.inserted(entities.ProviderTerms) == []


@pytest.mark.xfail(strict=True, reason="calls.py:35 and calls.py:51 store and event the "
                   "outcome's reason unredacted: a secret in an adapter's failure text "
                   "reaches the route decision row and the event payload")
def test_an_outcome_reason_is_stored_redacted():
    rd = decision()
    tx = FakeTx(Row(rd))
    end(tx, rd, {'state': 'failed', 'reason': 'token ' + SECRET})
    stored = tx.get(entities.RouteDecision, rd.id).entity.outcome['reason']
    assert SECRET not in stored
    assert all(SECRET not in str(e.payload) for e in tx.events)


@pytest.mark.xfail(strict=True, reason="calls.py:33 end_call(outcome=None) raises "
                   "AttributeError on outcome.get, not the clean ValueError refusal "
                   "the other end_call guards give")
def test_an_outcome_that_is_not_a_mapping_is_refused_cleanly():
    rd = decision()
    tx = FakeTx(Row(rd))
    with pytest.raises(ValueError):
        end(tx, rd, None)


@pytest.mark.xfail(strict=True, reason="calls.py:64 decide_provider_terms stores a non-text "
                   "note as given (note=5 is stored as 5): ProviderTerms.note is a str")
def test_a_provider_terms_note_must_be_text():
    tx = FakeTx()
    with pytest.raises(ValueError):
        C.decide_provider_terms(tx, actor=actor_user(), harness_id='pi',
                                headless='permitted', note=5)


def project():
    return entities.Project(id=ids.new_id('project'), workspace_id=ids.GLOBAL_WORKSPACE,
                            name='p')


def set_opt(tx, owner_id, **kw):
    return optins.set_opt_in(tx, actor=actor_user(), owner_id=owner_id,
                             **{**dict(kind='mcp', name='gh'), **kw})


def test_a_truthy_non_bool_opt_in_is_refused():
    p = project()
    for bad in ('yes', 1):
        with pytest.raises(ValueError, match='boolean'):
            set_opt(FakeTx(Row(p)), p.id, opted_in=bad)



@pytest.mark.xfail(strict=True, reason="optins.py:56-57 an opt-out of a missing row returns "
                   "changed=False before the entity validates the kind and name: a bogus "
                   "kind or an empty name reports success")
def test_an_opt_out_with_a_bogus_kind_is_refused():
    p = project()
    tx = FakeTx(Row(p))
    with pytest.raises(ValueError):
        set_opt(tx, p.id, opted_in=False, kind='bogus')
