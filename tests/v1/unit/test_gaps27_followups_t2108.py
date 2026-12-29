"""T-2108: wire dicts that reach `Ref(**...)` or `Action(**...)` must be refused as ValueError
(the API answers 400/422), never TypeError (500).

- resources.record_call_route: `source` from an HTTP body or a caller (resources.py:650).
- verification.start: `subject` from an HTTP body (verification.py:194).
- Entity.__post_init__: a nested Action dict with an extra or missing key (entities.py:95).

Each test passes a wire dict with an extra key and one with a missing key. Program-built
values (knowledge._live source_ref, authorization.evaluate_action on canonicaliser output)
are caller-bug-only and are not probed here.
"""

import pytest

from archeus.core.application import resources, verification as V
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

WS = ids.GLOBAL_WORKSPACE
ACTOR = Ref('user_device', 'dev_1')
NOW = 1767225600.0


def _snap():
    return {'now': '2026-02-02T02:40:00Z', 'accounts': [], 'harnesses': [], 'terms': {}}


def _record(db, source):
    args = dict(actor=ACTOR, purpose='brain', source=source, workspace_id=WS, project_id=None,
                requirements={'subject': 'archeus_call', 'purpose': 'brain', 'max_run_s': 0},
                snapshot=_snap(), now=NOW)
    return db.writer.execute(resources.record_call_route, args)


@pytest.mark.parametrize('source', [
    {'kind': 'mission', 'id': 'msn_1', 'extra': 'x'},
    {'kind': 'mission'},
], ids=['extra_key', 'missing_key'])
def test_record_call_route_refuses_a_malformed_source_as_a_value_error(source):
    db = Database.open()
    try:
        with pytest.raises(ValueError, match='a reference is'):
            _record(db, source)
    finally:
        db.close()


@pytest.mark.parametrize('subject', [
    {'kind': 'task', 'id': 't1', 'extra': 'x'},
    {'kind': 'task'},
], ids=['extra_key', 'missing_key'])
def test_verification_start_refuses_a_malformed_subject_as_a_value_error(subject):
    with pytest.raises(ValueError, match='a reference is'):
        V.start(None, actor='a', missions=(), subject=subject, verifier='code')


@pytest.mark.parametrize('action', [
    {'action_class': 'shell', 'target': 't', 'bogus': 1},
    {'action_class': 'shell'},
], ids=['extra_key', 'missing_key'])
def test_a_nested_action_with_a_bad_key_set_is_a_value_error_naming_the_field(action):
    with pytest.raises(ValueError, match='PolicyDecision.action'):
        entities.PolicyDecision(id=ids.new_id('policy_decision'), decision='DENY', action=action)
