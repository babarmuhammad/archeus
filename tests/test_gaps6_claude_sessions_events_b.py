"""T-1293: claude_sessions/events.py:156-198 at 6bbd3b44; same current slice.

Selected probes, not measured coverage; closest test_events.py assertions:
171 interleaved cap/newest order; :178 groups noisy and rare records separately.
167 separate sources/integer ids; :206 tests separate shapes in one source.
169 raw fallback prefix cap; :178 contains valid object JSON only.
183 exact size/no open; :52 checks final bounded size, not threshold.
186 bounded seek/read; :219 never inspects seek or read sizes.
193 CRLF/Unicode byte normalization; :219 uses writer-generated records only.
196 interrupted write preservation; :83 tests record path failure, not rotation.
188 no-newline torn fragment refusal; :219 always writes complete lines.
197 getsize/read/write fault suppression; :83 faults path resolution only.
175 idempotence/rare boundaries/cap=1; :178 uses default cap once.
"""

import builtins
import io
import json
import os
from types import SimpleNamespace

import pytest

from claude_sessions import events as e
from claude_sessions import transcripts


def row(src, msg, ts=0):
    return json.dumps({'src': src, 'msg': msg, 'ts': ts})


def test_thinning_interleaved_shapes_keeps_newest_in_original_order(monkeypatch):
    monkeypatch.setattr(e, '_SHAPE_KEEP', 2)
    rows = [row('a', 'slow 1.1', 1), row('rare', 'first', 2),
            row('a', 'slow 2.2', 3), row('a', 'slow 3.3', 4),
            row('rare', 'last', 5)]
    assert e._thin(rows) == rows[1:]


def test_sources_separate_allowances_and_integer_errors_survive(monkeypatch):
    monkeypatch.setattr(e, '_SHAPE_KEEP', 1)
    rows = [row('a', 'slow 1.1'), row('b', 'slow 1.2'), row('a', 'slow 1.3'),
            row('a', 'HTTP 429'), row('a', 'HTTP 500')]
    assert e._thin(rows) == rows[1:]


def test_malformed_and_nonobject_raw_fallback_is_bounded(monkeypatch):
    monkeypatch.setattr(e, '_SHAPE_KEEP', 1)
    prefix = 'x' * 40
    rows = [prefix + 'old', '[]', row('rare', 'error'), prefix + 'new', 'null']
    assert e._thin(rows) == rows[1:]


def test_exact_size_skips_open_one_over_rotates(monkeypatch, tmp_path):
    p = tmp_path / 'events.jsonl'
    raw = b'old\n{"msg":"new"}\n'
    p.write_bytes(raw)
    monkeypatch.setattr(e, 'MAX_BYTES', len(raw))
    monkeypatch.setattr(e, '_KEEP_BYTES', len(raw) - 1)
    with monkeypatch.context() as patch:
        patch.setattr(e, 'open', lambda *a, **k: pytest.fail('threshold opened'), raising=False)
        e._rotate(str(p))
    monkeypatch.setattr(e, 'MAX_BYTES', len(raw) - 1)
    e._rotate(str(p))
    assert p.read_bytes() == b'{"msg":"new"}\n'


def test_rotation_seeks_bounded_tail_before_read(monkeypatch, tmp_path):
    p = str(tmp_path / 'events.jsonl')
    calls = []

    class Tail(io.BytesIO):
        def seek(self, offset, whence=0):
            calls.append(('seek', offset, whence))
            return super().seek(offset, whence)

        def read(self, *args):
            calls.append(('read', self.tell(), args))
            return super().read(*args)

    monkeypatch.setattr(e, 'MAX_BYTES', 10)
    monkeypatch.setattr(e, '_KEEP_BYTES', 12)
    monkeypatch.setattr(e, 'os', SimpleNamespace(SEEK_END=os.SEEK_END,
                        path=SimpleNamespace(getsize=lambda p: 100)))
    monkeypatch.setattr(e, 'open', lambda path, mode: Tail(b'x' * 90 + b'\n{"msg":1}\n'),
                        raising=False)
    monkeypatch.setattr(e._c, 'write_atomic',
                        lambda path, text, mode=None: calls.append(('write', text.encode())))
    e._rotate(p)
    assert calls[0] == ('seek', -12, os.SEEK_END)
    assert calls[1][0] == 'read' and calls[1][1] > 0
    assert calls[-1] == ('write', b'{"msg":1}\n')


