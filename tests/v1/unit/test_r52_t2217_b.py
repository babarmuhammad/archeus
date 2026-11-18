"""T-2217 Qwen audit (broker and isolation), findings F7, F8, F9 and F11: one strict xfail
probe each. Every OS call is faked, so the file runs on any platform; F8 reads the
Windows boundary class and skips where that class does not exist.
"""

import threading

import pytest

from archeus.core.domain import ids
from archeus.node import broker as B
from archeus.node import isolation as iso

APPC = 'S-1-15-3-9-41'
RX = 0x1200A9


class _Boundary:
    def __init__(self):
        self.closed = []

    def create_job(self, execution_id):
        return object()

    def close_job(self, job):
        self.closed.append(job)


class _Node:
    id = 'probe-node'

    def _registry(self, line):
        pass


@pytest.mark.xfail(strict=True, reason='F7: teardown tests the Job table outside _state, '
                   'so a Job published after that test is never closed')
def test_teardown_that_races_job_creation_still_closes_the_job():
    boundary = _Boundary()
    a = iso.Isolation(_Node(), boundary=boundary, plan=lambda spec: None)
    a.record = lambda execution_id: None
    eid = ids.new_id('execution')
    real_create = boundary.create_job

    def create_while_teardown_runs(execution_id):
        racer = threading.Thread(target=a.teardown, args=(execution_id,),
                                 kwargs={'reason': 'ended'}, daemon=True)
        racer.start()
        racer.join(2)
        return real_create(execution_id)
    boundary.create_job = create_while_teardown_runs
    a._ensure_job(eid)
    assert a.held_job(eid) is None, 'a Job published after teardown found nothing is still held'


@pytest.mark.skipif(iso.WindowsBoundary is None, reason='the Windows boundary')
@pytest.mark.xfail(strict=True, reason='F8: _handles_of doubles the handle table with no '
                   'attempt cap and no size cap')
def test_the_handle_table_read_gives_up_after_a_bounded_number_of_attempts(monkeypatch):
    calls = []

    def never_big_enough(info_class, buf, size, ret_len):
        calls.append(size.value)
        if len(calls) > 6:
            raise RuntimeError('the handle table read asked for attempt %d' % len(calls))
        return iso.STATUS_INFO_LENGTH_MISMATCH

    def no_open(*args):
        raise AssertionError('the handle table read reached OpenProcess')
    monkeypatch.setattr(iso, '_NtQuerySystemInformation', never_big_enough)
    monkeypatch.setattr(iso, '_OpenProcess', no_open, raising=False)
    with pytest.raises(iso.IsolationUnavailable):
        iso.WindowsBoundary._handles_of(None, 4)
    assert len(calls) <= 6


@pytest.mark.xfail(strict=True, reason='F9: check_destination lets a resolver error that is '
                   'not OSError escape the lookup thread as a traceback on stderr')
def test_a_resolver_bug_is_a_502_with_no_thread_traceback(monkeypatch):
    hooks = []
    monkeypatch.setattr(threading, 'excepthook', hooks.append)

    def broken(host, port):
        raise UnicodeError('label empty or too long')
    with pytest.raises(B.Refused) as raised:
        B.check_destination(B.Upstream('https://api.example.com'), broken)
    assert raised.value.status == 502
    assert hooks == [], 'the lookup thread let an error escape'


@pytest.mark.xfail(strict=True, reason='F11: grant_established credits an allow ACE that an '
                   'explicit deny for the same SID blocks')
def test_an_explicit_deny_for_the_execution_blocks_the_grant():
    class Readers(iso.DaclReaders):
        def dacl(self, path):
            return [(iso.ACCESS_ALLOWED_ACE_TYPE, APPC, RX, 0),
                    (iso.ACCESS_DENIED_ACE_TYPE, APPC, iso.FILE_READ_DATA, 0)]
    assert Readers().grant_established('p', APPC, 'rx') is False
