"""R52 hunt probes for archeus/core/application/sessions.py: a request id that was
already used answers "duplicate" whatever the new call asks for, so a second call
with other arguments gets the first call's answer and nothing says so. The writer's
idempotency key refuses a key reused with another body; the request id inside the
use case does not."""

import pytest

from archeus.core.domain import entities
from archeus.infra.db import Database
from v1.integration.test_sessions import x  # noqa: F401  (the sessions rig fixture)


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.mark.xfail(strict=True, reason='resume answers a reused request id as duplicate '
                                       'even when the model differs from the one it used')
def test_a_resume_reusing_a_request_id_with_another_model_is_refused(x):
    s = x.session()
    x.sessions.resume(x.user, session_id=s['id'], request_id='r1')
    with pytest.raises(ValueError):
        x.sessions.resume(x.user, session_id=s['id'], request_id='r1', model='fake-large')
    assert x.s(s['id']).model == 'fake-model'


@pytest.mark.xfail(strict=True, reason='hand-off answers a reused request id with the first '
                                       'target even when the harness differs')
def test_b_handoff_reusing_a_request_id_for_another_harness_is_refused(x):
    s = x.session()
    first = x.sessions.handoff(x.user, source_session_id=s['id'], request_id='h1',
                               harness_id='fake_b')
    with pytest.raises(ValueError):
        x.sessions.handoff(x.user, source_session_id=s['id'], request_id='h1',
                           harness_id='fake_a')
    assert len(x.all(entities.Session)) == 2 and first['harness_id'] == 'fake_b'


@pytest.mark.xfail(strict=True, reason='retry moves a mission criterion verification of a '
                                       'cancelled mission to RUNNING, which only a boot sweep settles')
def test_c_retry_of_a_mission_criterion_on_a_cancelled_mission_is_refused(db):
    from archeus.core.application import verification as V
    from archeus.core.domain.values import Ref
    from v1.unit import test_gaps_core_application_verification as G
    actor = G.who('system')
    w = G._seed(db, actor, mission={'state': 'CANCELLED'})
    vid = G._verification(db, actor, w, subject=Ref('mission', w['mid']), execution_id=None,
                          state='ERROR', criterion=0, revision=G.HEAD, errors=1, error='x')
    with pytest.raises(V.Refused):
        G._do(db, V.retry, actor=actor, verification_id=vid)
    assert G._row(db, entities.Verification, vid).state == 'ERROR'