def test_rotation_normalizes_mixed_newlines_and_unicode(monkeypatch, tmp_path):
    p = tmp_path / 'events.jsonl'
    tail = 'partial\r\n{"msg":"é"}\r\n\r\n{"msg":"中"}\n'.encode()
    p.write_bytes(b'old' * 30 + tail)
    monkeypatch.setattr(e, 'MAX_BYTES', 50)
    monkeypatch.setattr(e, '_KEEP_BYTES', len(tail))
    e._rotate(str(p))
    assert p.read_bytes() == '{"msg":"é"}\n{"msg":"中"}\n'.encode()


def test_interrupted_rotation_preserves_old_complete_audit(monkeypatch, tmp_path):
    p = tmp_path / 'events.jsonl'
    old = b'old\n{"msg":"new"}\n'
    p.write_bytes(old)
    monkeypatch.setattr(e, 'MAX_BYTES', 5)
    monkeypatch.setattr(e, '_KEEP_BYTES', len(old) - 1)

    def interrupted(fd):
        # the fault lands after the temp file holds the new text, before the swap
        raise OSError('write fault')

    monkeypatch.setattr(e._c.os, 'fsync', interrupted)
    e._rotate(str(p))
    assert p.read_bytes() == old


def test_tail_without_newline_does_not_publish_torn_fragment(monkeypatch, tmp_path):
    p = tmp_path / 'events.jsonl'
    old = b'x' * 40
    p.write_bytes(old)
    monkeypatch.setattr(e, 'MAX_BYTES', 20)
    monkeypatch.setattr(e, '_KEEP_BYTES', 10)
    e._rotate(str(p))
    assert p.read_bytes() in (old, b'')


@pytest.mark.parametrize('stage', ['size', 'read', 'write'])
def test_rotation_faults_do_not_escape_or_touch_unrelated_file(monkeypatch, tmp_path, stage):
    p = tmp_path / 'events.jsonl'
    sibling = tmp_path / 'other'
    old = b'old\n{"msg":"new"}\n'
    p.write_bytes(old)
    sibling.write_bytes(b'unrelated')
    modes = []
    monkeypatch.setattr(e, 'MAX_BYTES', 5)
    monkeypatch.setattr(e, '_KEEP_BYTES', len(old) - 1)

    def size(path):
        if stage == 'size':
            raise OSError('size fault')
        return len(old)

    def open_log(path, mode):
        modes.append(mode)
        if stage == 'read' and mode == 'rb':
            raise OSError('open fault')
        return builtins.open(path, mode)

    def fsync_fault(fd):
        raise OSError('write fault')

    monkeypatch.setattr(e, 'os', SimpleNamespace(SEEK_END=os.SEEK_END,
                        path=SimpleNamespace(getsize=size)))
    monkeypatch.setattr(e, 'open', open_log, raising=False)
    if stage == 'write':
        monkeypatch.setattr(e._c.os, 'fsync', fsync_fault)
    assert e._rotate(str(p)) is None
    assert modes == {'size': [], 'read': ['rb'], 'write': ['rb']}[stage]
    assert p.read_bytes() == old and sibling.read_bytes() == b'unrelated'


def test_thinning_idempotent_rare_boundaries_cap_one_and_empty(monkeypatch):
    monkeypatch.setattr(e, '_SHAPE_KEEP', 1)
    rows = [row('rare', 'first')] + [row('noise', f'slow {i}.1') for i in range(4)]
    rows += [row('rare', 'last')]
    expected = [rows[0], rows[-2], rows[-1]]
    assert e._thin(rows) == expected
    assert e._thin(e._thin(rows)) == expected
    assert e._thin([]) == []


def _whole_record(line):
    try:
        return isinstance(json.loads(line), dict)
    except Exception:
        return False


def _os_only(getsize=None):
    """The two `os` attributes this slice touches, nothing else, so a new os
    call appearing inside it fails loudly instead of quietly working."""
    return SimpleNamespace(SEEK_END=os.SEEK_END,
                           path=SimpleNamespace(getsize=getsize or os.path.getsize))


