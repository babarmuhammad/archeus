"""The event stream (api-and-realtime §4, p3.5b design gate §6).

    id: <seq>\\nevent: <type>\\ndata: {"subject": …, "scope": …}\\n\\n

Identities only: a client re-queries what it shows (ADR-0009), so a frame never
carries a payload. Replay is exactly `seq > cursor`, in order, read in pages of
at most 1000 from one short snapshot each; no transaction is held while a
stream waits. A cursor that cannot be honoured is refused BEFORE the 200 (400
malformed, 410 pruned/ahead); one that expires mid-stream gets an explicit
`cursor_expired` frame and the stream closes — it never skips silently.

Each stream writes its own socket from its own thread, so a slow client blocks
only itself; the writer never waits on a reader, it only notifies
(`Writer.wait_commit`). Streams have their own bounded pool (8, at most 2 per
device) apart from requests, so they cannot starve commands. A device at its
own cap gets its new stream and loses its oldest (p20-design-gate D2); only the
pool's cap is a refusal.
"""

import json
import socket
import threading
import time

from ..core.application import commands, queries
from ..core.domain import ids
from ..infra.eventlog import outbox
from . import auth
from .routes import Refused

MAX_STREAMS = 8
PER_DEVICE = 2
#: the presence trace types (p15-design-gate §5)
PRESENCE = 'device.stream_'


class TooManyStreams(RuntimeError):
    pass


class _Stream:
    """One connection (p15-design-gate §7): a client's live stream, named by a
    fresh `connection_id` that dies with it."""

    def __init__(self, device_id, conn=None):
        self.device_id, self.conn = device_id, conn
        self.connection_id = ids.new_ulid()
        self.why = 'revoked'                # what a close from outside means
        self.started = False                # its 200 is written
        self.closing = threading.Event()
        self.done = threading.Event()

    def hangup(self):
        """EOF reaches the client now, and a write blocked on it fails."""
        try:
            self.conn.shutdown(socket.SHUT_RDWR)
        except Exception:           # best effort: a failed teardown must not keep the slot
            pass


def narrowing(projects=(), types=()):
    """The subscription filter (p15-design-gate §11): keep an event of one of
    *projects* (or of no project) whose type starts with one of *types*. Empty
    means everything. It can only remove what the unfiltered stream carries."""
    projects, types = frozenset(p for p in projects if p), tuple(types)

    def keep(e):
        return ((not projects or e.project is None or e.project in projects)
                and (not types or e.type.startswith(types)))
    return keep


def frame(event):
    # a line break in the type would forge a field or a second event; the stream goes on
    etype = event.type.replace('\r', ' ').replace('\n', ' ')
    data = json.dumps({'subject': {'kind': event.subject.kind, 'id': event.subject.id},
                       'scope': {'workspace': event.workspace, 'project': event.project}},
                      separators=(',', ':'))
    return ('id: %d\nevent: %s\ndata: %s\n\n' % (event.seq, etype, data)).encode('utf-8')


