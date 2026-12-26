"""T-1528: the decision scrub and the route-decision reads of `archeus/core/application/queries.py`
(_public_decision, get_route_decision, route_decisions; lines 240-300).

Every row read is faked on `queries.rows`, and `queries.view` is replaced by a plain copy of the
row's data, so the probes assert what the scrub removes and keeps and nothing about entity
serialisation. Homes come from the real `archeus.core.homes.Homes` over one fixed path. No
database, no clock, no filesystem.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import queries
from archeus.core.domain import entities
from archeus.core.homes import REPLACEMENT, Homes
from archeus.infra.db.writer import NotFound

HOME = 'C:/T1528/Work-Claude'
ACCOUNT_KEY = 'h:' + HOME.lower()


def _homes():
    return Homes([HOME], shorts=lambda path: [])


def _row(data, subject='task-1', source=None):
    entity = SimpleNamespace(subject=SimpleNamespace(id=subject),
                             source=None if source is None else SimpleNamespace(id=source))
    return SimpleNamespace(entity=entity, data=data)


@pytest.fixture
def db(monkeypatch):
    state = SimpleNamespace(decisions={}, usage=[], calls=[])

    def get(conn, cls, row_id):
        if cls is entities.RouteDecision:
            row = state.decisions.get(row_id)
            return None if row is None else row
        return None

    def where(conn, cls, **kw):
        state.calls.append((cls, kw))
        pool = state.usage if cls is entities.UsageLedger else list(state.decisions.values())
        return [r for r in pool if all(r.data.get(k) == v for k, v in kw.items())]

    monkeypatch.setattr(queries.rows, 'get', get)
    monkeypatch.setattr(queries.rows, 'where', where)
    monkeypatch.setattr(queries.rows, 'listed', where)
    monkeypatch.setattr(queries, 'view', lambda r: dict(r.data))
    return state


def test_snapshot_accounts_lose_home_fields_and_ref(db):
    decision = {'input_snapshot': {'accounts': [
        {'name': 'a', 'home_ref': HOME, 'home_key': ACCOUNT_KEY, 'ref': 'r', 'label': 'work'}]},
        'candidates': []}
    out = queries._public_decision(decision, _homes())
    assert out['input_snapshot']['accounts'] == [{'name': 'a', 'label': 'work'}]
    empty = queries._public_decision({'input_snapshot': {'accounts': None}}, _homes())
    assert empty['input_snapshot'] == {'accounts': []}
    untouched = queries._public_decision({'input_snapshot': {'other': 1}}, _homes())
    assert untouched['input_snapshot'] == {'other': 1}


def test_input_snapshot_none_stays_none(db):
    out = queries._public_decision({'input_snapshot': None}, _homes())
    assert out['input_snapshot'] is None


def test_candidates_lose_account_ref_and_none_becomes_empty(db):
    decision = {'candidates': [{'harness': 'h', 'account_ref': 'acc'}]}
    assert queries._public_decision(decision, _homes())['candidates'] == [{'harness': 'h'}]
    assert queries._public_decision({'candidates': None}, _homes())['candidates'] == []


def test_top_level_account_ref_removed_other_keys_kept(db):
    out = queries._public_decision({'account_ref': 'acc', 'purpose': 'route', 'candidates': []},
                                   _homes())
    assert 'account_ref' not in out
    assert out['purpose'] == 'route'


def test_system_path_scrubbed_and_authored_text_kept(db):
    decision = {
        'input_snapshot': {'accounts': [{'label': 'Use ' + HOME,
                                         'policy': {'project_allow': [HOME + '/proj']}}]},
        'candidates': [{'label': 'Use ' + HOME}],
        'outcome': {'note': 'ran in ' + HOME + '/proj'},
    }
    out = queries._public_decision(decision, _homes())
    assert out['outcome']['note'] == 'ran in ' + REPLACEMENT + '/proj'
    assert out['input_snapshot']['accounts'][0]['label'] == 'Use ' + HOME
    assert out['input_snapshot']['accounts'][0]['policy']['project_allow'] == [HOME + '/proj']
    assert out['candidates'][0]['label'] == 'Use ' + HOME


def test_usage_rows_lose_account_ref(db):
    db.decisions['rd1'] = _row({'id': 'rd1', 'account_ref': 'acc', 'purpose': 'route'})
    db.usage.append(_row({'route_decision_id': 'rd1', 'account_ref': 'acc', 'tokens': 7}))
    out = queries.get_route_decision(None, 'rd1', homes=_homes())
    assert out['usage'] == [{'route_decision_id': 'rd1', 'tokens': 7}]
    assert 'account_ref' not in out


def test_missing_route_decision_raises_not_found(db):
    with pytest.raises(NotFound):
        queries.get_route_decision(None, 'missing', homes=_homes())


def test_source_filter_matches_subject_or_source_and_tolerates_none_source(db):
    db.decisions['by_subject'] = _row({'id': 'by_subject'}, subject='s1')
    db.decisions['by_source'] = _row({'id': 'by_source'}, subject='s9', source='s1')
    db.decisions['neither'] = _row({'id': 'neither'}, subject='s9')
    db.decisions['no_source'] = _row({'id': 'no_source'}, subject='s9', source=None)
    got = queries.route_decisions(None, 's1', homes=_homes())
    assert [d['id'] for d in got] == ['by_subject', 'by_source']


def test_purpose_none_gives_no_filter_and_string_filters_with_eq(db):
    db.decisions['a'] = _row({'id': 'a', 'purpose': 'route'})
    db.decisions['b'] = _row({'id': 'b', 'purpose': 'other'})
    queries.route_decisions(None, homes=_homes())
    assert db.calls[-1] == (entities.RouteDecision, {})
    got = queries.route_decisions(None, purpose='route', homes=_homes())
    assert db.calls[-1] == (entities.RouteDecision, {'purpose': 'route'})
    assert [d['id'] for d in got] == ['a']


def test_homes_resolved_once_per_call_not_per_row(db):
    for i in range(3):
        db.decisions['d%d' % i] = _row({'id': 'd%d' % i})
    built = []

    def lazy():
        built.append(1)
        return _homes()

    got = queries.route_decisions(None, homes=lazy)
    assert len(got) == 3
    assert built == [1]
