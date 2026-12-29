"""The GUI's skill "view" button shows a toast when the server refuses the read.

Source-level, like test_gui_hook_purge_confirm.py: the served app.js is read,
comments stripped, and the body of skView checked. A refusal is a 400 body
{error: ...}; skView used to read d.meta from it and threw a TypeError with no
toast."""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions.gui_html import PAGE

_JS = re.sub(r'/\*.*?\*/', '', PAGE[PAGE.index('</style>'):], flags=re.S)


def test_skill_view_checks_for_an_error_and_toasts_before_it_reads_meta():
    i = _JS.index('async function skView(')
    end = _JS.index('\nasync function skInstall(', i)
    body = _JS[i:end]
    check = body.index('d.error')
    assert 'toast(' in body[check:], 'skView does not toast the refusal: %r' % body
    assert 'return;' in body[check:], 'skView goes on to read d.meta after a refusal'
    assert body.index('d.meta') > check, 'd.meta is read before the error check'
