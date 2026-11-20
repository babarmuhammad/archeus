"""R52 owner question 304: docs/accounts.md must say plainly that the plan-usage poll reads
the account's OAuth token (read-only) and sends it only to Anthropic, not that archeus
never touches a token.
"""

import os

import pytest

DOC = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'docs', 'accounts.md')


@pytest.mark.xfail(strict=True, reason="owner question 304: accounts.md says archeus never reads an OAuth token")
def test_accounts_doc_states_what_the_usage_poll_does_with_the_token():
    with open(DOC, encoding='utf-8') as f:
        text = f.read()
    assert 'never reads, stores, forwards or refreshes an OAuth token' not in text
    assert 'sends it only to Anthropic' in text