class _Seams:
    """Records the io this slice performs; delegates everything real."""

    def __init__(self, read_fault=None, getsize=None):
        self.opens = []
        self.writes = []
        self.sizes = []
        self._read_fault = read_fault
        self._getsize = getsize or os.path.getsize
        self._write = e._c.write_atomic          # the real one, bound before patching

    def attach(self, monkeypatch):
        monkeypatch.setattr(e, 'os', _os_only(self.getsize))
        monkeypatch.setattr(e, 'open', self.open, raising=False)
        monkeypatch.setattr(e._c, 'write_atomic', self.write_atomic)
        return self

    def getsize(self, path):
        self.sizes.append(str(path))
        return self._getsize(path)

    def open(self, path, mode='r', *args, **kwargs):
        self.opens.append((str(path), mode))
        if self._read_fault is not None and 'r' in mode and 'b' in mode \
                and 'write' != self._read_fault:
            raise OSError('disk fault reading the log')
        return builtins.open(path, mode, *args, **kwargs)

    def write_atomic(self, path, text, mode=None):
        self.writes.append((str(path), text))
        # keyword, because tests/conftest.py wraps `config.write_atomic` in a
        # `(path, text, **kw)` guard that would reject a third positional
        return self._write(path, text, mode=mode)


def test_tail_with_no_newline_is_dropped_rather_than_published(monkeypatch, tmp_path):
    """events.py:201-202 — `tail.split(b'\\n', 1)[1] if b'\\n' in tail else b''`.
    Catches: deleting the `else b''` arm, which would hand the raw half-record
    to the decoder and then to the audit file as if it were an event. A torn
    tail must never become durable evidence, and no half line may be written."""
    p = tmp_path / 'archeus-events.jsonl'
    body = b'head' * 40 + b'{"src":"a","msg":"' + b'y' * 200
    p.write_bytes(body)
    seams = _Seams().attach(monkeypatch)
    monkeypatch.setattr(e, 'MAX_BYTES', 10)
    monkeypatch.setattr(e, '_KEEP_BYTES', 120)          # a tail with no newline at all
    assert e._rotate(str(p)) is None
    out = p.read_bytes()
    assert b'y' not in out, 'a torn fragment was published as evidence'
    for ln in out.split(b'\n'):
        if ln:
            assert _whole_record(ln), 'a half line survived the rotation: %r' % ln


@pytest.mark.xfail(strict=True, reason="a torn FINAL record is promoted to complete "
                                       "evidence: the tail cut only inspects the byte before the "
                                       "cut (claude_sessions/events.py:201-202) and never checks that "
                                       "the tail itself ends in a newline, so events.py:203-204 "
                                       "synthesizes the missing LF and the fragment becomes readable evidence")
def test_a_torn_final_record_is_never_promoted_to_complete_evidence(monkeypatch, tmp_path):
    """events.py:201-204 — the crash-left-a-half-line case. Catches: the missing
    check on the tail's own last byte (an `if not tail.endswith(b'\\n'): tail =
    ...` guard), which is what lets a truncated record read back as an event."""
    p = tmp_path / 'archeus-events.jsonl'
    body = (b'head' * 40 + json.dumps({'src': 'a', 'msg': 'complete record'}).encode()
            + b'\n' + json.dumps({'src': 'a', 'msg': 'truncated by the crash'}).encode()[:-1])
    p.write_bytes(body)
    monkeypatch.setattr(e, 'MAX_BYTES', 10)
    monkeypatch.setattr(e, '_KEEP_BYTES', 90)           # covers the last, truncated record
    e._rotate(str(p))
    out = p.read_bytes()
    assert b'truncated by the crash' not in out, 'fragment kept as evidence: %r' % out
    for ln in out.split(b'\n'):
        if ln:
            assert _whole_record(ln), 'fragment published as a record: %r' % ln


