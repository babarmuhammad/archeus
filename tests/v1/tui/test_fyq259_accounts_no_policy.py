"""An account with no ResourcePolicy row (Core answers resource_policy None and
why_not 'policy_missing') must not crash the TUI Accounts section."""

from archeus.cli.tui import screens as SC
from claude_sessions import render

from .test_acceptance import _StubApp


def test_an_account_without_a_policy_is_shown_as_not_routed():
    account = {'id': 'acc_1', 'label': 'work', 'harness_id': 'fake', 'auth_kind': 'api_key',
               'health': 'ok', 'resource_policy': None, 'why_not': 'policy_missing',
               'usage': None, 'consumers': [], 'ledger': {}}
    app = _StubApp({'/v1/harnesses': {'harnesses': []},
                    '/v1/accounts': {'accounts': [account]}})
    doc = SC.Doc(app, 100)
    SC.resources_section(app, doc)
    text = '\n'.join(render.strip_ansi(x['text']) for x in doc.lines)
    assert 'work' in text
    assert 'not routed' in text
