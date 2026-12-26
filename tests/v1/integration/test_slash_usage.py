"""/usage (P28 S8, T-153 spec 3.1 row usage): the READ command answers the usage that
GET /v1/accounts shows, for one account or all, and writes nothing. An unknown
account is refused with its reason."""

import json
import time

import pytest

from archeus.core.application import conversation, resources
from v1.integration.test_routing import Rig


def _reading(pct_5h, pct_7d):
    return {'windows': {'5h': pct_5h, '7d': pct_7d},
            'resets_at': {'5h': '2026-12-10T00:00:00+00:00'},
            'observed_at': time.time(), 'source': 'usage_api'}


def _view(r):
    with r.db.read() as conn:
        return {x['id']: x for x in resources.accounts(conn)}


def _dump(r):
    with r.db.read() as conn:
        return '\n'.join(conn.iterdump())


@pytest.fixture
def r(db):
    rig = Rig(db)
    rig.a = rig.account('A', harness_id='fake')
    rig.b = rig.account('B', harness_id='fake')          # no snapshot yet
    rig.do(resources.observe, readings={rig.a: _reading(42.0, 17.0)})
    return rig


def test_usage_answers_what_get_accounts_shows(r):
    got = r.do(conversation.post_message, text='/usage')
    assert got['kind'] == 'read' and got['command'] == 'usage'
    shown = _view(r)
    answer = {x['id']: x for x in got['result']['accounts']}
    assert set(answer) == {r.a, r.b}
    for acc in (r.a, r.b):
        assert answer[acc]['usage'] == shown[acc]['usage']
    assert answer[r.a]['usage']['windows'] == {'5h': 42.0, '7d': 17.0}
    assert answer[r.b]['usage'] is None                 # never 0 for an unread account


def test_usage_with_an_account_answers_only_that_account(r):
    got = r.do(conversation.post_message, text='/usage A')
    assert [x['id'] for x in got['result']['accounts']] == [r.a]
    assert got['result']['accounts'][0]['usage'] == _view(r)[r.a]['usage']


def test_usage_for_an_unknown_account_is_refused_and_writes_nothing(r):
    before = _dump(r)
    with pytest.raises(ValueError, match='/usage has no account nope. Nothing sent.'):
        r.do(conversation.post_message, text='/usage nope')
    assert _dump(r) == before


def test_usage_answer_is_json_serialisable_without_extra_fields(r):
    got = r.do(conversation.post_message, text='/usage')
    for x in got['result']['accounts']:
        assert set(x) == {'id', 'label', 'usage'}
    json.dumps(got)
