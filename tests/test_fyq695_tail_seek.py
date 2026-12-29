"""fyq695 (T-2510 F5): a tail read that starts exactly on a record boundary keeps that record."""

from claude_sessions import transcripts


def test_tail_read_keeps_a_whole_record_that_starts_at_the_window_edge(tmp_path):
    first, second = b'{"k": 1}\n', b'{"k": 2}\n'
    path = tmp_path / 't.jsonl'
    path.write_bytes(first + second)
    out = list(transcripts.iter_json(str(path), tail_bytes=len(second)))
    assert out == [{'k': 2}]
