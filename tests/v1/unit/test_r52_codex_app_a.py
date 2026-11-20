"""R52 Codex findings A (fyq173): an idempotent early return must still honour
expected_version (commands.reprioritise, automations.set_state), and a usage
reading whose reset time changed must be stored even when utilisation is the
same (resources.observe).

Real database on the test's own ARCHEUS_HOME, fixed instants, no process,
no network.
"""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from archeus.core.application import automations as A, commands, lifecycle, resources
from archeus.core.domain import entities
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from v1.unit.test_gaps_core_application_automations import Rig
from v1.unit.test_gaps_core_application_commands import _seed, _version, missions, who

NOW = datetime(2026, 9, 16, 10, 0, tzinfo=timezone.utc).timestamp()
HARNESS = 'fake'


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def actors(db):
    def principal(kind, scopes):
        return Ref(kind, db.writer.execute(commands.register_principal, {
            'kind': kind, 'scopes': list(scopes)})['id'])
    return SimpleNamespace(
        user=principal('user_device', ('observe', 'control', 'approve', 'admin')),
        system=principal('system', ('system',)))


@pytest.fixture
def rig():
    r = Rig()
    yield r
    r.close()


# ── F1a: commands.reprioritise returns before the version check ───────────

@pytest.mark.xfail(strict=True, reason='reprioritise returns on an unchanged priority '
                   'before check_expected, so a stale expected_version succeeds')
def test_a_stale_version_with_an_unchanged_priority_is_refused(db):
    actor = who()
    mid = _seed(db, actor)
    ms = missions()
    db.writer.execute(ms.reprioritise, dict(actor=actor, mission_id=mid, priority=5))
    stale = _version(db, entities.Mission, mid) - 1
    with pytest.raises(lifecycle.VersionConflict):
        db.writer.execute(ms.reprioritise, dict(actor=actor, mission_id=mid,
                                                priority=5, expected_version=stale))


# ── F1b: automations.set_state returns before the version check ───────────

@pytest.mark.xfail(strict=True, reason='set_state returns when the state already equals '
                   'the target, before check_expected, so a stale expected_version succeeds')
def test_a_stale_version_enabling_an_enabled_automation_is_refused(rig):
    aid = rig.automation()
    rig.do(A.set_state, actor=rig.admin, automation_id=aid, action='disable')
    rig.do(A.set_state, actor=rig.admin, automation_id=aid, action='enable')
    current = rig.row(entities.Automation, aid).version
    with pytest.raises(lifecycle.VersionConflict):
        rig.do(A.set_state, actor=rig.admin, automation_id=aid, action='enable',
               expected_version=current - 2)


# ── F2: resources.observe drops a changed reset time at the same utilisation ─

@pytest.mark.xfail(strict=True, reason='observe skips a reading whose utilisation is the '
                   'same and fresh, so a revised resets_at is never stored')
def test_a_revised_reset_time_at_the_same_utilisation_is_stored(db, actors):
    acc = db.writer.execute(resources.register_account, dict(
        actor=actors.user, harness_id=HARNESS, label='A', auth_kind='api_key',
        home_ref=None, auth=None))['id']

    def reading(at, reset):
        return {acc: {'windows': {'5h': 40.0}, 'observed_at': at, 'source': 'scripted',
                      'resets_at': {'5h': reset}}}

    db.writer.execute(resources.observe, dict(actor=actors.system,
                                              readings=reading(NOW, '2026-09-16T12:00:00Z')))
    db.writer.execute(resources.observe, dict(actor=actors.system,
                                              readings=reading(NOW + 60, '2026-09-16T13:00:00Z')))
    with db.read() as c:
        latest = resources.latest_usage(c, acc)
    assert latest['resets_at'] == {'5h': '2026-09-16T13:00:00Z'}
