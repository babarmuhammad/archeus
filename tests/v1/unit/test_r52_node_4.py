"""archeus/node/mxc_heartbeat.py (the Core-to-host channel and the proxy's status window),
archeus/node/mxc_watchdog.py (the deadline, replay, clock and kill rules) and
archeus/node/mxc_resources.py (record shape, grants, observation and separation). Clocks, process
readers and the kill are injected fakes; the channel lives under pytest's tmp_path. A strict
xfail marks a real defect."""

import math

import pytest

from archeus.node import mxc_heartbeat, mxc_resources, mxc_watchdog
from archeus.node.pv20_switches import Pv20Switches

OPEN = Pv20Switches(**{f: True for f in Pv20Switches.__dataclass_fields__})
JOB = {'execution_id': 'exe_1', 'pid': 7, 'create_time': 100, 'job_ref': 'job-1'}


# ── heartbeat channel and sender ──


def test_a_stepped_clock_backwards_never_moves_the_heartbeat_back(tmp_path):
    channel = mxc_heartbeat.Channel(tmp_path)
    times = iter([10.0, 5.0, 12.0])
    sender = mxc_heartbeat.HeartbeatSender(channel, lambda: next(times), switches=OPEN)
    for _ in range(3):
        sender.beat()
    sent = [m['sent_at'] for m in channel.read()]
    assert sent == [10.0, 10.0, 12.0]


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), True, '5'],
                         ids=['nan', 'inf', 'bool', 'text'])
def test_a_heartbeat_clock_that_is_not_a_finite_number_is_refused(tmp_path, bad):
    sender = mxc_heartbeat.HeartbeatSender(mxc_heartbeat.Channel(tmp_path), lambda: bad,
                                           switches=OPEN)
    with pytest.raises(ValueError):
        sender.beat()


def test_a_last_line_still_being_written_waits_for_its_newline(tmp_path):
    channel = mxc_heartbeat.Channel(tmp_path)
    full = b'{"kind":"beat","seq":1,"sent_at":1.0}\n'
    partial = b'{"kind":"beat","seq":2,"sent_at":2.0}'
    (tmp_path / 'channel.jsonl').write_bytes(full + partial)
    assert [m['seq'] for m in channel.read()] == [1]
    assert channel.offset == len(full)
    (tmp_path / 'channel.jsonl').write_bytes(full + partial + b'\n')
    assert [m['seq'] for m in channel.read()] == [2]


def test_a_channel_that_shrank_since_it_was_read_is_refused(tmp_path):
    channel = mxc_heartbeat.Channel(tmp_path)
    (tmp_path / 'channel.jsonl').write_bytes(b'{"kind":"beat","seq":1,"sent_at":1.0}\n')
    channel.read()
    (tmp_path / 'channel.jsonl').write_bytes(b'')
    with pytest.raises(ValueError, match='shrank'):
        channel.read()


def test_a_channel_that_vanished_after_a_read_is_refused(tmp_path):
    channel = mxc_heartbeat.Channel(tmp_path)
    (tmp_path / 'channel.jsonl').write_bytes(b'{"kind":"beat","seq":1,"sent_at":1.0}\n')
    channel.read()
    (tmp_path / 'channel.jsonl').unlink()
    with pytest.raises(ValueError, match='vanished'):
        channel.read()


def test_a_non_finite_number_in_a_channel_line_is_refused(tmp_path):
    (tmp_path / 'channel.jsonl').write_bytes(b'{"kind":"beat","seq":1,"sent_at":NaN}\n')
    with pytest.raises(ValueError):
        mxc_heartbeat.Channel(tmp_path).read()


@pytest.mark.parametrize('message', [
    {'kind': 'beat', 'seq': 1, 'sent_at': 1.0, 'extra': 1},
    {'kind': 'register', 'execution_id': 'exe_1', 'pid': 7},
    {'kind': 'shutdown'},
    {'seq': 1, 'sent_at': 1.0},
], ids=['extra-field', 'missing-field', 'unknown-kind', 'no-kind'])
def test_a_channel_message_that_is_not_one_of_the_kinds_is_refused_on_append(tmp_path, message):
    with pytest.raises(ValueError):
        mxc_heartbeat.Channel(tmp_path).append(message)


