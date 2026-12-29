"""Two fixes in the READ slash commands (T-2569 F8 and F9). /usage matches an account name
the way the other name lookups do and bounds the argument it echoes; a READ row with no
handler is refused as an unknown command instead of raising KeyError in the write transaction."""

import pytest

from archeus.core.application import conversation, resources, slash
from v1.integration.test_routing import Rig


def _reading(pct_5h):
    return {'windows': {'5h': pct_5h, '7d': 1.0},
            'resets_at': {'5h': '2026-12-10T00:00:00+00:00'},
            'observed_at': 1.0, 'source': 'usage_api'}


@pytest.fixture
def r(db):
    rig = Rig(db)
    rig.a = rig.account('Work  Main', harness_id='fake')
    rig.do(resources.observe, readings={rig.a: _reading(42.0)})
    return rig


def _dump(r):
    with r.db.read() as conn:
        return '\n'.join(conn.iterdump())


def test_usage_matches_an_account_label_in_any_case_and_spacing(r):
    got = r.do(conversation.post_message, text='/usage  work MAIN ')
    assert [x['id'] for x in got['result']['accounts']] == [r.a]


def test_usage_refuses_an_overlong_argument_without_echoing_it(r):
    before = _dump(r)
    with pytest.raises(ValueError) as e:
        r.do(conversation.post_message, text='/usage ' + 'x' * 5000)
    assert 'x' * 201 not in str(e.value)
    assert _dump(r) == before


def test_a_read_row_without_a_handler_is_refused_as_unknown_and_writes_nothing(r, monkeypatch):
    monkeypatch.setitem(slash.BY_NAME, 'ghost',
                        slash.Row('ghost', (), 'READ', '', None, True, '', '', ''))
    before = _dump(r)
    with pytest.raises(ValueError, match='Unknown command /ghost'):
        r.do(conversation.post_message, text='/ghost')
    assert _dump(r) == before
