"""R52 probes for the Qwen T-2212 review, graph reverse edge (archeus/core/application/graph.py
_holders, the task branch at line 239). The forward edge reads depends_on through the
tuple-or-string guard at line 162; the reverse read must agree with it.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import graph as G


def _task(key, depends_on, plan_id='p1'):
    return SimpleNamespace(id='task_' + key, entity=SimpleNamespace(
        key=key, plan_id=plan_id, depends_on=depends_on))


def _holders_of(monkeypatch, me, siblings):
    def where(conn, cls, **kw):
        if cls is G.E.Task:
            return siblings
        return []

    monkeypatch.setattr(G.rows, 'get', lambda conn, cls, i: me)
    monkeypatch.setattr(G.rows, 'where', where)
    return G._holders(object(), 'task', me.id)


def test_a_task_listed_in_depends_on_is_a_holder(monkeypatch):
    me = _task('t1', ())
    sib = _task('t9', ('t1',))
    got = _holders_of(monkeypatch, me, [me, sib])
    assert any(r is sib for _k, r in got)


@pytest.mark.xfail(strict=True, reason='graph.py:239 _holders tests me.key in depends_on; a legacy '
                   'string depends_on makes that a substring test, so key t1 matches a sibling '
                   'depending on t10 (T-2212 F1)')
def test_a_string_depends_on_that_only_contains_the_key_is_not_a_holder(monkeypatch):
    me = _task('t1', ())
    sib = _task('t9', 't10')
    got = _holders_of(monkeypatch, me, [me, sib])
    assert all(r is not sib for _k, r in got)
