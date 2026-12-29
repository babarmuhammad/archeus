"""The Core to watchdog-host channel (PV-20 B13): Core's heartbeats, the registration of
each live launch, and the host's published status, in one Core-private directory.

Core writes an append-only line file and reads one status file; the host reads the lines
and writes the status. Nothing here is a grant to an execution: the directory is Core's
and no execution is ever given a path to it. The host still trusts no line: a
registration is checked against the ledger before it is watched.

Both ends are closed by `HEARTBEAT_ENABLED`; nothing in production sets it.
"""

import json
import math
import os
import re
import threading
import time

from claude_sessions import config

from . import mxc_watchdog
from .attest import _finite
from .pv20_switches import checked

HEARTBEAT_ENABLED = False

ANSWER_POLL_S = 0.05
# Windows refuses an open made while the host's write replaces the file
STATUS_READS, STATUS_RETRY_S = 5, 0.01

KINDS = {'beat': {'kind', 'seq', 'sent_at'},
         'register': {'kind', 'execution_id', 'pid', 'create_time'},
         'stand_down': {'kind', 'execution_id', 'reason'}}


def _no_constant(name):
    raise ValueError('malformed channel message')


def _well_formed(message):
    kind = message.get('kind')
    return isinstance(kind, str) and kind in KINDS and set(message) == KINDS[kind]


class Channel:
    def __init__(self, root):
        self.root = os.fspath(root)
        os.makedirs(self.root, exist_ok=True)
        self.path = os.path.join(self.root, 'channel.jsonl')
        self.status_path = os.path.join(self.root, 'status.json')
        self.offset = 0
        self.damaged = 0
        self._lock = threading.Lock()

    def append(self, message):
        if not _well_formed(message):
            raise ValueError('malformed channel message')
        line = json.dumps(message, sort_keys=True, separators=(',', ':'), allow_nan=False)
        with self._lock, open(self.path, 'ab') as stream:
            stream.write(line.encode('ascii') + b'\n')

    def read(self):
        """The messages appended since the last read. A last line with no newline yet is
        still being written and waits; a shorter file than was read raises. A line that is
        not a well-formed message is skipped and counted in `damaged`: it must not wedge the
        reader, because the good lines after it are the heartbeats that keep a live Core watched."""
        with self._lock:
            try:
                with open(self.path, 'rb') as stream:
                    stream.seek(0, os.SEEK_END)
                    if stream.tell() < self.offset:
                        raise ValueError('the channel shrank')
                    stream.seek(self.offset)
                    data = stream.read()
            except FileNotFoundError:
                if self.offset:
                    raise ValueError('the channel vanished') from None
                return []
            data = data[:data.rfind(b'\n') + 1]
            messages = []
            for line in data.splitlines():
                try:
                    message = json.loads(line, parse_constant=_no_constant)   # what append refuses, read refuses
                except (ValueError, RecursionError):      # a too-deep line is damage, not a stall
                    message = None
                if not isinstance(message, dict) or not _well_formed(message):
                    self.damaged += 1
                    continue
                messages.append(message)
            self.offset += len(data)
            return messages

    def write_status(self, status):
        text = json.dumps(status, sort_keys=True, allow_nan=False)
        if not config.write_atomic(self.status_path, text, mode=0o600):
            raise OSError('host status not written')

    def read_status(self):
        for left in reversed(range(STATUS_READS)):
            try:
                with open(self.status_path, encoding='utf-8') as stream:
                    status = json.load(stream)
                break
            except PermissionError:
                if not left:
                    return None
                time.sleep(STATUS_RETRY_S)
            except (OSError, ValueError):
                return None
        return status if isinstance(status, dict) else None


def _open(switches=None):
    checked(switches)
    if (switches.heartbeat if switches is not None else HEARTBEAT_ENABLED) is not True:
        raise mxc_watchdog.WatchdogUnavailable('the heartbeat channel is closed')


class HeartbeatSender:
    """Core's heartbeats: one per manager pass, strictly increasing in sequence and never
    older than the one before, so a stepped clock cannot make Core look newer or older."""

    def __init__(self, channel, clock, *, switches=None):
        _open(switches)
        self.channel, self.clock = channel, clock
        self.seq, self.sent_at = 0, None

    def beat(self):
        now = self.clock()
        if type(now) not in (int, float) or not _finite(now):
            raise ValueError('the heartbeat clock is unreadable')
        if self.sent_at is not None:
            now = max(now, self.sent_at)
        self.channel.append({'kind': 'beat', 'seq': self.seq + 1, 'sent_at': now})
        self.seq, self.sent_at = self.seq + 1, now


