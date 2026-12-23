"""fyq1741 (owner Q449): the objections are checked only by a resource that neither did the work
nor wrote the review; with none free no check is made and every objection is kept."""

import pytest

from archeus.core.domain import entities
from archeus.core.verification import worker
from archeus.harnesses.fake import FakeCaller
from test_fyq1712_rows import OBJECTIONS, RESULT, _no
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration import test_verification as TV
from v1.judge import support
from v1.judge.client import InProcessClient
from v1.judge.conftest import recorded_brain
from v1.judge.support import Rig


@pytest.fixture
def reviewed(archeus_home, monkeypatch):
    cores = []

    def run(*others):
        brain = recorded_brain()
        replies = [{'parsed': OBJECTIONS}, {'parsed': {'objections': [_no(1), _no(2)]}}]
        queue = list(replies)
        callers = [brain] + [FakeCaller(i, replies={'review': []}) for i in others]
        for caller in callers:
            def call(spec, real=caller.call, caller=caller):
                if spec.purpose == 'review':
                    caller._replies['review'] = [queue.pop(0) if len(queue) > 1 else queue[0]]
                return real(spec)
            caller.call = call
        c = InProcessClient(archeus_home, callers=callers, real_verification=True)
        cores.append(c)
        monkeypatch.setattr(support, 'idle', c._idle)
        _repo, mid = TV._mission(c, Rig(c), steps=[TV._write(TV.FIX), RESULT])
        TV.pump(c, lambda: TV._state(c, mid) == 'REVIEWING')
        c._verify._review(mid)
        with c._core().read() as conn:
            made = [r.entity for r in worker.rows.where(conn, entities.RouteDecision,
                                                        purpose='review')]
        return c, mid, made
    yield run
    for c in cores:
        c.close()


def test_the_check_runs_on_another_resource_and_is_recorded(reviewed):
    c, mid, made = reviewed('other', 'third')
    (r,) = c.reviews(mid)
    ran = [rd for rd in made if rd.outcome['state'] == 'ok']
    review, check = ran
    assert check.account_ref != review.account_ref
    assert review.account_ref in check.requirements['forbidden']['accounts']
    assert r['reviewer_resource']['check']['account'] == check.account_ref
    assert len(r['dropped']) == 2 and TV._state(c, mid) == 'REVIEWING'


def test_with_no_other_resource_every_objection_is_kept(reviewed):
    c, mid, made = reviewed()
    (r,) = c.reviews(mid)
    assert (r['requirements_missing'], r['regressions'], r['dropped']) == (
        ('no tests',), ('add is broken',), ())
    assert 'check' not in r['reviewer_resource']
    assert [rd.outcome['state'] for rd in made].count('ok') == 1
    assert TV._state(c, mid) == 'REPLANNING'