def test_a_proxy_status_exactly_at_the_age_limit_passes_and_one_tick_past_is_stale(tmp_path):
    channel = mxc_heartbeat.Channel(tmp_path)
    channel.write_status({'at': 100.0, 'state': 'ARMED', 'recorded': [], 'rejected': {}})
    now = [102.0]
    proxy = mxc_heartbeat.WatchdogProxy(channel, lambda: now[0], max_age_s=2.0, switches=OPEN)
    assert proxy.record(JOB) is True
    now[0] = 102.001
    with pytest.raises(mxc_watchdog.WatchdogUnavailable, match='stale'):
        proxy.record(dict(JOB, execution_id='exe_2', job_ref='job-2'))


def test_a_proxy_whose_host_has_fired_refuses_a_new_launch(tmp_path):
    channel = mxc_heartbeat.Channel(tmp_path)
    channel.write_status({'at': 100.0, 'state': 'FIRED', 'recorded': [], 'rejected': {}})
    proxy = mxc_heartbeat.WatchdogProxy(channel, lambda: 100.0, max_age_s=2.0, switches=OPEN)
    with pytest.raises(mxc_watchdog.WatchdogUnavailable, match='the host is FIRED'):
        proxy.record(JOB)


def test_a_proxy_status_whose_time_is_a_bool_is_unreadable(tmp_path):
    channel = mxc_heartbeat.Channel(tmp_path)
    channel.write_status({'at': True, 'state': 'ARMED', 'recorded': [], 'rejected': {}})
    proxy = mxc_heartbeat.WatchdogProxy(channel, lambda: 1.0, max_age_s=2.0, switches=OPEN)
    with pytest.raises(mxc_watchdog.WatchdogUnavailable, match='unreadable'):
        proxy.record(JOB)


@pytest.mark.parametrize('bad', [0, -1.0, float('nan'), True], ids=['zero', 'negative', 'nan',
                                                                    'bool'])
def test_a_proxy_whose_age_bound_is_not_a_positive_number_is_refused(tmp_path, bad):
    with pytest.raises(mxc_watchdog.WatchdogUnavailable):
        mxc_heartbeat.WatchdogProxy(mxc_heartbeat.Channel(tmp_path), lambda: 1.0,
                                    max_age_s=bad, switches=OPEN)


# ── watchdog ──


class Rig:
    def __init__(self, deadline=10.0, alive=True, identity=100, kill_result=True):
        self.now, self.beats, self.alive, self.identity = 0.0, [], alive, identity
        self.killed, self.kill_result = [], kill_result

        def read_identity(pid):
            if isinstance(self.identity, Exception):
                raise self.identity
            return self.identity
        self.dog = mxc_watchdog.Watchdog(
            clock=lambda: self.now, deadline_s=deadline, channel=lambda: list(self.beats),
            core_alive=lambda: self.alive, identity_reader=read_identity,
            kill=lambda ref: self.killed.append(ref) or self.kill_result)


def _beat(seq, sent_at):
    return {'seq': seq, 'sent_at': sent_at}


def test_silence_fires_exactly_at_the_deadline_and_not_a_moment_before():
    rig = Rig(deadline=10.0)
    rig.dog.record(JOB)
    rig.now = 9.999
    assert rig.dog.tick() == mxc_watchdog.ARMED
    rig.now = 10.0
    assert rig.dog.tick() == mxc_watchdog.FIRED
    assert rig.dog.reason == 'core_silent' and rig.killed == ['job-1']


def test_the_quiet_window_restarts_from_the_last_beat_not_from_arming():
    rig = Rig(deadline=10.0)
    rig.dog.record(JOB)
    rig.beats = [_beat(1, 5.0)]
    rig.now = 5.0
    assert rig.dog.tick() == mxc_watchdog.ARMED
    rig.beats = []
    rig.now = 14.999
    assert rig.dog.tick() == mxc_watchdog.ARMED
    rig.now = 15.0
    assert rig.dog.tick() == mxc_watchdog.FIRED


def test_a_clock_that_runs_backwards_leaves_the_watchdog_uncertain_and_kills_nothing():
    rig = Rig()
    rig.dog.record(JOB)
    rig.now = 5.0
    rig.dog.tick()
    rig.now = 4.0
    assert rig.dog.tick() == mxc_watchdog.UNCERTAIN
    assert rig.dog.reason == 'malformed clock observation' and rig.killed == []


def test_a_dead_core_fires_at_once_and_kills_the_recorded_job():
    rig = Rig(alive=False)
    rig.dog.record(JOB)
    assert rig.dog.tick() == mxc_watchdog.FIRED and rig.dog.reason == 'core_dead'
    assert rig.killed == ['job-1']


