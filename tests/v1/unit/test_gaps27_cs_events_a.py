"""T-1832: probes for claude_sessions/events.py branches no existing test pins.

Source lines leaned on: events.py 61 (_NUMS), 81 (_dedupe_shape), 93-126 (record:
redaction and truncation 100-114, the append 116-118, rotation call 123), 129-141
(read), 157-177 (_thin), 180-205 (_rotate: size check 184, tail cut 187-190, splitlines
195, rewrite 197-203), 210-236 (_fmt_time, _lines); transcripts.py 37 (errors='replace'),
48 (BOM strip), 52 (json.loads, torn lines skipped).

Already pinned elsewhere and not repeated: tests/test_events.py, tests/test_gaps20_events_a.py,
tests/test_gaps6_claude_sessions_events_a.py, tests/test_gaps22_rotate_a.py.

Fakes: tmp_path only. The log path is redirected with monkeypatch on events.path and the
memo is reset per test. The clock is real. No process, no socket.
"""

import json
import os
import time

import pytest

from claude_sessions import events as e


@pytest.fixture
def log(monkeypatch, tmp_path):
    p = tmp_path / 'archeus-events.jsonl'
    monkeypatch.setattr(e, 'path', lambda: str(p))
    monkeypatch.setattr(e, '_recent', {})
    return p


def _row(ts, src, msg, lvl='info'):
    return json.dumps({'ts': ts, 'lvl': lvl, 'src': src, 'msg': msg,
                       'detail': '', 'proj': ''}, ensure_ascii=False)


def _records_totalling(total, n, src='s'):
    """n valid records whose bytes sum to exactly `total`, all ASCII, distinct src."""
    def line(i, pad):
        return (json.dumps({'ts': i, 'lvl': 'info', 'src': '%s%d' % (src, i),
                            'msg': 'm' * pad}) + '\n').encode('utf-8')
    out = [line(i, 10) for i in range(n - 1)]
    base = len(line(n - 1, 10))
    rem = total - sum(map(len, out))
    assert rem >= base
    out.append(line(n - 1, 10 + rem - base))
    body = b''.join(out)
    assert len(body) == total
    return body


def _fill_to(p, until):
    lines, total, i = [], 0, 0
    while total < until:
        b = (_row(i, 'f%d' % i, 'filler') + '\n').encode('utf-8')
        lines.append(b)
        total += len(b)
        i += 1
    p.write_bytes(b''.join(lines))


def test_a_bom_and_crlf_log_reads_every_record(log):
    """transcripts.py:48 strips a leading BOM; text-mode reading takes CRLF."""
    body = [_row(1, 'a', 'first'), _row(2, 'a', 'second')]
    log.write_bytes(b'\xef\xbb\xbf' + ('\r\n'.join(body) + '\r\n').encode('utf-8'))
    assert [r['msg'] for r in e.read()] == ['second', 'first']


def test_wrong_types_and_non_objects_do_not_stop_read_or_thin(log):
    """transcripts.py:52-56 drops non-dict JSON; events.py:166-170 falls back to a
    raw-line key for anything _thin cannot index; _lines (events.py:217-236) renders
    non-string fields through str()."""
    weird = json.dumps({'ts': 'soon', 'lvl': 7, 'src': None, 'msg': ['x'],
                        'detail': {}, 'proj': 1}, ensure_ascii=False)
    lines = ['[1, 2]', '"text"', 'null', '5', weird, _row(3, 'a', 'fine')]
    log.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    rows = e.read()
    assert len(rows) == 2 and rows[0]['msg'] == 'fine'
    assert len(e._thin(lines)) == len(lines)
    assert e._lines(rows, 80)


def test_a_newline_or_control_in_a_message_cannot_forge_a_record(log):
    """events.py:110-114 json.dumps escapes \\n, \\r and every C0 control, so one
    record stays one physical line whatever the message carries."""
    hostile = 'real\n{"ts": 1, "lvl": "error", "src": "forged", "msg": "fake"}\r\x1b[2J\x00'
    assert e.record('src', hostile) is True
    raw = log.read_bytes().rstrip(b'\r\n')
    assert b'\n' not in raw and b'\r' not in raw and b'\x1b' not in raw
    rows = e.read()
    assert len(rows) == 1 and rows[0]['src'] == 'src'
    assert rows[0]['msg'].startswith('real\n{')