class WatchdogProxy:
    """What `MxcLaunch` holds as its watchdog when the real one lives in the host: the
    same `record`, `report` and `stand_down`, answered from the host's published status.
    A host that is absent, stale or unreadable is never read as armed: the launch is
    refused at record time, and a clean end is refused at the end."""

    def __init__(self, channel, clock, *, max_age_s, switches=None, stopping=lambda: False):
        _open(switches)
        if type(max_age_s) not in (int, float) or not _finite(max_age_s) or max_age_s <= 0:
            raise mxc_watchdog.WatchdogUnavailable('the status age bound must be positive')
        self.channel, self.clock, self.max_age_s = channel, clock, max_age_s
        self.stopping = stopping
        self.registered, self.last = set(), None

    def _status(self):
        status = self.channel.read_status()
        if (status is None or type(status.get('at')) not in (int, float)
                or status.get('state') not in mxc_watchdog.STATES + ('IDLE',)
                or not isinstance(status.get('recorded'), list)
                or not isinstance(status.get('rejected'), dict)):
            raise mxc_watchdog.WatchdogUnavailable('the host status is unreadable')
        try:
            age = self.clock() - status['at']
        except OverflowError:
            age = None
        if age is None or not 0 <= age <= self.max_age_s:
            raise mxc_watchdog.WatchdogUnavailable('the host status is stale')
        return status

    def record(self, job):
        problem = mxc_watchdog._job_problem(job)
        if problem is not None:
            raise mxc_watchdog.WatchdogUnavailable(problem)
        status = self._status()
        if status['state'] not in (mxc_watchdog.ARMED, 'IDLE', mxc_watchdog.STOOD_DOWN):
            raise mxc_watchdog.WatchdogUnavailable('the host is %s' % status['state'])
        self.channel.append({'kind': 'register', 'execution_id': job['execution_id'],
                             'pid': job['pid'], 'create_time': job['create_time']})
        self.registered.add(job['execution_id'])
        self.last = job['execution_id']
        return True

    def _await_answer(self, execution_id):
        """The host reads a registration at its next tick, and a child may be gone before
        that: wait, at most `max_age_s` and not past a Core stop, until the host holds this
        launch or refuses it. Whatever ends the wait, `report` judges what stands then."""
        for _ in range(math.ceil(self.max_age_s / ANSWER_POLL_S)):
            try:
                status = self._status()
            except mxc_watchdog.WatchdogUnavailable:
                return
            if (execution_id in status['recorded'] or execution_id in status['rejected']
                    or status['state'] in (mxc_watchdog.FIRED, mxc_watchdog.UNCERTAIN)
                    or self.stopping()):
                return
            time.sleep(ANSWER_POLL_S)

    def report(self, execution_id=None):
        if execution_id in self.registered:
            self._await_answer(execution_id)
        try:
            status = self._status()
        except mxc_watchdog.WatchdogUnavailable as err:
            return {'state': mxc_watchdog.UNCERTAIN, 'reason': str(err), 'recorded': []}
        # A launch's own end passes its id, so a refusal never leaks to a later clean launch.
        # A bare report judges the latest launch only, and widens to every refusal only then.
        refused = sorted(self.registered & set(status['rejected']))
        if execution_id is not None:
            refused = [execution_id] if execution_id in refused else []
        elif self.last not in refused:
            refused = []
        if refused:
            # the host wrote this reason: a control character would forge a line of the report
            why = re.sub(r'[\x00-\x1f\x7f]', ' ', str(status['rejected'][refused[0]]))
            return {'state': mxc_watchdog.UNCERTAIN, 'recorded': status['recorded'],
                    'reason': 'the host refused %s: %s' % (refused[0], why)}
        # ARMED or STOOD_DOWN about other launches says nothing of one the host does not hold
        if (execution_id in self.registered and execution_id not in status['recorded']
                and status['state'] in (mxc_watchdog.ARMED, mxc_watchdog.STOOD_DOWN)):
            status = dict(status, state='IDLE')
        if status['state'] == 'IDLE':
            return {'state': mxc_watchdog.UNCERTAIN, 'reason': 'the host holds no watch yet',
                    'recorded': status['recorded']}
        return {'state': status['state'], 'reason': status.get('reason', ''),
                'recorded': status['recorded']}

    def stand_down(self, reason='stood_down'):
        report = self.report()
        if (report['state'] != mxc_watchdog.ARMED or len(report['recorded']) != 1
                or report['recorded'][0] not in self.registered):
            raise mxc_watchdog.WatchdogUnavailable('the host cannot stand down from here')
        self.channel.append({'kind': 'stand_down', 'execution_id': report['recorded'][0],
                             'reason': reason})
        return True
