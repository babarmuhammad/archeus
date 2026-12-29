"""T-1554: gap probes for archeus/core/application/conversation.py's status line and the
bare and targeted `why` answer (880-940). The status and live reads, the explanation and
the transaction are faked; nothing touches a database.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import conversation as C
from archeus.core.application import live
from archeus.core.world import status as WS


class _Tx:
    def __init__(self, missions=(), executions=(), routes=()):
        self.conn = None
        self.store = {'Mission': {m.id: m for m in missions},
                      'Execution': {e.id: e for e in executions}}
        self.routes = list(routes)

    def get(self, kind, id_):
        if kind.__name__ == 'RouteDecision':
            found = next((r for r in self.routes if r.id == id_), None)
        else:
            found = self.store.get(kind.__name__, {}).get(id_)
        return None if found is None else SimpleNamespace(entity=found)

    def where(self, kind, source_id=None):
        return [SimpleNamespace(entity=r) for r in self.routes
                if source_id is None or (r.source is not None and r.source.id == source_id)]


def _mission(id_, state='EXECUTING', title='M', objective='', origin='conversation'):
    return SimpleNamespace(id=id_, title=title, objective=objective, origin=origin, state=state)


def _status(monkeypatch, missions=(), projects=(), drift=(), work=()):
    briefs = [{'id': m.id, 'title': m.title, 'state': m.state} for m in missions]
    monkeypatch.setattr(WS, 'status', lambda conn, project_id=None, homes=None: {
        'projects': list(projects), 'missions': briefs, 'drift': list(drift)})
    monkeypatch.setattr(live, 'live_work', lambda conn, project_id=None, homes=None, now=None:
                        list(work))
    return C._status(_Tx(), None)


def _item(id_, kind='execution', state='RUNNING'):
    return {'kind': kind, 'id': id_, 'purpose': 'plan', 'account_id': 'acc', 'harness_id': 'h',
            'task_key': 'k', 'attempt': 1, 'state': state,
            'context': {'quality': 'high', 'remaining': None}}


def test_said_falls_back_to_the_state_word():
    """conversation.py:882-884: a (machine, state) with a label gets the label; one without
    gets the raw state, and so does an unknown machine."""
    assert C._said('mission', 'EXECUTING') == 'Executing'
    assert C._said('mission', 'NO_SUCH') == 'NO_SUCH'
    assert C._said('no_machine', 'X') == 'X'


def test_status_counts_and_empty_text(monkeypatch):
    """conversation.py:887-895: terminal missions are not open; with none open the text has
    no colon, the drift count is len(st['drift'])."""
    text, links = _status(monkeypatch, missions=[_mission('M1', 'COMPLETED')],
                          projects=[1, 2], drift=[1])
    assert text == '2 project(s), 0 open mission(s), 1 drift finding(s).'
    assert links == []


def test_status_names_at_most_ten_missions(monkeypatch):
    """conversation.py:893-894: at most ten live missions are named, joined by '; ', each
    with its state word; the count is not capped."""
    missions = [_mission('M%d' % i, title='T%d' % i) for i in range(12)]
    text, _ = _status(monkeypatch, missions=missions)
    names = '; '.join('T%d (Executing)' % i for i in range(10))
    assert text == '0 project(s), 12 open mission(s): %s, 0 drift finding(s).' % names


def test_status_mission_links_capped_at_ten(monkeypatch):
    """conversation.py:896: only the first ten live missions get a mission link."""
    missions = [_mission('M%d' % i) for i in range(12)]
    _, links = _status(monkeypatch, missions=missions)
    assert links == [{'ref': {'kind': 'mission', 'id': 'M%d' % i}} for i in range(10)]


@pytest.mark.parametrize('count,suffix', [(10, ''), (12, ' (+2 more)')])
def test_status_running_now_and_more_count(monkeypatch, count, suffix):
    """conversation.py:899-902: running work adds 'Running now: ...' with at most ten items;
    ' (+N more)' only when there are more than ten."""
    work = [_item('X%d' % i) for i in range(count)]
    text, _ = _status(monkeypatch, work=work)
    items = '; '.join('k attempt 1 (Running, context high)' for _ in range(10))
    assert text.endswith(' Running now: %s%s.' % (items, suffix))


def test_status_links_only_executions_of_running_work(monkeypatch):
    """conversation.py:903-904: an execution link is added only for work of kind 'execution'."""
    work = [_item('C1', kind='own_call'), _item('X1')]
    _, links = _status(monkeypatch, work=work)
    assert links == [{'ref': {'kind': 'execution', 'id': 'X1'}}]


def test_why_bare_unknown_mission():
    """conversation.py:921-922: a bare why for a mission that does not exist names the gap,
    with no decision."""
    assert C._why(_Tx(), {'kind': 'mission', 'id': 'M9'}, bare=True) == (
        'There is no mission M9.', None)


@pytest.mark.parametrize('origin,objective,title,want', [
    ('idea', '', 'T', 'This mission exists because it was made from one of your ideas: "T".'),
    ('api', 'O', 'T', 'This mission exists because it was created through the API: "O".')])
def test_why_bare_origin_phrase_and_objective_fallback(origin, objective, title, want):
    """conversation.py:924-925: the origin phrase comes from _ORIGIN; the objective is quoted,
    and the title stands in when there is none."""
    tx = _Tx(missions=[_mission('M1', origin=origin, objective=objective, title=title)])
    assert C._why(tx, {'kind': 'mission', 'id': 'M1'}, bare=True) == (want, None)


def test_why_execution_target(monkeypatch):
    """conversation.py:926-931: a missing execution gets a gap line; otherwise the text is
    live.explain and the id is the execution's route_decision_id."""
    monkeypatch.setattr(live, 'explain', lambda conn, e: 'explained %s' % e.id)
    tx = _Tx(executions=[SimpleNamespace(id='X1', route_decision_id='R7')])
    assert C._why(tx, {'kind': 'execution', 'id': 'X9'}) == ('There is no execution X9.', None)
    assert C._why(tx, {'kind': 'execution', 'id': 'X1'}) == ('explained X1', 'R7')


def test_why_route_lookup_by_id_or_source():
    """conversation.py:932-938: a route decision matches its own id or its source id; the
    last match wins; none gives the nothing-to-explain line with no id."""
    routes = [SimpleNamespace(id='R1', source=None, explanation='a', harness_id='h'),
              SimpleNamespace(id='R2', source=SimpleNamespace(id='T9'), explanation='b'),
              SimpleNamespace(id='R3', source=SimpleNamespace(id='T9'), explanation='c')]
    tx = _Tx(routes=routes)
    assert C._why(tx, {'kind': 'task', 'id': 'T9'}) == ('c', 'R3')
    assert C._why(tx, {'kind': 'task', 'id': 'R1'}) == ('a', 'R1')
    assert C._why(tx, {'kind': 'task', 'id': 'T0'}) == (
        'No resource was chosen for T0, so there is nothing to explain yet.', None)
