"""The session drawer: a transcript reply from a superseded click must not paint
or set the paging state, and a failed Load more must put its button back."""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'claude_sessions', 'web', 'app.js')


def _src():
    with open(APP, encoding='utf-8') as f:
        return f.read()


def _fn(src, name):
    m = re.search(r'(?:async )?function ' + name + r'\(', src)
    assert m, name
    nxt = re.search(r'\n(?:async )?function |\n/\* ', src[m.end():])
    return src[m.start(): m.end() + (nxt.start() if nxt else len(src))]


def test_viewS_drops_a_reply_a_newer_click_superseded():
    src = _src()
    body = _fn(src, 'viewS')
    assert 'const id=++VIEW_SEQ' in body
    assert body.index('await Promise.all') < body.index('if(id!==VIEW_SEQ)return')
    assert body.index('if(id!==VIEW_SEQ)return') < body.index('TSC=')


def test_moreTranscript_appends_only_to_the_drawer_it_started_in_and_recovers():
    body = _fn(_src(), 'moreTranscript')
    assert 'const c=TSC' in body
    assert 'if(TSC!==c)return' in body
    assert 'catch' in body
    assert 'moreBtn()' in body
