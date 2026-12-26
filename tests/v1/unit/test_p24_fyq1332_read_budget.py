import json
from types import SimpleNamespace

import pytest

from archeus.harnesses import base
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter
from archeus.harnesses.fake import FakeHarness

FW = '－'
HEAD = FW * 5 + 'BEGIN PRIVATE KEY' + FW * 5
END = FW * 5 + 'END PRIVATE KEY' + FW * 5
BODY = ['QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=', 'MDEyMzQ1Njc4OWFiY2RlZmdoaWprbG1ub3A=']


def _small_lines(total):
    out, size, i = [], 0, 0
    while size < total:
        line = '{"type":"stderr","text":"l%06d %s"}\n' % (i, 'x' * 60)
        out.append(line)
        size += len(line)
        i += 1
    return out


def _drain(path, max_bytes):
    events, offset, chunks = [], 0, []
    while True:
        got, end = base.read_stream(str(path), offset, max_bytes=max_bytes)
        if end == offset:
            return events, offset, chunks
        events += got
        chunks.append(end - offset)
        offset = end


def test_read_budget_is_256_kib_next_to_max_line():
    assert base.READ_BUDGET == 256 * 1024


def test_budgeted_reads_give_the_unbounded_events_and_offset(tmp_path):
    path = tmp_path / 'stream.jsonl'
    path.write_text(''.join(_small_lines(1 << 20)), encoding='utf-8')
    full_events, full_offset = base.read_stream(str(path))
    events, offset, chunks = _drain(path, base.READ_BUDGET)
    assert len(chunks) >= 4
    assert events == full_events
    assert offset == full_offset == path.stat().st_size


def test_budget_stops_after_the_line_that_crosses_it(tmp_path):
    path = tmp_path / 'stream.jsonl'
    lines = _small_lines(1000)[:5]
    path.write_bytes(''.join(lines).encode('utf-8'))
    sizes = [len(x.encode('utf-8')) for x in lines]
    k = next(i for i in range(1, 6) if sum(sizes[:i]) >= 250)
    events, offset = base.read_stream(str(path), 0, max_bytes=250)
    assert len(events) == k
    assert offset == sum(sizes[:k])


@pytest.mark.parametrize('channel', ['stderr', 'json'])
def test_secret_split_at_every_call_boundary_stays_redacted(tmp_path, channel):
    path = tmp_path / 'stream.jsonl'
    if channel == 'stderr':
        rows = [HEAD, *BODY, END]
    else:
        rows = [json.dumps({'type': 'a', 'text': HEAD}),
                json.dumps({'type': 'a', 'text': BODY[0]}),
                json.dumps({'type': 'a', 'text': BODY[1]}),
                json.dumps({'type': 'a', 'text': END})]
    path.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    events, _offset, chunks = _drain(path, 1)
    assert len(chunks) == len(rows)
    seen = ' '.join(str(e) for e in events)
    assert BODY[0] not in seen and BODY[1] not in seen


def test_claude_and_fake_inspect_tail_with_the_read_budget(monkeypatch, tmp_path):
    seen = []
    real = base.read_stream

    def spy(path, offset=0, max_events=None, max_bytes=None):
        seen.append(max_bytes)
        return real(path, offset, max_events, max_bytes)

    (tmp_path / 'stream.jsonl').write_text(''.join(_small_lines(1 << 20)), encoding='utf-8')
    monkeypatch.setattr(base, 'read_stream', spy)
    handle = SimpleNamespace(exec_dir=str(tmp_path))
    ClaudeCodeAdapter().inspect(handle, 0)
    FakeHarness().inspect(handle, 0)
    assert seen == [base.READ_BUDGET, base.READ_BUDGET]


def test_skip_of_an_over_long_line_respects_the_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(base, 'MAX_LINE', 4096)
    path = tmp_path / 'stream.jsonl'
    line = b'x' * 20000 + b'\n'
    path.write_bytes(line + b'{"type":"a"}\n')
    _events, offset = base.read_stream(str(path), 0, max_bytes=1024)
    assert offset < len(line)


def test_claude_inspect_returns_at_most_one_budget_per_call(tmp_path):
    (tmp_path / 'stream.jsonl').write_text(''.join(_small_lines(1 << 20)), encoding='utf-8')
    snap = ClaudeCodeAdapter().inspect(SimpleNamespace(exec_dir=str(tmp_path)), 0)
    assert snap.offset <= base.READ_BUDGET + 4096
    assert snap.offset < (1 << 20)


def _unbounded(path):
    base._SEEN.clear()
    return base.read_stream(str(path))


def test_a_20_mib_line_is_skipped_in_budgeted_reads_equal_to_one_unbounded_read(tmp_path):
    path = tmp_path / 'stream.jsonl'
    path.write_bytes(b'x' * (20 << 20) + b'\n' + ''.join(_small_lines(1 << 20)).encode('utf-8'))
    full_events, full_offset = _unbounded(path)
    base._SEEN.clear()
    events, offset, chunks = _drain(path, base.READ_BUDGET)
    assert len(chunks) >= 4
    assert max(chunks) <= base.READ_BUDGET + base.MAX_LINE
    assert events == full_events
    assert offset == full_offset == path.stat().st_size


def test_a_key_marker_inside_a_20_mib_line_redacts_the_body_after_it(tmp_path):
    path = tmp_path / 'stream.jsonl'
    head = b'x' * (10 << 20) + HEAD.encode('utf-8') + b'x' * (10 << 20)
    rows = [head, *(r.encode('utf-8') for r in [*BODY, END])]
    path.write_bytes(b'\n'.join(rows) + b'\n')
    full_events, full_offset = _unbounded(path)
    base._SEEN.clear()
    events, offset, chunks = _drain(path, base.READ_BUDGET)
    assert len(chunks) >= 4
    seen = ' '.join(str(e) for e in events)
    assert BODY[0] not in seen and BODY[1] not in seen
    assert events == full_events and offset == full_offset


def test_a_long_line_with_no_end_yet_resumes_inside_and_finishes_when_it_ends(tmp_path, monkeypatch):
    monkeypatch.setattr(base, 'MAX_LINE', 4096)
    path = tmp_path / 'stream.jsonl'
    path.write_bytes(b'x' * 20000)
    first, offset = base.read_stream(str(path), 0, max_bytes=1024)
    assert first == [] and 0 < offset < 20000
    with open(path, 'ab') as f:
        f.write(b'\n{"type":"a"}\n')
    later, end = base.read_stream(str(path), offset, max_bytes=1 << 20)
    assert end == path.stat().st_size
    assert first + later == _unbounded(path)[0]
    assert [e.get('type') for e in later] == ['stderr', 'a']
