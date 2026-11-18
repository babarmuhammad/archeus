"""Codex finding (CODEX-REVIEW-hunt-cs.md, events.py): an append that lands
between rotation's tail read and its os.replace is discarded by the replace,
while record() still returns True.
"""

import json
import threading

import pytest

from claude_sessions import events


def _fill_past_the_cap(p):
    line = json.dumps({'ts': 1, 'lvl': 'error', 'src': 's',
                       'msg': 'x' * 180, 'detail': '', 'proj': ''})
    with open(p, 'w', encoding='utf-8') as f:
        for i in range(4000):
            f.write(line.replace('"ts": 1', '"ts": %d' % i) + '\n')


@pytest.mark.xfail(strict=True, reason='events.py: an append between _rotate reading the tail and os.replace is dropped')
def test_an_append_during_rotation_survives(monkeypatch, tmp_path):
    p = tmp_path / 'ev.jsonl'
    monkeypatch.setattr(events, 'path', lambda: str(p))
    monkeypatch.setattr(events, '_DEDUPE_SEC', 0)
    events._recent.clear()
    _fill_past_the_cap(p)

    real_thin = events._thin
    late = []
    threads = []

    def thin_with_a_concurrent_writer(lines):
        if not threads:
            t = threading.Thread(target=lambda: late.append(
                events.record('late', 'appended during rotation')))
            threads.append(t)
            t.start()
            t.join(0.5)
        return real_thin(lines)

    monkeypatch.setattr(events, '_thin', thin_with_a_concurrent_writer)
    assert events.record('main', 'trigger the rotation') is True
    threads[0].join(5)
    assert late == [True]
    assert any('appended during rotation' in r['msg']
               for r in events.read(limit=5000))