def test_a_pid_now_holding_another_creation_time_is_skipped_and_never_killed():
    rig = Rig(alive=False, identity=999)
    rig.dog.record(JOB)
    rig.dog.tick()
    assert rig.killed == []
    assert rig.dog.verdicts[0]['verdict'] == mxc_watchdog.SKIPPED_REUSED_PID


def test_a_kill_that_raises_leaves_the_watchdog_uncertain():
    rig = Rig(alive=False)
    rig.dog.kill = lambda ref: (_ for _ in ()).throw(OSError('denied'))
    rig.dog.record(JOB)
    assert rig.dog.tick() == mxc_watchdog.UNCERTAIN
    assert rig.dog.verdicts[0]['verdict'] == mxc_watchdog.KILL_FAILED


def test_an_identity_read_that_raises_is_uncertain_and_no_kill_is_requested():
    rig = Rig(alive=False, identity=OSError('gone'))
    rig.dog.record(JOB)
    assert rig.dog.tick() == mxc_watchdog.UNCERTAIN
    assert rig.dog.reason == 'identity read failed' and rig.killed == []


def test_a_heartbeat_sequence_seen_again_on_a_later_tick_is_a_replay():
    rig = Rig()
    rig.dog.record(JOB)
    rig.now = 1.0
    rig.beats = [_beat(1, 1.0)]
    assert rig.dog.tick() == mxc_watchdog.ARMED
    rig.now = 2.0
    rig.beats = [_beat(1, 1.0)]
    assert rig.dog.tick() == mxc_watchdog.UNCERTAIN
    assert rig.dog.reason == 'replayed heartbeat sequence'


@pytest.mark.xfail(strict=True, reason="defect: archeus/node/mxc_watchdog.py:132-140 tick() "
                   "checks each heartbeat against last_seq, which is only moved after the whole "
                   "batch, so a sequence repeated inside one batch is accepted")
def test_a_heartbeat_sequence_repeated_inside_one_batch_is_refused():
    rig = Rig()
    rig.dog.record(JOB)
    rig.now = 1.0
    rig.beats = [_beat(1, 1.0), _beat(1, 1.0)]
    assert rig.dog.tick() == mxc_watchdog.UNCERTAIN
    assert rig.dog.reason == 'replayed heartbeat sequence'


def test_a_heartbeat_stamped_after_the_watchdogs_own_clock_is_uncertain():
    rig = Rig()
    rig.dog.record(JOB)
    rig.now = 5.0
    rig.beats = [_beat(1, 6.0)]
    assert rig.dog.tick() == mxc_watchdog.UNCERTAIN
    assert rig.dog.reason == 'heartbeat outside the armed clock window'


def test_nothing_can_be_recorded_once_the_watch_has_fired():
    rig = Rig(alive=False)
    rig.dog.record(JOB)
    rig.dog.tick()
    with pytest.raises(mxc_watchdog.WatchdogUnavailable, match='cannot record a job'):
        rig.dog.record(dict(JOB, execution_id='exe_2', job_ref='job-2'))


def test_a_second_record_with_the_same_execution_or_job_ref_is_refused():
    rig = Rig()
    rig.dog.record(JOB)
    with pytest.raises(mxc_watchdog.WatchdogUnavailable, match='execution already'):
        rig.dog.record(dict(JOB, job_ref='job-2'))
    with pytest.raises(mxc_watchdog.WatchdogUnavailable, match='job ref already'):
        rig.dog.record(dict(JOB, execution_id='exe_2'))


@pytest.mark.parametrize('deadline', [0, -5, float('nan'), True, math.inf],
                         ids=['zero', 'negative', 'nan', 'bool', 'inf'])
def test_a_deadline_that_is_not_a_positive_finite_number_is_refused_at_construction(deadline):
    with pytest.raises(mxc_watchdog.WatchdogUnavailable):
        Rig(deadline=deadline)


# ── resources ──


def _observed(**over):
    facts = dict(pid=7, create_time=100, backend='mxc', tier='t1',
                 effective_grants=[{'resource': 'C:/ws', 'access': 'rw'}],
                 workload_identity='wl', capability_sids=[], )
    facts.update(over)
    return facts


