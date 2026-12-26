from types import SimpleNamespace

import pytest

from archeus.harnesses import base
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter
from archeus.harnesses.fake import FakeHarness


def _small(i):
    return '{"type":"stderr","text":"l%06d %s"}\n' % (i, 'x' * 60)


def _big_stream(exec_dir, tail):
    lines = ''.join(_small(i) for i in range(1 << 20 >> 7))
    (exec_dir / 'stream.jsonl').write_text('{"type":"started","pid":0}\n' + lines + tail, encoding='utf-8')
    assert (exec_dir / 'stream.jsonl').stat().st_size > base.READ_BUDGET * 2


def _fake_handle(exec_dir):
    return SimpleNamespace(execution_id='x1', pid=0, create_time=None, exec_dir=str(exec_dir))


def test_fake_status_reads_the_exit_code_past_the_read_budget(tmp_path):
    _big_stream(tmp_path, '{"type":"exit","code":3}\n')
    assert FakeHarness().status(_fake_handle(tmp_path)).exit_code == 3


def test_fake_collect_result_reads_the_result_past_the_read_budget(tmp_path):
    _big_stream(tmp_path, '{"type":"result","summary":"S"}\n{"type":"exit","code":0}\n')
    result = FakeHarness().collect_result(_fake_handle(tmp_path))
    assert result.reported_summary == 'S' and result.exit_code == 0


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: ClaudeCodeAdapter._scan reads with no byte cap. Adding max_bytes=READ_BUDGET conflicts '
    'with tests/v1/unit/test_fix_claude_code_adapter.py::test_status_and_collect_result_fold_a_long_'
    'stream_without_holding_it, whose read_stream stub takes no max_bytes. Recommendation: let the '
    'pin stub accept max_bytes (owner to approve the pin edit), then cap _scan'))
def test_claude_status_scan_reads_each_batch_within_the_read_budget(tmp_path, monkeypatch):
    seen = []
    real = base.read_stream

    def spy(path, offset=0, max_events=None, max_bytes=None):
        seen.append(max_bytes)
        return real(path, offset, max_events, max_bytes)

    _big_stream(tmp_path, '{"type":"result","is_error":true}\n')
    monkeypatch.setattr(base, 'read_stream', spy)
    ClaudeCodeAdapter().status(_fake_handle(tmp_path))
    assert seen and all(m == base.READ_BUDGET for m in seen)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: an unbudgeted read of a partial over-MAX_LINE line returns offset 0 and every poll '
    're-reads it; it conflicts with tests/v1/contract/test_adapter_contract.py::'
    'test_the_stream_reader_does_not_hold_a_line_over_the_cap (fx16 R2: a partial line is left for '
    'after its end). Recommendation: keep fx16 R2 and accept the re-read, or keep the bytes of an '
    'unbudgeted read too and edit that pin'))
def test_unbudgeted_read_of_a_partial_over_long_line_keeps_its_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(base, 'MAX_LINE', 4096)
    path = tmp_path / 'stream.jsonl'
    path.write_bytes(b'x' * 20000)
    base._SEEN.clear()
    _events, offset = base.read_stream(str(path), 0)
    assert offset == 20000
    with open(path, 'ab') as f:
        f.write(b'\n{"type":"a"}\n')
    later, end = base.read_stream(str(path), offset)
    assert end == path.stat().st_size
    assert [e.get('type') for e in later] == ['stderr', 'a']


def test_budgeted_and_unbudgeted_reads_from_inside_an_over_long_line_agree(tmp_path, monkeypatch):
    monkeypatch.setattr(base, 'MAX_LINE', 4096)
    path = tmp_path / 'stream.jsonl'
    first = _small(0)
    path.write_text(first + 'y' * 20000 + '\n' + _small(1) + _small(2), encoding='utf-8')
    for start in (len(first) + 10, len(first) + 5000):
        base._SEEN.clear()
        budgeted = base.read_stream(str(path), start, max_bytes=100000)
        base._SEEN.clear()
        unbudgeted = base.read_stream(str(path), start)
        assert budgeted == unbudgeted


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: P11 section 19 says a tick reads at most 256 KiB, but read_stream returns the whole '
    'line that crosses the budget (test_budget_stops_after_the_line_that_crosses_it pins that). '
    'Recommendation: keep the crossing rule and say so in P11 section 19, or bound a line by the budget'))
def test_one_budgeted_read_returns_at_most_one_budget_of_a_normal_line(tmp_path):
    path = tmp_path / 'stream.jsonl'
    path.write_bytes(b'x' * (1 << 20) + b'\n')
    _events, offset = base.read_stream(str(path), 0, max_bytes=base.READ_BUDGET)
    assert offset <= base.READ_BUDGET + 4096