def test_rotation_is_skipped_entirely_at_the_cap_and_extracts_a_tail_one_byte_over(
        monkeypatch, tmp_path):
    """events.py:192-193 — `if os.path.getsize(p) <= MAX_BYTES: return`. Catches:
    flipping `<=` to `<` (a rewrite on every append at the cap, which a byte
    comparison cannot see because the rewrite is an identity) and removing the
    early return, which costs a read of the whole audit on the common append."""
    p = tmp_path / 'archeus-events.jsonl'
    lines = [row_r53('src%d' % i, 'slow %d.5s' % i, i) + '\n' for i in range(8)]
    body = ''.join(lines).encode('utf-8')
    p.write_bytes(body)
    seams = _Seams().attach(monkeypatch)
    monkeypatch.setattr(e, '_KEEP_BYTES', len(body) // 2)

    monkeypatch.setattr(e, 'MAX_BYTES', len(body))                  # exactly at the cap
    assert e._rotate(str(p)) is None
    assert seams.sizes == [str(p)], 'the cap check cost more than one getsize'
    assert seams.opens == [] and seams.writes == [], 'the log was rewritten at the cap'
    assert p.read_bytes() == body

    monkeypatch.setattr(e, 'MAX_BYTES', len(body) - 1)              # one byte over
    assert e._rotate(str(p)) is None
    assert [m for _, m in seams.opens] == ['rb'], 'the tail was read more than once'
    assert len(seams.writes) == 1 and seams.writes[0][0] == str(p)
    assert seams.writes[0][1].endswith(lines[-1]), 'the newest record was cut'
    assert p.read_text(encoding='utf-8') == seams.writes[0][1]


def test_rotation_reads_only_the_bounded_tail_and_drops_a_split_first_record(
        monkeypatch, tmp_path):
    """events.py:194-202 — the two seeks and the split. Catches: a seek from the
    start (SEEK_SET) or a `f.read()` without a preceding seek, i.e. reading the
    whole audit into memory on every rotation, and a split first record that is
    decoded instead of dropped."""
    p = str(tmp_path / 'archeus-events.jsonl')
    calls = []

    class _Tail(io.BytesIO):
        def seek(self, offset, whence=0):
            calls.append(('seek', offset, whence))
            return super().seek(offset, whence)

        def read(self, *args):
            start = self.tell()
            data = super().read(*args)
            calls.append(('read', start, len(data)))
            return data

    whole = (row_r53('a', 'the whole one', 2) + '\n').encode('utf-8')
    split = (row_r53('a', 'PARTIALFRAGMENT' + 'p' * 120, 1) + '\n').encode('utf-8')
    body = b'z' * 3000 + b'\n' + split + whole
    keep = len(split) + len(whole) - 120            # the cut lands inside `split`
    seams_written = []
    monkeypatch.setattr(e, 'MAX_BYTES', 10)
    monkeypatch.setattr(e, '_KEEP_BYTES', keep)
    monkeypatch.setattr(e, 'os', _os_only(lambda path: len(body)))
    monkeypatch.setattr(e, 'open', lambda path, mode='r', *a, **k: _Tail(body),
                        raising=False)
    monkeypatch.setattr(e._c, 'write_atomic',
                        lambda path, text, mode=None: seams_written.append(text))

    e._rotate(p)

    assert [c[1:] for c in calls if c[0] == 'seek'] == [
        (-keep, os.SEEK_END), (-keep - 1, os.SEEK_END)], calls
    reads = [c[1:] for c in calls if c[0] == 'read']
    assert reads[0][0] == len(body) - keep, 'the tail read did not start at the tail'
    assert sum(n for _, n in reads) <= keep + 1, 'the whole audit was materialized'
    assert len(seams_written) == 1
    text = seams_written[0]
    assert 'PARTIALFRAGMENT' not in text, 'a split record was decoded and kept'
    assert text == whole.decode('utf-8')
    for ln in text.split('\n'):
        if ln:
            assert _whole_record(ln.encode('utf-8')), ln


def test_malformed_lines_share_one_bounded_raw_key_and_cost_no_valid_record(monkeypatch):
    """events.py:174-178 — `except Exception: k = ('?', raw[:40])`. Catches: the
    bound being removed (`raw` instead of `raw[:40]`, so two junk lines that
    differ only past the 40th char get separate allowances and a junk flood owns
    the window), the key degenerating to a single `('?', '')` bucket (one junk
    line would then evict every other junk line's allowance), and a junk line
    swallowing a VALID error that happens to start with the same 40 bytes."""
    monkeypatch.setattr(e, '_SHAPE_KEEP', 1)
    prefix = '{"src":"a","msg":"' + 'z' * 40
    junk_old = prefix + ' TAIL-ONE not json at all'
    junk_new = prefix + ' TAIL-TWO not json at all'      # same first 40 bytes
    neighbour = prefix + '"}'                             # valid, same 40-byte prefix
    rows = [junk_old, neighbour, 'null broken', junk_new, row_r53('rare', 'the one error', 7)]
    kept = e._thin(rows)
    assert junk_old not in kept, 'the raw fallback key is not bounded at 40 chars'
    assert junk_new in kept
    assert neighbour in kept, 'a junk line cost a valid record its allowance'
    assert row_r53('rare', 'the one error', 7) in kept
    assert len(kept) == 4, kept                       # junk pair collapsed to one
    assert kept == [neighbour, 'null broken', junk_new, rows[4]], kept


@pytest.mark.parametrize('stage', ['absent', 'size', 'read', 'write'])
def test_rotation_faults_fail_closed_with_no_rewrite_no_escape_no_collateral(
        monkeypatch, tmp_path, stage):
    """events.py:191, 192, 194-198, 208-209 — `try: ... except Exception: pass`.
    Catches: narrowing that handler (an OSError escaping into the writer that
    called record() on its own error path), letting the read fault through, and
    rewriting the audit when the tail could not be read (the log is destroyed
    by an unreadable disk). `absent` also pins events.py:192 raising on a
    missing file and nothing being created for it."""
    p = tmp_path / 'archeus-events.jsonl'
    sibling = tmp_path / 'unrelated-sibling'
    body = b''.join((row_r53('a', 'evt %d' % i, i) + '\n').encode('utf-8') for i in range(60))
    p.write_bytes(body)
    sibling.write_bytes(b'must not be touched')
    monkeypatch.setattr(e, 'MAX_BYTES', 10)
    monkeypatch.setattr(e, '_KEEP_BYTES', 200)
    if stage == 'absent':
        p.unlink()
        seams = _Seams(getsize=os.path.getsize).attach(monkeypatch)
    else:
        def getsize(path, stage=stage):
            if stage == 'size':
                raise OSError('disk fault statting the log')
            return len(body)

        seams = _Seams(read_fault='read' if stage == 'read' else None,
                       getsize=getsize).attach(monkeypatch)
    if stage == 'write':
        monkeypatch.setattr(e._c.os, 'fsync', lambda fd: (_ for _ in ()).throw(
            OSError('disk fault flushing the rotated copy')))

    assert e._rotate(str(p)) is None                       # never raises into the caller
    assert [m for _, m in seams.opens] == (['rb'] if stage in ('read', 'write') else [])
    assert len(seams.writes) == (1 if stage == 'write' else 0), 'a rewrite ran on a fault'
    if stage != 'absent':
        assert p.read_bytes() == body, 'the audit was rewritten after a fault'
    else:
        assert not p.exists()
    assert sibling.read_bytes() == b'must not be touched'


def test_interrupted_rotation_write_leaves_the_old_audit_file_untouched(
        monkeypatch, tmp_path):
    """events.py:207 with config.py:852-887 — the swap must be all-or-nothing.
    Catches: any write that truncates the audit in place (the `open(p, 'wb')`
    shape this card expected) and a failed rotation that leaves a half-written
    sibling behind, because both destroy or spoof the only record of what
    archeus failed at. The fault lands after the new text is in the copy and
    before the swap, so only a real temp+swap survives it. Closest existing:
    tests/v1/unit/test_gaps27_cs_events_a.py::test_a_failed_swap_leaves_the_old
    _log_whole (faults `os.replace`, after the copy is already complete) and
    tests/test_r52_codex_cs_a.py (reaches this write through `record()` but
    injects no fault, so an in-place truncation would go unnoticed there)."""
    p = tmp_path / 'archeus-events.jsonl'
    body = b''.join((row_r53('a', 'evt %d' % i, i) + '\n').encode('utf-8') for i in range(60))
    p.write_bytes(body)
    seams = _Seams().attach(monkeypatch)
    monkeypatch.setattr(e, 'MAX_BYTES', 10)
    monkeypatch.setattr(e, '_KEEP_BYTES', 200)

    raw_opens = []
    real_open = os.open

    def spy_open(path, flags, *args, **kwargs):
        raw_opens.append((str(path), flags))
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(e._c.os, 'open', spy_open)
    monkeypatch.setattr(e._c.os, 'fsync', lambda fd: (_ for _ in ()).throw(
        OSError('disk fault flushing the rotated copy')))

    assert e._rotate(str(p)) is None
    assert p.read_bytes() == body, 'the audit file did not survive the interrupted write'
    assert [m for _, m in seams.opens] == ['rb'], 'this slice opened the audit to write'
    assert [(path, f) for path, f in raw_opens if os.path.basename(path) == p.name] == []
    copies = [f for path, f in raw_opens if path.startswith(str(p)) and path != str(p)]
    assert len(copies) == 1, raw_opens
    assert copies[0] & os.O_WRONLY and copies[0] & os.O_EXCL
    assert not copies[0] & getattr(os, 'O_TRUNC', 0), 'the rotated copy truncated in place'
    assert os.listdir(str(tmp_path)) == [p.name], 'a half-written sibling was left behind'


def test_mixed_crlf_and_unicode_tail_publishes_exactly_one_lf_per_record(
        monkeypatch, tmp_path):
    """events.py:203-204 — the rstrip('\\r') and the `if ln.strip()` filter.
    Catches: removing the CR strip (invisible to every existing assertion,
    because json.loads accepts a trailing CR, so the doubled CR only shows up
    in the bytes on disk and then in the next reader that splits on \\n), and
    removing the blank filter (each blank segment becomes a synthetic empty
    record in the audit)."""
    p = tmp_path / 'archeus-events.jsonl'
    first = '{"src":"a","msg":"accént 1","ts":1}'
    second = '{"src":"a","msg":"中文 2","ts":2}'
    tail = ('partial-fragment\r\n' + first + '\r\n\r\n' + second + '\n').encode('utf-8')
    body = b'head-' * 60 + tail
    p.write_bytes(body)
    seams = _Seams(getsize=lambda path: len(body)).attach(monkeypatch)
    monkeypatch.setattr(e, 'MAX_BYTES', 40)
    monkeypatch.setattr(e, '_KEEP_BYTES', len(tail))

    assert e._rotate(str(p)) is None
    out = p.read_bytes()
    assert out == (first + '\n' + second + '\n').encode('utf-8'), out
    assert b'\r' not in out, 'a CR survived into the audit file'
    assert out.count(b'\n') == 2, 'the tail did not get exactly one LF per record'
    assert seams.writes == [(str(p), (first + '\n' + second + '\n'))]
    # the project's one streaming reader is what a user of this file is,
    # so "complete byte record" means "iter_json parses it back unchanged"
    assert [r['msg'] for r in transcripts.iter_json(str(p))] == ['accént 1', '中文 2']


def test_shape_cap_keeps_the_newest_records_of_a_shape_in_chronological_order(monkeypatch):
    """events.py:173-185 — `for raw in reversed(lines)`, the `n >= _SHAPE_KEEP`
    skip, `keep.reverse()`. Catches: dropping the `reversed()` (the OLDEST half
    of the shape survives, which is the defect the cap exists to fix and which
    tests/test_events.py:178 cannot see), dropping `keep.reverse()` (survivors
    come back newest-first, so the audit reads backwards), turning `continue`
    into `break` (a shape at the cap ends the whole log there) and a count that
    lets cap+1 through."""
    monkeypatch.setattr(e, '_SHAPE_KEEP', 2)
    rows = [row_r53('drip', 'slow 1.1s', 1), row_r53('rare', 'head error', 2),
            row_r53('drip', 'slow 2.2s', 3), row_r53('drip', 'slow 3.3s', 4),
            row_r53('drip', 'slow 4.4s', 5), row_r53('rare', 'tail error', 6)]
    kept = e._thin(rows)
    assert kept == [rows[1], rows[3], rows[4], rows[5]], kept
    drips = [json.loads(r)['ts'] for r in kept if json.loads(r)['src'] == 'drip']
    assert drips == [4, 5], 'the cap kept the oldest of the shape, not the newest'
    assert len(drips) == e._SHAPE_KEEP
    ts = [json.loads(r)['ts'] for r in kept]
    assert ts == sorted(ts), 'the survivors were reordered'
    monkeypatch.setattr(e, '_SHAPE_KEEP', 3)
    assert e._thin(rows) == rows[1:]


def test_rotation_applies_the_shape_cap_to_the_tail_it_keeps(monkeypatch, tmp_path):
    """events.py:207 — `''.join(ln + '\\n' for ln in _thin(lines))`, the only place
    the cap is applied. Catches: the rewrite going ahead without `_thin` (the
    whole kept tail is written back, so one repeated warning owns the window
    again and the scarce error is the next thing evicted). Two candidates come
    close and neither sees it: tests/test_events.py:219 floods 4000 identical
    shapes but asserts only "kept tail <= MAX_BYTES and the rare message is in
    there", and the kept tail is _KEEP_BYTES (128 KB) <= MAX_BYTES with or
    without the cap; tests/test_r52_codex_cs_a.py::test_an_append_during_rotati
    on_survives wraps `events._thin` in a passthrough to smuggle a concurrent
    append in, so it proves the call site exists only as long as `_thin` is
    called, never what the rewrite does with the answer."""
    p = tmp_path / 'archeus-events.jsonl'
    flood = [row_r53('gui', 'slow %d.5s' % i, i) for i in range(30)]
    rare = row_r53('subprocess', 'claude exited 1: the one that matters', 999)
    body = ('\n'.join(flood + [rare]) + '\n').encode('utf-8')
    p.write_bytes(body)
    seams = _Seams(getsize=lambda path: len(body)).attach(monkeypatch)
    monkeypatch.setattr(e, 'MAX_BYTES', 10)
    monkeypatch.setattr(e, '_KEEP_BYTES', len(body) - 1)   # the tail is the whole file
    monkeypatch.setattr(e, '_SHAPE_KEEP', 3)

    assert e._rotate(str(p)) is None
    text = p.read_text(encoding='utf-8')
    kept = [json.loads(ln) for ln in text.split('\n') if ln]
    srcs = [k['src'] for k in kept]
    assert srcs.count('gui') == 3, 'the drip was not capped: %s' % srcs
    assert srcs.count('subprocess') == 1, 'the scarce error was thinned away'
    assert [k['ts'] for k in kept] == [27, 28, 29, 999], 'wrong members or wrong order'
    assert len(text.encode('utf-8')) < len(body) // 2, 'the rewrite did not shrink the log'
    assert seams.writes == [(str(p), text)]


def test_one_shape_from_two_sources_gets_two_allowances_and_integer_ids_stay_apart(
        monkeypatch):
    """events.py:176 — `k = (str(o.get('src', '')), _dedupe_shape(str(o.get('msg',
    ''))))`. Catches: forgetting `src` in the key (source b's slow warning is
    dropped because source a emitted the same shape first), and widening _NUMS
    to integers (an HTTP 429 and an HTTP 500 from one source become one shape,
    so under the cap one of the two failures disappears from the audit)."""
    monkeypatch.setattr(e, '_SHAPE_KEEP', 1)
    rows = [row_r53('a', 'slow 1.1s', 1), row_r53('b', 'slow 1.2s', 2),
            row_r53('a', 'slow 9.9s', 3), row_r53('a', 'HTTP 429 from upstream', 4),
            row_r53('a', 'HTTP 500 from upstream', 5), row_r53('b', 'HTTP 429 from upstream', 6)]
    kept = e._thin(rows)
    assert kept == rows[1:], kept
    msgs = [json.loads(r)['msg'] for r in kept]
    assert sum('slow' in m for m in msgs) == 2, 'the two sources shared one allowance'
    assert any('429' in m for m in msgs) and any('500' in m for m in msgs), \
        'integer-distinct failures were merged into one shape'
    assert sum('429' in m for m in msgs) == 2, 'the source of a 429 was folded away'


def test_thinning_is_idempotent_and_protects_the_rare_events_at_both_boundaries(
        monkeypatch):
    """events.py:171-185 — `seen`, `seen[k] = n + 1`, `keep.reverse()`. Catches:
    `seen[k] = n + 1` mutated to `seen[k] = 1` (a second pass over an already
    thin file drops every record past the first of a shape, so a rotation that
    runs twice a day keeps eating the audit), a cap that is applied to the
    boundaries as well as the middle, and a non-empty input returning [] where
    the empty input returns [] correctly."""
    monkeypatch.setattr(e, '_SHAPE_KEEP', 1)
    rows = [row_r53('rare', 'error at the head', 1)]
    rows += [row_r53('drip', 'slow %d.1s' % i, 2 + i) for i in range(5)]
    rows += [row_r53('rare', 'error at the tail', 99)]

    once = e._thin(rows)
    assert once == [rows[0], rows[-2], rows[-1]], once
    assert e._thin(once) == once, 'thinning is not idempotent'
    assert e._thin(e._thin(e._thin(once))) == once
    assert e._thin([]) == []
    monkeypatch.setattr(e, '_SHAPE_KEEP', 2)
    twice = e._thin(rows)
    assert twice == [rows[0], rows[-3], rows[-2], rows[-1]], twice
    assert e._thin(twice) == twice


def row_r53(src, msg, ts=0):
    """One event line exactly as `record()` would have written it."""
    return json.dumps({'ts': ts, 'lvl': 'error', 'src': src, 'msg': msg,
                       'detail': '', 'proj': ''}, ensure_ascii=False)
