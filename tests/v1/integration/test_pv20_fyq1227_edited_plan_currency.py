"""P24 fyq1227 (owner Q90): an edited plan gets a fresh context package, so a knowledge item
the mission cites that changed after the plan does not make the edited plan stale."""

from archeus.core.application import knowledge as K
from archeus.core.domain import entities, ids
from archeus.infra.db import rows
from v1.integration.test_policy import Rig, task


def _global_item(r, title):
    def put(tx, *, actor):
        k = K.new_item(tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, project_id=None,
                       type='STANDARD', title=title, text='rule', origin='explicit',
                       source_kind='user')
        K.confirm(tx, actor=actor, knowledge_item_id=k.id)
        return k.id
    return r.do(put)


def _edit(r, plan_id):
    return r.do(r.work.edit_plan, who=r.user, plan_id=plan_id, tasks=[task('t1', 'deploy')])


def test_an_edited_plan_approves_after_a_cited_knowledge_item_changed(db):
    r = Rig(db)
    k = _global_item(r, 'Layering rule')
    mid = r.mission()
    r.propose(mid, task('t1', 'deploy'))
    v1 = r.one(entities.Plan, mission_id=mid)
    with db.read() as conn:
        pkg = rows.get(conn, entities.ContextPackage, v1.context_package_id).entity
    assert {'kind': 'knowledge_item', 'id': k} in [
        {'kind': it['ref']['kind'], 'id': it['ref']['id']} for it in pkg.items]
    r.do(lambda tx, *, actor: K.supersede(tx, actor=actor, knowledge_item_id=k,
                                          title='Layering rule, revised'))
    _edit(r, v1.id)
    v2 = [p for p in r.all(entities.Plan, mission_id=mid) if p.plan_version == 2][0]
    assert v2.context_package_id != v1.context_package_id
    out = r.decide(r.pending(mid))
    assert out['changed'] and out['state'] == 'APPROVED', out
    assert r.m(mid).state == 'APPROVED'


def test_an_edit_with_no_knowledge_change_still_approves(db):
    r = Rig(db)
    _global_item(r, 'Layering rule')
    mid = r.mission()
    r.propose(mid, task('t1', 'deploy'))
    v1 = r.one(entities.Plan, mission_id=mid)
    _edit(r, v1.id)
    out = r.decide(r.pending(mid))
    assert out['changed'] and out['state'] == 'APPROVED', out
