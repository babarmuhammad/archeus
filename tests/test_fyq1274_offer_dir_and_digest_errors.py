"""fyq1274 (triage fyq1270 F6, F5): the rotation offer claim makes its temp root, and the
hand-off digest keeps only the last few tool errors while it reads the transcript."""
import collections
import json

from claude_sessions import context_inject as ci
from claude_sessions import quota


def test_mark_offered_makes_the_missing_temp_root(tmp_path, monkeypatch):
    root = tmp_path / 'never-made'
    monkeypatch.setattr(quota, '_offer_stamp', lambda sid: str(root / ('stamp-' + sid)))

    assert quota.mark_offered('s') is True
    assert quota.mark_offered('s') is False


def _error_line(i):
    return {'type': 'user', 'message': {'role': 'user', 'content': [
        {'type': 'tool_result', 'tool_use_id': 'x', 'is_error': True, 'content': 'err %d' % i}]}}


def test_digest_keeps_only_the_last_errors_for_a_huge_transcript(tmp_path, monkeypatch):
    jsonl = tmp_path / 'session.jsonl'
    lines = [{'type': 'user', 'message': {'role': 'user', 'content': 'fix it'}}]
    lines += [_error_line(i) for i in range(10000)]
    jsonl.write_text('\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')

    made = []
    real = collections.deque

    def recording(*a, **kw):
        d = real(*a, **kw)
        made.append(d)
        return d

    monkeypatch.setattr(ci, 'deque', recording, raising=False)

    out = ci._digest(str(jsonl))

    assert made, 'the digest must hold its errors in a bounded deque'
    assert max(d.maxlen for d in made) == ci._DIGEST_ERRORS
    assert max(len(d) for d in made) <= ci._DIGEST_ERRORS
    assert '### Last errors\n- err 9999\n- err 9998\n- err 9997' in out
    assert 'err 9996' not in out
