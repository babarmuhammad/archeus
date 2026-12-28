"""When Core does not run git in a project, the person reads the reason wherever the work
stops: the question about a task, and a merge-back that cannot go on."""

from archeus.node import local

from v1.integration.test_verification import (_FAKE_MERGE, _accepted, _node, _state, _t,  # noqa: F401
                                              _verifying, core)

SAID = 'Archeus did not run git here: the folder "sub" is the reason.'
Refused = getattr(local, 'GitRefused', OSError)


def refusing(*a, **k):
    raise Refused(SAID)


def test_the_first_look_at_a_task_says_why(core, monkeypatch):
    _repo, mid, t, e = _verifying(core)
    _node(core, monkeypatch, fake={'git_head': refusing})
    core._verify._verify_task(t.id, e.id)
    assert any(SAID in str(v) for v in core.verifications(mid)), core.verifications(mid)


def test_the_look_at_what_a_task_changed_says_why(core, monkeypatch):
    _repo, mid, t, e = _verifying(core)
    with core._core().read() as conn:
        m = local_rows(conn, mid)
    _node(core, monkeypatch, fake={'git_changes': refusing})
    assert SAID in core._verify._judging(m, t, e.workdir, 'a' * 40, 'b' * 40)


def local_rows(conn, mid):
    from archeus.core.domain import entities
    from archeus.infra.db import rows
    return rows.get(conn, entities.Mission, mid).entity


def test_a_refused_merge_back_is_said_and_not_tried_on_every_pass(core, monkeypatch):
    mid, _t_, _e, _vid = _accepted(core)
    node = _node(core, monkeypatch, fake=dict(_FAKE_MERGE, git_merge=refusing))
    core._verify.pass_once()
    assert _state(core, mid) == 'BLOCKED'
    assert any(SAID in str(x) for x in core.events(0))
    core._verify.pass_once()
    assert node.calls.count('git_merge') == 1
