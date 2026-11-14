"""T-1585: the checkpointed key-state lookup `_state_at` in `archeus/harnesses/base.py`
(786-816). Streams are made-up JSONL and stderr text written under tmp_path; the
checkpoints are built by hand, and `_step` and `_add` are spied in place.
"""

import pytest

from archeus.harnesses import base

WIDTH = 50


def _line(text):
    return text.encode('ascii').ljust(WIDTH - 1) + b'\n'


def _quiet_lines(count):
    return b''.join(_line('{"type":"progress","n":%03d}' % i) for i in range(count))


def _key_lines():
    return (_line('-----BEGIN OPENSSH PRIVATE KEY-----')
            + _line('QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=')
            + _line('MDEyMzQ1Njc4OWFiY2RlZmdoaWprbG1ub3A=')
            + _line('-----END OPENSSH PRIVATE KEY-----'))


def _file(tmp_path, data):
    path = tmp_path / 'stream.jsonl'
    path.write_bytes(data)
    return path


def _state_at(tmp_path, data, points, offset):
    with open(_file(tmp_path, data), 'rb') as f:
        return base._state_at(f, points, offset)


def _folded(tmp_path, data, offset):
    pos, state = 0, None
    with open(_file(tmp_path, data), 'rb') as f:
        while pos < offset:
            got = base._step(f, state, emit=False)
            pos, state = pos + got[1], got[2]
    return pos, state


@pytest.fixture
def spies(monkeypatch):
    calls = {'step': 0, 'add': []}
    real_step, real_add = base._step, base._add

    def step(*args, **kwargs):
        calls['step'] += 1
        return real_step(*args, **kwargs)

    def add(points, pos, state):
        calls['add'].append(pos)
        return real_add(points, pos, state)

    monkeypatch.setattr(base, '_step', step)
    monkeypatch.setattr(base, '_add', add)
    return calls


def test_state_at_starts_at_nearest_checkpoint(tmp_path):
    data = _quiet_lines(40)
    points = [(0, None), (100, 'A'), (500, 'B')]
    assert _state_at(tmp_path, data, points, 499) == (500, 'A')
    assert _state_at(tmp_path, data, [(0, None)], 499) == (500, None)


def test_state_at_fast_path_skips_quiet_block(tmp_path, spies):
    data = _quiet_lines(40)
    points = [(0, None)]
    assert _state_at(tmp_path, data, points, 1000) == (1000, None)
    assert spies['step'] == 0
    assert spies['add'] == [1000] and points == [(0, None), (1000, None)]


def test_state_at_fast_path_matches_slow_fold(tmp_path, spies):
    data = _quiet_lines(3) + _key_lines() + _quiet_lines(3)
    offset = 5 * WIDTH
    assert _state_at(tmp_path, data, [(0, None)], offset) == _folded(tmp_path, data, offset)
    assert spies['step'] > 0
    assert _folded(tmp_path, data, offset) == (offset, 'stderr')


def test_state_at_offset_on_line_start(tmp_path, spies):
    data = _quiet_lines(10)
    assert _state_at(tmp_path, data, [(0, None)], 3 * WIDTH) == (3 * WIDTH, None)
    assert spies['step'] == 0


def test_state_at_unfinished_line_returns_offset(tmp_path, spies):
    partial = b'{"partial":'
    data = _quiet_lines(3) + partial
    offset = 3 * WIDTH + 5
    assert _state_at(tmp_path, data, [(0, None)], offset) == (offset, None)


def test_state_at_records_points(tmp_path, spies):
    data = _quiet_lines(8)
    points = [(0, None)]
    assert _state_at(tmp_path, data, points, 4 * WIDTH) == (4 * WIDTH, None)
    assert _state_at(tmp_path, data, points, 8 * WIDTH) == (8 * WIDTH, None)
    assert [p[0] for p in points] == sorted(p[0] for p in points)
    assert points[-1] == (8 * WIDTH, None)
    assert spies['add'] == [4 * WIDTH, 8 * WIDTH]
