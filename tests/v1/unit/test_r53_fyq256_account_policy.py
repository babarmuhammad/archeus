"""fyq256 (owner answer 103, round 52): an account with no ResourcePolicy row is listed with
resource_policy None (account_view), so the Account shape must accept null there and still
refuse a non-object policy."""

import pytest

from archeus.api import schemas
from archeus.core.domain import shapes


def _account(resource_policy):
    ledger = {'tokens_today': 0, 'cost_today': 0.0, 'running': 0,
              'complete': {'tokens': True, 'cost': True}}
    return {'id': 'acc_1', 'harness_id': 'h_1', 'label': 'a', 'auth_kind': 'api_key',
            'health': 'UNVERIFIED', 'resource_policy': resource_policy, 'usage': None,
            'version': 1, 'policy': {}, 'ledger': ledger, 'consumers': []}


def test_an_account_without_a_policy_row_validates_with_a_null_resource_policy():
    shapes.validate(_account(None), {'ref': 'Account'}, types=schemas.TYPES)


def test_a_resource_policy_that_is_not_an_object_is_still_refused():
    with pytest.raises(schemas.Invalid):
        shapes.validate(_account('none'), {'ref': 'Account'}, types=schemas.TYPES)
