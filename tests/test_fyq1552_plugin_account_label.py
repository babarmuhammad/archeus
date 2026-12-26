"""fyq1552 (Qwen T-2759 #1): the Plugins page names the account in its Uninstall and Update
confirmations. When the chosen home is none of the listed accounts (an active home set in
Settings and never registered), the name fell back to the first account's, so the confirmation
named a different account from the one the request acts on."""
import pathlib
import re

APP_JS = pathlib.Path(__file__).resolve().parents[1] / 'claude_sessions' / 'web' / 'app.js'


def test_an_unlisted_home_is_not_named_after_the_first_account():
    src = APP_JS.read_text(encoding='utf-8')
    expr = re.search(r'const acctName=(.*?);', src, re.S).group(1)
    assert 'accts[0]' not in expr, expr
