"""fyq677: T-2487 finding #4. iter_json(tail_bytes=...) must discard the cut line in
bounded reads: an unbounded readline() loads a whole multi-megabyte record at once."""

import json

from claude_sessions import transcripts


class _BoundedReads:
    def __init__(self, f, calls):
        self.f, self.calls = f, calls

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.f.close()

    def readline(self, *size):
        self.calls.append(size)
        return self.f.readline(*size)

    def __getattr__(self, name):
        return getattr(self.f, name)


def test_the_tail_seek_never_reads_a_line_without_a_size_cap(tmp_path, monkeypatch):
    path = tmp_path / 't.jsonl'
    big = json.dumps({'k': 'x' * (transcripts.MAX_LINE + 5000)})
    good = json.dumps({'k': 'after'})
    path.write_text(big + '\n' + good + '\n', encoding='utf-8')
    calls = []
    real_open = open
    monkeypatch.setattr(transcripts, 'open', lambda *a, **kw: _BoundedReads(real_open(*a, **kw), calls),
                        raising=False)
    out = list(transcripts.iter_json(str(path), tail_bytes=transcripts.MAX_LINE + 100))
    assert all(size for size in calls), 'a readline() with no size cap ran on the tail path'
    assert out == [{'k': 'after'}]