PLANNED = {'backend': 'mxc', 'tier': 't1', 'grants': [{'resource': 'C:/ws', 'access': 'rw'}]}
APPLIED = [{'resource': 'C:/ws', 'access': 'rw'}]


def _build(**over):
    args = dict(execution_id='exe_1', pid=7, create_time=100, planned=PLANNED, applied=APPLIED,
                observed=_observed())
    args.update(over)
    return mxc_resources.build_record(**args)


@pytest.mark.parametrize('pid', [True, 0, -3], ids=['bool', 'zero', 'negative'])
def test_a_pid_that_is_not_a_positive_int_is_refused(pid):
    with pytest.raises(mxc_resources.ResourceRecordError):
        _build(pid=pid, observed=None)


def test_a_creation_time_that_is_negative_is_refused():
    with pytest.raises(mxc_resources.ResourceRecordError):
        _build(create_time=-1, observed=None)


@pytest.mark.parametrize('access', ['RW', 'rwx', ''], ids=['case', 'extra', 'empty'])
def test_an_unknown_grant_access_is_refused_and_never_defaulted(access):
    planned = dict(PLANNED, grants=[{'resource': 'C:/ws', 'access': access}])
    with pytest.raises(mxc_resources.ResourceRecordError):
        _build(planned=planned, applied=[], observed=None)


def test_the_same_grant_written_with_a_trailing_separator_is_a_duplicate():
    planned = dict(PLANNED, grants=[{'resource': 'C:/ws', 'access': 'rw'},
                                    {'resource': 'C:/ws/', 'access': 'ro'}])
    with pytest.raises(mxc_resources.ResourceRecordError, match='duplicate grant'):
        _build(planned=planned, applied=[], observed=None)


@pytest.mark.parametrize('resource', ['C:/ws\n', 'C:/ws\x1b', ' C:/ws', 'C:/w s'],
                         ids=['newline', 'escape', 'leading-space', 'inner-space'])
def test_a_grant_resource_with_a_control_or_space_is_refused(resource):
    planned = dict(PLANNED, grants=[{'resource': resource, 'access': 'rw'}])
    with pytest.raises(mxc_resources.ResourceRecordError):
        _build(planned=planned, applied=[], observed=None)


def test_planned_facts_passed_as_the_applied_facts_object_are_refused():
    with pytest.raises(mxc_resources.ResourceRecordError, match='separate'):
        mxc_resources.build_record(execution_id='exe_1', pid=7, create_time=100,
                                   planned=PLANNED, applied=PLANNED, observed=None)


def test_an_observation_of_another_process_is_refused_at_build():
    with pytest.raises(mxc_resources.ResourceRecordError, match='observed pid'):
        _build(observed=_observed(pid=8))


def test_an_effective_policy_that_differs_from_the_requested_one_is_refused():
    rec = _build(observed=_observed(effective_grants=[{'resource': 'C:/ws', 'access': 'ro'}]))
    with pytest.raises(mxc_resources.ResourceRecordError, match='differs'):
        mxc_resources.effective_policy(rec)


def test_a_capability_sid_without_a_writable_request_is_reported():
    rec = _build(planned=dict(PLANNED, grants=[{'resource': 'C:/ws', 'access': 'ro'}]),
                 applied=[{'resource': 'C:/ws', 'access': 'ro'}],
                 observed=_observed(effective_grants=[{'resource': 'C:/ws', 'access': 'ro'}],
                                    capability_sids=['S-1-15-3-1']))
    assert any('capability SID' in d for d in mxc_resources.observed_matches_requested(rec))


def test_records_of_one_execution_seen_under_two_process_identities_are_reported():
    a = _build()
    b = _build(pid=8, create_time=200, observed=_observed(pid=8, create_time=200))
    problems = mxc_resources.separation_problems([a, b])
    assert problems == ['execution exe_1: execution id reused by another process']


def test_a_record_without_observation_has_unverified_separation():
    problems = mxc_resources.separation_problems([_build(observed=None)])
    assert problems == ['execution exe_1: observation missing, separation unverified']


@pytest.mark.xfail(strict=True, reason="defect: archeus/node/mxc_resources.py:209-227 "
                   "separation_problems checks each execution id alone, so two executions "
                   "recorded against one process (same pid and creation time) raise no problem")
def test_two_executions_recorded_against_one_process_are_reported():
    a = _build()
    b = _build(execution_id='exe_2')
    assert mxc_resources.separation_problems([a, b]) != []
