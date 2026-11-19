"""T-2230 (qwen review F1-F6) probes for archeus/node. Each probe states the behaviour the
review says is missing. Strict xfail: a probe that starts passing (after a fix) must have its
marker removed in the same commit. Fakes only: no process, no native call, files in tmp_path."""

import hashlib
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.node import mxc_heartbeat as hb, mxc_ledger, mxc_schema
from archeus.node import mxc_watchdog as wd, mxc_watchdog_host as host_mod
from archeus.node.mxc_boundary import MxcBoundary
from archeus.node.mxc_context import MxcIsolationContext

EXEC = ids.new_id('execution')
DIGEST = 'a' * 64
CORE_PID, CORE_TIME = 900, 9000


class Recorder:
    def __getattr__(self, name):
        raise AssertionError('no OS call expected, got %s' % name)


def boundary(tmp_path):
    return MxcBoundary(ledger=mxc_ledger.Ledger(tmp_path / 'ledger'), jobs=Recorder(),
                       clock=lambda: 12.5, win32=None, sdk_root=None, pins=None,
                       schema_validator=None, process_reader=None)


@pytest.mark.xfail(strict=True, reason='F1: granted_to answers True for a sid never reserved; '
                   'pinned True by test_mxc_boundary.py:492 and test_gaps21 (owner question)')
def test_f1_a_path_is_not_granted_to_a_principal_that_was_never_reserved(tmp_path):
    b = boundary(tmp_path)
    sid = b.create_profile(EXEC)['sid']
    root = tmp_path / 'work'
    root.mkdir()
    assert b.grant_established(str(root), sid, 'rw') is True
    assert b.granted_to(str(root), 'psec:never-reserved') is False


def _own(ledger, name, pid=41, create_time=900):
    ledger.append(name, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    ledger.append(name, 'ownership', pid=pid, create_time=create_time,
                  requested_policy_digest=DIGEST, applied=[], observed={}, owned=[])


def _host(tmp_path, deadline_s=10.0):
    events, table, clock = [], {CORE_PID: CORE_TIME, 41: 900}, SimpleNamespace(now=100.0)
    ledger = mxc_ledger.Ledger(tmp_path / 'ledger')
    core = hb.Channel(tmp_path / 'chan')
    host = host_mod.WatchdogHost(
        channel=hb.Channel(tmp_path / 'chan'), clock=lambda: clock.now, deadline_s=deadline_s,
        core=(CORE_PID, CORE_TIME), identity_reader=table.get,
        terminate=lambda pid, t: events.append(('terminate', pid, t)) or True,
        engage_sentinel=lambda: events.append(('sentinel',)) or True, journals=ledger.journals)
    return SimpleNamespace(host=host, core=core, ledger=ledger, events=events, table=table)


def _register(env, name='e1-p1'):
    _own(env.ledger, name)
    env.core.append({'kind': 'register', 'execution_id': name, 'pid': 41,
                     'create_time': 900})


@pytest.mark.xfail(strict=True, reason='F2: one malformed channel line makes the host stop a '
                   'live Core (pinned by test_gaps5_node_watchdog_host_tick.py)')
def test_f2_a_damaged_channel_line_does_not_stop_a_live_core(tmp_path):
    env = _host(tmp_path)
    _register(env)
    assert env.host.tick() == wd.ARMED
    with open(env.core.path, 'ab') as stream:
        stream.write(b'oops\n')
    env.host.tick()
    assert ('terminate', CORE_PID, CORE_TIME) not in env.events


@pytest.mark.xfail(strict=True, reason='F2: a deadline of 0 raises out of _register, is caught '
                   'as a channel fault and terminates a live Core')
def test_f2_a_bad_deadline_does_not_stop_a_live_core(tmp_path):
    env = _host(tmp_path, deadline_s=0)
    _register(env)
    env.host.tick()
    assert ('terminate', CORE_PID, CORE_TIME) not in env.events


@pytest.mark.xfail(strict=True, reason='F3: a frozen beat timestamp reads as silence and fires '
                   'the watch on a Core that keeps beating')
def test_f3_beats_with_advancing_sequence_keep_the_watch_alive():
    now, beats = [100.0], []
    seq = iter(range(1, 100))
    dog = wd.Watchdog(clock=lambda: now[0], deadline_s=10.0,
                      channel=lambda: [beats.pop(0) for _ in range(len(beats))],
                      core_alive=lambda: True, identity_reader=lambda pid: 70,
                      kill=lambda *args: True)
    dog.record({'execution_id': 'e1', 'pid': 7, 'create_time': 70, 'job_ref': 'e1'})
    for _ in range(5):
        now[0] += 5.0
        beats.append({'seq': next(seq), 'sent_at': 100.0})
        dog.tick()
    assert dog.state is wd.ARMED, dog.reason


@pytest.mark.xfail(strict=True, reason='F4: an anchor counts a prefix, so a record appended past '
                   'the anchored count reads as clean (pinned by test_mxc_ledger_tamper.py)')
def test_f4_a_record_appended_past_the_anchor_is_invalid(tmp_path):
    led = mxc_ledger.Ledger(tmp_path)
    led.append('e1', 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
               observed={})
    led.append('e1', 'ownership', pid=41, create_time=900, requested_policy_digest=DIGEST,
               applied=[], observed={}, owned=[])
    anchored = (tmp_path / 'e1.jsonl').read_bytes()
    anchor = (2, hashlib.sha256(anchored.splitlines(keepends=True)[-1]).hexdigest())
    led.append('e1', 'quarantine', reason='probe')
    data = (tmp_path / 'e1.jsonl').read_bytes()
    assert mxc_ledger.read_records(data, 'e1', anchor=anchor)[1] is True


@pytest.mark.xfail(strict=True, reason='F5: a sub-millisecond timeout_s rounds down to a 0 ms '
                   'deadline')
def test_f5_a_tiny_timeout_is_never_a_zero_deadline():
    ctx = MxcIsolationContext.__new__(MxcIsolationContext)
    ctx.request = SimpleNamespace(limits={'timeout_s': 0.0009})
    assert ctx._limits()['timeout_ms'] >= 1


@pytest.mark.xfail(strict=True, reason='F6: a non-numeric minimum passes _audit and raises '
                   'TypeError on every value')
def test_f6_a_non_numeric_bound_is_refused_when_the_validator_is_built():
    with pytest.raises(mxc_schema.SchemaError):
        mxc_schema.validator({'type': 'number', 'minimum': '5'})


@pytest.mark.xfail(strict=True, reason='F6: uniqueItems is not typed, so a string is silently '
                   'not enforced (pinned by test_gaps2_node_mxc_schema.py:36, owner question)')
def test_f6_a_non_boolean_unique_items_is_refused_when_the_validator_is_built():
    with pytest.raises(mxc_schema.SchemaError):
        mxc_schema.validator({'type': 'array', 'uniqueItems': 'true'})
