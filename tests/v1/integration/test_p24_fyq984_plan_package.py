"""P24 fyq984 (Codex execution6 #2): a plan a person edits carries a context package, never
an empty one. An execution takes its package from its plan, so a package left empty on the
edited version sends the execution back to the mission's package, which a replan may
have left stale. Owner Q90 (fyq1227): the edit builds a fresh package, it no longer inherits.
"""

from archeus.core.application import commands
from archeus.core.domain.values import Ref
from v1.integration.test_planning import ONE, Rig, fake, task


def test_an_edited_plan_carries_its_own_fresh_context_package(db, tmp_path):
    parent = tmp_path / 'repos'
    parent.mkdir()
    r = Rig(db, str(parent), [fake(ONE)])
    mid = r.mission()
    r.settle()
    (v1,) = r.plans(mid)
    assert v1.context_package_id is not None
    person = Ref('user_device', db.writer.execute(
        commands.register_principal, {'kind': 'user_device', 'scopes': ['approve']})['id'])
    db.writer.execute(r.work.edit_plan, {'actor': person, 'plan_id': v1.id,
                                         'tasks': [dict(task('a'), key='a')]})
    v2 = r.plans(mid)[-1]
    assert v2.plan_version == 2
    assert v2.context_package_id is not None
    assert v2.context_package_id != v1.context_package_id