def test_a_u2028_inside_a_record_reads_back_intact_before_rotation(log):
    """events.py:110 writes U+2028 raw (ensure_ascii=False); text-mode line iteration
    splits only on newline characters, so the reader keeps the record whole."""
    assert e.record('src', 'left right') is True
    assert [r['msg'] for r in e.read()] == ['left right']


@pytest.mark.parametrize('ch', ['\x0b', '\x0c', '\x1b', '\x1c', '\x1d', '\x1e'])
def test_c0_controls_in_a_message_survive_rotation(log, ch):
    """json.dumps escapes every C0 control, so events.py:195 splitlines never sees
    them raw and the record crosses the rotation rewrite unchanged."""
    _fill_to(log, e.MAX_BYTES - 50)
    assert e.record('target', 'a%sb' % ch) is True
    assert os.path.getsize(log) <= e.MAX_BYTES
    assert 'a%sb' % ch in [r['msg'] for r in e.read(limit=10000)]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: events.py:195 str.splitlines breaks a record at U+2028 '
                          'and U+0085, which events.py:110 writes raw; the rewrite at '
                          'events.py:197 joins the halves with a newline, both fail to parse '
                          'and the event is lost on rotation')
@pytest.mark.parametrize('ch', [' ', '\x85'])
def test_line_separators_inside_a_message_survive_rotation(log, ch):
    _fill_to(log, e.MAX_BYTES - 50)
    assert e.record('target', 'a%sb' % ch) is True
    assert 'a%sb' % ch in [r['msg'] for r in e.read(limit=10000)]


def test_bad_and_future_timestamps_survive_rotation(log):
    """events.py:184-203 never inspects ts: rotation keeps rows whose ts is a string,
    negative, or in 2100. events.py:189 keeps the tail, so the rows at the end stay."""
    head = ('{"ts": 0, "lvl": "info", "src": "old", "msg": "' + 'o' * e.MAX_BYTES
            + '"}\n').encode('utf-8')
    special = [
        json.dumps({'ts': 'soon', 'lvl': 'warn', 'src': 'clock', 'msg': 'bad ts'}),
        json.dumps({'ts': 4102444800, 'lvl': 'info', 'src': 'future', 'msg': 'future ts'}),
        json.dumps({'ts': -5, 'lvl': 'info', 'src': 'neg', 'msg': 'negative ts'}),
    ]
    log.write_bytes(head + _records_totalling(e._KEEP_BYTES, 400, src='r')
                    + ('\n'.join(special) + '\n').encode('utf-8'))
    e._rotate(str(log))
    assert len(log.read_bytes()) <= e.MAX_BYTES
    msgs = {r['msg'] for r in e.read(limit=10000)}
    assert {'bad ts', 'future ts', 'negative ts'} <= msgs


def test_a_log_exactly_at_the_cap_is_left_alone(log):
    """events.py:184 is `<=`: a file of exactly MAX_BYTES is not rewritten."""
    body = _records_totalling(e.MAX_BYTES, 300)
    log.write_bytes(body)
    e._rotate(str(log))
    assert log.read_bytes() == body


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: events.py:190 the cut keeps only what follows the first '
                          'newline even when the cut landed on a line start, so one whole '
                          'record at the head of the kept tail is dropped')
def test_a_cut_on_a_line_start_keeps_the_first_whole_record(log):
    head = ('{"ts": 0, "lvl": "info", "src": "old", "msg": "' + 'o' * e.MAX_BYTES
            + '"}\n').encode('utf-8')
    log.write_bytes(head + _records_totalling(e._KEEP_BYTES, 400, src='r'))
    e._rotate(str(log))
    assert 'r0' in [r['src'] for r in e.read(limit=10000)]


def test_a_failed_swap_leaves_the_old_log_whole(log, monkeypatch):
    """events.py:200-203 writes a sibling and swaps it in; a refused swap must leave
    the audit as it was and must not raise out of _rotate (events.py:204-205)."""
    log.write_bytes(_records_totalling(e.MAX_BYTES + 4096, 300))
    before = log.read_bytes()

    def refuse(src, dst):
        raise OSError('swap refused')

    monkeypatch.setattr(e.os, 'replace', refuse)
    e._rotate(str(log))
    assert log.read_bytes() == before


