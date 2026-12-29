"""P24 (fyq1008, review N1): flow.js esc() escapes quotes as well as & < >,
the way app.js esc() does, so a value placed inside a quoted attribute cannot
close it."""

import io
import os
import re

_WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    'claude_sessions', 'web')


def _esc_source():
    js = io.open(os.path.join(_WEB, 'flow.js'), encoding='utf-8').read()
    m = re.search(r"const esc = s => .*?\);", js, re.S)
    assert m, 'flow.js esc() not found'
    return m.group(0)


def test_flow_esc_escapes_double_and_single_quotes():
    src = _esc_source()
    assert '&quot;' in src
    assert '&#39;' in src
    assert "'" in src and '"' in src.split('replace(', 1)[1]
