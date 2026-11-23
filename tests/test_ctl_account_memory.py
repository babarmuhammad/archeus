"""The GUI remembers the chosen account in localStorage (Q306).

docs/desktop.md promises account selection is saved, and the boot code reads
ctl_account; nothing wrote it. The check is static because the GUI has no
browser in the test run: the write must sit inside acctSel, where the account
selection changes.
"""
import os
import re

import pytest

APP_JS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      'claude_sessions', 'web', 'app.js')


def _acct_sel_body():
    src = open(APP_JS, encoding='utf-8').read()
    m = re.search(r'\nfunction acctSel\(i\)\{(.*?)\n\}', src, re.S)
    assert m, 'acctSel not found in app.js'
    return m.group(1)


@pytest.mark.xfail(strict=True, reason="fyq234 Q306: acctSel never writes ctl_account, so the saved account is never set")
def test_acct_sel_saves_the_chosen_account_to_local_storage():
    assert "localStorage.setItem('ctl_account'" in _acct_sel_body()