class Streams:
    def __init__(self, db, *, heartbeat_s=15.0, stopping=lambda: False):
        self.db = db
        self.heartbeat_s = heartbeat_s
        self.stopping = stopping
        self._lock = threading.Lock()
        self._open = []

    def count(self):
        with self._lock:
            return len(self._open)

    def connections(self, device_id):
        """The connection ids *device_id* holds open now (presence, §5)."""
        with self._lock:
            return [s.connection_id for s in self._open if s.device_id == device_id]

    def _register(self, device_id, conn=None):
        """(stream, first): *first* when the client had no stream open. At its
        cap the device's newest stream wins (p20-design-gate D2): its oldest
        leaves the pool here, under the lock, and is hung up, so a dead stream
        a reload left behind never refuses the live page. Only that device's
        streams are touched; the pool's own cap is still a refusal."""
        with self._lock:
            mine = [s for s in self._open if s.device_id == device_id]
            oldest = None
            if len(mine) >= PER_DEVICE:
                oldest = mine[0]                # `_open` is in opening order
                self._open.remove(oldest)
            elif len(self._open) >= MAX_STREAMS:
                raise TooManyStreams()
            s = _Stream(device_id, conn)
            self._open.append(s)
        if oldest is not None:
            oldest.why = 'superseded'
            oldest.closing.set()
            if oldest.started:      # else it answers 200, sees `closing` and ends cleanly
                oldest.hangup()
            self.db.writer.wake()
        return s, not mine

    def _unregister(self, s):
        """True when *s* was the client's last open stream."""
        with self._lock:
            if s not in self._open:
                return False            # superseded: its device's stream outlived it
            self._open.remove(s)
            return not any(o.device_id == s.device_id for o in self._open)

    def _close(self, match, timeout):
        with self._lock:
            targets = [s for s in self._open if match(s)]
        for s in targets:
            s.closing.set()
        self.db.writer.wake()
        deadline = time.monotonic() + timeout
        for s in targets:
            if not s.done.wait(max(0.0, deadline - time.monotonic())):
                s.hangup()              # parked in a write to a client that stopped reading

    def close_device(self, device_id, timeout=5.0):
        """Close every stream of *device_id* and return once they are closed."""
        self._close(lambda s: s.device_id == device_id, timeout)

    def close_all(self, timeout=5.0):
        self._close(lambda s: True, timeout)

    def _page(self, cursor):
        with self.db.read() as conn:
            return outbox.page_after(conn, cursor, limit=outbox.MAX_LIMIT)

    def _still_valid(self, presented_hash):
        with self.db.read() as conn:
            return auth.live(queries.credential(conn, presented_hash), presented_hash)

    def serve(self, req, cursor, keep=narrowing()):
        """Validate the cursor, then stream until the client goes, the client is
        revoked, or Core stops. Returns None: the response is already written.
        A client going from no stream to one, and from one to none, is recorded
        (`device.stream_opened` / `_closed`, p15 §5 D4) — only the transitions."""
        with self.db.read() as conn:
            head = outbox.head(conn)
            if cursor is not None:
                outbox.events_after(conn, cursor, limit=1)     # 400 / 410 before the 200
        cursor = head if cursor is None else cursor
        try:
            stream, first = self._register(req.principal['device_id'], req.connection)
        except TooManyStreams:
            raise Refused(429, 'too_many_streams') from None
        reason = 'client_gone'
        try:
            if first:
                self._trace(req, stream, True)
            req.start_stream()
            stream.started = True
            reason = self._loop(req, stream, cursor, keep)
        finally:
            stream.hangup()
            last = self._unregister(stream)
            stream.done.set()           # before the trace: it can wait on the writer
            if last:
                self._trace(req, stream, False, reason)
        return None

    def _trace(self, req, stream, opened, reason=None):
        try:
            req.run(commands.record_connection, {
                'device_id': stream.device_id, 'connection_id': stream.connection_id,
                'opened': opened, 'reason': reason}, keyed=False)
        except Exception:           # a trace is never a reason to refuse or keep a stream
            pass

    def _loop(self, req, stream, cursor, keep):
        """Stream until one of the §7 ends; returns which one."""
        writer = self.db.writer
        last_write = time.monotonic()
        while True:
            if self.stopping():
                req.write(b'event: shutdown\ndata: {}\n\n')
                return 'core_stopping'
            if stream.closing.is_set():
                return stream.why
            seen = writer.commit_count
            while True:
                # checked before every page read, not only after the backlog drains: a
                # revocation, a withdrawn tunnel origin or a close lands within one page
                if not self._still_valid(req.token_hash):
                    return 'revoked'
                if not req.origin_holds():
                    return 'origin_lost'
                if self.stopping() or stream.closing.is_set():
                    break               # the outer loop tells a stop from a close
                try:
                    page, last, full = self._page(cursor)
                except outbox.CursorExpired as e:
                    req.write(('event: cursor_expired\ndata: %s\n\n' % json.dumps(
                        {'reason': e.reason, 'floor': e.floor, 'head': e.head})).encode())
                    return 'cursor_expired'
                # a client's own connection traces are no notice to itself
                shown = [e for e in page if keep(e) and not (
                    e.type.startswith(PRESENCE) and e.subject.id == stream.device_id)]
                if shown:
                    req.write(b''.join(frame(e) for e in shown))
                    last_write = time.monotonic()
                cursor = last
                if not full:
                    break
            wait = self.heartbeat_s - (time.monotonic() - last_write)
            if wait <= 0:
                req.write(b': hb\n\n')
                last_write = time.monotonic()
                wait = self.heartbeat_s
            writer.wait_commit(seen, wait,
                               until=lambda: stream.closing.is_set() or self.stopping())