def test_rotating_a_missing_log_is_silent(tmp_path):
    missing = tmp_path / 'absent.jsonl'
    e._rotate(str(missing))
    assert not missing.exists()


def test_undecodable_bytes_do_not_hide_the_neighbouring_records(log):
    """transcripts.py:37 opens with errors='replace', so a bad byte inside one record
    costs that record's character, not its neighbours."""
    log.write_bytes(_row(1, 'a', 'first').encode('utf-8') + b'\n'
                    + b'{"ts": 2, "lvl": "info", "src": "a", "msg": "bad \xff byte"}\n'
                    + _row(3, 'a', 'third').encode('utf-8') + b'\n')
    rows = e.read()
    assert [r['ts'] for r in rows] == [3, 2, 1]
    assert rows[1]['msg'] == 'bad � byte'


def test_a_lone_surrogate_is_refused_and_the_file_is_untouched(log):
    """events.py:117-118 encodes the whole line before writing, so an unpaired
    surrogate fails inside the try (events.py:125-126) with no partial bytes and no
    memo entry. The event is dropped, which the contract allows: it never raises."""
    assert e.record('before', 'first') is True
    before = log.read_bytes()
    assert e.record('src', 'bad \ud800 path') is False
    assert log.read_bytes() == before
    assert e.record('src', 'after') is True


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: events.py:117-118 append does not check for a torn tail, '
                          'so a record written after a partial write is glued onto the '
                          'fragment and transcripts.py:52 drops both')
def test_a_record_after_a_torn_tail_is_not_glued_onto_it(log):
    """A write cut short (disk full, killed process) leaves a fragment with no newline.
    events.py:117-118 appends with no check, so the next record joins the fragment on
    one line and transcripts.py:52 drops both."""
    log.write_bytes(b'{"ts": 1, "lvl": "info", "src": "a", "msg": "torn')
    assert e.record('src', 'after the crash') is True
    assert [r['msg'] for r in e.read()] == ['after the crash']


def test_a_credential_in_any_field_is_gone_from_the_file(log):
    """events.py:100, 103, 113, 114 redact msg, src, detail and proj before any
    byte is written; the secret patterns come from archeus/core/redact.py."""
    token_gh = 'ghp_' + 'A' * 36
    token_aws = 'AKIA' + 'B' * 16
    jwt = 'eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl'
    msg = ('auth failed: Bearer ' + 'q' * 20
           + ' via https://deploy:Hunter2Hunter2@git.example.test/x password=Tr0ub4dor3xyz')
    detail = token_gh + ' ' + token_aws + ' ' + jwt
    assert e.record('llm sk-ant-' + 'Z' * 30, msg, detail=detail,
                    proj='proj ' + 'Y' * 30) is True
    raw = log.read_text(encoding='utf-8')
    for secret in ('Hunter2Hunter2', 'Tr0ub4dor3xyz', token_gh, token_aws,
                   'eyJhbGciOi', 'Z' * 30, 'q' * 20):
        assert secret not in raw, secret
    row = json.loads(raw)
    assert '[redacted]' in row['msg'] and 'git.example.test' in row['msg']


def test_a_record_carries_an_integer_wall_clock_second(log):
    """events.py:110 writes round(now): an int, inside the call's own second."""
    before = time.time()
    assert e.record('clock', 'tick') is True
    after = time.time()
    ts = e.read()[0]['ts']
    assert isinstance(ts, int) and before - 1 <= ts <= after + 1


def test_repeated_decimals_collapse_to_one_event(log):
    """events.py:61 and 81 fold a decimal to '#', so a measurement that drifts in
    the decimal is one dedupe key inside the window."""
    assert e.record('clock', 'drift -1.25 ms') is True
    assert e.record('clock', 'drift -3.5 ms') is False
    assert len(e.read()) == 1


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: events.py:61 and 81 collapse every dotted number run, '
                          'so distinct IPv4 addresses or version strings share one dedupe '
                          'key and the second distinct event is dropped inside the window')
@pytest.mark.parametrize('first, second', [
    ('connect to 10.0.0.1 refused', 'connect to 192.168.1.1 refused'),
    ('plugin 1.2.3 failed', 'plugin 9.9.3 failed'),
])
def test_distinct_dotted_identities_are_not_one_dedupe_key(log, first, second):
    assert e.record('net', first) is True
    assert e.record('net', second) is True
    assert len(e.read()) == 2
