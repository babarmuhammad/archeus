"""T-2094 gaps probe (P20): archeus/core/application/resources.py policy, account and
usage commands, and outcomes.py.

Real database on the test's own ARCHEUS_HOME (tests/v1/conftest.py), the user and
system principals registered as the other application tests do, fixed instants,
no process, no network. Fake secrets are assembled from fragments at runtime so no
literal key sits on disk. outcomes.py is already pinned by test_gaps14, test_gaps23,
test_gaps3_core_application_outcomes, test_outcomes_by_context and
test_outcomes_by_pass; no new defect was found there, so it has no probe here.
"""

import inspect
import os
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from archeus.core.application import commands, resources
from archeus.core.domain import entities
from archeus.core.domain.values import Ref
from archeus.core.redact import redact
from archeus.infra.db import Database, rows
from archeus.infra.db.writer import VersionConflict

HARNESS = 'fake'
NOW = datetime(2026, 9, 16, 10, 0, tzinfo=timezone.utc).timestamp()


def _fake_key():
    return 'sk-' + 'ant-' + 'x' * 20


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


def do(db, command, **kw):
    return db.writer.execute(command, dict(kw))


def account(db, actors, home_ref=None):
    return do(db, resources.register_account, actor=actors.user, harness_id=HARNESS,
              label='A', auth_kind='api_key', home_ref=home_ref, auth=None)['id']


def policy_row(db, acc):
    with db.read() as c:
        return rows.where(c, entities.ResourcePolicy, account_id=acc)[0].entity


def set_policy(db, actors, acc, usage_measures=(), **fields):
    return do(db, resources.set_resource_policy, actor=actors.user, account_id=acc,
              usage_measures=usage_measures, **fields)


class Crash:
    """A harness adapter whose login probe raises a message carrying a secret."""

    id = HARNESS

    def authenticate(self, ref):
        raise RuntimeError('bad login ' + _fake_key())

    def capabilities(self, ref):
        raise RuntimeError('no capabilities')


def test_the_fake_key_used_here_is_masked_by_the_redactor():
    text = 'login refused, token ' + _fake_key()
    assert redact(text) != text


@pytest.mark.xfail(strict=True, reason="archeus/core/application/resources.py:99-100 and "
                   ":113-114 pass the adapter's probe detail as the account transition reason, "
                   "and infra/db/writer.py append() stores event payloads with no redaction "
                   "(calls.py:37 redacts its reason); resources.py:783-785 builds the detail "
                   "from the exception text, so a key in the message is persisted")
@pytest.mark.parametrize('source', ['probe_detail', 'exception_text'])
def test_a_secret_in_a_login_probe_is_not_persisted(db, actors, source):
    key = _fake_key()
    if source == 'probe_detail':
        probe = {'ok': False, 'detail': 'login refused, token ' + key}
    else:
        probe = resources.Resources(
            registry=SimpleNamespace(ids=lambda: [HARNESS], get=lambda i: Crash()),
            callers=[]).probe(HARNESS)
    do(db, resources.register_account, actor=actors.user, harness_id=HARNESS, label='A',
       auth_kind='api_key', auth=probe)
    with db.read() as c:
        persisted = ' '.join(r['payload'] for r in c.execute('SELECT payload FROM events'))
    assert key not in persisted


@pytest.mark.xfail(strict=True, reason="archeus/core/application/resources.py:132-137: a budget "
                   "that is a list passes the measure loop, then entities.py:1538 calls .items() "
                   "on it and raises AttributeError instead of the ValueError a clean refusal "
                   "gives (resources.py:131 and :135 raise ValueError for the other bad inputs)")
def test_a_budget_that_is_not_a_mapping_is_a_clean_refusal(db, actors):
    acc = account(db, actors)
    with pytest.raises(ValueError):
        set_policy(db, actors, acc, budgets=['concurrency'])


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), -1, True, 'x'])
def test_a_budget_number_is_finite_non_negative_and_not_a_bool(db, actors, bad):
    acc = account(db, actors)
    with pytest.raises(ValueError):
        set_policy(db, actors, acc, budgets={'concurrency': bad})
    assert not policy_row(db, acc).budgets


def test_a_budget_on_a_measure_the_account_does_not_report_is_refused(db, actors):
    acc = account(db, actors)
    with pytest.raises(ValueError, match='does not report'):
        set_policy(db, actors, acc, usage_measures=(), budgets={'tokens_per_day': 10})
    set_policy(db, actors, acc, usage_measures=('tokens',), budgets={'tokens_per_day': 10})
    assert policy_row(db, acc).budgets == {'tokens_per_day': 10}


def test_a_policy_with_an_unknown_field_or_reserves_over_the_allocation_is_refused(db, actors):
    acc = account(db, actors)
    with pytest.raises(ValueError):
        set_policy(db, actors, acc, colour='red')
    with pytest.raises(ValueError):
        set_policy(db, actors, acc, allocation_pct=101)
    with pytest.raises(ValueError):
        set_policy(db, actors, acc, reserve_pct=60, brain_reserve_pct=50)
    assert policy_row(db, acc).allocation_pct == 80


def test_a_stale_policy_version_is_refused_and_writes_nothing(db, actors):
    acc = account(db, actors)
    with pytest.raises(VersionConflict):
        set_policy(db, actors, acc, expected_version=99, allocation_pct=50)
    assert policy_row(db, acc).allocation_pct == 80


def test_the_same_home_under_another_spelling_is_one_account(db, actors, tmp_path):
    account(db, actors, home_ref=str(tmp_path / 'home'))
    with pytest.raises(ValueError, match='already registered'):
        account(db, actors, home_ref=str(tmp_path / 'x' / '..' / 'home'))


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), 'high'])
def test_a_usage_reading_that_is_not_a_finite_number_is_refused_and_stores_nothing(
        db, actors, bad):
    acc = account(db, actors)
    with pytest.raises(ValueError):
        do(db, resources.observe, actor=actors.system, readings={acc: {
            'windows': {'5h': bad}, 'observed_at': NOW, 'source': 'scripted',
            'resets_at': {'5h': None}}})
    with db.read() as c:
        assert rows.where(c, entities.UsageSnapshot, account_id=acc) == []


@pytest.mark.xfail(strict=True, reason="archeus/core/application/resources.py:145-158 "
                   "set_mission_resources takes no expected_version, so a stale write silently "
                   "replaces the mission's resource choices; set_resource_policy "
                   "(resources.py:118-119) and the mission machine commands (commands.py:360-365) "
                   "take one; routes.py:611 passes none")
def test_setting_mission_resources_takes_an_expected_version():
    assert 'expected_version' in inspect.signature(resources.set_mission_resources).parameters
