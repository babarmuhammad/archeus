"""The GUI's "Purge broken" hooks button asks before it posts, as the TUI does.

Source-level, like test_content_grid.py: the served app.js is read, comments
stripped, and the function body checked for the confirm ahead of the post."""

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions.gui_html import PAGE

_JS = re.sub(r'/\*.*?\*/', '', PAGE[PAGE.index('</style>'):], flags=re.S)


@pytest.mark.xfail(strict=True, reason="GUI hookPurge posts /api/hooks/purge with no confirm, "
                                       "unlike the TUI's confirm before _purge_legacy saves")
def test_purge_broken_asks_before_it_posts():
    i = _JS.index('async function hookPurge(')
    end = _JS.index('\nasync function hookNew(', i)
    body = _JS[i:end]
    post = body.index("post('/api/hooks/purge'")
    assert 'confirmBox(' in body[:post], 'hookPurge posts without asking first: %r' % body
    assert 'return;' in body[:post], 'the answer to the confirm does not stop the post'
