"""T-2149 (QWEN-REVIEW-T-2051 F7-F9): an integer too large for a float, and an SSE
field with no value, must not escape the reader that is meant to skip them."""

import os

from archeus.cli.tui import client as C
from claude_sessions import stats, workspace

HUGE = int('1' + '0' * 400)


class _Answer:
    def __init__(self, lines):
        self.lines = lines
        self._wire = iter(lines)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(self.lines)

    def readline(self, limit=-1):
        raw = next(self._wire, b'')
        return raw if limit < 0 else raw[:limit]


def _events(monkeypatch, lines):
    monkeypatch.setattr(C.Core, '_open', lambda self, *a, **k: _Answer(lines))
    return list(C.Core(1, 'token').events())


def test_an_empty_data_field_dispatches_nothing_and_the_next_frame_survives(monkeypatch):
    out = _events(monkeypatch, [b'data:\n', b'\n', b'event: x\n', b'data: {"a": 1}\n', b'\n'])
    assert out == [{'event': C.OPENED}, {'event': 'x', 'data': {'a': 1}}]


def test_a_valueless_id_field_is_ignored(monkeypatch):
    out = _events(monkeypatch, [b'id:\n', b'event: x\n', b'data: {}\n', b'\n'])
    assert out == [{'event': C.OPENED}, {'event': 'x', 'data': {}}]


def test_a_stream_cut_off_inside_an_empty_data_field_is_not_an_error(monkeypatch):
    assert _events(monkeypatch, [b'data:\n']) == [{'event': C.OPENED}]


def test_a_rate_too_large_for_a_float_is_skipped_not_fatal(monkeypatch):
    monkeypatch.setattr(stats, 'load_settings',
                        lambda: {'cost_table': {'huge': {'in': HUGE, 'out': 1}}})
    table = stats._cost_table()
    assert 'huge' not in table
    assert table == dict(stats.COST_PER_MTOK)


def test_a_manifest_version_too_large_for_a_float_is_refused_as_newer(tmp_path):
    folder = os.path.join(str(tmp_path), workspace.MANIFEST_DIR)
    os.makedirs(folder)
    with open(os.path.join(folder, workspace.MANIFEST_NAME), 'w', encoding='utf-8') as f:
        f.write('{"schema_version": %d, "operations": {}}' % HUGE)
    m = workspace.load_manifest(str(tmp_path))
    assert m.get('_newer') is True
